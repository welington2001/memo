"""Indexação e recuperação de memórias (busca semântica via embeddings + busca lexical)."""
import math
import re
import unicodedata
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai_gateway.gateway import AIGateway
from app.memory.models import MemoryChunk
from app.recordings.models import Recording

CHUNK_CHARS = 1200
_STOP = set("a o e de da do das dos em no na nos nas um uma que para por com se os as ao à é eu você ele ela "
            "isso esse essa este esta foi ser ter mais mas como qual quais quando onde me meu minha".split())


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


def terms(text: str) -> set[str]:
    return {t for t in re.findall(r"\w+", fold(text)) if len(t) > 2 and t not in _STOP}


def fmt_ts(seconds: float | None) -> str:
    s = int(seconds or 0)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def chunk_segments(rec: Recording) -> list[tuple[str, float, float]]:
    chunks, buf, start, end = [], [], None, 0.0
    for s in rec.segments:
        speaker = rec.speaker_names.get(s.speaker, s.speaker) if s.speaker else None
        line = f"[{fmt_ts(s.start)}] {speaker + ': ' if speaker else ''}{s.text}"
        if start is None:
            start = s.start
        buf.append(line)
        end = s.end
        if sum(len(b) for b in buf) >= CHUNK_CHARS:
            chunks.append(("\n".join(buf), start, end))
            buf, start = [], None
    if buf:
        chunks.append(("\n".join(buf), start or 0.0, end))
    return chunks


def index_recording(db: Session, rec: Recording, analysis: dict | None) -> int:
    db.execute(delete(MemoryChunk).where(MemoryChunk.recording_id == rec.id))
    items: list[MemoryChunk] = [MemoryChunk(user_id=rec.user_id, recording_id=rec.id, kind="transcript", text=t,
                                            start_seconds=a, end_seconds=b) for t, a, b in chunk_segments(rec)]
    if analysis:
        if analysis.get("summary"):
            items.append(MemoryChunk(user_id=rec.user_id, recording_id=rec.id, kind="summary",
                                     text=f"Resumo de '{rec.title}': {analysis['summary']}"))
        for d in analysis.get("decisions", []):
            items.append(MemoryChunk(user_id=rec.user_id, recording_id=rec.id, kind="decision",
                                     text=f"Decisão: {d.get('text', '')}", start_seconds=d.get("seconds")))
    gw = AIGateway(db, rec.user_id, rec.id)
    if items and gw.has("embedding"):
        model = gw.connections_for("embedding")[0].model
        for i in range(0, len(items), 64):
            batch = items[i:i + 64]
            for item, vec in zip(batch, gw.embed([it.text for it in batch])):
                item.embedding, item.embedding_model = vec, model
    db.add_all(items)
    db.commit()
    return len(items)


@dataclass
class Hit:
    chunk: MemoryChunk
    score: float


def _cos(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def search(db: Session, user_id: str, query: str, k: int = 8, recording_id: str | None = None) -> list[Hit]:
    """Busca híbrida: similaridade semântica (se houver embeddings) + sobreposição de termos."""
    stmt = select(MemoryChunk).where(MemoryChunk.user_id == user_id)
    if recording_id:
        stmt = stmt.where(MemoryChunk.recording_id == recording_id)
    chunks = list(db.scalars(stmt))
    if not chunks:
        return []
    qvec, model = None, ""
    gw = AIGateway(db, user_id)
    if gw.has("embedding") and any(c.embedding is not None for c in chunks):
        try:
            model = gw.connections_for("embedding")[0].model
            qvec = gw.embed([query])[0]
        except Exception:  # sem embeddings, a busca lexical continua funcionando
            qvec = None
    q = terms(query)
    hits = []
    for c in chunks:
        lex = len(q & terms(c.text)) / (len(q) or 1)
        sem = _cos(qvec, c.embedding) if qvec is not None and c.embedding is not None \
            and c.embedding_model == model else 0.0
        score = 0.7 * sem + 0.3 * lex if qvec is not None else lex
        if c.kind in ("summary", "decision"):
            score *= 1.1
        hits.append(Hit(c, score))
    hits.sort(key=lambda h: h.score, reverse=True)
    return [h for h in hits[:k] if h.score > 0] or ([] if q else hits[:k])
