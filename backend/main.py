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
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

_ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT_DIR / ".env")

from backend.config import get_settings  # noqa: E402
from backend.db import init_db  # noqa: E402
from backend.geo.cities import get_city_by_slug, list_flagship_cities  # noqa: E402
from backend.geo.resolver import get_places_count  # noqa: E402
from backend.jyotish.festivals import (  # noqa: E402
    find_festival_by_slug,
    resolve_canonical_festival_slug,
)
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


@app.api_route("/robots.txt", methods=["GET", "HEAD"], response_class=PlainTextResponse)
def robots_txt() -> PlainTextResponse:
    settings = get_settings()
    base = settings.app_base_url.rstrip("/")
    body = "\n".join(
        [
            "User-agent: *",
            "Allow: /",
            "Allow: /api/festivals/*/card.png",
            "Allow: /api/panchang/*/card.png",
            "Disallow: /api/",
            "Disallow: /checkout/",
            f"Sitemap: {base}/sitemap.xml",
            "",
        ]
    )
    return PlainTextResponse(
        body,
        media_type="text/plain; charset=utf-8",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.api_route("/sitemap.xml", methods=["GET", "HEAD"])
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
        "saphala-ekadashi",
        "makar-sankranti",
        "pausha-putrada-ekadashi",
        "vasant-panchami",
        "maha-shivaratri",
        "holi",
        "ugadi",
        "ram-navami",
        "akshaya-tritiya",
        "nirjala-ekadashi",
        "raksha-bandhan",
        "janmashtami",
        "ganesh-chaturthi",
        "sharad-navratri",
        "dussehra",
        "diwali",
        "vaikuntha-ekadashi",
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
    return Response(
        content=xml,
        media_type="application/xml; charset=utf-8",
        headers={"Cache-Control": "public, max-age=3600"},
    )


def _city_today_iso(city_obj: dict[str, Any] | None) -> str:
    tz_name = city_obj["timezone"] if city_obj else "America/Los_Angeles"
    return datetime.now(ZoneInfo(tz_name)).date().isoformat()


def _not_found_seo(brand: str, default_og_image: str) -> dict[str, Any]:
    return {
        "status_code": 404,
        "robots": "noindex, nofollow",
        "title": f"Page Not Found | {brand}",
        "description": f"The requested page could not be found on {brand}.",
        "canonical": None,
        "og_image": default_og_image,
        "ld_json": None,
    }


def _build_route_seo(clean_path: str) -> dict[str, Any]:
    settings = get_settings()
    brand = settings.brand_name
    base = settings.app_base_url.rstrip("/")
    default_og_image = f"{base}/api/panchang/bay-area/card.png?date={_city_today_iso(None)}"
    default_desc = (
        "Clean, ad-free local sunrise Panchang, 5-profile Family Daily Timing, and classical "
        "Manglik Dosha cancellation checks computed from public-domain JPL DE440s ephemeris data."
    )
    website_ref = {"@type": "WebSite", "name": brand, "url": f"{base}/"}

    if clean_path == "":
        title = f"{brand} — Daily Vedic Panchang, Family Timing & Manglik Second Opinion"
        return {
            "status_code": 200,
            "robots": "",
            "title": title,
            "description": default_desc,
            "canonical": f"{base}/",
            "og_image": default_og_image,
            "ld_json": {
                "@context": "https://schema.org",
                "@type": "WebSite",
                "name": brand,
                "url": f"{base}/",
                "description": default_desc,
            },
        }

    static_pages: dict[str, tuple[str, str]] = {
        "daily": (
            f"Family Daily Timing (Green / Amber / Red) | {brand}",
            "Compare up to 5 family birth charts side-by-side: Tarabala, Chandrashtama caution alerts, "
            "Golden Hours, Rahu Kaal, and lunar birthdays.",
        ),
        "manglik": (
            f"Free Manglik Dosha & Cancellation Second Opinion | {brand}",
            "Instant Lagna, Moon, and Venus Mangal Dosha evaluation with 9 cited classical cancellation rules "
            "and zero fear-mongering.",
        ),
        "privacy": (
            f"Privacy Policy | {brand}",
            f"How {brand} handles birth data, optional account sign-in, and zero-ad privacy practices.",
        ),
        "terms": (
            f"Terms of Service | {brand}",
            f"Terms of service for using {brand} daily Panchang, festival calendars, and astrology reports.",
        ),
        "refunds": (
            f"30-Day Refund Policy | {brand}",
            f"Our straightforward 30-day refund policy for {brand} paid plans and reports.",
        ),
        "methodology": (
            f"Calculation Methodology | {brand}",
            f"How {brand} calculates local sunrise Panchang, festival dates, Parana windows, and classical Manglik checks.",
        ),
    }

    if clean_path in static_pages:
        title, desc = static_pages[clean_path]
        canonical = f"{base}/{clean_path}"
        return {
            "status_code": 200,
            "robots": "",
            "title": title,
            "description": desc,
            "canonical": canonical,
            "og_image": default_og_image,
            "ld_json": {
                "@context": "https://schema.org",
                "@type": "WebPage",
                "name": title,
                "url": canonical,
                "description": desc,
                "isPartOf": website_ref,
            },
        }

    if clean_path == "checkout/success":
        return {
            "status_code": 200,
            "robots": "noindex, nofollow",
            "title": f"Order Confirmed | {brand}",
            "description": f"Your {brand} order confirmation.",
            "canonical": None,
            "og_image": default_og_image,
            "ld_json": None,
        }

    parts = [p for p in clean_path.split("/") if p]
    if len(parts) == 2 and parts[0] == "panchang":
        city_obj = get_city_by_slug(parts[1])
        if not city_obj:
            return _not_found_seo(brand, default_og_image)
        city_name = city_obj["name"]
        city_slug = city_obj["slug"]
        canonical = f"{base}/panchang/{city_slug}"
        title = f"{city_name} Today's Panchang, Tithi & Rahu Kaal | {brand}"
        desc = (
            f"{city_name} daily Panchang: local sunrise timings, "
            "Rahu Kaal, Ekadashi, and festival dates."
        )
        og_image = f"{base}/api/panchang/{city_slug}/card.png?date={_city_today_iso(city_obj)}"
        ld_json = {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "WebPage",
                    "name": title,
                    "url": canonical,
                    "description": desc,
                    "image": og_image,
                    "isPartOf": website_ref,
                },
                {
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": brand, "item": f"{base}/"},
                        {
                            "@type": "ListItem",
                            "position": 2,
                            "name": f"{city_name} Panchang",
                            "item": canonical,
                        },
                    ],
                },
            ],
        }
        return {
            "status_code": 200,
            "robots": "",
            "title": title,
            "description": desc,
            "canonical": canonical,
            "og_image": og_image,
            "ld_json": ld_json,
        }

    if len(parts) == 3 and re.fullmatch(r"[0-9]{4}", parts[1]):
        fest_raw, year_str, city_raw = parts[0], parts[1], parts[2]
        year_int = int(year_str)
        if year_int < 2025 or year_int > 2030:
            return _not_found_seo(brand, default_og_image)
        city_obj = get_city_by_slug(city_raw)
        canonical_fest = resolve_canonical_festival_slug(fest_raw)
        if not city_obj or not canonical_fest:
            return _not_found_seo(brand, default_og_image)
        matches = find_festival_by_slug(
            canonical_fest,
            year_int,
            city_obj["lat"],
            city_obj["lon"],
            city_obj["timezone"],
            backend=settings.ephemeris_backend,
        )
        if not matches:
            return _not_found_seo(brand, default_og_image)

        from urllib.parse import quote as _url_quote

        city_name = city_obj["name"]
        city_slug = city_obj["slug"]
        fest_title = "Ekadashi Calendar" if canonical_fest == "ekadashi" else matches[0]["name"]
        canonical = f"{base}/{canonical_fest}/{year_int}/{city_slug}"
        title = f"{fest_title} {year_int} Date in {city_name} (Local vs India) | {brand}"
        desc = (
            f"Verify the exact {year_int} sunrise observance date for {fest_title} in {city_name}, "
            "including Smartha/Vaishnava timing and India IST date differences."
        )
        og_image = (
            f"{base}/api/festivals/{year_int}/{city_slug}/{_url_quote(canonical_fest, safe='')}/card.png"
        )
        ld_json = {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "WebPage",
                    "name": title,
                    "url": canonical,
                    "description": desc,
                    "image": og_image,
                    "isPartOf": website_ref,
                },
                {
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": brand, "item": f"{base}/"},
                        {
                            "@type": "ListItem",
                            "position": 2,
                            "name": f"{city_name} Panchang",
                            "item": f"{base}/panchang/{city_slug}",
                        },
                        {
                            "@type": "ListItem",
                            "position": 3,
                            "name": f"{fest_title} {year_int}",
                            "item": canonical,
                        },
                    ],
                },
            ],
        }
        return {
            "status_code": 200,
            "robots": "",
            "title": title,
            "description": desc,
            "canonical": canonical,
            "og_image": og_image,
            "ld_json": ld_json,
        }

    return _not_found_seo(brand, default_og_image)


def _inject_meta_into_html(raw_html: str, seo: dict[str, Any]) -> str:
    safe_title = html.escape(seo["title"])
    safe_desc = html.escape(seo["description"], quote=True)
    safe_img = html.escape(seo["og_image"], quote=True)

    meta_lines = [f'<meta name="description" content="{safe_desc}" />']
    if seo.get("robots"):
        safe_robots = html.escape(seo["robots"], quote=True)
        meta_lines.append(f'<meta name="robots" content="{safe_robots}" />')
    if seo.get("canonical"):
        safe_canon = html.escape(seo["canonical"], quote=True)
        meta_lines.append(f'<link rel="canonical" href="{safe_canon}" />')
    meta_lines.extend(
        [
            '<meta property="og:type" content="website" />',
            f'<meta property="og:title" content="{safe_title}" />',
            f'<meta property="og:description" content="{safe_desc}" />',
        ]
    )
    if seo.get("canonical"):
        meta_lines.append(f'<meta property="og:url" content="{html.escape(seo["canonical"], quote=True)}" />')
    meta_lines.extend(
        [
            f'<meta property="og:image" content="{safe_img}" />',
            '<meta property="og:image:width" content="1080" />',
            '<meta property="og:image:height" content="1350" />',
            '<meta name="twitter:card" content="summary_large_image" />',
            f'<meta name="twitter:title" content="{safe_title}" />',
            f'<meta name="twitter:description" content="{safe_desc}" />',
            f'<meta name="twitter:image" content="{safe_img}" />',
        ]
    )
    if seo.get("ld_json") is not None:
        safe_ld = json.dumps(seo["ld_json"]).replace("<", "\\u003c").replace(">", "\\u003e")
        meta_lines.append(f'<script type="application/ld+json">{safe_ld}</script>')
    meta_block = "\n".join(meta_lines)

    cleaned = re.sub(
        r'<meta\b[^>]*(?:name=["\'](?:description|robots|twitter:[^"\']+)["\']|property=["\']og:[^"\']+["\'])[^>]*>\s*',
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

    updated = re.sub(
        r"<title>.*?</title>",
        lambda _: f"<title>{safe_title}</title>",
        cleaned,
        count=1,
        flags=re.DOTALL,
    )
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


_RESERVED_TOP_LEVEL_SLUGS = frozenset(
    {
        "daily",
        "manglik",
        "privacy",
        "terms",
        "refunds",
        "methodology",
        "panchang",
        "checkout",
        "api",
        "assets",
    }
)


@app.api_route("/{full_path:path}", methods=["GET", "HEAD"])
def serve_spa(full_path: str, request: Request) -> Response:
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found")

    clean_path = full_path.strip("/")
    parts = [p for p in clean_path.split("/") if p]
    if len(parts) == 1 and parts[0].lower() not in _RESERVED_TOP_LEVEL_SLUGS:
        city_obj = get_city_by_slug(parts[0])
        if city_obj is not None:
            target = f"/panchang/{city_obj['slug']}"
            if request.url.query:
                target = f"{target}?{request.url.query}"
            return RedirectResponse(
                url=target,
                status_code=301,
                headers={"Cache-Control": "public, max-age=3600"},
            )

    seo = _build_route_seo(clean_path)
    status_code = int(seo.get("status_code", 200))
    index_file = _FRONTEND_DIST / "index.html"
    if index_file.is_file():
        raw_html = index_file.read_text(encoding="utf-8")
        return HTMLResponse(_inject_meta_into_html(raw_html, seo), status_code=status_code)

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
    return HTMLResponse(_inject_meta_into_html(fallback_html, seo), status_code=status_code)
