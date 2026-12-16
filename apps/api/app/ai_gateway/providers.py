"""Catálogo de provedores. `available=False` = ainda sem adaptador (não é exibido como funcional)."""
from dataclasses import dataclass, field

CHAT, TRANSCRIPTION, EMBEDDING = "chat", "transcription", "embedding"
FUNCTIONS = {"transcription": TRANSCRIPTION, "analysis": CHAT, "agent": CHAT, "embedding": EMBEDDING}


@dataclass(frozen=True)
class ProviderSpec:
    key: str
    label: str
    protocol: str  # openai | anthropic | deepgram
    default_base_url: str
    capabilities: frozenset[str]
    needs_key: bool = True
    auth_header: str = "Authorization"  # Authorization (Bearer) | api-key | x-api-key | Token
    available: bool = True
    notes: str = ""
    model_hints: dict[str, str] = field(default_factory=dict)


_ALL = frozenset({CHAT, TRANSCRIPTION, EMBEDDING})

PROVIDERS: dict[str, ProviderSpec] = {p.key: p for p in [
    ProviderSpec("openai", "OpenAI", "openai", "https://api.openai.com/v1", _ALL),
    ProviderSpec("anthropic", "Anthropic Claude", "anthropic", "https://api.anthropic.com", frozenset({CHAT}),
                 auth_header="x-api-key"),
    ProviderSpec("gemini", "Google Gemini", "openai",
                 "https://generativelanguage.googleapis.com/v1beta/openai", frozenset({CHAT, EMBEDDING}),
                 notes="Usa o endpoint compatível com OpenAI do Gemini."),
    ProviderSpec("groq", "Groq", "openai", "https://api.groq.com/openai/v1", frozenset({CHAT, TRANSCRIPTION})),
    ProviderSpec("deepseek", "DeepSeek", "openai", "https://api.deepseek.com/v1", frozenset({CHAT})),
    ProviderSpec("mistral", "Mistral AI", "openai", "https://api.mistral.ai/v1", frozenset({CHAT, EMBEDDING})),
    ProviderSpec("openrouter", "OpenRouter", "openai", "https://openrouter.ai/api/v1", frozenset({CHAT})),
    ProviderSpec("azure_openai", "Azure OpenAI", "openai", "https://SEU-RECURSO.openai.azure.com/openai/v1", _ALL,
                 auth_header="api-key", notes="Informe a URL do seu recurso (API v1)."),
    ProviderSpec("deepgram", "Deepgram", "deepgram", "https://api.deepgram.com/v1", frozenset({TRANSCRIPTION}),
                 auth_header="Token", notes="Transcrição com separação de interlocutores."),
    ProviderSpec("ollama", "Ollama (via API)", "openai", "http://localhost:11434/v1", frozenset({CHAT, EMBEDDING}),
                 needs_key=False),
    ProviderSpec("lmstudio", "LM Studio (via API)", "openai", "http://localhost:1234/v1",
                 frozenset({CHAT, EMBEDDING}), needs_key=False),
    ProviderSpec("omniroute", "OmniRoute", "openai", "", _ALL, notes="Roteador compatível com OpenAI."),
    ProviderSpec("custom", "API personalizada (padrão OpenAI)", "openai", "", _ALL, needs_key=False),
    # Ainda sem adaptador próprio — planejados (ver BACKLOG.md):
    ProviderSpec("assemblyai", "AssemblyAI", "assemblyai", "https://api.assemblyai.com/v2",
                 frozenset({TRANSCRIPTION}), available=False),
    ProviderSpec("elevenlabs", "ElevenLabs", "elevenlabs", "https://api.elevenlabs.io/v1",
                 frozenset({TRANSCRIPTION}), available=False),
    ProviderSpec("bedrock", "AWS Bedrock", "bedrock", "", frozenset({CHAT, EMBEDDING}), available=False),
]}
