"""Stripe Checkout, raw-body webhook handler, and gated purchase status endpoints."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import Purchase, User, get_db
from backend.services.auth_service import get_optional_user, hash_token, normalize_email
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
