"""Direitos do titular (LGPD): exportar e excluir todos os dados."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_gateway.models import AIConnection, AIUsage
from app.auth.deps import get_current_user
from app.core import storage
from app.core.db import get_db
from app.core.security import verify_password
from app.memory.models import AgentConversation, AgentMessage
from app.recordings.models import Recording
from app.tasks.models import Reminder, Task
from app.users.models import User, UserProfile
from app.users.router import ProfileIO

router = APIRouter(prefix="/account", tags=["conta"])


@router.get("/export")
def export_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    def rows(model, *where):
        return list(db.scalars(select(model).where(*where)))

    recs = rows(Recording, Recording.user_id == user.id)
    convs = rows(AgentConversation, AgentConversation.user_id == user.id)
    profile = db.get(UserProfile, user.id)
    data = {
        "user": {"id": user.id, "email": user.email, "created_at": user.created_at.isoformat()},
        "profile": ProfileIO.model_validate(profile).model_dump() if profile else None,
        "recordings": [{"id": r.id, "title": r.title, "mode": r.mode, "recorded_at": r.recorded_at.isoformat(),
                        "transcript": r.transcript_text, "speaker_names": r.speaker_names,
                        "segments": [{"start": s.start, "end": s.end, "speaker": s.speaker, "text": s.text}
                                     for s in r.segments],
                        "summaries": [{"version": s.version, "content": s.content, "model": s.model}
                                      for s in r.summaries]} for r in recs],
        "tasks": [{"id": t.id, "title": t.title, "status": t.status, "due_date": str(t.due_date or ""),
                   "owner": t.owner, "recording_id": t.recording_id, "history": t.history}
                  for t in rows(Task, Task.user_id == user.id)],
        "conversations": [{"title": c.title, "messages": [{"role": m.role, "content": m.content} for m in
                                                          rows(AgentMessage, AgentMessage.conversation_id == c.id)]}
                          for c in convs],
        "ai_connections": [{"name": c.name, "provider": c.provider, "model": c.model}  # sem credenciais
                           for c in rows(AIConnection, AIConnection.user_id == user.id)],
        "ai_usage": [{"at": u.created_at.isoformat(), "provider": u.provider, "model": u.model,
                      "function": u.function, "cost_usd": u.cost_usd} for u in rows(AIUsage, AIUsage.user_id == user.id)],
        "reminders": [{"title": r.title, "remind_at": r.remind_at.isoformat()}
                      for r in rows(Reminder, Reminder.user_id == user.id)],
    }
    return JSONResponse(data, headers={"Content-Disposition": 'attachment; filename="memo-meus-dados.json"'})


class DeleteIn(BaseModel):
    password: str


@router.post("/delete", status_code=204)
def delete_account(data: DeleteIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Exclusão definitiva: conta, gravações, áudios, transcrições, memórias, atividades e credenciais."""
    if not verify_password(data.password, user.password_hash):
        raise HTTPException(403, "Senha incorreta")
    uid = user.id
    db.delete(user)  # FKs com ON DELETE CASCADE removem todos os dados derivados
    db.commit()
    storage.delete_prefix(uid)
