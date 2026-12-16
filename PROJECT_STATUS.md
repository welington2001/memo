# PROJECT_STATUS — Memo

Última atualização: 2026-12-16 · Versão 0.1.3

Repositório público: https://github.com/welington2001/memo (PolyForm Noncommercial 1.0.0; CI com pytest no GitHub Actions passando).

## Concluído e validado

| Item do MVP (§33) | Estado | Validação |
|---|---|---|
| 1–2 Criar conta / login | ✅ JWT + Argon2 | testes + navegador |
| 3 Perfil pessoal | ✅ nome, apelidos, cargo, projetos, glossário, fuso, agente | testes + navegador |
| 4–5 Cadastrar API própria e testar | ✅ 13 provedores, chave criptografada (Fernet), teste real | testes; teste real contra Ollama local (respondeu 404 de modelo ausente) |
| 6–7 Escolher modelo de transcrição e de análise | ✅ roteamento por função com fallback ordenado | testes |
| 9 Gravar pelo computador | ✅ implementado (MediaRecorder, onda, pausa, marcadores, anotações) | ⚠️ **não validado com microfone real** — o navegador de teste bloqueia o microfone |
| 10 Sincronizar | ✅ fila offline em IndexedDB + upload idempotente (`client_id`) | testes (idempotência); fila não testada offline |
| 11 Transcrição automática | ✅ OpenAI-compatível (Whisper/Groq/gpt-4o-transcribe/diarize) e Deepgram | testes com provedor simulado |
| 12 Resumo inteligente | ✅ por tipo de gravação, versões preservadas, map-reduce para áudios longos | testes |
| 13–14 Atividades para o usuário, confirmar/descartar | ✅ com responsável, prazo, confiança, trecho e minuto | testes + UI |
| 15–16 Conversar e consultar reuniões anteriores | ✅ RAG híbrido (embeddings + lexical) com citações [n] e link ao minuto | testes |
| 17 Lembretes | ✅ automáticos no prazo (9h local) + manuais; web notifica a cada minuto | testes (criação); entrega push mobile pendente |
| 18 Ver gravações nos dois dispositivos | ✅ via web responsiva (layout mobile com navegação inferior) | navegador |
| 19 Consumo das APIs | ✅ tokens, minutos, custo US$/R$, por função/modelo, histórico, fallbacks | testes + navegador |
| 20 Excluir dados | ✅ gravação (cascata em memórias/atividades/áudio) e conta inteira; exportação JSON | testes |
| 8 Gravar pelo celular | ⚠️ funciona pelo navegador do celular (web responsiva); **app Flutter não iniciado** | não validado em aparelho |

Testes: `9 passed` (pytest, 2026-12-16).

## Não iniciado / pendente (ver BACKLOG.md)
- App **Next.js** (apps/web) e app **Flutter** (apps/mobile): Node e Flutter não estavam disponíveis no ambiente.
- Keycloak (auth atual é JWT próprio atrás de `auth/deps.py`), MFA, biometria.
- Baseline **Alembic** (hoje `MEMO_AUTO_CREATE_SCHEMA=true` cria o schema).
- Busca vetorial no PostgreSQL ainda calcula similaridade em Python (não usa índice pgvector).
- Armazenamento R2/MinIO (hoje: disco local / volume compartilhado).
- Agente proativo (Celery Beat), ferramentas/function calling, integrações (Google/Microsoft), central de conhecimento.
- Provedores sem adaptador: AssemblyAI, ElevenLabs, AWS Bedrock (exibidos como indisponíveis).
- Divisão de áudios > 25 MB com FFmpeg (limite comum das APIs de transcrição). Gravação web usa 32 kbps ≈ 14 MB/h.

## Erros / limitações conhecidos
- `docker compose` **não foi executado** (daemon Docker desligado nesta máquina). Dockerfile/compose revisados, não testados.
- Token de sessão em `localStorage` (mitigado por CSP estrita sem scripts inline). Migrar para cookie httpOnly no app Next.js.
- Circuit breaker é por processo (não compartilhado entre workers).

## Decisões arquiteturais
Ver docs/ARCHITECTURE.md §Decisões (ADR-001 a ADR-008).

## Próxima etapa recomendada
1. Rodar `docker compose up` e validar o fluxo com PostgreSQL + Celery + uma chave real.
2. Gravar uma reunião real pelo navegador do celular e do computador (validar MediaRecorder em Safari/iOS).
3. Baseline Alembic + busca pgvector no banco.
4. Iniciar apps/web (Next.js) reaproveitando a API e os tokens; depois Flutter.
