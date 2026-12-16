# Implantação (Docker / Dokploy)

> O compose ainda não foi executado de ponta a ponta (ver PROJECT_STATUS). Valide em homologação primeiro.

1. `cp .env.example .env` e gere `MEMO_SECRET_KEY` e `MEMO_ENCRYPTION_KEY` (comandos no arquivo).
   Guarde a chave de criptografia em cofre: sem ela as API Keys cadastradas não podem ser lidas.
2. `docker compose up -d --build` — serviços `memo-postgres` (pgvector), `memo-redis`, `memo-api` (porta 8000),
   `memo-worker` (Celery).
3. No Dokploy: crie uma aplicação "Docker Compose" apontando para este repositório, defina as variáveis do `.env`
   no painel e coloque o domínio com HTTPS na frente de `memo-api:8000`. Ajuste `MEMO_CORS_ORIGINS`.
4. Saúde: `GET /api/health`. Documentação da API: `/api/docs`.

Serviços externos (PostgreSQL, Redis gerenciados) funcionam trocando `MEMO_DATABASE_URL` e
`MEMO_CELERY_BROKER_URL`. O PostgreSQL precisa da extensão `vector` (a API executa `CREATE EXTENSION IF NOT EXISTS vector`).

Backup: `pg_dump` diário + cópia do volume `storage` (ou versionamento do bucket R2). Teste a restauração.
