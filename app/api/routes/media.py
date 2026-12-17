import re
import uuid
from typing import Any, AsyncIterator, Dict, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)

from app.api.deps import AdminSession, require_cms_admin
from app.core.config import Settings, get_settings
from app.models.schemas import ConfirmUploadRequest, SignedUploadRequest
from app.services.store import get_store

router = APIRouter(prefix="/media", tags=["CMS Media (Images & Large Videos)"])

ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "image/svg+xml",
    "image/avif",
}

ALLOWED_VIDEO_TYPES = {
    "video/mp4",
    "video/webm",
    "video/quicktime",
    "video/x-msvideo",
    "video/mpeg",
    "video/ogg",
}

CHUNK_SIZE = 1024 * 1024  # 1 MB streaming chunks


def _classify_and_validate_media(mime_type: str, size_bytes: Optional[int], settings: Settings) -> str:
    normalized = (mime_type or "").split(";")[0].strip().lower()
    if normalized in ALLOWED_IMAGE_TYPES:
        kind = "image"
        limit = settings.max_image_size_bytes
        limit_mb = settings.MAX_IMAGE_SIZE_MB
    elif normalized in ALLOWED_VIDEO_TYPES:
        kind = "video"
        limit = settings.max_video_size_bytes
        limit_mb = settings.MAX_VIDEO_SIZE_MB
    else:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported media MIME type '{mime_type}'. Allowed: images and videos (mp4, webm, mov, etc.).",
        )

    if size_bytes is not None and size_bytes > limit:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"{kind.capitalize()} exceeds configured max size of {limit_mb} MB.",
        )
    return kind


def _sanitize_filename(filename: str) -> str:
    base = (filename or "upload.bin").split("/")[-1].split("\\")[-1]
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", base).strip("._")
    return cleaned or "upload.bin"


def _build_storage_path(kind: str, filename: str, section_key: Optional[str]) -> str:
    safe_name = _sanitize_filename(filename)
    prefix = f"{kind}s"
    if section_key:
        safe_section = re.sub(r"[^a-zA-Z0-9_-]", "_", section_key)
        prefix = f"{prefix}/{safe_section}"
    return f"{prefix}/{uuid.uuid4().hex[:12]}_{safe_name}"


async def _bind_media_to_cms_section(
    store: Any,
    section_key: str,
    media_kind: str,
    public_url: str,
    storage_path: str,
    mime_type: str,
    size_bytes: int,
    alt_text: Optional[str],
    username: str,
) -> Dict[str, Any]:
    existing = await store.get_content(section_key)
    payload: Dict[str, Any] = {
        "section_key": section_key,
        "content_type": media_kind,
        "title": existing.get("title") if existing else None,
        "text_value": existing.get("text_value") if existing else None,
        "media_url": public_url,
        "media_path": storage_path,
        "media_mime_type": mime_type,
        "media_size_bytes": size_bytes,
        "alt_text": alt_text if alt_text is not None else (existing.get("alt_text") if existing else None),
        "data": existing.get("data", {}) if existing else {},
        "is_published": existing.get("is_published", True) if existing else True,
        "updated_by": username,
    }
    return await store.upsert_content(payload)


@router.post("/upload")
async def upload_media(
    file: UploadFile = File(...),
    section_key: Optional[str] = Form(default=None),
    alt_text: Optional[str] = Form(default=None),
    bind_to_content: bool = Form(default=False),
    session: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """
    Stream an image or large video directly to Supabase Storage without holding
    the entire file in server RAM, then save its metadata in `cms_media`.
    """
    mime_type = (file.content_type or "application/octet-stream").split(";")[0].strip().lower()
    kind = _classify_and_validate_media(mime_type, None, settings)
    max_bytes = settings.max_image_size_bytes if kind == "image" else settings.max_video_size_bytes
    storage_path = _build_storage_path(kind, file.filename or "media", section_key)

    byte_counter = {"total": 0}

    async def chunk_generator() -> AsyncIterator[bytes]:
        while True:
            chunk = await file.read(CHUNK_SIZE)
            if not chunk:
                break
            byte_counter["total"] += len(chunk)
            if byte_counter["total"] > max_bytes:
                limit_mb = settings.MAX_IMAGE_SIZE_MB if kind == "image" else settings.MAX_VIDEO_SIZE_MB
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Uploaded {kind} exceeded maximum allowed size of {limit_mb} MB.",
                )
            yield chunk

    store = get_store(settings)
    public_url = await store.upload_media_stream(storage_path, mime_type, chunk_generator())
    total_bytes = byte_counter["total"]

    media_record = await store.create_media_record(
        {
            "file_name": _sanitize_filename(file.filename or "media"),
            "storage_bucket": settings.SUPABASE_STORAGE_BUCKET,
            "storage_path": storage_path,
            "public_url": public_url,
            "media_kind": kind,
            "mime_type": mime_type,
            "size_bytes": total_bytes,
            "section_key": section_key,
            "alt_text": alt_text,
            "uploaded_by": session.username,
        }
    )

    updated_section = None
    if bind_to_content and section_key:
        updated_section = await _bind_media_to_cms_section(
            store=store,
            section_key=section_key,
            media_kind=kind,
            public_url=public_url,
            storage_path=storage_path,
            mime_type=mime_type,
            size_bytes=total_bytes,
            alt_text=alt_text,
            username=session.username,
        )

    return {
        "success": True,
        "media": media_record,
        "updated_section": updated_section,
    }


@router.post("/upload-url")
async def create_direct_upload_url(
    body: SignedUploadRequest,
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """
    Generate a direct Supabase Storage signed upload URL for very large videos/images.
    The CMS frontend PUTs the file directly to Supabase Storage, then calls /api/media/confirm.
    """
    kind = _classify_and_validate_media(body.mime_type, body.size_bytes, settings)
    storage_path = _build_storage_path(kind, body.file_name, body.section_key)
    store = get_store(settings)
    signed = await store.create_signed_upload_url(storage_path)
    return {
        "success": True,
        "media_kind": kind,
        "file_name": _sanitize_filename(body.file_name),
        **signed,
    }


@router.post("/confirm")
async def confirm_direct_upload(
    body: ConfirmUploadRequest,
    session: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Record metadata in `cms_media` after a direct-to-Supabase signed upload finishes."""
    kind = _classify_and_validate_media(body.mime_type, body.size_bytes, settings)
    store = get_store(settings)
    media_record = await store.create_media_record(
        {
            "file_name": _sanitize_filename(body.file_name),
            "storage_bucket": settings.SUPABASE_STORAGE_BUCKET,
            "storage_path": body.storage_path,
            "public_url": body.public_url,
            "media_kind": kind,
            "mime_type": body.mime_type.split(";")[0].strip().lower(),
            "size_bytes": body.size_bytes,
            "section_key": body.section_key,
            "alt_text": body.alt_text,
            "uploaded_by": session.username,
        }
    )

    updated_section = None
    if body.bind_to_content and body.section_key:
        updated_section = await _bind_media_to_cms_section(
            store=store,
            section_key=body.section_key,
            media_kind=kind,
            public_url=body.public_url,
            storage_path=body.storage_path,
            mime_type=body.mime_type,
            size_bytes=body.size_bytes,
            alt_text=body.alt_text,
            username=session.username,
        )

    return {
        "success": True,
        "media": media_record,
        "updated_section": updated_section,
    }


@router.get("")
async def list_media(
    media_kind: Optional[str] = Query(default=None, pattern="^(image|video)$"),
    section_key: Optional[str] = Query(default=None),
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """List uploaded images and videos stored in the CMS media library."""
    store = get_store(settings)
    items = await store.list_media(media_kind=media_kind, section_key=section_key)
    return {"count": len(items), "items": items}


@router.delete("/{media_id}")
async def delete_media(
    media_id: str,
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Delete a media record and its underlying file from Supabase Storage."""
    store = get_store(settings)
    removed = await store.delete_media(media_id)
    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media item not found",
        )
    return {"success": True, "deleted": removed}
