"""Granular Indian + Global place search (SQLite FTS5 + Nominatim fallback) & historical DST resolver."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from timezonefinder import TimezoneFinder

from .build_places_db import PLACES_DB_PATH, build_places_database

_TF = TimezoneFinder()
_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")


def ensure_places_db() -> Path:
    if not PLACES_DB_PATH.exists():
        build_places_database(PLACES_DB_PATH)
    return PLACES_DB_PATH


def get_places_count() -> int:
    if not PLACES_DB_PATH.exists():
        return 0
    conn = sqlite3.connect(PLACES_DB_PATH)
    try:
        return int(conn.execute("SELECT COUNT(*) FROM places").fetchone()[0])
    except sqlite3.Error:
        return 0
    finally:
        conn.close()


def _search_local(query: str, limit: int = 10) -> list[dict[str, Any]]:
    if not PLACES_DB_PATH.exists():
        return []
    tokens = _TOKEN_RE.findall(query.strip())
    if not tokens:
        return []

    fts_query = " AND ".join(f"{t}*" for t in tokens)
    first_token = tokens[0]
    full_clean = query.strip()

    conn = sqlite3.connect(PLACES_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT p.name, p.district, p.state, p.country, p.country_code,
                   p.display_name, p.lat, p.lon, p.timezone, p.population, p.is_india
            FROM places_fts f
            JOIN places p ON p.id = f.rowid
            WHERE places_fts MATCH ?
            ORDER BY
                CASE
                    WHEN lower(p.ascii_name) = lower(?) THEN 0
                    WHEN lower(p.ascii_name) LIKE lower(?) || '%' THEN 1
                    ELSE 2
                END ASC,
                p.is_india DESC,
                p.population DESC
            LIMIT ?
            """,
            (fts_query, full_clean, first_token, limit),
        ).fetchall()

        return [
            {
                "name": r["name"],
                "district": r["district"],
                "state": r["state"],
                "country": r["country"],
                "country_code": r["country_code"],
                "display_name": r["display_name"],
                "lat": round(float(r["lat"]), 5),
                "lon": round(float(r["lon"]), 5),
                "timezone": r["timezone"],
                "population": int(r["population"]),
                "source": "local",
            }
            for r in rows
        ]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


async def _search_nominatim(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Free OpenStreetMap Nominatim fallback for tiny Indian villages, localities, or 6-digit PIN codes."""
    url = "https://nominatim.openstreetmap.org/search"
    params = {
        "q": query,
        "format": "jsonv2",
        "addressdetails": 1,
        "limit": limit,
    }
    headers = {"User-Agent": "VedicPanditPilot/1.0 (astrology-geocoder)"}
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(url, params=params, headers=headers)
            resp.raise_for_status()
            items = resp.json()
    except Exception:
        return []

    results: list[dict[str, Any]] = []
    for item in items:
        try:
            lat = float(item["lat"])
            lon = float(item["lon"])
        except (KeyError, ValueError):
            continue
        addr = item.get("address", {})
        name = (
            addr.get("city")
            or addr.get("town")
            or addr.get("village")
            or addr.get("suburb")
            or item.get("name")
            or query
        )
        district = addr.get("state_district") or addr.get("county") or ""
        state = addr.get("state") or ""
        country = addr.get("country") or ""
        cc = (addr.get("country_code") or "").upper()
        tz = _TF.timezone_at(lat=lat, lng=lon) or ("Asia/Kolkata" if cc == "IN" else "UTC")
        parts = [p for p in [name, district, state, country] if p]
        # Deduplicate adjacent identical parts
        dedup_parts: list[str] = []
        for p in parts:
            if not dedup_parts or dedup_parts[-1].lower() != p.lower():
                dedup_parts.append(p)

        results.append(
            {
                "name": name,
                "district": district,
                "state": state,
                "country": country,
                "country_code": cc,
                "display_name": ", ".join(dedup_parts) or item.get("display_name", name),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "timezone": tz,
                "population": 0,
                "source": "nominatim",
            }
        )
    return results


async def search_places(query: str, limit: int = 10, allow_remote: bool = True) -> list[dict[str, Any]]:
    """Search granular Indian + global places with instant local FTS5 and live Nominatim fallback."""
    q = query.strip()
    if len(q) < 2:
        return []

    local_hits = _search_local(q, limit=limit)
    if len(local_hits) >= 3 or not allow_remote:
        return local_hits

    remote_hits = await _search_nominatim(q, limit=max(3, limit - len(local_hits)))
    seen = {(round(h["lat"], 2), round(h["lon"], 2)) for h in local_hits}
    merged = list(local_hits)
    for rh in remote_hits:
        key = (round(rh["lat"], 2), round(rh["lon"], 2))
        if key not in seen:
            seen.add(key)
            merged.append(rh)
    return merged[:limit]


def resolve_timezone(lat: float, lon: float, fallback: str | None = None) -> str:
    if fallback:
        try:
            ZoneInfo(fallback)
            return fallback
        except Exception:
            pass
    tz = _TF.timezone_at(lat=lat, lng=lon)
    return tz or "UTC"


def resolve_birth_datetime(
    birth_date: str,
    birth_time: str,
    lat: float,
    lon: float,
    tz_name: str | None = None,
) -> tuple[datetime, str]:
    """Parse YYYY-MM-DD + HH:MM[:SS] into a historical DST-accurate timezone-aware datetime."""
    resolved_tz = resolve_timezone(lat, lon, fallback=tz_name)
    t_str = birth_time.strip()
    if len(t_str) == 5:
        t_str = f"{t_str}:00"
    naive = datetime.strptime(f"{birth_date.strip()} {t_str}", "%Y-%m-%d %H:%M:%S")
    aware = naive.replace(tzinfo=ZoneInfo(resolved_tz))
    return aware, resolved_tz
