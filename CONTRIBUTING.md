# Como contribuir com o Memo

Obrigado por querer ajudar! O Memo é um agente pessoal de memória construído em comunidade.

## Antes de começar
- Leia [PROJECT_STATUS.md](PROJECT_STATUS.md) (o que já existe), [BACKLOG.md](BACKLOG.md) (o que vem a seguir)
  e [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
- Para mudanças grandes, abra uma issue antes para combinarmos a abordagem.
- Procure issues com a etiqueta `good first issue` para começar.

## Ambiente de desenvolvimento
```bash
cd apps/api
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt    # Windows: .\.venv\Scripts\pip
.venv/bin/python -m pytest -q
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```
Os testes simulam os provedores de IA; você não precisa de nenhuma chave de API para rodá-los.

## Regras do projeto
- Produto, mensagens e documentação em **português brasileiro**; código e identificadores em inglês.
- Regras de negócio falam com IA só pelo `AIGateway`. Nunca fixe modelos, preços ou credenciais no código.
- Todo acesso a dados filtra pelo usuário dono (isolamento). Conteúdo de gravações é **dado**, nunca instrução.
- Não simule integrações: se não funciona de verdade, fica marcado como indisponível.
- Nunca registre transcrições, prompts completos ou credenciais em logs.
- Toda mudança vem com testes e atualização de `CHANGELOG.md` (e de `PROJECT_STATUS.md` quando mudar o estado).

## Pull requests
1. Faça um fork e crie um branch a partir de `main`.
2. Mantenha o PR pequeno e focado; descreva o que mudou e como testou.
3. O CI precisa passar.

Ao enviar uma contribuição, você concorda que ela seja distribuída sob a mesma licença do projeto ([LICENSE](LICENSE)).

## Segurança
Encontrou uma vulnerabilidade? **Não abra uma issue pública.** Veja [SECURITY.md](SECURITY.md).
