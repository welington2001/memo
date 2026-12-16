"""Cenário de sucesso do MVP, de ponta a ponta, com provedor simulado no nível HTTP."""
from sqlalchemy import select

from app.ai_gateway.models import AIConnection
from app.core.db import SessionLocal
from tests.conftest import add_connection, register

AUDIO = b"\x1aE\xdf\xa3" + b"\x00" * 2048  # bytes arbitrários (o provedor é simulado)


def upload(client, auth, **form):
    data = {"mode": "reuniao", "recorded_at": "2026-12-14T13:00:00Z", "duration_seconds": "42"} | form
    return client.post("/api/v1/recordings", headers=auth, data=data,
                       files={"file": ("reuniao.webm", AUDIO, "audio/webm")})


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_auth_and_profile(client):
    auth = register(client)
    assert client.post("/api/v1/auth/register", json={"email": "welington@example.com",
                                                      "password": "senha-forte-123"}).status_code == 409
    bad = client.post("/api/v1/auth/login", data={"username": "welington@example.com", "password": "errada"})
    assert bad.status_code == 401
    ok = client.post("/api/v1/auth/login", data={"username": "welington@example.com", "password": "senha-forte-123"})
    assert ok.status_code == 200
    r = client.put("/api/v1/me/profile", headers=auth, json={"full_name": "Welington Silva", "nicknames": ["Welington"],
                                                             "projects": ["MVNO"], "company": "Acme"})
    assert r.status_code == 200 and r.json()["projects"] == ["MVNO"]
    assert client.get("/api/v1/me", headers=auth).json()["profile"]["company"] == "Acme"
    assert client.get("/api/v1/me").status_code == 401


def test_connection_key_is_encrypted_and_never_returned(client, auth, provider):
    conn = add_connection(client, auth)
    assert "api_key" not in conn and conn["api_key_hint"].endswith("6789")
    with SessionLocal() as db:
        row = db.scalar(select(AIConnection))
        assert "sk-test" not in row.api_key_enc
    t = client.post(f"/api/v1/ai/connections/{conn['id']}/test", headers=auth).json()
    assert t["ok"] is True
    models = client.get(f"/api/v1/ai/connections/{conn['id']}/models", headers=auth).json()["models"]
    assert "whisper-large-v3" in models
    # Edição sem api_key mantém a credencial
    body = {"name": "Renomeada", "provider": "custom", "base_url": "https://ia.example.com/v1", "model": "x",
            "capabilities": ["chat"]}
    r = client.put(f"/api/v1/ai/connections/{conn['id']}", headers=auth, json=body)
    assert r.status_code == 200 and r.json()["api_key_hint"].endswith("6789")


def test_unavailable_provider_and_capability_validation(client, auth):
    r = client.post("/api/v1/ai/connections", headers=auth, json={
        "name": "x", "provider": "assemblyai", "api_key": "k", "model": "best"})
    assert r.status_code == 422
    r = client.post("/api/v1/ai/connections", headers=auth, json={
        "name": "x", "provider": "anthropic", "api_key": "k", "model": "m", "capabilities": ["transcription"]})
    assert r.status_code == 422


def test_full_pipeline_tasks_chat_and_usage(client, auth, provider):
    add_connection(client, auth)
    r = upload(client, auth, client_id="dev-1")
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    # Upload repetido com o mesmo client_id é idempotente
    assert upload(client, auth, client_id="dev-1").json()["id"] == rid

    d = client.get(f"/api/v1/recordings/{rid}", headers=auth).json()
    assert d["status"] == "concluido", d["error"]
    assert d["title"] == "Reunião de integração FloLive"
    assert len(d["segments"]) == 2
    assert d["summary"]["decisions"][0]["seconds"] == 20
    mine = [t for t in d["tasks"] if t["is_for_user"]]
    assert len(mine) == 1 and mine[0]["status"] == "aguardando_confirmacao"
    assert mine[0]["source_seconds"] == 10 and mine[0]["due_date"] == "2026-12-18"

    # Confirmar cria lembrete; descartar remove da lista
    tid = mine[0]["id"]
    assert client.post(f"/api/v1/tasks/{tid}/confirm", headers=auth).json()["status"] == "pendente"
    reminders = client.get("/api/v1/reminders", headers=auth).json()
    assert len(reminders) == 1 and reminders[0]["task_id"] == tid
    other = [t for t in d["tasks"] if not t["is_for_user"]][0]
    client.post(f"/api/v1/tasks/{other['id']}/discard", headers=auth)
    assert all(t["id"] != other["id"] for t in client.get("/api/v1/tasks?scope=all", headers=auth).json())

    # Chat com fontes
    c = client.post("/api/v1/agent/chat", headers=auth, json={"message": "Quais compromissos assumi sobre a FloLive?"})
    assert c.status_code == 200, c.text
    body = c.json()
    assert body["sources"] and body["sources"][0]["recording_id"] == rid
    follow = client.post("/api/v1/agent/chat", headers=auth,
                         json={"message": "E o prazo?", "conversation_id": body["conversation_id"]})
    assert follow.status_code == 200
    conv = client.get(f"/api/v1/agent/conversations/{body['conversation_id']}", headers=auth).json()
    assert len(conv["messages"]) == 4

    # Consumo registrado com custo
    usage = client.get("/api/v1/ai/usage", headers=auth).json()
    assert usage["total_cost_usd"] > 0
    assert {f["function"] for f in usage["by_function"]} >= {"transcription", "analysis", "embedding", "agent"}

    # Reprocessar só a análise não refaz a transcrição
    before = provider.calls.count("/v1/audio/transcriptions")
    client.post(f"/api/v1/recordings/{rid}/reprocess", headers=auth, json={"stages": ["analysis"]})
    d2 = client.get(f"/api/v1/recordings/{rid}", headers=auth).json()
    assert d2["summary_version"] == 2 and provider.calls.count("/v1/audio/transcriptions") == before
    assert any(t["id"] == tid for t in d2["tasks"])  # confirmada é preservada

    # Áudio com token de mídia
    token = client.post(f"/api/v1/recordings/{rid}/media-token", headers=auth).json()["token"]
    assert client.get(f"/api/v1/recordings/{rid}/audio?token={token}").content == AUDIO
    assert client.get(f"/api/v1/recordings/{rid}/audio?token=invalido").status_code == 401

    # Exportações
    srt = client.get(f"/api/v1/recordings/{rid}/export?format=srt", headers=auth).text
    assert "00:00:00,000 --> 00:00:12,000" in srt


def test_fallback_to_second_connection(client, auth, provider):
    a = add_connection(client, auth, name="Primária")
    b = add_connection(client, auth, name="Reserva", base_url="https://reserva.example.com/v1")
    client.put("/api/v1/ai/routing/transcription", headers=auth, json={"connection_ids": [a["id"], b["id"]]})
    provider.fail_next = [503, 503]  # esgota as tentativas da primária
    rid = upload(client, auth).json()["id"]
    assert client.get(f"/api/v1/recordings/{rid}", headers=auth).json()["status"] == "concluido"
    recent = client.get("/api/v1/ai/usage", headers=auth).json()["recent"]
    assert any(u["fallback"] and u["success"] for u in recent)
    assert sum(1 for u in recent if not u["success"]) == 2


def test_missing_ai_configuration_fails_clearly(client, auth):
    rid = upload(client, auth).json()["id"]
    d = client.get(f"/api/v1/recordings/{rid}", headers=auth).json()
    assert d["status"] == "falha" and "Central de IA" in d["error"]


def test_user_isolation(client, provider):
    a = register(client, "a@example.com")
    b = register(client, "b@example.com")
    add_connection(client, a)
    conn_b = add_connection(client, b)
    rid = upload(client, a).json()["id"]
    assert client.get(f"/api/v1/recordings/{rid}", headers=b).status_code == 404
    assert client.delete(f"/api/v1/recordings/{rid}", headers=b).status_code == 404
    assert client.get("/api/v1/recordings", headers=b).json() == []
    assert client.get("/api/v1/tasks?scope=all", headers=b).json() == []
    assert client.post(f"/api/v1/ai/connections/{conn_b['id']}/test", headers=a).status_code == 404
    token_a = client.post(f"/api/v1/recordings/{rid}/media-token", headers=a).json()["token"]
    other = upload(client, b).json()["id"]
    assert client.get(f"/api/v1/recordings/{other}/audio?token={token_a}").status_code == 403
    hits = client.get("/api/v1/agent/search?q=FloLive", headers=b).json()
    assert all(h["recording_id"] != rid for h in hits)


def test_delete_recording_and_account(client, auth, provider):
    add_connection(client, auth)
    rid = upload(client, auth).json()["id"]
    assert client.get("/api/v1/agent/search?q=FloLive", headers=auth).json()
    assert client.delete(f"/api/v1/recordings/{rid}", headers=auth).status_code == 204
    assert client.get("/api/v1/agent/search?q=FloLive", headers=auth).json() == []
    assert client.get("/api/v1/tasks?scope=all", headers=auth).json() == []

    upload(client, auth)
    export = client.get("/api/v1/account/export", headers=auth).json()
    assert export["recordings"] and "sk-test" not in str(export)
    assert client.post("/api/v1/account/delete", headers=auth, json={"password": "errada"}).status_code == 403
    assert client.post("/api/v1/account/delete", headers=auth, json={"password": "senha-forte-123"}).status_code == 204
    assert client.get("/api/v1/me", headers=auth).status_code == 401
