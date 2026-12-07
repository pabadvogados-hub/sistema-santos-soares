# Variáveis novas do grupo C (documentos, Drive, contratos, processos e fiscal)

Copiar para `config/.env.example` (e preencher no `config/.env`). Vazio = o robô usa o padrão
indicado ou pula o item; nenhum id de pasta do Drive fica escrito em código.

| Variável | Usada por | Padrão | O que é |
|---|---|---|---|
| `GOOGLE_PASTA_TRANSCRICOES` | `SYNC/transcricao_drive.py` (e, por ele, `contratacao_watcher`, `producao_watcher`, `checklist_documentos`) | vazio (não usa) | id da pasta de ENTRADA de transcrições no Drive do escritório, onde a equipe sobe a transcrição do atendimento antes de o cliente ter pasta |
| `ORGANIZADOR_DRIVE_LAYOUT` | `SYNC/organizador_drive.py` | vazio (arrumação padrão: 01 PESSOAIS ... 07 CONTRATACAO) | caminho de um JSON com `subpastas`, `destino`, `subpasta_padrao`, `nome_padrao` para trocar a arrumação das subpastas do cliente |
| `DRIVE_SUBPASTA_VERSOES` | `SYNC/limpar_pastas_duplicadas_drive.py` | `VERSOES DESCARTADAS (NAO USAR)` | subpasta da pasta boa do cliente que recebe os arquivos soltos das pastas duplicadas |
| `COBRANCA_DOCS_ETAPA` | `SYNC/cobranca_docs_contrato.py` | `Documentos` (funis.DOCUMENTOS) | coluna dos quadros de área em que o card espera os documentos do contrato |
| `COBRANCA_DOCS_QUADROS` | `SYNC/cobranca_docs_contrato.py` | `40,41,42,43,44` (quadros de área que têm a coluna) | ids dos quadros cobrados, por vírgula. O 20 (Contratação) é sempre excluído: lá cobra o `contratacao_watcher` |
| `COBRANCA_DOCS_MAX_TOQUES` | `SYNC/cobranca_docs_contrato.py` | `5` | lembretes antes de parar e avisar a equipe (`TEL_ALERTA_EQUIPE` ou `alerta_telefone` do `kit_boasvindas_config.json`) |
| `COBRANCA_DOCS_JANELA` | `SYNC/cobranca_docs_contrato.py` | `9-19` | horário de envio (hora inicial-final), só em dia útil |
| `COBRANCA_DOCS_STATE` | `SYNC/cobranca_docs_contrato.py` | `SYNC/cobranca_docs_contrato_state.json` | só para teste em cópia |
| `COBRANCA_FILA_ASSINATURA` | `varredura_assinatura_muda`, `triagem_contratacao`, `guarda_cobranca` | `SYNC/cobranca_fila.json` | fila do `cobranca_assinatura.py`; só mudar para teste |
| `ZAPSIGN_NOMES_INTERNOS` | `varredura_assinatura_muda`, `triagem_contratacao`, `guarda_cobranca` | vazio | nomes COMPLETOS de quem assina pelo escritório no ZapSign, por vírgula (não contam como cliente). Junta-se a `ZAPSIGN_ADVOGADA_NOME` |
| `ZAPSIGN_ADVOGADA_NOME` | já lida por `INTEGRACOES/zapsign_integration.py`; agora também pelos três acima | `Advogada Responsável` | nome do signatário do escritório. **Não está no `.env.example`** (vale incluir) |
| `TAREFA_SENTENCA_PAPEL` | `SYNC/tarefa_sentenca_aviso.py` | `dona_das_tarefas` | papel de `juridico/equipe.json` que recebe a tarefa ATUALIZAR CLIENTE |
| `TAREFA_SENTENCA_PRAZO_UTEIS` | `SYNC/tarefa_sentenca_aviso.py` | `2` | prazo interno da tarefa, em dias úteis |
| `FISCAL_PAPEL` | `SYNC/fiscal_diario.py` | `dona_das_tarefas` | papel de `juridico/equipe.json` que recebe o relatório do fiscal |
| `FISCAL_LOGS` | `SYNC/fiscal_diario.py` | vazio (não vigia log nenhum) | rotinas vigiadas pelo log: `nome=caminho[=minutos],...`. Ex.: `contratacao=/var/log/escritorio/contratacao.log=60,docs contrato=/var/log/escritorio/cobranca-docs-contrato.log=1500`. Rotina diária precisa de minutos >= 1500 |
| `LIMPAR_PROCESSOS_BACKUP_DIR` | `SYNC/limpar_processos_duplicados.py` | `SYNC/` | pasta do backup JSON das linhas apagadas |

Variáveis que já existiam e agora também são lidas pelo grupo C: `GOOGLE_PASTA_RECLAMANTE`
(pasta-mãe das pastas de cliente), `TEL_ALERTA_EQUIPE`, `ASSINATURA_TOQUES_SOCORRO`,
`ESC_CONFIG_ENV`, `SISTEMA_DB` / `ESC_DB` (teste em cópia do banco).
