# Provedores de IA

| Provedor | Protocolo | Funções | Observações |
|---|---|---|---|
| OpenAI | openai | chat, transcrição, embeddings | `whisper-1` retorna segmentos; `gpt-4o-transcribe-diarize` retorna interlocutores |
| Anthropic | anthropic | chat | `x-api-key`, `anthropic-version` |
| Google Gemini | openai | chat, embeddings | endpoint compatível `/v1beta/openai` |
| Groq | openai | chat, transcrição | Whisper rápido e barato |
| DeepSeek, Mistral, OpenRouter | openai | chat (Mistral: embeddings) | |
| Azure OpenAI | openai | todas | URL do recurso (API v1), header `api-key` |
| Deepgram | deepgram | transcrição | `diarize`, `utterances`, detecção de idioma |
| Ollama, LM Studio | openai | chat, embeddings | sem chave; em produção só via URL pública (proteção SSRF) |
| OmniRoute / API personalizada | openai | configurável | qualquer API no padrão OpenAI |
| AssemblyAI, ElevenLabs, AWS Bedrock | — | — | **sem adaptador ainda** (listados como indisponíveis) |

Antes de usar um modelo, confira a documentação oficial atual do provedor: nomes de modelos, limites de arquivo
(Whisper: 25 MB por requisição) e formatos de resposta mudam.

## Estimativa de custo por hora de gravação

Os preços não ficam no código: cada conexão recebe US$/1M tokens de entrada e saída e US$/minuto de áudio,
e o painel de Consumo calcula o custo real de cada requisição.

Volume típico de 1 hora de reunião em português:

| Etapa | Volume aproximado |
|---|---|
| Transcrição | 60 min de áudio |
| Análise (resumo + atividades) | ~15–20 mil tokens de entrada (transcrição ≈ 9–11 mil palavras + instruções) e ~1,5–3 mil de saída |
| Embeddings | ~15 mil tokens |
| Cada pergunta no chat | ~4–8 mil tokens de entrada (8 trechos + atividades) e ~300–800 de saída |

Custo/hora ≈ `60 × preço_min_áudio + 18k/1M × preço_entrada + 2,5k/1M × preço_saída + 15k/1M × preço_embedding`.
Com Whisper de baixo custo e um modelo de chat intermediário, a análise de uma hora costuma ficar na ordem de
centavos de dólar; a transcrição tende a ser o maior item. Valide com os preços atuais antes de definir planos.

## Requisitos de servidor (estimativa)
Sem GPU: todo processamento de IA é remoto. API + worker: 1 vCPU e 1 GB RAM atendem dezenas de usuários
(o gargalo é a latência dos provedores, não CPU). PostgreSQL: 1–2 GB RAM. Armazenamento: ~14 MB por hora de
áudio a 32 kbps (≈ 10 GB para 700 h) + ~1 MB/h de texto e vetores.
