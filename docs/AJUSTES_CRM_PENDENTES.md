# Ajustes pendentes do CRM (Santos & Soares)

Estado após a adaptação tributária. O que já foi feito está em `whatsapp/funis.py`, `whatsapp/areas.py`,
`whatsapp/coluna_lead.py`, `produto_card.py`, `routers/comercial_kpi.py` (parte), `migrar_colunas_funil.py`
e nos robôs de `SYNC/` que usam os nomes do funil.

## Nomes do funil antigo ainda no código fora da pasta adaptada
Estes arquivos não foram alterados nesta entrega (fora do escopo desta adaptação). Cada um precisa ser ajustado
antes de ligar o sistema para o escritório. Pesquisar por: `Aguardando a Dra.`, `Em Triagem`, `Contrato / Assinatura`,
`Lead Quente`, `Lead Desqualificado`, `Perdido - `, `Ganho`, `Producao da Inicial`, `Distribuicao`.

| Arquivo | O que falta |
| --- | --- |
| `SISTEMA/backend/app/routers/atendimento.py` | seed dos quadros de área (40 a 44), textos de card, gatilho "Contrato / Assinatura", import dos apelidos de área (FAMILIA, IMOBILIARIO, CIVEL, TRABALHISTA, PREVIDENCIARIO) |
| `SISTEMA/backend/app/agentes_fluxos.py` | `COLUNAS_SEGURAS` e `FECHADAS` com os nomes antigos |
| `SISTEMA/backend/app/routers/campanhas_produto.py` | `COLUNA_DE_OURO` e as pastas de produto trabalhista e empresarial |
| `SISTEMA/backend/app/routers/infinitum_webhook.py` | apelidos de área; só importa se o Infinitum for usado |
| `SISTEMA/backend/app/routers/peca.py`, `protocolo_numero.py`, `fiscal.py`, `tarefas_atividade.py`, `portal/jornada.py`, `routers/base_fluxos.py` | nomes de coluna e de produto antigos |
| `SISTEMA/backend/seed_equipe.py`, `routers/agentes.py`, `ficha_entrevista.py` | equipe e papéis de peça da base |
| `SISTEMA/backend/app/juridico/` e `controladoria_motor/` | módulo de peças trabalhistas e controladoria de prazos (outro escopo) |

## Painel comercial (`routers/comercial_kpi.py`)
- Ainda calcula contratos e comissões do produto trabalhista (tipos de processo, moedas da equipe, "já saiu da empresa").
- Ajustado: PIPES_ESC (funil 10, 20, 18, 11), colunas de perda (`PERDAS`), campanhas (`ANUNCIO`), tipos de processo
  (`TIPOS_RECLAMANTE` vazio). A leitura de "já saiu" por fala foi removida; a situação ainda mostra "Já saiu" quando o termômetro marca "saiu" (rótulo trabalhista a trocar).
- Falta reescrever a regra de comissão e de contrato com o modelo do escritório (parecer + fixo + êxito) e tirar a
  visão de produto "trabalhista". Enquanto isso, esconder o menu Comercial para o escritório.

## Robôs de SYNC
- Os nomes entre aspas foram trocados pelo funil novo (`Qualificado`, `R1 agendada`, `Parecer vendido`,
  `Desqualificado`, `Perdidos`, `Fechou! Contrato enviado`, `Contrato assinado`, `Produção do Requerimento`, `Protocolo`,
  `Protocolado`, `Revisão`).
- Comentários e docstrings ainda falam de "advogada", "reclamante", "Producao da Inicial", "Distribuicao": são textos
  de documentação, não afetam a lógica. Revisar aos poucos.
- Robôs de contencioso trabalhista e judicial (`juntada_pje`, `varredura_provas`, `vigia_distribuicao`, `pecas_agente`,
  `producao_watcher`, `aviso_producao`, `checklist_documentos`) não se aplicam ao escritório tributário. Ficam
  comentados no `deploy/crontab.txt`. Não ligar sem decisão do escritório.
- `SYNC/kit_boasvindas_config.json`: valores em branco de propósito (parecer a definir). Favorecido, chave Pix e
  agendas dos sócios a preencher.

## Campos legados
- `wa_conversas.e_reclamante`, `TIPOS_RECLAMANTE`, `saiu_no_papo` (removido): nomes herdados da base; não há mais lógica
  de "reclamante" para o escritório tributário.
- Apelidos de área (FAMILIA, IMOBILIARIO, CIVEL, TRABALHISTA, PREVIDENCIARIO) em `areas.py` e `produto_card.py`
  apontam para as áreas tributárias. Renomear quando os arquivos acima forem ajustados.
- `migrar_colunas_funil.py` serve para banco que já existe: acrescenta as colunas novas sem apagar nem mover card.
  Nomes antigos (ex.: "Consulta Agendada", "Perdido - Sem resposta") precisam ser movidos à mão para a coluna nova.

## Teste de aceite
1. Lead novo entra em Caixa de Entrada; robô conversa; ao identificar a área, vai para Qualificado.
2. Card avança para R1 agendada, R1 feita, Parecer vendido, Parecer em elaboração, R2 agendada, Proposta.
3. Nenhum card volta para trás sozinho.
4. Nenhuma tela ou mensagem cita valor do parecer sem a equipe ter preenchido.
