import uuid
from datetime import datetime, timedelta
from urllib.parse import quote

import requests
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from google_auth_oauthlib.flow import Flow
from pydantic import BaseModel, EmailStr, Field

from backend.config import settings
from backend.firestore_db import get_app_users_collection
from backend.gmail_auth import _extract_gmail_data, normalize_user_gmail_fields, user_has_gmail_linked
from backend.jwt_utils import create_jwt_token, get_current_user
from backend.oauth_state import create_gmail_oauth_state, parse_gmail_oauth_state
from backend.password_utils import hash_password, verify_password

FRONTEND_BASE_URL = "http://localhost:8000"

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    username: str = Field(default="", max_length=64)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class GmailConnectRequest(BaseModel):
    access_token: str = Field(min_length=10)
    refresh_token: str = ""
    gmail_email: str = ""


def _public_user_fields(data: dict) -> dict:
    gmail = _extract_gmail_data(data)
    return {
        "user_id": data.get("user_id"),
        "email": data.get("email"),
        "username": data.get("username") or "",
        "gmail_linked": bool(gmail.get("access_token")),
        "gmail_email": gmail.get("gmail_email"),
        "sync_status": data.get("sync_status", "pending"),
        "last_synced_at": data.get("last_synced_at"),
        "created_at": data.get("created_at"),
    }


def _find_user_by_email(email: str):
    users = get_app_users_collection()
    matches = list(users.where("email", "==", email.lower().strip()).limit(1).stream())
    if not matches:
        return None, None
    doc = matches[0]
    return doc.id, doc.to_dict()


def _auth_response(user_id: str, data: dict) -> dict:
    token = create_jwt_token(
        user_id,
        data["email"],
        username=data.get("username") or "",
    )
    body = _public_user_fields({**data, "user_id": user_id})
    body["access_token"] = token
    body["token_type"] = "bearer"
    return body


def _verify_google_access_token(access_token: str) -> dict:
    """Validate access token and return Google userinfo."""
    resp = requests.get(
        "https://www.googleapis.com/oauth2/v3/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=30,
    )
    if resp.status_code != 200:
        raise HTTPException(
            status_code=400,
            detail="Invalid access_token. Get tokens from Google OAuth Playground with Gmail scopes.",
        )
    return resp.json()


def _build_gmail_oauth_flow(state: str | None = None) -> Flow:
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(
            status_code=500,
            detail="GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET must be set in .env",
        )
    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [settings.GOOGLE_REDIRECT_URI],
            }
        },
        scopes=settings.GMAIL_SCOPES,
        state=state,
    )
    flow.redirect_uri = settings.GOOGLE_REDIRECT_URI
    return flow


def _save_gmail_tokens(
    user_id: str,
    access_token: str,
    refresh_token: str = "",
    gmail_email: str = "",
    token_expires_at: datetime | None = None,
) -> dict:
    userinfo = _verify_google_access_token(access_token)
    google_id = userinfo.get("sub", "")
    resolved_email = gmail_email.strip() or userinfo.get("email", "")
    if not google_id:
        raise HTTPException(status_code=400, detail="Could not read Google account id from token.")

    expires = token_expires_at or (datetime.utcnow() + timedelta(seconds=3600))
    gmail_data = {
        "google_id": google_id,
        "gmail_email": resolved_email,
        "access_token": access_token,
        "token_expires_at": expires,
        "linked_at": datetime.utcnow(),
    }
    if refresh_token:
        gmail_data["refresh_token"] = refresh_token

    get_app_users_collection().document(user_id).set(
        {
            "gmail": gmail_data,
            "updated_at": datetime.utcnow(),
            "sync_status": "pending",
        },
        merge=True,
    )
    return gmail_data


def _redirect_frontend(path_query: str = "") -> RedirectResponse:
    return RedirectResponse(url=f"{FRONTEND_BASE_URL}/{path_query}")


@router.post("/register")
async def register(payload: RegisterRequest):
    """Create app user with email + password (password stored hashed)."""
    email = payload.email.lower().strip()
    username = (payload.username or "").strip()

    existing_id, _ = _find_user_by_email(email)
    if existing_id:
        raise HTTPException(status_code=400, detail="Email already registered.")

    user_id = str(uuid.uuid4())
    now = datetime.utcnow()
    user_data = {
        "email": email,
        "username": username,
        "password_hash": hash_password(payload.password),
        "created_at": now,
        "updated_at": now,
        "sync_status": "pending",
        "last_synced_at": None,
        "gmail": {},
    }
    get_app_users_collection().document(user_id).set(user_data)
    return _auth_response(user_id, user_data)


@router.post("/login")
async def login(payload: LoginRequest):
    """Login with email + password; returns JWT for API authorization."""
    email = payload.email.lower().strip()
    user_id, data = _find_user_by_email(email)
    if not user_id or not data:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if not verify_password(payload.password, data.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    return _auth_response(user_id, data)


@router.get("/gmail/connect")
async def gmail_connect_start(current_user: dict = Depends(get_current_user)):
    """Start browser Gmail OAuth; returns Google authorization URL (JWT required)."""
    user_id = current_user["user_id"]
    user_ref = get_app_users_collection().document(user_id)
    if not user_ref.get().exists:
        raise HTTPException(status_code=404, detail="User not found.")

    oauth_state = create_gmail_oauth_state(user_id)
    flow = _build_gmail_oauth_flow(state=oauth_state)
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    return {"url": auth_url, "state": oauth_state}


@router.get("/gmail/callback")
async def gmail_connect_callback(
    code: str | None = Query(None),
    state: str | None = Query(None),
    error: str | None = Query(None),
):
    """Google OAuth redirect handler (browser only — do not test in Swagger)."""
    if error:
        return _redirect_frontend(f"?gmail_error={quote(error)}")
    if not code or not state:
        return _redirect_frontend("?gmail_error=missing_code_or_state")

    try:
        user_id = parse_gmail_oauth_state(state)
        flow = _build_gmail_oauth_flow(state=state)
        flow.fetch_token(code=code)
        credentials = flow.credentials
        if not credentials or not credentials.token:
            return _redirect_frontend("?gmail_error=token_exchange_failed")

        expires_at = None
        if credentials.expiry:
            expires_at = credentials.expiry.replace(tzinfo=None)

        _save_gmail_tokens(
            user_id,
            credentials.token,
            credentials.refresh_token or "",
            token_expires_at=expires_at,
        )
        return _redirect_frontend("?gmail_linked=1")
    except ValueError as e:
        return _redirect_frontend(f"?gmail_error={quote(str(e))}")
    except Exception as e:
        return _redirect_frontend(f"?gmail_error={quote(str(e))}")


@router.post("/gmail/connect")
async def gmail_connect(
    payload: GmailConnectRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Save Gmail OAuth tokens to Firestore for the logged-in user (JWT required).

    Send access_token and refresh_token from Google OAuth Playground or your OAuth flow.
    Does not return a Google authorization URL.
    """
    user_id = current_user["user_id"]
    user_ref = get_app_users_collection().document(user_id)
    if not user_ref.get().exists:
        raise HTTPException(status_code=404, detail="User not found.")

    gmail_data = _save_gmail_tokens(
        user_id,
        payload.access_token.strip(),
        payload.refresh_token.strip(),
        payload.gmail_email,
    )
    return {
        "message": "Gmail connected successfully",
        "gmail_linked": True,
        "gmail_email": gmail_data.get("gmail_email"),
        "google_id": gmail_data.get("google_id"),
    }


@router.get("/user")
async def get_user_profile(current_user: dict = Depends(get_current_user)):
    """Current app user profile (JWT required)."""
    user_id = current_user["user_id"]
    doc = get_app_users_collection().document(user_id).get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="User not found")

    data = normalize_user_gmail_fields(user_id, doc.to_dict())
    data.pop("password_hash", None)
    data.pop("access_token", None)
    data.pop("refresh_token", None)
    if "gmail" in data and isinstance(data["gmail"], dict):
        data["gmail"] = {
            k: v
            for k, v in data["gmail"].items()
            if k not in ("access_token", "refresh_token")
        }
    return _public_user_fields({**data, "user_id": user_id})


@router.get("/gmail/status")
async def gmail_status(current_user: dict = Depends(get_current_user)):
    """Check whether Gmail is linked for the logged-in user."""
    user_id = current_user["user_id"]
    doc = get_app_users_collection().document(user_id).get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="User not found")
    data = normalize_user_gmail_fields(user_id, doc.to_dict())
    gmail = _extract_gmail_data(data)
    return {
        "gmail_linked": user_has_gmail_linked(data),
        "gmail_email": gmail.get("gmail_email"),
    }
