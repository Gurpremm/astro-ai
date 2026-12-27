"""Pillow 2x-supersampled 1080x1350 Editorial Almanac WhatsApp Panchang share card renderer."""

from __future__ import annotations

import io
import math
import re
from pathlib import Path
from typing import Any

import reportlab
from PIL import Image, ImageDraw, ImageFont

WIDTH = 1080
HEIGHT = 1350
SCALE = 2
CW = WIDTH * SCALE
CH = HEIGHT * SCALE

_REPORTLAB_FONTS = Path(reportlab.__file__).resolve().parent / "fonts"

SERIF_BOLD_CANDIDATES: list[tuple[str, int]] = [
    ("/System/Library/Fonts/Supplemental/Georgia Bold.ttf", 0),
    ("/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf", 0),
    ("/System/Library/Fonts/Palatino.ttc", 1),
    ("/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 0),
    (str(_REPORTLAB_FONTS / "VeraBd.ttf"), 0),
]
SERIF_REG_CANDIDATES: list[tuple[str, int]] = [
    ("/System/Library/Fonts/Supplemental/Georgia.ttf", 0),
    ("/System/Library/Fonts/Supplemental/Times New Roman.ttf", 0),
    ("/System/Library/Fonts/Palatino.ttc", 0),
    ("/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", 0),
    (str(_REPORTLAB_FONTS / "Vera.ttf"), 0),
]
SANS_BOLD_CANDIDATES: list[tuple[str, int]] = [
    ("/System/Library/Fonts/HelveticaNeue.ttc", 1),
    ("/System/Library/Fonts/Helvetica.ttc", 1),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
    (str(_REPORTLAB_FONTS / "VeraBd.ttf"), 0),
]
SANS_REG_CANDIDATES: list[tuple[str, int]] = [
    ("/System/Library/Fonts/HelveticaNeue.ttc", 0),
    ("/System/Library/Fonts/Helvetica.ttc", 0),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
    (str(_REPORTLAB_FONTS / "Vera.ttf"), 0),
]
MONO_BOLD_CANDIDATES: list[tuple[str, int]] = [
    ("/System/Library/Fonts/Menlo.ttc", 1),
    ("/System/Library/Fonts/Menlo.ttc", 0),
    ("/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 0),
    (str(_REPORTLAB_FONTS / "VeraBd.ttf"), 0),
]
MONO_REG_CANDIDATES: list[tuple[str, int]] = [
    ("/System/Library/Fonts/Menlo.ttc", 0),
    ("/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 0),
    (str(_REPORTLAB_FONTS / "Vera.ttf"), 0),
]

# Palette (Warm Editorial Almanac)
BG_PARCHMENT = "#F8F4EC"
BG_SURFACE = "#FFFCF7"
BG_SUBTLE = "#F0EAE0"
BG_NIGHT = "#E8E1D5"
INK_PRIMARY = "#241D18"
INK_SECONDARY = "#5C4F44"
INK_MUTED = "#817366"
ACCENT_VERMILION = "#B0462A"
ACCENT_BRASS = "#966E36"
BORDER_HAIRLINE = "#D9CEBE"
GOOD_INK = "#215A3E"
GOOD_FILL = "#CFE2D6"
GOOD_BORDER = "#8FB59D"
AVOID_INK = "#952E24"
AVOID_FILL = "#EED1CC"
AVOID_BORDER = "#C9938B"
SOFT_FILL = "#EEDFC9"
SOFT_BORDER = "#CEAE82"
WARN_INK = "#864D14"
WARN_BG = "#FBF1DF"


def _load_font(
    candidates: list[tuple[str, int]], size: int
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path_str, idx in candidates:
        if Path(path_str).is_file():
            try:
                return ImageFont.truetype(path_str, size=size, index=idx)
            except OSError:
                try:
                    return ImageFont.truetype(path_str, size=size)
                except OSError:
                    continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _truncate_line(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int
) -> str:
    clean = (text or "").replace("\u2013", "-").replace("\u2014", "—").strip()
    if draw.textlength(clean, font=font) <= max_width:
        return clean
    while len(clean) > 3 and draw.textlength(clean + "...", font=font) > max_width:
        clean = clean[:-1].rstrip()
    return clean + "..."


def _wrap_lines(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int, max_lines: int = 2
) -> list[str]:
    words = (text or "").replace("\u2013", "-").strip().split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        candidate = f"{cur} {w}"
        if draw.textlength(candidate, font=font) <= max_width:
            cur = candidate
        else:
            lines.append(cur)
            cur = w
            if len(lines) == max_lines - 1:
                break
    consumed = sum(len(line.split()) for line in lines)
    remainder = " ".join(words[consumed:])
    if remainder:
        lines.append(_truncate_line(draw, remainder, font, max_width))
    return lines[:max_lines]


def _parse_clock_minutes(clock_str: str) -> int | None:
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*(AM|PM)\s*$", str(clock_str or ""), re.IGNORECASE)
    if not m:
        return None
    hh = int(m.group(1))
    mm = int(m.group(2))
    mer = m.group(3).upper()
    if mer == "AM" and hh == 12:
        hh = 0
    elif mer == "PM" and hh < 12:
        hh += 12
    return hh * 60 + mm


def _parse_iso_local_minutes(iso_str: str | None, base_date: str) -> int | None:
    if not iso_str:
        return None
    m = re.match(r"^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})", iso_str)
    if not m:
        return None
    iso_date, hh_s, mm_s = m.groups()
    total = int(hh_s) * 60 + int(mm_s)
    if base_date and iso_date > base_date:
        total += 1440
    elif base_date and iso_date < base_date:
        total -= 1440
    return total


def _draw_lunar_phase(
    draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int, paksha: str, tithi_num: int
) -> None:
    """Draw a crisp geometric waxing/waning Moon disc matching today's Tithi."""
    is_waxing = paksha != "Krishna"
    day = max(1, min(15, int(tithi_num or 8)))
    phase = (day / 15.0) if is_waxing else (1.0 - day / 15.0)

    # Outer dashed orbit ring
    orbit_r = r + 16
    draw.ellipse(
        [(cx - orbit_r, cy - orbit_r), (cx + orbit_r, cy + orbit_r)],
        outline="#CBBCA5",
        width=2,
    )
    # Unlit disc
    draw.ellipse(
        [(cx - r, cy - r), (cx + r, cy + r)],
        fill="#E6DDD0",
        outline="#A48E72",
        width=3,
    )
    # Illuminated terminator polygon
    if phase >= 0.96:
        draw.ellipse([(cx - r + 2, cy - r + 2), (cx + r - 2, cy + r - 2)], fill="#9E7740")
        return
    if phase <= 0.04:
        return

    k = math.cos(phase * math.pi)
    pts: list[tuple[float, float]] = []
    steps = 64
    for i in range(steps + 1):
        theta = -math.pi / 2 + (math.pi * i) / steps
        x_outer = math.cos(theta) * (r - 2)
        y = math.sin(theta) * (r - 2)
        pts.append((cx + (x_outer if is_waxing else -x_outer), cy + y))
    for i in range(steps, -1, -1):
        theta = -math.pi / 2 + (math.pi * i) / steps
        x_inner = math.cos(theta) * (r - 2) * k
        y = math.sin(theta) * (r - 2)
        pts.append((cx + (x_inner if is_waxing else -x_inner), cy + y))
    draw.polygon(pts, fill="#9E7740")


def _format_tithi_end(t0: dict[str, Any]) -> str:
    end_time = str(t0.get("end_time") or "-")
    if t0.get("ends_next_day") and "(+1d)" not in end_time and "next" not in end_time.lower():
        return f"Until {end_time} (+1d)"
    return f"Until {end_time}"


def render_panchang_card_png(
    panchang: dict[str, Any],
    brand_name: str,
    domain: str,
    city_slug: str,
) -> bytes:
    """Render a crisp, 2x-supersampled 1080x1350 (4:5) Editorial Almanac WhatsApp PNG card."""
    img = Image.new("RGB", (CW, CH), BG_PARCHMENT)
    draw = ImageDraw.Draw(img)

    # Scaled typography (all sizes doubled for 2x supersampling -> razor-sharp LANCZOS output)
    f_eyebrow = _load_font(MONO_BOLD_CANDIDATES, 22 * SCALE // 2 * 2)  # 44px
    f_title = _load_font(SERIF_BOLD_CANDIDATES, 108)
    f_sub = _load_font(SANS_REG_CANDIDATES, 50)
    f_label = _load_font(MONO_BOLD_CANDIDATES, 36)
    f_metric = _load_font(MONO_BOLD_CANDIDATES, 62)
    f_limb_val = _load_font(SERIF_BOLD_CANDIDATES, 64)
    f_body = _load_font(SANS_REG_CANDIDATES, 44)
    f_body_bold = _load_font(SANS_BOLD_CANDIDATES, 46)
    f_win_time = _load_font(MONO_BOLD_CANDIDATES, 52)
    f_tick = _load_font(MONO_REG_CANDIDATES, 34)
    f_footer = _load_font(MONO_REG_CANDIDATES, 38)

    margin_x = 128
    inner_w = CW - margin_x * 2

    # Top vermilion accent rule & double-hairline editorial frame
    draw.rectangle([(0, 0), (CW, 24)], fill=ACCENT_VERMILION)
    draw.rectangle([(56, 72), (CW - 56, CH - 64)], outline=BORDER_HAIRLINE, width=3)
    draw.rectangle([(70, 86), (CW - 70, CH - 78)], outline="#E5DCCE", width=2)

    # -------- Masthead --------
    tz_abbr = str(panchang.get("tz_abbr", "")).strip()
    draw.text((margin_x, 138), brand_name.upper(), fill=ACCENT_VERMILION, font=f_eyebrow)
    if tz_abbr:
        draw.text((CW - margin_x, 138), f"ALMANAC · {tz_abbr}", fill=INK_MUTED, font=f_eyebrow, anchor="ra")

    t0 = (panchang.get("tithis") or [{}])[0]
    n0 = (panchang.get("nakshatras") or [{}])[0]
    y0 = (panchang.get("yogas") or [{}])[0]
    k0 = (panchang.get("karanas") or [{}])[0]
    m0 = (panchang.get("moon_rashis") or [{}])[0]

    # Geometric lunar glyph aligned right inside masthead
    _draw_lunar_phase(
        draw,
        cx=CW - margin_x - 84,
        cy=308,
        r=66,
        paksha=str(t0.get("paksha", "Shukla")),
        tithi_num=int(t0.get("number", 8)),
    )

    city_title = _truncate_line(draw, str(panchang.get("city_label", "")), f_title, inner_w - 200)
    draw.text((margin_x, 212), city_title, fill=INK_PRIMARY, font=f_title)

    vara = panchang.get("vara", {})
    date_line = f"{panchang.get('date_display', '')} · {vara.get('sanskrit', '')} ({vara.get('lord', '')})"
    draw.text((margin_x, 344), _truncate_line(draw, date_line, f_sub, inner_w - 200), fill=INK_SECONDARY, font=f_sub)

    # Double hairline masthead divider
    draw.line([(margin_x, 444), (CW - margin_x, 444)], fill=BORDER_HAIRLINE, width=3)
    draw.line([(margin_x, 456), (CW - margin_x, 456)], fill="#E5DCCE", width=2)

    # -------- Proportional Solar Day Timeline (04:00 - 21:00) --------
    y_tl = 502
    draw.text((margin_x, y_tl), "DAYLIGHT & MUHURTA TIMELINE", fill=ACCENT_BRASS, font=f_label)
    draw.text(
        (CW - margin_x, y_tl),
        f"DAY LENGTH {panchang.get('day_length', '')}",
        fill=INK_MUTED,
        font=f_label,
        anchor="ra",
    )

    track_y0 = y_tl + 58
    track_h = 104
    draw.rectangle([(margin_x, track_y0), (CW - margin_x, track_y0 + track_h)], fill=BG_NIGHT, outline=BORDER_HAIRLINE, width=2)

    tl_start = 240  # 04:00
    tl_end = 1260   # 21:00
    tl_span = tl_end - tl_start
    base_date = str(panchang.get("date", ""))

    def _tx(mins: int) -> int:
        clamped = max(tl_start, min(tl_end, mins))
        return int(margin_x + ((clamped - tl_start) / tl_span) * inner_w)

    sr_min = _parse_clock_minutes(str(panchang.get("sunrise", ""))) or 420
    ss_min = _parse_clock_minutes(str(panchang.get("sunset", ""))) or 1060
    draw.rectangle([(_tx(sr_min), track_y0 + 2), (_tx(ss_min), track_y0 + track_h - 2)], fill=BG_SURFACE)
    draw.line([(_tx(sr_min), track_y0), (_tx(sr_min), track_y0 + track_h)], fill=ACCENT_BRASS, width=3)
    draw.line([(_tx(ss_min), track_y0), (_tx(ss_min), track_y0 + track_h)], fill=ACCENT_BRASS, width=3)

    win = panchang.get("windows", {})
    top_lane_specs = [("brahma_muhurta", GOOD_FILL, GOOD_BORDER), ("abhijit_muhurta", GOOD_FILL, GOOD_BORDER)]
    bot_lane_specs = [
        ("rahu_kaal", AVOID_FILL, AVOID_BORDER),
        ("yamaganda", SOFT_FILL, SOFT_BORDER),
        ("gulika_kaal", SOFT_FILL, SOFT_BORDER),
    ]
    for key, fill_c, bord_c in top_lane_specs:
        wobj = win.get(key) or {}
        s_m = _parse_iso_local_minutes(wobj.get("start_iso"), base_date)
        e_m = _parse_iso_local_minutes(wobj.get("end_iso"), base_date)
        if s_m is not None and e_m is not None and e_m > s_m:
            draw.rectangle(
                [(_tx(s_m), track_y0 + 12), (max(_tx(s_m) + 12, _tx(e_m)), track_y0 + 46)],
                fill=fill_c,
                outline=bord_c,
                width=2,
            )
    for key, fill_c, bord_c in bot_lane_specs:
        wobj = win.get(key) or {}
        s_m = _parse_iso_local_minutes(wobj.get("start_iso"), base_date)
        e_m = _parse_iso_local_minutes(wobj.get("end_iso"), base_date)
        if s_m is not None and e_m is not None and e_m > s_m:
            draw.rectangle(
                [(_tx(s_m), track_y0 + 58), (max(_tx(s_m) + 12, _tx(e_m)), track_y0 + 92)],
                fill=fill_c,
                outline=bord_c,
                width=2,
            )

    tick_y = track_y0 + track_h + 18
    draw.text((margin_x, tick_y), "04:00", fill=INK_MUTED, font=f_tick)
    draw.text((_tx(sr_min), tick_y), f"SR {panchang.get('sunrise', '')}", fill=ACCENT_BRASS, font=f_tick, anchor="ma")
    draw.text((_tx(ss_min), tick_y), f"SS {panchang.get('sunset', '')}", fill=ACCENT_BRASS, font=f_tick, anchor="ma")
    draw.text((CW - margin_x, tick_y), "21:00", fill=INK_MUTED, font=f_tick, anchor="ra")

    # -------- 3-Column Solar & Lunar Strip --------
    y_sun = 768
    draw.line([(margin_x, y_sun), (CW - margin_x, y_sun)], fill=BORDER_HAIRLINE, width=3)
    draw.line([(margin_x, y_sun + 184), (CW - margin_x, y_sun + 184)], fill=BORDER_HAIRLINE, width=3)

    col_w = inner_w // 3
    lunar_m = panchang.get("lunar_month", {})
    sun_cols = [
        ("SUNRISE", str(panchang.get("sunrise", "-"))),
        ("SUNSET", str(panchang.get("sunset", "-"))),
        ("LUNAR MONTH", str(lunar_m.get("amanta", "-"))),
    ]
    for i, (lbl, val) in enumerate(sun_cols):
        cx = margin_x + i * col_w
        if i > 0:
            draw.line([(cx - 24, y_sun + 26), (cx - 24, y_sun + 158)], fill=BORDER_HAIRLINE, width=2)
        draw.text((cx, y_sun + 28), lbl, fill=INK_MUTED, font=f_label)
        val_font = f_metric if i < 2 else f_limb_val
        draw.text((cx, y_sun + 82), _truncate_line(draw, val, val_font, col_w - 40), fill=INK_PRIMARY, font=val_font)

    # -------- Collapsed 2x2 Hairline Vedic Limb Ledger --------
    y_grid = 1004
    grid_h = 620
    half_w = inner_w // 2
    half_h = grid_h // 2

    draw.rectangle([(margin_x, y_grid), (CW - margin_x, y_grid + grid_h)], fill=BG_SURFACE, outline=BORDER_HAIRLINE, width=3)
    draw.line([(margin_x + half_w, y_grid), (margin_x + half_w, y_grid + grid_h)], fill=BORDER_HAIRLINE, width=2)
    draw.line([(margin_x, y_grid + half_h), (CW - margin_x, y_grid + half_h)], fill=BORDER_HAIRLINE, width=2)

    limbs = [
        ("TITHI", str(t0.get("full_name", "-")), _format_tithi_end(t0)),
        ("NAKSHATRA", str(n0.get("name", "-")), f"Until {n0.get('end_time', '-')} · Lord: {n0.get('lord', '-')}"),
        ("YOGA & KARANA", f"{y0.get('name', '-')} / {k0.get('name', '-')}", f"Karana until {k0.get('end_time', '-')}"),
        ("MOON RASHI", str(m0.get("sanskrit", "-")), f"{m0.get('english', '')} · Lord: {m0.get('lord', '-')}"),
    ]
    for idx, (lbl, main_val, sub_val) in enumerate(limbs):
        row = idx // 2
        col = idx % 2
        x0 = margin_x + col * half_w + 42
        y0_cell = y_grid + row * half_h + 44
        max_cw = half_w - 84
        draw.text((x0, y0_cell), lbl, fill=ACCENT_BRASS, font=f_label)
        draw.text((x0, y0_cell + 66), _truncate_line(draw, main_val, f_limb_val, max_cw), fill=INK_PRIMARY, font=f_limb_val)
        draw.text((x0, y0_cell + 168), _truncate_line(draw, sub_val, f_body, max_cw), fill=INK_SECONDARY, font=f_body)

    # -------- Supportive vs Avoid Architectural Cards --------
    y_win = 1676
    win_h = 336
    gap = 40
    card_w = (inner_w - gap) // 2

    abhijit = win.get("abhijit_muhurta") or {}
    bm = win.get("brahma_muhurta") or {}
    rahu = win.get("rahu_kaal") or {}
    yama = win.get("yamaganda") or {}

    # Good card
    draw.rectangle([(margin_x, y_win), (margin_x + card_w, y_win + win_h)], fill=BG_SURFACE, outline=BORDER_HAIRLINE, width=2)
    draw.rectangle([(margin_x, y_win), (margin_x + 12, y_win + win_h)], fill=GOOD_INK)
    good_hdr = "SUPPORTIVE · ABHIJIT" + (" (Wed)" if abhijit.get("wednesday_caution") else "")
    draw.text((margin_x + 42, y_win + 42), good_hdr, fill=GOOD_INK, font=f_label)
    draw.text((margin_x + 42, y_win + 108), _truncate_line(draw, str(abhijit.get("display", "-")), f_win_time, card_w - 72), fill=INK_PRIMARY, font=f_win_time)
    draw.line([(margin_x + 42, y_win + 200), (margin_x + card_w - 36, y_win + 200)], fill=BORDER_HAIRLINE, width=2)
    draw.text((margin_x + 42, y_win + 226), "Brahma Muhurta", fill=INK_MUTED, font=f_body)
    draw.text((margin_x + card_w - 36, y_win + 226), str(bm.get("display", "-")), fill=GOOD_INK, font=f_body_bold, anchor="ra")

    # Avoid card
    rx0 = margin_x + card_w + gap
    draw.rectangle([(rx0, y_win), (rx0 + card_w, y_win + win_h)], fill=BG_SURFACE, outline=BORDER_HAIRLINE, width=2)
    draw.rectangle([(rx0, y_win), (rx0 + 12, y_win + win_h)], fill=AVOID_INK)
    draw.text((rx0 + 42, y_win + 42), "AVOID STARTS · RAHU KAAL", fill=AVOID_INK, font=f_label)
    draw.text((rx0 + 42, y_win + 108), _truncate_line(draw, str(rahu.get("display", "-")), f_win_time, card_w - 72), fill=INK_PRIMARY, font=f_win_time)
    draw.line([(rx0 + 42, y_win + 200), (rx0 + card_w - 36, y_win + 200)], fill=BORDER_HAIRLINE, width=2)
    draw.text((rx0 + 42, y_win + 226), "Yamaganda", fill=INK_MUTED, font=f_body)
    draw.text((rx0 + card_w - 36, y_win + 226), str(yama.get("display", "-")), fill=AVOID_INK, font=f_body_bold, anchor="ra")

    # -------- Upcoming Observance / Date Alert Banner --------
    y_fest = 2064
    fest_h = 372
    fests = panchang.get("upcoming_festivals") or []
    draw.rectangle([(margin_x, y_fest), (CW - margin_x, y_fest + fest_h)], fill=WARN_BG, outline="#E2CAA0", width=2)
    draw.rectangle([(margin_x, y_fest), (margin_x + 12, y_fest + fest_h)], fill=WARN_INK)

    if fests:
        top_f = fests[0]
        draw.text((margin_x + 48, y_fest + 42), "UPCOMING OBSERVANCE", fill=WARN_INK, font=f_label)
        f_title = f"{top_f.get('name', '')} — {top_f.get('date_display', '')}"
        draw.text((margin_x + 48, y_fest + 102), _truncate_line(draw, f_title, f_limb_val, inner_w - 96), fill=INK_PRIMARY, font=f_limb_val)
        split_msg = str(
            top_f.get("split_note")
            or f"Local sunrise observance matches {panchang.get('city_label', '')} horizon."
        )
        wrapped = _wrap_lines(draw, split_msg, f_body, inner_w - 96, max_lines=2)
        for i, line in enumerate(wrapped):
            draw.text((margin_x + 48, y_fest + 196 + i * 56), line, fill=INK_SECONDARY, font=f_body)
        if len(fests) > 1 and len(wrapped) <= 1:
            sec = fests[1]
            draw.text(
                (margin_x + 48, y_fest + 266),
                _truncate_line(draw, f"Next: {sec.get('name', '')} ({sec.get('date_display', '')})", f_body, inner_w - 96),
                fill=WARN_INK,
                font=f_body,
            )
    else:
        draw.text((margin_x + 48, y_fest + 48), "DAILY HOUSEHOLD NOTE", fill=WARN_INK, font=f_label)
        draw.text(
            (margin_x + 48, y_fest + 114),
            _truncate_line(draw, f"Day color: {vara.get('color_bonus', 'Soft cream')}", f_limb_val, inner_w - 96),
            fill=INK_PRIMARY,
            font=f_limb_val,
        )
        draw.text(
            (margin_x + 48, y_fest + 220),
            _truncate_line(draw, f"Compare up to 5 family charts at {domain}/daily", f_body, inner_w - 96),
            fill=INK_SECONDARY,
            font=f_body,
        )

    # -------- Footer --------
    draw.line([(margin_x, 2496), (CW - margin_x, 2496)], fill=BORDER_HAIRLINE, width=2)
    draw.text((margin_x, 2534), f"{domain}/panchang/{city_slug}", fill=ACCENT_VERMILION, font=f_footer)
    draw.text(
        (CW - margin_x, 2534),
        "JPL DE440s Ephemeris · Ad-Free",
        fill=INK_MUTED,
        font=f_footer,
        anchor="ra",
    )

    out_img = img.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    out_img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_festival_card_png(
    festival: dict[str, Any],
    city_obj: dict[str, Any],
    year: int,
    brand_name: str,
    domain: str,
) -> bytes:
    """Render a crisp 2x-supersampled 1080x1350 Editorial Almanac Festival Date-Split PNG card."""
    img = Image.new("RGB", (CW, CH), BG_PARCHMENT)
    draw = ImageDraw.Draw(img)

    f_eyebrow = _load_font(MONO_BOLD_CANDIDATES, 42)
    f_title = _load_font(SERIF_BOLD_CANDIDATES, 108)
    f_sub = _load_font(SANS_REG_CANDIDATES, 48)
    f_label = _load_font(MONO_BOLD_CANDIDATES, 36)
    f_date_hero = _load_font(SERIF_BOLD_CANDIDATES, 68)
    f_val = _load_font(SERIF_BOLD_CANDIDATES, 56)
    f_val_mono = _load_font(MONO_BOLD_CANDIDATES, 46)
    f_body = _load_font(SANS_REG_CANDIDATES, 44)
    f_body_bold = _load_font(SANS_BOLD_CANDIDATES, 44)
    f_footer = _load_font(MONO_REG_CANDIDATES, 38)

    margin_x = 128
    inner_w = CW - margin_x * 2

    # Top vermilion rule & double-hairline editorial frame
    draw.rectangle([(0, 0), (CW, 24)], fill=ACCENT_VERMILION)
    draw.rectangle([(56, 72), (CW - 56, CH - 64)], outline=BORDER_HAIRLINE, width=3)
    draw.rectangle([(70, 86), (CW - 70, CH - 78)], outline="#E5DCCE", width=2)

    # Masthead
    draw.text((margin_x, 140), brand_name.upper(), fill=ACCENT_VERMILION, font=f_eyebrow)
    draw.text(
        (CW - margin_x, 140),
        f"LOCAL VS INDIA · {year}",
        fill=INK_MUTED,
        font=f_eyebrow,
        anchor="ra",
    )

    fest_name = str(festival.get("name") or "Festival")
    fest_slug = str(festival.get("slug") or "")
    city_name = str(city_obj.get("name") or "")
    city_short = str(city_obj.get("short_name") or city_name.split(",")[0])
    city_slug = str(city_obj.get("slug") or "")
    region_label = str(city_obj.get("region_label") or city_obj.get("timezone") or "")

    title_lines = _wrap_lines(draw, fest_name, f_title, inner_w, max_lines=2)
    y_title = 230
    for i, line in enumerate(title_lines):
        draw.text((margin_x, y_title + i * 124), line, fill=INK_PRIMARY, font=f_title)
    y_sub = y_title + len(title_lines) * 124 + 20
    sub_line = f"{city_name} · {region_label}" if region_label else city_name
    draw.text((margin_x, y_sub), _truncate_line(draw, sub_line, f_sub, inner_w), fill=INK_SECONDARY, font=f_sub)

    y_div = y_sub + 96
    draw.line([(margin_x, y_div), (CW - margin_x, y_div)], fill=BORDER_HAIRLINE, width=3)
    draw.line([(margin_x, y_div + 12), (CW - margin_x, y_div + 12)], fill="#E5DCCE", width=2)

    # Helpers & metadata for equal Smartha/Vaishnava display on tradition splits
    def _pretty_iso(iso_s: str) -> str:
        from datetime import date as _d

        try:
            return _d.fromisoformat(iso_s).strftime("%a, %b %d, %Y")
        except Exception:
            return iso_s

    def _pretty_iso_short(iso_s: str) -> str:
        from datetime import date as _d

        try:
            return _d.fromisoformat(iso_s).strftime("%a, %b %d")
        except Exception:
            return iso_s

    extra = festival.get("extra") or {}
    has_trad_split = bool(
        festival.get("has_tradition_split")
        and extra.get("smartha_date")
        and extra.get("vaishnava_date")
    )

    # Status pill / headline
    differs = bool(festival.get("differs_from_india"))
    y_cards = y_div + 76
    card_gap = 44
    card_w = (inner_w - card_gap) // 2
    card_h = 468

    local_date = str(festival.get("date_display") or festival.get("date") or "-")
    india_date = str(festival.get("india_date_display") or festival.get("india_date") or "-")
    lunar_month = str(festival.get("lunar_month") or "")
    category = str(festival.get("category") or "Observance")

    # Left Card: Local Date (both traditions at equal weight when split)
    draw.rectangle([(margin_x, y_cards), (margin_x + card_w, y_cards + card_h)], fill=BG_SURFACE, outline=GOOD_BORDER, width=3)
    draw.rectangle([(margin_x, y_cards), (margin_x + 14, y_cards + card_h)], fill=GOOD_INK)
    if has_trad_split:
        draw.text((margin_x + 48, y_cards + 42), _truncate_line(draw, f"LOCAL · {city_short.upper()} (SPLIT)", f_label, card_w - 84), fill=GOOD_INK, font=f_label)
        draw.text((margin_x + 48, y_cards + 100), _truncate_line(draw, f"Smartha: {_pretty_iso_short(str(extra['smartha_date']))}", f_val, card_w - 84), fill=INK_PRIMARY, font=f_val)
        draw.text((margin_x + 48, y_cards + 170), _truncate_line(draw, f"Vaishnava: {_pretty_iso_short(str(extra['vaishnava_date']))}", f_val, card_w - 84), fill=INK_PRIMARY, font=f_val)
    else:
        draw.text((margin_x + 48, y_cards + 48), _truncate_line(draw, f"LOCAL · {city_short.upper()}", f_label, card_w - 84), fill=GOOD_INK, font=f_label)
        draw.text((margin_x + 48, y_cards + 126), _truncate_line(draw, local_date, f_date_hero, card_w - 84), fill=INK_PRIMARY, font=f_date_hero)
    draw.line([(margin_x + 48, y_cards + 246), (margin_x + card_w - 40, y_cards + 246)], fill=BORDER_HAIRLINE, width=2)
    meta_local = f"{lunar_month} · {category}" if lunar_month else category
    draw.text((margin_x + 48, y_cards + 282), _truncate_line(draw, meta_local, f_body, card_w - 84), fill=INK_SECONDARY, font=f_body)

    # Right Card: India (IST) Reference
    rx0 = margin_x + card_w + card_gap
    draw.rectangle([(rx0, y_cards), (rx0 + card_w, y_cards + card_h)], fill=BG_SURFACE, outline=BORDER_HAIRLINE, width=3)
    draw.rectangle([(rx0, y_cards), (rx0 + 14, y_cards + card_h)], fill=ACCENT_BRASS)
    draw.text((rx0 + 48, y_cards + 48), "INDIA · NEW DELHI (IST)", fill=ACCENT_BRASS, font=f_label)
    draw.text((rx0 + 48, y_cards + 126), _truncate_line(draw, india_date, f_date_hero, card_w - 84), fill=INK_PRIMARY, font=f_date_hero)
    draw.line([(rx0 + 48, y_cards + 246), (rx0 + card_w - 40, y_cards + 246)], fill=BORDER_HAIRLINE, width=2)
    if differs:
        if has_trad_split and str(extra["smartha_date"]) == str(festival.get("india_date", "")):
            status_in = "Smartha matches India"
        elif str(festival.get("date", "")) < str(festival.get("india_date", "")):
            status_in = "Vaishnava: 1 day earlier" if has_trad_split else "1 day earlier locally"
        elif str(festival.get("date", "")) > str(festival.get("india_date", "")):
            status_in = "Vaishnava: 1 day later" if has_trad_split else "1 day later locally"
        else:
            status_in = "Different date vs local sunrise"
        draw.text((rx0 + 48, y_cards + 282), status_in, fill=ACCENT_VERMILION, font=f_body_bold)
    else:
        match_lbl = "Matches Vaishnava date" if has_trad_split else "Matches New Delhi date"
        draw.text((rx0 + 48, y_cards + 282), match_lbl, fill=GOOD_INK, font=f_body_bold)

    # Astronomical Timing Ledger
    rows: list[tuple[str, str, str, str]] = []
    start_local = str(festival.get("start_local") or "").strip()
    end_local = str(festival.get("end_local") or "").strip()
    if extra.get("transition_instant"):
        before_ss = bool(extra.get("before_sunset", True))
        india_ingress = str(festival.get("india_start_local") or "").strip()
        ingress_sub = (
            f"India (IST): {india_ingress}"
            if india_ingress
            else ("Before local sunset (same calendar day)" if before_ss else "After local sunset (next sunrise)")
        )
        rows.append(("SOLAR INGRESS (LOCAL)", str(extra["transition_instant"]), ingress_sub, INK_PRIMARY))
        punya_kala = str(extra.get("punya_kala") or "").strip()
        maha_punya = str(extra.get("maha_punya_kala") or "").strip()
        rows.append(
            (
                "PUNYA KALA",
                punya_kala or "Sun enters Makara (Capricorn)",
                f"Maha Punya: {maha_punya}" if maha_punya else "Marks the start of Uttarayana / Harvest season",
                GOOD_INK if before_ss else ACCENT_BRASS,
            )
        )
        india_before_ss = festival.get("india_before_sunset")
        if differs:
            if india_before_ss is False:
                comp_sub = "Ingress falls after sunset in India (IST)"
            elif not before_ss:
                comp_sub = "Ingress falls after sunset locally"
            else:
                comp_sub = "Different observance date vs India (IST)"
        else:
            comp_sub = "Matches local sunset rule in India"
        rows.append(
            (
                "INDIA COMPARISON",
                f"India observes {india_date}",
                comp_sub,
                ACCENT_VERMILION if differs else GOOD_INK,
            )
        )
    elif start_local:
        span_txt = f"{start_local}  to  {end_local}" if end_local else start_local
        rows.append(("ASTRONOMICAL TITHI (LOCAL)", span_txt, f"Computed for {city_name} sunrise", INK_PRIMARY))

    if extra.get("parana_window"):
        if extra.get("smartha_parana_window"):
            rows.append(
                (
                    "VAISHNAVA PARANA",
                    str(extra["parana_window"]),
                    f"Smartha Parana: {extra['smartha_parana_window']}",
                    GOOD_INK,
                )
            )
        else:
            rows.append(("PARANA (FAST BREAK)", str(extra["parana_window"]), "Break fast after Hari Vasara", GOOD_INK))
    if extra.get("puja_window"):
        rows.append(("KEY MUHURTA WINDOW", str(extra["puja_window"]), "Local auspicious observance window", GOOD_INK))
    if extra.get("smartha_date") and extra.get("vaishnava_date"):
        sm = str(extra["smartha_date"])
        vn = str(extra["vaishnava_date"])
        trad_val = (
            f"Both on {_pretty_iso(sm)}"
            if sm == vn
            else f"Smartha: {_pretty_iso_short(sm)} · Vaishnava: {_pretty_iso_short(vn)}"
        )
        trad_sub = "Same local date for both traditions" if sm == vn else "Tradition split — check your temple"
        rows.append(("SMARTHA / VAISHNAVA", trad_val, trad_sub, INK_PRIMARY))

    y_ledger = y_cards + card_h + 72
    row_h = 286
    ledger_h = max(row_h, len(rows[:3]) * row_h)
    draw.rectangle([(margin_x, y_ledger), (CW - margin_x, y_ledger + ledger_h)], fill=BG_SURFACE, outline=BORDER_HAIRLINE, width=3)

    for idx, (lbl, val, sub, val_color) in enumerate(rows[:3]):
        ry = y_ledger + idx * row_h
        if idx > 0:
            draw.line([(margin_x + 48, ry), (CW - margin_x - 48, ry)], fill=BORDER_HAIRLINE, width=2)
        draw.text((margin_x + 48, ry + 50), lbl, fill=ACCENT_BRASS if val_color == INK_PRIMARY else val_color, font=f_label)
        val_font = f_val_mono if any(ch.isdigit() for ch in val) else f_val
        draw.text((margin_x + 48, ry + 114), _truncate_line(draw, val, val_font, inner_w - 96), fill=val_color, font=val_font)
        draw.text((margin_x + 48, ry + 196), _truncate_line(draw, sub, f_body, inner_w - 96), fill=INK_SECONDARY, font=f_body)

    # Bottom Explainer / Tradition Note Banner
    y_note = y_ledger + ledger_h + 72
    note_h = min(380, max(292, 2432 - y_note))
    draw.rectangle([(margin_x, y_note), (CW - margin_x, y_note + note_h)], fill=WARN_BG, outline="#E2CAA0", width=2)
    draw.rectangle([(margin_x, y_note), (margin_x + 14, y_note + note_h)], fill=WARN_INK)
    draw.text((margin_x + 52, y_note + 44), "WHY DATES CAN DIFFER", fill=WARN_INK, font=f_label)
    why_text = (
        f"Observance follows the tithi or solar ingress at local sunrise/sunset in {city_short} "
        "rather than India IST. Individual temples, Smartha, Vaishnava, or ISKCON calendars may vary."
    )
    why_lines = _wrap_lines(draw, why_text, f_body, inner_w - 104, max_lines=3)
    for i, line in enumerate(why_lines):
        draw.text((margin_x + 52, y_note + 108 + i * 62), line, fill=INK_SECONDARY, font=f_body)

    # Footer
    draw.line([(margin_x, 2496), (CW - margin_x, 2496)], fill=BORDER_HAIRLINE, width=2)
    footer_path = f"{domain}/{fest_slug}/{year}/{city_slug}" if fest_slug else f"{domain}/panchang/{city_slug}"
    draw.text((margin_x, 2532), _truncate_line(draw, footer_path, f_footer, inner_w - 500), fill=ACCENT_VERMILION, font=f_footer)
    draw.text(
        (CW - margin_x, 2532),
        "JPL DE440s · Ad-Free",
        fill=INK_MUTED,
        font=f_footer,
        anchor="ra",
    )

    out_img = img.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    out_img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
