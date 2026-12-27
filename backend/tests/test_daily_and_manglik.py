"""Deterministic tests for cities, Panchang windows, 2026-2027 festivals, Family Daily Timing, Manglik, PDF export, and pure-layer isolation."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import zlib
from datetime import datetime, time, timedelta
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.geo.cities import get_city_by_slug, list_flagship_cities
from backend.jyotish.daily_timing import (
    compute_family_daily_timing,
    compute_member_daily_timing,
    extract_natal_timing_profile,
)
from backend.jyotish.festivals import (
    find_festival_by_slug,
    get_festivals_for_year,
    get_upcoming_festivals,
)
from backend.jyotish.manglik import analyze_manglik, compare_manglik_pair
from backend.jyotish.panchang import compute_day_panchang
from backend.jyotish.patrika import generate_full_patrika
from backend.jyotish.pdf_export import build_manglik_second_opinion_pdf


def _parse_display_range_minutes(display: str) -> tuple[int, int]:
    """Parse '12:03 PM – 1:15 PM' into minutes since midnight (supporting next-day rollover)."""
    m = re.match(
        r"^\s*(\d{1,2}:\d{2}\s*[AP]M)\s*[–-]\s*(\d{1,2}:\d{2}\s*[AP]M)\s*$",
        display,
        re.IGNORECASE,
    )
    if not m:
        raise AssertionError(f"Unexpected window display string: {display!r}")
    t1 = datetime.strptime(m.group(1).upper(), "%I:%M %p")
    t2 = datetime.strptime(m.group(2).upper(), "%I:%M %p")
    m1 = t1.hour * 60 + t1.minute
    m2 = t2.hour * 60 + t2.minute
    if m2 < m1:
        m2 += 24 * 60
    return m1, m2


def _extract_pdf_text_bytes(pdf_bytes: bytes) -> str:
    """Extract raw and FlateDecode stream text from ReportLab PDF bytes without external libraries."""
    parts: list[str] = [pdf_bytes.decode("latin-1", errors="ignore")]
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf_bytes, re.DOTALL):
        raw_stream = match.group(1)
        try:
            decompressed = zlib.decompress(raw_stream)
            parts.append(decompressed.decode("latin-1", errors="ignore"))
        except zlib.error:
            pass
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# 1. Flagship City Registry & Aliases
# ---------------------------------------------------------------------------
def test_flagship_cities_and_aliases() -> None:
    cities = list_flagship_cities(include_reference=False)
    slugs = {c["slug"] for c in cities}
    assert slugs == {
        "bay-area",
        "los-angeles",
        "new-york",
        "new-jersey",
        "dallas",
        "toronto",
        "sydney",
    }
    assert "new-delhi" not in slugs

    all_cities = list_flagship_cities(include_reference=True)
    assert any(c["slug"] == "new-delhi" and c["is_reference"] for c in all_cities)

    for alias, expected_slug in [
        ("sunnyvale", "bay-area"),
        ("nyc", "new-york"),
        ("frisco", "dallas"),
        ("brampton", "toronto"),
        ("EDISON", "new-jersey"),
    ]:
        hit = get_city_by_slug(alias)
        assert hit is not None
        assert hit["slug"] == expected_slug

    assert get_city_by_slug("unknown-atlantis") is None


# ---------------------------------------------------------------------------
# 2. Panchang Windows, 24 Horas, Abhijit Caution & Brahma Muhurta
# ---------------------------------------------------------------------------
def test_panchang_windows_horas_and_muhurtas() -> None:
    bay = get_city_by_slug("bay-area")
    assert bay is not None

    # 2026-12-16 is a Wednesday -> Abhijit Wednesday caution must be True
    wed = compute_day_panchang(
        "2026-12-16",
        bay["lat"],
        bay["lon"],
        bay["timezone"],
        city_label=bay["name"],
        backend="nasa",
        include_upcoming_festivals=False,
    )
    assert wed["vara"]["weekday_sun0"] == 3
    assert wed["vara"]["lord"] == "Mercury"
    assert wed["windows"]["abhijit_muhurta"]["wednesday_caution"] is True

    # 2026-12-13 is a Sunday -> Rahu Kaal is in the 8th (last) daytime octant
    sun = compute_day_panchang(
        "2026-12-13",
        bay["lat"],
        bay["lon"],
        bay["timezone"],
        city_label=bay["name"],
        backend="nasa",
        include_upcoming_festivals=False,
    )
    assert sun["vara"]["weekday_sun0"] == 0
    assert sun["vara"]["lord"] == "Sun"
    assert sun["windows"]["abhijit_muhurta"]["wednesday_caution"] is False

    sr = datetime.fromisoformat(sun["sunrise_iso"])
    ss = datetime.fromisoformat(sun["sunset_iso"])
    day_oct = (ss - sr) / 8.0

    rk_s = datetime.fromisoformat(sun["windows"]["rahu_kaal"]["start_iso"])
    rk_e = datetime.fromisoformat(sun["windows"]["rahu_kaal"]["end_iso"])
    ym_s = datetime.fromisoformat(sun["windows"]["yamaganda"]["start_iso"])
    ym_e = datetime.fromisoformat(sun["windows"]["yamaganda"]["end_iso"])
    gk_s = datetime.fromisoformat(sun["windows"]["gulika_kaal"]["start_iso"])
    gk_e = datetime.fromisoformat(sun["windows"]["gulika_kaal"]["end_iso"])

    assert abs((rk_e - rk_s).total_seconds() - day_oct.total_seconds()) <= 2.0
    assert abs((ym_e - ym_s).total_seconds() - day_oct.total_seconds()) <= 2.0
    assert abs((gk_e - gk_s).total_seconds() - day_oct.total_seconds()) <= 2.0
    # Sunday Rahu Kaal is 8th octant (ends at sunset)
    assert abs((ss - rk_e).total_seconds()) <= 2.0
    # Sunday Yamaganda is 5th octant (starts at solar noon)
    solar_noon = sr + (ss - sr) / 2.0
    assert abs((ym_s - solar_noon).total_seconds()) <= 2.0

    # Brahma Muhurta: 96m to 48m before sunrise
    bm_s = datetime.fromisoformat(sun["windows"]["brahma_muhurta"]["start_iso"])
    bm_e = datetime.fromisoformat(sun["windows"]["brahma_muhurta"]["end_iso"])
    assert abs((sr - bm_s).total_seconds() - 96 * 60) <= 2.0
    assert abs((sr - bm_e).total_seconds() - 48 * 60) <= 2.0

    # Abhijit Muhurta: 8th of 15 muhurtas centered at solar noon
    ab_s = datetime.fromisoformat(sun["windows"]["abhijit_muhurta"]["start_iso"])
    ab_e = datetime.fromisoformat(sun["windows"]["abhijit_muhurta"]["end_iso"])
    ab_mid = ab_s + (ab_e - ab_s) / 2.0
    assert abs((ab_mid - solar_noon).total_seconds()) <= 2.0

    # 24 consecutive Horas starting with Vara lord
    horas = sun["horas"]
    assert len(horas) == 24
    assert horas[0]["lord"] == sun["vara"]["lord"]
    assert all(h["period"] == "Day" for h in horas[:12])
    assert all(h["period"] == "Night" for h in horas[12:])
    for i in range(23):
        prev_end = datetime.fromisoformat(horas[i]["end_iso"])
        next_start = datetime.fromisoformat(horas[i + 1]["start_iso"])
        assert abs((next_start - prev_end).total_seconds()) <= 1.0


# ---------------------------------------------------------------------------
# 3. 2026 & 2027 Festivals, Ekadashi Splits & US-vs-India Date Pairing
# ---------------------------------------------------------------------------
def test_festivals_2026_2027_splits_and_aliases() -> None:
    bay = get_city_by_slug("bay-area")
    nyc = get_city_by_slug("new-york")
    delh = get_city_by_slug("new-delhi")
    assert bay and nyc and delh

    # 2026 Bay Area: Vaikuntha Ekadashi Smartha vs Vaishnava split
    fests_bay_2026 = get_festivals_for_year(2026, bay["lat"], bay["lon"], bay["timezone"], backend="nasa")
    vaikuntha_2026 = [f for f in fests_bay_2026 if f["slug"] == "vaikuntha-ekadashi"]
    assert len(vaikuntha_2026) == 1
    v26 = vaikuntha_2026[0]
    assert v26["extra"]["smartha_date"] == "2026-12-19"
    assert v26["extra"]["vaishnava_date"] == "2026-12-20"
    assert v26["has_tradition_split"] is True

    # Upcoming festivals across year-end 2026 -> 2027
    upcoming_yearend = get_upcoming_festivals("2026-12-26", bay["lat"], bay["lon"], bay["timezone"], days_ahead=14, backend="nasa")
    assert any(f["slug"] == "saphala-ekadashi" and f["date"] == "2027-01-02" for f in upcoming_yearend)

    # 2027 Bay Area: check Saphala Ekadashi Jan 2 matches Jan 3 India (NOT Dec 23!), Makar Sankranti split, Vasant Panchami
    fests_bay_2027 = get_festivals_for_year(2027, bay["lat"], bay["lon"], bay["timezone"], backend="nasa")
    saphala_2027 = [f for f in fests_bay_2027 if f["slug"] == "saphala-ekadashi"]
    assert len(saphala_2027) == 2
    jan_saphala = next(f for f in saphala_2027 if f["date"] == "2027-01-02")
    dec_saphala = next(f for f in saphala_2027 if f["date"].startswith("2027-12-"))
    assert jan_saphala["india_date"] == "2027-01-03"
    assert dec_saphala["india_date"].startswith("2027-12-")

    # Makar Sankranti 2027: US (Bay & NY) Jan 14 vs India (New Delhi) Jan 15
    pongal_bay = find_festival_by_slug("pongal", 2027, bay["lat"], bay["lon"], bay["timezone"], backend="nasa")
    assert len(pongal_bay) == 1
    assert pongal_bay[0]["slug"] == "makar-sankranti"
    assert pongal_bay[0]["date"] == "2027-01-14"
    assert pongal_bay[0]["india_date"] == "2027-01-15"
    assert pongal_bay[0]["differs_from_india"] is True

    pongal_nyc = find_festival_by_slug("pongal", 2027, nyc["lat"], nyc["lon"], nyc["timezone"], backend="nasa")
    assert pongal_nyc[0]["date"] == "2027-01-14"
    assert pongal_nyc[0]["india_date"] == "2027-01-15"

    pongal_del = find_festival_by_slug("pongal", 2027, delh["lat"], delh["lon"], delh["timezone"], backend="nasa")
    assert pongal_del[0]["date"] == "2027-01-15"
    assert pongal_del[0]["differs_from_india"] is False

    # Vasant Panchami 2027
    vasant = find_festival_by_slug("vasant-panchami", 2027, bay["lat"], bay["lon"], bay["timezone"], backend="nasa")
    assert len(vasant) == 1
    assert vasant[0]["date"] == "2027-02-11"

    # Full Ekadashi query returns all 2027 Ekadashis cleanly
    ekadashis_2027 = find_festival_by_slug("ekadashi", 2027, bay["lat"], bay["lon"], bay["timezone"], backend="nasa")
    assert len(ekadashis_2027) >= 24


# ---------------------------------------------------------------------------
# 4. Family Daily Timing (1-5 members, Green/Amber/Red, Golden Hours, Validation)
# ---------------------------------------------------------------------------
def test_family_daily_timing_batch_and_validation() -> None:
    bay = get_city_by_slug("bay-area")
    assert bay is not None

    date_str = "2026-12-16"
    day_p = compute_day_panchang(
        date_str,
        bay["lat"],
        bay["lon"],
        bay["timezone"],
        city_label=bay["name"],
        backend="nasa",
        include_upcoming_festivals=False,
    )
    today_moon_rashi = int(day_p["moon_rashis"][0]["index"])
    today_nak_idx = int(day_p["nakshatras"][0]["index"])
    today_tithi = day_p["tithis"][0]
    today_masa = day_p["lunar_month"]["amanta"]

    # Validation bounds
    with pytest.raises(ValueError):
        compute_family_daily_timing([], date_str, bay["lat"], bay["lon"], bay["timezone"], backend="nasa")

    six_members = [
        {"id": f"m{i}", "name": f"Member {i}", "natal_moon_rashi": i % 12, "natal_nakshatra_index": i % 27}
        for i in range(6)
    ]
    with pytest.raises(ValueError):
        compute_family_daily_timing(six_members, date_str, bay["lat"], bay["lon"], bay["timezone"], backend="nasa")

    # 5-member batch mixing precomputed profiles + raw birth details + lunar birthday
    members = [
        {
            "id": "chandrashtama",
            "name": "Aarav (Chandrashtama)",
            "natal_moon_rashi": (today_moon_rashi - 7) % 12,  # 8th Moon from natal -> Chandrashtama
            "natal_nakshatra_index": today_nak_idx,
        },
        {
            "id": "golden_green",
            "name": "Diya (Green + Sampat)",
            "natal_moon_rashi": (today_moon_rashi - 9) % 12,  # 10th house Moon (+2)
            "natal_nakshatra_index": (today_nak_idx - 1) % 27,  # Sampat Tara (#2, +2)
            "birth_tithi_number": today_tithi["number"],
            "birth_paksha": today_tithi["paksha"],
            "birth_lunar_month": today_masa,
        },
        {
            "id": "raw_birth_1",
            "name": "Gurprem",
            "birth_date": "1994-01-08",
            "birth_time": "01:50",
            "timezone": "Asia/Kolkata",
        },
        {
            "id": "raw_birth_2",
            "name": "Jaswinder",
            "birth_date": "1969-01-02",
            "birth_time": "19:30",
            "timezone": "Asia/Kolkata",
        },
        {
            "id": "raw_birth_3",
            "name": "Meera",
            "birth_date": "2018-06-15",
            "birth_time": "08:15",
            "timezone": "America/Los_Angeles",
        },
    ]

    fam = compute_family_daily_timing(
        members,
        date_str,
        bay["lat"],
        bay["lon"],
        bay["timezone"],
        city_label=bay["name"],
        backend="nasa",
    )
    assert len(fam["members"]) == 5
    by_id = {m["member_id"]: m for m in fam["members"]}

    assert by_id["chandrashtama"]["status"] == "RED"
    assert by_id["chandrashtama"]["chandrashtama"]["active_today"] is True

    assert by_id["golden_green"]["status"] == "GREEN"
    assert by_id["golden_green"]["lunar_birthday_today"] is True
    assert by_id["golden_green"]["facts_for_explainer"]["status"] == "GREEN"

    counts = fam["summary_counts"]
    assert counts["GREEN"] + counts["AMBER"] + counts["RED"] == 5

    # Verify Golden Hours NEVER overlap Rahu Kaal or Yamaganda for ANY member
    rk_s, rk_e = _parse_display_range_minutes(day_p["windows"]["rahu_kaal"]["display"])
    ym_s, ym_e = _parse_display_range_minutes(day_p["windows"]["yamaganda"]["display"])
    avoid_ranges = [(rk_s, rk_e), (ym_s, ym_e)]

    for m in fam["members"]:
        for gw in m["golden_windows"]:
            if "Hora" in gw["label"] or "Abhijit" in gw["label"]:
                gs, ge = _parse_display_range_minutes(gw["display"])
                for a_s, a_e in avoid_ranges:
                    assert max(gs, a_s) >= min(ge, a_e), (
                        f"{m['name']} Golden Window {gw} overlaps avoid window {(a_s, a_e)}"
                    )


def test_birth_lunar_month_uses_exact_amanta() -> None:
    """Between New Moon and Sankranti (e.g. 2026-12-01), solar-sign approx gives Margashirsha instead of Kartika."""
    bay = get_city_by_slug("bay-area")
    assert bay is not None

    dp = compute_day_panchang(
        "2026-12-01",
        bay["lat"],
        bay["lon"],
        bay["timezone"],
        city_label=bay["name"],
        backend="nasa",
        include_upcoming_festivals=False,
    )
    sr_time = datetime.fromisoformat(dp["sunrise_iso"]).strftime("%H:%M:%S")
    prof = extract_natal_timing_profile(
        {
            "id": "amanta_check",
            "name": "Amanta Check",
            "birth_date": "2026-12-01",
            "birth_time": sr_time,
            "timezone": bay["timezone"],
        },
        backend="nasa",
    )
    assert dp["lunar_month"]["amanta"] == "Kartika"
    assert prof["birth_lunar_month"] == dp["lunar_month"]["amanta"]


def test_family_golden_windows_are_personalized() -> None:
    """Sample family members must receive distinct, non-overlapping, non-duplicate Hora windows clear of avoid spans."""
    from backend.routers.daily import SAMPLE_FAMILY_PROFILES

    bay = get_city_by_slug("bay-area")
    assert bay is not None
    base_d = datetime(2026, 12, 27).date()
    for offset in range(7):
        d_obj = base_d + timedelta(days=offset)
        date_str = d_obj.isoformat()
        day_p = compute_day_panchang(
            date_str,
            bay["lat"],
            bay["lon"],
            bay["timezone"],
            city_label=bay["name"],
            backend="nasa",
            include_upcoming_festivals=False,
        )
        fam = compute_family_daily_timing(
            SAMPLE_FAMILY_PROFILES,
            date_str,
            bay["lat"],
            bay["lon"],
            bay["timezone"],
            city_label=bay["name"],
            backend="nasa",
            day_panchang=day_p,
        )
        by_id = {m["member_id"]: m for m in fam["members"]}
        if offset == 0:
            assert by_id["sample-kiran"]["golden_windows"][0]["label"] == "Gentle Flow"
            assert len(by_id["sample-aarav"]["golden_windows"]) == 1
            sig = lambda m: tuple((w["label"], w["display"]) for w in m["golden_windows"])
            assert len({sig(by_id["sample-aarav"]), sig(by_id["sample-priya"]), sig(by_id["sample-rohan"])}) == 3

        rk_s, rk_e = _parse_display_range_minutes(day_p["windows"]["rahu_kaal"]["display"])
        ym_s, ym_e = _parse_display_range_minutes(day_p["windows"]["yamaganda"]["display"])
        for m in fam["members"]:
            if m["chandrashtama"]["active_today"]:
                assert m["golden_windows"][0]["label"] == "Gentle Flow"
                continue
            if m["status"] == "RED":
                assert len(m["golden_windows"]) <= 1
            ranges: list[tuple[int, int]] = []
            labels: list[str] = []
            for gw in m["golden_windows"]:
                if day_p["vara"]["weekday_sun0"] == 3:
                    assert gw["label"] != "Abhijit Muhurta"
                if "Hora" in gw["label"] or "Abhijit" in gw["label"]:
                    gs, ge = _parse_display_range_minutes(gw["display"])
                    for a_s, a_e in ((rk_s, rk_e), (ym_s, ym_e)):
                        assert max(gs, a_s) >= min(ge, a_e), f"{date_str} {m['name']} {gw} overlaps avoid"
                    for ps, pe in ranges:
                        assert max(gs, ps) >= min(ge, pe), f"{date_str} {m['name']} overlapping golden windows {m['golden_windows']}"
                    ranges.append((gs, ge))
                    labels.append(gw["label"])
            # Chronological order + no duplicate Hora lord/label on same day
            assert [r[0] for r in ranges] == sorted(r[0] for r in ranges), f"{date_str} {m['name']} not chronological"
            assert len(labels) == len(set(labels)), f"{date_str} {m['name']} duplicate labels {labels}"


# ---------------------------------------------------------------------------
# 5. Manglik Engine & Pair Comparison & Second Opinion PDF
# ---------------------------------------------------------------------------
def _make_synthetic_chart(
    *,
    lagna_sign: int,
    mars_sign: int,
    moon_sign: int,
    venus_sign: int,
    jupiter_sign: int,
    mars_dignity: str = "Neutral",
    d9_mars_sign: int | None = None,
) -> tuple[dict, dict, dict]:
    """Build deterministic D1/D9 dicts for Manglik rule coverage."""
    planet_signs = {
        "Sun": 0,
        "Moon": moon_sign % 12,
        "Mars": mars_sign % 12,
        "Mercury": 0,
        "Jupiter": jupiter_sign % 12,
        "Venus": venus_sign % 12,
        "Saturn": 10,
        "Rahu": 2,
        "Ketu": 8,
    }
    planet_houses = {p: ((s - lagna_sign) % 12) + 1 for p, s in planet_signs.items()}
    d1_chart = {"lagna_sign": lagna_sign % 12, "planet_signs": planet_signs, "planet_houses": planet_houses}
    d9_chart = {
        "lagna_sign": lagna_sign % 12,
        "planet_signs": {
            "Mars": (d9_mars_sign if d9_mars_sign is not None else mars_sign) % 12,
            "Venus": venus_sign % 12,
        },
    }
    grahas = [
        {
            "graha": p,
            "house": planet_houses[p],
            "dignity": mars_dignity if p == "Mars" else "Neutral",
            "relationship": "Own" if p == "Mars" and mars_dignity == "Own Sign" else "Neutral",
        }
        for p in planet_signs
    ]
    return d1_chart, d9_chart, {"grahas": grahas}


def test_manglik_analysis_pair_and_pdf() -> None:
    # A. Clear ("None"): Mars in house 3 from Lagna and house 3 from Moon
    c_clear = _make_synthetic_chart(lagna_sign=0, mars_sign=2, moon_sign=0, venus_sign=1, jupiter_sign=5)
    m_clear = analyze_manglik(*c_clear)
    assert m_clear["present"] is False
    assert m_clear["severity"] == "None"

    # B. Cancelled ("Cancelled / Mild") via Karka/Simha Yogakaraka + real chart Jaswinder Kaur
    jas_dt = datetime(1969, 1, 2, 19, 30, 0)
    from zoneinfo import ZoneInfo

    patrika = generate_full_patrika(
        name="Jaswinder Kaur",
        gender="Female",
        birth_dt_local=jas_dt.replace(tzinfo=ZoneInfo("Asia/Kolkata")),
        tz_name="Asia/Kolkata",
        place_name="Jalandhar, Punjab, India",
        lat=31.32556,
        lon=75.57917,
        ayanamsha="lahiri",
        rahu_mode="mean",
    )
    m_jas = analyze_manglik(
        patrika["vargas"]["D1"],
        patrika["vargas"]["D9"],
        patrika["d1_tables"],
        patrika["d9_tables"],
        patrika["dasha"],
        patrika["meta"],
    )
    assert m_jas["severity"] == "Cancelled / Mild"
    assert m_jas["placements"]["lagna_sign"] == "Karka (Cancer)"
    assert m_jas["placements"]["mars_sign"] == "Tula (Libra)"
    assert any("Karka/Simha" in c for c in m_jas["cancellations"])
    yk_rule = next(r for r in m_jas["cancellation_rules"] if r["rule_id"] == "yogakaraka_lagna")
    assert yk_rule["triggered"] is True
    assert "Karka Ascendant" in yk_rule["explanation"]
    assert "5th & 10th houses" in yk_rule["explanation"]

    # Simha (Leo) Lagna triggers yogakaraka_lagna with 4th & 9th house lordship
    c_simha = _make_synthetic_chart(lagna_sign=4, mars_sign=7, moon_sign=4, venus_sign=1, jupiter_sign=9)
    m_simha = analyze_manglik(*c_simha)
    yk_simha = next(r for r in m_simha["cancellation_rules"] if r["rule_id"] == "yogakaraka_lagna")
    assert yk_simha["triggered"] is True
    assert "Simha Ascendant" in yk_simha["explanation"]
    assert "4th & 9th houses" in yk_simha["explanation"]

    # Non-Karka/Simha Lagna must never trigger yogakaraka_lagna
    yk_clear = next(r for r in m_clear["cancellation_rules"] if r["rule_id"] == "yogakaraka_lagna")
    assert yk_clear["triggered"] is False

    # Lagna-clear, Moon-2nd chart (1991-04-18 07:45 Sunnyvale) must NEVER claim "classical rule(s)" triggered
    sun_dt = datetime(1991, 4, 18, 7, 45, 0)
    pat_sun = generate_full_patrika(
        name="Sunnyvale Test",
        gender="Not specified",
        birth_dt_local=sun_dt.replace(tzinfo=ZoneInfo("America/Los_Angeles")),
        tz_name="America/Los_Angeles",
        place_name="Sunnyvale, CA, US",
        lat=37.3688,
        lon=-122.0363,
        ayanamsha="lahiri",
        rahu_mode="mean",
    )
    m_sun = analyze_manglik(
        pat_sun["vargas"]["D1"],
        pat_sun["vargas"]["D9"],
        pat_sun["d1_tables"],
        pat_sun["d9_tables"],
        pat_sun["dasha"],
        pat_sun["meta"],
    )
    assert sum(1 for r in m_sun["cancellation_rules"] if r["triggered"]) == 0
    assert m_sun["severity"] == "Mild (Moon-2nd Only)"
    assert "classical rule" not in m_sun["verdict_headline"]
    assert "2nd-from-Moon" in m_sun["verdict_headline"]
    assert "2nd house from Moon" in m_sun["regional_note"]

    from backend.services.llm_service import _deterministic_manglik_sections

    sec_sun = _deterministic_manglik_sections(m_sun, None)
    assert "classical exemption rule" not in sec_sun["executive_summary"]
    assert "2nd-from-Moon" in sec_sun["executive_summary"]

    # C. Uncancelled Moderate: Mars in 7th from Lagna (Libra=6), 5th from Moon (Gemini=2), no Jupiter aspect
    # Mesha Lagna (0), Mars in Libra (6 -> h7 from Lagna, h5 from Gemini Moon, jupiter in Taurus=1 no 5/7/9 aspect)
    c_mod = _make_synthetic_chart(lagna_sign=0, mars_sign=6, moon_sign=2, venus_sign=10, jupiter_sign=1)
    m_mod = analyze_manglik(*c_mod)
    assert m_mod["present"] is True
    assert m_mod["severity"] == "Moderate"

    # D. Uncancelled High: Mars in 7th from Lagna AND 7th from Moon (Mesha Lagna=0, Mars=6 Libra, Moon=0 Aries, Venus=10, Jupiter=1)
    c_high = _make_synthetic_chart(lagna_sign=0, mars_sign=6, moon_sign=0, venus_sign=10, jupiter_sign=1)
    m_high = analyze_manglik(*c_high)
    assert m_high["present"] is True
    assert m_high["severity"] == "High"

    # E. North vs South 2nd-house note
    # Lagna=0 Mesha, Mars=1 Taurus (2nd from Lagna; 11th from Moon=3, 11th from Venus=3), Jupiter=9 Cap (no aspect)
    c_h2 = _make_synthetic_chart(lagna_sign=0, mars_sign=1, moon_sign=3, venus_sign=3, jupiter_sign=9)
    m_h2 = analyze_manglik(*c_h2)
    assert "South" in m_h2["regional_note"]

    # F. Pair Comparison
    pair_both_clear = compare_manglik_pair(m_clear, m_clear)
    assert pair_both_clear["status"] == "Both Clear"
    assert pair_both_clear["balanced"] is True

    pair_mutual = compare_manglik_pair(m_mod, m_high)
    assert pair_mutual["status"] == "Mutual Balance"
    assert pair_mutual["balanced"] is True

    pair_one_sided = compare_manglik_pair(m_high, m_clear)
    assert pair_one_sided["status"] == "One-Sided Active Mangal Placement"
    assert pair_one_sided["balanced"] is False

    # G. Second Opinion PDF generation & privacy/brand string hygiene
    pdf_bytes = build_manglik_second_opinion_pdf(
        analysis=m_jas,
        patrika=patrika,
        partner_comparison=pair_one_sided,
        narrative_sections={
            "executive_summary": "Classical rules indicate strong mitigation due to Cancer Ascendant Yogakaraka Mars."
        },
        brand_name="VedicTimeDemo",
        domain="demo.example.com",
    )
    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 10000

    extracted_text = _extract_pdf_text_bytes(pdf_bytes)
    assert "Jyotish Vani" not in extracted_text
    assert "Swiss Ephemeris" not in extracted_text
    assert "VedicTimeDemo" in extracted_text


def test_manglik_single_equals_partner_mode_1993_jalandhar() -> None:
    """Same birth details must produce identical charts & degrees in single and partner modes."""
    from backend.routers.manglik import (
        ManglikMatchRequest,
        ManglikPersonInput,
        api_manglik_check,
        api_manglik_match,
    )

    person = ManglikPersonInput(
        name="Priya",
        gender="Female",
        birth_date="1993-08-14",
        birth_time="10:30",
        place_name="Jalandhar, Punjab, India",
        lat=31.32556,
        lon=75.57917,
        timezone="Asia/Kolkata",
    )
    single = api_manglik_check(person)
    match = api_manglik_match(ManglikMatchRequest(primary=person, partner=person))

    assert single["manglik"]["placements"] == match["primary"]["manglik"]["placements"]
    assert single["manglik"]["placements"] == match["partner"]["manglik"]["placements"]
    assert single["manglik"]["placements"]["lagna_sign"] == "Kanya (Virgo)"
    assert single["manglik"]["placements"]["mars_sign"] == "Kanya (Virgo)"
    assert single["manglik"]["placements"]["mars_house_from_lagna"] == 1
    assert single["manglik"]["placements"]["mars_house_from_moon"] == 4
    assert single["manglik"]["placements"]["mars_house_from_venus"] == 4
    assert [r["rule_id"] for r in single["manglik"]["cancellation_rules"] if r["triggered"]] == ["jupiter_aspect"]
    assert [r["rule_id"] for r in match["partner"]["manglik"]["cancellation_rules"] if r["triggered"]] == ["jupiter_aspect"]

    by_graha = {g["graha"]: g for g in single["d1_tables"]["grahas"]}
    assert by_graha["Lagna"]["dms"].startswith("26°")
    assert by_graha["Mars"]["dms"].startswith("07°")


def test_festival_card_ny_tradition_split_renders_png() -> None:
    """NY Saphala Ekadashi 2027 (tradition split) must render a valid 1080x1350 PNG card."""
    import io
    from PIL import Image
    from backend.services.card_renderer import render_festival_card_png

    nyc = get_city_by_slug("new-york")
    assert nyc is not None
    matches = find_festival_by_slug("saphala-ekadashi", 2027, nyc["lat"], nyc["lon"], nyc["timezone"], backend="nasa")
    jan = next(m for m in matches if m["date"].startswith("2027-01"))
    assert jan["has_tradition_split"] is True
    png_bytes = render_festival_card_png(
        festival=jan,
        city_obj=nyc,
        year=2027,
        brand_name="VedicTimeDemo",
        domain="demo.example.com",
    )
    img = Image.open(io.BytesIO(png_bytes))
    assert img.size == (1080, 1350)


# ---------------------------------------------------------------------------
# 6. Pure-Layer Isolation Check (NASA default never imports swisseph/web/DB)
# ---------------------------------------------------------------------------
def test_pure_layer_isolation_subprocess() -> None:
    script = """
import sys
from backend.geo.cities import get_city_by_slug
from backend.jyotish import panchang, festivals, daily_timing, manglik, pdf_export, yogas

bay = get_city_by_slug("bay-area")
day = panchang.compute_day_panchang(
    "2026-12-16",
    bay["lat"],
    bay["lon"],
    bay["timezone"],
    city_label=bay["name"],
    backend="nasa",
    include_upcoming_festivals=True,
)
assert day["tithis"]

forbidden = {"swisseph", "pyswisseph", "fastapi", "sqlalchemy", "httpx", "openai", "google"}
loaded = sorted(forbidden & set(sys.modules))
assert not loaded, f"Forbidden modules imported in pure NASA mode: {loaded}"
"""
    env = dict(os.environ)
    env["EPHEMERIS_BACKEND"] = "nasa"
    env["PYTHONPATH"] = str(ROOT_DIR)
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(ROOT_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Isolation subprocess failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
