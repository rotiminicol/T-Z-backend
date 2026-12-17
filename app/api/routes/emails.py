import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import AdminSession, require_cms_admin
from app.core.config import Settings, get_settings
from app.models.schemas import (
    EmailPreviewRequest,
    EmailTemplateUpdate,
    SendTemplateEmailRequest,
    SubscribeRequest,
    UnsubscribeRequest,
)
from app.services.resend_client import ResendEmailService
from app.services.store import get_store

router = APIRouter(tags=["Emails, Templates & Subscribers"])


def _build_unsubscribe_url(settings: Settings, token: str) -> str:
    return f"{settings.BACKEND_PUBLIC_URL}{settings.API_PREFIX}/subscribers/unsubscribe?token={token}"


@router.post("/subscribers/subscribe")
async def subscribe(
    body: SubscribeRequest,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Subscribe a customer email and send the Welcome template via Resend."""
    store = get_store(settings)
    mailer = ResendEmailService(settings, store)

    existing = await store.get_subscriber_by_email(str(body.email))
    token = existing["unsubscribe_token"] if existing else secrets.token_urlsafe(24)
    subscriber = await store.upsert_subscriber(
        {
            "email": str(body.email).lower(),
            "name": body.name or (existing.get("name") if existing else "there"),
            "status": "subscribed",
            "unsubscribe_token": token,
            "unsubscribed_at": None,
        }
    )

    email_result = await mailer.send_template(
        template_slug="welcome",
        to_email=subscriber["email"],
        variables={
            "name": subscriber.get("name") or "there",
            "email": subscriber["email"],
            "unsubscribe_url": _build_unsubscribe_url(settings, token),
        },
        metadata={"subscriber_id": subscriber["id"], "type": "welcome"},
    )
    return {
        "success": True,
        "subscriber": subscriber,
        "welcome_email_status": email_result["status"],
    }


async def _perform_unsubscribe(
    token: Optional[str],
    email: Optional[str],
    settings: Settings,
) -> Dict[str, Any]:
    if not token and not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either an unsubscribe token or email address.",
        )

    store = get_store(settings)
    subscriber = (
        await store.get_subscriber_by_token(token)
        if token
        else await store.get_subscriber_by_email(str(email))
    )
    if not subscriber:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscriber not found.",
        )

    updated = await store.upsert_subscriber(
        {
            "email": subscriber["email"],
            "name": subscriber.get("name"),
            "status": "unsubscribed",
            "unsubscribe_token": subscriber["unsubscribe_token"],
            "unsubscribed_at": datetime.now(timezone.utc).isoformat(),
        }
    )

    mailer = ResendEmailService(settings, store)
    email_result = await mailer.send_template(
        template_slug="unsubscribe",
        to_email=updated["email"],
        variables={
            "name": updated.get("name") or "there",
            "email": updated["email"],
        },
        metadata={"subscriber_id": updated["id"], "type": "unsubscribe_confirmation"},
    )
    return {
        "success": True,
        "message": f"{updated['email']} has been unsubscribed.",
        "confirmation_email_status": email_result["status"],
    }


@router.post("/subscribers/unsubscribe")
async def unsubscribe_post(
    body: UnsubscribeRequest,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    return await _perform_unsubscribe(
        body.token, str(body.email) if body.email else None, settings
    )


@router.get("/subscribers/unsubscribe")
async def unsubscribe_get(
    token: Optional[str] = Query(default=None),
    email: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """One-click GET unsubscribe link included in welcome & newsletter emails."""
    return await _perform_unsubscribe(token, email, settings)


@router.get("/subscribers")
async def list_subscribers(
    status_filter: Optional[str] = Query(default=None, alias="status", pattern="^(subscribed|unsubscribed)$"),
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    store = get_store(settings)
    items = await store.list_subscribers(status_filter=status_filter)
    return {"count": len(items), "items": items}


@router.get("/emails/templates")
async def list_email_templates(
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """List all available email templates (12 built-in templates, customizable in DB)."""
    store = get_store(settings)
    mailer = ResendEmailService(settings, store)
    templates = await mailer.list_all_templates()
    return {"count": len(templates), "templates": templates}


@router.get("/emails/templates/{slug}")
async def get_email_template(
    slug: str,
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    store = get_store(settings)
    mailer = ResendEmailService(settings, store)
    return await mailer.get_template_or_404(slug)


@router.put("/emails/templates/{slug}")
async def update_email_template(
    slug: str,
    body: EmailTemplateUpdate,
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Customize an email template's subject, HTML, or text body from the CMS."""
    store = get_store(settings)
    mailer = ResendEmailService(settings, store)
    existing = await mailer.get_template_or_404(slug)

    patch = body.model_dump(exclude_none=True)
    merged = {
        "slug": existing["slug"],
        "name": patch.get("name", existing["name"]),
        "category": patch.get("category", existing["category"]),
        "description": patch.get("description", existing.get("description")),
        "subject_template": patch.get("subject_template", existing["subject_template"]),
        "html_template": patch.get("html_template", existing["html_template"]),
        "text_template": patch.get("text_template", existing["text_template"]),
        "variables": existing.get("variables", []),
        "is_active": patch.get("is_active", existing.get("is_active", True)),
    }
    saved = await store.upsert_email_template(merged)
    return {"success": True, "template": saved}


@router.post("/emails/templates/{slug}/preview")
async def preview_email_template(
    slug: str,
    body: EmailPreviewRequest,
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Render an email template preview with sample or custom variables."""
    store = get_store(settings)
    mailer = ResendEmailService(settings, store)
    tpl = await mailer.get_template_or_404(slug)

    sample_defaults = {
        "name": "Alex Morgan",
        "email": "alex@example.com",
        "phone": "+1 555-0199",
        "subject": "Website Redesign Project",
        "service_interest": "Web Design & Development",
        "budget": "$5,000 - $10,000",
        "message": "Hi team, we would love to discuss our upcoming launch.",
        "reply_message": "Thank you for reaching out! We would be happy to help.",
        "ip_address": "203.0.113.42",
        "project_title": "Brand Website Launch",
        "quote_amount": "$6,500",
        "timeline": "4 Weeks",
        "valid_until": "30 Days",
        "notes": "Includes CMS setup, responsive design, and analytics.",
        "appointment_date": "Next Tuesday",
        "appointment_time": "10:00 AM",
        "meeting_location": "Google Meet (link attached)",
        "topic": "your project enquiry",
        "custom_note": "Let us know if you would like to schedule a quick call this week.",
        "feedback_url": f"{settings.PUBLIC_SITE_URL}/feedback",
        "headline": "Exciting New Updates from Us",
        "body_content": "We just launched our new collection and wanted to share it with you first.",
        "cta_label": "Explore Now",
        "cta_url": settings.PUBLIC_SITE_URL,
        "unsubscribe_url": _build_unsubscribe_url(settings, "sample-preview-token"),
    }
    rendered = mailer.render_template(tpl, {**sample_defaults, **body.variables})
    return {"slug": slug, **rendered}


@router.post("/emails/send")
async def send_template_email(
    body: SendTemplateEmailRequest,
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """
    Send any of the email templates via Resend:
    - Either to a specific `to_email`
    - Or broadcast to all active subscribers (`send_to_all_subscribers=true`)
    """
    if not body.to_email and not body.send_to_all_subscribers:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either 'to_email' or set 'send_to_all_subscribers' to true.",
        )

    store = get_store(settings)
    mailer = ResendEmailService(settings, store)

    if body.to_email:
        res = await mailer.send_template(
            template_slug=body.template_slug,
            to_email=str(body.to_email),
            variables=body.variables,
            reply_to=str(body.reply_to) if body.reply_to else None,
            metadata={"mode": "single_send"},
        )
        return {"success": True, "sent_count": 1, "results": [res]}

    subscribers = await store.list_subscribers(status_filter="subscribed")
    results: List[Dict[str, Any]] = []
    for sub in subscribers:
        per_user_vars = {
            "name": sub.get("name") or "there",
            "email": sub["email"],
            "unsubscribe_url": _build_unsubscribe_url(settings, sub["unsubscribe_token"]),
            **body.variables,
        }
        res = await mailer.send_template(
            template_slug=body.template_slug,
            to_email=sub["email"],
            variables=per_user_vars,
            reply_to=str(body.reply_to) if body.reply_to else None,
            metadata={"mode": "broadcast", "subscriber_id": sub["id"]},
        )
        results.append({"email": sub["email"], "status": res["status"], "resend_email_id": res.get("resend_email_id")})

    return {"success": True, "sent_count": len(results), "results": results}


@router.get("/emails/logs")
async def list_email_logs(
    limit: int = Query(default=100, ge=1, le=500),
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    store = get_store(settings)
    logs = await store.list_email_logs(limit=limit)
    return {"count": len(logs), "logs": logs}
