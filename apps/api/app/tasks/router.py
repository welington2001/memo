from datetime import date, datetime, time
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.core.db import aware, get_db, utcnow
from app.tasks.models import TASK_KINDS, TASK_STATUSES, Reminder, Task
from app.users.models import User, UserProfile

router = APIRouter(tags=["atividades"])
OPEN = ("pendente", "em_andamento", "aguardando_terceiros", "aguardando_confirmacao")
Status = Literal[TASK_STATUSES]  # type: ignore[valid-type]
Priority = Literal["alta", "media", "baixa"]


class TaskOut(BaseModel):
    id: str
    title: str
    description: str
    owner: str
    is_for_user: bool
    kind: str
    status: str
    priority: str
    project: str
    due_date: date | None
    due_text: str
    overdue: bool
    confidence: str
    ai_suggested: bool
    recording_id: str | None
    recording_title: str | None = None
    source_seconds: float | None
    source_quote: str
    created_at: datetime
    history: list

    @classmethod
    def from_task(cls, t: Task, recording_title: str | None = None) -> "TaskOut":
        overdue = bool(t.due_date and t.status in OPEN and t.due_date < date.today())
        return cls(**{k: getattr(t, k) for k in cls.model_fields
                      if k not in ("overdue", "recording_title", "created_at")},
                   overdue=overdue, recording_title=recording_title, created_at=aware(t.created_at))


def _get(db: Session, user: User, tid: str) -> Task:
    t = db.get(Task, tid)
    if not t or t.user_id != user.id:
        raise HTTPException(404, "Atividade não encontrada")
    return t


def _track(t: Task, field: str, new):
    old = getattr(t, field)
    if old != new:
        t.history = [*t.history, {"at": utcnow().isoformat(), "field": field,
                                  "from": str(old) if old is not None else None,
                                  "to": str(new) if new is not None else None}]
        setattr(t, field, new)


def _sync_reminder(db: Session, user: User, t: Task):
    """Atividade aberta com prazo recebe lembrete às 9h (fuso do usuário) do dia do prazo."""
    existing = db.scalar(select(Reminder).where(Reminder.task_id == t.id, Reminder.delivered_at.is_(None)))
    wants = t.due_date and t.is_for_user and t.status in ("pendente", "em_andamento")
    if not wants:
        if existing:
            db.delete(existing)
        return
    p = db.get(UserProfile, user.id)
    tz = ZoneInfo(p.timezone if p else "America/Sao_Paulo")
    at = datetime.combine(t.due_date, time(9, 0), tzinfo=tz)
    if existing:
        existing.remind_at, existing.title = at, f"Prazo hoje: {t.title}"
    else:
        db.add(Reminder(user_id=user.id, task_id=t.id, title=f"Prazo hoje: {t.title}", remind_at=at))


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(status: str | None = None, scope: Literal["mine", "others", "all"] = "mine",
               recording_id: str | None = None, open_only: bool = False,
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.recordings.models import Recording

    stmt = select(Task, Recording.title).outerjoin(Recording, Recording.id == Task.recording_id) \
        .where(Task.user_id == user.id, Task.status != "descartada")
    if scope != "all":
        stmt = stmt.where(Task.is_for_user.is_(scope == "mine"))
    if status:
        stmt = stmt.where(Task.status.in_(status.split(",")))
    if open_only:
        stmt = stmt.where(Task.status.in_(OPEN))
    if recording_id:
        stmt = stmt.where(Task.recording_id == recording_id)
    rows = db.execute(stmt.order_by(Task.due_date.is_(None), Task.due_date, Task.created_at.desc()))
    return [TaskOut.from_task(t, title) for t, title in rows]


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = ""
    owner: str = ""
    is_for_user: bool = True
    kind: Literal[TASK_KINDS] = "solicitacao"  # type: ignore[valid-type]
    status: Status = "pendente"
    priority: Priority = "media"
    project: str = ""
    due_date: date | None = None


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(data: TaskIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = Task(user_id=user.id, **data.model_dump())
    db.add(t)
    db.flush()
    _sync_reminder(db, user, t)
    db.commit()
    return TaskOut.from_task(t)


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    owner: str | None = None
    status: Status | None = None
    priority: Priority | None = None
    project: str | None = None
    due_date: date | None = None
    clear_due_date: bool = False
    is_for_user: bool | None = None


@router.patch("/tasks/{tid}", response_model=TaskOut)
def patch_task(tid: str, data: TaskPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _get(db, user, tid)
    for k, v in data.model_dump(exclude={"clear_due_date"}, exclude_none=True).items():
        _track(t, k, v)
    if data.clear_due_date:
        _track(t, "due_date", None)
    if data.status:
        t.completed_at = utcnow() if data.status == "concluida" else None
    _sync_reminder(db, user, t)
    db.commit()
    return TaskOut.from_task(t)


@router.post("/tasks/{tid}/confirm", response_model=TaskOut)
def confirm(tid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _get(db, user, tid)
    _track(t, "status", "pendente")
    _track(t, "is_for_user", True)
    _sync_reminder(db, user, t)
    db.commit()
    return TaskOut.from_task(t)


@router.post("/tasks/{tid}/discard", response_model=TaskOut)
def discard(tid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _get(db, user, tid)
    _track(t, "status", "descartada")
    _sync_reminder(db, user, t)
    db.commit()
    return TaskOut.from_task(t)


@router.delete("/tasks/{tid}", status_code=204)
def delete_task(tid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_get(db, user, tid))
    db.commit()


# ------------------------------------------------------------------ lembretes
class ReminderIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    remind_at: datetime
    task_id: str | None = None


def _rem(r: Reminder) -> dict:
    return {"id": r.id, "title": r.title, "remind_at": aware(r.remind_at).isoformat(), "task_id": r.task_id,
            "delivered": r.delivered_at is not None}


@router.get("/reminders")
def list_reminders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Reminder).where(Reminder.user_id == user.id, Reminder.delivered_at.is_(None))
                      .order_by(Reminder.remind_at))
    return [_rem(r) for r in rows]


@router.post("/reminders", status_code=201)
def create_reminder(data: ReminderIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if data.task_id:
        _get(db, user, data.task_id)
    if data.remind_at.tzinfo is None:
        raise HTTPException(422, "Informe o fuso horário em remind_at")
    r = Reminder(user_id=user.id, title=data.title, remind_at=data.remind_at, task_id=data.task_id)
    db.add(r)
    db.commit()
    return _rem(r)


@router.delete("/reminders/{rid}", status_code=204)
def delete_reminder(rid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reminder, rid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Lembrete não encontrado")
    db.delete(r)
    db.commit()


@router.post("/reminders/due")
def due_reminders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Entrega lembretes vencidos (marca como entregues). Web consulta periodicamente; push mobile no roadmap."""
    now = utcnow()
    due = [r for r in db.scalars(select(Reminder).where(Reminder.user_id == user.id,
                                                        Reminder.delivered_at.is_(None)))
           if aware(r.remind_at) <= now]
    for r in due:
        r.delivered_at = now
    db.commit()
    return [_rem(r) for r in due]
