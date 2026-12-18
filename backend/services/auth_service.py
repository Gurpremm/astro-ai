"""Passwordless magic-link authentication, HMAC-signed HttpOnly session cookies & unsubscribe tokens."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import MagicLink, Purchase, User, UserSession, ensure_utc, get_db


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def email_hash(email: str) -> str:
    secret = get_settings().session_secret.encode("utf-8")
    return hmac.new(secret, normalize_email(email).encode("utf-8"), hashlib.sha256).hexdigest()


def validate_next_path(next_path: str | None) -> str:
    clean = (next_path or "").strip()
    if not clean or not clean.startswith("/") or clean.startswith("//") or "\\" in clean or "\n" in clean or "\r" in clean:
        return "/daily"
    return clean[:256]


def make_signed_hmac(payload: str) -> str:
    secret = get_settings().session_secret.encode("utf-8")
    return hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_signed_hmac(payload: str, sig: str) -> bool:
    expected = make_signed_hmac(payload)
    return hmac.compare_digest(expected, (sig or "").strip())


def sign_session_cookie(session_id: str, raw_token: str) -> str:
    msg = f"{session_id}.{raw_token}"
    sig = make_signed_hmac(msg)
    return f"{msg}.{sig}"


def verify_session_cookie_sig(cookie_val: str | None) -> tuple[str, str] | None:
    if not cookie_val:
        return None
    parts = cookie_val.strip().split(".")
    if len(parts) != 3:
        return None
    session_id, raw_token, sig = parts
    if not session_id or not raw_token or not sig:
        return None
    if not verify_signed_hmac(f"{session_id}.{raw_token}", sig):
        return None
    return session_id, raw_token


def set_session_cookie(response: Response, cookie_val: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=cookie_val,
        max_age=settings.session_ttl_days * 86400,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
    )


def create_magic_link(db: Session, email: str, next_path: str = "/daily") -> tuple[str, MagicLink]:
    settings = get_settings()
    norm = normalize_email(email)
    raw_token = secrets.token_urlsafe(32)
    expires_at = _utcnow() + timedelta(minutes=settings.magic_link_ttl_minutes)
    ml = MagicLink(
        email=norm,
        token_hash=hash_token(raw_token),
        next_path=validate_next_path(next_path),
        expires_at=expires_at,
    )
    db.add(ml)
    db.commit()
    db.refresh(ml)
    return raw_token, ml


def upsert_user_by_email(db: Session, email: str) -> User:
    norm = normalize_email(email)
    user = db.query(User).filter(User.email == norm).first()
    if user:
        return user
    user = User(email=norm, email_hash=email_hash(norm))
    db.add(user)
    db.flush()
    return user


def verify_magic_link(db: Session, raw_token: str) -> tuple[User, str, str]:
    clean = (raw_token or "").strip()
    if not clean:
        raise ValueError("Missing verification token.")
    tok_hash = hash_token(clean)
    ml = db.query(MagicLink).filter(MagicLink.token_hash == tok_hash).first()
    if not ml or ml.used_at is not None or ensure_utc(ml.expires_at) <= _utcnow():
        raise ValueError("This sign-in link is invalid, expired, or has already been used.")

    now = _utcnow()
    ml.used_at = now
    user = upsert_user_by_email(db, ml.email)

    # Link any prior purchases matching this verified email to the user account
    orphan_purchases = (
        db.query(Purchase)
        .filter(Purchase.email == user.email, Purchase.user_id.is_(None))
        .all()
    )
    for p in orphan_purchases:
        p.user_id = user.id
        if p.status == "paid" and p.product_code == "founding_annual":
            user.founding_member_active = True
            if not user.subscription_expires_at:
                user.subscription_expires_at = now + timedelta(days=365)

    settings = get_settings()
    raw_sess_tok = secrets.token_urlsafe(32)
    sess = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_sess_tok),
        expires_at=now + timedelta(days=settings.session_ttl_days),
    )
    db.add(sess)
    db.flush()

    signed_cookie = sign_session_cookie(sess.id, raw_sess_tok)
    db.commit()
    db.refresh(user)
    return user, signed_cookie, validate_next_path(ml.next_path)


def revoke_session(db: Session, cookie_val: str | None) -> None:
    parsed = verify_session_cookie_sig(cookie_val)
    if not parsed:
        return
    sid, _ = parsed
    sess = db.query(UserSession).filter(UserSession.id == sid, UserSession.revoked_at.is_(None)).first()
    if sess:
        sess.revoked_at = _utcnow()
        db.commit()


def make_unsubscribe_token(user_id: str) -> str:
    sig = make_signed_hmac(f"unsub:{user_id}")
    return f"{user_id}.{sig}"


def verify_unsubscribe_token(token: str | None) -> str | None:
    if not token or "." not in token:
        return None
    user_id, sig = token.strip().split(".", 1)
    if not user_id or not sig:
        return None
    if not verify_signed_hmac(f"unsub:{user_id}", sig):
        return None
    return user_id


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """Resolve authenticated User strictly from HMAC-signed HttpOnly session cookie."""
    settings = get_settings()
    cookie_val = request.cookies.get(settings.session_cookie_name)
    parsed = verify_session_cookie_sig(cookie_val)
    if not parsed:
        return None
    sid, raw_tok = parsed
    sess = (
        db.query(UserSession)
        .filter(UserSession.id == sid, UserSession.revoked_at.is_(None))
        .first()
    )
    if not sess:
        return None
    if ensure_utc(sess.expires_at) <= _utcnow():
        return None
    if not hmac.compare_digest(sess.token_hash, hash_token(raw_tok)):
        return None
    return db.query(User).filter(User.id == sess.user_id).first()


def require_user(user: User | None = Depends(get_optional_user)) -> User:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in required.")
    return user
