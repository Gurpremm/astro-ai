"""Manglik Second Opinion check, partner mutual cancellation check, and paid PDF report download."""

from __future__ import annotations

import hmac
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import Purchase, User, get_db
from backend.geo.resolver import resolve_birth_datetime
from backend.jyotish.manglik import analyze_manglik, compare_manglik_pair
from backend.jyotish.patrika import generate_full_patrika
from backend.jyotish.pdf_export import build_manglik_second_opinion_pdf
from backend.services.auth_service import get_optional_user, hash_token, normalize_email
from backend.services.llm_service import generate_manglik_narrative

router = APIRouter(prefix="/api/manglik", tags=["manglik"])


class ManglikPersonInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    gender: str = Field(default="Not specified", max_length=32)
    birth_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    birth_time: str = Field(..., pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    place_name: str = Field(..., min_length=1, max_length=256)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    timezone: str | None = Field(default=None, max_length=64)
    ayanamsha: str = Field(default="lahiri", pattern="^(lahiri|kp|raman)$")
    rahu_mode: str = Field(default="mean", pattern="^(mean|true)$")


class ManglikMatchRequest(BaseModel):
    primary: ManglikPersonInput
    partner: ManglikPersonInput | None = None


def _compute_person_manglik(person: ManglikPersonInput) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        birth_dt_local, tz_name = resolve_birth_datetime(
            person.birth_date,
            person.birth_time,
            person.lat,
            person.lon,
            tz_name=person.timezone,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid birth date/time for '{person.name}': {exc}")

    patrika = generate_full_patrika(
        name=person.name.strip(),
        gender=person.gender.strip(),
        birth_dt_local=birth_dt_local,
        tz_name=tz_name,
        place_name=person.place_name.strip(),
        lat=person.lat,
        lon=person.lon,
        ayanamsha=person.ayanamsha,
        rahu_mode=person.rahu_mode,
    )
    analysis = analyze_manglik(
        d1_chart=patrika["vargas"]["D1"],
        d9_chart=patrika["vargas"]["D9"],
        d1_tables=patrika["d1_tables"],
        d9_tables=patrika["d9_tables"],
        dasha=patrika["dasha"],
        birth_meta=patrika["meta"],
    )
    return patrika, analysis


@router.post("/check")
def api_manglik_check(req: ManglikPersonInput) -> dict[str, Any]:
    settings = get_settings()
    patrika, analysis = _compute_person_manglik(req)
    return {
        "meta": patrika["meta"],
        "summary": patrika["summary"],
        "vargas": {"D1": patrika["vargas"]["D1"], "D9": patrika["vargas"]["D9"]},
        "d1_tables": patrika["d1_tables"],
        "dasha": patrika["dasha"],
        "manglik": analysis,
        "ephemeris_credit": settings.ephemeris_credit,
    }


@router.post("/match")
def api_manglik_match(req: ManglikMatchRequest) -> dict[str, Any]:
    settings = get_settings()
    p_patrika, p_analysis = _compute_person_manglik(req.primary)
    resp: dict[str, Any] = {
        "primary": {
            "meta": p_patrika["meta"],
            "vargas": {"D1": p_patrika["vargas"]["D1"], "D9": p_patrika["vargas"]["D9"]},
            "d1_tables": p_patrika["d1_tables"],
            "manglik": p_analysis,
        },
        "partner": None,
        "comparison": None,
        "ephemeris_credit": settings.ephemeris_credit,
    }
    if req.partner:
        q_patrika, q_analysis = _compute_person_manglik(req.partner)
        resp["partner"] = {
            "meta": q_patrika["meta"],
            "vargas": {"D1": q_patrika["vargas"]["D1"], "D9": q_patrika["vargas"]["D9"]},
            "d1_tables": q_patrika["d1_tables"],
            "manglik": q_analysis,
        }
        resp["comparison"] = compare_manglik_pair(p_analysis, q_analysis)
    return resp


@router.get("/report/{purchase_id}.pdf")
async def api_download_manglik_pdf(
    purchase_id: str,
    token: str | None = Query(default=None),
    style: str | None = Query(default=None, pattern="^(north|south)$"),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> Response:
    if not user and not token:
        raise HTTPException(status_code=401, detail="Authentication or download token required.")

    purchase = db.query(Purchase).filter(Purchase.id == purchase_id).first()
    if not purchase:
        if not user:
            raise HTTPException(status_code=401, detail="Invalid download token or sign-in required.")
        raise HTTPException(status_code=404, detail="Report purchase not found.")

    token_ok = bool(
        token
        and purchase.download_token_hash
        and hmac.compare_digest(purchase.download_token_hash, hash_token(token.strip()))
    )
    user_owns = bool(
        user
        and (
            (purchase.user_id and purchase.user_id == user.id)
            or normalize_email(purchase.email) == normalize_email(user.email)
        )
    )
    if not token_ok and not user_owns:
        if user:
            raise HTTPException(status_code=403, detail="You do not have permission to download this report.")
        raise HTTPException(status_code=401, detail="Invalid download token.")

    if purchase.product_code != "manglik_pdf":
        raise HTTPException(status_code=400, detail="Purchase is not a Manglik Second Opinion PDF.")
    if purchase.status != "paid":
        raise HTTPException(status_code=402, detail="Payment has not been completed for this report.")
    if not purchase.payload_json:
        raise HTTPException(status_code=422, detail="Missing birth data payload on purchase.")

    payload = json.loads(purchase.payload_json)
    primary_person = ManglikPersonInput(**payload["primary"])
    p_patrika, p_analysis = _compute_person_manglik(primary_person)

    partner_comp = None
    if payload.get("partner"):
        partner_person = ManglikPersonInput(**payload["partner"])
        _, q_analysis = _compute_person_manglik(partner_person)
        partner_comp = compare_manglik_pair(p_analysis, q_analysis)

    narrative_sections = await generate_manglik_narrative(
        db=db,
        analysis=p_analysis,
        partner_comparison=partner_comp,
        lang=payload.get("language", "english"),
    )

    settings = get_settings()
    chart_style = style or payload.get("chart_style") or "north"
    pdf_bytes = build_manglik_second_opinion_pdf(
        analysis=p_analysis,
        patrika=p_patrika,
        partner_comparison=partner_comp,
        narrative_sections=narrative_sections,
        brand_name=settings.brand_name,
        domain=settings.domain,
        chart_style=chart_style,
    )
    safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in primary_person.name) or "Chart"
    filename = f"{safe_name}_Manglik_Second_Opinion.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
