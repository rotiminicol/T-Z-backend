from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import AdminSession, require_cms_admin
from app.core.config import Settings, get_settings
from app.core.security import extract_client_ip
from app.models.schemas import (
    ContactFormRequest,
    EnquiryFormRequest,
    SubmissionReplyRequest,
    SubmissionStatusUpdate,
)
from app.services.resend_client import ResendEmailService
from app.services.store import get_store

router = APIRouter(tags=["Contact & Enquiry Forms"])


@router.post("/forms/contact")
async def submit_contact_form(
    body: ContactFormRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """
    Public Contact Us endpoint:
    1. Saves the submission in Supabase (`submissions`).
    2. Emails the client directly (`CLIENT_NOTIFICATION_EMAIL`) with Reply-To set to the user.
    3. Sends an automatic confirmation reply (`contact_user_reply`) to the user.
    """
    ip_address = extract_client_ip(request)
    store = get_store(settings)
    mailer = ResendEmailService(settings, store)

    submission = await store.create_submission(
        {
            "submission_type": "contact",
            "name": body.name,
            "email": str(body.email),
            "phone": body.phone or "N/A",
            "subject": body.subject or "General Contact",
            "service_interest": None,
            "budget": None,
            "message": body.message,
            "metadata": body.metadata,
            "ip_address": ip_address,
        }
    )

    variables = {
        "name": body.name,
        "email": str(body.email),
        "phone": body.phone or "Not provided",
        "subject": body.subject or "General Contact",
        "message": body.message,
        "ip_address": ip_address,
    }

    client_alert = await mailer.send_template(
        template_slug="contact_client_notification",
        to_email=settings.CLIENT_NOTIFICATION_EMAIL,
        variables=variables,
        reply_to=str(body.email),
        metadata={"submission_id": submission["id"], "type": "contact_client_alert"},
    )

    user_reply = await mailer.send_template(
        template_slug="contact_user_reply",
        to_email=str(body.email),
        variables=variables,
        metadata={"submission_id": submission["id"], "type": "contact_user_reply"},
    )

    return {
        "success": True,
        "submission_id": submission["id"],
        "client_notification_status": client_alert["status"],
        "user_auto_reply_status": user_reply["status"],
    }


@router.post("/forms/enquiry")
async def submit_enquiry_form(
    body: EnquiryFormRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """
    Public Enquiry endpoint:
    1. Saves the enquiry in Supabase (`submissions`).
    2. Emails the client directly (`CLIENT_NOTIFICATION_EMAIL`) with Reply-To set to the user.
    3. Sends an automatic confirmation reply (`enquiry_user_auto_reply`) to the user.
    """
    ip_address = extract_client_ip(request)
    store = get_store(settings)
    mailer = ResendEmailService(settings, store)

    submission = await store.create_submission(
        {
            "submission_type": "enquiry",
            "name": body.name,
            "email": str(body.email),
            "phone": body.phone or "N/A",
            "subject": body.subject or "Website Enquiry",
            "service_interest": body.service_interest or "General",
            "budget": body.budget or "Not specified",
            "message": body.message,
            "metadata": body.metadata,
            "ip_address": ip_address,
        }
    )

    variables = {
        "name": body.name,
        "email": str(body.email),
        "phone": body.phone or "Not provided",
        "service_interest": body.service_interest or "General",
        "budget": body.budget or "Not specified",
        "subject": body.subject or "Website Enquiry",
        "message": body.message,
        "ip_address": ip_address,
    }

    client_alert = await mailer.send_template(
        template_slug="enquiry_client_notification",
        to_email=settings.CLIENT_NOTIFICATION_EMAIL,
        variables=variables,
        reply_to=str(body.email),
        metadata={"submission_id": submission["id"], "type": "enquiry_client_alert"},
    )

    user_reply = await mailer.send_template(
        template_slug="enquiry_user_auto_reply",
        to_email=str(body.email),
        variables=variables,
        metadata={"submission_id": submission["id"], "type": "enquiry_user_reply"},
    )

    return {
        "success": True,
        "submission_id": submission["id"],
        "client_notification_status": client_alert["status"],
        "user_auto_reply_status": user_reply["status"],
    }


@router.get("/admin/submissions")
async def list_submissions(
    submission_type: Optional[str] = Query(default=None, pattern="^(contact|enquiry)$"),
    status_filter: Optional[str] = Query(default=None, alias="status", pattern="^(new|replied|archived)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """CMS Inbox: view all contact and enquiry submissions."""
    store = get_store(settings)
    items, total = await store.list_submissions(
        submission_type=submission_type,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.patch("/admin/submissions/{submission_id}")
async def update_submission_status(
    submission_id: str,
    body: SubmissionStatusUpdate,
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    store = get_store(settings)
    patch: Dict[str, Any] = {"status": body.status}
    if body.status == "replied":
        patch["replied_at"] = datetime.now(timezone.utc).isoformat()
    updated = await store.update_submission(submission_id, patch)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")
    return {"success": True, "submission": updated}


@router.post("/admin/submissions/{submission_id}/reply")
async def reply_to_submission(
    submission_id: str,
    body: SubmissionReplyRequest,
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Reply directly to a customer's contact or enquiry submission from the CMS via Resend."""
    store = get_store(settings)
    submission = await store.get_submission(submission_id)
    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")

    mailer = ResendEmailService(settings, store)
    variables = {
        "name": submission["name"],
        "email": submission["email"],
        "subject": body.subject or submission.get("subject") or "Your message",
        "reply_message": body.reply_message,
        **body.variables,
    }
    send_res = await mailer.send_template(
        template_slug=body.template_slug,
        to_email=submission["email"],
        variables=variables,
        subject_override=body.subject,
        metadata={"submission_id": submission_id, "type": "cms_direct_reply"},
    )

    updated = await store.update_submission(
        submission_id,
        {"status": "replied", "replied_at": datetime.now(timezone.utc).isoformat()},
    )
    return {
        "success": True,
        "email_result": send_res,
        "submission": updated,
    }
