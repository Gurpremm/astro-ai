"""Resend transactional magic-link & daily brief emails with HMAC tracked clicks and zero open-tracking pixels."""

from __future__ import annotations

import html
import uuid
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from backend.config import Settings, get_settings
from backend.db import EmailLog, FamilyProfile, User
from backend.jyotish.daily_timing import compute_family_daily_timing
from backend.jyotish.panchang import compute_day_panchang
from backend.services.auth_service import make_signed_hmac, make_unsubscribe_token


def send_email_via_resend(to_email: str, subject: str, html_body: str, text_body: str) -> dict[str, Any]:
    """Send transactional email via Resend REST API or return dry-run metadata if API key absent."""
    settings = get_settings()
    if not settings.resend_api_key:
        return {"status": "dry_run", "id": f"dry-{uuid.uuid4().hex[:12]}"}

    payload = {
        "from": settings.effective_from_email,
        "to": [to_email],
        "subject": subject,
        "html": html_body,
        "text": text_body,
    }
    headers = {
        "Authorization": f"Bearer {settings.resend_api_key}",
        "Content-Type": "application/json",
    }
    resp = httpx.post("https://api.resend.com/emails", headers=headers, json=payload, timeout=15.0)
    resp.raise_for_status()
    data = resp.json()
    return {"status": "sent", "id": str(data.get("id", ""))}


def send_magic_link_email(to_email: str, verify_url: str, otp_code: str | None = None) -> dict[str, Any]:
    settings = get_settings()
    safe_brand = html.escape(settings.brand_name)
    safe_url = html.escape(verify_url)
    safe_otp = html.escape(otp_code) if otp_code else ""
    subject = (
        f"Your {settings.brand_name} sign-in code: {otp_code}"
        if otp_code
        else f"Sign in to {settings.brand_name}"
    )
    otp_block = (
        "<div style=\"margin:18px 0;padding:14px 16px;background:#F3ECE0;border:1px solid #D9CBB8;border-radius:6px;text-align:center;\">"
        "<div style=\"font-family:sans-serif;font-size:11px;letter-spacing:1px;text-transform:uppercase;color:#6B5B4E;margin-bottom:6px;\">"
        "Or enter this 6-digit code in your browser</div>"
        f"<div style=\"font-family:ui-monospace,Menlo,monospace;font-size:28px;font-weight:700;letter-spacing:6px;color:#241C15;\">{safe_otp}</div>"
        "</div>"
        if otp_code
        else ""
    )
    html_body = (
        "<div style=\"font-family:Georgia,serif;max-width:560px;margin:0 auto;padding:24px;"
        "background:#FAF6EF;color:#241C15;border:1px solid #D9CBB8;border-radius:8px;\">"
        f"<p style=\"font-family:sans-serif;font-size:12px;letter-spacing:1.2px;color:#B83B28;margin:0 0 8px;\">{safe_brand.upper()}</p>"
        "<h1 style=\"font-size:24px;margin:0 0 12px;\">Sign in to your account</h1>"
        "<p style=\"font-family:sans-serif;font-size:15px;line-height:1.5;color:#524438;\">"
        "Use the one-click link below or enter the 6-digit code on the page where you requested sign-in. "
        f"Valid for {settings.magic_link_ttl_minutes} minutes and works once.</p>"
        f"{otp_block}"
        f"<p style=\"margin:22px 0;\"><a href=\"{safe_url}\" style=\"display:inline-block;background:#B83B28;"
        "color:#FFFFFF;text-decoration:none;padding:12px 22px;border-radius:6px;font-family:sans-serif;font-weight:600;\">"
        "Sign in now</a></p>"
        f"<p style=\"font-family:sans-serif;font-size:12px;color:#6B5B4E;\">Sent by {safe_brand} · Ad-free Vedic Timing</p>"
        "</div>"
    )
    text_otp = f"Or enter this 6-digit code: {otp_code}\n\n" if otp_code else ""
    text_body = (
        f"Sign in to {settings.brand_name}\n\n"
        f"{text_otp}"
        f"Open this one-time link within {settings.magic_link_ttl_minutes} minutes:\n{verify_url}\n"
    )
    return send_email_via_resend(to_email, subject, html_body, text_body)


def render_daily_brief_email(
    user: User,
    brief_data: dict[str, Any],
    log_id: str,
    settings: Settings,
) -> tuple[str, str, str]:
    """Render morning brief email with signed click link & 1-click unsubscribe (NO open-tracking pixels)."""
    base_url = settings.app_base_url.rstrip("/")
    target = "/daily"
    sig = make_signed_hmac(f"{log_id}:{target}")
    cta_url = f"{base_url}/api/analytics/brief-click?log_id={log_id}&to={target}&sig={sig}"
    unsub_url = f"{base_url}/api/auth/unsubscribe?token={make_unsubscribe_token(user.id)}"

    summary = brief_data.get("day_panchang_summary") or brief_data
    date_display = str(brief_data.get("date_display", ""))
    city_label = str(brief_data.get("city_label", ""))

    if "day_panchang_summary" in brief_data:
        tithi_str = str(summary.get("tithi", ""))
        nak_str = str(summary.get("nakshatra", ""))
        rahu_str = str(summary.get("rahu_kaal", ""))
        abhijit_str = str(summary.get("abhijit_muhurta", ""))
    else:
        t0 = (brief_data.get("tithis") or [{}])[0]
        n0 = (brief_data.get("nakshatras") or [{}])[0]
        win = brief_data.get("windows") or {}
        tithi_str = f"{t0.get('full_name', '')} (until {t0.get('end_time', '')})"
        nak_str = f"{n0.get('name', '')} (until {n0.get('end_time', '')})"
        rahu_str = str((win.get("rahu_kaal") or {}).get("display", ""))
        abhijit_str = str((win.get("abhijit_muhurta") or {}).get("display", ""))

    members = brief_data.get("members") or []
    member_rows_html = ""
    member_lines_txt: list[str] = []
    for m in members:
        status = m.get("status", "AMBER")
        bg = "#E8F3EC" if status == "GREEN" else ("#FCECE9" if status == "RED" else "#FFF3DC")
        fg = "#1E6B45" if status == "GREEN" else ("#A82E22" if status == "RED" else "#9E5A10")
        gw = (m.get("golden_windows") or [{}])[0]
        lunar_bday = " · Lunar Birthday!" if m.get("lunar_birthday_today") else ""
        member_rows_html += (
            f"<tr><td style=\"padding:10px 12px;border-bottom:1px solid #EAE0D2;\">"
            f"<strong>{html.escape(m.get('name', 'Member'))}</strong>"
            f"<span style=\"display:inline-block;margin-left:8px;padding:2px 8px;border-radius:999px;"
            f"font-size:12px;font-weight:700;background:{bg};color:{fg};\">{html.escape(status)}</span>"
            f"<div style=\"font-size:13px;color:#524438;margin-top:4px;\">{html.escape(m.get('headline', ''))}"
            f"{html.escape(lunar_bday)} · Best: {html.escape(gw.get('display', ''))}</div>"
            f"</td></tr>"
        )
        member_lines_txt.append(f"- {m.get('name')}: {status} — {m.get('headline')}{lunar_bday}")

    subject = f"{settings.brand_name}: {date_display} ({city_label}) Morning Brief"
    safe_brand = html.escape(settings.brand_name)
    safe_cta = html.escape(cta_url)
    safe_unsub = html.escape(unsub_url)

    html_body = (
        "<div style=\"font-family:sans-serif;max-width:600px;margin:0 auto;padding:24px;"
        "background:#FAF6EF;color:#241C15;border:1px solid #D9CBB8;border-radius:12px;\">"
        f"<p style=\"font-size:12px;letter-spacing:1.2px;color:#B83B28;font-weight:700;margin:0 0 6px;\">{safe_brand.upper()}</p>"
        f"<h1 style=\"font-family:Georgia,serif;font-size:24px;margin:0 0 6px;\">{html.escape(city_label)} · {html.escape(date_display)}</h1>"
        f"<p style=\"font-size:14px;color:#524438;margin:0 0 16px;\">Sunrise {html.escape(str(summary.get('sunrise', '')))} · "
        f"Tithi: {html.escape(tithi_str)} · Nakshatra: {html.escape(nak_str)}</p>"
        "<div style=\"background:#FFFFFF;border:1px solid #DFD2BE;border-radius:10px;padding:12px 14px;margin-bottom:16px;\">"
        f"<p style=\"margin:0 0 6px;font-size:14px;\"><strong style=\"color:#1E6B45;\">Abhijit Window:</strong> {html.escape(abhijit_str)}</p>"
        f"<p style=\"margin:0;font-size:14px;\"><strong style=\"color:#A82E22;\">Avoid Starts (Rahu Kaal):</strong> {html.escape(rahu_str)}</p>"
        "</div>"
        + (
            f"<table style=\"width:100%;background:#FFFFFF;border:1px solid #DFD2BE;border-radius:10px;border-collapse:collapse;margin-bottom:18px;\">{member_rows_html}</table>"
            if member_rows_html
            else ""
        )
        + f"<p style=\"margin:18px 0;\"><a href=\"{safe_cta}\" style=\"display:inline-block;background:#B83B28;"
        "color:#FFFFFF;text-decoration:none;padding:12px 22px;border-radius:8px;font-weight:600;\">"
        "Open Today's Family Schedule</a></p>"
        f"<p style=\"font-size:12px;color:#6B5B4E;line-height:1.5;\">{html.escape(settings.ephemeris_credit)}<br>"
        f"Prefer fewer emails? <a href=\"{safe_unsub}\" style=\"color:#6B5B4E;\">Unsubscribe in one click</a>.</p>"
        "</div>"
    )

    text_body = (
        f"{settings.brand_name} — {city_label} ({date_display})\n"
        f"Sunrise: {summary.get('sunrise', '')} | Tithi: {tithi_str} | Nakshatra: {nak_str}\n"
        f"Abhijit: {abhijit_str} | Rahu Kaal (Avoid): {rahu_str}\n\n"
        + ("\n".join(member_lines_txt) + "\n\n" if member_lines_txt else "")
        + f"Open Family Schedule: {cta_url}\n"
        + f"Unsubscribe: {unsub_url}\n"
    )
    return subject, html_body, text_body


def send_due_daily_briefs(
    db: Session,
    *,
    dry_run: bool = False,
    force_hour: bool = False,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Send idempotent morning briefs to opted-in active Founding Members."""
    settings = get_settings()
    ref_utc = now_utc or datetime.now(timezone.utc)

    users = (
        db.query(User)
        .filter(
            User.founding_member_active.is_(True),
            User.email_brief_enabled.is_(True),
            User.unsubscribed_at.is_(None),
        )
        .all()
    )

    stats = {
        "eligible_users": len(users),
        "sent": 0,
        "skipped_hour": 0,
        "skipped_duplicate": 0,
        "failed": 0,
        "sample_html": None,
    }

    for user in users:
        try:
            tz = ZoneInfo(user.home_timezone or "America/Los_Angeles")
        except Exception:
            tz = ZoneInfo("America/Los_Angeles")
        local_now = ref_utc.astimezone(tz)
        if not force_hour and local_now.hour != int(user.brief_hour_local or 6):
            stats["skipped_hour"] += 1
            continue

        local_date_str = local_now.date().isoformat()
        idem_key = f"daily_brief:{user.id}:{local_date_str}"
        existing_log = db.query(EmailLog).filter(EmailLog.idempotency_key == idem_key).first()
        if existing_log:
            stats["skipped_duplicate"] += 1
            continue

        profiles = (
            db.query(FamilyProfile)
            .filter(FamilyProfile.user_id == user.id)
            .order_by(FamilyProfile.display_order.asc(), FamilyProfile.created_at.asc())
            .limit(5)
            .all()
        )
        if profiles:
            members = [
                {
                    "id": fp.id,
                    "name": fp.name,
                    "natal_moon_rashi": fp.natal_moon_rashi,
                    "natal_nakshatra_index": fp.natal_nakshatra_index,
                    "birth_tithi_number": fp.birth_tithi_number,
                    "birth_paksha": fp.birth_paksha,
                    "birth_lunar_month": fp.birth_lunar_month,
                }
                for fp in profiles
            ]
            brief_data = compute_family_daily_timing(
                members=members,
                date_str=local_date_str,
                lat=user.home_lat,
                lon=user.home_lon,
                tz_name=user.home_timezone,
                city_label=user.home_city_slug.replace("-", " ").title(),
                backend=settings.ephemeris_backend,
            )
        else:
            brief_data = compute_day_panchang(
                date_str=local_date_str,
                lat=user.home_lat,
                lon=user.home_lon,
                tz_name=user.home_timezone,
                city_label=user.home_city_slug.replace("-", " ").title(),
                backend=settings.ephemeris_backend,
                include_upcoming_festivals=True,
            )

        log_row = EmailLog(
            user_id=user.id,
            email_type="daily_brief",
            local_date=local_date_str,
            idempotency_key=idem_key,
            status="dry_run" if dry_run else "queued",
        )
        db.add(log_row)
        db.flush()

        subject, html_body, text_body = render_daily_brief_email(user, brief_data, log_row.id, settings)
        if stats["sample_html"] is None:
            stats["sample_html"] = html_body

        try:
            if dry_run:
                res = {"status": "dry_run", "id": f"dry-{log_row.id[:8]}"}
            else:
                res = send_email_via_resend(user.email, subject, html_body, text_body)
            log_row.status = str(res.get("status", "sent"))
            log_row.provider_message_id = str(res.get("id", ""))
            db.commit()
            stats["sent"] += 1
        except Exception:
            log_row.status = "failed"
            db.commit()
            stats["failed"] += 1

    return stats
