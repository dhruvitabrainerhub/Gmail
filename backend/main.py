from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.openapi.utils import get_openapi
import os

from backend.routes import auth, emails, sync
from backend.firestore_db import init_firestore

app = FastAPI(
    title="Gmail Sync Tool",
    version="1.0.0",
    description="Sync Gmail emails with JWT authentication"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Firestore on startup
@app.on_event("startup")
async def startup_event():
    """Initialize Firestore on app startup"""
    print("🚀 Starting Gmail Sync Tool...")
    init_firestore()
    print("✅ App started successfully")

# Include routers
app.include_router(auth.router)
app.include_router(emails.router)
app.include_router(sync.router)

# Custom OpenAPI with JWT bearer scheme
def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title="Gmail Sync Tool",
        version="1.0.0",
        description="Gmail Sync API with JWT Authentication",
        routes=app.routes,
    )

    openapi_schema["components"]["securitySchemes"] = {
        "Bearer": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": (
                "JWT from POST /auth/login or POST /auth/register (field: access_token). "
                "Gmail browser OAuth: GET /auth/gmail/connect. Manual tokens: POST /auth/gmail/connect body. "
                "Paste JWT only, not 'Bearer'."
            ),
        }
    }

    # Attach Bearer security to protected routes so Swagger sends Authorization header
    protected_path_prefixes = ("/api/",)
    protected_exact_paths = {
        "/auth/user",
        "/auth/gmail/status",
        "/auth/gmail/connect",
    }
    protected_path_exact_post = {"/auth/gmail/connect"}
    for path, path_item in openapi_schema.get("paths", {}).items():
        for method, operation in path_item.items():
            if method not in ("get", "post", "put", "patch", "delete", "options", "head"):
                continue
            if not isinstance(operation, dict):
                continue
            needs_auth = (
                path in protected_exact_paths
                or path.startswith(protected_path_prefixes)
                or (path in protected_path_exact_post and method == "post")
            )
            if needs_auth:
                operation["security"] = [{"Bearer": []}]

    openapi_schema["info"]["x-logo"] = {
        "url": "https://fastapi.tiangolo.com/img/logo-margin/logo-teal.png"
    }

    app.openapi_schema = openapi_schema
    return app.openapi_schema

app.openapi = custom_openapi

@app.get("/")
async def root():
    """Serve frontend HTML"""
    if os.path.exists("frontend/index.html"):
        return FileResponse("frontend/index.html")
    return {"message": "Gmail Sync Tool API", "docs": "/docs"}

@app.get("/health")
async def health():
    """Health check"""
    return {"status": "healthy"}

# Serve static files
if os.path.exists("frontend"):
    app.mount("/static", StaticFiles(directory="frontend"), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
