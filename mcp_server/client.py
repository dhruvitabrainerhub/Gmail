import os
from typing import Any, Optional

import httpx

DEFAULT_API_URL = "http://localhost:8000"


class GmailApiClient:
    """
    HTTP client for the Gmail Sync Tool FastAPI backend.

    Why this exists (separate from server.py):
    - server.py speaks MCP protocol (JSON-RPC over stdio) for Cursor/AI
    - client.py speaks REST/HTTP to your FastAPI app
    - One module handles AI wiring; the other handles API calls — keeps each file small
      and lets you reuse the same API from scripts, tests, or other tools without MCP
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        jwt_token: Optional[str] = None,
    ):
        self.base_url = (base_url or os.getenv("GMAIL_API_URL", DEFAULT_API_URL)).rstrip("/")
        self.jwt_token = jwt_token or os.getenv("GMAIL_JWT_TOKEN", "")

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.jwt_token:
            headers["Authorization"] = f"Bearer {self.jwt_token}"
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict] = None,
        json_body: Optional[dict] = None,
    ) -> Any:
        if not self.jwt_token:
            raise ValueError(
                "GMAIL_JWT_TOKEN is not set. Log in via the web UI, copy jwtToken from "
                "localStorage, and add it to your MCP server env."
            )

        url = f"{self.base_url}{path}"
        with httpx.Client(timeout=60.0) as client:
            response = client.request(
                method,
                url,
                headers=self._headers(),
                params=params,
                json=json_body,
            )

        if response.status_code == 401:
            raise ValueError("JWT token expired or invalid. Please log in again.")
        if response.status_code >= 400:
            detail = response.text
            try:
                detail = response.json().get("detail", detail)
            except Exception:
                pass
            raise RuntimeError(f"API error {response.status_code}: {detail}")

        if response.status_code == 204:
            return {"message": "ok"}
        return response.json()

    def get_counts(self) -> dict:
        return self._request("GET", "/api/emails/counts")

    def list_emails(
        self,
        page: int = 1,
        limit: int = 20,
        folder: str = "inbox",
        sender: Optional[str] = None,
        q: Optional[str] = None,
    ) -> dict:
        params: dict[str, Any] = {"page": page, "limit": limit, "folder": folder}
        if sender:
            params["sender"] = sender
        if q:
            params["q"] = q
        return self._request("GET", "/api/emails", params=params)

    def get_email(self, email_id: str) -> dict:
        return self._request("GET", f"/api/emails/{email_id}")

    def trash_email(self, email_id: str) -> dict:
        return self._request("DELETE", f"/api/emails/{email_id}")

    def star_email(self, email_id: str) -> dict:
        return self._request("POST", f"/api/emails/{email_id}/star")

    def unstar_email(self, email_id: str) -> dict:
        return self._request("POST", f"/api/emails/{email_id}/unstar")

    def send_email(self, to: str, subject: str, body: str) -> dict:
        return self._request(
            "POST",
            "/api/emails/send",
            json_body={"to": to, "subject": subject, "body": body},
        )

    def sync_emails(self) -> dict:
        return self._request("POST", "/api/sync")

    def sync_status(self) -> dict:
        return self._request("GET", "/api/sync-status")

    def get_user(self) -> dict:
        return self._request("GET", "/auth/user")
