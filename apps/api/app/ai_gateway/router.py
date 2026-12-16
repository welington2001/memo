"""Central de IA: conexões BYOK, teste, modelos, roteamento por função e consumo."""
import ipaddress
import json
import socket
from datetime import timedelta
from typing import Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai_gateway.adapters import ProviderError, adapter_for
from app.ai_gateway.gateway import conn_info
from app.ai_gateway.models import AIConnection, AIRoutingRule, AIUsage
from app.ai_gateway.providers import CHAT, EMBEDDING, FUNCTIONS, PROVIDERS, TRANSCRIPTION
from app.auth.deps import get_current_user
from app.core.config import get_settings
from app.core.db import get_db, utcnow
from app.core.security import encrypt_secret, mask_secret
from app.users.models import User

router = APIRouter(prefix="/ai", tags=["central de ia"])
Capability = Literal["chat", "transcription", "embedding"]
Function = Literal["transcription", "analysis", "agent", "embedding"]


# ------------------------------------------------------------------ schemas
class ConnectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    provider: str
    base_url: str = ""
    api_key: str | None = Field(default=None, max_length=4000)  # None = manter a atual (edição)
    model: str = Field(min_length=1, max_length=200)
    capabilities: list[Capability] = []
    extra_headers: dict[str, str] | None = None
    api_version: str = ""
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_tokens: int = Field(default=4096, ge=16, le=200_000)
    timeout_seconds: float = Field(default=120, ge=5, le=900)
    priority: int = Field(default=100, ge=0, le=10_000)
    is_active: bool = True
    price_input_per_mtok: float = Field(default=0, ge=0)
    price_output_per_mtok: float = Field(default=0, ge=0)
    price_audio_per_min: float = Field(default=0, ge=0)


class ConnectionOut(BaseModel):
    id: str
    name: str
    provider: str
    base_url: str
    api_key_hint: str
    model: str
    capabilities: list[str]
    has_extra_headers: bool
    api_version: str
    temperature: float
    max_tokens: int
    timeout_seconds: float
    priority: int
    is_active: bool
    price_input_per_mtok: float
    price_output_per_mtok: float
    price_audio_per_min: float
    last_test_ok: bool | None
    last_test_message: str


def _out(c: AIConnection) -> ConnectionOut:
    return ConnectionOut(**{k: getattr(c, k) for k in ConnectionOut.model_fields if hasattr(c, k)},
                         has_extra_headers=bool(c.extra_headers_enc))


# ------------------------------------------------------------------ validação
def _validate_base_url(url: str):
    """Proteção contra SSRF: só http(s) e, fora de development, sem endereços internos."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise HTTPException(422, "Base URL inválida")
    if get_settings().env == "development":
        return
    if p.scheme != "https":
        raise HTTPException(422, "Use HTTPS")
    try:
        addrs = {a[4][0] for a in socket.getaddrinfo(p.hostname, None)}
    except socket.gaierror:
        raise HTTPException(422, "Não foi possível resolver o host da Base URL")
    for a in addrs:
        ip = ipaddress.ip_address(a)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise HTTPException(422, "Endereços de rede internos não são permitidos")


def _apply(c: AIConnection, data: ConnectionIn):
    spec = PROVIDERS.get(data.provider)
    if not spec:
        raise HTTPException(422, "Provedor desconhecido")
    if not spec.available:
        raise HTTPException(422, f"{spec.label} ainda não possui adaptador nesta versão")
    base = (data.base_url or spec.default_base_url).strip()
    _validate_base_url(base)
    caps = data.capabilities or sorted(spec.capabilities)
    invalid = set(caps) - spec.capabilities
    if invalid:
        raise HTTPException(422, f"{spec.label} não oferece: {', '.join(sorted(invalid))}")
    for k in ("name", "provider", "model", "api_version", "temperature", "max_tokens", "timeout_seconds",
              "priority", "is_active", "price_input_per_mtok", "price_output_per_mtok", "price_audio_per_min"):
        setattr(c, k, getattr(data, k))
    c.base_url, c.capabilities = base, caps
    if data.api_key is not None:
        c.api_key_enc = encrypt_secret(data.api_key) if data.api_key else ""
        c.api_key_hint = mask_secret(data.api_key)
    if spec.needs_key and not c.api_key_enc:
        raise HTTPException(422, "API Key obrigatória para este provedor")
    if data.extra_headers is not None:
        c.extra_headers_enc = encrypt_secret(json.dumps(data.extra_headers)) if data.extra_headers else ""


def _get(db: Session, user: User, cid: str) -> AIConnection:
    c = db.get(AIConnection, cid)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "Conexão não encontrada")
    return c


# ------------------------------------------------------------------ rotas
@router.get("/providers")
def providers():
    return [{"key": p.key, "label": p.label, "default_base_url": p.default_base_url,
             "capabilities": sorted(p.capabilities), "needs_key": p.needs_key, "available": p.available,
             "notes": p.notes} for p in PROVIDERS.values()]


@router.get("/connections", response_model=list[ConnectionOut])
def list_connections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AIConnection).where(AIConnection.user_id == user.id)
                      .order_by(AIConnection.priority, AIConnection.created_at))
    return [_out(c) for c in rows]


@router.post("/connections", response_model=ConnectionOut, status_code=201)
def create_connection(data: ConnectionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = AIConnection(user_id=user.id)
    _apply(c, data)
    db.add(c)
    db.commit()
    return _out(c)


@router.put("/connections/{cid}", response_model=ConnectionOut)
def update_connection(cid: str, data: ConnectionIn, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    c = _get(db, user, cid)
    _apply(c, data)
    c.last_test_ok = None
    db.commit()
    return _out(c)


@router.delete("/connections/{cid}", status_code=204)
def delete_connection(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, user, cid)
    for rule in db.scalars(select(AIRoutingRule).where(AIRoutingRule.user_id == user.id)):
        rule.connection_ids = [i for i in rule.connection_ids if i != cid]
    db.delete(c)
    db.commit()


@router.post("/connections/{cid}/test")
def test_connection(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Teste real: lista modelos e, para chat, faz uma chamada mínima."""
    c = _get(db, user, cid)
    info = conn_info(c)
    adapter = adapter_for(c.provider)
    try:
        if CHAT in c.capabilities:
            info.max_tokens = 16
            adapter.chat(info, [{"role": "user", "content": "Responda apenas: ok"}])
            msg = f"Chat respondeu com o modelo {c.model}"
        elif EMBEDDING in c.capabilities and hasattr(adapter, "embed"):
            vec, _ = adapter.embed(info, ["teste"])
            msg = f"Embedding gerado ({len(vec[0])} dimensões)"
        else:
            models = adapter.list_models(info)
            msg = f"Credencial válida ({len(models)} modelos disponíveis)"
        ok = True
    except ProviderError as exc:
        ok, msg = False, str(exc)
    c.last_test_ok, c.last_test_message = ok, msg[:500]
    db.commit()
    return {"ok": ok, "message": msg}


@router.get("/connections/{cid}/models")
def connection_models(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, user, cid)
    try:
        return {"models": adapter_for(c.provider).list_models(conn_info(c))}
    except ProviderError as exc:
        raise HTTPException(502, f"Não foi possível consultar os modelos: {exc}")


class RoutingIn(BaseModel):
    connection_ids: list[str]


@router.get("/routing")
def get_routing(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rules = {r.function: r.connection_ids for r in
             db.scalars(select(AIRoutingRule).where(AIRoutingRule.user_id == user.id))}
    return {f: rules.get(f, []) for f in FUNCTIONS}


@router.put("/routing/{function}")
def set_routing(function: Function, data: RoutingIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    cap = FUNCTIONS[function]
    for cid in data.connection_ids:
        c = _get(db, user, cid)
        if cap not in c.capabilities:
            raise HTTPException(422, f"A conexão '{c.name}' não está habilitada para {cap}")
    rule = db.scalar(select(AIRoutingRule).where(AIRoutingRule.user_id == user.id,
                                                 AIRoutingRule.function == function))
    if not rule:
        rule = AIRoutingRule(user_id=user.id, function=function)
        db.add(rule)
    rule.connection_ids = list(dict.fromkeys(data.connection_ids))
    db.commit()
    return {"function": function, "connection_ids": rule.connection_ids}


@router.get("/usage")
def usage(days: int = 30, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    since = utcnow() - timedelta(days=max(1, min(days, 366)))
    base = select(AIUsage).where(AIUsage.user_id == user.id, AIUsage.created_at >= since)
    agg = lambda *cols: (select(*cols, func.count(), func.sum(AIUsage.input_tokens), func.sum(AIUsage.output_tokens),
                                func.sum(AIUsage.audio_seconds), func.sum(AIUsage.cost_usd))
                         .where(AIUsage.user_id == user.id, AIUsage.created_at >= since).group_by(*cols))

    def rows(*cols):
        return [{**{c.key: v for c, v in zip(cols, r[:len(cols)])}, "requests": r[-5], "input_tokens": r[-4] or 0,
                 "output_tokens": r[-3] or 0, "audio_minutes": round((r[-2] or 0) / 60, 2),
                 "cost_usd": round(r[-1] or 0, 4)} for r in db.execute(agg(*cols))]

    rate = get_settings().usd_brl_rate
    total = sum(r["cost_usd"] for r in rows(AIUsage.function))
    recent = db.scalars(base.order_by(AIUsage.created_at.desc()).limit(50))
    return {
        "days": days, "total_cost_usd": round(total, 4), "total_cost_brl": round(total * rate, 2),
        "usd_brl_rate": rate,
        "by_provider": rows(AIUsage.provider, AIUsage.model),
        "by_function": rows(AIUsage.function),
        "recent": [{"at": u.created_at.isoformat(), "provider": u.provider, "model": u.model,
                    "function": u.function, "cost_usd": u.cost_usd, "success": u.success,
                    "error": u.error, "latency_ms": u.latency_ms, "fallback": bool(u.fallback_from)}
                   for u in recent],
    }
