"""Security, authentication, Stripe US/CA/AU billing, PNG card, email brief, Alembic & API tests (Gate 2)."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import sqlite3
import subprocess
import sys
import time
import zlib
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import stripe
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.config import get_settings, reset_settings_cache  # noqa: E402
from backend.db import AnalyticsEvent, Base, EmailLog, Purchase, User, get_db  # noqa: E402
from backend.main import app  # noqa: E402
from backend.services.email_brief import send_due_daily_briefs  # noqa: E402
from backend.services.rate_limit import limiter  # noqa: E402


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("EPHEMERIS_BACKEND", "nasa")
    monkeypatch.setenv("RESEND_API_KEY", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_secret_1234567890")
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret-0123456789-abcdef")
    monkeypatch.setenv("BRAND_NAME", "VedicTimeDemo")
    monkeypatch.setenv("DOMAIN", "demo.example.com")
    reset_settings_cache()
    limiter.reset()

    db_file = tmp_path / "gate2_test.db"
    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False}, future=True)
    TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=test_engine)

    def _override_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        yield TestSession
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()
        limiter.reset()
        reset_settings_cache()


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    parts = [pdf_bytes.decode("latin-1", errors="ignore")]
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf_bytes, re.DOTALL):
        try:
            parts.append(zlib.decompress(m.group(1)).decode("latin-1", errors="ignore"))
        except zlib.error:
            pass
    return "\n".join(parts)


def _sign_stripe_webhook(raw_body: bytes, secret: str) -> str:
    ts = int(time.time())
    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    digest = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={digest}"


def _login_client(client: TestClient, email: str) -> str:
    r = client.post("/api/auth/magic-link", json={"email": email, "next_path": "/daily"})
    assert r.status_code == 200
    dev_url = r.json()["dev_verify_url"]
    token = parse_qs(urlparse(dev_url).query)["token"][0]
    v = client.get(f"/api/auth/verify?token={token}&format=json")
    assert v.status_code == 200
    return token


# ---------------------------------------------------------------------------
# 1. Subprocess Isolation & Deleted Vulnerability Endpoints & Security Headers
# ---------------------------------------------------------------------------
def test_backend_main_nasa_subprocess_no_swisseph() -> None:
    script = """
import sys
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)
r = client.get("/api/panchang/bay-area?date=2026-12-16")
assert r.status_code == 200, r.text
assert r.json()["tithis"]

loaded = set(sys.modules)
assert "swisseph" not in loaded, "swisseph loaded during NASA runtime!"
assert "pyswisseph" not in loaded, "pyswisseph loaded during NASA runtime!"
"""
    env = dict(os.environ)
    env["EPHEMERIS_BACKEND"] = "nasa"
    env["ENVIRONMENT"] = "production"
    env["SESSION_SECRET"] = "test-production-secret-key-at-least-32-chars-long"
    env["PYTHONPATH"] = str(ROOT_DIR)
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(ROOT_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"


def test_deleted_llm_endpoints_cors_and_security_headers(isolated_env) -> None:
    client = TestClient(app)

    # Deleted vulnerabilities MUST return 404
    assert client.post("/api/llm/save-server-key", json={"llm_provider": "openai", "llm_api_key": "x"}).status_code == 404
    assert client.post("/api/llm/test", json={"llm_provider": "openai"}).status_code == 404

    # Security headers on normal GET
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

    # CORS allowlist: trusted allowed, untrusted denied
    ok_preflight = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert ok_preflight.headers.get("access-control-allow-origin") == "http://localhost:5173"

    evil_preflight = client.options(
        "/api/health",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in {k.lower() for k in evil_preflight.headers}


# ---------------------------------------------------------------------------
# 2. Magic-Link Single-Use Cookie Auth & Tampered Cookie Rejection
# ---------------------------------------------------------------------------
def test_magic_link_single_use_and_cookie_security(isolated_env) -> None:
    client = TestClient(app)

    token = _login_client(client, "member@example.com")
    # Signed HttpOnly cookie set on client
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["authenticated"] is True
    assert me.json()["user"]["email"] == "member@example.com"

    # Verify HttpOnly + SameSite attribute on cookie header explicitly
    # Request a second link for another email to inspect Set-Cookie directly
    r2 = client.post("/api/auth/magic-link", json={"email": "other@example.com", "next_path": "/daily"})
    tok2 = parse_qs(urlparse(r2.json()["dev_verify_url"]).query)["token"][0]
    ver2 = TestClient(app).get(f"/api/auth/verify?token={tok2}&format=json")
    set_cookie = ver2.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie

    # Reusing the same magic link token MUST return 400
    reuse = client.get(f"/api/auth/verify?token={token}&format=json")
    assert reuse.status_code == 400

    # Tampered cookie fails authentication cleanly
    bad_client = TestClient(app)
    bad_client.cookies.set(get_settings().session_cookie_name, "fake-id.fake-tok.bad-sig")
    assert bad_client.get("/api/auth/me").json()["authenticated"] is False
    assert bad_client.get("/api/daily/profiles").status_code == 401

    # Logout revokes DB session
    out = client.post("/api/auth/logout")
    assert out.status_code == 200
    assert client.get("/api/auth/me").json()["authenticated"] is False
    assert client.get("/api/daily/profiles").status_code == 401


# ---------------------------------------------------------------------------
# 3. Rate Limiting (429 with Retry-After)
# ---------------------------------------------------------------------------
def test_rate_limits_magic_link_and_daily_explain(isolated_env) -> None:
    client = TestClient(app)

    # /api/auth/magic-link: 5/hr per IP/email -> 6th returns 429
    for i in range(5):
        ok = client.post("/api/auth/magic-link", json={"email": f"rl{i}@example.com", "next_path": "/daily"})
        assert ok.status_code == 200
    blocked_ml = client.post("/api/auth/magic-link", json={"email": "rl5@example.com", "next_path": "/daily"})
    assert blocked_ml.status_code == 429
    assert int(blocked_ml.headers.get("retry-after", "0")) >= 1

    # /api/daily/explain: 15/day -> 16th returns 429
    payload = {
        "facts": {"date": "2026-12-16", "city": "Bay Area", "status": "AMBER"},
        "default_explanation": "Routine planning works best today during afternoon Hora.",
        "language": "english",
    }
    for _ in range(15):
        r = client.post("/api/daily/explain", json=payload)
        assert r.status_code == 200
    blocked_exp = client.post("/api/daily/explain", json=payload)
    assert blocked_exp.status_code == 429
    assert int(blocked_exp.headers.get("retry-after", "0")) >= 1


# ---------------------------------------------------------------------------
# 4. Panchang, 1080x1350 PNG Card, Festivals & SEO Injection
# ---------------------------------------------------------------------------
def test_panchang_card_festivals_and_seo_routes(isolated_env) -> None:
    client = TestClient(app)

    p = client.get("/api/panchang/bay-area?date=2026-12-16")
    assert p.status_code == 200
    pdata = p.json()
    assert pdata["city"]["slug"] == "bay-area"
    assert pdata["tithis"] and pdata["windows"]["rahu_kaal"] and pdata["windows"]["abhijit_muhurta"]

    # By-coords route must NOT get captured by /{city}
    coords = client.get("/api/panchang/by-coords?lat=37.3688&lon=-122.0363&date=2026-12-16")
    assert coords.status_code == 200

    # PNG Share Card 1080x1350
    card = client.get("/api/panchang/bay-area/card.png?date=2026-12-16")
    assert card.status_code == 200
    assert card.headers["content-type"] == "image/png"
    img = Image.open(io.BytesIO(card.content))
    assert img.size == (1080, 1350)

    # 2027 US vs India Makar Sankranti split
    fest = client.get("/api/festivals/2027/bay-area/makar-sankranti")
    assert fest.status_code == 200
    f_obj = fest.json()["festival"]
    assert f_obj["date"] == "2027-01-14"
    assert f_obj["india_date"] == "2027-01-15"
    assert f_obj["differs_from_india"] is True

    # SEO HTML injection + robots/sitemap
    html_bay = client.get("/panchang/bay-area")
    assert html_bay.status_code == 200
    assert "Bay Area" in html_bay.text
    assert re.search(r"/api/panchang/bay-area/card\.png\?date=\d{4}-\d{2}-\d{2}", html_bay.text)
    assert '<meta property="og:image:width" content="1080" />' in html_bay.text
    assert '<meta property="og:image:height" content="1350" />' in html_bay.text
    assert (
        "Bay Area, CA daily Panchang: local sunrise timings, Rahu Kaal, Ekadashi, and festival dates."
        in html_bay.text
    )
    assert "Jyotish Vani" not in html_bay.text
    assert "Swiss Ephemeris" not in html_bay.text

    robots = client.get("/robots.txt")
    assert robots.status_code == 200 and "Sitemap:" in robots.text
    assert "Allow: /api/festivals/*/card.png" in robots.text
    assert "Allow: /api/panchang/*/card.png" in robots.text
    assert "Disallow: /api/" in robots.text
    assert "Disallow: /checkout/" in robots.text
    assert client.head("/robots.txt").status_code == 200

    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200 and "/panchang/bay-area" in sitemap.text
    assert client.head("/sitemap.xml").status_code == 200
    for city_slug in ("bay-area", "los-angeles", "new-york", "new-jersey", "dallas", "toronto", "sydney"):
        assert f"/saphala-ekadashi/2027/{city_slug}" in sitemap.text
        assert f"/makar-sankranti/2027/{city_slug}" in sitemap.text


def test_seo_jsonld_canonical_404s_and_sydney_maha_shivaratri() -> None:
    import json
    from backend.geo.cities import get_city_by_slug
    from backend.jyotish.festivals import VALID_FESTIVAL_SLUGS, get_festivals_for_year

    client = TestClient(app)

    def _extract_ld_json(html_text: str) -> dict:
        m = re.search(
            r'<script type="application/ld\+json">(.*?)</script>',
            html_text,
            flags=re.DOTALL,
        )
        assert m is not None, "Missing JSON-LD script block"
        return json.loads(m.group(1))

    def _extract_canonical(html_text: str) -> str:
        m = re.search(r'<link rel="canonical" href="([^"]+)"\s*/?>', html_text)
        assert m is not None, "Missing canonical link"
        return m.group(1)

    # Festival pages emit WebPage + BreadcrumbList (zero Event critical errors)
    for path in (
        "/saphala-ekadashi/2027/bay-area",
        "/saphala-ekadashi/2027/new-york",
        "/saphala-ekadashi/2027/toronto",
        "/maha-shivaratri/2027/sydney",
    ):
        res = client.get(path)
        assert res.status_code == 200, path
        assert '"@type": "Event"' not in res.text
        assert '"@type":"Event"' not in res.text
        assert _extract_canonical(res.text).endswith(path)
        assert "noindex" not in res.text
        ld = _extract_ld_json(res.text)
        types = {node.get("@type") for node in ld.get("@graph", [])}
        assert types == {"WebPage", "BreadcrumbList"}, (path, ld)
        bc = next(n for n in ld["@graph"] if n["@type"] == "BreadcrumbList")
        assert len(bc["itemListElement"]) == 3

    # Alias route canonicalizes to canonical festival + city slug
    alias_res = client.get("/pongal/2027/nyc")
    assert alias_res.status_code == 200
    assert _extract_canonical(alias_res.text).endswith("/makar-sankranti/2027/new-york")

    # Checkout success stays 200 but noindex without canonical
    chk = client.get("/checkout/success")
    assert chk.status_code == 200
    assert '<meta name="robots" content="noindex, nofollow" />' in chk.text
    assert 'rel="canonical"' not in chk.text

    # True HTTP 404s for unknown routes, invalid city, invalid festival, bad/unicode/5-digit year, extra segment
    for bad_path in (
        "/nonexistent-test-route",
        "/saphala-ekadashi/2027/invalid-city",
        "/invalid-festival/2027/bay-area",
        "/saphala-ekadashi/2020/bay-area",
        "/saphala-ekadashi/02027/bay-area",
        "/saphala-ekadashi/²/bay-area",
        "/saphala-ekadashi/2026/bay-area",
        "/panchang/invalid-city",
        "/saphala-ekadashi/2027/bay-area/extra",
        "/a/2027/bay-area",
    ):
        r404 = client.get(bad_path)
        assert r404.status_code == 404, (bad_path, r404.status_code)
        assert '<meta name="robots" content="noindex, nofollow" />' in r404.text
        assert 'rel="canonical"' not in r404.text
        assert "application/ld+json" not in r404.text

    # Sydney Maha Shivaratri 2027 API + PNG card check
    ms = client.get("/api/festivals/2027/sydney/maha-shivaratri")
    assert ms.status_code == 200
    ms_f = ms.json()["festival"]
    assert ms_f["date"] == "2027-03-06"
    assert "AEDT (Nishita)" in ms_f["extra"].get("puja_window", "")
    ms_card = client.get("/api/festivals/2027/sydney/maha-shivaratri/card.png")
    assert ms_card.status_code == 200 and ms_card.content.startswith(b"\x89PNG")

    # Every festival slug generated across 2025-2030 is in VALID_FESTIVAL_SLUGS
    ba = get_city_by_slug("bay-area")
    assert ba is not None
    for yr in range(2025, 2031):
        for item in get_festivals_for_year(yr, ba["lat"], ba["lon"], ba["timezone"], backend="nasa"):
            assert item["slug"] in VALID_FESTIVAL_SLUGS, (yr, item["slug"])


def test_root_city_slug_redirects() -> None:
    from backend.geo.cities import FLAGSHIP_CITIES
    from backend.main import _RESERVED_TOP_LEVEL_SLUGS

    client = TestClient(app)

    # No canonical city slug or alias may collide with reserved top-level routes
    for city in FLAGSHIP_CITIES:
        assert city["slug"].lower() not in _RESERVED_TOP_LEVEL_SLUGS, city["slug"]
        for alias in city.get("aliases", []):
            assert alias.lower() not in _RESERVED_TOP_LEVEL_SLUGS, (city["slug"], alias)

    cases = [
        ("/bay-area", "/panchang/bay-area"),
        ("/fremont", "/panchang/bay-area"),
        ("/nj", "/panchang/new-jersey"),
        ("/edison", "/panchang/new-jersey"),
        ("/new-jersey", "/panchang/new-jersey"),
        ("/nyc", "/panchang/new-york"),
        ("/new-york", "/panchang/new-york"),
        ("/dallas", "/panchang/dallas"),
        ("/frisco", "/panchang/dallas"),
        ("/toronto", "/panchang/toronto"),
        ("/brampton", "/panchang/toronto"),
        ("/sydney", "/panchang/sydney"),
        ("/la", "/panchang/los-angeles"),
        ("/NJ?utm_source=whatsapp&utm_campaign=saphala", "/panchang/new-jersey?utm_source=whatsapp&utm_campaign=saphala"),
    ]
    for src, expected_loc in cases:
        res_get = client.get(src, follow_redirects=False)
        assert res_get.status_code == 301, (src, res_get.status_code)
        assert res_get.headers.get("location") == expected_loc, (src, res_get.headers.get("location"))

    # HEAD support
    res_head = client.head("/bay-area", follow_redirects=False)
    assert res_head.status_code == 301
    assert res_head.headers.get("location") == "/panchang/bay-area"

    # Unknown single-segment route still returns true 404
    res_404 = client.get("/nonexistent-test-route", follow_redirects=False)
    assert res_404.status_code == 404


# ---------------------------------------------------------------------------
# 5. Family Profiles (Max 5), Sample Demo & Cached Daily Explainer
# ---------------------------------------------------------------------------
def test_family_profiles_cap_and_daily_explain_cache(isolated_env) -> None:
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from backend.db import User

    TestSession = isolated_env
    client = TestClient(app)

    la_today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
    future_iso = (la_today + timedelta(days=3)).isoformat()
    past_iso = (la_today - timedelta(days=2)).isoformat()

    sample = client.get(f"/api/daily/sample?city=bay-area&date={future_iso}")
    assert sample.status_code == 200
    assert len(sample.json()["timing"]["members"]) == 4

    # Guest POST /api/daily/family: 1 member today = 200, 2 members = 403, past/future date = 403
    one_member = {
        "name": "Self",
        "relationship_label": "Self",
        "birth_date": "1990-05-10",
        "birth_time": "08:30",
        "place_name": "Bay Area, CA",
        "lat": 37.3688,
        "lon": -122.0363,
        "timezone": "America/Los_Angeles",
    }
    assert client.post("/api/daily/family", json={"city_slug": "bay-area", "members": [one_member]}).status_code == 200
    r_two = client.post(
        "/api/daily/family",
        json={"city_slug": "bay-area", "members": [one_member, {**one_member, "name": "Partner"}]},
    )
    assert r_two.status_code == 403 and r_two.json()["detail"]["code"] == "FOUNDING_REQUIRED"
    r_future = client.post(
        "/api/daily/family",
        json={"city_slug": "bay-area", "date": future_iso, "members": [one_member]},
    )
    assert r_future.status_code == 403 and r_future.json()["detail"]["code"] == "FOUNDING_REQUIRED"
    r_past = client.post(
        "/api/daily/family",
        json={"city_slug": "bay-area", "date": past_iso, "members": [one_member]},
    )
    assert r_past.status_code == 403 and r_past.json()["detail"]["code"] == "FOUNDING_REQUIRED"

    # Spoofed sample IDs & mixed sample/real must be blocked (P0 #1)
    r_spoof = client.post(
        "/api/daily/family",
        json={
            "city_slug": "bay-area",
            "date": future_iso,
            "members": [
                {**one_member, "id": "sample-1"},
                {**one_member, "id": "sample-2"},
            ],
        },
    )
    assert r_spoof.status_code == 403 and r_spoof.json()["detail"]["code"] == "FOUNDING_REQUIRED"
    r_mixed = client.post(
        "/api/daily/family",
        json={
            "city_slug": "bay-area",
            "members": [{"id": "sample-aarav", "name": "Aarav"}, one_member],
        },
    )
    assert r_mixed.status_code == 403 and r_mixed.json()["detail"]["code"] == "FOUNDING_REQUIRED"

    # Valid canonical sample IDs on future date are allowed and ignore spoofed birth fields
    r_valid_sample = client.post(
        "/api/daily/family",
        json={
            "city_slug": "bay-area",
            "date": future_iso,
            "members": [{"id": "sample-aarav", "name": "Spoofed", "birth_date": "2005-01-01", "birth_time": "00:00"}],
        },
    )
    assert r_valid_sample.status_code == 200
    assert r_valid_sample.json()["members"][0]["name"] == "Aarav (Self)"

    # Timezone spoofing on US coords must NOT bypass today-only gate (P1 #2)
    tomorrow_utc14 = datetime.now(ZoneInfo("Pacific/Kiritimati")).date().isoformat()
    if tomorrow_utc14 != la_today.isoformat():
        r_tz_spoof = client.post(
            "/api/daily/family",
            json={
                "lat": 37.3688,
                "lon": -122.0363,
                "timezone": "Pacific/Kiritimati",
                "date": tomorrow_utc14,
                "members": [one_member],
            },
        )
        assert r_tz_spoof.status_code == 403 and r_tz_spoof.json()["detail"]["code"] == "FOUNDING_REQUIRED"

    # Free signed-in account: 1 saved profile allowed, 2nd = 403, non-today my-family = 403
    _login_client(client, "family@example.com")
    first_prof = client.post("/api/daily/profiles", json={**one_member, "name": "Family 1"})
    assert first_prof.status_code == 200
    second_free = client.post("/api/daily/profiles", json={**one_member, "name": "Family 2"})
    assert second_free.status_code == 403 and second_free.json()["detail"]["code"] == "FOUNDING_REQUIRED"
    non_today = client.get(f"/api/daily/my-family?date={future_iso}")
    assert non_today.status_code == 403 and non_today.json()["detail"]["code"] == "FOUNDING_REQUIRED"

    # Upgrade to Founding Member -> up to 5 profiles & arbitrary dates unlocked
    with TestSession() as db:
        u = db.query(User).filter(User.email == "family@example.com").first()
        u.founding_member_active = True
        db.commit()

    for idx in range(1, 5):
        res = client.post("/api/daily/profiles", json={**one_member, "name": f"Family {idx + 1}"})
        assert res.status_code == 200

    # 6th profile must fail with 400
    sixth = client.post(
        "/api/daily/profiles",
        json={**one_member, "name": "Family 6", "birth_date": "1992-01-01", "birth_time": "09:00"},
    )
    assert sixth.status_code == 400

    my_fam = client.get(f"/api/daily/my-family?date={future_iso}")
    assert my_fam.status_code == 200
    assert len(my_fam.json()["timing"]["members"]) == 5

    # If Founding lapses, my-family preserves DB rows but caps timing calculation to 1 (P1 #7)
    with TestSession() as db:
        u = db.query(User).filter(User.email == "family@example.com").first()
        u.founding_member_active = False
        db.commit()
    lapsed = client.get("/api/daily/my-family")
    assert lapsed.status_code == 200
    assert len(lapsed.json()["profiles"]) == 5
    assert len(lapsed.json()["timing"]["members"]) == 1

    # Daily explainer caches cleanly (1st uncached, 2nd cached)
    explain_payload = {
        "facts": {
            "date": "2026-12-16",
            "city": "Bay Area, CA",
            "status": "GREEN",
            "moon_house": 10,
            "tara_name": "Sampat",
            "golden_window": "11:44 AM – 12:23 PM",
            "rahu_kaal": "12:03 PM – 1:15 PM",
            "vara_lord": "Mercury",
        },
        "default_explanation": "Supportive Moon transit in the 10th house favors key work calls around Abhijit.",
        "language": "english",
    }
    first = client.post("/api/daily/explain", json=explain_payload)
    assert first.status_code == 200
    assert first.json()["source"] == "deterministic"
    assert first.json()["cached"] is False

    second = client.post("/api/daily/explain", json=explain_payload)
    assert second.status_code == 200
    assert second.json()["cached"] is True
    assert second.json()["explanation"] == first.json()["explanation"]


# ---------------------------------------------------------------------------
# 6. Stripe Checkout (US/CA/AU Only, GB/EU Blocked), Webhooks, PDF Access & Email
# ---------------------------------------------------------------------------
def test_stripe_geo_block_webhook_idempotency_pdf_and_email_briefs(isolated_env, monkeypatch) -> None:
    TestSession = isolated_env
    anon = TestClient(app)

    # Mock Stripe Checkout Session create & verify server-side price
    captured_stripe_calls: list[dict] = []

    def _fake_stripe_create(**kwargs):
        captured_stripe_calls.append(kwargs)
        return {
            "id": f"cs_test_{len(captured_stripe_calls)}",
            "url": f"https://checkout.stripe.test/pay/{len(captured_stripe_calls)}",
        }

    monkeypatch.setattr(stripe.checkout.Session, "create", _fake_stripe_create)

    manglik_birth = {
        "primary": {
            "name": "Jaswinder Kaur",
            "gender": "Female",
            "birth_date": "1969-01-02",
            "birth_time": "19:30",
            "place_name": "Jalandhar, India",
            "lat": 31.32556,
            "lon": 75.57917,
            "timezone": "Asia/Kolkata",
        }
    }

    # GB and EU-27 blocked (403 GEO_RESTRICTED), including CF-IPCountry override
    gb_resp = anon.post(
        "/api/billing/checkout",
        json={
            "product_code": "founding_annual",
            "email": "ukuser@example.com",
            "billing_country": "GB",
            "terms_accepted": True,
        },
    )
    assert gb_resp.status_code == 403
    assert gb_resp.json()["detail"]["code"] == "GEO_RESTRICTED"

    de_resp = anon.post(
        "/api/billing/checkout",
        json={
            "product_code": "founding_annual",
            "email": "euuser@example.com",
            "billing_country": "DE",
            "terms_accepted": True,
        },
    )
    assert de_resp.status_code == 403

    cf_gb_resp = anon.post(
        "/api/billing/checkout",
        headers={"CF-IPCountry": "GB"},
        json={
            "product_code": "founding_annual",
            "email": "sneaky@example.com",
            "billing_country": "US",
            "terms_accepted": True,
        },
    )
    assert cf_gb_resp.status_code == 403

    # Terms unchecked MUST fail (400)
    no_terms = anon.post(
        "/api/billing/checkout",
        json={
            "product_code": "founding_annual",
            "email": "buyer_a@example.com",
            "billing_country": "US",
            "terms_accepted": False,
        },
    )
    assert no_terms.status_code == 400

    # User A authenticates and checks out BOTH Manglik PDF and Founding Annual
    user_a = TestClient(app)
    _login_client(user_a, "buyer_a@example.com")
    user_b = TestClient(app)
    _login_client(user_b, "buyer_b@example.com")

    # Manglik Check & Match public routes work cleanly
    chk = user_a.post("/api/manglik/check", json=manglik_birth["primary"])
    assert chk.status_code == 200 and chk.json()["manglik"]["severity"] == "Cancelled / Mild"

    # Attempt to spoof amount_cents=1 is ignored — server sets 1900 cents
    co_pdf = user_a.post(
        "/api/billing/checkout",
        json={
            "product_code": "manglik_pdf",
            "email": "buyer_a@example.com",
            "billing_country": "US",
            "terms_accepted": True,
            "amount_cents": 1,
            "manglik_payload": manglik_birth,
        },
    )
    assert co_pdf.status_code == 200
    pdf_purchase = co_pdf.json()
    assert pdf_purchase["amount_cents"] == 1900
    pdf_pid = pdf_purchase["purchase_id"]
    dl_token = pdf_purchase["download_token"]

    # Unpaid PDF rejected with 402 for owner, and 401 for totally unauthenticated without token
    assert anon.get(f"/api/manglik/report/{pdf_pid}.pdf").status_code == 401
    assert user_a.get(f"/api/manglik/report/{pdf_pid}.pdf").status_code == 402

    # Invalid webhook signature -> 400
    bad_wh = anon.post(
        "/api/billing/webhook",
        content=b"{}",
        headers={"stripe-signature": "t=123,v1=deadbeef"},
    )
    assert bad_wh.status_code == 400

    # Valid signed webhook completes Manglik PDF purchase + replay is idempotent
    wh_secret = get_settings().stripe_webhook_secret
    ev_pdf_payload = json.dumps(
        {
            "id": "evt_test_pdf_001",
            "object": "event",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": pdf_purchase["session_id"],
                    "payment_intent": "pi_test_pdf_001",
                    "metadata": {"purchase_id": pdf_pid, "product_code": "manglik_pdf"},
                }
            },
        }
    ).encode("utf-8")
    sig_pdf = _sign_stripe_webhook(ev_pdf_payload, wh_secret)
    wh1 = anon.post("/api/billing/webhook", content=ev_pdf_payload, headers={"stripe-signature": sig_pdf})
    assert wh1.status_code == 200 and wh1.json()["duplicate"] is False

    wh1_replay = anon.post("/api/billing/webhook", content=ev_pdf_payload, headers={"stripe-signature": sig_pdf})
    assert wh1_replay.status_code == 200 and wh1_replay.json()["duplicate"] is True

    # User B cannot download User A's PDF -> 403
    assert user_b.get(f"/api/manglik/report/{pdf_pid}.pdf").status_code == 403

    # User A (and dl token) downloads valid Second Opinion PDF
    pdf_resp = user_a.get(f"/api/manglik/report/{pdf_pid}.pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-") and len(pdf_resp.content) > 10000
    txt = _extract_pdf_text(pdf_resp.content)
    assert "VedicTimeDemo" in txt
    assert "Jyotish Vani" not in txt
    assert "Swiss Ephemeris" not in txt

    # Checkout Founding Annual & activate via webhook -> triggers daily brief
    co_ann = user_a.post(
        "/api/billing/checkout",
        json={
            "product_code": "founding_annual",
            "email": "buyer_a@example.com",
            "billing_country": "CA",
            "terms_accepted": True,
        },
    )
    assert co_ann.status_code == 200
    ann_pid = co_ann.json()["purchase_id"]
    ev_ann_payload = json.dumps(
        {
            "id": "evt_test_ann_001",
            "object": "event",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": co_ann.json()["session_id"],
                    "payment_intent": "pi_test_ann_001",
                    "subscription": "sub_test_ann_001",
                    "customer": "cus_test_001",
                    "metadata": {"purchase_id": ann_pid, "product_code": "founding_annual"},
                }
            },
        }
    ).encode("utf-8")
    sig_ann = _sign_stripe_webhook(ev_ann_payload, wh_secret)
    assert anon.post("/api/billing/webhook", content=ev_ann_payload, headers={"stripe-signature": sig_ann}).status_code == 200

    assert user_a.get("/api/auth/me").json()["user"]["founding_member_active"] is True

    # Run daily morning brief job (dry_run=True, force_hour=True)
    with TestSession() as db:
        s1 = send_due_daily_briefs(db, dry_run=True, force_hour=True)
        assert s1["sent"] == 1
        assert "<img" not in (s1["sample_html"] or "").lower()

        # Idempotent same-day re-run skips duplicate
        s2 = send_due_daily_briefs(db, dry_run=True, force_hour=True)
        assert s2["sent"] == 0
        assert s2["skipped_duplicate"] == 1

        email_log = db.query(EmailLog).first()
        assert email_log is not None
        # Extract brief-click link & unsubscribe link from rendered HTML
        import html as _html

        click_match = re.search(r"(/api/analytics/brief-click\?[^\"']+)", s1["sample_html"])
        unsub_match = re.search(r"(/api/auth/unsubscribe\?[^\"']+)", s1["sample_html"])
        assert click_match and unsub_match
        click_url = _html.unescape(click_match.group(1))
        unsub_url = _html.unescape(unsub_match.group(1))

    click_resp = anon.get(click_url, follow_redirects=False)
    assert click_resp.status_code == 302
    assert click_resp.headers["location"] == "/daily"

    with TestSession() as db:
        refreshed_log = db.query(EmailLog).first()
        assert refreshed_log.click_count == 1

    # Unsubscribe in 1 click disables brief emails
    unsub_resp = anon.get(unsub_url)
    assert unsub_resp.status_code == 200
    assert user_a.get("/api/auth/me").json()["user"]["email_brief_enabled"] is False


# ---------------------------------------------------------------------------
# 7. Analytics PII Stripping & Alembic Schema Verification
# ---------------------------------------------------------------------------
def test_analytics_pii_stripping(isolated_env) -> None:
    TestSession = isolated_env
    client = TestClient(app)

    # Disallowed event rejected cleanly
    bad_ev = client.post("/api/analytics/event", json={"event_name": "arbitrary_evil", "route": "/"})
    assert bad_ev.status_code == 422

    # Valid event strips PII fields from meta
    ok_ev = client.post(
        "/api/analytics/event",
        json={
            "event_name": "card_share",
            "route": "/panchang/bay-area",
            "city_slug": "bay-area",
            "meta": {
                "email": "secret@example.com",
                "name": "Private Name",
                "birth_date": "1990-01-01",
                "surface": "whatsapp_button",
            },
        },
    )
    assert ok_ev.status_code == 200

    with TestSession() as db:
        row = db.query(AnalyticsEvent).filter(AnalyticsEvent.event_name == "card_share").first()
        assert row is not None
        meta = json.loads(row.meta_json)
        assert meta == {"surface": "whatsapp_button"}
        assert "secret@example.com" not in row.meta_json
        assert "Private Name" not in row.meta_json


def test_alembic_upgrade_head_clean_sqlite(tmp_path) -> None:
    alembic_bin = Path(sys.executable).parent / "alembic"
    db_file = tmp_path / "alembic_verify.db"
    env = dict(os.environ)
    env["DATABASE_URL"] = f"sqlite:///{db_file}"
    env["PYTHONPATH"] = str(ROOT_DIR)

    proc = subprocess.run(
        [str(alembic_bin), "-c", str(ROOT_DIR / "backend" / "alembic.ini"), "upgrade", "head"],
        cwd=str(ROOT_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Alembic upgrade failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"

    conn = sqlite3.connect(db_file)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()

    expected_tables = {
        "profiles",
        "conversations",
        "messages",
        "users",
        "sessions",
        "magic_links",
        "family_profiles",
        "purchases",
        "stripe_events",
        "ai_cache",
        "analytics_events",
        "email_logs",
    }
    assert expected_tables.issubset(tables)


def test_check_analytics_cli_helpers(isolated_env, tmp_path, monkeypatch) -> None:
    import importlib.util

    script_path = ROOT_DIR / "scripts" / "check_analytics.py"
    spec = importlib.util.spec_from_file_location("check_analytics", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # load_env_file parsing (comments, export, quotes)
    secret_key = "test-admin-key-not-real-0123456789"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment line\n"
        f'export ANALYTICS_ADMIN_KEY="{secret_key}"\n'
        "EMPTY_VAL=\n"
        "PLAIN_VAL='hello'\n",
        encoding="utf-8",
    )
    parsed = mod.load_env_file(env_file)
    assert parsed["ANALYTICS_ADMIN_KEY"] == secret_key
    assert parsed["PLAIN_VAL"] == "hello"
    assert parsed["EMPTY_VAL"] == ""

    # Format real /api/analytics/summary output without leaking secret key
    monkeypatch.setenv("ANALYTICS_ADMIN_KEY", secret_key)
    from backend.config import get_settings

    get_settings.cache_clear()
    try:
        client = TestClient(app)
        assert client.get("/api/analytics/summary?days=7").status_code == 401
        ev = client.post(
            "/api/analytics/event",
            json={
                "event_name": "page_view",
                "route": "/saphala-ekadashi/2027/bay-area",
                "city_slug": "bay-area",
                "meta": {"ref_host": "l.instagram.com", "utm_source": "ig", "device": "mobile"},
            },
        )
        assert ev.status_code == 200

        res = client.get(
            "/api/analytics/summary?days=7",
            headers={"Authorization": f"Bearer {secret_key}"},
        )
        assert res.status_code == 200
        report = mod.format_report(res.json(), base_url="https://clearpanchang.com")
        assert "ClearPanchang Analytics — Last 7 day(s)" in report
        assert "Unique visitors : 1" in report
        assert "page_view" in report
        assert "l.instagram.com: 1" in report
        assert "ig: 1" in report
        assert "mobile: 1" in report
        assert "/saphala-ekadashi/2027/bay-area" in report
        assert "Recent Page Views (latest 25)" in report
        assert "l.instagram.com (utm=ig)" in report
        assert "Z |" in report
        assert secret_key not in report
    finally:
        get_settings.cache_clear()


def test_analytics_bot_filter_and_recent_visits(isolated_env, monkeypatch) -> None:
    from backend.config import get_settings
    from backend.db import AnalyticsEvent

    TestSession = isolated_env
    secret_key = "bot-filter-admin-key-0123456789"
    monkeypatch.setenv("ANALYTICS_ADMIN_KEY", secret_key)
    get_settings.cache_clear()
    try:
        client = TestClient(app)

        bot_uas = [
            "meta-externalagent/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)",
            "meta-webindexer/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)",
            "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
            "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
            "Mozilla/5.0 (compatible; Google-InspectionTool/1.0;)",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 HeadlessChrome/120.0.0.0 Safari/537.36",
            "curl/8.7.1",
        ]
        for ua in bot_uas:
            r = client.post(
                "/api/analytics/event",
                headers={"User-Agent": ua},
                json={"event_name": "page_view", "route": "/saphala-ekadashi/2027/bay-area", "city_slug": "bay-area"},
            )
            assert r.status_code == 200, ua
            assert r.json() == {"recorded": False, "filtered": "bot"}, ua

        with TestSession() as db:
            assert db.query(AnalyticsEvent).count() == 0

        # Real browsers & mobile in-app WebViews (Instagram, Facebook, WhatsApp) must NOT be filtered
        human_uas = [
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Version/18.1 Mobile/15E148 Safari/604.1",
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Instagram 350.0.0.21.96",
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 [FBAN/FBIOS;FBAV/480.0.0.0]",
            "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 WhatsApp/2.24.20 Mobile Safari/537.36",
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) DuckDuckGo/7 Safari/605.1.15",
            "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 YaBrowser/24.10.0.0 Yandex/24.10 Mobile Safari/537.36",
        ]
        for ua in human_uas:
            r = client.post(
                "/api/analytics/event",
                headers={"User-Agent": ua},
                json={
                    "event_name": "page_view",
                    "route": "/saphala-ekadashi/2027/bay-area",
                    "city_slug": "bay-area",
                    "meta": {"ref_host": "l.instagram.com", "utm_source": "ig", "device": "mobile"},
                },
            )
            assert r.status_code == 200, ua
            assert r.json() == {"recorded": True}, ua

        summary = client.get(
            "/api/analytics/summary?days=7",
            headers={"Authorization": f"Bearer {secret_key}"},
        )
        assert summary.status_code == 200
        body = summary.json()
        assert body["total_events"] == len(human_uas)
        visits = body["recent_visits"]
        assert len(visits) == len(human_uas)
        expected_keys = {"created_at", "anon_short", "route", "city_slug", "ref_host", "utm_source", "device"}
        for v in visits:
            assert set(v.keys()) == expected_keys
            assert v["created_at"].endswith("Z")
            assert len(v["anon_short"]) == 8
            assert v["ref_host"] == "l.instagram.com"
            assert v["utm_source"] == "ig"
            assert v["device"] == "mobile"
    finally:
        get_settings.cache_clear()
