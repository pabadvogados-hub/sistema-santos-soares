# Jurídico — agentes de peças e análise de documentos

Agentes jurídicos da Santos & Soares com lista fechada de peças (5 por área), no papel timbrado, e a
Análise de Documentos por caso. Áreas: **Família e Sucessões** e **Imobiliário e Regularização**
(carro-chefe), **Cível e Consumidor**, **Trabalhista** e **Previdenciário** (secundárias).

> **01/12/2026:** chegaram as peças reais da Dr. João Pedro Soares (contestação, agravo de instrumento, petição,
> procuração e a folha de rosto SANTOS_SOARES em Word), em `juridico/modelos/pecas_reais/` (fora do git).
> O DNA e a formatação foram refeitos a partir delas; o timbrado foi copiado para
> `juridico/modelos/TIMBRADO.docx`. Ainda não há `modelos` por peça em `agentes_pecas.json`, e os pontos
> em aberto estão na seção 9 do DNA. Os prompts completos, para entregar à cliente, estão em
[`docs/prompts/`](prompts/).

## Onde fica cada coisa

| O quê | Arquivo | Vai para o git? |
|---|---|---|
| Lista fechada de peças por área, variantes/matérias e modelo da Dra. de cada peça | `SISTEMA/backend/app/juridico/agentes_pecas.json` | sim (ver "Git" abaixo) |
| Checklists de documentos por área e por benefício/matéria/peça | `SISTEMA/backend/app/juridico/checklists_documentos.json` | sim (ver "Git" abaixo) |
| Prompts: redatora (comum), um por área, análise de documentos | `SISTEMA/backend/app/juridico/agentes/*.md` | sim |
| Padrão de escrita do escritório (DNA) | `SISTEMA/backend/app/juridico/DNA_ESCRITORIO.md` | sim |
| Motor dos agentes (resolve peça, monta prompt, gera docs) | `SISTEMA/backend/app/juridico/agentes.py` | sim |
| Formatação no timbrado + chamada da IA | `SISTEMA/backend/app/juridico/peca_engine.py` | sim |
| Análise de documentos (item c) | `SISTEMA/backend/app/juridico/analise_documentos.py` | sim |
| API | `SISTEMA/backend/app/routers/peca.py` | sim |
| Timbrado Word da Dra. | `SISTEMA/backend/app/juridico/modelos/TIMBRADO.docx` | **não** (copiar na instalação) |
| Modelos de peças da Dra. (a cadastrar) | `SISTEMA/backend/app/juridico/modelos/pecas/*.docx` | **não** (copiar na instalação) |
| Prompts documentados (entregável) | `docs/prompts/agente_*.md` | sim |

Origem do timbrado e dos modelos: material da Dr. João Pedro Soares (timbrado em Word e os modelos de peça,
ainda a receber). Ao chegar: salvar em `juridico/modelos/` e `juridico/modelos/pecas/`, apontar cada
arquivo na peça certa em `agentes_pecas.json` (`modelos`, com `palavras` quando houver mais de um) e
rodar `--conferir`. Na VPS, copiar os mesmos arquivos para os mesmos caminhos (`ESC_TIMBRADO_DOCX` e
`ESC_MODELOS_PECAS_DIR` mudam o lugar).

## Formatação da peça

Padrão das peças reais da Dr. João Pedro Soares (detalhe e origem de cada regra no `DNA_ESCRITORIO.md`):
Proxima Nova 12 (o .docx registra Arial como alternativa para o Word sem a fonte), entrelinha 1,5,
justificado, recuo de 1,27 cm na primeira linha, margens do timbrado SANTOS_SOARES (superior 4 cm, inferior
2,75 cm, esquerda e direita 1,27 cm, cabeçalho a 1 cm). Endereçamento e "Processo nº" em negrito, sem
recuo; qualificação com recuo e o nome da parte em negrito; nome da peça centralizado; títulos
`I. DA ...` e subtítulos `IV.I - ...` em negrito; citação entre aspas em parágrafo próprio com recuo
esquerdo de 1,5 cm, corpo 10, itálico e entrelinha simples; alíneas com o recuo do corpo; documentos
`DOC01` em negrito e azul, `[PREENCHER: ...]` em amarelo; "Termos em que," / "Pede deferimento." com
recuo; "São Paulo, data do protocolo eletrônico." centralizado; nome e OAB centralizados em negrito; as
razões de recurso começam em folha nova. Tudo ajustável por variável de ambiente (`ESC_FONTE_PECA`,
`ESC_FONTE_PECA_ALTERNATIVA`, `ESC_TAMANHO_PECA`, `ESC_ENTRELINHA_PECA`, `ESC_RECUO_PECA_CM`,
`ESC_CITACAO_RECUO_CM`, `ESC_CITACAO_TAMANHO`, `ESC_MARGEM_SUP_CM`, `ESC_MARGEM_INF_CM`,
`ESC_MARGEM_ESQ_CM`, `ESC_MARGEM_DIR_CM`, `ESC_CABECALHO_CM`, `ESC_ADVOGADA_NOME`, `ESC_ADVOGADA_OAB`).
Variável vazia no `.env` = padrão acima.

Teste offline (sem IA): na pasta `SISTEMA/backend`,
`python -m app.juridico.peca_engine saida.docx` e `python -m app.juridico.analise_documentos relatorio.docx`.

## Como a peça é gerada

1. A tela manda `area` + `peca` + `variante` (ou a chave `IMO_USUCAPIAO:extraordinaria`).
2. `agentes.resolver()` confere na lista fechada; peça fora da lista volta erro 400.
3. O prompt de sistema = redatora + prompt da área + orientações da peça + checklist + DNA + texto do
   modelo da Dra., quando houver (com mais de um modelo, escolhe pelo assunto do caso; a caixa vermelha de apontamentos
   orienta a IA e nunca vai para a peça).
4. A mensagem leva os documentos do Drive, os anexos (PDF, Word, texto, imagem com OCR), a Análise de
   Documentos do caso (se informada), o esqueleto e a jurisprudência verificada (Jurisprudencias.ai, nos
   tribunais da área).
5. O texto vai para o timbrado e o .docx sobe na pasta do cliente no Drive.

A tela antiga (lista `PETICAO INICIAL`, `CONTESTACAO`... sem área) continua funcionando no modo genérico
(redatora + DNA, sem agente) até a tela nova entrar.

## Trocar a composição das listas

A composição pode ser ajustada com a Dr. João Pedro Soares, mantendo 5 peças por área. Edite
`agentes_pecas.json` (mantenha os `id` já usados), depois, na pasta `SISTEMA/backend`:

```bash
python -m app.juridico.agentes --conferir     # valida quantidade, modelos e checklists
python -m app.juridico.agentes --documentar   # atualiza docs/prompts/
```

## API para a tela (o frontend ainda não usa — pedido ao dono do frontend)

- `GET /api/peca/agentes` → `{areas: [{id, nome, agente, pecas: [{id, nome, exige_variante, rotulo_variante,
  variantes: [{id, nome, chave, rotulo}]}], materias, tipos_analise}], padrao, versao}`.
- `POST /api/peca/gerar` → corpo atual + `area`, `peca`, `variante` (obrigatória quando `exige_variante`),
  opcionais `modelo_ref` e `analise_id`. Resposta `{job_id, status, tipo_peca, rotulo}`.
- `GET /api/peca/jobs/{id}`, `/download`, `GET /api/peca/historico` → agora trazem `rotulo` (nome legível) e
  `analise` (true para relatórios).
- `GET /api/peca/checklists[?area=]` → checklists.
- `POST /api/peca/analise` → `{area, tipo, cliente_nome, drive_link, relato, anexos}`; `tipo` = um dos
  `tipos_analise` da área (ou id de variante/matéria, ou chave de peça). Acompanhar em `/jobs/{id}`; resultado
  JSON em `GET /api/peca/analise/{id}`; .docx em `/jobs/{id}/download`.
- `POST /api/peca/upload` → agora extrai texto também de .docx e imagens (OCR). Só arquivos enviados por
  aqui são aceitos em `anexos`.

O que a tela precisa ter:
1. Em **Gerar Peça**: três seletores encadeados vindos de
   `/api/peca/agentes` — Área → Peça → Tipo/Matéria (o último só quando `exige_variante`, com o título de
   `rotulo_variante`) — e mandar `area`, `peca`, `variante` no `POST /gerar`. Mostrar o `rotulo` no
   acompanhamento e no histórico.
2. Uma aba/botão **Analisar documentos**: Área → Tipo (`tipos_analise`), cliente, link do Drive, upload de
   arquivos (`/upload`) e relato; acompanhar o job; mostrar o relatório (checklist com
   recebido/incompleto/faltante, resumo, riscos e ação sugerida) e o botão de baixar o .docx.
3. No relatório, botão **Gerar esta peça**: abre o Gerar Peça já com `acao_sugerida.chave` (área/peça/
   variante) e manda `analise_id` junto.

## Git

O `.gitignore` bloqueia todo `*.json` e libera caso a caso. Para os dois arquivos de configuração entrarem
no repositório (e no deploy), é preciso acrescentar ao `.gitignore`:

```
!SISTEMA/backend/app/juridico/agentes_pecas.json
!SISTEMA/backend/app/juridico/checklists_documentos.json
```

Sem isso, o sistema na VPS sobe sem a lista fechada e o Gerar Peça cai no modo genérico.

## Limites conhecidos

- A pasta do Drive é lida pelo `drive_reader` (PDF com texto, Word, Google Docs, .txt). PDF digitalizado sem
  texto e foto não são lidos pelo Drive: para esses, enviar pelo upload (que faz OCR, se o servidor tiver o
  Tesseract instalado).
- Sem IA disponível, a Análise de Documentos sai só com a conferência automática do checklist (por
  palavras-chave no nome e no texto do arquivo, marcada como "provável").
- Os códigos de tribunal usados na busca de jurisprudência (`tjsp`, `stj`, `trt2`, `tst`, `trf3`) precisam
  ser conferidos na documentação do Jurisprudencias.ai; código não reconhecido apenas não traz resultado.
