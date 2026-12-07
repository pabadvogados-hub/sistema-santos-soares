# Variáveis do grupo A (leads e follow-up comercial)

Robôs: `SYNC/recuperar_vacuo.py`, `SYNC/varredura_sem_resposta.py`, `SYNC/ultimo_contato.py`,
`SYNC/fila_quentes_tarefas.py`, `SYNC/relatorio_reaquecimento.py` (peças comuns em
`SYNC/leads_followup_comum.py`). Horários sugeridos em `deploy/crontab_grupo_a.txt`.

Todas são opcionais: em branco, vale o padrão indicado. Para juntar ao `config/.env.example`:

```ini
# ---------- Follow-up comercial (grupo A) ----------
# Leads no vácuo (varredura_sem_resposta.py): WhatsApp interno que recebe o relatório (55DDDNUMERO, vírgula
# separa mais de um); vazio = TEL_ALERTA_EQUIPE
RELATORIO_VACUO_DESTINO=
# horas para trás lidas quando não se passa --desde (padrão 72)
VACUO_HORAS_PADRAO=72
# Retomada depois de queda (recuperar_vacuo.py): segundos entre envios, máximo por rodada, janela de envio
VACUO_INTERVALO_SEG=20
VACUO_LIMITE=40
VACUO_JANELA=8-20
# Fila dos qualificados (fila_quentes_tarefas.py): ids de usuários do sistema que recebem as tarefas, em
# rodízio (ex.: as SDRs). Vazio = VENDEDORES_EMAILS > TAREFA_RESPONSAVEL_EMAIL > papel dona_das_tarefas (equipe.json)
FILA_QUENTES_USUARIOS=
# tarefas por pessoa por dia útil (padrão 12)
FILA_QUENTES_POR_DIA=12
# colunas dos quadros das áreas que entram na fila (vírgula); padrão "Aguardando a Dra."
FILA_QUENTES_COLUNAS=
# prioridade das tarefas: normal | importante | urgente (padrão importante)
FILA_QUENTES_PRIORIDADE=importante
# Relatório da régua (relatorio_reaquecimento.py): outro arquivo de fila, só para teste;
# vazio = SYNC/quentes_fila.json (gravado pelo fluxo_quentes_esc.py)
QUENTES_FILA_ARQ=
```

## Variáveis que já existem e estes robôs também leem

| Variável | Uso aqui |
|---|---|
| `ESC_CONFIG_ENV`, `ESC_DB` / `SISTEMA_DB` | arquivo `.env` e banco (ESC_DB tem prioridade) |
| `ESCRITORIO_NOME_CURTO` (ou `ESCRITORIO_NOME`) | nome do escritório nas mensagens |
| `ATENDIMENTO_IA_NOME` | nome da IA na mensagem de retomada (recuperar_vacuo) |
| `SAUDACAO_WHATSAPP_BUSINESS` | início da saudação automática, que não conta como resposta (recuperar_vacuo) |
| `TEL_ALERTA_EQUIPE`, `QUENTES_AVISO_TEL` | destino dos relatórios internos |
| `VENDEDORES_EMAILS`, `TAREFA_RESPONSAVEL_EMAIL` | quem recebe as tarefas da fila, se `FILA_QUENTES_USUARIOS` estiver vazio |
| `ESC_CLAUDE_BIN` | Claude Code do servidor para a sugestão de resposta (só quando o relatório é enviado) |
| `DAPI_*`, `ASSINATURA_AUTOMACAO` | envio pelo WhatsApp do escritório (SYNC/wa_dapi.py) |
