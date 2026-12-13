import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from muse_api.config import get_settings
from muse_api.database import Base, engine
from muse_api.routers import admin, auth_routes, health, identity_routes, owner, properties, webhooks

settings = get_settings()

if settings.app_env == "development" and settings.database_url.startswith("sqlite"):
    Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.app_name,
    description="The API foundation for Muse Homes. Public search exposes approved listings only.",
    version="0.1.0",
    docs_url="/docs" if settings.app_env == "development" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.allowed_origin_regex or None,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Accept", "Authorization", "Content-Type", "X-Request-ID"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.host_allowlist)

app.include_router(health.router)
app.include_router(auth_routes.router, prefix="/api/v1")
app.include_router(identity_routes.router, prefix="/api/v1")
app.include_router(properties.router, prefix="/api/v1")
app.include_router(owner.router, prefix="/api/v1")
app.include_router(admin.router, prefix="/api/v1")
app.include_router(webhooks.router, prefix="/api/v1")

# In Vercel's single FastAPI function, serve the static Muse Homes frontend
# from the CDN-capable StaticFiles mount. API and health routes above retain
# precedence over the final catch-all mount.
if os.getenv("VERCEL"):
    project_root = Path(__file__).resolve().parents[4]
    frontend_dir = project_root / "outputs"
    if not frontend_dir.is_dir():
        raise RuntimeError(f"Muse Homes frontend directory is missing: {frontend_dir}")
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")

