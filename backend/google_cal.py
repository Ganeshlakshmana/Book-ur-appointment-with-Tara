import os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

def get_calendar_client(refresh_token: str = None):
    token = refresh_token or os.getenv("GOOGLE_REFRESH_TOKEN")
    if not token:
        raise ValueError("No Google refresh token available")
    
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    
    creds = Credentials(
        token=None,
        refresh_token=token,
        client_id=client_id,
        client_secret=client_secret,
        token_uri="https://oauth2.googleapis.com/token"
    )
    
    return build("calendar", "v3", credentials=creds)

def get_calendar_id() -> str:
    return os.getenv("GOOGLE_CALENDAR_ID", "primary")
