import os
import json
import random
from typing import Dict, List, Any, Optional

DB_DIR = os.path.join(os.getcwd(), ".data")
DB_FILE = os.path.join(DB_DIR, "db.json")

DEFAULT_PATIENTS = [
    {
        "id": "PT-9042",
        "name": "Jonathan Sutherland",
        "lastVisit": "2023-10-12",
        "nextAppointment": "2024-10-15 · 10:15 AM",
        "contact": "+1 (555) 234-8901",
        "email": "j.sutherland@example.com",
        "notes": "Prefers morning appointments. Slight odontophobia. Highly responsive to gentle cleanings.",
        "recentProcedures": ["Routine Cleaning", "Fluoride Treatment"],
        "insuranceProvider": "Delta Dental Premium"
    },
    {
        "id": "PT-1156",
        "name": "Elena Whittaker",
        "lastVisit": "2023-09-04",
        "nextAppointment": "2024-10-16 · 02:00 PM",
        "contact": "+1 (555) 902-1134",
        "email": "elena.w@whittaker.co",
        "notes": "Orthodontic aligner check. Aligners fit perfectly. Next treatment set delivered.",
        "recentProcedures": ["Orthodontic Adjustment", "Intraoral Scan"],
        "insuranceProvider": "Aetna Preferred PPO"
    },
    {
        "id": "PT-8872",
        "name": "Marcus Kane",
        "lastVisit": "2023-10-29",
        "nextAppointment": "2024-10-18 · 11:00 AM",
        "contact": "+1 (555) 441-2090",
        "email": "marcus.kane@kaneinc.com",
        "notes": "Acute pulpitis on lower left molar (#19). Needs urgent endodontic intervention.",
        "recentProcedures": ["Emergency Sedative Filling", "PA Radiograph"],
        "insuranceProvider": "Cigna Advantage Plus"
    },
    {
        "id": "PT-3321",
        "name": "Sarah Lombardi",
        "lastVisit": "2023-08-15",
        "nextAppointment": None,
        "contact": "+1 (555) 772-0012",
        "email": "sarah.lombardi@outlook.com",
        "notes": "Requires deep cleaning on left quadrant. Maintenance check set for 4 months.",
        "recentProcedures": ["Scaling & Root Planing"],
        "insuranceProvider": "MetLife Preferred Provider"
    },
    {
        "id": "PT-0091",
        "name": "Benjamin Geller",
        "lastVisit": "2023-10-30",
        "nextAppointment": "2024-10-17 · 03:30 PM",
        "contact": "+1 (555) 662-3498",
        "email": "ben.geller@nyu.edu",
        "notes": "Completed surgical implant stage 1. Suture removal done. Osseointegration check.",
        "recentProcedures": ["Dental Implant Placement", "Post-Op Suture Removal"],
        "insuranceProvider": "United Healthcare Dental"
    },
    {
        "id": "PT-10922",
        "name": "Sarah Jenkins",
        "lastVisit": "2024-08-12",
        "nextAppointment": "2024-10-15 · 10:15 AM",
        "contact": "+1 (555) 831-9231",
        "email": "sarah.jenkins@gmail.com",
        "notes": "Requested urgency appointment for a chipping crown molar.",
        "recentProcedures": ["Crown Consultation"],
        "insuranceProvider": "Blueshield Choice Plus"
    },
    {
        "id": "PT-10845",
        "name": "Michael Chen",
        "lastVisit": "2024-09-05",
        "nextAppointment": "2024-10-14 · 09:00 AM",
        "contact": "+1 (555) 244-8832",
        "email": "m.chen@earthlink.net",
        "notes": "Routine cosmetic check of front teeth. Overall high hygiene rating.",
        "recentProcedures": ["Prophylaxis Scaling"],
        "insuranceProvider": "Guardian Dental Choice"
    }
]

DEFAULT_APPOINTMENTS = [
    {
        "id": "APT-001",
        "patientId": "PT-10845",
        "patientName": "Michael Chen",
        "patientAvatar": "https://lh3.googleusercontent.com/aida-public/AB6AXuCuWNxTscooXI9samBXv5f_BLGOOimJN6fK-Onc6L8vzNXC-5wCkaO77U6Vznk_1EadSBmIUrBc0ZYN_HoV8Q6rKOIAw_JUSmp2DvBOhPgsiBZ6G_gPEd93Hin9f9D6EEzaMZgOwXYCNJdGExfar4Qh15ytAGFRKwDpfKzvbE5gy3aCHMFCPxtZ5oG-iFU4EpnzP0WUuXUd48B5RLj5HOLRB6nU6kRP0_P4EHKnW0Y_CHvkS5f4NIljBj4yjfcEIPfZKRlIxty6jBnr",
        "time": "09:00 AM",
        "date": "2024-10-14",
        "duration": 60,
        "procedure": "Standard Cleaning",
        "status": "confirmed",
        "aiHandled": False,
        "whatsAppStatus": None
    },
    {
        "id": "APT-002",
        "patientId": "PT-10922",
        "patientName": "Sarah Jenkins",
        "patientAvatar": "https://lh3.googleusercontent.com/aida-public/AB6AXuCYKJtwl-1TqXuSgJFnZ_jSBzpwehx1LD2NCd3ooKyvlxD-zU_SKtYOzwafUW3vpB-9VZ3UBmKd1eb8nB413s9JjrejyAtJJamAbcQVT1VTkr5h7Xw9HvZ_TgHQCaHDU2NZJ39T76ekz7K1iiXEQ-6TveVLqOZ2xCRHthg8Dm6vtfrZzPWfnpBTaXUm7plDtJFz34ZMGH2mKJiKUAn3EHG5meMPkDjhN4hCl_f4HUpVjHUzGLR6l42WYeWCFAtBETNbeZzcU8gVsEGQ",
        "time": "10:15 AM",
        "date": "2024-10-15",
        "duration": 90,
        "procedure": "Emergency Filling",
        "status": "confirmed",
        "aiHandled": True,
        "whatsAppStatus": "sent"
    },
    {
        "id": "APT-003",
        "patientId": "PT-1156",
        "patientName": "Elena Whittaker",
        "patientAvatar": "https://lh3.googleusercontent.com/aida-public/AB6AXuCtpjabpzy9UOkjMHdA9sDCuYYP6YV-srgPteuEPVK0mfqYr0y-MQDPwsc6sEMiEsl9qUMfbuKsb32-jtFWWg1BsmOgFVbvmNkc6AIUPy0KnWTBNd0FsQJ3fZ7bnaC83MEpyXsf7CHtGqlM8TwKv7KBDxp8y9IFkXvE9oHAFkXl8amvMkDFrLXdS_jbT2USeaYu-4j8CYUxlq3tjVxNtBYnJm1pVxqu5DVGnsTceoHYHWyUgZDXtQXnEm2qtj37hwfWbRBOC-xcVpVB",
        "time": "02:00 PM",
        "date": "2024-10-16",
        "duration": 60,
        "procedure": "Orthodontic Aligner Update",
        "status": "pending",
        "aiHandled": True,
        "whatsAppStatus": "sent"
    },
    {
        "id": "APT-004",
        "patientId": "PT-0091",
        "patientName": "Benjamin Geller",
        "patientAvatar": "https://lh3.googleusercontent.com/aida-public/AB6AXuBFACokGJR-v5ELz3D6XJ4yL75oV50L_zTv775AKw0bQaCIlI5TW1-RxArmduf5avURQMOyvlOurcBvxaZ60KZIFclo9veamn_xLse3vqEeRC8AE6SY1SBqIAp2Dm1XxmhJdmUpUcZmGftHwMThEamx0L4i6h6bQT3DR7x9uKOmPmWuR776r0j3Yb2Q937dWmqebAwfwnN7N89MGxkyE9a28AUCC0l7PICrEPmPRgdB6dgMcQAmwEw2pURifMfu6jSEh7uLMfhS3sDi",
        "time": "03:30 PM",
        "date": "2024-10-17",
        "duration": 90,
        "procedure": "Dental Implant Followup",
        "status": "confirmed",
        "aiHandled": False,
        "whatsAppStatus": None
    },
    {
        "id": "APT-005",
        "patientId": "PT-8872",
        "patientName": "Marcus Kane",
        "patientAvatar": None,
        "time": "11:00 AM",
        "date": "2024-10-18",
        "duration": 60,
        "procedure": "Root Canal stage 2",
        "status": "confirmed",
        "aiHandled": False,
        "whatsAppStatus": "sent"
    }
]

DEFAULT_SETTINGS = {
    "receptionistName": "DentiSync Voice AI",
    "aiActive": True,
    "voiceModel": "Kore (Cheerfully Warm)",
    "whatsappTemplate": "Hi {{PATIENT}}, this is DentiSync AI on behalf of {{CLINIC}}. We've confirmed your {{PROCEDURE}} for {{TIME}}.",
    "clinicName": "Elite Dentistry Group",
    "language": "English",
    "enableVoiceResponse": True,
    "autoPmsSync": True
}

DEFAULT_STATS = {
    "callsHandledToday": 14,
    "appointmentsScheduledToday": 8,
    "expectedRevenue": 4250,
    "avgWaitTime": 6.5,
    "aiEfficiencyRate": 84
}

DEFAULT_DENTISTS = [
    {
        "id": "DEN-001",
        "name": "Dr. Sarah New",
        "email": "new@dentisync.com",
        "passwordHash": "password123",
        "role": "new_dentist",
        "clinicName": "Sarah's Warm Dental Care"
    },
    {
        "id": "DEN-002",
        "name": "Dr. Alexander Paid",
        "email": "paid@dentisync.com",
        "passwordHash": "password123",
        "role": "paid_dentist",
        "clinicName": "Elite Platinum Dentistry"
    }
]

def load_db() -> Dict[str, Any]:
    try:
        if os.path.exists(DB_FILE):
            with open(DB_FILE, "r", encoding="utf-8") as f:
                parsed = json.load(f)
            
            changed = False
            if "dentists" not in parsed:
                parsed["dentists"] = DEFAULT_DENTISTS
                changed = True
            
            if parsed.get("patients") and len(parsed["patients"]) > 0 and "dentistId" not in parsed["patients"][0]:
                for p in parsed["patients"]:
                    p["dentistId"] = "DEN-001"
                for a in parsed["appointments"]:
                    a["dentistId"] = "DEN-001"
                changed = True
                
            if "settingsMap" not in parsed:
                parsed["settingsMap"] = {
                    "DEN-001": {
                        **DEFAULT_SETTINGS,
                        "clinicName": "Sarah's Warm Dental Care",
                        "receptionistName": "Sarah's Voice AI",
                    },
                    "DEN-002": {
                        **DEFAULT_SETTINGS,
                        "clinicName": "Elite Platinum Dentistry",
                        "receptionistName": "Alexander's Voice AI",
                    }
                }
                changed = True
                
            if "statsMap" not in parsed:
                parsed["statsMap"] = {
                    "DEN-001": {**DEFAULT_STATS, "callsHandledToday": 12, "appointmentsScheduledToday": 6, "expectedRevenue": 2800},
                    "DEN-002": {**DEFAULT_STATS, "callsHandledToday": 42, "appointmentsScheduledToday": 24, "expectedRevenue": 15200}
                }
                changed = True
                
            if changed:
                save_db(parsed)
            return parsed
    except Exception as e:
        print("Failed to parse local DB file, seeding fresh defaults", e)

    # Seeding fresh structure
    if not os.path.exists(DB_DIR):
        os.makedirs(DB_DIR, exist_ok=True)

    patient_map_den1 = {}
    patients_den1 = []
    for p in DEFAULT_PATIENTS:
        new_id = f"{p['id']}-DEN-001"
        patient_map_den1[p['id']] = new_id
        patients_den1.append({**p, "id": new_id, "dentistId": "DEN-001"})

    appointments_den1 = []
    for a in DEFAULT_APPOINTMENTS:
        appointments_den1.append({
            **a,
            "id": f"{a['id']}-DEN-001",
            "patientId": patient_map_den1.get(a['patientId'], a['patientId']),
            "dentistId": "DEN-001"
        })

    patient_map_den2 = {}
    patients_den2 = []
    for p in DEFAULT_PATIENTS:
        new_id = f"{p['id']}-DEN-002"
        patient_map_den2[p['id']] = new_id
        patients_den2.append({**p, "id": new_id, "dentistId": "DEN-002"})

    appointments_den2 = []
    for a in DEFAULT_APPOINTMENTS:
        appointments_den2.append({
            **a,
            "id": f"{a['id']}-DEN-002",
            "patientId": patient_map_den2.get(a['patientId'], a['patientId']),
            "dentistId": "DEN-002"
        })

    db = {
        "patients": patients_den1 + patients_den2,
        "appointments": appointments_den1 + appointments_den2,
        "settings": DEFAULT_SETTINGS,
        "stats": DEFAULT_STATS,
        "dentists": DEFAULT_DENTISTS,
        "settingsMap": {
            "DEN-001": {
                **DEFAULT_SETTINGS,
                "clinicName": "Sarah's Warm Dental Care",
                "receptionistName": "Sarah's Voice AI",
            },
            "DEN-002": {
                **DEFAULT_SETTINGS,
                "clinicName": "Elite Platinum Dentistry",
                "receptionistName": "Alexander's Voice AI",
            }
        },
        "statsMap": {
            "DEN-001": {**DEFAULT_STATS, "callsHandledToday": 12, "appointmentsScheduledToday": 6, "expectedRevenue": 2800},
            "DEN-002": {**DEFAULT_STATS, "callsHandledToday": 42, "appointmentsScheduledToday": 24, "expectedRevenue": 15200}
        }
    }
    save_db(db)
    return db

def save_db(db: Dict[str, Any]):
    try:
        if not os.path.exists(DB_DIR):
            os.makedirs(DB_DIR, exist_ok=True)
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(db, f, indent=2)
    except Exception as e:
        print("Failed to save local DB:", e)
