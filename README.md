# Memo — Você vive. Eu lembro.

Agente pessoal de IA com memória persistente: grava reuniões, aulas e conversas pelo celular ou computador,
transcreve, resume, identifica atividades destinadas a você e responde perguntas sobre tudo o que foi dito —
citando a gravação e o minuto exato. Toda IA roda nas **suas próprias chaves (BYOK)**, com qualquer provedor.

> Estado atual: **backend do MVP + cliente web funcional**. App Next.js, app Flutter e integrações externas
> ainda não começaram. Veja [PROJECT_STATUS.md](PROJECT_STATUS.md).

## Rodar localmente (desenvolvimento, sem Docker)

Requer Python 3.12+.

```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Abra http://localhost:8000, crie sua conta, cadastre uma conexão na **Central de IA** e grave.
Em desenvolvimento o banco é SQLite (`memo-dev.db`) e o pipeline roda em background na própria API.

> No Windows, se a pasta tiver um caminho muito longo, crie o venv em um caminho curto (ex.: `C:\venvs\memo`):
> algumas DLLs não carregam além de 260 caracteres.

Configuração mínima sugerida na Central de IA:

| Função | Exemplo |
|---|---|
| Transcrição | Groq `whisper-large-v3` ou OpenAI `whisper-1` / Deepgram `nova-3` (com interlocutores) |
| Resumo e atividades | Claude, GPT, Gemini, DeepSeek… qualquer modelo de chat |
| Agente (chat) | idem |
| Embeddings (opcional) | OpenAI `text-embedding-3-small`, Gemini, Mistral, Ollama. Sem embeddings, a busca é lexical. |

## Testes

```powershell
cd apps/api
.\.venv\Scripts\python -m pytest -q
```

Os testes simulam os provedores no nível HTTP (`httpx.MockTransport`) e cobrem o cenário de sucesso do MVP,
fallback, isolamento entre usuários, criptografia das chaves e exclusão de dados.

## Produção (Docker / Dokploy)

```powershell
copy .env.example .env   # preencha MEMO_SECRET_KEY, MEMO_ENCRYPTION_KEY, POSTGRES_PASSWORD
docker compose up -d --build
```

Sobe API, worker Celery, PostgreSQL 17 + pgvector e Redis. Detalhes em [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Estrutura

```
apps/api        FastAPI (monólito modular) + cliente web leve em app/web/static
apps/web        (planejado) Next.js + TypeScript + shadcn/ui
apps/mobile     (planejado) Flutter
packages/design-tokens  tokens do Memo Design System
assets/branding símbolo SVG
docs/           arquitetura, provedores, segurança, design, implantação
```

Documentação: [ARCHITECTURE](docs/ARCHITECTURE.md) · [AI_PROVIDERS](docs/AI_PROVIDERS.md) ·
[SECURITY](docs/SECURITY.md) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) · [DEPLOYMENT](docs/DEPLOYMENT.md) ·
[BACKLOG](BACKLOG.md) · [STATUS](PROJECT_STATUS.md) · [CHANGELOG](CHANGELOG.md)

## Contribuindo

Contribuições são muito bem-vindas! Leia o [CONTRIBUTING.md](CONTRIBUTING.md) e o
[código de conduta](CODE_OF_CONDUCT.md). No primeiro pull request você assina o [CLA](CLA.md) com um comentário. Vulnerabilidades: veja [SECURITY.md](SECURITY.md).

## Licença

O Memo é **código aberto para uso não comercial**, sob a [PolyForm Noncommercial 1.0.0](LICENSE).
Você pode usar, estudar, modificar e compartilhar para fins pessoais, de estudo, pesquisa e por
organizações sem fins lucrativos. **Uso comercial não é permitido** sem uma licença à parte do autor.
