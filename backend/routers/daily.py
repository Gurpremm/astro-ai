"""Family Daily Timing (1-5 profiles), sample demo, persisted family charts & cached AI explainer."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from timezonefinder import TimezoneFinder

from backend.config import get_settings
from backend.db import FamilyProfile, User, get_db
from backend.geo.cities import get_city_by_slug
from backend.geo.resolver import resolve_birth_datetime
from backend.jyotish.daily_timing import compute_family_daily_timing, extract_natal_timing_profile
from backend.routers.panchang import _cached_compute_day_panchang
from backend.services.auth_service import get_optional_user, require_user
from backend.services.llm_service import explain_daily_timing
from backend.services.rate_limit import require_rate_limit

router = APIRouter(prefix="/api/daily", tags=["daily"])
_TF = TimezoneFinder()

FREE_PROFILE_LIMIT = 1
FOUNDING_PROFILE_LIMIT = 5


def _raise_founding_required(message: str) -> None:
    raise HTTPException(
        status_code=403,
        detail={"code": "FOUNDING_REQUIRED", "message": message},
    )

SAMPLE_FAMILY_PROFILES = [
    {
        "id": "sample-aarav",
        "name": "Aarav (Self)",
        "relationship_label": "Self",
        "birth_date": "1991-04-18",
        "birth_time": "07:45",
        "place_name": "Hyderabad, India",
        "lat": 17.3850,
        "lon": 78.4867,
        "timezone": "Asia/Kolkata",
    },
    {
        "id": "sample-priya",
        "name": "Priya (Partner)",
        "relationship_label": "Partner",
        "birth_date": "1993-09-22",
        "birth_time": "16:15",
        "place_name": "Bengaluru, India",
        "lat": 12.9716,
        "lon": 77.5946,
        "timezone": "Asia/Kolkata",
    },
    {
        "id": "sample-kiran",
        "name": "Kiran (Mom)",
        "relationship_label": "Mother",
        "birth_date": "1964-11-11",
        "birth_time": "05:50",
        "place_name": "Chandigarh, India",
        "lat": 30.7333,
        "lon": 76.7794,
        "timezone": "Asia/Kolkata",
    },
    {
        "id": "sample-rohan",
        "name": "Rohan (Son)",
        "relationship_label": "Child",
        "birth_date": "2020-02-08",
        "birth_time": "10:20",
        "place_name": "Sunnyvale, CA, USA",
        "lat": 37.3688,
        "lon": -122.0363,
        "timezone": "America/Los_Angeles",
    },
]
_SAMPLE_BY_ID = {p["id"]: p for p in SAMPLE_FAMILY_PROFILES}


class FamilyMemberInput(BaseModel):
    id: str = Field(default="", max_length=64)
    name: str = Field(..., min_length=1, max_length=120)
    relationship_label: str = Field(default="Family", max_length=64)
    birth_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    birth_time: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    place_name: str = Field(default="Unknown", max_length=256)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    timezone: str | None = Field(default=None, max_length=64)
    ayanamsha: str = Field(default="lahiri", pattern="^(lahiri|kp|raman)$")
    natal_moon_rashi: int | None = Field(default=None, ge=0, le=11)
    natal_nakshatra_index: int | None = Field(default=None, ge=0, le=26)
    birth_tithi_number: int | None = Field(default=None, ge=1, le=15)
    birth_paksha: str | None = Field(default=None, pattern="^(Shukla|Krishna)$")
    birth_lunar_month: str | None = Field(default=None, max_length=32)


class FamilyTimingRequest(BaseModel):
    city_slug: str = Field(default="bay-area", max_length=64)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    timezone: str | None = Field(default=None, max_length=64)
    city_label: str = Field(default="", max_length=120)
    date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    members: list[FamilyMemberInput] = Field(..., min_length=1, max_length=5)


class SaveFamilyProfileRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    relationship_label: str = Field(default="Family", max_length=64)
    birth_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    birth_time: str = Field(..., pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    place_name: str = Field(..., min_length=1, max_length=256)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    timezone: str | None = Field(default=None, max_length=64)
    ayanamsha: str = Field(default="lahiri", pattern="^(lahiri|kp|raman)$")

    @field_validator("name", "place_name", "relationship_label")
    @classmethod
    def _strip_non_empty(cls, v: str, info) -> str:
        clean = (v or "").strip()
        if info.field_name in ("name", "place_name") and not clean:
            raise ValueError(f"{info.field_name} cannot be blank.")
        return clean or "Family"


class DailyExplainRequest(BaseModel):
    facts: dict[str, Any]
    default_explanation: str = Field(..., min_length=4, max_length=600)
    language: str = Field(default="english", pattern="^(english|hindi|punjabi)$")


def _resolve_city_target(
    city_slug: str | None,
    lat: float | None,
    lon: float | None,
    timezone: str | None,
    city_label: str,
    date_str: str | None,
) -> tuple[str, float, float, str, str]:
    if lat is not None and lon is not None:
        tz_name = (timezone or "").strip() or _TF.timezone_at(lat=lat, lng=lon) or "UTC"
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            raise HTTPException(status_code=422, detail="Invalid IANA timezone identifier.")
        resolved_label = city_label.strip() or f"{lat:.2f}, {lon:.2f}"
    else:
        city_obj = get_city_by_slug(city_slug or "bay-area")
        if not city_obj:
            raise HTTPException(status_code=404, detail=f"Unknown city slug: {city_slug}")
        lat = city_obj["lat"]
        lon = city_obj["lon"]
        tz_name = city_obj["timezone"]
        tz = ZoneInfo(tz_name)
        resolved_label = city_label.strip() or city_obj["name"]

    target_date = date_str or datetime.now(tz).date().isoformat()
    return target_date, lat, lon, tz_name, resolved_label


def _normalize_member_for_engine(m: FamilyMemberInput, idx: int) -> dict[str, Any]:
    if m.natal_moon_rashi is not None and m.natal_nakshatra_index is not None:
        return {
            "id": m.id or f"member-{idx}",
            "name": m.name.strip(),
            "natal_moon_rashi": m.natal_moon_rashi,
            "natal_nakshatra_index": m.natal_nakshatra_index,
            "birth_tithi_number": m.birth_tithi_number,
            "birth_paksha": m.birth_paksha,
            "birth_lunar_month": m.birth_lunar_month,
        }

    if not m.birth_date or not m.birth_time:
        raise HTTPException(
            status_code=422,
            detail=f"Member '{m.name}' requires either birth_date+birth_time or precomputed natal fields.",
        )

    tz_name = (m.timezone or "").strip()
    if not tz_name and m.lat is not None and m.lon is not None:
        tz_name = _TF.timezone_at(lat=m.lat, lng=m.lon) or "UTC"
    if not tz_name:
        tz_name = "Asia/Kolkata"
    try:
        dt_local, resolved_tz = resolve_birth_datetime(
            m.birth_date, m.birth_time, m.lat or 28.6139, m.lon or 77.2090, tz_name=tz_name
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid birth date/time for '{m.name}': {exc}")

    return {
        "id": m.id or f"member-{idx}",
        "name": m.name.strip(),
        "birth_date": m.birth_date,
        "birth_time": dt_local.strftime("%H:%M:%S"),
        "timezone": resolved_tz,
        "ayanamsha": m.ayanamsha,
    }


def _serialize_saved_profile(fp: FamilyProfile) -> dict[str, Any]:
    return {
        "id": fp.id,
        "name": fp.name,
        "relationship_label": fp.relationship_label,
        "birth_date": fp.birth_date,
        "birth_time": fp.birth_time,
        "place_name": fp.place_name,
        "lat": fp.lat,
        "lon": fp.lon,
        "timezone": fp.timezone,
        "ayanamsha": fp.ayanamsha,
        "natal_moon_rashi": fp.natal_moon_rashi,
        "natal_nakshatra_index": fp.natal_nakshatra_index,
        "birth_tithi_number": fp.birth_tithi_number,
        "birth_paksha": fp.birth_paksha,
        "birth_lunar_month": fp.birth_lunar_month,
    }


@router.get("/sample")
def api_daily_sample(
    city: str = Query(default="bay-area"),
    date: str | None = Query(default=None),
) -> dict[str, Any]:
    target_date, lat, lon, tz_name, label = _resolve_city_target(city, None, None, None, "", date)
    settings = get_settings()
    day_panchang = _cached_compute_day_panchang(
        target_date, round(lat, 3), round(lon, 3), tz_name, label, "lahiri", settings.ephemeris_backend
    )
    timing = compute_family_daily_timing(
        members=SAMPLE_FAMILY_PROFILES,
        date_str=target_date,
        lat=lat,
        lon=lon,
        tz_name=tz_name,
        city_label=label,
        backend=settings.ephemeris_backend,
        day_panchang=day_panchang,
    )
    return {"sample_profiles": SAMPLE_FAMILY_PROFILES, "timing": timing}


@router.post("/family")
def api_daily_family(
    req: FamilyTimingRequest,
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    is_founding = bool(user and user.founding_member_active)
    # Prevent timezone spoofing (e.g. Pacific/Kiritimati on US coords) for non-Founding callers
    req_tz = req.timezone
    if not is_founding and req.lat is not None and req.lon is not None:
        req_tz = _TF.timezone_at(lat=req.lat, lng=req.lon) or "UTC"
    target_date, lat, lon, tz_name, label = _resolve_city_target(
        req.city_slug, req.lat, req.lon, req_tz, req.city_label, req.date
    )
    all_sample = bool(req.members) and all(m.id in _SAMPLE_BY_ID for m in req.members)
    city_today = datetime.now(ZoneInfo(tz_name)).date().isoformat()
    if all_sample:
        # Never trust client-supplied birth/natal fields for sample IDs
        engine_members = [_SAMPLE_BY_ID[m.id] for m in req.members]
    else:
        if not is_founding:
            if len(req.members) > FREE_PROFILE_LIMIT:
                _raise_founding_required(
                    "Free preview includes 1 personal chart. Unlock up to 5 family charts with the Founding Family Pack."
                )
            if req.date and target_date != city_today:
                _raise_founding_required(
                    "Checking past or future dates is included in the Founding Family Pack."
                )
        engine_members = [_normalize_member_for_engine(m, i) for i, m in enumerate(req.members)]
    settings = get_settings()
    day_panchang = _cached_compute_day_panchang(
        target_date, round(lat, 3), round(lon, 3), tz_name, label, "lahiri", settings.ephemeris_backend
    )
    return compute_family_daily_timing(
        members=engine_members,
        date_str=target_date,
        lat=lat,
        lon=lon,
        tz_name=tz_name,
        city_label=label,
        backend=settings.ephemeris_backend,
        day_panchang=day_panchang,
    )


@router.get("/profiles")
def api_list_saved_profiles(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(FamilyProfile)
        .filter(FamilyProfile.user_id == user.id)
        .order_by(FamilyProfile.display_order.asc(), FamilyProfile.created_at.asc())
        .all()
    )
    return {"profiles": [_serialize_saved_profile(r) for r in rows]}


@router.post("/profiles")
def api_create_saved_profile(
    req: SaveFamilyProfileRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    # Serialize per-user profile creation to prevent TOCTOU race past 1 (free) or 5 (founding)
    locked_user = db.query(User).filter(User.id == user.id).with_for_update().first()
    if not locked_user:
        raise HTTPException(status_code=401, detail="Sign in required.")
    existing_count = db.query(FamilyProfile).filter(FamilyProfile.user_id == locked_user.id).count()
    is_founding = bool(locked_user.founding_member_active)
    limit = FOUNDING_PROFILE_LIMIT if is_founding else FREE_PROFILE_LIMIT
    if existing_count >= limit:
        if not is_founding:
            _raise_founding_required(
                "Free accounts include 1 personal chart (Self). Unlock up to 5 family members with the Founding Family Pack."
            )
        raise HTTPException(status_code=400, detail="Maximum of 5 family profiles per account.")

    try:
        dt_local, tz_name = resolve_birth_datetime(
            req.birth_date, req.birth_time, req.lat, req.lon, tz_name=req.timezone
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid birth date/time: {exc}")

    settings = get_settings()
    natal = extract_natal_timing_profile(
        {
            "name": req.name.strip(),
            "birth_date": req.birth_date,
            "birth_time": dt_local.strftime("%H:%M:%S"),
            "timezone": tz_name,
            "ayanamsha": req.ayanamsha,
        },
        backend=settings.ephemeris_backend,
    )

    fp = FamilyProfile(
        user_id=user.id,
        name=req.name.strip(),
        relationship_label=req.relationship_label.strip(),
        birth_date=req.birth_date,
        birth_time=dt_local.strftime("%H:%M:%S"),
        place_name=req.place_name.strip(),
        lat=req.lat,
        lon=req.lon,
        timezone=tz_name,
        ayanamsha=req.ayanamsha,
        natal_moon_rashi=natal["natal_moon_rashi"],
        natal_nakshatra_index=natal["natal_nakshatra_index"],
        birth_tithi_number=natal.get("birth_tithi_number"),
        birth_paksha=natal.get("birth_paksha"),
        birth_lunar_month=natal.get("birth_lunar_month"),
        display_order=existing_count,
    )
    db.add(fp)
    db.commit()
    db.refresh(fp)
    return {"profile": _serialize_saved_profile(fp)}


@router.put("/profiles/{profile_id}")
def api_update_saved_profile(
    profile_id: str,
    req: SaveFamilyProfileRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fp = (
        db.query(FamilyProfile)
        .filter(FamilyProfile.id == profile_id, FamilyProfile.user_id == user.id)
        .first()
    )
    if not fp:
        raise HTTPException(status_code=404, detail="Family profile not found.")

    try:
        dt_local, tz_name = resolve_birth_datetime(
            req.birth_date, req.birth_time, req.lat, req.lon, tz_name=req.timezone
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid birth date/time: {exc}")

    settings = get_settings()
    natal = extract_natal_timing_profile(
        {
            "name": req.name.strip(),
            "birth_date": req.birth_date,
            "birth_time": dt_local.strftime("%H:%M:%S"),
            "timezone": tz_name,
            "ayanamsha": req.ayanamsha,
        },
        backend=settings.ephemeris_backend,
    )

    fp.name = req.name.strip()
    fp.relationship_label = req.relationship_label.strip()
    fp.birth_date = req.birth_date
    fp.birth_time = dt_local.strftime("%H:%M:%S")
    fp.place_name = req.place_name.strip()
    fp.lat = req.lat
    fp.lon = req.lon
    fp.timezone = tz_name
    fp.ayanamsha = req.ayanamsha
    fp.natal_moon_rashi = natal["natal_moon_rashi"]
    fp.natal_nakshatra_index = natal["natal_nakshatra_index"]
    fp.birth_tithi_number = natal.get("birth_tithi_number")
    fp.birth_paksha = natal.get("birth_paksha")
    fp.birth_lunar_month = natal.get("birth_lunar_month")
    db.commit()
    db.refresh(fp)
    return {"profile": _serialize_saved_profile(fp)}


@router.delete("/profiles/{profile_id}")
def api_delete_saved_profile(
    profile_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fp = (
        db.query(FamilyProfile)
        .filter(FamilyProfile.id == profile_id, FamilyProfile.user_id == user.id)
        .first()
    )
    if not fp:
        raise HTTPException(status_code=404, detail="Family profile not found.")
    db.delete(fp)
    db.commit()
    return {"deleted": True, "id": profile_id}


@router.get("/my-family")
def api_get_my_family_timing(
    city: str | None = Query(default=None),
    date: str | None = Query(default=None),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(FamilyProfile)
        .filter(FamilyProfile.user_id == user.id)
        .order_by(FamilyProfile.display_order.asc(), FamilyProfile.created_at.asc())
        .limit(5)
        .all()
    )
    profiles = [_serialize_saved_profile(r) for r in rows]
    if not profiles:
        return {"profiles": [], "timing": None}

    city_slug = city or user.home_city_slug or "bay-area"
    target_date, lat, lon, tz_name, label = _resolve_city_target(city_slug, None, None, None, "", date)
    is_founding = bool(user.founding_member_active)
    city_today = datetime.now(ZoneInfo(tz_name)).date().isoformat()
    if date and target_date != city_today and not is_founding:
        _raise_founding_required(
            "Checking past or future dates is included in the Founding Family Pack."
        )
    # Preserve extra legacy/lapsed profiles in DB, but only compute timing for allowed tier limit
    timing_profiles = profiles if is_founding else profiles[:FREE_PROFILE_LIMIT]
    settings = get_settings()
    day_panchang = _cached_compute_day_panchang(
        target_date, round(lat, 3), round(lon, 3), tz_name, label, "lahiri", settings.ephemeris_backend
    )
    timing = compute_family_daily_timing(
        members=timing_profiles,
        date_str=target_date,
        lat=lat,
        lon=lon,
        tz_name=tz_name,
        city_label=label,
        backend=settings.ephemeris_backend,
        day_panchang=day_panchang,
    )
    return {"profiles": profiles, "timing": timing}


@router.post(
    "/explain",
    dependencies=[Depends(require_rate_limit("daily_explain", max_requests=15, window_seconds=86400))],
)
async def api_daily_explain(
    req: DailyExplainRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return await explain_daily_timing(
        db=db,
        facts=req.facts,
        default_explanation=req.default_explanation,
        lang=req.language,
    )
