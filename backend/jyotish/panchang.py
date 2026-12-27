"""Vedic Panchangam calculator: birth moment + full-day city Panchang with exact transitions, Horas, and Muhurtas."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Callable
from zoneinfo import ZoneInfo

from .constants import (
    MOVABLE_KARANAS,
    NAKSHATRAS,
    NITYA_YOGAS,
    RASHIS,
    TITHI_NAMES,
    VARA_NAMES,
    norm_deg,
)
from .ephemeris import (
    compute_day_sun_events,
    compute_sun_moon_longitudes_batch,
    datetime_to_jd_ut,
    get_ephemeris_backend,
    jd_ut_to_datetime,
)
from .tables import get_nakshatra_info

HINDU_MONTHS = [
    "Chaitra", "Vaishakha", "Jyeshtha", "Ashadha", "Shravana", "Bhadrapada",
    "Ashwin", "Kartika", "Margashirsha", "Pausha", "Magha", "Phalguna",
]

EPHEMERIS_CREDIT = "Public-domain NASA JPL DE440s ephemeris data; not affiliated with NASA."

# Classical daytime 8-octant tables indexed by sunrise weekday (Sun=0 .. Sat=6)
RAHU_OCTANT: dict[int, int] = {0: 8, 1: 2, 2: 7, 3: 5, 4: 6, 5: 4, 6: 3}
YAMA_OCTANT: dict[int, int] = {0: 5, 1: 4, 2: 3, 3: 2, 4: 1, 5: 7, 6: 6}
GULIKA_OCTANT: dict[int, int] = {0: 7, 1: 6, 2: 5, 3: 4, 4: 3, 5: 2, 6: 1}

# Chaldean planetary hour sequence starting from sunrise Vara lord
HORA_SEQUENCE: list[str] = ["Sun", "Venus", "Mercury", "Moon", "Saturn", "Jupiter", "Mars"]

VARA_COLOR_BONUS: dict[str, str] = {
    "Sun": "Saffron or warm gold (Surya/Sun day)",
    "Moon": "Crisp white or silver (Chandra/Moon day)",
    "Mars": "Coral red or terracotta (Mangal/Mars day)",
    "Mercury": "Emerald or forest green (Budha/Mercury day)",
    "Jupiter": "Mustard yellow or turmeric (Guru/Jupiter day)",
    "Venus": "Cream, pastel rose, or white (Shukra/Venus day)",
    "Saturn": "Navy blue or charcoal (Shani/Saturn day)",
}


def karana_from_half_tithi(half_tithi: int) -> str:
    """Map half-Tithi index (0..59) to classical Karana name."""
    ht = half_tithi % 60
    if ht == 0:
        return "Kimstughna"
    if ht == 57:
        return "Shakuni"
    if ht == 58:
        return "Chatushpada"
    if ht == 59:
        return "Naga"
    return MOVABLE_KARANAS[(ht - 1) % 7]


def _tithi_idx_from_lons(sun_lon: float, moon_lon: float) -> int:
    return min(int(norm_deg(moon_lon - sun_lon) // 12.0), 29)


def _nak_idx_from_lons(_sun_lon: float, moon_lon: float) -> int:
    return min(int(norm_deg(moon_lon) // (360.0 / 27.0)), 26)


def _yoga_idx_from_lons(sun_lon: float, moon_lon: float) -> int:
    return min(int(norm_deg(sun_lon + moon_lon) // (360.0 / 27.0)), 26)


def _karana_idx_from_lons(sun_lon: float, moon_lon: float) -> int:
    return min(int(norm_deg(moon_lon - sun_lon) // 6.0), 59)


def _moon_rashi_from_lons(_sun_lon: float, moon_lon: float) -> int:
    return int(norm_deg(moon_lon) // 30.0) % 12


def _fmt_local_time(dt_local: datetime, base_date: Any) -> str:
    t_str = dt_local.strftime("%I:%M %p").lstrip("0")
    if dt_local.date() > base_date:
        return f"{t_str} (+1d)"
    if dt_local.date() < base_date:
        return f"{t_str} (-1d)"
    return t_str


def _fmt_window(start_jd: float, end_jd: float, tz: ZoneInfo, base_date: Any) -> dict[str, Any]:
    s_dt = jd_ut_to_datetime(start_jd).astimezone(tz)
    e_dt = jd_ut_to_datetime(end_jd).astimezone(tz)
    return {
        "start_iso": s_dt.isoformat(),
        "end_iso": e_dt.isoformat(),
        "start_time": _fmt_local_time(s_dt, base_date),
        "end_time": _fmt_local_time(e_dt, base_date),
        "display": f"{_fmt_local_time(s_dt, base_date)} – {_fmt_local_time(e_dt, base_date)}",
    }


def _signed_phase(sun_lon: float, moon_lon: float) -> float:
    """Signed Moon-Sun phase difference wrapped cleanly in (-180, 180]. New Moon is 0 (- to +)."""
    return ((moon_lon - sun_lon + 180.0) % 360.0) - 180.0


def _solve_brackets_batch(
    brackets: list[tuple[float, float, int, int, Callable[[float, float], int]]],
    ayanamsha: str,
    backend: str,
    tol_days: float = 10.0 / 86400.0,
) -> list[float]:
    """Refine multiple transition intervals concurrently using 8-way vectorized sub-grid subdivision."""
    if not brackets:
        return []
    k_divs = 8
    state = [[lo, hi, vlo, vhi, fn] for (lo, hi, vlo, vhi, fn) in brackets]
    max_iters = 8  # 1h / 8^3 = 7.03s <= 10s tol in just 3 batch calls
    for _ in range(max_iters):
        active_indices = [i for i, item in enumerate(state) if (item[1] - item[0]) > tol_days]
        if not active_indices:
            break
        sample_jds: list[float] = []
        for i in active_indices:
            lo, hi = state[i][0], state[i][1]
            step = (hi - lo) / k_divs
            sample_jds.extend(lo + j * step for j in range(1, k_divs))
        lons = compute_sun_moon_longitudes_batch(sample_jds, ayanamsha=ayanamsha, backend=backend)
        stride = k_divs - 1
        for pos, idx in enumerate(active_indices):
            lo, hi, vlo, _, fn = state[idx]
            step = (hi - lo) / k_divs
            prev_t = lo
            base = pos * stride
            updated = False
            for j in range(stride):
                cur_t = lo + (j + 1) * step
                s_lon, m_lon = lons[base + j]
                if fn(s_lon, m_lon) != vlo:
                    state[idx][0] = prev_t
                    state[idx][1] = cur_t
                    updated = True
                    break
                prev_t = cur_t
            if not updated:
                state[idx][0] = prev_t
    return [(item[0] + item[1]) * 0.5 for item in state]


@lru_cache(maxsize=32)
def _cached_year_new_moons(
    year: int,
    ayanamsha: str,
    backend: str,
) -> tuple[tuple[float, int], ...]:
    """Compute (new_moon_jd, amanta_idx) tuples covering [year-01-01 - 34d .. year-12-31 + 34d]."""
    start_dt = datetime(year, 1, 1, 0, 0, tzinfo=timezone.utc) - timedelta(days=34)
    end_dt = datetime(year, 12, 31, 23, 59, tzinfo=timezone.utc) + timedelta(days=34)
    jd0 = datetime_to_jd_ut(start_dt)
    jd1 = datetime_to_jd_ut(end_dt)

    n_pts = int(jd1 - jd0) + 2
    grid_jds = [jd0 + float(i) for i in range(n_pts)]
    grid_lons = compute_sun_moon_longitudes_batch(grid_jds, ayanamsha=ayanamsha, backend=backend)

    brackets: list[list[float]] = []
    for i in range(len(grid_jds) - 1):
        d0 = _signed_phase(*grid_lons[i])
        d1 = _signed_phase(*grid_lons[i + 1])
        if d0 < 0.0 <= d1:
            brackets.append([grid_jds[i], grid_jds[i + 1]])

    if not brackets:
        return ()

    # 8-way vectorized refinement: 5 iterations shrinks 1 day -> 86400 / 8^5 = 2.64s
    k_divs = 8
    stride = k_divs - 1
    for _ in range(5):
        sample_jds: list[float] = []
        for lo, hi in brackets:
            step = (hi - lo) / k_divs
            sample_jds.extend(lo + j * step for j in range(1, k_divs))
        lons = compute_sun_moon_longitudes_batch(sample_jds, ayanamsha=ayanamsha, backend=backend)
        for pos, item in enumerate(brackets):
            lo, hi = item[0], item[1]
            step = (hi - lo) / k_divs
            prev_t = lo
            base = pos * stride
            updated = False
            for j in range(stride):
                cur_t = lo + (j + 1) * step
                if _signed_phase(*lons[base + j]) >= 0.0:
                    item[0] = prev_t
                    item[1] = cur_t
                    updated = True
                    break
                prev_t = cur_t
            if not updated:
                item[0] = prev_t

    raw_nms = [0.5 * (lo + hi) for lo, hi in brackets]
    dedup_nms: list[float] = []
    for nm in raw_nms:
        if not dedup_nms or (nm - dedup_nms[-1]) > 20.0:
            dedup_nms.append(nm)

    nm_lons = compute_sun_moon_longitudes_batch(dedup_nms, ayanamsha=ayanamsha, backend=backend)
    out: list[tuple[float, int]] = []
    for nm_jd, (nm_sun, _) in zip(dedup_nms, nm_lons):
        nm_sun_sign = int(nm_sun // 30.0) % 12
        amanta_idx = (nm_sun_sign + 1) % 12
        out.append((nm_jd, amanta_idx))
    return tuple(out)


def _resolve_amanta_lunar_month(
    sunrise_jd: float,
    tithi_idx: int,
    sun_lon: float,
    moon_lon: float,
    ayanamsha: str,
    backend: str,
) -> tuple[int, str, str]:
    """Compute true Amanta & Purnimanta lunar months from the preceding Amavasya solar rashi."""
    elong = norm_deg(moon_lon - sun_lon)
    # Approximate days since New Moon (mean synodic month ~29.53059 days, mean motion ~12.19 deg/day)
    est_days_ago = max(0.0, elong / 12.19075)
    approx_new_moon = sunrise_jd - est_days_ago

    year = jd_ut_to_datetime(sunrise_jd).year
    cached_nms = _cached_year_new_moons(year, ayanamsha, backend)
    amanta_idx: int | None = None
    if cached_nms:
        best_nm, best_amanta = min(cached_nms, key=lambda pair: abs(pair[0] - approx_new_moon))
        if abs(best_nm - approx_new_moon) <= 2.5:
            amanta_idx = best_amanta

    if amanta_idx is None:
        # Fallback: refine last Amavasya crossing using a tight local 5-point bracket
        probes = [approx_new_moon - 1.5 + 0.75 * i for i in range(5)]
        probe_lons = compute_sun_moon_longitudes_batch(probes, ayanamsha=ayanamsha, backend=backend)

        lo_jd, hi_jd = probes[0], probes[-1]
        for k in range(len(probes) - 1):
            d0 = _signed_phase(*probe_lons[k])
            d1 = _signed_phase(*probe_lons[k + 1])
            if d0 <= 0.0 <= d1:
                lo_jd, hi_jd = probes[k], probes[k + 1]
                break

        for _ in range(12):
            mid = 0.5 * (lo_jd + hi_jd)
            s_m, m_m = compute_sun_moon_longitudes_batch([mid], ayanamsha=ayanamsha, backend=backend)[0]
            if _signed_phase(s_m, m_m) < 0.0:
                lo_jd = mid
            else:
                hi_jd = mid
        new_moon_jd = 0.5 * (lo_jd + hi_jd)
        nm_sun, _ = compute_sun_moon_longitudes_batch([new_moon_jd], ayanamsha=ayanamsha, backend=backend)[0]
        nm_sun_sign = int(nm_sun // 30.0) % 12
        amanta_idx = (nm_sun_sign + 1) % 12

    # During Shukla Paksha (0..14), Purnimanta == Amanta; during Krishna Paksha (15..29), Purnimanta is +1
    purnimanta_idx = amanta_idx if tithi_idx < 15 else (amanta_idx + 1) % 12
    return amanta_idx, HINDU_MONTHS[amanta_idx], HINDU_MONTHS[purnimanta_idx]


def compute_panchang(
    ephe: dict[str, Any],
    dt_local: datetime,
    tz_name: str,
) -> dict[str, Any]:
    """Compute classical 5-limb Birth Panchangam + sunrise/sunset in local timezone."""
    sun_lon = ephe["bodies"]["Sun"]["longitude"]
    moon_lon = ephe["bodies"]["Moon"]["longitude"]

    # 1. Tithi (12 deg Moon-Sun elongation)
    diff = norm_deg(moon_lon - sun_lon)
    tithi_idx = min(int(diff // 12.0), 29)
    paksha = "Shukla Paksha" if tithi_idx < 15 else "Krishna Paksha"
    tithi_elapsed = round(((diff % 12.0) / 12.0) * 100.0, 1)

    # 2. Nakshatra (Moon's sidereal longitude)
    nak = get_nakshatra_info(moon_lon)

    # 3. Nitya Yoga ((Sun + Moon) / 13 deg 20 min)
    yoga_sum = norm_deg(sun_lon + moon_lon)
    yoga_span = 360.0 / 27.0
    yoga_idx = min(int(yoga_sum // yoga_span), 26)
    yoga_elapsed = round(((yoga_sum % yoga_span) / yoga_span) * 100.0, 1)

    # 4. Karana (half-Tithi = 6 deg elongation, 60 half-tithis in lunar month)
    half_tithi = min(int(diff // 6.0), 59)
    karana_name = karana_from_half_tithi(half_tithi)

    # 5. Vara (Vedic weekday starting at sunrise)
    tz = ZoneInfo(tz_name)
    sunrise_local = jd_ut_to_datetime(ephe["sunrise_jd"]).astimezone(tz)
    sunset_local = jd_ut_to_datetime(ephe["sunset_jd"]).astimezone(tz)
    wd_sun0 = (sunrise_local.weekday() + 1) % 7
    vara_sa, vara_en, vara_lord = VARA_NAMES[wd_sun0]

    # Lunar month approximation from Sun's rashi (backwards compatible)
    sun_sign = int(sun_lon // 30.0) % 12
    moon_sign = int(moon_lon // 30.0) % 12
    masa_idx = (sun_sign + 1) % 12

    return {
        "vara": f"{vara_sa} ({vara_en})",
        "vara_lord": vara_lord,
        "tithi": TITHI_NAMES[tithi_idx],
        "tithi_number": (tithi_idx % 15) + 1,
        "paksha": paksha,
        "tithi_elapsed_pct": tithi_elapsed,
        "nakshatra": nak["name"],
        "nakshatra_pada": nak["pada"],
        "nakshatra_lord": nak["lord"],
        "gana": nak["gana"],
        "yoga": NITYA_YOGAS[yoga_idx],
        "yoga_elapsed_pct": yoga_elapsed,
        "karana": karana_name,
        "sunrise": sunrise_local.strftime("%I:%M:%S %p"),
        "sunset": sunset_local.strftime("%I:%M:%S %p"),
        "lunar_month_amanta": HINDU_MONTHS[masa_idx],
        "sun_sign": f"{RASHIS[sun_sign]['sanskrit']} ({RASHIS[sun_sign]['english']})",
        "moon_sign": f"{RASHIS[moon_sign]['sanskrit']} ({RASHIS[moon_sign]['english']})",
    }


def compute_day_panchang(
    date_str: str,
    lat: float,
    lon: float,
    tz_name: str,
    city_label: str = "",
    ayanamsha: str = "lahiri",
    *,
    backend: str | None = None,
    include_upcoming_festivals: bool = True,
) -> dict[str, Any]:
    """Compute a complete Vedic Day Panchang for a Gregorian date and city."""
    selected_backend = get_ephemeris_backend(backend)
    tz = ZoneInfo(tz_name)
    target_date = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()

    sunrise_jd, sunset_jd, next_sunrise_jd = compute_day_sun_events(
        date_str=date_str, lat=lat, lon=lon, tz_name=tz_name, backend=selected_backend
    )
    sunrise_local = jd_ut_to_datetime(sunrise_jd).astimezone(tz)
    sunset_local = jd_ut_to_datetime(sunset_jd).astimezone(tz)
    next_sunrise_local = jd_ut_to_datetime(next_sunrise_jd).astimezone(tz)

    # Search slightly beyond next_sunrise_jd (+36h from sunrise) so ongoing limbs get exact end-times
    horizon_end_jd = sunrise_jd + 1.5
    step_days = 1.0 / 24.0  # 1-hour grid -> 37 points in 1 batch call
    n_steps = int((horizon_end_jd - sunrise_jd) / step_days) + 1
    grid_jds = [min(sunrise_jd + i * step_days, horizon_end_jd) for i in range(n_steps)]
    if abs(next_sunrise_jd - grid_jds[0]) > 1e-6 and not any(abs(g - next_sunrise_jd) < 1e-4 for g in grid_jds):
        grid_jds.append(next_sunrise_jd)
        grid_jds.sort()

    grid_lons = compute_sun_moon_longitudes_batch(grid_jds, ayanamsha=ayanamsha, backend=selected_backend)

    # Detect all transition brackets across all 5 limbs cleanly
    limb_specs: list[tuple[str, Callable[[float, float], int]]] = [
        ("tithi", _tithi_idx_from_lons),
        ("nakshatra", _nak_idx_from_lons),
        ("yoga", _yoga_idx_from_lons),
        ("karana", _karana_idx_from_lons),
        ("moon_rashi", _moon_rashi_from_lons),
    ]
    brackets: list[tuple[float, float, int, int, Callable[[float, float], int]]] = []
    bracket_meta: list[tuple[str, int, int]] = []

    vals_by_limb: dict[str, list[int]] = {}
    for limb_key, fn in limb_specs:
        vals = [fn(s_lon, m_lon) for (s_lon, m_lon) in grid_lons]
        vals_by_limb[limb_key] = vals
        for i in range(len(grid_jds) - 1):
            if vals[i] != vals[i + 1]:
                brackets.append((grid_jds[i], grid_jds[i + 1], vals[i], vals[i + 1], fn))
                bracket_meta.append((limb_key, vals[i], vals[i + 1]))

    trans_jds = _solve_brackets_batch(brackets, ayanamsha=ayanamsha, backend=selected_backend)

    trans_by_limb: dict[str, list[tuple[float, int, int]]] = {k: [] for k, _ in limb_specs}
    for (limb_key, v_before, v_after), t_jd in zip(bracket_meta, trans_jds):
        trans_by_limb[limb_key].append((t_jd, v_before, v_after))
    for limb_key in trans_by_limb:
        trans_by_limb[limb_key].sort(key=lambda x: x[0])

    def _build_segments(limb_key: str, formatter: Callable[[int], dict[str, Any]]) -> list[dict[str, Any]]:
        start_val = vals_by_limb[limb_key][0]
        events = trans_by_limb[limb_key]
        segments: list[dict[str, Any]] = []
        cur_start = sunrise_jd
        cur_val = start_val

        # Walk events chronologically until we pass next_sunrise_jd
        for ev_jd, _, v_after in events:
            if ev_jd <= cur_start:
                cur_val = v_after
                continue
            ev_dt = jd_ut_to_datetime(ev_jd).astimezone(tz)
            seg = formatter(cur_val)
            seg["index"] = cur_val
            seg["start_iso"] = jd_ut_to_datetime(cur_start).astimezone(tz).isoformat()
            seg["end_iso"] = ev_dt.isoformat()
            seg["end_time"] = _fmt_local_time(ev_dt, target_date)
            seg["ends_next_day"] = ev_dt.date() > target_date
            segments.append(seg)
            cur_start = ev_jd
            cur_val = v_after
            if ev_jd >= next_sunrise_jd:
                break

        if not segments or cur_start < next_sunrise_jd:
            # Final segment didn't end within +36h horizon (e.g. Moon Rashi ~54h)
            seg = formatter(cur_val)
            seg["index"] = cur_val
            seg["start_iso"] = jd_ut_to_datetime(cur_start).astimezone(tz).isoformat()
            seg["end_iso"] = None
            seg["end_time"] = "All day"
            seg["ends_next_day"] = True
            segments.append(seg)
        return segments

    tithis = _build_segments(
        "tithi",
        lambda idx: {
            "name": TITHI_NAMES[idx],
            "number": (idx % 15) + 1,
            "paksha": "Shukla" if idx < 15 else "Krishna",
            "full_name": f"{'Shukla' if idx < 15 else 'Krishna'} {TITHI_NAMES[idx]}",
        },
    )
    nakshatras = _build_segments(
        "nakshatra",
        lambda idx: {
            "name": NAKSHATRAS[idx]["name"],
            "lord": NAKSHATRAS[idx]["lord"],
            "deity": NAKSHATRAS[idx]["deity"],
            "gana": NAKSHATRAS[idx]["gana"],
        },
    )
    yogas = _build_segments("yoga", lambda idx: {"name": NITYA_YOGAS[idx]})
    karanas = _build_segments("karana", lambda idx: {"name": karana_from_half_tithi(idx)})
    moon_rashis = _build_segments(
        "moon_rashi",
        lambda idx: {
            "sanskrit": RASHIS[idx]["sanskrit"],
            "english": RASHIS[idx]["english"],
            "lord": RASHIS[idx]["lord"],
            "display": f"{RASHIS[idx]['sanskrit']} ({RASHIS[idx]['english']})",
        },
    )

    # Vara, Sun sign, Lunar Months at Sunrise
    wd_sun0 = (sunrise_local.weekday() + 1) % 7
    vara_sa, vara_en, vara_lord = VARA_NAMES[wd_sun0]
    sun_lon_sr, moon_lon_sr = grid_lons[0]
    sun_rashi_idx = int(sun_lon_sr // 30.0) % 12
    sunrise_tithi_idx = vals_by_limb["tithi"][0]
    amanta_idx, lunar_month_amanta, lunar_month_purnimanta = _resolve_amanta_lunar_month(
        sunrise_jd=sunrise_jd,
        tithi_idx=sunrise_tithi_idx,
        sun_lon=sun_lon_sr,
        moon_lon=moon_lon_sr,
        ayanamsha=ayanamsha,
        backend=selected_backend,
    )

    # Daytime & Nighttime Vedic Time Windows
    day_span = sunset_jd - sunrise_jd
    night_span = next_sunrise_jd - sunset_jd
    day_oct = day_span / 8.0

    rahu_slot = RAHU_OCTANT[wd_sun0] - 1
    yama_slot = YAMA_OCTANT[wd_sun0] - 1
    gulika_slot = GULIKA_OCTANT[wd_sun0] - 1

    rahu_kaal = _fmt_window(sunrise_jd + rahu_slot * day_oct, sunrise_jd + (rahu_slot + 1) * day_oct, tz, target_date)
    yamaganda = _fmt_window(sunrise_jd + yama_slot * day_oct, sunrise_jd + (yama_slot + 1) * day_oct, tz, target_date)
    gulika_kaal = _fmt_window(sunrise_jd + gulika_slot * day_oct, sunrise_jd + (gulika_slot + 1) * day_oct, tz, target_date)

    # 8th of 15 daytime Muhurtas = Abhijit Muhurta
    day_muh = day_span / 15.0
    abhijit_window = _fmt_window(sunrise_jd + 7.0 * day_muh, sunrise_jd + 8.0 * day_muh, tz, target_date)
    abhijit_window["wednesday_caution"] = (wd_sun0 == 3)

    # Brahma Muhurta: 96m to 48m before sunrise
    brahma_window = _fmt_window(sunrise_jd - 96.0 / 1440.0, sunrise_jd - 48.0 / 1440.0, tz, target_date)

    # 24 Planetary Horas (12 day + 12 night)
    start_hora_idx = HORA_SEQUENCE.index(vara_lord)
    day_hora_len = day_span / 12.0
    night_hora_len = night_span / 12.0
    benefic_lords = {"Jupiter", "Venus", "Mercury", "Moon"}

    horas: list[dict[str, Any]] = []
    for h_idx in range(24):
        lord = HORA_SEQUENCE[(start_hora_idx + h_idx) % 7]
        if h_idx < 12:
            h_start = sunrise_jd + h_idx * day_hora_len
            h_end = sunrise_jd + (h_idx + 1) * day_hora_len
            period = "Day"
        else:
            n_idx = h_idx - 12
            h_start = sunset_jd + n_idx * night_hora_len
            h_end = sunset_jd + (n_idx + 1) * night_hora_len
            period = "Night"
        w = _fmt_window(h_start, h_end, tz, target_date)
        w["index"] = h_idx + 1
        w["lord"] = lord
        w["period"] = period
        w["quality"] = "Auspicious" if lord in benefic_lords else "Mixed / Cautious"
        horas.append(w)

    # Optional upcoming 14-day festival & US-vs-India split alerts
    upcoming_festivals: list[dict[str, Any]] = []
    if include_upcoming_festivals:
        from .festivals import get_upcoming_festivals

        upcoming_festivals = get_upcoming_festivals(
            date_str=target_date.isoformat(),
            lat=lat,
            lon=lon,
            tz_name=tz_name,
            days_ahead=14,
            backend=selected_backend,
        )

    day_dur_sec = round(day_span * 86400.0)
    dh, dm = divmod(day_dur_sec // 60, 60)

    return {
        "date": target_date.isoformat(),
        "date_display": target_date.strftime("%a, %b %d, %Y"),
        "city_label": city_label or f"{lat:.2f}, {lon:.2f}",
        "lat": round(lat, 5),
        "lon": round(lon, 5),
        "timezone": tz_name,
        "utc_offset": sunrise_local.strftime("%z"),
        "tz_abbr": sunrise_local.strftime("%Z"),
        "ayanamsha": ayanamsha,
        "sunrise_iso": sunrise_local.isoformat(),
        "sunset_iso": sunset_local.isoformat(),
        "next_sunrise_iso": next_sunrise_local.isoformat(),
        "sunrise": sunrise_local.strftime("%I:%M %p").lstrip("0"),
        "sunset": sunset_local.strftime("%I:%M %p").lstrip("0"),
        "next_sunrise": next_sunrise_local.strftime("%I:%M %p").lstrip("0"),
        "day_length": f"{dh}h {dm:02d}m",
        "vara": {
            "sanskrit": vara_sa,
            "english": vara_en,
            "lord": vara_lord,
            "weekday_sun0": wd_sun0,
            "color_bonus": VARA_COLOR_BONUS[vara_lord],
        },
        "lunar_month": {
            "index": amanta_idx,
            "amanta": lunar_month_amanta,
            "purnimanta": lunar_month_purnimanta,
        },
        "sun_sign": {
            "index": sun_rashi_idx,
            "sanskrit": RASHIS[sun_rashi_idx]["sanskrit"],
            "english": RASHIS[sun_rashi_idx]["english"],
            "display": f"{RASHIS[sun_rashi_idx]['sanskrit']} ({RASHIS[sun_rashi_idx]['english']})",
        },
        "tithis": tithis,
        "nakshatras": nakshatras,
        "yogas": yogas,
        "karanas": karanas,
        "moon_rashis": moon_rashis,
        "windows": {
            "brahma_muhurta": brahma_window,
            "abhijit_muhurta": abhijit_window,
            "rahu_kaal": rahu_kaal,
            "yamaganda": yamaganda,
            "gulika_kaal": gulika_kaal,
        },
        "horas": horas,
        "upcoming_festivals": upcoming_festivals,
        "ephemeris_credit": EPHEMERIS_CREDIT,
    }
