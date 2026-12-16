# Memo Design System v2 (e marca)

**Marca:** Memo — "Você vive. Eu lembro." Inteligente, discreta, proativa e confiável, com visual jovem.

**Direção visual** (inspirada na linguagem do openbot.run, sem reproduzir marca ou telas): tema escuro neutro por
padrão, títulos enormes com tracking bem apertado, botões em pílula (primário claro sobre fundo escuro), chips
pequenos, trilho estreito de ícones à esquerda, avatares quadrados coloridos nas listas e um brilho violeta sutil
no fundo. No celular, o trilho vira um dock flutuante na parte de baixo, com o botão de gravar em destaque.

**Cor de assinatura:** lime elétrico `#CFFF3E` com detalhes em violeta `#9B7BFF`. Substituiu o verde-menta e o
azul-petróleo da v1 (decisão do Welington, 2026-12-16).

**Símbolo** (`assets/branding/memo-symbol.svg`): cabeça de elefantinho em lime sobre quadrado grafite, em
referência à expressão "memória de elefante". As duas orelhas e a tromba enrolada formam um "M"; as duas bolinhas
violeta são uma "faísca de memória". Continua legível em 16 px (favicon).

**Mascote Memo** (`assets/branding/memo-mascot.svg`): o elefantinho de corpo inteiro, com fones violeta (ele "ouve"
suas reuniões), bochechas rosadas e ondas sonoras. Aparece na tela de entrada e nas telas vazias, com uma leve
animação de flutuar que é desligada com `prefers-reduced-motion`. Próximos passos: variações de expressão
(ouvindo, pensando, comemorando, erro), versões com o nome, ícones Android/iOS e splash.

**Tokens:** `packages/design-tokens/tokens.json` (fonte única para CSS e Flutter).

| Token | Escuro (padrão) | Claro |
|---|---|---|
| Fundo | `#161616` | `#F6F6F4` |
| Superfície | `#212121` | `#FFFFFF` |
| Texto | `#F2F2F2` | `#161616` |
| Texto secundário | `#A3A3A3` | `#5C5C5C` |
| Texto terciário | `#8C8C8C` | `#6E6E6E` |
| Botão primário | `#F2F2F2` / texto `#161616` | `#161616` / texto `#F6F6F4` |
| Destaque em texto | lime `#CFFF3E` | oliva `#4F6B00` |

Avatares por tipo de gravação: reunião (lime), aula (azul), palestra (violeta), entrevista (laranja),
conversa (rosa), treinamento (amarelo), nota rápida (cinza).

**Contraste (WCAG 2.2 AA), calculado:** lime sobre `#161616` = 15,5:1; texto `#121407` sobre lime = 16:1;
oliva sobre o fundo claro = 5,6:1; secundário 6,4:1 (escuro) e 6,7:1 (claro); terciário 4,8–5,4:1 (escuro) e
4,7–5,1:1 (claro). No tema claro, o lime nunca é usado como cor de texto: o destaque vira oliva. Os botões
vermelhos usam `#C93A3A`, que dá 5,1:1 com texto branco.

**Princípios:** grade de 4/8 px; raios de 11 a 24 px e pílulas; bordas de 1 px translúcidas; ícones de traço
no estilo Lucide; animações de 160 a 300 ms que respeitam `prefers-reduced-motion`; foco visível em lime;
estados de carregamento (skeleton), de lista vazia e de erro.
