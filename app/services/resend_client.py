from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException, status

from app.core.config import Settings
from app.templates.emails.defaults import DEFAULT_EMAIL_TEMPLATES, render_template_string


class ResendEmailService:
    """Async wrapper over the Resend REST API with template rendering & Supabase logging."""

    RESEND_API_URL = "https://api.resend.com/emails"

    def __init__(self, settings: Settings, store: Any) -> None:
        self.settings = settings
        self.store = store

    def _base_variables(self) -> Dict[str, Any]:
        return {
            "brand_name": self.settings.BRAND_NAME,
            "support_email": self.settings.SUPPORT_EMAIL,
            "site_url": self.settings.PUBLIC_SITE_URL,
            "year": str(datetime.now(timezone.utc).year),
        }

    async def ensure_default_templates(self) -> None:
        await self.store.bootstrap_email_templates(DEFAULT_EMAIL_TEMPLATES)

    async def get_template_or_404(self, slug: str) -> Dict[str, Any]:
        await self.ensure_default_templates()
        tpl = await self.store.get_email_template(slug)
        if not tpl:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Email template '{slug}' not found",
            )
        return tpl

    def render_template(self, template: Dict[str, Any], variables: Dict[str, Any]) -> Dict[str, str]:
        merged = {**self._base_variables(), **variables}
        subject = render_template_string(template["subject_template"], merged, escape_html=False)
        html_body = render_template_string(template["html_template"], merged, escape_html=True)
        text_body = render_template_string(template["text_template"], merged, escape_html=False)
        return {
            "subject": subject,
            "html": html_body,
            "text": text_body,
        }

    async def send_raw_email(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        reply_to: Optional[str] = None,
        template_slug: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not self.settings.resend_configured:
            if self.settings.APP_ENV.lower() == "production":
                await self.store.log_email(
                    {
                        "template_slug": template_slug,
                        "recipient_email": to_email,
                        "subject": subject,
                        "status": "failed",
                        "error_message": "RESEND_API_KEY is not configured",
                        "metadata": metadata or {},
                    }
                )
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Resend API key is not configured.",
                )

            log_row = await self.store.log_email(
                {
                    "template_slug": template_slug,
                    "recipient_email": to_email,
                    "subject": subject,
                    "status": "skipped",
                    "resend_email_id": None,
                    "error_message": "Skipped in dev mode because RESEND_API_KEY is empty",
                    "metadata": metadata or {},
                }
            )
            return {"status": "skipped_dev", "resend_email_id": None, "log": log_row}

        payload: Dict[str, Any] = {
            "from": self.settings.RESEND_FROM_EMAIL,
            "to": [to_email],
            "subject": subject,
            "html": html_body,
            "text": text_body,
        }
        effective_reply_to = reply_to or self.settings.RESEND_REPLY_TO_EMAIL
        if effective_reply_to:
            payload["reply_to"] = effective_reply_to

        headers = {
            "Authorization": f"Bearer {self.settings.RESEND_API_KEY}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(self.RESEND_API_URL, headers=headers, json=payload)

            if not resp.is_success:
                err_text = resp.text
                await self.store.log_email(
                    {
                        "template_slug": template_slug,
                        "recipient_email": to_email,
                        "subject": subject,
                        "status": "failed",
                        "error_message": err_text[:500],
                        "metadata": metadata or {},
                    }
                )
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Resend API error: {err_text}",
                )

            res_json = resp.json()
            resend_id = res_json.get("id")
            log_row = await self.store.log_email(
                {
                    "template_slug": template_slug,
                    "recipient_email": to_email,
                    "subject": subject,
                    "status": "sent",
                    "resend_email_id": resend_id,
                    "error_message": None,
                    "metadata": metadata or {},
                }
            )
            return {"status": "sent", "resend_email_id": resend_id, "log": log_row}
        except HTTPException:
            raise
        except Exception as exc:
            await self.store.log_email(
                {
                    "template_slug": template_slug,
                    "recipient_email": to_email,
                    "subject": subject,
                    "status": "failed",
                    "error_message": str(exc)[:500],
                    "metadata": metadata or {},
                }
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to send email via Resend: {exc}",
            ) from exc

    async def send_template(
        self,
        template_slug: str,
        to_email: str,
        variables: Dict[str, Any],
        reply_to: Optional[str] = None,
        subject_override: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        tpl = await self.get_template_or_404(template_slug)
        if not tpl.get("is_active", True):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Email template '{template_slug}' is disabled.",
            )
        rendered = self.render_template(tpl, variables)
        subject = subject_override or rendered["subject"]
        return await self.send_raw_email(
            to_email=to_email,
            subject=subject,
            html_body=rendered["html"],
            text_body=rendered["text"],
            reply_to=reply_to,
            template_slug=template_slug,
            metadata=metadata,
        )

    async def list_all_templates(self) -> List[Dict[str, Any]]:
        await self.ensure_default_templates()
        return await self.store.list_email_templates()
