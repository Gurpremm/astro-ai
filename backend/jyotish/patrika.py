"""Full Janma Patrika orchestrator combining NASA JPL DE440s (or optional Swiss Ephemeris), Vargas, Dashas, Strengths, Yogas, and Gochara."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from .constants import GRAHA_META, NAVAGRAHAS, RASHIS, format_dms
from .dasha import compute_vimshottari_dasha
from .ephemeris import compute_ephemeris_snapshot
from .panchang import compute_panchang
from .strengths import compute_ashtakavarga, compute_shadbala_and_bhavabala
from .tables import build_chart_tables, compute_upagrahas, get_nakshatra_info
from .vargas import compute_all_vargas
from .yogas import compute_yogas_and_doshas


def compute_gochara_transits(
    natal_d1: dict[str, Any],
    lat: float,
    lon: float,
    ayanamsha: str = "lahiri",
    rahu_mode: str = "mean",
    reference_dt_utc: datetime | None = None,
) -> dict[str, Any]:
    """Compute current live planetary transits (Gochara) relative to natal Moon & Lagna."""
    now_utc = reference_dt_utc or datetime.now(timezone.utc)
    t_ephe = compute_ephemeris_snapshot(now_utc, lat, lon, ayanamsha=ayanamsha, rahu_mode=rahu_mode)
    natal_moon_sign = natal_d1["planet_signs"]["Moon"]
    natal_lagna_sign = natal_d1["lagna_sign"]

    rows: list[dict[str, Any]] = []
    for p in NAVAGRAHAS:
        p_lon = t_ephe["bodies"][p]["longitude"]
        s_idx = int(p_lon // 30.0) % 12
        deg = p_lon - s_idx * 30.0
        nak = get_nakshatra_info(p_lon)
        rows.append(
            {
                "graha": p,
                "sanskrit": GRAHA_META[p]["sanskrit"],
                "rashi_index": s_idx,
                "rashi": RASHIS[s_idx]["sanskrit"],
                "rashi_english": RASHIS[s_idx]["english"],
                "dms": format_dms(deg),
                "nakshatra": nak["name"],
                "pada": nak["pada"],
                "retrograde": t_ephe["bodies"][p]["retrograde"],
                "house_from_moon": ((s_idx - natal_moon_sign) % 12) + 1,
                "house_from_lagna": ((s_idx - natal_lagna_sign) % 12) + 1,
            }
        )

    return {
        "as_of_utc": now_utc.strftime("%Y-%m-%d %H:%M UTC"),
        "planets": rows,
        "saturn_sign": int(t_ephe["bodies"]["Saturn"]["longitude"] // 30.0) % 12,
        "jupiter_sign": int(t_ephe["bodies"]["Jupiter"]["longitude"] // 30.0) % 12,
    }


def _build_personalized_starter_questions(
    name: str,
    d1_chart: dict[str, Any],
    dasha: dict[str, Any],
    yogas_data: dict[str, Any],
    panchang: dict[str, Any],
) -> list[dict[str, str]]:
    """Generate 6 inviting, plain-English starter questions tailored to this exact chart."""
    cur = dasha.get("current", {})
    md = (cur.get("mahadasha") or {}).get("lord", "current")
    ad = (cur.get("antardasha") or {}).get("lord", "")
    phase_label = f"{md}–{ad}" if ad else md

    top_yoga = yogas_data["yogas"][0]["name"] if yogas_data["yogas"] else None
    sade_active = yogas_data["sade_sati"]["active"]

    questions = [
        {
            "category": "Current Life Phase",
            "title": f"What does my current {phase_label} phase mean for me?",
            "prompt": f"I am currently in my {phase_label} Dasha period. In plain language, what themes should I expect right now and over the next 12 months?",
        },
        {
            "category": "Career & Purpose",
            "title": "What career path & growth opportunities suit my chart best?",
            "prompt": "Looking at my birth chart and Dashamsha (D10), what kind of work, leadership style, and career timing align best with my strengths?",
        },
        {
            "category": "Love & Relationships",
            "title": "What does my chart say about relationships & marriage?",
            "prompt": "Please read my 7th house, Venus/Jupiter, and Navamsha (D9) to share insights about my relationship style, partner compatibility, and timing.",
        },
        {
            "category": "Strengths & Gifts",
            "title": f"Explain my natural strengths{f' & {top_yoga}' if top_yoga else ''}",
            "prompt": f"What are my biggest natural gifts and blind spots in my Patrika{f', especially regarding {top_yoga}' if top_yoga else ''}?",
        },
        {
            "category": "Challenges & Remedies",
            "title": (
                "How should I navigate my current Saturn transit (Sade Sati / Dhaiya)?"
                if sade_active
                else "Are there any doshas or challenges I should know about — and simple remedies?"
            ),
            "prompt": (
                "My chart shows an active Saturn transit (Sade Sati / Dhaiya). How does it affect me right now, and what practical habits or traditional Upayas will help most?"
                if sade_active
                else "Are there any notable doshas or challenging planetary placements in my Patrika, and what gentle, practical remedies (Upayas) do you recommend?"
            ),
        },
        {
            "category": "Wealth & Stability",
            "title": "How do my finances, wealth & long-term stability look?",
            "prompt": "What does my chart indicate about financial growth, saving vs investing temperament, and the most favorable upcoming periods for prosperity?",
        },
    ]
    return questions


def generate_full_patrika(
    name: str,
    gender: str,
    birth_dt_local: datetime,
    tz_name: str,
    place_name: str,
    lat: float,
    lon: float,
    ayanamsha: str = "lahiri",
    rahu_mode: str = "mean",
    reference_dt_utc: datetime | None = None,
) -> dict[str, Any]:
    """Compute the complete Drik Panchang-grade Janma Patrika JSON."""
    if birth_dt_local.tzinfo is None:
        birth_dt_local = birth_dt_local.replace(tzinfo=ZoneInfo(tz_name))
    birth_dt_utc = birth_dt_local.astimezone(timezone.utc)

    ephe = compute_ephemeris_snapshot(
        dt_utc=birth_dt_utc,
        lat=lat,
        lon=lon,
        ayanamsha=ayanamsha,
        rahu_mode=rahu_mode,
    )

    vargas = compute_all_vargas(ephe["bodies"], ephe["sripati_cusps"])
    d1_chart = vargas["D1"]
    d9_chart = vargas["D9"]

    d1_tables = build_chart_tables(ephe["bodies"], d1_chart, d1_chart, d9_chart, varga_code="D1")
    d9_tables = build_chart_tables(ephe["bodies"], d9_chart, d1_chart, d9_chart, varga_code="D9")
    upagrahas = compute_upagrahas(ephe, birth_dt_local, lat, lon, tz_name)
    panchang = compute_panchang(ephe, birth_dt_local, tz_name)

    moon_lon = ephe["bodies"]["Moon"]["longitude"]
    dasha = compute_vimshottari_dasha(moon_lon, birth_dt_utc, reference_dt_utc=reference_dt_utc, tz_name=tz_name)
    ashtakavarga = compute_ashtakavarga(d1_chart)
    strengths = compute_shadbala_and_bhavabala(ephe, vargas)
    gochara = compute_gochara_transits(
        d1_chart, lat, lon, ayanamsha=ayanamsha, rahu_mode=rahu_mode, reference_dt_utc=reference_dt_utc
    )
    yogas_data = compute_yogas_and_doshas(d1_chart, d9_chart, d1_tables, gochara["saturn_sign"])

    # Plain-English 1-line identity badge for everyday users
    lagna_r = RASHIS[d1_chart["lagna_sign"]]
    moon_r = RASHIS[d1_chart["planet_signs"]["Moon"]]
    sun_r = RASHIS[d1_chart["planet_signs"]["Sun"]]
    cur_md = (dasha["current"]["mahadasha"] or {}).get("lord", "")
    cur_ad = (dasha["current"]["antardasha"] or {}).get("lord", "")
    cur_pd = (dasha["current"]["pratyantardasha"] or {}).get("lord", "")

    summary = {
        "lagna": f"{lagna_r['sanskrit']} ({lagna_r['english']})",
        "moon_sign": f"{moon_r['sanskrit']} ({moon_r['english']})",
        "sun_sign": f"{sun_r['sanskrit']} ({sun_r['english']})",
        "nakshatra": f"{panchang['nakshatra']} (Pada {panchang['nakshatra_pada']})",
        "current_dasha_short": f"{cur_md}–{cur_ad}" if cur_ad else cur_md,
        "current_dasha_full": " / ".join(x for x in (cur_md, cur_ad, cur_pd) if x),
        "tagline": f"{moon_r['sanskrit']} ({moon_r['english']}) Moon · {panchang['nakshatra']} · {lagna_r['sanskrit']} Lagna · {cur_md}–{cur_ad} Dasha",
    }

    starter_questions = _build_personalized_starter_questions(name, d1_chart, dasha, yogas_data, panchang)

    return {
        "meta": {
            "name": name,
            "gender": gender,
            "birth_date": birth_dt_local.strftime("%Y-%m-%d"),
            "birth_time": birth_dt_local.strftime("%H:%M:%S"),
            "birth_datetime_iso": birth_dt_local.isoformat(),
            "utc_datetime_iso": birth_dt_utc.isoformat(),
            "utc_offset": birth_dt_local.strftime("%z"),
            "timezone": tz_name,
            "place_name": place_name,
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "ayanamsha": ephe["ayanamsha_mode"],
            "ayanamsha_deg": round(ephe["ayanamsha_deg"], 6),
            "rahu_mode": ephe["rahu_mode"],
            "ephemeris_backend": ephe.get("ephemeris_backend", "nasa"),
            "ephemeris_label": ephe.get("ephemeris_label", "NASA JPL DE440s"),
        },
        "summary": summary,
        "starter_questions": starter_questions,
        "vargas": vargas,
        "d1_tables": d1_tables,
        "d9_tables": d9_tables,
        "upagrahas": upagrahas,
        "panchang": panchang,
        "dasha": dasha,
        "ashtakavarga": ashtakavarga,
        "shadbala": strengths["shadbala"],
        "bhavabala": strengths["bhavabala"],
        "yogas": yogas_data["yogas"],
        "doshas": yogas_data["doshas"],
        "sade_sati": yogas_data["sade_sati"],
        "gochara": gochara,
    }
