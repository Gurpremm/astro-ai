"""Pillow 1080x1350 parchment WhatsApp Panchang share card renderer."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1080
HEIGHT = 1350

SERIF_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
]
SANS_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
SANS_REG_CANDIDATES = [
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in candidates:
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _truncate_line(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int
) -> str:
    clean = (text or "").strip()
    if draw.textlength(clean, font=font) <= max_width:
        return clean
    while len(clean) > 3 and draw.textlength(clean + "…", font=font) > max_width:
        clean = clean[:-1].rstrip()
    return clean + "…"


def render_panchang_card_png(
    panchang: dict[str, Any],
    brand_name: str,
    domain: str,
    city_slug: str,
) -> bytes:
    """Render a high-contrast 1080x1350 (4:5) parchment WhatsApp Panchang card."""
    img = Image.new("RGB", (WIDTH, HEIGHT), "#FAF6EF")
    draw = ImageDraw.Draw(img)

    f_eyebrow = _load_font(SANS_BOLD_CANDIDATES, 24)
    f_title = _load_font(SERIF_BOLD_CANDIDATES, 54)
    f_sub = _load_font(SANS_REG_CANDIDATES, 28)
    f_label = _load_font(SANS_BOLD_CANDIDATES, 22)
    f_val = _load_font(SANS_BOLD_CANDIDATES, 32)
    f_val_sm = _load_font(SANS_REG_CANDIDATES, 24)
    f_badge = _load_font(SANS_BOLD_CANDIDATES, 25)
    f_footer = _load_font(SANS_REG_CANDIDATES, 21)

    # Outer border & Vermilion top accent stripe
    draw.rectangle([(0, 0), (WIDTH, 18)], fill="#B83B28")
    draw.rectangle([(28, 36), (WIDTH - 28, HEIGHT - 28)], outline="#D9CBB8", width=2)

    # Brand eyebrow + City Header
    draw.text((64, 66), brand_name.upper(), fill="#B83B28", font=f_eyebrow)
    tz_abbr = panchang.get("tz_abbr", "")
    draw.text((WIDTH - 64, 66), tz_abbr, fill="#6B5B4E", font=f_eyebrow, anchor="ra")

    city_title = _truncate_line(draw, panchang.get("city_label", ""), f_title, WIDTH - 128)
    draw.text((64, 108), city_title, fill="#241C15", font=f_title)

    vara = panchang.get("vara", {})
    date_line = f"{panchang.get('date_display', '')} · {vara.get('sanskrit', '')} ({vara.get('lord', '')})"
    draw.text((64, 178), _truncate_line(draw, date_line, f_sub, WIDTH - 128), fill="#6B5B4E", font=f_sub)
    draw.line([(64, 232), (WIDTH - 64, 232)], fill="#D9CBB8", width=2)

    # Sunrise / Sunset / Lunar Month bar
    y_sun = 256
    draw.rounded_rectangle([(64, y_sun), (WIDTH - 64, y_sun + 124)], radius=16, fill="#F3ECE0", outline="#DFD2BE", width=2)
    col_w = (WIDTH - 128) // 3
    lunar_m = panchang.get("lunar_month", {})
    sun_cols = [
        ("SUNRISE", panchang.get("sunrise", "")),
        ("SUNSET", panchang.get("sunset", "")),
        ("LUNAR MONTH", lunar_m.get("amanta", "")),
    ]
    for i, (lbl, val) in enumerate(sun_cols):
        cx = 92 + i * col_w
        draw.text((cx, y_sun + 22), lbl, fill="#7A6552", font=f_label)
        draw.text((cx, y_sun + 58), _truncate_line(draw, str(val), f_val, col_w - 30), fill="#241C15", font=f_val)

    # Core Panchang Limbs (2x2 Grid)
    t0 = (panchang.get("tithis") or [{}])[0]
    n0 = (panchang.get("nakshatras") or [{}])[0]
    y0 = (panchang.get("yogas") or [{}])[0]
    k0 = (panchang.get("karanas") or [{}])[0]
    m0 = (panchang.get("moon_rashis") or [{}])[0]

    grid_cards = [
        (
            "TITHI",
            t0.get("full_name", "—"),
            f"Until {t0.get('end_time', '—')}" + (" (next day)" if t0.get("ends_next_day") else ""),
        ),
        (
            "NAKSHATRA",
            n0.get("name", "—"),
            f"Until {n0.get('end_time', '—')} · Lord: {n0.get('lord', '—')}",
        ),
        (
            "YOGA & KARANA",
            f"{y0.get('name', '—')} / {k0.get('name', '—')}",
            f"Karana until {k0.get('end_time', '—')}",
        ),
        (
            "MOON SIGN",
            m0.get("sanskrit", "—"),
            f"{m0.get('english', '')} · Rashi Lord: {m0.get('lord', '—')}",
        ),
    ]

    box_w = (WIDTH - 128 - 24) // 2
    box_h = 152
    y_grid_start = 408
    for idx, (lbl, main_val, sub_val) in enumerate(grid_cards):
        row = idx // 2
        col = idx % 2
        x0 = 64 + col * (box_w + 24)
        y_box = y_grid_start + row * (box_h + 20)
        draw.rounded_rectangle(
            [(x0, y_box), (x0 + box_w, y_box + box_h)],
            radius=16,
            fill="#FFFFFF",
            outline="#DFD2BE",
            width=2,
        )
        draw.text((x0 + 24, y_box + 22), lbl, fill="#8C7158", font=f_label)
        draw.text(
            (x0 + 24, y_box + 56),
            _truncate_line(draw, main_val, f_val, box_w - 48),
            fill="#241C15",
            font=f_val,
        )
        draw.text(
            (x0 + 24, y_box + 106),
            _truncate_line(draw, sub_val, f_val_sm, box_w - 48),
            fill="#6B5B4E",
            font=f_val_sm,
        )

    # Green (Abhijit / Brahma) vs Red (Rahu Kaal / Yamaganda) Windows
    win = panchang.get("windows", {})
    abhijit = win.get("abhijit_muhurta", {})
    rahu = win.get("rahu_kaal", {})
    yama = win.get("yamaganda", {})

    y_win = 760
    win_h = 186
    # Green Box
    draw.rounded_rectangle(
        [(64, y_win), (64 + box_w, y_win + win_h)],
        radius=16,
        fill="#E8F3EC",
        outline="#A4D1B6",
        width=2,
    )
    abhijit_lbl = "GOOD WINDOW · ABHIJIT" + (" (Wed caution)" if abhijit.get("wednesday_caution") else "")
    draw.text((88, y_win + 24), abhijit_lbl, fill="#1E6B45", font=f_label)
    draw.text(
        (88, y_win + 64),
        _truncate_line(draw, abhijit.get("display", "—"), f_val, box_w - 48),
        fill="#154F32",
        font=f_val,
    )
    bm = win.get("brahma_muhurta", {})
    draw.text(
        (88, y_win + 120),
        _truncate_line(draw, f"Brahma Muhurta: {bm.get('display', '—')}", f_val_sm, box_w - 48),
        fill="#1E6B45",
        font=f_val_sm,
    )

    # Red Box
    rx0 = 64 + box_w + 24
    draw.rounded_rectangle(
        [(rx0, y_win), (rx0 + box_w, y_win + win_h)],
        radius=16,
        fill="#FCECE9",
        outline="#E6ACA2",
        width=2,
    )
    draw.text((rx0 + 24, y_win + 24), "AVOID STARTS · RAHU KAAL", fill="#A82E22", font=f_label)
    draw.text(
        (rx0 + 24, y_win + 64),
        _truncate_line(draw, rahu.get("display", "—"), f_val, box_w - 48),
        fill="#7E2017",
        font=f_val,
    )
    draw.text(
        (rx0 + 24, y_win + 120),
        _truncate_line(draw, f"Yamaganda: {yama.get('display', '—')}", f_val_sm, box_w - 48),
        fill="#A82E22",
        font=f_val_sm,
    )

    # Upcoming Festival / US-vs-India Date Alert
    y_fest = 976
    fests = panchang.get("upcoming_festivals") or []
    draw.rounded_rectangle(
        [(64, y_fest), (WIDTH - 64, y_fest + 216)],
        radius=16,
        fill="#FFF3DC",
        outline="#E8C37A",
        width=2,
    )
    if fests:
        top_f = fests[0]
        draw.text((92, y_fest + 24), "UPCOMING OBSERVANCE ALERT", fill="#9E5A10", font=f_label)
        f_title_str = f"{top_f.get('name', '')} — {top_f.get('date_display', '')}"
        draw.text(
            (92, y_fest + 62),
            _truncate_line(draw, f_title_str, f_val, WIDTH - 184),
            fill="#4A2B06",
            font=f_val,
        )
        split_msg = top_f.get("split_note") or (
            f"Local sunrise date matches {panchang.get('city_label', '')} horizon."
        )
        draw.text(
            (92, y_fest + 118),
            _truncate_line(draw, split_msg, f_badge, WIDTH - 184),
            fill="#804609",
            font=f_badge,
        )
        if len(fests) > 1:
            second = fests[1]
            draw.text(
                (92, y_fest + 162),
                _truncate_line(draw, f"Next: {second.get('name', '')} ({second.get('date_display', '')})", f_val_sm, WIDTH - 184),
                fill="#7A5B32",
                font=f_val_sm,
            )
    else:
        draw.text((92, y_fest + 28), "DAILY FAMILY CHECKLIST", fill="#9E5A10", font=f_label)
        draw.text(
            (92, y_fest + 70),
            f"Day Color Bonus: {vara.get('color_bonus', 'Soft cream')}",
            fill="#4A2B06",
            font=f_val,
        )
        draw.text(
            (92, y_fest + 126),
            _truncate_line(
                draw,
                f"Compare up to 5 family charts at {domain}/daily",
                f_val_sm,
                WIDTH - 184,
            ),
            fill="#804609",
            font=f_val_sm,
        )

    # Footer
    draw.line([(64, 1236), (WIDTH - 64, 1236)], fill="#D9CBB8", width=2)
    draw.text((64, 1258), f"{domain}/panchang/{city_slug}", fill="#B83B28", font=f_eyebrow)
    draw.text(
        (WIDTH - 64, 1262),
        "Public-domain JPL DE440s ephemeris · Ad-free",
        fill="#6B5B4E",
        font=f_footer,
        anchor="ra",
    )

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
