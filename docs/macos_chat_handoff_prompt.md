# macOS Chat Handoff Prompt

**Two ways to use this in your Mac chat (`/Users/gurpremsingh/.gemini/antigravity/scratch/vedic-pandit`):**
- **Best:** Unzip `vedic_pandit_mac_handoff.zip` into `/Users/gurpremsingh/.gemini/antigravity/scratch/vedic-pandit` first (it extracts cleanly into `docs/` and `starter_code/` and will **not** overwrite your `.gitignore`, `.env`, `.env.example`, `requirements.txt`, or `.venv`), then paste the prompt below.
- **No-unzip option:** Paste the prompt below directly; it instructs the Mac agent to save `docs/PROJECT_CONTEXT.md` on disk first and proceed from there.

````text
# CONFIG (Temporary Dummy Defaults — Change Anytime Later via .env)
BRAND_NAME="VedicTimeDemo"
DOMAIN="demo.example.com"
MANGLIK_PRICE_USD=19          # easily swappable (15 or 19 via env)
DAILY_FOUNDING_PRICE_USD=19   # Year 1 founding member pass (renews $29/yr)
LLM_PROVIDER="openai"         # easily swappable (openai or gemini via env)

# CRITICAL ENV-ONLY RULE:
# Never hardcode BRAND_NAME, DOMAIN, prices, or LLM_PROVIDER in UI components,
# HTML meta tags, PDFs, emails, or media scripts. Always read them from `.env` ->
# `backend/config.py` and `VITE_*` -> `frontend/src/config/brand.ts`.

# WORKSPACE STATE (macOS Local — Phase 0 Complete)
Project root: `/Users/gurpremsingh/.gemini/antigravity/scratch/vedic-pandit`
Phase 0 is already completed on disk:
- `.gitignore`, `.env.example`, `.env`
- `requirements.txt` + active `.venv` (Python 3.13 + Playwright Chromium)
DO NOT overwrite or delete `.env`, `.gitignore`, or `.venv` (only append missing packages cleanly if needed).

# STEP 0: LOAD OR PERSIST PROJECT CONTEXT + INTEGRATE STARTER CODE
1. Inspect the workspace root first:
   - If `docs/PROJECT_CONTEXT.md` and `docs/ui_ux_and_swe_blueprint.md` exist (from `vedic_pandit_mac_handoff.zip`), read them carefully as your full context and design spec.
   - If `docs/PROJECT_CONTEXT.md` does NOT exist yet, create `docs/PROJECT_CONTEXT.md` immediately capturing all decisions, product layers, security rules, and milestones below so context persists on disk across chats.
2. Check if `starter_code/` exists:
   - If present, selectively promote reusable verified modules into `backend/` and `frontend/`:
     - REUSE & EXTEND: `starter_code/backend/jyotish/{constants,ephemeris,ephemeris_nasa,ephemeris_swisseph,tables,vargas,dasha,strengths,patrika,panchang,yogas,pdf_export}.py`, `starter_code/backend/geo/resolver.py`, `starter_code/backend/geo/build_places_db.py`, `starter_code/backend/llm/providers.py`, `starter_code/frontend/src/components/VedicChartSVG.tsx`, and the Warm Modern-Heritage HSL tokens from `starter_code/frontend/src/index.css`.
     - DO NOT COPY blindly: fix `main.py` security issues (delete `POST /api/llm/save-server-key`, replace `CORS *` with allowlist, replace unsigned `X-Session-Id` & `SettingsModal` BYOK localStorage keys), strip all `"Jyotish Vani"` and user-facing `"Swiss Ephemeris"` wording, remove the chat-first sidebar shell.
   - Then bootstrap local astronomy & geo data (gitignored under `backend/data/`):
     - `.venv/bin/python -c "from skyfield.api import Loader; Loader('backend/data')('de440s.bsp')"` (only if `backend/data/de440s.bsp` missing)
     - `.venv/bin/python -m backend.geo.build_places_db` (only if `backend/data/places.db` missing)
3. Before touching any frontend UI/CSS files, call `lookup_skill` on `web-app-development` (if available) and follow its rules strictly: Vanilla CSS only (no Tailwind in production Vite app), Warm Modern-Heritage HSL palette + Cormorant Garamond / Plus Jakarta Sans / JetBrains Mono, function-driven layout, NO AI cliché tropes (no purple-on-dark, glowing borders, pulsing headline pills, gradient text headlines, grid backgrounds, bento bloat, or >2-level nested cards), single `<h1>` per route, unique element IDs, 390px mobile-first.

# PRODUCT & BUSINESS SUMMARY (60-Day Organic Validation MVP)
Solo California (San Francisco) engineer-founder building 1 ad-free web app on 1 domain targeting the Indian diaspora in the **US, Canada, and Australia** (block `GB` and EU-27 at Stripe Checkout during test to avoid UK VAT):
1. **Free Front Door (`/panchang/:city` & `/` + `/:festival/2027/:city`, 0 Ads):**
   - Flagship metros (`bay-area`, `los-angeles`, `new-york`, `new-jersey`, `dallas`, `toronto`, `sydney`) + city search autocomplete (`places.db`).
   - Exact Tithi & Nakshatra end times, Sunrise/Sunset, Abhijit/Brahma Muhurta, Rahu Kaal/Yamaganda/Gulika, Hora in local DST-aware time.
   - **US vs India Date Split Banner** (e.g., Vaikuntha Ekadashi Dec 19/20, Makar Sankranti Jan 14–15, Pausha Putrada Ekadashi Jan 18, Thaipusam Jan 21–22, Shattila Ekadashi Feb 1, Mauni Amavasya Feb 6, Vasant Panchami Feb 11).
   - 1-tap `1080x1350` WhatsApp PNG share card (`GET /api/panchang/{city}/card.png`).
2. **Core Subscription (`/daily` — `$DAILY_FOUNDING_PRICE_USD` Founding Member Year 1, renews `$29/yr`):**
   - **Family Daily Timing (Differentiator vs Drik/`panchang.com`):** Up to **5 family birth charts side-by-side** with `GREEN` / `AMBER` / `RED` badge + symbol, Golden & Avoid windows, 2.5-day Chandrashtama flag, optional tracked `"Why is today Amber?"` 2-sentence cached AI explainer (`daily_explain_click`), 1-click `"Try Sample 4-Person Family"` demo, Resend morning email brief (track clicks, NOT email opens), family lunar birthday list.
   - Upfront Stripe Checkout with explicit unchecked-by-default **30-day full refund + cultural/informational disclaimer + non-UK/EU consent checkbox**. (No 7-day trial delay; `.ics` & WhatsApp delivery deferred to v2.)
3. **One-Time Upsell (`/manglik` — `$MANGLIK_PRICE_USD` Second Opinion PDF):**
   - Free instant Manglik check (Mars from Lagna/Moon/Venus) + classical cancellation exemptions + optional partner comparison. Zero fear-mongering, remedies, gemstones, or birth-time fudging.
   - Paid ~6-page cited PDF (ReportLab + deterministic facts + LLM narrative): D9 dignity, active Dasha context, calm family conversation brief.
- **KILL LIST (DO NOT BUILD):** Display ads, Western tarot/sidereal tabs, standalone wedding muhurat/baby-naming verticals, open AI chat sidebar, gemstones/remedies, per-minute meters, Day-1 native mobile apps.

# NON-NEGOTIABLE SWE, SECURITY & COMPLIANCE RULES
- Pure `backend/jyotish/` layer: ZERO DB, HTTP, LLM, or `swisseph` imports in prod. Production runs `EPHEMERIS_BACKEND=nasa` (public-domain JPL DE440s) exclusively; attribute factually as *"Astronomical calculations use public-domain JPL DE440s ephemeris data; not affiliated with NASA."*
- Modular backend: `config.py` (Pydantic Settings), `db.py` (SQLite dev / Postgres prod via `DATABASE_URL` + Alembic migrations), `routers/` -> `services/` -> `jyotish/`.
- Security: delete `save-server-key`, remove client `localStorage` LLM keys, explicit `CORS_ORIGINS`, HMAC-signed `HttpOnly` session cookies + single-use 15-min hashed magic links, rate limiting (`slowapi`/token bucket on `/api/places/search`, `/api/daily/explain`, `/api/auth/magic-link`, `/api/billing/checkout`), Stripe raw-body webhook HMAC verification + `stripe_events` idempotency table + server-side pricing + `GB`/EU block, LLM prompt-injection isolation + DB cache by `(chart_hash, date_iso, lang)` + daily spend cap, security headers (`nosniff`, `DENY`), zero PII in logs.
- Dynamic SSR-style SEO/OG meta-tag injection in FastAPI `serve_spa` for `/panchang/*`, `/*/2027/*`, `/daily`, `/manglik` + `/robots.txt` + `/sitemap.xml`.

# BUILD IN 4 MILESTONES (PASS EACH GATE BEFORE ADVANCING)
- **Milestone 1 (Pure Vedic Math + 100-Chart Parity/DST Tests):**
  Extend `panchang.py` (bisection transitions <=1m, muhurtas, Horas, 2027 festivals + IST split), add `daily_timing.py` (Tarabala/Chandrabala/Chandrashtama -> Green/Amber/Red for 1–5 profiles), add `manglik.py` (cleanly refactored from `yogas.py` with classical citations + partner check), add `build_manglik_second_opinion_pdf` in `pdf_export.py`.
  -> **Gate 1:** Pass `.venv/bin/pytest backend/tests -v` including 100 charts across SF/LA/NYC/Dallas/Toronto/Sydney/Delhi covering DST transitions & sunrise boundaries.
- **Milestone 2 (Security, APIs, Cards, Stripe, Resend, Alembic):**
  Implement `config.py`, migrations, routers (`panchang`, `daily`, `manglik`, `auth`, `billing`, `analytics`), Pillow `1080x1350` PNG renderer, LLM explain/PDF service, Stripe checkout/webhook + `GB`/EU block, Resend morning brief job.
  -> **Gate 2:** Pass API & security regression tests (assert `'swisseph' not in sys.modules` under `nasa`, `save-server-key` 404, CORS reject, bad webhook HMAC 400, idempotent webhook, `GB` blocked, rate limit 429, PDF access control, PNG 1080x1350 valid).
- **Milestone 3 (Ad-Free Frontend + Dynamic SEO/OG + Playwright E2E):**
  Build Vite + React + TypeScript + Vanilla CSS frontend (`TopNav`, `PanchangPage`, `DailyFamilyPage`, `ManglikPage`, `FestivalPage`, `SuccessPage`, `LegalPage`, `Footer`) matching `web-app-development` + Warm Modern-Heritage tokens + FastAPI dynamic OG meta injection. Ensure `frontend/package.json` deps are installed (`npm install` in `frontend/`).
  -> **Gate 3:** `npm run lint` (`oxlint`), `npm run build` (`tsc -b && vite build`), zero `"Jyotish Vani"` / `"Swiss Ephemeris"` strings in `frontend/`, and headless Playwright (using installed Chromium) passing on desktop (`1280x800`) and mobile (`390x844`, zero horizontal overflow, interactive flows & OG meta curl check).
- **Milestone 4 (AI Media Pipeline + Render/Cloudflare Deploy Configs):**
  Build `scripts/generate_media.py` using Playwright + FFmpeg (check `ffmpeg` availability; build clean fallback or document if missing on Mac) + TTS/silent fallback for WhatsApp `1080x1350` PNGs + **4 rotating `1080x1920` Shorts/Reels MP4 formats** (`date_split`, `weekly_brief`, `manglik_myth`, `vedic_explainer`) + captions `.txt`. Add `render.yaml`, Cloudflare Pages config, updated `.env.example`, and `LAUNCH_RUNBOOK.md` (including SF $59 Treasurer registration checklist).
  -> **Gate 4:** Full test suite + frontend build + smoke-run `scripts/generate_media.py` verified via `ffprobe` / PIL, then report exact files created, test results, and env vars needed from founder.
````
