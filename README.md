# TandZ Backend (Python + FastAPI + Supabase + Resend)

Backend service for the static website & client CMS. Designed to keep all client edits (text, images, large videos) persisted in Supabase, track website traffic by IP address, handle Contact & Enquiry forms, and send emails via Resend using 12 customizable templates.

---

## Features

1. **Single-Credential CMS Auth & Logout**
   - `POST /api/auth/login` — Authenticates the single admin credential, creates a tracked session in `cms_sessions`, sets an `HttpOnly` cookie, and returns a Bearer JWT.
   - `POST /api/auth/logout` — Immediately revokes the session `jti` in Supabase and clears the cookie so old tokens stop working right away.
   - `GET /api/auth/me` — Validates the active CMS session.
   - Includes `scripts/generate_credentials.py` to generate a strong password + PBKDF2-SHA256 hash to send to your client.

2. **Persistent CMS Content (`cms_content`)**
   - `GET /api/cms/content` & `GET /api/cms/content/{section_key}` — Public read endpoints for the static website.
   - `PUT /api/cms/content/{section_key}` & `PATCH /api/cms/content/bulk` — CMS write endpoints for saving text, image URLs, video URLs, and structured JSON sections.
   - `POST /api/cms/content/bootstrap` — Seeds only missing sections (`ignore-duplicates`) so client edits are **never** reset back to defaults.

3. **Large Image & Video Uploads (`cms-media` Storage + `cms_media`)**
   - `POST /api/media/upload` — Streams images (default max 50 MB) and videos (default max 1024 MB) in 1 MB chunks straight to Supabase Storage without loading large videos into RAM.
   - `POST /api/media/upload-url` + `POST /api/media/confirm` — Generates direct Supabase signed upload URLs so multi-GB videos upload directly from the browser to Supabase Storage without hitting API proxy body limits.
   - `GET /api/media` & `DELETE /api/media/{media_id}` — Browse and delete uploaded media.

4. **Website Traffic Tracking by IP (`traffic_events`)**
   - `POST /api/tracking/visit` — Public page-view tracker capturing visitor IP (`CF-Connecting-IP`, `X-Forwarded-For`, `X-Real-IP`, or socket IP), device type, browser, OS, page path, and referrer.
   - `GET /api/tracking/summary` — CMS dashboard metrics: total visits, unique visitors by IP, today/7-day stats, daily chart series, top pages, top referrers, device breakdown, and recent visit log.
   - `GET /api/tracking/visitors` — Unique IP directory with visit count, pages visited, first seen, and last seen.

5. **Contact & Enquiry Forms + Resend + 12 Email Templates**
   - `POST /api/forms/contact` — Saves to `submissions`, emails `CLIENT_NOTIFICATION_EMAIL` straight away (with `reply_to` set to the visitor's email), and sends an auto-reply to the visitor.
   - `POST /api/forms/enquiry` — Saves to `submissions`, emails `CLIENT_NOTIFICATION_EMAIL` straight away (with `reply_to` set to the visitor's email), and sends an enquiry auto-reply to the visitor.
   - `GET /api/admin/submissions`, `PATCH /api/admin/submissions/{id}`, `POST /api/admin/submissions/{id}/reply` — CMS inbox & direct reply.
   - `POST /api/subscribers/subscribe` & `GET|POST /api/subscribers/unsubscribe` — Welcome email + one-click unsubscribe confirmation.
   - `GET /api/emails/templates`, `PUT /api/emails/templates/{slug}`, `POST /api/emails/templates/{slug}/preview`, `POST /api/emails/send`, `GET /api/emails/logs` — Manage, preview, and send all **12 built-in templates**:
     1. `welcome`
     2. `unsubscribe`
     3. `enquiry_client_notification`
     4. `enquiry_user_auto_reply`
     5. `contact_client_notification`
     6. `contact_user_reply`
     7. `custom_reply`
     8. `quote_proposal`
     9. `appointment_confirmation`
     10. `follow_up`
     11. `thank_you_feedback`
     12. `newsletter_announcement`

---

## Quick Setup

### 1. Create Supabase Tables & Storage Bucket
Open your Supabase project's **SQL Editor** and run [`supabase/schema.sql`](supabase/schema.sql).
> Note on large videos: Supabase Pro supports files up to 50 GB in Storage (the SQL sets `file_size_limit` to 5 GB). If you are on the Supabase Free plan, single-file uploads are capped at 50 MB by Supabase's platform limit.

### 2. Configure Environment
```bash
cd backend
cp .env.example .env
```
Generate the single CMS credential pair for your client:
```bash
python3 scripts/generate_credentials.py --username admin
```
Paste the generated `CMS_ADMIN_USERNAME`, `CMS_ADMIN_PASSWORD_HASH`, and `JWT_SECRET_KEY` into `backend/.env`, along with:
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`
- `RESEND_API_KEY`
- `RESEND_FROM_EMAIL`
- `CLIENT_NOTIFICATION_EMAIL`

### 3. Install Dependencies & Run Server
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Interactive API docs will be available at `http://localhost:8000/docs`.

### 4. Run Tests
```bash
pytest -v
```
