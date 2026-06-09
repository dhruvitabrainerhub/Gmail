from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel
from backend.firestore_db import get_user_emails_collection
from backend.jwt_utils import get_current_user
from backend.gmail_auth import get_gmail_service_for_user
from backend.gmail_service import email_matches_folder

router = APIRouter(prefix="/api", tags=["emails"])

VALID_FOLDERS = ("inbox", "starred", "sent", "drafts", "spam", "trash")


class SendEmailRequest(BaseModel):
    to: str
    subject: str
    body: str


def _matches_search(email_data: dict, query: str, folder: str = "inbox") -> bool:
    q = query.lower()
    fields = [
        email_data.get("subject", ""),
        email_data.get("sender", ""),
        email_data.get("body", ""),
    ]
    if folder == "sent":
        fields.append(email_data.get("to", ""))
    return any(q in str(field).lower() for field in fields)


def _update_firestore_labels(email_ref, labels: list):
    email_ref.update({
        "labels": labels,
        "is_starred": "STARRED" in labels,
        "in_trash": "TRASH" in labels,
        "is_spam": "SPAM" in labels,
        "is_draft": "DRAFT" in labels,
        "is_sent": "SENT" in labels,
        "is_read": "UNREAD" not in labels,
    })


@router.get("/emails/counts")
async def get_email_counts(current_user: dict = Depends(get_current_user)):
    """Exact Gmail folder counts (total + unread) from Gmail API labels."""
    try:
        gmail = get_gmail_service_for_user(current_user["user_id"])
        return {"counts": gmail.get_label_counts()}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/emails")
async def list_emails(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
    folder: str = Query("inbox", description="inbox|starred|sent|drafts|spam|trash"),
    sender: str = Query(None),
    q: str = Query(None, description="Search subject, sender, or body"),
    current_user: dict = Depends(get_current_user),
):
    """List synced emails filtered by folder with pagination."""
    try:
        if folder not in VALID_FOLDERS:
            raise HTTPException(status_code=400, detail=f"Invalid folder. Use: {VALID_FOLDERS}")

        user_id = current_user["user_id"]
        emails_ref = get_user_emails_collection(user_id)
        query = emails_ref.order_by("date", direction="DESCENDING")

        if sender:
            query = query.where("sender", ">=", sender).where("sender", "<", sender + "~")

        all_emails = []
        for doc in query.stream():
            email_data = doc.to_dict()
            email_data["id"] = doc.id
            labels = email_data.get("labels", [])
            if not email_matches_folder(labels, folder):
                continue
            if q and not _matches_search(email_data, q, folder):
                continue
            all_emails.append(email_data)

        total = len(all_emails)
        offset = (page - 1) * limit
        emails = all_emails[offset : offset + limit]

        return {
            "emails": emails,
            "folder": folder,
            "page": page,
            "limit": limit,
            "total": total,
            "pages": (total + limit - 1) // limit if total else 0,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/emails/send")
async def send_email(payload: SendEmailRequest, current_user: dict = Depends(get_current_user)):
    """Send a new email via Gmail."""
    try:
        user_id = current_user["user_id"]
        gmail = get_gmail_service_for_user(user_id)
        result = gmail.send_message(payload.to, payload.subject, payload.body)
        return {
            "message": "Email sent",
            "id": result.get("id"),
            "threadId": result.get("threadId"),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/emails/{email_id}")
async def get_email(email_id: str, current_user: dict = Depends(get_current_user)):
    try:
        user_id = current_user["user_id"]
        email_ref = get_user_emails_collection(user_id).document(email_id)
        email_data = email_ref.get()

        if not email_data.exists:
            raise HTTPException(status_code=404, detail="Email not found")

        email = email_data.to_dict()
        email["id"] = email_data.id

        attachments_ref = email_ref.collection("attachments")
        attachments = []
        for doc in attachments_ref.stream():
            attachment = doc.to_dict()
            attachment["id"] = doc.id
            attachments.append(attachment)

        email["attachments"] = attachments
        return email
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/emails/{email_id}")
async def trash_email(email_id: str, current_user: dict = Depends(get_current_user)):
    """Move email to Trash/Bin in Gmail (not permanent delete)."""
    try:
        user_id = current_user["user_id"]
        gmail = get_gmail_service_for_user(user_id)
        result = gmail.trash_message(email_id)

        email_ref = get_user_emails_collection(user_id).document(email_id)
        if email_ref.get().exists:
            labels = result.get("labelIds", [])
            _update_firestore_labels(email_ref, labels)

        return {"message": "Email moved to trash", "id": email_id, "labels": result.get("labelIds", [])}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/emails/{email_id}/star")
async def star_email(email_id: str, current_user: dict = Depends(get_current_user)):
    try:
        user_id = current_user["user_id"]
        gmail = get_gmail_service_for_user(user_id)
        result = gmail.star_message(email_id)
        email_ref = get_user_emails_collection(user_id).document(email_id)
        if email_ref.get().exists:
            _update_firestore_labels(email_ref, result.get("labelIds", []))
        return {"message": "Email starred", "id": email_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/emails/{email_id}/unstar")
async def unstar_email(email_id: str, current_user: dict = Depends(get_current_user)):
    try:
        user_id = current_user["user_id"]
        gmail = get_gmail_service_for_user(user_id)
        result = gmail.unstar_message(email_id)
        email_ref = get_user_emails_collection(user_id).document(email_id)
        if email_ref.get().exists:
            _update_firestore_labels(email_ref, result.get("labelIds", []))
        return {"message": "Email unstarred", "id": email_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
