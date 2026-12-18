"""Flagship Indian diaspora metro city registry & slug/alias resolver."""

from __future__ import annotations

from typing import Any

FLAGSHIP_CITIES: list[dict[str, Any]] = [
    {
        "slug": "bay-area",
        "name": "Bay Area, CA",
        "short_name": "Bay Area",
        "lat": 37.3688,
        "lon": -122.0363,
        "timezone": "America/Los_Angeles",
        "country": "US",
        "region_label": "California (PT)",
        "aliases": ["san-francisco", "sunnyvale", "fremont", "san-jose", "sf", "silicon-valley"],
        "is_reference": False,
    },
    {
        "slug": "los-angeles",
        "name": "Los Angeles, CA",
        "short_name": "Los Angeles",
        "lat": 34.0522,
        "lon": -118.2437,
        "timezone": "America/Los_Angeles",
        "country": "US",
        "region_label": "Southern California (PT)",
        "aliases": ["la", "socal", "irvine", "artesia", "cerritos"],
        "is_reference": False,
    },
    {
        "slug": "new-york",
        "name": "New York, NY",
        "short_name": "New York",
        "lat": 40.7128,
        "lon": -74.0060,
        "timezone": "America/New_York",
        "country": "US",
        "region_label": "New York Metro (ET)",
        "aliases": ["nyc", "new-york-city", "manhattan", "queens", "flushing"],
        "is_reference": False,
    },
    {
        "slug": "new-jersey",
        "name": "Edison / Central NJ",
        "short_name": "New Jersey",
        "lat": 40.5187,
        "lon": -74.4121,
        "timezone": "America/New_York",
        "country": "US",
        "region_label": "Central New Jersey (ET)",
        "aliases": ["edison", "nj", "iselin", "jersey-city", "princeton"],
        "is_reference": False,
    },
    {
        "slug": "dallas",
        "name": "Dallas–Fort Worth, TX",
        "short_name": "Dallas",
        "lat": 33.1507,
        "lon": -96.8236,
        "timezone": "America/Chicago",
        "country": "US",
        "region_label": "North Texas (CT)",
        "aliases": ["frisco", "plano", "dfw", "irving", "texas"],
        "is_reference": False,
    },
    {
        "slug": "toronto",
        "name": "Toronto, ON",
        "short_name": "Toronto",
        "lat": 43.6532,
        "lon": -79.3832,
        "timezone": "America/Toronto",
        "country": "CA",
        "region_label": "Greater Toronto Area (ET)",
        "aliases": ["brampton", "mississauga", "gta", "markham"],
        "is_reference": False,
    },
    {
        "slug": "sydney",
        "name": "Sydney, NSW",
        "short_name": "Sydney",
        "lat": -33.8688,
        "lon": 151.2093,
        "timezone": "Australia/Sydney",
        "country": "AU",
        "region_label": "New South Wales (AET)",
        "aliases": ["parramatta", "nsw"],
        "is_reference": False,
    },
    {
        "slug": "new-delhi",
        "name": "New Delhi, India",
        "short_name": "New Delhi",
        "lat": 28.6139,
        "lon": 77.2090,
        "timezone": "Asia/Kolkata",
        "country": "IN",
        "region_label": "India Standard Time (IST)",
        "aliases": ["delhi", "india", "ist"],
        "is_reference": True,
    },
]

_CITY_LOOKUP: dict[str, dict[str, Any]] = {}
for _city in FLAGSHIP_CITIES:
    _CITY_LOOKUP[_city["slug"].lower()] = _city
    for _alias in _city.get("aliases", []):
        _CITY_LOOKUP[_alias.lower()] = _city


def get_city_by_slug(slug: str) -> dict[str, Any] | None:
    """Resolve a canonical diaspora metro or alias slug (case-insensitive)."""
    key = (slug or "").strip().lower().replace("_", "-").replace(" ", "-")
    hit = _CITY_LOOKUP.get(key)
    return dict(hit) if hit else None


def list_flagship_cities(include_reference: bool = False) -> list[dict[str, Any]]:
    """Return flagship cities (excluding India reference city unless requested)."""
    return [
        dict(c)
        for c in FLAGSHIP_CITIES
        if include_reference or not c.get("is_reference", False)
    ]
