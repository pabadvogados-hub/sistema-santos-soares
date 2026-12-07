# Atendimento por WhatsApp (Santos & Soares)

## Canal
Linha própria do escritório pela D-API (`ATENDIMENTO_CANAL=dapi`). Um número, uma fila. O sistema recebe as
mensagens, o robô de triagem responde o que é operacional e a equipe assume quando quiser.

## O que o robô faz sozinho (operacional)
- Acolhe quem escreve e faz a triagem pela área tributária (dívida, recuperação de créditos, planejamento,
  contencioso ou SED) com as perguntas de `whatsapp/areas.py`.
- Responde perguntas padrão: horário, endereço, como funciona o atendimento, que o diagnóstico inicial é gratuito.
- Pede os documentos da lista curta da área e confirma quando recebe.
- Confirma a reunião (R1 ou R2) quando é marcada, com lembretes na véspera e no dia.
- Move o card no funil: Caixa de Entrada > Em qualificação > Qualificado (Falta agendar R1).

## O que o robô nunca manda sozinho
Qualquer texto com conteúdo tributário ou jurídico: se a empresa tem direito, chance, prazo, valor de dívida, desconto,
honorário ou o que deve fazer. Isso vai para a **fila de aprovação** (`whatsapp/aprovacao.py`). O robô nunca cita preço
do parecer nem do contrato. Duas travas: o prompt separa o rascunho em `<rascunho_dra>` e `guarda_juridica.py`
relê o que iria ao cliente e segura o que escapar.

## Fila "Aguardando aprovação"
Quem aprova: administrador, os sócios (papel titular em `juridico/equipe.json`) ou os e-mails de `APROVACAO_EMAILS`.
Rascunho com `[... complete ...]` não sai até ser editado. Rejeitar não envia nada.

## Variáveis principais (config/.env)
| Variável | Uso |
| --- | --- |
| `ESCRITORIO_NOME`, `ESCRITORIO_CIDADE`, `ESCRITORIO_UF` | como o robô se apresenta (Porto Alegre/RS) |
| `ATENDIMENTO_IA_NOME` | nome do robô (padrão "Clara") |
| `SDR_ADVOGADA_RESPONSAVEL` | como o robô cita quem responde (vazio = "a equipe do escritório") |
| `SDR_MODELO`, `SDR_MODELO_RESERVA`, `SDR_MODELO_BRIEFING` | modelos de IA usados |
| `APROVACAO_ALERTA_TEL` | WhatsApp de um sócio que recebe aviso de item novo na fila (vazio = não avisa) |
| `CONSULTA_ESPECIALISTA_VALOR` | valor do parecer, só referência (vazio = o robô não cita valor) |

## Limites conhecidos
- Os nomes de área e de funil são do escritório tributário, mas alguns apelidos legados (FAMILIA, TRABALHISTA...)
  continuam no código de `routers/atendimento.py` e `agentes_fluxos.py`. Ver `docs/AJUSTES_CRM_PENDENTES.md`.
- O robô não faz cálculo de dívida: isso é do módulo `tributario-santos-soares`.
