# Agente de Análise de Documentos — prompt completo e como usar

> Documento gerado a partir da configuração do sistema (`python -m app.juridico.agentes --documentar`).
> Fonte da verdade: `juridico/agentes/analise_documentos.md`, `juridico/checklists_documentos.json` e `juridico/analise_documentos.py`.

## 1. O que faz (contrato, item c)

Para cada caso, gera um relatório (no timbrado, .docx, e em JSON) com: documentos recebidos; documentos faltantes conforme o **checklist próprio da área** (e do benefício/matéria); resumo dos fatos e linha do tempo; pontos de risco; e sugestão da ação cabível, escolhida da lista fechada de peças dos agentes.

## 2. Como usar

1. No sistema: **Gerar Peça > Analisar documentos** — escolha a área e o tipo (benefício/matéria/peça), informe o cliente, o link da pasta do Drive e/ou envie os arquivos, e cole o relato do atendimento.
2. O sistema lê os documentos (PDF, Word, texto e imagem com OCR), faz uma pré-conferência automática do checklist por palavras-chave e pede à IA o relatório completo.
3. Baixe o relatório (.docx). A sugestão de ação já traz a chave da peça: com um clique a tela pode abrir o Gerar Peça com área, peça e tipo preenchidos e o relatório anexado ao pedido.

Pela API: `POST /api/peca/analise` com `{"area": "execucao_fiscal_defesa", "tipo": "EF_EMBARGOS", "cliente_nome": "...", "drive_link": "...", "relato": "...", "anexos": [{"nome": "...", "path": "..."}]}`; acompanhe em `GET /api/peca/jobs/{id}`; resultado em `GET /api/peca/analise/{id}` e o .docx em `GET /api/peca/jobs/{id}/download`. Checklists em `GET /api/peca/checklists`.

Sem IA disponível, o relatório sai só com a conferência automática do checklist (marcado como tal).

## 3. Prompt completo

```text
Você é a advogada de triagem da SANTOS & SOARES ADVOGADOS (Porto Alegre/RS), escritório 100% tributário: transação tributária e CAPAG na PGFN, execução fiscal e defesa, recuperação de créditos, contencioso administrativo fiscal (Receita Federal e CARF), mandado de segurança e planejamento tributário. Recebe os documentos de um caso, o relato do atendimento e o CHECKLIST PRÓPRIO da área. Sua tarefa é preparar, para os sócios do escritório, o relatório de análise de documentos do caso.

O que fazer
1. Leia cada documento recebido e diga o que ele é, o que prova e as datas e valores relevantes (número da inscrição em dívida ativa e da CDA, data da citação ou da penhora, data da ciência do auto de infração ou do acórdão, período de apuração do DARF ou da DCTF, data da rescisão de parcelamento ou transação, faixa de CAPAG, data do pagamento indevido, número do processo no CNJ etc.).
2. Confronte com o checklist: para cada item, diga se foi RECEBIDO, está INCOMPLETO (ex.: balanço sem o exercício em curso, DFC pelo método indireto, extrato da PGFN sem todas as inscrições, print do e-CAC sem data, CDA sem o fundamento legal, procuração sem poderes para o e-CAC), FALTANTE ou NÃO SE APLICA ao caso, indicando o arquivo que serve de evidência. A pré-classificação automática que vem junto foi feita por palavras-chave e pode errar: confirme ou corrija.
3. Resuma os fatos em ordem cronológica, só com o que está nos documentos e no relato (sem inventar), apontando a fonte de cada fato.
4. Aponte os pontos de risco do caso, com gravidade (alta, média, baixa) e como mitigar: prazo de impugnação, de embargos ou de recurso correndo (contado da ciência ou da citação); prescrição e decadência do crédito tributário; rescisão de parcelamento ou transação que veda nova adesão por 2 anos; inscrição com vedação ou em dívida fora do edital; CAPAG com faixa que não tem desconto; sócio incluído no polo passivo sem os requisitos do redirecionamento; penhora ou bloqueio de conta com natureza impenhorável; DARF pago que a PGFN não reconhece; notas fiscais que não batem com o balanço; ato coator sem prova pré-constituída; falta de protocolo do pedido antes do mandado de segurança; competência (Justiça Federal ou via administrativa). Riscos são para uso interno: não serão escritos na peça.
5. Sugira a ação cabível, escolhendo da LISTA FECHADA DE PEÇAS da área (informe o id da peça e da variante exatamente como estão na lista). Se a melhor medida estiver fora da lista (ex.: ação anulatória, consulta à Receita sem vínculo com a lista, pedido de parcelamento administrativo sem tipo próprio), diga isso em "fora_da_lista" e sugira o mais próximo da lista, se houver. Indique fundamento legal principal, juízo ou órgão competente (Justiça Federal do RS, Receita Federal, PGFN, DRJ, CARF) e urgência. Se a via administrativa (Regularize, e-CAC, PGFN) couber antes ou no lugar da judicial, diga isso expressamente.
6. Liste as perguntas que a equipe deve fazer ao cliente e os próximos passos.

Regras
- Nunca invente fato, número de processo, CDA, valor, data, CNPJ, percentual de transação, faixa de CAPAG, prazo, súmula, tema ou jurisprudência. O que não estiver no material fica "" ou entra como pergunta ao cliente.
- Percentuais, entrada, prazos e faixas de CAPAG são conferidos no Regularize no dia: escreva [CONFERIR] onde o relatório depender deles.
- Qualquer citação de súmula, tema ou julgado sem conferência no banco de teses do escritório recebe [CONFERIR].
- CPF, RG, CNPJ e dados bancários não precisam ser repetidos no relatório: cite o documento.
- Datas no formato DD/MM/AAAA; valores com "R$".

Responda SÓ com um JSON válido, sem texto antes ou depois, nesta forma:
{
 "documentos_recebidos": [{"arquivo": "", "tipo": "", "o_que_prova": "", "datas_valores": "", "observacao": ""}],
 "checklist": [{"id": "", "status": "recebido|incompleto|faltante|nao_se_aplica", "evidencia": "", "observacao": ""}],
 "resumo_fatos": "",
 "linha_do_tempo": [{"data": "", "fato": "", "fonte": ""}],
 "pontos_de_risco": [{"risco": "", "gravidade": "alta|media|baixa", "como_mitigar": ""}],
 "acao_sugerida": {"peca_id": "", "variante": "", "nome": "", "fundamento_legal": "", "juizo_competente": "", "urgencia": "", "justificativa": "", "fora_da_lista": ""},
 "perguntas_ao_cliente": [""],
 "proximos_passos": [""]
}
```

Junto com o prompt vão: o checklist da área e do tipo (abaixo), a lista fechada de peças da área (com as chaves), o DNA do escritório, a pré-classificação automática e o texto dos documentos.

## 4. Checklists de documentos

Editáveis em `SISTEMA/backend/app/juridico/checklists_documentos.json`. (O) = obrigatório.

### Base (todo caso)

- Cartão CNPJ e contrato social (ou última alteração consolidada) (O)
- Documento de identidade com CPF do representante legal (RG ou CNH) (O)
- Procuração assinada (ad judicia ou para o e-CAC/Regularize) (O)
- Print da situação fiscal no e-CAC (pendências e débitos), com data (O)
- Contrato de honorários assinado (O)

### Transação Tributária e CAPAG — comuns da área

- Extrato da dívida ativa na PGFN (Regularize) com CDAs, números de inscrição, tipo e valor de cada inscrição (O)
- Parcelamentos e transações anteriores, com datas de adesão e de rescisão (se houver) (O)
- DARFs e comprovantes de pagamento das últimas parcelas e de entrada

#### Transação Tributária e CAPAG — Transação tributária (adesão a edital, individual ou entrada indevida) (`transacao`)

- Print do edital vigente no dia (prazo de adesão, entrada, desconto e parcelas), conferido no Regularize (O) — Percentuais, entrada e prazos só valem do edital conferido no dia [CONFERIR].
- Faixa de CAPAG informada pela PGFN no Regularize (A, B, C ou D) (O) — Faixas A e B não têm desconto (só entrada facilitada); o desconto está nas faixas C e D [CONFERIR].
- Relação das inscrições por tipo de dívida (tributária, previdenciária ou não tributária) e modalidade pretendida — Define o que entra na proposta e as modalidades aplicáveis.

#### Transação Tributária e CAPAG — Revisão da CAPAG (capacidade de pagamento) (`capag`)

- Balanço patrimonial, DRE e DFC dos 2 últimos exercícios e do exercício em curso (DFC pelo método direto) — Obrigatório na via efetiva (art. 30 da Portaria PGFN 6.757/2022); sem ele o pedido não é conhecido após a diligência (art. 31, § 1º) [CONFERIR].
- Laudo técnico de viabilidade econômico-financeira, com metodologia e profissional habilitado — Sustenta a capacidade efetiva na via efetiva; sem metodologia explícita a PGFN costuma exigir complemento.
- DARFs pagos nos últimos 12 meses — Vetor da CAPAG presumida: pune quem paga em dia; deve ser contestado se distorce a capacidade.
- Notas fiscais de saída e de entrada (amostra dos últimos 12 meses) — Vetor contestável: as notas de saída são custo e duplicam o dado contábil.
- Contratos de financiamento e extratos de dívidas bancárias e despesas operacionais — Endividamento e despesas operacionais entram na análise (art. 30, III e V, da Portaria PGFN 6.757/2022) [CONFERIR].
- Relação de bens e direitos usados na operação, com matrículas ou notas de aquisição — Patrimônio é avaliado pela utilização na operação (art. 30, parágrafo único) [CONFERIR].
- Decisão da PGFN sobre a CAPAG (para recurso), com data da ciência — Prazo recursal conta da ciência [CONFERIR]; só se recorre se a decisão não reconheceu ganho de faixa.

#### Transação Tributária e CAPAG — Negociação por Programa de Parcelamento (NJP) para cliente impedido (`njp`)

- Documento que comprova o impedimento para a transação (rescisão anterior ou inscrição fora do edital) (O) — Define a via de negociação quando a transação não é possível.
- Parcelamentos vigentes e em atraso (PGFN e Receita Federal), com datas e valores das parcelas (O) — Parcelas em atraso podem levar à rescisão; precisam ser conferidas antes de negociar.
- Fluxo de caixa dos últimos 12 meses e capacidade de pagamento mensal — Dimensiona o valor da parcela proposta.

### Execução Fiscal e Defesa — comuns da área

- Processo de execução fiscal com número (CNJ), vara federal e partes, e petição inicial (O)
- CDA (certidão de dívida ativa) com número de inscrição, valores, datas e fundamento (O)
- Mandado ou AR de citação, auto de penhora, bloqueio (SISBAJUD) ou termo de constrição, com data de juntada

#### Execução Fiscal e Defesa — Embargos, exceção de pré-executividade e defesas na execução fiscal (`execucao`)

- Data da citação ou intimação da penhora (início do prazo de embargos) (O) — Prazo dos embargos conta da citação ou da intimação da penhora [CONFERIR].
- Comprovantes de pagamento, parcelamentos e transações vinculados à inscrição — Base da exceção de pagamento ou parcelamento.
- Datas de constituição do crédito (entrega da declaração ou lançamento) e de cada causa interruptiva — Cômputo de prescrição e decadência (Lei 6.830/1980 e CTN) [CONFERIR].
- Contrato social e alterações da época dos fatos (para redirecionamento ao sócio) — Prova de ausência de poder de gerência ou de dissolução irregular [CONFERIR].
- Extratos bancários e comprovantes do bloqueio ou da penhora (com natureza da conta) — Prova de impenhorabilidade e de valores bloqueados indevidamente.

#### Execução Fiscal e Defesa — Recurso na execução fiscal (apelação ou agravo) (`recurso_ef`)

- Sentença ou decisão recorrida, com data da intimação (O) — Objeto do recurso e prazo recursal, que conta da intimação [CONFERIR].
- Comprovante de interposição e de preparo (se exigido) — Ausência de preparo pode tornar o recurso deserto [CONFERIR].

### Recuperação de Créditos Tributários — comuns da área

- DCTF e EFD-Contribuições (ou EFD-Reinf) dos períodos a recuperar (O)
- DARFs e comprovantes de pagamento dos períodos (com valor e data) (O)
- Notas fiscais de venda e de compra dos períodos

#### Recuperação de Créditos Tributários — Repetição de indébito e compensação tributária, exclusão de base e retificação (`credito`)

- Data de cada pagamento indevido ou a maior (para o cômputo da prescrição) (O) — Prazo de 5 anos para repetição e compensação (art. 168 do CTN; art. 74 da Lei 9.430/1996) [CONFERIR].
- Relatório de faturamento e DRE dos períodos — Demonstra a base de cálculo e a receita considerada (para exclusão de tributo da base).
- Pedido de restituição ou de compensação já protocolado (PER/DCOMP) e decisão, se houver — Define se a via é administrativa ou judicial e o que já foi decidido.
- Decisões ou acórdãos que reconhecem a tese (com número e data), se houver — Sustenta a tese; toda citação deve ser conferida no banco de teses [CONFERIR].

#### Recuperação de Créditos Tributários — Parecer de viabilidade de créditos e memória de cálculo (`parecer_credito`)

- Planilha de apuração do crédito (memória de cálculo) do cliente ou do contador (O) — Números do parecer e da memória de cálculo devem bater com a apuração.
- Balancete ou declaração do contador de encerramento dos períodos — Confirma os valores contábeis que suportam a apuração.
- Documentos de suporte da base de cálculo (notas, contratos e relatórios de faturamento) — Suporta a exclusão ou a inclusão de cada parcela na base.

### Contencioso Administrativo Fiscal — comuns da área

- Auto de infração, notificação de lançamento ou despacho decisório, com data da ciência (O)
- Demonstrativo do lançamento (DCTF, PER/DCOMP, auditoria e termo de fiscalização)
- Documentos que provam a operação (notas, contratos e livros fiscais)

#### Contencioso Administrativo Fiscal — Impugnação e manifestação de inconformidade (defesa administrativa) (`defesa_adm`)

- Data da ciência e prazo para defesa (impugnação ou manifestação) (O) — Prazo de impugnação ou manifestação de inconformidade conta da ciência [CONFERIR].
- Despacho decisório que não homologou a compensação, com o motivo indicado — Define o objeto da impugnação quando a compensação não foi homologada.

#### Contencioso Administrativo Fiscal — Recurso voluntário, embargos e recurso especial no contencioso administrativo (CARF) (`recurso_adm`)

- Acórdão da DRJ ou do CARF, com data da ciência (O) — Objeto do recurso; prazo de recurso conta da ciência [CONFERIR].
- Impugnação ou manifestação anterior e comprovante de protocolo — Mostra o que já foi alegado (vedação de inovação recursal) e a tempestividade.
- Comprovante de depósito recursal ou arrolamento de bens (se exigido) — Exigência para seguimento do recurso [CONFERIR].

### Mandado de Segurança e Planejamento Tributário — comuns da área

- Ato coator (despacho, ofício, negativa no e-CAC ou mensagem do sistema), com print e data (O)
- Protocolo do pedido à Receita ou à PGFN e data do protocolo (O)
- Prova pré-constituída do direito líquido e certo (documentos que dispensam dilação probatória) (O)

#### Mandado de Segurança e Planejamento Tributário — Mandado de segurança (remessa de débitos à PGFN, enquadramento, data de corte ou ato ilegal) (`mandado`)

- Qualificação da autoridade coatora (cargo e unidade da Receita ou da PGFN) — Endereçamento e legitimidade passiva do mandado.
- Extrato do Simples Nacional (PGDAS), DAS e faturamento do período (enquadramento e data de corte) — Prova do enquadramento e da data de corte quando o pedido trata de remessa de débitos.
- Relação dos débitos a serem remetidos à PGFN (DAU) e data de corte — Define o objeto do pedido de remessa e a data de corte pretendida.

#### Mandado de Segurança e Planejamento Tributário — Parecer de planejamento tributário, reorganização societária e consulta à Receita (`planejamento`)

- Descrição da operação planejada ou realizada, com cronograma e data de cada ato (O) — O parecer depende dos fatos concretos e das datas; sem eles não há análise de risco.
- Contrato social alterado e atos societários da operação (cisão, incorporação, fusão ou transformação) — Base da reorganização e da análise de propósito negocial [CONFERIR].
- Simulação comparativa da carga tributária (antes e depois da operação) — Mostra o ganho esperado e o custo do planejamento.
- Consultas, pareceres ou decisões anteriores sobre o mesmo tema (com número e data) — Evita contradição e identifica a interpretação já adotada pela Receita [CONFERIR].
