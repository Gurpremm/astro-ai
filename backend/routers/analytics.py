"""Privacy-preserving first-party funnel analytics (zero PII), brief click redirects & gated summary."""

from __future__ import annotations

import hashlib
import hmac
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import AnalyticsEvent, EmailLog, FamilyProfile, User, WaitlistSignup, get_db
from backend.services.auth_service import validate_next_path, verify_signed_hmac
from backend.services.rate_limit import get_client_ip, require_rate_limit

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

_SUMMARY_META_SAMPLE_LIMIT = 25_000
_RECENT_VISITS_LIMIT = 25

# Known crawlers, link previewers, and headless automation UAs.
# Intentionally excludes in-app mobile browser tokens (Instagram, FBAN/FBAV, WhatsApp WebView).
_BOT_UA_TOKENS: tuple[str, ...] = (
    "meta-externalagent",
    "meta-externalfetcher",
    "meta-webindexer",
    "facebookexternalhit",
    "facebot",
    "googlebot",
    "google-inspectiontool",
    "adsbot-google",
    "bingbot",
    "bingpreview",
    "duckduckbot",
    "baiduspider",
    "yandexbot",
    "yandeximages",
    "yandexaccessibilitybot",
    "yandexrenderresourcesbot",
    "applebot",
    "twitterbot",
    "linkedinbot",
    "slackbot",
    "discordbot",
    "telegrambot",
    "semrushbot",
    "ahrefsbot",
    "mj12bot",
    "dotbot",
    "petalbot",
    "bytespider",
    "gptbot",
    "claudebot",
    "oai-searchbot",
    "headlesschrome",
    "playwright",
    "puppeteer",
    "phantomjs",
    "selenium",
    "crawler",
    "spider",
    "curl/",
    "wget/",
    "python-urllib",
    "python-requests",
    "httpx/",
)


def is_bot_user_agent(user_agent: str) -> bool:
    """Return True when User-Agent matches a known crawler, link scanner, or headless browser."""
    ua_lower = (user_agent or "").strip().lower()
    if not ua_lower:
        return False
    return any(tok in ua_lower for tok in _BOT_UA_TOKENS)

ALLOWED_EVENTS = (
    "page_view",
    "city_switch",
    "date_change",
    "share_modal_open",
    "card_share",
    "whatsapp_share_click",
    "sample_family_load",
    "daily_dob_submit",
    "daily_explain_click",
    "cta_click",
    "paywall_open",
    "manglik_check",
    "manglik_match",
    "checkout_start",
    "checkout_blocked_geo",
    "waitlist_join",
    "brief_click",
)

PII_KEYS = {
    "email",
    "e-mail",
    "name",
    "full_name",
    "first_name",
    "last_name",
    "phone",
    "address",
    "birth_date",
    "birthdate",
    "dob",
    "birth_time",
    "place_name",
    "lat",
    "lon",
    "password",
    "token",
    "ip",
    "user_agent",
}


def _strip_pii(data: Any, depth: int = 0) -> Any:
    if depth > 3 or data is None:
        return None
    if isinstance(data, dict):
        cleaned: dict[str, Any] = {}
        for k, v in list(data.items())[:20]:
            kl = str(k).strip().lower()
            if kl in PII_KEYS or any(bad in kl for bad in ("email", "phone", "password", "token", "secret")):
                continue
            cleaned[str(k)[:40]] = _strip_pii(v, depth + 1)
        return cleaned
    if isinstance(data, list):
        return [_strip_pii(x, depth + 1) for x in data[:10]]
    if isinstance(data, (bool, int, float)):
        return data
    return str(data)[:120]


def _sanitize_route(raw_route: str) -> str:
    clean = (raw_route or "/").split("?", 1)[0].strip()[:256]
    if not clean.startswith("/") or "@" in clean:
        return "/"
    return clean


def daily_anon_hash(request: Request) -> str:
    settings = get_settings()
    day_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ip = get_client_ip(request)
    raw = f"{settings.session_secret}:{day_utc}:{ip}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


# Backward-compatible internal alias
_daily_anon_hash = daily_anon_hash


class AnalyticsEventRequest(BaseModel):
    event_name: Literal[
        "page_view",
        "city_switch",
        "date_change",
        "share_modal_open",
        "card_share",
        "whatsapp_share_click",
        "sample_family_load",
        "daily_dob_submit",
        "daily_explain_click",
        "cta_click",
        "paywall_open",
        "manglik_check",
        "manglik_match",
        "checkout_start",
        "checkout_blocked_geo",
        "waitlist_join",
        "brief_click",
    ]
    route: str = Field(default="/", max_length=256)
    city_slug: str = Field(default="", max_length=64)
    meta: dict[str, Any] = Field(default_factory=dict)


@router.post(
    "/event",
    dependencies=[Depends(require_rate_limit("analytics_event", max_requests=120, window_seconds=60))],
)
def api_record_event(
    req: AnalyticsEventRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if is_bot_user_agent(request.headers.get("User-Agent") or ""):
        return {"recorded": False, "filtered": "bot"}
    clean_meta = _strip_pii(req.meta)
    row = AnalyticsEvent(
        event_name=req.event_name,
        route=_sanitize_route(req.route),
        city_slug=req.city_slug.strip().lower()[:64],
        anon_hash=daily_anon_hash(request),
        meta_json=json.dumps(clean_meta),
    )
    db.add(row)
    db.commit()
    return {"recorded": True}


@router.get("/brief-click")
def api_brief_click(
    request: Request,
    log_id: str = Query(..., min_length=4, max_length=64),
    to: str = Query(default="/daily", max_length=256),
    sig: str = Query(..., min_length=16, max_length=128),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    clean_to = validate_next_path(to)
    if not verify_signed_hmac(f"{log_id}:{clean_to}", sig):
        raise HTTPException(status_code=400, detail="Invalid tracking signature.")

    email_log = db.query(EmailLog).filter(EmailLog.id == log_id).first()
    if email_log:
        email_log.click_count = int(email_log.click_count or 0) + 1

    db.add(
        AnalyticsEvent(
            event_name="brief_click",
            route=clean_to,
            city_slug="",
            anon_hash=daily_anon_hash(request),
            meta_json=json.dumps({"email_log_id": log_id}),
        )
    )
    db.commit()
    return RedirectResponse(url=clean_to, status_code=302)


@router.get(
    "/summary",
    dependencies=[Depends(require_rate_limit("analytics_summary", max_requests=30, window_seconds=60))],
)
def api_analytics_summary(
    request: Request,
    days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Read-only aggregate funnel summary (zero PII). Returns 404 unless ANALYTICS_ADMIN_KEY (16+ chars) is configured."""
    settings = get_settings()
    admin_key = (settings.analytics_admin_key or "").strip()
    if len(admin_key) < 16:
        raise HTTPException(status_code=404, detail="Not found.")

    auth_header = request.headers.get("Authorization") or ""
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Unauthorized.")
    provided = auth_header[7:].strip()
    if not provided or not hmac.compare_digest(provided.encode("utf-8"), admin_key.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Unauthorized.")

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    # SQL-side aggregations (bounded memory regardless of event volume)
    total_events = (
        db.query(func.count(AnalyticsEvent.id))
        .filter(AnalyticsEvent.created_at >= cutoff)
        .scalar()
        or 0
    )
    unique_visitors = (
        db.query(func.count(func.distinct(AnalyticsEvent.anon_hash)))
        .filter(AnalyticsEvent.created_at >= cutoff, AnalyticsEvent.anon_hash != "")
        .scalar()
        or 0
    )
    event_agg_rows = (
        db.query(
            AnalyticsEvent.event_name,
            func.count(AnalyticsEvent.id).label("cnt"),
            func.count(func.distinct(AnalyticsEvent.anon_hash)).label("uniq"),
        )
        .filter(AnalyticsEvent.created_at >= cutoff)
        .group_by(AnalyticsEvent.event_name)
        .order_by(func.count(AnalyticsEvent.id).desc())
        .all()
    )
    events_by_name = {
        str(name): {"count": int(cnt), "unique_visitors": int(uniq)}
        for name, cnt, uniq in event_agg_rows
    }

    top_route_rows = (
        db.query(AnalyticsEvent.route, func.count(AnalyticsEvent.id).label("cnt"))
        .filter(AnalyticsEvent.created_at >= cutoff, AnalyticsEvent.event_name == "page_view")
        .group_by(AnalyticsEvent.route)
        .order_by(func.count(AnalyticsEvent.id).desc())
        .limit(15)
        .all()
    )
    top_city_rows = (
        db.query(AnalyticsEvent.city_slug, func.count(AnalyticsEvent.id).label("cnt"))
        .filter(AnalyticsEvent.created_at >= cutoff, AnalyticsEvent.city_slug != "")
        .group_by(AnalyticsEvent.city_slug)
        .order_by(func.count(AnalyticsEvent.id).desc())
        .limit(15)
        .all()
    )

    # Bounded metadata breakdown strictly for page_view & paywall_open
    meta_rows = (
        db.query(AnalyticsEvent.event_name, AnalyticsEvent.meta_json)
        .filter(
            AnalyticsEvent.created_at >= cutoff,
            AnalyticsEvent.event_name.in_(("page_view", "paywall_open")),
        )
        .order_by(AnalyticsEvent.created_at.desc())
        .limit(_SUMMARY_META_SAMPLE_LIMIT)
        .all()
    )

    ref_counts: Counter[str] = Counter()
    utm_counts: Counter[str] = Counter()
    device_counts: Counter[str] = Counter()
    paywall_counts: Counter[str] = Counter()

    for name, raw_meta in meta_rows:
        meta: dict[str, Any] = {}
        try:
            parsed = json.loads(raw_meta or "{}")
            if isinstance(parsed, dict):
                meta = parsed
        except Exception:
            meta = {}

        if name == "page_view":
            ref_host = str(meta.get("ref_host") or "unknown").strip()[:64] or "unknown"
            ref_counts[ref_host] += 1
            utm_src = str(meta.get("utm_source") or "").strip()[:40]
            if utm_src:
                utm_counts[utm_src] += 1
            device = str(meta.get("device") or "unknown").strip()[:16] or "unknown"
            device_counts[device] += 1
        elif name == "paywall_open":
            prod = str(meta.get("product_code") or "unknown").strip()[:32]
            trig = str(meta.get("trigger") or "unknown").strip()[:48]
            paywall_counts[f"{prod}:{trig}"] += 1

    waitlist_all_rows = (
        db.query(WaitlistSignup.product_code, func.count(WaitlistSignup.id))
        .group_by(WaitlistSignup.product_code)
        .all()
    )
    waitlist_win_rows = (
        db.query(WaitlistSignup.product_code, func.count(WaitlistSignup.id))
        .filter(WaitlistSignup.created_at >= cutoff)
        .group_by(WaitlistSignup.product_code)
        .all()
    )
    users_total = db.query(func.count(User.id)).scalar() or 0
    family_profiles_total = db.query(func.count(FamilyProfile.id)).scalar() or 0

    recent_rows = (
        db.query(
            AnalyticsEvent.created_at,
            AnalyticsEvent.anon_hash,
            AnalyticsEvent.route,
            AnalyticsEvent.city_slug,
            AnalyticsEvent.meta_json,
        )
        .filter(
            AnalyticsEvent.created_at >= cutoff,
            AnalyticsEvent.event_name == "page_view",
        )
        .order_by(AnalyticsEvent.created_at.desc())
        .limit(_RECENT_VISITS_LIMIT)
        .all()
    )
    recent_visits: list[dict[str, str]] = []
    for created_at, anon_hash, route, city_slug, raw_meta in recent_rows:
        meta = {}
        try:
            parsed = json.loads(raw_meta or "{}")
            if isinstance(parsed, dict):
                meta = parsed
        except Exception:
            meta = {}
        if created_at is None:
            ts_str = ""
        elif created_at.tzinfo is None:
            ts_str = created_at.replace(tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            ts_str = created_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        recent_visits.append(
            {
                "created_at": ts_str,
                "anon_short": str(anon_hash or "")[:8],
                "route": str(route or "/")[:120],
                "city_slug": str(city_slug or "")[:64],
                "ref_host": str(meta.get("ref_host") or "unknown").strip()[:64] or "unknown",
                "utm_source": str(meta.get("utm_source") or "").strip()[:40],
                "device": str(meta.get("device") or "unknown").strip()[:16] or "unknown",
            }
        )

    return {
        "window_days": days,
        "total_events": int(total_events),
        "unique_visitors": int(unique_visitors),
        "events_by_name": events_by_name,
        "top_routes": [{"route": str(r or "/"), "count": int(c)} for r, c in top_route_rows],
        "top_cities": [{"city_slug": str(s), "count": int(c)} for s, c in top_city_rows],
        "traffic_sources": {
            "ref_host": dict(ref_counts.most_common(15)),
            "utm_source": dict(utm_counts.most_common(15)),
        },
        "devices": dict(device_counts.most_common(10)),
        "paywall_triggers": dict(paywall_counts.most_common(20)),
        "waitlist_totals": {
            "all_time": {str(p): int(c) for p, c in waitlist_all_rows},
            "window": {str(p): int(c) for p, c in waitlist_win_rows},
        },
        "accounts": {
            "users_total": int(users_total),
            "family_profiles_total": int(family_profiles_total),
        },
        "recent_visits": recent_visits,
    }
