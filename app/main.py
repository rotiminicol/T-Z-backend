from contextlib import asynccontextmanager
from typing import Any, Dict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, cms, emails, forms, media, tracking
from app.core.config import get_settings
from app.services.resend_client import ResendEmailService
from app.services.store import get_store


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    if settings.supabase_configured:
        try:
            store = get_store(settings)
            await ResendEmailService(settings, store).ensure_default_templates()
        except Exception:
            # Allow app startup even if schema hasn't been applied yet
            pass
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description=(
            "Python backend for static website CMS (persistent text, large images & videos), "
            "single-credential admin auth/logout, IP traffic tracking, contact/enquiry forms, "
            "and 12 Resend email templates."
        ),
        lifespan=lifespan,
    )

    # A literal "*" CORS_ORIGINS cannot be combined with allow_credentials=True
    # (Starlette rejects the preflight), so mirror the request origin instead.
    allow_any_origin = settings.CORS_ORIGINS.strip() == "*"
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[] if allow_any_origin else settings.cors_origins_list,
        allow_origin_regex=".*" if allow_any_origin else None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.API_PREFIX
    app.include_router(auth.router, prefix=prefix)
    app.include_router(cms.router, prefix=prefix)
    app.include_router(media.router, prefix=prefix)
    app.include_router(tracking.router, prefix=prefix)
    app.include_router(forms.router, prefix=prefix)
    app.include_router(emails.router, prefix=prefix)

    @app.get(f"{prefix}/health", tags=["Health"])
    async def health_check() -> Dict[str, Any]:
        return {
            "status": "ok",
            "environment": settings.APP_ENV,
            "storage_mode": "supabase" if settings.supabase_configured else "in_memory_dev",
            "supabase_configured": settings.supabase_configured,
            "resend_configured": settings.resend_configured,
            "max_image_size_mb": settings.MAX_IMAGE_SIZE_MB,
            "max_video_size_mb": settings.MAX_VIDEO_SIZE_MB,
        }

    return app


app = create_app()
