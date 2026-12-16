from datetime import datetime

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, UUIDPk

STATUSES = ("na_fila", "transcrevendo", "analisando", "atualizando_memoria", "concluido", "falha")
MODES = ("reuniao", "aula", "palestra", "entrevista", "conversa", "treinamento", "nota_rapida")


class Recording(UUIDPk, Base):
    __tablename__ = "recordings"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[str | None] = mapped_column(String(64), index=True, default=None)  # idempotência do upload
    title: Mapped[str] = mapped_column(String(300))
    mode: Mapped[str] = mapped_column(String(30), default="reuniao")
    recorded_at: Mapped[datetime]
    duration_seconds: Mapped[float] = mapped_column(Float, default=0)
    audio_key: Mapped[str] = mapped_column(String(500))
    audio_mime: Mapped[str] = mapped_column(String(100))
    audio_bytes: Mapped[int] = mapped_column(Integer, default=0)
    language: Mapped[str | None] = mapped_column(String(16), default=None)
    status: Mapped[str] = mapped_column(String(30), default="na_fila")
    error: Mapped[str] = mapped_column(Text, default="")
    transcript_text: Mapped[str] = mapped_column(Text, default="")  # original, nunca sobrescrito pela IA
    transcribed_at: Mapped[datetime | None] = mapped_column(default=None)
    analyzed_at: Mapped[datetime | None] = mapped_column(default=None)
    indexed_at: Mapped[datetime | None] = mapped_column(default=None)
    speaker_names: Mapped[dict] = mapped_column(default=dict)  # rótulo -> nome atribuído pelo usuário
    segments: Mapped[list["TranscriptionSegment"]] = relationship(
        cascade="all, delete-orphan", order_by="TranscriptionSegment.idx")
    summaries: Mapped[list["Summary"]] = relationship(cascade="all, delete-orphan", order_by="Summary.version")
    markers: Mapped[list["RecordingMarker"]] = relationship(cascade="all, delete-orphan",
                                                            order_by="RecordingMarker.at_seconds")


class TranscriptionSegment(Base):
    __tablename__ = "transcription_segments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recording_id: Mapped[str] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"), index=True)
    idx: Mapped[int] = mapped_column(Integer)
    start: Mapped[float] = mapped_column(Float)
    end: Mapped[float] = mapped_column(Float)
    speaker: Mapped[str | None] = mapped_column(String(80), default=None)
    text: Mapped[str] = mapped_column(Text)


class Summary(UUIDPk, Base):
    """Versões de resumo/análise. Reprocessar cria nova versão, preservando o histórico."""

    __tablename__ = "summaries"
    recording_id: Mapped[str] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    template: Mapped[str] = mapped_column(String(40), default="reuniao")
    content: Mapped[dict] = mapped_column(default=dict)
    model: Mapped[str] = mapped_column(String(200), default="")


class RecordingMarker(UUIDPk, Base):
    __tablename__ = "recording_markers"
    recording_id: Mapped[str] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"), index=True)
    at_seconds: Mapped[float] = mapped_column(Float)
    note: Mapped[str] = mapped_column(Text, default="")
