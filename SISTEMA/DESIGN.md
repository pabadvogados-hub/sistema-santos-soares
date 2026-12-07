# DESIGN.md — Portal do Cliente Santos & Soares

Sistema visual do portal em `sistema.escritorio.adv.br/portal`. Referência de estilo: Stripe (estrutura),
adaptada para leitura de celular por público de 45 a 60 anos. Nunca copiar marca, nome ou texto da referência.

Paleta da marca: **verde-petróleo e cobre** (`#0B3335` e `#C89763`, tirados do site e do Instagram do escritório; logos oficiais em SVG). Os tons abaixo são derivados dessas duas cores e devem ser conferidos com a tela no ar. **Nada de mudança visual global sem o visto do Dr. Titular e da Dra. Advogada.**

## Cor

As cores são as que já estavam no ar. A única adição é o cobre, que passa a ter três papéis
em vez dos sete tons soltos de antes.

| Token | Hex | Papel |
|---|---|---|
| `--tinta` | `#0b3335` | Texto principal e faixa de estado (verde-petróleo) |
| `--apoio` | `#5a6478` | Texto secundário e procedência |
| `--papel` | `#f7f3ec` | Fundo de tela |
| `--superficie` | `#ffffff` | Só onde o cliente age |
| `--cobre` | `#9c6a35` | Acento único: caminho percorrido, foco, destaque (cobre escuro, para fundo claro) |
| `--cobre-tinta` | `#7a4a1f` | Cobre quando é texto (contraste alto no branco) |
| `--verde` | `#128C7E` | Só sinal de canal humano (WhatsApp) |
| `--fio` | `#e7e3da` | Divisor decorativo |
| `--fio-forte` | `#8f897a` | Contorno de campo e componente (3,48:1 no branco) |
| `--cobre-faixa` | `#C89763` | Cobre sobre a faixa petróleo (cobre oficial) |
| `--texto-corpo` | `#3f4859` | Corpo de texto sobre papel (8,30:1) |

Regra fixa no produto inteiro: **cobre é caminho, verde é gente.** Nenhuma outra cor carrega significado.

Fundos escuros derivados do petróleo: `#061c1d` (fundo), `#0a2729` (painel), `#0f3335` (painel 2), `#1c4447` (fio).

## Tipografia

Duas famílias: **Merriweather** para títulos (serifada) e **Montserrat** para texto. Número usa
`font-variant-numeric: tabular-nums` na própria Montserrat.

| Papel | px | Entrelinha | Peso | Tracking |
|---|---|---|---|---|
| Fato principal da tela | 34 | 1.15 | 600 | −0.02em |
| Nome da outra parte | 27 | 1.2 | 600 | −0.02em |
| Subtítulo de seção | 20 | 1.35 | 500 | 0 |
| Corpo | 17 | 1.55 | 400 | 0 |
| Apoio, procedência | 15 | 1.5 | 400 | 0 |
| Rótulo de dado | 14 | 1.4 | 500 | 0 |

Nada em caixa alta. Rótulo é caixa baixa, diferenciado por cor e peso.

Piso: **nenhum texto abaixo de 14px** dentro do portal; texto que o cliente lê, 15px ou mais.

## Layout

**Faixa de estado.** As telas de estado abrem com uma faixa `--tinta` sangrada de ponta a ponta, de altura fixa, que carrega
a identidade e o único fato que importa ali. Abaixo, papel, coluna única, seções separadas por fio.

- Margem lateral: 16px no celular.
- Ritmo vertical: 4px de base. Passos 8 / 12 / 16 / 22 / 32.
- Raio: 14px nas superfícies de ação, 0 no resto.
- Trilho da jornada: 6px, `#c9c1ae` no que falta e `--cobre-tinta` no percorrido (contraste entre os dois conferido na tela).
- Marca: logo horizontal "Santos & Soares" (logo-esc-*.svg/png) e monograma "JS ADV" (logo-esc-simbolo, favicon, icone-*). Logos vêm dos SVGs oficiais: nunca redesenhar.
- Alinhamento: tudo à esquerda. Centralizado só o código de 6 dígitos do login.
- Alvo de toque: 48px na barra fixa, 44px no resto.
- Tudo que se toca é `<button>` ou `<a>`, nunca `span` ou `div`. Foco visível: anel cobre de 2px.

## Princípios

1. **Uma pergunta por tela.** Cada tela responde uma coisa e aponta o próximo passo.
2. **Caixa só onde se age.** A caixa da Cláudia e o dock têm superfície. O resto é fio e espaço.
3. **Número é número.** Data, valor e etapa sempre tabulares, alinhados em coluna.
4. **Cobre é caminho, verde é gente.**
5. **A faixa navy é a assinatura** das três telas de estado (lista, processo, painel), sempre com a mesma altura. Entrar e código abrem com a marca em navy: ali não existe estado para a faixa carregar.

## Proibido neste projeto

Rótulo em caixa alta espaçada · monoespaçada em rótulo pequeno · metadados colados com ponto do meio ·
seta "→" no fim de link ou botão · numeração 01/02/03 onde não há sequência · cartão arredondado com
borda e sombra repetido para tudo · botão cheio ao lado de botão fantasma · gradiente decorativo ·
emoji na interface.

## Telas cobertas

Login e código · Lista de processos (PF) · Processo (PF e PJ) · Processo por inteiro e documentos ·
Painel da empresa (PJ).
