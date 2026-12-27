"""Dual-backend ephemeris dispatcher for Vedic Sidereal calculations.

Defaults to the commercial-safe NASA JPL DE440s backend (`EPHEMERIS_BACKEND=nasa`).
Optionally dispatches to the Swiss Ephemeris local-testing backend when
`EPHEMERIS_BACKEND=swisseph` is set (never imported at module load time).
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from types import MappingProxyType
from typing import Any, Mapping, Sequence

VALID_BACKENDS = ("nasa", "swisseph")
AYANAMSHA_MODES = ("lahiri", "raman", "krishnamurti", "tropical")

_J2000_JD = 2451545.0
_J2000_UTC = datetime(2000, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def get_ephemeris_backend(override: str | None = None) -> str:
    """Resolve active ephemeris backend ('nasa' default or 'swisseph')."""
    raw = override if override is not None else os.getenv("EPHEMERIS_BACKEND", "nasa")
    backend = raw.strip().lower()
    if not backend:
        backend = "nasa"
    if backend not in VALID_BACKENDS:
        raise ValueError(
            f"Unsupported EPHEMERIS_BACKEND {raw!r}; expected one of {VALID_BACKENDS}."
        )
    return backend


def datetime_to_jd_ut(dt_utc: datetime) -> float:
    """Convert a timezone-aware UTC datetime to Julian Day (UT)."""
    if dt_utc.tzinfo is None:
        dt_utc = dt_utc.replace(tzinfo=timezone.utc)
    else:
        dt_utc = dt_utc.astimezone(timezone.utc)
    return _J2000_JD + (dt_utc - _J2000_UTC).total_seconds() / 86400.0


def jd_ut_to_datetime(jd_ut: float) -> datetime:
    """Convert Julian Day (UT) back to UTC datetime rounded to the nearest second."""
    return _J2000_UTC + timedelta(seconds=round((jd_ut - _J2000_JD) * 86400.0))


def compute_ephemeris_snapshot(
    dt_utc: datetime,
    lat: float,
    lon: float,
    ayanamsha: str = "lahiri",
    rahu_mode: str = "mean",
    *,
    backend: str | None = None,
) -> dict[str, Any]:
    """Compute sidereal/tropical longitudes, speeds, Lagna, and Sripati Bhava cusps."""
    selected = get_ephemeris_backend(backend)
    if selected == "swisseph":
        from . import ephemeris_swisseph

        return ephemeris_swisseph.compute_ephemeris_snapshot(
            dt_utc=dt_utc,
            lat=lat,
            lon=lon,
            ayanamsha=ayanamsha,
            rahu_mode=rahu_mode,
        )

    from . import ephemeris_nasa

    return ephemeris_nasa.compute_ephemeris_snapshot(
        dt_utc=dt_utc,
        lat=lat,
        lon=lon,
        ayanamsha=ayanamsha,
        rahu_mode=rahu_mode,
    )


def compute_ascendant_at_jd(
    jd_ut: float,
    lat: float,
    lon: float,
    ayanamsha: str = "lahiri",
    *,
    backend: str | None = None,
) -> float:
    """Compute sidereal/tropical Lagna longitude at a Julian Day (used for Upagrahas)."""
    selected = get_ephemeris_backend(backend)
    if selected == "swisseph":
        from . import ephemeris_swisseph

        return ephemeris_swisseph.compute_ascendant_at_jd(
            jd_ut=jd_ut,
            lat=lat,
            lon=lon,
            ayanamsha=ayanamsha,
        )

    from . import ephemeris_nasa

    return ephemeris_nasa.compute_ascendant_at_jd(
        jd_ut=jd_ut,
        lat=lat,
        lon=lon,
        ayanamsha=ayanamsha,
    )


def compute_sun_moon_longitudes(
    jd_ut: float,
    ayanamsha: str = "lahiri",
    *,
    backend: str | None = None,
) -> tuple[float, float]:
    """Compute sidereal/tropical (Sun, Moon) longitudes at jd_ut."""
    selected = get_ephemeris_backend(backend)
    if selected == "swisseph":
        from . import ephemeris_swisseph

        return ephemeris_swisseph.compute_sun_moon_longitudes(jd_ut, ayanamsha=ayanamsha)

    from . import ephemeris_nasa

    return ephemeris_nasa.compute_sun_moon_longitudes(jd_ut, ayanamsha=ayanamsha)


def compute_sun_moon_longitudes_batch(
    jd_uts: Sequence[float],
    ayanamsha: str = "lahiri",
    *,
    backend: str | None = None,
) -> list[tuple[float, float]]:
    """Compute sidereal/tropical (Sun, Moon) longitudes across multiple UT Julian Days."""
    selected = get_ephemeris_backend(backend)
    if selected == "swisseph":
        from . import ephemeris_swisseph

        return ephemeris_swisseph.compute_sun_moon_longitudes_batch(jd_uts, ayanamsha=ayanamsha)

    from . import ephemeris_nasa

    return ephemeris_nasa.compute_sun_moon_longitudes_batch(jd_uts, ayanamsha=ayanamsha)


@lru_cache(maxsize=64)
def get_cached_year_sun_events_map(
    year: int,
    lat_r: float,
    lon_r: float,
    tz_name: str,
    backend: str,
) -> Mapping[str, tuple[float, float, float]]:
    """Shared cached annual sunrise/sunset/next_sunrise map keyed by YYYY-MM-DD."""
    return MappingProxyType(compute_year_sun_events_map(year, lat_r, lon_r, tz_name, backend=backend))


def compute_day_sun_events(
    date_str: str,
    lat: float,
    lon: float,
    tz_name: str,
    *,
    backend: str | None = None,
) -> tuple[float, float, float]:
    """Compute (sunrise_jd, sunset_jd, next_sunrise_jd) for YYYY-MM-DD in tz_name."""
    selected = get_ephemeris_backend(backend)
    if selected == "swisseph":
        from . import ephemeris_swisseph

        return ephemeris_swisseph.compute_day_sun_events(date_str, lat, lon, tz_name)

    clean_date = date_str.strip()
    if len(clean_date) >= 4 and clean_date[:4].isdigit():
        year = int(clean_date[:4])
        sun_map = get_cached_year_sun_events_map(year, round(lat, 3), round(lon, 3), tz_name, selected)
        hit = sun_map.get(clean_date)
        if hit is not None:
            sr, ss, nsr = hit
            if 0.0 < (ss - sr) < 1.5 and 0.5 < (nsr - sr) < 1.5:
                return hit

    from . import ephemeris_nasa

    return ephemeris_nasa.compute_day_sun_events(date_str, lat, lon, tz_name)


def compute_year_sun_events_map(
    year: int,
    lat: float,
    lon: float,
    tz_name: str,
    *,
    backend: str | None = None,
) -> dict[str, tuple[float, float, float]]:
    """Compute vectorized annual {YYYY-MM-DD: (sunrise_jd, sunset_jd, next_sunrise_jd)} map."""
    selected = get_ephemeris_backend(backend)
    if selected == "swisseph":
        return {}

    from . import ephemeris_nasa

    return ephemeris_nasa.compute_year_sun_events_map(year, lat, lon, tz_name)
