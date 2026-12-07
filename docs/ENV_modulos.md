# Variáveis dos módulos portados em 01/12/2026 (varredura de documentos e kit de boas-vindas)

Módulos que as rotinas de `SYNC/` importavam e que não existiam no repositório:
`SYNC/varredura_provas.py` e `SYNC/kit_boasvindas.py`. Copiar as variáveis novas para
`config/.env.example` (e preencher no `config/.env`). Vazio = o robô usa o padrão indicado ou pula o
item; nenhum id de pasta do Drive nem telefone fica escrito em código.

## Novas

| Variável | Usada por | Padrão | O que é |
|---|---|---|---|
| `VARREDURA_PAPEL_TAREFA` | `SYNC/varredura_provas.py` | `producao` (depois `dona_das_tarefas`) | papel de `juridico/equipe.json` que recebe a tarefa "Completar documentos de X na conversa" quando o card anda para a produção (extrato bancário, itens opcionais e testemunhas que faltaram). Sem equipe, cai em `TAREFA_RESPONSAVEL_EMAIL` ou `REVISORA_EMAIL` |
| `VARREDURA_STATE` | `SYNC/varredura_provas.py` | `SYNC/varredura_provas_state.json` | estado por nome do cliente (lido também pela `cobranca_documentos`); só mudar para teste |
| `VARREDURA_REGISTRO` | `SYNC/varredura_provas.py` | `SYNC/varredura_provas_registro.json` | registro por conversa e mídia do `organizador_drive` (o que já foi arquivado); só mudar para teste |
| `KIT_BOASVINDAS_CONFIG` | `SYNC/kit_boasvindas.py` (já lida por `app/whatsapp/mensagens_padrao.py`) | `SYNC/kit_boasvindas_config.json` | caminho da config do kit |
| `ESC_SIMULAR` | `SYNC/varredura_provas.py`, `SYNC/kit_boasvindas.py` (e o grupo B) | vazio | `1` força simulação mesmo com `--executar`/`enviar=True`: nem WhatsApp, nem Drive, nem visão, nem gravação no banco |

## Já existentes, agora lidas também por estes módulos

`GOOGLE_PASTA_RECLAMANTE` (pasta-mãe dos clientes; a varredura usa antes o `drive_pasta_id` do card),
`TEL_ALERTA_EQUIPE` (avisos da varredura à equipe; vazio = não avisa), `ESC_TOKEN_GOOGLE`,
`ESC_TIMBRADO_DOCX` (sumário de documentos; padrão `SISTEMA/backend/app/juridico/modelos/TIMBRADO.docx`),
`ESC_MEDIA_DIR` (mídia local e cache `contratacao_<conversa>/`), `SISTEMA_DB` / `ESC_DB`,
`ESC_CONFIG_ENV`, `ESCRITORIO_NOME` e `SITE_URL` (kit), `TAREFA_RESPONSAVEL_EMAIL`, `REVISORA_EMAIL`.

## Agendamento

A `varredura_provas.py` não está no `deploy/crontab.txt`. No sistema de origem ela rodava antes da
cobrança de documentos (10h, 14h30 e 18h30, dias úteis). Para ligar:
`python SYNC/varredura_provas.py --executar` (sem a flag = simulação). O kit não tem cron próprio:
quem o dispara é o `contratacao_watcher.py` (fase do pedido).

## Kit de boas-vindas: passos

Saem só os passos com item preenchido no `kit_boasvindas_config.json`: boas-vindas (sempre),
apresentação (`apresentacao_file_id`), site (`site_url` ou `SITE_URL`), artigos (`artigos_url`),
e-book (`ebook_file_id`) e o pedido de documentos (sempre, com `checklist_contratacao`). Para trocar
os textos sem mexer em código, a config aceita `"kit_passos": [{"msg": "...", "anexo": null}]`
(placeholders `{nome}` `{escritorio}` `{site}` `{artigos}` `{checklist}`).
