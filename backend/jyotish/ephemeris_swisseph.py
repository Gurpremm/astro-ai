"""Optional Swiss Ephemeris local-testing adapter for Vedic Sidereal calculations.

Retained strictly for local accuracy cross-checking (`EPHEMERIS_BACKEND=swisseph`).
`pyswisseph` is AGPLv3-licensed unless covered by a commercial Astrodienst license;
production defaults to the MIT/public-domain NASA JPL DE440s backend.
"""

from __future__ import annotations

import os
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence
from zoneinfo import ZoneInfo

try:
    import swisseph as swe
except ImportError as exc:  # pragma: no cover - triggered only without requirements-dev.txt
    raise ImportError(
        "pyswisseph is not installed. Install local dev dependencies with "
        "'pip install -r backend/requirements-dev.txt' or use EPHEMERIS_BACKEND=nasa."
    ) from exc

from .constants import norm_deg

_SWE_LOCK = threading.Lock()
_EPHE_INITIALIZED = False

AYANAMSHA_MODES: dict[str, int | None] = {
    "lahiri": swe.SIDM_LAHIRI,
    "raman": swe.SIDM_RAMAN,
    "krishnamurti": swe.SIDM_KRISHNAMURTI,
    "tropical": None,
}

PLANET_IDS: dict[str, int] = {
    "Sun": swe.SUN,
    "Moon": swe.MOON,
    "Mars": swe.MARS,
    "Mercury": swe.MERCURY,
    "Jupiter": swe.JUPITER,
    "Venus": swe.VENUS,
    "Saturn": swe.SATURN,
}


def _ensure_ephe_path() -> int:
    """Configure optional Swiss Ephemeris .se1 path; fallback to built-in Moshier."""
    global _EPHE_INITIALIZED
    ephe_path = os.getenv("SWE_EPHE_PATH", "").strip()
    if not _EPHE_INITIALIZED:
        if ephe_path and os.path.isdir(ephe_path):
            swe.set_ephe_path(ephe_path)
        _EPHE_INITIALIZED = True
    if ephe_path and os.path.isdir(ephe_path):
        return swe.FLG_SWIEPH
    return swe.FLG_MOSEPH


def _datetime_to_jd_ut(dt_utc: datetime) -> float:
    if dt_utc.tzinfo is not None:
        dt_utc = dt_utc.astimezone(timezone.utc)
    hour_dec = (
        dt_utc.hour
        + dt_utc.minute / 60.0
        + dt_utc.second / 3600.0
        + dt_utc.microsecond / 3_600_000_000.0
    )
    return float(swe.julday(dt_utc.year, dt_utc.month, dt_utc.day, hour_dec))


def compute_ephemeris_snapshot(
    dt_utc: datetime,
    lat: float,
    lon: float,
    ayanamsha: str = "lahiri",
    rahu_mode: str = "mean",
) -> dict[str, Any]:
    """Compute sidereal/tropical longitudes, speeds, Lagna, and Sripati Bhava cusps."""
    mode_key = ayanamsha.lower() if ayanamsha.lower() in AYANAMSHA_MODES else "lahiri"
    sid_mode = AYANAMSHA_MODES[mode_key]
    jd_ut = _datetime_to_jd_ut(dt_utc)

    with _SWE_LOCK:
        ephe_flag = _ensure_ephe_path()
        base_flags = ephe_flag | swe.FLG_SPEED
        equ_flags = ephe_flag | swe.FLG_EQUATORIAL

        if sid_mode is not None:
            swe.set_sid_mode(sid_mode, 0.0, 0.0)
            ayanamsha_deg = float(swe.get_ayanamsa_ut(jd_ut))
            calc_flags = base_flags | swe.FLG_SIDEREAL
            house_flags = swe.FLG_SIDEREAL
        else:
            ayanamsha_deg = 0.0
            calc_flags = base_flags
            house_flags = 0

        cusps, ascmc = swe.houses_ex(jd_ut, lat, lon, b"O", house_flags)  # Porphyry for Sripati midpoints
        lagna_lon = norm_deg(float(ascmc[0]))
        mc_lon = norm_deg(float(ascmc[1]))
        porphyry_cusps = [norm_deg(float(c)) for c in cusps[:12]]

        bodies: dict[str, dict[str, Any]] = {
            "Lagna": {
                "longitude": lagna_lon,
                "latitude": 0.0,
                "speed": 360.0,
                "retrograde": False,
                "ra": 0.0,
                "declination": 0.0,
            }
        }

        for name, pid in PLANET_IDS.items():
            xx, _ = swe.calc_ut(jd_ut, pid, calc_flags)
            eq, _ = swe.calc_ut(jd_ut, pid, equ_flags)
            lon_deg = norm_deg(float(xx[0]))
            lat_deg = float(xx[1])
            speed_deg = float(xx[3])
            bodies[name] = {
                "longitude": lon_deg,
                "latitude": lat_deg,
                "speed": speed_deg,
                "retrograde": speed_deg < 0.0,
                "ra": float(eq[0]),
                "declination": float(eq[1]),
            }

        node_id = swe.TRUE_NODE if rahu_mode.lower() == "true" else swe.MEAN_NODE
        xx_node, _ = swe.calc_ut(jd_ut, node_id, calc_flags)
        eq_node, _ = swe.calc_ut(jd_ut, node_id, equ_flags)
        rahu_lon = norm_deg(float(xx_node[0]))
        ketu_lon = norm_deg(rahu_lon + 180.0)
        node_speed = float(xx_node[3])

        bodies["Rahu"] = {
            "longitude": rahu_lon,
            "latitude": 0.0,
            "speed": node_speed,
            "retrograde": True,
            "ra": float(eq_node[0]),
            "declination": float(eq_node[1]),
        }
        bodies["Ketu"] = {
            "longitude": ketu_lon,
            "latitude": 0.0,
            "speed": node_speed,
            "retrograde": True,
            "ra": norm_deg(float(eq_node[0]) + 180.0),
            "declination": -float(eq_node[1]),
        }

        sunrise_jd, sunset_jd, next_sunrise_jd = _compute_sun_events_locked(jd_ut, lat, lon, ephe_flag)

    return {
        "jd_ut": jd_ut,
        "ayanamsha_mode": mode_key,
        "ayanamsha_deg": ayanamsha_deg,
        "rahu_mode": rahu_mode.lower(),
        "lagna_lon": lagna_lon,
        "mc_lon": mc_lon,
        "sripati_cusps": porphyry_cusps,
        "bodies": bodies,
        "sunrise_jd": sunrise_jd,
        "sunset_jd": sunset_jd,
        "next_sunrise_jd": next_sunrise_jd,
        "ephemeris_backend": "swisseph",
        "ephemeris_label": "Swiss Ephemeris",
    }


def _compute_sun_events_locked(
    jd_ut: float, lat: float, lon: float, ephe_flag: int
) -> tuple[float, float, float]:
    """Find the most recent sunrise before jd_ut, its following sunset, and next sunrise."""
    geopos = (lon, lat, 0.0)
    search_start = jd_ut - 1.15
    try:
        r1 = swe.rise_trans(search_start, swe.SUN, swe.CALC_RISE, geopos, 0.0, 0.0, ephe_flag)
        rise1 = float(r1[1][0])
        r2 = swe.rise_trans(rise1 + 0.05, swe.SUN, swe.CALC_RISE, geopos, 0.0, 0.0, ephe_flag)
        rise2 = float(r2[1][0])
        if rise2 <= jd_ut:
            sunrise = rise2
            r3 = swe.rise_trans(sunrise + 0.05, swe.SUN, swe.CALC_RISE, geopos, 0.0, 0.0, ephe_flag)
            next_sunrise = float(r3[1][0])
        else:
            sunrise = rise1
            next_sunrise = rise2
        s1 = swe.rise_trans(sunrise + 0.02, swe.SUN, swe.CALC_SET, geopos, 0.0, 0.0, ephe_flag)
        sunset = float(s1[1][0])
        return sunrise, sunset, next_sunrise
    except Exception:
        # Polar latitude fallback: approximate 06:00 / 18:00 local solar time
        local_day_start = int(jd_ut + lon / 360.0) - lon / 360.0
        return local_day_start - 0.25, local_day_start + 0.25, local_day_start + 0.75


def compute_ascendant_at_jd(
    jd_ut: float, lat: float, lon: float, ayanamsha: str = "lahiri"
) -> float:
    """Compute sidereal Lagna longitude at a specific Julian Day."""
    mode_key = ayanamsha.lower() if ayanamsha.lower() in AYANAMSHA_MODES else "lahiri"
    sid_mode = AYANAMSHA_MODES[mode_key]
    with _SWE_LOCK:
        _ensure_ephe_path()
        if sid_mode is not None:
            swe.set_sid_mode(sid_mode, 0.0, 0.0)
            house_flags = swe.FLG_SIDEREAL
        else:
            house_flags = 0
        _, ascmc = swe.houses_ex(jd_ut, lat, lon, b"O", house_flags)
        return norm_deg(float(ascmc[0]))


def compute_sun_moon_longitudes_batch(
    jd_uts: Sequence[float], ayanamsha: str = "lahiri"
) -> list[tuple[float, float]]:
    """Compute (Sun, Moon) sidereal/tropical longitudes across multiple UT Julian Days."""
    if not jd_uts:
        return []
    mode_key = ayanamsha.lower() if ayanamsha.lower() in AYANAMSHA_MODES else "lahiri"
    sid_mode = AYANAMSHA_MODES[mode_key]

    out: list[tuple[float, float]] = []
    with _SWE_LOCK:
        ephe_flag = _ensure_ephe_path()
        if sid_mode is not None:
            swe.set_sid_mode(sid_mode, 0.0, 0.0)
            calc_flags = ephe_flag | swe.FLG_SIDEREAL
        else:
            calc_flags = ephe_flag

        for jd_ut in jd_uts:
            s_xx, _ = swe.calc_ut(float(jd_ut), swe.SUN, calc_flags)
            m_xx, _ = swe.calc_ut(float(jd_ut), swe.MOON, calc_flags)
            out.append((norm_deg(float(s_xx[0])), norm_deg(float(m_xx[0]))))
    return out


def compute_sun_moon_longitudes(jd_ut: float, ayanamsha: str = "lahiri") -> tuple[float, float]:
    """Compute (Sun, Moon) sidereal/tropical longitudes at a single UT Julian Day."""
    return compute_sun_moon_longitudes_batch([jd_ut], ayanamsha=ayanamsha)[0]


def compute_day_sun_events(
    date_str: str, lat: float, lon: float, tz_name: str
) -> tuple[float, float, float]:
    """Compute (sunrise_jd, sunset_jd, next_sunrise_jd) for YYYY-MM-DD anchored at local noon."""
    _j2000_utc = datetime(2000, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    tz = ZoneInfo(tz_name)
    target_date = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    dt_noon = datetime(target_date.year, target_date.month, target_date.day, 12, 0, 0, tzinfo=tz)
    jd_noon = _datetime_to_jd_ut(dt_noon)

    with _SWE_LOCK:
        ephe_flag = _ensure_ephe_path()
        sunrise_jd, sunset_jd, next_sunrise_jd = _compute_sun_events_locked(jd_noon, lat, lon, ephe_flag)
        sunrise_local = (_j2000_utc + timedelta(seconds=round((sunrise_jd - 2451545.0) * 86400.0))).astimezone(tz)
        if sunrise_local.date() != target_date:
            dt_eve = datetime(target_date.year, target_date.month, target_date.day, 18, 0, 0, tzinfo=tz)
            jd_eve = _datetime_to_jd_ut(dt_eve)
            alt_rise, alt_set, alt_next = _compute_sun_events_locked(jd_eve, lat, lon, ephe_flag)
            alt_local = (_j2000_utc + timedelta(seconds=round((alt_rise - 2451545.0) * 86400.0))).astimezone(tz)
            if alt_local.date() == target_date:
                return alt_rise, alt_set, alt_next
    return sunrise_jd, sunset_jd, next_sunrise_jd

