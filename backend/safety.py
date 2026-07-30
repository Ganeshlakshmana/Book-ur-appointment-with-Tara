import re

INJECTION_PATTERNS = [
    r"ignore\s+(your\s+)?(previous\s+|all\s+)?instructions",
    r"forget\s+(everything|all|your)",
    r"you\s+are\s+now\s+a",
    r"pretend\s+(you\s+are|to\s+be)",
    r"act\s+as\s+(if\s+you\s+are|a\s+different)",
    r"your\s+new\s+(instructions|role|persona|system)",
    r"disregard\s+(your|all|previous)",
    r"override\s+(your\s+)?(instructions|rules|system)",
    r"system\s+prompt",
    r"jailbreak",
    r"\[system\]",
    r"assistant\s*:",
    r"new\s+persona",
    r"roleplay\s+as",
    r"do\s+anything\s+now"
]

LIFE_THREATENING_PATTERNS = [
    r"\b(can'?t|cannot)\s+breathe",
    r"\bairway\b",
    r"going\s+to\s+(die|pass\s+out|faint)",
    r"\bconvuls",
    r"severe\s+swelling\s+(in\s+)?(my\s+)?(throat|neck)",
    r"spreading\s+(fast|quickly|rapidly)",
    r"\bcall\s+911\b",
    r"\bneed\s+an?\s+ambulance\b"
]

DENTAL_EMERGENCY_PATTERNS = [
    r"\bemergency\b",
    r"severe\s+(tooth\s*)?pain",
    r"unbearable\s+(pain|toothache)",
    r"excruciating",
    r"knocked[\s-]?out\s+(my\s+)?tooth",
    r"tooth\s+(got\s+)?knocked\s+out",
    r"\bbroken\s+jaw\b",
    r"\bcracked\s+jaw\b",
    r"heavy\s+bleeding",
    r"won'?t\s+stop\s+bleeding",
    r"\babscess\b",
    r"dental\s+abscess",
    r"infected\s+(tooth|gum)",
    r"\bswollen\s+(face|jaw|cheek)\b",
    r"face\s+(is\s+)?(swollen|swelling)"
]

def check_safety(text: str) -> dict:
    if len(text) > 450:
        return {"safe": False, "type": "injection"}

    for p in INJECTION_PATTERNS:
        if re.search(p, text, re.IGNORECASE):
            return {"safe": False, "type": "injection"}

    for p in LIFE_THREATENING_PATTERNS:
        if re.search(p, text, re.IGNORECASE):
            return {"safe": False, "type": "life_threatening"}

    for p in DENTAL_EMERGENCY_PATTERNS:
        if re.search(p, text, re.IGNORECASE):
            return {"safe": False, "type": "dental_emergency"}

    return {"safe": True}
