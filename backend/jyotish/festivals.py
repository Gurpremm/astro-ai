"""Astronomical Hindu festival, Ekadashi (Smartha/Vaishnava), and US-vs-India date split detector."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from .constants import norm_deg
from .ephemeris import (
    compute_day_sun_events,
    compute_sun_moon_longitudes_batch,
    datetime_to_jd_ut,
    get_cached_year_sun_events_map,
    get_ephemeris_backend,
    jd_ut_to_datetime,
)
from .panchang import HINDU_MONTHS

NEW_DELHI_REF = (28.6139, 77.2090, "Asia/Kolkata")

EKADASHI_NAMES: dict[tuple[int, bool], tuple[str, str]] = {
    (0, True): ("Kamada Ekadashi", "kamada-ekadashi"),
    (0, False): ("Varuthini Ekadashi", "varuthini-ekadashi"),
    (1, True): ("Mohini Ekadashi", "mohini-ekadashi"),
    (1, False): ("Apara Ekadashi", "apara-ekadashi"),
    (2, True): ("Nirjala Ekadashi", "nirjala-ekadashi"),
    (2, False): ("Yogini Ekadashi", "yogini-ekadashi"),
    (3, True): ("Devshayani Ekadashi", "devshayani-ekadashi"),
    (3, False): ("Kamika Ekadashi", "kamika-ekadashi"),
    (4, True): ("Shravana Putrada Ekadashi", "shravana-putrada-ekadashi"),
    (4, False): ("Aja Ekadashi", "aja-ekadashi"),
    (5, True): ("Parivartini Ekadashi", "parivartini-ekadashi"),
    (5, False): ("Indira Ekadashi", "indira-ekadashi"),
    (6, True): ("Papankusha Ekadashi", "papankusha-ekadashi"),
    (6, False): ("Rama Ekadashi", "rama-ekadashi"),
    (7, True): ("Devutthana Ekadashi", "devutthana-ekadashi"),
    (7, False): ("Utpanna Ekadashi", "utpanna-ekadashi"),
    (8, True): ("Vaikuntha / Mokshada Ekadashi", "vaikuntha-ekadashi"),
    (8, False): ("Saphala Ekadashi", "saphala-ekadashi"),
    (9, True): ("Pausha Putrada Ekadashi", "pausha-putrada-ekadashi"),
    (9, False): ("Shattila Ekadashi", "shattila-ekadashi"),
    (10, True): ("Jaya Ekadashi", "jaya-ekadashi"),
    (10, False): ("Vijaya Ekadashi", "vijaya-ekadashi"),
    (11, True): ("Amalaki Ekadashi", "amalaki-ekadashi"),
    (11, False): ("Papmochani Ekadashi", "papmochani-ekadashi"),
}

FESTIVAL_SLUG_ALIASES: dict[str, str] = {
    "ekadashi": "ekadashi",
    "vaikuntha-ekadashi": "vaikuntha-ekadashi",
    "makar-sankranti": "makar-sankranti",
    "pongal": "makar-sankranti",
    "pausha-purnima": "pausha-purnima",
    "thaipusam": "pausha-purnima",
    "mauni-amavasya": "mauni-amavasya",
    "vasant-panchami": "vasant-panchami",
    "basant-panchami": "vasant-panchami",
    "maha-shivaratri": "maha-shivaratri",
    "holi": "holi",
    "ugadi": "ugadi",
    "ram-navami": "ram-navami",
    "akshaya-tritiya": "akshaya-tritiya",
    "raksha-bandhan": "raksha-bandhan",
    "janmashtami": "janmashtami",
    "krishna-janmashtami": "janmashtami",
    "ganesh-chaturthi": "ganesh-chaturthi",
    "navratri": "sharad-navratri",
    "sharad-navratri": "sharad-navratri",
    "dussehra": "dussehra",
    "diwali": "diwali",
}

VALID_FESTIVAL_SLUGS: frozenset[str] = frozenset(
    {slug for _, slug in EKADASHI_NAMES.values()}
    | set(FESTIVAL_SLUG_ALIASES.keys())
    | set(FESTIVAL_SLUG_ALIASES.values())
    | {f"{m.lower()}-purnima" for m in HINDU_MONTHS}
    | {f"{m.lower()}-amavasya" for m in HINDU_MONTHS}
    | {"guru-purnima"}
)


def resolve_canonical_festival_slug(slug: str) -> str | None:
    """Resolve a festival slug or alias strictly against the known registry."""
    clean = (slug or "").strip().lower().replace("_", "-")
    canonical = FESTIVAL_SLUG_ALIASES.get(clean, clean)
    return canonical if canonical in VALID_FESTIVAL_SLUGS else None


def _signed_angle_diff(a: float, target: float) -> float:
    return ((a - target + 180.0) % 360.0) - 180.0


def _solve_targets_batch(
    tasks: list[tuple[float, float, float, str]],
    backend: str,
    tol_days: float = 15.0 / 86400.0,
) -> list[float]:
    """Batch-bisect [(lo_jd, hi_jd, target_deg, 'elong'|'sun'), ...] concurrently."""
    if not tasks:
        return []
    state = [[lo, hi, tgt, mode] for (lo, hi, tgt, mode) in tasks]
    for _ in range(24):
        active = [i for i, item in enumerate(state) if (item[1] - item[0]) > tol_days]
        if not active:
            break
        mids = [0.5 * (state[i][0] + state[i][1]) for i in active]
        lons = compute_sun_moon_longitudes_batch(mids, backend=backend)
        for idx, (s_lon, m_lon) in zip(active, lons):
            lo, hi, tgt, mode = state[idx]
            mid = 0.5 * (lo + hi)
            val = norm_deg(m_lon - s_lon) if mode == "elong" else s_lon
            if _signed_angle_diff(val, tgt) < 0.0:
                state[idx][0] = mid
            else:
                state[idx][1] = mid
    return [0.5 * (item[0] + item[1]) for item in state]


def _lookup_sun_events(
    d_iso: str,
    lat_r: float,
    lon_r: float,
    tz_name: str,
    backend: str,
    sun_map: Mapping[str, tuple[float, float, float]] | None = None,
) -> tuple[float, float, float]:
    if sun_map:
        hit = sun_map.get(d_iso)
        if hit is not None:
            return hit
    return _sun_events_cached(d_iso, lat_r, lon_r, tz_name, backend)


@lru_cache(maxsize=4096)
def _sun_events_cached(date_str: str, lat_r: float, lon_r: float, tz_name: str, backend: str) -> tuple[float, float, float]:
    return compute_day_sun_events(date_str, lat_r, lon_r, tz_name, backend=backend)


def _fmt_dt(jd: float, tz: ZoneInfo) -> str:
    return jd_ut_to_datetime(jd).astimezone(tz).strftime("%I:%M %p").lstrip("0")


def _fmt_dt_full(jd: float, tz: ZoneInfo) -> str:
    dt = jd_ut_to_datetime(jd).astimezone(tz)
    return f"{dt.strftime('%b %d, %I:%M %p')} {dt.strftime('%Z')}".replace(" 0", " ")


@lru_cache(maxsize=16)
def _cached_year_astronomical_events(year: int, backend: str) -> dict[str, Any]:
    """Compute all New Moons, Sun/Sankranti crossings, and lunar-month festival tithi instants once per year."""
    start_dt = datetime(year, 1, 1, 0, 0, tzinfo=ZoneInfo("UTC")) - timedelta(days=34)
    end_dt = datetime(year, 12, 31, 23, 59, tzinfo=ZoneInfo("UTC")) + timedelta(days=34)
    jd0 = datetime_to_jd_ut(start_dt)
    jd1 = datetime_to_jd_ut(end_dt)

    # 1. Single 6h annual grid (~1,730 points in 1 batch)
    step = 0.25
    n = int((jd1 - jd0) / step) + 2
    jds = [jd0 + i * step for i in range(n)]
    lons = compute_sun_moon_longitudes_batch(jds, backend=backend)
    elong_list = [norm_deg(m - s) for (s, m) in lons]

    # Bracket all New Moons & Makar Sankranti (Sun crossing 270 deg)
    nm_brackets: list[tuple[float, float, float, str]] = []
    sank_bracket: tuple[float, float, float, str] | None = None
    for i in range(len(jds) - 1):
        d0 = _signed_angle_diff(elong_list[i], 0.0)
        d1 = _signed_angle_diff(elong_list[i + 1], 0.0)
        if d0 < 0.0 <= d1:
            nm_brackets.append((jds[i], jds[i + 1], 0.0, "elong"))

        if sank_bracket is None:
            s0 = _signed_angle_diff(lons[i][0], 270.0)
            s1 = _signed_angle_diff(lons[i + 1][0], 270.0)
            if s0 < 0.0 <= s1:
                jd_utc_approx = jd_ut_to_datetime(jds[i])
                if jd_utc_approx.year == year and jd_utc_approx.month == 1:
                    sank_bracket = (jds[i], jds[i + 1], 270.0, "sun")

    solve_list = list(nm_brackets)
    if sank_bracket:
        solve_list.append(sank_bracket)
    solved_nm = _solve_targets_batch(solve_list, backend=backend)

    sank_jd = solved_nm.pop() if sank_bracket else None
    new_moons: list[float] = []
    for nm in solved_nm:
        if not new_moons or (nm - new_moons[-1]) > 20.0:
            new_moons.append(nm)

    # 2. Identify each lunar month's Sun Rashi and collect all required tithi boundary crossings in 1 batch
    nm_probe_jds = []
    for idx in range(len(new_moons) - 1):
        nm_probe_jds.extend([new_moons[idx] + 0.01, new_moons[idx + 1] - 0.01])
    nm_probe_lons = compute_sun_moon_longitudes_batch(nm_probe_jds, backend=backend)

    cycles: list[dict[str, Any]] = []
    tithi_tasks: list[tuple[float, float, float, str]] = []
    seen_major: set[tuple[int, str]] = set()

    def queue_tithi_span(nm_a: float, nm_b: float, t_idx: int, need_next_end: bool = False) -> tuple[int | None, int | None, int | None]:
        span = nm_b - nm_a
        lo_idx = hi_idx = next_idx = None
        if t_idx > 0:
            a = nm_a + max(0.0, (t_idx / 30.0) - 0.08) * span
            b = nm_a + min(1.0, (t_idx / 30.0) + 0.08) * span
            lo_idx = len(tithi_tasks)
            tithi_tasks.append((a, b, (t_idx * 12.0) % 360.0, "elong"))
        if t_idx < 29:
            a = nm_a + max(0.0, ((t_idx + 1) / 30.0) - 0.08) * span
            b = nm_a + min(1.0, ((t_idx + 1) / 30.0) + 0.08) * span
            hi_idx = len(tithi_tasks)
            tithi_tasks.append((a, b, ((t_idx + 1) * 12.0) % 360.0, "elong"))
        if need_next_end and t_idx + 2 <= 29:
            a = nm_a + max(0.0, ((t_idx + 2) / 30.0) - 0.08) * span
            b = nm_a + min(1.0, ((t_idx + 2) / 30.0) + 0.08) * span
            next_idx = len(tithi_tasks)
            tithi_tasks.append((a, b, ((t_idx + 2) * 12.0) % 360.0, "elong"))
        return lo_idx, hi_idx, next_idx

    for idx in range(len(new_moons) - 1):
        nm_start = new_moons[idx]
        nm_end = new_moons[idx + 1]
        s0 = nm_probe_lons[2 * idx][0]
        s1 = nm_probe_lons[2 * idx + 1][0]
        sign0 = int(s0 // 30.0) % 12
        sign1 = int(s1 // 30.0) % 12
        is_adhika = (sign0 == sign1)
        amanta_idx = (sign0 + 1) % 12
        masa_name = HINDU_MONTHS[amanta_idx]

        events: list[dict[str, Any]] = []

        def add_spec(slug: str, name: str, category: str, t_idx: int, rule: str, need_dwadashi: bool = False) -> None:
            li, hi, ni = queue_tithi_span(nm_start, nm_end, t_idx, need_next_end=need_dwadashi)
            events.append({
                "slug": slug,
                "name": name,
                "category": category,
                "t_idx": t_idx,
                "rule": rule,
                "nm_start": nm_start,
                "nm_end": nm_end,
                "lo_task": li,
                "hi_task": hi,
                "next_task": ni,
            })

        ek_sh_name, ek_sh_slug = EKADASHI_NAMES[(amanta_idx, True)]
        add_spec(ek_sh_slug, f"Adhika {ek_sh_name}" if is_adhika else ek_sh_name, "Ekadashi", 10, "ekadashi", need_dwadashi=True)

        ek_kr_name, ek_kr_slug = EKADASHI_NAMES[(amanta_idx, False)]
        add_spec(ek_kr_slug, f"Adhika {ek_kr_name}" if is_adhika else ek_kr_name, "Ekadashi", 25, "ekadashi", need_dwadashi=True)

        purnima_name, purnima_slug = f"{masa_name} Purnima", f"{masa_name.lower()}-purnima"
        if amanta_idx == 9 and not is_adhika:
            purnima_name, purnima_slug = "Pausha Purnima / Thaipusam", "pausha-purnima"
        elif amanta_idx == 3 and not is_adhika:
            purnima_name, purnima_slug = "Guru Purnima", "guru-purnima"
        elif amanta_idx == 4 and not is_adhika:
            purnima_name, purnima_slug = "Raksha Bandhan / Shravana Purnima", "raksha-bandhan"
        elif amanta_idx == 11 and not is_adhika:
            purnima_name, purnima_slug = "Holi / Phalguna Purnima", "holi"
        if not is_adhika:
            add_spec(purnima_slug, purnima_name, "Purnima", 14, "pradosh" if amanta_idx == 11 else "sunrise")

        ama_name, ama_slug = f"{masa_name} Amavasya", f"{masa_name.lower()}-amavasya"
        if amanta_idx == 9 and not is_adhika:
            ama_name, ama_slug = "Mauni Amavasya", "mauni-amavasya"
        elif amanta_idx == 7 and not is_adhika:
            ama_name, ama_slug = "Diwali / Lakshmi Puja", "diwali"
        if not is_adhika:
            add_spec(ama_slug, ama_name, "Amavasya", 29, "pradosh" if amanta_idx == 7 else "sunrise")

        if not is_adhika:
            if amanta_idx == 10 and (amanta_idx, "vasant") not in seen_major:
                seen_major.add((amanta_idx, "vasant"))
                add_spec("vasant-panchami", "Vasant Panchami / Saraswati Puja", "Major Festival", 4, "midday")
                add_spec("maha-shivaratri", "Maha Shivaratri", "Major Festival", 28, "nishita")
            elif amanta_idx == 0 and (amanta_idx, "chaitra") not in seen_major:
                seen_major.add((amanta_idx, "chaitra"))
                add_spec("ugadi", "Ugadi / Gudi Padwa (Lunar New Year)", "Major Festival", 0, "sunrise")
                add_spec("ram-navami", "Ram Navami", "Major Festival", 8, "midday")
            elif amanta_idx == 1 and (amanta_idx, "vaishakha") not in seen_major:
                seen_major.add((amanta_idx, "vaishakha"))
                add_spec("akshaya-tritiya", "Akshaya Tritiya", "Major Festival", 2, "sunrise")
            elif amanta_idx == 4 and (amanta_idx, "shravana") not in seen_major:
                seen_major.add((amanta_idx, "shravana"))
                add_spec("janmashtami", "Krishna Janmashtami", "Major Festival", 22, "nishita")
            elif amanta_idx == 5 and (amanta_idx, "bhadrapada") not in seen_major:
                seen_major.add((amanta_idx, "bhadrapada"))
                add_spec("ganesh-chaturthi", "Ganesh Chaturthi", "Major Festival", 3, "midday")
            elif amanta_idx == 6 and (amanta_idx, "ashwin") not in seen_major:
                seen_major.add((amanta_idx, "ashwin"))
                add_spec("sharad-navratri", "Sharad Navratri Begins", "Major Festival", 0, "sunrise")
                add_spec("dussehra", "Dussehra / Vijayadashami", "Major Festival", 9, "aparahna")

        cycles.append({"lunar_month": f"{'Adhika ' if is_adhika else ''}{masa_name}", "events": events})

    # Solve ALL ~100 tithi edges in ONE batched solver!
    solved_tithis = _solve_targets_batch(tithi_tasks, backend=backend)

    resolved_items: list[dict[str, Any]] = []
    for cyc_i, cyc in enumerate(cycles):
        for ev in cyc["events"]:
            t_start = ev["nm_start"] if ev["lo_task"] is None else solved_tithis[ev["lo_task"]]
            t_end = ev["nm_end"] if ev["hi_task"] is None else solved_tithis[ev["hi_task"]]
            dwadashi_end = solved_tithis[ev["next_task"]] if ev["next_task"] is not None else None
            resolved_items.append({
                "cycle_uid": f"c{cyc_i}_{round(ev['nm_start'])}",
                "slug": ev["slug"],
                "name": ev["name"],
                "category": ev["category"],
                "lunar_month": cyc["lunar_month"],
                "rule": ev["rule"],
                "t_start": t_start,
                "t_end": t_end,
                "dwadashi_end": dwadashi_end,
            })

    return {"sankranti_jd": sank_jd, "items": resolved_items}


def _pick_tithi_date_local(
    ev: dict[str, Any],
    lat_r: float,
    lon_r: float,
    tz: ZoneInfo,
    tz_name: str,
    backend: str,
    sun_map: Mapping[str, tuple[float, float, float]] | None = None,
) -> tuple[date, dict[str, Any]]:
    t_start = ev["t_start"]
    t_end = ev["t_end"]
    rule = ev["rule"]

    d_start = jd_ut_to_datetime(t_start).astimezone(tz).date()
    d_end = jd_ut_to_datetime(t_end).astimezone(tz).date()
    first_d = d_start - timedelta(days=1)
    last_d = d_end + timedelta(days=1)
    candidates = [first_d + timedelta(days=i) for i in range((last_d - first_d).days + 1)]
    events = {d: _lookup_sun_events(d.isoformat(), lat_r, lon_r, tz_name, backend, sun_map) for d in candidates}

    if rule == "sunrise":
        sr_hits = [d for d in candidates if t_start <= events[d][0] < t_end]
        if sr_hits:
            return sr_hits[0], {}
        day_hits = [d for d in candidates if t_start >= events[d][0] and t_end <= events[d][2]]
        return (day_hits[0] if day_hits else d_start), {}

    if rule == "midday":
        hits = [
            d for d in candidates
            if max(t_start, events[d][0] + 0.4 * (events[d][1] - events[d][0]))
            < min(t_end, events[d][0] + 0.6 * (events[d][1] - events[d][0]))
        ]
        if hits:
            return (hits[-1] if len(hits) > 1 else hits[0]), {}
        return d_start, {}

    if rule == "aparahna":
        hits = [
            d for d in candidates
            if max(t_start, events[d][0] + 0.6 * (events[d][1] - events[d][0])) < min(t_end, events[d][1])
        ]
        return (hits[0] if hits else d_start), {}

    if rule == "pradosh":
        hits = [
            d for d in candidates
            if max(t_start, events[d][1]) < min(t_end, events[d][1] + 144.0 / 1440.0)
        ]
        if hits:
            chosen = hits[-1] if len(hits) > 1 else hits[0]
            p_start = max(t_start, events[chosen][1])
            p_end = min(t_end, events[chosen][1] + 144.0 / 1440.0)
            p_tz = jd_ut_to_datetime(p_start).astimezone(tz).strftime("%Z")
            return chosen, {"puja_window": f"{_fmt_dt(p_start, tz)} – {_fmt_dt(p_end, tz)} {p_tz}"}
        chosen = d_end if jd_ut_to_datetime(t_end).astimezone(tz).hour < 6 else d_start
        return chosen, {}

    if rule == "nishita":
        for d in candidates:
            _, ss, nsr = events[d]
            mid = 0.5 * (ss + nsr)
            ns, ne = mid - 24.0 / 1440.0, mid + 24.0 / 1440.0
            if max(t_start, ns) < min(t_end, ne):
                n_tz = jd_ut_to_datetime(ns).astimezone(tz).strftime("%Z")
                return d, {"puja_window": f"{_fmt_dt(ns, tz)} – {_fmt_dt(ne, tz)} {n_tz} (Nishita)"}
        return d_start, {}

    # Ekadashi (Smartha vs Vaishnava — including Atirikta-Dwadashi / Dwadashi-Vriddhi rule)
    dwadashi_end = ev.get("dwadashi_end") or (t_end + 1.0)
    sr_hits = [d for d in candidates if t_start <= events[d][0] < t_end]
    aru_hits = [d for d in candidates if t_start <= (events[d][0] - 96.0 / 1440.0) < t_end]

    if len(sr_hits) >= 2:
        smartha_d, vaishnava_d = sr_hits[0], sr_hits[1]
    elif len(sr_hits) == 1:
        d0 = sr_hits[0]
        if d0 in aru_hits:
            prev_d = d0 - timedelta(days=1)
            if prev_d in events and t_start <= events[prev_d][1]:
                prev_dt = jd_ut_to_datetime(t_start).astimezone(tz)
                smartha_d = prev_d if prev_dt.hour < 12 else d0
            else:
                smartha_d = d0

            # Classical Vaishnava Gauna Ekadashi (Atirikta Dwadashi): when Dwadashi spans
            # two consecutive sunrises after a pure Ekadashi sunrise (active at both d0+1 and d0+2),
            # Vaishnavas observe Ekadashi on d0+1 and break fast before Dwadashi ends on d0+2.
            d1 = d0 + timedelta(days=1)
            d2 = d0 + timedelta(days=2)
            d1_sr, _, _ = _lookup_sun_events(d1.isoformat(), lat_r, lon_r, tz_name, backend, sun_map)
            d2_sr, _, _ = _lookup_sun_events(d2.isoformat(), lat_r, lon_r, tz_name, backend, sun_map)
            if t_end <= d1_sr and dwadashi_end > d2_sr:
                vaishnava_d = d1
            else:
                vaishnava_d = d0
        else:
            smartha_d, vaishnava_d = d0, d0 + timedelta(days=1)
    else:
        sm_hits = [d for d in candidates if t_start >= events[d][0] and t_end <= events[d][2]]
        smartha_d = sm_hits[0] if sm_hits else d_start
        vaishnava_d = aru_hits[-1] if aru_hits else smartha_d

    hari_vasara_end = t_end + 0.25 * (dwadashi_end - t_end)

    def _compute_parana_str(fast_day: date) -> str:
        parana_d = fast_day + timedelta(days=1)
        p_sr, p_ss, _ = _lookup_sun_events(parana_d.isoformat(), lat_r, lon_r, tz_name, backend, sun_map)
        dinamana = p_ss - p_sr
        pratah_end = p_sr + 0.2 * dinamana
        madhyahna_end = p_sr + 0.6 * dinamana
        aparahna_end = p_sr + 0.8 * dinamana
        earliest = max(p_sr, hari_vasara_end)

        # Priority 1: Pratahkal (1st fifth of day, after Hari Vasara)
        if earliest < pratah_end and earliest < dwadashi_end:
            p_start = earliest
            p_end = min(dwadashi_end, pratah_end)
        else:
            # Priority 2: Aparahna (4th fifth, avoiding Madhyahna) per classical Drik Panchang rule
            ap_start = max(earliest, madhyahna_end)
            ap_end = min(dwadashi_end, aparahna_end)
            if ap_start < ap_end:
                p_start, p_end = ap_start, ap_end
            elif earliest < min(dwadashi_end, p_ss):
                # Priority 3: remaining Dwadashi daylight before sunset
                p_start, p_end = earliest, min(dwadashi_end, p_ss)
            else:
                p_start, p_end = earliest, dwadashi_end

        p_start_dt = jd_ut_to_datetime(p_start).astimezone(tz)
        p_end_dt = jd_ut_to_datetime(p_end).astimezone(tz)
        p_start_d = p_start_dt.date()
        p_end_d = p_end_dt.date()
        p_start_tz = p_start_dt.strftime("%Z")
        p_end_tz = p_end_dt.strftime("%Z")
        if p_end <= p_start:
            return f"After {_fmt_dt(p_start, tz)} {p_start_tz} on {p_start_d.strftime('%b %d')}"
        if p_end_d != p_start_d:
            tz_s = f" {p_start_tz}" if p_start_tz != p_end_tz else ""
            return (
                f"{p_start_d.strftime('%b %d')}, {_fmt_dt(p_start, tz)}{tz_s} – "
                f"{p_end_d.strftime('%b %d')}, {_fmt_dt(p_end, tz)} {p_end_tz}"
            )
        return f"{p_start_d.strftime('%b %d')}, {_fmt_dt(p_start, tz)} – {_fmt_dt(p_end, tz)} {p_end_tz}"

    parana_str = _compute_parana_str(vaishnava_d)
    extra_out: dict[str, Any] = {
        "smartha_date": smartha_d.isoformat(),
        "vaishnava_date": vaishnava_d.isoformat(),
        "parana_window": parana_str,
    }
    if smartha_d != vaishnava_d:
        extra_out["smartha_parana_window"] = _compute_parana_str(smartha_d)

    return vaishnava_d, extra_out


def _compute_location_dates(year: int, lat_r: float, lon_r: float, tz_name: str, backend: str) -> list[dict[str, Any]]:
    tz = ZoneInfo(tz_name)
    astro = _cached_year_astronomical_events(year, backend)
    sun_map = get_cached_year_sun_events_map(year, lat_r, lon_r, tz_name, backend)
    results: list[dict[str, Any]] = []

    sank_jd = astro["sankranti_jd"]
    if sank_jd is not None:
        sank_local = jd_ut_to_datetime(sank_jd).astimezone(tz)
        _, sank_ss, _ = _lookup_sun_events(sank_local.date().isoformat(), lat_r, lon_r, tz_name, backend, sun_map)
        sank_date = sank_local.date() if sank_jd <= sank_ss else (sank_local.date() + timedelta(days=1))
        if sank_date.year == year:
            obs_sr, obs_ss, _ = _lookup_sun_events(sank_date.isoformat(), lat_r, lon_r, tz_name, backend, sun_map)
            punya_start = max(obs_sr, sank_jd) if sank_jd <= obs_ss else obs_sr
            punya_end = obs_ss
            maha_end = min(obs_ss, punya_start + (obs_ss - obs_sr) / 6.0)
            pk_tz = jd_ut_to_datetime(punya_start).astimezone(tz).strftime("%Z")
            date_tok = sank_date.strftime("%b %d")
            results.append({
                "cycle_uid": f"solar_{year}",
                "slug": "makar-sankranti",
                "name": "Makar Sankranti / Pongal",
                "category": "Solar Festival",
                "lunar_month": "Pausha",
                "date": sank_date.isoformat(),
                "date_display": sank_date.strftime("%a, %b %d, %Y"),
                "start_local": _fmt_dt_full(sank_jd, tz),
                "end_local": "",
                "extra": {
                    "transition_instant": _fmt_dt_full(sank_jd, tz),
                    "before_sunset": sank_jd <= sank_ss,
                    "punya_kala": f"{date_tok}, {_fmt_dt(punya_start, tz)} – {_fmt_dt(punya_end, tz)} {pk_tz}",
                    "maha_punya_kala": f"{date_tok}, {_fmt_dt(punya_start, tz)} – {_fmt_dt(maha_end, tz)} {pk_tz}",
                },
            })

    for ev in astro["items"]:
        obs_date, extra = _pick_tithi_date_local(ev, lat_r, lon_r, tz, tz_name, backend, sun_map)
        results.append({
            "cycle_uid": ev["cycle_uid"],
            "slug": ev["slug"],
            "name": ev["name"],
            "category": ev["category"],
            "lunar_month": ev["lunar_month"],
            "date": obs_date.isoformat(),
            "date_display": obs_date.strftime("%a, %b %d, %Y"),
            "start_local": _fmt_dt_full(ev["t_start"], tz),
            "end_local": _fmt_dt_full(ev["t_end"], tz),
            "extra": extra,
        })

    results.sort(key=lambda item: (item["date"], item["name"]))
    return results


@lru_cache(maxsize=64)
def _cached_year_festivals(
    year: int,
    lat_r: float,
    lon_r: float,
    tz_name: str,
    backend: str,
) -> tuple[dict[str, Any], ...]:
    local_list = _compute_location_dates(year, lat_r, lon_r, tz_name, backend)
    if tz_name == NEW_DELHI_REF[2]:
        india_list = local_list
    else:
        india_list = _compute_location_dates(year, round(NEW_DELHI_REF[0], 3), round(NEW_DELHI_REF[1], 3), NEW_DELHI_REF[2], backend)

    india_by_key = {(f["slug"], f["cycle_uid"]): f for f in india_list}
    enriched: list[dict[str, Any]] = []

    for f in local_list:
        if not f["date"].startswith(f"{year:04d}-"):
            continue
        ref = india_by_key.get((f["slug"], f["cycle_uid"]))
        india_date = ref["date"] if ref else f["date"]
        india_disp = ref["date_display"] if ref else f["date_display"]
        differs = (india_date != f["date"])
        sm_date = f["extra"].get("smartha_date")
        vn_date = f["extra"].get("vaishnava_date")
        has_trad_split = bool(sm_date and vn_date and sm_date != vn_date)

        notes: list[str] = []
        if has_trad_split:
            sm_disp = date.fromisoformat(sm_date).strftime("%a %b %d")
            vn_disp = date.fromisoformat(vn_date).strftime("%a %b %d")
            notes.append(f"Smartha: {sm_disp} · Vaishnava: {vn_disp}")
        if differs:
            in_disp = date.fromisoformat(india_date).strftime("%a %b %d")
            loc_disp = date.fromisoformat(f["date"]).strftime("%a %b %d")
            notes.append(f"Observed {loc_disp} locally vs {in_disp} in India (IST)")
        elif not notes and f["slug"] == "makar-sankranti":
            notes.append("Matches New Delhi date")

        india_before_ss = ref["extra"].get("before_sunset") if ref else f["extra"].get("before_sunset")
        enriched.append({
            **f,
            "india_date": india_date,
            "india_date_display": india_disp,
            "india_start_local": ref.get("start_local", "") if ref else f.get("start_local", ""),
            "india_end_local": ref.get("end_local", "") if ref else f.get("end_local", ""),
            **({"india_before_sunset": bool(india_before_ss)} if india_before_ss is not None else {}),
            "differs_from_india": differs,
            "has_tradition_split": has_trad_split,
            "split_note": " · ".join(notes),
        })
    return tuple(enriched)


def get_festivals_for_year(
    year: int,
    lat: float,
    lon: float,
    tz_name: str,
    *,
    backend: str | None = None,
) -> list[dict[str, Any]]:
    """Return cached full-year festival & Ekadashi calendar with India IST date-split comparisons."""
    selected = get_ephemeris_backend(backend)
    return [dict(item) for item in _cached_year_festivals(int(year), round(lat, 3), round(lon, 3), tz_name, selected)]


def get_upcoming_festivals(
    date_str: str,
    lat: float,
    lon: float,
    tz_name: str,
    days_ahead: int = 14,
    *,
    backend: str | None = None,
) -> list[dict[str, Any]]:
    """Return festivals falling within [date_str .. date_str + days_ahead], spanning year boundaries cleanly."""
    start_d = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    end_d = start_d + timedelta(days=days_ahead)
    years = sorted({start_d.year, end_d.year})
    combined: list[dict[str, Any]] = []
    for yr in years:
        combined.extend(get_festivals_for_year(yr, lat, lon, tz_name, backend=backend))

    out: list[dict[str, Any]] = []
    for item in combined:
        obs_d = date.fromisoformat(item["date"])
        sm_d = date.fromisoformat(item["extra"]["smartha_date"]) if item["extra"].get("smartha_date") else obs_d
        if (start_d <= obs_d <= end_d) or (start_d <= sm_d <= end_d):
            out.append(item)
    return out


def find_festival_by_slug(
    slug: str,
    year: int,
    lat: float,
    lon: float,
    tz_name: str,
    *,
    backend: str | None = None,
) -> list[dict[str, Any]]:
    """Find matching festivals for programmatic SEO routes (supports aliases like 'ekadashi', 'pongal')."""
    canonical = resolve_canonical_festival_slug(slug)
    if canonical is None:
        return []
    all_items = get_festivals_for_year(year, lat, lon, tz_name, backend=backend)
    if canonical == "ekadashi":
        return [f for f in all_items if f["category"] == "Ekadashi"]
    return [f for f in all_items if f["slug"] == canonical]
