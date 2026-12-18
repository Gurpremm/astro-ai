# Production Launch Runbook (60-Day Organic Validation)

This runbook lists every human action required to go live cleanly with **zero code edits**.

---

## 1. Swap Brand, Domain & Prices via Environment Variables (0 Code Changes)
Do not edit source code to set the real brand name, domain, or prices. Update these exact variables in Render (and `.env` locally):

- `BRAND_NAME` — Final brand name (replaces `VedicTimeDemo`)
- `DOMAIN` — Production domain (e.g., `example.com`)
- `APP_BASE_URL` — `https://<DOMAIN>`
- `SUPPORT_EMAIL` — `support@<DOMAIN>`
- `MANGLIK_PRICE_USD` — `15` or `19`
- `DAILY_FOUNDING_PRICE_USD` — `19`
- `DAILY_RENEWAL_PRICE_USD` — `29`
- `CORS_ORIGINS` — `https://<DOMAIN>,https://www.<DOMAIN>`

Keep `EPHEMERIS_BACKEND=nasa` (public-domain JPL DE440s; never enable AGPLv3 `swisseph` in production).

---

## 2. Cloudflare DNS & SSL Setup
1. Point apex `@` and `www` DNS CNAME records to your Render web service hostname (`*.onrender.com`) with **Proxied (Orange Cloud)** enabled.
2. Under **SSL/TLS → Overview**, set mode to **Full (strict)**.
3. Confirm **Network → IP Geolocation (`CF-IPCountry`)** is ON so `/api/billing/checkout` receives country headers automatically to enforce our **US / CA / AU** launch scope (blocking `GB` and EU-27 VAT jurisdictions).

---

## 3. Render Deployment (`render.yaml`) & Seed Data
1. Push repository to GitHub (if pushing from Mac using the provided bundle/zip, see instructions below).
2. In Render Dashboard → **New → Blueprint** → select your repository. Render reads `/render.yaml` and provisions:
   - PostgreSQL (`vedic-timing-db`)
   - Web Service (`vedic-timing-api`: downloads JPL `de440s.bsp`, builds Vite `frontend/dist`, runs `alembic -c backend/alembic.ini upgrade head`)
   - Hourly Cron (`vedic-daily-briefs`: runs `python -m backend.jobs.send_daily_briefs` every hour at `:15`)
3. **City Search Index (`places.db`):** Because `places.db` (~141 MB) is gitignored, either upload `places.db` to a persistent disk or run a one-time shell build if geo-search beyond the 7 flagship metros is enabled:
   `python -m backend.geo.build_places_db`

---

## 4. Stripe Live Mode Checklist
1. Create two Products in Stripe (or leave `STRIPE_PRICE_ID_*` blank to use dynamic server-side `price_data`):
   - **Founding Member Daily Pass**: `$19/year` recurring (Year 2 renewal `$29/year`)
   - **Manglik Second Opinion PDF**: `$15` or `$19` one-time payment
2. In Stripe Checkout **Tax & Billing Settings**, restrict allowed billing countries to **US, CA, AU**.
3. Create Webhook endpoint: `https://<DOMAIN>/api/billing/webhook`
   - Events to subscribe: `checkout.session.completed`, `charge.refunded`, `customer.subscription.deleted`.
4. Copy `sk_live_...` → `STRIPE_SECRET_KEY` and `whsec_...` → `STRIPE_WEBHOOK_SECRET`.
5. Keep 30-day no-questions refunds fast directly inside Stripe Dashboard.

---

## 5. Resend Email Setup (`brief@<DOMAIN>`)
1. Add your `<DOMAIN>` in Resend and publish the SPF, DKIM, and DMARC TXT/CNAME records in Cloudflare DNS.
2. Set `RESEND_API_KEY` and `RESEND_FROM_EMAIL="<BRAND_NAME> <brief@DOMAIN>"`.
3. Every daily brief includes 1-click HMAC unsubscribe and zero open-tracking pixels.

---

## 6. Legal & San Francisco City Registration Checklist
- **Prior to collecting live US payments:** File the **$59 San Francisco Treasurer Business Registration** online (DBA optional if trading under legal name + clear DBA).
- **Defer California LLC ($800/yr franchise tax)** until Day 60 passes validation criteria (e.g., paid revenue demand proven first).
- **Keep disclaimers visible:** Checkout requires unchecked consent confirming 30-day refunds, cultural/informational guidance disclaimer, and non-UK/EU eligibility.

---

## 7. Weeks 1–8 Organic Distribution Cadence
Generate fresh local content weekly with zero ad spend:
```bash
# 1. Bay Area / LA / NY / Toronto WhatsApp card + Reels pack
python scripts/generate_media.py --format all --city bay-area --year 2027 --out-dir media_output/week1
python scripts/generate_media.py --format date_split --city new-york --festival makar-sankranti --year 2027
python scripts/generate_media.py --format manglik_myth --city dallas
```
- **Monday / Wednesday / Friday:** Post 20–30s vertical MP4s (`date_split`, `weekly_brief`, `manglik_myth`, `vedic_explainer`) across YouTube Shorts, Instagram Reels, and TikTok using the generated `.txt` captions.
- **Sunday evening / Festival Eve:** Share `1080×1350` parchment WhatsApp PNG cards in diaspora family/community chats linking cleanly back to `/panchang/[city]`.
- **Day-60 Review:** Evaluate funnel telemetry (`analytics_events`: `card_share`, `sample_family_load`, `daily_explain_click`, `checkout_start`, `brief_click`) and Stripe paid conversions before investing in LLC formation or paid distribution.
