"""Stripe Checkout, raw-body webhook handler, and gated purchase status endpoints."""

from __future__ import annotations

import hmac
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import AnalyticsEvent, Purchase, User, WaitlistSignup, get_db
from backend.geo.cities import get_city_by_slug
from backend.routers.analytics import daily_anon_hash
from backend.services.auth_service import email_hash, get_optional_user, hash_token, normalize_email
from backend.services.billing_service import (
    ALLOWED_COUNTRIES,
    create_checkout,
    process_stripe_webhook,
)
from backend.services.rate_limit import require_rate_limit

router = APIRouter(prefix="/api/billing", tags=["billing"])


class CheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")  # Never trust client-supplied prices or overrides

    product_code: str = Field(..., pattern="^(founding_annual|manglik_pdf)$")
    email: str = Field(..., min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    billing_country: str = Field(..., min_length=2, max_length=4)
    terms_accepted: bool = False
    manglik_payload: dict[str, Any] | None = None


class WaitlistRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    product_code: str = Field(..., pattern="^(founding_annual|manglik_pdf|festival_alerts)$")
    email: str = Field(..., min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    billing_country: str = Field(default="US", min_length=2, max_length=4)
    source_route: str = Field(default="/daily", max_length=256)

    @field_validator("email", mode="before")
    @classmethod
    def _strip_email(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v


@router.get("/config")
def api_billing_config() -> dict[str, Any]:
    settings = get_settings()
    return {
        "brand_name": settings.brand_name,
        "domain": settings.domain,
        "support_email": settings.support_email,
        "manglik_price_usd": settings.manglik_price_usd,
        "daily_founding_price_usd": settings.daily_founding_price_usd,
        "daily_renewal_price_usd": settings.daily_renewal_price_usd,
        "allowed_countries": sorted(ALLOWED_COUNTRIES),
        "stripe_configured": bool(settings.stripe_secret_key),
        "paypal_fallback_enabled": settings.paypal_fallback_enabled,
        "paypal_founding_url": settings.paypal_founding_url if settings.paypal_fallback_enabled else "",
        "paypal_manglik_url": settings.paypal_manglik_url if settings.paypal_fallback_enabled else "",
    }


@router.post(
    "/checkout",
    dependencies=[Depends(require_rate_limit("billing_checkout", max_requests=10, window_seconds=3600))],
)
def api_create_checkout(
    req: CheckoutRequest,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cf_country = request.headers.get("CF-IPCountry")
    return create_checkout(
        db=db,
        product_code=req.product_code,
        email=req.email,
        billing_country=req.billing_country,
        terms_accepted=req.terms_accepted,
        user=user,
        manglik_payload=req.manglik_payload,
        cf_ip_country=cf_country,
    )


def _infer_city_slug_from_route(route: str) -> str:
    parts = [p for p in route.split("?", 1)[0].strip("/").split("/") if p]
    candidate = ""
    if len(parts) == 2 and parts[0] == "panchang":
        candidate = parts[1].lower()
    elif len(parts) == 3 and parts[1].isascii() and parts[1].isdigit() and len(parts[1]) == 4:
        candidate = parts[2].lower()
    if candidate:
        city_obj = get_city_by_slug(candidate)
        if city_obj:
            return str(city_obj["slug"])
    return ""


@router.post(
    "/waitlist",
    dependencies=[Depends(require_rate_limit("billing_waitlist", max_requests=10, window_seconds=3600))],
)
def api_join_waitlist(
    req: WaitlistRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    norm_email = normalize_email(req.email)
    country = req.billing_country.strip().upper()[:4] or "US"
    raw_route = (req.source_route or "/daily").strip()[:256]
    route = raw_route if raw_route.startswith("/") and "@" not in raw_route else "/daily"
    eh = email_hash(norm_email)
    now = datetime.now(timezone.utc)
    created = False

    existing = (
        db.query(WaitlistSignup)
        .filter(
            WaitlistSignup.email == norm_email,
            WaitlistSignup.product_code == req.product_code,
        )
        .first()
    )
    if existing:
        existing.billing_country = country
        existing.source_route = route
        existing.updated_at = now
        db.commit()
    else:
        row = WaitlistSignup(
            email=norm_email,
            email_hash=eh,
            product_code=req.product_code,
            billing_country=country,
            source_route=route,
        )
        db.add(row)
        try:
            db.commit()
            created = True
        except IntegrityError:
            db.rollback()
            existing = (
                db.query(WaitlistSignup)
                .filter(
                    WaitlistSignup.email == norm_email,
                    WaitlistSignup.product_code == req.product_code,
                )
                .first()
            )
            if existing:
                existing.billing_country = country
                existing.source_route = route
                existing.updated_at = now
                db.commit()

    if created:
        inferred_city = _infer_city_slug_from_route(route)
        db.add(
            AnalyticsEvent(
                event_name="waitlist_join",
                route=route,
                city_slug=inferred_city,
                anon_hash=daily_anon_hash(request),
                meta_json=json.dumps({"product_code": req.product_code, "country": country}),
            )
        )
        db.commit()
    return {"joined": True, "product_code": req.product_code}


@router.post("/webhook")
async def api_stripe_webhook(
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_body = await request.body()
    sig_header = request.headers.get("stripe-signature")
    return process_stripe_webhook(db, raw_body=raw_body, sig_header=sig_header)


@router.get("/status/{purchase_id}")
def api_billing_status(
    purchase_id: str,
    dl: str | None = Query(default=None),
    session_id: str | None = Query(default=None),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not user and not dl and not session_id:
        raise HTTPException(status_code=401, detail="Authentication or verification token required.")

    purchase = db.query(Purchase).filter(Purchase.id == purchase_id).first()
    if not purchase:
        if not user:
            raise HTTPException(status_code=401, detail="Unauthorized.")
        raise HTTPException(status_code=404, detail="Purchase not found.")

    dl_ok = bool(
        dl
        and purchase.download_token_hash
        and hmac.compare_digest(purchase.download_token_hash, hash_token(dl.strip()))
    )
    sid_ok = bool(
        session_id
        and purchase.stripe_session_id
        and hmac.compare_digest(purchase.stripe_session_id, session_id.strip())
    )
    user_ok = bool(
        user
        and (
            (purchase.user_id and purchase.user_id == user.id)
            or normalize_email(purchase.email) == normalize_email(user.email)
        )
    )
    if not (dl_ok or sid_ok or user_ok):
        raise HTTPException(status_code=403 if user else 401, detail="Forbidden.")

    pdf_url = None
    if purchase.status == "paid" and purchase.product_code == "manglik_pdf":
        pdf_url = f"/api/manglik/report/{purchase.id}.pdf" + (f"?token={dl}" if dl else "")

    return {
        "purchase_id": purchase.id,
        "product_code": purchase.product_code,
        "status": purchase.status,
        "amount_cents": purchase.amount_cents,
        "currency": purchase.currency,
        "fulfilled_at": purchase.fulfilled_at.isoformat() if purchase.fulfilled_at else None,
        "pdf_download_url": pdf_url,
    }
