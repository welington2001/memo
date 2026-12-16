from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.core.db import get_db, utcnow
from app.users.models import User, UserProfile

router = APIRouter(prefix="/me", tags=["perfil"])


class ProfileIO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    full_name: str = Field(default="", max_length=200)
    nicknames: list[str] = []
    job_title: str = ""
    company: str = ""
    department: str = ""
    responsibilities: str = Field(default="", max_length=4000)
    projects: list[str] = []
    related_people: list[str] = []
    glossary: list[str] = []
    timezone: str = "America/Sao_Paulo"
    language: str = "pt-BR"
    work_hours: str = "09:00-18:00"
    agent_name: str = Field(default="Memo", max_length=64)
    agent_instructions: str = Field(default="", max_length=4000)
    autonomy_level: Literal["observador", "assistente", "proativo", "autonomo"] = "assistente"
    processing_mode: Literal["economico", "equilibrado", "alta_precisao", "personalizado"] = "equilibrado"


class MeOut(BaseModel):
    id: str
    email: str
    profile: ProfileIO


def _profile(user: User, db: Session) -> UserProfile:
    if not user.profile:
        user.profile = UserProfile()
        db.commit()
    return user.profile


@router.get("", response_model=MeOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return MeOut(id=user.id, email=user.email, profile=ProfileIO.model_validate(_profile(user, db)))


@router.put("/profile", response_model=ProfileIO)
def update_profile(data: ProfileIO, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _profile(user, db)
    for k, v in data.model_dump().items():
        setattr(p, k, v)
    p.updated_at = utcnow()
    db.commit()
    return ProfileIO.model_validate(p)
