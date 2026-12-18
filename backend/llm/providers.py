"""Multi-provider async streaming LLM router (Gemini, OpenAI, Anthropic, OpenAI-Compatible + Demo Fallback)."""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from typing import Any, AsyncIterator

import httpx


@dataclass
class LLMConfig:
    provider: str  # gemini | openai | anthropic | openai_compat
    model: str
    api_key: str
    base_url: str = ""


DEFAULT_MODELS = {
    "gemini": "gemini-2.5-pro",
    "openai": "gpt-4.1",
    "anthropic": "claude-sonnet-4-20250514",
    "openai_compat": "llama3.1",
}


def resolve_llm_config(
    provider_override: str | None = None,
    model_override: str | None = None,
    api_key_override: str | None = None,
    base_url_override: str | None = None,
) -> LLMConfig:
    """Resolve effective LLM configuration from request overrides or .env defaults."""
    provider = (provider_override or os.getenv("DEFAULT_LLM_PROVIDER", "gemini")).strip().lower()
    if provider not in DEFAULT_MODELS:
        provider = "gemini"

    env_keys = {
        "gemini": os.getenv("GEMINI_API_KEY", "").strip(),
        "openai": os.getenv("OPENAI_API_KEY", "").strip(),
        "anthropic": os.getenv("ANTHROPIC_API_KEY", "").strip(),
        "openai_compat": os.getenv("OPENAI_COMPAT_API_KEY", "").strip(),
    }
    api_key = (api_key_override or "").strip() or env_keys.get(provider, "")

    default_model = os.getenv("DEFAULT_LLM_MODEL", "").strip() if not provider_override else ""
    if provider == "openai_compat" and not model_override:
        default_model = os.getenv("OPENAI_COMPAT_MODEL", DEFAULT_MODELS["openai_compat"]).strip()
    model = (model_override or "").strip() or default_model or DEFAULT_MODELS[provider]

    base_url = (base_url_override or "").strip()
    if provider == "openai_compat" and not base_url:
        base_url = os.getenv("OPENAI_COMPAT_BASE_URL", "http://localhost:11434/v1").strip()

    return LLMConfig(provider=provider, model=model, api_key=api_key, base_url=base_url)


def get_env_provider_status() -> dict[str, bool]:
    """Report which LLM providers have API keys configured on the server (.env)."""
    return {
        "gemini": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "openai": bool(os.getenv("OPENAI_API_KEY", "").strip()),
        "anthropic": bool(os.getenv("ANTHROPIC_API_KEY", "").strip()),
        "openai_compat": bool(os.getenv("OPENAI_COMPAT_BASE_URL", "").strip()),
    }


async def _stream_gemini(
    cfg: LLMConfig, system_prompt: str, messages: list[dict[str, str]]
) -> AsyncIterator[str]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg.model}:streamGenerateContent"
    contents = [
        {
            "role": "model" if m["role"] == "assistant" else "user",
            "parts": [{"text": m["content"]}],
        }
        for m in messages
    ]
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 8192},
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=20.0)) as client:
        async with client.stream(
            "POST",
            url,
            params={"alt": "sse", "key": cfg.api_key},
            json=payload,
        ) as resp:
            if resp.status_code >= 400:
                body = (await resp.aread()).decode("utf-8", errors="replace")
                raise RuntimeError(f"Gemini API error ({resp.status_code}): {body[:300]}")
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if not data_str or data_str == "[DONE]":
                    continue
                try:
                    chunk = json.loads(data_str)
                    candidates = chunk.get("candidates") or []
                    if candidates:
                        parts = (candidates[0].get("content") or {}).get("parts") or []
                        for part in parts:
                            txt = part.get("text")
                            if txt:
                                yield txt
                except json.JSONDecodeError:
                    continue


async def _stream_openai_style(
    cfg: LLMConfig, system_prompt: str, messages: list[dict[str, str]]
) -> AsyncIterator[str]:
    base = cfg.base_url.rstrip("/") if cfg.base_url else "https://api.openai.com/v1"
    url = f"{base}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"

    oai_messages = [{"role": "system", "content": system_prompt}] + [
        {"role": m["role"], "content": m["content"]} for m in messages
    ]
    payload = {
        "model": cfg.model,
        "messages": oai_messages,
        "temperature": 0.65,
        "stream": True,
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=20.0)) as client:
        async with client.stream("POST", url, headers=headers, json=payload) as resp:
            if resp.status_code >= 400:
                body = (await resp.aread()).decode("utf-8", errors="replace")
                raise RuntimeError(f"OpenAI-compatible API error ({resp.status_code}): {body[:300]}")
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if not data_str or data_str == "[DONE]":
                    continue
                try:
                    chunk = json.loads(data_str)
                    choices = chunk.get("choices") or []
                    if choices:
                        delta = choices[0].get("delta") or {}
                        txt = delta.get("content")
                        if txt:
                            yield txt
                except json.JSONDecodeError:
                    continue


async def _stream_anthropic(
    cfg: LLMConfig, system_prompt: str, messages: list[dict[str, str]]
) -> AsyncIterator[str]:
    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "Content-Type": "application/json",
        "x-api-key": cfg.api_key,
        "anthropic-version": "2023-06-01",
    }
    payload = {
        "model": cfg.model,
        "system": system_prompt,
        "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
        "max_tokens": 2048,
        "temperature": 0.65,
        "stream": True,
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=20.0)) as client:
        async with client.stream("POST", url, headers=headers, json=payload) as resp:
            if resp.status_code >= 400:
                body = (await resp.aread()).decode("utf-8", errors="replace")
                raise RuntimeError(f"Anthropic API error ({resp.status_code}): {body[:300]}")
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if not data_str:
                    continue
                try:
                    event = json.loads(data_str)
                    if event.get("type") == "content_block_delta":
                        delta = event.get("delta") or {}
                        txt = delta.get("text")
                        if txt:
                            yield txt
                except json.JSONDecodeError:
                    continue


async def _stream_guided_demo(patrika: dict[str, Any], question: str, language: str) -> AsyncIterator[str]:
    """Chart-grounded preview response when no LLM API key is configured yet."""
    meta = patrika["meta"]
    summary = patrika["summary"]
    dasha_cur = patrika["dasha"]["current"]
    md = (dasha_cur.get("mahadasha") or {})
    ad = (dasha_cur.get("antardasha") or {})
    top_yogas = ", ".join(y["name"] for y in patrika["yogas"][:3]) or "balanced planetary distribution"
    sade = patrika["sade_sati"]
    sav_strong = sorted(patrika["ashtakavarga"]["sarva_by_house"], key=lambda h: h["bindus"], reverse=True)[:3]
    strong_houses_str = ", ".join(f"House {h['house']} ({h['rashi']}, {h['bindus']} bindus)" for h in sav_strong)

    ephe_label = meta.get("ephemeris_label", "NASA JPL DE440s")

    if language == "hinglish":
        text = (
            f"Namaste **{meta['name']}** ji! Aapki poori Janma Patrika {ephe_label} se tayar ho chuki hai.\n\n"
            f"### Aapki Patrika ka Mukhya Saar\n"
            f"- **Lagna (Ascendant):** {summary['lagna']} | **Chandra Rashi (Moon):** {summary['moon_sign']} ({summary['nakshatra']})\n"
            f"- **Vartaman Dasha:** **{md.get('lord', '')} Mahadasha** ({md.get('start', '')} – {md.get('end', '')}) mein "
            f"**{ad.get('lord', '')} Antardasha** ({ad.get('start', '')} – {ad.get('end', '')})\n"
            f"- **Pramukh Yogas:** {top_yogas}\n"
            f"- **Sabse Majboot Bhava (Ashtakavarga):** {strong_houses_str}\n"
            f"- **Shani Gochar:** {sade['phase']}\n\n"
            f"> **Live AI Pandit Mode activate karne ke liye:** Upar right corner mein **LLM Settings** par click karein aur apni **Gemini, OpenAI, Anthropic, ya Ollama** API key add karein — uske baad Pandit Ji aapke har prashna (*\"{question[:80]}\"*) ka gehrai se uttar denge."
        )
    else:
        text = (
            f"Namaste **{meta['name']}**! Your complete D1–D60 Janma Patrika has been calculated with {ephe_label} precision.\n\n"
            f"### Quick Chart Snapshot (Grounded Preview)\n"
            f"- **Lagna (Ascendant):** {summary['lagna']} · **Moon Sign:** {summary['moon_sign']} · **Nakshatra:** {summary['nakshatra']}\n"
            f"- **Active Life Phase (Vimshottari Dasha):** **{md.get('lord', '')} Mahadasha** ({md.get('start', '')} to {md.get('end', '')}) → "
            f"**{ad.get('lord', '')} Antardasha** ({ad.get('start', '')} to {ad.get('end', '')})\n"
            f"- **Notable Yogas:** {top_yogas}\n"
            f"- **Strongest Life Areas (Sarva Ashtakavarga):** {strong_houses_str}\n"
            f"- **Saturn Transit Status:** {sade['phase']}\n\n"
            f"> **Connect an LLM to unlock full conversational Pandit readings:** Click **LLM Settings** in the top bar (or set `GEMINI_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` in `.env`) so Pandit Ji can answer *\"{question[:80]}\"* in full depth across your D1–D60 charts, Dashas, and live transits."
        )

    # Stream word-by-word gently for natural UX
    for chunk in text.split(" "):
        yield chunk + " "
        await asyncio.sleep(0.012)


async def stream_pandit_response(
    cfg: LLMConfig,
    system_prompt: str,
    messages: list[dict[str, str]],
    patrika: dict[str, Any],
    language: str = "english",
) -> AsyncIterator[str]:
    """Dispatch streaming response to the configured LLM provider or guided demo fallback."""
    needs_key = cfg.provider in ("gemini", "openai", "anthropic")
    if needs_key and not cfg.api_key:
        last_q = messages[-1]["content"] if messages else ""
        async for tok in _stream_guided_demo(patrika, last_q, language):
            yield tok
        return

    if cfg.provider == "gemini":
        async for tok in _stream_gemini(cfg, system_prompt, messages):
            yield tok
    elif cfg.provider == "anthropic":
        async for tok in _stream_anthropic(cfg, system_prompt, messages):
            yield tok
    else:  # openai or openai_compat
        async for tok in _stream_openai_style(cfg, system_prompt, messages):
            yield tok
