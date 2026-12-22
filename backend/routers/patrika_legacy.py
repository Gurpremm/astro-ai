"""Patrika & Pandit consultation endpoints secured strictly by signed HttpOnly session cookies."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import Conversation, Message, Profile, User, get_db
from backend.geo.resolver import resolve_birth_datetime
from backend.jyotish.patrika import generate_full_patrika
from backend.jyotish.pdf_export import build_patrika_pdf
from backend.llm.context_builder import build_system_prompt
from backend.llm.providers import resolve_llm_config, stream_pandit_response
from backend.services.auth_service import require_user

def _require_legacy_patrika_enabled() -> None:
    if not get_settings().enable_legacy_patrika_api:
        raise HTTPException(status_code=404, detail="API endpoint not found")


router = APIRouter(
    prefix="/api",
    tags=["patrika"],
    dependencies=[Depends(_require_legacy_patrika_enabled)],
)


class CreateProfileRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    gender: str = Field(default="Not specified", max_length=32)
    birth_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    birth_time: str = Field(..., pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    place_name: str = Field(..., min_length=1, max_length=256)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    timezone: str | None = None
    ayanamsha: str = Field(default="lahiri")
    rahu_mode: str = Field(default="mean")


class UpdateSettingsRequest(BaseModel):
    ayanamsha: str = Field(default="lahiri")
    rahu_mode: str = Field(default="mean")


class CreateConversationRequest(BaseModel):
    title: str = Field(default="New Consultation", max_length=180)
    persona_mode: str = Field(default="pandit")
    language: str = Field(default="english")


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")  # Ignore legacy client-side LLM keys / base URLs

    message: str = Field(..., min_length=1, max_length=4000)
    persona_mode: str = Field(default="pandit")
    language: str = Field(default="english")


def _serialize_profile_brief(p: Profile) -> dict[str, Any]:
    patrika = json.loads(p.patrika_json)
    return {
        "id": p.id,
        "name": p.name,
        "gender": p.gender,
        "birth_date": p.birth_date,
        "birth_time": p.birth_time,
        "place_name": p.place_name,
        "lat": p.lat,
        "lon": p.lon,
        "timezone": p.timezone,
        "ayanamsha": p.ayanamsha,
        "rahu_mode": p.rahu_mode,
        "summary": patrika["summary"],
        "starter_questions": patrika["starter_questions"],
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


@router.post("/profiles")
def create_profile(
    req: CreateProfileRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        birth_dt_local, tz_name = resolve_birth_datetime(
            req.birth_date, req.birth_time, req.lat, req.lon, tz_name=req.timezone
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid date or time format: {exc}")

    patrika = generate_full_patrika(
        name=req.name.strip(),
        gender=req.gender.strip(),
        birth_dt_local=birth_dt_local,
        tz_name=tz_name,
        place_name=req.place_name.strip(),
        lat=req.lat,
        lon=req.lon,
        ayanamsha=req.ayanamsha,
        rahu_mode=req.rahu_mode,
    )

    profile = Profile(
        session_id=user.id,
        name=req.name.strip(),
        gender=req.gender.strip(),
        birth_date=req.birth_date,
        birth_time=birth_dt_local.strftime("%H:%M:%S"),
        place_name=req.place_name.strip(),
        lat=req.lat,
        lon=req.lon,
        timezone=tz_name,
        ayanamsha=patrika["meta"]["ayanamsha"],
        rahu_mode=patrika["meta"]["rahu_mode"],
        patrika_json=json.dumps(patrika),
    )
    db.add(profile)
    db.flush()

    conv = Conversation(
        session_id=user.id,
        profile_id=profile.id,
        title=f"{profile.name}'s Consultation",
        persona_mode="pandit",
        language="english",
    )
    db.add(conv)
    db.commit()
    db.refresh(profile)
    db.refresh(conv)

    return {
        "profile": _serialize_profile_brief(profile),
        "default_conversation_id": conv.id,
    }


@router.get("/profiles")
def list_profiles(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(Profile)
        .filter(Profile.session_id == user.id)
        .order_by(desc(Profile.created_at))
        .all()
    )
    return {"profiles": [_serialize_profile_brief(p) for p in rows]}


@router.delete("/profiles/{profile_id}")
def delete_profile(
    profile_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = db.query(Profile).filter(Profile.id == profile_id, Profile.session_id == user.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    db.delete(profile)
    db.commit()
    return {"deleted": True, "id": profile_id}


@router.get("/profiles/{profile_id}/patrika")
def get_profile_patrika(
    profile_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = db.query(Profile).filter(Profile.id == profile_id, Profile.session_id == user.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return json.loads(profile.patrika_json)


@router.get("/profiles/{profile_id}/patrika/pdf")
def download_profile_patrika_pdf(
    profile_id: str,
    style: str = Query(default="north", pattern="^(north|south)$"),
    labels: str = Query(default="vedic", pattern="^(vedic|english)$"),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> Response:
    profile = db.query(Profile).filter(Profile.id == profile_id, Profile.session_id == user.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    patrika = json.loads(profile.patrika_json)
    settings = get_settings()
    pdf_bytes = build_patrika_pdf(
        patrika,
        chart_style=style,
        label_mode=labels,
        brand_name=settings.brand_name,
    )
    safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in profile.name.strip()) or "Janma"
    filename = f"{safe_name}_Janma_Patrika.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.patch("/profiles/{profile_id}/settings")
def update_profile_astro_settings(
    profile_id: str,
    req: UpdateSettingsRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = db.query(Profile).filter(Profile.id == profile_id, Profile.session_id == user.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    birth_dt_local, tz_name = resolve_birth_datetime(
        profile.birth_date, profile.birth_time, profile.lat, profile.lon, tz_name=profile.timezone
    )
    patrika = generate_full_patrika(
        name=profile.name,
        gender=profile.gender,
        birth_dt_local=birth_dt_local,
        tz_name=tz_name,
        place_name=profile.place_name,
        lat=profile.lat,
        lon=profile.lon,
        ayanamsha=req.ayanamsha,
        rahu_mode=req.rahu_mode,
    )
    profile.ayanamsha = patrika["meta"]["ayanamsha"]
    profile.rahu_mode = patrika["meta"]["rahu_mode"]
    profile.patrika_json = json.dumps(patrika)
    db.commit()
    db.refresh(profile)
    return {"profile": _serialize_profile_brief(profile), "patrika": patrika}


@router.get("/profiles/{profile_id}/conversations")
def list_conversations(
    profile_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = db.query(Profile).filter(Profile.id == profile_id, Profile.session_id == user.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    convs = (
        db.query(Conversation)
        .filter(Conversation.profile_id == profile_id, Conversation.session_id == user.id)
        .order_by(desc(Conversation.updated_at))
        .all()
    )
    return {
        "conversations": [
            {
                "id": c.id,
                "profile_id": c.profile_id,
                "title": c.title,
                "persona_mode": c.persona_mode,
                "language": c.language,
                "message_count": len(c.messages),
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            }
            for c in convs
        ]
    }


@router.post("/profiles/{profile_id}/conversations")
def create_conversation(
    profile_id: str,
    req: CreateConversationRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = db.query(Profile).filter(Profile.id == profile_id, Profile.session_id == user.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    conv = Conversation(
        session_id=user.id,
        profile_id=profile_id,
        title=req.title,
        persona_mode=req.persona_mode,
        language=req.language,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return {
        "id": conv.id,
        "profile_id": conv.profile_id,
        "title": conv.title,
        "persona_mode": conv.persona_mode,
        "language": conv.language,
        "messages": [],
    }


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.session_id == user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {
        "id": conv.id,
        "profile_id": conv.profile_id,
        "title": conv.title,
        "persona_mode": conv.persona_mode,
        "language": conv.language,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in conv.messages
        ],
    }


@router.post("/conversations/{conversation_id}/chat")
async def chat_stream(
    conversation_id: str,
    req: ChatRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.session_id == user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    profile = conv.profile
    patrika = json.loads(profile.patrika_json)

    user_msg = Message(conversation_id=conv.id, role="user", content=req.message.strip())
    db.add(user_msg)
    conv.persona_mode = req.persona_mode
    conv.language = req.language
    if len(conv.messages) == 0:
        conv.title = req.message.strip()[:60] + ("…" if len(req.message.strip()) > 60 else "")
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()

    history_rows = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at)
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in history_rows[-14:]]

    system_prompt = build_system_prompt(
        patrika=patrika,
        latest_question=req.message,
        persona_mode=req.persona_mode,
        language=req.language,
    )
    settings = get_settings()
    llm_cfg = resolve_llm_config(provider_override=settings.llm_provider)

    db_bind = db.get_bind()
    conv_id_copy = conv.id

    async def event_generator():
        from sqlalchemy.orm import Session as _OrmSession

        collected: list[str] = []
        try:
            async for token in stream_pandit_response(
                cfg=llm_cfg,
                system_prompt=system_prompt,
                messages=history,
                patrika=patrika,
                language=req.language,
            ):
                collected.append(token)
                yield f"data: {json.dumps({'token': token})}\n\n"
            full_text = "".join(collected).strip()
            if full_text:
                with _OrmSession(bind=db_bind, expire_on_commit=False) as save_db:
                    save_db.add(Message(conversation_id=conv_id_copy, role="assistant", content=full_text))
                    c_row = save_db.query(Conversation).filter(Conversation.id == conv_id_copy).first()
                    if c_row:
                        c_row.updated_at = datetime.now(timezone.utc)
                    save_db.commit()
            yield f"data: {json.dumps({'done': True, 'provider': llm_cfg.provider, 'model': llm_cfg.model})}\n\n"
        except Exception as exc:
            err_text = f"Unable to stream commentary: {exc}"
            yield f"data: {json.dumps({'error': err_text})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
