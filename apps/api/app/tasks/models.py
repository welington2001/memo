from datetime import date, datetime

from sqlalchemy import Date, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UUIDPk

TASK_STATUSES = ("aguardando_confirmacao", "pendente", "em_andamento", "aguardando_terceiros",
                 "concluida", "cancelada", "descartada")
TASK_KINDS = ("solicitacao", "compromisso", "sugestao", "coletiva", "terceiros")


class Task(UUIDPk, Base):
    __tablename__ = "tasks"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    owner: Mapped[str] = mapped_column(String(200), default="")
    is_for_user: Mapped[bool] = mapped_column(default=True)
    kind: Mapped[str] = mapped_column(String(30), default="solicitacao")
    status: Mapped[str] = mapped_column(String(30), default="pendente", index=True)
    priority: Mapped[str] = mapped_column(String(10), default="media")
    project: Mapped[str] = mapped_column(String(200), default="")
    due_date: Mapped[date | None] = mapped_column(Date, default=None)
    due_text: Mapped[str] = mapped_column(String(200), default="")
    confidence: Mapped[str] = mapped_column(String(10), default="")
    ai_suggested: Mapped[bool] = mapped_column(default=False)
    # Vínculo com o trecho original da gravação
    recording_id: Mapped[str | None] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"), index=True)
    source_seconds: Mapped[float | None] = mapped_column(Float, default=None)
    source_quote: Mapped[str] = mapped_column(Text, default="")
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
    history: Mapped[list] = mapped_column(default=list)  # [{at, field, from, to}]


class Reminder(UUIDPk, Base):
    __tablename__ = "reminders"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), default=None)
    title: Mapped[str] = mapped_column(String(300))
    remind_at: Mapped[datetime] = mapped_column(index=True)
    delivered_at: Mapped[datetime | None] = mapped_column(default=None)
