from typing import Any, AsyncIterator, Dict, List, Optional, Tuple
from urllib.parse import quote

import httpx
from fastapi import HTTPException, status

from app.core.config import Settings


class SupabaseService:
    """Async client for Supabase Postgres (PostgREST) and Supabase Storage."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.base_url = settings.SUPABASE_URL
        self.service_key = settings.effective_supabase_secret_key
        self.bucket = settings.SUPABASE_STORAGE_BUCKET

    @property
    def _auth_headers(self) -> Dict[str, str]:
        headers = {"apikey": self.service_key}
        # New Supabase sb_secret_* keys are not JWTs and must only be sent via `apikey`.
        if self.service_key and not self.service_key.startswith("sb_secret_"):
            headers["Authorization"] = f"Bearer {self.service_key}"
        return headers

    @property
    def _rest_headers(self) -> Dict[str, str]:
        return {
            **self._auth_headers,
            "Content-Type": "application/json",
        }

    @property
    def _storage_headers(self) -> Dict[str, str]:
        return dict(self._auth_headers)

    def _rest_url(self, table: str) -> str:
        return f"{self.base_url}/rest/v1/{table}"

    def _raise_for_supabase_error(self, response: httpx.Response, context: str) -> None:
        if response.is_success:
            return
        try:
            detail = response.json()
        except Exception:
            detail = response.text
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Supabase error during {context}: {detail}",
        )

    async def select(
        self,
        table: str,
        params: Optional[Dict[str, str]] = None,
        count: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], Optional[int]]:
        headers = dict(self._rest_headers)
        if count:
            headers["Prefer"] = f"count={count}"

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(self._rest_url(table), headers=headers, params=params)
        self._raise_for_supabase_error(resp, f"select {table}")

        total_count: Optional[int] = None
        content_range = resp.headers.get("content-range")
        if content_range and "/" in content_range:
            raw_total = content_range.split("/")[-1]
            if raw_total.isdigit():
                total_count = int(raw_total)

        return resp.json(), total_count

    async def insert(
        self,
        table: str,
        payload: Any,
        on_conflict: Optional[str] = None,
        ignore_duplicates: bool = False,
    ) -> List[Dict[str, Any]]:
        headers = dict(self._rest_headers)
        prefer_parts = ["return=representation"]
        if on_conflict:
            resolution = "ignore-duplicates" if ignore_duplicates else "merge-duplicates"
            prefer_parts.append(f"resolution={resolution}")
        headers["Prefer"] = ",".join(prefer_parts)

        params = {"on_conflict": on_conflict} if on_conflict else None
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                self._rest_url(table),
                headers=headers,
                params=params,
                json=payload,
            )
        self._raise_for_supabase_error(resp, f"insert {table}")
        return resp.json()

    async def update(
        self,
        table: str,
        filters: Dict[str, str],
        payload: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        headers = dict(self._rest_headers)
        headers["Prefer"] = "return=representation"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.patch(
                self._rest_url(table),
                headers=headers,
                params=filters,
                json=payload,
            )
        self._raise_for_supabase_error(resp, f"update {table}")
        return resp.json()

    async def delete(self, table: str, filters: Dict[str, str]) -> List[Dict[str, Any]]:
        headers = dict(self._rest_headers)
        headers["Prefer"] = "return=representation"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.delete(
                self._rest_url(table),
                headers=headers,
                params=filters,
            )
        self._raise_for_supabase_error(resp, f"delete {table}")
        return resp.json()

    def build_public_storage_url(self, storage_path: str) -> str:
        encoded_path = quote(storage_path.lstrip("/"), safe="/")
        return f"{self.base_url}/storage/v1/object/public/{self.bucket}/{encoded_path}"

    async def upload_storage_stream(
        self,
        storage_path: str,
        content_type: str,
        stream: AsyncIterator[bytes],
    ) -> str:
        """Stream file bytes directly to Supabase Storage without loading huge videos in RAM."""
        encoded_path = quote(storage_path.lstrip("/"), safe="/")
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{encoded_path}"
        headers = {
            **self._storage_headers,
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=30.0)) as client:
            resp = await client.post(url, headers=headers, content=stream)
        self._raise_for_supabase_error(resp, f"storage upload {storage_path}")
        return self.build_public_storage_url(storage_path)

    async def create_signed_upload_url(self, storage_path: str) -> Dict[str, str]:
        """Generate a direct signed upload URL so large videos bypass backend memory limits."""
        encoded_path = quote(storage_path.lstrip("/"), safe="/")
        url = f"{self.base_url}/storage/v1/object/upload/sign/{self.bucket}/{encoded_path}"
        headers = {
            **self._storage_headers,
            "Content-Type": "application/json",
            "x-upsert": "true",
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, headers=headers, json={})
        self._raise_for_supabase_error(resp, f"create signed upload url {storage_path}")

        data = resp.json()
        signed_path = data.get("url") or ""
        if signed_path.startswith("http"):
            full_signed_url = signed_path
        else:
            if not signed_path.startswith("/storage/v1"):
                signed_path = f"/storage/v1{signed_path}"
            full_signed_url = f"{self.base_url}{signed_path}"

        return {
            "signed_upload_url": full_signed_url,
            "token": data.get("token", ""),
            "storage_path": storage_path,
            "public_url": self.build_public_storage_url(storage_path),
        }

    async def delete_storage_object(self, storage_path: str) -> None:
        encoded_path = quote(storage_path.lstrip("/"), safe="/")
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{encoded_path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.delete(url, headers=self._storage_headers)
        if resp.status_code == 404:
            return
        self._raise_for_supabase_error(resp, f"storage delete {storage_path}")
