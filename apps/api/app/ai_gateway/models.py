from sqlalchemy import Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UUIDPk


class AIConnection(UUIDPk, Base):
    """Conexão BYOK com um provedor de IA. A API Key fica sempre criptografada."""

    __tablename__ = "ai_connections"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    provider: Mapped[str] = mapped_column(String(40))
    base_url: Mapped[str] = mapped_column(String(500))
    api_key_enc: Mapped[str] = mapped_column(Text, default="")
    api_key_hint: Mapped[str] = mapped_column(String(20), default="")
    model: Mapped[str] = mapped_column(String(200))
    capabilities: Mapped[list] = mapped_column(default=list)  # chat | transcription | embedding
    extra_headers_enc: Mapped[str] = mapped_column(Text, default="")
    api_version: Mapped[str] = mapped_column(String(40), default="")
    temperature: Mapped[float] = mapped_column(Float, default=0.2)
    max_tokens: Mapped[int] = mapped_column(Integer, default=4096)
    timeout_seconds: Mapped[float] = mapped_column(Float, default=120.0)
    priority: Mapped[int] = mapped_column(Integer, default=100)
    is_active: Mapped[bool] = mapped_column(default=True)
    # Preços informados pelo usuário (mudam com frequência; nunca fixados no código).
    price_input_per_mtok: Mapped[float] = mapped_column(Float, default=0.0)
    price_output_per_mtok: Mapped[float] = mapped_column(Float, default=0.0)
    price_audio_per_min: Mapped[float] = mapped_column(Float, default=0.0)
    last_test_ok: Mapped[bool | None] = mapped_column(default=None)
    last_test_message: Mapped[str] = mapped_column(Text, default="")


class AIRoutingRule(UUIDPk, Base):
    """Qual(is) conexão(ões) atende(m) cada função, em ordem de fallback autorizada."""

    __tablename__ = "ai_routing_rules"
    __table_args__ = (UniqueConstraint("user_id", "function"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    function: Mapped[str] = mapped_column(String(40))  # transcription | analysis | agent | embedding
    connection_ids: Mapped[list] = mapped_column(default=list)


class AIUsage(UUIDPk, Base):
    __tablename__ = "ai_usage"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[str | None] = mapped_column(ForeignKey("ai_connections.id", ondelete="SET NULL"))
    recording_id: Mapped[str | None] = mapped_column(String(36), index=True, default=None)
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(200))
    function: Mapped[str] = mapped_column(String(40))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    audio_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    success: Mapped[bool] = mapped_column(default=True)
    error: Mapped[str] = mapped_column(Text, default="")
    fallback_from: Mapped[str | None] = mapped_column(String(36), default=None)
