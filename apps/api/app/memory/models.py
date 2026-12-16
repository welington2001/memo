from sqlalchemy import Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, EmbeddingVector, UUIDPk


class MemoryChunk(UUIDPk, Base):
    """Unidade de memória recuperável (RAG). Sempre aponta para a origem (gravação + posição)."""

    __tablename__ = "memory_chunks"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    recording_id: Mapped[str | None] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # transcript | summary | decision | task
    text: Mapped[str] = mapped_column(Text)
    start_seconds: Mapped[float | None] = mapped_column(Float, default=None)
    end_seconds: Mapped[float | None] = mapped_column(Float, default=None)
    embedding = mapped_column(EmbeddingVector, nullable=True)
    embedding_model: Mapped[str] = mapped_column(String(200), default="")


class AgentConversation(UUIDPk, Base):
    __tablename__ = "agent_conversations"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300), default="Nova conversa")
    recording_id: Mapped[str | None] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"), default=None)


class AgentMessage(UUIDPk, Base):
    __tablename__ = "agent_messages"
    conversation_id: Mapped[str] = mapped_column(ForeignKey("agent_conversations.id", ondelete="CASCADE"),
                                                 index=True)
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    sources: Mapped[list] = mapped_column(default=list)
