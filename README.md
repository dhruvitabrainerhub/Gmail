# Gmail Sync Tool

A web-based tool to sync your Gmail emails to a Firestore database with a beautiful HTML/CSS interface.

**Student guide:** See [PROJECT_STUDENT_GUIDE.txt](./PROJECT_STUDENT_GUIDE.txt) for a full explanation of architecture, backend code, data flows, MCP, and how to run the project.

## Features

- ✅ OAuth2 authentication with Google
- ✅ Sync full Gmail data (emails, attachments, labels)
- ✅ View synced emails with filtering
- ✅ Email detail view with full content
- ✅ Pagination support
- ✅ Firestore NoSQL database
- ✅ Responsive HTML/CSS interface

## Prerequisites

- Python 3.8+
- Firebase Project with Firestore enabled
- Google Cloud Project with Gmail API enabled
- Service Account JSON key from Firebase

## Setup Instructions

### 1. Create Google Cloud Project and Enable APIs

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project
3. Enable **Gmail API** and **Google+ API**
4. Create OAuth 2.0 credentials:
   - Type: Web application
   - Authorized redirect URIs: `http://localhost:8000/auth/gmail/callback`
   - Copy the Client ID and Client Secret

### 2. Set up Firebase Project

1. Go to [Firebase Console](https://console.firebase.google.com/)
2. Create a new project (or use existing)
3. Enable Firestore Database
4. Create a service account:
   - Settings → Service Accounts
   - Generate new private key (JSON)
   - Save as `service-account.json` in project root

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Copy `.env.example` to `.env` and fill in values:

```bash
cp .env.example .env
```

Edit `.env`:
```
GOOGLE_CLIENT_ID=your_client_id_here
GOOGLE_CLIENT_SECRET=your_client_secret_here
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/gmail/callback
FIREBASE_PROJECT_ID=your_firebase_project_id
FIREBASE_CREDENTIALS_PATH=./service-account.json
FIRESTORE_DATABASE_ID=(default)
SECRET_KEY=your_secret_key_here
APP_ENV=development
```

### 5. Run the Application

```bash
python -m uvicorn backend.main:app --reload
```

Open browser: `http://localhost:8000`

## MCP Server (AI Integration)

An MCP server lets Cursor and other AI assistants read and manage your synced inbox.

See **[MCP_SETUP.md](./MCP_SETUP.md)** for configuration. Quick start:

1. Run the backend and log in via the web UI
2. Copy your JWT from browser DevTools → Application → localStorage → `jwtToken`
3. Add the `gmail-sync` server from `.cursor/mcp.json` and paste your token

**MCP tools:** `list_emails`, `search_emails`, `get_email_details`, `sync_emails`, `get_sync_status`, `delete_email`, `get_current_user`

## Project Structure

```
gmail-tool/
├── backend/
│   ├── main.py              # FastAPI app entry point
│   ├── config.py            # Configuration settings
│   ├── firestore_db.py      # Firestore initialization
│   ├── gmail_service.py     # Gmail API wrapper
│   └── routes/
│       ├── auth.py          # OAuth2 authentication
│       ├── emails.py        # Email CRUD endpoints
│       └── sync.py          # Gmail sync logic
├── frontend/
│   ├── index.html           # Gmail-style UI
│   ├── styles.css           # Styling
│   └── script.js            # Frontend logic
├── mcp_server/
│   ├── server.py            # MCP tools for AI
│   └── client.py            # API HTTP client
├── requirements.txt         # Python dependencies
├── MCP_SETUP.md             # MCP configuration guide
├── .cursor/mcp.json         # Cursor MCP config template
└── README.md
```

## API Endpoints

### Authentication
- `POST /auth/register` - Create account (email, password, optional username) — returns JWT; UI then opens Google OAuth
- `POST /auth/login` - Sign in (email, password) — returns JWT
- `GET /auth/gmail/connect` - Start Gmail OAuth in browser (JWT required) — returns `{ url }`
- `GET /auth/gmail/callback` - Google redirect after authorization (browser only; do not test in Swagger)
- `POST /auth/gmail/connect` - Manual token paste for login users without browser OAuth (JWT required)
- `GET /auth/gmail/status` - Check if Gmail is linked (JWT)
- `GET /auth/user` - Current user profile (JWT)

**Google Cloud redirect URI:** `http://localhost:8000/auth/gmail/callback`

### Emails
- `GET /api/emails` - List emails (Requires JWT Bearer Token; query: page, limit, sender, q)
- `GET /api/emails/{email_id}` - Get single email (Requires JWT Bearer Token)
- `DELETE /api/emails/{email_id}` - Delete email (Requires JWT Bearer Token)

### Sync
- `POST /api/sync` - Trigger manual sync (Requires JWT Bearer Token)
- `GET /api/sync-status` - Get sync status (Requires JWT Bearer Token)

## Usage

1. **Register** with email and password → browser opens **Google authorization** → approve Gmail → inbox opens
2. **Sign in** (unchanged): if Gmail already linked, inbox opens; if not, use the Connect Gmail page (token paste)
3. Click **Sync Emails** to load emails from Gmail into Firestore
4. Click any email to view full details
5. Use filters to search emails by sender
6. **Sent folder** shows `To: recipient` (like Gmail). If **To** is empty, click **Sync** again so older messages get the `to` field from Gmail headers.

## Database Schema (Firestore)

```
app_users/{user_id}
  ├── email, username, password_hash (scrypt)
  ├── created_at, last_synced_at, sync_status
  └── gmail (after Connect Gmail)
        ├── google_id, gmail_email
        ├── access_token, refresh_token, token_expires_at

app_users/{user_id}/emails/{gmail_id}
  ├── subject
  ├── sender
  ├── to
  ├── body
  ├── html_body
  ├── date
  ├── labels
  ├── is_read
  ├── has_attachments
  └── attachments/{id}
       ├── filename
       ├── mimeType
       ├── size
       └── created_at
```

## Troubleshooting

### "Client ID not found" error
- Verify `.env` file is in project root
- Check GOOGLE_CLIENT_ID is correct

### "Firebase credentials not found" error
- Verify `service-account.json` exists in project root
- Check FIREBASE_CREDENTIALS_PATH in `.env`
- `FIREBASE_PROJECT_ID` in `.env` must match `project_id` inside `service-account.json`

### "database default does not exist" / Firestore 404 error
- Your Firebase project needs a Firestore database created (one-time in console)
- Open [Firebase Console](https://console.firebase.google.com) → your project → **Build → Firestore Database** → Create database
- Use `FIRESTORE_DATABASE_ID=(default)` in `.env` (standard default database name)

### Gmail OAuth / redirect errors
- Google Cloud OAuth client must include: `http://localhost:8000/auth/gmail/callback`
- Do not paste OAuth `code` into Swagger — codes are single-use
- After **login** without Gmail linked, use Connect Gmail page or `GET /auth/gmail/connect` with JWT
- Clear browser cookies if changing URLs

### No emails showing
- Click "Sync Emails" button to fetch from Gmail
- Check browser console for errors (F12)
- Verify Firestore rules allow write access

## Security Notes

- Never commit `.env` file or `service-account.json`
- Use HTTPS in production
- Set strong SECRET_KEY in production
- Implement Firestore security rules for production
- Consider rate limiting sync endpoint
- HTML email bodies are not sanitized by default

## Production Deployment

For production:

1. Set `APP_ENV=production`
2. Use HTTPS only
3. Enable Firestore security rules
4. Deploy on Cloud Run, Heroku, or similar
5. Use environment variables for all secrets
6. Add rate limiting middleware
7. Enable CORS properly (don't use "*")

## License

MIT
