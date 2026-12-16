# Segurança e privacidade

## Implementado
- Senhas com Argon2id; JWT HS256 com expiração; segredo obrigatório (≥ 32 caracteres) fora de development.
- API Keys e headers personalizados criptografados com Fernet (`MEMO_ENCRYPTION_KEY`); nunca retornados pela API
  (só uma dica `••••••1234`); fora da exportação de dados.
- Isolamento por usuário em todas as consultas; recursos de terceiros retornam 404 (testado).
- Áudio servido apenas com token de mídia curto (30 min), restrito a uma gravação e ao dono (testado).
- SSRF: Base URL só http(s); em produção exige HTTPS e bloqueia IPs privados, loopback, link-local e reservados.
- Prompt injection: transcrições e memórias entram delimitadas (`<transcricao>`, `<memoria>`) com instrução explícita
  para tratá-las como dados; o agente não tem ferramentas de ação nesta versão.
- Upload: só `audio/*` e `video/*`, limite de tamanho, chave de armazenamento validada contra path traversal.
- Cabeçalhos: CSP sem scripts inline, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer`,
  `Permissions-Policy` restringindo microfone ao próprio site. Todo conteúdo dinâmico é escapado no cliente.
- LGPD: exportação completa em JSON e exclusão definitiva da conta (com confirmação de senha) propagando para
  áudio, transcrições, resumos, memórias/vetores, atividades, conversas e credenciais.
- Gravação sempre visível (indicador e cronômetro); sem gravação oculta.

## Pendente (ver BACKLOG)
Rate limiting, MFA/Keycloak, cookie httpOnly + CSRF, auditoria de ações, política de retenção configurável,
criptografia do storage em repouso (R2/MinIO SSE), rotação da chave Fernet (MultiFernet), backups,
consentimento explícito por gravação e política de dados biométricos antes de reconhecimento de voz.
