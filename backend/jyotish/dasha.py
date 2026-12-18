"""Complete 120-year Vimshottari Dasha engine (Mahadasha -> Antardasha -> Pratyantardasha)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from .constants import VIMSHOTTARI_SEQUENCE, VIMSHOTTARI_YEARS, norm_deg
from .tables import get_nakshatra_info

DAYS_PER_YEAR = 365.25


def compute_vimshottari_dasha(
    moon_lon: float,
    birth_dt_utc: datetime,
    reference_dt_utc: datetime | None = None,
    tz_name: str = "UTC",
) -> dict[str, Any]:
    """Compute full 120-year Mahadasha -> Antardasha -> Pratyantardasha tree."""
    if reference_dt_utc is None:
        reference_dt_utc = datetime.now(timezone.utc)
    if birth_dt_utc.tzinfo is None:
        birth_dt_utc = birth_dt_utc.replace(tzinfo=timezone.utc)

    disp_tz = ZoneInfo(tz_name)

    def fmt_date(dt: datetime) -> str:
        return dt.astimezone(disp_tz).strftime("%Y-%m-%d")

    nak = get_nakshatra_info(moon_lon)
    nak_span = 360.0 / 27.0
    pos_in_nak = norm_deg(moon_lon) % nak_span
    remaining_frac = 1.0 - (pos_in_nak / nak_span)

    start_lord = nak["lord"]
    start_idx = VIMSHOTTARI_SEQUENCE.index(start_lord)
    first_total_years = VIMSHOTTARI_YEARS[start_lord]
    elapsed_years = first_total_years * (1.0 - remaining_frac)

    # Virtual start of the birth Mahadasha before birth
    maha_cursor = birth_dt_utc - timedelta(days=elapsed_years * DAYS_PER_YEAR)

    mahadashas: list[dict[str, Any]] = []
    active_maha: dict[str, Any] | None = None
    active_antar: dict[str, Any] | None = None
    active_pratyantar: dict[str, Any] | None = None

    for m_step in range(9):
        m_lord = VIMSHOTTARI_SEQUENCE[(start_idx + m_step) % 9]
        m_years = VIMSHOTTARI_YEARS[m_lord]
        m_start_raw = maha_cursor
        m_end = m_start_raw + timedelta(days=m_years * DAYS_PER_YEAR)
        m_start_disp = max(m_start_raw, birth_dt_utc)

        m_is_active = m_start_disp <= reference_dt_utc < m_end

        antardashas: list[dict[str, Any]] = []
        a_cursor = m_start_raw
        m_idx = VIMSHOTTARI_SEQUENCE.index(m_lord)

        for a_step in range(9):
            a_lord = VIMSHOTTARI_SEQUENCE[(m_idx + a_step) % 9]
            a_years = (m_years * VIMSHOTTARI_YEARS[a_lord]) / 120.0
            a_start_raw = a_cursor
            a_end = a_start_raw + timedelta(days=a_years * DAYS_PER_YEAR)
            a_cursor = a_end

            if a_end <= birth_dt_utc:
                continue
            a_start_disp = max(a_start_raw, birth_dt_utc)
            a_is_active = a_start_disp <= reference_dt_utc < a_end

            # Pratyantardasha level
            pratyantars: list[dict[str, Any]] = []
            p_cursor = a_start_raw
            a_idx = VIMSHOTTARI_SEQUENCE.index(a_lord)
            for p_step in range(9):
                p_lord = VIMSHOTTARI_SEQUENCE[(a_idx + p_step) % 9]
                p_years = (a_years * VIMSHOTTARI_YEARS[p_lord]) / 120.0
                p_start_raw = p_cursor
                p_end = p_start_raw + timedelta(days=p_years * DAYS_PER_YEAR)
                p_cursor = p_end

                if p_end <= birth_dt_utc:
                    continue
                p_start_disp = max(p_start_raw, birth_dt_utc)
                p_is_active = p_start_disp <= reference_dt_utc < p_end

                p_entry = {
                    "lord": p_lord,
                    "start": fmt_date(p_start_disp),
                    "end": fmt_date(p_end),
                    "is_active": p_is_active,
                }
                pratyantars.append(p_entry)
                if p_is_active:
                    active_pratyantar = p_entry

            a_entry = {
                "lord": a_lord,
                "start": fmt_date(a_start_disp),
                "end": fmt_date(a_end),
                "is_active": a_is_active,
                "pratyantardashas": pratyantars,
            }
            antardashas.append(a_entry)
            if a_is_active:
                active_antar = {"lord": a_lord, "start": a_entry["start"], "end": a_entry["end"]}

        m_entry = {
            "lord": m_lord,
            "years": m_years,
            "start": fmt_date(m_start_disp),
            "end": fmt_date(m_end),
            "is_active": m_is_active,
            "antardashas": antardashas,
        }
        mahadashas.append(m_entry)
        if m_is_active:
            active_maha = {"lord": m_lord, "start": m_entry["start"], "end": m_entry["end"]}

        maha_cursor = m_end

    return {
        "birth_nakshatra": nak["name"],
        "birth_nakshatra_lord": start_lord,
        "balance_at_birth_years": round(first_total_years * remaining_frac, 2),
        "current": {
            "mahadasha": active_maha,
            "antardasha": active_antar,
            "pratyantardasha": active_pratyantar,
        },
        "mahadashas": mahadashas,
    }
