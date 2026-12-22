"""Privacy-preserving first-party funnel analytics (zero PII) & signed brief click redirects."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import AnalyticsEvent, EmailLog, get_db
from backend.services.auth_service import validate_next_path, verify_signed_hmac
from backend.services.rate_limit import get_client_ip

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

ALLOWED_EVENTS = (
    "page_view",
    "city_switch",
    "card_share",
    "whatsapp_share_click",
    "sample_family_load",
    "daily_explain_click",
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
    "phone",
    "address",
    "birth_date",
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
    if depth > 3:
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


def _daily_anon_hash(request: Request) -> str:
    settings = get_settings()
    day_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ip = get_client_ip(request)
    raw = f"{settings.session_secret}:{day_utc}:{ip}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


class AnalyticsEventRequest(BaseModel):
    event_name: Literal[
        "page_view",
        "city_switch",
        "card_share",
        "whatsapp_share_click",
        "sample_family_load",
        "daily_explain_click",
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


@router.post("/event")
def api_record_event(
    req: AnalyticsEventRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    clean_meta = _strip_pii(req.meta)
    row = AnalyticsEvent(
        event_name=req.event_name,
        route=req.route.strip()[:256],
        city_slug=req.city_slug.strip().lower()[:64],
        anon_hash=_daily_anon_hash(request),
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
            anon_hash=_daily_anon_hash(request),
            meta_json=json.dumps({"email_log_id": log_id}),
        )
    )
    db.commit()
    return RedirectResponse(url=clean_to, status_code=302)
