import json
from datetime import datetime
from typing import Literal

import jwt
from fastapi import (APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile)
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.core import storage
from app.core.config import get_settings
from app.core.db import aware, get_db, new_id, utcnow
from app.core.security import create_token, decode_token
from app.memory.service import fmt_ts
from app.recordings.models import MODES, Recording, RecordingMarker
from app.tasks.models import Task
from app.tasks.router import TaskOut
from app.users.models import User
from app.workers.dispatch import enqueue

router = APIRouter(prefix="/recordings", tags=["gravações"])
ALLOWED_PREFIXES = ("audio/", "video/")
EXT = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav",
       "audio/x-wav": "wav", "audio/aac": "aac", "audio/flac": "flac", "video/mp4": "mp4", "video/webm": "webm",
       "audio/x-m4a": "m4a", "video/quicktime": "mov"}


def _get(db: Session, user: User, rid: str) -> Recording:
    rec = db.get(Recording, rid)
    if not rec or rec.user_id != user.id:
        raise HTTPException(404, "Gravação não encontrada")
    return rec


class RecordingOut(BaseModel):
    id: str
    title: str
    mode: str
    recorded_at: datetime
    duration_seconds: float
    status: str
    error: str
    language: str | None
    audio_bytes: int
    created_at: datetime
    pending_tasks: int = 0


def _out(rec: Recording, pending: int = 0) -> RecordingOut:
    return RecordingOut(id=rec.id, title=rec.title, mode=rec.mode, recorded_at=aware(rec.recorded_at),
                        duration_seconds=rec.duration_seconds, status=rec.status, error=rec.error,
                        language=rec.language, audio_bytes=rec.audio_bytes, created_at=aware(rec.created_at),
                        pending_tasks=pending)


@router.post("", response_model=RecordingOut, status_code=201)
async def upload(background: BackgroundTasks, file: UploadFile = File(...), title: str = Form(""),
                 mode: str = Form("reuniao"), recorded_at: datetime | None = Form(None),
                 duration_seconds: float = Form(0), client_id: str | None = Form(None),
                 markers: str = Form("[]"),
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if client_id:  # upload retomado/duplicado: devolve a gravação existente
        existing = db.scalar(select(Recording).where(Recording.user_id == user.id, Recording.client_id == client_id))
        if existing:
            return _out(existing)
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if not mime.startswith(ALLOWED_PREFIXES):
        raise HTTPException(415, "Envie um arquivo de áudio ou vídeo")
    if mode not in MODES:
        raise HTTPException(422, "Modo de gravação inválido")
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Arquivo maior que {get_settings().max_upload_mb} MB")
    if not data:
        raise HTTPException(422, "Arquivo vazio")
    rid = new_id()
    key = f"{user.id}/{rid}.{EXT.get(mime, 'bin')}"
    storage.save(key, data)
    when = aware(recorded_at) if recorded_at else utcnow()
    rec = Recording(id=rid, user_id=user.id, client_id=client_id, mode=mode, recorded_at=when,
                    title=title.strip()[:300] or f"Gravação {when.astimezone().strftime('%d/%m/%Y %H:%M')}",
                    duration_seconds=max(0.0, duration_seconds), audio_key=key, audio_mime=mime,
                    audio_bytes=len(data))
    try:
        for m in json.loads(markers)[:500]:
            rec.markers.append(RecordingMarker(at_seconds=float(m.get("at", 0)), note=str(m.get("note", ""))[:2000]))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(422, "Marcadores inválidos")
    db.add(rec)
    db.commit()
    enqueue(background, rec.id)
    return _out(rec)


@router.get("", response_model=list[RecordingOut])
def list_recordings(q: str = "", limit: int = Query(100, le=500), user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    stmt = select(Recording).where(Recording.user_id == user.id)
    if q:
        stmt = stmt.where(Recording.title.ilike(f"%{q}%"))
    recs = list(db.scalars(stmt.order_by(Recording.recorded_at.desc()).limit(limit)))
    pending: dict[str, int] = {}
    for t in db.scalars(select(Task).where(Task.user_id == user.id, Task.status == "aguardando_confirmacao")):
        pending[t.recording_id] = pending.get(t.recording_id, 0) + 1
    return [_out(r, pending.get(r.id, 0)) for r in recs]


@router.get("/{rid}")
def detail(rid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rec = _get(db, user, rid)
    tasks = db.scalars(select(Task).where(Task.recording_id == rid).order_by(Task.source_seconds))
    latest = rec.summaries[-1] if rec.summaries else None
    return {
        **_out(rec).model_dump(mode="json"),
        "speaker_names": rec.speaker_names,
        "segments": [{"start": s.start, "end": s.end, "speaker": s.speaker, "text": s.text} for s in rec.segments],
        "summary": latest.content if latest else None,
        "summary_version": latest.version if latest else 0,
        "summary_model": latest.model if latest else "",
        "summary_versions": [{"version": s.version, "template": s.template, "model": s.model,
                              "created_at": aware(s.created_at).isoformat()} for s in rec.summaries],
        "markers": [{"id": m.id, "at": m.at_seconds, "note": m.note} for m in rec.markers],
        "tasks": [TaskOut.from_task(t).model_dump(mode="json") for t in tasks],
    }


@router.get("/{rid}/summaries/{version}")
def summary_version(rid: str, version: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rec = _get(db, user, rid)
    for s in rec.summaries:
        if s.version == version:
            return {"version": s.version, "template": s.template, "model": s.model, "content": s.content}
    raise HTTPException(404, "Versão não encontrada")


class RecordingPatch(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    mode: Literal[MODES] | None = None  # type: ignore[valid-type]
    speaker_names: dict[str, str] | None = None


@router.patch("/{rid}", response_model=RecordingOut)
def patch(rid: str, data: RecordingPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rec = _get(db, user, rid)
    if data.title is not None:
        rec.title = data.title.strip() or rec.title
    if data.mode is not None:
        rec.mode = data.mode
    if data.speaker_names is not None:
        rec.speaker_names = {k[:80]: v.strip()[:80] for k, v in data.speaker_names.items() if v.strip()}
    db.commit()
    return _out(rec)


class MarkerIn(BaseModel):
    at: float = Field(ge=0)
    note: str = Field(default="", max_length=2000)


@router.post("/{rid}/markers", status_code=201)
def add_marker(rid: str, data: MarkerIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rec = _get(db, user, rid)
    m = RecordingMarker(recording_id=rec.id, at_seconds=data.at, note=data.note)
    db.add(m)
    db.commit()
    return {"id": m.id, "at": m.at_seconds, "note": m.note}


class ReprocessIn(BaseModel):
    stages: list[Literal["transcription", "analysis", "memory"]] = Field(min_length=1)
    template: str | None = Field(default=None, max_length=40)


@router.post("/{rid}/reprocess", response_model=RecordingOut)
def reprocess(rid: str, data: ReprocessIn, background: BackgroundTasks, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    rec = _get(db, user, rid)
    if rec.status in ("transcrevendo", "analisando", "atualizando_memoria"):
        raise HTTPException(409, "A gravação já está sendo processada")
    rec.status, rec.error = "na_fila", ""
    db.commit()
    enqueue(background, rec.id, tuple(data.stages), data.template)
    return _out(rec)


@router.post("/{rid}/media-token")
def media_token(rid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Token curto, restrito a uma gravação, para o player de áudio (que não envia cabeçalhos)."""
    rec = _get(db, user, rid)
    return {"token": create_token(user.id, scope="media", minutes=get_settings().media_token_minutes, rid=rec.id)}


@router.get("/{rid}/audio")
def audio(rid: str, token: str):
    try:
        payload = decode_token(token, scope="media")
    except jwt.PyJWTError:
        raise HTTPException(401, "Link de áudio expirado")
    if payload.get("rid") != rid:
        raise HTTPException(403, "Token não corresponde à gravação")
    from app.core.db import SessionLocal

    with SessionLocal() as db:
        rec = db.get(Recording, rid)
        if not rec or rec.user_id != payload["sub"]:
            raise HTTPException(404, "Gravação não encontrada")
        return FileResponse(storage.local_path(rec.audio_key), media_type=rec.audio_mime,
                            headers={"Cache-Control": "private, max-age=600"})


@router.delete("/{rid}", status_code=204)
def delete_recording(rid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Exclui áudio, transcrição, resumos, atividades e memórias derivadas (cascata)."""
    rec = _get(db, user, rid)
    key = rec.audio_key
    db.delete(rec)
    db.commit()
    storage.delete(key)


def _srt_ts(s: float, sep: str) -> str:
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d}{sep}{ms % 1000:03d}"


@router.get("/{rid}/export")
def export(rid: str, format: Literal["txt", "md", "srt", "vtt", "json"] = "txt",
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rec = _get(db, user, rid)
    name = lambda s: rec.speaker_names.get(s.speaker, s.speaker) if s.speaker else ""
    summary = rec.summaries[-1].content if rec.summaries else {}
    if format == "json":
        body = json.dumps({"title": rec.title, "recorded_at": aware(rec.recorded_at).isoformat(), "summary": summary,
                           "segments": [{"start": s.start, "end": s.end, "speaker": name(s), "text": s.text}
                                        for s in rec.segments]}, ensure_ascii=False, indent=2)
        media = "application/json"
    elif format in ("srt", "vtt"):
        sep = "," if format == "srt" else "."
        blocks = [f"{i}\n{_srt_ts(s.start, sep)} --> {_srt_ts(s.end, sep)}\n{(name(s) + ': ') if name(s) else ''}{s.text}"
                  for i, s in enumerate(rec.segments, 1)]
        body = ("WEBVTT\n\n" if format == "vtt" else "") + "\n\n".join(blocks) + "\n"
        media = "text/plain"
    else:
        lines = [f"[{fmt_ts(s.start)}] {(name(s) + ': ') if name(s) else ''}{s.text}" for s in rec.segments]
        if format == "md":
            head = f"# {rec.title}\n\n_{aware(rec.recorded_at).strftime('%d/%m/%Y %H:%M')}_\n\n"
            if summary.get("summary"):
                head += f"## Resumo\n\n{summary['summary']}\n\n"
            if summary.get("decisions"):
                head += "## Decisões\n\n" + "\n".join(f"- {d.get('text')}" for d in summary["decisions"]) + "\n\n"
            body = head + "## Transcrição\n\n" + "\n\n".join(lines) + "\n"
            media = "text/markdown"
        else:
            body, media = "\n".join(lines) + "\n", "text/plain"
    fname = f"memo-{rec.id[:8]}.{format}"
    return PlainTextResponse(body, media_type=f"{media}; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})
