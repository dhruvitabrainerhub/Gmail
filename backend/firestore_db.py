import json
import os

import firebase_admin
from firebase_admin import credentials
from google.cloud import firestore as gc_firestore

from backend.config import settings

_db = None


def _load_credentials_project_id() -> str | None:
    """Read project_id from service-account.json."""
    path = settings.FIREBASE_CREDENTIALS_PATH
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get("project_id")
    except Exception:
        return None


def _resolve_project_id() -> str:
    """Use .env project id if set; otherwise read from service account JSON."""
    cred_project = _load_credentials_project_id()
    env_project = settings.FIREBASE_PROJECT_ID

    if env_project and cred_project and env_project != cred_project:
        print(
            f"⚠️  FIREBASE_PROJECT_ID in .env ({env_project}) does not match "
            f"service-account.json ({cred_project}). Using {cred_project}."
        )
    return cred_project or env_project or ""


def init_firestore():
    """Initialize Firestore client (lazy initialization)."""
    global _db

    if _db is not None:
        return _db

    try:
        cred_path = settings.FIREBASE_CREDENTIALS_PATH
        if not cred_path or not os.path.exists(cred_path):
            print(f"⚠️  Warning: Firebase credentials not found at {cred_path}")
            print("   Add service-account.json from Firebase Console → Project settings → Service accounts")
            return None

        project_id = _resolve_project_id()
        if not project_id:
            print("❌ Could not determine Firebase project_id from .env or service-account.json")
            return None

        try:
            app = firebase_admin.get_app()
        except ValueError:
            cred = credentials.Certificate(cred_path)
            app = firebase_admin.initialize_app(cred, {"projectId": project_id})

        google_cred = app.credential.get_credential()
        database_id = settings.FIRESTORE_DATABASE_ID or "(default)"

        _db = gc_firestore.Client(
            credentials=google_cred,
            project=project_id,
            database=database_id,
        )
        print(f"✅ Firestore initialized (project={project_id}, database={database_id})")
        return _db
    except Exception as e:
        print(f"❌ Firestore initialization error: {e}")
        if "does not exist" in str(e).lower():
            print(
                "   → Create Firestore in Firebase Console for this project:\n"
                f"     https://console.firebase.google.com/project/{_resolve_project_id()}/firestore"
            )
        return None


def get_db():
    """Get Firestore client (initializes on first call)."""
    global _db
    if _db is None:
        _db = init_firestore()
    return _db
    

def get_app_users_collection():
    """App accounts (email/password login + linked Gmail OAuth)."""
    db = get_db()
    if db is None:
        raise Exception(
            "Firestore not initialized. Check service-account.json, .env FIREBASE_PROJECT_ID, "
            "and create Firestore at https://console.firebase.google.com"
        )
    return db.collection("app_users")


def get_users_collection():
    """Alias for app_users (legacy name used in routes)."""
    return get_app_users_collection()


def get_user_emails_collection(user_id):
    db = get_db()
    if db is None:
        raise Exception("Firestore not initialized. Please add service-account.json")
    return get_app_users_collection().document(user_id).collection("emails")


def get_user_attachments_collection(user_id, email_id):
    db = get_db()
    if db is None:
        raise Exception("Firestore not initialized. Please add service-account.json")
    return (
        get_app_users_collection()
        .document(user_id)
        .collection("emails")
        .document(email_id)
        .collection("attachments")
    )


def get_sync_metadata_collection():
    db = get_db()
    if db is None:
        raise Exception("Firestore not initialized. Please add service-account.json")
    return db.collection("syncMetadata")
