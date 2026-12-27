"""Prompt-injection-safe chart-to-prose LLM explainer with DB cache and daily spend guard."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import AICache

ENGINE_VERSION = "v1"

ALLOWED_DAILY_FACT_KEYS = {
    "date",
    "city",
    "status",
    "natal_moon_sign",
    "natal_nakshatra",
    "transit_moon_sign",
    "transit_nakshatra",
    "moon_house",
    "tara_name",
    "tara_quality",
    "chandrashtama",
    "golden_window",
    "rahu_kaal",
    "vara_lord",
}

ALLOWED_LANGS = {"english", "hindi", "punjabi"}


def _clean_prim(v: Any, max_len: int = 80) -> Any:
    if isinstance(v, (bool, int, float)):
        return v
    text = re.sub(r"[\x00-\x1f\r\n`<>]", " ", str(v or "")).strip()
    return text[:max_len]


def sanitize_daily_facts(facts: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k in sorted(ALLOWED_DAILY_FACT_KEYS):
        if k in facts and facts[k] is not None:
            out[k] = _clean_prim(facts[k])
    return out


def sanitize_manglik_facts(
    analysis: dict[str, Any], partner_comparison: dict[str, Any] | None = None
) -> dict[str, Any]:
    placements = analysis.get("placements") or {}
    d9 = analysis.get("d9_context") or {}
    dasha = analysis.get("dasha_context") or {}
    rules = [
        {
            "rule_id": _clean_prim(r.get("rule_id"), 40),
            "title": _clean_prim(r.get("title"), 100),
            "citation": _clean_prim(r.get("citation"), 80),
        }
        for r in (analysis.get("cancellation_rules") or [])
        if r.get("triggered")
    ]
    payload: dict[str, Any] = {
        "present": bool(analysis.get("present")),
        "severity": _clean_prim(analysis.get("severity"), 32),
        "mars_sign": _clean_prim(placements.get("mars_sign"), 40),
        "mars_house_from_lagna": placements.get("mars_house_from_lagna"),
        "mars_house_from_moon": placements.get("mars_house_from_moon"),
        "mars_house_from_venus": placements.get("mars_house_from_venus"),
        "mars_dignity": _clean_prim(placements.get("mars_dignity"), 32),
        "jupiter_aspects_mars": bool(placements.get("jupiter_aspects_mars")),
        "triggered_cancellations": rules[:6],
        "regional_note": _clean_prim(analysis.get("regional_note"), 200),
        "d9_mars_vargottama": bool(d9.get("mars_vargottama")),
        "d9_mars_dignity": _clean_prim(d9.get("mars_dignity"), 32),
        "dasha_summary": _clean_prim(dasha.get("summary"), 40),
    }
    if partner_comparison:
        payload["partner_comparison"] = {
            "status": _clean_prim(partner_comparison.get("status"), 64),
            "balanced": bool(partner_comparison.get("balanced")),
        }
    return payload


def _make_cache_key(kind: str, body: dict[str, Any], lang: str, live_mode: bool) -> str:
    canonical = json.dumps(
        {
            "kind": kind,
            "engine_version": ENGINE_VERSION,
            "lang": lang,
            "live_mode": live_mode,
            "facts": body,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _today_llm_spend_usd(db: Session) -> float:
    now_utc = datetime.now(timezone.utc)
    midnight = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    total = (
        db.query(func.coalesce(func.sum(AICache.estimated_cost_usd), 0.0))
        .filter(AICache.created_at >= midnight)
        .scalar()
    )
    return float(total or 0.0)


async def _call_openai(model: str, api_key: str, system_prompt: str, user_prompt: str, max_tokens: int) -> str:
    url = "https://api.openai.com/v1/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.4,
        "max_tokens": max_tokens,
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return str(data["choices"][0]["message"]["content"]).strip()


async def _call_gemini(model: str, api_key: str, system_prompt: str, user_prompt: str, max_tokens: int) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": max_tokens},
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(url, params={"key": api_key}, json=payload)
        resp.raise_for_status()
        data = resp.json()
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(str(p.get("text", "")) for p in parts).strip()


def _provider_and_key() -> tuple[str, str, str]:
    settings = get_settings()
    if settings.llm_provider == "gemini" and settings.gemini_api_key:
        return "gemini", settings.gemini_model, settings.gemini_api_key
    if settings.llm_provider == "openai" and settings.openai_api_key:
        return "openai", settings.openai_model, settings.openai_api_key
    if settings.openai_api_key:
        return "openai", settings.openai_model, settings.openai_api_key
    if settings.gemini_api_key:
        return "gemini", settings.gemini_model, settings.gemini_api_key
    return "deterministic", "rule-engine-v1", ""


async def explain_daily_timing(
    db: Session,
    facts: dict[str, Any],
    default_explanation: str,
    lang: str = "english",
) -> dict[str, Any]:
    """Generate or fetch cached 2-sentence timing explanation strictly grounded in deterministic facts."""
    clean_lang = lang if lang in ALLOWED_LANGS else "english"
    clean_facts = sanitize_daily_facts(facts)
    date_iso = str(clean_facts.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d"))

    provider, model, api_key = _provider_and_key()
    settings = get_settings()
    under_cap = _today_llm_spend_usd(db) < settings.daily_llm_spend_cap_usd
    live_mode = bool(api_key and under_cap)

    cache_key = _make_cache_key("daily_explain", clean_facts, clean_lang, live_mode=live_mode)
    hit = db.query(AICache).filter(AICache.cache_key == cache_key).first()
    if hit:
        return {
            "explanation": hit.content_text,
            "source": "deterministic" if hit.provider == "deterministic" else "llm",
            "cached": True,
            "provider": hit.provider,
            "model": hit.model,
        }

    text = _clean_prim(default_explanation, 600)
    used_provider = "deterministic"
    used_model = "rule-engine-v1"
    est_cost = 0.0

    if live_mode:
        sys_prompt = (
            "You are a calm, practical Vedic timing assistant writing 2 concise sentences for busy professionals. "
            "Use ONLY the structured astronomical JSON facts provided. "
            "Never suggest gemstones, pujas, rituals, remedies, or fear-mongering. "
            "Mention the specific local window times exactly as provided. Plain English text only."
        )
        user_prompt = json.dumps({"language": clean_lang, "timing_facts": clean_facts}, separators=(",", ":"))
        try:
            if provider == "openai":
                llm_text = await _call_openai(model, api_key, sys_prompt, user_prompt, max_tokens=180)
            else:
                llm_text = await _call_gemini(model, api_key, sys_prompt, user_prompt, max_tokens=180)
            if llm_text:
                text = llm_text[:800]
                used_provider = provider
                used_model = model
                est_cost = 0.0006
        except Exception:
            # Graceful deterministic fallback on transient API failure
            pass

    entry = AICache(
        cache_key=cache_key,
        kind="daily_explain",
        date_iso=date_iso,
        provider=used_provider,
        model=used_model,
        content_text=text,
        estimated_cost_usd=est_cost,
    )
    db.add(entry)
    db.commit()

    return {
        "explanation": text,
        "source": "deterministic" if used_provider == "deterministic" else "llm",
        "cached": False,
        "provider": used_provider,
        "model": used_model,
    }


def _deterministic_manglik_sections(
    analysis: dict[str, Any], partner_comparison: dict[str, Any] | None
) -> dict[str, str]:
    severity = analysis.get("severity", "None")
    triggered_rules = [r for r in (analysis.get("cancellation_rules") or []) if r.get("triggered")]
    placements = analysis.get("placements") or {}
    d9 = analysis.get("d9_context") or {}
    dasha = analysis.get("dasha_context") or {}

    if not analysis.get("present"):
        exec_sum = (
            f"Mars sits in House {placements.get('mars_house_from_lagna')} from Lagna and "
            f"House {placements.get('mars_house_from_moon')} from Moon. Neither Lagna nor Chandra "
            "triggers classical Mangal Dosha, so this chart carries a clear baseline."
        )
    elif severity == "Cancelled / Mild" and triggered_rules:
        exec_sum = (
            f"Although Mars occupies a classic Mangal house ({analysis.get('details', '')}), "
            f"{len(triggered_rules)} classical exemption rule(s) actively soften the placement. "
            "Traditional texts treat this chart as cancelled/mild rather than a marriage obstacle."
        )
    elif severity in ("Cancelled / Mild", "Mild (Moon-2nd Only)"):
        exec_sum = (
            f"Mars is clear from Lagna and falls only in a mild Chandra position ({analysis.get('details', '')}). "
            "Most traditional lineages treat a Lagna-clear, 2nd-from-Moon placement as mild rather than active Kuja Dosha."
        )
    else:
        exec_sum = (
            f"This chart shows an uncancelled {severity} Mangal placement ({analysis.get('details', '')}). "
            "Balanced compatibility evaluation focuses on overall Navamsha (D9) stability, partner planetary balance, and active Dasha timing."
        )

    d9_txt = (
        f"In the Navamsha (D9) chart, Mars is in {d9.get('mars_sign', '—')} "
        f"({'Vargottama — extra resilience' if d9.get('mars_vargottama') else 'non-Vargottama'}, "
        f"dignity: {d9.get('mars_dignity', '-')}). Active Vimshottari period is {dasha.get('summary', 'current cycle')}."
    )
    if partner_comparison:
        d9_txt += f" Partner check: {partner_comparison.get('summary', '')}"

    return {
        "executive_summary": exec_sum,
        "classical_context": analysis.get("regional_note") or analysis.get("guidance", ""),
        "d9_dasha_synthesis": d9_txt,
    }


async def generate_manglik_narrative(
    db: Session,
    analysis: dict[str, Any],
    partner_comparison: dict[str, Any] | None = None,
    lang: str = "english",
) -> dict[str, str]:
    """Generate cached calm Second Opinion PDF narrative sections strictly from structured facts."""
    clean_lang = lang if lang in ALLOWED_LANGS else "english"
    clean_facts = sanitize_manglik_facts(analysis, partner_comparison)
    date_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    provider, model, api_key = _provider_and_key()
    settings = get_settings()
    live_mode = bool(api_key and (_today_llm_spend_usd(db) < settings.daily_llm_spend_cap_usd))

    cache_key = _make_cache_key("manglik_narrative", clean_facts, clean_lang, live_mode=live_mode)
    hit = db.query(AICache).filter(AICache.cache_key == cache_key).first()
    if hit:
        try:
            parsed = json.loads(hit.content_text)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    sections = _deterministic_manglik_sections(analysis, partner_comparison)
    used_provider = "deterministic"
    used_model = "rule-engine-v1"
    est_cost = 0.0

    if live_mode:
        sys_prompt = (
            "You are an objective, reassuring classical Jyotish scholar writing prose for a Second Opinion report. "
            "Use ONLY the structured astronomical JSON facts provided. Never invent houses or rules. "
            "NEVER recommend gemstones, pujas, kumbh vivah, or fear-based remedies. "
            'Return strict JSON with keys "executive_summary", "classical_context", "d9_dasha_synthesis" (each 2-3 clear sentences).'
        )
        user_prompt = json.dumps({"language": clean_lang, "manglik_facts": clean_facts}, separators=(",", ":"))
        try:
            if provider == "openai":
                raw = await _call_openai(model, api_key, sys_prompt, user_prompt, max_tokens=500)
            else:
                raw = await _call_gemini(model, api_key, sys_prompt, user_prompt, max_tokens=500)
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                if all(k in parsed and isinstance(parsed[k], str) for k in ("executive_summary", "classical_context", "d9_dasha_synthesis")):
                    sections = {
                        k: _clean_prim(parsed[k], 1000)
                        for k in ("executive_summary", "classical_context", "d9_dasha_synthesis")
                    }
                    used_provider = provider
                    used_model = model
                    est_cost = 0.0018
        except Exception:
            pass

    entry = AICache(
        cache_key=cache_key,
        kind="manglik_narrative",
        date_iso=date_iso,
        provider=used_provider,
        model=used_model,
        content_text=json.dumps(sections),
        estimated_cost_usd=est_cost,
    )
    db.add(entry)
    db.commit()
    return sections
