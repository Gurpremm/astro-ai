"""Classical Mangal (Kuja) Dosha & Cancellation Engine with source citations and partner comparison."""

from __future__ import annotations

from typing import Any

from .constants import EXALTATION, OWN_SIGNS, RASHIS

MANGAL_HOUSES = {1, 2, 4, 7, 8, 12}


def analyze_manglik(
    d1_chart: dict[str, Any],
    d9_chart: dict[str, Any],
    d1_tables: dict[str, Any],
    d9_tables: dict[str, Any] | None = None,
    dasha: dict[str, Any] | None = None,
    birth_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate Mangal (Kuja) Dosha from Lagna, Moon, and Venus plus classical cancellations and D9 context."""
    p_houses = d1_chart["planet_houses"]
    p_signs = d1_chart["planet_signs"]
    lagna_sign = d1_chart["lagna_sign"]
    graha_by_name = {g["graha"]: g for g in d1_tables["grahas"]}

    mars_sign = p_signs["Mars"]
    mars_h_lagna = p_houses["Mars"]
    mars_h_moon = ((mars_sign - p_signs["Moon"]) % 12) + 1
    mars_h_venus = ((mars_sign - p_signs["Venus"]) % 12) + 1

    from_lagna = mars_h_lagna in MANGAL_HOUSES
    from_moon = mars_h_moon in MANGAL_HOUSES
    from_venus = mars_h_venus in MANGAL_HOUSES

    jup_to_mars_dist = ((mars_sign - p_signs["Jupiter"]) % 12) + 1
    jup_aspects_mars = (mars_sign == p_signs["Jupiter"]) or (jup_to_mars_dist in (5, 7, 9))

    if lagna_sign == 3:
        yogakaraka_expl = (
            f"For {RASHIS[lagna_sign]['sanskrit']} Ascendant, Mars rules the 5th & 10th houses "
            "(a Trikona and Kendra simultaneously), becoming Yogakaraka — a functional benefic "
            "whose placement generally channels into drive rather than marital discord."
        )
    elif lagna_sign == 4:
        yogakaraka_expl = (
            f"For {RASHIS[lagna_sign]['sanskrit']} Ascendant, Mars rules the 4th & 9th houses "
            "(a Kendra and Trikona simultaneously), becoming Yogakaraka — a functional benefic "
            "whose placement generally channels into drive rather than marital discord."
        )
    else:
        yogakaraka_expl = (
            f"For {RASHIS[lagna_sign]['sanskrit']} Ascendant, Mars rules a Kendra and Trikona simultaneously, "
            "becoming a functional benefic whose placement generally channels into drive rather than marital discord."
        )

    # Full classical rule evaluations with explicit citations
    rule_defs = [
        (
            "yogakaraka_lagna",
            lagna_sign in (3, 4),
            "Mars is Yogakaraka for Karka/Simha Lagna (classical exemption)",
            "Brihat Parashara Hora Shastra (BPHS) & Phaladeepika — Yogakaraka exemption",
            yogakaraka_expl,
        ),
        (
            "own_or_exalted",
            mars_sign in OWN_SIGNS["Mars"] or mars_sign == EXALTATION["Mars"][0],
            "Mars is in own or exalted sign",
            "Muhurta Chintamani / Classical Jyotish — Swakshetra & Uchcha exemption",
            f"Mars placed in its own sign (Mesha/Vrishchika) or exaltation (Makara) maintains self-restraint and constructive strength (currently in {RASHIS[mars_sign]['sanskrit']}).",
        ),
        (
            "jupiter_sign",
            mars_sign in (8, 11),
            "Mars is in Jupiter's sign (Dhanu/Meena)",
            "Classical North & South Indian texts — Guru-kshetra exemption",
            "Jupiter's dual signs (Sagittarius/Pisces) temper Martian impulsiveness with philosophical perspective.",
        ),
        (
            "jupiter_aspect",
            jup_aspects_mars,
            "Mars is conjunct or aspected by benefic Jupiter",
            "BPHS & Phaladeepika — Guru-drishti mitigation",
            "Benefic Jupiter's conjunction or 5th/7th/9th aspect stabilizes Mars and strongly moderates Kuja Dosha effects.",
        ),
        (
            "h2_gemini_virgo",
            mars_h_lagna == 2 and mars_sign in (2, 5),
            "Mars in 2nd house in Gemini/Virgo",
            "Classical Kuja Dosha Bhanga verse (2nd Bhava sign exemption)",
            "2nd-house Mars in Mercury's signs (Mithuna/Kanya) loses sharpness and is treated as cancelled.",
        ),
        (
            "h12_taurus_libra",
            mars_h_lagna == 12 and mars_sign in (1, 6),
            "Mars in 12th house in Taurus/Libra",
            "Classical Kuja Dosha Bhanga verse (12th Bhava sign exemption)",
            "12th-house Mars in Venus's signs (Vrishabha/Tula) is softened by Venusian diplomacy.",
        ),
        (
            "h4_aries_scorpio",
            mars_h_lagna == 4 and mars_sign in (0, 7),
            "Mars in 4th house in Aries/Scorpio",
            "Classical Kuja Dosha Bhanga verse (4th Bhava own-sign exemption)",
            "Mars occupying its own sign in the 4th house does not destabilize domestic harmony.",
        ),
        (
            "h7_cancer_capricorn",
            mars_h_lagna == 7 and mars_sign in (3, 9),
            "Mars in 7th house in Cancer/Capricorn",
            "Classical Kuja Dosha Bhanga verse (7th Bhava extreme sign exemption)",
            "7th-house Mars in Karka or Makara triggers a classical exception.",
        ),
        (
            "h8_sagittarius_pisces",
            mars_h_lagna == 8 and mars_sign in (8, 11),
            "Mars in 8th house in Sagittarius/Pisces",
            "Classical Kuja Dosha Bhanga verse (8th Bhava Guru-kshetra exemption)",
            "8th-house Mars in Dhanu or Meena falls in Jupiter's signs and is traditionally cancelled.",
        ),
    ]

    cancellation_rules: list[dict[str, Any]] = []
    cancellations: list[str] = []
    triggered_rule_count = 0
    for rule_id, triggered, title, citation, explanation in rule_defs:
        cancellation_rules.append({
            "rule_id": rule_id,
            "triggered": bool(triggered),
            "title": title,
            "citation": citation,
            "explanation": explanation,
        })
        if triggered:
            triggered_rule_count += 1
            cancellations.append(title)

    # Regional tradition note: 2nd-house nuance (North vs South India)
    only_2nd_house = (
        from_lagna
        and mars_h_lagna == 2
        and mars_h_moon not in (1, 4, 7, 8, 12)
        and mars_h_venus not in (1, 4, 7, 8, 12)
    )
    only_chandra_2nd = not from_lagna and from_moon and mars_h_moon == 2
    if only_2nd_house:
        regional_note = (
            "North vs. South tradition note: Mars sits in the 2nd house from Lagna (not 1/4/7/8/12). "
            "Several classical South Indian lineages treat the 2nd house softly or focus primarily on 7th/8th/12th/4th/1st."
        )
    elif only_chandra_2nd:
        regional_note = (
            "Tradition note: Mars is clear from Lagna and sits in the 2nd house from Moon (Chandra Lagna). "
            "Most classical lineages treat a Lagna-clear, Moon-2nd placement as mild rather than active Kuja Dosha."
        )
    else:
        regional_note = ""

    mangal_present = from_lagna or from_moon
    if mangal_present:
        if only_chandra_2nd and triggered_rule_count == 0:
            cancellations.append("Clear from Lagna; mild Chandra-2nd placement only")
        if triggered_rule_count > 0:
            severity = "Cancelled / Mild"
        elif only_chandra_2nd:
            severity = "Mild (Moon-2nd Only)"
        elif from_lagna and from_moon:
            severity = "High"
        else:
            severity = "Moderate"
        if from_lagna:
            details_str = f"Mars in house {mars_h_lagna} from Lagna, house {mars_h_moon} from Moon, house {mars_h_venus} from Venus."
        else:
            details_str = f"Clear from Lagna (Mars in house {mars_h_lagna}); placed in house {mars_h_moon} from Moon, house {mars_h_venus} from Venus."
        guidance = (
            "Indicates strong passion and drive in partnerships; mitigated significantly by classical cancellations and chart maturity."
            if cancellations
            else "Calls for mindful communication, patience, and balanced partner matching."
        )
    else:
        severity = "None"
        details_str = f"Mars in house {mars_h_lagna} from Lagna and house {mars_h_moon} from Moon — no Mangal Dosha."
        guidance = "Clear of Mangal Dosha."

    # D9 Navamsha context for the Second Opinion PDF
    d9_mars_sign = d9_chart["planet_signs"]["Mars"]
    d9_venus_sign = d9_chart["planet_signs"]["Venus"]
    d9_vargottama_mars = (d9_mars_sign == mars_sign)
    d9_mars_dignity = "Standard"
    if d9_tables:
        d9_g = {g["graha"]: g for g in d9_tables["grahas"]}
        d9_mars_dignity = d9_g["Mars"]["dignity"]
        d9_venus_dignity = d9_g["Venus"]["dignity"]
    else:
        d9_venus_dignity = "-"

    seventh_lord = RASHIS[(lagna_sign + 6) % 12]["lord"]
    seventh_lord_info = graha_by_name.get(seventh_lord, {})
    venus_info = graha_by_name.get("Venus", {})
    mars_info = graha_by_name.get("Mars", {})

    cur_dasha = (dasha or {}).get("current", {})
    md_lord = (cur_dasha.get("mahadasha") or {}).get("lord", "")
    ad_lord = (cur_dasha.get("antardasha") or {}).get("lord", "")

    # Plain-English factual headline (never claim N rules triggered when triggered_rule_count == 0)
    if not mangal_present:
        verdict_headline = "Not Manglik — clear from both Lagna and Moon."
    elif triggered_rule_count > 0:
        verdict_headline = (
            f"Technically Manglik on paper, but softened/cancelled by {triggered_rule_count} classical rule(s)."
        )
    elif only_chandra_2nd:
        verdict_headline = "Clear from Lagna — mild 2nd-from-Moon placement only (typically treated as non-severe)."
    else:
        verdict_headline = f"{severity} Mangal placement — evaluate alongside partner chart compatibility and D9 Navamsha."

    return {
        "name": "Mangal Dosha (Kuja Dosha)",
        "present": mangal_present,
        "severity": severity,
        "verdict_headline": verdict_headline,
        "details": details_str,
        "cancellations": cancellations,
        "cancellation_rules": cancellation_rules,
        "guidance": guidance,
        "regional_note": regional_note,
        "placements": {
            "lagna_sign": f"{RASHIS[lagna_sign]['sanskrit']} ({RASHIS[lagna_sign]['english']})",
            "mars_sign": f"{RASHIS[mars_sign]['sanskrit']} ({RASHIS[mars_sign]['english']})",
            "mars_house_from_lagna": mars_h_lagna,
            "mars_house_from_moon": mars_h_moon,
            "mars_house_from_venus": mars_h_venus,
            "from_lagna_dosha": from_lagna,
            "from_moon_dosha": from_moon,
            "from_venus_dosha": from_venus,
            "mars_dignity": mars_info.get("dignity", "-"),
            "mars_relationship": mars_info.get("relationship", "-"),
            "jupiter_aspects_mars": jup_aspects_mars,
        },
        "d9_context": {
            "mars_sign": f"{RASHIS[d9_mars_sign]['sanskrit']} ({RASHIS[d9_mars_sign]['english']})",
            "mars_dignity": d9_mars_dignity,
            "mars_vargottama": d9_vargottama_mars,
            "venus_sign": f"{RASHIS[d9_venus_sign]['sanskrit']} ({RASHIS[d9_venus_sign]['english']})",
            "venus_dignity": d9_venus_dignity,
            "seventh_lord": seventh_lord,
            "seventh_lord_house": seventh_lord_info.get("house"),
            "seventh_lord_dignity": seventh_lord_info.get("dignity", "-"),
            "d1_venus_dignity": venus_info.get("dignity", "-"),
        },
        "dasha_context": {
            "mahadasha": md_lord,
            "antardasha": ad_lord,
            "summary": f"{md_lord}–{ad_lord} Dasha" if md_lord and ad_lord else (md_lord or "Unavailable"),
        },
        "birth_meta": birth_meta or {},
        "ethics_note": (
            "Mangal Dosha is one factor among many in Vedic compatibility. No fear-based remedies, "
            "gemstones, or pujas are recommended here, and birth data cannot be altered to force a Clear result."
        ),
    }


def compare_manglik_pair(primary: dict[str, Any], partner: dict[str, Any]) -> dict[str, Any]:
    """Evaluate mutual balance & classical neutralization between two Manglik analyses."""
    p_active = primary["present"] and primary["severity"] in ("Moderate", "High")
    q_active = partner["present"] and partner["severity"] in ("Moderate", "High")
    p_any = primary["present"]
    q_any = partner["present"]

    if not p_any and not q_any:
        status = "Both Clear"
        summary = "Neither chart shows Mangal Dosha from Lagna or Moon."
        balanced = True
    elif p_any and q_any:
        status = "Mutual Balance"
        summary = (
            "Both charts carry Mangal placement. Classical match-making texts view mutual Mars alignment "
            "as naturally balancing energy and assertiveness between partners."
        )
        balanced = True
    elif not p_active and not q_active:
        status = "Balanced (Cancelled / Mild)"
        summary = (
            "One chart has a mild/cancelled Mangal placement while the other is clear; classical exemptions "
            "meaningfully reduce imbalance."
        )
        balanced = True
    else:
        status = "One-Sided Active Mangal Placement"
        summary = (
            "One chart carries an uncancelled Moderate/High Mangal placement while the partner chart is clear. "
            "Classical astrologers look next at partner Saturn/Rahu/Jupiter placements in 1/4/7/8/12 and overall Ashtakoota + D9 strength before drawing any conclusion."
        )
        balanced = False

    return {
        "status": status,
        "balanced": balanced,
        "summary": summary,
        "primary_severity": primary["severity"],
        "partner_severity": partner["severity"],
    }
