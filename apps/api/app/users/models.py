from datetime import datetime

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, UUIDPk


class User(UUIDPk, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)
    profile: Mapped["UserProfile"] = relationship(back_populates="user", cascade="all, delete-orphan", uselist=False)


class UserProfile(Base):
    __tablename__ = "user_profiles"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200), default="")
    nicknames: Mapped[list] = mapped_column(default=list)
    job_title: Mapped[str] = mapped_column(String(200), default="")
    company: Mapped[str] = mapped_column(String(200), default="")
    department: Mapped[str] = mapped_column(String(200), default="")
    responsibilities: Mapped[str] = mapped_column(Text, default="")
    projects: Mapped[list] = mapped_column(default=list)
    related_people: Mapped[list] = mapped_column(default=list)
    glossary: Mapped[list] = mapped_column(default=list)  # termos técnicos (dicionário personalizado)
    timezone: Mapped[str] = mapped_column(String(64), default="America/Sao_Paulo")
    language: Mapped[str] = mapped_column(String(16), default="pt-BR")
    work_hours: Mapped[str] = mapped_column(String(64), default="09:00-18:00")
    agent_name: Mapped[str] = mapped_column(String(64), default="Memo")
    agent_instructions: Mapped[str] = mapped_column(Text, default="")
    autonomy_level: Mapped[str] = mapped_column(String(20), default="assistente")
    processing_mode: Mapped[str] = mapped_column(String(20), default="equilibrado")
    updated_at: Mapped[datetime | None] = mapped_column(default=None)
    user: Mapped[User] = relationship(back_populates="profile")
