# Módulo Tributário

Backend do módulo Tributário do Santos & Soares Advogados (núcleo tributário, Porto Alegre/RS).
Código em `SISTEMA/backend/app/tributario/` e rotas em `SISTEMA/backend/app/routers/tributario.py`.

O módulo **só consulta**. Não transmite declaração, não gera DAS, não adere a parcelamento e não escreve em
nenhum sistema externo.

## O que faz

1. **Raio-X por CNPJ.** Junta o cadastro (Receita, via BrasilAPI), a Lista de Devedores da PGFN, a
   certidão negativa federal (CND), a regularidade do FGTS e uma análise. A análise sai em um de quatro
   vereditos: `OPORTUNIDADE`, `CAUTELA`, `URGENTE` ou `SEM_DIVIDA`.
2. **Coleta de cliente com procuração (e-CAC).** Para clientes que outorgaram ao CNPJ do escritório:
   confere a procuração, baixa a Situação Fiscal (PDF), os parcelamentos do Simples e a caixa postal.
3. **Avaliador da CAPAG.** Diz se vale pedir a revisão (Portaria PGFN 6.757/2022, arts. 21 a 34-B): prazo
   do art. 29, trava do art. 34-B, capacidade x passivo, créditos irrecuperáveis (art. 25) e documentos do
   art. 30. **Não calcula a faixa A/B/C/D**: a fórmula da PGFN não é pública. A faixa sai do Regularize.

## Rotas (todas exigem login)

| Método | Rota | Resumo |
| --- | --- | --- |
| GET | `/api/tributario/status` | Fontes ligadas, modo simulado, gasto do mês e teto |
| POST | `/api/tributario/raiox` | `{"cnpj", "forcar"}` inicia o Raio-X em background |
| GET | `/api/tributario/raiox?limite=50` | Lista os Raio-X |
| GET | `/api/tributario/raiox/{id}` | Relatório completo |
| POST | `/api/tributario/clientes/{cnpj}/coletar` | Coleta do cliente com procuração |
| GET | `/api/tributario/clientes/{cnpj}` | Última coleta do cliente |
| POST | `/api/tributario/capag/avaliar` | Avalia um caso (formato de `capag/exemplo_caso.json`) |
| GET | `/media/tributario/{arquivo}.pdf` | PDF da Situação Fiscal (exige Bearer) |

O PDF não fica em pasta pública: o `/media` é uma rota com login. A tela precisa baixar com o header
`Authorization` e abrir um blob, porque um link `<a href>` comum não envia o token.

Se o Raio-X do mesmo CNPJ foi criado nas últimas 24h e `forcar` é falso, a rota devolve o id existente com
`"reaproveitado": true`, sem nova coleta.

## Fontes

| Fonte | Uso | Custo | Origem |
| --- | --- | --- | --- |
| BrasilAPI (`brasilapi.com.br/api/cnpj/v1/{cnpj}`) | Cadastro, situação, porte, sócios | Grátis | Pública |
| Infosimples: Lista de Devedores PGFN | Dívida inscrita (peça principal) | Pago | Sem procuração |
| Infosimples: CND federal | Certidão negativa / positiva | Pago | Sem procuração |
| Infosimples: FGTS | Regularidade do FGTS | Pago | Sem procuração |
| Infosimples: caixa postal do e-CAC | Mensagens do e-CAC | Pago | Com A1 do escritório e procuração |
| Integra Contador (SERPRO) | Procuração, SITFIS em PDF, parcelamentos PARCSN | Contrato SERPRO | Com A1 do escritório e procuração |
| DJEN | Execuções fiscais | Grátis | **Não integrado nesta versão**: o aviso manda conferir no DJEN |

Veja a seção "Pendências" antes de ligar com dados reais.

## Custos e controle de gasto

- Cada consulta paga é gravada em `trib_gastos` (fonte, CNPJ, valor, data) logo após a resposta.
- **Teto mensal:** `INFOSIMPLES_TETO_MENSAL` (padrão R$ 50,00). Se o gasto do mês somado à estimativa passar do
  teto, a fonte é pulada com aviso e o Raio-X sai parcial. Nunca dá erro.
- **Cache de 24h por CNPJ+fonte** (`trib_cache`). Dentro do prazo, a resposta paga não é cobrada de novo, a
  não ser que `forcar` seja `true`.
- O valor cobrado vem do campo `price` da resposta. Se ele não vier, usa `INFOSIMPLES_CUSTO_ESTIMADO`.

## Modo simulado

Vale quando `TRIBUTARIO_SIMULAR=1`, ou quando ele está vazio e não há `INFOSIMPLES_TOKEN`.

- Nada é enviado para fora. As respostas vêm de `SISTEMA/backend/app/tributario/fixtures/`.
- Nenhum gasto é registrado e os custos saem como zero.
- A análise é por regras, com "sem IA" no resumo.
- O PDF de exemplo é fictício, gerado só para teste.

Use o modo simulado para testar a tela e as rotas sem gastar créditos.

## Como ligar

1. Copie as variáveis de `config/.env.example` (bloco "Tributário") para `config/.env` e preencha.
2. Para Infosimples: defina `INFOSIMPLES_TOKEN`. Com `TRIBUTARIO_SIMULAR=0`, o modo real fica explícito.
3. Para e-CAC: contrate o Integra Contador na Loja SERPRO, defina `SERPRO_CONSUMER_KEY` e
   `SERPRO_CONSUMER_SECRET`, e aponte `CERT_A1_PFX` (o `.pfx` do e-CNPJ do escritório, fora do repositório)
   com `CERT_A1_SENHA`.
4. A análise por IA usa `claude_plano` (o mesmo helper da Controladoria), que depende da ponte do plano
   (`SYNC/claude_ponte.py`, 127.0.0.1:8791). Sem a ponte, a análise cai nas regras simples, marcada.
5. Reinicie o backend. `GET /api/tributario/status` mostra o que ficou ligado.

## Procuração do cliente

O e-CAC só deixa consultar a Situação Fiscal e os parcelamentos de um cliente que outorgou ao escritório:

1. O cliente cadastra a procuração eletrônica no e-CAC para o CNPJ do Santos & Soares, marcando
   o código 00002 (Situação Fiscal) e os de parcelamento conforme o tipo.
2. Desde dezembro de 2025, o escritório precisa **aceitar** a outorga no e-CAC em até 30 dias.
3. Sem procuração, a coleta responde `procuracao.ok = false` com o motivo e não consulta o resto.

## Pendências (não confirmadas)

- **Slugs da Infosimples.** As páginas públicas do catálogo não mostram o slug de API nem os
  parâmetros obrigatórios. Os slugs em `infosimples.py` saíram da regra página → API
  (hífen vira barra) e precisam ser conferidos no painel da Infosimples antes de um teste real:
  `receita-federal/pgfn-devedores`, `receita-federal/pgfn-nova`, `caixa/regularidade`,
  `receita-federal/ecac-caixa-postal`.
- **Formato real das respostas.** O mapeamento da PGFN lê `total_divida`, `naturezas_debitos` e
  `inscricoes`. A página pública da Lista de Devedores mostra só os totais por natureza, sem as inscrições.
  Sem inscrições, o ajuizado e o não ajuizado não são separados e o veredito fica `CAUTELA`.
- **Parâmetros do e-CAC com A1.** `perfil_procurador_cnpj` aparece na página da Infosimples, mas o
  significado exato não foi confirmado. Ele é enviado com o CNPJ do escritório.
- **Integra Contador.** Os idServico (`OBTERPROCURACAO41`, `SOLICITARPROTOCOLO91`, etc.) vêm do conector
  original e não foram reconferidos com o catálogo atual do SERPRO. O campo "ok" da procuração é
  `true` quando a resposta traz dados; o formato também não foi confirmado.
- **DJEN.** Execuções fiscais não são buscadas automaticamente; o relatório deixa o aviso.
- **CNPJ alfanumérico.** A validação aceita só CNPJ numérico (14 dígitos e DV). O formato alfanumérico
  da Receita precisa ser tratado quando for adotado.
- **Teste real.** Nenhuma chamada paga foi feita para validar esses pontos. Testar com um CNPJ de teste e
  o teto baixo antes de liberar para a equipe.

## Arquivos

- `SISTEMA/backend/app/tributario/`: `util.py` (CNPJ), `banco.py` (tabelas), `infosimples.py`, `integra.py`,
  `capag.py`, `raiox.py`, `cliente.py`, `fixtures/`.
- `SISTEMA/backend/app/routers/tributario.py`: as rotas. Registrado em `main_vps.py`.
- `SISTEMA/backend/app/config.py`: campos `INFOSIMPLES_*`, `SERPRO_*`, `CERT_A1_*`, `TRIBUTARIO_*`.
- `config/.env.example`: bloco "Tributário" no fim.


## Teste real (08/12/2026)
- `receita-federal/pgfn/devedores` CONFIRMADO: devolve code 612 "Nenhum devedor encontrado" quando nao ha divida EXIGIVEL, e e COBRADO (R$ 0,30). ATENCAO: a Lista de Devedores NAO mostra divida negociada/parcelada/suspensa (teste: empresa com R$ 21,8 mi negociados no SISPAR veio 612). Por isso 612 gera CAUTELA com aviso, nunca SEM_DIVIDA.
- `receita-federal/pgfn/nova` (CND) e `caixa/regularidade` (FGTS): slugs aceitos; no dia estavam pausados pela Infosimples (code 615, sem custo). O modulo avisa e segue.
- Falta ver o formato da resposta com inscricoes (CNPJ devedor) para conferir o mapeamento de `mapear_pgfn`.
