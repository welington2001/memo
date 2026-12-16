"""Configuração central do Memo (lida de variáveis de ambiente / .env)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MEMO_", extra="ignore")

    env: str = "development"
    # PostgreSQL + pgvector em produção; SQLite apenas para desenvolvimento local e testes.
    database_url: str = "sqlite:///./memo-dev.db"
    auto_create_schema: bool = True
    # Chave para assinar JWT. Obrigatória fora de development.
    secret_key: str = "dev-only-change-me-0000000000000000000000"
    # Chave Fernet (base64 urlsafe, 32 bytes) para criptografar API Keys (BYOK).
    encryption_key: str = ""
    access_token_minutes: int = 60 * 12
    media_token_minutes: int = 30
    storage_dir: Path = Path("./storage")
    max_upload_mb: int = 200
    cors_origins: list[str] = ["http://localhost:3000"]
    # Se definido, o pipeline roda em workers Celery; caso contrário, em background na própria API.
    celery_broker_url: str = ""
    http_timeout_seconds: float = 120.0
    # Cotação usada para exibir custos em real (configurável; o dashboard mostra a cotação usada).
    usd_brl_rate: float = 5.5

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.env != "development" and (s.secret_key.startswith("dev-only") or len(s.secret_key) < 32
                                   or not s.encryption_key):
        raise RuntimeError("MEMO_SECRET_KEY e MEMO_ENCRYPTION_KEY são obrigatórios fora de development")
    return s
