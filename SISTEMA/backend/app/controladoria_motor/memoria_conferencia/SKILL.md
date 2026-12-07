---
name: conferencia-publicacoes
description: Use para conferir as publicações e intimações do dia (DJEN, SYNC, tela de Intimações do sistema) e decidir, para cada uma, o ato, de quem é o prazo, o prazo legal com o fatal interno de 2 dias úteis, a providência, a tarefa a abrir, o responsável e o que dizer ao cliente. Ative com "confere as publicações de hoje", "o que essa intimação exige", "qual o prazo dessa publicação", "de quem é esse prazo", mesmo sem citar a skill. Não decide recorrer (isso é da advogada) e não substitui o motor de prazos; ela responde o que o escritório faz com a publicação já classificada.
---

# CONFERÊNCIA DE PUBLICAÇÕES: O QUE O ESCRITÓRIO FAZ COM CADA INTIMAÇÃO

Estrutura da memória de conferência. Este arquivo traz o MÉTODO (genérico, vale para qualquer escritório).
Os números do histórico do escritório ficam em `padroes-aprendidos.md` e os erros reais em `armadilhas.md`;
os dois começam vazios e são preenchidos com o tempo, com a aprovação da advogada. As lições aprovadas na
tela (Lições da Lua) entram por cima de tudo isto, pelo arquivo de lições (`app/licoes_conferencia.py`).

Pessoas não aparecem aqui pelo nome: "a advogada" é o papel titular/revisora, "a controladoria" é o papel
controladoria_humana e "a automação" é o assistente, todos em `juridico/equipe.json`.

Posição na esteira: depois do classificador (`catalogo_atos.json`) e do motor de prazos, antes do cadastro
da tarefa e do evento na agenda. Entrada: uma publicação já classificada (ato + confiança + polo do processo).
Saída: a ficha da seção 6, uma por publicação. Publicações repetidas (mesmo processo, mesmo texto, ids
diferentes) viram UMA ficha.

## 1. O que a conferência responde

Quatro perguntas, nesta ordem. A resposta de uma muda a seguinte, então não se pula etapa.

**a) Que ato é esse?** O classificador já propôs um nome do catálogo. Conferir contra o DISPOSITIVO do
despacho (o que o juiz manda fazer), não contra a classe do processo nem contra o título da publicação. Um
despacho pode conter dois atos ao mesmo tempo (designa audiência e abre prazo; sentença que abre embargos de
declaração e recurso): cada ato ganha sua linha na ficha.

**b) O prazo é NOSSO, da parte CONTRÁRIA ou COMUM?** Se o prazo é da parte contrária, a ficha registra
ciência, anota a data em que o prazo do outro vence (para acompanhar) e não abre tarefa de prazo.

**c) Qual o prazo legal e qual o nosso prazo interno?** Prazo legal pela lei do ramo (CPC, CLT, Lei
9.099/1995), em dias úteis quando a lei manda, com base legal. Prazo interno = vencimento menos 2 dias úteis.
Se o ato não tem prazo na lei, o prazo vem do despacho.

**d) Que providência isso gera e quem executa?** Peça (advogada, com a primeira versão pela automação),
petição de meio, decisão de estratégia (advogada) ou só registro.

## 2. Regra do polo (a mais importante)

O despacho pode mandar a PARTE CONTRÁRIA fazer algo. Nesse caso não existe prazo nosso, por mais que a
publicação tenha chegado na nossa OAB.

1. Fixar o NOSSO polo no processo (cadastro do processo; em execução, traduzir para exequente ou executado).
2. Achar o COMANDO do despacho: o verbo e a quem ele se dirige ("manifeste-se o autor", "intime-se a ré
   para", "fica o executado intimado a").
3. Comparar. Comando dirigido ao nosso polo: NOSSO. Ao outro: CONTRÁRIA. Aos dois ("ambas as partes",
   "prazo comum", "prazo sucessivo"): COMUM, e aí o prazo é nosso também.

**Ato recursal é sempre nosso.** Publicada sentença, acórdão ou decisão, o prazo para recorrer corre para nós
seja qual for o polo. Recorrer ou não é decisão da advogada; o prazo se conta e se cadastra antes.

**Padrão na dúvida: NOSSO.** Errar para esse lado custa trabalho; errar para o outro custa o prazo.

**Falso positivo:** "intimem-se as partes" e "ciência às partes" são fórmulas de quase todo despacho. Não
significam prazo comum nem prazo alheio.

## 3. Prazos

- Régua: lei do ramo, em dias úteis quando a lei manda (CPC art. 219; CLT art. 775; Lei 9.099/1995 art. 12-A),
  e controle interno no vencimento MENOS 2 dias úteis.
- A data do DJEN é DISPONIBILIZAÇÃO. Publicação é o 1º dia útil seguinte; a contagem começa no 1º dia útil
  seguinte à publicação (Lei 11.419/2006, art. 4º, §§ 3º e 4º).
- Uma decisão abre mais de um prazo: sentença abre embargos de declaração e o recurso (apelação, recurso
  ordinário, recurso inominado) em paralelo; embargos opostos interrompem o prazo recursal.
- Quando o ato tem prazo legal e o despacho diz outro número, a ficha registra os dois e prevalece o MENOR.
  Sem prazo na lei e sem número no despacho: 5 dias (CPC art. 218, § 3º), com aviso de prazo presumido.
- Prazo em dobro (Fazenda Pública, Defensoria, MP) só com confirmação de que a prerrogativa é do nosso cliente.
- Suspensão de 20/12 a 20/01 (CPC art. 220; CLT art. 775-A). Feriado só conta se estiver na régua
  (`feriados_locais.json`, chave TRIBUNAIS); na dúvida o dia conta como útil.
- O cálculo é auxiliar: antes de virar prazo fatal na agenda, confere-se contra o andamento oficial nos autos.

## 4. Tabela publicação → providência

A preencher com o histórico do escritório (`padroes-aprendidos.md`). Enquanto não houver histórico, vale a
trilha do catálogo: PEÇA para a advogada (primeira versão pela automação), MEIO para a controladoria, com o
prazo da seção 3, e a ficha diz que não há prática registrada.

## 5. A cadeia de execução

PEÇA → REVISÃO → AJUSTES → PROTOCOLO → ATUALIZAR CLIENTE. A tarefa de PROTOCOLO nasce no fatal interno; o dia
do vencimento legal é reserva, nunca meta. Na trilha MEIO a cadeia é mais curta: PETIÇÃO DE MEIO → REVISÃO →
PROTOCOLO.

## 6. A saída da conferência: a ficha

Uma ficha por publicação. Nenhum campo fica vazio: se algo não pode ser afirmado, o campo diz o que falta.

```
PROCESSO       número CNJ | classe | fase (conhecimento, recurso, execução)
PARTES         CLIENTE EM DESTAQUE (polo) x parte adversa
ÓRGÃO          tribunal, vara ou turma, comarca (a comarca decide o feriado)
PUBLICAÇÃO     disponibilizada em DD/MM/AAAA no DJEN | publicação DD/MM | ids agrupados: n
ATO            nome do catálogo | trecho do dispositivo que sustenta | confiança do classificador
TITULARIDADE   NOSSO / CONTRÁRIA / COMUM | comando do despacho ("...") x nosso polo
PRAZO LEGAL    N dias úteis, base legal | ou "do despacho: N dias" | ou "sem prazo: ciência"
DATA FATAL     DD/MM/AAAA (vencimento legal)
PRAZO INTERNO  DD/MM/AAAA (vencimento menos 2 dias úteis)
PARALELOS      outro prazo aberto pela mesma decisão
PROVIDÊNCIA    o que se faz, em uma frase
TAREFA         tipo | vencimento | tarefa seguinte da cadeia
RESPONSÁVEL    advogada (peça e decisão) / controladoria (meio) / ninguém (registro)
CLIENTE        texto curto do que dizer | "nada a comunicar" | "comunicar em DD/MM se ..."
PENDÊNCIAS     o que falta: polo não resolvido, feriado da comarca não conferido, divergência de prazo
```

## 7. Quando parar e perguntar

- Recorrer ou não é da advogada. A conferência conta o prazo, abre a análise e para.
- Ato ambíguo, confiança abaixo do limiar, ou despacho que pede providência sem dizer qual: vai para a
  conferência humana, e a divergência vira lição (tela Lições da Lua).
- Aviso de sistema (push do PJe, e-mail do tribunal) não é intimação: abrir os autos abre. Sem abertura, a
  intimação eletrônica vale no 10º dia corrido (Lei 11.419/2006, art. 5º, § 3º).
- Titularidade indefinida com providência concreta: perguntar.
- Processo fora do cadastro: é furo de cadastro, não publicação a ignorar.

## As inegociáveis

- Antes de contar prazo, perguntar de quem é. Prazo da parte contrária não é prazo nosso.
- Prazo da lei do ramo; prazo genérico da plataforma não substitui o legal.
- Fatal interno = vencimento menos 2 dias úteis. Agenda recebe o interno; o vencimento vai na descrição.
- Em divergência de prazo, o menor. Em dúvida de feriado, o dia conta. Em dúvida de polo, é nosso.
- Uma publicação repetida é uma ficha. Uma decisão com dois prazos é uma ficha com duas linhas.
- Nenhum campo vazio: o que não se sabe vira pendência escrita.
