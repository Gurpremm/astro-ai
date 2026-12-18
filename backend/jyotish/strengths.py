"""Classical BPHS Ashtakavarga (BAV & SAV), Shadbala (6-fold), and Bhavabala engines."""

from __future__ import annotations

import math
from typing import Any

from .constants import (
    ASHTAKAVARGA_RULES,
    DEBILITATION,
    DIG_BALA_PEAK_HOUSE,
    EXALTATION,
    NAISARGIKA_BALA,
    NATURAL_BENEFICS,
    NATURAL_ENEMIES,
    NATURAL_FRIENDS,
    OWN_SIGNS,
    PLANET_ASPECTS,
    RASHIS,
    SEVEN_PLANETS,
    SHADBALA_REQUIRED_RUPAS,
    norm_deg,
)


def compute_ashtakavarga(d1_chart: dict[str, Any]) -> dict[str, Any]:
    """Compute Bhinna Ashtakavarga (7 planets) and Sarva Ashtakavarga (total must = 337)."""
    planet_signs = d1_chart["planet_signs"]
    lagna_sign = d1_chart["lagna_sign"]

    bav: dict[str, list[int]] = {}
    bav_totals: dict[str, int] = {}

    for target in SEVEN_PLANETS:
        counts = [0] * 12
        rules = ASHTAKAVARGA_RULES[target]
        for contributor, offsets in rules.items():
            base_sign = planet_signs[contributor]
            for off in offsets:
                s = (base_sign + off - 1) % 12
                counts[s] += 1
        bav[target] = counts
        bav_totals[target] = sum(counts)

    sav_by_sign = [sum(bav[p][s] for p in SEVEN_PLANETS) for s in range(12)]
    sav_by_house = [
        {
            "house": h,
            "rashi": RASHIS[(lagna_sign + h - 1) % 12]["sanskrit"],
            "rashi_index": (lagna_sign + h - 1) % 12,
            "bindus": sav_by_sign[(lagna_sign + h - 1) % 12],
        }
        for h in range(1, 13)
    ]

    return {
        "bhinna": bav,
        "bhinna_totals": bav_totals,
        "sarva_by_sign": sav_by_sign,
        "sarva_by_house": sav_by_house,
        "sarva_total": sum(sav_by_sign),  # Always 337 in classical BPHS
    }


def _angular_dist(a: float, b: float) -> float:
    d = abs(norm_deg(a - b))
    return min(d, 360.0 - d)


def _varga_dignity_score(planet: str, sign_idx: int) -> float:
    """Saptavargaja Bala Virupa contribution for a single varga."""
    if planet in OWN_SIGNS and sign_idx in OWN_SIGNS[planet]:
        return 30.0
    lord = RASHIS[sign_idx]["lord"]
    if lord in NATURAL_FRIENDS.get(planet, set()):
        return 22.5
    if lord in NATURAL_ENEMIES.get(planet, set()):
        return 7.5
    return 15.0


def compute_shadbala_and_bhavabala(
    ephe: dict[str, Any],
    vargas: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compute classical 6-fold Shadbala (Virupas & Rupas) and 12-house Bhavabala."""
    bodies = ephe["bodies"]
    d1 = vargas["D1"]
    sun_lon = bodies["Sun"]["longitude"]
    moon_lon = bodies["Moon"]["longitude"]
    lagna_lon = ephe["lagna_lon"]
    lagna_sign = d1["lagna_sign"]

    is_day = ephe["sunrise_jd"] <= ephe["jd_ut"] < ephe["sunset_jd"]
    saptavargas = ["D1", "D2", "D3", "D7", "D9", "D12", "D30"]

    # Day/night fraction for Natonnata Bala
    if is_day:
        day_len = max(ephe["sunset_jd"] - ephe["sunrise_jd"], 0.01)
        midday = ephe["sunrise_jd"] + day_len / 2.0
        dist_from_noon = abs(ephe["jd_ut"] - midday) / (day_len / 2.0)  # 0 at noon, 1 at rise/set
        noon_factor = max(0.0, 1.0 - dist_from_noon)  # 1 at noon
    else:
        night_len = max(ephe["next_sunrise_jd"] - ephe["sunset_jd"], 0.01)
        midnight = ephe["sunset_jd"] + night_len / 2.0
        dist_from_mid = abs(ephe["jd_ut"] - midnight) / (night_len / 2.0)
        noon_factor = max(0.0, dist_from_mid * 0.5)

    # Mean daily motions for Cheshta approximation
    mean_speeds = {
        "Mars": 0.524,
        "Mercury": 1.383,
        "Jupiter": 0.083,
        "Venus": 1.200,
        "Saturn": 0.033,
    }

    shadbala_rows: dict[str, dict[str, Any]] = {}

    for p in SEVEN_PLANETS:
        lon = bodies[p]["longitude"]
        sign_idx = d1["planet_signs"][p]
        house_num = d1["planet_houses"][p]
        deg_in_sign = lon - sign_idx * 30.0

        # 1. Sthana Bala = Uchcha + Saptavargaja + Ojhayugma + Kendra + Drekkana
        deb_sign, deb_deg = DEBILITATION[p]
        deb_lon = deb_sign * 30.0 + deb_deg
        uchcha_bala = _angular_dist(lon, deb_lon) / 3.0  # 0..60 Virupas

        sapta_bala = sum(_varga_dignity_score(p, vargas[v]["planet_signs"][p]) for v in saptavargas)
        # Ojhayugma (odd/even sign & navamsha)
        is_odd_rashi = (sign_idx % 2) == 0
        is_odd_d9 = (vargas["D9"]["planet_signs"][p] % 2) == 0
        if p in ("Moon", "Venus"):
            ojha_bala = (0.0 if is_odd_rashi else 15.0) + (0.0 if is_odd_d9 else 15.0)
        else:
            ojha_bala = (15.0 if is_odd_rashi else 0.0) + (15.0 if is_odd_d9 else 0.0)

        # Kendradi Bala
        if house_num in (1, 4, 7, 10):
            kendra_bala = 60.0
        elif house_num in (2, 5, 8, 11):
            kendra_bala = 30.0
        else:
            kendra_bala = 15.0

        # Drekkana Bala (male=1st, neutral=2nd, female=3rd)
        drek_part = min(int(deg_in_sign // 10.0), 2)
        if p in ("Sun", "Mars", "Jupiter") and drek_part == 0:
            drek_bala = 15.0
        elif p in ("Mercury", "Saturn") and drek_part == 1:
            drek_bala = 15.0
        elif p in ("Moon", "Venus") and drek_part == 2:
            drek_bala = 15.0
        else:
            drek_bala = 0.0

        sthana_bala = uchcha_bala + sapta_bala + ojha_bala + kendra_bala + drek_bala

        # 2. Dig Bala (Directional strength: 0..60 Virupas)
        peak_h = DIG_BALA_PEAK_HOUSE[p]
        peak_lon = norm_deg(lagna_lon + (peak_h - 1) * 30.0)
        nadir_lon = norm_deg(peak_lon + 180.0)
        dig_bala = _angular_dist(lon, nadir_lon) / 3.0

        # 3. Kala Bala (Natonnata + Paksha + Ayana)
        if p == "Mercury":
            natonnata = 60.0
        elif p in ("Sun", "Jupiter", "Venus"):
            natonnata = 60.0 * noon_factor if is_day else 60.0 * (1.0 - noon_factor) * 0.5
        else:
            natonnata = 60.0 * (1.0 - noon_factor) if not is_day else 60.0 * (1.0 - noon_factor) * 0.5

        moon_sun_dist = _angular_dist(moon_lon, sun_lon)  # 0 at Amavasya, 180 at Purnima
        if p in NATURAL_BENEFICS:
            paksha_bala = moon_sun_dist / 3.0  # 0..60 (stronger in Shukla)
        else:
            paksha_bala = (180.0 - moon_sun_dist) / 3.0  # stronger in Krishna
        if p == "Moon":
            paksha_bala *= 2.0  # Classical BPHS: Moon gets doubled Paksha Bala

        # Ayana Bala (declination-based, 0..60)
        decl = bodies[p]["declination"]
        if p in ("Sun", "Mars", "Jupiter", "Venus"):
            ayana_bala = max(0.0, min(60.0, (24.0 + decl) * 60.0 / 48.0))
        elif p in ("Moon", "Saturn"):
            ayana_bala = max(0.0, min(60.0, (24.0 - decl) * 60.0 / 48.0))
        else:
            ayana_bala = max(0.0, min(60.0, (24.0 + abs(decl)) * 60.0 / 48.0))

        # Tribhaga + Hora baseline
        tribhaga = 20.0 if (is_day and p in ("Sun", "Jupiter", "Mercury")) or (not is_day and p in ("Moon", "Venus", "Mars")) else 10.0
        kala_bala = natonnata + paksha_bala + ayana_bala + tribhaga

        # 4. Cheshta Bala (Motional strength: 0..60)
        if p == "Sun":
            cheshta_bala = ayana_bala
        elif p == "Moon":
            cheshta_bala = moon_sun_dist / 3.0
        else:
            spd = bodies[p]["speed"]
            if spd < 0:
                cheshta_bala = 60.0  # Vakri (Retrograde) highest motional strength
            elif abs(spd) < 0.05 * mean_speeds[p]:
                cheshta_bala = 45.0  # Stationary
            else:
                ratio = min(abs(spd) / max(mean_speeds[p], 0.01), 2.0)
                cheshta_bala = max(15.0, min(50.0, 30.0 * (2.0 - 0.5 * ratio)))

        # 5. Naisargika Bala (Fixed natural strength)
        naisargika_bala = NAISARGIKA_BALA[p]

        # 6. Drik Bala (Aspectual strength from other 6 planets)
        drik_bala = 0.0
        for other in SEVEN_PLANETS:
            if other == p:
                continue
            other_house = d1["planet_houses"][other]
            rel_house = ((house_num - other_house) % 12) + 1
            if rel_house in PLANET_ASPECTS[other]:
                weight = 15.0 if other in NATURAL_BENEFICS else -15.0
                drik_bala += weight

        total_virupas = sthana_bala + dig_bala + kala_bala + cheshta_bala + naisargika_bala + drik_bala
        total_rupas = total_virupas / 60.0
        req_rupas = SHADBALA_REQUIRED_RUPAS[p]

        shadbala_rows[p] = {
            "planet": p,
            "sthana": round(sthana_bala, 2),
            "dig": round(dig_bala, 2),
            "kala": round(kala_bala, 2),
            "cheshta": round(cheshta_bala, 2),
            "naisargika": round(naisargika_bala, 2),
            "drik": round(drik_bala, 2),
            "total_virupas": round(total_virupas, 2),
            "total_rupas": round(total_rupas, 2),
            "required_rupas": req_rupas,
            "strength_ratio": round(total_rupas / req_rupas, 2),
            "is_strong": total_rupas >= req_rupas,
        }

    # Assign relative rank 1 (strongest) .. 7 (weakest) by strength ratio
    ranked = sorted(shadbala_rows.values(), key=lambda r: r["strength_ratio"], reverse=True)
    for idx, row in enumerate(ranked, start=1):
        shadbala_rows[row["planet"]]["rank"] = idx

    # Bhavabala for 12 houses = Bhavadhipati Bala + Bhava Digbala + Bhava Drishti Bala
    bhavabala_rows: list[dict[str, Any]] = []
    for h in range(1, 13):
        s_idx = (lagna_sign + h - 1) % 12
        owner = RASHIS[s_idx]["lord"]
        owner_bala = shadbala_rows[owner]["total_virupas"]

        # Classical Bhava Digbala by rashi nature (Nara=1st, Jalachara=4th, Chatushpada=10th, Keeta=7th)
        if s_idx in (2, 5, 6, 8, 10):  # Nara (human) signs peak in 1st
            peak_bhava = 1
        elif s_idx in (3, 11):         # Jalachara peak in 4th
            peak_bhava = 4
        elif s_idx == 7:               # Keeta (Scorpio) peaks in 7th
            peak_bhava = 7
        else:                          # Chatushpada peak in 10th
            peak_bhava = 10
        dist_h = min((h - peak_bhava) % 12, (peak_bhava - h) % 12)
        bhava_dig = 60.0 - dist_h * 10.0

        # Bhava Drishti Bala from aspecting & resident planets
        bhava_drishti = 0.0
        for p in SEVEN_PLANETS:
            p_h = d1["planet_houses"][p]
            rel_h = ((h - p_h) % 12) + 1
            if p_h == h or rel_h in PLANET_ASPECTS[p]:
                bhava_drishti += 15.0 if p in NATURAL_BENEFICS else -10.0

        total_v = owner_bala + bhava_dig + bhava_drishti
        bhavabala_rows.append(
            {
                "house": h,
                "rashi": RASHIS[s_idx]["sanskrit"],
                "owner": owner,
                "bhavadhipati": round(owner_bala, 2),
                "dig": round(bhava_dig, 2),
                "drishti": round(bhava_drishti, 2),
                "total_virupas": round(total_v, 2),
                "total_rupas": round(total_v / 60.0, 2),
            }
        )

    # Rank houses
    for rank_i, row in enumerate(sorted(bhavabala_rows, key=lambda x: x["total_virupas"], reverse=True), start=1):
        row["rank"] = rank_i

    return {
        "shadbala": [shadbala_rows[p] for p in SEVEN_PLANETS],
        "bhavabala": bhavabala_rows,
    }
