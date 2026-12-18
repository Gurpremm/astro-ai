"""100-case deterministic parity & DST verification: NASA DE440s vs Swiss Ephemeris."""
from __future__ import annotations

import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.geo.cities import get_city_by_slug
from backend.jyotish.panchang import compute_day_panchang


FLAGSHIP_SLUGS = [
    "bay-area",
    "los-angeles",
    "new-york",
    "dallas",
    "toronto",
    "sydney",
    "new-delhi",
]


def _build_100_cases() -> list[tuple[str, str]]:
    cases: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(slug: str, d: str) -> None:
        key = (slug, d)
        if key not in seen:
            seen.add(key)
            cases.append(key)

    # 1. Explicit US / CA DST transitions (2026 & 2027)
    us_ca_dst = [
        "2026-03-07",
        "2026-03-08",
        "2026-03-09",
        "2026-10-31",
        "2026-11-01",
        "2026-11-02",
        "2027-03-13",
        "2027-03-14",
        "2027-03-15",
        "2027-11-06",
        "2027-11-07",
        "2027-11-08",
    ]
    for slug in ["bay-area", "los-angeles", "new-york", "dallas", "toronto"]:
        for d in us_ca_dst[:4]:
            add(slug, d)
    # Include 2027 DST for rotating US/CA cities
    for idx, d in enumerate(us_ca_dst[4:]):
        add(["bay-area", "new-york", "toronto", "dallas", "los-angeles"][idx % 5], d)

    # 2. Explicit Australia (Sydney) DST transitions (2026 & 2027)
    for d in [
        "2026-04-04",
        "2026-04-05",
        "2026-10-03",
        "2026-10-04",
        "2027-04-03",
        "2027-04-04",
        "2027-10-02",
        "2027-10-03",
    ]:
        add("sydney", d)

    # 3. Solstices & equinoxes (2025-2027) across global cities
    solar_anchors = [
        "2025-03-20",
        "2025-06-21",
        "2025-09-22",
        "2025-12-21",
        "2026-03-20",
        "2026-06-21",
        "2026-09-22",
        "2026-12-21",
        "2027-03-20",
        "2027-06-21",
        "2027-09-23",
        "2027-12-21",
    ]
    for idx, d in enumerate(solar_anchors):
        add(FLAGSHIP_SLUGS[idx % len(FLAGSHIP_SLUGS)], d)

    # 4. Sunrise boundary & festival transition dates across US & India
    boundary_dates = [
        "2026-12-19",
        "2026-12-20",
        "2027-01-02",
        "2027-01-03",
        "2027-01-14",
        "2027-01-15",
        "2027-02-11",
        "2027-03-05",
        "2027-03-06",
    ]
    for d in boundary_dates:
        add("bay-area", d)
        add("new-delhi", d)

    # 5. Deterministic sweep across 2025-01-01 .. 2027-12-31 to reach exactly 100 cases
    cursor = date(2025, 1, 15)
    step_idx = 0
    while len(cases) < 100:
        slug = FLAGSHIP_SLUGS[step_idx % len(FLAGSHIP_SLUGS)]
        add(slug, cursor.isoformat())
        cursor += timedelta(days=27)
        if cursor > date(2027, 12, 31):
            cursor = date(2025, 1, 15) + timedelta(days=(step_idx % 23) + 1)
        step_idx += 1

    return cases[:100]


PARITY_CASES = _build_100_cases()


def _parse_offset_minutes(offset_val: object) -> int:
    if isinstance(offset_val, (int, float)):
        return round(float(offset_val) * 60)
    s = str(offset_val).strip()
    m = re.search(r"([+-])(\d{2}):?(\d{2})", s)
    if m:
        sign = -1 if m.group(1) == "-" else 1
        return sign * (int(m.group(2)) * 60 + int(m.group(3)))
    m_hr = re.search(r"([+-]?\d+(?:\.\d+)?)", s)
    if m_hr:
        return round(float(m_hr.group(1)) * 60)
    raise AssertionError(f"Unrecognized utc_offset format: {offset_val!r}")


def _is_knife_edge(boundary_iso: str | None, sunrise_dt: datetime, window_sec: float = 180.0) -> bool:
    if not boundary_iso:
        return False
    b_dt = datetime.fromisoformat(boundary_iso)
    return abs((b_dt - sunrise_dt).total_seconds()) <= window_sec


def test_parity_case_count_is_100() -> None:
    assert len(PARITY_CASES) == 100


@pytest.mark.parametrize("city_slug,date_str", PARITY_CASES)
def test_nasa_vs_swisseph_100_chart_parity(city_slug: str, date_str: str) -> None:
    city = get_city_by_slug(city_slug)
    assert city is not None, f"Missing city slug: {city_slug}"

    lat = city["lat"]
    lon = city["lon"]
    tz_name = city["timezone"]

    nasa = compute_day_panchang(
        date_str,
        lat,
        lon,
        tz_name,
        city_label=city["name"],
        backend="nasa",
        include_upcoming_festivals=False,
    )
    swiss = compute_day_panchang(
        date_str,
        lat,
        lon,
        tz_name,
        city_label=city["name"],
        backend="swisseph",
        include_upcoming_festivals=False,
    )

    # 1. Exact IANA ZoneInfo UTC offset verification (incl. DST transition days)
    nasa_sunrise = datetime.fromisoformat(nasa["sunrise_iso"])
    swiss_sunrise = datetime.fromisoformat(swiss["sunrise_iso"])
    noon_local = datetime.strptime(f"{date_str} 12:00", "%Y-%m-%d %H:%M").replace(
        tzinfo=ZoneInfo(tz_name)
    )
    expected_offset_min = round(noon_local.utcoffset().total_seconds() / 60)

    assert _parse_offset_minutes(nasa["utc_offset"]) == expected_offset_min
    assert _parse_offset_minutes(swiss["utc_offset"]) == expected_offset_min
    assert round(nasa_sunrise.utcoffset().total_seconds() / 60) == expected_offset_min

    # 2. Sunrise & sunset within <= 2.0 minutes (120 seconds)
    sunrise_delta_s = abs((nasa_sunrise - swiss_sunrise).total_seconds())
    assert sunrise_delta_s <= 120.0, (
        f"{city_slug} {date_str}: sunrise delta {sunrise_delta_s:.2f}s > 120s"
    )

    nasa_sunset = datetime.fromisoformat(nasa["sunset_iso"])
    swiss_sunset = datetime.fromisoformat(swiss["sunset_iso"])
    sunset_delta_s = abs((nasa_sunset - swiss_sunset).total_seconds())
    assert sunset_delta_s <= 120.0, (
        f"{city_slug} {date_str}: sunset delta {sunset_delta_s:.2f}s > 120s"
    )

    # 3. Primary Tithi end_iso <= 2.0 min & non-knife-edge name 100% match
    nasa_t0 = nasa["tithis"][0]
    swiss_t0 = swiss["tithis"][0]
    tithi_knife = (
        _is_knife_edge(nasa_t0.get("start_iso"), nasa_sunrise)
        or _is_knife_edge(nasa_t0.get("end_iso"), nasa_sunrise)
        or _is_knife_edge(swiss_t0.get("start_iso"), swiss_sunrise)
        or _is_knife_edge(swiss_t0.get("end_iso"), swiss_sunrise)
    )
    if not tithi_knife:
        assert nasa_t0["name"] == swiss_t0["name"]
        assert nasa_t0["paksha"] == swiss_t0["paksha"]
        t_end_delta_s = abs(
            (
                datetime.fromisoformat(nasa_t0["end_iso"])
                - datetime.fromisoformat(swiss_t0["end_iso"])
            ).total_seconds()
        )
        assert t_end_delta_s <= 120.0, (
            f"{city_slug} {date_str}: primary tithi end_iso delta {t_end_delta_s:.2f}s > 120s"
        )
    else:
        # Even near a sunrise boundary, shared tithi transition end_iso must agree <= 120s
        nasa_by_idx = {t["index"]: t for t in nasa["tithis"] if t.get("end_iso")}
        swiss_by_idx = {t["index"]: t for t in swiss["tithis"] if t.get("end_iso")}
        common_idx = set(nasa_by_idx) & set(swiss_by_idx)
        assert common_idx
        for idx in common_idx:
            delta_s = abs(
                (
                    datetime.fromisoformat(nasa_by_idx[idx]["end_iso"])
                    - datetime.fromisoformat(swiss_by_idx[idx]["end_iso"])
                ).total_seconds()
            )
            assert delta_s <= 120.0

    # 4. Primary Nakshatra end_iso <= 2.0 min & non-knife-edge name 100% match
    nasa_n0 = nasa["nakshatras"][0]
    swiss_n0 = swiss["nakshatras"][0]
    nak_knife = (
        _is_knife_edge(nasa_n0.get("start_iso"), nasa_sunrise)
        or _is_knife_edge(nasa_n0.get("end_iso"), nasa_sunrise)
        or _is_knife_edge(swiss_n0.get("start_iso"), swiss_sunrise)
        or _is_knife_edge(swiss_n0.get("end_iso"), swiss_sunrise)
    )
    if not nak_knife:
        assert nasa_n0["name"] == swiss_n0["name"]
        n_end_delta_s = abs(
            (
                datetime.fromisoformat(nasa_n0["end_iso"])
                - datetime.fromisoformat(swiss_n0["end_iso"])
            ).total_seconds()
        )
        assert n_end_delta_s <= 120.0, (
            f"{city_slug} {date_str}: primary nakshatra end_iso delta {n_end_delta_s:.2f}s > 120s"
        )
    else:
        nasa_by_idx = {n["index"]: n for n in nasa["nakshatras"] if n.get("end_iso")}
        swiss_by_idx = {n["index"]: n for n in swiss["nakshatras"] if n.get("end_iso")}
        common_idx = set(nasa_by_idx) & set(swiss_by_idx)
        assert common_idx
        for idx in common_idx:
            delta_s = abs(
                (
                    datetime.fromisoformat(nasa_by_idx[idx]["end_iso"])
                    - datetime.fromisoformat(swiss_by_idx[idx]["end_iso"])
                ).total_seconds()
            )
            assert delta_s <= 120.0
