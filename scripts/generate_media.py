"""Organic Shorts/Reels/TikTok MP4 & WhatsApp PNG factory powered by deterministic Jyotish math."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from PIL import Image, ImageDraw

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.config import get_settings  # noqa: E402
from backend.geo.cities import get_city_by_slug  # noqa: E402
from backend.jyotish.constants import RASHIS  # noqa: E402
from backend.jyotish.festivals import find_festival_by_slug  # noqa: E402
from backend.jyotish.manglik import analyze_manglik  # noqa: E402
from backend.jyotish.panchang import compute_day_panchang  # noqa: E402
from backend.jyotish.patrika import generate_full_patrika  # noqa: E402
from backend.services.card_renderer import (  # noqa: E402
    MONO_BOLD_CANDIDATES,
    SANS_REG_CANDIDATES,
    SERIF_BOLD_CANDIDATES,
    _load_font,
    render_panchang_card_png,
)

VIDEO_W = 1080
VIDEO_H = 1920
DEFAULT_SLIDE_SEC = 6.0  # 4 slides * 6.0s = 24.0s (Reels/Shorts sweet spot)
XFADE_SEC = 0.45


def _find_chrome_bin() -> str | None:
    """Locate Chromium / Google Chrome binary across macOS and Linux."""
    home = Path.home()
    pw_mac = sorted(
        home.glob("Library/Caches/ms-playwright/chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"),
        reverse=True,
    )
    pw_linux = sorted(
        home.glob(".cache/ms-playwright/chromium-*/chrome-linux*/chrome"),
        reverse=True,
    )
    candidates: list[str] = [str(p) for p in pw_mac + pw_linux]
    for cmd in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(cmd)
        if found:
            candidates.append(found)
    candidates.extend([
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ])
    for path_str in candidates:
        if path_str and Path(path_str).is_file() and os.access(path_str, os.X_OK):
            return path_str
    return None


def _resolve_city_date(city_slug: str, date_arg: str | None) -> tuple[dict[str, Any], str]:
    city = get_city_by_slug(city_slug)
    if not city:
        raise ValueError(f"Unknown city slug '{city_slug}'. Try bay-area, new-york, dallas, toronto, sydney.")
    if date_arg:
        datetime.strptime(date_arg, "%Y-%m-%d")
        return city, date_arg
    return city, datetime.now(ZoneInfo(city["timezone"])).date().isoformat()


def _slide_html_shell(brand_name: str, domain: str, slide_num: int, total: int, badge: str, body_html: str) -> str:
    pct = int(round((slide_num / max(1, total)) * 100))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0;
    padding: 0;
    width: {VIDEO_W}px;
    height: {VIDEO_H}px;
    overflow: hidden;
    background: #F8F4EC;
    color: #241D18;
    font-family: 'Helvetica Neue', 'Liberation Sans', 'DejaVu Sans', sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  .page {{
    position: relative;
    width: {VIDEO_W}px;
    height: {VIDEO_H}px;
    padding: 26px 36px 36px;
    border-top: 10px solid #B0462A;
    background: #F8F4EC;
  }}
  .outer-border {{
    position: relative;
    width: 100%;
    height: 100%;
    border: 2px solid #D5C8B6;
    background: #F8F4EC;
    padding: 12px;
  }}
  .inner-border {{
    position: relative;
    width: 100%;
    height: 100%;
    border: 1px solid #E4DACB;
    background: #F8F4EC;
    /* Safe zones for IG Reels / YT Shorts / TikTok UI chrome */
    padding: 120px 76px 210px 68px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .masthead {{
    display: flex;
    flex-direction: column;
    gap: 18px;
    padding-bottom: 24px;
    border-bottom: 2px solid #241D18;
  }}
  .masthead-row {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
  }}
  .brand {{
    font-family: Georgia, 'Liberation Serif', 'DejaVu Serif', serif;
    font-size: 32px;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: #B0462A;
  }}
  .slide-index {{
    font-family: Menlo, 'Liberation Mono', monospace;
    font-size: 24px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    letter-spacing: 0.06em;
    color: #6B5D50;
  }}
  .progress-track {{
    width: 100%;
    height: 4px;
    background: #E4DACB;
  }}
  .progress-fill {{
    height: 100%;
    width: {pct}%;
    background: #B0462A;
  }}
  .content {{
    display: flex;
    flex-direction: column;
    gap: 34px;
    margin: auto 0;
    padding: 20px 0;
  }}
  .kicker {{
    display: flex;
    align-items: center;
    gap: 16px;
    font-family: Menlo, 'Liberation Mono', monospace;
    font-size: 23px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #8A5A2B;
  }}
  .kicker-rule {{
    display: inline-block;
    width: 36px;
    height: 3px;
    background: #B0462A;
  }}
  h1 {{
    font-family: Georgia, 'Liberation Serif', 'DejaVu Serif', serif;
    font-size: 68px;
    font-weight: 700;
    line-height: 1.12;
    letter-spacing: -0.015em;
    margin: 0;
    color: #241D18;
  }}
  p.lead {{
    font-size: 35px;
    line-height: 1.44;
    margin: 0;
    color: #4D4136;
  }}
  .card {{
    background: #FFFCF7;
    border: 1.5px solid #D9CEBE;
    border-left: 8px solid #966E36;
    border-radius: 2px;
    padding: 34px 36px;
  }}
  .card--green {{
    background: #F1F7F3;
    border-color: #B7CFC0;
    border-left-color: #215A3E;
  }}
  .card--red {{
    background: #FAF0EE;
    border-color: #DFBCB5;
    border-left-color: #952E24;
  }}
  .card--amber {{
    background: #FBF4E5;
    border-color: #DEC394;
    border-left-color: #966E36;
  }}
  .card-label {{
    font-family: Menlo, 'Liberation Mono', monospace;
    font-size: 21px;
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: #6B5D50;
    margin-bottom: 12px;
  }}
  .card--green .card-label {{ color: #215A3E; }}
  .card--red .card-label {{ color: #952E24; }}
  .card--amber .card-label {{ color: #864D14; }}
  .card-big {{
    font-family: Georgia, 'Liberation Serif', 'DejaVu Serif', serif;
    font-size: 50px;
    font-weight: 700;
    line-height: 1.18;
    color: #241D18;
    font-variant-numeric: tabular-nums;
    word-break: break-word;
  }}
  .card-sub {{
    font-size: 29px;
    line-height: 1.4;
    margin-top: 12px;
    color: #4D4136;
    font-variant-numeric: tabular-nums;
  }}
  .footer-wrap {{
    border-top: 2px solid #241D18;
    padding-top: 6px;
  }}
  .footer-bar {{
    border-top: 1px solid #D5C8B6;
    padding-top: 22px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 16px;
  }}
  .cta-url {{
    font-family: Menlo, 'Liberation Mono', monospace;
    font-size: 26px;
    font-weight: 700;
    color: #B0462A;
  }}
  .footer-meta {{
    font-size: 22px;
    letter-spacing: 0.04em;
    color: #6B5D50;
  }}
</style>
</head>
<body>
  <div class="page">
    <div class="outer-border">
      <div class="inner-border">
        <div class="masthead">
          <div class="masthead-row">
            <div class="brand">{html.escape(brand_name)}</div>
            <div class="slide-index">{slide_num:02d} / {total:02d}</div>
          </div>
          <div class="progress-track"><div class="progress-fill"></div></div>
        </div>
        <div class="content">
          <div class="kicker"><span class="kicker-rule"></span><span>{html.escape(badge)}</span></div>
          {body_html}
        </div>
        <div class="footer-wrap">
          <div class="footer-bar">
            <span class="cta-url">{html.escape(domain)}</span>
            <span class="footer-meta">Ad-Free &middot; JPL DE440s</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</body>
</html>"""


def _build_date_split_spec(city_slug: str, festival_slug: str, year: int) -> dict[str, Any]:
    settings = get_settings()
    city, _ = _resolve_city_date(city_slug, None)
    matches = find_festival_by_slug(
        festival_slug, year, city["lat"], city["lon"], city["timezone"], backend=settings.ephemeris_backend
    )
    if not matches:
        raise ValueError(f"No festival matches found for '{festival_slug}' in {year}.")
    fest = matches[0]
    city_short = city["short_name"]
    local_date = fest["date_display"]
    india_date = fest["india_date_display"]
    landing_path = f"/{fest['slug']}/{year}/{city['slug']}"

    is_split = bool(fest.get("differs_from_india"))
    headline_1 = (
        f"Why {html.escape(fest['name'])} {year} Isn&rsquo;t the Same Day as India"
        if is_split
        else f"Exact {html.escape(fest['name'])} {year} Timing for {html.escape(city_short)}"
    )
    slide_1 = (
        f"{city_short} vs India · {year} Almanac",
        f"""
        <h1>{headline_1}</h1>
        <p class="lead">Families across {html.escape(city_short)} often check Indian calendars and end up observing on the wrong day.</p>
        <div class="card card--amber">
          <div class="card-label">Local Sunrise Date · {html.escape(city_short)}</div>
          <div class="card-big">{html.escape(local_date)}</div>
          <div class="card-sub">India (IST): {html.escape(india_date)}</div>
        </div>
        """,
    )
    slide_2 = (
        "Side-by-Side Horizon Check",
        f"""
        <h1>Compare Exact Sunrise &amp; Transition Time</h1>
        <div class="card card--green">
          <div class="card-label">{html.escape(city['name'])} (Local Horizon)</div>
          <div class="card-big">{html.escape(local_date)}</div>
          <div class="card-sub">Onset: {html.escape(fest.get('start_local') or local_date)}</div>
        </div>
        <div class="card card--red">
          <div class="card-label">New Delhi, India (IST)</div>
          <div class="card-big">{html.escape(india_date)}</div>
          <div class="card-sub">{html.escape(fest.get('split_note') or 'Checked against New Delhi sunrise rule.')}</div>
        </div>
        """,
    )
    slide_3 = (
        "Udaya Tithi & Muhurta Rule",
        f"""
        <h1>The Astronomical Reason</h1>
        <p class="lead">Vedic observances anchor to the moon phase active at your own city&apos;s sunrise or sunset window — never a timezone 12 hours ahead.</p>
        <div class="card">
          <div class="card-label">Lunar Month &amp; Rule</div>
          <div class="card-big">{html.escape(fest['lunar_month'])} · {html.escape(fest['category'])}</div>
          <div class="card-sub">{html.escape(fest.get('extra', {}).get('parana_window') or fest.get('extra', {}).get('puja_window') or 'Calculated offline with JPL DE440s ephemeris.')}</div>
        </div>
        """,
    )
    slide_4 = (
        f"Free Local Panchang · Zero Ads",
        f"""
        <h1>Check Your Exact City Date Free</h1>
        <p class="lead">Get daily Tithi end times, Rahu Kaal, and 1-tap WhatsApp cards tailored to {html.escape(city_short)}.</p>
        <div class="card card--green">
          <div class="card-label">Bookmark Exact Dates</div>
          <div class="card-big" style="font-size:35px;">{html.escape(settings.domain)}{html.escape(landing_path)}</div>
          <div class="card-sub">Compare up to 5 family charts at {html.escape(settings.domain)}/daily</div>
        </div>
        """,
    )

    narration = (
        f"Why does {fest['name']} {year} fall on {local_date} in {city_short} instead of {india_date} in India? "
        f"Hindu festivals anchor to the lunar phase and solar transition at your own local sunrise and sunset horizon. "
        f"Check the exact local schedule for your city free, with zero ads, at {settings.domain}{landing_path}."
    )
    title = f"Why {fest['name']} {year} is {local_date} in {city_short} vs {india_date} in India"
    caption = (
        f"{title}.\n\n"
        f"Stop guessing off India WhatsApp forwards — check exact local sunrise timings & US-vs-India festival splits:\n"
        f"https://{settings.domain}{landing_path}\n\n"
        f"#Panchang #HinduFestivals #{city_short.replace(' ', '')} #VedicCalendar #IndianDiaspora"
    )
    return {
        "name": f"date_split_{fest['slug']}_{city['slug']}",
        "slides": [slide_1, slide_2, slide_3, slide_4],
        "narration": narration,
        "title": title,
        "caption": caption,
        "landing_url": f"https://{settings.domain}{landing_path}",
    }


def _build_weekly_brief_spec(city_slug: str, date_arg: str | None) -> dict[str, Any]:
    settings = get_settings()
    city, start_str = _resolve_city_date(city_slug, date_arg)
    start_d = date.fromisoformat(start_str)

    days = [
        compute_day_panchang(
            (start_d + timedelta(days=i)).isoformat(),
            city["lat"],
            city["lon"],
            city["timezone"],
            city_label=city["name"],
            backend=settings.ephemeris_backend,
            include_upcoming_festivals=False,
        )
        for i in range(5)
    ]

    rows_html = "".join(
        f"""<div class="card" style="padding:24px 30px;">
          <div class="card-label">{html.escape(d['date_display'])} · {html.escape(d['tithis'][0]['full_name'])}</div>
          <div class="card-sub" style="margin-top:4px;font-weight:700;color:#1E6B45;">Good: {html.escape(d['windows']['abhijit_muhurta']['display'])}</div>
          <div class="card-sub" style="margin-top:4px;font-weight:700;color:#A82E22;">Avoid (Rahu): {html.escape(d['windows']['rahu_kaal']['display'])}</div>
        </div>"""
        for d in days[:3]
    )
    rows_html_2 = "".join(
        f"""<div class="card" style="padding:24px 30px;">
          <div class="card-label">{html.escape(d['date_display'])} · {html.escape(d['tithis'][0]['full_name'])}</div>
          <div class="card-sub" style="margin-top:4px;font-weight:700;color:#1E6B45;">Good: {html.escape(d['windows']['abhijit_muhurta']['display'])}</div>
          <div class="card-sub" style="margin-top:4px;font-weight:700;color:#A82E22;">Avoid (Rahu): {html.escape(d['windows']['rahu_kaal']['display'])}</div>
        </div>"""
        for d in days[3:]
    )

    landing_path = f"/panchang/{city['slug']}"
    s1 = (
        f"5-Day Panchang Brief · {city['short_name']}",
        f"""
        <h1>Best &amp; Avoid Windows This Week in {html.escape(city['short_name'])}</h1>
        <p class="lead">Save these exact local clock windows before scheduling key meetings, offers, or purchases.</p>
        <div class="card card--amber">
          <div class="card-label">Week Starting {html.escape(days[0]['date_display'])}</div>
          <div class="card-big">{html.escape(days[0]['tithis'][0]['full_name'])}</div>
          <div class="card-sub">Sunrise {html.escape(days[0]['sunrise'])} · Sunset {html.escape(days[0]['sunset'])}</div>
        </div>
        """,
    )
    s2 = ("Days 1–3 Windows", f"<h1>Early-Week Schedule ({html.escape(city['short_name'])})</h1>{rows_html}")
    s3 = ("Days 4–5 Windows", f"<h1>Late-Week Schedule ({html.escape(city['short_name'])})</h1>{rows_html_2}")
    s4 = (
        "Shareable WhatsApp Cards",
        f"""
        <h1>Want Your Whole Family&apos;s Timing?</h1>
        <p class="lead">Get daily Green, Amber, and Red timing for up to 5 family charts at {html.escape(settings.domain)}/daily.</p>
        <div class="card card--green">
          <div class="card-label">Free Local Panchang</div>
          <div class="card-big">{html.escape(settings.domain)}{html.escape(landing_path)}</div>
        </div>
        """,
    )
    narration = (
        f"Here are the top Abhijit and Rahu Kaal timing windows for {city['short_name']} starting {days[0]['date_display']}. "
        f"Download today's clean shareable card free at {settings.domain}{landing_path}."
    )
    title = f"Best & Avoid Windows This Week in {city['short_name']} ({days[0]['date']})"
    caption = (
        f"{title}.\n\nBookmark clean, ad-free local Panchang timings: https://{settings.domain}{landing_path}\n\n"
        f"#RahuKaal #AbhijitMuhurta #Panchang #{city['short_name'].replace(' ', '')}"
    )
    return {
        "name": f"weekly_brief_{city['slug']}_{start_str}",
        "slides": [s1, s2, s3, s4],
        "narration": narration,
        "title": title,
        "caption": caption,
        "landing_url": f"https://{settings.domain}{landing_path}",
    }


def _build_manglik_myth_spec() -> dict[str, Any]:
    settings = get_settings()
    dt_local = datetime(1969, 1, 2, 19, 30, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    patrika = generate_full_patrika(
        name="Sample Chart",
        gender="Female",
        birth_dt_local=dt_local,
        tz_name="Asia/Kolkata",
        place_name="Jalandhar, India",
        lat=31.32556,
        lon=75.57917,
        ayanamsha="lahiri",
        rahu_mode="mean",
    )
    analysis = analyze_manglik(
        patrika["vargas"]["D1"],
        patrika["vargas"]["D9"],
        patrika["d1_tables"],
        patrika["d9_tables"],
        patrika["dasha"],
    )
    triggered = [r for r in analysis["cancellation_rules"] if r["triggered"]]
    all_rules = analysis["cancellation_rules"]
    highlight_rules = (triggered + [r for r in all_rules if not r["triggered"]])[:3]

    s1 = (
        "Manglik Dosha Second Opinion",
        f"""
        <h1>3 Classical Rules That Cancel Manglik Dosha</h1>
        <p class="lead">Being labeled &ldquo;Manglik&rdquo; without checking BPHS cancellations causes needless family stress.</p>
        <div class="card card--red">
          <div class="card-label">Zero Fear-Mongering</div>
          <div class="card-big">Check Classical Exemptions First</div>
          <div class="card-sub">No expensive rituals. No fake birth times. Just classical math.</div>
        </div>
        """,
    )
    def _generic_rule_text(text: str) -> str:
        # Strip sample-chart-specific parentheticals like "(currently in Tula)"
        cleaned = re.sub(r"\s*\(currently[^)]*\)", "", text or "", flags=re.IGNORECASE)
        return cleaned.strip()

    r_a = highlight_rules[0]
    r_b = highlight_rules[1]
    s2 = (
        "Rules #1 & #2",
        f"""
        <h1>Classical Exemptions #1 &amp; #2</h1>
        <div class="card card--green">
          <div class="card-label">{html.escape(r_a['citation'])}</div>
          <div class="card-big" style="font-size:38px;">{html.escape(_generic_rule_text(r_a['title']))}</div>
          <div class="card-sub">{html.escape(_generic_rule_text(r_a['explanation']))}</div>
        </div>
        <div class="card card--green">
          <div class="card-label">{html.escape(r_b['citation'])}</div>
          <div class="card-big" style="font-size:38px;">{html.escape(_generic_rule_text(r_b['title']))}</div>
          <div class="card-sub">{html.escape(_generic_rule_text(r_b['explanation']))}</div>
        </div>
        """,
    )
    r_c = highlight_rules[2]
    s3 = (
        "Rule #3 + Partner Balance",
        f"""
        <h1>Rule #3 &amp; Mutual Balance</h1>
        <div class="card card--green">
          <div class="card-label">{html.escape(r_c['citation'])}</div>
          <div class="card-big" style="font-size:38px;">{html.escape(_generic_rule_text(r_c['title']))}</div>
          <div class="card-sub">{html.escape(_generic_rule_text(r_c['explanation']))}</div>
        </div>
        <div class="card">
          <div class="card-label">Mutual Chart Check</div>
          <div class="card-sub" style="margin-top:0;">If both partners carry Mangal placement, classical texts view Mars alignment as balanced.</div>
        </div>
        """,
    )
    s4 = (
        "Free Instant Check",
        f"""
        <h1>Verify Any Birth Chart Free</h1>
        <p class="lead">Evaluate Mars from Lagna, Moon, and Venus with all 9 cited classical rules in 10 seconds.</p>
        <div class="card card--amber">
          <div class="card-label">Optional ${settings.manglik_price_usd} Second Opinion PDF</div>
          <div class="card-big" style="font-size:44px;">{html.escape(settings.domain)}/manglik</div>
        </div>
        """,
    )
    narration = (
        "Before worrying about a Manglik label, check these three classical cancellation rules: "
        "Mars as Yogakaraka for Cancer or Leo Lagna, Mars placed in its own or exalted sign, and Mars in Jupiter's signs Sagittarius or Pisces. "
        f"Run a free transparent check anytime at {settings.domain}/manglik."
    )
    title = "3 Classical Rules That Cancel Manglik Dosha"
    caption = (
        f"{title} (Zero fear-mongering, cited from BPHS & Phaladeepika).\n\n"
        f"Run a free instant check + partner match: https://{settings.domain}/manglik\n\n"
        "#ManglikDosha #VedicAstrology #Jyotish #Matchmaking #SecondOpinion"
    )
    return {
        "name": "manglik_myth",
        "slides": [s1, s2, s3, s4],
        "narration": narration,
        "title": title,
        "caption": caption,
        "landing_url": f"https://{settings.domain}/manglik",
    }


def _build_vedic_explainer_spec(city_slug: str, date_arg: str | None) -> dict[str, Any]:
    settings = get_settings()
    city, d_str = _resolve_city_date(city_slug, date_arg)
    day_p = compute_day_panchang(
        d_str, city["lat"], city["lon"], city["timezone"], city_label=city["name"],
        backend=settings.ephemeris_backend, include_upcoming_festivals=False,
    )
    transit_idx = int(day_p["moon_rashis"][0]["index"])
    caution_natal_idx = (transit_idx - 7) % 12  # Moon in 8th house from this natal Moon sign
    caution_rashi = f"{RASHIS[caution_natal_idx]['sanskrit']} ({RASHIS[caution_natal_idx]['english']})"
    transit_rashi = day_p["moon_rashis"][0]["display"]

    s1 = (
        "Vedic Timing Explained",
        """
        <h1>What Is Chandrashtama? (Your 2.5 Caution Days)</h1>
        <p class="lead">Every 27 days, the Moon transits your 8th Lunar House for roughly 54 hours.</p>
        <div class="card card--red">
          <div class="card-label">Not Bad Luck — High Friction Window</div>
          <div class="card-big">Focus on Routine Tasks</div>
        </div>
        """,
    )
    s2 = (
        "Today's Transit Example",
        f"""
        <h1>How It Works Today ({html.escape(day_p['date_display'])})</h1>
        <div class="card">
          <div class="card-label">Today&apos;s Moon Transit ({html.escape(city['short_name'])})</div>
          <div class="card-big">{html.escape(transit_rashi)}</div>
          <div class="card-sub">Triggers Chandrashtama for natal Moon in <strong>{html.escape(caution_rashi)}</strong>.</div>
        </div>
        """,
    )
    s3 = (
        "How Families Use It",
        f"""
        <h1>Simple Practical Adjustments</h1>
        <div class="card card--amber">
          <div class="card-label">When a Family Member Is RED</div>
          <div class="card-sub" style="margin-top:0;">Postpone big contract signatures by 48 hours and avoid Rahu Kaal ({html.escape(day_p['windows']['rahu_kaal']['display'])}).</div>
        </div>
        <div class="card card--green">
          <div class="card-label">Best Shared Window Today</div>
          <div class="card-big" style="font-size:46px;">{html.escape(day_p['windows']['abhijit_muhurta']['display'])}</div>
        </div>
        """,
    )
    s4 = (
        "Family Daily Timing",
        f"""
        <h1>Compare 5 Family Charts Side-by-Side</h1>
        <p class="lead">See Green, Amber, and Red alerts plus personal Golden Hours every morning.</p>
        <div class="card card--green">
          <div class="card-label">Try Interactive Sample Free</div>
          <div class="card-big">{html.escape(settings.domain)}/daily</div>
        </div>
        """,
    )
    narration = (
        "What is Chandrashtama? Every month for about two and a half days, the transit Moon enters the eighth sign from your birth Moon. "
        "It simply signals a slower window meant for routine work instead of rushed major launches. "
        f"See your whole family's Green, Amber, and Red days at {settings.domain}/daily."
    )
    title = "What Is Chandrashtama? (Your 2.5 Caution Days Explained)"
    caption = (
        f"{title}.\n\nTry a free 4-person sample family timing board:\nhttps://{settings.domain}/daily\n\n"
        "#Chandrashtama #Tarabala #VedicTiming #VedicAstrology"
    )
    return {
        "name": f"vedic_explainer_chandrashtama_{city['slug']}",
        "slides": [s1, s2, s3, s4],
        "narration": narration,
        "title": title,
        "caption": caption,
        "landing_url": f"https://{settings.domain}/daily",
    }


def _render_slides_pillow_fallback(slides_html_meta: list[tuple[str, str, str]], out_paths: list[Path]) -> None:
    font_title = _load_font(SERIF_BOLD_CANDIDATES, 58)
    font_badge = _load_font(MONO_BOLD_CANDIDATES, 26)
    font_body = _load_font(SANS_REG_CANDIDATES, 34)
    for (title_txt, badge, _), dest in zip(slides_html_meta, out_paths):
        img = Image.new("RGB", (VIDEO_W, VIDEO_H), "#F8F4EC")
        draw = ImageDraw.Draw(img)
        draw.rectangle([(0, 0), (VIDEO_W, 12)], fill="#B0462A")
        draw.rectangle([(36, 36), (VIDEO_W - 36, VIDEO_H - 36)], outline="#D5C8B6", width=2)
        draw.rectangle([(48, 48), (VIDEO_W - 48, VIDEO_H - 48)], outline="#E4DACB", width=1)
        draw.text((84, 240), badge.upper(), fill="#8A5A2B", font=font_badge)
        draw.text((84, 340), title_txt[:40], fill="#241D18", font=font_title)
        if len(title_txt) > 40:
            draw.text((84, 420), title_txt[40:80], fill="#241D18", font=font_title)
        draw.text((84, 1620), "Ad-Free · JPL DE440s", fill="#6B5D50", font=font_body)
        img.save(dest, format="PNG")


def _render_slides_html(html_pages: list[str], out_paths: list[Path], tmp_dir: Path) -> str | None:
    chrome_bin = _find_chrome_bin()
    if not chrome_bin:
        print("[generate_media] No Chrome/Chromium binary found; using Pillow fallback.", file=sys.stderr)
        return None

    # Tier 1: Playwright sync API (if installed in active env)
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=chrome_bin,
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            page = browser.new_page(viewport={"width": VIDEO_W, "height": VIDEO_H}, device_scale_factor=1)
            for html_str, dest in zip(html_pages, out_paths):
                page.set_content(html_str, wait_until="load")
                page.screenshot(path=str(dest), type="png")
            browser.close()
        if all(p.is_file() and p.stat().st_size > 1024 for p in out_paths):
            return "playwright"
    except ImportError:
        pass
    except Exception as exc:
        print(f"[generate_media] Playwright render failed ({exc}); trying Chrome CLI.", file=sys.stderr)

    # Tier 2: Direct headless Chromium/Chrome CLI (zero Python deps required)
    user_data_dir = tmp_dir / "chrome_profile"
    user_data_dir.mkdir(parents=True, exist_ok=True)
    try:
        for idx, (html_str, dest) in enumerate(zip(html_pages, out_paths)):
            html_file = tmp_dir / f"slide_{idx + 1}.html"
            html_file.write_text(html_str, encoding="utf-8")
            subprocess.run(
                [
                    chrome_bin,
                    "--headless=new",
                    "--disable-gpu",
                    "--hide-scrollbars",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-crash-reporter",
                    "--no-first-run",
                    "--no-default-browser-check",
                    f"--user-data-dir={user_data_dir}",
                    "--force-device-scale-factor=1",
                    f"--window-size={VIDEO_W},{VIDEO_H + 120}",
                    f"--screenshot={dest}",
                    html_file.resolve().as_uri(),
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            with Image.open(dest) as shot:
                if shot.size != (VIDEO_W, VIDEO_H):
                    shot.crop((0, 0, VIDEO_W, VIDEO_H)).save(dest, format="PNG")
        if all(p.is_file() and p.stat().st_size > 1024 for p in out_paths):
            return "chrome-cli"
    except Exception as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        print(f"[generate_media] Chrome CLI render failed: {detail.strip()[:400]}", file=sys.stderr)
    return None


def _pick_macos_voice() -> str | None:
    preferred_override = (os.getenv("MACOS_SAY_VOICE") or "").strip()
    try:
        res = subprocess.run(["/usr/bin/say", "-v", "?"], capture_output=True, text=True, timeout=5)
        available = {line.split()[0] for line in res.stdout.splitlines() if line.strip()}
    except Exception:
        return preferred_override or None
    if preferred_override and preferred_override in available:
        return preferred_override
    for voice in ("Rishi", "Samantha", "Daniel"):
        if voice in available:
            return voice
    return None


def _probe_duration(path: Path) -> float:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(res.stdout.strip())


def _synthesize_audio(narration: str, out_audio: Path, no_tts: bool) -> tuple[float, str]:
    settings = get_settings()

    # 1) OpenAI TTS (production voiceover when API key is configured)
    if settings.openai_api_key and not no_tts:
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/audio/speech",
                headers={
                    "Authorization": f"Bearer {settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                json={"model": "tts-1", "voice": "onyx", "input": narration},
                timeout=45.0,
            )
            resp.raise_for_status()
            raw_mp3 = out_audio.with_suffix(".mp3")
            raw_mp3.write_bytes(resp.content)
            raw_dur = _probe_duration(raw_mp3)
            target_dur = max(18.0, min(40.0, raw_dur + 1.2))
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(raw_mp3),
                    "-af", f"apad=whole_dur={target_dur:.2f}",
                    "-ar", "44100", "-ac", "2", "-c:a", "aac", "-b:a", "128k",
                    "-t", f"{target_dur:.2f}",
                    str(out_audio),
                ],
                capture_output=True,
                check=True,
            )
            return target_dur, "openai-tts"
        except Exception as exc:
            print(f"[generate_media] OpenAI TTS failed ({exc}); falling back.", file=sys.stderr)

    # 2) macOS local `say` voiceover fallback (for instant local preview reels)
    if sys.platform == "darwin" and Path("/usr/bin/say").is_file() and not no_tts:
        try:
            aiff_path = out_audio.with_suffix(".aiff")
            cmd = ["/usr/bin/say", "-r", "168", "-o", str(aiff_path)]
            voice = _pick_macos_voice()
            if voice:
                cmd.extend(["-v", voice])
            cmd.append(narration)
            subprocess.run(cmd, capture_output=True, check=True, timeout=45)
            # Empty macOS AIFF header without speech data is ~4096 bytes
            if not aiff_path.is_file() or aiff_path.stat().st_size < 16384:
                raise RuntimeError(f"macOS say produced empty audio ({aiff_path.stat().st_size if aiff_path.exists() else 0} bytes)")
            raw_dur = _probe_duration(aiff_path)
            if raw_dur < 2.0:
                raise RuntimeError(f"macOS say audio too short ({raw_dur:.2f}s)")
            target_dur = max(18.0, min(40.0, raw_dur + 1.2))
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(aiff_path),
                    "-af", f"apad=whole_dur={target_dur:.2f}",
                    "-ar", "44100", "-ac", "2", "-c:a", "aac", "-b:a", "128k",
                    "-t", f"{target_dur:.2f}",
                    str(out_audio),
                ],
                capture_output=True,
                check=True,
            )
            return target_dur, f"macos-say:{voice or 'default'}"
        except Exception as exc:
            print(f"[generate_media] macOS say unavailable ({exc}); using silent AAC.", file=sys.stderr)

    # 3) Silent AAC fallback (CI / --no-tts)
    target_sec = DEFAULT_SLIDE_SEC * 4
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            f"{target_sec:.2f}",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(out_audio),
        ],
        capture_output=True,
        check=True,
    )
    return target_sec, "silent"


def render_vertical_mp4(spec: dict[str, Any], out_dir: Path, *, no_tts: bool = False) -> tuple[Path, Path]:
    settings = get_settings()
    out_dir.mkdir(parents=True, exist_ok=True)
    mp4_path = out_dir / f"{spec['name']}.mp4"
    txt_path = out_dir / f"{spec['name']}.txt"

    slides: list[tuple[str, str]] = spec["slides"]
    html_pages = [
        _slide_html_shell(
            settings.brand_name, settings.domain, idx + 1, len(slides), badge, body_html
        )
        for idx, (badge, body_html) in enumerate(slides)
    ]

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)
        slide_pngs = [tmp / f"slide_{i + 1}.png" for i in range(len(slides))]
        renderer = _render_slides_html(html_pages, slide_pngs, tmp)
        if not renderer:
            renderer = "pillow-fallback"
            _render_slides_pillow_fallback(
                [(spec["title"], badge, body_html) for badge, body_html in slides],
                slide_pngs,
            )

        audio_path = tmp / "narration.m4a"
        total_dur, audio_mode = _synthesize_audio(spec["narration"], audio_path, no_tts=no_tts)
        print(
            f"[generate_media] {spec['name']}: renderer={renderer} audio={audio_mode} duration={total_dur:.2f}s",
            file=sys.stderr,
        )
        n = len(slide_pngs)
        fade = XFADE_SEC if n > 1 else 0.0
        clip_dur = (total_dur + fade * (n - 1)) / n

        inputs: list[str] = []
        for png in slide_pngs:
            inputs.extend(["-framerate", "30", "-loop", "1", "-t", f"{clip_dur:.3f}", "-i", str(png)])
        inputs.extend(["-i", str(audio_path)])

        filter_parts: list[str] = []
        for i in range(n):
            filter_parts.append(f"[{i}:v]scale={VIDEO_W}:{VIDEO_H},setsar=1,format=rgba[s{i}]")
        prev = "s0"
        for i in range(1, n):
            offset = (clip_dur - fade) * i
            nxt = f"v{i}"
            filter_parts.append(
                f"[{prev}][s{i}]xfade=transition=fade:duration={fade:.2f}:offset={offset:.3f}[{nxt}]"
            )
            prev = nxt
        filter_parts.append(f"[{prev}]format=yuv420p[vout]")

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                *inputs,
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[vout]",
                "-map",
                f"{n}:a",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-r",
                "30",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-t",
                f"{total_dur:.3f}",
                "-movflags",
                "+faststart",
                str(mp4_path),
            ],
            capture_output=True,
            check=True,
        )

    txt_content = (
        f"TITLE: {spec['title']}\n"
        f"LANDING URL: {spec['landing_url']}\n\n"
        f"CAPTION & HASHTAGS:\n{spec['caption']}\n\n"
        f"NARRATION SCRIPT:\n{spec['narration']}\n\n"
        f"ATTRIBUTION: {settings.ephemeris_credit}\n"
    )
    txt_path.write_text(txt_content, encoding="utf-8")
    return mp4_path, txt_path


def render_whatsapp_card(city_slug: str, date_arg: str | None, out_dir: Path) -> tuple[Path, Path]:
    settings = get_settings()
    city, target_date = _resolve_city_date(city_slug, date_arg)
    panchang = compute_day_panchang(
        date_str=target_date,
        lat=city["lat"],
        lon=city["lon"],
        tz_name=city["timezone"],
        city_label=city["name"],
        backend=settings.ephemeris_backend,
        include_upcoming_festivals=True,
    )
    png_bytes = render_panchang_card_png(
        panchang=panchang,
        brand_name=settings.brand_name,
        domain=settings.domain,
        city_slug=city["slug"],
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / f"{city['slug']}_panchang_card.png"
    txt_path = out_dir / f"{city['slug']}_panchang_card.txt"
    png_path.write_bytes(png_bytes)

    t0 = panchang["tithis"][0]["full_name"]
    rk = panchang["windows"]["rahu_kaal"]["display"]
    url = f"https://{settings.domain}/panchang/{city['slug']}"
    txt_path.write_text(
        f"WHATSAPP SHARE CAPTION ({city['name']} · {panchang['date_display']}):\n"
        f"{t0} · Sunrise {panchang['sunrise']} · Avoid Rahu Kaal {rk}\n"
        f"Full schedule + family check: {url}\n",
        encoding="utf-8",
    )
    return png_path, txt_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate organic Reels/Shorts MP4s and WhatsApp Panchang PNG cards.")
    parser.add_argument(
        "--format",
        choices=["date_split", "weekly_brief", "manglik_myth", "vedic_explainer", "whatsapp_card", "all"],
        default="whatsapp_card",
    )
    parser.add_argument("--smoke-test", action="store_true", help="Generate 1 WhatsApp PNG + 2 Shorts MP4s (date_split & manglik_myth).")
    parser.add_argument("--city", default="bay-area", help="Flagship city slug (default: bay-area)")
    parser.add_argument("--festival", default="makar-sankranti", help="Festival slug for date_split (default: makar-sankranti)")
    parser.add_argument("--year", type=int, default=2027, help="Festival calendar year (default: 2027)")
    parser.add_argument("--date", default=None, help="Target YYYY-MM-DD date (defaults to city today)")
    parser.add_argument("--out-dir", default="media_output", help="Output directory")
    parser.add_argument("--no-tts", action="store_true", help="Force silent AAC track even if OPENAI_API_KEY is set")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("ffmpeg and ffprobe are required on PATH to render MP4 reels.")

    produced: list[str] = []

    if args.smoke_test:
        png_p, txt_p = render_whatsapp_card(args.city, args.date, out_dir)
        produced.extend([str(png_p), str(txt_p)])

        for spec in (_build_date_split_spec(args.city, args.festival, args.year), _build_manglik_myth_spec()):
            mp4_p, cap_p = render_vertical_mp4(spec, out_dir, no_tts=args.no_tts)
            produced.extend([str(mp4_p), str(cap_p)])
    else:
        fmt = args.format
        if fmt in ("whatsapp_card", "all"):
            png_p, txt_p = render_whatsapp_card(args.city, args.date, out_dir)
            produced.extend([str(png_p), str(txt_p)])

        specs: list[dict[str, Any]] = []
        if fmt in ("date_split", "all"):
            specs.append(_build_date_split_spec(args.city, args.festival, args.year))
        if fmt in ("weekly_brief", "all"):
            specs.append(_build_weekly_brief_spec(args.city, args.date))
        if fmt in ("manglik_myth", "all"):
            specs.append(_build_manglik_myth_spec())
        if fmt in ("vedic_explainer", "all"):
            specs.append(_build_vedic_explainer_spec(args.city, args.date))

        for spec in specs:
            mp4_p, cap_p = render_vertical_mp4(spec, out_dir, no_tts=args.no_tts)
            produced.extend([str(mp4_p), str(cap_p)])

    print(json.dumps({"status": "ok", "generated_files": produced}, indent=2))


if __name__ == "__main__":
    main()
