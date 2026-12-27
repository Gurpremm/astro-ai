"""NASA JPL DE440s (Skyfield) adapter for Vedic Sidereal calculations.

Offline-only, MIT/public-domain runtime backend using NASA JPL DE440s SPK kernels
via `skyfield` + `jplephem`. Covers 1849-12-25 through 2150-01-21 with the bundled
`backend/data/de440s.bsp` kernel (configurable via `NASA_EPHE_PATH`).
"""

from __future__ import annotations

import bisect
import math
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence
from zoneinfo import ZoneInfo

import numpy as np
from skyfield import almanac, framelib, nutationlib
from skyfield.api import load as sf_load, wgs84
from skyfield.jpllib import SpiceKernel

from .constants import norm_deg

# Exact IAU 2006 / Swiss Ephemeris J2000.0 TT mean ayanamsha baselines (degrees)
AYANAMSHA_BASELINES_J2000_TT: dict[str, float | None] = {
    "lahiri": 23.8570923255,
    "raman": 22.4107910121,
    "krishnamurti": 23.7602400121,
    "tropical": None,
}

_J2000_JD = 2451545.0
_J2000_UTC = datetime(2000, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
_DEFAULT_BSP_PATH = Path(__file__).resolve().parents[1] / "data" / "de440s.bsp"

_NASA_INIT_LOCK = threading.Lock()
_LOADED_PATH: Path | None = None
_TS: Any = None
_EPH: SpiceKernel | None = None
_EARTH: Any = None
_MOON: Any = None
_SUN: Any = None
_BODIES: dict[str, Any] = {}
_JD_MIN: float = 0.0
_JD_MAX: float = 0.0


def get_kernel_path() -> Path:
    """Resolve the NASA JPL BSP kernel path without performing any network calls."""
    env_path = os.getenv("NASA_EPHE_PATH", "").strip()
    if env_path:
        p = Path(env_path).expanduser()
        if p.is_dir():
            p = p / "de440s.bsp"
    else:
        p = _DEFAULT_BSP_PATH

    if not p.is_file():
        raise FileNotFoundError(
            f"NASA JPL BSP kernel not found at '{p}'. "
            "Ensure backend/data/de440s.bsp exists or set NASA_EPHE_PATH to a valid .bsp file."
        )
    return p.resolve()


def _get_engine() -> tuple[Any, Any, Any, Any, dict[str, Any], float, float]:
    """Lazily initialize and cache Skyfield builtin timescale and SPK kernel."""
    global _LOADED_PATH, _TS, _EPH, _EARTH, _MOON, _SUN, _BODIES, _JD_MIN, _JD_MAX

    kernel_path = get_kernel_path()
    with _NASA_INIT_LOCK:
        if _EPH is None or _LOADED_PATH != kernel_path:
            if _TS is None:
                _TS = sf_load.timescale(builtin=True)
            eph = SpiceKernel(str(kernel_path))
            seg_starts = [float(seg.start_jd) for seg in eph.spk.segments]
            seg_ends = [float(seg.end_jd) for seg in eph.spk.segments]
            _EPH = eph
            _LOADED_PATH = kernel_path
            _EARTH = eph["earth"]
            _MOON = eph["moon"]
            _SUN = eph["sun"]
            _BODIES = {
                "Sun": eph["sun"],
                "Moon": eph["moon"],
                "Mars": eph["mars barycenter"],
                "Mercury": eph["mercury"],
                "Jupiter": eph["jupiter barycenter"],
                "Venus": eph["venus"],
                "Saturn": eph["saturn barycenter"],
            }
            # Leave 2-day margin so sunrise/sunset bracketing (+/-1.5d) stays inside kernel bounds
            _JD_MIN = max(seg_starts) + 2.0
            _JD_MAX = min(seg_ends) - 2.0
            # Prime jplephem DAF lazy mmap under lock so concurrent warmup/request threads cannot race
            t_prime = _TS.ut1_jd(_J2000_JD)
            earth_prime = _EARTH.at(t_prime)
            earth_prime.observe(_SUN)
            earth_prime.observe(_MOON)

        return _TS, _EARTH, _MOON, _SUN, _BODIES, _JD_MIN, _JD_MAX


def _validate_jd_range(jd_ut: float, jd_min: float, jd_max: float) -> None:
    if jd_ut < jd_min or jd_ut > jd_max:
        raise ValueError(
            f"Julian Day {jd_ut:.2f} is outside loaded NASA BSP kernel coverage "
            f"[{jd_min:.1f}, {jd_max:.1f}] (bundled de440s.bsp covers 1849-12-25 to 2150-01-21; "
            "set NASA_EPHE_PATH to de440.bsp for 1550-2650)."
        )


def _datetime_to_jd_ut(dt_utc: datetime) -> float:
    if dt_utc.tzinfo is None:
        dt_utc = dt_utc.replace(tzinfo=timezone.utc)
    else:
        dt_utc = dt_utc.astimezone(timezone.utc)
    return _J2000_JD + (dt_utc - _J2000_UTC).total_seconds() / 86400.0


def _iau2006_precession_deg(tt_jd: float) -> float:
    t_cent = (tt_jd - _J2000_JD) / 36525.0
    return (
        5028.796195 * t_cent
        + 1.1054348 * t_cent**2
        + 0.00007964 * t_cent**3
        - 0.000023857 * t_cent**4
        - 0.0000000383 * t_cent**5
    ) / 3600.0


def _ayanamsha_mean_deg(t: Any, mode_key: str) -> float:
    base = AYANAMSHA_BASELINES_J2000_TT[mode_key]
    if base is None:
        return 0.0
    return base + _iau2006_precession_deg(float(t.tt))


def _ecliptic_to_equatorial(lon_deg: float, lat_deg: float, eps_deg: float) -> tuple[float, float]:
    lam = math.radians(lon_deg)
    bet = math.radians(lat_deg)
    eps = math.radians(eps_deg)
    sin_dec = math.sin(bet) * math.cos(eps) + math.cos(bet) * math.sin(eps) * math.sin(lam)
    dec_rad = math.asin(max(-1.0, min(1.0, sin_dec)))
    y = math.sin(lam) * math.cos(eps) - math.tan(bet) * math.sin(eps)
    x = math.cos(lam)
    ra_deg = norm_deg(math.degrees(math.atan2(y, x)))
    return ra_deg, math.degrees(dec_rad)


def _compute_trop_asc_mc(t: Any, lat: float, lon: float) -> tuple[float, float]:
    _, eps_true_deg, _, _, _ = nutationlib.earth_tilt(t)
    ramc_deg = norm_deg(float(t.gast) * 15.0 + lon)
    ramc = math.radians(ramc_deg)
    eps = math.radians(eps_true_deg)
    lat_r = math.radians(lat)
    mc_trop = norm_deg(math.degrees(math.atan2(math.sin(ramc), math.cos(ramc) * math.cos(eps))))
    asc_trop = norm_deg(
        math.degrees(
            math.atan2(
                math.cos(ramc),
                -(math.sin(ramc) * math.cos(eps) + math.tan(lat_r) * math.sin(eps)),
            )
        )
    )
    return asc_trop, mc_trop


def _porphyry_cusps(asc_lon: float, mc_lon: float) -> list[float]:
    ic_lon = norm_deg(mc_lon + 180.0)
    desc_lon = norm_deg(asc_lon + 180.0)

    q1 = ((ic_lon - asc_lon) % 360.0) / 3.0
    q2 = ((desc_lon - ic_lon) % 360.0) / 3.0
    q3 = ((mc_lon - desc_lon) % 360.0) / 3.0
    q4 = ((asc_lon - mc_lon) % 360.0) / 3.0

    return [
        asc_lon,
        norm_deg(asc_lon + q1),
        norm_deg(asc_lon + 2.0 * q1),
        ic_lon,
        norm_deg(ic_lon + q2),
        norm_deg(ic_lon + 2.0 * q2),
        desc_lon,
        norm_deg(desc_lon + q3),
        norm_deg(desc_lon + 2.0 * q3),
        mc_lon,
        norm_deg(mc_lon + q4),
        norm_deg(mc_lon + 2.0 * q4),
    ]


def _mean_lunar_node_trop(tt_jd: float) -> tuple[float, float]:
    t_cent = (tt_jd - _J2000_JD) / 36525.0
    lon = (
        125.04455501
        - 1934.1361851 * t_cent
        + 0.0020762 * t_cent**2
        + (t_cent**3) / 467410.0
        - (t_cent**4) / 60616000.0
    ) % 360.0
    dlon_dt = (
        -1934.1361851
        + 2.0 * 0.0020762 * t_cent
        + 3.0 * (t_cent**2) / 467410.0
        - 4.0 * (t_cent**3) / 60616000.0
    )
    return lon, dlon_dt / 36525.0


def _true_lunar_node_trop(
    ts: Any, earth: Any, moon: Any, jd_ut: float, dh_days: float
) -> tuple[float, float]:
    t_vec = ts.ut1_jd([jd_ut - dh_days, jd_ut, jd_ut + dh_days])
    lons: list[float] = []
    for idx in range(3):
        ti = t_vec[idx]
        rel = (moon - earth).at(ti)
        rot = framelib.ecliptic_frame.rotation_at(ti)
        ang_mom = np.cross(rot @ rel.xyz.au, rot @ rel.velocity.au_per_d)
        lons.append(norm_deg(math.degrees(math.atan2(ang_mom[0], -ang_mom[1]))))
    d_lon = ((lons[2] - lons[0] + 180.0) % 360.0) - 180.0
    return lons[1], d_lon / (2.0 * dh_days)


def _compute_sun_events_nasa(
    ts: Any, earth: Any, sun: Any, jd_ut: float, lat: float, lon: float
) -> tuple[float, float, float]:
    try:
        obs = earth + wgs84.latlon(lat, lon)
        t0 = ts.ut1_jd(jd_ut - 1.5)
        t1 = ts.ut1_jd(jd_ut + 1.5)
        # Standard USNO upper limb + 34' refraction = -0.833333... deg
        horizon = -50.0 / 60.0
        t_rises, y_rises = almanac.find_risings(obs, sun, t0, t1, horizon_degrees=horizon)
        t_sets, y_sets = almanac.find_settings(obs, sun, t0, t1, horizon_degrees=horizon)

        rise_jds = sorted(float(tr.ut1) for tr, yr in zip(t_rises, y_rises) if yr)
        set_jds = sorted(float(ts_e.ut1) for ts_e, ys_e in zip(t_sets, y_sets) if ys_e)

        prev_rises = [r for r in rise_jds if r <= jd_ut]
        next_rises = [r for r in rise_jds if r > jd_ut]
        if not prev_rises or not next_rises:
            raise RuntimeError("Sunrise/next sunrise not bracketed at extreme latitude")

        sunrise_jd = prev_rises[-1]
        next_sunrise_jd = next_rises[0]

        sets_in_day = [s for s in set_jds if sunrise_jd < s < next_sunrise_jd]
        if sets_in_day:
            sunset_jd = sets_in_day[0]
        else:
            sets_after = [s for s in set_jds if s > sunrise_jd]
            sunset_jd = sets_after[0] if sets_after else (sunrise_jd + 0.5)

        return sunrise_jd, sunset_jd, next_sunrise_jd
    except Exception:
        # Polar latitude fallback: approximate 06:00 / 18:00 local solar time
        local_day_start = int(jd_ut + lon / 360.0) - lon / 360.0
        return local_day_start - 0.25, local_day_start + 0.25, local_day_start + 0.75


def compute_ephemeris_snapshot(
    dt_utc: datetime,
    lat: float,
    lon: float,
    ayanamsha: str = "lahiri",
    rahu_mode: str = "mean",
) -> dict[str, Any]:
    """Compute sidereal/tropical longitudes, speeds, Lagna, and Sripati cusps via NASA DE440s."""
    ts, earth, moon, sun, target_bodies, jd_min, jd_max = _get_engine()
    mode_key = ayanamsha.lower() if ayanamsha.lower() in AYANAMSHA_BASELINES_J2000_TT else "lahiri"

    jd_ut = _datetime_to_jd_ut(dt_utc)
    _validate_jd_range(jd_ut, jd_min, jd_max)

    dh_days = 1.0 / 1440.0  # 1-minute central difference
    t_vec = ts.ut1_jd([jd_ut - dh_days, jd_ut, jd_ut + dh_days])
    t_center = t_vec[1]

    ay_mean = _ayanamsha_mean_deg(t_center, mode_key)
    _, eps_true_deg, _, dpsi_arcsec, _ = nutationlib.earth_tilt(t_center)
    if mode_key == "tropical":
        ay_eff = 0.0
        ay_eff_vec = [0.0, 0.0, 0.0]
    else:
        ay_eff = ay_mean + float(dpsi_arcsec) / 3600.0
        ay_eff_vec = []
        for idx in range(3):
            ti = t_vec[idx]
            _, _, _, dpsi_i, _ = nutationlib.earth_tilt(ti)
            ay_eff_vec.append(_ayanamsha_mean_deg(ti, mode_key) + float(dpsi_i) / 3600.0)

    asc_trop, mc_trop = _compute_trop_asc_mc(t_center, lat, lon)
    lagna_lon = norm_deg(asc_trop - ay_eff)
    mc_lon = norm_deg(mc_trop - ay_eff)
    porphyry_cusps = _porphyry_cusps(lagna_lon, mc_lon)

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

    earth_at = earth.at(t_vec)
    for name, target in target_bodies.items():
        app = earth_at.observe(target).apparent()
        lat_ang, lon_ang, _ = app.frame_latlon(framelib.ecliptic_frame)
        ra_ang, dec_ang, _ = app.radec(epoch="date")

        trop_lons = lon_ang.degrees
        sid_lons = [float((trop_lons[idx] - ay_eff_vec[idx]) % 360.0) for idx in range(3)]
        d_lon = ((sid_lons[2] - sid_lons[0] + 180.0) % 360.0) - 180.0
        speed_deg = d_lon / (2.0 * dh_days)

        bodies[name] = {
            "longitude": sid_lons[1],
            "latitude": float(lat_ang.degrees[1]),
            "speed": float(speed_deg),
            "retrograde": bool(speed_deg < 0.0),
            "ra": float(ra_ang._degrees[1] % 360.0),
            "declination": float(dec_ang.degrees[1]),
        }

    r_mode = rahu_mode.lower()
    if r_mode == "true":
        node_trop_app, node_speed = _true_lunar_node_trop(ts, earth, moon, jd_ut, dh_days)
        rahu_lon = norm_deg(node_trop_app - ay_eff)
    else:
        node_trop_mean, node_speed = _mean_lunar_node_trop(float(t_center.tt))
        node_trop_app = norm_deg(node_trop_mean + float(dpsi_arcsec) / 3600.0)
        if mode_key == "tropical":
            rahu_lon = node_trop_app
        else:
            # Sidereal mean lunar node cancels nutation
            rahu_lon = norm_deg(node_trop_mean - ay_mean)

    rahu_ra, rahu_dec = _ecliptic_to_equatorial(node_trop_app, 0.0, float(eps_true_deg))
    ketu_trop = norm_deg(node_trop_app + 180.0)
    ketu_ra, ketu_dec = _ecliptic_to_equatorial(ketu_trop, 0.0, float(eps_true_deg))
    ketu_lon = norm_deg(rahu_lon + 180.0)

    bodies["Rahu"] = {
        "longitude": rahu_lon,
        "latitude": 0.0,
        "speed": float(node_speed),
        "retrograde": True,
        "ra": rahu_ra,
        "declination": rahu_dec,
    }
    bodies["Ketu"] = {
        "longitude": ketu_lon,
        "latitude": 0.0,
        "speed": float(node_speed),
        "retrograde": True,
        "ra": ketu_ra,
        "declination": ketu_dec,
    }

    sunrise_jd, sunset_jd, next_sunrise_jd = _compute_sun_events_nasa(ts, earth, sun, jd_ut, lat, lon)

    return {
        "jd_ut": jd_ut,
        "ayanamsha_mode": mode_key,
        "ayanamsha_deg": ay_mean,
        "rahu_mode": r_mode,
        "lagna_lon": lagna_lon,
        "mc_lon": mc_lon,
        "sripati_cusps": porphyry_cusps,
        "bodies": bodies,
        "sunrise_jd": sunrise_jd,
        "sunset_jd": sunset_jd,
        "next_sunrise_jd": next_sunrise_jd,
        "ephemeris_backend": "nasa",
        "ephemeris_label": "NASA JPL DE440s",
    }


def compute_ascendant_at_jd(
    jd_ut: float, lat: float, lon: float, ayanamsha: str = "lahiri"
) -> float:
    """Compute sidereal/tropical Lagna longitude at a Julian Day using Skyfield."""
    ts, _, _, _, _, jd_min, jd_max = _get_engine()
    _validate_jd_range(jd_ut, jd_min, jd_max)

    mode_key = ayanamsha.lower() if ayanamsha.lower() in AYANAMSHA_BASELINES_J2000_TT else "lahiri"
    t = ts.ut1_jd(jd_ut)
    ay_mean = _ayanamsha_mean_deg(t, mode_key)
    asc_trop, _ = _compute_trop_asc_mc(t, lat, lon)
    if mode_key == "tropical":
        return asc_trop
    _, _, _, dpsi_arcsec, _ = nutationlib.earth_tilt(t)
    ay_eff = ay_mean + float(dpsi_arcsec) / 3600.0
    return norm_deg(asc_trop - ay_eff)


def compute_sun_moon_longitudes_batch(
    jd_uts: Sequence[float], ayanamsha: str = "lahiri"
) -> list[tuple[float, float]]:
    """Compute vectorized sidereal/tropical (Sun, Moon) longitudes at multiple UT Julian Days."""
    if not jd_uts:
        return []
    ts, earth, moon, sun, _, jd_min, jd_max = _get_engine()
    jd_arr = np.asarray(jd_uts, dtype=float)
    _validate_jd_range(float(np.min(jd_arr)), jd_min, jd_max)
    _validate_jd_range(float(np.max(jd_arr)), jd_min, jd_max)

    mode_key = ayanamsha.lower() if ayanamsha.lower() in AYANAMSHA_BASELINES_J2000_TT else "lahiri"
    t_vec = ts.ut1_jd(jd_arr)
    earth_at = earth.at(t_vec)
    sun_trop = np.atleast_1d(earth_at.observe(sun).apparent().frame_latlon(framelib.ecliptic_frame)[1].degrees)
    moon_trop = np.atleast_1d(earth_at.observe(moon).apparent().frame_latlon(framelib.ecliptic_frame)[1].degrees)

    if mode_key == "tropical":
        return [
            (norm_deg(float(s)), norm_deg(float(m)))
            for s, m in zip(sun_trop, moon_trop)
        ]

    base = AYANAMSHA_BASELINES_J2000_TT[mode_key] or 0.0
    tt_arr = np.atleast_1d(t_vec.tt)
    t_cent = (tt_arr - _J2000_JD) / 36525.0
    prec_deg = (
        5028.796195 * t_cent
        + 1.1054348 * t_cent**2
        + 0.00007964 * t_cent**3
        - 0.000023857 * t_cent**4
        - 0.0000000383 * t_cent**5
    ) / 3600.0
    dpsi_arcsec = np.atleast_1d(nutationlib.earth_tilt(t_vec)[3])
    ay_eff = base + prec_deg + dpsi_arcsec / 3600.0
    sun_sid = np.mod(sun_trop - ay_eff, 360.0)
    moon_sid = np.mod(moon_trop - ay_eff, 360.0)
    return [(float(s), float(m)) for s, m in zip(sun_sid, moon_sid)]


def compute_sun_moon_longitudes(jd_ut: float, ayanamsha: str = "lahiri") -> tuple[float, float]:
    """Compute sidereal/tropical (Sun, Moon) longitudes at a single UT Julian Day."""
    return compute_sun_moon_longitudes_batch([jd_ut], ayanamsha=ayanamsha)[0]


def compute_year_sun_events_map(
    year: int, lat: float, lon: float, tz_name: str
) -> dict[str, tuple[float, float, float]]:
    """Vectorized annual sunrise/sunset/next_sunrise lookup map keyed by YYYY-MM-DD in tz_name."""
    ts, earth, _, sun, _, jd_min, jd_max = _get_engine()
    tz = ZoneInfo(tz_name)
    dt_start = datetime(year - 1, 11, 15, 0, 0, 0, tzinfo=timezone.utc)
    dt_end = datetime(year + 1, 2, 15, 0, 0, 0, tzinfo=timezone.utc)
    jd_start = max(jd_min, _datetime_to_jd_ut(dt_start))
    jd_end = min(jd_max, _datetime_to_jd_ut(dt_end))
    if jd_end <= jd_start:
        return {}

    obs = earth + wgs84.latlon(lat, lon)
    horizon = -50.0 / 60.0
    t_rises, y_rises = almanac.find_risings(obs, sun, ts.ut1_jd(jd_start), ts.ut1_jd(jd_end), horizon_degrees=horizon)
    t_sets, y_sets = almanac.find_settings(obs, sun, ts.ut1_jd(jd_start), ts.ut1_jd(jd_end), horizon_degrees=horizon)

    rise_jds = sorted(float(tr.ut1) for tr, yr in zip(t_rises, y_rises) if yr)
    set_jds = sorted(float(ts_e.ut1) for ts_e, ys_e in zip(t_sets, y_sets) if ys_e)

    out: dict[str, tuple[float, float, float]] = {}
    for idx in range(len(rise_jds) - 1):
        r_jd = rise_jds[idx]
        next_r_jd = rise_jds[idx + 1]
        if not (0.5 < (next_r_jd - r_jd) < 1.5):
            continue
        s_idx = bisect.bisect_right(set_jds, r_jd)
        if s_idx >= len(set_jds) or set_jds[s_idx] >= next_r_jd:
            continue
        s_jd = set_jds[s_idx]
        if not (0.0 < (s_jd - r_jd) < 1.5):
            continue
        d_local = (_J2000_UTC + timedelta(seconds=round((r_jd - _J2000_JD) * 86400.0))).astimezone(tz).date()
        out.setdefault(d_local.isoformat(), (r_jd, s_jd, next_r_jd))
    return out


def compute_day_sun_events(
    date_str: str, lat: float, lon: float, tz_name: str
) -> tuple[float, float, float]:
    """Compute (sunrise_jd, sunset_jd, next_sunrise_jd) for YYYY-MM-DD anchored at local noon."""
    ts, earth, _, sun, _, jd_min, jd_max = _get_engine()
    tz = ZoneInfo(tz_name)
    target_date = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    dt_noon = datetime(target_date.year, target_date.month, target_date.day, 12, 0, 0, tzinfo=tz)
    jd_noon = _datetime_to_jd_ut(dt_noon)
    _validate_jd_range(jd_noon, jd_min, jd_max)

    sunrise_jd, sunset_jd, next_sunrise_jd = _compute_sun_events_nasa(ts, earth, sun, jd_noon, lat, lon)
    sunrise_local = (_J2000_UTC + timedelta(seconds=round((sunrise_jd - _J2000_JD) * 86400.0))).astimezone(tz)
    if sunrise_local.date() != target_date:
        # Try re-anchoring if sunrise falls past noon (polar edge case)
        alt_noon = datetime(target_date.year, target_date.month, target_date.day, 18, 0, 0, tzinfo=tz)
        alt_rise, alt_set, alt_next = _compute_sun_events_nasa(ts, earth, sun, _datetime_to_jd_ut(alt_noon), lat, lon)
        alt_local = (_J2000_UTC + timedelta(seconds=round((alt_rise - _J2000_JD) * 86400.0))).astimezone(tz)
        if alt_local.date() == target_date:
            return alt_rise, alt_set, alt_next
    return sunrise_jd, sunset_jd, next_sunrise_jd

