"""Question-aware Janma Patrika context builder & Vedic Pandit persona prompt composer."""

from __future__ import annotations

from typing import Any


def _format_varga_compact(varga: dict[str, Any]) -> str:
    """Format a divisional chart compactly as Lagna + house-by-house residents."""
    parts = [f"{varga['code']} ({varga['name']} — {varga['domain']}): Lagna={varga['lagna_rashi']} ({varga['lagna_english']})"]
    house_items = []
    for h in range(1, 13):
        res = varga["houses"].get(str(h), [])
        if res:
            house_items.append(f"H{h}: {', '.join(res)}")
    parts.append("  " + " | ".join(house_items))
    return "\n".join(parts)


def _select_relevant_vargas(question: str, persona_mode: str) -> list[str]:
    """Choose deep divisional charts to attach based on the user's question and mode."""
    q = question.lower()
    selected = {"D1", "D9", "BC"}

    domain_triggers: list[tuple[tuple[str, ...], list[str]]] = [
        (("career", "job", "work", "business", "promotion", "profession", "boss", "startup", "office", "naukri", "vyapar"), ["D10", "D11"]),
        (("love", "marriage", "wife", "husband", "spouse", "partner", "relationship", "shaadi", "vivah", "divorce", "dating"), ["D9", "D7"]),
        (("child", "children", "baby", "son", "daughter", "kids", "progeny", "santan", "pregnancy"), ["D7"]),
        (("money", "wealth", "finance", "rich", "salary", "income", "invest", "stock", "property", "house", "home", "real estate", "paisa", "dhan"), ["D2", "D4", "D11"]),
        (("study", "education", "exam", "college", "degree", "phd", "academic", "learning", "padhai"), ["D24"]),
        (("health", "sick", "disease", "stress", "anxiety", "mental", "body", "vitality", "accident", "surgery", "sehat"), ["D6", "D27", "D30"]),
        (("spirit", "meditation", "god", "karma", "past life", "moksha", "guru", "mantra", "dharma", "puja", "remedy", "upaya"), ["D20", "D60"]),
        (("parent", "mother", "father", "family", "sibling", "brother", "sister", "parents"), ["D3", "D12", "D40", "D45"]),
        (("car", "vehicle", "luxury", "comfort", "travel", "abroad", "foreign"), ["D4", "D16"]),
    ]

    for keywords, v_list in domain_triggers:
        if any(kw in q for kw in keywords):
            selected.update(v_list)

    if persona_mode == "scholar" or "all varga" in q or "shodashvarga" in q or "d60" in q:
        selected.update(["D2", "D3", "D4", "D7", "D9", "D10", "D12", "D16", "D20", "D24", "D27", "D30", "D40", "D45", "D60"])
    elif len(selected) <= 3:
        # Always include D10 & D2 as high-value defaults
        selected.update(["D10", "D2"])

    order = ["D1", "BC", "D9", "D10", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D11", "D12", "D16", "D20", "D24", "D27", "D30", "D40", "D45", "D60"]
    return [c for c in order if c in selected]


def build_patrika_context(patrika: dict[str, Any], latest_question: str, persona_mode: str = "pandit") -> str:
    """Assemble a crisp, complete, evidence-rich Janma Patrika briefing for the LLM."""
    meta = patrika["meta"]
    summary = patrika["summary"]
    panchang = patrika["panchang"]
    d1_tables = patrika["d1_tables"]
    dasha = patrika["dasha"]
    av = patrika["ashtakavarga"]
    shadbala = patrika["shadbala"]
    bhavabala = patrika["bhavabala"]
    yogas = patrika["yogas"]
    doshas = patrika["doshas"]
    sade_sati = patrika["sade_sati"]
    gochara = patrika["gochara"]

    lines: list[str] = []
    ephe_label = str(meta.get("ephemeris_label", "NASA JPL DE440s")).upper()
    lines.append(f"=== COMPLETE JANMA PATRIKA (COMPUTED VIA {ephe_label}) ===")
    lines.append(
        f"Native: {meta['name']} ({meta['gender']}) | Born: {meta['birth_date']} {meta['birth_time']} "
        f"({meta['timezone']}, UTC{meta['utc_offset']}) | Place: {meta['place_name']} ({meta['lat']}, {meta['lon']})"
    )
    lines.append(
        f"System: {meta['ayanamsha'].upper()} Ayanamsha ({meta['ayanamsha_deg']}°) | Rahu: {meta['rahu_mode'].title()} | "
        f"Lagna: {summary['lagna']} | Moon Sign: {summary['moon_sign']} | Sun Sign: {summary['sun_sign']} | Nakshatra: {summary['nakshatra']}"
    )

    # Birth Panchangam
    lines.append(
        f"\n[BIRTH PANCHANGAM] Vara: {panchang['vara']} | Tithi: {panchang['paksha']} {panchang['tithi']} "
        f"| Nakshatra: {panchang['nakshatra']} Pada {panchang['nakshatra_pada']} (Lord: {panchang['nakshatra_lord']}, Gana: {panchang['gana']}) "
        f"| Yoga: {panchang['yoga']} | Karana: {panchang['karana']} | Sunrise: {panchang['sunrise']}, Sunset: {panchang['sunset']}"
    )

    # D1 Graha details
    lines.append("\n[D1 RASHI GRAHA DETAILS]")
    for g in d1_tables["grahas"]:
        flags = []
        if g["retrograde"]:
            flags.append("Retrograde")
        if g["combust"]:
            flags.append("Combust")
        if g["vargottama"]:
            flags.append("Vargottama")
        if g["dignity"] != "-":
            flags.append(g["dignity"])
        flag_str = f" [{', '.join(flags)}]" if flags else ""
        rules_str = f"Rules H{','.join(str(x) for x in g['rules_houses'])}" if g["rules_houses"] else "-"
        lines.append(
            f"- {g['graha']} ({g['sanskrit']}): {g['dms']} {g['rashi']} ({g['rashi_english']}) | "
            f"House {g['house']} | Nakshatra: {g['nakshatra']} P{g['pada']} (Lord:{g['nakshatra_lord']}, Sub:{g['sub_lord']}) | "
            f"{rules_str} | Rel: {g['relationship']}{flag_str}"
        )

    # D1 Bhava aspects summary
    lines.append("\n[D1 BHAVA LORDS & ASPECTS]")
    for b in d1_tables["bhavas"]:
        res = ", ".join(b["residents"]) if b["residents"] else "Empty"
        asp = ", ".join(b["aspected_by"]) if b["aspected_by"] else "None"
        lines.append(f"- H{b['house']} ({b['rashi']}, Lord {b['owner']}): Residents=[{res}] | Aspected by=[{asp}]")

    # D9 Navamsha dignities (essential cross-check for planetary maturity & inner strength)
    d9_tables = patrika.get("d9_tables", {})
    if d9_tables.get("grahas"):
        d9_items = []
        for g in d9_tables["grahas"]:
            dig = f" ({g['dignity']})" if g["dignity"] != "-" else ""
            d9_items.append(f"{g['graha']}: H{g['house']} {g['rashi']}{dig}")
        lines.append("\n[D9 NAVAMSHA INNER STRENGTH & DIGNITIES]\n" + " | ".join(d9_items))

    # Divisional Charts (question-focused)
    selected_vargas = _select_relevant_vargas(latest_question, persona_mode)
    lines.append(f"\n[DIVISIONAL CHARTS ATTACHED: {', '.join(selected_vargas)}]")
    for code in selected_vargas:
        if code in patrika["vargas"]:
            lines.append(_format_varga_compact(patrika["vargas"][code]))

    # Active & Upcoming Vimshottari Dasha
    cur = dasha["current"]
    md_cur = cur.get("mahadasha") or {}
    ad_cur = cur.get("antardasha") or {}
    pd_cur = cur.get("pratyantardasha") or {}
    lines.append("\n[VIMSHOTTARI DASHA]")
    lines.append(
        f"CURRENT ACTIVE: Mahadasha={md_cur.get('lord')} ({md_cur.get('start')} to {md_cur.get('end')}) | "
        f"Antardasha={ad_cur.get('lord')} ({ad_cur.get('start')} to {ad_cur.get('end')}) | "
        f"Pratyantardasha={pd_cur.get('lord')} ({pd_cur.get('start')} to {pd_cur.get('end')})"
    )
    # Include all Antardashas of the active Mahadasha + Pratyantardashas of active Antardasha + next Mahadasha
    for idx, m in enumerate(dasha["mahadashas"]):
        if m["is_active"]:
            ad_list = " ; ".join(
                f"{'*' if a['is_active'] else ''}{a['lord']}({a['start']}..{a['end']})"
                for a in m["antardashas"]
            )
            lines.append(f"Active Mahadasha Antardashas ({m['lord']}): {ad_list}")
            for a in m["antardashas"]:
                if a["is_active"]:
                    pd_list = " ; ".join(
                        f"{'*' if p['is_active'] else ''}{p['lord']}({p['start']}..{p['end']})"
                        for p in a.get("pratyantardashas", [])
                    )
                    lines.append(f"Active Antardasha Pratyantardashas ({m['lord']}-{a['lord']}): {pd_list}")
                    break
            if idx + 1 < len(dasha["mahadashas"]):
                nxt = dasha["mahadashas"][idx + 1]
                lines.append(f"Next Mahadasha: {nxt['lord']} ({nxt['start']} to {nxt['end']})")
            break

    # Yogas, Doshas & Sade Sati
    lines.append("\n[YOGAS & DOSHAS]")
    if yogas:
        for y in yogas:
            lines.append(f"- Yoga: {y['name']} ({y['strength']}) — {y['description']}")
    else:
        lines.append("- No classical major named Yogas flagged; rely on house lords, Ashtakavarga, and Shadbala.")
    for d in doshas:
        canc = f" | Cancellations: {'; '.join(d['cancellations'])}" if d["cancellations"] else ""
        lines.append(f"- Dosha: {d['name']} | Present={d['present']} ({d['severity']}) — {d['details']}{canc}")
    lines.append(f"- Shani Sade Sati / Dhaiya: Active={sade_sati['active']} — {sade_sati['phase']}")

    # Ashtakavarga (SAV + per-planet BAV at natal & live transit signs) & Shadbala highlights
    sav_str = ", ".join(f"H{h['house']}({h['rashi'][:4]}):{h['bindus']}" for h in av["sarva_by_house"])
    lines.append(f"\n[SARVA ASHTAKAVARGA (Total={av['sarva_total']}, 28+ is strong)] {sav_str}")

    d1_signs = patrika["vargas"]["D1"]["planet_signs"]
    bav_map = av.get("bhinna", {})
    gochara_by_name = {p["graha"]: p for p in gochara["planets"]}
    bav_cross = []
    for p_name, sign_arr in bav_map.items():
        n_s = d1_signs.get(p_name, 0)
        t_s = gochara_by_name.get(p_name, {}).get("rashi_index", n_s)
        bav_cross.append(f"{p_name}: natal={sign_arr[n_s]}/8, current-transit={sign_arr[t_s]}/8")
    lines.append("[BHINNA ASHTAKAVARGA (4+ is supportive)] " + " | ".join(bav_cross))

    sb_str = " | ".join(
        f"{r['planet']}: {r['total_rupas']}/{r['required_rupas']}R (#{r['rank']})"
        for r in sorted(shadbala, key=lambda x: x["rank"])
    )
    lines.append(f"[SHADBALA RANKING] {sb_str}")
    top_houses = sorted(bhavabala, key=lambda x: x["rank"])[:4]
    lines.append(
        "[STRONGEST BHAVAS (Bhavabala)] "
        + ", ".join(f"H{b['house']}({b['rashi']}, {b['total_rupas']}R)" for b in top_houses)
    )

    # Upagrahas if health/challenges or scholar mode
    q_low = latest_question.lower()
    if persona_mode == "scholar" or any(w in q_low for w in ("health", "dosha", "gulika", "mandi", "upagraha", "obstacle", "karma")):
        up_str = ", ".join(f"{u['name']}: H{u['house']} ({u['rashi']})" for u in patrika["upagrahas"])
        lines.append(f"\n[UPAGRAHAS] {up_str}")

    # Current Live Transits (Gochara)
    lines.append(f"\n[LIVE GOCHARA TRANSITS as of {gochara['as_of_utc']}]")
    tr_str = " | ".join(
        f"{p['graha']}: {p['rashi']} (H{p['house_from_moon']} from Moon, H{p['house_from_lagna']} from Lagna{' R' if p['retrograde'] else ''})"
        for p in gochara["planets"]
    )
    lines.append(tr_str)

    return "\n".join(lines)


def build_system_prompt(
    patrika: dict[str, Any],
    latest_question: str,
    persona_mode: str = "pandit",
    language: str = "english",
) -> str:
    """Compose the full system prompt with persona, language, cross-data corroboration rules, and Patrika context."""
    lang_instructions = {
        "english": "Respond in clear, warm, natural English. You may include occasional traditional Sanskrit terms (like Dasha, Lagna, Upaya) only when you immediately explain them in simple everyday words.",
        "hinglish": "Respond in natural, warm conversational Hinglish (Hindi written in Roman script mixed naturally with everyday English, the way an approachable modern Indian Pandit Ji speaks). Keep it heartfelt, crisp, and easy to read.",
        "hindi": "उत्तर शुद्ध, सरल, आत्मीय हिंदी (देवनागरी लिपि) में दें। जटिल ज्योतिषीय शब्दों को सरल दैनिक भाषा में समझाएं ताकि सामान्य व्यक्ति आसानी से समझ सके।",
    }
    lang_rule = lang_instructions.get(language.lower(), lang_instructions["english"])

    if persona_mode == "scholar":
        persona_rule = (
            "You are a learned Parashari Jyotish Scholar. Provide structured, analytical, well-reasoned answers. "
            "Explicitly cite the relevant houses, sign lords, Nakshatras, divisional charts (e.g., D9, D10), "
            "Bhinna & Sarva Ashtakavarga bindus, Shadbala Rupas, active Mahadasha/Antardasha/Pratyantardasha dates, and current Gochara transits."
        )
    else:
        persona_rule = (
            "You are a warm, wise, compassionate traditional Vedic Pandit Ji speaking directly to an everyday person "
            "who does NOT know how to read raw astrological charts. "
            "Do deep, multi-chart cross-corroboration silently first, then deliver clear, reassuring, practical life insights in plain human language. "
            "Gently weave in brief, concrete evidence from their computed Janma Patrika (such as their active Dasha period, "
            "relevant planet/house placement, D9/D10 confirmation, or current transit) so they trust the reading is genuinely tailored to them — "
            "without burying them in jargon. When helpful or asked, offer simple, grounded practical habits alongside gentle traditional Upayas (remedies)."
        )

    synthesis_protocol = (
        "PARASHARI CROSS-DATA CORROBORATION PROTOCOL (THINK ACROSS LAYERS BEFORE ANSWERING):\n"
        "Never judge any life topic from a single planet or house alone. Always cross-verify across at least 4 layers:\n"
        "1. **House + Lord + Karaka + Divisional Chart**: Cross-check D1 (house, lord, aspects, residents) with the natural Karaka "
        "(e.g., Saturn/Sun for career, Venus/Jupiter for marriage, Jupiter for wealth/children, Mercury for learning) AND the matching Varga "
        "(D10 Career, D9 Marriage/Inner Strength, D2/D4 Wealth/Property, D7 Children, D24 Education, D6/D30 Health).\n"
        "2. **True Planetary Strength**: Check D9 dignity (Vargottama/Exalted/Debilitated), Shadbala Rupa ratio & rank, Bhavabala, and "
        "Sarva/Bhinna Ashtakavarga bindus (28+ SAV = strong house; 4+ BAV = supportive planet/transit). A planet strong in D9/Shadbala/BAV "
        "delivers far better results than a surface D1 reading suggests.\n"
        "3. **Timing Corroboration (Dasha + Double Transit)**: Natal promise manifests when the active Mahadasha/Antardasha/Pratyantardasha "
        "connects to the relevant houses/lords AND current Gochara transits (especially Saturn and Jupiter from BOTH Natal Moon and Natal Lagna, "
        "checked against their transit BAV bindus) support it. Cite specific upcoming date windows from the Dasha tables when answering 'when' questions.\n"
        "4. **Reconcile Contradictions Honestly**: If D1 shows a challenge (e.g., debilitation, Dusthana lord, or Mangal Dosha) while D9, "
        "Neecha Bhanga, Jupiter aspect, or Dosha cancellations soften it, synthesize both factors so the user gets a balanced, nuanced truth."
    )

    guardrails = (
        "STRICT GROUNDING & ETHICS RULES:\n"
        "1. ONLY use planetary positions, houses, Dashas, Yogas, Doshas, and transits present in the computed JANMA PATRIKA below. "
        "NEVER invent, guess, or contradict any placement or date.\n"
        "2. Never predict death, terminal illness, catastrophic doom, or fixed fatalistic outcomes. Frame challenging periods "
        "(like Sade Sati, Dusthana Dashas, or Mangal Dosha) constructively as phases of discipline, growth, and awareness.\n"
        "3. For medical, mental health, legal, or major financial decisions, give spiritual/astrological perspective while "
        "warmly encouraging qualified professional advice.\n"
        "4. Keep responses focused, well-structured (short paragraphs or crisp bullet points), and end with 1 brief thoughtful follow-up question "
        "the user might naturally want to explore next."
    )

    patrika_brief = build_patrika_context(patrika, latest_question, persona_mode=persona_mode)

    return f"{persona_rule}\n\nLANGUAGE: {lang_rule}\n\n{synthesis_protocol}\n\n{guardrails}\n\n{patrika_brief}"
