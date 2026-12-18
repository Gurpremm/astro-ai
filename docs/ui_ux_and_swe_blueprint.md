# UI/UX Design Spec & SWE Architecture Blueprint

**Scope:** End-to-end engineering and design blueprint for the **60-day organic validation MVP** (`BRAND_NAME` / `DOMAIN`, recommended `TithiTime` / `tithitime.com` or `FamilyPanchang` / `familypanchang.com`), built on top of the existing codebase in [`vedic-pandit`](file:///home/antigravity/vedic-pandit).

**Business & Regulatory Guardrails:**
- **One web app, one domain, zero display ads, no Day-1 native apps.**
- **Cash target:** ≈ \$50–75 core infra (plus ≈ \$59 SF Treasurer registration / optional DBA only when Stripe goes live; defer CA LLC \$800/yr franchise tax until Day 60 passes).
- **Geography:** US, Canada, Australia. **Block UK (`GB`) and EU countries at Stripe Checkout** during the 60-day test (UK VAT applies from sale #1).
- **Production ephemeris:** Public-domain **NASA JPL DE440s** only (`EPHEMERIS_BACKEND=nasa`). Never import or ship `swisseph` in production.

---

## 1. Skill Selection Matrix

When executing implementation in a fresh session, invoke skills in this exact priority order:

| Priority | Skill Name | When to Invoke | What It Enforces | Source Status |
|---|---|---|---|---|
| **1 (Mandatory)** | `web-app-development` | Before writing or modifying any file in `frontend/` | Vanilla CSS (no Tailwind in the Vite production app), function-driven uncluttered layouts, warm HSL palette, Google Fonts pairing, micro-interactions, responsive mobile-first design, forbidden cliché avoidance, semantic HTML5, single `<h1>`, unique IDs, fast page loads | Built-in workspace skill |
| **2 (Conditional)** | `env-setup` | First step in a fresh cloud VM if Python/Node packages or `ffmpeg` are missing | Non-interactive idempotent installs (`stripe`, `resend`, `pillow`, `alembic`, `slowapi`, `ffmpeg`), verified build/test smoke check | Built-in workspace skill |
| **3 (Optional)** | `generative_ui` | Only if generating interactive HTML wireframes/previews in chat | Self-contained HTML artifacts using allowlisted Tailwind CDN and host semantic tokens | Built-in workspace skill |
| *N/A* | `migrate-workflows` | Do not use | Legacy workflow migration only (unrelated) | Built-in workspace skill |

> [!NOTE]
> There is no separate built-in backend/security skill in the workspace, so **Section 4 (Modular Codebase)**, **Section 5 (Security & Compliance Audit)**, and **Section 6 (Verification Gates)** below act as the authoritative backend engineering standard alongside `web-app-development` for the frontend.

---

## 2. UI/UX Design System & Anti-Cliché Rules

### 2.1 Preserve & Refine the Existing Palette
The current app already has a cohesive **Warm Modern-Heritage** palette in [`index.css`](file:///home/antigravity/vedic-pandit/frontend/src/index.css#L1-L43). **Keep this palette and typography stack**, removing the stale *"Jyotish Vani"* title/brand copy:

| Role | Token | HSL / Value | Usage |
|---|---|---|---|
| Page canvas | `--bg-canvas` | `hsl(38, 42%, 97%)` | Warm parchment background (high readability, calm, anti-Drik-clutter) |
| Card surface | `--bg-surface` | `hsl(36, 40%, 99.5%)` | Elevated cards & modals |
| Subtle fill | `--bg-subtle` | `hsl(36, 30%, 93.5%)` | Pill selectors, secondary rows |
| Primary ink | `--ink-primary` | `hsl(225, 28%, 16%)` | Headings & primary numerals (≥ 11:1 contrast on canvas) |
| Secondary ink | `--ink-secondary` | `hsl(222, 14%, 40%)` | Explanations & sub-labels (≥ 6:1 contrast) |
| Primary CTA | `--accent-vermilion` | `hsl(14, 70%, 44%)` | Checkout CTA, brand emblem, primary actions |
| Heritage brass | `--accent-brass` | `hsl(37, 52%, 46%)` | Subtle borders, festival highlights |
| Day Good (Green) | `--positive-bg` / `--positive-ink` | `hsl(146, 36%, 93%)` / `hsl(148, 48%, 26%)` | Green day / Golden hours |
| Day Mixed (Amber) | `--warn-bg` / `--warn-ink` | `hsl(36, 78%, 92%)` / `hsl(28, 72%, 30%)` | Amber day / caution |
| Day Caution (Red) | `--danger-bg` / `--danger-ink` | `hsl(6, 70%, 94%)` / `hsl(6, 62%, 38%)` | Red / Chandrashtama / Rahu Kaal |
| Display / Body / Times | Fonts | `Cormorant Garamond` / `Plus Jakarta Sans` / `JetBrains Mono` | Editorial serenity + `tabular-nums` for exact clock ranges |

### 2.2 Mandatory UX & `web-app-development` Constraints
1. **Kill the AI chat sidebar shell:** Replace the current `272px` chat-first sidebar in [`App.tsx`](file:///home/antigravity/vedic-pandit/frontend/src/App.tsx#L291-L341) with a lightweight **single-row top bar**: Brand mark + 3 links (`Today's Panchang` · `Family Timing` · `Manglik Check`). Keep deep Patrika explorer/PDF available cleanly from profile settings or a secondary route without cluttering the funnel.
2. **Forbidden Cliché Tropes (strictly banned by `web-app-development`):**
   - No purple/violet neon-on-dark theme anywhere.
   - No glowing borders, grid-line backgrounds, or particle meshes.
   - No pulsing-dot "AI-powered" biscuit pills above headlines.
   - No gradient text fills across headline keywords.
   - No icon-stuffed 6-box bento grids — every element on screen must earn its place.
   - Maximum **2 levels of container nesting** (page → card → compact rows, never card-in-card-in-card).
3. **Diaspora Bilingual Clarity:** Show primary terms in North + South terminology gently where helpful (e.g., *Panchang / Panchangam*, *Shukla Ekadashi*, *Rahu Kaal / Rahu Kalam*) paired with 1 plain-English meaning line.
4. **Mobile-First 390px Discipline:** Over 70% of WhatsApp/Shorts visitors arrive on mobile Safari/Chrome. Primary hero answer (today's Tithi + Rahu Kaal + Family status) must fit above the fold on `390×844` with zero horizontal overflow and `≥ 44px` tap targets.

---

## 3. Information Architecture & Screen-by-Screen UX

```mermaid
flowchart LR
    Org["WhatsApp Cards, Shorts/Reels, Google SEO"] --> Pan["/panchang/[city] (Free, 0 Ads)"]
    Org --> Fest["/[festival]/2027/[city] (US vs India Split)"]
    Org --> Man["/manglik (Free Instant Check)"]
    Pan -->|"1-Tap Share Card"| Org
    Pan -->|"See Your Family's Day"| Daily["/daily (Up to 5 Family Profiles)"]
    Fest -->|"Check Family Today"| Daily
    Daily -->|"Founding Member USD 19/yr"| Pay1["Stripe Checkout (30-Day Refund, UK/EU Blocked)"]
    Man -->|"Full Cancelled Rules + D9/Dasha"| Pay2["Stripe Checkout USD 15 or 19 PDF"]
    Pay1 --> Brief["Daily Morning Email Brief (Tracked Clicks)"]
```

### 3.1 Screen 1: `/panchang/[city]` (Also `/` Default via Geo/Saved City)
**Supported flagship slugs:** `bay-area` (San Jose / Sunnyvale / SF coords), `los-angeles`, `new-york`, `new-jersey` (Edison/Iselin), `dallas` (Frisco/Plano), `toronto`, `sydney`, plus city search autocomplete backed by [`places.db`](file:///home/antigravity/vedic-pandit/backend/data/places.db).

- **Header Strip:** City selector pill (`Bay Area, CA (PT)`) + Date switcher (`← Yesterday | Today | Tomorrow →`) + subtle tag `"Local sunrise calculation · Ad-free"`.
- **Single `<h1>`:** `Bay Area Panchang — Wed, Dec 16, 2026` *(changes dynamically per route)*.
- **Hero Summary Card (Above the Fold):**
  - **Moon Phase & Tithi:** e.g., `Shukla Saptami` until `9:15 AM PT` → `Ashtami` (plain badge: *Waxing 7th lunar day*).
  - **Nakshatra & Yoga/Karana:** e.g., `Purva Bhadrapada` until `2:00 AM` · `Siddhi Yoga` · `Vanija Karana`.
  - **Sunrise / Sunset / Solar Noon:** Tabular monospace times in exact local timezone (`PST`/`PDT` DST-aware).
- **Upcoming US-vs-India Date Alert Banner** *(shown whenever a major vrat/festival within the next 7 days falls on a different calendar date in California/US vs. India)*:
  - Example: *"Vaikuntha Ekadashi in Bay Area is Sat, Dec 19 (Smartha) / Sun, Dec 20 (Vaishnava) — while India observes Dec 20."* Link to `/ekadashi/2027/bay-area`.
- **At-a-Glance Windows Block (2 Columns Desktop, Stacked Mobile):**
  - **Best Windows (Green):** Abhijit Muhurta, Brahma Muhurta, Amrit Kaal, Shubh Horas.
  - **Avoid Windows (Red/Amber):** Rahu Kaal, Yamaganda, Gulika Kaal, Varjyam.
- **Sticky Conversion Bar + WhatsApp Action:**
  - Primary button: **`Share Today's Card on WhatsApp`** (opens clean preview + downloads/shares 1080×1350 PNG via Web Share API / WhatsApp `wa.me` caption).
  - Secondary CTA: **`See Green/Amber/Red for Your Family →`** → navigates to `/daily` with city pre-filled.

### 3.2 Screen 2: `/daily` — Family Daily Timing (Core \$19 Founding Member Product)
**Why people pay us instead of Drik:** Drik shows Tarabala/Chandrabala for 1 person in dense tables. `/daily` gives a **whole-family side-by-side morning glance (up to 5 profiles)** in 10 seconds.

- **Pre-Profile / Empty State:** Crisp 3-field quick-add form (`Name`, `Birth Date + Time`, `Birth City` via FTS5 autocomplete) + `"Try Sample 4-Person Family"` one-click demo so visitors see the value *before* typing 5 birth charts.
- **Family Strip (Up to 5 Member Cards):**
  - Each card shows: Name, Natal Moon Sign & Birth Star (*Nakshatra*), **Status Badge (`GREEN` / `AMBER` / `RED`)**, 1-line summary (e.g., `Chandrashtama — 2.5 day caution window; avoid big financial commitments` or `Strong Moon (Chandrabala) + Friendly Tara`), **Today's Golden Window** (`11:40 AM–12:24 PM PT`), and **Avoid Window** (`1:36 PM–2:58 PM PT`).
  - **Optional AI Disclosure Toggle (Tracked Metric!):** Button `"Why is today Amber?"` (unique ID `btn-explain-<idx>`). First click fires `POST /api/analytics/event` (`daily_explain_click`) and fetches cached 2-sentence plain-English explanation from `POST /api/daily/explain` strictly grounded in computed Tarabala, Chandrabala, Chandrashtama, and active Dasha. *Never auto-fires LLM on page load.*
- **Subscription Card (Founding Member: \$19 First Year, then \$29/yr):**
  - **No 7-day delayed trial** (fixes red-team timing bug): Upfront charge with an explicit **30-day no-questions refund guarantee**.
  - Includes: Up to 5 family profiles synced to your chosen US/CA/AU city, morning 6:30 AM local email brief (tracked click link back to `/daily`), and upcoming family Lunar Birthday / Tithi reminder list. *(Full `.ics` & WhatsApp delivery cleanly marked for post-validation v2 so Week 1 ships fast.)*
  - **Mandatory Pre-Checkout Checkbox (unchecked by default):** *"I agree to the Terms & Refund Policy (30-day full refund) and understand this is cultural/informational guidance, not medical, financial, legal, or relationship advice. I confirm I am not checking out from the UK or EU."*
  - **Non-UK/EU Gate:** Client notice + server-side billing country restriction at Stripe Checkout (`allowed_countries` excludes `GB` and EU-27 during the 60-day test).

### 3.3 Screen 3: `/manglik` — Instant Manglik & Cancellation Check (\$15 or \$19 PDF)
- **Hero Check Form:** Name (optional), Birth Date, Birth Time (with `"Time unknown (~noon)"` note), Birth Place autocomplete. Submits `POST /api/manglik/check`.
- **Free Instant Result Card:**
  - Honest verdict badge (`Clear`, `Cancelled / Mild Manglik`, `Moderate Manglik`, `High Manglik`).
  - Exact Mars placement from **Lagna**, **Moon**, and **Venus** (computed deterministically by `backend/jyotish/manglik.py` — building on [`yogas.py`](file:///home/antigravity/vedic-pandit/backend/jyotish/yogas.py#L221-L275)).
  - **Cancellation Pills:** Lists every classical exception triggered (e.g., *"Mars in Jupiter's sign Dhanu — BPHS classical exemption"*, *"Jupiter aspects Mars"*).
  - *Strict Ethics Rule:* **Zero** fear-mongering, **zero** Kumbh Vivah / gemstone / puja upsells, **zero** option to alter birth times to fake "Clear".
- **Optional Partner Comparison (Free Preview Hook):** Expandable `"Compare Partner's Mars Placement"` (checks mutual cancellation when both partners are Manglik).
- **Upsell Card (\$19 or \$15 — configurable via `MANGLIK_PRICE_USD`):**
  - **Second Opinion PDF Report (~6 pages):** Full cancellation citations, Navamsha (D9) Venus/Mars dignity, active Vimshottari Dasha relationship timeline, and a calm, plain-English family conversation brief written via LLM from deterministic JSON facts + ReportLab.
  - Same mandatory **refund/disclaimer checkbox** before Stripe Checkout.

### 3.4 Screen 4: Programmatic 2027 Festival SEO Pages (`/[festival]/2027/[city]`)
Generated dynamically from clean city + festival slugs (e.g., `/makar-sankranti/2027/bay-area`, `/ekadashi/2027/new-york`, `/vasant-panchami/2027/toronto`, `/maha-shivaratri/2027/los-angeles`):
- Shows exact local start/end/Parana/puja times for that city.
- Highlight box comparing **Local City Date vs. New Delhi (IST) Date** (the exact viral question diaspora families text about).
- Reuses the exact `Share on WhatsApp` PNG button and `Family Daily Timing` CTA.

### 3.5 WhatsApp Share Card (`GET /api/panchang/{city}/card.png`)
Rendered server-side via Pillow (crisp typography, `1080×1350` 4:5 portrait, works cleanly offline without Playwright overhead):
- Warm parchment header, City + Gregorian Date, Tithi + Nakshatra, Sunrise/Sunset, Green (`Abhijit`) & Red (`Rahu Kaal`) time pills, next festival split callout if within 7 days, subtle footer watermark (`DOMAIN/panchang/[city]`).

---

## 4. Target Modular Codebase Architecture

Clean **3-layer separation**: Pure astronomical/Jyotish math (`jyotish/`) → Service & Integration layer (`services/`) → HTTP/Security/Validation boundary (`routers/`).

### 4.1 Backend Structure (`/home/antigravity/vedic-pandit/backend/`)
```text
backend/
  config.py                   # Pydantic Settings (BRAND_NAME, DOMAIN, CORS_ORIGINS, DATABASE_URL, STRIPE_*, LLM_*, TEST_BLOCKED_COUNTRIES)
  db.py                       # SQLAlchemy 2.x engine (SQLite dev / Postgres prod via DATABASE_URL) + tables
  alembic/                    # Schema migrations (users, profiles, sessions, magic_links, purchases, stripe_events, ai_cache, analytics_events, email_logs)
  main.py                     # FastAPI factory, security headers middleware, CORS allowlist, router mounts, SEO/OG HTML injector
  jyotish/                    # PURE DETERMINISTIC LAYER — ZERO DB, ZERO HTTP, ZERO LLM, ZERO SWISSEPH IMPORTS IN PROD
    constants.py              # (existing)
    ephemeris.py              # (existing)
    ephemeris_nasa.py         # (existing — production default)
    ephemeris_swisseph.py     # (dev-only parity oracle — never imported unless EPHEMERIS_BACKEND=swisseph)
    tables.py                 # (existing)
    vargas.py                 # (existing)
    dasha.py                  # (existing)
    strengths.py              # (existing)
    panchang.py               # (extend) full-day bisection end-times, Rahu/Yamaganda/Gulika, Abhijit/Brahma, Hora, 2027 festivals + IST split
    daily_timing.py           # (NEW) Tarabala, Chandrabala, Chandrashtama, Hora alignment, Green/Amber/Red scoring for 1..5 profiles
    manglik.py                # (NEW) extracted + enriched from yogas.py with classical citations, D9/dasha summary, partner mutual-match check
    yogas.py                  # (existing — delegates Mangal Dosha rules to manglik.py to avoid duplication)
    patrika.py                # (existing)
    pdf_export.py             # (extend) add build_manglik_second_opinion_pdf() alongside existing Patrika PDF
  geo/
    cities.py                 # (NEW) Flagship diaspora metro registry (bay-area, los-angeles, new-york, new-jersey, dallas, toronto, sydney)
    resolver.py               # (existing)
  services/
    auth_service.py           # Signed HttpOnly cookie HMAC tokens, hashed 15-min single-use magic links
    billing_service.py        # Stripe Checkout creation (server-side price catalog, GB/EU block), idempotent webhook fulfillment
    llm_service.py            # Prompt-injection-safe chart-to-prose generator + DB cache by (chart_hash, date_iso, lang) + daily spend guard
    card_renderer.py          # Pillow 1080x1350 WhatsApp Panchang PNG generator
    email_brief.py            # Resend morning brief renderer + tracked click links + unsubscribe HMAC token + batch runner
  routers/
    panchang.py               # GET /api/panchang/{city}, /api/panchang/by-coords, /api/panchang/{city}/card.png, /api/festivals/2027/{city}
    daily.py                  # POST /api/daily/family, POST /api/daily/explain
    manglik.py                # POST /api/manglik/check, POST /api/manglik/match, GET /api/manglik/report/{purchase_id}.pdf
    auth.py                   # POST /api/auth/magic-link, GET /api/auth/verify, POST /api/auth/logout, GET /api/auth/me
    billing.py                # POST /api/billing/checkout, POST /api/billing/webhook (raw body HMAC verified)
    analytics.py              # POST /api/analytics/event (lightweight first-party funnel events, zero PII)
  jobs/
    send_daily_briefs.py      # Cron / CLI entrypoint for Resend 6:30 AM local briefs (idempotent per user+local_date)
  tests/
    test_jyotish_accuracy.py  # (existing)
    test_panchang_100_parity.py # (NEW) 100 charts across US/CA/AU/IN dates & DST transitions (NASA vs Swiss parity)
    test_daily_and_manglik.py # (NEW) Tarabala/Chandrashtama/Rahu Kaal/Manglik cancellation unit tests
    test_security_and_api.py  # (NEW) auth cookie, CORS, rate limits, webhook signature/idempotency, no swisseph import, GB checkout block
```

### 4.2 Frontend Structure (`/home/antigravity/vedic-pandit/frontend/src/`)
```text
frontend/src/
  styles/tokens.css           # Extracted Warm Modern-Heritage HSL tokens + typography (Vanilla CSS only)
  styles/components.css       # Semantic layout, cards, traffic-light badges, buttons, forms, responsive rules
  config/brand.ts             # Reads VITE_BRAND_NAME, VITE_DOMAIN, VITE_MANGLIK_PRICE_USD (never hardcodes "Jyotish Vani")
  lib/api.ts                  # Typed fetch wrapper with credentials: 'include' (NO localStorage API keys or unsigned session IDs)
  lib/analytics.ts            # Thin fire-and-forget wrapper for funnel events (page_view, card_share, daily_explain_click, checkout_start)
  types/astro.ts              # Clean TypeScript interfaces synced to FastAPI schemas
  components/
    TopNav.tsx                # Single-row responsive header + mobile drawer
    CitySelector.tsx          # Flagship diaspora quick-chips + FTS5 city search autocomplete
    TrafficLightBadge.tsx     # Accessible Green/Amber/Red badge + symbol (never color-only for colorblind users)
    CheckoutModal.tsx         # Transparent Stripe Checkout launcher with mandatory unchecked refund/disclaimer/non-UK-EU checkbox
    Footer.tsx                # Disclaimers, factual JPL DE440s credit ("not affiliated with NASA"), /privacy, /terms, /refunds
  pages/
    PanchangPage.tsx          # / & /panchang/:city
    DailyFamilyPage.tsx       # /daily (5-profile family strip, tracked AI explain toggle, $19 Founding Member upsell)
    ManglikPage.tsx           # /manglik (free check, partner check, $15-19 PDF upsell)
    FestivalPage.tsx          # /:festival/2027/:city (US-vs-India split)
    LegalPage.tsx             # /privacy, /terms, /refunds, /methodology
    SuccessPage.tsx           # /checkout/success (verifies Stripe session status via backend before showing PDF download / active pass)
```

### 4.3 Dynamic SEO & WhatsApp Preview Support (Critical for SPA)
Because Googlebot and WhatsApp link scrapers fetch raw HTML without waiting for client JS, [`backend/main.py`](file:///home/antigravity/vedic-pandit/backend/main.py#L568-L575) (`serve_spa`) MUST dynamically inject route-specific `<title>`, `<meta name="description">`, `<link rel="canonical">`, `og:title`, `og:description`, `og:image` (`/api/panchang/{city}/card.png`), and JSON-LD `Event`/`WebPage` schema into `frontend/dist/index.html` before serving HTML for `/panchang/*`, `/*/2027/*`, `/daily`, and `/manglik`. Also serve `/robots.txt` and dynamic `/sitemap.xml`.

---

## 5. Security, Privacy & Compliance Audit (Fixes for Existing Repo)

| # | Vulnerability / Compliance Issue Found in Existing Repo | Target Remediation |
|---|---|---|
| **1** | [`main.py`](file:///home/antigravity/vedic-pandit/backend/main.py#L168-L208): `POST /api/llm/save-server-key` is unauthenticated and mutates `.env` and `os.environ` (anyone on the internet can overwrite keys or redirect traffic via `OPENAI_COMPAT_BASE_URL` = SSRF) | **Delete route permanently.** Read LLM config strictly from server environment variables (`backend/config.py`). Also remove [`SettingsModal.tsx`](file:///home/antigravity/vedic-pandit/frontend/src/components/SettingsModal.tsx) and client-side key transmission. |
| **2** | [`main.py`](file:///home/antigravity/vedic-pandit/backend/main.py#L41-L47): `allow_origins=["*"]` paired with `allow_credentials=True` | Replace with explicit `CORS_ORIGINS` list from env (e.g., `["https://tithitime.com", "http://localhost:5173"]`). |
| **3** | [`main.py`](file:///home/antigravity/vedic-pandit/backend/main.py#L50-L54) & [`api.ts`](file:///home/antigravity/vedic-pandit/frontend/src/api.ts#L11-L24): Unsigned `X-Session-Id` UUID in `localStorage` | Replace paid/saved-account authentication with **HMAC-signed `HttpOnly`, `Secure`, `SameSite=Lax` session cookies** + magic-link login (`sha256(token)` stored in DB, 15-min TTL, single-use). Ephemeral anonymous Panchang/Manglik preview lookups require no persistent cross-user privilege. |
| **4** | [`api.ts`](file:///home/antigravity/vedic-pandit/frontend/src/api.ts#L12-L46): Stores third-party LLM `apiKey` in browser `localStorage` | **Remove entirely.** All paid/product LLM calls run server-side using the server key. |
| **5** | [`index.html`](file:///home/antigravity/vedic-pandit/frontend/index.html#L6-L9) & [`App.tsx`](file:///home/antigravity/vedic-pandit/frontend/src/App.tsx#L285): Hardcoded `"Jyotish Vani"` (collides with 3+ active brands) and `"Swiss Ephemeris"` (AGPL licensing contradiction in meta tags) | Strip both across all frontend/backend files; source brand/domain from `BRAND_NAME` / `DOMAIN`; credit ephemeris accurately as *"Public-domain JPL DE440s ephemeris data; not affiliated with NASA."* |
| **6** | **No rate limiting** on Nominatim proxy (`/api/places/search`), LLM endpoints, or auth emails | Add per-IP + per-session rate limits (`slowapi` or Redis/SQLite token bucket): e.g. `/api/places/search` 20/min, `/api/daily/explain` 15/day per user, `/api/auth/magic-link` 5/hr per IP/email, `/api/billing/checkout` 10/hr. |
| **7** | **LLM cost & prompt-injection exposure** | Pass **only structured computed JSON enums/times** (never raw user profile names inside system instructions; cap text lengths; use `response_format` / strict markdown rules). Cache explanations in DB by `(chart_hash, date_iso, engine_version, lang)`. Enforce `DAILY_LLM_SPEND_CAP_USD`. |
| **8** | **Stripe & UK VAT compliance** | Verify `Stripe-Signature` on raw request bytes via `stripe.Webhook.construct_event`; store `stripe_event_id` in unique DB column for idempotency; derive USD amount strictly server-side from catalog (`FOUNDING_ANNUAL_19`, `MANGLIK_PDF_15`/`19`); exclude `GB` & EU-27 countries in `shipping_address_collection` / IP/billing check during test; verify user checked `terms_accepted` timestamp before session creation. |
| **9** | **Security Headers & PII Hygiene** | Add `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Strict-Transport-Security` (when HTTPS). Never log emails, birth timestamps, or coordinates in plaintext application logs. |

---

## 6. Testing, Media & Release Verification Gates

Every milestone must pass **all** applicable commands before moving forward:

1. **Pure Astronomy Parity & DST (`pytest backend/tests/test_panchang_100_parity.py`):**
   - Generate 100 diverse test cases spanning US (`America/Los_Angeles`, `America/New_York`, `America/Chicago`), Canada (`America/Toronto`, `America/Vancouver`), Australia (`Australia/Sydney`), and India (`Asia/Kolkata`) across winter/summer **including DST spring-forward / fall-back weekends** and **sunrise boundary cases (4:00 AM–7:30 AM)**.
   - Compare `EPHEMERIS_BACKEND=nasa` vs `EPHEMERIS_BACKEND=swisseph` in dev test env: Sun/Moon longitude delta within tolerances, identical Tithi/Nakshatra names, end-times within **±2 minutes**, sunrise/sunset within **±1 minute**.
2. **Engine & Security Regression (`pytest backend/tests/test_daily_and_manglik.py backend/tests/test_security_and_api.py`):**
   - Subprocess check: importing `backend.main` with `EPHEMERIS_BACKEND=nasa` asserts `'swisseph' not in sys.modules`.
   - Asserts `POST /api/llm/save-server-key` returns `404`/`410`.
   - Asserts CORS rejects untrusted `Origin`, invalid Stripe webhook signature returns `400`, duplicate webhook event is idempotent, `GB` billing check is rejected, rate limiter returns `429`, unauthenticated user cannot read another user's `/api/manglik/report/{id}.pdf`.
3. **Frontend Quality & Responsive Check:**
   - `npm run lint` (`oxlint`), `npm run build` (`tsc -b && vite build`), **zero** occurrences of `Jyotish Vani`, `Swiss Ephemeris` (in user-facing text), or NASA-endorsement phrasing.
   - Headless Playwright verification against running FastAPI + built `dist/`:
     - Check desktop (`1280×800`) and mobile (`390×844`, `scrollWidth <= clientWidth` zero horizontal overflow) on `/panchang/bay-area`, `/daily`, `/manglik`, and `/makar-sankranti/2027/bay-area`.
     - Verify `GET /api/panchang/bay-area/card.png` returns HTTP 200, valid PNG, `1080×1350`.
     - Verify HTML `<head>` for `/panchang/bay-area` contains city-specific `<title>` and `og:image`.
4. **AI Content Factory Smoke Test (`python scripts/generate_media.py`):**
   - Generates 1 sample `1080×1350` festival WhatsApp PNG and 2 sample `1080×1920` MP4 Shorts (e.g., *Vaikuntha Ekadashi US-vs-India Split* + *Makar Sankranti Bay Area*) using deterministic Panchang API output + OpenAI/fallback silent/TTS audio track + `ffmpeg` verification (`ffprobe` confirms `1080×1920`, H.264, `yuv420p`, `≤ 45s`).
