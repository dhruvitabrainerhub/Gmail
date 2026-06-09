from datetime import datetime, timedelta

import jwt

from backend.config import settings


def create_gmail_oauth_state(user_id: str) -> str:
    payload = {
        "user_id": user_id,
        "purpose": "gmail_link",
        "exp": datetime.utcnow() + timedelta(minutes=10),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def parse_gmail_oauth_state(state: str) -> str:
    try:
        data = jwt.decode(
            state,
            settings.SECRET_KEY,
            algorithms=["HS256"],
        )
    except jwt.ExpiredSignatureError as e:
        raise ValueError("OAuth state expired. Please start Connect Gmail again.") from e
    except jwt.InvalidTokenError as e:
        raise ValueError("Invalid OAuth state.") from e

    if data.get("purpose") != "gmail_link":
        raise ValueError("Invalid OAuth state purpose.")
    user_id = data.get("user_id")
    if not user_id:
        raise ValueError("OAuth state missing user_id.")
    return user_id
