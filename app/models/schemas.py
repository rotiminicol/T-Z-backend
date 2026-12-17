from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field


# --- Auth ---
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=1, max_length=256)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    expires_at: str
    username: str


class AuthMeResponse(BaseModel):
    authenticated: bool
    username: str
    role: str = "cms_admin"


# --- CMS Content ---
ContentType = Literal["text", "rich_text", "image", "video", "json", "section"]


class CMSContentUpsert(BaseModel):
    content_type: ContentType = "section"
    title: Optional[str] = None
    text_value: Optional[str] = None
    media_url: Optional[str] = None
    media_path: Optional[str] = None
    media_mime_type: Optional[str] = None
    media_size_bytes: Optional[int] = Field(default=None, ge=0)
    alt_text: Optional[str] = None
    data: Dict[str, Any] = Field(default_factory=dict)
    is_published: bool = True


class CMSContentBulkItem(CMSContentUpsert):
    section_key: str = Field(..., min_length=1, max_length=160)


class CMSContentBulkRequest(BaseModel):
    items: List[CMSContentBulkItem] = Field(..., min_length=1, max_length=100)


# --- Media (Large Images & Videos) ---
MediaKind = Literal["image", "video"]


class SignedUploadRequest(BaseModel):
    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., min_length=3, max_length=120)
    size_bytes: int = Field(..., gt=0)
    section_key: Optional[str] = Field(default=None, max_length=160)
    alt_text: Optional[str] = Field(default=None, max_length=500)


class ConfirmUploadRequest(BaseModel):
    file_name: str = Field(..., min_length=1, max_length=255)
    storage_path: str = Field(..., min_length=1, max_length=500)
    public_url: str = Field(..., min_length=1, max_length=1000)
    mime_type: str = Field(..., min_length=3, max_length=120)
    size_bytes: int = Field(..., gt=0)
    section_key: Optional[str] = Field(default=None, max_length=160)
    alt_text: Optional[str] = Field(default=None, max_length=500)
    bind_to_content: bool = False


# --- Traffic Tracking ---
class TrackVisitRequest(BaseModel):
    page_path: str = Field(default="/", max_length=500)
    referrer: Optional[str] = Field(default=None, max_length=1000)
    visitor_id: Optional[str] = Field(default=None, max_length=128)


# --- Contact & Enquiry Forms ---
class ContactFormRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    phone: Optional[str] = Field(default=None, max_length=40)
    subject: Optional[str] = Field(default="General Contact", max_length=200)
    message: str = Field(..., min_length=1, max_length=5000)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class EnquiryFormRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    phone: Optional[str] = Field(default=None, max_length=40)
    service_interest: Optional[str] = Field(default=None, max_length=200)
    budget: Optional[str] = Field(default=None, max_length=120)
    subject: Optional[str] = Field(default="Website Enquiry", max_length=200)
    message: str = Field(..., min_length=1, max_length=5000)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class SubmissionStatusUpdate(BaseModel):
    status: Literal["new", "replied", "archived"]


class SubmissionReplyRequest(BaseModel):
    template_slug: str = Field(default="custom_reply", max_length=100)
    subject: Optional[str] = Field(default=None, max_length=250)
    reply_message: str = Field(..., min_length=1, max_length=8000)
    variables: Dict[str, Any] = Field(default_factory=dict)


# --- Subscribers & Emails ---
class SubscribeRequest(BaseModel):
    email: EmailStr
    name: Optional[str] = Field(default=None, max_length=120)


class UnsubscribeRequest(BaseModel):
    token: Optional[str] = None
    email: Optional[EmailStr] = None


class EmailTemplateUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=150)
    category: Optional[str] = Field(default=None, max_length=80)
    description: Optional[str] = Field(default=None, max_length=500)
    subject_template: Optional[str] = Field(default=None, max_length=300)
    html_template: Optional[str] = None
    text_template: Optional[str] = None
    is_active: Optional[bool] = None


class EmailPreviewRequest(BaseModel):
    variables: Dict[str, Any] = Field(default_factory=dict)


class SendTemplateEmailRequest(BaseModel):
    template_slug: str = Field(..., min_length=1, max_length=100)
    to_email: Optional[EmailStr] = None
    send_to_all_subscribers: bool = False
    reply_to: Optional[EmailStr] = None
    variables: Dict[str, Any] = Field(default_factory=dict)
