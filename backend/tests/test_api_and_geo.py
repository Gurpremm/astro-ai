"""Automated tests for granular Indian/Global place search, historical DST, and signed cookie isolation."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import reset_settings_cache
from backend.db import Base, get_db
from backend.geo.resolver import get_places_count, resolve_birth_datetime, search_places
from backend.main import app
from backend.services.rate_limit import limiter


@pytest.mark.asyncio
async def test_granular_indian_places_search():
    assert get_places_count() > 10000  # Confirm full GeoNames India index is active

    for city in ("New Delhi", "Kumbakonam", "Sikar", "Deoghar", "Almora"):
        hits = await search_places(city, limit=5, allow_remote=False)
        assert len(hits) >= 1, f"Expected local match for {city}"
        assert any(h["country_code"] == "IN" for h in hits)

    # Disambiguation test: Rampur exists in multiple Indian states
    rampur_hits = await search_places("Rampur", limit=10, allow_remote=False)
    states = {h["state"] for h in rampur_hits if h["state"]}
    assert len(states) >= 2


def test_historical_dst_resolution():
    # India IST (no DST)
    dt_in, tz_in = resolve_birth_datetime("1995-07-15", "08:30", 28.6139, 77.2090)
    assert tz_in == "Asia/Kolkata"
    assert dt_in.strftime("%z") == "+0530"

    # New York summer (EDT = -0400) vs winter (EST = -0500)
    dt_ny_summer, tz_ny = resolve_birth_datetime("1995-07-15", "10:00", 40.7128, -74.0060)
    dt_ny_winter, _ = resolve_birth_datetime("1995-01-15", "10:00", 40.7128, -74.0060)
    assert tz_ny == "America/New_York"
    assert dt_ny_summer.strftime("%z") == "-0400"
    assert dt_ny_winter.strftime("%z") == "-0500"


def _login_test_client(client: TestClient, email: str) -> None:
    req = client.post("/api/auth/magic-link", json={"email": email, "next_path": "/daily"})
    assert req.status_code == 200
    dev_url = req.json()["dev_verify_url"]
    token = parse_qs(urlparse(dev_url).query)["token"][0]
    ver = client.get(f"/api/auth/verify?token={token}&format=json")
    assert ver.status_code == 200
    assert ver.json()["authenticated"] is True


def test_api_profile_session_isolation_and_sse_chat(tmp_path, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("RESEND_API_KEY", "")
    reset_settings_cache()
    limiter.reset()

    db_path = tmp_path / "geo_api_test.db"
    test_engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False}, future=True)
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
        anon = TestClient(app)
        # Health check
        r = anon.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # Unsigned legacy X-Session-Id alone MUST fail with 401
        assert anon.get("/api/profiles", headers={"X-Session-Id": "test-session-alpha-12345"}).status_code == 401

        client_a = TestClient(app)
        client_b = TestClient(app)
        _login_test_client(client_a, "user_a@example.com")
        _login_test_client(client_b, "user_b@example.com")

        # User A creates a profile
        create_resp = client_a.post(
            "/api/profiles",
            json={
                "name": "Aarav",
                "gender": "Male",
                "birth_date": "1994-05-12",
                "birth_time": "14:25:00",
                "place_name": "Jaipur, Rajasthan, India",
                "lat": 26.9124,
                "lon": 75.7873,
                "timezone": "Asia/Kolkata",
            },
        )
        assert create_resp.status_code == 200
        data = create_resp.json()
        profile_id = data["profile"]["id"]
        conv_id = data["default_conversation_id"]

        # User B must NOT see User A's profile
        list_b = client_b.get("/api/profiles")
        assert list_b.status_code == 200
        assert all(p["id"] != profile_id for p in list_b.json()["profiles"])

        # User B cannot fetch User A's Patrika
        assert client_b.get(f"/api/profiles/{profile_id}/patrika").status_code == 404

        # User A fetches full Patrika
        patrika_resp = client_a.get(f"/api/profiles/{profile_id}/patrika")
        assert patrika_resp.status_code == 200
        assert patrika_resp.json()["ashtakavarga"]["sarva_total"] == 337

        # User A streams a chat response (uses guided deterministic fallback if no key configured)
        with client_a.stream(
            "POST",
            f"/api/conversations/{conv_id}/chat",
            json={"message": "What does my current Dasha mean for my career?", "persona_mode": "pandit", "language": "english"},
        ) as stream_resp:
            assert stream_resp.status_code == 200
            body = "".join(stream_resp.iter_text())
            assert '"token"' in body
            assert '"done": true' in body

        # Verify messages persisted
        conv_resp = client_a.get(f"/api/conversations/{conv_id}")
        assert conv_resp.status_code == 200
        assert len(conv_resp.json()["messages"]) == 2

        # User A downloads full Janma Patrika PDF (both North and South Indian styles)
        pdf_north = client_a.get(f"/api/profiles/{profile_id}/patrika/pdf?style=north&labels=vedic")
        assert pdf_north.status_code == 200
        assert pdf_north.headers["content-type"] == "application/pdf"
        assert pdf_north.content.startswith(b"%PDF-")
        assert len(pdf_north.content) > 12000

        pdf_south = client_a.get(f"/api/profiles/{profile_id}/patrika/pdf?style=south&labels=english")
        assert pdf_south.status_code == 200
        assert pdf_south.content.startswith(b"%PDF-")

        # Cleanup test profile
        del_resp = client_a.delete(f"/api/profiles/{profile_id}")
        assert del_resp.status_code == 200
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()
