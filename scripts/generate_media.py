"""Organic Shorts/Reels/TikTok MP4 & WhatsApp PNG factory powered by deterministic Jyotish math."""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from PIL import Image, ImageDraw, ImageFont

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
from backend.services.card_renderer import render_panchang_card_png  # noqa: E402

VIDEO_W = 1080
VIDEO_H = 1920
DEFAULT_SLIDE_SEC = 6.0  # 4 slides * 6.0s = 24.0s (Reels/Shorts sweet spot)
CHROME_BIN = "/usr/bin/google-chrome"


def _resolve_city_date(city_slug: str, date_arg: str | None) -> tuple[dict[str, Any], str]:
    city = get_city_by_slug(city_slug)
    if not city:
        raise ValueError(f"Unknown city slug '{city_slug}'. Try bay-area, new-york, dallas, toronto, sydney.")
    if date_arg:
        datetime.strptime(date_arg, "%Y-%m-%d")
        return city, date_arg
    return city, datetime.now(ZoneInfo(city["timezone"])).date().isoformat()


def _slide_html_shell(brand_name: str, domain: str, slide_num: int, total: int, badge: str, body_html: str) -> str:
    dots = "".join(
        f'<span class="dot {"dot--active" if i + 1 == slide_num else ""}"></span>'
        for i in range(total)
    )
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
    background: #FAF6EF;
    color: #241C15;
    font-family: 'Liberation Sans', 'DejaVu Sans', sans-serif;
  }}
  .frame {{
    position: relative;
    width: 100%;
    height: 100%;
    padding: 190px 84px 250px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    background: radial-gradient(circle at 15% 8%, #F4E9D8 0%, #FAF6EF 58%);
  }}
  .top-stripe {{
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 22px;
    background: #B83B28;
  }}
  .head-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .eyebrow {{
    font-size: 28px;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: #B83B28;
  }}
  .dots {{
    display: flex;
    gap: 12px;
  }}
  .dot {{
    width: 16px;
    height: 16px;
    border-radius: 999px;
    background: #DECBB4;
  }}
  .dot--active {{
    width: 44px;
    background: #B83B28;
  }}
  .content {{
    display: flex;
    flex-direction: column;
    gap: 28px;
    margin: auto 0;
  }}
  .pill {{
    align-self: flex-start;
    padding: 12px 24px;
    border-radius: 999px;
    font-size: 26px;
    font-weight: 700;
    background: #FFF3DC;
    color: #9E5A10;
    border: 2px solid #E8C37A;
  }}
  h1 {{
    font-family: 'Liberation Serif', Georgia, serif;
    font-size: 74px;
    line-height: 1.12;
    margin: 0;
    color: #241C15;
  }}
  p.lead {{
    font-size: 38px;
    line-height: 1.42;
    margin: 0;
    color: #4A3D31;
  }}
  .card {{
    background: #FFFFFF;
    border: 2px solid #DFD2BE;
    border-radius: 26px;
    padding: 36px 40px;
    box-shadow: 0 12px 32px rgba(45, 34, 22, 0.07);
  }}
  .card--green {{
    background: #E8F3EC;
    border-color: #9BCAA9;
  }}
  .card--red {{
    background: #FCECE9;
    border-color: #E2A89D;
  }}
  .card--amber {{
    background: #FFF3DC;
    border-color: #E8C37A;
  }}
  .card-label {{
    font-size: 25px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #7A6552;
    margin-bottom: 10px;
  }}
  .card-big {{
    font-family: 'Liberation Serif', Georgia, serif;
    font-size: 56px;
    font-weight: 700;
    color: #241C15;
  }}
  .card-sub {{
    font-size: 32px;
    margin-top: 10px;
    color: #524438;
  }}
  .footer-bar {{
    border-top: 2px solid #DFD2BE;
    padding-top: 26px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 28px;
    color: #6B5B4E;
  }}
  .cta-url {{
    color: #B83B28;
    font-weight: 700;
  }}
</style>
</head>
<body>
  <div class="frame">
    <div class="top-stripe"></div>
    <div class="head-row">
      <div class="eyebrow">{html.escape(brand_name)}</div>
      <div class="dots">{dots}</div>
    </div>
    <div class="content">
      <div class="pill">{html.escape(badge)}</div>
      {body_html}
    </div>
    <div class="footer-bar">
      <span class="cta-url">{html.escape(domain)}</span>
      <span>Ad-Free Vedic Timing</span>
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

    slide_1 = (
        f"Why {html.escape(fest['name'])} {year} Differs in {html.escape(city_short)} vs India",
        f"""
        <h1>Why {html.escape(fest['name'])} {year} Isn&apos;t the Same Day as India</h1>
        <p class="lead">Families across {html.escape(city_short)} check Indian calendars and celebrate on the wrong date almost every year.</p>
        <div class="card card--amber">
          <div class="card-label">Local Sunrise Date · {html.escape(city_short)}</div>
          <div class="card-big">{html.escape(local_date)}</div>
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
          <div class="card-big">{html.escape(settings.domain)}{html.escape(landing_path)}</div>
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
    r_a = highlight_rules[0]
    r_b = highlight_rules[1]
    s2 = (
        "Rules #1 & #2",
        f"""
        <h1>Exemption Rules #1 &amp; #2</h1>
        <div class="card card--green">
          <div class="card-label">{html.escape(r_a['citation'])}</div>
          <div class="card-big" style="font-size:44px;">{html.escape(r_a['title'])}</div>
          <div class="card-sub">{html.escape(r_a['explanation'])}</div>
        </div>
        <div class="card card--green">
          <div class="card-label">{html.escape(r_b['citation'])}</div>
          <div class="card-big" style="font-size:44px;">{html.escape(r_b['title'])}</div>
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
          <div class="card-big" style="font-size:44px;">{html.escape(r_c['title'])}</div>
          <div class="card-sub">{html.escape(r_c['explanation'])}</div>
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
          <div class="card-big">{html.escape(settings.domain)}/manglik</div>
        </div>
        """,
    )
    narration = (
        "Before worrying about a Manglik label, check these three classical BPHS cancellation rules: "
        "Mars as Yogakaraka for Cancer or Leo Lagna, Jupiter's aspect on Mars, and Mars placed in its own or exalted sign. "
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
    font_title = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf", 56)
    font_body = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 34)
    for (title_txt, badge, _), dest in zip(slides_html_meta, out_paths):
        img = Image.new("RGB", (VIDEO_W, VIDEO_H), "#FAF6EF")
        draw = ImageDraw.Draw(img)
        draw.rectangle([(0, 0), (VIDEO_W, 24)], fill="#B83B28")
        draw.text((84, 240), badge.upper(), fill="#B83B28", font=font_body)
        draw.text((84, 340), title_txt[:42], fill="#241C15", font=font_title)
        img.save(dest, format="PNG")


def _render_slides_playwright(html_pages: list[str], out_paths: list[Path]) -> bool:
    if not Path(CHROME_BIN).is_file():
        return False
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=CHROME_BIN,
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            page = browser.new_page(viewport={"width": VIDEO_W, "height": VIDEO_H})
            for html_str, dest in zip(html_pages, out_paths):
                page.set_content(html_str, wait_until="load")
                page.screenshot(path=str(dest), type="png")
            browser.close()
        return True
    except Exception:
        return False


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


def _synthesize_audio(narration: str, out_audio: Path, no_tts: bool) -> float:
    settings = get_settings()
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
            out_audio.write_bytes(resp.content)
            dur = _probe_duration(out_audio)
            return max(16.0, min(40.0, dur))
        except Exception:
            pass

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
    return target_sec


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
        rendered = _render_slides_playwright(html_pages, slide_pngs)
        if not rendered:
            _render_slides_pillow_fallback(
                [(spec["title"], badge, body_html) for badge, body_html in slides],
                slide_pngs,
            )

        audio_path = tmp / "narration.m4a"
        total_dur = _synthesize_audio(spec["narration"], audio_path, no_tts=no_tts)
        per_slide = total_dur / len(slide_pngs)

        concat_file = tmp / "concat.txt"
        lines: list[str] = []
        for png in slide_pngs:
            lines.append(f"file '{png}'")
            lines.append(f"duration {per_slide:.3f}")
        lines.append(f"file '{slide_pngs[-1]}'")
        concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_file),
                "-i",
                str(audio_path),
                "-vf",
                f"scale={VIDEO_W}:{VIDEO_H},format=yuv420p",
                "-c:v",
                "libx264",
                "-r",
                "30",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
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
