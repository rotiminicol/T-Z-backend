import copy
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

from fastapi import HTTPException, status

from app.core.config import Settings, get_settings
from app.services.supabase_client import SupabaseService


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class InMemoryStore:
    """
    Development/test store used ONLY when Supabase keys are not yet supplied
    and APP_ENV != 'production'. Mirrors the exact schema contracts of SupabaseStore.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.sessions: Dict[str, Dict[str, Any]] = {}
        self.cms_admin_credentials: Dict[str, Dict[str, Any]] = {}
        self.cms_content: Dict[str, Dict[str, Any]] = {}
        self.cms_media: Dict[str, Dict[str, Any]] = {}
        self.traffic_events: List[Dict[str, Any]] = []
        self.submissions: Dict[str, Dict[str, Any]] = {}
        self.subscribers: Dict[str, Dict[str, Any]] = {}
        self.email_templates: Dict[str, Dict[str, Any]] = {}
        self.email_logs: List[Dict[str, Any]] = []
        self.storage_blobs: Dict[str, bytes] = {}

    # --- Sessions ---
    async def get_admin_credential(self) -> Optional[Dict[str, Any]]:
        return copy.deepcopy(self.cms_admin_credentials.get("primary"))

    async def create_session(self, session: Dict[str, Any]) -> Dict[str, Any]:
        record = copy.deepcopy(session)
        self.sessions[record["jti"]] = record
        return record

    async def get_session(self, jti: str) -> Optional[Dict[str, Any]]:
        item = self.sessions.get(jti)
        return copy.deepcopy(item) if item else None

    async def revoke_session(self, jti: str) -> None:
        if jti in self.sessions:
            self.sessions[jti]["revoked_at"] = _utc_now_iso()

    # --- CMS Content ---
    async def list_content(self, published_only: bool = False) -> List[Dict[str, Any]]:
        items = list(self.cms_content.values())
        if published_only:
            items = [item for item in items if item.get("is_published", True)]
        items.sort(key=lambda x: x["section_key"])
        return copy.deepcopy(items)

    async def get_content(self, section_key: str) -> Optional[Dict[str, Any]]:
        item = self.cms_content.get(section_key)
        return copy.deepcopy(item) if item else None

    async def upsert_content(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        key = payload["section_key"]
        existing = self.cms_content.get(key)
        now = _utc_now_iso()
        if existing:
            merged = {**existing, **payload, "updated_at": now}
        else:
            merged = {
                "id": str(uuid.uuid4()),
                "created_at": now,
                "updated_at": now,
                "data": {},
                "is_published": True,
                **payload,
            }
        self.cms_content[key] = copy.deepcopy(merged)
        return copy.deepcopy(merged)

    async def bootstrap_content(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        inserted: List[Dict[str, Any]] = []
        now = _utc_now_iso()
        for item in items:
            key = item["section_key"]
            if key not in self.cms_content:
                record = {
                    "id": str(uuid.uuid4()),
                    "created_at": now,
                    "updated_at": now,
                    "data": {},
                    "is_published": True,
                    **item,
                }
                self.cms_content[key] = copy.deepcopy(record)
                inserted.append(copy.deepcopy(record))
        return inserted

    async def delete_content(self, section_key: str) -> bool:
        return self.cms_content.pop(section_key, None) is not None

    # --- Media ---
    async def upload_media_stream(
        self, storage_path: str, content_type: str, stream: AsyncIterator[bytes]
    ) -> str:
        chunks = []
        async for chunk in stream:
            chunks.append(chunk)
        self.storage_blobs[storage_path] = b"".join(chunks)
        return f"{self.settings.BACKEND_PUBLIC_URL}/mock-media/{storage_path}"

    async def create_signed_upload_url(self, storage_path: str) -> Dict[str, str]:
        public_url = f"{self.settings.BACKEND_PUBLIC_URL}/mock-media/{storage_path}"
        return {
            "signed_upload_url": f"{self.settings.BACKEND_PUBLIC_URL}/mock-upload/{storage_path}",
            "token": "mock-upload-token",
            "storage_path": storage_path,
            "public_url": public_url,
        }

    async def create_media_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        item = {
            "id": str(uuid.uuid4()),
            "created_at": _utc_now_iso(),
            **record,
        }
        self.cms_media[item["id"]] = copy.deepcopy(item)
        return copy.deepcopy(item)

    async def list_media(
        self, media_kind: Optional[str] = None, section_key: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        items = list(self.cms_media.values())
        if media_kind:
            items = [i for i in items if i.get("media_kind") == media_kind]
        if section_key:
            items = [i for i in items if i.get("section_key") == section_key]
        items.sort(key=lambda x: x["created_at"], reverse=True)
        return copy.deepcopy(items)

    async def get_media(self, media_id: str) -> Optional[Dict[str, Any]]:
        item = self.cms_media.get(media_id)
        return copy.deepcopy(item) if item else None

    async def delete_media(self, media_id: str) -> Optional[Dict[str, Any]]:
        removed = self.cms_media.pop(media_id, None)
        if removed:
            self.storage_blobs.pop(removed["storage_path"], None)
        return copy.deepcopy(removed) if removed else None

    # --- Traffic Tracking ---
    async def record_traffic_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        record = {
            "id": str(uuid.uuid4()),
            "visited_at": _utc_now_iso(),
            **event,
        }
        self.traffic_events.append(copy.deepcopy(record))
        return copy.deepcopy(record)

    async def list_traffic_events(
        self,
        since_iso: Optional[str] = None,
        limit: int = 5000,
    ) -> List[Dict[str, Any]]:
        events = self.traffic_events
        if since_iso:
            events = [e for e in events if e["visited_at"] >= since_iso]
        ordered = sorted(events, key=lambda x: x["visited_at"], reverse=True)
        return copy.deepcopy(ordered[:limit])

    # --- Submissions ---
    async def create_submission(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        record = {
            "id": str(uuid.uuid4()),
            "status": "new",
            "metadata": {},
            "created_at": _utc_now_iso(),
            "replied_at": None,
            **payload,
        }
        self.submissions[record["id"]] = copy.deepcopy(record)
        return copy.deepcopy(record)

    async def list_submissions(
        self,
        submission_type: Optional[str] = None,
        status_filter: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Tuple[List[Dict[str, Any]], int]:
        items = list(self.submissions.values())
        if submission_type:
            items = [i for i in items if i.get("submission_type") == submission_type]
        if status_filter:
            items = [i for i in items if i.get("status") == status_filter]
        items.sort(key=lambda x: x["created_at"], reverse=True)
        total = len(items)
        return copy.deepcopy(items[offset : offset + limit]), total

    async def get_submission(self, submission_id: str) -> Optional[Dict[str, Any]]:
        item = self.submissions.get(submission_id)
        return copy.deepcopy(item) if item else None

    async def update_submission(self, submission_id: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        item = self.submissions.get(submission_id)
        if not item:
            return None
        item.update(patch)
        return copy.deepcopy(item)

    # --- Subscribers ---
    async def upsert_subscriber(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        email = payload["email"].lower()
        existing = self.subscribers.get(email)
        if existing:
            existing.update(payload)
            return copy.deepcopy(existing)
        record = {
            "id": str(uuid.uuid4()),
            "subscribed_at": _utc_now_iso(),
            "unsubscribed_at": None,
            **payload,
            "email": email,
        }
        self.subscribers[email] = copy.deepcopy(record)
        return copy.deepcopy(record)

    async def get_subscriber_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        item = self.subscribers.get(email.lower())
        return copy.deepcopy(item) if item else None

    async def get_subscriber_by_token(self, token: str) -> Optional[Dict[str, Any]]:
        for item in self.subscribers.values():
            if item.get("unsubscribe_token") == token:
                return copy.deepcopy(item)
        return None

    async def list_subscribers(self, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        items = list(self.subscribers.values())
        if status_filter:
            items = [i for i in items if i.get("status") == status_filter]
        items.sort(key=lambda x: x["subscribed_at"], reverse=True)
        return copy.deepcopy(items)

    # --- Email Templates & Logs ---
    async def list_email_templates(self) -> List[Dict[str, Any]]:
        items = list(self.email_templates.values())
        items.sort(key=lambda x: x["slug"])
        return copy.deepcopy(items)

    async def get_email_template(self, slug: str) -> Optional[Dict[str, Any]]:
        item = self.email_templates.get(slug)
        return copy.deepcopy(item) if item else None

    async def upsert_email_template(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        slug = payload["slug"]
        existing = self.email_templates.get(slug)
        now = _utc_now_iso()
        if existing:
            merged = {**existing, **payload, "updated_at": now}
        else:
            merged = {"id": str(uuid.uuid4()), "updated_at": now, **payload}
        self.email_templates[slug] = copy.deepcopy(merged)
        return copy.deepcopy(merged)

    async def bootstrap_email_templates(self, templates: List[Dict[str, Any]]) -> None:
        now = _utc_now_iso()
        for tpl in templates:
            if tpl["slug"] not in self.email_templates:
                self.email_templates[tpl["slug"]] = copy.deepcopy(
                    {"id": str(uuid.uuid4()), "updated_at": now, **tpl}
                )

    async def log_email(self, log_entry: Dict[str, Any]) -> Dict[str, Any]:
        record = {"id": str(uuid.uuid4()), "sent_at": _utc_now_iso(), **log_entry}
        self.email_logs.append(copy.deepcopy(record))
        return copy.deepcopy(record)

    async def list_email_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        ordered = sorted(self.email_logs, key=lambda x: x["sent_at"], reverse=True)
        return copy.deepcopy(ordered[:limit])


class SupabaseStore:
    """Production persistence store backed by Supabase Postgres & Storage."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = SupabaseService(settings)

    # --- Sessions ---
    async def get_admin_credential(self) -> Optional[Dict[str, Any]]:
        rows, _ = await self.client.select(
            "cms_admin_credentials", {"credential_key": "eq.primary", "limit": "1"}
        )
        return rows[0] if rows else None

    async def create_session(self, session: Dict[str, Any]) -> Dict[str, Any]:
        rows = await self.client.insert("cms_sessions", session)
        return rows[0]

    async def get_session(self, jti: str) -> Optional[Dict[str, Any]]:
        rows, _ = await self.client.select("cms_sessions", {"jti": f"eq.{jti}", "limit": "1"})
        return rows[0] if rows else None

    async def revoke_session(self, jti: str) -> None:
        await self.client.update("cms_sessions", {"jti": f"eq.{jti}"}, {"revoked_at": _utc_now_iso()})

    # --- CMS Content ---
    async def list_content(self, published_only: bool = False) -> List[Dict[str, Any]]:
        params: Dict[str, str] = {"order": "section_key.asc"}
        if published_only:
            params["is_published"] = "eq.true"
        rows, _ = await self.client.select("cms_content", params)
        return rows

    async def get_content(self, section_key: str) -> Optional[Dict[str, Any]]:
        rows, _ = await self.client.select(
            "cms_content", {"section_key": f"eq.{section_key}", "limit": "1"}
        )
        return rows[0] if rows else None

    async def upsert_content(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        rows = await self.client.insert(
            "cms_content", payload, on_conflict="section_key", ignore_duplicates=False
        )
        return rows[0]

    async def bootstrap_content(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if not items:
            return []
        return await self.client.insert(
            "cms_content", items, on_conflict="section_key", ignore_duplicates=True
        )

    async def delete_content(self, section_key: str) -> bool:
        rows = await self.client.delete("cms_content", {"section_key": f"eq.{section_key}"})
        return len(rows) > 0

    # --- Media ---
    async def upload_media_stream(
        self, storage_path: str, content_type: str, stream: AsyncIterator[bytes]
    ) -> str:
        return await self.client.upload_storage_stream(storage_path, content_type, stream)

    async def create_signed_upload_url(self, storage_path: str) -> Dict[str, str]:
        return await self.client.create_signed_upload_url(storage_path)

    async def create_media_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        rows = await self.client.insert("cms_media", record)
        return rows[0]

    async def list_media(
        self, media_kind: Optional[str] = None, section_key: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        params: Dict[str, str] = {"order": "created_at.desc"}
        if media_kind:
            params["media_kind"] = f"eq.{media_kind}"
        if section_key:
            params["section_key"] = f"eq.{section_key}"
        rows, _ = await self.client.select("cms_media", params)
        return rows

    async def get_media(self, media_id: str) -> Optional[Dict[str, Any]]:
        rows, _ = await self.client.select("cms_media", {"id": f"eq.{media_id}", "limit": "1"})
        return rows[0] if rows else None

    async def delete_media(self, media_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.client.delete("cms_media", {"id": f"eq.{media_id}"})
        if not rows:
            return None
        removed = rows[0]
        await self.client.delete_storage_object(removed["storage_path"])
        return removed

    # --- Traffic Tracking ---
    async def record_traffic_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        rows = await self.client.insert("traffic_events", event)
        return rows[0]

    async def list_traffic_events(
        self,
        since_iso: Optional[str] = None,
        limit: int = 5000,
    ) -> List[Dict[str, Any]]:
        params: Dict[str, str] = {"order": "visited_at.desc", "limit": str(limit)}
        if since_iso:
            params["visited_at"] = f"gte.{since_iso}"
        rows, _ = await self.client.select("traffic_events", params)
        return rows

    # --- Submissions ---
    async def create_submission(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        rows = await self.client.insert("submissions", payload)
        return rows[0]

    async def list_submissions(
        self,
        submission_type: Optional[str] = None,
        status_filter: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Tuple[List[Dict[str, Any]], int]:
        params: Dict[str, str] = {
            "order": "created_at.desc",
            "limit": str(limit),
            "offset": str(offset),
        }
        if submission_type:
            params["submission_type"] = f"eq.{submission_type}"
        if status_filter:
            params["status"] = f"eq.{status_filter}"
        rows, total = await self.client.select("submissions", params, count="exact")
        return rows, total if total is not None else len(rows)

    async def get_submission(self, submission_id: str) -> Optional[Dict[str, Any]]:
        rows, _ = await self.client.select("submissions", {"id": f"eq.{submission_id}", "limit": "1"})
        return rows[0] if rows else None

    async def update_submission(self, submission_id: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        rows = await self.client.update("submissions", {"id": f"eq.{submission_id}"}, patch)
        return rows[0] if rows else None

    # --- Subscribers ---
    async def upsert_subscriber(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        clean = {**payload, "email": payload["email"].lower()}
        rows = await self.client.insert(
            "subscribers", clean, on_conflict="email", ignore_duplicates=False
        )
        return rows[0]

    async def get_subscriber_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        rows, _ = await self.client.select(
            "subscribers", {"email": f"eq.{email.lower()}", "limit": "1"}
        )
        return rows[0] if rows else None

    async def get_subscriber_by_token(self, token: str) -> Optional[Dict[str, Any]]:
        rows, _ = await self.client.select(
            "subscribers", {"unsubscribe_token": f"eq.{token}", "limit": "1"}
        )
        return rows[0] if rows else None

    async def list_subscribers(self, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        params: Dict[str, str] = {"order": "subscribed_at.desc"}
        if status_filter:
            params["status"] = f"eq.{status_filter}"
        rows, _ = await self.client.select("subscribers", params)
        return rows

    # --- Email Templates & Logs ---
    async def list_email_templates(self) -> List[Dict[str, Any]]:
        rows, _ = await self.client.select("email_templates", {"order": "slug.asc"})
        return rows

    async def get_email_template(self, slug: str) -> Optional[Dict[str, Any]]:
        rows, _ = await self.client.select(
            "email_templates", {"slug": f"eq.{slug}", "limit": "1"}
        )
        return rows[0] if rows else None

    async def upsert_email_template(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        rows = await self.client.insert(
            "email_templates", payload, on_conflict="slug", ignore_duplicates=False
        )
        return rows[0]

    async def bootstrap_email_templates(self, templates: List[Dict[str, Any]]) -> None:
        if not templates:
            return
        await self.client.insert(
            "email_templates", templates, on_conflict="slug", ignore_duplicates=True
        )

    async def log_email(self, log_entry: Dict[str, Any]) -> Dict[str, Any]:
        rows = await self.client.insert("email_logs", log_entry)
        return rows[0]

    async def list_email_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        rows, _ = await self.client.select(
            "email_logs", {"order": "sent_at.desc", "limit": str(limit)}
        )
        return rows


_dev_memory_store: Optional[InMemoryStore] = None


def get_store(settings: Optional[Settings] = None):
    global _dev_memory_store
    cfg = settings or get_settings()

    if cfg.supabase_configured:
        return SupabaseStore(cfg)

    if cfg.APP_ENV.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase is not configured. Set SUPABASE_URL and SUPABASE_SECRET_KEY (or SUPABASE_SERVICE_ROLE_KEY).",
        )

    if _dev_memory_store is None:
        _dev_memory_store = InMemoryStore(cfg)
    return _dev_memory_store


def reset_dev_memory_store() -> None:
    global _dev_memory_store
    _dev_memory_store = None
