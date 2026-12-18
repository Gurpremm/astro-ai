"""Complete Parashari Shodashvarga + extended Divisional Charts (D1–D60) and Bhav Chalit."""

from __future__ import annotations

from typing import Any

from .constants import ALL_BODIES, RASHIS, VARGA_META, norm_deg


def _sign_and_deg(lon: float) -> tuple[int, float]:
    n = norm_deg(lon)
    sign = int(n // 30.0) % 12
    deg = n - sign * 30.0
    return sign, deg


def _varga_sign(lon: float, div: str) -> int:
    """Compute 0-based Rashi index for a sidereal longitude in a given Varga (BPHS rules)."""
    sign, deg = _sign_and_deg(lon)
    is_odd = (sign % 2) == 0  # 0=Mesha (odd sign #1), 1=Vrishabha (even sign #2)
    modality = sign % 3       # 0=Movable (Chara), 1=Fixed (Sthira), 2=Dual (Dwiswabhava)

    if div == "D1":
        return sign

    if div == "D2":  # Parashara Hora (Sun=Simha 4, Moon=Karka 3)
        part = 0 if deg < 15.0 else 1
        if is_odd:
            return 4 if part == 0 else 3
        return 3 if part == 0 else 4

    if div == "D3":  # Parashara Drekkana (1st, 5th, 9th)
        part = min(int(deg // 10.0), 2)
        return (sign + part * 4) % 12

    if div == "D4":  # Chaturthamsha (1st, 4th, 7th, 10th)
        part = min(int(deg // 7.5), 3)
        return (sign + part * 3) % 12

    if div == "D5":  # Panchamsha (odd -> Aries/Aquarius/Sagittarius/Gemini/Libra; even -> Taurus/Virgo/Pisces/Capricorn/Scorpio)
        part = min(int(deg // 6.0), 4)
        odd_map = [0, 10, 8, 2, 6]
        even_map = [1, 5, 11, 9, 7]
        return odd_map[part] if is_odd else even_map[part]

    if div == "D6":  # Shasthamsha (odd from Aries, even from Libra)
        part = min(int(deg // 5.0), 5)
        start = 0 if is_odd else 6
        return (start + part) % 12

    if div == "D7":  # Saptamsha (odd from same sign, even from 7th)
        part = min(int(deg // (30.0 / 7.0)), 6)
        start = sign if is_odd else (sign + 6) % 12
        return (start + part) % 12

    if div == "D8":  # Ashtamsha (movable->Aries, fixed->Sagittarius, dual->Leo)
        part = min(int(deg // 3.75), 7)
        start = [0, 8, 4][modality]
        return (start + part) % 12

    if div == "D9":  # Navamsha (continuous 3°20' from Aries — identical to fire/earth/air/water start)
        total_nav = int(norm_deg(lon) // (30.0 / 9.0))
        return total_nav % 12

    if div == "D10":  # Dashamsha (odd from same sign, even from 9th)
        part = min(int(deg // 3.0), 9)
        start = sign if is_odd else (sign + 8) % 12
        return (start + part) % 12

    if div == "D11":  # Ekadashamsha / Rudramsha (reverse from Aries for each sign)
        part = min(int(deg // (30.0 / 11.0)), 10)
        start = (12 - sign) % 12
        return (start + part) % 12

    if div == "D12":  # Dwadashamsha (from same sign)
        part = min(int(deg // 2.5), 11)
        return (sign + part) % 12

    if div == "D16":  # Shodashamsha (movable->Aries, fixed->Leo, dual->Sagittarius)
        part = min(int(deg // (30.0 / 16.0)), 15)
        start = [0, 4, 8][modality]
        return (start + part) % 12

    if div == "D20":  # Vimshamsha (movable->Aries, fixed->Sagittarius, dual->Leo)
        part = min(int(deg // 1.5), 19)
        start = [0, 8, 4][modality]
        return (start + part) % 12

    if div == "D24":  # Chaturvimshamsha (odd->Leo, even->Cancer)
        part = min(int(deg // 1.25), 23)
        start = 4 if is_odd else 3
        return (start + part) % 12

    if div == "D27":  # Saptavimshamsha / Bhamsa (fire->Aries, earth->Cancer, air->Libra, water->Capricorn)
        part = min(int(deg // (30.0 / 27.0)), 26)
        start = [0, 3, 6, 9][sign % 4]
        return (start + part) % 12

    if div == "D30":  # Parashara Trimshamsha (unequal divisions)
        if is_odd:
            if deg < 5.0:
                return 0   # Aries (Mars)
            if deg < 10.0:
                return 10  # Aquarius (Saturn)
            if deg < 18.0:
                return 8   # Sagittarius (Jupiter)
            if deg < 25.0:
                return 2   # Gemini (Mercury)
            return 6       # Libra (Venus)
        else:
            if deg < 5.0:
                return 1   # Taurus (Venus)
            if deg < 12.0:
                return 5   # Virgo (Mercury)
            if deg < 20.0:
                return 11  # Pisces (Jupiter)
            if deg < 25.0:
                return 9   # Capricorn (Saturn)
            return 7       # Scorpio (Mars)

    if div == "D40":  # Khavedamsha (odd->Aries, even->Libra)
        part = min(int(deg // 0.75), 39)
        start = 0 if is_odd else 6
        return (start + part) % 12

    if div == "D45":  # Akshavedamsha (movable->Aries, fixed->Leo, dual->Sagittarius)
        part = min(int(deg // (30.0 / 45.0)), 44)
        start = [0, 4, 8][modality]
        return (start + part) % 12

    if div == "D60":  # Shashtiamsha (from same sign)
        part = min(int(deg // 0.5), 59)
        return (sign + part) % 12

    return sign


def compute_varga_longitude(lon: float, div: str) -> float:
    """Compute a normalized longitude inside the resulting varga sign (used for D9 detail tables)."""
    if div == "D1":
        return norm_deg(lon)
    sign, deg = _sign_and_deg(lon)
    v_sign = _varga_sign(lon, div)
    # Scale fractional progress within the varga slice to 0..30°
    n_map = {
        "D2": 2, "D3": 3, "D4": 4, "D5": 5, "D6": 6, "D7": 7, "D8": 8,
        "D9": 9, "D10": 10, "D11": 11, "D12": 12, "D16": 16, "D20": 20,
        "D24": 24, "D27": 27, "D30": 30, "D40": 40, "D45": 45, "D60": 60,
    }
    n = n_map.get(div, 1)
    slice_size = 30.0 / n
    frac = (deg % slice_size) / slice_size
    return v_sign * 30.0 + frac * 30.0


def _angular_in_arc(angle: float, start: float, end: float) -> bool:
    """Return True if angle lies in the clockwise/zodiacal arc [start, end)."""
    a = norm_deg(angle - start)
    span = norm_deg(end - start)
    if span == 0:
        return False
    return a < span


def compute_bhav_chalit_houses(
    bodies: dict[str, dict[str, Any]],
    sripati_cusps: list[float],
) -> dict[str, int]:
    """Assign each planet to its Sripati Bhav Chalit house (1..12) using Bhava Sandhis (midpoints)."""
    # In Sripati, cusps[i] is the Bhava Madhya (center) of house i+1.
    # Sandhi (start boundary) of house i is the midpoint between cusp[i-1] and cusp[i].
    sandhis: list[float] = []
    for i in range(12):
        prev_c = sripati_cusps[(i - 1) % 12]
        curr_c = sripati_cusps[i]
        diff = norm_deg(curr_c - prev_c)
        sandhis.append(norm_deg(prev_c + diff / 2.0))

    placements: dict[str, int] = {"Lagna": 1}
    for name in ALL_BODIES:
        if name == "Lagna":
            continue
        lon = bodies[name]["longitude"]
        placed_house = 1
        for i in range(12):
            start = sandhis[i]
            end = sandhis[(i + 1) % 12]
            if _angular_in_arc(lon, start, end):
                placed_house = i + 1
                break
        placements[name] = placed_house
    return placements


def compute_all_vargas(
    bodies: dict[str, dict[str, Any]],
    sripati_cusps: list[float],
) -> dict[str, dict[str, Any]]:
    """Compute D1–D60 divisional charts and Bhav Chalit (BC) in a uniform structure."""
    varga_keys = [
        "D1", "BC", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10",
        "D11", "D12", "D16", "D20", "D24", "D27", "D30", "D40", "D45", "D60",
    ]
    d1_lagna_sign = _varga_sign(bodies["Lagna"]["longitude"], "D1")
    bc_houses = compute_bhav_chalit_houses(bodies, sripati_cusps)

    result: dict[str, dict[str, Any]] = {}
    for code in varga_keys:
        meta = VARGA_META[code]
        if code == "BC":
            lagna_sign = d1_lagna_sign
            houses: dict[int, list[str]] = {h: [] for h in range(1, 13)}
            planet_signs: dict[str, int] = {}
            planet_houses: dict[str, int] = {}
            for body in ALL_BODIES:
                h = bc_houses[body]
                s = (lagna_sign + h - 1) % 12
                planet_houses[body] = h
                planet_signs[body] = s
                if body != "Lagna":
                    houses[h].append(body)
        else:
            lagna_sign = _varga_sign(bodies["Lagna"]["longitude"], code)
            houses = {h: [] for h in range(1, 13)}
            planet_signs = {}
            planet_houses = {}
            for body in ALL_BODIES:
                s = _varga_sign(bodies[body]["longitude"], code)
                h = ((s - lagna_sign) % 12) + 1
                planet_signs[body] = s
                planet_houses[body] = h
                if body != "Lagna":
                    houses[h].append(body)

        # Build signs-indexed lookup (useful for South Indian chart rendering)
        signs_map: dict[int, list[str]] = {s: [] for s in range(12)}
        for body in ALL_BODIES:
            signs_map[planet_signs[body]].append(body)

        result[code] = {
            "code": code,
            "name": meta["name"],
            "domain": meta["domain"],
            "lagna_sign": lagna_sign,
            "lagna_rashi": RASHIS[lagna_sign]["sanskrit"],
            "lagna_english": RASHIS[lagna_sign]["english"],
            "houses": {str(h): plist for h, plist in houses.items()},
            "signs": {str(s): plist for s, plist in signs_map.items()},
            "planet_houses": planet_houses,
            "planet_signs": planet_signs,
        }
    return result
