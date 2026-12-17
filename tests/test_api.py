from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.services.store import reset_dev_memory_store


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("CMS_ADMIN_USERNAME", "client_admin")
    monkeypatch.setenv("CMS_ADMIN_PASSWORD", "SuperSecret123!")
    monkeypatch.setenv("CMS_ADMIN_PASSWORD_HASH", "")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-jwt-secret-key-for-unit-tests")
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "")
    monkeypatch.setenv("RESEND_API_KEY", "")
    monkeypatch.setenv("CLIENT_NOTIFICATION_EMAIL", "owner@tandz.com")

    get_settings.cache_clear()
    reset_dev_memory_store()
    app = create_app()
    with TestClient(app) as tc:
        yield tc
    get_settings.cache_clear()
    reset_dev_memory_store()


def _login(client: TestClient) -> str:
    resp = client.post(
        "/api/auth/login",
        json={"username": "client_admin", "password": "SuperSecret123!"},
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_health_endpoint(client: TestClient):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["storage_mode"] == "in_memory_dev"


def test_cors_preflight_allows_vercel_frontend(client: TestClient):
    response = client.options(
        "/api/auth/login",
        headers={
            "Origin": "https://tandz.vercel.app",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://tandz.vercel.app"


def test_single_credential_auth_and_logout_revokes_token(client: TestClient):
    bad = client.post(
        "/api/auth/login",
        json={"username": "client_admin", "password": "wrong-password"},
    )
    assert bad.status_code == 401

    token = _login(client)
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "client_admin"

    logout_resp = client.post("/api/auth/logout", headers=headers)
    assert logout_resp.status_code == 200

    # Token must be rejected immediately after logout
    after_logout = client.get("/api/auth/me", headers=headers)
    assert after_logout.status_code == 401


def test_cms_content_persists_and_bootstrap_never_overwrites(client: TestClient):
    token = _login(client)
    headers = {"Authorization": f"Bearer {token}"}

    # Client updates hero text and image
    save_resp = client.put(
        "/api/cms/content/hero",
        headers=headers,
        json={
            "content_type": "section",
            "title": "Hero Banner",
            "text_value": "Client Custom Headline",
            "media_url": "https://cdn.example.com/custom-hero.jpg",
            "data": {"cta_text": "Book Now"},
        },
    )
    assert save_resp.status_code == 200
    assert save_resp.json()["item"]["text_value"] == "Client Custom Headline"

    # Bootstrap runs with old defaults; hero must NOT be overwritten
    boot_resp = client.post(
        "/api/cms/content/bootstrap",
        headers=headers,
        json={
            "items": [
                {
                    "section_key": "hero",
                    "content_type": "section",
                    "text_value": "Old Hardcoded Default",
                },
                {
                    "section_key": "about",
                    "content_type": "text",
                    "text_value": "About Us Default Text",
                },
            ]
        },
    )
    assert boot_resp.status_code == 200
    assert boot_resp.json()["inserted_count"] == 1

    public_content = client.get("/api/cms/content").json()
    assert public_content["sections"]["hero"]["text_value"] == "Client Custom Headline"
    assert public_content["sections"]["about"]["text_value"] == "About Us Default Text"


def test_unpublished_cms_drafts_are_private(client: TestClient):
    token = _login(client)
    headers = {"Authorization": f"Bearer {token}"}
    saved = client.put(
        "/api/cms/content/page_home",
        headers=headers,
        json={"content_type": "section", "data": {"texts": ["secret draft"]}, "is_published": False},
    )
    assert saved.status_code == 200
    assert client.get("/api/cms/content/page_home").status_code == 404
    assert client.get("/api/cms/content/page_home/draft", headers=headers).json()["data"]["texts"] == ["secret draft"]
    client.cookies.clear()
    assert client.get("/api/cms/content?published_only=false").status_code == 401
    assert client.get("/api/cms/content?published_only=false", headers=headers).status_code == 200


def test_media_upload_images_and_videos_and_signed_urls(client: TestClient):
    token = _login(client)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Streamed video upload bound to hero_video section
    video_resp = client.post(
        "/api/media/upload",
        headers=headers,
        files={"file": ("promo.mp4", b"\x00\x00\x00\x18ftypmp42" * 100, "video/mp4")},
        data={
            "section_key": "hero_video",
            "alt_text": "Homepage background video",
            "bind_to_content": "true",
        },
    )
    assert video_resp.status_code == 200
    body = video_resp.json()
    assert body["media"]["media_kind"] == "video"
    assert body["updated_section"]["section_key"] == "hero_video"
    assert body["updated_section"]["media_url"] == body["media"]["public_url"]

    # 2. Signed upload URL for a very large 800 MB video + confirm
    signed = client.post(
        "/api/media/upload-url",
        headers=headers,
        json={
            "file_name": "4k-showcase.mov",
            "mime_type": "video/quicktime",
            "size_bytes": 800 * 1024 * 1024,
            "section_key": "showcase",
        },
    )
    assert signed.status_code == 200
    signed_data = signed.json()
    assert "signed_upload_url" in signed_data

    confirm = client.post(
        "/api/media/confirm",
        headers=headers,
        json={
            "file_name": "4k-showcase.mov",
            "storage_path": signed_data["storage_path"],
            "public_url": signed_data["public_url"],
            "mime_type": "video/quicktime",
            "size_bytes": 800 * 1024 * 1024,
            "section_key": "showcase",
            "bind_to_content": True,
        },
    )
    assert confirm.status_code == 200
    assert confirm.json()["updated_section"]["media_size_bytes"] == 800 * 1024 * 1024

    # 3. Reject unsupported file types
    bad_file = client.post(
        "/api/media/upload",
        headers=headers,
        files={"file": ("script.exe", b"MZ...", "application/x-msdownload")},
    )
    assert bad_file.status_code == 415


def test_ip_traffic_tracking_summary_and_visitors(client: TestClient):
    token = _login(client)
    admin_headers = {"Authorization": f"Bearer {token}"}

    # Visitor 1 opens / and /contact
    client.post(
        "/api/tracking/visit",
        json={"page_path": "/", "referrer": "https://google.com"},
        headers={"X-Forwarded-For": "203.0.113.10", "User-Agent": "Mozilla/5.0 Chrome/122.0"},
    )
    client.post(
        "/api/tracking/visit",
        json={"page_path": "/contact"},
        headers={"X-Forwarded-For": "203.0.113.10", "User-Agent": "Mozilla/5.0 Chrome/122.0"},
    )
    # Visitor 2 on mobile opens /
    client.post(
        "/api/tracking/visit",
        json={"page_path": "/"},
        headers={"CF-Connecting-IP": "198.51.100.77", "User-Agent": "Mozilla/5.0 (iPhone; Mobile)"},
    )

    summary = client.get("/api/tracking/summary", headers=admin_headers)
    assert summary.status_code == 200
    s = summary.json()
    assert s["total_visits"] == 3
    assert s["unique_visitors_by_ip"] == 2
    assert s["device_breakdown"]["desktop"] == 2
    assert s["device_breakdown"]["mobile"] == 1

    visitors = client.get("/api/tracking/visitors", headers=admin_headers).json()
    assert visitors["total_unique_ips"] == 2


def test_contact_enquiry_resend_and_12_templates(client: TestClient, monkeypatch):
    token = _login(client)
    headers = {"Authorization": f"Bearer {token}"}

    # Verify 12 templates are present
    tpl_resp = client.get("/api/emails/templates", headers=headers)
    assert tpl_resp.status_code == 200
    templates = tpl_resp.json()["templates"]
    assert len(templates) == 12
    slugs = {t["slug"] for t in templates}
    assert {
        "welcome",
        "unsubscribe",
        "enquiry_client_notification",
        "enquiry_user_auto_reply",
        "contact_client_notification",
        "contact_user_reply",
        "custom_reply",
        "quote_proposal",
        "appointment_confirmation",
        "follow_up",
        "thank_you_feedback",
        "newsletter_announcement",
    }.issubset(slugs)

    # Preview a template
    prev = client.post(
        "/api/emails/templates/quote_proposal/preview",
        headers=headers,
        json={"variables": {"name": "Jordan", "quote_amount": "$4,200"}},
    )
    assert prev.status_code == 200
    assert "$4,200" in prev.json()["html"]

    # Enable mocked Resend API key and verify contact + enquiry send straight to client & auto-reply user
    monkeypatch.setenv("RESEND_API_KEY", "re_test_123456")
    get_settings.cache_clear()

    with patch("app.services.resend_client.httpx.AsyncClient") as mock_client_cls:
        mock_response = MagicMock()
        mock_response.is_success = True
        mock_response.json.return_value = {"id": "re_msg_001"}

        mock_http = AsyncMock()
        mock_http.post = AsyncMock(return_value=mock_response)
        mock_client_cls.return_value.__aenter__.return_value = mock_http

        contact_resp = client.post(
            "/api/forms/contact",
            json={
                "name": "Sarah Lee",
                "email": "sarah@customer.com",
                "subject": "Question",
                "message": "Hello, what are your hours?",
            },
        )
        assert contact_resp.status_code == 200
        assert contact_resp.json()["client_notification_status"] == "sent"
        assert contact_resp.json()["user_auto_reply_status"] == "sent"
        assert mock_http.post.call_count == 2

        enquiry_resp = client.post(
            "/api/forms/enquiry",
            json={
                "name": "Mark",
                "email": "mark@company.com",
                "service_interest": "Custom Build",
                "budget": "$10k",
                "message": "Need a full redesign.",
            },
        )
        assert enquiry_resp.status_code == 200
        sub_id = enquiry_resp.json()["submission_id"]

        # Admin replies directly from CMS
        reply_resp = client.post(
            f"/api/admin/submissions/{sub_id}/reply",
            headers=headers,
            json={"reply_message": "Hi Mark, let's schedule a call tomorrow!"},
        )
        assert reply_resp.status_code == 200
        assert reply_resp.json()["submission"]["status"] == "replied"

        # Subscribe & Unsubscribe flow
        sub_resp = client.post(
            "/api/subscribers/subscribe",
            json={"email": "fan@example.com", "name": "Fan"},
        )
        assert sub_resp.status_code == 200
        unsub_token = sub_resp.json()["subscriber"]["unsubscribe_token"]

        unsub_resp = client.get(f"/api/subscribers/unsubscribe?token={unsub_token}")
        assert unsub_resp.status_code == 200
        assert "unsubscribed" in unsub_resp.json()["message"].lower()

    logs = client.get("/api/emails/logs", headers=headers).json()
    assert logs["count"] >= 7
