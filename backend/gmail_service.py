import base64
import os
from email.mime.text import MIMEText

from googleapiclient.discovery import build
from google.auth.transport.requests import Request

# Gmail system label IDs used for folder filtering and counts
LABEL_INBOX = "INBOX"
LABEL_STARRED = "STARRED"
LABEL_SENT = "SENT"
LABEL_DRAFT = "DRAFT"
LABEL_SPAM = "SPAM"
LABEL_TRASH = "TRASH"
LABEL_UNREAD = "UNREAD"

FOLDER_QUERIES = {
    "inbox": "in:inbox",
    "starred": "is:starred",
    "sent": "in:sent",
    "drafts": "in:drafts",
    "spam": "in:spam",
    "trash": "in:trash",
}


def _header_value(headers: list, name: str) -> str:
    """Return first header value matching name (case-insensitive)."""
    name_lower = name.lower()
    for h in headers:
        if h.get("name", "").lower() == name_lower:
            return h.get("value", "") or ""
    return ""


def email_matches_folder(labels: list, folder: str) -> bool:
    """Return True if Gmail labelIds belong in the requested folder."""
    if not labels:
        labels = []
    if folder == "inbox":
        return LABEL_INBOX in labels and LABEL_TRASH not in labels and LABEL_SPAM not in labels
    if folder == "starred":
        return LABEL_STARRED in labels
    if folder == "sent":
        return LABEL_SENT in labels
    if folder == "drafts":
        return LABEL_DRAFT in labels
    if folder == "spam":
        return LABEL_SPAM in labels
    if folder == "trash":
        return LABEL_TRASH in labels
    return True


class GmailService:
    def __init__(self, credentials_json):
        """Initialize Gmail service with credentials"""
        self.service = build("gmail", "v1", credentials=credentials_json)

    def get_profile(self):
        try:
            return self.service.users().getProfile(userId="me").execute()
        except Exception as e:
            print(f"Error getting profile: {e}")
            return None

    def list_emails(self, max_results=10, page_token=None, query=""):
        try:
            return self.service.users().messages().list(
                userId="me",
                maxResults=max_results,
                pageToken=page_token,
                q=query,
            ).execute()
        except Exception as e:
            print(f"Error listing emails: {e}")
            return {"messages": [], "nextPageToken": None}

    def list_all_emails(self, query="", max_per_page=500, max_total=None):
        """Fetch all message IDs matching query, paginating with pageToken."""
        if max_total is None:
            max_total = int(os.getenv("SYNC_MAX_MESSAGES", "10000"))

        all_messages = []
        page_token = None

        while len(all_messages) < max_total:
            batch_size = min(max_per_page, max_total - len(all_messages))
            results = self.list_emails(
                max_results=batch_size,
                page_token=page_token,
                query=query,
            )
            messages = results.get("messages", [])
            if not messages:
                break

            all_messages.extend(messages)
            page_token = results.get("nextPageToken")
            if not page_token:
                break

        return all_messages

    def get_message(self, message_id):
        try:
            return self.service.users().messages().get(
                userId="me", id=message_id, format="full"
            ).execute()
        except Exception as e:
            print(f"Error getting message: {e}")
            return None

    def get_label_counts(self) -> dict:
        """Exact Gmail label counts (total + unread where applicable)."""
        try:
            result = self.service.users().labels().list(userId="me").execute()
            labels = {lb["id"]: lb for lb in result.get("labels", [])}
            counts = {}
            mapping = {
                "inbox": LABEL_INBOX,
                "starred": LABEL_STARRED,
                "sent": LABEL_SENT,
                "drafts": LABEL_DRAFT,
                "spam": LABEL_SPAM,
                "trash": LABEL_TRASH,
            }
            for folder, label_id in mapping.items():
                lb = labels.get(label_id, {})
                counts[folder] = {
                    "total": lb.get("messagesTotal", 0),
                    "unread": lb.get("messagesUnread", 0),
                }
            return counts
        except Exception as e:
            print(f"Error getting label counts: {e}")
            return {
                k: {"total": 0, "unread": 0}
                for k in ("inbox", "starred", "sent", "drafts", "spam", "trash")
            }

    def trash_message(self, message_id: str) -> dict:
        """Move message to Trash (Gmail bin)."""
        return self.service.users().messages().modify(
            userId="me",
            id=message_id,
            body={"addLabelIds": [LABEL_TRASH], "removeLabelIds": [LABEL_INBOX]},
        ).execute()

    def star_message(self, message_id: str) -> dict:
        return self.service.users().messages().modify(
            userId="me",
            id=message_id,
            body={"addLabelIds": [LABEL_STARRED]},
        ).execute()

    def unstar_message(self, message_id: str) -> dict:
        return self.service.users().messages().modify(
            userId="me",
            id=message_id,
            body={"removeLabelIds": [LABEL_STARRED]},
        ).execute()

    def send_message(self, to: str, subject: str, body: str) -> dict:
        """Send a new email."""
        message = MIMEText(body)
        message["to"] = to
        message["subject"] = subject
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
        return self.service.users().messages().send(
            userId="me", body={"raw": raw}
        ).execute()

    def _decode_part_data(self, data: str) -> str:
        if not data:
            return ""
        try:
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
        except Exception:
            return ""

    def _extract_content_from_payload(self, payload: dict):
        """
        Recursively walk MIME parts (multipart/alternative, nested, etc.).
        Gmail newsletters often hide text/html inside nested parts — top-level-only
        parsing misses HTML and leaves messy plain-text with raw URLs.
        """
        plain_parts = []
        html_parts = []
        attachments = []

        def walk(part: dict):
            if part.get("parts"):
                for child in part["parts"]:
                    walk(child)
                return

            mime = part.get("mimeType", "")
            data = part.get("body", {}).get("data", "")
            if mime == "text/plain" and data:
                plain_parts.append(self._decode_part_data(data))
            elif mime == "text/html" and data:
                html_parts.append(self._decode_part_data(data))
            elif part.get("filename"):
                attachments.append({
                    "id": part.get("partId"),
                    "filename": part.get("filename"),
                    "mimeType": part.get("mimeType"),
                    "size": part.get("body", {}).get("size") or part.get("size", 0),
                })

        walk(payload)

        body = max(plain_parts, key=len) if plain_parts else ""
        html_body = max(html_parts, key=len) if html_parts else ""

        if not body and not html_body:
            data = payload.get("body", {}).get("data", "")
            if data:
                mime = payload.get("mimeType", "")
                decoded = self._decode_part_data(data)
                if mime == "text/html":
                    html_body = decoded
                else:
                    body = decoded

        return body, html_body, attachments

    def parse_message(self, message):
        try:
            headers = message["payload"]["headers"]
            subject = _header_value(headers, "Subject") or "No Subject"
            sender = _header_value(headers, "From") or "Unknown"
            to = _header_value(headers, "To")
            if not to:
                to = _header_value(headers, "Delivered-To")
            date = _header_value(headers, "Date")

            body, html_body, attachments = self._extract_content_from_payload(
                message["payload"]
            )

            labels = message.get("labelIds", [])

            return {
                "id": message["id"],
                "subject": subject,
                "sender": sender,
                "to": to,
                "date": date,
                "body": body,
                "html_body": html_body,
                "attachments": attachments,
                "labels": labels,
                "is_read": LABEL_UNREAD not in labels,
                "is_starred": LABEL_STARRED in labels,
                "in_trash": LABEL_TRASH in labels,
                "is_spam": LABEL_SPAM in labels,
                "is_draft": LABEL_DRAFT in labels,
                "is_sent": LABEL_SENT in labels,
            }
        except Exception as e:
            print(f"Error parsing message: {e}")
            return None
