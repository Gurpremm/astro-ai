# Jyotish Vani — Interactive Vedic Pandit

An interactive **Vedic Pandit** web application that computes a complete, Drik Panchang-grade **Janma Patrika** locally using the Swiss Ephemeris (`pyswisseph`) and classical Parashari (*Brihat Parashara Hora Shastra*) formulas, paired with an evidence-backed streaming LLM Pandit in a calm, chat-first experience.

## Highlights

- **Everyday-User Chat-First UX**: Enter birth details once; Pandit Ji studies your complete Patrika behind the scenes and greets you with tailored starter questions — no chart-reading knowledge required.
- **Complete Janma Patrika Engine** (accessible anytime via **"View Full Patrika"**):
  - All 21 divisional charts (`D1`–`D60` Shodashvarga + Sripati `Bhav Chalit`) with **North Indian (Diamond)** & **South Indian (Square)** SVG charts
  - Detailed **Graha** & **Bhava** tables (Nakshatra, Pada, KP Sub-lord, Dignities, Panchadha Maitri, Retrograde, Combustion, Vargottama, Parashari Drishti)
  - **11 Upagrahas** (Gulika, Mandi, Kala, Mrityu, Ardha Prahara, Yama Ghantaka, Dhuma, Vyatipata, Parivesha, Indra Chapa, Upaketu)
  - **Birth Panchangam** (Vara, Tithi, Paksha, Nakshatra, Nitya Yoga, Karana, Sunrise/Sunset)
  - **120-Year Vimshottari Dasha** (Mahadasha → Antardasha → Pratyantardasha)
  - **Ashtakavarga** (Bhinna & Sarva = 337 bindus), **Shadbala**, **Bhavabala**
  - **Parashari Yogas & Doshas** (with classical cancellation rules) + live **Shani Sade Sati / Dhaiya** & **Gochara Transits**
- **Granular Indian + Global Birthplace Search**: Local SQLite FTS5 index built from GeoNames (`558k+` Indian cities, towns, tehsils & villages + global cities) with live OpenStreetMap Nominatim fallback and historical IANA DST resolution.
- **Multi-Provider Streaming LLM**: Supports **Google Gemini**, **OpenAI**, **Anthropic Claude**, and **OpenAI-compatible / Ollama** endpoints via `.env` or the in-app Settings drawer.

## Quick Start

```bash
# 1. Backend setup
cd /home/antigravity/vedic-pandit
cp .env.example .env  # Add GEMINI_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY (optional — can also add in UI)
./backend/.venv/bin/python -m backend.geo.build_places_db

# 2. Build frontend (or run Vite dev server)
npm --prefix frontend run build

# 3. Run unified app on port 8000
./backend/.venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

## Running Tests

```bash
./backend/.venv/bin/pytest -v backend/tests
```
