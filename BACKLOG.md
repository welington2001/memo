# BACKLOG priorizado — Memo

Legenda: P0 = bloqueia produção · P1 = MVP completo · P2 = pós-MVP

## P0 — antes de produção
- [ ] Validar `docker compose up` (PostgreSQL + Redis + Celery) com chave real de IA.
- [ ] Baseline Alembic (`alembic revision --autogenerate`) e desligar `MEMO_AUTO_CREATE_SCHEMA`.
- [ ] Busca vetorial no banco com pgvector (`ORDER BY embedding <=> :q` filtrando `embedding_model`) + índice HNSW por modelo.
- [ ] Storage S3 (Cloudflare R2 / MinIO) com URLs assinadas; remover volume compartilhado.
- [ ] Divisão de áudio > 25 MB com FFmpeg (segmentos com sobreposição) e junção de timestamps.
- [ ] Rate limiting por usuário/IP (login, upload, chat) — Redis.
- [ ] Sessão web em cookie httpOnly + CSRF (no app Next.js).
- [ ] Backup do PostgreSQL e do storage; restauração testada.
- [ ] Logs estruturados sem conteúdo sensível + OpenTelemetry.

## P1 — completar o MVP nas plataformas
- [ ] apps/web em Next.js + TypeScript + shadcn/ui (paridade com o cliente leve atual).
- [ ] apps/mobile em Flutter: gravação em segundo plano (Android foreground service / iOS background audio),
      fila offline, upload retomável, widget, biometria, push (FCM/APNs) para lembretes.
- [ ] Validar MediaRecorder em Safari iOS (mp4/aac) e Android Chrome.
- [ ] Upload retomável (tus ou multipart S3) para gravações longas.
- [ ] Keycloak (OIDC) + MFA.
- [ ] Adaptadores AssemblyAI, ElevenLabs (Scribe), AWS Bedrock.
- [ ] Estimativa de custo antes do processamento; limites financeiros e alertas.
- [ ] Modo de processamento (econômico/equilibrado/alta precisão) escolhendo rotas automaticamente.
- [ ] Templates de resumo personalizados (prompts do usuário) e comparação entre versões lado a lado.
- [ ] Dicionário personalizado enviado como `prompt`/keywords à transcrição.

## P2 — evolução
- [ ] Agente proativo: Celery Beat (resumo diário, preparação antes de reuniões, revisão semanal) com horários silenciosos.
- [ ] Ferramentas (function calling) com políticas por nível de autonomia, auditoria e confirmação; MCP.
- [ ] Pessoas e Projetos como entidades; linha do tempo; detecção de contradições e assuntos recorrentes.
- [ ] Central de conhecimento (PDF, DOCX, XLSX, URLs) com OCR por API.
- [ ] Integrações Google/Microsoft (agenda, tarefas, e-mail) via OAuth granular.
- [ ] Relatórios diário/semanal/mensal, exportação PDF/DOCX.
- [ ] Multi-tenant (organizações, papéis), administração SaaS, planos e feature flags.
- [ ] Avaliações de IA (precisão de atividades, responsáveis, prazos, alucinação, recuperação).
