"""Deterministic Personal & Family Daily Timing Engine (Tarabala, Chandrabala, Chandrashtama, Hora)."""

from __future__ import annotations

import copy
from datetime import datetime
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

from .constants import NAKSHATRAS, NATURAL_FRIENDS, RASHIS, TITHI_NAMES, norm_deg
from .ephemeris import (
    compute_sun_moon_longitudes,
    datetime_to_jd_ut,
    get_ephemeris_backend,
)
from .panchang import _resolve_amanta_lunar_month, compute_day_panchang

TARABALA_CYCLE: dict[int, tuple[str, str, int]] = {
    1: ("Janma", "Mixed / Reflective", 0),
    2: ("Sampat", "Auspicious (Prosperity)", 2),
    3: ("Vipat", "Cautious (Obstacles)", -1),
    4: ("Kshema", "Auspicious (Well-being)", 2),
    5: ("Pratyak", "Cautious (Friction)", -1),
    6: ("Sadhana", "Favorable (Effort pays off)", 1),
    7: ("Naidhana", "Avoid / High Caution", -2),
    8: ("Mitra", "Supportive (Friendly)", 1),
    9: ("Parama Mitra", "Very Auspicious", 2),
}

CHANDRABALA_META: dict[int, tuple[str, int]] = {
    1: ("Mental clarity & confidence (1st from Moon)", 1),
    2: ("Neutral — steady finance/family focus (2nd from Moon)", 0),
    3: ("High initiative & courage (3rd from Moon)", 2),
    4: ("Domestic restlessness — slow down (4th from Moon)", -1),
    5: ("Creative / planning flow (5th from Moon)", 1),
    6: ("Productive overcoming of obstacles (6th from Moon)", 2),
    7: ("Harmonious partnerships & outreach (7th from Moon)", 2),
    8: ("Chandrashtama — 2.5-day caution cycle (8th from Moon)", -3),
    9: ("Fortune & guidance (9th from Moon)", 1),
    10: ("Career focus & accomplishment (10th from Moon)", 2),
    11: ("Gains & social support (11th from Moon)", 2),
    12: ("Rest, reflection & higher spending tendency (12th from Moon)", -1),
}

BENEFIC_HORA_LORDS = {"Jupiter", "Venus", "Mercury", "Moon"}


@lru_cache(maxsize=256)
def _compute_natal_fields_cached(
    birth_date: str,
    birth_time: str,
    tz_name: str,
    ayanamsha: str,
    backend: str,
) -> tuple[int, int, int, str, str]:
    dt_local = datetime.strptime(f"{birth_date} {birth_time}", "%Y-%m-%d %H:%M:%S").replace(
        tzinfo=ZoneInfo(tz_name)
    )
    jd_ut = datetime_to_jd_ut(dt_local)
    sun_lon, moon_lon = compute_sun_moon_longitudes(jd_ut, ayanamsha=ayanamsha, backend=backend)

    moon_rashi = int(norm_deg(moon_lon) // 30.0) % 12
    nak_idx = min(int(norm_deg(moon_lon) // (360.0 / 27.0)), 26)
    diff = norm_deg(moon_lon - sun_lon)
    tithi_idx = min(int(diff // 12.0), 29)
    _, amanta_masa, _ = _resolve_amanta_lunar_month(
        jd_ut, tithi_idx, sun_lon, moon_lon, ayanamsha, backend
    )
    return moon_rashi, nak_idx, (tithi_idx % 15) + 1, ("Shukla" if tithi_idx < 15 else "Krishna"), amanta_masa


def extract_natal_timing_profile(member: dict[str, Any], *, backend: str | None = None) -> dict[str, Any]:
    """Resolve natal Moon/Nakshatra/Birth-Tithi fields from either precomputed or birth details."""
    if "natal_moon_rashi" in member and "natal_nakshatra_index" in member:
        moon_rashi = int(member["natal_moon_rashi"]) % 12
        nak_idx = int(member["natal_nakshatra_index"]) % 27
        return {
            "id": member.get("id", ""),
            "name": str(member.get("name") or "Member").strip(),
            "natal_moon_rashi": moon_rashi,
            "natal_nakshatra_index": nak_idx,
            "natal_moon_sign": RASHIS[moon_rashi]["sanskrit"],
            "natal_moon_english": RASHIS[moon_rashi]["english"],
            "natal_nakshatra": NAKSHATRAS[nak_idx]["name"],
            "birth_tithi_number": member.get("birth_tithi_number"),
            "birth_paksha": member.get("birth_paksha"),
            "birth_lunar_month": member.get("birth_lunar_month"),
        }

    birth_date = str(member["birth_date"]).strip()
    birth_time = str(member.get("birth_time") or "12:00:00").strip()
    if len(birth_time) == 5:
        birth_time = f"{birth_time}:00"
    tz_name = str(member["timezone"]).strip()
    ayanamsha = str(member.get("ayanamsha") or "lahiri").strip().lower()
    selected_backend = get_ephemeris_backend(backend)

    moon_rashi, nak_idx, birth_tithi_num, birth_paksha, amanta_masa = _compute_natal_fields_cached(
        birth_date, birth_time, tz_name, ayanamsha, selected_backend
    )

    return {
        "id": member.get("id", ""),
        "name": str(member.get("name") or "Member").strip(),
        "natal_moon_rashi": moon_rashi,
        "natal_nakshatra_index": nak_idx,
        "natal_moon_sign": RASHIS[moon_rashi]["sanskrit"],
        "natal_moon_english": RASHIS[moon_rashi]["english"],
        "natal_nakshatra": NAKSHATRAS[nak_idx]["name"],
        "birth_tithi_number": birth_tithi_num,
        "birth_paksha": birth_paksha,
        "birth_lunar_month": amanta_masa,
    }


def _overlaps_avoid(start_iso: str, end_iso: str, avoid_intervals: list[tuple[datetime, datetime]]) -> bool:
    s = datetime.fromisoformat(start_iso)
    e = datetime.fromisoformat(end_iso)
    for a_s, a_e in avoid_intervals:
        if max(s, a_s) < min(e, a_e):
            return True
    return False


def compute_member_daily_timing(
    member: dict[str, Any],
    day_panchang: dict[str, Any],
    *,
    backend: str | None = None,
) -> dict[str, Any]:
    """Compute personal Green/Amber/Red timing rating, Golden/Avoid local windows & lunar birthday alert."""
    prof = extract_natal_timing_profile(member, backend=backend)

    # 1. Tarabala against today's primary Nakshatra (and note secondary if Nakshatra changes mid-day)
    naks = day_panchang["nakshatras"]
    today_nak = naks[0]
    today_nak_idx = int(today_nak["index"])
    tara_num = ((today_nak_idx - prof["natal_nakshatra_index"]) % 9) + 1
    tara_name, tara_quality, tara_score = TARABALA_CYCLE[tara_num]

    # 2. Chandrabala & Chandrashtama against today's primary Moon Rashi
    rashis = day_panchang["moon_rashis"]
    today_moon_rashi = int(rashis[0]["index"])
    moon_house = ((today_moon_rashi - prof["natal_moon_rashi"]) % 12) + 1
    chandra_desc, chandra_score = CHANDRABALA_META[moon_house]
    chandrashtama_today = (moon_house == 8)

    # Check if Moon crosses into the 8th Rashi mid-day
    chandrashtama_starts_later = False
    chandrashtama_note = ""
    if chandrashtama_today:
        chandrashtama_note = f"Chandrashtama active (Moon in 8th house — {rashis[0]['sanskrit']}). Stick to routine; postpone big launches."
    elif len(rashis) > 1 and (((int(rashis[1]["index"]) - prof["natal_moon_rashi"]) % 12) + 1) == 8:
        chandrashtama_starts_later = True
        chandrashtama_note = f"Chandrashtama begins at {rashis[1]['start_time'] if 'start_time' in rashis[1] else rashis[0]['end_time']}."

    # 3. Overall deterministic Green / Amber / Red status
    total_score = tara_score + chandra_score
    if chandrashtama_today or (tara_num == 7 and moon_house not in (1, 3, 6, 7, 10, 11)):
        status = "RED"
    elif total_score >= 2 and moon_house not in (4, 8, 12) and tara_num not in (3, 5, 7):
        status = "GREEN"
    else:
        status = "AMBER"

    # 4. Golden & Avoid local windows (never recommend Horas overlapping Rahu Kaal or Yamaganda)
    rk = day_panchang["windows"]["rahu_kaal"]
    ym = day_panchang["windows"]["yamaganda"]
    abhijit = day_panchang["windows"]["abhijit_muhurta"]

    avoid_intervals = [
        (datetime.fromisoformat(rk["start_iso"]), datetime.fromisoformat(rk["end_iso"])),
        (datetime.fromisoformat(ym["start_iso"]), datetime.fromisoformat(ym["end_iso"])),
    ]

    avoid_windows = [
        {"label": "Rahu Kaal", "display": rk["display"]},
        {"label": "Yamaganda", "display": ym["display"]},
    ]
    if chandrashtama_today:
        avoid_windows.insert(0, {"label": "Chandrashtama", "display": "All day — keep commitments light"})

    natal_moon_lord = RASHIS[prof["natal_moon_rashi"]]["lord"]
    natal_nak_lord = NAKSHATRAS[prof["natal_nakshatra_index"]]["lord"]
    friend_lords = NATURAL_FRIENDS.get(natal_moon_lord, set())
    day_horas = [
        h
        for h in day_panchang["horas"]
        if h["period"] == "Day" and not _overlaps_avoid(h["start_iso"], h["end_iso"], avoid_intervals)
    ]
    max_windows = 1 if status == "RED" else 2
    selected: list[tuple[str, str, str, str]] = []  # (start_iso, end_iso, label, display)
    selected_intervals: list[tuple[datetime, datetime]] = []
    used_starts: set[str] = set()
    used_lords: set[str] = set()

    def _add_interval(s_iso: str, e_iso: str, label: str, display: str, lord: str | None = None) -> bool:
        if len(selected) >= max_windows or s_iso in used_starts:
            return False
        if lord and lord in used_lords:
            return False
        if _overlaps_avoid(s_iso, e_iso, selected_intervals):
            return False
        used_starts.add(s_iso)
        if lord:
            used_lords.add(lord)
        selected_intervals.append((datetime.fromisoformat(s_iso), datetime.fromisoformat(e_iso)))
        selected.append((s_iso, e_iso, label, display))
        return True

    def _add_hora(h: dict[str, Any], label: str) -> bool:
        return _add_interval(h["start_iso"], h["end_iso"], label, h["display"], lord=h["lord"])

    if not chandrashtama_today:
        # Priority 1: personal Moon Lord -> Star Lord -> natural friend Hora
        # (Rahu/Ketu are never in HORA_SEQUENCE, so they safely fall through.)
        p1 = next((h for h in day_horas if h["lord"] == natal_moon_lord), None)
        if p1:
            _add_hora(p1, f"{p1['lord']} Hora (Moon Lord)")
        else:
            p1 = next((h for h in day_horas if h["lord"] == natal_nak_lord), None)
            if p1:
                _add_hora(p1, f"{p1['lord']} Hora (Star Lord)")
            else:
                p1 = next((h for h in day_horas if h["lord"] in friend_lords), None)
                if p1:
                    _add_hora(p1, f"{p1['lord']} Hora")

        # Priority 2 (non-RED): non-overlapping Abhijit (skip Wednesday caution), else distinct Star Lord / friend Hora
        added_p2 = False
        if len(selected) < max_windows and not abhijit.get("wednesday_caution") and not _overlaps_avoid(
            abhijit["start_iso"], abhijit["end_iso"], avoid_intervals
        ):
            added_p2 = _add_interval(
                abhijit["start_iso"], abhijit["end_iso"], "Abhijit Muhurta", abhijit["display"]
            )
        if len(selected) < max_windows and not added_p2:
            p2 = next(
                (h for h in day_horas if h["lord"] == natal_nak_lord and h["lord"] not in used_lords),
                None,
            )
            if p2:
                _add_hora(p2, f"{p2['lord']} Hora (Star Lord)")
            else:
                p2 = next(
                    (h for h in day_horas if h["lord"] in friend_lords and h["lord"] not in used_lords),
                    None,
                )
                if p2:
                    _add_hora(p2, f"{p2['lord']} Hora")

        # Fallback: fill remaining slots with distinct benefic / vara lord Horas
        fallback_lords = BENEFIC_HORA_LORDS | {day_panchang["vara"]["lord"]}
        for h in day_horas:
            if len(selected) >= max_windows:
                break
            if h["lord"] in fallback_lords:
                _add_hora(h, f"{h['lord']} Hora")

    primary_best_display = selected[0][3] if selected else ""
    selected.sort(key=lambda item: item[0])
    golden_windows: list[dict[str, str]] = [
        {"label": label, "display": display} for _, _, label, display in selected
    ]
    if not golden_windows:
        golden_windows = [{"label": "Gentle Flow", "display": "Routine tasks & mindful rest after sunset"}]

    # 5. Headline & 2-sentence deterministic fallback explanation
    if status == "GREEN":
        headline = f"Supportive day ({tara_name} Tara + House {moon_house} Moon) — good for starts."
    elif status == "RED":
        headline = chandrashtama_note or f"High-caution day ({tara_name} Tara) — focus on routine work."
    else:
        headline = f"Mixed day ({tara_name} Tara · House {moon_house} Moon) — act during Golden Hours."

    best_win_str = primary_best_display or golden_windows[0]["display"]
    default_explanation = (
        f"Today places the Moon in {rashis[0]['sanskrit']} (House {moon_house} from your natal {prof['natal_moon_sign']} Moon) "
        f"with {tara_name} Tarabala in {today_nak['name']}. "
        + (
            f"Since Chandrashtama is active, keep schedules flexible and avoid Rahu Kaal ({rk['display']})."
            if chandrashtama_today
            else f"Schedule important calls around {best_win_str}, and avoid Rahu Kaal ({rk['display']})."
        )
    )

    # 6. Lunar birthday match check
    lunar_match = False
    birth_t_num = prof.get("birth_tithi_number")
    birth_pak = prof.get("birth_paksha")
    birth_month = prof.get("birth_lunar_month")
    birth_tithi_label = None
    if birth_t_num and birth_pak and birth_month:
        t_idx = (birth_t_num - 1) if birth_pak == "Shukla" else (15 + birth_t_num - 1)
        birth_tithi_label = f"{birth_month} {birth_pak} {TITHI_NAMES[t_idx]}"
        if day_panchang["lunar_month"]["amanta"].lower() == str(birth_month).lower():
            for seg in day_panchang["tithis"]:
                if seg["number"] == birth_t_num and seg["paksha"] == birth_pak:
                    lunar_match = True
                    break

    return {
        "member_id": prof["id"],
        "name": prof["name"],
        "natal_moon_sign": f"{prof['natal_moon_sign']} ({prof['natal_moon_english']})",
        "natal_nakshatra": prof["natal_nakshatra"],
        "status": status,
        "score": total_score,
        "headline": headline,
        "chandrabala": {"house_from_moon": moon_house, "description": chandra_desc, "score": chandra_score},
        "tarabala": {"number": tara_num, "name": tara_name, "quality": tara_quality, "score": tara_score},
        "chandrashtama": {"active_today": chandrashtama_today, "starts_later": chandrashtama_starts_later, "note": chandrashtama_note},
        "golden_windows": golden_windows,
        "avoid_windows": avoid_windows,
        "day_color_bonus": day_panchang["vara"]["color_bonus"],
        "lunar_birthday_today": lunar_match,
        "birth_tithi_label": birth_tithi_label,
        "default_explanation": default_explanation,
        "facts_for_explainer": {
            "date": day_panchang["date"],
            "city": day_panchang["city_label"],
            "status": status,
            "natal_moon_sign": prof["natal_moon_sign"],
            "natal_nakshatra": prof["natal_nakshatra"],
            "transit_moon_sign": rashis[0]["sanskrit"],
            "transit_nakshatra": today_nak["name"],
            "moon_house": moon_house,
            "tara_name": tara_name,
            "tara_quality": tara_quality,
            "chandrashtama": chandrashtama_today,
            "golden_window": best_win_str,
            "rahu_kaal": rk["display"],
            "vara_lord": day_panchang["vara"]["lord"],
        },
    }


def compute_family_daily_timing(
    members: list[dict[str, Any]],
    date_str: str,
    lat: float,
    lon: float,
    tz_name: str,
    city_label: str = "",
    *,
    backend: str | None = None,
    day_panchang: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute side-by-side Family Daily Timing for 1 to 5 profiles in a single city."""
    if not members:
        raise ValueError("At least 1 family profile is required.")
    if len(members) > 5:
        raise ValueError("Family Daily Timing supports up to 5 family profiles.")

    selected_backend = get_ephemeris_backend(backend)
    if day_panchang is None:
        day_panchang = compute_day_panchang(
            date_str=date_str,
            lat=lat,
            lon=lon,
            tz_name=tz_name,
            city_label=city_label,
            backend=selected_backend,
            include_upcoming_festivals=True,
        )

    member_results = [
        compute_member_daily_timing(m, day_panchang, backend=selected_backend)
        for m in members
    ]

    counts = {"GREEN": 0, "AMBER": 0, "RED": 0}
    for r in member_results:
        counts[r["status"]] += 1

    return {
        "date": day_panchang["date"],
        "date_display": day_panchang["date_display"],
        "city_label": day_panchang["city_label"],
        "timezone": day_panchang["timezone"],
        "day_panchang_summary": {
            "sunrise": day_panchang["sunrise"],
            "sunset": day_panchang["sunset"],
            "tithi": day_panchang["tithis"][0]["full_name"],
            "nakshatra": day_panchang["nakshatras"][0]["name"],
            "rahu_kaal": day_panchang["windows"]["rahu_kaal"]["display"],
            "abhijit_muhurta": day_panchang["windows"]["abhijit_muhurta"]["display"],
            "day_color_bonus": day_panchang["vara"]["color_bonus"],
        },
        "summary_counts": counts,
        "members": member_results,
        "upcoming_festivals": copy.deepcopy(day_panchang["upcoming_festivals"]),
        "ephemeris_credit": day_panchang["ephemeris_credit"],
    }
