# CHANGELOG

## 0.1.4 — 2026-12-16
- CLA automático (CLA Assistant Lite, versão fixada por hash): contribuidores assinam comentando no PR;
  assinaturas guardadas no branch `cla-signatures`.

## 0.1.3 — 2026-12-16
- Projeto publicado como código aberto não comercial (PolyForm Noncommercial 1.0.0), com guia de contribuição,
  código de conduta, política de segurança, modelos de issue/PR e CI que roda os testes.
- Produto renomeado de Mnemo para **Memo**, mesmo nome do mascote. Variáveis de ambiente agora usam o prefixo
  `MEMO_` (antes `MNEMO_`); serviços Docker `memo-*`; arquivos de marca `memo-symbol.svg` e `memo-mascot.svg`.

## 0.1.2 — 2026-12-16
- Novo símbolo: elefantinho ("memória de elefante") com orelhas e tromba formando um "M".
- Mascote Memo na tela de entrada e nas telas vazias; versão nos arquivos do front para evitar cache antigo.

## 0.1.1 — 2026-12-16
- Novo visual (Design System v2): tema escuro por padrão, lime elétrico e violeta no lugar do verde-menta,
  títulos grandes, botões em pílula, trilho de ícones, dock móvel, avatares coloridos por tipo de gravação,
  tipos de gravação em chips e nova página de entrada. Contraste AA conferido.
- Usuário de exemplo renomeado para Welington nos testes e na conta local.

## 0.1.0 — 2026-12-16
- API FastAPI: conta, perfil, Central de IA (BYOK, 13 provedores, teste de conexão, modelos, roteamento por função,
  fallback, retry, circuit breaker, consumo e custos), gravações (upload idempotente, player com token de mídia,
  marcadores, reprocessamento por etapa, exportação TXT/MD/SRT/VTT/JSON), pipeline de transcrição → análise → memória,
  atividades com vínculo ao trecho, lembretes, chat com RAG e citações, exportação e exclusão de dados.
- Cliente web leve (sem build) com gravação via microfone, fila offline e tema claro/escuro.
- Docker, docker-compose (PostgreSQL+pgvector, Redis, worker Celery), tokens de design e símbolo da marca.
- 9 testes de ponta a ponta.
