# Master Project Context — Vedic Panchang & Family Daily Timing Web App

**Generated:** Dec 16, 2026 | **Target Workspace (macOS):** `/Users/gurpremsingh/.gemini/antigravity/scratch/vedic-pandit`
**Phase 0 Complete on Disk:** `.gitignore`, `.env.example`, `.env`, `requirements.txt`, and `.venv` (Python 3.13 + Playwright Chromium). Do **not** overwrite `.env` or `.venv`.

---

## 1. Product Verdict & Business Model

**Verdict: Conditional GO (bootstrapped lifestyle business aiming for \$10K–25K/mo, not VC scale).**
Build **1 clean, ad-free web app on 1 domain** targeting the Indian diaspora in the **US, Canada, and Australia** (block UK `GB` and EU-27 checkout during test to avoid Day-1 UK VAT). No native mobile apps on Day 1.

| Layer | What We Ship | Price |
|---|---|---|
| **1. Free Front Door (0 Ads)** | Auto-location & city Panchang (`/panchang/bay-area`, `/panchang/los-angeles`, `/panchang/new-york`, `/panchang/new-jersey`, `/panchang/dallas`, `/panchang/toronto`, `/panchang/sydney`) + 1-tap `1080×1350` WhatsApp PNG share card + 2027 festival pages highlighting **US local date vs. India IST date split** | \$0 |
| **2. Core Subscription (`/daily`)** | **Family Daily Timing**: up to **5 family profiles** side-by-side (`GREEN` / `AMBER` / `RED` badge, Golden & Avoid local hours via Tarabala/Chandrabala/Hora/Rahu Kaal, 2.5-day Chandrashtama warning, tracked `"Why is today Amber?"` 2-sentence cached AI explainer, morning Resend email brief, family lunar birthday/tithi list). Full `.ics` & WhatsApp delivery wait for v2. | **\$19 Founding Member** 1st year, renews **\$29/yr** *(charged upfront with 30-day refund guarantee — NO 7-day delayed trial)* |
| **3. One-Time Upsell (`/manglik`)** | Free instant Manglik + classical cancellation check (honest verdict + optional partner comparison) → **~6-page cited Second Opinion PDF** (classical cancellation rules, D9 Navamsha dignity, active Dasha context, calm plain-English family brief) | **\$15 or \$19** *(env-configurable)* |

**Explicit Kill List (DO NOT BUILD):**
- No \$29 generic AI Janma Patrika PDF as the core product.
- No ads-only Panchang (AdSense US page RPM is roughly **\$1–4.50 per 1,000 views**; display ads leak buyers to Astrotalk/AstroSage and ruin the fast, uncluttered UI hook).
- No Western tarot/sidereal tabs, standalone wedding muhurat/baby-naming verticals, vague AI daily chat, gemstones/remedies/puja upsells, per-minute meters, or Day-1 mobile apps.

---

## 2. Evidence Base & Red-Team Amendments (Dec 16, 2026)

### 2.1 Google Trends (5-Year Weekly US/CA/UK/AU Data, Cleaned for 2025–26 Anomalies)
- **`panchang` / `tithi today` dominate demand:** `panchang` is **25×–100× larger** than every other Vedic wedge (+18–25% secular growth), with explicit diaspora city queries (`panchang toronto` ranks #2–3 in Canada). `tithi today` grew **+51%** in the US (Q4'22 → Q4'26) and works universally across North & South India.
- **`vedic astrology` vs `kundli`:** US users search `vedic astrology` **4× more** than `kundli` (CA/AU search both); Western `tarot` and `birth chart` declined -10% to -28% across all 4 geos while `vedic astrology` climbed +27% to +73% (Q4'22 → Q4'26).
- **Marriage/dosha demand clusters around `manglik`:** Cleaned US `manglik` is **3.7× larger** than `kundli matching` (`how to check manglik`, `manglik meaning` = Breakout). Exact-match `vivah muhurat` and `nakshatra baby names` are near zero in diaspora Trends.
- **Data hygiene notes:** Trends had a mid-2025–H1 2026 small-term scaling anomaly and a Nov 20, 2026 *Manglik* Hindi web-series spike — conclusions above use cleaned pre-anomaly + same-season Q4 comparisons.

### 2.2 Competitive Reality & Review Mining (20,643 Google Play Reviews + Store Data)
- **Drik Panchang:** ~10.8M–12.7M web visits/mo, 4.8M Android installs (4.84★), ₹199/yr India iOS ad-free (US \$7.99/yr unconfirmed by reviewer). Uses clunky `?geoname-id=` URLs with **no clean `/panchang/bay-area` metro hub**, and already shows raw Tarabalam/Chandrabalam for 1 person free.
- **`panchang.com`:** Live Dec 2026 — free, ad-free, slot-by-slot US city pages (`/new-york-city/...`, `/los-angeles/...`) with Chandrashtama & Tarabala.
- **align27 & Cosmic Insights (GMan Labs):** `align27` charges **\$79.99/yr** / \$9.99/mo (~306K Android installs, 4.7★ across 2,893 US iOS ratings), added AI astrologer *Nila* in Oct 2026, ran a lifetime deal in Dec 2026. Combined with Cosmic Insights (~361K Android installs), iOS revenue estimates imply **~\$15–30K/mo total** *(derived estimate)* — proving timing demand is real **and** bounded to a lifestyle ceiling.
- **`astroshri.in/tithisync`:** Already offers ₹49/yr family Tithi WhatsApp reminders in India.
- **Play Store pain points:** Daily guidance shows up in 17–21% of Co-Star/CHANI/Sanctuary reviews; users downvote generic/repetitive AI readings (Pattern 70👍, Co-Star 29👍); daily "what color to wear" was weak (~9 mentions).
- **Our True Differentiator:** Neither Drik nor `panchang.com` gives a **calm 5-person Family Daily Timing view in plain English** paired with **US-vs-India festival split clarity** and clean WhatsApp share cards.

### 2.3 Independent Red-Team Amendments Baked Into This Plan
1. **Fix Day-30/60 trial timing:** Charge upfront (**\$19 Founding Member** with explicit 30-day refund guarantee) rather than a delayed 7-day free trial so buyers are measured cleanly.
2. **Do not track email open rates:** Apple Mail auto-opens inflate open rates. Measure **brief click-throughs** back to `/daily`, tracked `"Why is today Amber?"` clicks (`daily_explain_click`), and Stripe payments.
3. **Whole-family differentiation:** Center `/daily` on up to **5 family profiles side-by-side** (not 1-person raw Tarabala).
4. **Block UK/EU checkout during beta:** UK VAT has **\$0 threshold** for non-UK digital sellers. Exclude `GB` and EU-27 at Stripe Checkout until traction justifies VAT registration.
5. **Stripe risk:** Describe the product accurately (*"Vedic calendar & cultural astrology app for entertainment/informational purposes"*), capture explicit refund/disclaimer checkbox consent before checkout, and keep PayPal link ready as backup.

---

## 3. 60-Day Organic Strategy, California/SF Costs & Decision Gates

- **Calendar Window (Dec 16, 2026 – Feb 14, 2027):** Packed with natural US-vs-India date split spikes:
  - **Vaikuntha Ekadashi:** Sat Dec 19 (Smartha US) / Sun Dec 20 (Vaishnava US & India)
  - **Makar Sankranti / Pongal:** Jan 14–15, 2027 *(biggest winter spike)*
  - **Pausha Putrada Ekadashi:** Jan 18 · **Pausha Purnima / Thaipusam:** Jan 21–22
  - **Shattila Ekadashi:** Feb 1 · **Mauni Amavasya:** Feb 6 · **Vasant Panchami:** Feb 11
- **Distribution Engine (`scripts/generate_media.py`):**
  - WhatsApp `1080×1350` PNG city & festival cards seeded in Bay Area / SoCal / NJ / Dallas / Toronto groups & Reddit (`r/hinduism`, `r/vedicastrology`).
  - **3–4 Shorts/Reels/TikToks per week** (`1080×1920` programmatic video via Playwright + FFmpeg + OpenAI TTS, rotating **4 distinct formats** — `date_split`, `weekly_brief`, `manglik_myth`, `vedic_explainer` — to avoid YouTube's July 2026 repetitive/inauthentic AI template penalties).
- **Cash Budget (60-Day Organic Test):** **≈ \$50–75 core** (`.com` domain ~\$12–20, Cloudflare Pages \$0 commercial-allowed, Render ~\$14.50/mo × 2, Resend free ≤100 emails/day, OpenAI TTS+LLM <\$10, NASA JPL DE440s \$0, ToS template \$0–10, Paid Ads \$0, CA LLC \$0).
- **San Francisco / California Admin *(general info, not formal legal advice — verify with CA CPA/attorney)*:**
  - **Skip CA LLC during test:** Forming a CA LLC — or even an out-of-state Wyoming LLC while operating from CA — triggers California's **\$800/yr FTB franchise tax** (`FTB.ca.gov`). Start as a sole proprietor with a separate checking account.
  - **When Stripe checkout goes live:** Register with the **SF Treasurer & Tax Collector** first (**\$55 + \$4 = \$59/yr** for \$0–\$100K gross receipts; \$0 Gross Receipts Tax under \$5M via Prop M; home-based businesses are excluded from SF First Year Free). If operating under a brand name without your legal surname, file an **SF County Clerk FBN** (**\$69 + \$11** publication proof + ~\$40–100 4-week newspaper notice). Verify W-2 employer IP policy (CA Labor Code § 2870).
- **Day-60 Gates:**
  - **Valid traffic gate:** ≥800 unique visitors + ≥100 free signups (if below, run \$300–500 Google Search test on `"manglik"` / `"panchang [city]"` or kill).
  - **Scale Daily / Project:** ≥15 paid buyers (or ≥8% paywall conversion or ≥10 Manglik PDFs at ≤5% refunds) **AND** Month-2 organic traffic > Month-1 → form CA LLC & build v2 (`.ics`, WhatsApp briefs).
  - **Kill:** ≥800 visitors and <0.5% pay (<4 buyers) after 1 Day-35 pitch/price tweak.

---

## 4. Naming & Domain Strategy (Env-Configurable Dummies Used for Now)

- **Build-Time Dummy Defaults:** Use `BRAND_NAME="VedicTimeDemo"`, `DOMAIN="demo.example.com"`, `MANGLIK_PRICE_USD=19`, `DAILY_FOUNDING_PRICE_USD=19`, and `LLM_PROVIDER="openai"` strictly via `.env` → `backend/config.py` and `VITE_*` → `frontend/src/config/brand.ts`. **Never hardcode these in source code** so changing to the final brand takes 1 env edit.
- **Blocked Names (Collisions Found Dec 16, 2026):** Do **not** use `Jyotish Vani` (3+ active brands), `TithiDay` (Nov 2026 Play app), `TithiSync` (`astroshri.in` trademark), `VedicClock` (MP govt clock), `VedicRhythm` (Indian oil brand), or `HoraCal` (Mac app).
- **Shortlisted Unregistered `.com` Picks (Verisign RDAP `404` on Dec 16, 2026):** `tithitime.com` (`TithiTime` — #1 pick), `tithical.com` (`TithiCal`), `familypanchang.com` (`FamilyPanchang`), `clearpanchang.com` (`ClearPanchang`), `udayacal.com` (`UdayaCal`), `samaywise.com` (`SamayWise`). Re-verify registrar + USPTO before buying.

---

## 5. Architecture, UI/UX, Security & Ephemeris Rules

1. **Mandatory Skills:** Invoke `web-app-development` before frontend work (Vanilla CSS only matching Warm Modern-Heritage HSL tokens from `index.css`; zero purple-on-dark, glowing borders, pulsing pills, gradient text headlines, grid backgrounds, bento bloat, or >2-level card nesting; single `<h1>`, `390px` mobile-first, unique element IDs).
2. **Pure Deterministic Astronomy (`backend/jyotish/`):**
   - Zero DB, HTTP, or LLM imports inside `jyotish/`.
   - **Production MUST run `EPHEMERIS_BACKEND=nasa` (public-domain JPL DE440s `de440s.bsp`).** Keep `swisseph` strictly out of `requirements.txt` and never import it unless `EPHEMERIS_BACKEND=swisseph` during local parity tests.
   - Attribution wording: *"Astronomical calculations use public-domain JPL DE440s ephemeris data; not affiliated with NASA."*
3. **Security Audit Fixes Over Starter Prototype:**
   - Remove unauthenticated `POST /api/llm/save-server-key`, `SettingsModal.tsx`, and `localStorage` BYOK LLM keys.
   - Replace wildcard `CORS *` + `allow_credentials=True` with explicit `CORS_ORIGINS` allowlist.
   - Replace unsigned `X-Session-Id` privileges with **HMAC-signed `HttpOnly`, `Secure` (prod), `SameSite=Lax` cookies** + hashed 15-min single-use email magic links.
   - Rate-limit `/api/places/search`, `/api/daily/explain`, `/api/auth/magic-link`, and `/api/billing/checkout`.
   - Verify Stripe webhooks on **raw request bytes**, enforce idempotency table `stripe_events`, resolve prices strictly server-side, require consent checkbox before checkout, and block `GB` + EU-27 countries.
   - Inject dynamic `<title>`, `<meta name="description">`, canonical URLs, and `og:image` (`/api/panchang/{city}/card.png`) in FastAPI HTML responses for SEO routes (`/panchang/*`, `/*/2027/*`) + `/robots.txt` + `/sitemap.xml`.

---

## 6. Local macOS Bootstrap Commands (After Copying `starter_code/`)

Once `starter_code/backend/` and `starter_code/frontend/` are placed into `/Users/gurpremsingh/.gemini/antigravity/scratch/vedic-pandit` (keeping your existing `.env`, `.gitignore`, and `.venv`):

```bash
# 1. Fetch public-domain NASA JPL DE440s ephemeris (~32 MB, 1849–2150)
.venv/bin/python -c "from skyfield.api import Loader; Loader('backend/data')('de440s.bsp')"

# 2. Build local SQLite FTS5 GeoNames index (places.db)
.venv/bin/python -m backend.geo.build_places_db
```
