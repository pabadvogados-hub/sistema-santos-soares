# Implantação: Santos & Soares Advogados

Sistema do escritório tributário (empresas, nacional), sede em Porto Alegre/RS.

## Dados confirmados

| Item | Valor | Onde está |
|---|---|---|
| Nome | Santos & Soares Advogados | `config/.env.example` (`ESCRITORIO_NOME`) |
| CNPJ | 55.233.303/0001-46 | `ESCRITORIO_CNPJ` |
| Endereço | Av. Sen. Tarso Dutra, 565, sala 1405, 14º andar, Petrópolis, Porto Alegre/RS, CEP 90690-140 | `ESCRITORIO_ENDERECO` |
| Telefone | (51) 2160-6641 | a usar na assinatura e nas telas |
| Sócio 1 | Dr. João Pedro Silveira Soares, OAB/RS 126.126, soares@santosesoares.com | `ADVOGADO_TITULAR_*`, `EQUIPE_EMAIL_TITULAR` |
| Sócio 2 | Dr. João Pedro Ferreira Santos, OAB/RS 133.264, santos@santosesoares.com | `EQUIPE_EMAIL_SOCIO`, `PRAZOS_OABS` |
| Atuação | Só tributária, para empresas, nacional | `SISTEMA/backend/app/whatsapp/areas.py` |

## O que já está no código

- **Funil tributário único** (quadro 10), com as 16 colunas do POP. Ids e nomes em `whatsapp/funis.py`.
  Os quadros de área antigos (40 a 44 e 30) não são mais criados.
- **Áreas de triagem**: negociação de dívidas (PGFN e CAPAG), recuperação de créditos, planejamento tributário,
  contencioso fiscal e SED (cartório e produtor rural). Perguntas e documentos em `whatsapp/areas.py`.
- **Campanhas** (anúncio para o WhatsApp) com frases de dívida PGFN, execução, CND travada, recuperação de créditos
  e planejamento tributário. `whatsapp/funis.py > FRASES_CAMPANHA`.
- **Robô sem preço**: o valor do parecer não está no código. `CONSULTA_ESPECIALISTA_VALOR` vazio = o robô nunca cita valor.
- **Cidade e endereço** do escritório vêm do `.env` (Porto Alegre/RS).
- **Kit de boas-vindas** (`SYNC/kit_boasvindas_config.json`): checklist de documentos tributários e procuração no e-CAC.
- **Atendimento**: o robô faz a triagem, pede documentos (lista curta) e encaminha. Toda resposta com conteúdo
  jurídico vai para a fila de aprovação dos sócios.

## Decisões que só o escritório toma (pendências)

1. **Valor do parecer e do contrato.** Tabela de preço: parecer (R1 é gratuita), honorário fixo parcelado e êxito
   sobre o desconto efetivamente obtido. Hoje está tudo em branco. Preencher `CONSULTA_ESPECIALISTA_VALOR` e
   `kit_boasvindas_config.json > consulta_especialista` só depois da decisão.
2. **Quem é a SDR** e quem fecha. Hoje: os dois sócios atendem o comercial. `SDR_*` e `TAREFA_RESPONSAVEL_EMAIL` ficam
   vazios até definirem.
3. **Razão social** completa (a do cartão CNPJ). `ESCRITORIO_RAZAO_SOCIAL` está como A DEFINIR.
4. **E-mail geral** do escritório (`ESCRITORIO_EMAIL`).
5. **Domínio e VPS.** Não há domínio definido no código. Escolher o domínio e preencher `ESCRITORIO_DOMINIO`
   (`docs/PASSO_A_PASSO_VPS_E_DOMINIO.md`).
6. **Número de WhatsApp** do escritório para a linha própria (D-API, `DAPI_*`), e se o atendimento atual em outra
   ferramenta continua ou sai.
7. **Tokens e contas**: Asaas (cobrança), ZapSign (assinatura), chave da IA (Anthropic), Google OAuth (Drive, Agenda,
   Gmail), Meta Ads (se houver campanha paga). Nada disso é versionado: fica só no `config/.env` do servidor.
8. **Assinatura das peças e do parecer**: o nome que sai embaixo (sócio responsável) e a OAB. Hoje `ESC_ADVOGADA_NOME`
   e `ESC_ADVOGADA_OAB` estão com o sócio 1 (OAB/RS 126.126), para conferir.
9. **Modelos de documento** (contrato, procuração, parecer) no timbrado do escritório: enviar os arquivos para as
   pastas de modelos do Drive (`GOOGLE_PASTA_MODELOS_CONTRATO`, `GOOGLE_PASTA_MODELOS_PROCURACAO`,
   `GOOGLE_PASTA_MODELOS_DECLARACAO`).
10. **Integração Infinitum**: não é usada. `SISTEMA_JURIDICO=nenhum` fica como padrão. Só ligar se o escritório
    usar o Infinitum para processos.
11. **Módulo tributário**: o cálculo de dívida, a remessa à PGFN, a revisão da CAPAG e a integração com o e-CAC
    (Integra Contador, SERPRO) ficam no projeto `tributario-santos-soares`
    (github.com/pabadvogados-hub/tributario-santos-soares). Este sistema não replica isso.

## Pendências técnicas (código)

- **Painel comercial** (`SISTEMA/backend/app/routers/comercial_kpi.py`): ainda contém o motor de contratos e de comissão
  do produto trabalhista (lista de contratos, moedas da equipe, "já saiu da empresa"). Foram removidos os tipos
  de processo trabalhistas, as colunas de perda antigas e as campanhas antigas, mas o painel precisa ser reescrito
  com as regras do escritório (parecer + fixo + êxito) antes de ser usado. Enquanto isso, esconder o menu Comercial.
- **Rotinas de contencioso trabalhista e judicial** (audiências, DJEN por processo, produção de peças trabalhistas,
  distribuição e juntada no PJe, vigia de prazos). Não se aplicam a um escritório tributário. Ficam comentadas em
  `deploy/crontab.txt`; não ligar. Os scripts da raiz `audiencias_vigia.py` e `relatorio_audiencias_semana.py` também.
- **Feriados locais** (`SISTEMA/backend/app/controladoria_motor/feriados_locais.json`) são de TJSP, TRT2 e TRF3.
  Para o Rio Grande do Sul precisam ser TJRS e TRF4. Fora da pasta desta entrega.
- **Nomes de campo legados** (`PERDAS`, `TIPOS_RECLAMANTE`, `saiu_no_papo`) e apelidos de área (FAMILIA, TRABALHISTA...)
  em código de outras pastas (`routers/atendimento.py`, `agentes_fluxos.py`, `seed_equipe.py`): ver
  `docs/AJUSTES_CRM_PENDENTES.md`.
- **Textos de robôs** ainda com linguagem de "advogada" e de peça trabalhista (`SYNC/producao_watcher.py`,
  `SYNC/checklist_documentos.py`, `SYNC/fila_ligacao.py`): revisar antes de ligar.

## Subir (resumo)

1. Clonar o repositório na VPS e copiar `config/.env.example` para `config/.env`. Preencher só o que estiver
   resolvido. Não subir o `.env`.
2. Instalar: `bash deploy/instalar_vps.sh <domínio> <e-mail>`.
3. Criar a equipe inicial: `seed_equipe.py <e-mail do sócio 1> <e-mail do sócio 2>` (banco vazio).
4. Ligar as rotinas do `deploy/crontab.txt` uma a uma, depois de testar cada uma sem `--enviar`.
5. Conferir: login dos dois sócios, funil com as 16 colunas, um lead de teste de ponta a ponta.
