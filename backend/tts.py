import os
import uuid
import requests
from backend.db_supabase import get_supabase

def generate_speech(text: str) -> str:
    eleven_key = os.getenv("ELEVENLABS_API_KEY")
    eleven_voice_id = os.getenv("ELEVENLABS_VOICE_ID")
    if not eleven_key or not eleven_voice_id:
        raise ValueError("Missing ElevenLabs env vars")
        
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{eleven_voice_id}"
    headers = {
        "xi-api-key": eleven_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg"
    }
    data = {
        "text": text,
        "model_id": "eleven_turbo_v2_5",
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75
        }
    }
    
    res = requests.post(url, json=data, headers=headers)
    if res.status_code != 200:
        raise Exception(f"ElevenLabs failed: {res.status_code} {res.text}")
        
    audio_data = res.content
    filename = f"{uuid.uuid4()}.mp3"
    
    supabase_client = get_supabase()
    if not supabase_client:
        raise ValueError("Supabase client not initialized")
        
    supabase_client.storage.from_("audio").upload(
        path=filename,
        file=audio_data,
        file_options={"content-type": "audio/mpeg", "cache-control": "3600"}
    )
    
    url_res = supabase_client.storage.from_("audio").get_public_url(filename)
    return url_res
