# Santos & Soares Advogados: Sistema e Automações

Sistema web do **Santos & Soares Advogados**, escritório de advocacia **tributária para empresas**, de atuação
nacional. Sede em Porto Alegre/RS (Av. Sen. Tarso Dutra, 565, sala 1405, 14º andar, Petrópolis, CEP 90690-140).

> Mote do escritório: "Ajudamos sua empresa a economizar impostos em até 90%".
> Nunca prometer porcentagem de desconto ao lead. "Até 70%" só como teto legal, nunca como garantia.

## O que o sistema faz

- **Comercial (CRM)**: funil tributário único, do lead ao contrato e à execução (ver abaixo), com painel comercial.
- **Atendimento por WhatsApp**: linha própria do escritório, robô de triagem (IA) e fila de aprovação dos sócios.
  Nada de conteúdo jurídico ou valor sai sem aprovação. O robô nunca cita preço.
- **Contratação**: boas-vindas, lista de documentos, procuração eletrônica no e-CAC, contrato e assinatura (ZapSign).
- **Portal do cliente** e **sincronização** de documentos assinados para a pasta da empresa no Drive.
- **Financeiro** (Asaas) e **rotinas automáticas** (robôs em `SYNC/`).

## Funil comercial (quadro 10, entrada única)

| # | Coluna | Significado |
| --- | --- | --- |
| 1 | Caixa de Entrada | lead novo, ainda sem triagem |
| 2 | Em qualificação | robô ou SDR conversando |
| 3 | Qualificado | os 7 campos preenchidos, pronto para a R1 |
| 4 | Falta agendar R1 | falta marcar o diagnóstico gratuito |
| 5 | R1 agendada | diagnóstico marcado (confirmações na véspera e no dia) |
| 6 | R1 feita | diagnóstico realizado |
| 7 | Parecer vendido | empresa comprou o parecer de viabilidade |
| 8 | Parecer em elaboração | parecer sendo feito pela equipe técnica |
| 9 | R2 agendada | reunião de proposta depois do parecer |
| 10 | Proposta | proposta enviada (fixo parcelado + êxito) |
| 11 | Fechou! Contrato enviado | contrato enviado para assinatura |
| 12 | Contrato assinado | contrato assinado (passa à esteira pós-venda) |
| 13 | Em execução | pedido à PGFN, revisão da CAPAG ou adesão em andamento |
| 14 | Follow-up 48h | retorno com data marcada |
| 15 | Perdidos | não respondeu, não quis, não pagou o parecer; o motivo fica na nota |
| 16 | Desqualificado | fora do perfil (sem CNPJ, dívida baixa, já tem advogado tributário) |

Ids e nomes em `SISTEMA/backend/app/whatsapp/funis.py`. Os ids dos quadros (10, 11, 18, 20) são fixos.

## Estrutura

```
SISTEMA/backend/      API (FastAPI): atendimento, CRM, financeiro, portal, comercial
SISTEMA/frontend/     telas (React)
SYNC/                 robôs e rotinas (contratação, boas-vindas, cobrança, produção de documentos, relatórios)
INTEGRACOES/          integrações: Google, ZapSign, Asaas, WhatsApp (D-API), Infinitum (opcional)
config/.env.example   modelo de configuração (copiar para config/.env; NUNCA versionar o .env)
deploy/               crontab, systemd, nginx e scripts de instalação na VPS
docs/                 implantação, POP comercial, onboarding, ajustes pendentes
voz_ia/               agente de voz (ElevenLabs), opcional
```

## Como subir

Local (desenvolvimento):

```
cp config/.env.example config/.env        # preencher os valores (ver docs/IMPLANTACAO_SANTOS_SOARES.md)
pip install -r SISTEMA/backend/requirements.txt
cd SISTEMA/backend && uvicorn app.main:app --reload
```

VPS (produção): `deploy/instalar_vps.sh` e o serviço `deploy/systemd/esc-sistema.service`.
Rotinas automáticas: `deploy/crontab.txt` (a maior parte vem comentada; ligar uma a uma, depois de testar).
O passo a passo completo está em `docs/IMPLANTACAO_SANTOS_SOARES.md`.

## Documentos de referência

- `docs/IMPLANTACAO_SANTOS_SOARES.md`: o que falta para colocar no ar e quem decide cada item.
- `docs/POP_COMERCIAL_SANTOS_SOARES.md`: processo comercial (lead até contrato), com as etapas do funil.
- `docs/ONBOARDING.md`: o que o cliente recebe e envia depois da contratação (e-CAC, documentos).
- `docs/AJUSTES_CRM_PENDENTES.md`: o que ainda precisa ser ajustado no código e nos robôs.
- `docs/ENV_COMERCIAL.md`, `docs/ATENDIMENTO_WHATSAPP.md`, `docs/PASSO_A_PASSO_VPS_E_DOMINIO.md`.

## Módulo tributário separado

O cálculo de dívida, a remessa à PGFN, a revisão da CAPAG e a integração com o e-CAC (Integra Contador, SERPRO)
ficam no projeto **tributario-santos-soares** (github.com/pabadvogados-hub/tributario-santos-soares). Este sistema
não substitui esse módulo: ele cuida do comercial, do atendimento e da contratação.

## Pendências antes de ir ao ar

Ver `docs/IMPLANTACAO_SANTOS_SOARES.md`, seção "Pendências". Resumo: domínio e VPS, número de WhatsApp do escritório,
tokens (Asaas, ZapSign, IA, WhatsApp), valor do parecer (a definir), razão social no cartão CNPJ e quem é a SDR.
