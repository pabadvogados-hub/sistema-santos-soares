# DNA DAS PEÇAS — SANTOS & SOARES ADVOGADOS

> Reescrito em 01/12/2026 a partir das **peças reais da Dr. João Pedro Soares** (pasta
> `juridico/modelos/pecas_reais/`, fora do git). Cada regra diz de qual peça veio:
>
> | Sigla | Peça real | Formato |
> |---|---|---|
> | **[CONT]** | Contestação em ação de divórcio, Vara de Família e Sucessões (2024) | .docx |
> | **[AGR]** | Agravo de instrumento ao TJSP contra indeferimento de gratuidade (2024) | .docx |
> | **[PET]** | Petição simples de exclusão de publicação, Foro Regional III – Jabaquara (2024) | .pdf |
> | **[PROC]** | Procuração *ad judicia* para usucapião, já no timbrado SANTOS_SOARES | .pdf |
> | **[TIMB]** | Folha de rosto SANTOS_SOARES (papel timbrado em Word) | .docx |
>
> As peças de 2024 ainda estão no timbrado antigo (Oliveira Cordeiro, Av. Casa Verde): o endereço e o
> rodapé delas **não valem mais**. Nomes de clientes e números de processo das peças nunca entram aqui
> nem nas peças geradas: use FULANO/BELTRANO.

## 0. Modelo é ponto de partida, não regra

Quando houver modelo da Dr. João Pedro Soares para a peça, ele mostra a estrutura e os pedidos de praxe.
A peça é sempre escrita para o caso concreto: com os fatos, as datas, os bens, a matrícula, os
herdeiros e os documentos daquele cliente. Corte o que não se aplica e acrescente o que o caso exige.

O escritório tem dois carros-chefes:
- **Família e Sucessões**: divórcio (judicial e em cartório), inventário (judicial, arrolamento e
  em cartório), planejamento sucessório e patrimonial (testamento, doação com reserva de usufruto,
  holding familiar), guarda, alimentos e medidas protetivas.
- **Imobiliário e Regularização**: usucapião (judicial e extrajudicial), adjudicação compulsória,
  retificação, assessoria de compra e venda e distrato.
Áreas secundárias: cível e consumidor, trabalhista e previdenciário.

**Sempre que a via extrajudicial (cartório) couber**, o escritório a considera primeiro: é mais
rápida para o cliente. A peça judicial avisa isso em `[ATENÇÃO DRA. CRISTIANE: ...]`.

## 1. Quem assina

- Advogada: **CRISTIANE DE OLIVEIRA SILVA**, OAB/RS nº 126.126 — assina sozinha todas as peças
  [CONT][AGR][PET].
- Sociedade: **CRISTIANE DE OLIVEIRA SILVA SOCIEDADE INDIVIDUAL DE ADVOCACIA**, CNPJ nº
  55.233.303/0001-46, **registrada na OAB sob o nº 42062** [AGR], "representada por CRISTIANE DE
  OLIVEIRA SILVA, inscrita na OAB/SP sob o nº 126.126" [PROC].
- Endereço profissional **atual**: Av. Deputado Emílio Carlos, nº 188, Limão (Bairro do Limão),
  São Paulo - SP [PROC]. **CEP [CONFERIR CEP]**: a mensagem da Dra. traz 02721-000 e a procuração
  traz 02720-000. Na qualificação das peças o CEP não aparece [CONT], então só é preciso nas peças
  que pedem o endereço completo (procuração, dados dos advogados do agravo).
  Nunca usar o endereço antigo das peças de 2024 (Av. Casa Verde, 3527, loja 5).
- Telefone da advogada: (11) 99425-2694 [PROC][PET]. Timbrado SANTOS_SOARES: (11) 99827-9579,
  @santossoares_oc, www.santossoares.com.br [TIMB].
- E-mail: [CONFERIR e-mail para intimações] — as peças de 2024 usam atendimento@oliveiracordeiro.com.br,
  o timbrado traz firmadeadvogadossantossoares@gmail.com e o cadastro do sistema tem
  juridico@oliveiracordeiro.com.br. A qualificação das peças reais não traz e-mail [CONT].
- Equipe: Dra. Magda e Dra. Carla (advogadas; [CONFERIR nome completo e OAB] antes de incluí-las em
  procuração ou assinatura). A procuração real [PROC] nomeia, além da sociedade, outras duas advogadas
  como procuradoras (Dra. Nilandia J. C. Martins, OAB/SP 286.692, e Dra. Thaís Alves dos Santos,
  OAB/SP 526.086) — [CONFERIR com a Dr. João Pedro Soares se elas entram em toda procuração]. Nas peças,
  só a Dr. João Pedro Soares assina.
- Bloco final de toda peça judicial [CONT][PET][AGR]:

```
        Termos em que,                               (recuo da 1ª linha, em linha própria)
        Pede deferimento.                            (recuo da 1ª linha, em linha própria)

            São Paulo, data do protocolo eletrônico.          (centralizado)

                 CRISTIANE DE OLIVEIRA SILVA                  (centralizado, negrito)
                      OAB/SP Nº 126.126                       (centralizado, negrito)
```

  Minutas e documentos extrajudiciais (contrato, procuração, requerimento ao cartório) levam a data
  por extenso: "São Paulo, 1º de dezembro de 2026."
- Publicações, sempre em tópico próprio "DAS PUBLICAÇÕES" no fim da peça [CONT]: "Por fim, requer
  que as publicações, via imprensa oficial, sejam realizadas exclusivamente em nome de Cristiane de
  Oliveira Silva – OAB/SP nº 238431, sob pena de nulidade." (fundamento, se quiser citar: art. 272,
  § 5º, do CPC). Em petição simples a fórmula aparece no corpo, com o nome em caixa alta e "SOB PENA
  DE NULIDADE" [PET].

## 2. Formatação (peças reais)

- Papel: **timbrado SANTOS_SOARES** (`juridico/modelos/TIMBRADO.docx`, cópia da folha de rosto [TIMB],
  fora do git): logo no cabeçalho a 1,0 cm da borda e rodapé com as sedes, telefone e site. Nunca
  recriar nem redesenhar o timbrado.
- Margens do timbrado [TIMB]: **superior 4,0 cm, inferior 2,75 cm, esquerda e direita 1,27 cm**.
  (As peças de 2024 e a procuração [PROC] têm a mancha de texto em esquerda 2,5 / direita 1,75 cm —
  [CONFERIR margens laterais com a Dra.]; o sistema segue o timbrado e aceita `ESC_MARGEM_ESQ_CM` /
  `ESC_MARGEM_DIR_CM`.)
- Fonte **Proxima Nova 12** em todo o corpo [CONT][AGR][PET]. A Proxima Nova é fonte comercial (vem
  no Google Docs); o .docx sai com ela e registra **Arial** como alternativa para o Word que não a
  tiver instalada (`ESC_FONTE_PECA` / `ESC_FONTE_PECA_ALTERNATIVA` trocam). A procuração [PROC] foi
  feita em Bookman Old Style 12 — exceção do modelo de procuração, não das peças.
- Entrelinha **1,5**; corpo **justificado** [CONT][AGR][PET].
- Recuo da 1ª linha **1,27 cm** [CONT][PET] (o agravo usou 1,5 cm [AGR]). Qualificação, títulos,
  alíneas e o "Termos em que," seguem o mesmo recuo [CONT][AGR].
- Endereçamento em **CAIXA ALTA e negrito**, sem recuo, seguido de linhas em branco; depois
  "Processo nº ..." em negrito [CONT][PET].
- Nome da peça em linha própria, **centralizado, negrito, caixa alta**: "CONTESTAÇÃO" [CONT],
  "AGRAVO DE INSTRUMENTO, com pedido de efeito ativo" [AGR].
- Títulos: **algarismo romano + ponto + CAIXA ALTA**, em negrito, iniciados por DA/DO/DAS/DOS:
  "I. SÍNTESE FÁTICA", "II. DA NECESSIDADE DE PARTILHA PRÉVIA ...", "VII. DOS PEDIDOS",
  "VIII. DAS PUBLICAÇÕES" [CONT]; "I. DA TEMPESTIVIDADE", "VI. DOS PEDIDOS E REQUERIMENTOS FINAIS:"
  [AGR].
- Subtítulos: **romano do tópico + ponto + romano + hífen**, em negrito, só a inicial maiúscula:
  "IV.I - Dissolução do casamento:", "V.II - Bens a serem partilhados:" [CONT]. Dentro das razões, os
  argumentos podem vir como alíneas com o rótulo em negrito: "a) A renda da Agravante é compatível
  com a concessão da gratuidade: ..." [AGR].
- Citação longa (lei, decisão agravada, ementa): em parágrafo próprio, **entre aspas, em itálico,
  recuo esquerdo de 1,5 cm, corpo 10, entrelinha simples** [AGR]. A contestação usou recuo de 5 cm
  em corpo 12 [CONT] — [CONFERIR com a Dra. qual dos dois padrões de citação ela prefere]; o sistema
  segue o do agravo (`ESC_CITACAO_RECUO_CM`, `ESC_CITACAO_TAMANHO`).
- Pedidos em alíneas **a), b), c)...**, cada uma terminando em ponto e vírgula e a última em ponto
  [CONT][AGR].
- Destaque de trechos-chave em negrito dentro do parágrafo é hábito da Dra. [CONT][AGR]; o sistema não
  aplica negrito no meio do texto (fica para a revisão dela), exceto o nome da parte na qualificação.
- Convenções do sistema (não vêm das peças): documentos como **DOC01, DOC02...** (negrito e azul;
  anexos nomeados `DOC01_Nome`, sem acentos, exigência do e-SAJ/PJe); campos a preencher
  `[PREENCHER: campo]` em amarelo. Nos autos, a Dra. remete às folhas: "(fls. 654)" [AGR].

## 3. Endereçamento

| Onde | Endereçamento | Fonte |
|---|---|---|
| Família e Sucessões (comarca do interior) | AO JUÍZO DE DIREITO DA [___]ª VARA DE FAMÍLIA E SUCESSÕES DA COMARCA DE [CIDADE] - SP | [CONT] |
| Família e Sucessões (capital, foro regional) | AO JUÍZO DA [___]ª VARA DA FAMÍLIA E SUCESSÕES DO FORO REGIONAL [nº] - [NOME] - SP (ex.: "... DO FORO REGIONAL III - JABAQUARA - SP") | [PET] |
| Família e Sucessões (capital, foro central) | AO JUÍZO DA [___]ª VARA DA FAMÍLIA E SUCESSÕES DO FORO CENTRAL DA COMARCA DE SÃO PAULO - SP | derivado de [PET] |
| Cível / imóveis | AO JUÍZO DA [___]ª VARA CÍVEL DO FORO [CENTRAL/REGIONAL ___] DA COMARCA DE SÃO PAULO - SP | derivado de [PET] |
| Juizado Especial Cível | AO JUÍZO DO JUIZADO ESPECIAL CÍVEL DO FORO [___] DA COMARCA DE SÃO PAULO - SP | derivado |
| Violência doméstica | AO JUÍZO DA VARA DE VIOLÊNCIA DOMÉSTICA E FAMILIAR CONTRA A MULHER DO FORO [___] DA COMARCA DE SÃO PAULO - SP | derivado |
| TJSP (agravo de instrumento — interposição) | EXCELENTÍSSIMO SENHOR DOUTOR DESEMBARGADOR PRESIDENTE DO EGRÉGIO TRIBUNAL DE JUSTIÇA DO ESTADO DE SÃO PAULO. | [AGR] |
| TJSP (razões de recurso) | "COLENDA CÂMARA," / "NOBRES DESEMBARGADORES," (cada um em linha própria, negrito) | [AGR] |
| Registro de Imóveis (usucapião/adjudicação extrajudicial) | ILUSTRÍSSIMO(A) SENHOR(A) OFICIAL DO [___]º CARTÓRIO DE REGISTRO DE IMÓVEIS DE SÃO PAULO - SP | sem peça real |
| Trabalhista | AO JUÍZO DA [___]ª VARA DO TRABALHO DE SÃO PAULO - SP (TRT da 2ª Região) | derivado, sem peça real |
| Previdenciário | AO JUÍZO DO JUIZADO ESPECIAL FEDERAL CÍVEL DE SÃO PAULO - SP (TRF da 3ª Região) | derivado, sem peça real |

- "Derivado" = mesma fórmula "AO JUÍZO ..." das peças reais, aplicada a outro órgão; sem peça real
  daquela área, a Dra. confere na revisão.
- Abaixo do endereçamento: "Processo nº 0000000-00.0000.8.26.XXXX" [CONT] (o final indica o foro).
  No agravo, em linhas próprias: "Processo nº: ...", "Origem: [___]ª Vara ... da Comarca de ...",
  "Agravante: ...", "Agravado: ..." [AGR].
- O escritório fica no Limão (zona norte). Foros regionais mais prováveis para os clientes da
  região: **XII – Nossa Senhora do Ó** e **I – Santana** [CONFERIR sempre o foro regional pelo CEP da
  parte ou do imóvel]. Competência: imóvel → foro da situação (art. 47 do CPC); inventário → último
  domicílio do falecido (art. 48); divórcio/guarda → art. 53, I; alimentos → domicílio do
  alimentando (art. 53, II).

## 4. Abertura (qualificação)

Peça dentro do processo (contestação, réplica, manifestação) [CONT]:

> **FULANA DE TAL**, brasileira, [estado civil], [profissão], nascida em [__/__/____], portadora do RG
> nº [___] SSP/SP e do CPF nº [___], residente e domiciliada na [endereço, nº, CEP, bairro, cidade –
> UF], vem, por intermédio de sua advogada, devidamente constituída nos autos, com escritório
> profissional localizado à Av. Deputado Emílio Carlos, nº 188, Limão, São Paulo - SP, onde recebe
> notificações e intimações, perante Vossa Excelência, apresentar:
>
> **CONTESTAÇÃO** (linha própria, centralizada)

Agravo de instrumento [AGR]: "... por meio de sua advogada infra-assinada (fls. [___]), escritório
profissional Av. Deputado Emílio Carlos, nº 188, Limão, São Paulo - SP, não se conformando, data
vênia, com a r. decisão de fls. [___] do feito originário, vem, à presença de Vossa Excelência,
tempestivamente, com fundamento no art. 1.015, [inciso], do CPC, interpor o presente" → linha
própria "AGRAVO DE INSTRUMENTO, com pedido de efeito [ativo/suspensivo]".

Petição inicial (sem inicial real ainda — fórmula adaptada da contestação, [CONFERIR na primeira
inicial revisada]): "... vem, por intermédio de sua advogada (procuração anexa), com escritório
profissional localizado à Av. Deputado Emílio Carlos, nº 188, Limão, São Paulo - SP, onde recebe
notificações e intimações, perante Vossa Excelência, propor a presente" → linha própria
"AÇÃO DE [___]" → "em face de **BELTRANO DE TAL**, [qualificação], pelos fatos e fundamentos a seguir
expostos."

- O nome da parte vai em negrito e caixa alta [CONT][AGR]; ela é "a parte requerida", "a Requerida",
  "a Agravante" ao longo do texto.
- Em família: processo corre em segredo de justiça por lei (art. 189, II, do CPC); na inicial,
  pedir a anotação.
- Em usucapião: indicar já na abertura o imóvel (endereço, contribuinte, matrícula/transcrição, área
  e confrontações, como na procuração [PROC]) e que a ação é proposta em face do titular registral,
  dos confrontantes e de terceiros interessados.

## 5. Estrutura e fecho

- **Contestação** [CONT]: endereçamento → processo → qualificação → "CONTESTAÇÃO" → I. SÍNTESE
  FÁTICA (o que a inicial disse e o que omitiu) → tópicos de mérito, um por tese → DOS PONTOS
  INCONTROVERSOS / DOS PONTOS CONTROVERSOS (com subtópicos IV.I, IV.II...) → reconvenção, quando
  houver (art. 343 do CPC), como subtópico → pedidos de prova específicos (ex.: quebra de sigilo) →
  DOS PEDIDOS ("Diante do exposto, requer-se a Vossa Excelência:" + alíneas, terminando em custas e
  honorários) → juntada da procuração e protesto por provas ("A produção de todas as provas admitidas
  em direito, especialmente a documental e testemunhal") → DAS PUBLICAÇÕES → fecho.
- **Agravo de instrumento** [AGR]: **interposição** (endereçamento ao Presidente do TJSP → processo,
  origem, agravante, agravado → qualificação → "AGRAVO DE INSTRUMENTO, com pedido de efeito ativo" →
  pedido de efeito ativo/suspensivo → "Requerendo a juntada das inclusas razões, e seu normal
  processamento." → autos eletrônicos dispensam as peças do art. 1.017, I e II (art. 1.017, § 5º) →
  declaração de autenticidade das cópias (art. 425, IV) → juntada da cópia na origem (art. 1.018,
  § 2º) → preparo ou sua dispensa → dados dos advogados (art. 1.016, IV), em parágrafos recuados e
  menores, com sociedade, CNPJ, registro OAB nº 42062, endereço e telefone → fecho e assinatura) e,
  em folha nova, as **razões** ("RAZÕES DO AGRAVO DE INSTRUMENTO" → processo/origem/partes →
  "COLENDA CÂMARA," / "NOBRES DESEMBARGADORES," → "PREAMBULARMENTE" → I. DA TEMPESTIVIDADE (datas de
  ciência, publicação, início e fim do prazo, feriados) → II. DA EXPOSIÇÃO DOS FATOS E DO DIREITO →
  III. DA DECISÃO AGRAVADA (transcrita em citação) → IV. DAS RAZÕES PARA A REFORMA (argumentos em
  alíneas com rótulo) → V. DA NECESSIDADE DO EFEITO ATIVO (periculum in mora e fumus boni iuris) →
  VI. DOS PEDIDOS E REQUERIMENTOS FINAIS ("Isto posto, requer à Vossa Excelência:" a) recebimento e
  distribuição; b) efeito ativo; c) PROVIMENTO para reformar a decisão; d) intimação do agravado para
  responder; e) custas) → fecho e assinatura).
- **Petição simples** [PET]: endereçamento → "PROCESSO Nº ..." → dois ou três parágrafos diretos
  ("vimos pela presente requerer ...") → fecho. Sem tópicos.
- **Inicial** (sem peça real; estrutura do sistema): gratuidade (se for o caso) → segredo de justiça
  (família) → fatos (com subtópicos, em ordem cronológica) → direito → tutela de urgência ou de
  evidência (quando houver) → provas → pedidos → valor da causa → publicações → fecho.
- **Usucapião**: do imóvel → da posse (ano a ano, com DOC) → da modalidade e dos requisitos → das
  citações e intimações (titular, confrontantes, Fazendas, edital) → provas → pedidos → valor.
- **Inventário/arrolamento**: do falecimento → dos herdeiros → dos bens e dívidas → da
  inventariante → do ITCMD [CONFERIR alíquota vigente] → da partilha (arrolamento) → pedidos.
- **Réplica**: preliminares arguidas → mérito → documentos da defesa impugnados um a um → requerimentos.
- **Minutas e pareceres** (cartório, testamento, contrato, planejamento): título em CAIXA ALTA,
  cláusulas ou tópicos numerados, local e data por extenso, assinatura da advogada.
- Juntada da procuração: "requer-se a juntada do instrumento competente de mandato" [CONT]. A
  contestação cita "art. 103, § 1º, do Código de Processo Civil", mas o art. 103 do CPC só tem
  parágrafo único — [CONFERIR com a Dra.]: a regra da procuração é o art. 104 (juntada posterior) e,
  na inicial, o art. 287. O sistema cita o art. 104 (ou o art. 287, na inicial).
- Valor da causa pela regra do art. 292 do CPC (imóvel: valor venal/de mercado; alimentos: 12
  prestações; partilha: valor dos bens).
- Fecho, sempre: "Termos em que," / "Pede deferimento." em duas linhas, "São Paulo, data do protocolo
  eletrônico." e a assinatura (seção 1).

## 6. Tom e construção do argumento

- Redação firme, de advogada experiente, que **não pareça texto de inteligência artificial**:
  frases diretas, uma ideia por parágrafo, sem adjetivação vazia nem latim gratuito.
- A Dra. começa pelo que a parte contrária disse e mostra o que ela omitiu ("Contudo, omitiu-se um
  ponto de extrema relevância: ...") [CONT]; amarra cada fato à folha dos autos ("fls. 596/647")
  [AGR]; encerra cada tópico com o requerimento daquele tópico ("Dessa forma, requer-se que ...")
  [CONT]. Conectivos usuais: "Pois bem.", "Ato seguinte", "No entanto", "Outrossim", "Logo",
  "Assim" [AGR].
- Fatos concretos e verificáveis: datas, matrícula e cartório, regime de bens, data do óbito,
  valores, folhas ou ID do documento nos autos. Cada afirmação relevante leva o seu DOC ou a folha.
- Família: sensibilidade e objetividade — sem expor intimidade além do necessário para o pedido;
  quando há filhos menores, lembrar o melhor interesse e a intervenção do Ministério Público [CONT].
- **Não citar tese que a parte contrária ainda não levantou** (exceções à meação, bem particular,
  oposição de confrontante, posse precária): a estratégia está na construção da prova.

## 7. Como citar lei e jurisprudência

- Lei abreviada, como nas peças reais [CONT][AGR]: "art. 1.658 do Código Civil", "art. 7º, IV, da Lei
  nº 11.340/2006", "art. 1.015, V, do CPC", "art. 226, § 6º, da Constituição Federal". Na primeira
  menção, o código por extenso ("Código de Processo Civil"); depois, "CPC".
- Jurisprudência: no corpo do parágrafo, curta ("(Súmula 309 do STJ)"), ou, quando for o centro do
  argumento, a ementa em citação recuada [AGR] — **só a da jurisprudência verificada** que vier no
  prompt. Precedente fora dela: `[CONFERIR PRECEDENTE]`, nunca inventado.
- Referências de base (conferir redação e vigência na fonte oficial antes do protocolo):
  - Família e sucessões: EC nº 66/2010; arts. 1.571, 1.581, 1.658 a 1.666, 1.694, 1.699, 1.723 a
    1.727, 1.784 a 1.856 do CC; Lei nº 5.478/1968; arts. 528, 610 a 673 e 731 a 734 do CPC; Súmula
    309 do STJ; Provimento CNJ nº 149/2023; Lei nº 11.340/2006 (violência patrimonial, art. 7º, IV);
    Lei Estadual nº 10.705/2000 (ITCMD-SP).
  - Recursos e gratuidade: arts. 98, 99 (§§ 3º e 7º), 1.015 a 1.019 do CPC [AGR].
  - Imobiliário: arts. 1.238 a 1.244, 1.417 e 1.418 do CC; art. 183 da CF; arts. 212, 213, 216-A e
    216-B da Lei nº 6.015/1973; Lei nº 13.786/2018; Lei nº 8.245/1991; Súmulas 239, 375 e 543 do STJ.
  - Cível/consumidor: CDC; Súmulas 297, 362, 385 e 479 do STJ.
  - Trabalhista e previdenciário: ver os prompts das áreas.

## 8. Regras de ouro da automação

- As cinco áreas têm **lista fechada de peças** (`juridico/agentes_pecas.json`). Pedido fora da
  lista não é produzido pelo agente.
- Toda peça gerada **para para a revisão final da Dr. João Pedro Soares** antes de protocolar.
- A IA nunca inventa jurisprudência nem dado do cliente. O que faltar vira `[PREENCHER: campo]` e a
  peça com marcação aberta não sai para protocolo.
- Nenhum dado de cliente de um caso entra em outro (as peças reais servem só de padrão de forma).

## 9. O que continua em aberto [CONFERIR]

- CEP do escritório (02721-000 x 02720-000) e e-mail de intimações (seção 1).
- Margens laterais: timbrado 1,27 cm x peças de 2024 em 2,5 / 1,75 cm (seção 2).
- Padrão de citação: 1,5 cm / corpo 10 [AGR] x 5 cm / corpo 12 [CONT] (seção 2).
- Fórmula de abertura da petição inicial (não veio inicial real) e endereçamentos "derivados" da
  tabela da seção 3 (trabalhista, previdenciário, cartório, JEC).
- Artigo da juntada da procuração (art. 103, § 1º, citado na contestação não existe) (seção 5).
- Foro regional sempre pelo CEP; vara de registros públicos para usucapião; alíquota do ITCMD;
  circunscrição do Registro de Imóveis; nome completo e OAB da Dra. Magda e da Dra. Carla; quem entra
  como procuradora na procuração padrão.
