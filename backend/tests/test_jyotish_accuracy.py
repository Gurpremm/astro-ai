"""Automated accuracy & Drik Panchang parity tests for the Parashari Jyotish engine."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from backend.jyotish.ephemeris import compute_ephemeris_snapshot, get_ephemeris_backend
from backend.jyotish.patrika import generate_full_patrika
from backend.jyotish.vargas import _varga_sign


def test_drik_panchang_reference_chart_parity():
    """Verify computed D1, D9, Nakshatras, Retrogrades, and Dignities against Drik Panchang
    for Nov 24, 2026 23:14:05 IST, New Delhi (28.6139 N, 77.2090 E), Lahiri, Mean Rahu.
    """
    dt_local = datetime(2026, 11, 24, 23, 14, 5, tzinfo=ZoneInfo("Asia/Kolkata"))
    patrika = generate_full_patrika(
        name="Reference Chart",
        gender="Male",
        birth_dt_local=dt_local,
        tz_name="Asia/Kolkata",
        place_name="New Delhi, India",
        lat=28.6139,
        lon=77.2090,
        ayanamsha="lahiri",
        rahu_mode="mean",
        reference_dt_utc=datetime(2026, 11, 24, 18, 0, 0, tzinfo=timezone.utc),
    )

    d1_grahas = {g["graha"]: g for g in patrika["d1_tables"]["grahas"]}

    # Verify exact Rashis & Nakshatras against Drik Panchang live snapshot
    expected_d1 = {
        "Lagna": ("Karka", "Ashlesha", 4),
        "Sun": ("Vrishchika", "Anuradha", 2),
        "Moon": ("Vrishabha", "Krittika", 4),
        "Mars": ("Simha", "Magha", 2),
        "Mercury": ("Tula", "Swati", 4),
        "Jupiter": ("Simha", "Magha", 1),
        "Venus": ("Tula", "Chitra", 3),
        "Saturn": ("Meena", "Uttara Bhadrapada", 4),
        "Rahu": ("Kumbha", "Dhanishtha", 3),
        "Ketu": ("Simha", "Magha", 1),
    }

    for body, (exp_rashi, exp_nak, exp_pada) in expected_d1.items():
        g = d1_grahas[body]
        assert g["rashi"] == exp_rashi, f"{body} rashi mismatch: got {g['rashi']}, expected {exp_rashi}"
        assert g["nakshatra"] == exp_nak, f"{body} nakshatra mismatch: got {g['nakshatra']}, expected {exp_nak}"
        assert g["pada"] == exp_pada, f"{body} pada mismatch: got {g['pada']}, expected {exp_pada}"

    # Verify Saturn is Retrograde, Venus & Moon are Mooltrikona
    assert d1_grahas["Saturn"]["retrograde"] is True
    assert d1_grahas["Venus"]["dignity"] == "Mooltrikona"
    assert d1_grahas["Moon"]["dignity"] == "Mooltrikona"

    # Verify D9 Navamsha key placements from Drik Panchang
    d9_grahas = {g["graha"]: g for g in patrika["d9_tables"]["grahas"]}
    assert d9_grahas["Lagna"]["rashi"] == "Meena"
    assert d9_grahas["Moon"]["rashi"] == "Meena"
    assert d9_grahas["Mercury"]["rashi"] == "Meena"
    assert d9_grahas["Mercury"]["dignity"] == "Debilitated"
    assert d9_grahas["Venus"]["rashi"] == "Tula"
    assert d9_grahas["Saturn"]["rashi"] == "Vrishchika"

    # Verify Natural (Naisargika) Maitri relationships on D1 & D9
    expected_d1_rel = {
        "Sun": "Friend's House",
        "Moon": "Neutral",
        "Mars": "Friend's House",
        "Mercury": "Friend's House",
        "Jupiter": "Friend's House",
        "Venus": "Own House",
        "Saturn": "Neutral",
        "Rahu": "Friend's House",
        "Ketu": "Enemy's House",
    }
    for body, exp_rel in expected_d1_rel.items():
        assert d1_grahas[body]["relationship"] == exp_rel, f"D1 {body} rel mismatch"

    expected_d9_rel = {
        "Sun": "Neutral",
        "Moon": "Neutral",
        "Mars": "Neutral",
        "Mercury": "Neutral",
        "Jupiter": "Friend's House",
        "Venus": "Own House",
        "Saturn": "Enemy's House",
        "Rahu": "Friend's House",
        "Ketu": "Friend's House",
    }
    for body, exp_rel in expected_d9_rel.items():
        assert d9_grahas[body]["relationship"] == exp_rel, f"D9 {body} rel mismatch"

    # Verify D1 Bhava Parashari Graha Drishti (7 planets only)
    expected_aspects = {
        1: [],
        2: [],
        3: ["Saturn"],
        4: [],
        5: ["Moon", "Mars"],
        6: ["Jupiter", "Saturn"],
        7: [],
        8: ["Mars", "Jupiter"],
        9: ["Mars"],
        10: ["Mercury", "Jupiter", "Venus"],
        11: ["Sun", "Saturn"],
        12: [],
    }
    d1_bhavas = {b["house"]: b for b in patrika["d1_tables"]["bhavas"]}
    for h, exp_asp in expected_aspects.items():
        assert d1_bhavas[h]["aspected_by"] == exp_asp, f"H{h} aspects mismatch"

    # Verify Sarva Ashtakavarga classical invariant == 337
    assert patrika["ashtakavarga"]["sarva_total"] == 337
    assert sum(patrika["ashtakavarga"]["sarva_by_sign"]) == 337

    # Verify all 21 charts (D1..D60 + BC) exist
    assert len(patrika["vargas"]) == 21
    for code in ("D1", "BC", "D2", "D3", "D4", "D7", "D9", "D10", "D12", "D16", "D20", "D24", "D27", "D30", "D40", "D45", "D60"):
        assert code in patrika["vargas"]

    # Verify 11 Upagrahas computed and time-based Upagraha signs match Drik Panchang
    assert len(patrika["upagrahas"]) == 11
    upa_map = {u["name"]: u["rashi"] for u in patrika["upagrahas"]}
    expected_upa_signs = {
        "Gulika": "Vrishabha",
        "Kala": "Mithuna",
        "Mrityu": "Simha",
        "Ardha Prahara": "Kanya",
        "Yama Ghantaka": "Kanya",
    }
    for upa_name, exp_sign in expected_upa_signs.items():
        assert upa_map[upa_name] == exp_sign, f"{upa_name} sign mismatch: got {upa_map[upa_name]}"

    # Verify Vimshottari Dasha active period & 9 Mahadashas
    assert len(patrika["dasha"]["mahadashas"]) == 9
    assert patrika["dasha"]["current"]["mahadasha"]["lord"] == "Sun"
    assert patrika["dasha"]["current"]["antardasha"] is not None
    assert patrika["dasha"]["current"]["pratyantardasha"] is not None

    # Verify Shadbala & Bhavabala completeness
    assert len(patrika["shadbala"]) == 7
    assert len(patrika["bhavabala"]) == 12
    assert len(patrika["starter_questions"]) == 6


def test_varga_boundary_safety():
    """Ensure every divisional chart handles exact 0° and 359.9999° sign boundaries cleanly."""
    varga_codes = [
        "D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10",
        "D11", "D12", "D16", "D20", "D24", "D27", "D30", "D40", "D45", "D60",
    ]
    test_lons = [0.0, 29.9999, 30.0, 179.9999, 180.0, 359.9999]
    for code in varga_codes:
        for lon in test_lons:
            s = _varga_sign(lon, code)
            assert 0 <= s <= 11, f"{code} out of range at {lon}: {s}"


def test_gurprem_singh_1994_pre_dawn_parity():
    """Verify pre-dawn Vedic weekday (Vara), IST Dasha start date, Panchangam, SAV, and Mangal Dosha mitigation."""
    dt_local = datetime(1994, 1, 8, 1, 50, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    patrika = generate_full_patrika(
        name="Gurprem Singh",
        gender="Male",
        birth_dt_local=dt_local,
        tz_name="Asia/Kolkata",
        place_name="Bhikhowal, Hoshiarpur, Punjab, India",
        lat=31.52026,
        lon=75.92624,
        ayanamsha="lahiri",
        rahu_mode="mean",
    )

    panchang = patrika["panchang"]
    assert panchang["vara"] == "Shukravara (Friday)"
    assert panchang["tithi"] == "Ekadashi"
    assert panchang["paksha"] == "Krishna Paksha"
    assert panchang["nakshatra"] == "Vishakha"
    assert panchang["nakshatra_pada"] == 4
    assert panchang["yoga"] == "Shula"
    assert panchang["karana"] == "Balava"

    assert patrika["dasha"]["mahadashas"][0]["start"] == "1994-01-08"
    assert patrika["ashtakavarga"]["sarva_total"] == 337

    doshas = {d["name"]: d for d in patrika["doshas"]}
    assert doshas["Mangal Dosha (Kuja Dosha)"]["severity"] == "Cancelled / Mild"


def test_jaswinder_kaur_1969_parity():
    """Verify Jaswinder Kaur (1969-01-02 19:30 IST, Jalandhar) Panchangam, Karka Lagna, and Yogakaraka Mangal cancellation."""
    dt_local = datetime(1969, 1, 2, 19, 30, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    patrika = generate_full_patrika(
        name="Jaswinder Kaur",
        gender="Female",
        birth_dt_local=dt_local,
        tz_name="Asia/Kolkata",
        place_name="Jalandhar, Punjab, India",
        lat=31.32556,
        lon=75.57917,
        ayanamsha="lahiri",
        rahu_mode="mean",
    )

    panchang = patrika["panchang"]
    assert panchang["vara"] == "Guruvara (Thursday)"
    assert panchang["tithi"] == "Chaturdashi"
    assert panchang["paksha"] == "Shukla Paksha"
    assert panchang["nakshatra"] == "Mrigashira"
    assert panchang["nakshatra_pada"] == 4
    assert panchang["yoga"] == "Brahma"
    assert panchang["karana"] == "Vanija"

    d1_grahas = {g["graha"]: g for g in patrika["d1_tables"]["grahas"]}
    assert d1_grahas["Lagna"]["rashi"] == "Karka"
    assert d1_grahas["Moon"]["rashi"] == "Mithuna"
    assert patrika["ashtakavarga"]["sarva_total"] == 337

    doshas = {d["name"]: d for d in patrika["doshas"]}
    assert doshas["Mangal Dosha (Kuja Dosha)"]["severity"] == "Cancelled / Mild"


def test_dual_backend_nasa_vs_swisseph_parity(monkeypatch):
    """Verify NASA JPL DE440s is default, isolates AGPL swisseph, and matches across charts & ayanamshas."""
    # 1. Default backend is 'nasa' when env is unset, invalid backend raises ValueError
    monkeypatch.delenv("EPHEMERIS_BACKEND", raising=False)
    assert get_ephemeris_backend() == "nasa"
    monkeypatch.setenv("EPHEMERIS_BACKEND", "bogus")
    with pytest.raises(ValueError, match="Unsupported EPHEMERIS_BACKEND"):
        get_ephemeris_backend()
    monkeypatch.delenv("EPHEMERIS_BACKEND", raising=False)

    # 2. Fresh NASA subprocess must never import swisseph
    sub_env = os.environ.copy()
    sub_env["EPHEMERIS_BACKEND"] = "nasa"
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; from datetime import datetime, timezone; "
                "from backend.jyotish.ephemeris import compute_ephemeris_snapshot; "
                "snap = compute_ephemeris_snapshot(datetime(1994, 1, 7, 20, 20, tzinfo=timezone.utc), "
                "31.52026, 75.92624, backend='nasa'); "
                "assert snap['ephemeris_backend'] == 'nasa'; "
                "assert 'swisseph' not in sys.modules, 'swisseph must not be imported under nasa backend'"
            ),
        ],
        capture_output=True,
        text=True,
        env=sub_env,
        check=False,
    )
    assert proc.returncode == 0, f"Subprocess isolation failed:\n{proc.stderr}\n{proc.stdout}"

    # 3. Direct arcsecond parity across all 4 ayanamsha modes on Gurprem Singh (1994)
    def _abs_arcsec(a_deg: float, b_deg: float) -> float:
        return abs((((a_deg - b_deg + 180.0) % 360.0) - 180.0) * 3600.0)

    dt94_utc = datetime(1994, 1, 7, 20, 20, 0, tzinfo=timezone.utc)
    for mode in ("lahiri", "raman", "krishnamurti", "tropical"):
        nasa_s = compute_ephemeris_snapshot(dt94_utc, 31.52026, 75.92624, ayanamsha=mode, rahu_mode="mean", backend="nasa")
        swe_s = compute_ephemeris_snapshot(dt94_utc, 31.52026, 75.92624, ayanamsha=mode, rahu_mode="mean", backend="swisseph")
        assert _abs_arcsec(nasa_s["ayanamsha_deg"], swe_s["ayanamsha_deg"]) <= 0.001
        assert _abs_arcsec(nasa_s["lagna_lon"], swe_s["lagna_lon"]) <= 0.001
        assert _abs_arcsec(nasa_s["mc_lon"], swe_s["mc_lon"]) <= 0.001
        for body in ("Sun", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"):
            assert _abs_arcsec(nasa_s["bodies"][body]["longitude"], swe_s["bodies"][body]["longitude"]) <= 0.5
        assert _abs_arcsec(nasa_s["bodies"]["Moon"]["longitude"], swe_s["bodies"]["Moon"]["longitude"]) <= 2.0

    # 4. End-to-end Patrika parity across Gurprem Singh (1994) & Jaswinder Kaur (1969)
    charts = [
        ("Gurprem Singh", "Male", datetime(1994, 1, 8, 1, 50, 0, tzinfo=ZoneInfo("Asia/Kolkata")), "Bhikhowal", 31.52026, 75.92624),
        ("Jaswinder Kaur", "Female", datetime(1969, 1, 2, 19, 30, 0, tzinfo=ZoneInfo("Asia/Kolkata")), "Jalandhar", 31.32556, 75.57917),
    ]
    ref_utc = datetime(2026, 11, 24, 18, 0, 0, tzinfo=timezone.utc)
    for name, gender, dt_local, place, lat, lon in charts:
        monkeypatch.setenv("EPHEMERIS_BACKEND", "nasa")
        p_nasa = generate_full_patrika(name, gender, dt_local, "Asia/Kolkata", place, lat, lon, reference_dt_utc=ref_utc)
        monkeypatch.setenv("EPHEMERIS_BACKEND", "swisseph")
        p_swe = generate_full_patrika(name, gender, dt_local, "Asia/Kolkata", place, lat, lon, reference_dt_utc=ref_utc)

        assert p_nasa["meta"]["ephemeris_backend"] == "nasa"
        assert p_nasa["meta"]["ephemeris_label"] == "NASA JPL DE440s"
        assert p_swe["meta"]["ephemeris_backend"] == "swisseph"
        assert p_swe["meta"]["ephemeris_label"] == "Swiss Ephemeris"

        assert p_nasa["ashtakavarga"]["sarva_total"] == 337
        assert p_swe["ashtakavarga"]["sarva_total"] == 337
        assert p_nasa["panchang"]["vara"] == p_swe["panchang"]["vara"]
        assert p_nasa["panchang"]["tithi"] == p_swe["panchang"]["tithi"]
        assert p_nasa["panchang"]["nakshatra"] == p_swe["panchang"]["nakshatra"]
        assert p_nasa["panchang"]["yoga"] == p_swe["panchang"]["yoga"]
        assert p_nasa["panchang"]["karana"] == p_swe["panchang"]["karana"]

        for vk, v_nasa in p_nasa["vargas"].items():
            v_swe = p_swe["vargas"][vk]
            assert v_nasa["lagna_sign"] == v_swe["lagna_sign"], f"{name} {vk} lagna mismatch"
            assert v_nasa["planet_signs"] == v_swe["planet_signs"], f"{name} {vk} planet_signs mismatch"
            assert v_nasa["planet_houses"] == v_swe["planet_houses"], f"{name} {vk} planet_houses mismatch"


