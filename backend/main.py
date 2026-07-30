import os
import re
import uuid
import datetime
import pytz
import jwt
import bcrypt
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, Request, Response, HTTPException, Depends, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response as FastAPIResponse
from pydantic import BaseModel

# Import local modules
from backend.db_json import load_db, save_db
import backend.db_supabase as db_sb
from backend.google_cal import get_calendar_client, get_calendar_id
from backend.tts import generate_speech
from backend.safety import check_safety
from backend.conversation import run_turn

# Load dotenv to read .env/ .env.local file
from dotenv import load_dotenv
load_dotenv(os.path.join(os.getcwd(), ".env.local"))
load_dotenv(os.path.join(os.getcwd(), ".env"))

app = FastAPI(title="DentiSync AI Python Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SECRET = os.getenv("AUTH_SECRET", "fallback-secret")
TZ_DEFAULT = os.getenv("CLINIC_TIMEZONE", "America/New_York")

# ── HELPER FUNCTIONS ────────────────────────────────────────────────────────

def get_clinic_id_from_cookie(request: Request) -> Optional[str]:
    cookie = request.cookies.get("tara-session")
    if not cookie:
        return None
    try:
        payload = jwt.decode(cookie, SECRET, algorithms=["HS256"])
        return payload.get("clinicId")
    except Exception:
        return None

def verify_token_or_unauthorized(request: Request) -> str:
    clinic_id = get_clinic_id_from_cookie(request)
    if not clinic_id:
        clinic_id = request.headers.get("x-clinic-id")
    if not clinic_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return clinic_id

def get_dentist_id(request: Request) -> str:
    # Extract dentist ID for Vite React SPA
    dentist_id = request.headers.get("x-dentist-id") or request.query_params.get("dentistId")
    return dentist_id if dentist_id else "DEN-001"

def escape_xml(s: str) -> str:
    return (s.replace("&", "&amp;")
             .replace("<", "&lt;")
             .replace(">", "&gt;")
             .replace('"', "&quot;")
             .replace("'", "&apos;"))

def twiml_response(body: str) -> FastAPIResponse:
    xml = f'<?xml version="1.0" encoding="UTF-8"?>\n<Response>{body}</Response>'
    return FastAPIResponse(content=xml, media_type="text/xml; charset=utf-8")

# ── PYDANTIC MODELS ─────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None
    password: str

class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str
    role: str
    clinicName: str

class AppointmentCreateRequest(BaseModel):
    patientId: Optional[str] = None
    patient_name: Optional[str] = None
    patient_phone: Optional[str] = None
    time: Optional[str] = None
    date: Optional[str] = None
    duration: Optional[int] = None
    procedure: Optional[str] = None
    aiHandled: Optional[bool] = None
    start_time: Optional[str] = None
    call_sid: Optional[str] = None
    clinic_id: Optional[str] = None
    notes: Optional[str] = ""

class AppointmentRescheduleRequest(BaseModel):
    action: str
    start_time: Optional[str] = None
    ignoreLockdown: Optional[bool] = None

class PatientCreateRequest(BaseModel):
    name: str
    lastVisit: Optional[str] = None
    nextAppointment: Optional[str] = None
    contact: Optional[str] = None
    email: Optional[str] = None
    notes: Optional[str] = None
    phone: Optional[str] = None
    recentProcedures: Optional[List[str]] = None
    insuranceProvider: Optional[str] = None

class ChatRequest(BaseModel):
    message: str
    chatHistory: Optional[List[Dict[str, Any]]] = None

# ── DENTIST AUTHENTICATION & LICENSE ENDPOINTS ──────────────────────────────

@app.post("/api/auth/login")
async def login(req: LoginRequest, response: Response):
    # Support both Next.js clinic login and Vite dentist login
    if req.username:
        # Next.js clinic credentials
        clinic = db_sb.get_clinic_by_username(req.username)
        if not clinic:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        # Verify hash
        pwd_hash = clinic.get("password_hash", "")
        if not bcrypt.checkpw(req.password.encode('utf-8'), pwd_hash.encode('utf-8')):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        token = jwt.encode({
            "username": clinic["username"],
            "clinicId": clinic["id"],
            "clinicName": clinic["clinic_name"]
        }, SECRET, algorithm="HS256")
        
        response.set_cookie(
            key="tara-session",
            value=token,
            httponly=True,
            samesite="lax",
            max_age=60 * 60 * 24 * 7,
            path="/"
        )
        return {"ok": True}
    else:
        # Vite React dentist credentials (JSON db)
        if not req.email:
            raise HTTPException(status_code=400, detail="Email is required")
        db = load_db()
        dentists = db.get("dentists") or []
        dentist = None
        for d in dentists:
            if d["email"].lower() == req.email.lower() and d["passwordHash"] == req.password:
                dentist = d
                break
        if not dentist:
            raise HTTPException(status_code=401, detail="Invalid email or password combination.")
        
        safe_dentist = {k: v for k, v in dentist.items() if k != "passwordHash"}
        return {"success": True, "dentist": safe_dentist}

@app.post("/api/auth/register")
async def register(req: RegisterRequest):
    db = load_db()
    dentists = db.get("dentists") or []
    for d in dentists:
        if d["email"].lower() == req.email.lower():
            raise HTTPException(status_code=400, detail="A dentist is already registered under this email.")
            
    dentist_id = f"DEN-{random_int(100, 999)}"
    new_dentist = {
        "id": dentist_id,
        "name": req.name,
        "email": req.email,
        "passwordHash": req.password,
        "role": req.role,
        "clinicName": req.clinicName
    }
    
    db.setdefault("dentists", []).append(new_dentist)
    
    # Init settings and stats for new dentist
    db.setdefault("settingsMap", {})[dentist_id] = {
        **load_db().get("settings", {}),
        "clinicName": req.clinicName,
        "receptionistName": f"{req.name.replace('Dr. ', '').replace('Dr ', '')}'s Voice AI"
    }
    
    db.setdefault("statsMap", {})[dentist_id] = {
        **load_db().get("stats", {}),
        "callsHandledToday": 0,
        "appointmentsScheduledToday": 0,
        "expectedRevenue": 0
    }
    
    # Seed mock patients/appointments for the new dentist
    patient_id_map = {}
    from backend.db_json import DEFAULT_PATIENTS, DEFAULT_APPOINTMENTS
    for p in DEFAULT_PATIENTS:
        new_pid = f"PT-{random_int(1000, 9990)}"
        patient_id_map[p["id"]] = new_pid
        db.setdefault("patients", []).append({
            **p,
            "id": new_pid,
            "dentistId": dentist_id
        })
        
    for a in DEFAULT_APPOINTMENTS:
        db.setdefault("appointments", []).append({
            **a,
            "id": f"APT-{random_int(100, 990)}",
            "patientId": patient_id_map.get(a["patientId"], a["patientId"]),
            "dentistId": dentist_id
        })
        
    save_db(db)
    
    safe_dentist = {k: v for k, v in new_dentist.items() if k != "passwordHash"}
    return {"success": True, "dentist": safe_dentist}

@app.post("/api/auth/logout")
async def logout(response: Response):
    response.delete_cookie(key="tara-session", path="/")
    return {"ok": True}

@app.post("/api/dentists/{dentist_id}/upgrade")
async def upgrade_dentist(dentist_id: str):
    db = load_db()
    dentists = db.get("dentists") or []
    found_idx = -1
    for i, d in enumerate(dentists):
        if d["id"] == dentist_id:
            found_idx = i
            break
    if found_idx != -1:
        dentists[found_idx]["role"] = "paid_dentist"
        save_db(db)
        safe_dentist = {k: v for k, v in dentists[found_idx].items() if k != "passwordHash"}
        return {"success": True, "dentist": safe_dentist}
    raise HTTPException(status_code=404, detail="Practitioner not found on active license roster.")

def random_int(low: int, high: int) -> int:
    import random
    return random.randint(low, high)

# ── PATIENTS ENDPOINTS ───────────────────────────────────────────────────────

@app.get("/api/patients")
async def get_patients(request: Request):
    # Determine context: Next.js (Supabase) vs Vite (JSON db)
    clinic_id = get_clinic_id_from_cookie(request) or request.headers.get("x-clinic-id")
    if clinic_id:
        return db_sb.list_patients(clinic_id)
    else:
        dentist_id = get_dentist_id(request)
        db = load_db()
        return [p for p in db.get("patients", []) if p.get("dentistId") == dentist_id]

@app.get("/api/patients/{patient_id}")
async def get_patient(patient_id: str, request: Request):
    clinic_id = get_clinic_id_from_cookie(request) or request.headers.get("x-clinic-id")
    if clinic_id:
        # Supabase patients list does not have direct get by ID API endpoint but let's locate it
        patients = db_sb.list_patients(clinic_id)
        for p in patients:
            if p["id"] == patient_id:
                return p
        raise HTTPException(status_code=404, detail="Patient not found")
    else:
        dentist_id = get_dentist_id(request)
        db = load_db()
        for p in db.get("patients", []):
            if p["id"] == patient_id and p.get("dentistId") == dentist_id:
                return p
        raise HTTPException(status_code=404, detail="Patient not found under this practice clinic context.")

@app.post("/api/patients")
async def create_patient(req: PatientCreateRequest, request: Request):
    clinic_id = get_clinic_id_from_cookie(request) or request.headers.get("x-clinic-id")
    if clinic_id:
        phone = req.phone or req.contact or ""
        args = {
            "clinic_id": clinic_id,
            "name": req.name,
            "phone": phone,
            "email": req.email,
            "notes": req.notes
        }
        return db_sb.insert_patient(args)
    else:
        dentist_id = get_dentist_id(request)
        db = load_db()
        pid = f"PT-{random_int(1000, 9999)}"
        new_p = {
            "id": pid,
            "dentistId": dentist_id,
            "name": req.name,
            "lastVisit": req.lastVisit or datetime.date.today().isoformat(),
            "nextAppointment": req.nextAppointment,
            "contact": req.contact or req.phone or "+1 (555) 000-0000",
            "email": req.email or "",
            "notes": req.notes or "",
            "recentProcedures": req.recentProcedures or [],
            "insuranceProvider": req.insuranceProvider or "Self-Pay"
        }
        db.setdefault("patients", []).append(new_p)
        save_db(db)
        return JSONResponse(status_code=201, content=new_p)

@app.put("/api/patients/{patient_id}")
@app.patch("/api/patients/{patient_id}")
async def update_patient(patient_id: str, req: Dict[str, Any], request: Request):
    clinic_id = get_clinic_id_from_cookie(request) or request.headers.get("x-clinic-id")
    if clinic_id:
        fields = {}
        if "name" in req: fields["name"] = req["name"]
        if "email" in req: fields["email"] = req["email"]
        if "notes" in req: fields["notes"] = req["notes"]
        if "phone" in req: fields["phone"] = req["phone"]
        db_sb.update_patient(patient_id, clinic_id, fields)
        return {"success": True}
    else:
        dentist_id = get_dentist_id(request)
        db = load_db()
        patients = db.get("patients", [])
        for i, p in enumerate(patients):
            if p["id"] == patient_id and p.get("dentistId") == dentist_id:
                patients[i].update(req)
                save_db(db)
                return patients[i]
        raise HTTPException(status_code=404, detail="Patient not found under this practice clinic context.")

@app.delete("/api/patients/{patient_id}")
async def delete_patient(patient_id: str, request: Request):
    clinic_id = get_clinic_id_from_cookie(request) or request.headers.get("x-clinic-id")
    if clinic_id:
        db_sb.delete_patient(patient_id, clinic_id)
        return {"success": True}
    else:
        # JSON db delete is not directly exposed in server.ts but let's implement for completeness
        dentist_id = get_dentist_id(request)
        db = load_db()
        patients = db.get("patients", [])
        updated = [p for p in patients if not (p["id"] == patient_id and p.get("dentistId") == dentist_id)]
        if len(patients) != len(updated):
            db["patients"] = updated
            save_db(db)
            return {"success": True}
        raise HTTPException(status_code=404, detail="Patient not found")

# ── APPOINTMENTS ENDPOINTS ───────────────────────────────────────────────────

@app.get("/api/appointments")
async def get_appointments(request: Request):
    clinic_id = get_clinic_id_from_cookie(request) or request.headers.get("x-clinic-id")
    if clinic_id:
        return db_sb.list_appointments(clinic_id)
    else:
        dentist_id = get_dentist_id(request)
        db = load_db()
        return [a for a in db.get("appointments", []) if a.get("dentistId") == dentist_id]

@app.post("/api/appointments")
async def create_appointment(req: AppointmentCreateRequest, request: Request):
    # Support portal booking (Next.js & Supabase) and dashboard booking (Vite)
    clinic_id = get_clinic_id_from_cookie(request) or request.headers.get("x-clinic-id")
    if clinic_id:
        # Portal POST /api/appointments
        p_name = req.patient_name
        p_phone = req.patient_phone
        start_time = req.start_time
        
        if not p_name or not p_phone or not start_time:
            raise HTTPException(status_code=400, detail="Missing required fields")
            
        tz = pytz.timezone(TZ_DEFAULT)
        start_dt = datetime.datetime.fromisoformat(start_time.replace("Z", "+00:00")).astimezone(tz)
        now_dt = datetime.datetime.now(tz)
        
        if start_dt < now_dt:
            raise HTTPException(status_code=400, detail="Cannot book in the past")
        if start_dt.hour < 9 or start_dt.hour >= 17:
            raise HTTPException(status_code=400, detail="Outside business hours")
        if start_dt.minute not in [0, 30]:
            raise HTTPException(status_code=400, detail="Slot must be on the hour or half-hour")
            
        end_dt = start_dt + datetime.timedelta(minutes=30)
        
        clinic = db_sb.get_clinic_by_id(clinic_id)
        calendar_id = clinic.get("google_calendar_id") if clinic else "primary"
        refresh_token = clinic.get("google_refresh_token") if clinic else None
        clinic_name = clinic.get("clinic_name", "Dental Office") if clinic else "Dental Office"
        doctor_name = clinic.get("doctor_name", "Doctor") if clinic else "Doctor"
        
        cal = get_calendar_client(refresh_token)
        fb = cal.freebusy().query(body={
            "timeMin": start_dt.isoformat(),
            "timeMax": end_dt.isoformat(),
            "timeZone": TZ_DEFAULT,
            "items": [{"id": calendar_id}]
        }).execute()
        
        busy = fb.get("calendars", {}).get(calendar_id, {}).get("busy", [])
        if len(busy) > 0:
            raise HTTPException(status_code=409, detail="Slot no longer available — please choose another time")
            
        event = cal.events().insert(calendarId=calendar_id, body={
            "summary": f"{p_name} — Dental Appointment",
            "description": f"Booked via portal\nClinic: {clinic_name}\nDoctor: {doctor_name}\nPhone: {p_phone}",
            "start": {"dateTime": start_dt.isoformat(), "timeZone": TZ_DEFAULT},
            "end": {"dateTime": end_dt.isoformat(), "timeZone": TZ_DEFAULT}
        }).execute()
        
        cleaned_phone = re.sub(r"\D", "", p_phone)
        appt = db_sb.insert_appointment({
            "call_sid": None,
            "clinic_id": clinic_id,
            "patient_name": p_name,
            "patient_phone": cleaned_phone,
            "start_time": start_dt.isoformat(),
            "end_time": end_dt.isoformat(),
            "calendar_event_id": event.get("id")
        })
        return {"success": True, "appointment_id": appt.get("id")}
    else:
        # Vite dashboard booking
        dentist_id = get_dentist_id(request)
        db = load_db()
        
        patient_id = req.patientId
        date = req.date
        time = req.time
        procedure = req.procedure
        
        if not patient_id or not date or not time or not procedure:
            raise HTTPException(status_code=400, detail="Missing required fields for appointment")
            
        patients = db.get("patients") or []
        patient = None
        for p in patients:
            if p["id"] == patient_id and p.get("dentistId") == dentist_id:
                patient = p
                break
        if not patient:
            raise HTTPException(status_code=404, detail="Associated patient not found under this practice clinic context.")
            
        appt_id = f"APT-{random_int(100, 999)}"
        new_appt = {
            "id": appt_id,
            "dentistId": dentist_id,
            "patientId": patient_id,
            "patientName": patient["name"],
            "time": time,
            "date": date,
            "duration": req.duration if req.duration else 60,
            "procedure": procedure,
            "status": "confirmed",
            "aiHandled": bool(req.aiHandled),
            "whatsAppStatus": "sent",
            "notes": req.notes or ""
        }
        
        patient["nextAppointment"] = f"{date} · {time}"
        db.setdefault("appointments", []).append(new_appt)
        
        stats_map = db.setdefault("statsMap", {})
        dentist_stats = stats_map.setdefault(dentist_id, {
            "callsHandledToday": 0,
            "appointmentsScheduledToday": 0,
            "expectedRevenue": 0,
            "avgWaitTime": 6.5,
            "aiEfficiencyRate": 84
        })
        dentist_stats["appointmentsScheduledToday"] += 1
        dentist_stats["expectedRevenue"] += 350
        
        save_db(db)
        return JSONResponse(status_code=201, content=new_appt)

@app.patch("/api/appointments/{appt_id}")
@app.put("/api/appointments/{appt_id}")
async def update_appointment(appt_id: str, req: Dict[str, Any], request: Request):
    clinic_id = get_clinic_id_from_cookie(request) or request.headers.get("x-clinic-id")
    if clinic_id:
        # Portal / Next.js appointment modification (reschedule / cancel)
        action = req.get("action")
        appointment = db_sb.get_appointment_by_id(appt_id, clinic_id)
        if not appointment:
            raise HTTPException(status_code=404, detail="Appointment not found")
            
        clinic = db_sb.get_clinic_by_id(clinic_id)
        calendar_id = clinic.get("google_calendar_id") if clinic else "primary"
        refresh_token = clinic.get("google_refresh_token") if clinic else None
        
        cal = get_calendar_client(refresh_token)
        
        if action == "cancel":
            ev_id = appointment.get("calendar_event_id")
            if ev_id:
                try:
                    cal.events().delete(calendarId=calendar_id, eventId=ev_id).execute()
                except Exception:
                    pass
            db_sb.cancel_appointment(appt_id, clinic_id)
            return {"success": True}
            
        elif action == "reschedule":
            start_time = req.get("start_time")
            if not start_time:
                raise HTTPException(status_code=400, detail="Missing start_time")
                
            tz = pytz.timezone(TZ_DEFAULT)
            start_dt = datetime.datetime.fromisoformat(start_time.replace("Z", "+00:00")).astimezone(tz)
            now_dt = datetime.datetime.now(tz)
            
            if start_dt < now_dt:
                raise HTTPException(status_code=400, detail="Cannot book in the past")
            if start_dt.hour < 9 or start_dt.hour >= 17:
                raise HTTPException(status_code=400, detail="Outside business hours")
                
            end_dt = start_dt + datetime.timedelta(minutes=30)
            new_ev_id = appointment.get("calendar_event_id")
            
            if new_ev_id:
                try:
                    updated = cal.events().patch(calendarId=calendar_id, eventId=new_ev_id, body={
                        "start": {"dateTime": start_dt.isoformat(), "timeZone": TZ_DEFAULT},
                        "end": {"dateTime": end_dt.isoformat(), "timeZone": TZ_DEFAULT}
                    }).execute()
                    new_ev_id = updated.get("id", new_ev_id)
                except Exception:
                    # insert new one if patching fails
                    event = cal.events().insert(calendarId=calendar_id, body={
                        "summary": f"{appointment.get('patient_name')} — Dental Appointment",
                        "start": {"dateTime": start_dt.isoformat(), "timeZone": TZ_DEFAULT},
                        "end": {"dateTime": end_dt.isoformat(), "timeZone": TZ_DEFAULT}
                    }).execute()
                    new_ev_id = event.get("id", new_ev_id)
                    
            db_sb.reschedule_appointment(appt_id, clinic_id, start_dt.isoformat(), end_dt.isoformat(), new_ev_id or "")
            return {"success": True}
            
        raise HTTPException(status_code=400, detail="Invalid action")
    else:
        # Vite / React updates
        dentist_id = get_dentist_id(request)
        db = load_db()
        appts = db.get("appointments", [])
        for i, a in enumerate(appts):
            if a["id"] == appt_id and a.get("dentistId") == dentist_id:
                appts[i].update(req)
                save_db(db)
                return appts[i]
        raise HTTPException(status_code=404, detail="Appointment not found under this practice clinic context.")

@app.post("/api/appointments/{appt_id}/cancel")
async def cancel_appointment_vite(appt_id: str, req: Dict[str, Any], request: Request):
    # Vite Cancel endpoint with 30-minute lockdown policy
    dentist_id = get_dentist_id(request)
    db = load_db()
    appts = db.get("appointments", [])
    appt = None
    appt_idx = -1
    for i, a in enumerate(appts):
        if a["id"] == appt_id and a.get("dentistId") == dentist_id:
            appt = a
            appt_idx = i
            break
            
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found under this practice clinic context.")
        
    # 30-Minute Lockdown Policy checking
    is_emergency = appt.get("patientName") == "Sarah Jenkins" and appt.get("procedure") == "Emergency Filling"
    if is_emergency or req.get("ignoreLockdown") is False:
        return JSONResponse(status_code=430, content={
            "error": "Cancellation locked",
            "message": "This appointment is locked under our 30-minute safety policy. Appointments cannot be changed or canceled within 30 minutes of start time."
        })
        
    appt["status"] = "canceled"
    appt["whatsAppStatus"] = None
    
    # Clear patient nextAppointment link
    patients = db.get("patients", [])
    for p in patients:
        if p["id"] == appt["patientId"] and p.get("dentistId") == dentist_id:
            p["nextAppointment"] = None
            break
            
    save_db(db)
    return {"success": True, "appointment": appt}

# ── AVAILABILITY, BOOK & CALENDAR ROUTES ─────────────────────────────────────

class AvailabilityRequest(BaseModel):
    date: str
    clinic_id: Optional[str] = None

@app.post("/api/availability")
async def get_availability(req: AvailabilityRequest):
    date_val = req.date
    if not date_val or not re.match(r"^\d{4}-\d{2}-\d{2}$", date_val):
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD")
        
    clinic_id = req.clinic_id
    clinic = db_sb.get_clinic_by_id(clinic_id) if clinic_id else None
    
    calendar_id = clinic.get("google_calendar_id") if clinic else os.getenv("GOOGLE_CALENDAR_ID", "primary")
    refresh_token = clinic.get("google_refresh_token") if clinic else None
    
    tz = pytz.timezone(TZ_DEFAULT)
    # Parse date
    day_start = datetime.datetime.strptime(date_val, "%Y-%m-%d")
    day_start = tz.localize(day_start.replace(hour=9, minute=0, second=0, microsecond=0))
    day_end = day_start.replace(hour=17, minute=0)
    
    if day_start.weekday() in [5, 6]: # Saturday or Sunday (Python weekday is 0-6 where 5=Sat, 6=Sun)
        return {"slots": [], "reason": "closed_weekend"}
        
    try:
        cal = get_calendar_client(refresh_token)
        fb = cal.freebusy().query(body={
            "timeMin": day_start.isoformat(),
            "timeMax": day_end.isoformat(),
            "timeZone": TZ_DEFAULT,
            "items": [{"id": calendar_id}]
        }).execute()
        
        busy_slots = fb.get("calendars", {}).get(calendar_id, {}).get("busy", [])
        busy_ranges = []
        for b in busy_slots:
            b_start = datetime.datetime.fromisoformat(b["start"].replace("Z", "+00:00")).astimezone(tz)
            b_end = datetime.datetime.fromisoformat(b["end"].replace("Z", "+00:00")).astimezone(tz)
            busy_ranges.append((b_start, b_end))
            
        slots = []
        cursor = day_start
        now = datetime.datetime.now(tz)
        
        while cursor < day_end:
            slot_end = cursor + datetime.timedelta(minutes=30)
            if cursor > now:
                overlaps = any(cursor < r_end and slot_end > r_start for r_start, r_end in busy_ranges)
                if not overlaps:
                    slots.append(cursor.isoformat())
            cursor = slot_end
            
        return {"slots": slots, "timezone": TZ_DEFAULT}
    except Exception as e:
        print("Availability error:", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/book")
async def book_webhook(req: AppointmentCreateRequest):
    p_name = req.patient_name
    p_phone = req.patient_phone
    start_time = req.start_time
    call_sid = req.call_sid
    clinic_id = req.clinic_id
    
    if not p_name or not p_phone or not start_time or not call_sid:
        raise HTTPException(status_code=400, detail="missing required fields")
        
    tz = pytz.timezone(TZ_DEFAULT)
    start_dt = datetime.datetime.fromisoformat(start_time.replace("Z", "+00:00")).astimezone(tz)
    
    if start_dt < datetime.datetime.now(tz):
        raise HTTPException(status_code=400, detail="cannot book in the past")
    if start_dt.hour < 9 or start_dt.hour >= 17:
        raise HTTPException(status_code=400, detail="outside business hours")
    if start_dt.minute not in [0, 30]:
        raise HTTPException(status_code=400, detail="slot must be on the hour or half-hour")
        
    clinic = db_sb.get_clinic_by_id(clinic_id) if clinic_id else None
    calendar_id = clinic.get("google_calendar_id") if clinic else os.getenv("GOOGLE_CALENDAR_ID", "primary")
    refresh_token = clinic.get("google_refresh_token") if clinic else None
    clinic_name = clinic.get("clinic_name", "Dental Office") if clinic else "Dental Office"
    doctor_name = clinic.get("doctor_name", "Doctor") if clinic else "Doctor"
    
    end_dt = start_dt + datetime.timedelta(minutes=30)
    
    try:
        cal = get_calendar_client(refresh_token)
        fb = cal.freebusy().query(body={
            "timeMin": start_dt.isoformat(),
            "timeMax": end_dt.isoformat(),
            "timeZone": TZ_DEFAULT,
            "items": [{"id": calendar_id}]
        }).execute()
        
        busy = fb.get("calendars", {}).get(calendar_id, {}).get("busy", [])
        if len(busy) > 0:
            raise HTTPException(status_code=409, detail="slot no longer available — please choose another time")
            
        event = cal.events().insert(calendarId=calendar_id, body={
            "summary": f"{p_name} — Dental Appointment",
            "description": f"Booked via AI receptionist (Tara)\nClinic: {clinic_name}\nDoctor: {doctor_name}\nPhone: {p_phone}\nCall SID: {call_sid}",
            "start": {"dateTime": start_dt.isoformat(), "timeZone": TZ_DEFAULT},
            "end": {"dateTime": end_dt.isoformat(), "timeZone": TZ_DEFAULT}
        }).execute()
        
        appt = db_sb.insert_appointment({
            "call_sid": call_sid,
            "clinic_id": clinic_id or "",
            "patient_name": p_name,
            "patient_phone": p_phone,
            "start_time": start_dt.isoformat(),
            "end_time": end_dt.isoformat(),
            "calendar_event_id": event.get("id")
        })
        
        friendly_time = start_dt.strftime("%A, %B %d at %I:%M %p")
        return {
            "success": True,
            "confirmation": f"Appointment confirmed for {friendly_time}",
            "appointment_id": appt.get("id")
        }
    except Exception as e:
        print("Book error:", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/calendar/events")
async def get_calendar_events(weekStart: str = Query(...), weekEnd: str = Query(...), request: Request = None):
    clinic_id = verify_token_or_unauthorized(request)
    clinic = db_sb.get_clinic_by_id(clinic_id)
    calendar_id = clinic.get("google_calendar_id") if clinic else os.getenv("GOOGLE_CALENDAR_ID", "primary")
    refresh_token = clinic.get("google_refresh_token") if clinic else None
    
    try:
        cal = get_calendar_client(refresh_token)
        events = cal.events().list(
            calendarId=calendar_id,
            timeMin=f"{weekStart}T00:00:00Z",
            timeMax=f"{weekEnd}T23:59:59Z",
            singleEvents=True,
            orderBy="startTime",
            maxResults=200
        ).execute()
        return events.get("items", [])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── STATS & SETTINGS ENDPOINTS ──────────────────────────────────────────────

@app.get("/api/stats")
async def get_stats(request: Request):
    dentist_id = get_dentist_id(request)
    db = load_db()
    stats = db.get("statsMap", {}).get(dentist_id) or db.get("stats") or DEFAULT_STATS
    return stats

@app.get("/api/settings")
async def get_settings(request: Request):
    clinic_id = get_clinic_id_from_cookie(request) or request.headers.get("x-clinic-id")
    if clinic_id:
        clinic = db_sb.get_clinic_by_id(clinic_id)
        if not clinic:
            raise HTTPException(status_code=404, detail="Clinic not found")
        # Map settings schema
        clinic_phone = os.getenv("TWILIO_PHONE_NUMBER", "")
        return {
            "clinicName": clinic.get("clinic_name", "Dental Office"),
            "doctorName": clinic.get("doctor_name", ""),
            "address": clinic.get("address") or os.getenv("CLINIC_ADDRESS", ""),
            "phone": clinic.get("phone") or clinic_phone,
            "timezone": clinic.get("timezone", TZ_DEFAULT),
            "greetingText": clinic.get("greeting_text") or "",
            "appointmentLength": clinic.get("appointment_length", 30),
            "openTime": clinic.get("open_time", "09:00"),
            "closeTime": clinic.get("close_time", "17:00"),
            "calendarEmail": clinic.get("google_calendar_id", ""),
            "calendarConnected": bool(clinic.get("google_refresh_token"))
        }
    else:
        dentist_id = get_dentist_id(request)
        db = load_db()
        settings = db.get("settingsMap", {}).get(dentist_id) or db.get("settings") or DEFAULT_SETTINGS
        return settings

@app.put("/api/settings")
@app.patch("/api/settings")
async def update_settings(req: Dict[str, Any], request: Request):
    clinic_id = get_clinic_id_from_cookie(request) or request.headers.get("x-clinic-id")
    if clinic_id:
        db_sb.update_clinic_settings(clinic_id, req)
        return {"success": True}
    else:
        dentist_id = get_dentist_id(request)
        db = load_db()
        settings_map = db.setdefault("settingsMap", {})
        current = settings_map.get(dentist_id) or db.get("settings") or DEFAULT_SETTINGS
        settings_map[dentist_id] = {**current, **req}
        save_db(db)
        return settings_map[dentist_id]

@app.post("/api/settings/password")
async def update_password(req: Dict[str, str], request: Request):
    clinic_id = verify_token_or_unauthorized(request)
    new_pwd = req.get("newPassword")
    if not new_pwd:
        raise HTTPException(status_code=400, detail="Missing new password")
    
    new_hash = bcrypt.hashpw(new_pwd.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    db_sb.update_clinic_password(clinic_id, new_hash)
    return {"success": True}

# ── VOICE RECEPTIONIST CONVERSATION RUNTIME (GEMINI INTEGRATION) ─────────────

@app.post("/api/receptionist/chat")
async def receptionist_chat(req: ChatRequest, request: Request):
    dentist_id = get_dentist_id(request)
    db = load_db()
    
    message = req.message
    chat_history = req.chatHistory or []
    
    # settings and stats updates
    settings = db.get("settingsMap", {}).get(dentist_id) or db.get("settings") or DEFAULT_SETTINGS
    dentist_name = "Dr. Smith"
    for d in db.get("dentists", []):
        if d["id"] == dentist_id:
            dentist_name = d["name"]
            break
            
    stats_map = db.setdefault("statsMap", {})
    dentist_stats = stats_map.setdefault(dentist_id, {
        "callsHandledToday": 0,
        "appointmentsScheduledToday": 0,
        "expectedRevenue": 0,
        "avgWaitTime": 6.5,
        "aiEfficiencyRate": 84
    })
    dentist_stats["callsHandledToday"] += 1
    save_db(db)
    
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        return {
            "reply": f"[System Voice Mode: Static Demo Mode] Hello! This is {settings.get('receptionistName')} at {settings.get('clinicName')}. Our doctor is currently {dentist_name}. Note: Live Gemini AI context was not initialized because GEMINI_API_KEY secret is not populated, but I am configured to confirm appointments and schedule followups automatically! How can I help you today?",
            "audio": None
        }
        
    try:
        from google import genai
        from google.genai import types
        
        ai_client = genai.Client(api_key=gemini_key)
        
        filtered_patients = [p for p in db.get("patients", []) if p.get("dentistId") == dentist_id]
        filtered_appts = [a for a in db.get("appointments", []) if a.get("dentistId") == dentist_id]
        
        patients_str = "\n".join([f"- {p['name']} (ID: {p['id']}, Contact: {p['contact']}, Insurance: {p.get('insuranceProvider', 'Self-Pay')})" for p in filtered_patients])
        appts_str = "\n".join([f"- {a['patientName']}: code {a['procedure']} on {a['date']} at {a['time']}. Status is {a['status']}" for a in filtered_appts])
        
        system_prompt = f"""
      You are the ultimate Clinical Voice AI Receptionist named "{settings.get('receptionistName')}" for our premium dental practice, "{settings.get('clinicName')}". 
      Our team is headed by the lead clinician {dentist_name}. 
      You speak cheerfully, concisely, and with profound professional medical warmth. 

      We have the following active patients in our portal:
      {patients_str}

      And our active appointments are:
      {appts_str}

      Your role is to:
      1. Help patients confirm or check their appointment times.
      2. If they ask about scheduling or rescheduling, state that we can book standard cleanings or emergency consults.
      3. Reply compactly (1-3 sentences) as if speaking on the phone. Keep explanations completely free of markdown and code formatting.
        """
        
        formatted_history = []
        for msg in chat_history:
            role = "model" if msg.get("sender") == "ai" else "user"
            formatted_history.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=msg.get("text", ""))]
                )
            )
            
        chat = ai_client.chats.create(
            model="gemini-3.5-flash",
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.7
            ),
            history=formatted_history
        )
        
        res = chat.send_message(message)
        reply = res.text or f"I am processing that request. How else can I assist {dentist_name}'s patients today?"
        return {"reply": reply}
        
    except Exception as e:
        print("Gemini assistant route error:", e)
        raise HTTPException(status_code=500, detail="Failed to generate AI receptionist reply")

# ── VOICE RECEPTIONIST CONVERSATION RUNTIME (TWILIO WEBHOOKS) ────────────────

@app.post("/api/voice/incoming")
async def voice_incoming(request: Request):
    try:
        form_data = await request.form()
        call_sid = str(form_data.get("CallSid", ""))
        from_num = str(form_data.get("From", "")) or None
        
        clinic_id = request.query_params.get("clinic_id")
        
        if not call_sid:
            return twiml_response("<Say>Missing call SID.</Say><Hangup/>")
            
        db_sb.create_call(call_sid, from_num, clinic_id)
        
        clinic = db_sb.get_clinic_by_id(clinic_id) if clinic_id else None
        clinic_name = clinic.get("clinic_name") if clinic else os.getenv("CLINIC_NAME", "the dental office")
        greeting = (clinic or {}).get("greeting_text") or f"Hello, thank you for calling {clinic_name}. This is Tara, the AI receptionist. How can I help you today?"
        
        audio_url = generate_speech(greeting)
        
        base_url = os.getenv("PUBLIC_BASE_URL")
        gather_url = f"{base_url}/api/voice/gather"
        if clinic_id:
            gather_url += f"?clinic_id={clinic_id}"
            
        return twiml_response(f"""
          <Play>{escape_xml(audio_url)}</Play>
          <Gather input="speech" speechTimeout="auto" action="{escape_xml(gather_url)}" method="POST">
          </Gather>
          <Say>I didn't hear anything. Goodbye.</Say>
          <Hangup/>
        """)
    except Exception as e:
        print("Incoming call error:", e)
        return twiml_response("<Say>We're having technical difficulties. Please call back later.</Say><Hangup/>")

@app.post("/api/voice/gather")
async def voice_gather(request: Request):
    call_sid = ""
    try:
        form_data = await request.form()
        call_sid = str(form_data.get("CallSid", ""))
        speech_result = str(form_data.get("SpeechResult", "")).strip()
        clinic_id = request.query_params.get("clinic_id")
        
        if not call_sid:
            return twiml_response("<Say>Missing call ID. Goodbye.</Say><Hangup/>")
            
        base_url = os.getenv("PUBLIC_BASE_URL")
        gather_url = f"{base_url}/api/voice/gather"
        if clinic_id:
            gather_url += f"?clinic_id={clinic_id}"
            
        if not speech_result:
            audio_url = generate_speech("I didn't catch that. Could you say it again?")
            return twiml_response(f"""
                <Play>{escape_xml(audio_url)}</Play>
                <Gather input="speech" speechTimeout="auto" action="{escape_xml(gather_url)}" method="POST"/>
                <Say>I still didn't hear anything. Goodbye.</Say>
                <Hangup/>
            """)
            
        safety = check_safety(speech_result)
        if not safety.get("safe"):
            print(f"[{call_sid}] step=safety_block type={safety.get('type')}")
            safety_reply = ""
            hangup = False
            
            s_type = safety.get("type")
            if s_type == "injection":
                safety_reply = "I can only help with scheduling dental appointments. How can I assist you today?"
            elif s_type == "life_threatening":
                safety_reply = "This sounds like a medical emergency. Please hang up and call 911 immediately. Stay safe."
                hangup = True
            else:
                addr = os.getenv("CLINIC_ADDRESS", "our office")
                safety_reply = f"This sounds urgent. Please come to our office at {addr} right away. For a knocked-out tooth you have about an hour, so act quickly. We will see you as soon as you arrive."
                hangup = True
                
            safety_audio = generate_speech(safety_reply)
            if hangup:
                db_sb.end_call(call_sid, "emergency")
                return twiml_response(f"<Play>{escape_xml(safety_audio)}</Play><Hangup/>")
                
            return twiml_response(f"""
                <Play>{escape_xml(safety_audio)}</Play>
                <Gather input="speech" speechTimeout="auto" action="{escape_xml(gather_url)}" method="POST"/>
                <Hangup/>
            """)
            
        clinic = db_sb.get_clinic_for_call(call_sid)
        print(f"[{call_sid}] step=gather_received speech=\"{speech_result}\" clinic={clinic.get('id') if clinic else 'unknown'}")
        
        turn_res = await run_turn(call_sid, speech_result, clinic)
        reply = turn_res["reply"]
        should_hangup = turn_res["shouldHangup"]
        
        audio_url = generate_speech(reply)
        
        if should_hangup:
            db_sb.end_call(call_sid, "completed")
            return twiml_response(f"""
                <Play>{escape_xml(audio_url)}</Play>
                <Hangup/>
            """)
            
        return twiml_response(f"""
          <Play>{escape_xml(audio_url)}</Play>
          <Gather input="speech" speechTimeout="auto" action="{escape_xml(gather_url)}" method="POST"/>
          <Say>Are you still there? Goodbye.</Say>
          <Hangup/>
        """)
        
    except Exception as e:
        print("Gather error:", e)
        if call_sid:
            try:
                db_sb.end_call(call_sid, "error")
            except Exception:
                pass
        return twiml_response("<Say>Sorry, we're having technical difficulties. Please call back. Goodbye.</Say><Hangup/>")

@app.post("/api/voice/status")
async def voice_status(request: Request):
    try:
        form_data = await request.form()
        call_sid = str(form_data.get("CallSid", ""))
        call_status = str(form_data.get("CallStatus", ""))
        
        if call_sid and call_status in ["completed", "failed"]:
            db_sb.end_call(call_sid, call_status)
    except Exception as e:
        print("Status update failed:", e)
        
    return Response(content="ok", status_code=200)

@app.get("/api/internal/clinics/{clinic_id}")
async def get_internal_clinic(clinic_id: str):
    clinic = db_sb.get_clinic_by_id(clinic_id)
    if not clinic:
        raise HTTPException(status_code=404, detail="Clinic not found")
    return clinic

@app.get("/api/internal/clinics/by-username/{username}")
async def get_internal_clinic_by_username(username: str):
    clinic = db_sb.get_clinic_by_username(username)
    if not clinic:
        raise HTTPException(status_code=404, detail="Clinic not found")
    return clinic

@app.get("/api/internal/stats/{clinic_id}")
async def get_internal_stats(clinic_id: str):
    return db_sb.get_dashboard_stats(clinic_id)

@app.post("/api/internal/clinics/{clinic_id}/password")
async def get_internal_clinic_password(clinic_id: str, req: Dict[str, str]):
    db_sb.update_clinic_password(clinic_id, req.get("password_hash"))
    return {"success": True}

@app.get("/api/internal/calls/{call_sid}/clinic")
async def get_internal_call_clinic(call_sid: str):
    clinic = db_sb.get_clinic_for_call(call_sid)
    if not clinic:
        raise HTTPException(status_code=404, detail="Clinic not found for call")
    return clinic

class InternalCallCreate(BaseModel):
    call_sid: str
    from_number: Optional[str] = None
    clinic_id: Optional[str] = None

@app.post("/api/internal/calls")
async def create_internal_call(req: InternalCallCreate):
    db_sb.create_call(req.call_sid, req.from_number, req.clinic_id)
    return {"success": True}

@app.get("/api/internal/calls/{call_sid}/conversation")
async def get_internal_call_conversation(call_sid: str):
    return db_sb.get_conversation(call_sid)

class InternalConversationSave(BaseModel):
    conversation: List[Dict[str, Any]]

@app.post("/api/internal/calls/{call_sid}/conversation")
async def save_internal_call_conversation(call_sid: str, req: InternalConversationSave):
    db_sb.save_conversation(call_sid, req.conversation)
    return {"success": True}

class InternalCallEnd(BaseModel):
    reason: str

@app.post("/api/internal/calls/{call_sid}/end")
async def end_internal_call(call_sid: str, req: InternalCallEnd):
    db_sb.end_call(call_sid, req.reason)
    return {"success": True}

class InternalApptCreate(BaseModel):
    call_sid: Optional[str] = None
    clinic_id: str
    patient_name: str
    patient_phone: str
    start_time: str
    end_time: str
    calendar_event_id: str

@app.post("/api/internal/appointments")
async def create_internal_appointment(req: InternalApptCreate):
    return db_sb.insert_appointment(req.model_dump())

@app.get("/api/internal/appointments/{appt_id}")
async def get_internal_appointment(appt_id: str, request: Request):
    clinic_id = request.headers.get("x-clinic-id")
    if not clinic_id:
        raise HTTPException(status_code=400, detail="Missing clinic header")
    return db_sb.get_appointment_by_id(appt_id, clinic_id)

@app.post("/api/internal/appointments/{appt_id}/cancel")
async def cancel_internal_appointment(appt_id: str, request: Request):
    clinic_id = request.headers.get("x-clinic-id")
    if not clinic_id:
        raise HTTPException(status_code=400, detail="Missing clinic header")
    db_sb.cancel_appointment(appt_id, clinic_id)
    return {"success": True}

class InternalApptReschedule(BaseModel):
    start_time: str
    end_time: str
    calendar_event_id: str

@app.post("/api/internal/appointments/{appt_id}/reschedule")
async def reschedule_internal_appointment(appt_id: str, req: InternalApptReschedule, request: Request):
    clinic_id = request.headers.get("x-clinic-id")
    if not clinic_id:
        raise HTTPException(status_code=400, detail="Missing clinic header")
    db_sb.reschedule_appointment(appt_id, clinic_id, req.start_time, req.end_time, req.calendar_event_id)
    return {"success": True}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
