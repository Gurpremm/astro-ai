"""Classical Parashari Yogas, Doshas (with cancellations), and Sade Sati / Dhaiya detector."""

from __future__ import annotations

from typing import Any

from .constants import (
    DEBILITATION,
    EXALTATION,
    NATURAL_BENEFICS,
    OWN_SIGNS,
    RASHIS,
    SEVEN_PLANETS,
)


def compute_yogas_and_doshas(
    d1_chart: dict[str, Any],
    d9_chart: dict[str, Any],
    d1_tables: dict[str, Any],
    transit_saturn_sign: int,
) -> dict[str, Any]:
    """Identify classical benefic Yogas, Doshas (with cancellation analysis), and Shani Sade Sati."""
    p_houses = d1_chart["planet_houses"]
    p_signs = d1_chart["planet_signs"]
    lagna_sign = d1_chart["lagna_sign"]
    graha_by_name = {g["graha"]: g for g in d1_tables["grahas"]}

    yogas: list[dict[str, Any]] = []
    doshas: list[dict[str, Any]] = []

    def house_lord(h: int) -> str:
        return RASHIS[(lagna_sign + h - 1) % 12]["lord"]

    # 1. Gajakesari Yoga (Jupiter in Kendra 1/4/7/10 from Moon)
    jup_from_moon = ((p_signs["Jupiter"] - p_signs["Moon"]) % 12) + 1
    if jup_from_moon in (1, 4, 7, 10):
        jup_weak = (
            graha_by_name["Jupiter"]["dignity"] == "Debilitated"
            or graha_by_name["Jupiter"]["relationship"] == "Enemy's House"
            or p_signs["Jupiter"] in (p_signs["Rahu"], p_signs["Ketu"], p_signs["Saturn"])
        )
        strength = "Moderate" if jup_weak else "Strong"
        yogas.append({
            "name": "Gajakesari Yoga",
            "category": "Wealth & Wisdom",
            "strength": strength,
            "planets": ["Moon", "Jupiter"],
            "description": f"Jupiter is in house {jup_from_moon} (Kendra) from the Moon — bestows wisdom, respect, resilience, and lasting reputation.",
        })

    # 2. Budhaditya Yoga (Sun & Mercury in same sign, Mercury not severely combust)
    if p_signs["Sun"] == p_signs["Mercury"]:
        yogas.append({
            "name": "Budhaditya Yoga",
            "category": "Intellect & Speech",
            "strength": "Moderate" if graha_by_name["Mercury"]["combust"] else "Strong",
            "planets": ["Sun", "Mercury"],
            "description": f"Sun and Mercury conjoin in house {p_houses['Sun']} ({RASHIS[p_signs['Sun']]['sanskrit']}) — sharpens analytical intelligence, eloquence, and leadership.",
        })

    # 3. Pancha Mahapurusha Yogas (Mars/Mercury/Jupiter/Venus/Saturn in Kendra in Own/Exalted sign)
    mahapurusha_map = {
        "Mars": ("Ruchaka Yoga", "courage, vitality, leadership, and decisive action"),
        "Mercury": ("Bhadra Yoga", "keen intellect, communication mastery, and business acumen"),
        "Jupiter": ("Hamsa Yoga", "righteousness, spiritual wisdom, grace, and prosperity"),
        "Venus": ("Malavya Yoga", "refinement, artistic sensibility, relationship harmony, and comforts"),
        "Saturn": ("Shasha Yoga", "discipline, authority, endurance, and rise through steady effort"),
    }
    for planet, (y_name, y_desc) in mahapurusha_map.items():
        if p_houses[planet] in (1, 4, 7, 10):
            s = p_signs[planet]
            if s in OWN_SIGNS.get(planet, []) or EXALTATION.get(planet, (-1, 0))[0] == s:
                yogas.append({
                    "name": y_name,
                    "category": "Pancha Mahapurusha",
                    "strength": "Strong",
                    "planets": [planet],
                    "description": f"{planet} is dignified ({graha_by_name[planet]['dignity']}) in Kendra house {p_houses[planet]} — confers {y_desc}.",
                })

    # 4. Chandra-Mangala Yoga (Moon & Mars conjunct or mutually aspecting 1/7)
    mars_from_moon = ((p_signs["Mars"] - p_signs["Moon"]) % 12) + 1
    if mars_from_moon in (1, 7):
        yogas.append({
            "name": "Chandra-Mangala Yoga",
            "category": "Drive & Enterprise",
            "strength": "Moderate",
            "planets": ["Moon", "Mars"],
            "description": "Moon and Mars align across the 1/7 axis — gives entrepreneurial drive, emotional intensity, and earning initiative.",
        })

    # 5. Dharma-Karmadhipati Rajayoga (9th & 10th lords conjunct or in mutual sign exchange)
    lord9, lord10 = house_lord(9), house_lord(10)
    if lord9 != lord10:
        if p_signs[lord9] == p_signs[lord10]:
            yogas.append({
                "name": "Dharma-Karmadhipati Rajayoga",
                "category": "Rajayoga (Career & Fortune)",
                "strength": "Strong",
                "planets": [lord9, lord10],
                "description": f"9th lord ({lord9}) and 10th lord ({lord10}) conjoin in house {p_houses[lord9]} — aligns purpose, luck, and career elevation.",
            })
        elif p_houses[lord9] == 10 and p_houses[lord10] == 9:
            yogas.append({
                "name": "Dharma-Karmadhipati Parivartana Rajayoga",
                "category": "Rajayoga (Career & Fortune)",
                "strength": "Strong",
                "planets": [lord9, lord10],
                "description": f"9th lord ({lord9}) and 10th lord ({lord10}) exchange houses — powerful mutual support between destiny and profession.",
            })

    # 6. General Kendra-Trikona Rajayoga & Yogakaraka
    kendra_lords = {house_lord(h) for h in (1, 4, 7, 10)}
    trikona_lords = {house_lord(h) for h in (1, 5, 9)}
    yogakarakas = kendra_lords & trikona_lords - {house_lord(1)}
    for yk in sorted(yogakarakas):
        yogas.append({
            "name": f"Yogakaraka ({yk})",
            "category": "Rajayoga",
            "strength": "Strong",
            "planets": [yk],
            "description": f"{yk} simultaneously rules both a Kendra and a Trikona for {RASHIS[lagna_sign]['sanskrit']} Lagna, making its Dasha periods especially auspicious.",
        })

    # 6b. Lagna–Trikona Rajayoga (1st lord with 5th or 9th lord)
    lord1, lord5 = house_lord(1), house_lord(5)
    for tri_h, tri_l, tri_lbl in [(5, lord5, "Panchama"), (9, lord9, "Bhagya")]:
        if lord1 != tri_l:
            if p_signs[lord1] == p_signs[tri_l]:
                yogas.append({
                    "name": f"Lagna–{tri_lbl} Rajayoga",
                    "category": "Rajayoga",
                    "strength": "Strong",
                    "planets": [lord1, tri_l],
                    "description": f"Lagna lord ({lord1}) and {tri_h}th lord ({tri_l}) conjoin in house {p_houses[lord1]} — unites self-effort with grace and fortune.",
                })
            elif p_houses[lord1] == tri_h and p_houses[tri_l] == 1:
                yogas.append({
                    "name": f"Lagna–{tri_lbl} Parivartana Rajayoga",
                    "category": "Rajayoga",
                    "strength": "Strong",
                    "planets": [lord1, tri_l],
                    "description": f"Lagna lord ({lord1}) and {tri_h}th lord ({tri_l}) exchange houses — strong alignment of identity and luck.",
                })

    # 7. Dhana Yoga (2nd and 11th lords conjunct or exchanging)
    lord2, lord11 = house_lord(2), house_lord(11)
    if lord2 != lord11 and (p_signs[lord2] == p_signs[lord11] or (p_houses[lord2] == 11 and p_houses[lord11] == 2)):
        yogas.append({
            "name": "Dhana Yoga",
            "category": "Wealth",
            "strength": "Strong",
            "planets": [lord2, lord11],
            "description": f"2nd lord ({lord2}) and 11th lord ({lord11}) form a wealth-generating linkage supporting steady accumulation.",
        })

    # 8. Adhi Yoga (Natural benefics Mercury, Jupiter, Venus in 6th, 7th, 8th from Moon)
    adhi_planets = [
        p for p in ("Mercury", "Jupiter", "Venus")
        if (((p_signs[p] - p_signs["Moon"]) % 12) + 1) in (6, 7, 8)
    ]
    if len(adhi_planets) >= 2:
        yogas.append({
            "name": "Adhi Yoga",
            "category": "Leadership & Comfort",
            "strength": "Strong" if len(adhi_planets) == 3 else "Moderate",
            "planets": adhi_planets,
            "description": f"Benefics ({', '.join(adhi_planets)}) occupy the 6th/7th/8th houses from the Moon — fosters authority, poise, and well-being.",
        })

    # 9. Neecha Bhanga Rajayoga (Cancellation of Debilitation)
    for p in SEVEN_PLANETS:
        if graha_by_name[p]["dignity"] == "Debilitated":
            deb_sign = DEBILITATION[p][0]
            deb_lord = RASHIS[deb_sign]["lord"]
            exalt_planet = next((ep for ep, (es, _) in EXALTATION.items() if es == deb_sign and ep in SEVEN_PLANETS), None)
            d9_s = d9_chart["planet_signs"][p]
            d9_elevated = (d9_s == EXALTATION[p][0]) or (d9_s in OWN_SIGNS.get(p, []))
            cancelled = (
                p_houses[deb_lord] in (1, 4, 7, 10)
                or (((p_signs[deb_lord] - p_signs["Moon"]) % 12) + 1) in (1, 4, 7, 10)
                or (exalt_planet and p_houses[exalt_planet] in (1, 4, 7, 10))
                or d9_elevated
            )
            if cancelled:
                yogas.append({
                    "name": f"Neecha Bhanga Rajayoga ({p})",
                    "category": "Resilience & Turnaround",
                    "strength": "Strong",
                    "planets": [p, deb_lord],
                    "description": f"{p}'s debilitation in {RASHIS[deb_sign]['sanskrit']} is cancelled (including D9/Kendra support) — turning early struggles in its domain into hard-won mastery.",
                })

    # 10. Viparita Rajayoga (6th, 8th, or 12th lord placed in 6th, 8th, or 12th)
    dusthana_lords = {h: house_lord(h) for h in (6, 8, 12)}
    vry_names = {6: "Harsha Yoga", 8: "Sarala Yoga", 12: "Vimala Yoga"}
    for dh, dl in dusthana_lords.items():
        if p_houses[dl] in (6, 8, 12):
            yogas.append({
                "name": f"Viparita Rajayoga — {vry_names[dh]}",
                "category": "Unexpected Breakthrough",
                "strength": "Moderate",
                "planets": [dl],
                "description": f"{dh}th lord ({dl}) sits in Dusthana house {p_houses[dl]} — helps convert obstacles and crises into unexpected gains.",
            })

    # 11. Vargottama Planets (Same Rashi in D1 and D9)
    vargottama_list = [p for p in SEVEN_PLANETS if p_signs[p] == d9_chart["planet_signs"][p]]
    if vargottama_list:
        yogas.append({
            "name": "Vargottama Strength",
            "category": "Dignity & Stability",
            "strength": "Strong",
            "planets": vargottama_list,
            "description": f"{', '.join(vargottama_list)} occupy the exact same sign in both D1 and D9 Navamsha — giving exceptional stability and clarity to their results.",
        })

    # ---------------- DOSHAS & SPECIAL CONDITIONS ----------------

    # A. Mangal (Kuja) Dosha with classical cancellations (delegated to manglik.py)
    from .manglik import analyze_manglik

    mangal_res = analyze_manglik(d1_chart, d9_chart, d1_tables)
    doshas.append({
        "name": mangal_res["name"],
        "present": mangal_res["present"],
        "severity": mangal_res["severity"],
        "details": mangal_res["details"],
        "cancellations": mangal_res["cancellations"],
        "guidance": mangal_res["guidance"],
    })

    # B. Kalasarpa Yoga (all 7 classical planets hemmed strictly on one side of Rahu-Ketu axis)
    rahu_sign = p_signs["Rahu"]
    ketu_sign = p_signs["Ketu"]
    arc_rk = [(rahu_sign + i) % 12 for i in range(1, 6)]
    arc_kr = [(ketu_sign + i) % 12 for i in range(1, 6)]
    all_in_rk = all(p_signs[p] in arc_rk for p in SEVEN_PLANETS)
    all_in_kr = all(p_signs[p] in arc_kr for p in SEVEN_PLANETS)
    if all_in_rk or all_in_kr:
        doshas.append({
            "name": "Kalasarpa Yoga",
            "present": True,
            "severity": "Moderate",
            "details": f"All 7 planets lie between Rahu (house {p_houses['Rahu']}) and Ketu (house {p_houses['Ketu']}).",
            "cancellations": [],
            "guidance": "Often drives intense ambition and unconventional life arcs; steadiness and spiritual grounding turn its intensity into focus.",
        })
    else:
        doshas.append({
            "name": "Kalasarpa Yoga",
            "present": False,
            "severity": "None",
            "details": "Planets are distributed across both sides of the Rahu–Ketu axis.",
            "cancellations": [],
            "guidance": "Not present.",
        })

    # C. Kemadruma Yoga (no planet except Sun/Rahu/Ketu in 2nd or 12th from Moon)
    moon_s = p_signs["Moon"]
    adj_planets = [
        p for p in ("Mars", "Mercury", "Jupiter", "Venus", "Saturn")
        if p_signs[p] in ((moon_s - 1) % 12, (moon_s + 1) % 12)
    ]
    if not adj_planets:
        # Check Kemadruma Bhanga (planets in Kendra from Moon or Lagna)
        moon_kendra = [p for p in SEVEN_PLANETS if p != "Moon" and (((p_signs[p] - moon_s) % 12) + 1) in (1, 4, 7, 10)]
        kb_reasons = [f"Cancelled by {', '.join(moon_kendra)} in Kendra from Moon"] if moon_kendra else []
        doshas.append({
            "name": "Kemadruma Yoga",
            "present": True,
            "severity": "Cancelled / Mild" if kb_reasons else "Moderate",
            "details": "No classical planets flanking the 2nd or 12th sign from the Moon.",
            "cancellations": kb_reasons,
            "guidance": "Encourages building strong emotional self-reliance and supportive community.",
        })

    # D. Live Shani Sade Sati & Dhaiya (based on current transiting Saturn vs Natal Moon)
    sat_from_moon = ((transit_saturn_sign - moon_s) % 12) + 1
    if sat_from_moon == 12:
        ss_status = {"active": True, "phase": "Rising Phase (1st Phase — 12th from Moon)", "type": "Sade Sati"}
    elif sat_from_moon == 1:
        ss_status = {"active": True, "phase": "Peak Phase (2nd Phase — Over Natal Moon)", "type": "Sade Sati"}
    elif sat_from_moon == 2:
        ss_status = {"active": True, "phase": "Setting Phase (3rd Phase — 2nd from Moon)", "type": "Sade Sati"}
    elif sat_from_moon in (4, 8):
        ss_status = {"active": True, "phase": f"Shani Dhaiya ({'Kantaka Shani — 4th' if sat_from_moon == 4 else 'Ashtama Shani — 8th'} from Moon)", "type": "Dhaiya"}
    else:
        ss_status = {"active": False, "phase": f"Not active (Transit Saturn is in {sat_from_moon}th from Natal Moon)", "type": "None"}

    return {
        "yogas": yogas,
        "doshas": doshas,
        "sade_sati": ss_status,
    }
