"""Stripe Checkout (US/CA/AU only, GB/EU-27 blocked), server-side pricing, and idempotent webhooks."""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import stripe
from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import Purchase, StripeEvent, User
from backend.geo.resolver import resolve_birth_datetime
from backend.services.auth_service import hash_token, normalize_email, upsert_user_by_email

ALLOWED_COUNTRIES = {"US", "CA", "AU"}

BLOCKED_COUNTRIES = {
    "GB",  # UK VAT rules excluded during launch test
    # EU-27 member states
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE",
    "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
}

PRODUCT_FOUNDING_ANNUAL = "founding_annual"
PRODUCT_MANGLIK_PDF = "manglik_pdf"
VALID_PRODUCTS = {PRODUCT_FOUNDING_ANNUAL, PRODUCT_MANGLIK_PDF}

# Preserve unpatched callable identity so tests mocking stripe.checkout.Session.create work without STRIPE_SECRET_KEY
_ORIGINAL_STRIPE_SESSION_CREATE = stripe.checkout.Session.create


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def validate_billing_country(billing_country: str, cf_ip_country: str | None = None) -> str:
    """Enforce US/CA/AU-only billing and strict UK (GB) / EU-27 block."""
    code = (billing_country or "").strip().upper()
    cf_code = (cf_ip_country or "").strip().upper()

    if code in BLOCKED_COUNTRIES or code not in ALLOWED_COUNTRIES:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "GEO_RESTRICTED",
                "message": (
                    "Paid checkout is currently available only in the United States, Canada, and Australia "
                    "(UK and EU billing are disabled during our 60-day launch)."
                ),
            },
        )

    if cf_code and cf_code not in {"XX", "T1"}:
        if cf_code in BLOCKED_COUNTRIES or cf_code not in ALLOWED_COUNTRIES:
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "GEO_RESTRICTED",
                    "message": (
                        "Checkout is currently restricted to IP/billing locations in the United States, "
                        "Canada, and Australia."
                    ),
                },
            )
    return code


def get_server_price_cents(product_code: str) -> int:
    settings = get_settings()
    if product_code == PRODUCT_FOUNDING_ANNUAL:
        return int(settings.daily_founding_price_usd) * 100
    if product_code == PRODUCT_MANGLIK_PDF:
        return int(settings.manglik_price_usd) * 100
    raise HTTPException(status_code=400, detail="Unsupported product code.")


def _validate_manglik_payload(payload: dict[str, Any] | None) -> str:
    if not payload or not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Birth details payload is required for Manglik PDF checkout.")
    primary = payload.get("primary") or payload
    for req_key in ("name", "birth_date", "birth_time", "place_name", "lat", "lon"):
        if req_key not in primary:
            raise HTTPException(status_code=422, detail=f"Missing birth field '{req_key}' in manglik_payload.")
    # Validate primary datetime resolves cleanly upfront
    try:
        dt_p, tz_p = resolve_birth_datetime(
            str(primary["birth_date"]),
            str(primary["birth_time"]),
            float(primary["lat"]),
            float(primary["lon"]),
            tz_name=primary.get("timezone"),
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid primary birth date/time: {exc}")

    partner = payload.get("partner")
    if partner:
        try:
            dt_q, tz_q = resolve_birth_datetime(
                str(partner["birth_date"]),
                str(partner["birth_time"]),
                float(partner["lat"]),
                float(partner["lon"]),
                tz_name=partner.get("timezone"),
            )
            partner = {
                **partner,
                "birth_time": dt_q.strftime("%H:%M:%S"),
                "timezone": tz_q,
            }
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid partner birth date/time: {exc}")

    clean = {
        "primary": {
            "name": str(primary["name"]).strip()[:120],
            "gender": str(primary.get("gender") or "Not specified").strip()[:32],
            "birth_date": str(primary["birth_date"]).strip(),
            "birth_time": dt_p.strftime("%H:%M:%S"),
            "place_name": str(primary["place_name"]).strip()[:256],
            "lat": float(primary["lat"]),
            "lon": float(primary["lon"]),
            "timezone": tz_p,
            "ayanamsha": str(primary.get("ayanamsha") or "lahiri").strip().lower(),
            "rahu_mode": str(primary.get("rahu_mode") or "mean").strip().lower(),
        },
        "partner": partner,
        "chart_style": str(payload.get("chart_style") or "north").strip().lower(),
        "language": str(payload.get("language") or "english").strip().lower(),
    }
    return json.dumps(clean)


def create_checkout(
    db: Session,
    *,
    product_code: str,
    email: str,
    billing_country: str,
    terms_accepted: bool,
    user: User | None = None,
    manglik_payload: dict[str, Any] | None = None,
    cf_ip_country: str | None = None,
) -> dict[str, Any]:
    """Create a pending Purchase record and Stripe Checkout session with server-enforced pricing."""
    if product_code not in VALID_PRODUCTS:
        raise HTTPException(status_code=400, detail="Invalid product code.")
    if terms_accepted is not True:
        raise HTTPException(
            status_code=400,
            detail="You must confirm the 30-day refund policy, astrology disclaimer, and US/CA/AU eligibility checkbox.",
        )

    country_code = validate_billing_country(billing_country, cf_ip_country=cf_ip_country)
    norm_email = normalize_email(email)
    amount_cents = get_server_price_cents(product_code)
    settings = get_settings()

    payload_json: str | None = None
    if product_code == PRODUCT_MANGLIK_PDF:
        payload_json = _validate_manglik_payload(manglik_payload)

    raw_dl_token = secrets.token_urlsafe(32)
    now = _utcnow()
    purchase = Purchase(
        user_id=user.id if user else None,
        email=norm_email,
        product_code=product_code,
        amount_cents=amount_cents,
        currency="usd",
        billing_country=country_code,
        status="pending",
        terms_accepted_at=now,
        payload_json=payload_json,
        download_token_hash=hash_token(raw_dl_token),
    )
    db.add(purchase)
    db.flush()

    if not settings.stripe_secret_key and stripe.checkout.Session.create is _ORIGINAL_STRIPE_SESSION_CREATE:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Stripe Checkout is not yet configured on this server. Set STRIPE_SECRET_KEY in .env.",
        )

    cancel_path = "/manglik" if product_code == PRODUCT_MANGLIK_PDF else "/daily"
    success_url = (
        f"{settings.app_base_url.rstrip('/')}/checkout/success"
        f"?purchase_id={purchase.id}&session_id={{CHECKOUT_SESSION_ID}}&dl={raw_dl_token}"
    )
    cancel_url = f"{settings.app_base_url.rstrip('/')}{cancel_path}?canceled=1"

    is_sub = product_code == PRODUCT_FOUNDING_ANNUAL
    price_id = (
        settings.stripe_price_id_founding_annual
        if is_sub
        else settings.stripe_price_id_manglik_pdf
    )

    if price_id:
        line_items: list[dict[str, Any]] = [{"price": price_id, "quantity": 1}]
    else:
        product_name = (
            f"{settings.brand_name} Founding Member Daily Pass (Year 1)"
            if is_sub
            else f"{settings.brand_name} Manglik Second Opinion PDF"
        )
        price_data: dict[str, Any] = {
            "currency": "usd",
            "unit_amount": amount_cents,
            "product_data": {"name": product_name},
        }
        if is_sub:
            price_data["recurring"] = {"interval": "year"}
        line_items = [{"price_data": price_data, "quantity": 1}]

    session_kwargs: dict[str, Any] = {
        "mode": "subscription" if is_sub else "payment",
        "line_items": line_items,
        "customer_email": norm_email,
        "billing_address_collection": "required",
        "metadata": {
            "purchase_id": purchase.id,
            "product_code": product_code,
            "billing_country": country_code,
        },
        "success_url": success_url,
        "cancel_url": cancel_url,
    }
    if settings.stripe_secret_key:
        session_kwargs["api_key"] = settings.stripe_secret_key

    try:
        checkout_session = stripe.checkout.Session.create(**session_kwargs)
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=f"Unable to initialize Stripe Checkout session: {exc}")

    stripe_sid = (
        checkout_session["id"]
        if isinstance(checkout_session, dict)
        else getattr(checkout_session, "id", None)
    )
    checkout_url = (
        checkout_session.get("url")
        if isinstance(checkout_session, dict)
        else getattr(checkout_session, "url", None)
    )

    purchase.stripe_session_id = stripe_sid
    db.commit()
    db.refresh(purchase)

    return {
        "purchase_id": purchase.id,
        "checkout_url": checkout_url,
        "session_id": stripe_sid,
        "product_code": product_code,
        "amount_cents": amount_cents,
        "currency": "usd",
        "billing_country": country_code,
        "download_token": raw_dl_token,
    }


def _obj_get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def process_stripe_webhook(db: Session, raw_body: bytes, sig_header: str | None) -> dict[str, Any]:
    """Verify Stripe raw-body HMAC signature, enforce idempotency, and fulfill purchases."""
    settings = get_settings()
    if not settings.stripe_webhook_secret or not sig_header:
        raise HTTPException(status_code=400, detail="Missing Stripe webhook secret or signature header.")

    try:
        event = stripe.Webhook.construct_event(
            payload=raw_body,
            sig_header=sig_header,
            secret=settings.stripe_webhook_secret,
        )
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid Stripe webhook signature.")

    event_id = str(_obj_get(event, "id", "") or "").strip()
    event_type = str(_obj_get(event, "type", "") or "").strip()
    if not event_id:
        raise HTTPException(status_code=400, detail="Malformed Stripe event payload.")

    existing = db.query(StripeEvent).filter(StripeEvent.stripe_event_id == event_id).first()
    if existing:
        return {"received": True, "duplicate": True, "event_id": event_id, "event_type": event_type}

    db.add(StripeEvent(stripe_event_id=event_id, event_type=event_type))
    data_obj = _obj_get(_obj_get(event, "data", {}), "object", {}) or {}
    now = _utcnow()

    if event_type == "checkout.session.completed":
        metadata = _obj_get(data_obj, "metadata", {}) or {}
        purchase_id = _obj_get(metadata, "purchase_id")
        stripe_sid = _obj_get(data_obj, "id")
        purchase = None
        if purchase_id:
            purchase = db.query(Purchase).filter(Purchase.id == purchase_id).first()
        if not purchase and stripe_sid:
            purchase = db.query(Purchase).filter(Purchase.stripe_session_id == stripe_sid).first()

        if purchase:
            purchase.status = "paid"
            purchase.fulfilled_at = now
            purchase.stripe_payment_intent_id = _obj_get(data_obj, "payment_intent")
            purchase.stripe_subscription_id = _obj_get(data_obj, "subscription")
            if purchase.product_code == PRODUCT_FOUNDING_ANNUAL:
                user = (
                    db.query(User).filter(User.id == purchase.user_id).first()
                    if purchase.user_id
                    else upsert_user_by_email(db, purchase.email)
                )
                purchase.user_id = user.id
                user.founding_member_active = True
                user.subscription_expires_at = now + timedelta(days=365)
                cust_id = _obj_get(data_obj, "customer")
                if cust_id:
                    user.stripe_customer_id = str(cust_id)

    elif event_type == "charge.refunded":
        pi_id = _obj_get(data_obj, "payment_intent")
        if pi_id:
            purchase = db.query(Purchase).filter(Purchase.stripe_payment_intent_id == pi_id).first()
            if purchase:
                purchase.status = "refunded"
                if purchase.product_code == PRODUCT_FOUNDING_ANNUAL and purchase.user_id:
                    user = db.query(User).filter(User.id == purchase.user_id).first()
                    if user:
                        user.founding_member_active = False

    elif event_type == "customer.subscription.deleted":
        sub_id = _obj_get(data_obj, "id")
        if sub_id:
            purchase = db.query(Purchase).filter(Purchase.stripe_subscription_id == sub_id).first()
            if purchase and purchase.user_id:
                user = db.query(User).filter(User.id == purchase.user_id).first()
                if user:
                    user.founding_member_active = False

    db.commit()
    return {"received": True, "duplicate": False, "event_id": event_id, "event_type": event_type}
