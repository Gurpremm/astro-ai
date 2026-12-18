# Cloudflare Setup & Frontend Deployment Options

## Option A — Recommended for Launch (Cloudflare DNS/CDN in front of Render Web Service)
Serving `frontend/dist` directly from FastAPI (`backend/main.py`) while proxying your domain through **Cloudflare DNS** is the recommended Week-1 architecture because:
1. FastAPI's `serve_spa` injects route-specific `<title>`, `<meta name="description">`, `og:image` (`/api/panchang/{city}/card.png`), and JSON-LD directly into HTML for Googlebot and WhatsApp link previews.
2. Auth session cookies remain strictly same-origin (`HttpOnly; SameSite=Lax`) without cross-domain proxy complexity.
3. Cloudflare passes `CF-IPCountry` automatically to `/api/billing/checkout` for US/CA/AU enforcement.

## Option B — Standalone Cloudflare Pages Build Settings (if splitting static edge later)
- **Root directory:** `frontend`
- **Build command:** `npm ci && npm run build`
- **Build output directory:** `dist`
- **SPA routing:** handled via `frontend/public/_redirects` (`/* /index.html 200`)
- **Required Build Environment Variables (`VITE_*`):**
  - `VITE_BRAND_NAME`
  - `VITE_DOMAIN`
  - `VITE_SUPPORT_EMAIL`
  - `VITE_MANGLIK_PRICE_USD`
  - `VITE_DAILY_FOUNDING_PRICE_USD`
  - `VITE_DAILY_RENEWAL_PRICE_USD`
- **API Proxy:** Add a Cloudflare Pages Function (`functions/api/[[path]].ts`) or Worker route forwarding `/api/*` to your Render backend URL so cookies remain first-party.
