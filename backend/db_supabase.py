import os
from datetime import datetime, timedelta
import pytz
from supabase import create_client, Client
from typing import Dict, List, Any, Optional

AUDIO_BUCKET = "audio"

_client: Optional[Client] = None

def get_supabase() -> Client:
    global _client
    if _client is not None:
        return _client
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        # Fallback or dummy client if env is missing (prevent crash during initialization)
        return None
    _client = create_client(url, key)
    return _client

# ── Clinics ────────────────────────────────────────────────────────────────

def get_clinic_by_username(username: str) -> Optional[Dict[str, Any]]:
    client = get_supabase()
    if not client:
        return None
    res = client.table("clinics").select("*").eq("username", username).execute()
    if res.data and len(res.data) > 0:
        return res.data[0]
    return None

def get_clinic_by_id(id_val: str) -> Optional[Dict[str, Any]]:
    client = get_supabase()
    if not client:
        return None
    res = client.table("clinics").select(
        "id, clinic_name, doctor_name, google_calendar_id, google_refresh_token, username, created_at, address, phone, timezone, greeting_text, appointment_length, open_time, close_time"
    ).eq("id", id_val).execute()
    if res.data and len(res.data) > 0:
        return res.data[0]
    return None

def update_clinic_settings(id_val: str, fields: Dict[str, Any]):
    client = get_supabase()
    if not client:
        return
    client.table("clinics").update(fields).eq("id", id_val).execute()

def update_clinic_password(id_val: str, new_hash: str):
    client = get_supabase()
    if not client:
        return
    client.table("clinics").update({"password_hash": new_hash}).eq("id", id_val).execute()

def get_clinic_for_call(call_sid: str) -> Optional[Dict[str, Any]]:
    client = get_supabase()
    if not client:
        return None
    res = client.table("calls").select("clinic_id, clinics(id, clinic_name, doctor_name, google_calendar_id, google_refresh_token, username, created_at)").eq("call_sid", call_sid).execute()
    if res.data and len(res.data) > 0:
        call_info = res.data[0]
        if "clinics" in call_info:
            return call_info["clinics"]
    return None

# ── Calls ──────────────────────────────────────────────────────────────────

def create_call(call_sid: str, from_number: Optional[str], clinic_id: Optional[str] = None):
    client = get_supabase()
    if not client:
        return
    data = {
        "call_sid": call_sid,
        "from_number": from_number,
        "conversation": [],
        "clinic_id": clinic_id
    }
    try:
        client.table("calls").insert(data).execute()
    except Exception as e:
        # Ignore duplicate key error (23505)
        if "23505" not in str(e):
            raise e

def get_conversation(call_sid: str) -> List[Dict[str, Any]]:
    client = get_supabase()
    if not client:
        return []
    res = client.table("calls").select("conversation").eq("call_sid", call_sid).execute()
    if res.data and len(res.data) > 0:
        return res.data[0].get("conversation") or []
    return []

def save_conversation(call_sid: str, conversation: List[Dict[str, Any]]):
    client = get_supabase()
    if not client:
        return
    client.table("calls").update({"conversation": conversation}).eq("call_sid", call_sid).execute()

def end_call(call_sid: str, reason: str):
    client = get_supabase()
    if not client:
        return
    client.table("calls").update({"status": "completed", "ended_reason": reason}).eq("call_sid", call_sid).execute()

# ── Appointments ───────────────────────────────────────────────────────────

def insert_appointment(args: Dict[str, Any]) -> Dict[str, Any]:
    client = get_supabase()
    if not client:
        return {}
    res = client.table("appointments").insert(args).execute()
    if res.data and len(res.data) > 0:
        return res.data[0]
    raise Exception("Failed to insert appointment")

def get_appointment_by_id(id_val: str, clinic_id: str) -> Optional[Dict[str, Any]]:
    client = get_supabase()
    if not client:
        return None
    res = client.table("appointments").select("*").eq("id", id_val).eq("clinic_id", clinic_id).execute()
    if res.data and len(res.data) > 0:
        return res.data[0]
    return None

def cancel_appointment(id_val: str, clinic_id: str):
    client = get_supabase()
    if not client:
        return
    client.table("appointments").update({"status": "cancelled"}).eq("id", id_val).eq("clinic_id", clinic_id).execute()

def reschedule_appointment(id_val: str, clinic_id: str, start_time: str, end_time: str, calendar_event_id: str):
    client = get_supabase()
    if not client:
        return
    client.table("appointments").update({
        "start_time": start_time,
        "end_time": end_time,
        "calendar_event_id": calendar_event_id
    }).eq("id", id_val).eq("clinic_id", clinic_id).execute()

def list_appointments(clinic_id: str) -> List[Dict[str, Any]]:
    client = get_supabase()
    if not client:
        return []
    res = client.table("appointments").select("*").eq("clinic_id", clinic_id).order("start_time", desc=True).limit(100).execute()
    return res.data or []

# ── Patients ───────────────────────────────────────────────────────────────

def list_patients(clinic_id: str) -> List[Dict[str, Any]]:
    client = get_supabase()
    if not client:
        return []
    res = client.table("patients").select("*").eq("clinic_id", clinic_id).order("created_at", desc=True).execute()
    return res.data or []

def update_patient(id_val: str, clinic_id: str, fields: Dict[str, Any]):
    client = get_supabase()
    if not client:
        return
    client.table("patients").update(fields).eq("id", id_val).eq("clinic_id", clinic_id).execute()

def delete_patient(id_val: str, clinic_id: str):
    client = get_supabase()
    if not client:
        return
    client.table("patients").delete().eq("id", id_val).eq("clinic_id", clinic_id).execute()

def insert_patient(args: Dict[str, Any]) -> Dict[str, Any]:
    client = get_supabase()
    if not client:
        return {}
    res = client.table("patients").insert(args).execute()
    if res.data and len(res.data) > 0:
        return res.data[0]
    raise Exception("Failed to insert patient")

def get_dashboard_stats(clinic_id: str) -> Dict[str, Any]:
    client = get_supabase()
    if not client:
        return {}
    
    tz_str = os.getenv("CLINIC_TIMEZONE", "America/New_York")
    tz = pytz.timezone(tz_str)
    now = datetime.now(tz)
    
    since_7d = (now - timedelta(days=7)).isoformat()
    start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    
    # We can query each table count
    calls_7d = client.table("calls").select("call_sid", count="exact").eq("clinic_id", clinic_id).gte("created_at", since_7d).limit(1).execute()
    appts_7d = client.table("appointments").select("id", count="exact").eq("clinic_id", clinic_id).gte("created_at", since_7d).limit(1).execute()
    calls_today = client.table("calls").select("call_sid", count="exact").eq("clinic_id", clinic_id).gte("created_at", start_of_today).limit(1).execute()
    appts_today = client.table("appointments").select("id", count="exact").eq("clinic_id", clinic_id).gte("created_at", start_of_today).limit(1).execute()
    
    total_calls_7d = calls_7d.count or 0
    bookings_7d = appts_7d.count or 0
    calls_today_val = calls_today.count or 0
    appointments_today_val = appts_today.count or 0
    
    conversion_rate = round((bookings_7d / total_calls_7d) * 100) if total_calls_7d > 0 else 0
    
    return {
        "totalCalls7d": total_calls_7d,
        "bookings7d": bookings_7d,
        "conversionRate": conversion_rate,
        "callsToday": calls_today_val,
        "appointmentsToday": appointments_today_val,
        "expectedRevenue": appointments_today_val * 350,
        "aiEfficiencyRate": conversion_rate,
    }
