from fastapi import APIRouter, HTTPException, Depends
from backend.firestore_db import get_users_collection, get_user_emails_collection
from backend.gmail_auth import get_gmail_service_for_user
from backend.gmail_service import FOLDER_QUERIES
from backend.config import settings
from backend.jwt_utils import get_current_user
from datetime import datetime
from email.utils import parsedate_to_datetime

router = APIRouter(prefix="/api", tags=["sync"])


def _save_parsed_email(emails_ref, message_id: str, parsed: dict, gmail_service):
    attachments = parsed.pop("attachments", [])
    parsed["updated_at"] = datetime.utcnow()

    try:
        parsed["date"] = parsedate_to_datetime(parsed["date"])
    except Exception:
        parsed["date"] = datetime.utcnow()

    emails_ref.document(message_id).set(parsed, merge=True)

    if attachments:
        attachment_ref = emails_ref.document(message_id).collection("attachments")
        for attachment in attachments:
            attachment["created_at"] = datetime.utcnow()
            att_id = attachment.get("id") or attachment.get("filename", "file")
            attachment_ref.document(str(att_id)).set(attachment, merge=True)


@router.post("/sync")
async def sync_emails(current_user: dict = Depends(get_current_user)):
    """Sync emails from all Gmail folders into Firestore."""
    user_id = current_user["user_id"]
    users_ref = get_users_collection()

    try:
        gmail_service = get_gmail_service_for_user(user_id)
        users_ref.document(user_id).update({"sync_status": "syncing"})

        emails_ref = get_user_emails_collection(user_id)
        seen_ids = set()
        sync_count = 0
        total_fetched = 0

        for folder, query in FOLDER_QUERIES.items():
            messages = gmail_service.list_all_emails(
                query=query,
                max_per_page=500,
                max_total=settings.SYNC_MAX_MESSAGES,
            )
            total_fetched += len(messages)

            for msg in messages:
                message_id = msg["id"]
                if message_id in seen_ids:
                    continue
                seen_ids.add(message_id)

                full_message = gmail_service.get_message(message_id)
                if not full_message:
                    continue

                parsed = gmail_service.parse_message(full_message)
                if not parsed:
                    continue

                existed = emails_ref.document(message_id).get().exists
                _save_parsed_email(emails_ref, message_id, parsed, gmail_service)
                if not existed:
                    sync_count += 1

        users_ref.document(user_id).update({
            "sync_status": "completed",
            "last_synced_at": datetime.utcnow(),
        })

        return {
            "message": "Sync completed",
            "synced_count": sync_count,
            "updated_count": len(seen_ids),
            "total_fetched": total_fetched,
            "user_id": user_id,
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"Sync error: {e}")
        try:
            users_ref.document(user_id).update({"sync_status": "failed"})
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sync-status")
async def get_sync_status(current_user: dict = Depends(get_current_user)):
    try:
        user_id = current_user["user_id"]
        user_doc = get_users_collection().document(user_id).get()

        if not user_doc.exists:
            raise HTTPException(status_code=404, detail="User not found")

        data = user_doc.to_dict()
        return {
            "sync_status": data.get("sync_status"),
            "last_synced_at": data.get("last_synced_at"),
            "email": data.get("email"),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
