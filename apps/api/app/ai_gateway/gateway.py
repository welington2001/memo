"""Memo AI Gateway: roteamento por função, fallback autorizado, retry, circuit breaker e custos.

As regras de negócio só conversam com esta classe — nunca com um fornecedor diretamente.
"""
import json
import re
import threading
import time
from collections.abc import Callable
from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_gateway.adapters import ChatResult, ConnInfo, ProviderError, TranscriptResult, adapter_for
from app.ai_gateway.models import AIConnection, AIRoutingRule, AIUsage
from app.ai_gateway.providers import FUNCTIONS
from app.core.security import decrypt_secret

T = TypeVar("T")
RETRIES_PER_CONNECTION = 2
BACKOFF_BASE_SECONDS = 0.8  # backoff exponencial: 0.8s, 1.6s...
BREAKER_THRESHOLD, BREAKER_COOLDOWN = 5, 60.0


class AINotConfigured(Exception):
    pass


class AIGatewayError(Exception):
    pass


class _Breaker:
    """Circuit breaker em memória por conexão (por processo)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._fails: dict[str, tuple[int, float]] = {}

    def is_open(self, cid: str) -> bool:
        n, since = self._fails.get(cid, (0, 0.0))
        return n >= BREAKER_THRESHOLD and time.monotonic() - since < BREAKER_COOLDOWN

    def record(self, cid: str, ok: bool):
        with self._lock:
            if ok:
                self._fails.pop(cid, None)
            else:
                n, _ = self._fails.get(cid, (0, 0.0))
                self._fails[cid] = (n + 1, time.monotonic())


breaker = _Breaker()


def conn_info(c: AIConnection) -> ConnInfo:
    headers = json.loads(decrypt_secret(c.extra_headers_enc)) if c.extra_headers_enc else {}
    return ConnInfo(provider=c.provider, base_url=c.base_url, model=c.model, headers=headers,
                    api_key=decrypt_secret(c.api_key_enc) if c.api_key_enc else "",
                    api_version=c.api_version, temperature=c.temperature, max_tokens=c.max_tokens,
                    timeout=c.timeout_seconds)


def parse_json(text: str) -> dict:
    """Extrai JSON de respostas de modelos (tolera cercas ```json)."""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start:end + 1])
        raise


class AIGateway:
    def __init__(self, db: Session, user_id: str, recording_id: str | None = None):
        self.db, self.user_id, self.recording_id = db, user_id, recording_id

    # ------------------------------------------------------------ resolução
    def connections_for(self, function: str) -> list[AIConnection]:
        cap = FUNCTIONS[function]
        conns = {c.id: c for c in self.db.scalars(select(AIConnection).where(
            AIConnection.user_id == self.user_id, AIConnection.is_active.is_(True)))}
        rule = self.db.scalar(select(AIRoutingRule).where(
            AIRoutingRule.user_id == self.user_id, AIRoutingRule.function == function))
        if rule and rule.connection_ids:
            ordered = [conns[i] for i in rule.connection_ids if i in conns]
        else:
            ordered = sorted(conns.values(), key=lambda c: (c.priority, c.created_at))
        return [c for c in ordered if cap in (c.capabilities or [])]

    def has(self, function: str) -> bool:
        return bool(self.connections_for(function))

    # ------------------------------------------------------------ execução
    def _run(self, function: str, op: Callable[[ConnInfo], T], usage: Callable[[T], dict]) -> T:
        conns = self.connections_for(function)
        if not conns:
            raise AINotConfigured(f"Nenhuma conexão de IA configurada para '{function}'. Configure na Central de IA.")
        errors, previous = [], None
        for c in conns:
            if breaker.is_open(c.id):
                errors.append(f"{c.name}: temporariamente desativada após falhas seguidas")
                continue
            info = conn_info(c)
            for attempt in range(RETRIES_PER_CONNECTION):
                t0 = time.monotonic()
                try:
                    result = op(info)
                except ProviderError as exc:
                    self._log(c, function, {}, t0, previous, error=str(exc))
                    breaker.record(c.id, False)
                    if exc.retryable and attempt + 1 < RETRIES_PER_CONNECTION:
                        time.sleep(BACKOFF_BASE_SECONDS * (2 ** attempt))
                        continue
                    errors.append(f"{c.name}: {exc}")
                    break
                breaker.record(c.id, True)
                self._log(c, function, usage(result), t0, previous)
                return result
            previous = c.id
        raise AIGatewayError("; ".join(errors) or "Falha em todas as conexões")

    def _log(self, c: AIConnection, function: str, u: dict, t0: float, fallback_from, error: str = ""):
        cost = (u.get("input_tokens", 0) / 1e6 * c.price_input_per_mtok
                + u.get("output_tokens", 0) / 1e6 * c.price_output_per_mtok
                + u.get("audio_seconds", 0) / 60 * c.price_audio_per_min)
        self.db.add(AIUsage(user_id=self.user_id, connection_id=c.id, recording_id=self.recording_id,
                            provider=c.provider, model=c.model, function=function,
                            latency_ms=int((time.monotonic() - t0) * 1000), cost_usd=round(cost, 6),
                            success=not error, error=error[:500], fallback_from=fallback_from, **u))
        self.db.commit()

    # ------------------------------------------------------------ API pública
    def chat(self, function: str, messages: list[dict], json_mode: bool = False) -> ChatResult:
        return self._run(function, lambda i: adapter_for(i.provider).chat(i, messages, json_mode),
                         lambda r: {"input_tokens": r.input_tokens, "output_tokens": r.output_tokens})

    def chat_json(self, function: str, messages: list[dict]) -> dict:
        res = self.chat(function, messages, json_mode=True)
        try:
            return parse_json(res.text)
        except (json.JSONDecodeError, ValueError) as exc:
            raise AIGatewayError("O modelo não retornou JSON válido") from exc

    def transcribe(self, audio: bytes, filename: str, mime: str, language: str | None) -> TranscriptResult:
        return self._run("transcription",
                         lambda i: adapter_for(i.provider).transcribe(i, audio, filename, mime, language),
                         lambda r: {"audio_seconds": r.duration})

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors, _ = self._run("embedding", lambda i: adapter_for(i.provider).embed(i, texts),
                               lambda r: {"input_tokens": r[1]})
        return vectors
