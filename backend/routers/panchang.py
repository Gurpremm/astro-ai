"""Public Panchang, Flagship Cities, Geo Search, Festival Split & WhatsApp PNG Card endpoints."""

from __future__ import annotations

import copy
import logging
import re
import time
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from timezonefinder import TimezoneFinder

from backend.config import get_settings
from backend.geo.cities import get_city_by_slug, list_flagship_cities
from backend.geo.resolver import search_places
from backend.jyotish.festivals import FESTIVAL_SLUG_ALIASES, find_festival_by_slug, get_festivals_for_year
from backend.jyotish.panchang import compute_day_panchang
from backend.services.card_renderer import render_festival_card_png, render_panchang_card_png
from backend.services.rate_limit import require_rate_limit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["panchang"])
_TF = TimezoneFinder()


def _validate_date_or_today(date_str: str | None, tz_name: str) -> str:
    if date_str:
        clean = date_str.strip()
        try:
            datetime.strptime(clean, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid date format. Expected YYYY-MM-DD.")
        return clean
    return datetime.now(ZoneInfo(tz_name)).date().isoformat()


@router.get("/cities")
def api_list_cities(include_reference: bool = Query(default=False)) -> dict[str, Any]:
    settings = get_settings()
    return {
        "cities": list_flagship_cities(include_reference=include_reference),
        "ephemeris_credit": settings.ephemeris_credit,
    }


@router.get(
    "/places/search",
    dependencies=[Depends(require_rate_limit("places_search", max_requests=20, window_seconds=60))],
)
async def api_search_places(
    q: str = Query(..., min_length=2, max_length=120),
    limit: int = Query(default=10, ge=1, le=20),
) -> dict[str, Any]:
    results = await search_places(q, limit=limit)
    return {"query": q, "results": results}


@lru_cache(maxsize=512)
def _cached_compute_day_panchang(
    date_str: str,
    lat_r: float,
    lon_r: float,
    tz_name: str,
    city_label: str,
    ayanamsha: str,
    backend: str,
) -> dict[str, Any]:
    return compute_day_panchang(
        date_str=date_str,
        lat=lat_r,
        lon=lon_r,
        tz_name=tz_name,
        city_label=city_label,
        ayanamsha=ayanamsha,
        backend=backend,
        include_upcoming_festivals=True,
    )


def warm_flagship_cities_cache() -> None:
    """Pre-warm today + next 6 days of Panchang cache, yielding the GIL between entries."""
    try:
        settings = get_settings()
        should_yield = settings.environment != "test"
        cities = list_flagship_cities()
        city_today: dict[str, str] = {}
        # Pass 1: warm today (offset 0) for all flagship cities first
        for city_obj in cities:
            try:
                target_date = datetime.now(ZoneInfo(city_obj["timezone"])).date().isoformat()
                city_today[city_obj["slug"]] = target_date
                _cached_compute_day_panchang(
                    target_date,
                    round(city_obj["lat"], 3),
                    round(city_obj["lon"], 3),
                    city_obj["timezone"],
                    city_obj["name"],
                    "lahiri",
                    settings.ephemeris_backend,
                )
            except Exception:
                logger.warning("Panchang warmup failed for %s", city_obj.get("slug"), exc_info=True)
                continue
            if should_yield:
                time.sleep(0.05)
        # Brief pause before Pass 2 so early live requests win the CPU on 0.1 vCPU hosts
        if should_yield:
            time.sleep(2.0)
        # Pass 2: warm offsets +1..+6 so the 7-day strip is hot immediately
        for city_obj in cities:
            base_iso = city_today.get(city_obj["slug"])
            if not base_iso:
                continue
            base_d = datetime.strptime(base_iso, "%Y-%m-%d").date()
            for offset in range(1, 7):
                try:
                    d_iso = (base_d + timedelta(days=offset)).isoformat()
                    _cached_compute_day_panchang(
                        d_iso,
                        round(city_obj["lat"], 3),
                        round(city_obj["lon"], 3),
                        city_obj["timezone"],
                        city_obj["name"],
                        "lahiri",
                        settings.ephemeris_backend,
                    )
                except Exception:
                    logger.warning(
                        "Panchang week warmup failed for %s +%dd",
                        city_obj.get("slug"),
                        offset,
                        exc_info=True,
                    )
                    continue
                if should_yield:
                    time.sleep(0.15)
    except Exception:
        logger.warning("Panchang warmup aborted", exc_info=True)
        return


@lru_cache(maxsize=64)
def _cached_render_card_png(
    city_slug: str,
    target_date: str,
    brand_name: str,
    domain: str,
    backend: str,
) -> bytes:
    city_obj = get_city_by_slug(city_slug)
    if not city_obj:
        raise ValueError(f"Unknown city slug: {city_slug}")
    panchang = _cached_compute_day_panchang(
        target_date,
        round(city_obj["lat"], 3),
        round(city_obj["lon"], 3),
        city_obj["timezone"],
        city_obj["name"],
        "lahiri",
        backend,
    )
    return render_panchang_card_png(
        panchang=panchang,
        brand_name=brand_name,
        domain=domain,
        city_slug=city_obj["slug"],
    )


# Declared BEFORE /panchang/{city} so 'by-coords' never gets captured as a city slug
@router.get("/panchang/by-coords")
def api_panchang_by_coords(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
    timezone: str | None = Query(default=None),
    date: str | None = Query(default=None),
    city_label: str = Query(default="", max_length=120),
    ayanamsha: str = Query(default="lahiri", pattern="^(lahiri|kp|raman)$"),
) -> dict[str, Any]:
    tz_name = (timezone or "").strip() or _TF.timezone_at(lat=lat, lng=lon) or "UTC"
    try:
        ZoneInfo(tz_name)
    except Exception:
        raise HTTPException(status_code=422, detail="Invalid IANA timezone identifier.")
    target_date = _validate_date_or_today(date, tz_name)
    settings = get_settings()
    return copy.deepcopy(
        _cached_compute_day_panchang(
            target_date,
            round(lat, 3),
            round(lon, 3),
            tz_name,
            city_label.strip(),
            ayanamsha,
            settings.ephemeris_backend,
        )
    )


@router.get("/panchang/{city}")
def api_city_panchang(
    city: str,
    response: Response,
    date: str | None = Query(default=None),
    ayanamsha: str = Query(default="lahiri", pattern="^(lahiri|kp|raman)$"),
) -> dict[str, Any]:
    city_obj = get_city_by_slug(city)
    if not city_obj:
        raise HTTPException(status_code=404, detail=f"Unknown city slug: {city}")
    target_date = _validate_date_or_today(date, city_obj["timezone"])
    settings = get_settings()
    data = copy.deepcopy(
        _cached_compute_day_panchang(
            target_date,
            round(city_obj["lat"], 3),
            round(city_obj["lon"], 3),
            city_obj["timezone"],
            city_obj["name"],
            ayanamsha,
            settings.ephemeris_backend,
        )
    )
    data["city"] = city_obj
    response.headers["Cache-Control"] = "public, max-age=300"
    return data


@router.get(
    "/panchang/{city}/week",
    dependencies=[Depends(require_rate_limit("panchang_week", max_requests=60, window_seconds=60))],
)
def api_city_panchang_week(
    city: str,
    response: Response,
    date: str | None = Query(default=None),
    days: int = Query(default=7, ge=1, le=7),
    ayanamsha: str = Query(default="lahiri", pattern="^(lahiri|kp|raman)$"),
) -> dict[str, Any]:
    city_obj = get_city_by_slug(city)
    if not city_obj:
        raise HTTPException(status_code=404, detail=f"Unknown city slug: {city}")
    start_date = _validate_date_or_today(date, city_obj["timezone"])
    base_d = datetime.strptime(start_date, "%Y-%m-%d").date()
    if base_d.year < 1851 or (base_d.year > 2148):
        raise HTTPException(status_code=422, detail="Date out of supported ephemeris range (1851–2148).")
    end_d = base_d + timedelta(days=days - 1)
    if end_d.year > 2148:
        raise HTTPException(status_code=422, detail="Date range exceeds supported ephemeris range (1851–2148).")
    settings = get_settings()
    items: list[dict[str, Any]] = []
    for offset in range(days):
        d_iso = (base_d + timedelta(days=offset)).isoformat()
        day_data = copy.deepcopy(
            _cached_compute_day_panchang(
                d_iso,
                round(city_obj["lat"], 3),
                round(city_obj["lon"], 3),
                city_obj["timezone"],
                city_obj["name"],
                ayanamsha,
                settings.ephemeris_backend,
            )
        )
        day_data["city"] = city_obj
        items.append(day_data)
    response.headers["Cache-Control"] = "public, max-age=300"
    return {"city": city_obj, "start_date": start_date, "days": items}


@router.get("/panchang/{city}/card.png")
def api_city_panchang_card_png(
    city: str,
    date: str | None = Query(default=None),
) -> Response:
    city_obj = get_city_by_slug(city)
    if not city_obj:
        raise HTTPException(status_code=404, detail=f"Unknown city slug: {city}")
    target_date = _validate_date_or_today(date, city_obj["timezone"])
    settings = get_settings()
    png_bytes = _cached_render_card_png(
        city_obj["slug"],
        target_date,
        settings.brand_name,
        settings.domain,
        settings.ephemeris_backend,
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=1800",
            "Content-Disposition": f'inline; filename="{city_obj["slug"]}-{target_date}-panchang.png"',
        },
    )


@router.get("/festivals/{year}/{city}")
def api_city_festivals(
    year: int,
    city: str,
    slug: str | None = Query(default=None),
) -> dict[str, Any]:
    if year < 2025 or year > 2030:
        raise HTTPException(status_code=422, detail="Supported festival years are 2025 through 2030.")
    city_obj = get_city_by_slug(city)
    if not city_obj:
        raise HTTPException(status_code=404, detail=f"Unknown city slug: {city}")
    settings = get_settings()
    if slug:
        items = find_festival_by_slug(
            slug, year, city_obj["lat"], city_obj["lon"], city_obj["timezone"], backend=settings.ephemeris_backend
        )
    else:
        items = get_festivals_for_year(
            year, city_obj["lat"], city_obj["lon"], city_obj["timezone"], backend=settings.ephemeris_backend
        )
    return {
        "year": year,
        "city": city_obj,
        "festivals": items,
        "ephemeris_credit": settings.ephemeris_credit,
    }


@lru_cache(maxsize=64)
def _cached_render_festival_card_png(
    year: int,
    city_slug: str,
    festival_slug: str,
    brand_name: str,
    domain: str,
    backend: str,
) -> bytes:
    city_obj = get_city_by_slug(city_slug)
    if not city_obj:
        raise LookupError(f"Unknown city slug: {city_slug}")
    matches = find_festival_by_slug(
        festival_slug,
        year,
        city_obj["lat"],
        city_obj["lon"],
        city_obj["timezone"],
        backend=backend,
    )
    if not matches:
        raise LookupError(f"No festival found for slug '{festival_slug}' in {year}.")
    return render_festival_card_png(
        festival=matches[0],
        city_obj=city_obj,
        year=year,
        brand_name=brand_name,
        domain=domain,
    )


@router.get("/festivals/{year}/{city}/{festival_slug}/card.png")
def api_festival_card_png(year: int, city: str, festival_slug: str) -> Response:
    if year < 2025 or year > 2030:
        raise HTTPException(status_code=422, detail="Supported festival years are 2025 through 2030.")
    city_obj = get_city_by_slug(city)
    if not city_obj:
        raise HTTPException(status_code=404, detail=f"Unknown city slug: {city}")
    raw_slug = festival_slug.strip().lower().replace("_", "-")
    canonical_slug = FESTIVAL_SLUG_ALIASES.get(raw_slug, raw_slug)
    safe_filename_slug = re.sub(r"[^a-z0-9-]+", "-", canonical_slug).strip("-") or "festival"
    settings = get_settings()
    try:
        png_bytes = _cached_render_festival_card_png(
            year,
            city_obj["slug"],
            canonical_slug,
            settings.brand_name,
            settings.domain,
            settings.ephemeris_backend,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=1800",
            "Content-Disposition": f'inline; filename="{safe_filename_slug}-{year}-{city_obj["slug"]}.png"',
        },
    )


@router.get("/festivals/{year}/{city}/{festival_slug}")
def api_festival_detail(year: int, city: str, festival_slug: str) -> dict[str, Any]:
    if year < 2025 or year > 2030:
        raise HTTPException(status_code=422, detail="Supported festival years are 2025 through 2030.")
    city_obj = get_city_by_slug(city)
    if not city_obj:
        raise HTTPException(status_code=404, detail=f"Unknown city slug: {city}")
    settings = get_settings()
    matches = find_festival_by_slug(
        festival_slug,
        year,
        city_obj["lat"],
        city_obj["lon"],
        city_obj["timezone"],
        backend=settings.ephemeris_backend,
    )
    if not matches:
        raise HTTPException(status_code=404, detail=f"No festival found for slug '{festival_slug}' in {year}.")
    return {
        "year": year,
        "city": city_obj,
        "festival": matches[0],
        "matches": matches,
        "ephemeris_credit": settings.ephemeris_credit,
    }
