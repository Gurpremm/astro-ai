"""Hardened FastAPI entrypoint: modular routers, CORS allowlist, security headers, SEO/OG injector."""

from __future__ import annotations

import html
import json
import re
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

_ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT_DIR / ".env")

from backend.config import get_settings  # noqa: E402
from backend.db import init_db  # noqa: E402
from backend.geo.cities import get_city_by_slug, list_flagship_cities  # noqa: E402
from backend.geo.resolver import get_places_count  # noqa: E402
from backend.routers import (  # noqa: E402
    analytics,
    auth,
    billing,
    daily,
    manglik,
    panchang,
    patrika_legacy,
)

init_db()
_settings = get_settings()


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.environment != "test":
        threading.Thread(
            target=panchang.warm_flagship_cities_cache,
            name="panchang-warmup",
            daemon=True,
        ).start()
    yield


app = FastAPI(title=f"{_settings.brand_name} API", version="2.0.0", lifespan=_lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "X-Requested-With"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    settings = get_settings()
    if settings.is_production or request.url.scheme == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


# Register modular API routers (POST /api/llm/save-server-key permanently removed)
app.include_router(panchang.router)
app.include_router(daily.router)
app.include_router(manglik.router)
app.include_router(auth.router)
app.include_router(billing.router)
app.include_router(analytics.router)
if _settings.enable_legacy_patrika_api:
    app.include_router(patrika_legacy.router)


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    settings = get_settings()
    return {
        "status": "ok",
        "brand_name": settings.brand_name,
        "domain": settings.domain,
        "environment": settings.environment,
        "ephemeris_backend": settings.ephemeris_backend,
        "ephemeris_credit": settings.ephemeris_credit,
        "places_indexed": get_places_count(),
    }


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots_txt() -> PlainTextResponse:
    settings = get_settings()
    base = settings.app_base_url.rstrip("/")
    body = "\n".join(
        [
            "User-agent: *",
            "Allow: /",
            "Disallow: /api/",
            "Disallow: /checkout/",
            f"Sitemap: {base}/sitemap.xml",
            "",
        ]
    )
    return PlainTextResponse(body, media_type="text/plain; charset=utf-8")


@app.get("/sitemap.xml")
def sitemap_xml() -> Response:
    settings = get_settings()
    base = settings.app_base_url.rstrip("/")
    urls = [
        f"{base}/",
        f"{base}/daily",
        f"{base}/manglik",
        f"{base}/privacy",
        f"{base}/terms",
        f"{base}/refunds",
        f"{base}/methodology",
    ]
    festival_slugs_2027 = [
        "makar-sankranti",
        "pausha-putrada-ekadashi",
        "vasant-panchami",
        "maha-shivaratri",
        "holi",
        "ram-navami",
        "diwali",
    ]
    for city in list_flagship_cities(include_reference=False):
        slug = city["slug"]
        urls.append(f"{base}/panchang/{slug}")
        urls.append(f"{base}/vaikuntha-ekadashi/2026/{slug}")
        for fest in festival_slugs_2027:
            urls.append(f"{base}/{fest}/2027/{slug}")

    items_xml = "\n".join(f"  <url><loc>{html.escape(u)}</loc></url>" for u in urls)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{items_xml}\n"
        "</urlset>\n"
    )
    return Response(content=xml, media_type="application/xml; charset=utf-8")


def _city_today_iso(city_obj: dict[str, Any] | None) -> str:
    tz_name = city_obj["timezone"] if city_obj else "America/Los_Angeles"
    return datetime.now(ZoneInfo(tz_name)).date().isoformat()


def _build_route_seo(clean_path: str) -> dict[str, Any]:
    settings = get_settings()
    brand = settings.brand_name
    base = settings.app_base_url.rstrip("/")
    canonical = f"{base}/{clean_path}" if clean_path else f"{base}/"
    og_image = f"{base}/api/panchang/bay-area/card.png?date={_city_today_iso(None)}"
    title = f"{brand} — Daily Vedic Panchang, Family Timing & Manglik Second Opinion"
    desc = (
        "Clean, ad-free local sunrise Panchang, 5-profile Family Daily Timing, and classical "
        "Manglik Dosha cancellation checks computed from public-domain JPL DE440s ephemeris data."
    )
    ld_json: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": brand,
        "url": base,
        "description": desc,
    }

    parts = [p for p in clean_path.split("/") if p]
    if len(parts) >= 2 and parts[0] == "panchang":
        city_obj = get_city_by_slug(parts[1])
        city_name = city_obj["name"] if city_obj else parts[1].replace("-", " ").title()
        city_slug = city_obj["slug"] if city_obj else parts[1]
        title = f"{city_name} Today's Panchang, Tithi & Rahu Kaal | {brand}"
        desc = (
            f"{city_name} daily Panchang: local sunrise timings, "
            "Rahu Kaal, Ekadashi, and festival dates."
        )
        og_image = f"{base}/api/panchang/{city_slug}/card.png?date={_city_today_iso(city_obj)}"
        ld_json = {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": title,
            "url": canonical,
            "description": desc,
        }
    elif len(parts) >= 3 and parts[1].isdigit():
        fest_slug, year_str, city_raw = parts[0], parts[1], parts[2]
        city_obj = get_city_by_slug(city_raw)
        city_name = city_obj["name"] if city_obj else city_raw.replace("-", " ").title()
        city_slug = city_obj["slug"] if city_obj else city_raw
        fest_title = fest_slug.replace("-", " ").title()
        title = f"{fest_title} {year_str} Date in {city_name} (Local vs India) | {brand}"
        desc = (
            f"Verify the exact {year_str} sunrise observance date for {fest_title} in {city_name}, "
            "including Smartha/Vaishnava timing and India IST date differences."
        )
        if city_obj and 2025 <= int(year_str) <= 2030:
            from urllib.parse import quote as _url_quote

            og_image = f"{base}/api/festivals/{int(year_str)}/{city_slug}/{_url_quote(fest_slug, safe='')}/card.png"
        else:
            og_image = f"{base}/api/panchang/{city_slug}/card.png?date={_city_today_iso(city_obj)}"
        ld_json = {
            "@context": "https://schema.org",
            "@type": "Event",
            "name": f"{fest_title} ({year_str}) — {city_name}",
            "description": desc,
            "url": canonical,
        }
    elif clean_path == "daily":
        title = f"Family Daily Timing (Green / Amber / Red) | {brand}"
        desc = (
            "Compare up to 5 family birth charts side-by-side: Tarabala, Chandrashtama caution alerts, "
            "Golden Hours, Rahu Kaal, and lunar birthdays."
        )
    elif clean_path == "manglik":
        title = f"Free Manglik Dosha & Cancellation Second Opinion | {brand}"
        desc = (
            "Instant Lagna, Moon, and Venus Mangal Dosha evaluation with 9 cited classical cancellation rules "
            "and zero fear-mongering."
        )

    return {
        "title": title,
        "description": desc,
        "canonical": canonical,
        "og_image": og_image,
        "ld_json": ld_json,
    }


def _inject_meta_into_html(raw_html: str, seo: dict[str, Any]) -> str:
    safe_title = html.escape(seo["title"])
    safe_desc = html.escape(seo["description"], quote=True)
    safe_canon = html.escape(seo["canonical"], quote=True)
    safe_img = html.escape(seo["og_image"], quote=True)
    safe_ld = json.dumps(seo["ld_json"]).replace("<", "\\u003c").replace(">", "\\u003e")

    meta_block = "\n".join(
        [
            f'<meta name="description" content="{safe_desc}" />',
            f'<link rel="canonical" href="{safe_canon}" />',
            '<meta property="og:type" content="website" />',
            f'<meta property="og:title" content="{safe_title}" />',
            f'<meta property="og:description" content="{safe_desc}" />',
            f'<meta property="og:url" content="{safe_canon}" />',
            f'<meta property="og:image" content="{safe_img}" />',
            '<meta property="og:image:width" content="1080" />',
            '<meta property="og:image:height" content="1350" />',
            '<meta name="twitter:card" content="summary_large_image" />',
            f'<meta name="twitter:title" content="{safe_title}" />',
            f'<meta name="twitter:description" content="{safe_desc}" />',
            f'<meta name="twitter:image" content="{safe_img}" />',
            f'<script type="application/ld+json">{safe_ld}</script>',
        ]
    )

    cleaned = re.sub(
        r'<meta\b[^>]*(?:name=["\'](?:description|twitter:[^"\']+)["\']|property=["\']og:[^"\']+["\'])[^>]*>\s*',
        "",
        raw_html,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r'<link\b[^>]*rel=["\']canonical["\'][^>]*>\s*',
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r'<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>.*?</script>\s*',
        "",
        cleaned,
        flags=re.IGNORECASE | re.DOTALL,
    )

    updated = re.sub(r"<title>.*?</title>", f"<title>{safe_title}</title>", cleaned, count=1, flags=re.DOTALL)
    if updated == cleaned:
        meta_block = f"<title>{safe_title}</title>\n{meta_block}"
    if "</head>" in updated:
        return updated.replace("</head>", f"{meta_block}\n</head>", 1)
    return f"<!doctype html><html><head><meta charset='utf-8'>{meta_block}</head><body>{updated}</body></html>"


# ---------------- Static Frontend Serving ----------------

_FRONTEND_DIST = _ROOT_DIR / "frontend" / "dist"
if (_FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(_FRONTEND_DIST / "assets")), name="assets")


@app.api_route(
    "/api/{rest:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"],
    include_in_schema=False,
)
def api_not_found(rest: str) -> Response:
    raise HTTPException(status_code=404, detail="API endpoint not found")


@app.api_route("/{full_path:path}", methods=["GET", "HEAD"])
def serve_spa(full_path: str) -> HTMLResponse:
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found")

    clean_path = full_path.strip("/")
    seo = _build_route_seo(clean_path)
    index_file = _FRONTEND_DIST / "index.html"
    if index_file.is_file():
        raw_html = index_file.read_text(encoding="utf-8")
        return HTMLResponse(_inject_meta_into_html(raw_html, seo))

    settings = get_settings()
    fallback_html = (
        "<!doctype html><html><head>"
        "<meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{html.escape(settings.brand_name)}</title>"
        "</head><body>"
        f"<main><h1>{html.escape(seo['title'])}</h1>"
        f"<p>{html.escape(seo['description'])}</p>"
        f"<p>{html.escape(settings.ephemeris_credit)}</p></main>"
        "</body></html>"
    )
    return HTMLResponse(_inject_meta_into_html(fallback_html, seo))
