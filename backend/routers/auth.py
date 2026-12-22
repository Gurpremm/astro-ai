"""Passwordless magic-link + 6-digit OTP auth, signed HttpOnly cookie verification, preferences, purchases & unsubscribe."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import Purchase, User, get_db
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
    verify_magic_otp,
    verify_unsubscribe_token,
)
from backend.services.email_brief import send_magic_link_email
from backend.services.rate_limit import enforce_rate_limit, get_client_ip

router = APIRouter(prefix="/api/auth", tags=["auth"])


class MagicLinkRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    next_path: str = Field(default="/daily", max_length=256)

    @field_validator("email", mode="before")
    @classmethod
    def _strip_email(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v


class VerifyOtpRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    code: str = Field(..., min_length=6, max_length=12)
    next_path: str = Field(default="/daily", max_length=256)

    @field_validator("email", mode="before")
    @classmethod
    def _strip_email(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v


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


def _render_recovery_html(brand_name: str, message: str) -> HTMLResponse:
    safe_brand = html.escape(brand_name)
    safe_msg = html.escape(message)
    body = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>Sign-in link expired · {safe_brand}</title></head>"
        "<body style='font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:520px;margin:56px auto;"
        "padding:24px;background:#F9F6F0;color:#261E19;line-height:1.55;'>"
        "<div style='background:#FFFCF7;border:1px solid #DFD5C5;border-radius:6px;padding:28px;'>"
        f"<div style='font-family:ui-monospace,Menlo,monospace;font-size:11px;letter-spacing:1.2px;color:#8D6E3E;margin-bottom:8px;'>{safe_brand.upper()}</div>"
        "<h1 style='font-family:Georgia,serif;font-size:26px;margin:0 0 10px;'>That sign-in link can&apos;t be used</h1>"
        f"<p style='color:#5A4D43;margin:0 0 14px;'>{safe_msg}</p>"
        "<p style='font-size:13.5px;color:#5A4D43;margin:0 0 20px;'>"
        "Tip: Some email apps pre-open links for security scanning. Request a fresh link and enter the "
        "<strong>6-digit code</strong> directly in your browser for instant sign-in."
        "</p>"
        "<a href='/daily' style='display:inline-block;background:#B04A2B;color:#FFFFFF;text-decoration:none;"
        "padding:10px 18px;border-radius:4px;font-weight:600;font-size:14px;'>Request a new code</a>"
        "</div></body></html>"
    )
    resp = HTMLResponse(body, status_code=400)
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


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
    raw_token, otp_code, ml = create_magic_link(db, norm_email, next_path=clean_next)
    verify_url = f"{settings.app_base_url.rstrip('/')}/api/auth/verify?token={raw_token}"

    try:
        send_magic_link_email(norm_email, verify_url, otp_code=otp_code)
    except httpx.HTTPError:
        ml.used_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(
            status_code=503,
            detail="Unable to send sign-in email right now. Please try again shortly.",
        )

    resp: dict[str, Any] = {
        "sent": True,
        "expires_in_minutes": settings.magic_link_ttl_minutes,
    }
    if not settings.is_production and not settings.resend_api_key:
        resp["dev_verify_url"] = verify_url
        resp["dev_otp_code"] = otp_code
    return resp


@router.post("/verify-otp")
def api_verify_otp(
    req: VerifyOtpRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> JSONResponse:
    norm_email = normalize_email(req.email)
    enforce_rate_limit("otp_ip", get_client_ip(request), max_requests=10, window_seconds=900)
    enforce_rate_limit("otp_email", norm_email, max_requests=10, window_seconds=900)

    try:
        user, signed_cookie, next_path = verify_magic_otp(db, norm_email, req.code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    resp = JSONResponse(
        {
            "authenticated": True,
            "next_path": validate_next_path(req.next_path or next_path),
            "user": _serialize_user(user),
        }
    )
    resp.headers["Cache-Control"] = "no-store"
    set_session_cookie(resp, signed_cookie)
    return resp


@router.get("/verify")
def api_verify_magic_link(
    request: Request,
    token: str = Query(default=""),
    format: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    accept = (request.headers.get("accept") or "").lower()
    wants_html = format != "json" and "text/html" in accept
    settings = get_settings()

    try:
        user, signed_cookie, next_path = verify_magic_link(db, token)
    except ValueError as exc:
        if wants_html:
            return _render_recovery_html(settings.brand_name, str(exc))
        err_resp = JSONResponse({"detail": str(exc)}, status_code=400)
        err_resp.headers["Cache-Control"] = "no-store"
        err_resp.headers["Referrer-Policy"] = "no-referrer"
        return err_resp

    if format == "json" or "application/json" in accept:
        resp: JSONResponse | RedirectResponse = JSONResponse(
            {
                "authenticated": True,
                "next_path": next_path,
                "user": _serialize_user(user),
            }
        )
    else:
        resp = RedirectResponse(url=next_path, status_code=302)

    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Referrer-Policy"] = "no-referrer"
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


@router.get("/purchases")
def api_list_user_purchases(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(Purchase)
        .filter(or_(Purchase.user_id == user.id, Purchase.email == user.email))
        .order_by(Purchase.created_at.desc())
        .limit(25)
        .all()
    )
    items = []
    for p in rows:
        pdf_url = None
        if p.status == "paid" and p.product_code == "manglik_pdf":
            pdf_url = f"/api/manglik/report/{p.id}.pdf"
        items.append(
            {
                "id": p.id,
                "product_code": p.product_code,
                "amount_cents": p.amount_cents,
                "currency": p.currency,
                "status": p.status,
                "created_at": p.created_at.isoformat() if p.created_at else None,
                "fulfilled_at": p.fulfilled_at.isoformat() if p.fulfilled_at else None,
                "pdf_download_url": pdf_url,
            }
        )
    return {"purchases": items}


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
        "<h1 style='font-family:Georgia,serif;'>Morning briefs paused</h1>"
        f"<p>You have been unsubscribed from {safe_brand} daily brief emails. Your saved family charts remain accessible on the web whenever you sign in.</p>"
        "</body></html>"
    )
