-- =============================================================================
-- TandZ CMS & Website Backend - Supabase Schema & Storage Setup
-- Run this entire script once in the Supabase SQL Editor.
-- Safe to re-run: uses IF NOT EXISTS and ON CONFLICT DO NOTHING where appropriate.
-- =============================================================================

create extension if not exists "pgcrypto";

-- Helper trigger function to keep updated_at current
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = timezone('utc', now());
  return new;
end;
$$;

-- -----------------------------------------------------------------------------
-- 1. CMS Admin Sessions (enables instant server-side logout / token revocation)
-- -----------------------------------------------------------------------------
create table if not exists public.cms_sessions (
  jti text primary key,
  username text not null,
  issued_at timestamptz not null default timezone('utc', now()),
  expires_at timestamptz not null,
  revoked_at timestamptz null,
  ip_address text null,
  user_agent text null
);

create index if not exists idx_cms_sessions_expires_at on public.cms_sessions (expires_at);

-- -----------------------------------------------------------------------------
-- 1a. Single CMS administrator credential (password hash only; backend-only)
--     Provision exactly one row with a PBKDF2-SHA256 hash; never expose this table
--     to anon/authenticated roles. The backend accesses it with its service key.
-- -----------------------------------------------------------------------------
create table if not exists public.cms_admin_credentials (
  credential_key text primary key check (credential_key = 'primary'),
  username text not null unique,
  password_hash text not null,
  updated_at timestamptz not null default timezone('utc', now())
);
alter table public.cms_admin_credentials enable row level security;
revoke all on public.cms_admin_credentials from anon, authenticated;

-- -----------------------------------------------------------------------------
-- 2. CMS Content (persists all website text, image/video URLs, and sections)
--    Client edits are stored here so static defaults NEVER overwrite changes.
-- -----------------------------------------------------------------------------
create table if not exists public.cms_content (
  id uuid primary key default gen_random_uuid(),
  section_key text not null unique,
  content_type text not null default 'section'
    check (content_type in ('text', 'rich_text', 'image', 'video', 'json', 'section')),
  title text null,
  text_value text null,
  media_url text null,
  media_path text null,
  media_mime_type text null,
  media_size_bytes bigint null,
  alt_text text null,
  data jsonb not null default '{}'::jsonb,
  is_published boolean not null default true,
  updated_by text null default 'admin',
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

drop trigger if exists trg_cms_content_updated_at on public.cms_content;
create trigger trg_cms_content_updated_at
  before update on public.cms_content
  for each row execute function public.set_updated_at();

create index if not exists idx_cms_content_section_key on public.cms_content (section_key);

-- -----------------------------------------------------------------------------
-- 3. CMS Media Library (tracks large images & videos stored in Supabase Storage)
-- -----------------------------------------------------------------------------
create table if not exists public.cms_media (
  id uuid primary key default gen_random_uuid(),
  file_name text not null,
  storage_bucket text not null default 'cms-media',
  storage_path text not null unique,
  public_url text not null,
  media_kind text not null check (media_kind in ('image', 'video')),
  mime_type text not null,
  size_bytes bigint not null check (size_bytes >= 0),
  section_key text null,
  alt_text text null,
  uploaded_by text null default 'admin',
  created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_cms_media_kind on public.cms_media (media_kind);
create index if not exists idx_cms_media_section_key on public.cms_media (section_key);
create index if not exists idx_cms_media_created_at on public.cms_media (created_at desc);

-- -----------------------------------------------------------------------------
-- 4. Website Traffic Tracking (IP address, page path, device, referrer)
-- -----------------------------------------------------------------------------
create table if not exists public.traffic_events (
  id uuid primary key default gen_random_uuid(),
  ip_address text not null,
  visitor_id text null,
  page_path text not null default '/',
  referrer text null,
  user_agent text null,
  device_type text not null default 'unknown',
  browser text null,
  os text null,
  country text null,
  city text null,
  visited_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_traffic_events_visited_at on public.traffic_events (visited_at desc);
create index if not exists idx_traffic_events_ip_address on public.traffic_events (ip_address);
create index if not exists idx_traffic_events_page_path on public.traffic_events (page_path);

-- -----------------------------------------------------------------------------
-- 5. Contact & Enquiry Submissions
-- -----------------------------------------------------------------------------
create table if not exists public.submissions (
  id uuid primary key default gen_random_uuid(),
  submission_type text not null check (submission_type in ('contact', 'enquiry')),
  name text not null,
  email text not null,
  phone text null,
  subject text null,
  service_interest text null,
  budget text null,
  message text not null,
  metadata jsonb not null default '{}'::jsonb,
  status text not null default 'new' check (status in ('new', 'replied', 'archived')),
  ip_address text null,
  created_at timestamptz not null default timezone('utc', now()),
  replied_at timestamptz null
);

create index if not exists idx_submissions_type_status on public.submissions (submission_type, status);
create index if not exists idx_submissions_created_at on public.submissions (created_at desc);

-- -----------------------------------------------------------------------------
-- 6. Subscribers (for Welcome, Newsletter, and Unsubscribe flows)
-- -----------------------------------------------------------------------------
create table if not exists public.subscribers (
  id uuid primary key default gen_random_uuid(),
  email text not null unique,
  name text null,
  status text not null default 'subscribed' check (status in ('subscribed', 'unsubscribed')),
  unsubscribe_token text not null unique,
  subscribed_at timestamptz not null default timezone('utc', now()),
  unsubscribed_at timestamptz null
);

create index if not exists idx_subscribers_status on public.subscribers (status);

-- -----------------------------------------------------------------------------
-- 7. Email Templates (customizable in DB; defaults also bundled in backend)
-- -----------------------------------------------------------------------------
create table if not exists public.email_templates (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique,
  name text not null,
  category text not null default 'customer',
  description text null,
  subject_template text not null,
  html_template text not null,
  text_template text not null,
  variables jsonb not null default '[]'::jsonb,
  is_active boolean not null default true,
  updated_at timestamptz not null default timezone('utc', now())
);

drop trigger if exists trg_email_templates_updated_at on public.email_templates;
create trigger trg_email_templates_updated_at
  before update on public.email_templates
  for each row execute function public.set_updated_at();

-- -----------------------------------------------------------------------------
-- 8. Email Logs (audit trail of every email sent via Resend)
-- -----------------------------------------------------------------------------
create table if not exists public.email_logs (
  id uuid primary key default gen_random_uuid(),
  template_slug text null,
  recipient_email text not null,
  subject text not null,
  status text not null check (status in ('sent', 'failed', 'skipped')),
  resend_email_id text null,
  error_message text null,
  metadata jsonb not null default '{}'::jsonb,
  sent_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_email_logs_sent_at on public.email_logs (sent_at desc);
create index if not exists idx_email_logs_template_slug on public.email_logs (template_slug);

-- -----------------------------------------------------------------------------
-- 9. Row Level Security (Backend uses service_role key; public can only read published content)
-- -----------------------------------------------------------------------------
alter table public.cms_sessions enable row level security;
alter table public.cms_content enable row level security;
alter table public.cms_media enable row level security;
alter table public.traffic_events enable row level security;
alter table public.submissions enable row level security;
alter table public.subscribers enable row level security;
alter table public.email_templates enable row level security;
alter table public.email_logs enable row level security;

-- Allow public read-only access to published CMS content if ever queried directly via anon key
drop policy if exists "Public can read published cms_content" on public.cms_content;
create policy "Public can read published cms_content"
  on public.cms_content for select
  using (is_published = true);

-- -----------------------------------------------------------------------------
-- 10. Supabase Storage Bucket for Large Images & Videos
--     Note: Supabase Pro allows up to 50GB per file; Free tier caps at 50MB per file.
--     Setting file_size_limit to 5GB (5368709120 bytes) here; adjust to match your plan.
-- -----------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'cms-media',
  'cms-media',
  true,
  5368709120,
  array[
    'image/jpeg',
    'image/png',
    'image/webp',
    'image/gif',
    'image/svg+xml',
    'image/avif',
    'video/mp4',
    'video/webm',
    'video/quicktime',
    'video/x-msvideo',
    'video/mpeg',
    'video/ogg'
  ]
)
on conflict (id) do update
set
  public = excluded.public,
  file_size_limit = excluded.file_size_limit,
  allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists "Public read access for cms-media" on storage.objects;
create policy "Public read access for cms-media"
  on storage.objects for select
  using (bucket_id = 'cms-media');
