"""Publication-grade vector Janma Patrika PDF generator (ReportLab)."""

from __future__ import annotations

import io
from typing import Any

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# Warm Modern-Heritage Palette
COL_VERMILION = colors.HexColor("#B33B1D")
COL_BRASS = colors.HexColor("#B69868")
COL_BRASS_LIGHT = colors.HexColor("#D7C4A3")
COL_INK = colors.HexColor("#1F2536")
COL_MUTED = colors.HexColor("#5C6475")
COL_PARCHMENT = colors.HexColor("#FDF9F1")
COL_SAND = colors.HexColor("#F5EDE0")
COL_SOFT_RED = colors.HexColor("#FDF1EB")
COL_POSITIVE = colors.HexColor("#1F6B43")
COL_DANGER = colors.HexColor("#9F2B20")

PLANET_LABELS = {
    "Lagna": ("Lg", "As", colors.HexColor("#B33B1D")),
    "Sun": ("Sur", "Su", colors.HexColor("#B84B14")),
    "Moon": ("Cha", "Mo", colors.HexColor("#2F5E8E")),
    "Mars": ("Man", "Ma", colors.HexColor("#A82626")),
    "Mercury": ("Bud", "Me", colors.HexColor("#28724F")),
    "Jupiter": ("Gur", "Ju", colors.HexColor("#9E6E14")),
    "Venus": ("Shu", "Ve", colors.HexColor("#8E3A6C")),
    "Saturn": ("Sha", "Sa", colors.HexColor("#394161")),
    "Rahu": ("Rah", "Ra", colors.HexColor("#5D4C6E")),
    "Ketu": ("Ket", "Ke", colors.HexColor("#6E5840")),
}

RASHI_SHORT = ["Mes", "Vri", "Mit", "Kar", "Sim", "Kan", "Tul", "Vsc", "Dha", "Mak", "Kum", "Mee"]

# North Indian house centers in normalized 0..1 SVG space (top-left origin)
NORTH_POS = {
    1: (0.50, 0.25, 0.50, 0.43),
    2: (0.25, 0.09, 0.25, 0.20),
    3: (0.082, 0.25, 0.20, 0.25),
    4: (0.25, 0.50, 0.42, 0.50),
    5: (0.082, 0.75, 0.20, 0.75),
    6: (0.25, 0.91, 0.25, 0.80),
    7: (0.50, 0.75, 0.50, 0.58),
    8: (0.75, 0.91, 0.75, 0.80),
    9: (0.918, 0.75, 0.80, 0.75),
    10: (0.75, 0.50, 0.58, 0.50),
    11: (0.918, 0.25, 0.80, 0.25),
    12: (0.75, 0.09, 0.75, 0.20),
}

SOUTH_GRID = {
    11: (0, 0), 0: (1, 0), 1: (2, 0), 2: (3, 0),
    3: (3, 1), 4: (3, 2), 5: (3, 3), 6: (2, 3),
    7: (1, 3), 8: (0, 3), 9: (0, 2), 10: (0, 1),
}


def _safe(text: Any) -> str:
    """Clean unicode punctuation unsupported by base Helvetica/Times fonts."""
    s = str(text if text is not None else "-")
    return (
        s.replace("′", "'")
        .replace("″", '"')
        .replace("—", " - ")
        .replace("–", "-")
        .replace("→", "->")
        .replace("·", "|")
    )


def _draw_vedic_chart(
    chart: dict[str, Any],
    size: float,
    chart_style: str,
    label_mode: str,
    retrograde_map: dict[str, bool],
) -> Drawing:
    """Render a crisp vector North Indian or South Indian Kundali chart as a ReportLab Drawing."""
    d = Drawing(size, size)
    pad = 2.0
    w = size - 2 * pad

    def fy(norm_y: float) -> float:
        return pad + (1.0 - norm_y) * w

    def fx(norm_x: float) -> float:
        return pad + norm_x * w

    def fmt_body(body: str) -> tuple[str, Any]:
        vedic, eng, col = PLANET_LABELS.get(body, (body[:3], body[:2], COL_INK))
        lbl = vedic if label_mode == "vedic" else eng
        if body not in ("Lagna", "Rahu", "Ketu") and retrograde_map.get(body):
            lbl = f"{lbl}*"
        return lbl, col

    font_p = max(5.6, size * 0.038)
    font_s = max(5.2, size * 0.032)

    if chart_style == "north":
        d.add(Rect(pad, pad, w, w, fillColor=COL_PARCHMENT, strokeColor=COL_BRASS, strokeWidth=1.1))
        d.add(Line(pad, pad, pad + w, pad + w, strokeColor=COL_BRASS_LIGHT, strokeWidth=0.75))
        d.add(Line(pad, pad + w, pad + w, pad, strokeColor=COL_BRASS_LIGHT, strokeWidth=0.75))
        d.add(
            Polygon(
                [fx(0.5), fy(0.0), fx(1.0), fy(0.5), fx(0.5), fy(1.0), fx(0.0), fy(0.5)],
                fillColor=None,
                strokeColor=COL_BRASS,
                strokeWidth=0.95,
            )
        )

        side_houses = {3, 5, 9, 11}
        wide_houses = {2, 6, 8, 12}
        lagna_sign = chart["lagna_sign"]
        for house in range(1, 13):
            nx, ny, sx, sy = NORTH_POS[house]
            sign_num = ((lagna_sign + house - 1) % 12) + 1
            d.add(
                String(
                    fx(sx),
                    fy(sy) - font_s * 0.35,
                    str(sign_num),
                    textAnchor="middle",
                    fontName="Helvetica",
                    fontSize=font_s,
                    fillColor=COL_BRASS,
                )
            )
            residents = chart["houses"].get(str(house), [])
            if not residents:
                continue
            is_side = house in side_houses
            per_row = 1 if is_side else (3 if (house in wide_houses and len(residents) >= 3) else 2)
            cur_font = font_p * (0.85 if (is_side and len(residents) >= 4) or (per_row == 3) else 1.0)
            rows = [residents[i : i + per_row] for i in range(0, len(residents), per_row)]
            line_h = cur_font * 1.18
            base_y = fy(ny) + ((len(rows) - 1) * line_h) / 2.0 - cur_font * 0.35
            for r_i, row_bodies in enumerate(rows):
                txt = " ".join(fmt_body(b)[0] for b in row_bodies)
                col = fmt_body(row_bodies[0])[1] if len(row_bodies) == 1 else COL_INK
                d.add(
                    String(
                        fx(nx),
                        base_y - r_i * line_h,
                        txt,
                        textAnchor="middle",
                        fontName="Helvetica-Bold",
                        fontSize=cur_font,
                        fillColor=col,
                    )
                )
    else:
        # South Indian 4x4 grid
        cell = w / 4.0
        d.add(Rect(pad, pad, w, w, fillColor=COL_PARCHMENT, strokeColor=COL_BRASS, strokeWidth=1.1))
        d.add(
            Rect(
                pad + cell,
                pad + cell,
                cell * 2,
                cell * 2,
                fillColor=COL_SAND,
                strokeColor=COL_BRASS,
                strokeWidth=0.9,
            )
        )
        d.add(
            String(
                size / 2,
                size / 2 + font_p * 0.8,
                chart["code"],
                textAnchor="middle",
                fontName="Times-Bold",
                fontSize=max(9.0, size * 0.075),
                fillColor=COL_VERMILION,
            )
        )
        d.add(
            String(
                size / 2,
                size / 2 - font_p * 0.6,
                _safe(chart["name"])[:18],
                textAnchor="middle",
                fontName="Helvetica-Bold",
                fontSize=max(5.5, size * 0.036),
                fillColor=COL_INK,
            )
        )
        d.add(
            String(
                size / 2,
                size / 2 - font_p * 1.9,
                f"Lg: {chart['lagna_rashi']}",
                textAnchor="middle",
                fontName="Helvetica",
                fontSize=font_s,
                fillColor=COL_MUTED,
            )
        )

        for s_idx in range(12):
            c, r = SOUTH_GRID[s_idx]
            x0 = pad + c * cell
            y0 = pad + (3 - r) * cell
            is_lagna = s_idx == chart["lagna_sign"]
            d.add(
                Rect(
                    x0,
                    y0,
                    cell,
                    cell,
                    fillColor=COL_SOFT_RED if is_lagna else None,
                    strokeColor=COL_BRASS_LIGHT,
                    strokeWidth=0.75,
                )
            )
            if is_lagna:
                d.add(Line(x0, y0 + cell - cell * 0.22, x0 + cell * 0.22, y0 + cell, strokeColor=COL_VERMILION, strokeWidth=1.0))
            d.add(
                String(
                    x0 + cell - 2.5,
                    y0 + cell - font_s - 2.0,
                    RASHI_SHORT[s_idx],
                    textAnchor="end",
                    fontName="Helvetica",
                    fontSize=font_s * 0.9,
                    fillColor=COL_BRASS,
                )
            )
            bodies = chart["signs"].get(str(s_idx), [])
            rows = [bodies[i : i + 2] for i in range(0, len(bodies), 2)]
            line_h = font_p * 1.2
            top_y = y0 + cell * 0.62
            for r_i, row_bodies in enumerate(rows):
                txt = " ".join(fmt_body(b)[0] for b in row_bodies)
                d.add(
                    String(
                        x0 + cell / 2.0,
                        top_y - r_i * line_h,
                        txt,
                        textAnchor="middle",
                        fontName="Helvetica-Bold",
                        fontSize=font_p * 0.92,
                        fillColor=COL_INK,
                    )
                )

    return d


def _std_table(data: list[list[Any]], col_widths: list[float] | None = None, font_size: float = 7.6) -> Table:
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), COL_SAND),
                ("TEXTCOLOR", (0, 0), (-1, 0), COL_INK),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), font_size),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 1), (-1, -1), font_size),
                ("TEXTCOLOR", (0, 1), (-1, -1), COL_INK),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, COL_PARCHMENT]),
                ("GRID", (0, 0), (-1, -1), 0.35, COL_BRASS_LIGHT),
                ("LINEBELOW", (0, 0), (-1, 0), 0.9, COL_BRASS),
                ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.8),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    return t


def build_patrika_pdf(
    patrika: dict[str, Any],
    chart_style: str = "north",
    label_mode: str = "vedic",
    brand_name: str = "VedicTimeDemo",
) -> bytes:
    """Render the complete Janma Patrika (all details & all 21 charts) into a PDF byte stream."""
    buf = io.BytesIO()
    meta = patrika["meta"]
    summary = patrika["summary"]
    panchang = patrika["panchang"]

    style_key = "south" if chart_style.lower() == "south" else "north"
    lbl_key = "english" if label_mode.lower() == "english" else "vedic"

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=16 * mm,
        bottomMargin=15 * mm,
        title=f"Janma Patrika - {meta['name']}",
        author=_safe(brand_name),
    )

    styles = getSampleStyleSheet()
    st_title = ParagraphStyle(
        "PatrikaTitle",
        parent=styles["Title"],
        fontName="Times-Bold",
        fontSize=22,
        leading=26,
        textColor=COL_VERMILION,
        alignment=1,
        spaceAfter=2,
    )
    st_sub = ParagraphStyle(
        "PatrikaSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12.5,
        textColor=COL_MUTED,
        alignment=1,
        spaceAfter=10,
    )
    st_h2 = ParagraphStyle(
        "SecH2",
        parent=styles["Heading2"],
        fontName="Times-Bold",
        fontSize=13.5,
        leading=17,
        textColor=COL_VERMILION,
        spaceBefore=10,
        spaceAfter=5,
    )
    st_body = ParagraphStyle(
        "BodySm",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.3,
        leading=11.5,
        textColor=COL_INK,
    )
    st_cell = ParagraphStyle(
        "TableCellSm",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=6.8,
        leading=8.5,
        textColor=COL_INK,
    )
    st_caption = ParagraphStyle(
        "Cap",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.2,
        leading=9.5,
        textColor=COL_MUTED,
        alignment=1,
    )
    st_chart_lbl = ParagraphStyle(
        "ChartLbl",
        parent=styles["Normal"],
        fontName="Times-Bold",
        fontSize=9.5,
        leading=12,
        textColor=COL_INK,
        alignment=1,
    )

    retrograde_map = {g["graha"]: g["retrograde"] for g in patrika["d1_tables"]["grahas"]}
    story: list[Any] = []
    avail_w = A4[0] - 28 * mm

    # ---------------- PAGE 1: COVER HEADER, BIRTH PANCHANGAM, D1 & D9 CHARTS ----------------
    story.append(Paragraph("JANMA PATRIKA", st_title))
    story.append(
        Paragraph(
            f"<b>{_safe(meta['name'])}</b> ({_safe(meta['gender'])})  |  Born {_safe(meta['birth_date'])} at {_safe(meta['birth_time'])} "
            f"({_safe(meta['timezone'])}, UTC{_safe(meta['utc_offset'])})<br/>"
            f"{_safe(meta['place_name'])} ({meta['lat']}°, {meta['lon']}°)  |  "
            f"Ayanamsha: {_safe(meta['ayanamsha']).upper()} ({meta['ayanamsha_deg']}°)  |  Rahu: {_safe(meta['rahu_mode']).title()}",
            st_sub,
        )
    )

    # Identity & Panchangam Summary Grid
    story.append(Paragraph("Birth Summary &amp; Panchangam", st_h2))
    panchang_rows = [
        [
            "Lagna (Ascendant)", _safe(summary["lagna"]),
            "Vara (Weekday)", _safe(panchang["vara"]),
        ],
        [
            "Moon Sign (Rashi)", _safe(summary["moon_sign"]),
            "Tithi & Paksha", _safe(f"{panchang['paksha']} {panchang['tithi']} ({panchang['tithi_elapsed_pct']}%)"),
        ],
        [
            "Sun Sign (Sidereal)", _safe(summary["sun_sign"]),
            "Birth Nakshatra", _safe(f"{panchang['nakshatra']} Pada {panchang['nakshatra_pada']} ({panchang['nakshatra_lord']})"),
        ],
        [
            "Active Dasha", _safe(summary["current_dasha_full"]),
            "Nitya Yoga / Karana", _safe(f"{panchang['yoga']} / {panchang['karana']}"),
        ],
        [
            "Sunrise / Sunset", _safe(f"{panchang['sunrise']} / {panchang['sunset']}"),
            "Lunar Month / Gana", _safe(f"{panchang['lunar_month_amanta']} / {panchang['gana']}"),
        ],
    ]
    p_tbl = Table(panchang_rows, colWidths=[avail_w * 0.19, avail_w * 0.31, avail_w * 0.19, avail_w * 0.31])
    p_tbl.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                ("FONTNAME", (3, 0), (3, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.8),
                ("BACKGROUND", (0, 0), (0, -1), COL_SAND),
                ("BACKGROUND", (2, 0), (2, -1), COL_SAND),
                ("BACKGROUND", (1, 0), (1, -1), COL_PARCHMENT),
                ("BACKGROUND", (3, 0), (3, -1), COL_PARCHMENT),
                ("GRID", (0, 0), (-1, -1), 0.4, COL_BRASS_LIGHT),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(p_tbl)
    story.append(Spacer(1, 10))

    # Main Charts: D1 Rashi & D9 Navamsha side-by-side
    story.append(Paragraph(f"Primary Birth Charts ({style_key.title()} Indian Style · * = Retrograde)", st_h2))
    main_size = 76 * mm
    d1_draw = _draw_vedic_chart(patrika["vargas"]["D1"], main_size, style_key, lbl_key, retrograde_map)
    d9_draw = _draw_vedic_chart(patrika["vargas"]["D9"], main_size, style_key, lbl_key, retrograde_map)
    chart_pair = Table(
        [
            [Paragraph("D1 — Rashi (Lagna) Chart", st_chart_lbl), Paragraph("D9 — Navamsha Chart", st_chart_lbl)],
            [d1_draw, d9_draw],
            [
                Paragraph(_safe(patrika["vargas"]["D1"]["domain"]), st_caption),
                Paragraph(_safe(patrika["vargas"]["D9"]["domain"]), st_caption),
            ],
        ],
        colWidths=[avail_w / 2.0, avail_w / 2.0],
    )
    chart_pair.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(chart_pair)

    # ---------------- PAGE 2: D1 GRAHA & BHAVA DETAILS ----------------
    story.append(PageBreak())
    story.append(Paragraph("D1 Rashi — Planetary (Graha) Details", st_h2))
    g_rows = [["Graha", "Longitude", "Rashi", "Nakshatra (Pada)", "Lord / Sub", "House", "Rules", "Relationship", "Dignity / Flags"]]
    for g in patrika["d1_tables"]["grahas"]:
        flags = []
        if g["dignity"] != "-":
            flags.append(g["dignity"])
        if g["retrograde"] and g["graha"] not in ("Rahu", "Ketu"):
            flags.append("Retro")
        if g["combust"]:
            flags.append("Combust")
        if g["vargottama"]:
            flags.append("Vargottama")
        g_rows.append(
            [
                f"{g['sanskrit']} ({g['graha']})",
                _safe(g["dms"]),
                g["rashi"],
                Paragraph(_safe(f"{g['nakshatra']} P{g['pada']}"), st_cell),
                f"{g['nakshatra_lord']}/{g['sub_lord']}",
                f"H{g['house']}",
                ",".join(str(x) for x in g["rules_houses"]) or "-",
                Paragraph(_safe(g["relationship"]), st_cell),
                Paragraph(_safe(", ".join(flags) or "-"), st_cell),
            ]
        )
    story.append(
        _std_table(
            g_rows,
            col_widths=[avail_w * 0.16, avail_w * 0.11, avail_w * 0.10, avail_w * 0.16, avail_w * 0.11, avail_w * 0.06, avail_w * 0.06, avail_w * 0.11, avail_w * 0.13],
            font_size=7.0,
        )
    )
    story.append(Spacer(1, 8))

    story.append(Paragraph("D1 Rashi — House (Bhava) Details &amp; Parashari Aspects", st_h2))
    b_rows = [["Bhava", "Rashi", "Owner", "Residents", "Aspected By (Graha Drishti)", "Qualities"]]
    for b in patrika["d1_tables"]["bhavas"]:
        b_rows.append(
            [
                f"House {b['house']}",
                f"{b['rashi']} ({b['rashi_english']})",
                b["owner"],
                Paragraph(_safe(", ".join(b["residents"]) or "-"), st_cell),
                Paragraph(_safe(", ".join(b["aspected_by"]) or "-"), st_cell),
                Paragraph(_safe(b["qualities"]), st_cell),
            ]
        )
    story.append(
        _std_table(
            b_rows,
            col_widths=[avail_w * 0.10, avail_w * 0.19, avail_w * 0.10, avail_w * 0.19, avail_w * 0.22, avail_w * 0.20],
            font_size=7.2,
        )
    )

    # ---------------- PAGE 3: D9 NAVAMSHA TABLE & 11 UPAGRAHAS ----------------
    story.append(PageBreak())
    story.append(Paragraph("D9 Navamsha — Planetary Details", st_h2))
    d9_rows = [["Graha", "Navamsha Deg", "Rashi", "Nakshatra (Pada)", "House", "Rules", "Relationship", "Dignity"]]
    for g in patrika["d9_tables"]["grahas"]:
        d9_rows.append(
            [
                f"{g['sanskrit']} ({g['graha']})",
                _safe(g["dms"]),
                g["rashi"],
                f"{g['nakshatra']} P{g['pada']}",
                f"H{g['house']}",
                ",".join(str(x) for x in g["rules_houses"]) or "-",
                g["relationship"],
                g["dignity"],
            ]
        )
    story.append(
        _std_table(
            d9_rows,
            col_widths=[avail_w * 0.17, avail_w * 0.12, avail_w * 0.11, avail_w * 0.18, avail_w * 0.07, avail_w * 0.08, avail_w * 0.14, avail_w * 0.13],
            font_size=7.3,
        )
    )
    story.append(Spacer(1, 10))

    story.append(Paragraph("Upagrahas (11 Classical Sub-Planets)", st_h2))
    u_rows = [["Upagraha", "Longitude", "Rashi", "House", "Nakshatra (Pada)", "Nakshatra Lord"]]
    for u in patrika["upagrahas"]:
        u_rows.append(
            [
                u["name"],
                _safe(u["dms"]),
                f"{u['rashi']} ({u['rashi_english']})",
                f"H{u['house']}",
                f"{u['nakshatra']} P{u['pada']}",
                u["nakshatra_lord"],
            ]
        )
    story.append(
        _std_table(
            u_rows,
            col_widths=[avail_w * 0.20, avail_w * 0.14, avail_w * 0.22, avail_w * 0.09, avail_w * 0.21, avail_w * 0.14],
            font_size=7.5,
        )
    )

    # ---------------- PAGES 4-5: ALL REMAINING DIVISIONAL CHARTS (BC + D2..D60) ----------------
    story.append(PageBreak())
    story.append(Paragraph("Shodashvarga &amp; Extended Divisional Charts (Bhav Chalit &amp; D2 - D60)", st_h2))
    rem_vargas = [
        "BC", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D10",
        "D11", "D12", "D16", "D20", "D24", "D27", "D30", "D40", "D45", "D60",
    ]
    small_size = 43 * mm
    grid_rows: list[list[Any]] = []
    for i in range(0, len(rem_vargas), 3):
        chunk = rem_vargas[i : i + 3]
        cells: list[Any] = []
        for code in chunk:
            v = patrika["vargas"][code]
            inner = Table(
                [
                    [Paragraph(f"{v['code']} - {_safe(v['name'])}", st_chart_lbl)],
                    [_draw_vedic_chart(v, small_size, style_key, lbl_key, retrograde_map)],
                    [Paragraph(f"Lg: {v['lagna_rashi']} | {_safe(v['domain'])}", st_caption)],
                ],
                colWidths=[avail_w / 3.0 - 4],
            )
            inner.setStyle(
                TableStyle(
                    [
                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                        ("TOPPADDING", (0, 0), (-1, -1), 1.0),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                    ]
                )
            )
            cells.append(inner)
        while len(cells) < 3:
            cells.append("")
        grid_rows.append(cells)

    v_grid = Table(grid_rows, colWidths=[avail_w / 3.0] * 3)
    v_grid.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(v_grid)

    # ---------------- ASHTAKAVARGA, SHADBALA & BHAVABALA ----------------
    story.append(PageBreak())
    av = patrika["ashtakavarga"]
    story.append(Paragraph(f"Bhinna &amp; Sarva Ashtakavarga (Total SAV = {av['sarva_total']} Bindus)", st_h2))
    av_rows = [["Planet"] + RASHI_SHORT + ["Total"]]
    for p, vals in av["bhinna"].items():
        av_rows.append([p] + [str(v) for v in vals] + [str(av["bhinna_totals"][p])])
    av_rows.append(["Sarva (SAV)"] + [str(v) for v in av["sarva_by_sign"]] + [str(av["sarva_total"])])
    av_tbl = _std_table(av_rows, col_widths=[avail_w * 0.16] + [avail_w * 0.062] * 12 + [avail_w * 0.096], font_size=7.4)
    av_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, -1), (-1, -1), COL_SOFT_RED),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ]
        )
    )
    story.append(av_tbl)
    story.append(Spacer(1, 8))

    story.append(Paragraph("Shadbala (6-Fold Planetary Strength)", st_h2))
    sb_rows = [["Rank", "Planet", "Sthana", "Dig", "Kala", "Cheshta", "Naisarg.", "Drik", "Rupas", "Req", "Ratio"]]
    for s in sorted(patrika["shadbala"], key=lambda x: x["rank"]):
        sb_rows.append(
            [
                f"#{s['rank']}",
                s["planet"],
                f"{s['sthana']:.1f}",
                f"{s['dig']:.1f}",
                f"{s['kala']:.1f}",
                f"{s['cheshta']:.1f}",
                f"{s['naisargika']:.1f}",
                f"{s['drik']:.1f}",
                f"{s['total_rupas']:.2f}R",
                f"{s['required_rupas']:.1f}R",
                f"{s['strength_ratio']:.2f}x",
            ]
        )
    story.append(_std_table(sb_rows, font_size=7.2))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Bhavabala (12-House Strength)", st_h2))
    bb_rows = [["House", "Rashi", "Lord", "Bhavadhipati", "Dig", "Drishti", "Total Rupas", "Rank"]]
    for b in patrika["bhavabala"]:
        bb_rows.append(
            [
                f"House {b['house']}",
                b["rashi"],
                b["owner"],
                f"{b['bhavadhipati']:.1f}",
                f"{b['dig']:.1f}",
                f"{b['drishti']:.1f}",
                f"{b['total_rupas']:.2f}R",
                f"#{b['rank']}",
            ]
        )
    story.append(_std_table(bb_rows, font_size=7.2))

    # ---------------- YOGAS, DOSHAS & LIVE GOCHARA TRANSITS ----------------
    story.append(PageBreak())
    story.append(Paragraph("Parashari Yogas, Doshas &amp; Sade Sati", st_h2))
    sade = patrika["sade_sati"]
    story.append(
        Paragraph(
            f"<b>Live Shani Sade Sati / Dhaiya:</b> {_safe(sade['phase'])} "
            f"(Status: {'Active' if sade['active'] else 'Clear'})",
            st_body,
        )
    )
    story.append(Spacer(1, 6))

    y_rows = [["Yoga Name", "Category", "Strength", "Planets", "Interpretation"]]
    for y in patrika["yogas"]:
        y_rows.append(
            [
                Paragraph(f"<b>{_safe(y['name'])}</b>", st_body),
                Paragraph(_safe(y["category"]), st_cell),
                y["strength"],
                Paragraph(_safe(", ".join(y["planets"])), st_cell),
                Paragraph(_safe(y["description"]), st_body),
            ]
        )
    if len(y_rows) > 1:
        story.append(
            _std_table(
                y_rows,
                col_widths=[avail_w * 0.21, avail_w * 0.14, avail_w * 0.09, avail_w * 0.14, avail_w * 0.42],
                font_size=7.3,
            )
        )
        story.append(Spacer(1, 8))

    d_rows = [["Dosha", "Status", "Details & Cancellations", "Guidance"]]
    for dos in patrika["doshas"]:
        det = _safe(dos["details"])
        if dos["cancellations"]:
            det += f"<br/><i>Mitigations: {_safe('; '.join(dos['cancellations']))}</i>"
        d_rows.append(
            [
                Paragraph(f"<b>{_safe(dos['name'])}</b>", st_body),
                dos["severity"] if dos["present"] else "Clear",
                Paragraph(det, st_body),
                Paragraph(_safe(dos["guidance"]), st_body),
            ]
        )
    story.append(
        _std_table(
            d_rows,
            col_widths=[avail_w * 0.20, avail_w * 0.13, avail_w * 0.37, avail_w * 0.30],
            font_size=7.3,
        )
    )
    story.append(Spacer(1, 10))

    gochara = patrika["gochara"]
    story.append(Paragraph(f"Gochara (Planetary Transits as of {_safe(gochara['as_of_utc'])})", st_h2))
    t_rows = [["Graha", "Transit Rashi", "Degree", "Nakshatra (Pada)", "From Moon", "From Lagna"]]
    for p in gochara["planets"]:
        r_mark = " (R)" if (p["retrograde"] and p["graha"] not in ("Rahu", "Ketu")) else ""
        t_rows.append(
            [
                f"{p['sanskrit']} ({p['graha']}){r_mark}",
                f"{p['rashi']} ({p['rashi_english']})",
                _safe(p["dms"]),
                f"{p['nakshatra']} P{p['pada']}",
                f"House {p['house_from_moon']}",
                f"House {p['house_from_lagna']}",
            ]
        )
    story.append(_std_table(t_rows, font_size=7.4))

    # ---------------- 120-YEAR VIMSHOTTARI DASHA ----------------
    story.append(PageBreak())
    dasha = patrika["dasha"]
    story.append(Paragraph("120-Year Vimshottari Dasha (Mahadasha &amp; Antardasha)", st_h2))
    story.append(
        Paragraph(
            f"<b>Currently Active:</b> {_safe(summary['current_dasha_full'])}  |  "
            f"<b>Birth Nakshatra:</b> {dasha['birth_nakshatra']} ({dasha['birth_nakshatra_lord']})  |  "
            f"<b>Balance at Birth:</b> {dasha['balance_at_birth_years']} yrs",
            st_body,
        )
    )
    story.append(Spacer(1, 8))

    # Pack 9 Mahadashas into a clean 3x3 grid of compact Antardasha mini-tables
    maha_blocks: list[Table] = []
    for m in dasha["mahadashas"]:
        hdr = f"{m['lord']} MD ({m['years']}y){' [ACTIVE]' if m['is_active'] else ''}: {m['start']} to {m['end']}"
        rows = [[hdr, ""]]
        for a in m["antardashas"]:
            mark = "* " if a["is_active"] else ""
            rows.append([f"{mark}{m['lord']}-{a['lord']}", f"{a['start']} .. {a['end']}"])
        mt = Table(rows, colWidths=[avail_w * 0.145, avail_w * 0.175])
        mt.setStyle(
            TableStyle(
                [
                    ("SPAN", (0, 0), (1, 0)),
                    ("BACKGROUND", (0, 0), (-1, 0), COL_SOFT_RED if m["is_active"] else COL_SAND),
                    ("TEXTCOLOR", (0, 0), (-1, 0), COL_VERMILION if m["is_active"] else COL_INK),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                    ("FONTSIZE", (0, 0), (-1, -1), 6.2),
                    ("FONTSIZE", (0, 0), (-1, 0), 5.9),
                    ("GRID", (0, 0), (-1, -1), 0.3, COL_BRASS_LIGHT),
                    ("LEFTPADDING", (0, 0), (-1, -1), 3),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                    ("TOPPADDING", (0, 0), (-1, -1), 2.2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
                ]
            )
        )
        maha_blocks.append(mt)

    dasha_grid_rows = [maha_blocks[i : i + 3] for i in range(0, len(maha_blocks), 3)]
    d_grid = Table(dasha_grid_rows, colWidths=[avail_w / 3.0] * 3)
    d_grid.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    story.append(d_grid)

    def _on_page(canvas, doc_obj):
        canvas.saveState()
        canvas.setStrokeColor(COL_BRASS_LIGHT)
        canvas.setLineWidth(0.5)
        canvas.line(14 * mm, A4[1] - 11 * mm, A4[0] - 14 * mm, A4[1] - 11 * mm)
        canvas.line(14 * mm, 11 * mm, A4[0] - 14 * mm, 11 * mm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(COL_MUTED)
        canvas.drawString(14 * mm, A4[1] - 9.5 * mm, f"{_safe(brand_name)} | Janma Patrika - {_safe(meta['name'])}")
        ephe_label = _safe(meta.get("ephemeris_label", "NASA JPL DE440s"))
        canvas.drawRightString(A4[0] - 14 * mm, A4[1] - 9.5 * mm, f"{ephe_label} ({meta['ayanamsha'].upper()})")
        canvas.drawString(14 * mm, 7.5 * mm, "Computed with Parashari Jyotish (BPHS) standards | Public-domain JPL DE440s (not affiliated with NASA)")
        canvas.drawRightString(A4[0] - 14 * mm, 7.5 * mm, f"Page {doc_obj.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    return buf.getvalue()


def build_manglik_second_opinion_pdf(
    analysis: dict[str, Any],
    patrika: dict[str, Any],
    partner_comparison: dict[str, Any] | None = None,
    narrative_sections: dict[str, str] | None = None,
    brand_name: str = "VedicTimeDemo",
    domain: str = "demo.example.com",
    chart_style: str = "north",
) -> bytes:
    """Render a multi-page cited Manglik & Match Second Opinion PDF using ReportLab."""
    buf = io.BytesIO()
    meta = patrika["meta"]
    summary = patrika["summary"]
    retrograde_map = {g["graha"]: g["retrograde"] for g in patrika["d1_tables"]["grahas"]}
    style_key = "south" if chart_style.lower() == "south" else "north"

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=16 * mm,
        bottomMargin=15 * mm,
        title=f"Manglik Second Opinion - {meta['name']}",
        author=_safe(brand_name),
    )

    styles = getSampleStyleSheet()
    st_title = ParagraphStyle(
        "MTitle", parent=styles["Title"], fontName="Times-Bold", fontSize=20, leading=24,
        textColor=COL_VERMILION, alignment=1, spaceAfter=4,
    )
    st_sub = ParagraphStyle(
        "MSub", parent=styles["Normal"], fontName="Helvetica", fontSize=9.2, leading=13,
        textColor=COL_MUTED, alignment=1, spaceAfter=10,
    )
    st_h2 = ParagraphStyle(
        "MH2", parent=styles["Heading2"], fontName="Times-Bold", fontSize=13.5, leading=17,
        textColor=COL_VERMILION, spaceBefore=10, spaceAfter=6,
    )
    st_body = ParagraphStyle(
        "MBody", parent=styles["Normal"], fontName="Helvetica", fontSize=9.2, leading=13.5,
        textColor=COL_INK, spaceAfter=6,
    )
    st_box = ParagraphStyle(
        "MBox", parent=styles["Normal"], fontName="Helvetica", fontSize=9.2, leading=13.5,
        textColor=COL_INK,
    )
    st_cell = ParagraphStyle(
        "MCell", parent=styles["Normal"], fontName="Helvetica", fontSize=7.8, leading=10.5,
        textColor=COL_INK,
    )
    st_lbl = ParagraphStyle(
        "MLbl", parent=styles["Normal"], fontName="Times-Bold", fontSize=9.5, leading=12,
        textColor=COL_INK, alignment=1,
    )

    avail_w = A4[0] - 28 * mm
    narr = narrative_sections or {}
    placements = analysis["placements"]
    d9_ctx = analysis["d9_context"]
    dasha_ctx = analysis["dasha_context"]
    story: list[Any] = []

    # -------- PAGE 1: VERDICT, BIRTH METADATA, D1 & D9 CHARTS --------
    story.append(Paragraph("MANGLIK &amp; MATCH SECOND OPINION", st_title))
    story.append(
        Paragraph(
            f"<b>{_safe(meta['name'])}</b>  |  Born {_safe(meta['birth_date'])} at {_safe(meta['birth_time'])} "
            f"({_safe(meta['timezone'])})  |  {_safe(meta['place_name'])}<br/>"
            f"{_safe(summary['tagline'])}",
            st_sub,
        )
    )

    sev_color = (
        COL_POSITIVE
        if analysis["severity"] in ("None", "Cancelled / Mild", "Mild (Moon-2nd Only)")
        else COL_DANGER
    )
    verdict_tbl = Table(
        [[
            Paragraph(
                f"<b>Overall Verdict: {_safe(analysis['severity'])}</b><br/>"
                f"{_safe(analysis['verdict_headline'])}<br/>"
                f"<font size='8' color='#5C6475'>{_safe(analysis['details'])}</font>",
                st_box,
            )
        ]],
        colWidths=[avail_w],
    )
    verdict_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), COL_SOFT_RED),
            ("BOX", (0, 0), (-1, -1), 1.0, sev_color),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 9),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ])
    )
    story.append(verdict_tbl)
    story.append(Spacer(1, 10))

    place_rows = [
        ["Reference Chart Frame", "Mars Position", "Dosha House (1/2/4/7/8/12)?", "Notes"],
        ["From Lagna (D1 Ascendant)", f"House {placements['mars_house_from_lagna']} in {_safe(placements['mars_sign'])}", "Yes" if placements["from_lagna_dosha"] else "No", f"Dignity: {_safe(placements['mars_dignity'])}"],
        ["From Moon (Chandra Lagna)", f"House {placements['mars_house_from_moon']}", "Yes" if placements["from_moon_dosha"] else "No", "Chandra Lagna weight equal to Lagna"],
        ["From Venus (Shukra Lagna)", f"House {placements['mars_house_from_venus']}", "Yes" if placements["from_venus_dosha"] else "No", "Secondary relationship indicator"],
    ]
    story.append(_std_table(place_rows, col_widths=[avail_w * 0.27, avail_w * 0.27, avail_w * 0.20, avail_w * 0.26], font_size=8.2))
    story.append(Spacer(1, 10))

    d1_draw = _draw_vedic_chart(patrika["vargas"]["D1"], size=74 * mm, chart_style=style_key, label_mode="vedic", retrograde_map=retrograde_map)
    d9_draw = _draw_vedic_chart(patrika["vargas"]["D9"], size=74 * mm, chart_style=style_key, label_mode="vedic", retrograde_map=retrograde_map)
    charts_tbl = Table(
        [
            [d1_draw, d9_draw],
            [
                Paragraph(f"D1 Rashi Chart (Lagna: {patrika['vargas']['D1']['lagna_rashi']})", st_lbl),
                Paragraph(f"D9 Navamsha Chart (Lagna: {patrika['vargas']['D9']['lagna_rashi']})", st_lbl),
            ],
        ],
        colWidths=[avail_w * 0.5, avail_w * 0.5],
    )
    charts_tbl.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(charts_tbl)

    if analysis.get("regional_note"):
        story.append(Spacer(1, 6))
        story.append(Paragraph(f"<b>Tradition Note:</b> {_safe(analysis['regional_note'])}", st_body))

    # -------- PAGE 2: CLASSICAL CANCELLATION MATRIX WITH CITATIONS --------
    story.append(PageBreak())
    story.append(Paragraph("Classical Cancellation Audit (9 Jyotish Exemptions)", st_h2))
    story.append(
        Paragraph(
            "Automated portals often stop at binary 'Manglik: Yes' without evaluating the traditional "
            "cancellation rules (Kuja Dosha Bhanga). Every classical rule below was evaluated on your exact chart:",
            st_body,
        )
    )
    rule_rows: list[list[Any]] = [["Rule / Exemption", "Status", "Classical Source & Reasoning"]]
    for rule in analysis["cancellation_rules"]:
        status_txt = "TRIGGERED" if rule["triggered"] else "Not triggered"
        rule_rows.append([
            Paragraph(f"<b>{_safe(rule['title'])}</b>", st_cell),
            status_txt,
            Paragraph(f"<b>{_safe(rule['citation'])}</b><br/>{_safe(rule['explanation'])}", st_cell),
        ])
    story.append(_std_table(rule_rows, col_widths=[avail_w * 0.30, avail_w * 0.14, avail_w * 0.56], font_size=8.0))

    # -------- PAGE 3: D9 NAVAMSHA, DASHA CONTEXT & PARTNER COMPARISON --------
    story.append(PageBreak())
    story.append(Paragraph("D9 Navamsha &amp; Relationship Maturity Factors", st_h2))
    story.append(
        Paragraph(
            "Marriage resilience depends heavily on the Navamsha (D9) chart, 7th house lord strength, "
            "Venus dignity, and your active Vimshottari Dasha periods — never on Mars placement in isolation.",
            st_body,
        )
    )
    ctx_rows = [
        ["Factor", "Placement / Status", "Practical Meaning"],
        ["D9 Mars Sign & Dignity", f"{_safe(d9_ctx['mars_sign'])} ({_safe(d9_ctx['mars_dignity'])})", "Vargottama (extra stability)" if d9_ctx["mars_vargottama"] else "Evaluated in D9 divisional chart"],
        ["D1 / D9 Venus Dignity", f"{_safe(d9_ctx['d1_venus_dignity'])} (D1) / {_safe(d9_ctx['venus_dignity'])} (D9)", "Reflects harmony, affection & compromise tone"],
        ["7th Lord Strength", f"{_safe(d9_ctx['seventh_lord'])} in House {d9_ctx['seventh_lord_house']} ({_safe(d9_ctx['seventh_lord_dignity'])})", "Partnership anchor planet in birth chart"],
        ["Jupiter Aspect on Mars", "Yes (mitigating)" if placements["jupiter_aspects_mars"] else "No direct conjunction/aspect", "Benefic aspect cools impulsive reactivity"],
        ["Active Vimshottari Dasha", _safe(dasha_ctx["summary"]), "Shapes current relationship priorities & timing"],
    ]
    story.append(_std_table(ctx_rows, col_widths=[avail_w * 0.25, avail_w * 0.35, avail_w * 0.40], font_size=8.2))
    story.append(Spacer(1, 10))

    if partner_comparison:
        story.append(Paragraph("Partner Compatibility &amp; Mutual Balance Check", st_h2))
        story.append(
            Paragraph(
                f"<b>Status:</b> {_safe(partner_comparison['status'])} "
                f"(Primary: {_safe(partner_comparison['primary_severity'])} | Partner: {_safe(partner_comparison['partner_severity'])})<br/><br/>"
                f"{_safe(partner_comparison['summary'])}",
                st_body,
            )
        )
        story.append(Spacer(1, 8))

    # -------- PAGE 4: CALM FAMILY CONVERSATION BRIEF --------
    story.append(PageBreak())
    story.append(Paragraph("Calm Plain-English Brief for Families", st_h2))
    overview_txt = narr.get("overview") or (
        f"Your chart shows: {_safe(analysis['verdict_headline'])} "
        f"{_safe(analysis['guidance'])} "
        "Notice how classical Jyotish evaluates full-chart balance, Jupiter support, and Navamsha maturity rather than using a raw Mars house rule as a veto."
    )
    story.append(Paragraph(_safe(overview_txt), st_body))
    story.append(Spacer(1, 6))

    talking_txt = narr.get("family_talking_points") or (
        "1. Share the full Lagna, Moon, and 9-rule cancellation table from Page 2 if elders ask about Mars placement.\n"
        "2. Confirm both partners' charts holistically (7th lord, Venus, D9, and Dasha timing) instead of relying on an uncancelled label.\n"
        "3. Treat timing compatibility as a conversation aid for communication styles, never a deterministic barrier."
    )
    for line in str(talking_txt).splitlines():
        if line.strip():
            story.append(Paragraph(_safe(line.strip()), st_body))
    story.append(Spacer(1, 10))

    # -------- PAGE 5: ETHICS, METHODOLOGY & DISCLAIMERS --------
    story.append(Paragraph("Methodology, Accuracy &amp; Important Disclaimers", st_h2))
    ethics_points = [
        ("Calculation Method:", "All planetary longitudes, Lagna, Navamsha (D9), and Vimshottari Dashas are computed deterministically from public-domain NASA JPL DE440s ephemeris data (Lahiri Chitrapaksha ayanamsha). Not affiliated with NASA."),
        ("Honesty & Zero Fear Policy:", analysis["ethics_note"]),
        ("Informational Use Only:", "This cultural and traditional astrology report is for informational and educational reflection only. It is not medical, legal, financial, psychological, or relationship counseling."),
    ]
    for hdr, txt in ethics_points:
        story.append(Paragraph(f"<b>{_safe(hdr)}</b> {_safe(txt)}", st_body))

    def _on_m_page(canvas, doc_obj):
        canvas.saveState()
        canvas.setStrokeColor(COL_BRASS_LIGHT)
        canvas.setLineWidth(0.5)
        canvas.line(14 * mm, A4[1] - 11 * mm, A4[0] - 14 * mm, A4[1] - 11 * mm)
        canvas.line(14 * mm, 11 * mm, A4[0] - 14 * mm, 11 * mm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(COL_MUTED)
        canvas.drawString(14 * mm, A4[1] - 9.5 * mm, f"{_safe(brand_name)} | Manglik Second Opinion - {_safe(meta['name'])}")
        canvas.drawRightString(A4[0] - 14 * mm, A4[1] - 9.5 * mm, f"{_safe(domain)} ({meta['ayanamsha'].upper()})")
        canvas.drawString(14 * mm, 7.5 * mm, "Cultural/informational only | Public-domain JPL DE440s (not affiliated with NASA)")
        canvas.drawRightString(A4[0] - 14 * mm, 7.5 * mm, f"Page {doc_obj.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_on_m_page, onLaterPages=_on_m_page)
    return buf.getvalue()

