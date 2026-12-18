"""Passwordless magic-link auth, signed HttpOnly cookie verification, preferences, and 1-click unsubscribe."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import User, get_db
from backend.geo.cities import get_city_by_slug
from backend.services.auth_service import (
    clear_session_cookie,
    create_magic_link,
    get_optional_user,
    normalize_email,
    require_user,
    revoke_session,
    set_session_cookie,
    validate_next_path,
    verify_magic_link,
    verify_unsubscribe_token,
)
from backend.services.email_brief import send_magic_link_email
from backend.services.rate_limit import enforce_rate_limit, get_client_ip

router = APIRouter(prefix="/api/auth", tags=["auth"])


class MagicLinkRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    next_path: str = Field(default="/daily", max_length=256)


class PreferencesRequest(BaseModel):
    home_city_slug: str | None = Field(default=None, max_length=64)
    email_brief_enabled: bool | None = None
    brief_hour_local: int | None = Field(default=None, ge=0, le=23)


def _serialize_user(u: User) -> dict[str, Any]:
    return {
        "id": u.id,
        "email": u.email,
        "home_city_slug": u.home_city_slug,
        "home_timezone": u.home_timezone,
        "email_brief_enabled": u.email_brief_enabled,
        "brief_hour_local": u.brief_hour_local,
        "founding_member_active": u.founding_member_active,
        "subscription_expires_at": u.subscription_expires_at.isoformat() if u.subscription_expires_at else None,
    }


@router.post("/magic-link")
def api_request_magic_link(
    req: MagicLinkRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    norm_email = normalize_email(req.email)
    enforce_rate_limit("magic_ip", get_client_ip(request), max_requests=5, window_seconds=3600)
    enforce_rate_limit("magic_email", norm_email, max_requests=5, window_seconds=3600)

    settings = get_settings()
    clean_next = validate_next_path(req.next_path)
    raw_token, _ = create_magic_link(db, norm_email, next_path=clean_next)
    verify_url = f"{settings.app_base_url.rstrip('/')}/api/auth/verify?token={raw_token}"

    send_magic_link_email(norm_email, verify_url)

    resp: dict[str, Any] = {
        "sent": True,
        "expires_in_minutes": settings.magic_link_ttl_minutes,
    }
    if not settings.is_production and not settings.resend_api_key:
        resp["dev_verify_url"] = verify_url
    return resp


@router.get("/verify")
def api_verify_magic_link(
    request: Request,
    token: str = Query(..., min_length=10),
    format: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        user, signed_cookie, next_path = verify_magic_link(db, token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    accept = (request.headers.get("accept") or "").lower()
    if format == "json" or "application/json" in accept:
        resp = JSONResponse(
            {
                "authenticated": True,
                "next_path": next_path,
                "user": _serialize_user(user),
            }
        )
    else:
        resp = RedirectResponse(url=next_path, status_code=302)

    set_session_cookie(resp, signed_cookie)
    return resp


@router.post("/logout")
def api_logout(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    settings = get_settings()
    cookie_val = request.cookies.get(settings.session_cookie_name)
    revoke_session(db, cookie_val)
    resp = JSONResponse({"authenticated": False, "logged_out": True})
    clear_session_cookie(resp)
    return resp


@router.get("/me")
def api_auth_me(user: User | None = Depends(get_optional_user)) -> dict[str, Any]:
    if not user:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": _serialize_user(user)}


@router.patch("/preferences")
def api_update_preferences(
    req: PreferencesRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if req.home_city_slug is not None:
        city_obj = get_city_by_slug(req.home_city_slug)
        if not city_obj:
            raise HTTPException(status_code=404, detail=f"Unknown city slug: {req.home_city_slug}")
        user.home_city_slug = city_obj["slug"]
        user.home_lat = city_obj["lat"]
        user.home_lon = city_obj["lon"]
        user.home_timezone = city_obj["timezone"]
    if req.email_brief_enabled is not None:
        user.email_brief_enabled = req.email_brief_enabled
        if req.email_brief_enabled:
            user.unsubscribed_at = None
    if req.brief_hour_local is not None:
        user.brief_hour_local = req.brief_hour_local
    db.commit()
    db.refresh(user)
    return {"user": _serialize_user(user)}


@router.get("/unsubscribe")
def api_unsubscribe(token: str = Query(...), db: Session = Depends(get_db)) -> HTMLResponse:
    user_id = verify_unsubscribe_token(token)
    if not user_id:
        raise HTTPException(status_code=400, detail="Invalid unsubscribe link.")
    user = db.query(User).filter(User.id == user_id).first()
    if user:
        user.email_brief_enabled = False
        user.unsubscribed_at = datetime.now(timezone.utc)
        db.commit()
    settings = get_settings()
    safe_brand = html.escape(settings.brand_name)
    return HTMLResponse(
        f"<!doctype html><html><head><meta charset='utf-8'><title>Unsubscribed · {safe_brand}</title></head>"
        "<body style='font-family:sans-serif;max-width:520px;margin:60px auto;padding:24px;background:#FAF6EF;color:#241C15;'>"
        f"<h1 style='font-family:Georgia,serif;'>Morning briefs paused</h1>"
        f"<p>You have been unsubscribed from {safe_brand} daily brief emails. Your saved family charts remain accessible on the web whenever you sign in.</p>"
        "</body></html>"
    )
