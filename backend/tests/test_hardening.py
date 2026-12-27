"""Hardening regression tests: 6-digit OTP, recovery page, purchases, profile edit, waitlist, proxy IP, legacy gating, Alembic 0002 & funnel report."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from backend.config import Settings, get_settings, reset_settings_cache
from backend.db import AnalyticsEvent, Base, MagicLink, Purchase, WaitlistSignup, get_db
from backend.main import app
from backend.services.auth_service import create_magic_link, hash_token, upsert_user_by_email
from backend.services.rate_limit import SlidingWindowLimiter, get_client_ip, limiter

ROOT_DIR = Path(__file__).resolve().parent.parent.parent


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "hardening.db"
    db_url = f"sqlite:///{db_file}"
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("EPHEMERIS_BACKEND", "nasa")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SESSION_SECRET", "test-hardening-secret-key-minimum-32-bytes-ok")
    monkeypatch.setenv("RESEND_API_KEY", "")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("TRUST_CLOUDFLARE_HEADERS", "false")
    reset_settings_cache()
    limiter.reset()

    test_engine = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def _override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    yield TestSession, db_file
    app.dependency_overrides.clear()
    test_engine.dispose()
    reset_settings_cache()
    limiter.reset()


def test_otp_happy_path_replay_invalidation_and_lockout(isolated_env) -> None:
    TestSession, _ = isolated_env
    client = TestClient(app)

    # 1. Request magic link + OTP (zero-padded 6 digits)
    r1 = client.post("/api/auth/magic-link", json={"email": "OTPUser@Example.com", "next_path": "/daily"})
    assert r1.status_code == 200
    otp1 = r1.json()["dev_otp_code"]
    assert len(otp1) == 6 and otp1.isdigit()

    # 2. Requesting a new code invalidates the first one
    r2 = client.post("/api/auth/magic-link", json={"email": "otpuser@example.com", "next_path": "/daily"})
    assert r2.status_code == 200
    otp2 = r2.json()["dev_otp_code"]

    if otp1 != otp2:
        bad_old = client.post(
            "/api/auth/verify-otp",
            json={"email": "otpuser@example.com", "code": otp1, "next_path": "/daily"},
        )
        assert bad_old.status_code == 400

    # 3. Valid OTP logs user in with signed HttpOnly cookie
    ok = client.post(
        "/api/auth/verify-otp",
        json={"email": "  OTPUSER@example.com  ", "code": otp2, "next_path": "/daily"},
    )
    assert ok.status_code == 200
    assert ok.json()["authenticated"] is True
    assert ok.json()["user"]["email"] == "otpuser@example.com"
    assert "httponly" in ok.headers.get("set-cookie", "").lower()

    # 4. Replay of same OTP MUST fail
    replay = TestClient(app).post(
        "/api/auth/verify-otp",
        json={"email": "otpuser@example.com", "code": otp2, "next_path": "/daily"},
    )
    assert replay.status_code == 400

    # 5. Brute-force 5 wrong attempts locks out the link AND prevents link token redemption
    brute_client = TestClient(app)
    r3 = brute_client.post("/api/auth/magic-link", json={"email": "lock@example.com", "next_path": "/daily"})
    assert r3.status_code == 200
    valid_code = r3.json()["dev_otp_code"]
    wrong_code = "000000" if valid_code != "000000" else "999999"
    valid_url = r3.json()["dev_verify_url"]
    valid_token = valid_url.split("token=")[1]

    for _ in range(5):
        miss = brute_client.post(
            "/api/auth/verify-otp",
            json={"email": "lock@example.com", "code": wrong_code, "next_path": "/daily"},
        )
        assert miss.status_code == 400

    # Even the RIGHT code AND link token are dead after 5 misses
    after_code = brute_client.post(
        "/api/auth/verify-otp",
        json={"email": "lock@example.com", "code": valid_code, "next_path": "/daily"},
    )
    assert after_code.status_code == 400
    after_link = brute_client.get(f"/api/auth/verify?token={valid_token}&format=json")
    assert after_link.status_code == 400

    # Verify DB recorded used_at
    with TestSession() as db:
        ml = db.query(MagicLink).filter(MagicLink.email == "lock@example.com").order_by(MagicLink.created_at.desc()).first()
        assert ml is not None
        assert ml.otp_attempts >= 5
        assert ml.used_at is not None


def test_verify_recovery_html_and_headers_and_resend_failure(isolated_env, monkeypatch) -> None:
    TestSession, _ = isolated_env
    client = TestClient(app)

    # Truncated token with Accept: text/html returns styled HTTP 400 recovery HTML (no raw token echoed)
    bad_html = client.get(
        "/api/auth/verify?token=shorttok123",
        headers={"Accept": "text/html,application/xhtml+xml"},
    )
    assert bad_html.status_code == 400
    assert "text/html" in bad_html.headers.get("content-type", "")
    assert bad_html.headers.get("cache-control") == "no-store"
    assert bad_html.headers.get("referrer-policy") == "no-referrer"
    assert "shorttok123" not in bad_html.text
    assert "6-digit code" in bad_html.text

    # JSON client gets JSON 400
    bad_json = client.get("/api/auth/verify?token=shorttok123&format=json")
    assert bad_json.status_code == 400
    assert "application/json" in bad_json.headers.get("content-type", "")

    # Resend HTTP failure returns 503 and revokes the created MagicLink
    def _boom(*args, **kwargs):
        raise httpx.ConnectTimeout("simulated timeout")

    monkeypatch.setattr("backend.routers.auth.send_magic_link_email", _boom)
    fail_resp = client.post("/api/auth/magic-link", json={"email": "down@example.com", "next_path": "/daily"})
    assert fail_resp.status_code == 503
    with TestSession() as db:
        ml = db.query(MagicLink).filter(MagicLink.email == "down@example.com").first()
        assert ml is not None
        assert ml.used_at is not None


def test_user_purchases_endpoint_hides_sensitive_columns(isolated_env) -> None:
    TestSession, _ = isolated_env
    client = TestClient(app)
    r = client.post("/api/auth/magic-link", json={"email": "buyer@example.com", "next_path": "/daily"})
    otp = r.json()["dev_otp_code"]
    assert client.post("/api/auth/verify-otp", json={"email": "buyer@example.com", "code": otp}).status_code == 200

    with TestSession() as db:
        user = upsert_user_by_email(db, "buyer@example.com")
        from datetime import datetime, timezone

        p = Purchase(
            user_id=user.id,
            email=user.email,
            product_code="manglik_pdf",
            amount_cents=1900,
            currency="usd",
            billing_country="US",
            status="paid",
            stripe_session_id="cs_secret_123",
            terms_accepted_at=datetime.now(timezone.utc),
            payload_json='{"secret":"data"}',
            download_token_hash=hash_token("raw-secret-tok"),
        )
        db.add(p)
        db.commit()

    resp = client.get("/api/auth/purchases")
    assert resp.status_code == 200
    items = resp.json()["purchases"]
    assert len(items) == 1
    assert items[0]["pdf_download_url"].startswith("/api/manglik/report/")
    # Ensure sensitive internals are NOT leaked
    assert "download_token_hash" not in items[0]
    assert "stripe_session_id" not in items[0]
    assert "payload_json" not in items[0]


def test_family_profile_edit_validation_and_cors_put(isolated_env) -> None:
    client_a = TestClient(app)
    r_a = client_a.post("/api/auth/magic-link", json={"email": "edita@example.com"})
    client_a.post("/api/auth/verify-otp", json={"email": "edita@example.com", "code": r_a.json()["dev_otp_code"]})

    client_b = TestClient(app)
    r_b = client_b.post("/api/auth/magic-link", json={"email": "editb@example.com"})
    client_b.post("/api/auth/verify-otp", json={"email": "editb@example.com", "code": r_b.json()["dev_otp_code"]})

    # CORS preflight allows PUT
    preflight = client_a.options(
        "/api/daily/profiles/123",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "PUT"},
    )
    assert "PUT" in preflight.headers.get("access-control-allow-methods", "")

    # Whitespace-only name rejected with 422
    bad_blank = client_a.post(
        "/api/daily/profiles",
        json={
            "name": "   ",
            "relationship_label": "Self",
            "birth_date": "1991-04-18",
            "birth_time": "07:45",
            "place_name": "Sunnyvale, CA",
            "lat": 37.3688,
            "lon": -122.0363,
        },
    )
    assert bad_blank.status_code == 422

    # Create profile for A
    created = client_a.post(
        "/api/daily/profiles",
        json={
            "name": "Aarav",
            "relationship_label": "Self",
            "birth_date": "1991-04-18",
            "birth_time": "07:45",
            "place_name": "Sunnyvale, CA",
            "lat": 37.3688,
            "lon": -122.0363,
            "timezone": "America/Los_Angeles",
        },
    )
    assert created.status_code == 200
    pid = created.json()["profile"]["id"]
    old_rashi = created.json()["profile"]["natal_moon_rashi"]

    # B cannot edit A's profile (404)
    hijack = client_b.put(
        f"/api/daily/profiles/{pid}",
        json={
            "name": "Hijacked",
            "relationship_label": "Self",
            "birth_date": "1991-04-25",
            "birth_time": "10:00",
            "place_name": "Sunnyvale, CA",
            "lat": 37.3688,
            "lon": -122.0363,
            "timezone": "America/Los_Angeles",
        },
    )
    assert hijack.status_code == 404

    # A edits birth date -> Moon Rashi recomputes
    updated = client_a.put(
        f"/api/daily/profiles/{pid}",
        json={
            "name": "Aarav Updated",
            "relationship_label": "Self",
            "birth_date": "1991-04-25",
            "birth_time": "10:00",
            "place_name": "Sunnyvale, CA",
            "lat": 37.3688,
            "lon": -122.0363,
            "timezone": "America/Los_Angeles",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["profile"]["name"] == "Aarav Updated"
    assert updated.json()["profile"]["natal_moon_rashi"] != old_rashi


def test_waitlist_idempotent_upsert_and_zero_pii_analytics(isolated_env) -> None:
    TestSession, _ = isolated_env
    client = TestClient(app)

    r1 = client.post(
        "/api/billing/waitlist",
        json={
            "product_code": "founding_annual",
            "email": "Early@Example.com",
            "billing_country": "US",
            "source_route": "/daily",
        },
    )
    assert r1.status_code == 200 and r1.json()["joined"] is True

    # Duplicate submit updates cleanly without 500
    r2 = client.post(
        "/api/billing/waitlist",
        json={
            "product_code": "founding_annual",
            "email": "early@example.com",
            "billing_country": "CA",
            "source_route": "/daily",
        },
    )
    assert r2.status_code == 200

    # Same email can also join manglik_pdf waitlist independently
    r3 = client.post(
        "/api/billing/waitlist",
        json={
            "product_code": "manglik_pdf",
            "email": "early@example.com",
            "billing_country": "CA",
            "source_route": "/manglik",
        },
    )
    assert r3.status_code == 200

    with TestSession() as db:
        assert db.query(WaitlistSignup).count() == 2
        ev = db.query(AnalyticsEvent).filter(AnalyticsEvent.event_name == "waitlist_join").first()
        assert ev is not None
        assert "early@example.com" not in ev.meta_json


def test_rate_limiter_cf_header_trust_and_ip_validation(monkeypatch) -> None:
    class _Req:
        def __init__(self, headers: dict[str, str], host: str = "10.0.0.5"):
            self.headers = headers
            self.client = type("C", (), {"host": host})()

    monkeypatch.setenv("TRUST_CLOUDFLARE_HEADERS", "false")
    reset_settings_cache()
    assert get_client_ip(_Req({"CF-Connecting-IP": "1.2.3.4"})) == "10.0.0.5"
    assert get_client_ip(_Req({"X-Forwarded-For": "not-an-ip"})) == "10.0.0.5"

    monkeypatch.setenv("TRUST_CLOUDFLARE_HEADERS", "true")
    reset_settings_cache()
    assert get_client_ip(_Req({"CF-Connecting-IP": "198.51.100.12"})) == "198.51.100.12"
    assert get_client_ip(_Req({"CF-Connecting-IP": "spoofed-junk"})) == "10.0.0.5"
    reset_settings_cache()

    # Window-aware pruning keeps long-window keys intact
    lim = SlidingWindowLimiter()
    ok, _ = lim.check("daily_explain", "203.0.113.1", max_requests=1, window_seconds=86400)
    assert ok
    allowed_again, _ = lim.check("daily_explain", "203.0.113.1", max_requests=1, window_seconds=86400)
    assert not allowed_again


def test_production_secret_guard_and_legacy_router_disabled(monkeypatch) -> None:
    with pytest.raises(ValueError, match="SESSION_SECRET"):
        Settings(environment="production", ephemeris_backend="nasa", session_secret="dev-only-short")

    # Request-level gating hides legacy endpoints with 404 when disabled
    monkeypatch.setenv("ENABLE_LEGACY_PATRIKA_API", "false")
    reset_settings_cache()
    client = TestClient(app)
    assert client.get("/api/profiles").status_code == 404
    reset_settings_cache()


def test_alembic_0001_0002_roundtrip_and_funnel_report(isolated_env) -> None:
    _, db_file = isolated_env
    fresh_db = db_file.parent / "alembic_roundtrip.db"
    env = dict(os.environ)
    env["DATABASE_URL"] = f"sqlite:///{fresh_db}"
    env["SESSION_SECRET"] = "test-alembic-roundtrip-secret-key-32-chars"

    alembic_bin = str(Path(sys.executable).parent / "alembic")
    for args in (["upgrade", "head"], ["downgrade", "0001_initial_schema"], ["upgrade", "head"]):
        proc = subprocess.run(
            [alembic_bin, "-c", "backend/alembic.ini", *args],
            cwd=str(ROOT_DIR),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"alembic {args} failed:\n{proc.stderr}\n{proc.stdout}"

    eng = create_engine(f"sqlite:///{fresh_db}", future=True)
    insp = inspect(eng)
    assert "waitlist_signups" in insp.get_table_names()
    cols = {c["name"] for c in insp.get_columns("magic_links")}
    assert "otp_hash" in cols and "otp_attempts" in cols
    eng.dispose()

    # Funnel report runs cleanly & emits zero PII
    rep = subprocess.run(
        [sys.executable, "scripts/funnel_report.py", "--json", "--days", "30"],
        cwd=str(ROOT_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert rep.returncode == 0, f"funnel_report failed:\n{rep.stderr}"
    parsed = json.loads(rep.stdout)
    assert "totals" in parsed and "events_window" in parsed
    assert "@" not in rep.stdout


def test_festival_alerts_waitlist_and_shared_sun_map(isolated_env) -> None:
    TestSession, _ = isolated_env
    client = TestClient(app)

    # Whitespace-trimmed festival_alerts signup succeeds and upserts cleanly
    r1 = client.post(
        "/api/billing/waitlist",
        json={
            "product_code": "festival_alerts",
            "email": "  alerts@example.com  ",
            "billing_country": "US",
            "source_route": "/panchang/bay-area",
        },
    )
    assert r1.status_code == 200 and r1.json()["product_code"] == "festival_alerts"

    r2 = client.post(
        "/api/billing/waitlist",
        json={
            "product_code": "festival_alerts",
            "email": "alerts@example.com",
            "billing_country": "CA",
            "source_route": "/panchang/toronto",
        },
    )
    assert r2.status_code == 200

    bad = client.post(
        "/api/billing/waitlist",
        json={"product_code": "unknown_product", "email": "alerts@example.com"},
    )
    assert bad.status_code == 422

    with TestSession() as db:
        rows = db.query(WaitlistSignup).filter(WaitlistSignup.product_code == "festival_alerts").all()
        assert len(rows) == 1
        assert rows[0].email == "alerts@example.com"
        assert rows[0].billing_country == "CA"
        events = db.query(AnalyticsEvent).filter(AnalyticsEvent.event_name == "waitlist_join").all()
        assert len(events) == 1

    # Shared cached annual sun map serves consecutive dates AND festival lookups from 1 cache miss
    from backend.jyotish.ephemeris import compute_day_sun_events, get_cached_year_sun_events_map
    from backend.jyotish.festivals import _cached_year_festivals, get_festivals_for_year

    get_cached_year_sun_events_map.cache_clear()
    _cached_year_festivals.cache_clear()
    sr1, ss1, nsr1 = compute_day_sun_events("2026-12-26", 37.3688, -122.0363, "America/Los_Angeles", backend="nasa")
    sr2, ss2, nsr2 = compute_day_sun_events("2026-12-29", 37.3688, -122.0363, "America/Los_Angeles", backend="nasa")
    assert sr1 < ss1 < nsr1
    assert sr2 < ss2 < nsr2
    hits_before = get_cached_year_sun_events_map.cache_info().hits
    get_festivals_for_year(2026, 37.3688, -122.0363, "America/Los_Angeles", backend="nasa")
    assert get_cached_year_sun_events_map.cache_info().hits > hits_before

    # High-latitude polar boundary date (Tromsø entering polar day) must NOT return multi-month day length
    p_sr, p_ss, p_nsr = compute_day_sun_events("2026-05-18", 69.6492, 18.9553, "Europe/Oslo", backend="nasa")
    assert 0.0 < (p_ss - p_sr) < 1.5
    assert 0.5 < (p_nsr - p_sr) < 1.5


def test_cached_year_new_moons_and_8way_bracket_parity() -> None:
    from backend.jyotish.ephemeris import compute_sun_moon_longitudes_batch, datetime_to_jd_ut
    from backend.jyotish.panchang import (
        _cached_year_new_moons,
        _resolve_amanta_lunar_month,
        _tithi_idx_from_lons,
        compute_day_panchang,
    )
    from datetime import datetime, timezone

    # Verify cached lunar months match direct local refinement across year boundaries & Amavasya/Pratipada
    check_dates = [
        ("2026-01-18", 15, 0),
        ("2026-01-19", 15, 0),
        ("2026-12-08", 15, 0),
        ("2026-12-09", 15, 0),
        ("2026-12-31", 15, 0),
        ("2027-01-01", 15, 0),
        ("2027-01-07", 15, 0),
        ("2027-01-08", 15, 0),
    ]
    for iso, hour, minute in check_dates:
        dt = datetime.strptime(iso, "%Y-%m-%d").replace(hour=hour, minute=minute, tzinfo=timezone.utc)
        sr_jd = datetime_to_jd_ut(dt)
        s_lon, m_lon = compute_sun_moon_longitudes_batch([sr_jd], ayanamsha="lahiri", backend="nasa")[0]
        t_idx = _tithi_idx_from_lons(s_lon, m_lon)
        cached_res = _resolve_amanta_lunar_month(sr_jd, t_idx, s_lon, m_lon, "lahiri", "nasa")

        # Temporarily bypass cache by clearing & verifying against direct uncached result
        _cached_year_new_moons.cache_clear()
        fresh_nms = _cached_year_new_moons(dt.year, "lahiri", "nasa")
        assert len(fresh_nms) >= 13
        recomputed = _resolve_amanta_lunar_month(sr_jd, t_idx, s_lon, m_lon, "lahiri", "nasa")
        assert cached_res == recomputed

        # Verify against independent fallback formula directly on preceding New Moon
        elong = (m_lon - s_lon) % 360.0
        approx_nm = sr_jd - max(0.0, elong / 12.19075)
        probes = [approx_nm - 1.5 + 0.75 * i for i in range(5)]
        probe_lons = compute_sun_moon_longitudes_batch(probes, ayanamsha="lahiri", backend="nasa")
        lo, hi = probes[0], probes[-1]
        for k in range(len(probes) - 1):
            d0 = ((probe_lons[k][1] - probe_lons[k][0] + 180.0) % 360.0) - 180.0
            d1 = ((probe_lons[k + 1][1] - probe_lons[k + 1][0] + 180.0) % 360.0) - 180.0
            if d0 <= 0.0 <= d1:
                lo, hi = probes[k], probes[k + 1]
                break
        for _ in range(16):
            mid = 0.5 * (lo + hi)
            sm, mm = compute_sun_moon_longitudes_batch([mid], ayanamsha="lahiri", backend="nasa")[0]
            if (((mm - sm + 180.0) % 360.0) - 180.0) < 0.0:
                lo = mid
            else:
                hi = mid
        nm_sun, _ = compute_sun_moon_longitudes_batch([0.5 * (lo + hi)], ayanamsha="lahiri", backend="nasa")[0]
        expected_amanta = (int(nm_sun // 30.0) % 12 + 1) % 12
        assert cached_res[0] == expected_amanta, f"Mismatch on {iso}: got {cached_res[0]} vs {expected_amanta}"

    # Verify 8-way solver matches reference NASA JPL Tithi/Nakshatra segment continuity
    p = compute_day_panchang(
        date_str="2026-12-26",
        lat=37.3688,
        lon=-122.0363,
        tz_name="America/Los_Angeles",
        city_label="Bay Area, CA",
        backend="nasa",
    )
    assert len(p["tithis"]) >= 1 and p["tithis"][0]["full_name"] == "Krishna Chaturthi"
    assert len(p["nakshatras"]) >= 1 and p["nakshatras"][0]["name"] == "Ashlesha"
    for limb in ("tithis", "nakshatras", "yogas", "karanas", "moon_rashis"):
        segs = p[limb]
        for i in range(len(segs) - 1):
            assert segs[i]["end_iso"] == segs[i + 1]["start_iso"], f"{limb} discontinuity at {i}"

    # Verify Adhika Masa (May-Jun 2026 Adhika Jyeshtha has 2 consecutive New Moons with same amanta_idx=2)
    nms_2026 = _cached_year_new_moons(2026, "lahiri", "nasa")
    jyeshtha_nms = [idx for (_, idx) in nms_2026 if idx == 2]
    assert len(jyeshtha_nms) >= 2

    # Verify ayanamsha cache isolation and cache hits
    _cached_year_new_moons.cache_clear()
    nm_lahiri = _cached_year_new_moons(2026, "lahiri", "nasa")
    nm_raman = _cached_year_new_moons(2026, "raman", "nasa")
    assert nm_lahiri != nm_raman
    hits_before = _cached_year_new_moons.cache_info().hits
    assert _cached_year_new_moons(2026, "lahiri", "nasa") == nm_lahiri
    assert _cached_year_new_moons.cache_info().hits == hits_before + 1


def test_panchang_week_endpoint() -> None:
    client = TestClient(app)

    r = client.get("/api/panchang/bay-area/week?date=2026-12-26&days=7")
    assert r.status_code == 200
    assert "max-age=300" in r.headers.get("cache-control", "")
    body = r.json()
    assert body["start_date"] == "2026-12-26"
    assert body["city"]["slug"] == "bay-area"
    assert len(body["days"]) == 7
    assert [d["date"] for d in body["days"]] == [
        "2026-12-26",
        "2026-12-27",
        "2026-12-28",
        "2026-12-29",
        "2026-12-30",
        "2026-12-31",
        "2027-01-01",
    ]

    r_short = client.get("/api/panchang/bay-area/week?date=2026-12-26&days=3")
    assert r_short.status_code == 200
    assert len(r_short.json()["days"]) == 3

    # Invalid format, out-of-range dates, days bounds, unknown city
    assert client.get("/api/panchang/bay-area/week?date=not-a-date").status_code == 422
    assert client.get("/api/panchang/bay-area/week?date=9999-12-30").status_code == 422
    assert client.get("/api/panchang/bay-area/week?date=1849-12-28").status_code == 422
    assert client.get("/api/panchang/bay-area/week?date=2150-01-18").status_code == 422
    assert client.get("/api/panchang/bay-area/week?days=8").status_code == 422
    assert client.get("/api/panchang/bay-area/week?days=0").status_code == 422
    assert client.get("/api/panchang/nonexistent-city/week").status_code == 404


def test_festival_card_png_and_og_meta_and_daily_cache() -> None:
    import io
    from PIL import Image
    from backend.jyotish.daily_timing import _compute_natal_fields_cached

    client = TestClient(app)

    # Saphala Ekadashi 2027 Bay Area card PNG
    r1 = client.get("/api/festivals/2027/bay-area/saphala-ekadashi/card.png")
    assert r1.status_code == 200
    assert r1.headers.get("content-type") == "image/png"
    assert "max-age=1800" in r1.headers.get("cache-control", "")
    assert r1.content.startswith(b"\x89PNG")
    img = Image.open(io.BytesIO(r1.content))
    assert img.size == (1080, 1350)

    # Makar Sankranti 2027 Bay Area card PNG
    r2 = client.get("/api/festivals/2027/bay-area/makar-sankranti/card.png")
    assert r2.status_code == 200
    assert r2.content.startswith(b"\x89PNG")

    # Bounds & 404 handling
    assert client.get("/api/festivals/2027/bay-area/nonexistent-fest/card.png").status_code == 404
    assert client.get("/api/festivals/2027/no-such-city/saphala-ekadashi/card.png").status_code == 404
    assert client.get("/api/festivals/2020/bay-area/saphala-ekadashi/card.png").status_code == 422

    # SSR HTML og:image points to dedicated festival card PNG
    html_res = client.get("/saphala-ekadashi/2027/bay-area")
    assert html_res.status_code == 200
    assert "/api/festivals/2027/bay-area/saphala-ekadashi/card.png" in html_res.text

    # Sample family caches natal Moon/Nakshatra fields on repeat calls
    _compute_natal_fields_cached.cache_clear()
    assert client.get("/api/daily/sample?city=bay-area").status_code == 200
    hits_before = _compute_natal_fields_cached.cache_info().hits
    assert client.get("/api/daily/sample?city=bay-area").status_code == 200
    assert _compute_natal_fields_cached.cache_info().hits >= hits_before + 4


def test_festival_timezones_punya_kala_and_distinct_samples() -> None:
    client = TestClient(app)

    # Saphala Ekadashi Jan 2027 across all 7 flagship cities + NYC/NJ Atirikta-Dwadashi split
    expected_saph = {
        "bay-area": ("2027-01-02", "2027-01-02", "9:10 AM", "9:18 AM", "PST"),
        "los-angeles": ("2027-01-02", "2027-01-02", "12:57 PM", "2:56 PM", "PST"),
        "dallas": ("2027-01-02", "2027-01-02", "1:32 PM", "3:32 PM", "CST"),
        "toronto": ("2027-01-02", "2027-01-02", "1:16 PM", "3:04 PM", "EST"),
        "new-york": ("2027-01-02", "2027-01-03", "Jan 04", "EST", "EST"),
        "new-jersey": ("2027-01-02", "2027-01-03", "Jan 04", "EST", "EST"),
        "sydney": ("2027-01-03", "2027-01-03", "5:49 AM", "8:41 AM", "AEDT"),
    }
    for slug, (exp_sm, exp_vn, tok1, tok2, exp_tz) in expected_saph.items():
        r = client.get(f"/api/festivals/2027/{slug}/saphala-ekadashi")
        assert r.status_code == 200, slug
        fest = r.json()["festival"]
        ex = fest["extra"]
        assert ex["smartha_date"] == exp_sm, (slug, ex)
        assert ex["vaishnava_date"] == exp_vn, (slug, ex)
        pw = ex["parana_window"]
        assert exp_tz in pw, (slug, pw)
        assert "After " not in pw, (slug, pw)
        assert tok1 in pw and tok2 in pw, (slug, pw)
        if exp_sm != exp_vn:
            assert "Jan 03" in ex["smartha_parana_window"]
            assert exp_tz in ex["smartha_parana_window"]
            assert "After " not in ex["smartha_parana_window"]

    # Sweep ALL 2027 Ekadashis across flagship cities: never emit inverted same-day Parana windows
    import re
    from datetime import datetime as _dt
    from backend.geo.cities import list_flagship_cities
    from backend.jyotish.festivals import find_festival_by_slug

    same_day_re = re.compile(r"^([A-Z][a-z]{2}\s+\d{2}),\s+(\d{1,2}:\d{2}\s+[AP]M)\s+–\s+(\d{1,2}:\d{2}\s+[AP]M)\s+\w+$")
    for city_obj in list_flagship_cities(include_reference=True):
        eks = find_festival_by_slug("ekadashi", 2027, city_obj["lat"], city_obj["lon"], city_obj["timezone"])
        for ek in eks:
            for key in ("parana_window", "smartha_parana_window"):
                pw = ek["extra"].get(key)
                if not pw:
                    continue
                m = same_day_re.match(pw)
                if m:
                    t1 = _dt.strptime(m.group(2), "%I:%M %p")
                    t2 = _dt.strptime(m.group(3), "%I:%M %p")
                    assert t2 > t1, (city_obj["slug"], ek["slug"], key, pw)

    # Makar Sankranti exposes Punya Kala, Maha Punya Kala, and India IST ingress
    bay_ms = client.get("/api/festivals/2027/bay-area/makar-sankranti")
    assert bay_ms.status_code == 200
    ms = bay_ms.json()["festival"]
    assert "PST" in ms["extra"]["punya_kala"]
    assert "PST" in ms["extra"]["maha_punya_kala"]
    assert "IST" in ms["india_start_local"]
    assert ms["differs_from_india"] is True
    assert ms["extra"]["before_sunset"] is True
    assert ms["india_before_sunset"] is False

    # Edge cases: Sydney 2026 (after sunset locally, before sunset in India)
    syd_2026 = client.get("/api/festivals/2026/sydney/makar-sankranti")
    assert syd_2026.status_code == 200
    s26 = syd_2026.json()["festival"]
    assert s26["differs_from_india"] is True
    assert s26["extra"]["before_sunset"] is False
    assert s26["india_before_sunset"] is True

    # Edge case: US 2028 (India ingress is pre-dawn Jan 15, before sunset)
    bay_2028 = client.get("/api/festivals/2028/bay-area/makar-sankranti")
    assert bay_2028.status_code == 200
    b28 = bay_2028.json()["festival"]
    assert b28["india_before_sunset"] is True
    assert "IST" in b28["india_start_local"]

    # All 4 sample family profiles have distinct (Moon sign, Nakshatra) pairs
    sample = client.get("/api/daily/sample?city=bay-area")
    assert sample.status_code == 200
    members = sample.json()["timing"]["members"]
    assert len(members) == 4
    pairs = {(m["natal_moon_sign"], m["natal_nakshatra"]) for m in members}
    assert len(pairs) == 4


def test_analytics_funnel_events_city_inference_and_summary_auth(isolated_env, monkeypatch) -> None:
    TestSession, _ = isolated_env
    client = TestClient(app)

    # 1. Summary is hidden (404) when ANALYTICS_ADMIN_KEY is unset or too short
    monkeypatch.setenv("ANALYTICS_ADMIN_KEY", "")
    reset_settings_cache()
    assert client.get("/api/analytics/summary").status_code == 404

    monkeypatch.setenv("ANALYTICS_ADMIN_KEY", "too-short")
    reset_settings_cache()
    assert client.get("/api/analytics/summary").status_code == 404

    # 2. Record funnel events including attribution metadata & PII decoy
    pv = client.post(
        "/api/analytics/event",
        json={
            "event_name": "page_view",
            "route": "/panchang/bay-area",
            "city_slug": "bay-area",
            "meta": {
                "ref_host": "reddit.com",
                "utm_source": "r_abcdesis",
                "device": "mobile",
                "landing_path": "/panchang/bay-area",
                "email": "leak@example.com",
            },
        },
    )
    assert pv.status_code == 200

    for ev_name, meta in (
        ("date_change", {"source": "week_strip", "offset_days": 2}),
        ("share_modal_open", {"surface": "panchang_header"}),
        ("cta_click", {"target": "spotlight_check_dob_free"}),
        ("daily_dob_submit", {"action": "create", "signed_in": False}),
        ("paywall_open", {"product_code": "founding_annual", "trigger": "homepage_spotlight"}),
    ):
        r = client.post(
            "/api/analytics/event",
            json={"event_name": ev_name, "route": "/panchang/bay-area", "city_slug": "bay-area", "meta": meta},
        )
        assert r.status_code == 200, ev_name

    # 3. Waitlist signup from /panchang/bay-area infers city_slug and shares same-day anon_hash
    wl = client.post(
        "/api/billing/waitlist",
        json={
            "product_code": "festival_alerts",
            "email": "funnel@example.com",
            "billing_country": "US",
            "source_route": "/panchang/bay-area",
        },
    )
    assert wl.status_code == 200

    with TestSession() as db:
        pv_row = db.query(AnalyticsEvent).filter(AnalyticsEvent.event_name == "page_view").first()
        wl_row = db.query(AnalyticsEvent).filter(AnalyticsEvent.event_name == "waitlist_join").first()
        assert pv_row is not None and wl_row is not None
        assert wl_row.city_slug == "bay-area"
        assert wl_row.anon_hash == pv_row.anon_hash
        assert "leak@example.com" not in pv_row.meta_json
        assert "funnel@example.com" not in wl_row.meta_json

    # 4. Summary endpoint enforces Bearer token when configured and returns zero PII
    admin_key = "test-analytics-admin-key-0123456789"
    monkeypatch.setenv("ANALYTICS_ADMIN_KEY", admin_key)
    reset_settings_cache()

    assert client.get("/api/analytics/summary").status_code == 401
    assert client.get("/api/analytics/summary", headers={"Authorization": "Bearer wrong-key"}).status_code == 401
    assert client.get("/api/analytics/summary", headers={"Authorization": b"Bearer caf\xe9-non-ascii"}).status_code == 401

    # Alias city route resolves to canonical slug; query strings and '@' routes are sanitized
    wl_alias = client.post(
        "/api/billing/waitlist",
        json={
            "product_code": "founding_annual",
            "email": "alias@example.com",
            "billing_country": "US",
            "source_route": "/panchang/sf?utm_source=test",
        },
    )
    assert wl_alias.status_code == 200
    bad_route = client.post(
        "/api/analytics/event",
        json={"event_name": "cta_click", "route": "/panchang/user@example.com?foo=bar", "city_slug": "bay-area"},
    )
    assert bad_route.status_code == 200
    with TestSession() as db:
        alias_ev = (
            db.query(AnalyticsEvent)
            .filter(AnalyticsEvent.event_name == "waitlist_join", AnalyticsEvent.route == "/panchang/sf?utm_source=test")
            .first()
        )
        assert alias_ev is not None and alias_ev.city_slug == "bay-area"
        sanitized = (
            db.query(AnalyticsEvent)
            .filter(AnalyticsEvent.event_name == "cta_click", AnalyticsEvent.route == "/")
            .first()
        )
        assert sanitized is not None

    ok = client.get("/api/analytics/summary?days=7", headers={"Authorization": f"Bearer {admin_key}"})
    assert ok.status_code == 200
    body_text = ok.text
    assert "funnel@example.com" not in body_text
    assert "alias@example.com" not in body_text
    assert "leak@example.com" not in body_text
    data = ok.json()
    assert data["window_days"] == 7
    assert data["total_events"] == 9
    assert data["unique_visitors"] == 1
    assert data["traffic_sources"]["ref_host"].get("reddit.com") == 1
    assert data["traffic_sources"]["utm_source"].get("r_abcdesis") == 1
    assert data["devices"].get("mobile") == 1
    assert data["paywall_triggers"].get("founding_annual:homepage_spotlight") == 1
    assert data["waitlist_totals"]["all_time"].get("festival_alerts") == 1
    assert data["waitlist_totals"]["all_time"].get("founding_annual") == 1
    reset_settings_cache()
