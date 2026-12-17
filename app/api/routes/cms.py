from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials

from app.api.deps import AdminSession, require_cms_admin
from app.core.security import bearer_scheme
from app.core.config import Settings, get_settings
from app.models.schemas import CMSContentBulkRequest, CMSContentUpsert
from app.services.store import get_store

router = APIRouter(prefix="/cms", tags=["CMS Content"])


@router.get("/content")
async def get_all_content(
    published_only: bool = Query(default=True, description="Set false inside CMS editor to view drafts"),
    request: Request = None,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """
    Publicly readable endpoint for the static website to fetch all saved text,
    image URLs, video URLs, and structured sections from Supabase.
    Client edits stay persisted here and are never reset to hardcoded defaults.
    """
    if not published_only:
        await require_cms_admin(request, credentials, settings)
    store = get_store(settings)
    items = await store.list_content(published_only=published_only)
    by_section = {item["section_key"]: item for item in items}
    return {"count": len(items), "items": items, "sections": by_section}


@router.get("/content/{section_key}")
async def get_section_content(
    section_key: str,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Fetch a single CMS section by section_key (e.g., hero, about, gallery)."""
    store = get_store(settings)
    item = await store.get_content(section_key)
    if not item or item.get("is_published") is False:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Published CMS section '{section_key}' not found",
        )
    return item


@router.get("/content/{section_key}/draft")
async def get_section_draft(
    section_key: str,
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Fetch a published or unpublished page snapshot for the authenticated editor."""
    item = await get_store(settings).get_content(section_key)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CMS page not found")
    return item


@router.put("/content/{section_key}")
async def upsert_section_content(
    section_key: str,
    body: CMSContentUpsert,
    session: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Create or update a CMS section (text, image URL, video URL, or structured JSON)."""
    store = get_store(settings)
    payload = body.model_dump()
    payload["section_key"] = section_key
    payload["updated_by"] = session.username
    saved = await store.upsert_content(payload)
    return {"success": True, "item": saved}


@router.patch("/content/bulk")
async def bulk_upsert_content(
    body: CMSContentBulkRequest,
    session: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Save multiple CMS sections in a single request from the CMS dashboard."""
    store = get_store(settings)
    updated: List[Dict[str, Any]] = []
    for item in body.items:
        payload = item.model_dump()
        payload["updated_by"] = session.username
        updated.append(await store.upsert_content(payload))
    return {"success": True, "count": len(updated), "items": updated}


@router.post("/content/bootstrap")
async def bootstrap_default_content(
    body: CMSContentBulkRequest,
    session: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """
    Seed initial website defaults ONLY for section_keys that do not yet exist in Supabase.
    Existing client edits are NEVER overwritten.
    """
    store = get_store(settings)
    payloads = []
    for item in body.items:
        d = item.model_dump()
        d["updated_by"] = session.username
        payloads.append(d)
    inserted = await store.bootstrap_content(payloads)
    return {
        "success": True,
        "inserted_count": len(inserted),
        "message": "Only missing sections were seeded; existing client edits were preserved.",
        "inserted": inserted,
    }


@router.delete("/content/{section_key}")
async def delete_section_content(
    section_key: str,
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Remove a CMS section by key."""
    store = get_store(settings)
    deleted = await store.delete_content(section_key)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"CMS section '{section_key}' not found",
        )
    return {"success": True, "deleted_section_key": section_key}
