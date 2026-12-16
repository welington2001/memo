"""Assistente conversacional com memória (RAG) e citação das fontes."""
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.prompts import AGENT_SYSTEM
from app.ai_gateway.gateway import AIGateway, AIGatewayError, AINotConfigured
from app.auth.deps import get_current_user
from app.core.db import aware, get_db, utcnow
from app.memory import service as memory
from app.memory.models import AgentConversation, AgentMessage
from app.recordings.models import Recording
from app.tasks.models import Task
from app.users.models import User, UserProfile
from app.workers.pipeline import WEEKDAYS, _profile_context

router = APIRouter(prefix="/agent", tags=["memo"])
HISTORY_TURNS = 8


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: str | None = None
    recording_id: str | None = None


def _context(db: Session, user: User, question: str, recording_id: str | None, tz: ZoneInfo):
    hits = memory.search(db, user.id, question, k=8, recording_id=recording_id)
    rec_ids = {h.chunk.recording_id for h in hits if h.chunk.recording_id}
    recs = {r.id: r for r in db.scalars(select(Recording).where(Recording.id.in_(rec_ids)))} if rec_ids else {}
    sources, blocks = [], []
    for n, h in enumerate(hits, 1):
        rec = recs.get(h.chunk.recording_id)
        when = aware(rec.recorded_at).astimezone(tz).strftime("%d/%m/%Y %H:%M") if rec else ""
        src = {"n": n, "recording_id": rec.id if rec else None, "recording_title": rec.title if rec else "",
               "recorded_at": when, "seconds": h.chunk.start_seconds, "kind": h.chunk.kind,
               "excerpt": h.chunk.text[:300]}
        sources.append(src)
        pos = f" @ {memory.fmt_ts(h.chunk.start_seconds)}" if h.chunk.start_seconds is not None else ""
        blocks.append(f"[{n}] ({h.chunk.kind}) Gravação \"{src['recording_title']}\" de {when}{pos}:\n{h.chunk.text}")
    tasks = db.scalars(select(Task).where(Task.user_id == user.id, Task.is_for_user.is_(True),
                                          Task.status.in_(("pendente", "em_andamento", "aguardando_confirmacao",
                                                           "aguardando_terceiros")))
                       .order_by(Task.due_date.is_(None), Task.due_date).limit(40))
    task_lines = [f"- {t.title} | status: {t.status} | prazo: {t.due_date or t.due_text or 'sem prazo'}"
                  f"{' | origem: ' + memory.fmt_ts(t.source_seconds) if t.source_seconds is not None else ''}"
                  for t in tasks]
    recent = db.scalars(select(Recording).where(Recording.user_id == user.id)
                        .order_by(Recording.recorded_at.desc()).limit(10))
    recent_lines = [f"- {aware(r.recorded_at).astimezone(tz).strftime('%d/%m/%Y %H:%M')} — {r.title} ({r.status})"
                    for r in recent]
    return sources, blocks, task_lines, recent_lines


@router.post("/chat")
def chat(data: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.get(UserProfile, user.id)
    tz = ZoneInfo(profile.timezone if profile else "America/Sao_Paulo")
    if data.conversation_id:
        conv = db.get(AgentConversation, data.conversation_id)
        if not conv or conv.user_id != user.id:
            raise HTTPException(404, "Conversa não encontrada")
    else:
        if data.recording_id:
            rec = db.get(Recording, data.recording_id)
            if not rec or rec.user_id != user.id:
                raise HTTPException(404, "Gravação não encontrada")
        conv = AgentConversation(user_id=user.id, title=data.message[:80], recording_id=data.recording_id)
        db.add(conv)
        db.flush()
    gw = AIGateway(db, user.id)
    if not gw.has("agent"):
        raise HTTPException(409, "Configure uma conexão de IA para o agente na Central de IA.")
    sources, blocks, task_lines, recent_lines = _context(db, user, data.message, conv.recording_id, tz)
    now = utcnow().astimezone(tz)
    system = AGENT_SYSTEM.format(agent_name=profile.agent_name if profile else "Memo")
    if profile and profile.agent_instructions:
        system += f"\n\nPreferências do usuário (seguir quando não conflitarem com as regras acima):\n" \
                  f"{profile.agent_instructions}"
    system += (f"\n\nAgora: {now.strftime('%d/%m/%Y %H:%M')} ({WEEKDAYS[now.weekday()]}), fuso {tz.key}."
               f"\nPerfil do usuário: {_profile_context(profile)}"
               f"\n\nAtividades abertas do usuário:\n{chr(10).join(task_lines) or '- nenhuma'}"
               f"\n\nGravações recentes:\n{chr(10).join(recent_lines) or '- nenhuma'}"
               f"\n\n<memoria>\n{chr(10).join(blocks) or 'Nenhum trecho relevante encontrado.'}\n</memoria>")
    history = list(db.scalars(select(AgentMessage).where(AgentMessage.conversation_id == conv.id)
                              .order_by(AgentMessage.created_at.desc()).limit(HISTORY_TURNS * 2)))[::-1]
    messages = [{"role": "system", "content": system}] + \
               [{"role": m.role, "content": m.content} for m in history] + \
               [{"role": "user", "content": data.message}]
    try:
        result = gw.chat("agent", messages)
    except (AINotConfigured, AIGatewayError) as exc:
        db.rollback()
        raise HTTPException(502, f"Não foi possível obter resposta da IA: {exc}")
    cited = [s for s in sources if f"[{s['n']}]" in result.text]
    db.add(AgentMessage(conversation_id=conv.id, role="user", content=data.message))
    db.add(AgentMessage(conversation_id=conv.id, role="assistant", content=result.text, sources=cited or sources[:3]))
    db.commit()
    return {"conversation_id": conv.id, "answer": result.text, "sources": cited or sources[:3]}


@router.get("/conversations")
def conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AgentConversation).where(AgentConversation.user_id == user.id)
                      .order_by(AgentConversation.created_at.desc()).limit(50))
    return [{"id": c.id, "title": c.title, "recording_id": c.recording_id,
             "created_at": aware(c.created_at).isoformat()} for c in rows]


@router.get("/conversations/{cid}")
def conversation(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = db.get(AgentConversation, cid)
    if not conv or conv.user_id != user.id:
        raise HTTPException(404, "Conversa não encontrada")
    msgs = db.scalars(select(AgentMessage).where(AgentMessage.conversation_id == cid)
                      .order_by(AgentMessage.created_at))
    return {"id": conv.id, "title": conv.title, "messages": [
        {"role": m.role, "content": m.content, "sources": m.sources} for m in msgs]}


@router.delete("/conversations/{cid}", status_code=204)
def delete_conversation(cid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = db.get(AgentConversation, cid)
    if not conv or conv.user_id != user.id:
        raise HTTPException(404, "Conversa não encontrada")
    db.delete(conv)
    db.commit()


@router.get("/search")
def search(q: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Pesquisa global nas memórias (semântica + lexical)."""
    if not q.strip():
        return []
    profile = db.get(UserProfile, user.id)
    tz = ZoneInfo(profile.timezone if profile else "America/Sao_Paulo")
    sources, *_ = _context(db, user, q, None, tz)
    return sources
