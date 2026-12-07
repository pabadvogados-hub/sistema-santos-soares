# Ajustes pendentes no CRM — funil comercial da Santos & Soares

Escrito em 01/12/2026, a partir do POP comercial de junho (`docs/POP_COMERCIAL_SANTOS_SOARES.md`).

**Situação em 01/12/2026 (2ª rodada): aplicado no código o que está marcado [APLICADO]; [PENDENTE] diz o
motivo.** Resumo:

| Item | Situação |
|---|---|
| 1.1 / 1.2 colunas, perdas, origens, valor, corte por `GANHO` (`whatsapp/funis.py`) | [APLICADO] |
| 1.3 banco que já subiu | [APLICADO] script `SISTEMA/backend/migrar_colunas_funil.py` (`--simular`, `--bateria`) |
| 2 `coluna_da_consulta`, `so_avanca`, `e_perda` (`whatsapp/coluna_lead.py`) | [APLICADO] |
| 3.1 `marcar_consulta` só avança e aceita tipo/especialista | [APLICADO] no backend; [PENDENTE] seletor na tela (frontend é de outro agente) |
| 3.2 `ConsultaAgendada.tipo` / `especialista` + migração | [APLICADO] |
| 3.3 confirmação/lembrete citam a especialista; `valores` do POP | [APLICADO] |
| 3.4 fluxos automáticos `consulta_paga` / `nao_agendou` | [PENDENTE] decisão da Dr. João Pedro Soares (robô não cobra) |
| 3.5 cobrança Asaas no card + webhook | [PENDENTE] mexe com dinheiro; depende do 3.4 |
| 3.6 `comercial_kpi.PERDAS` | [APLICADO] |
| 3.7 `juridico/equipe.json` | [PENDENTE] `juridico/*` é de outro agente; o código lê as especialistas do `kit_boasvindas_config.json` |
| 3.8 `config/.env.example` | [PENDENTE] arquivo de outro agente |
| 3.9 nomes da Contratação | [APLICADO] |

Texto original abaixo, com a marca de cada item. Os trechos abaixo foram escritos
contra a versão lida em 01/12/2026 (quadros 10, 40 a 44, `_FUNIL_AREA` com 11 colunas); se a lista de áreas
ou de colunas mudar, manter a **intenção**: as colunas novas entram logo depois de "Consulta Agendada" e antes
de "Documentos", e as perdas novas entram no bloco de perdas.

## 0. Por que importa a ordem e o nome

- `seed_pipelines()` (`routers/atendimento.py`) é **aditivo**: cria só quadro que ainda não existe. Banco que já
  subiu com os quadros das áreas **não ganha** as colunas novas sozinho. Nesse caso, criar as colunas pela tela
  (ou por script no `wa_stages`) além de mudar o `funis.py`.
- `_mover_para_area()` (`routers/atendimento.py`) só deixa o robô **avançar** o card, comparando a posição das
  colunas em `funis.COLUNAS`. Coluna que não está em `funis.COLUNAS` (criada à mão) fica fora dessa trava, e o
  robô pode puxar o card dela de volta para "Aguardando a Dra.". Por isso as colunas precisam estar no código.
- Não renomear "Caixa de Entrada", "Em Triagem", "Lead Desqualificado" nem os "Perdido - ...": há robôs com o nome
  escrito à mão (`SYNC/comercial.py`, `fluxo_quentes_esc.py`, `termometro_leads.py`, `capi_meta.py`,
  `card_apos_ligacao.py`, `fluxo_saiu_esc.py`, `agentes_fluxos.py`).
- `Conversa.etapa` é `String(60)`: nomes de coluna curtos. O valor R$ 550 **não** vai no nome da coluna (mudar o
  preço não pode exigir renomear coluna com histórico).

## 1. `SISTEMA/backend/app/whatsapp/funis.py` [APLICADO]

Aplicado como sugerido, mais: `PERDIDO` também nos quadros Empresas e Contratação (mesmo texto `'Perdido'`),
`CONSULTA_ESPECIALISTA_VALOR` com proteção contra valor inválido no `.env`, e comentário de que o robô não
fala de valor nem cobra.

### 1.1 Colunas novas (bloco "Colunas")

Hoje:

```python
CAIXA = 'Caixa de Entrada'
EM_TRIAGEM = 'Em Triagem'
AGUARDANDO_DRA = 'Aguardando a Dra.'
CONSULTA = 'Consulta Agendada'
DOCUMENTOS = 'Documentos'
CONTRATO = 'Contrato / Assinatura'
QUENTE = 'Lead Quente'                 # nomes da base, mantidos para os robôs herdados
QUALIFICADO = AGUARDANDO_DRA
DESQUALIFICADO = 'Lead Desqualificado'
GANHO = 'Ganho'
```

Sugerido (acrescenta, não troca nenhum nome existente):

```python
# Funil comercial da Santos & Soares (POP de 17/06/2026). Equivalência com as etapas do POP:
#   Novo Lead = CAIXA | Em Atendimento = EM_TRIAGEM | qualificado, falta agendar = AGUARDANDO_DRA
#   Consulta Agendada (atendimento inicial gratuito) = CONSULTA
#   Aguardando Pagamento (consulta R$ 550, Pix) = AGUARDANDO_PAGAMENTO
#   Reunião com Especialista (pagou e marcou) = REUNIAO_ESPECIALISTA
CAIXA = 'Caixa de Entrada'
EM_TRIAGEM = 'Em Triagem'
AGUARDANDO_DRA = 'Aguardando a Dra.'
CONSULTA = 'Consulta Agendada'
AGUARDANDO_PAGAMENTO = 'Aguardando Pagamento'
REUNIAO_ESPECIALISTA = 'Reunião com Especialista'
DOCUMENTOS = 'Documentos'
CONTRATO = 'Contrato / Assinatura'
QUENTE = 'Lead Quente'                 # nomes da base, mantidos para os robôs herdados
QUALIFICADO = AGUARDANDO_DRA
DESQUALIFICADO = 'Lead Desqualificado'
GANHO = 'Ganho'
PERDIDO_SEM_RESPOSTA = 'Perdido - Sem resposta'
PERDIDO_NAO_AGENDOU = 'Perdido - Não agendou'
PERDIDO_NAO_PAGOU = 'Perdido - Não pagou a consulta'
PERDIDO_SEM_INTERESSE = 'Perdido - Sem interesse'
PERDIDO = 'Perdido'

# Origem do lead (campo Conversa.origem). Lead de anúncio continua com 'Campanha ...' (conta como WhatsApp).
ORIGEM_WHATSAPP = 'WhatsApp'
ORIGEM_TELEFONE = 'Telefone'
ORIGEM_PRESENCIAL = 'Presencial'
ORIGENS = (ORIGEM_WHATSAPP, ORIGEM_TELEFONE, ORIGEM_PRESENCIAL)

# Valor da consulta paga com a especialista (o texto das mensagens está em SYNC/kit_boasvindas_config.json).
import os as _os
CONSULTA_ESPECIALISTA_VALOR = float(_os.getenv('CONSULTA_ESPECIALISTA_VALOR') or 550)
```

### 1.2 Lista de colunas dos quadros das áreas

Hoje:

```python
_FUNIL_AREA = [CAIXA, EM_TRIAGEM, AGUARDANDO_DRA, CONSULTA, DOCUMENTOS, CONTRATO, GANHO,
               DESQUALIFICADO, 'Perdido - Sem resposta', 'Perdido - Sem interesse', 'Perdido']

COLUNAS = {
    ...
    FAMILIA: _FUNIL_AREA[:6] + ['Via extrajudicial (cartório)', 'Acordo / Mediação'] + _FUNIL_AREA[6:],
    IMOBILIARIO: _FUNIL_AREA[:6] + ['Via extrajudicial (cartório)', 'Análise de documentação'] + _FUNIL_AREA[6:],
    CIVEL: _FUNIL_AREA[:6] + ['Acordo / Mediação'] + _FUNIL_AREA[6:],
    TRABALHISTA: list(_FUNIL_AREA),
    PREVIDENCIARIO: _FUNIL_AREA[:6] + ['Requerimento / Recurso no INSS'] + _FUNIL_AREA[6:],
    ...
}
```

Atenção: o corte `[:6]` / `[6:]` é por **posição**. Com duas colunas novas antes de "Documentos", o `[:6]`
passaria a cortar no lugar errado (as colunas extras de cada área cairiam antes de "Documentos"). Cortar pela
posição de `GANHO`, que é o que o código quer dizer:

```python
_FUNIL_AREA = [CAIXA, EM_TRIAGEM, AGUARDANDO_DRA, CONSULTA, AGUARDANDO_PAGAMENTO, REUNIAO_ESPECIALISTA,
               DOCUMENTOS, CONTRATO, GANHO,
               DESQUALIFICADO, PERDIDO_SEM_RESPOSTA, PERDIDO_NAO_AGENDOU, PERDIDO_NAO_PAGOU,
               PERDIDO_SEM_INTERESSE, PERDIDO]
_G = _FUNIL_AREA.index(GANHO)          # colunas próprias de cada área entram antes de "Ganho"


def _area(*extras):
    return _FUNIL_AREA[:_G] + list(extras) + _FUNIL_AREA[_G:]


COLUNAS = {
    TRIAGEM: [CAIXA, EM_TRIAGEM, 'Área a definir', 'Fora das áreas', DESQUALIFICADO,
              PERDIDO_SEM_RESPOSTA, PERDIDO],
    FAMILIA: _area('Via extrajudicial (cartório)', 'Acordo / Mediação'),
    IMOBILIARIO: _area('Via extrajudicial (cartório)', 'Análise de documentação'),
    CIVEL: _area('Acordo / Mediação'),
    TRABALHISTA: _area(),
    PREVIDENCIARIO: _area('Requerimento / Recurso no INSS'),
    EMPRESAS: [CAIXA, 'Audiência / Prazo Urgente', 'Diagnóstico', AGUARDANDO_DRA, 'Proposta Enviada',
               'Cliente Ativo', PERDIDO],
    CONTRATACAO: ['Fechou! Boas-vindas e Documentos', 'Fase de Contratação', 'Contrato para Assinatura',
                  'Assinado', 'Ligação: lembrete de documentos', PERDIDO],
    PRODUCAO: ['Aguardando Documentos', 'Producao da Inicial', 'Revisao', 'Distribuicao', 'Distribuida'],
    CLIENTES: ['Novo Cliente', 'Em Atendimento', 'Processo Ativo', 'Aguardando Perícia / Audiência',
               'Resolvido'],
}

# Colunas em que o card ainda é lead comercial (métricas e travas de "só avança").
COLUNAS_COMERCIAIS = (CAIXA, EM_TRIAGEM, AGUARDANDO_DRA, CONSULTA, AGUARDANDO_PAGAMENTO, REUNIAO_ESPECIALISTA)
# Coluna de perda -> motivo legível (painel comercial e relatório mensal).
MOTIVO_PERDA = {
    DESQUALIFICADO: 'Desqualificado (fora das áreas, já tem advogado ou não é caso)',
    PERDIDO_SEM_RESPOSTA: 'Não respondeu',
    PERDIDO_NAO_AGENDOU: 'Recebeu a agenda e não marcou o atendimento inicial',
    PERDIDO_NAO_PAGOU: 'Fez o atendimento inicial e não pagou a consulta',
    PERDIDO_SEM_INTERESSE: 'Disse que não quer',
    PERDIDO: 'Perdido (motivo na nota)',
}
```

Se a reescrita das áreas mudar quais quadros existem, aplicar `_area(...)` a cada quadro de área da versão nova.

### 1.3 Banco que já subiu [APLICADO]

Pronto em `SISTEMA/backend/migrar_colunas_funil.py`:

```
cd /opt/escritorio/SISTEMA/backend
python migrar_colunas_funil.py --simular     # mostra o que criaria
python migrar_colunas_funil.py               # grava (idempotente; --db para outro banco)
python migrar_colunas_funil.py --bateria     # autoteste em memória
```

Diferenças do rascunho abaixo: a coluna nova entra logo depois da anterior dela que já existe no quadro, e as
colunas criadas pela equipe mantêm a posição relativa (o rascunho jogava as colunas fora do `funis.py` para a
posição 0); coluna já criada à mão com o mesmo nome não é duplicada; quadro que não existe é pulado. Rascunho
original, só para referência:

```python
# py -c "..." na VPS, com o serviço parado ou fora do horário. Ajustar QUADROS à versão nova de funis.py.
import sqlite3
from app.whatsapp import funis
con = sqlite3.connect('/opt/escritorio/SISTEMA/backend/sistema_esc.db')
for pid in funis.QUADROS_AREA:
    if pid == funis.EMPRESAS:
        continue
    tem = {r[0] for r in con.execute('select nome from wa_stages where pipeline_id=?', (pid,))}
    for nome in funis.COLUNAS[pid]:
        if nome not in tem:
            # descricao é NOT NULL no modelo (Mapped[str]): passar '' explicitamente
            con.execute('insert into wa_stages (pipeline_id, nome, cor, ordem, descricao) values (?,?,?,?,?)',
                        (pid, nome, '#64748b', 0, ''))
    for i, nome in enumerate(funis.COLUNAS[pid]):
        con.execute('update wa_stages set ordem=? where pipeline_id=? and nome=?', (i, pid, nome))
con.commit()
```

Colunas de `wa_stages` conferidas em 01/12/2026 (`Stage` em `whatsapp/models.py`): `id, pipeline_id, nome
(String(80)), cor, ordem, descricao`. Conferir de novo se o outro agente mexer no modelo.

## 2. `SISTEMA/backend/app/whatsapp/coluna_lead.py` [APLICADO]

As três funções e a docstring entraram como abaixo; `destino()` não mudou.

`destino()` não precisa mudar: o robô continua largando o card em "Em Triagem" e, ao terminar, em
"Aguardando a Dra."; como as colunas novas ficam **depois**, a trava de "só avança" protege os cards que já
estão em pagamento ou em reunião. Acrescentar duas funções que a tela de consulta e as métricas vão usar:

```python
def coluna_da_consulta(tipo):
    """Coluna para onde o botão "Marcar consulta" leva o card.
    'inicial' = atendimento inicial gratuito (Consulta Agendada);
    'especialista' = reunião paga com a especialista (Reunião com Especialista)."""
    return funis.REUNIAO_ESPECIALISTA if (tipo or '') == 'especialista' else funis.CONSULTA


def so_avanca(pid, etapa_atual, etapa_nova) -> bool:
    """True se mover de etapa_atual para etapa_nova é avanço no funil do quadro (ou se não dá para saber).
    Usado pela automação para nunca devolver um card que já pagou para "Consulta Agendada"."""
    ordem = funis.COLUNAS.get(pid, [])
    if etapa_atual not in ordem or etapa_nova not in ordem:
        return True
    return ordem.index(etapa_nova) > ordem.index(etapa_atual)


def e_perda(etapa) -> bool:
    return (etapa or '') == funis.DESQUALIFICADO or (etapa or '').startswith('Perdido')
```

E atualizar a docstring do módulo:

```python
"""Onde o robô de atendimento larga o card do lead.

  - área identificada, triagem em andamento  -> quadro da área, coluna "Em Triagem";
  - triagem terminada (robô encaminhou)      -> quadro da área, coluna "Aguardando a Dra."
                                                (na Santos & Soares: qualificado, a SDR envia a agenda);
  - área não identificada                    -> fica na Triagem para gente olhar.

Depois disso quem move é a equipe (POP comercial): Consulta Agendada -> Aguardando Pagamento ->
Reunião com Especialista -> Documentos / Contrato -> Ganho. O robô nunca move para trás.
...
"""
```

## 3. Fora destes dois arquivos (para a mesma rodada)

Cada item depende do 1 e do 2. Marca de situação no começo de cada um.

1. **[APLICADO no backend; PENDENTE na tela]** Como ficou: `ConsultaReq.tipo` (`'inicial'`, `'especialista'`
   ou vazio) e `ConsultaReq.especialista`. Tipo vazio (o que a tela atual manda) = decidido pela coluna do
   card: em "Aguardando Pagamento" ou "Reunião com Especialista" é a reunião paga, senão atendimento inicial.
   Assim o botão de hoje já leva o card que pagou para "Reunião com Especialista" e cita a especialista do
   campo Responsável, sem mudar a tela. Só move se for avanço (`so_avanca`) ou se o card estava numa perda
   (lead que voltou e marcou sai da perda, como antes). A tela ainda não tem os seletores (frontend é de outro
   agente): com eles, a SDR escolhe o tipo e a especialista explicitamente.

   Texto original: **`routers/atendimento.py`, `marcar_consulta`** (`POST /conversas/{id}/consulta`): hoje move para
   `funis.CONSULTA` sempre, mesmo se o card já estiver em "Aguardando Pagamento" ou "Reunião com Especialista"
   (volta o card). Acrescentar `tipo: str = 'inicial'` e `especialista: str = ''` no `ConsultaReq`, gravar a
   especialista na consulta e mover só se for avanço:

   ```python
   destino = coluna_lead.coluna_da_consulta(req.tipo)
   if (await _coluna_existe(db, conv.pipeline_id, destino) and conv.pipeline_id in funis.QUADROS_AREA
           and coluna_lead.so_avanca(conv.pipeline_id, conv.etapa, destino)):
       await _mover_automatico(db, conv, conv.pipeline_id, destino, user.email, 'ui:consulta')
   ```

   A tela (`frontend/dist/chat-acoes.js`, gaveta "Marcar consulta") precisa de um seletor
   "Atendimento inicial / Reunião com especialista" e de outro com as especialistas.
2. **[APLICADO]** `ConsultaAgendada.tipo` e `.especialista` (também no `to_dict`); migração aditiva em
   `database.init_db()`, no mesmo padrão das outras (`PRAGMA table_info` + `ALTER TABLE`), roda ao subir o backend.
   Texto original: **`whatsapp/models.py`, `ConsultaAgendada`**: coluna `especialista` (String(80), default '') e `tipo`
   (String(20), default 'inicial'), com migração aditiva (`ALTER TABLE wa_consultas ADD COLUMN ...`).
3. **[APLICADO]** `mensagens_padrao.consulta_agendada()` / `lembrete_consulta()` ganharam `com_quem` e `tipo`
   (chamada antiga, sem eles, continua funcionando: atendimento inicial com "a equipe"). Textos lidos de
   `kit_boasvindas_config.json > mensagens_comerciais` (`confirmacao_agendamento`,
   `confirmacao_reuniao_especialista`, `resposta_valores`), com texto de reserva no código se o arquivo faltar.
   `especialista_do_card()` traduz o campo Responsável ("Magda", "Dra. Magda") para o nome do bloco
   `especialistas`; Responsável que não é advogada (SDR, e-mail) é ignorado. `quem_da_consulta()`: reunião paga =
   especialista da consulta > do card > titular; atendimento inicial = especialista escolhida ou "Equipe
   <escritório>". Modalidade telefone não cita mais a titular ("Será por ligação, para este número...").
   `lembretes_compromisso.py` lê `tipo`/`especialista` de `wa_consultas` (e o Responsável do card), com
   consulta de reserva para banco que ainda não ganhou as colunas. `respostas_padrao()['valores']` usa
   `resposta_valores`.
   Texto original: **`whatsapp/mensagens_padrao.py`, `consulta_agendada()` e `lembrete_consulta()`**: hoje citam sempre
   `nome_advogada()` (a titular). Receber `com_quem` (especialista da consulta, ou "a equipe da Santos & Soares" no
   atendimento inicial) e usar o texto institucional de `kit_boasvindas_config.json` >
   `mensagens_comerciais.confirmacao_agendamento` / `confirmacao_reuniao_especialista`. Sem emoji.
   `lembretes_compromisso.py` (raiz) passa `especialista` e `tipo` lidos de `wa_consultas`.
   Também `respostas_padrao()['valores']`: trocar pelo texto `resposta_valores` (diz que o primeiro atendimento
   não tem custo, regra de ouro 2 do POP).
4. **[PENDENTE: decisão da Dr. João Pedro Soares]** Não mexido: a regra "robô nunca cobra pagamento" continua.
   **`routers/atendimento.py`, `FLUXOS`**: a regra atual é "nunca cobram pagamento". Para a cobrança da consulta
   (POP de junho: "automação de IA cobra pagamento + comprovante") seria um fluxo novo `consulta_paga`, com os
   textos `cobranca_consulta_pix`, `lembrete_pagamento_1` e `lembrete_pagamento_2`, disparado ao entrar em
   `funis.AGUARDANDO_PAGAMENTO` (igual ao `contratacao` em `CONTRATO`) e que para quando o pagamento é confirmado.
   Decisão da Dr. João Pedro Soares antes de ligar, porque muda a regra de que robô não fala de dinheiro.
   Idem um fluxo `nao_agendou` (textos `lembrete_agendar_1/2/final`) ao ficar 1 dia em "Aguardando a Dra." sem consulta.
5. **[PENDENTE]** Não mexido (cobrança e baixa de pagamento: fica para quando o item 4 for decidido).
   **Cobrança no card**: rota `POST /conversas/{id}/cobranca-consulta` usando `INTEGRACOES/asaas_cobranca.py`
   (`criar_cobranca(..., tipo='PIX', executar=True)`, `externalReference='consulta-<conversa_id>'` para não
   duplicar), devolvendo o `invoiceUrl` para a mensagem; e webhook do Asaas (`PAYMENT_RECEIVED` /
   `PAYMENT_CONFIRMED`) que escreve a nota "Pix conferido" e move para "Reunião com Especialista". Hoje não há
   webhook do Asaas no sistema.
6. **[APLICADO]** As duas perdas novas entraram em `PERDAS`, com os motivos de `funis.MOTIVO_PERDA`.
   **`routers/comercial_kpi.py`, `PERDAS`**: acrescentar `'Perdido - Não agendou'` e
   `'Perdido - Não pagou a consulta'` (ou passar a ler `funis.MOTIVO_PERDA`). Sem isso o painel mostra o nome cru
   da coluna (a consulta por `like 'Perdido%'` já conta as duas).
7. **[PENDENTE]** `juridico/*` está com outro agente. Enquanto isso, `mensagens_padrao` lê as especialistas
   de `kit_boasvindas_config.json > especialistas` (que agora tem leitor). Ao migrar para o `equipe.json`, trocar
   a leitura em `mensagens_padrao.especialista_do_card()`.
   **`juridico/equipe.json`**: marcar as três como especialistas, com área e cor, para a tela e os textos lerem
   de um lugar só (hoje estão em `kit_boasvindas_config.json` > `especialistas`, que nenhum código lê):

   ```json
   "especialistas": {
     "titular": {"cor_agenda": "dourado", "areas": []},
     "magda":   {"cor_agenda": "azul",    "areas": []},
     "carla":   {"cor_agenda": "verde",   "areas": []}
   }
   ```
8. **[PENDENTE]** Arquivo de outro agente; sem a variável, o código usa 550. Opcional também
   `KIT_BOASVINDAS_CONFIG=` (caminho do kit, se não estiver em `SYNC/` do próprio sistema).
   **`config/.env.example`**: `CONSULTA_ESPECIALISTA_VALOR=550` e, se a Dra. optar por chave fixa,
   `CONSULTA_PIX_CHAVE=`.
9. **[APLICADO]** Alinhado pelos nomes do `funis.py` (o quadro não mudou):
   `contratacao_watcher.py` `ETAPA_PEDIDO = 'Fechou! Boas-vindas e Documentos'`,
   `ETAPA_ZAPSIGN = 'Contrato para Assinatura'`, `ETAPA_LIGAR = 'Ligação: lembrete de documentos'`;
   `kit_boasvindas_config.json` `etapa_gatilho = 'Fechou! Boas-vindas e Documentos'`. Para a esteira da
   assinatura não perder o card na coluna nova: `vigia_assinatura.py` `COL_ZAPSIGN = 'Contrato para Assinatura'`;
   `cobranca_assinatura.py` `ETAPAS_CONTRATACAO_20` aceita os dois nomes (o herdado e o do quadro);
   `fluxo_saiu_esc.py` `FORA_ETAPA` com "Contrato para Assinatura" e as duas perdas novas;
   `agentes_fluxos.py` `AVISO_COLUNA` com os nomes do quadro; `comercial_kpi._fase` conta "Contrato para
   Assinatura" como fase ZapSign. Os textos dos comentários antigos que citam "Contrato no ZapSign" ficaram.
   Texto original: **Nome da primeira coluna da Contratação**: `funis.COLUNAS[CONTRATACAO]` cria
   `'Fechou! Boas-vindas e Documentos'`, mas `SYNC/contratacao_watcher.py` (`ETAPA_PEDIDO`) e
   `SYNC/kit_boasvindas_config.json` (`etapa_gatilho`) procuram `'Fechou! Boas vindas e Documentos para contrato'`
   e o watcher também procura `'Contrato no ZapSign'` e `'Ligação: reaquecimento de documentos'`, que não existem
   no quadro. Herança da base; o vigia da contratação não vai achar os cards até alinhar os nomes. Não mexi em
   `etapa_gatilho` para não divergir do watcher; alinhar os três juntos.
