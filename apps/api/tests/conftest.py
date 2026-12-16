import json
import os
import tempfile

import httpx
import pytest

_tmp = tempfile.mkdtemp(prefix="memo-test-")
os.environ["MEMO_DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["MEMO_STORAGE_DIR"] = f"{_tmp}/storage"
os.environ["MEMO_ENV"] = "development"

from fastapi.testclient import TestClient  # noqa: E402

from app.ai_gateway import adapters, gateway  # noqa: E402
from app.core.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models_registry import import_all  # noqa: E402

gateway.BACKOFF_BASE_SECONDS = 0

ANALYSIS = {
    "title": "Reunião de integração FloLive",
    "summary": "Discussão sobre a integração com a FloLive no projeto MVNO.",
    "key_points": ["Integração FloLive pendente"],
    "decisions": [{"text": "Usar a API v2 da FloLive", "timestamp": "00:00:20"}],
    "participants": [{"label": "Interlocutor 1", "name": "Rafael"}],
    "tasks": [
        {"title": "Validar integração com a FloLive", "description": "Validar e apresentar o resultado",
         "owner": "Welington", "is_for_user": True, "kind": "solicitacao", "due_date": "2026-12-18",
         "due_text": "até sexta-feira", "priority": "alta", "project": "MVNO", "timestamp": "00:00:10",
         "quote": "Welington, precisamos que você valide a integração", "confidence": "alta"},
        {"title": "Revisar contrato", "owner": "Rafael", "is_for_user": False, "kind": "terceiros",
         "due_date": None, "priority": "media", "timestamp": "00:00:30", "confidence": "media"},
    ],
    "open_questions": [],
}


class FakeProvider:
    """Simula uma API compatível com OpenAI no nível HTTP (somente testes)."""

    def __init__(self):
        self.calls: list[str] = []
        self.fail_next: list[int] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(path)
        if self.fail_next:
            return httpx.Response(self.fail_next.pop(0), json={"error": {"message": "falha simulada"}})
        if path.endswith("/audio/transcriptions"):
            return httpx.Response(200, json={"text": "Welington, precisamos que você valide a integração com a "
                                             "FloLive até sexta-feira.", "language": "portuguese", "duration": 42.0,
                                             "segments": [
                                                 {"start": 0, "end": 12, "text": "Welington, precisamos que você "
                                                  "valide a integração com a FloLive até sexta-feira."},
                                                 {"start": 12, "end": 42, "text": "Decidimos usar a API v2."}]})
        if path.endswith("/chat/completions"):
            body = json.loads(request.content)
            system = body["messages"][0]["content"]
            if "módulo de análise" in system:
                content = json.dumps(ANALYSIS)
            else:
                content = "Você precisa validar a integração com a FloLive até 18/12 [1]."
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                             "usage": {"prompt_tokens": 1000, "completion_tokens": 200}})
        if path.endswith("/embeddings"):
            inputs = json.loads(request.content)["input"]
            vecs = [[1.0 if "FloLive" in t or "flolive" in t.lower() else 0.1, 0.5, 0.2] for t in inputs]
            return httpx.Response(200, json={"data": [{"index": i, "embedding": v} for i, v in enumerate(vecs)],
                                             "usage": {"prompt_tokens": 10}})
        if path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "whisper-large-v3"}, {"id": "modelo-chat"}]})
        return httpx.Response(404, json={"error": {"message": "not found"}})


@pytest.fixture()
def provider():
    fake = FakeProvider()
    adapters.transport = httpx.MockTransport(fake)
    gateway.breaker._fails.clear()
    yield fake
    adapters.transport = None


@pytest.fixture()
def client():
    import_all()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def register(client, email="welington@example.com", name="Welington Silva") -> dict:
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "senha-forte-123", "full_name": name})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def auth(client):
    return register(client)


def add_connection(client, auth, **over) -> dict:
    body = {"name": "Teste", "provider": "custom", "base_url": "https://ia.example.com/v1",
            "api_key": "sk-test-123456789", "model": "modelo-chat",
            "capabilities": ["chat", "transcription", "embedding"],
            "price_input_per_mtok": 1.0, "price_output_per_mtok": 2.0, "price_audio_per_min": 0.006} | over
    r = client.post("/api/v1/ai/connections", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()
