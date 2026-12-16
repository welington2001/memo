"""Adaptadores por protocolo. Normalizam as respostas para tipos neutros de fornecedor."""
from dataclasses import dataclass, field

import httpx

from app.ai_gateway.providers import PROVIDERS, ProviderSpec

# Substituível nos testes por httpx.MockTransport.
transport: httpx.BaseTransport | None = None


class ProviderError(Exception):
    def __init__(self, message: str, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


@dataclass
class ConnInfo:
    provider: str
    base_url: str
    api_key: str
    model: str
    headers: dict[str, str] = field(default_factory=dict)
    api_version: str = ""
    temperature: float = 0.2
    max_tokens: int = 4096
    timeout: float = 120.0

    @property
    def spec(self) -> ProviderSpec:
        return PROVIDERS[self.provider]


@dataclass
class ChatResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class Segment:
    start: float
    end: float
    text: str
    speaker: str | None = None


@dataclass
class TranscriptResult:
    text: str
    language: str | None
    duration: float
    segments: list[Segment]


def _client(conn: ConnInfo) -> httpx.Client:
    return httpx.Client(timeout=conn.timeout, transport=transport)


def _auth_headers(conn: ConnInfo) -> dict[str, str]:
    h = dict(conn.headers)
    if conn.api_key:
        match conn.spec.auth_header:
            case "Authorization":
                h["Authorization"] = f"Bearer {conn.api_key}"
            case "Token":
                h["Authorization"] = f"Token {conn.api_key}"
            case other:
                h[other] = conn.api_key
    return h


def _url(conn: ConnInfo, path: str) -> str:
    return conn.base_url.rstrip("/") + path


def _check(resp: httpx.Response) -> dict:
    if resp.status_code >= 400:
        retryable = resp.status_code in (408, 409, 425, 429) or resp.status_code >= 500
        try:
            body = resp.json()
            err = body.get("error", body)
            msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        except ValueError:
            msg = resp.text[:300]
        raise ProviderError(f"HTTP {resp.status_code}: {msg}", resp.status_code, retryable)
    return resp.json()


def _send(conn: ConnInfo, method: str, path: str, **kw) -> dict:
    try:
        with _client(conn) as c:
            return _check(c.request(method, _url(conn, path), headers=_auth_headers(conn) | kw.pop("headers", {}), **kw))
    except httpx.TimeoutException as exc:
        raise ProviderError("Tempo limite excedido", None, True) from exc
    except httpx.TransportError as exc:
        raise ProviderError(f"Falha de conexão: {exc.__class__.__name__}", None, True) from exc


# ---------------------------------------------------------------- OpenAI-compatível
class OpenAIAdapter:
    def chat(self, conn: ConnInfo, messages: list[dict], json_mode: bool = False) -> ChatResult:
        body: dict = {"model": conn.model, "messages": messages, "temperature": conn.temperature,
                      "max_tokens": conn.max_tokens}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            data = _send(conn, "POST", "/chat/completions", json=body)
        except ProviderError as exc:
            # Alguns modelos não aceitam response_format/temperature: tenta de novo sem eles.
            if exc.status == 400 and json_mode:
                body.pop("response_format", None)
                data = _send(conn, "POST", "/chat/completions", json=body)
            else:
                raise
        usage = data.get("usage") or {}
        text = (data["choices"][0]["message"].get("content") or "").strip()
        return ChatResult(text, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))

    def transcribe(self, conn: ConnInfo, audio: bytes, filename: str, mime: str, language: str | None) -> TranscriptResult:
        diarize = "diarize" in conn.model
        fmt = "diarized_json" if diarize else "verbose_json"
        form = {"model": conn.model, "response_format": fmt}
        if diarize:
            form["chunking_strategy"] = "auto"
        if language:
            form["language"] = language.split("-")[0]
        files = {"file": (filename, audio, mime)}
        try:
            data = _send(conn, "POST", "/audio/transcriptions", data=form, files=files)
        except ProviderError as exc:
            if exc.status == 400 and not diarize and "format" in str(exc).lower():
                form["response_format"] = "json"
                data = _send(conn, "POST", "/audio/transcriptions", data=form, files=files)
            else:
                raise
        segs = [Segment(float(s.get("start", 0)), float(s.get("end", 0)), (s.get("text") or "").strip(),
                        s.get("speaker")) for s in data.get("segments") or []]
        duration = float(data.get("duration") or (segs[-1].end if segs else 0))
        text = data.get("text") or " ".join(s.text for s in segs)
        if not segs and text:
            segs = [Segment(0.0, duration, text.strip())]
        return TranscriptResult(text.strip(), data.get("language"), duration, segs)

    def embed(self, conn: ConnInfo, texts: list[str]) -> tuple[list[list[float]], int]:
        data = _send(conn, "POST", "/embeddings", json={"model": conn.model, "input": texts})
        items = sorted(data["data"], key=lambda d: d.get("index", 0))
        return [d["embedding"] for d in items], (data.get("usage") or {}).get("prompt_tokens", 0)

    def list_models(self, conn: ConnInfo) -> list[str]:
        data = _send(conn, "GET", "/models")
        return sorted(m.get("id") or m.get("name", "") for m in data.get("data", data.get("models", [])))


# ---------------------------------------------------------------- Anthropic
class AnthropicAdapter:
    def _h(self, conn: ConnInfo) -> dict:
        return {"anthropic-version": conn.api_version or "2023-06-01"}

    def chat(self, conn: ConnInfo, messages: list[dict], json_mode: bool = False) -> ChatResult:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        msgs = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]
        if json_mode:
            system += "\n\nResponda exclusivamente com um objeto JSON válido, sem texto adicional."
        body = {"model": conn.model, "max_tokens": conn.max_tokens, "messages": msgs,
                "temperature": conn.temperature}
        if system:
            body["system"] = system
        data = _send(conn, "POST", "/v1/messages", json=body, headers=self._h(conn))
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
        u = data.get("usage") or {}
        return ChatResult(text, u.get("input_tokens", 0), u.get("output_tokens", 0))

    def list_models(self, conn: ConnInfo) -> list[str]:
        data = _send(conn, "GET", "/v1/models?limit=100", headers=self._h(conn))
        return sorted(m["id"] for m in data.get("data", []))


# ---------------------------------------------------------------- Deepgram
class DeepgramAdapter:
    def transcribe(self, conn: ConnInfo, audio: bytes, filename: str, mime: str, language: str | None) -> TranscriptResult:
        params = {"model": conn.model, "diarize": "true", "punctuate": "true", "utterances": "true",
                  "smart_format": "true"}
        if language:
            params["language"] = language
        else:
            params["detect_language"] = "true"
        data = _send(conn, "POST", "/listen", params=params, content=audio,
                     headers={"Content-Type": mime or "application/octet-stream"})
        res = data.get("results", {})
        segs = [Segment(float(u["start"]), float(u["end"]), u.get("transcript", "").strip(),
                        f"Interlocutor {int(u.get('speaker', 0)) + 1}") for u in res.get("utterances") or []]
        alt = (res.get("channels") or [{}])[0].get("alternatives", [{}])[0]
        lang = (res.get("channels") or [{}])[0].get("detected_language") or language
        return TranscriptResult(alt.get("transcript", " ".join(s.text for s in segs)), lang,
                                float(data.get("metadata", {}).get("duration", 0)), segs)

    def list_models(self, conn: ConnInfo) -> list[str]:
        data = _send(conn, "GET", "/models")
        return sorted({m.get("canonical_name") or m.get("name") for m in data.get("stt", [])} - {None})


ADAPTERS = {"openai": OpenAIAdapter(), "anthropic": AnthropicAdapter(), "deepgram": DeepgramAdapter()}


def adapter_for(provider: str):
    spec = PROVIDERS.get(provider)
    if not spec or not spec.available or spec.protocol not in ADAPTERS:
        raise ProviderError(f"Provedor '{provider}' ainda não suportado")
    return ADAPTERS[spec.protocol]
