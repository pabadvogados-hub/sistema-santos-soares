# Variáveis do grupo B (qualidade, monitoramento e relatórios)

Para acrescentar ao `config/.env.example` (bloco "Telefones que recebem avisos internos" e um bloco novo
"Monitoramento"). Todas são opcionais: vazio = valor padrão abaixo. Telefone no formato `55DDDNUMERO`;
mais de um, separados por vírgula.

**Regra do destinatário:** cada rotina usa a variável própria; se estiver vazia, manda para a titular
(`ADVOGADA_RESPONSAVEL_TEL`, que já existe no `.env.example`). Sem nenhuma das duas, a rotina só imprime
no log e não envia nada.

## Destinatários

| Variável | Rotina | Padrão |
|---|---|---|
| `SENTINELA_DESTINO` (já existe) | sentinela_automacoes.py | titular |
| `RELATORIO_DIARIO_DESTINO` | relatorio_diario.py | titular |
| `RELATORIO_TERMOMETRO_DESTINO` | relatorio_termometro.py | titular |
| `RELATORIO_LIGACOES_DESTINO` | relatorio_qualidade_ligacoes.py | titular |
| `AFERIDO_DESTINO` | relatorio_leads_aferido.py (os vendedores de `VENDEDORES` com telefone também recebem) | titular |
| `FANTASMA_ALERTA_TEL` | vigia_coluna_fantasma.py | `TEL_ALERTA_EQUIPE`, depois titular |
| `GIT_ALERTA_TEL` | alerta_git_backup.py | titular |

`RELATORIO_FLUXOS_DESTINO` (já existe no `.env.example`) era do `relatorio_fluxos.py`, que não foi portado:
pode sair do modelo ou ficar sem uso.

## Monitoramento (sentinela_automacoes.py)

| Variável | Para que serve | Padrão |
|---|---|---|
| `SENTINELA_BACKEND_URL` | endereço de saúde do sistema | `http://127.0.0.1:8000/health` |
| `SENTINELA_CRONTAB` | arquivo de crontab lido quando `crontab -l` não responde | `deploy/crontab.txt` |
| `SENTINELA_SILENCIOSAS` | rotinas que não escrevem log com a fila vazia: só se cobra erro, não frescor | `transcrever_ligacoes.py,crm_dona.py,estudio_conteudo.py,operador_agente.py,pecas_agente.py,render_carrossel.py,vigia_portal.py` |
| `SENTINELA_IGNORAR` | rotinas fora da vigilância (nome do script, vírgula) | vazio |
| `SENTINELA_REPETIR_H` | de quantas em quantas horas repete o aviso de problema que persiste | `6` |
| `SENTINELA_CLAUDE` | `1` = testa o Claude do servidor (`ESC_CLAUDE_BIN`) às 7h, 13h e 19h | vazio (não testa) |
| `SENTINELA_HEARTBEAT_URL` | POST a cada rodada para um vigia externo saber que a VPS está viva | vazio |
| `SENTINELA_BACKUP_MIN_KB` | tamanho mínimo plausível do backup do banco | `20` |
| `BACKUP_DIR` | pasta do `backup_db.sh` | `/opt/escritorio/backups` |
| `BACKUP_MARCA_DRIVE` | arquivo que o envio do backup para fora do servidor "toca" a cada envio; se definido, a sentinela cobra | vazio (não cobra) |

`VPS_SERVICO` (já existe) dá o nome do serviço conferido no systemd. `ESC_TOKEN_GOOGLE` e `ASAAS_API_TOKEN`
(já existem) ligam as conferências do Google e do Asaas.

## Relatórios

| Variável | Rotina | Para que serve | Padrão |
|---|---|---|---|
| `RELATORIO_DIARIO_PASTA_DRIVE` | relatorio_diario.py | id da pasta do Drive onde fica o painel HTML (sempre o mesmo arquivo) | vazio = sem painel no Drive |
| `RELATORIO_DIARIO_LINK` | relatorio_diario.py | link do painel no fim da mensagem quando não há Drive | `PUBLIC_BASE_URL` |
| `TETO_MIDIA_MES` | relatorio_diario.py | teto mensal de mídia para a projeção (R$) | vazio = sem comparação |
| `AFERIDO_MODELO` | relatorio_leads_aferido.py | modelo que lê a trilha de cada lead | `claude-haiku-4-5` |
| `AFERIDO_IA` | relatorio_leads_aferido.py | `1` = usa a IA também na simulação | vazio (IA só com `--enviar`/`--com-ia`) |
| `AFERIDO_SAUDACAO_AUTOMATICA` | relatorio_leads_aferido.py | início de mensagem automática que não conta como contato da equipe | vazio |
| `RECESSO_EQUIPE` | relatorio_qualidade_ligacoes.py | recesso da equipe, `dd/mm-dd/mm` (ex.: `24/12-03/01`) | vazio = sem recesso |
| `NGINX_ACCESS_LOGS` | relatorio_qualidade_ligacoes.py | log de acesso do nginx (glob, vírgula) | `/var/log/nginx/*access*.log` |
| `GIT_BACKUP_LOG` | alerta_git_backup.py | log do backup, para anexar as últimas linhas no alerta | `/var/log/escritorio/git-backup.log` |
| `GIT_ALERTA_RESPONSAVEL` | alerta_git_backup.py | papel do `juridico/equipe.json` que recebe a tarefa urgente | `titular` |

Usadas e já existentes: `ESCRITORIO_NOME_CURTO`, `ESCRITORIO_UF` (feriados), `META_AD_ACCOUNT`,
`VENDEDORES`/`VENDEDORES_EMAILS`, `TEL_ALERTA_EQUIPE`, `SISTEMA_DB` (ou `ESC_DB`).

## Trava de simulação

`ESC_SIMULAR=1` no ambiente força todas as rotinas do grupo B a só imprimir (nem WhatsApp, nem gravação,
nem serviço externo), mesmo com `--enviar`/`--aplicar`. Útil para ensaio na VPS.
