import html
import re
from typing import Any, Dict, List

PLACEHOLDER_PATTERN = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


def _wrap_html_layout(title: str, body_html: str, footer_note: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(title)}</title>
</head>
<body style="margin:0;padding:0;background-color:#f4f5f7;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#111827;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;width:100%;background:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #e5e7eb;">
          <tr>
            <td style="background:#111827;padding:24px 32px;color:#ffffff;">
              <h1 style="margin:0;font-size:20px;font-weight:700;letter-spacing:-0.01em;">{{{{brand_name}}}}</h1>
            </td>
          </tr>
          <tr>
            <td style="padding:32px;font-size:15px;line-height:1.65;color:#1f2937;">
              {body_html}
            </td>
          </tr>
          <tr>
            <td style="padding:20px 32px;background:#f9fafb;border-top:1px solid #e5e7eb;font-size:12px;line-height:1.5;color:#6b7280;">
              <p style="margin:0 0 6px 0;">&copy; {{{{year}}}} {{{{brand_name}}}}. All rights reserved.</p>
              <p style="margin:0;">Need help? Contact us at <a href="mailto:{{{{support_email}}}}" style="color:#2563eb;text-decoration:none;">{{{{support_email}}}}</a></p>
              {footer_note}
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


DEFAULT_EMAIL_TEMPLATES: List[Dict[str, Any]] = [
    {
        "slug": "welcome",
        "name": "Welcome Email",
        "category": "subscriber",
        "description": "Sent to new customers or newsletter subscribers when they join.",
        "subject_template": "Welcome to {{brand_name}}, {{name}}!",
        "html_template": _wrap_html_layout(
            "Welcome to {{brand_name}}",
            """
            <h2 style="margin:0 0 16px 0;font-size:22px;color:#111827;">Welcome aboard, {{name}}!</h2>
            <p style="margin:0 0 14px 0;">Thank you for connecting with <strong>{{brand_name}}</strong>. We are thrilled to have you with us.</p>
            <p style="margin:0 0 24px 0;">You will receive updates, new releases, and helpful resources directly in your inbox.</p>
            <p style="margin:0 0 24px 0;">
              <a href="{{site_url}}" style="display:inline-block;padding:12px 22px;background:#111827;color:#ffffff;text-decoration:none;border-radius:8px;font-weight:600;">Visit Our Website</a>
            </p>
            <p style="margin:0;color:#4b5563;">Warm regards,<br/>The {{brand_name}} Team</p>
            """,
            footer_note='<p style="margin:8px 0 0 0;">Don\'t want these emails? <a href="{{unsubscribe_url}}" style="color:#6b7280;">Unsubscribe here</a>.</p>',
        ),
        "text_template": (
            "Welcome to {{brand_name}}, {{name}}!\n\n"
            "Thank you for connecting with {{brand_name}}. We are thrilled to have you with us.\n"
            "Visit our website: {{site_url}}\n\n"
            "Unsubscribe anytime: {{unsubscribe_url}}\n\n"
            "Warm regards,\nThe {{brand_name}} Team"
        ),
        "variables": ["brand_name", "name", "site_url", "unsubscribe_url", "support_email", "year"],
        "is_active": True,
    },
    {
        "slug": "unsubscribe",
        "name": "Unsubscribe Confirmation",
        "category": "subscriber",
        "description": "Sent after a user unsubscribes to confirm they have been removed.",
        "subject_template": "You have been unsubscribed from {{brand_name}}",
        "html_template": _wrap_html_layout(
            "Unsubscribed",
            """
            <h2 style="margin:0 0 16px 0;font-size:20px;color:#111827;">You've been unsubscribed</h2>
            <p style="margin:0 0 14px 0;">Hi {{name}},</p>
            <p style="margin:0 0 14px 0;">This confirms that <strong>{{email}}</strong> has been removed from our mailing list and will no longer receive promotional or newsletter updates from {{brand_name}}.</p>
            <p style="margin:0 0 24px 0;">Note: If you submit a direct contact or enquiry form in the future, we will still reply to that specific request.</p>
            <p style="margin:0;">Changed your mind? Visit <a href="{{site_url}}" style="color:#2563eb;">{{site_url}}</a> anytime to re-subscribe.</p>
            """,
        ),
        "text_template": (
            "Hi {{name}},\n\n"
            "This confirms that {{email}} has been unsubscribed from {{brand_name}} emails.\n"
            "If you change your mind, you can re-subscribe anytime at {{site_url}}.\n\n"
            "Regards,\nThe {{brand_name}} Team"
        ),
        "variables": ["brand_name", "name", "email", "site_url", "support_email", "year"],
        "is_active": True,
    },
    {
        "slug": "enquiry_client_notification",
        "name": "New Enquiry Alert (Client)",
        "category": "client_alert",
        "description": "Sent straight to the client's inbox whenever someone submits the Enquiry page.",
        "subject_template": "[New Enquiry] {{subject}} — from {{name}}",
        "html_template": _wrap_html_layout(
            "New Website Enquiry",
            """
            <h2 style="margin:0 0 12px 0;font-size:20px;color:#111827;">New Customer Enquiry Received</h2>
            <p style="margin:0 0 18px 0;color:#4b5563;">Someone submitted the Enquiry form on your website. Hit <strong>Reply</strong> to respond directly to the customer.</p>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="8" style="border:1px solid #e5e7eb;border-radius:8px;background:#f9fafb;margin-bottom:20px;font-size:14px;">
              <tr><td style="font-weight:600;width:150px;">Name</td><td>{{name}}</td></tr>
              <tr><td style="font-weight:600;">Email</td><td><a href="mailto:{{email}}" style="color:#2563eb;">{{email}}</a></td></tr>
              <tr><td style="font-weight:600;">Phone</td><td>{{phone}}</td></tr>
              <tr><td style="font-weight:600;">Service Interest</td><td>{{service_interest}}</td></tr>
              <tr><td style="font-weight:600;">Estimated Budget</td><td>{{budget}}</td></tr>
              <tr><td style="font-weight:600;">Subject</td><td>{{subject}}</td></tr>
              <tr><td style="font-weight:600;">Visitor IP</td><td>{{ip_address}}</td></tr>
            </table>
            <p style="margin:0 0 6px 0;font-weight:600;">Message:</p>
            <div style="padding:14px;background:#ffffff;border:1px solid #e5e7eb;border-radius:8px;white-space:pre-wrap;">{{message}}</div>
            """,
        ),
        "text_template": (
            "New Customer Enquiry Received\n\n"
            "Name: {{name}}\n"
            "Email: {{email}}\n"
            "Phone: {{phone}}\n"
            "Service Interest: {{service_interest}}\n"
            "Budget: {{budget}}\n"
            "Subject: {{subject}}\n"
            "Visitor IP: {{ip_address}}\n\n"
            "Message:\n{{message}}"
        ),
        "variables": [
            "brand_name", "name", "email", "phone", "service_interest",
            "budget", "subject", "message", "ip_address", "support_email", "year",
        ],
        "is_active": True,
    },
    {
        "slug": "enquiry_user_auto_reply",
        "name": "Enquiry Auto-Reply (Customer)",
        "category": "customer",
        "description": "Automatic confirmation sent to the user right after submitting an enquiry.",
        "subject_template": "We received your enquiry — {{brand_name}}",
        "html_template": _wrap_html_layout(
            "Enquiry Received",
            """
            <h2 style="margin:0 0 16px 0;font-size:20px;color:#111827;">Thanks for your enquiry, {{name}}!</h2>
            <p style="margin:0 0 14px 0;">We have received your enquiry regarding <strong>{{service_interest}}</strong> and a member of our team will get back to you within 1 business day.</p>
            <div style="padding:14px;background:#f9fafb;border-left:4px solid #111827;border-radius:4px;margin:0 0 20px 0;">
              <p style="margin:0 0 6px 0;font-weight:600;">Your enquiry summary:</p>
              <p style="margin:0;white-space:pre-wrap;color:#374151;">{{message}}</p>
            </div>
            <p style="margin:0;">If you need to add more details, simply reply to this email.</p>
            """,
        ),
        "text_template": (
            "Thanks for your enquiry, {{name}}!\n\n"
            "We have received your enquiry regarding {{service_interest}} and will get back to you within 1 business day.\n\n"
            "Your summary:\n{{message}}\n\n"
            "Best regards,\nThe {{brand_name}} Team"
        ),
        "variables": ["brand_name", "name", "service_interest", "message", "support_email", "year"],
        "is_active": True,
    },
    {
        "slug": "contact_client_notification",
        "name": "New Contact Message Alert (Client)",
        "category": "client_alert",
        "description": "Sent straight to the client's inbox whenever someone submits the Contact Us page.",
        "subject_template": "[Contact Us] {{subject}} — from {{name}}",
        "html_template": _wrap_html_layout(
            "New Contact Message",
            """
            <h2 style="margin:0 0 12px 0;font-size:20px;color:#111827;">New Contact Form Message</h2>
            <p style="margin:0 0 18px 0;color:#4b5563;">Someone reached out through your Contact Us page. Reply directly to email them back.</p>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="8" style="border:1px solid #e5e7eb;border-radius:8px;background:#f9fafb;margin-bottom:20px;font-size:14px;">
              <tr><td style="font-weight:600;width:130px;">Name</td><td>{{name}}</td></tr>
              <tr><td style="font-weight:600;">Email</td><td><a href="mailto:{{email}}" style="color:#2563eb;">{{email}}</a></td></tr>
              <tr><td style="font-weight:600;">Phone</td><td>{{phone}}</td></tr>
              <tr><td style="font-weight:600;">Subject</td><td>{{subject}}</td></tr>
              <tr><td style="font-weight:600;">Visitor IP</td><td>{{ip_address}}</td></tr>
            </table>
            <p style="margin:0 0 6px 0;font-weight:600;">Message:</p>
            <div style="padding:14px;background:#ffffff;border:1px solid #e5e7eb;border-radius:8px;white-space:pre-wrap;">{{message}}</div>
            """,
        ),
        "text_template": (
            "New Contact Form Message\n\n"
            "Name: {{name}}\n"
            "Email: {{email}}\n"
            "Phone: {{phone}}\n"
            "Subject: {{subject}}\n"
            "Visitor IP: {{ip_address}}\n\n"
            "Message:\n{{message}}"
        ),
        "variables": ["brand_name", "name", "email", "phone", "subject", "message", "ip_address", "support_email", "year"],
        "is_active": True,
    },
    {
        "slug": "contact_user_reply",
        "name": "Contact Auto-Reply (Customer)",
        "category": "customer",
        "description": "Automatic confirmation reply sent to users who fill out the Contact Us form.",
        "subject_template": "Thanks for contacting {{brand_name}}",
        "html_template": _wrap_html_layout(
            "Thanks for Contacting Us",
            """
            <h2 style="margin:0 0 16px 0;font-size:20px;color:#111827;">Hi {{name}}, we got your message!</h2>
            <p style="margin:0 0 14px 0;">Thank you for reaching out to <strong>{{brand_name}}</strong>. Our team is reviewing your message and will reply shortly.</p>
            <div style="padding:14px;background:#f9fafb;border-left:4px solid #111827;border-radius:4px;margin:0 0 20px 0;">
              <p style="margin:0 0 6px 0;font-weight:600;">Subject: {{subject}}</p>
              <p style="margin:0;white-space:pre-wrap;color:#374151;">{{message}}</p>
            </div>
            <p style="margin:0;">Best regards,<br/>The {{brand_name}} Team</p>
            """,
        ),
        "text_template": (
            "Hi {{name}},\n\n"
            "Thank you for reaching out to {{brand_name}}. Our team has received your message and will reply shortly.\n\n"
            "Subject: {{subject}}\n"
            "Message:\n{{message}}\n\n"
            "Best regards,\nThe {{brand_name}} Team"
        ),
        "variables": ["brand_name", "name", "subject", "message", "support_email", "year"],
        "is_active": True,
    },
    {
        "slug": "custom_reply",
        "name": "CMS Direct Customer Reply",
        "category": "customer",
        "description": "Sent from the CMS when the client replies directly to an enquiry or contact submission.",
        "subject_template": "Re: {{subject}} — {{brand_name}}",
        "html_template": _wrap_html_layout(
            "Reply from {{brand_name}}",
            """
            <p style="margin:0 0 14px 0;">Hi {{name}},</p>
            <div style="margin:0 0 20px 0;white-space:pre-wrap;">{{reply_message}}</div>
            <p style="margin:0;color:#4b5563;">Best regards,<br/>{{brand_name}}</p>
            """,
        ),
        "text_template": "Hi {{name}},\n\n{{reply_message}}\n\nBest regards,\n{{brand_name}}",
        "variables": ["brand_name", "name", "subject", "reply_message", "support_email", "year"],
        "is_active": True,
    },
    {
        "slug": "quote_proposal",
        "name": "Quote / Proposal Follow-Up",
        "category": "sales",
        "description": "Send a project estimate, quote, or proposal summary to a prospective customer.",
        "subject_template": "Your Quote from {{brand_name}} — {{project_title}}",
        "html_template": _wrap_html_layout(
            "Your Quote & Proposal",
            """
            <h2 style="margin:0 0 16px 0;font-size:20px;color:#111827;">Proposal for {{project_title}}</h2>
            <p style="margin:0 0 14px 0;">Hi {{name}},</p>
            <p style="margin:0 0 14px 0;">Thank you for your interest in working with {{brand_name}}. Below is your tailored quote summary:</p>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="8" style="border:1px solid #e5e7eb;border-radius:8px;background:#f9fafb;margin-bottom:20px;font-size:14px;">
              <tr><td style="font-weight:600;width:150px;">Project / Scope</td><td>{{project_title}}</td></tr>
              <tr><td style="font-weight:600;">Estimated Price</td><td>{{quote_amount}}</td></tr>
              <tr><td style="font-weight:600;">Timeline</td><td>{{timeline}}</td></tr>
              <tr><td style="font-weight:600;">Valid Until</td><td>{{valid_until}}</td></tr>
            </table>
            <p style="margin:0 0 20px 0;white-space:pre-wrap;">{{notes}}</p>
            <p style="margin:0;">Reply to this email whenever you're ready to get started.</p>
            """,
        ),
        "text_template": (
            "Hi {{name}},\n\n"
            "Here is your proposal from {{brand_name}}:\n"
            "Project: {{project_title}}\n"
            "Estimated Price: {{quote_amount}}\n"
            "Timeline: {{timeline}}\n"
            "Valid Until: {{valid_until}}\n\n"
            "{{notes}}\n\n"
            "Reply to this email when you're ready to proceed.\n{{brand_name}}"
        ),
        "variables": [
            "brand_name", "name", "project_title", "quote_amount",
            "timeline", "valid_until", "notes", "support_email", "year",
        ],
        "is_active": True,
    },
    {
        "slug": "appointment_confirmation",
        "name": "Consultation / Booking Confirmation",
        "category": "scheduling",
        "description": "Confirm a scheduled call, consultation, or in-person appointment with a customer.",
        "subject_template": "Booking Confirmed: {{appointment_date}} at {{appointment_time}}",
        "html_template": _wrap_html_layout(
            "Appointment Confirmed",
            """
            <h2 style="margin:0 0 16px 0;font-size:20px;color:#111827;">Your appointment is confirmed</h2>
            <p style="margin:0 0 14px 0;">Hi {{name}}, we look forward to speaking with you!</p>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="8" style="border:1px solid #e5e7eb;border-radius:8px;background:#f9fafb;margin-bottom:20px;font-size:14px;">
              <tr><td style="font-weight:600;width:140px;">Date</td><td>{{appointment_date}}</td></tr>
              <tr><td style="font-weight:600;">Time</td><td>{{appointment_time}}</td></tr>
              <tr><td style="font-weight:600;">Location / Link</td><td>{{meeting_location}}</td></tr>
            </table>
            <p style="margin:0;">Need to reschedule? Reply to this email or contact {{support_email}}.</p>
            """,
        ),
        "text_template": (
            "Hi {{name}},\n\n"
            "Your appointment with {{brand_name}} is confirmed:\n"
            "Date: {{appointment_date}}\n"
            "Time: {{appointment_time}}\n"
            "Location / Link: {{meeting_location}}\n\n"
            "Need to reschedule? Contact {{support_email}}."
        ),
        "variables": [
            "brand_name", "name", "appointment_date", "appointment_time",
            "meeting_location", "support_email", "year",
        ],
        "is_active": True,
    },
    {
        "slug": "follow_up",
        "name": "Customer Follow-Up",
        "category": "sales",
        "description": "Check in with a customer a few days after an enquiry or consultation.",
        "subject_template": "Checking in — {{brand_name}}",
        "html_template": _wrap_html_layout(
            "Following Up",
            """
            <h2 style="margin:0 0 16px 0;font-size:20px;color:#111827;">Just checking in, {{name}}</h2>
            <p style="margin:0 0 14px 0;">We wanted to follow up on our recent conversation regarding <strong>{{topic}}</strong> and see if you had any questions.</p>
            <p style="margin:0 0 20px 0;white-space:pre-wrap;">{{custom_note}}</p>
            <p style="margin:0;">Whenever you are ready, simply reply to this email and we'll be happy to help.</p>
            """,
        ),
        "text_template": (
            "Hi {{name}},\n\n"
            "We wanted to follow up on {{topic}} and see if you had any questions.\n\n"
            "{{custom_note}}\n\n"
            "Reply anytime — we're here to help.\n{{brand_name}}"
        ),
        "variables": ["brand_name", "name", "topic", "custom_note", "support_email", "year"],
        "is_active": True,
    },
    {
        "slug": "thank_you_feedback",
        "name": "Thank You & Feedback Request",
        "category": "customer",
        "description": "Thank a customer after project completion or service delivery and invite feedback.",
        "subject_template": "Thank you from {{brand_name}}!",
        "html_template": _wrap_html_layout(
            "Thank You!",
            """
            <h2 style="margin:0 0 16px 0;font-size:20px;color:#111827;">Thank you for choosing {{brand_name}}, {{name}}!</h2>
            <p style="margin:0 0 14px 0;">It was a pleasure working with you. Your feedback helps us continue improving our experience.</p>
            <p style="margin:0 0 24px 0;">
              <a href="{{feedback_url}}" style="display:inline-block;padding:12px 22px;background:#111827;color:#ffffff;text-decoration:none;border-radius:8px;font-weight:600;">Share Quick Feedback</a>
            </p>
            <p style="margin:0;">Thank you again for your trust in us!</p>
            """,
        ),
        "text_template": (
            "Hi {{name}},\n\n"
            "Thank you for choosing {{brand_name}}! We'd love to hear your feedback: {{feedback_url}}\n\n"
            "Best regards,\nThe {{brand_name}} Team"
        ),
        "variables": ["brand_name", "name", "feedback_url", "support_email", "year"],
        "is_active": True,
    },
    {
        "slug": "newsletter_announcement",
        "name": "Newsletter / Announcement / Offer",
        "category": "marketing",
        "description": "Send company news, seasonal offers, or product launches to subscribers.",
        "subject_template": "{{headline}} — {{brand_name}}",
        "html_template": _wrap_html_layout(
            "{{headline}}",
            """
            <h2 style="margin:0 0 16px 0;font-size:22px;color:#111827;">{{headline}}</h2>
            <p style="margin:0 0 14px 0;">Hi {{name}},</p>
            <div style="margin:0 0 24px 0;white-space:pre-wrap;">{{body_content}}</div>
            <p style="margin:0 0 24px 0;">
              <a href="{{cta_url}}" style="display:inline-block;padding:12px 22px;background:#111827;color:#ffffff;text-decoration:none;border-radius:8px;font-weight:600;">{{cta_label}}</a>
            </p>
            """,
            footer_note='<p style="margin:8px 0 0 0;">Don\'t want these announcements? <a href="{{unsubscribe_url}}" style="color:#6b7280;">Unsubscribe</a>.</p>',
        ),
        "text_template": (
            "{{headline}}\n\n"
            "Hi {{name}},\n\n"
            "{{body_content}}\n\n"
            "{{cta_label}}: {{cta_url}}\n\n"
            "Unsubscribe: {{unsubscribe_url}}"
        ),
        "variables": [
            "brand_name", "name", "headline", "body_content",
            "cta_label", "cta_url", "unsubscribe_url", "support_email", "year",
        ],
        "is_active": True,
    },
]


def render_template_string(template: str, variables: Dict[str, Any], escape_html: bool = False) -> str:
    """Replace {{key}} placeholders safely without crashing on missing keys."""

    def _replace(match: re.Match) -> str:
        key = match.group(1)
        val = variables.get(key)
        if val is None or val == "":
            return ""
        text_val = str(val)
        return html.escape(text_val, quote=True) if escape_html else text_val

    return PLACEHOLDER_PATTERN.sub(_replace, template)
