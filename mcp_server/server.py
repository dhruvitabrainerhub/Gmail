"""
MCP server exposing Gmail Sync Tool API to AI assistants.

Run (Cursor / stdio):
  python -m mcp_server

Run (Claude.ai + ngrok / HTTP):
  MCP_TRANSPORT=streamable-http MCP_PORT=8001 MCP_ALLOW_REMOTE=1 python -m mcp_server
"""

import os
import sys
from typing import Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings 

from mcp_server.client import GmailApiClient

#transport layer
MCP_TRANSPORT = os.getenv("MCP_TRANSPORT", "stdio")
MCP_HOST = os.getenv("MCP_HOST", "0.0.0.0" if os.getenv("MCP_ALLOW_REMOTE") else "127.0.0.1")
MCP_PORT = int(os.getenv("MCP_PORT", "8001"))


def _transport_security() -> TransportSecuritySettings | None:
    """Allow ngrok / Claude remote hosts when MCP_ALLOW_REMOTE=1."""
    if os.getenv("MCP_ALLOW_REMOTE", "").lower() not in ("1", "true", "yes"):
        return None

    extra = [h.strip() for h in os.getenv("MCP_ALLOWED_HOSTS", "").split(",") if h.strip()]
    if not extra:
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)

    allowed_hosts: list[str] = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    for host in extra:
        allowed_hosts.append(host)
        if ":*" not in host and ":" not in host:
            allowed_hosts.append(f"{host}:*")

    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
    )

#Data Layer
mcp = FastMCP(
    "gmail-sync",
    instructions=(
        "Gmail tools: list/search by folder (inbox, starred, sent, drafts, spam, trash), "
        "get_email_details, trash_email (moves to bin), star_email, unstar_email, "
        "send_email, get_folder_counts, sync_emails."
    ),
    host=MCP_HOST,
    port=MCP_PORT,
    transport_security=_transport_security(),
)

_client: Optional[GmailApiClient] = None


def get_client() -> GmailApiClient:
    global _client
    if _client is None:
        _client = GmailApiClient()
    return _client


def _format_email_line(e: dict) -> str:
    star = "★" if e.get("is_starred") else "☆"
    read = "read" if e.get("is_read") else "unread"
    return (
        f"- [{e.get('id')}] {star} {e.get('sender', '?')} | "
        f"{e.get('subject', '(no subject)')} ({read})"
    )

# Tools Layer
@mcp.tool()
def get_folder_counts() -> str:
    """Get exact Gmail counts per folder (inbox, starred, sent, drafts, spam, trash) with unread where applicable."""
    data = get_client().get_counts().get("counts", {})
    lines = []
    for folder in ("inbox", "starred", "sent", "drafts", "spam", "trash"):
        c = data.get(folder, {})
        unread = c.get("unread", 0)
        total = c.get("total", 0)
        if folder == "inbox" and unread:
            lines.append(f"{folder}: {unread} unread / {total} total")
        else:
            lines.append(f"{folder}: {total}")
    return "Folder counts (from Gmail):\n" + "\n".join(lines)


@mcp.tool()
def list_emails(folder: str = "inbox", page: int = 1, limit: int = 20, sender: str = "") -> str:
    """
    List emails in a folder: inbox, starred, sent, drafts, spam, or trash.

    Args:
        folder: inbox | starred | sent | drafts | spam | trash
        page: Page number
        limit: Per page (max 50)
        sender: Optional sender filter
    """
    data = get_client().list_emails(
        page=page,
        limit=min(limit, 100),
        folder=folder,
        sender=sender or None,
    )
    lines = [_format_email_line(e) for e in data.get("emails", [])]
    header = (
        f"[{data.get('folder')}] Page {data.get('page')}/{data.get('pages')} "
        f"— {data.get('total')} in this folder\n"
    )
    return header + ("\n".join(lines) if lines else "No emails. Try sync_emails or another folder.")


@mcp.tool()
def search_emails(query: str, folder: str = "inbox", page: int = 1, limit: int = 20) -> str:
    """Search emails by keyword within a folder."""
    data = get_client().list_emails(
        page=page, limit=min(limit, 100), folder=folder, q=query
    )
    lines = [_format_email_line(e) for e in data.get("emails", [])]
    header = f"Search '{query}' in {folder}: {data.get('total')} matches\n"
    return header + ("\n".join(lines) if lines else "No matches.")


@mcp.tool()
def get_email_details(email_id: str) -> str:
    """Get full email body, labels, and attachments."""
    e = get_client().get_email(email_id)
    attachments = e.get("attachments") or []
    att_text = ""
    if attachments:
        att_text = "\nAttachments:\n" + "\n".join(
            f"  - {a.get('filename')} ({a.get('size', 0)} bytes)" for a in attachments
        )
    body = e.get("body") or e.get("html_body") or "(empty body)"
    return (
        f"Subject: {e.get('subject')}\n"
        f"From: {e.get('sender')}\n"
        f"To: {e.get('to', '')}\n"
        f"Date: {e.get('date')}\n"
        f"Starred: {e.get('is_starred')}\n"
        f"In trash: {e.get('in_trash')}\n"
        f"Labels: {', '.join(e.get('labels', []))}\n"
        f"{att_text}\n\n--- Body ---\n{body[:8000]}"
    )


@mcp.tool()
def trash_email(email_id: str) -> str:
    """Move email to Trash/Bin in Gmail (not permanent delete)."""
    result = get_client().trash_email(email_id)
    return f"Moved to trash: {result.get('id')} — {result.get('message')}"


@mcp.tool()
def star_email(email_id: str) -> str:
    """Star an email."""
    get_client().star_email(email_id)
    return f"Starred email {email_id}"


@mcp.tool()
def unstar_email(email_id: str) -> str:
    """Remove star from an email."""
    get_client().unstar_email(email_id)
    return f"Unstarred email {email_id}"


@mcp.tool()
def send_email(to: str, subject: str, body: str) -> str:
    """
    Send a new email via Gmail.

    Args:
        to: Recipient email address
        subject: Email subject
        body: Plain text body
    """
    result = get_client().send_email(to, subject, body)
    return f"Sent. Message ID: {result.get('id')} — {result.get('message')}"


@mcp.tool()
def sync_emails() -> str:
    """Sync all folders (inbox, sent, drafts, spam, trash, starred) from Gmail."""
    result = get_client().sync_emails()
    return (
        f"Sync done. {result.get('synced_count', 0)} new, "
        f"{result.get('updated_count', 0)} total processed."
    )


@mcp.tool()
def get_sync_status() -> str:
    """Get sync status for the logged-in user."""
    s = get_client().sync_status()
    return (
        f"Email: {s.get('email')}\n"
        f"Status: {s.get('sync_status')}\n"
        f"Last synced: {s.get('last_synced_at')}"
    )


@mcp.tool()
def get_current_user() -> str:
    """Get authenticated user profile."""
    u = get_client().get_user()
    user_id = u.get("google_id") or u.get("user_id", "")
    return (
        f"User ID: {user_id}\n"
        f"Email: {u.get('email')}\n"
        f"Sync status: {u.get('sync_status')}"
    )


def main() -> None:
    transport: Literal["stdio", "sse", "streamable-http"] = MCP_TRANSPORT  # type: ignore[assignment]
    if len(sys.argv) > 1:
        arg = sys.argv[1].lower()
        if arg in ("stdio", "sse", "streamable-http"):
            transport = arg  # type: ignore[assignment]

    if transport in ("sse", "streamable-http"):
        print(
            f"Starting MCP HTTP server ({transport}) on http://{MCP_HOST}:{MCP_PORT}",
            file=sys.stderr,
        )
        if transport == "streamable-http":
            print(
                f"  Claude/ngrok URL: https://<your-ngrok-host>/mcp",
                file=sys.stderr,
            )
        else:
            print(
                f"  Claude/ngrok URL: https://<your-ngrok-host>/",
                file=sys.stderr,
            )
        if not os.getenv("GMAIL_JWT_TOKEN"):
            print(
                "  Warning: GMAIL_JWT_TOKEN is not set — tools will fail until you export it.",
                file=sys.stderr,
            )

    mcp.run(transport=transport)


if __name__ == "__main__":
    main()
