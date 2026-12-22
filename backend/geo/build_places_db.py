"""Build a fast local SQLite FTS5 places index with granular Indian towns/villages + global cities.

Downloads GeoNames IN.zip (all Indian populated places: cities, towns, tehsils, villages),
cities5000.zip (global cities), admin1CodesASCII.txt (states), admin2Codes.txt (districts),
and countryInfo.txt. Falls back cleanly to a curated built-in seed if offline.
"""

from __future__ import annotations

import io
import os
import sqlite3
import sys
import zipfile
from pathlib import Path
from typing import Iterable

import httpx

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PLACES_DB_PATH = DATA_DIR / "places.db"

GEONAMES_BASE = "https://download.geonames.org/export/dump"

# Built-in fallback seed (used only if GeoNames download fails)
FALLBACK_SEED = [
    ("New Delhi", "New Delhi", "Delhi", "India", "IN", 28.6139, 77.2090, "Asia/Kolkata", 16787941),
    ("Mumbai", "Mumbai Suburban", "Maharashtra", "India", "IN", 19.0760, 72.8777, "Asia/Kolkata", 12442373),
    ("Bengaluru", "Bengaluru Urban", "Karnataka", "India", "IN", 12.9716, 77.5946, "Asia/Kolkata", 8443675),
    ("Hyderabad", "Hyderabad", "Telangana", "India", "IN", 17.3850, 78.4867, "Asia/Kolkata", 6809970),
    ("Chennai", "Chennai", "Tamil Nadu", "India", "IN", 13.0827, 80.2707, "Asia/Kolkata", 4646732),
    ("Kolkata", "Kolkata", "West Bengal", "India", "IN", 22.5726, 88.3639, "Asia/Kolkata", 4496694),
    ("Pune", "Pune", "Maharashtra", "India", "IN", 18.5204, 73.8567, "Asia/Kolkata", 3124458),
    ("Ahmedabad", "Ahmedabad", "Gujarat", "India", "IN", 23.0225, 72.5714, "Asia/Kolkata", 5570585),
    ("Jaipur", "Jaipur", "Rajasthan", "India", "IN", 26.9124, 75.7873, "Asia/Kolkata", 3046163),
    ("Lucknow", "Lucknow", "Uttar Pradesh", "India", "IN", 26.8467, 80.9462, "Asia/Kolkata", 2817105),
    ("Varanasi", "Varanasi", "Uttar Pradesh", "India", "IN", 25.3176, 82.9739, "Asia/Kolkata", 1198491),
    ("Ujjain", "Ujjain", "Madhya Pradesh", "India", "IN", 23.1765, 75.7885, "Asia/Kolkata", 515215),
    ("Kumbakonam", "Thanjavur", "Tamil Nadu", "India", "IN", 10.9601, 79.3845, "Asia/Kolkata", 140156),
    ("Sikar", "Sikar", "Rajasthan", "India", "IN", 27.6094, 75.1398, "Asia/Kolkata", 244497),
    ("Deoghar", "Deoghar", "Jharkhand", "India", "IN", 24.4823, 86.6961, "Asia/Kolkata", 203123),
    ("Almora", "Almora", "Uttarakhand", "India", "IN", 29.5892, 79.6467, "Asia/Kolkata", 35513),
    ("Rampur", "Rampur", "Uttar Pradesh", "India", "IN", 28.8030, 79.0250, "Asia/Kolkata", 325313),
    ("Mathura", "Mathura", "Uttar Pradesh", "India", "IN", 27.4924, 77.6737, "Asia/Kolkata", 349909),
    ("Haridwar", "Haridwar", "Uttarakhand", "India", "IN", 29.9457, 78.1642, "Asia/Kolkata", 228832),
    ("Rishikesh", "Dehradun", "Uttarakhand", "India", "IN", 30.0869, 78.2676, "Asia/Kolkata", 102138),
    ("Ayodhya", "Ayodhya", "Uttar Pradesh", "India", "IN", 26.7922, 82.1998, "Asia/Kolkata", 55890),
    ("Bhubaneswar", "Khordha", "Odisha", "India", "IN", 20.2961, 85.8245, "Asia/Kolkata", 885363),
    ("Kochi", "Ernakulam", "Kerala", "India", "IN", 9.9312, 76.2673, "Asia/Kolkata", 602046),
    ("Guwahati", "Kamrup Metropolitan", "Assam", "India", "IN", 26.1445, 91.7362, "Asia/Kolkata", 957352),
    ("Chandigarh", "Chandigarh", "Chandigarh", "India", "IN", 30.7333, 76.7794, "Asia/Kolkata", 960787),
    ("Patna", "Patna", "Bihar", "India", "IN", 25.5941, 85.1376, "Asia/Kolkata", 1684222),
    ("Indore", "Indore", "Madhya Pradesh", "India", "IN", 22.7196, 75.8577, "Asia/Kolkata", 1994397),
    ("Bhopal", "Bhopal", "Madhya Pradesh", "India", "IN", 23.2599, 77.4126, "Asia/Kolkata", 1798218),
    ("Surat", "Surat", "Gujarat", "India", "IN", 21.1702, 72.8311, "Asia/Kolkata", 4467797),
    ("Nagpur", "Nagpur", "Maharashtra", "India", "IN", 21.1458, 79.0882, "Asia/Kolkata", 2405665),
    ("Mysuru", "Mysuru", "Karnataka", "India", "IN", 12.2958, 76.6394, "Asia/Kolkata", 887446),
    ("Coimbatore", "Coimbatore", "Tamil Nadu", "India", "IN", 11.0168, 76.9558, "Asia/Kolkata", 1050721),
    ("Madurai", "Madurai", "Tamil Nadu", "India", "IN", 9.9252, 78.1198, "Asia/Kolkata", 1017865),
    ("London", "Greater London", "England", "United Kingdom", "GB", 51.5074, -0.1278, "Europe/London", 8961989),
    ("New York", "New York", "New York", "United States", "US", 40.7128, -74.0060, "America/New_York", 8804190),
    ("San Francisco", "San Francisco", "California", "United States", "US", 37.7749, -122.4194, "America/Los_Angeles", 873965),
    ("Toronto", "Toronto", "Ontario", "Canada", "CA", 43.6532, -79.3832, "America/Toronto", 2794356),
    ("Singapore", "Central Singapore", "Singapore", "Singapore", "SG", 1.3521, 103.8198, "Asia/Singapore", 5686000),
    ("Dubai", "Dubai", "Dubai", "United Arab Emirates", "AE", 25.2048, 55.2708, "Asia/Dubai", 3331420),
    ("Sydney", "Sydney", "New South Wales", "Australia", "AU", -33.8688, 151.2093, "Australia/Sydney", 5312163),
]


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        PRAGMA journal_mode = WAL;
        PRAGMA synchronous = OFF;
        DROP TABLE IF EXISTS places_fts;
        DROP TABLE IF EXISTS places;

        CREATE TABLE places (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            geoname_id INTEGER,
            name TEXT NOT NULL,
            ascii_name TEXT NOT NULL,
            alt_names TEXT DEFAULT '',
            district TEXT DEFAULT '',
            state TEXT DEFAULT '',
            country TEXT NOT NULL,
            country_code TEXT NOT NULL,
            display_name TEXT NOT NULL,
            lat REAL NOT NULL,
            lon REAL NOT NULL,
            timezone TEXT NOT NULL,
            population INTEGER DEFAULT 0,
            is_india INTEGER DEFAULT 0
        );

        CREATE INDEX idx_places_name ON places(ascii_name COLLATE NOCASE);
        CREATE INDEX idx_places_india_pop ON places(is_india DESC, population DESC);

        CREATE VIRTUAL TABLE places_fts USING fts5(
            name,
            ascii_name,
            alt_names,
            district,
            state,
            country,
            content='places',
            content_rowid='id',
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )


def _format_display(name: str, district: str, state: str, country: str) -> str:
    parts = [name]
    if district and district.lower() != name.lower() and district.lower() != state.lower():
        parts.append(district)
    if state and state.lower() != name.lower():
        parts.append(state)
    parts.append(country)
    return ", ".join(parts)


def _download_text(client: httpx.Client, url: str) -> str:
    resp = client.get(url, follow_redirects=True)
    resp.raise_for_status()
    return resp.text


def _download_zip_member(client: httpx.Client, url: str, member_name: str) -> Iterable[str]:
    resp = client.get(url, follow_redirects=True)
    resp.raise_for_status()
    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    with zf.open(member_name) as f:
        for raw_line in f:
            yield raw_line.decode("utf-8", errors="replace")


def build_places_database(db_path: Path = PLACES_DB_PATH, force: bool = False) -> int:
    """Download GeoNames India + global cities and build the SQLite FTS5 index."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists() and not force:
        conn = sqlite3.connect(db_path)
        try:
            count = conn.execute("SELECT COUNT(*) FROM places").fetchone()[0]
            if count > 1000:
                print(f"[places.db] Already built with {count:,} places.")
                return count
        except sqlite3.Error:
            pass
        finally:
            conn.close()

    tmp_path = db_path.with_suffix(".db.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    conn = sqlite3.connect(tmp_path)
    _init_schema(conn)

    inserted = 0
    try:
        print("[places.db] Downloading GeoNames reference tables (IN.zip + cities5000.zip)...")
        with httpx.Client(timeout=90.0) as client:
            # 1. Country names
            countries: dict[str, str] = {}
            for line in _download_text(client, f"{GEONAMES_BASE}/countryInfo.txt").splitlines():
                if not line or line.startswith("#"):
                    continue
                cols = line.split("\t")
                if len(cols) >= 5:
                    countries[cols[0]] = cols[4]

            # 2. Admin1 (States)
            admin1: dict[str, str] = {}
            for line in _download_text(client, f"{GEONAMES_BASE}/admin1CodesASCII.txt").splitlines():
                cols = line.split("\t")
                if len(cols) >= 2:
                    admin1[cols[0]] = cols[1]

            # 3. Admin2 (Districts — crucial for granular Indian disambiguation)
            admin2: dict[str, str] = {}
            for line in _download_text(client, f"{GEONAMES_BASE}/admin2Codes.txt").splitlines():
                cols = line.split("\t")
                if len(cols) >= 2:
                    admin2[cols[0]] = cols[1]

            seen_geoids: set[int] = set()
            batch: list[tuple] = []

            def flush_batch() -> None:
                nonlocal inserted
                if not batch:
                    return
                conn.executemany(
                    """
                    INSERT INTO places (
                        geoname_id, name, ascii_name, alt_names, district, state,
                        country, country_code, display_name, lat, lon, timezone, population, is_india
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    batch,
                )
                inserted += len(batch)
                batch.clear()

            # 4. Full India populated places (IN.zip -> IN.txt, feature_class == 'P')
            print("[places.db] Indexing granular Indian places (cities, towns, tehsils, villages)...")
            for line in _download_zip_member(client, f"{GEONAMES_BASE}/IN.zip", "IN.txt"):
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 18:
                    continue
                if cols[6] != "P":  # Populated place (city, town, village, locality)
                    continue
                geoid = int(cols[0])
                if geoid in seen_geoids:
                    continue
                seen_geoids.add(geoid)

                name = cols[1].strip()
                ascii_name = cols[2].strip() or name
                # Keep top alternate names concise for fast FTS5
                alts = ",".join(cols[3].split(",")[:6]) if cols[3] else ""
                lat = float(cols[4])
                lon = float(cols[5])
                cc = cols[8]
                a1_key = f"{cc}.{cols[10]}" if cols[10] else ""
                a2_key = f"{cc}.{cols[10]}.{cols[11]}" if (cols[10] and cols[11]) else ""
                state = admin1.get(a1_key, "")
                district = admin2.get(a2_key, "")
                pop = int(cols[14]) if cols[14].isdigit() else 0
                tz = cols[17] or "Asia/Kolkata"
                display = _format_display(name, district, state, "India")

                batch.append((geoid, name, ascii_name, alts, district, state, "India", "IN", display, lat, lon, tz, pop, 1))
                if len(batch) >= 5000:
                    flush_batch()

            flush_batch()
            india_count = inserted
            print(f"[places.db] Indexed {india_count:,} Indian populated places.")

            # 5. Global cities (cities5000.zip -> cities5000.txt) excluding already-indexed India IDs
            print("[places.db] Indexing global cities (cities5000)...")
            for line in _download_zip_member(client, f"{GEONAMES_BASE}/cities5000.zip", "cities5000.txt"):
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 18:
                    continue
                geoid = int(cols[0])
                if geoid in seen_geoids:
                    continue
                seen_geoids.add(geoid)

                name = cols[1].strip()
                ascii_name = cols[2].strip() or name
                alts = ",".join(cols[3].split(",")[:4]) if cols[3] else ""
                lat = float(cols[4])
                lon = float(cols[5])
                cc = cols[8]
                country = countries.get(cc, cc)
                a1_key = f"{cc}.{cols[10]}" if cols[10] else ""
                a2_key = f"{cc}.{cols[10]}.{cols[11]}" if (cols[10] and cols[11]) else ""
                state = admin1.get(a1_key, "")
                district = admin2.get(a2_key, "")
                pop = int(cols[14]) if cols[14].isdigit() else 0
                tz = cols[17] or "UTC"
                display = _format_display(name, district, state, country)
                is_in = 1 if cc == "IN" else 0

                batch.append((geoid, name, ascii_name, alts, district, state, country, cc, display, lat, lon, tz, pop, is_in))
                if len(batch) >= 5000:
                    flush_batch()

            flush_batch()
            print(f"[places.db] Total indexed places: {inserted:,}. Building FTS5 index...")

    except Exception as exc:
        print(f"[places.db] GeoNames download failed ({exc}); seeding fallback built-in cities.")
        for name, district, state, country, cc, lat, lon, tz, pop in FALLBACK_SEED:
            display = _format_display(name, district, state, country)
            conn.execute(
                """
                INSERT INTO places (
                    geoname_id, name, ascii_name, alt_names, district, state,
                    country, country_code, display_name, lat, lon, timezone, population, is_india
                ) VALUES (0, ?, ?, '', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (name, name, district, state, country, cc, display, lat, lon, tz, pop, 1 if cc == "IN" else 0),
            )
            inserted += 1

    conn.execute("INSERT INTO places_fts(places_fts) VALUES('rebuild')")
    conn.commit()
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        conn.execute("PRAGMA journal_mode = DELETE;")
    except sqlite3.Error:
        pass
    conn.close()

    os.replace(tmp_path, db_path)
    print(f"[places.db] Ready at {db_path} ({inserted:,} places).")
    return inserted


if __name__ == "__main__":
    force_flag = "--force" in sys.argv
    build_places_database(force=force_flag)
