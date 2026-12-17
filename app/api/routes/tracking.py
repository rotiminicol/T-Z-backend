from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import AdminSession, require_cms_admin
from app.core.config import Settings, get_settings
from app.core.security import extract_client_ip
from app.models.schemas import TrackVisitRequest
from app.services.store import get_store

router = APIRouter(prefix="/tracking", tags=["Traffic Tracking & Analytics"])


def _parse_user_agent(user_agent: str) -> Tuple[str, str, str]:
    ua = (user_agent or "").lower()
    if not ua:
        return "unknown", "unknown", "unknown"

    if any(bot in ua for bot in ("bot", "crawler", "spider", "curl", "python-httpx", "wget")):
        device_type = "bot"
    elif any(tab in ua for tab in ("ipad", "tablet", "kindle")):
        device_type = "tablet"
    elif any(mob in ua for mob in ("mobile", "iphone", "android", "blackberry")):
        device_type = "mobile"
    else:
        device_type = "desktop"

    if "edg/" in ua:
        browser = "Edge"
    elif "chrome/" in ua and "chromium" not in ua:
        browser = "Chrome"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "safari/" in ua and "chrome/" not in ua:
        browser = "Safari"
    else:
        browser = "Other"

    if "windows" in ua:
        os_name = "Windows"
    elif "iphone" in ua or "ipad" in ua or "ios" in ua:
        os_name = "iOS"
    elif "android" in ua:
        os_name = "Android"
    elif "mac os" in ua or "macintosh" in ua:
        os_name = "macOS"
    elif "linux" in ua:
        os_name = "Linux"
    else:
        os_name = "Other"

    return device_type, browser, os_name


def _parse_iso_dt(value: str) -> datetime:
    cleaned = value.replace("Z", "+00:00")
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@router.post("/visit")
async def record_visit(
    body: TrackVisitRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """
    Public endpoint called by the static website on page load/navigation.
    Logs visitor IP address, page path, device type, browser, OS, and referrer.
    """
    ip_address = extract_client_ip(request)
    user_agent = request.headers.get("user-agent", "")
    device_type, browser, os_name = _parse_user_agent(user_agent)

    country = (
        request.headers.get("cf-ipcountry")
        or request.headers.get("x-vercel-ip-country")
        or None
    )
    city = request.headers.get("x-vercel-ip-city") or None

    store = get_store(settings)
    event = await store.record_traffic_event(
        {
            "ip_address": ip_address,
            "visitor_id": body.visitor_id,
            "page_path": body.page_path or "/",
            "referrer": body.referrer or request.headers.get("referer"),
            "user_agent": user_agent[:500],
            "device_type": device_type,
            "browser": browser,
            "os": os_name,
            "country": country,
            "city": city,
        }
    )
    return {"success": True, "event_id": event["id"], "ip_address": ip_address}


@router.get("/summary")
async def get_traffic_summary(
    days: int = Query(default=30, ge=1, le=365),
    recent_limit: int = Query(default=50, ge=1, le=200),
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """CMS Tracking Dashboard summary: visits, unique IPs, top pages, daily trend, devices."""
    now = datetime.now(timezone.utc)
    since_dt = now - timedelta(days=days)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    last_7d_start = now - timedelta(days=7)

    store = get_store(settings)
    events = await store.list_traffic_events(since_iso=since_dt.isoformat(), limit=10000)

    unique_ips = set()
    today_ips = set()
    last_7d_ips = set()
    today_visits = 0
    last_7d_visits = 0

    daily_visits: Dict[str, int] = defaultdict(int)
    daily_ips: Dict[str, set] = defaultdict(set)
    page_visits: Dict[str, int] = defaultdict(int)
    page_ips: Dict[str, set] = defaultdict(set)
    referrer_counts: Counter = Counter()
    device_counts: Counter = Counter()
    country_counts: Counter = Counter()

    for ev in events:
        ip = ev.get("ip_address") or "unknown"
        unique_ips.add(ip)

        dt = _parse_iso_dt(ev["visited_at"])
        day_key = dt.strftime("%Y-%m-%d")
        daily_visits[day_key] += 1
        daily_ips[day_key].add(ip)

        if dt >= today_start:
            today_visits += 1
            today_ips.add(ip)
        if dt >= last_7d_start:
            last_7d_visits += 1
            last_7d_ips.add(ip)

        page = ev.get("page_path") or "/"
        page_visits[page] += 1
        page_ips[page].add(ip)

        ref = (ev.get("referrer") or "Direct").strip() or "Direct"
        referrer_counts[ref] += 1

        device_counts[ev.get("device_type") or "unknown"] += 1
        if ev.get("country"):
            country_counts[ev["country"]] += 1

    daily_series = [
        {"date": day, "visits": daily_visits[day], "unique_ips": len(daily_ips[day])}
        for day in sorted(daily_visits.keys())
    ]

    top_pages = sorted(
        [
            {"page_path": path, "visits": count, "unique_ips": len(page_ips[path])}
            for path, count in page_visits.items()
        ],
        key=lambda x: x["visits"],
        reverse=True,
    )[:20]

    top_referrers = [
        {"referrer": ref, "visits": count}
        for ref, count in referrer_counts.most_common(15)
    ]

    top_countries = [
        {"country": country, "visits": count}
        for country, count in country_counts.most_common(15)
    ]

    return {
        "window_days": days,
        "total_visits": len(events),
        "unique_visitors_by_ip": len(unique_ips),
        "today": {"visits": today_visits, "unique_ips": len(today_ips)},
        "last_7_days": {"visits": last_7d_visits, "unique_ips": len(last_7d_ips)},
        "daily_breakdown": daily_series,
        "top_pages": top_pages,
        "top_referrers": top_referrers,
        "top_countries": top_countries,
        "device_breakdown": dict(device_counts),
        "recent_events": events[:recent_limit],
    }


@router.get("/visitors")
async def list_unique_visitors(
    days: int = Query(default=30, ge=1, le=365),
    ip_query: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """List unique website visitors grouped by IP address for the CMS tracking page."""
    since_dt = datetime.now(timezone.utc) - timedelta(days=days)
    store = get_store(settings)
    events = await store.list_traffic_events(since_iso=since_dt.isoformat(), limit=10000)

    by_ip: Dict[str, Dict[str, Any]] = {}
    for ev in events:
        ip = ev.get("ip_address") or "unknown"
        if ip_query and ip_query.strip() not in ip:
            continue

        visited_at = ev["visited_at"]
        page = ev.get("page_path") or "/"
        if ip not in by_ip:
            by_ip[ip] = {
                "ip_address": ip,
                "total_visits": 0,
                "pages_visited": set(),
                "first_seen": visited_at,
                "last_seen": visited_at,
                "device_type": ev.get("device_type"),
                "browser": ev.get("browser"),
                "os": ev.get("os"),
                "country": ev.get("country"),
            }
        entry = by_ip[ip]
        entry["total_visits"] += 1
        entry["pages_visited"].add(page)
        if visited_at < entry["first_seen"]:
            entry["first_seen"] = visited_at
        if visited_at > entry["last_seen"]:
            entry["last_seen"] = visited_at
            entry["device_type"] = ev.get("device_type")
            entry["browser"] = ev.get("browser")
            entry["os"] = ev.get("os")
            entry["country"] = ev.get("country")

    visitors: List[Dict[str, Any]] = []
    for entry in by_ip.values():
        visitors.append({**entry, "pages_visited": sorted(entry["pages_visited"])})

    visitors.sort(key=lambda x: x["last_seen"], reverse=True)
    total = len(visitors)
    return {
        "total_unique_ips": total,
        "limit": limit,
        "offset": offset,
        "visitors": visitors[offset : offset + limit],
    }
