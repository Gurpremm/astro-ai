"""Graha Details, Bhava Details, KP Sub-lords, Dignities, and Upagraha calculators."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from .constants import (
    ALL_BODIES,
    COMBUSTION_ORBS,
    DEBILITATION,
    EXALTATION,
    GRAHA_META,
    MOOLTRIKONA,
    NAKSHATRAS,
    NATURAL_ENEMIES,
    NATURAL_FRIENDS,
    OWN_SIGNS,
    PLANET_ASPECTS,
    RASHIS,
    SEVEN_PLANETS,
    VIMSHOTTARI_ORDER,
    VIMSHOTTARI_SEQUENCE,
    VIMSHOTTARI_YEARS,
    format_dms,
    norm_deg,
)
from .ephemeris import compute_ascendant_at_jd, jd_ut_to_datetime
from .vargas import compute_varga_longitude


def get_nakshatra_info(lon: float) -> dict[str, Any]:
    """Return Nakshatra name, index (0..26), Pada (1..4), Lord, and KP Sub-lord."""
    n_lon = norm_deg(lon)
    nak_span = 360.0 / 27.0  # 13°20'
    nak_idx = min(int(n_lon // nak_span), 26)
    pos_in_nak = n_lon - nak_idx * nak_span
    pada = min(int(pos_in_nak // (nak_span / 4.0)) + 1, 4)
    nak = NAKSHATRAS[nak_idx]

    # KP Sub-lord: proportional division of 13°20' by Vimshottari years starting from nakshatra lord
    lord = nak["lord"]
    start_i = VIMSHOTTARI_SEQUENCE.index(lord)
    acc = 0.0
    sub_lord = lord
    for step in range(9):
        p = VIMSHOTTARI_SEQUENCE[(start_i + step) % 9]
        span = nak_span * (VIMSHOTTARI_YEARS[p] / 120.0)
        if pos_in_nak < acc + span + 1e-9:
            sub_lord = p
            break
        acc += span

    return {
        "index": nak_idx,
        "name": nak["name"],
        "pada": pada,
        "lord": lord,
        "sub_lord": sub_lord,
        "deity": nak["deity"],
        "gana": nak["gana"],
        "elapsed_pct": round((pos_in_nak / nak_span) * 100.0, 2),
    }


def _natural_rel(planet: str, other: str) -> int:
    """Return +1 friend, 0 neutral, -1 enemy."""
    if planet == other:
        return 1
    if other in NATURAL_FRIENDS.get(planet, set()):
        return 1
    if other in NATURAL_ENEMIES.get(planet, set()):
        return -1
    return 0


def _temporary_rel(sign_p: int, sign_other: int) -> int:
    """Tatkalika Maitri: planets in 2, 3, 4, 10, 11, 12 from each other are temporary friends."""
    diff = ((sign_other - sign_p) % 12) + 1
    return 1 if diff in (2, 3, 4, 10, 11, 12) else -1


def compute_dignity_and_relationship(
    planet: str,
    sign_idx: int,
    deg_in_sign: float,
    planet_signs: dict[str, int],
) -> tuple[str, str]:
    """Return (relationship_label, dignity_label) for a planet in a chart (Drik Panchang / Naisargika standard)."""
    if planet == "Lagna":
        return ("-", "-")

    sign_lord = RASHIS[sign_idx]["lord"]

    # Rahu/Ketu: Drik Panchang does not assign classical Exalted/Debilitated/Own Sign labels to nodes;
    # relationship uses Natural (Naisargika) Maitri against the sign lord.
    if planet in ("Rahu", "Ketu"):
        nat = _natural_rel(planet, sign_lord)
        rel_label = {1: "Friend's House", 0: "Neutral", -1: "Enemy's House"}[nat]
        return rel_label, "-"

    # Dignity check for 7 classical planets: exact Mooltrikona range (e.g. Moon 3-30° Taurus,
    # Mercury 15-20° Virgo) takes precedence over broad sign Exaltation/Own Sign per BPHS & Drik Panchang.
    dignity = "-"
    if planet in MOOLTRIKONA and (
        sign_idx == MOOLTRIKONA[planet][0]
        and MOOLTRIKONA[planet][1] <= deg_in_sign < MOOLTRIKONA[planet][2]
    ):
        dignity = "Mooltrikona"
    elif planet in EXALTATION and EXALTATION[planet][0] == sign_idx:
        dignity = "Exalted"
    elif planet in DEBILITATION and DEBILITATION[planet][0] == sign_idx:
        dignity = "Debilitated"
    elif sign_idx in OWN_SIGNS.get(planet, []):
        dignity = "Own Sign"

    # Relationship with Bhava/Rashi owner (Natural Naisargika Maitri matching Drik Panchang)
    if sign_lord == planet or sign_idx in OWN_SIGNS.get(planet, []):
        rel_label = "Own House"
    else:
        nat = _natural_rel(planet, sign_lord)
        rel_label = {1: "Friend's House", 0: "Neutral", -1: "Enemy's House"}[nat]

    return rel_label, dignity


def is_combust(planet: str, planet_lon: float, sun_lon: float, retrograde: bool) -> bool:
    if planet not in COMBUSTION_ORBS:
        return False
    direct_orb, retro_orb = COMBUSTION_ORBS[planet]
    orb = retro_orb if retrograde else direct_orb
    diff = abs(norm_deg(planet_lon - sun_lon))
    ang = min(diff, 360.0 - diff)
    return ang <= orb


def build_chart_tables(
    bodies: dict[str, dict[str, Any]],
    varga_chart: dict[str, Any],
    d1_chart: dict[str, Any],
    d9_chart: dict[str, Any],
    varga_code: str = "D1",
) -> dict[str, Any]:
    """Build Drik Panchang-style Graha Details and Bhava Details tables for a chart."""
    lagna_sign = varga_chart["lagna_sign"]
    planet_signs = varga_chart["planet_signs"]
    planet_houses = varga_chart["planet_houses"]
    sun_lon = bodies["Sun"]["longitude"]

    # Map each lord -> list of houses ruled in this chart
    lord_to_houses: dict[str, list[int]] = {}
    for h in range(1, 13):
        s_idx = (lagna_sign + h - 1) % 12
        owner = RASHIS[s_idx]["lord"]
        lord_to_houses.setdefault(owner, []).append(h)

    graha_rows: list[dict[str, Any]] = []
    for body in ALL_BODIES:
        raw_lon = bodies[body]["longitude"]
        chart_lon = raw_lon if varga_code == "D1" else compute_varga_longitude(raw_lon, varga_code)
        sign_idx = planet_signs[body]
        deg_in_sign = chart_lon - int(chart_lon // 30.0) * 30.0
        rashi = RASHIS[sign_idx]
        nak = get_nakshatra_info(chart_lon)
        house_num = planet_houses[body]
        rel_label, dignity = compute_dignity_and_relationship(body, sign_idx, deg_in_sign, planet_signs)
        retro = bodies[body]["retrograde"]
        combust = False if varga_code != "D1" else is_combust(body, raw_lon, sun_lon, retro)
        vargottama = (
            d1_chart["planet_signs"][body] == d9_chart["planet_signs"][body]
            if body in d1_chart["planet_signs"]
            else False
        )

        # House classification tag: Kendra (Q), Trikona (T), Dusthana (D)
        house_tag = ""
        if house_num in (1, 4, 7, 10):
            house_tag = "Kendra"
        elif house_num in (5, 9):
            house_tag = "Trikona"
        elif house_num in (6, 8, 12):
            house_tag = "Dusthana"

        graha_rows.append(
            {
                "graha": body,
                "sanskrit": GRAHA_META[body]["sanskrit"],
                "symbol": GRAHA_META[body]["symbol"],
                "longitude_raw": round(chart_lon, 4),
                "deg_in_sign": round(deg_in_sign, 4),
                "dms": format_dms(deg_in_sign),
                "longitude_str": f"{format_dms(deg_in_sign)} {rashi['sanskrit']}",
                "rashi_index": sign_idx,
                "rashi": rashi["sanskrit"],
                "rashi_english": rashi["english"],
                "nakshatra": nak["name"],
                "pada": nak["pada"],
                "nakshatra_lord": nak["lord"],
                "sub_lord": nak["sub_lord"],
                "house": house_num,
                "house_tag": house_tag,
                "rules_houses": lord_to_houses.get(body, []),
                "bhava_owner": rashi["lord"],
                "relationship": rel_label,
                "dignity": dignity,
                "retrograde": retro,
                "combust": combust,
                "vargottama": vargottama,
                "speed": round(bodies[body]["speed"], 4),
                "latitude": round(bodies[body]["latitude"], 2),
                "ra": round(bodies[body]["ra"], 2),
                "declination": round(bodies[body]["declination"], 2),
            }
        )

    # Compute strict 7-planet Parashari Graha Drishti on each house (matching BPHS & Drik Panchang)
    house_aspects: dict[int, list[str]] = {h: [] for h in range(1, 13)}
    for p in SEVEN_PLANETS:
        p_house = planet_houses[p]
        for offset in PLANET_ASPECTS[p]:
            target_h = ((p_house - 1 + offset - 1) % 12) + 1
            house_aspects[target_h].append(p)

    bhava_rows: list[dict[str, Any]] = []
    for h in range(1, 13):
        s_idx = (lagna_sign + h - 1) % 12
        rashi = RASHIS[s_idx]
        residents = varga_chart["houses"][str(h)]
        tags = []
        if h in (1, 4, 7, 10):
            tags.append("Kendra")
        if h in (1, 5, 9):
            tags.append("Trikona")
        if h in (6, 8, 12):
            tags.append("Dusthana")
        if h in (3, 6, 10, 11):
            tags.append("Upachaya")
        bhava_rows.append(
            {
                "house": h,
                "tags": tags,
                "rashi_index": s_idx,
                "rashi": rashi["sanskrit"],
                "rashi_english": rashi["english"],
                "owner": rashi["lord"],
                "residents": residents,
                "qualities": f"{rashi['gender']}, {rashi['quality']}, {rashi['element']}",
                "aspected_by": house_aspects[h],
            }
        )

    return {"grahas": graha_rows, "bhavas": bhava_rows}


def compute_upagrahas(
    ephe: dict[str, Any],
    dt_local: datetime,
    lat: float,
    lon: float,
    tz_name: str = "UTC",
) -> list[dict[str, Any]]:
    """Compute all 11 classical Parashari Upagrahas (5 Sun-based + 6 time-based)."""
    sun_lon = ephe["bodies"]["Sun"]["longitude"]
    ayanamsha = ephe["ayanamsha_mode"]
    jd_ut = ephe["jd_ut"]
    sunrise_jd = ephe["sunrise_jd"]
    sunset_jd = ephe["sunset_jd"]
    next_sunrise_jd = ephe["next_sunrise_jd"]

    is_day = sunrise_jd <= jd_ut < sunset_jd
    # Vedic weekday starts at sunrise (0=Sun .. 6=Sat)
    sunrise_local = jd_ut_to_datetime(sunrise_jd).astimezone(ZoneInfo(tz_name))
    vedic_wd = (sunrise_local.weekday() + 1) % 7

    # 8-part Yamardha segment calculations for Day and Night by Vedic weekday (Sun=0..Sat=6).
    # Day order starts from weekday lord; Night order starts from 5th weekday lord.
    # Gulika uses start of Saturn's part; Kala/Mrityu/Ardha Prahara/Yama Ghantaka use end of their part.
    target_lord_idx = {
        "Gulika": 6,         # Saturn
        "Kala": 0,           # Sun
        "Mrityu": 2,         # Mars
        "Ardha Prahara": 3,  # Mercury
        "Yama Ghantaka": 4,  # Jupiter
    }

    start_jd = sunrise_jd if is_day else sunset_jd
    duration = (sunset_jd - sunrise_jd) if is_day else (next_sunrise_jd - sunset_jd)
    part_len = duration / 8.0
    first_lord = vedic_wd if is_day else (vedic_wd + 4) % 7

    time_upagrahas: list[tuple[str, float]] = []
    for name, target_l in target_lord_idx.items():
        offset = (target_l - first_lord) % 7
        part_pos = offset if name == "Gulika" else (offset + 1)
        u_jd = start_jd + part_pos * part_len
        u_lon = compute_ascendant_at_jd(u_jd, lat, lon, ayanamsha)
        time_upagrahas.append((name, u_lon))

    # Mandi: BPHS Ch. 3 Ghatika fraction of Dinamana/Ratrimana (30 ghatis) by Vedic weekday (Sun=0..Sat=6)
    day_mandi_ghatis = [26, 22, 18, 14, 10, 6, 2]
    night_mandi_ghatis = [10, 6, 2, 26, 22, 18, 14]
    mandi_frac = (day_mandi_ghatis[vedic_wd] if is_day else night_mandi_ghatis[vedic_wd]) / 30.0
    mandi_jd = start_jd + mandi_frac * duration
    mandi_lon = compute_ascendant_at_jd(mandi_jd, lat, lon, ayanamsha)
    time_upagrahas.insert(1, ("Mandi", mandi_lon))

    # 5 Mathematical (Aprakasha) Upagrahas derived from Surya longitude (BPHS)
    dhuma = norm_deg(sun_lon + 133.0 + 20.0 / 60.0)
    vyatipata = norm_deg(360.0 - dhuma)
    parivesha = norm_deg(vyatipata + 180.0)
    indra_chapa = norm_deg(360.0 - parivesha)
    upaketu = norm_deg(indra_chapa + 16.0 + 40.0 / 60.0)

    math_upagrahas = [
        ("Dhuma", dhuma),
        ("Vyatipata", vyatipata),
        ("Parivesha", parivesha),
        ("Indra Chapa", indra_chapa),
        ("Upaketu", upaketu),
    ]

    lagna_sign = int(ephe["lagna_lon"] // 30.0) % 12
    rows: list[dict[str, Any]] = []
    for name, u_lon in time_upagrahas + math_upagrahas:
        s_idx = int(u_lon // 30.0) % 12
        deg = u_lon - s_idx * 30.0
        rashi = RASHIS[s_idx]
        nak = get_nakshatra_info(u_lon)
        house = ((s_idx - lagna_sign) % 12) + 1
        rows.append(
            {
                "name": name,
                "longitude_raw": round(u_lon, 4),
                "dms": format_dms(deg),
                "rashi": rashi["sanskrit"],
                "rashi_english": rashi["english"],
                "house": house,
                "nakshatra": nak["name"],
                "pada": nak["pada"],
                "nakshatra_lord": nak["lord"],
            }
        )
    return rows
