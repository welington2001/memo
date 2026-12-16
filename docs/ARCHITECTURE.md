# Arquitetura — Memo

## Visão geral

```mermaid
flowchart TD
    W[Web / PWA] --> API[FastAPI — monólito modular]
    M[Flutter - planejado] --> API
    API --> DB[(PostgreSQL + pgvector)]
    API -->|Celery / Redis| WK[Workers: pipeline]
    WK --> GW[Memo AI Gateway]
    API --> GW
    GW --> P1[OpenAI-compatível: OpenAI, Groq, Gemini, DeepSeek, Mistral, OpenRouter, Azure, Ollama, LM Studio, OmniRoute, custom]
    GW --> P2[Anthropic]
    GW --> P3[Deepgram]
    WK --> ST[(Áudio: disco local → R2/MinIO)]
```

## Módulos (`apps/api/app`)

| Módulo | Responsabilidade |
|---|---|
| `core` | config, banco (tipos portáveis, `EmbeddingVector`), segurança (Argon2, JWT, Fernet), storage |
| `auth`, `users` | conta, login, perfil do usuário e preferências do agente |
| `ai_gateway` | catálogo de provedores, adaptadores por protocolo, gateway (roteamento, retry, fallback, breaker, custos), Central de IA |
| `recordings` | upload idempotente, detalhe, player com token de mídia, marcadores, reprocessamento, exportação |
| `workers` | pipeline transcrição → análise → memória; despacho Celery ou background |
| `tasks` | atividades, histórico de alterações, lembretes |
| `memory` | chunks com origem (gravação + segundo), embeddings, busca híbrida |
| `agent` | prompts e chat com RAG e citações |
| `account` | exportação e exclusão (LGPD) |

## Pipeline

Estados: `na_fila → transcrevendo → analisando → atualizando_memoria → concluido | falha`.
No cliente: `aguardando_sincronizacao → enviando` (fila IndexedDB).

- Cada etapa grava um carimbo (`transcribed_at`, `analyzed_at`, `indexed_at`). Reexecutar só refaz o que falta,
  ou o que for pedido explicitamente; transcrição nova invalida as etapas seguintes.
- Reanálise cria nova versão em `summaries` e substitui apenas sugestões **não confirmadas**.
- A transcrição original (`transcript_text`, `transcription_segments`) nunca é sobrescrita pela IA.
- Gravações acima de ~90 mil caracteres de transcrição passam por map-reduce antes da análise.

## Memória (RAG)

`memory_chunks`: janelas de ~1200 caracteres da transcrição (com `[HH:MM:SS]` e interlocutor), resumo e decisões.
Embeddings opcionais guardam `embedding_model`; a busca só compara vetores do mesmo modelo. Score híbrido:
`0,7·cosseno + 0,3·sobreposição de termos` (sem embeddings, só lexical, com remoção de acentos e stopwords).
Excluir uma gravação remove em cascata chunks, atividades e resumos (FK `ON DELETE CASCADE`).

## Decisões (ADRs resumidos)

- **ADR-001 Monólito modular + workers.** Como pedido; módulos já isolados para extração futura.
- **ADR-002 Adaptadores próprios em vez de LiteLLM (por ora).** Três protocolos cobrem 13 provedores com ~250 linhas,
  sem dependência pesada, com controle total de custos/fallback. LiteLLM pode entrar como adaptador extra.
- **ADR-003 JWT próprio no MVP, Keycloak depois.** Keycloak adiciona um serviço com estado e configuração de realm;
  a dependência `get_current_user` é o único ponto a trocar por validação OIDC.
- **ADR-004 SQLite em dev/testes, PostgreSQL+pgvector em produção.** `EmbeddingVector` usa `vector` no PG e JSON no SQLite.
- **ADR-005 Preços informados pelo usuário por conexão.** Preços mudam; nada fixado no código.
- **ADR-006 Fallback só entre conexões autorizadas na regra da função** (ou, sem regra, conexões compatíveis do usuário). Cada troca fica registrada em `ai_usage.fallback_from`.
- **ADR-007 Autonomia limitada a Observador/Assistente no MVP.** O agente ainda não executa ferramentas; não pode afirmar ações.
- **ADR-008 Cliente web leve servido pela API** enquanto Node não está disponível; o app Next.js o substituirá usando a mesma API.

## Melhorias propostas sobre o escopo original
- Começar sem Keycloak e sem LangGraph: reduzem a velocidade do MVP sem ganho para um usuário único.
- Gravar em Opus 32 kbps no cliente: 1 h ≈ 14 MB, abaixo do limite de 25 MB das APIs Whisper, evitando FFmpeg no caminho crítico.
- Diarização via provedor (Deepgram, `gpt-4o-transcribe-diarize`) em vez de pipeline próprio de speaker embedding.
- Reconhecimento da voz do usuário é dado biométrico (LGPD art. 11): adiar até haver consentimento e política específicos.
