from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import Settings
from app.services.store import SupabaseStore


@pytest.mark.anyio
async def test_supabase_store_bootstrap_uses_ignore_duplicates():
    settings = Settings(
        APP_ENV="production",
        SUPABASE_URL="https://demo.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="service-role-secret",
        SUPABASE_STORAGE_BUCKET="cms-media",
    )
    store = SupabaseStore(settings)

    mock_resp = MagicMock()
    mock_resp.is_success = True
    mock_resp.json.return_value = [{"section_key": "about", "text_value": "Default"}]

    with patch("app.services.supabase_client.httpx.AsyncClient") as mock_client_cls:
        mock_http = AsyncMock()
        mock_http.post = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__.return_value = mock_http

        res = await store.bootstrap_content([{"section_key": "about", "text_value": "Default"}])
        assert len(res) == 1
        _, kwargs = mock_http.post.call_args
        assert kwargs["params"] == {"on_conflict": "section_key"}
        assert "resolution=ignore-duplicates" in kwargs["headers"]["Prefer"]


@pytest.mark.anyio
async def test_supabase_store_signed_upload_url_builds_public_url():
    settings = Settings(
        APP_ENV="production",
        SUPABASE_URL="https://demo.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="service-role-secret",
        SUPABASE_STORAGE_BUCKET="cms-media",
    )
    store = SupabaseStore(settings)

    mock_resp = MagicMock()
    mock_resp.is_success = True
    mock_resp.json.return_value = {
        "url": "/object/upload/sign/cms-media/videos/demo.mp4?token=abc123",
        "token": "abc123",
    }

    with patch("app.services.supabase_client.httpx.AsyncClient") as mock_client_cls:
        mock_http = AsyncMock()
        mock_http.post = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__.return_value = mock_http

        signed = await store.create_signed_upload_url("videos/demo.mp4")
        assert signed["signed_upload_url"] == "https://demo.supabase.co/storage/v1/object/upload/sign/cms-media/videos/demo.mp4?token=abc123"
        assert signed["public_url"] == "https://demo.supabase.co/storage/v1/object/public/cms-media/videos/demo.mp4"


@pytest.mark.anyio
async def test_supabase_sb_secret_key_omits_bearer_authorization_header():
    settings = Settings(
        APP_ENV="production",
        SUPABASE_URL="https://demo.supabase.co",
        SUPABASE_SECRET_KEY="sb_secret_test_non_jwt_key",
    )
    store = SupabaseStore(settings)

    mock_resp = MagicMock()
    mock_resp.is_success = True
    mock_resp.headers = {}
    mock_resp.json.return_value = []

    with patch("app.services.supabase_client.httpx.AsyncClient") as mock_client_cls:
        mock_http = AsyncMock()
        mock_http.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__.return_value = mock_http

        await store.list_content()
        _, kwargs = mock_http.get.call_args
        assert kwargs["headers"]["apikey"] == "sb_secret_test_non_jwt_key"
        assert "Authorization" not in kwargs["headers"]
