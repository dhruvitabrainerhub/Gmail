from datetime import datetime

from fastapi import HTTPException
from google.oauth2.credentials import Credentials

from backend.config import settings
from backend.firestore_db import get_app_users_collection
from backend.gmail_service import GmailService


def _extract_gmail_data(user_data: dict) -> dict:
    """Support nested gmail.* and legacy top-level OAuth fields."""
    gmail = dict(user_data.get("gmail") or {})
    if not gmail.get("access_token") and user_data.get("access_token"):
        gmail = {
            "google_id": user_data.get("google_id") or gmail.get("google_id"),
            "gmail_email": gmail.get("gmail_email") or user_data.get("email"),
            "access_token": user_data.get("access_token"),
            "refresh_token": user_data.get("refresh_token"),
            "token_expires_at": user_data.get("token_expires_at"),
            "linked_at": gmail.get("linked_at"),
        }
    return gmail


def normalize_user_gmail_fields(user_id: str, user_data: dict) -> dict:
    """Move legacy top-level tokens into gmail map in Firestore."""
    gmail = _extract_gmail_data(user_data)
    if gmail.get("access_token") and not (user_data.get("gmail") or {}).get("access_token"):
        get_app_users_collection().document(user_id).set(
            {
                "gmail": gmail,
                "updated_at": datetime.utcnow(),
            },
            merge=True,
        )
        user_data = {**user_data, "gmail": gmail}
    return user_data


def user_has_gmail_linked(user_data: dict) -> bool:
    gmail = _extract_gmail_data(user_data)
    return bool(gmail.get("access_token"))


def get_gmail_service_for_user(user_id: str) -> GmailService:
    """Build GmailService from Gmail OAuth tokens stored on the app user."""
    user_doc = get_app_users_collection().document(user_id).get()
    if not user_doc.exists:
        raise HTTPException(status_code=404, detail="User not found")

    user_data = normalize_user_gmail_fields(user_id, user_doc.to_dict())
    gmail = _extract_gmail_data(user_data)
    if not gmail.get("access_token"):
        raise HTTPException(
            status_code=400,
            detail="Gmail not connected. Log in, then click Connect Gmail and complete Google authorization.",
        )

    credentials = Credentials(
        token=gmail["access_token"],
        refresh_token=gmail.get("refresh_token"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.GOOGLE_CLIENT_ID or "",
        client_secret=settings.GOOGLE_CLIENT_SECRET or "",
    )
    return GmailService(credentials)
