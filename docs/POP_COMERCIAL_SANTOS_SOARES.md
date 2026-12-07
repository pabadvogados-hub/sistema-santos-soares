# POP Comercial — Atendimento e conversão de leads (Santos & Soares)

Procedimento Operacional Padrão · Santos & Soares Advogados · uso interno da equipe
Versão 2 (01/12/2026): o POP de 17/06/2026, desenhado com a Dr. João Pedro Soares para o CRM Juris Hub,
reescrito para o sistema próprio do escritório. Revisado no mesmo dia, depois que o CRM ganhou as colunas e a
lógica do processo comercial (seções 4, 6, 8, 12, 13 e 14).

Fontes: `AUTOMAÇÕES SANTOS_SOARES/COMERCIAL/POP_ATENDIMENTO_LEADS.html` (versão final de junho),
`PROMPT_JURISHUB_CLAUDE_CHROME.md` (campos e automações pedidos ao Juris Hub) e a leitura do sistema
(`whatsapp/funis.py`, `whatsapp/coluna_lead.py`, `whatsapp/mensagens_padrao.py`, `routers/atendimento.py`,
`migrar_colunas_funil.py`, `SYNC/*_config.json`).

Textos e valores prontos para copiar: `SYNC/kit_boasvindas_config.json` (blocos `consulta_especialista`,
`especialistas` e `mensagens_comerciais`). Mudanças de código que ainda faltam: `docs/AJUSTES_CRM_PENDENTES.md`.

Convenção deste documento: **[EXISTE]** = o sistema já faz; **[MANUAL]** = a equipe faz à mão no sistema;
**[FALTA]** = o sistema ainda não tem, e o POP diz como contornar até existir.

---

## 1. Para que serve

Padronizar o caminho do lead, do primeiro contato ao fechamento, para que todo cliente seja recebido
da mesma forma, todo atendimento fique registrado no card e nenhuma oportunidade se perca.
Dois caminhos: **(A) lead presencial** e **(B) lead digital** (WhatsApp e telefone). Os dois terminam no
mesmo funil do CRM do sistema, que substitui o funil do Juris Hub.

## 2. As três regras de ouro

1. **Todo atendimento presencial é gravado** (com aviso ao cliente) e salvo no Drive, na pasta do lead.
2. **O primeiro atendimento é gratuito.** A SDR não passa valor. A consulta com a especialista
   (R$ 550,00, Pix) só é oferecida quando o cliente decide seguir para a análise de viabilidade, e quem
   fala de honorários é a advogada especialista.
3. **Leads novos são conferidos a cada 30 minutos** no horário de expediente, e o card do CRM fica
   sempre atualizado (coluna certa, origem, especialista e nota com o motivo de toda perda).

## 3. Papéis e quem faz o quê no sistema

| Função | Pessoa (POP de junho) | No sistema | O que faz |
|---|---|---|---|
| Recepção | Renata | usuário a criar (perfil de atendimento) | Recebe o cliente presencial, oferece água/café, leva à sala, avisa a SDR, cadastra o lead presencial se a SDR pedir |
| SDR | Laís ou Luciana | usuárias a criar (perfil de atendimento); entram em `VENDEDORES` do `.env` para serem donas de card | Atende, qualifica, marca o atendimento inicial, cobra a consulta de R$ 550, confere o comprovante, envia as agendas, move os cards |
| Especialistas | Dr. João Pedro Soares (id 1), Dra. Magda (id 3), Dra. Carla (id 4) | já em `juridico/equipe.json` | Conduzem a consulta paga, informam honorários, decidem a contratação |
| Robô de atendimento (IA) | (não existia no Juris Hub) | linha de WhatsApp do escritório | Responde na hora, 24h, identifica a área e faz as perguntas de qualificação; nunca fala valor nem conteúdo jurídico; sai da conversa quando alguém da equipe escreve |

**[FALTA]** Os usuários da Renata, da Laís e da Luciana não existem no banco: criar em Usuários (admin) e
incluir as SDRs em `VENDEDORES` no `config/.env` (dono do card, fila e painel comercial).

## 4. Onde cada etapa do POP mora no CRM

O card do lead nasce no quadro **Triagem WhatsApp** (id 10) e, assim que a área é identificada, passa
para o **quadro da área** (ids 40 a 44; a lista de áreas está sendo redefinida, ver `whatsapp/funis.py`).
Todas as etapas comerciais abaixo acontecem **dentro do quadro da área**.

| Etapa do POP (Juris Hub) | Quadro / coluna no sistema | Como o card chega lá |
|---|---|---|
| 1. Novo Lead | Triagem WhatsApp > **Caixa de Entrada** (WhatsApp) ou quadro da área > **Caixa de Entrada** (telefone/presencial) | [EXISTE] WhatsApp: sozinho, quando a mensagem chega. [MANUAL] telefone e presencial: cadastro do lead pela tela (Cadastro / novo contato) |
| 2. Em Atendimento | quadro da área > **Em Triagem** | [EXISTE] o robô move ao identificar a área. [MANUAL] a SDR move quando ela mesma assume |
| (qualificado, falta agendar) | quadro da área > **Aguardando a Dra.** | [EXISTE] o robô move quando termina a triagem e deixa um resumo em nota interna. Para a Santos & Soares, ler como "qualificado: SDR envia a agenda" |
| 3. Consulta Agendada (atendimento inicial gratuito) | quadro da área > **Consulta Agendada** | [EXISTE] botão do chat "Marcar consulta" com o card antes de "Aguardando Pagamento": registra o atendimento inicial, manda a confirmação institucional (7.4, "Com: Equipe ...") e move o card sozinho; lembrete na véspera e no dia |
| 4. Aguardando Pagamento (Pix R$ 550) | quadro da área > **Aguardando Pagamento** | [EXISTE] coluna padrão do quadro, logo depois de "Consulta Agendada". [MANUAL] a SDR move o card para cá quando o cliente aceita a consulta paga e manda a cobrança (seção 10) |
| 5. Reunião com Especialista | quadro da área > **Reunião com Especialista** | [EXISTE] coluna padrão. Pix conferido, a SDR registra a reunião pelo botão "Marcar consulta" com o card em "Aguardando Pagamento": o sistema entende que é a reunião paga, cita a especialista do campo **Responsável** na confirmação (7.8) e nos lembretes e move o card sozinho para esta coluna |
| Ganho | quadro da área > **Documentos** > **Contrato / Assinatura** > **Ganho**; contratação segue no quadro **Contratação** (id 20) | [EXISTE] ao cair em "Contrato / Assinatura", o sistema pede sozinho documento com foto e comprovante de endereço; contrato e procuração saem pela Contratação (ZapSign) |
| Perdido | **Lead Desqualificado**, **Perdido - Sem resposta**, **Perdido - Não agendou**, **Perdido - Não pagou a consulta**, **Perdido - Sem interesse**, **Perdido** | [EXISTE] as colunas, todas no padrão do quadro, e o painel comercial mostra o motivo de cada uma. [MANUAL] mover e registrar o motivo em nota interna |

Como o sistema protege o funil:

- **O card só anda para a frente.** O robô e o botão "Marcar consulta" nunca devolvem um card: o robô no máximo
  leva o card até "Aguardando a Dra." e não mexe em card que já está em "Consulta Agendada" ou adiante; o botão só
  move se for avanço. Não é preciso desligar a IA nem arrastar o card de volta depois de marcar.
- **O tipo da consulta sai da coluna do card.** Em "Aguardando Pagamento" ou "Reunião com Especialista" o botão
  registra reunião paga com a especialista; em qualquer coluna anterior registra atendimento inicial gratuito.
  Por isso: **mova o card para "Aguardando Pagamento" antes de marcar a reunião paga.** Marcar com o card ainda em
  "Consulta Agendada" registra (e confirma ao cliente) como atendimento inicial.
- **Lead que estava numa perda e voltou:** ao marcar, o card sai da perda e vai para a coluna da consulta.
- [FALTA] A tela ainda não tem seletor de tipo (atendimento inicial / reunião com especialista) nem de
  especialista: quem decide é o backend, pela coluna e pelo campo Responsável.
- **Não crie colunas pela tela.** As colunas acima são do padrão do sistema. Num quadro que já existia antes do
  ajuste, o suporte técnico as cria com `SISTEMA/backend/migrar_colunas_funil.py` (não duplica coluna que
  alguém já tenha criado com o mesmo nome). Se uma delas não aparecer em algum quadro de área, avisar o suporte.

## 5. Campos do card (equivalência com o Juris Hub)

| Campo pedido em junho | Onde fica no sistema | Valores |
|---|---|---|
| Nome completo, telefone | nome e telefone do contato | — |
| Origem | campo **Origem** do card | `WhatsApp`, `Telefone`, `Presencial` (escrever exatamente assim). Lead de anúncio já nasce com `Campanha ...`, que conta como WhatsApp |
| Área do caso | o **quadro** em que o card está (e a etiqueta que o robô grava) | não usar a etiqueta para outra coisa: o robô usa a etiqueta para a área |
| Especialista designada | campo **Responsável** do card | `Dr. João Pedro Soares`, `Dra. Magda`, `Dra. Carla` |
| SDR dona do card | **atendente** (dono do card) | Laís ou Luciana |
| Consulta paga? | a coluna (passou por "Reunião com Especialista" = pagou) + campo **Valor** = 550 + nota "Pix conferido em dd/mm, por X" | [FALTA] campo próprio sim/não |
| Motivo da perda | **nota interna** no card ao mover para Perdido | ver lista de motivos na seção 10 |

## 6. Especialistas e agendas

Agenda separada por advogada no Google Workspace, cada uma com a sua cor.

| Especialista | Cor da agenda (POP de 17/06) | Áreas que atende | Link de agendamento |
|---|---|---|---|
| Dr. João Pedro Silveira Soares | Dourado | [CONFIRMAR] | [PREENCHER] |
| Dra. Magda | Azul | [CONFIRMAR] | [PREENCHER] |
| Dra. Carla | Verde | [CONFIRMAR] | [PREENCHER] |

Observação: o POP de junho registra Carla verde, Magda azul e Cris dourado. Em algumas anotações a cor da
Cris aparece como vermelho (vermelho/vinho é a cor da identidade visual do sistema, escolhida em 17/06).
Confirmar com a Dr. João Pedro Soares e corrigir aqui e em `kit_boasvindas_config.json` > `especialistas`.

O que o sistema tem e não tem:

- [EXISTE] Agenda central do escritório no Google Calendar (prazos, audiências) e o registro de consultas
  por conversa (botão "Marcar consulta"), com lembrete automático na véspera e no dia.
- [FALTA] Agenda por advogada dentro do sistema, link de autoagendamento e o card que anda sozinho quando
  o lead marca horário (no Juris Hub o card subia sozinho para "Consulta Agendada"). Até existir: o link de
  cada agenda é o da página de agendamento do Google Calendar de cada uma; quando o lead marcar, a SDR
  registra no botão "Marcar consulta" (o card anda) e confere no Google.
- [EXISTE] A confirmação e os lembretes citam quem conduz a consulta, para as três especialistas:
  - **Atendimento inicial gratuito** (card antes de "Aguardando Pagamento"): o botão "Marcar consulta" manda a
    7.4 com "Com: Equipe" + nome do escritório (variável `ESCRITORIO_NOME`; sem ela, "Equipe Santos & Soares"),
    e os lembretes falam do "seu atendimento com a equipe". Não cita advogada.
  - **Reunião paga com a especialista** (card em "Aguardando Pagamento"): o botão manda a 7.8 e os lembretes
    citam a especialista do campo **Responsável** do card. Por isso, **antes de marcar, preencha o Responsável
    com a especialista que vai atender** (`Dr. João Pedro Soares`, `Dra. Magda` ou `Dra. Carla`; o sistema também
    entende só "Magda" ou "Carla"). Responsável vazio ou com nome que não é de advogada (SDR, e-mail): a
    confirmação cita a titular, Dr. João Pedro Soares.
  - Os nomes das especialistas e os textos 7.4 / 7.8 vêm de `SYNC/kit_boasvindas_config.json` (blocos
    `especialistas` e `mensagens_comerciais`): o que for corrigido lá muda o que o sistema envia.
  - A caixa "Mandar a confirmação ao cliente agora" continua no botão: deixe marcada. Desmarque só se a
    confirmação já tiver sido enviada por outro meio; os lembretes da véspera e do dia saem de qualquer forma.
- [FALTA] Seletor de tipo e de especialista na tela do "Marcar consulta". Até existir, o tipo vem da coluna do
  card e a especialista vem do campo Responsável (seção 4). Se a reunião for com outra especialista que não a
  do Responsável, corrija o Responsável antes de marcar.

## 7. Mensagens prontas

Tom institucional, sem emoji, assinatura "Equipe Santos & Soares Advogados". Trocar o que está entre
chaves. Os mesmos textos estão em `SYNC/kit_boasvindas_config.json` > `mensagens_comerciais`.

### 7.1 Primeiro contato (lead que chegou por telefone ou presencial e ainda não falou no WhatsApp)
> Olá, {nome}. Aqui é da Santos & Soares Advogados. Recebemos o seu contato e agradecemos a confiança.
>
> Para direcionarmos o seu atendimento à profissional certa, poderia nos contar brevemente a sua situação?
> Se preferir, pode enviar por áudio.

No WhatsApp o robô já faz esse acolhimento sozinho; não repetir.

### 7.2 Agendar o atendimento inicial (com link)
> {nome}, para darmos sequência, vamos agendar o seu atendimento inicial. Por gentileza, escolha o melhor
> dia e horário pelo link: {link_agenda}
>
> Fique tranquilo(a): esse primeiro atendimento não tem custo. Eventual custo só existe nas fases seguintes,
> caso seja necessário avançar, e ele é informado com clareza pela advogada antes de qualquer contratação.

### 7.3 Agendar o atendimento inicial (sem link, oferecendo horários)
> {nome}, para darmos sequência, vamos agendar o seu atendimento inicial. Temos disponibilidade em:
> {opcoes_horario}. Qual opção fica melhor para você?
>
> Fique tranquilo(a): esse primeiro atendimento não tem custo. Eventual custo só existe nas fases seguintes,
> caso seja necessário avançar, e ele é informado com clareza pela advogada antes de qualquer contratação.

### 7.4 Confirmação de agendamento (institucional)
O botão "Marcar consulta" envia este texto sozinho no atendimento inicial; copiar à mão só se a confirmação não
saiu pelo sistema.

> Olá, {nome}. Aqui é da Santos & Soares Advogados.
>
> Confirmamos o seu atendimento:
>
> Data: {data} ({dia_semana})
> Horário: {hora}
> {onde: "Local: Av. Deputado Emílio Carlos, nº 188, Limão, São Paulo/SP" ou "Por chamada de vídeo: {link}" ou "Por ligação, neste número"}
> Com: {com_quem}
>
> Se possível, traga ou envie antes um documento com foto e os papéis que tiver sobre o assunto. Caso precise
> remarcar, basta nos avisar por aqui com antecedência.
>
> Atenciosamente,
> Equipe Santos & Soares Advogados

### 7.5 Lembrete para quem não agendou (follow-up)
1º (no dia seguinte ao envio da agenda):
> Olá, {nome}. Passando para lembrar que o seu atendimento inicial ainda não foi agendado. Assim que nos
> informar o melhor dia e horário, deixamos tudo reservado. Lembramos que esse primeiro atendimento não tem custo.

2º (3 dias depois):
> {nome}, seguimos à disposição para agendar o seu atendimento. Se preferir conversar mais adiante, é só nos avisar por aqui.

Último (7 dias depois do envio da agenda; depois dele, mover para Perdido com o motivo):
> {nome}, este é o nosso último contato sobre o agendamento. Caso queira retomar, basta responder esta
> mensagem. Será um prazer atendê-lo(a).
>
> Equipe Santos & Soares Advogados

### 7.6 Cobrança da consulta com a especialista (R$ 550,00, Pix / Asaas)
> {nome}, conforme conversamos, a consulta de análise de viabilidade do seu caso com a advogada especialista
> tem o valor de R$ 550,00, com pagamento via Pix.
>
> Link de pagamento (Pix ou QR Code): {link_pagamento}
>
> Por segurança, confira que o favorecido é CRISTIANE DE OLIVEIRA SILVA SOCIEDADE INDIVIDUAL DE ADVOCACIA
> (CNPJ 55.233.303/0001-46). O escritório não solicita pagamento em nome de outra pessoa ou empresa.
>
> Após o pagamento, por gentileza, envie o comprovante por aqui. Com a confirmação, encaminhamos as agendas
> das especialistas para você escolher o melhor horário.

Se a Dra. preferir chave Pix fixa em vez do link do Asaas, trocar a linha do link por "Chave Pix: {chave_pix}"
(preencher `consulta_especialista.chave_pix` no JSON).

Lembrete 1 (no dia seguinte, sem comprovante):
> {nome}, passando para lembrar do pagamento da consulta com a especialista (R$ 550,00 via Pix). O link
> continua disponível: {link_pagamento}
>
> Se já realizou o pagamento, pedimos a gentileza de enviar o comprovante por aqui.

Lembrete 2 (3 dias depois; depois dele, conversar com a especialista antes de dar como perdido):
> {nome}, a sua consulta com a especialista segue reservada. Caso tenha ficado alguma dúvida sobre o
> pagamento ou prefira conversar antes, estamos à disposição.

### 7.7 Pagamento confirmado: boas-vindas com as agendas das especialistas
> {nome}, recebemos a confirmação do seu pagamento. Muito obrigado.
>
> Você acaba de dar um passo importante ao garantir a sua reunião com uma das especialistas da Santos & Soares.
> É uma honra recebê-lo(a).
>
> A Santos & Soares é um escritório reconhecido em 13 estados do Brasil, com unidades próprias em Portugal e em
> Barcelona, na Espanha, fruto de mais de 20 anos de história, sede própria e dedicação à excelência no cuidado
> com cada cliente.
>
> A partir de agora, o seu caso será conduzido com a seriedade e o zelo que a sua confiança merece. Abaixo estão
> as agendas das nossas especialistas; basta escolher o horário mais conveniente:
>
> Dr. João Pedro Soares: {link_agenda_cristiane}
> Dra. Magda: {link_agenda_magda}
> Dra. Carla: {link_agenda_carla}
>
> Será um prazer atendê-lo(a).
> Equipe Santos & Soares Advogados

Se a especialista da área já estiver definida no campo Responsável, mandar só o link dela. Os dados
institucionais (13 estados, Portugal, Barcelona, 20 anos) vêm do POP de junho: a Dr. João Pedro Soares confirma
se seguem atuais.

### 7.8 Confirmação da reunião com a especialista
O botão "Marcar consulta", com o card em "Aguardando Pagamento", envia este texto sozinho com a especialista do
campo Responsável; copiar à mão só se a confirmação não saiu pelo sistema.

> Olá, {nome}. Aqui é da Santos & Soares Advogados.
>
> Confirmamos a sua reunião com a {especialista}:
>
> Data: {data} ({dia_semana})
> Horário: {hora}
> {onde}
>
> Se possível, envie antes por aqui os documentos que tiver sobre o caso; assim a reunião rende mais. Caso
> precise remarcar, basta nos avisar com antecedência.
>
> Atenciosamente,
> Equipe Santos & Soares Advogados

### 7.9 Encerramento sem retorno
> Olá, {nome}. Como não tivemos retorno, estamos encerrando este atendimento por ora. Caso queira retomar,
> basta nos chamar por aqui; será um prazer ajudar.
>
> Equipe Santos & Soares Advogados

### 7.10 Quando o lead pergunta valor (SDR)
> Esse primeiro atendimento não tem custo. Valores de eventuais fases seguintes são informados pela advogada
> especialista, com clareza, antes de qualquer contratação.

### 7.11 Aviso de gravação (presencial, dito ao cliente antes de começar)
> Para a sua segurança e para a transparência do atendimento, esta reunião será gravada. O arquivo fica
> guardado de forma sigilosa na pasta do seu atendimento, com acesso restrito à equipe do escritório.

## 8. Fluxo B — lead digital (WhatsApp e telefone)

| # | Quem | O que faz | Onde no sistema |
|---|---|---|---|
| 1 | Robô / SDR | Lead chega. WhatsApp: o robô responde na hora e faz a triagem. Telefone: a SDR atende, cadastra o lead (origem `Telefone`) e manda a 7.1 | [EXISTE] Atendimento (inbox) e CRM. [MANUAL] cadastro do lead de telefone |
| 2 | SDR | A cada 30 min no expediente: abrir "Não lidas" e a Caixa de Entrada / "Aguardando a Dra." dos quadros. Assumir a conversa (o robô sai sozinho quando ela escreve) | [EXISTE] inbox e quadros |
| 3 | SDR | Qualificar (seção 9). Conferir se o card está no quadro da área certa; preencher Origem, Responsável (especialista) e dono do card | [MANUAL] |
| 4 | SDR | Enviar a agenda do atendimento inicial gratuito (7.2 ou 7.3) | [MANUAL] [FALTA] link de autoagendamento próprio |
| 5 | SDR | Lead marcou: registrar pelo botão "Marcar consulta" (caixa de confirmação marcada). O sistema manda a 7.4 com "Com: Equipe ..." e leva o card sozinho para "Consulta Agendada" | [EXISTE] registro, confirmação, movimento e lembretes da véspera e do dia |
| 6 | SDR | Lead não marcou: follow-up 7.5 (1, 3 e 7 dias). Sem resposta depois do último: mover para "Perdido - Não agendou" com nota | [MANUAL] envio dos lembretes e movimento. [FALTA] cadência automática para "não agendou" |
| 7 | Equipe | Atendimento inicial gratuito. Cliente quer seguir para a análise de viabilidade e aceita a consulta de R$ 550 | — |
| 8 | SDR | Mover o card para "Aguardando Pagamento", gerar a cobrança Pix no Asaas (seção 10) e mandar a 7.6; lembretes 1 e 2 se não pagar. Não pagou depois do lembrete 2 e da conversa com a especialista: "Perdido - Não pagou a consulta" | [EXISTE] a coluna. [MANUAL] movimento, cobrança e lembretes: o robô não cobra |
| 9 | SDR | Comprovante chegou: conferir o recebimento no Asaas (seção 10). Registrar nota "Pix R$ 550 conferido em dd/mm por X" e Valor = 550. Preencher o Responsável com a especialista | [MANUAL] |
| 10 | SDR | Mandar a 7.7 com as agendas. Cliente marcou: com o card ainda em "Aguardando Pagamento", registrar pelo botão "Marcar consulta". O sistema manda a 7.8 citando a especialista do Responsável, programa os lembretes e move o card sozinho para "Reunião com Especialista" | [EXISTE] confirmação, lembretes e movimento. [MANUAL] envio da 7.7 |
| 11 | Especialista | Reunião. Fechou: card para "Contrato / Assinatura" (o sistema pede os documentos sozinho) e contratação pelo ZapSign. Não fechou: Perdido com motivo | [EXISTE] pedido de documentos e contratação |

## 9. Qualificação

Regras de junho: a SDR qualifica e classifica; quem decide valor e viabilidade é a especialista. Checklist
mínimo para mover de "Em Triagem" para a etapa de agendamento (validar com a Dr. João Pedro Soares):

1. **Área atendida pelo escritório** (as áreas do quadro). Fora das áreas: coluna "Fora das áreas" da Triagem,
   com resposta cordial; não agendar.
2. **Caso concreto** da própria pessoa ou da família (não só curiosidade genérica).
3. **Não tem advogado constituído no mesmo caso.** Se tem: Lead Desqualificado, motivo "já tem advogado".
4. **Dados mínimos no card:** nome, telefone, origem, área, resumo de 2 a 3 linhas (o robô já deixa o resumo
   de triagem em nota interna) e especialista indicada.
5. **Urgência** (audiência marcada, prazo correndo, citação recebida): avisar a especialista no mesmo dia,
   antes de seguir o fluxo normal.

A SDR nunca diz se a pessoa tem direito, chance, prazo ou valor de causa. O robô segue a mesma regra: conteúdo
jurídico só sai depois de aprovação da advogada (fila "Aguardando aprovação").

## 10. Cobrança da consulta (R$ 550,00, Pix)

- **Gerar a cobrança:** [MANUAL] no painel do Asaas da Santos & Soares, cobrança avulsa, forma Pix, valor R$ 550,00,
  vencimento no dia seguinte, descrição "Consulta de análise de viabilidade com advogada especialista - ADV
  Partners João Pedro Silveira Soares". Copiar o link da fatura (mostra o QR Code e o copia-e-cola) para a mensagem 7.6.
  [FALTA] botão no card que gere a cobrança. O sistema tem a peça técnica (`INTEGRACOES/asaas_cobranca.py`,
  aceita Pix), mas ela é de linha de comando e não está ligada ao CRM.
- **Conferir o pagamento:** o comprovante enviado pelo cliente não basta. Confirmar no Asaas (status
  recebido/confirmado) ou no extrato da conta da chave Pix. [EXISTE] tela Financeiro > Cobranças lista as
  cobranças pagas no mês (acesso de quem tem permissão financeira).
  [FALTA] aviso automático de pagamento no card (webhook do Asaas) e leitura automática do comprovante.
- **Golpe do falso advogado:** a mensagem 7.6 já traz o favorecido e o CNPJ. Nunca passar chave Pix de pessoa
  física nem de outra empresa.
- **Nota fiscal:** seguir a rotina do Financeiro do sistema (fora deste POP).

## 11. Fluxo A — lead presencial

| # | Quem | O que faz | Onde no sistema |
|---|---|---|---|
| 1 | Renata | Recebe, oferece água ou café, leva à sala de reunião e avisa a SDR | — |
| 2 | SDR | Notebook testado antes da chegada (câmera, áudio, internet) e Google Meet já aberto na sala. Antes de começar, aviso de gravação (7.11) | — |
| 3 | SDR | Cadastrar o lead no CRM: quadro da área, coluna "Caixa de Entrada", Origem `Presencial`, Responsável = especialista | [MANUAL] cadastro de contato pela tela; o telefone vira a chave do contato (o sistema não duplica pelo mesmo número) |
| 4 | SDR | Atendimento inicial gratuito: entender o caso e identificar a área. Mover o card para "Consulta Agendada" (ou registrar pelo botão "Marcar consulta" com a data de hoje) | [MANUAL] |
| 5 | SDR | Gravação e documentos no Drive, na pasta do lead (padrão de junho: `Nome_Sobrenome_Data`, ex. `Maria_Silva_17_06_2026`, dentro da pasta Leads) | [FALTA] o sistema cria pasta de lead só para arquivos que chegam pelo WhatsApp (botão "Subir no Drive", pasta `Nome - telefone` dentro de `GOOGLE_PASTA_LEADS_DOCS_NOME`); a gravação do Meet continua sendo salva à mão. Colar o link da pasta em nota interna |
| 6 | SDR | Se exige especialista: seguir os passos 8 a 11 do Fluxo B (cobrança, agendas, reunião) | igual ao digital |
| 7 | SDR | Fechou: contrato e procuração pela Contratação do sistema (ZapSign), conferindo nome, CPF e endereço | [EXISTE] Contratação (substitui os modelos soltos no WhatsApp) |

A planilha de leads presenciais de junho passa a ser o próprio CRM: todo lead presencial vira card com
Origem `Presencial`. Se a Dra. quiser manter a planilha por um tempo, ela é cópia; a fonte é o card.

## 12. Perdas e motivos

Mover para a coluna e escrever o motivo em nota interna, sempre:

| Situação | Coluna |
|---|---|
| Fora das áreas / já tem advogado / não é caso | Lead Desqualificado (ou "Fora das áreas" na Triagem) |
| Não respondeu a triagem | Perdido - Sem resposta |
| Recebeu a agenda e não marcou o atendimento inicial | Perdido - Não agendou |
| Fez o atendimento inicial e não pagou a consulta | Perdido - Não pagou a consulta |
| Disse que não quer | Perdido - Sem interesse |
| Fez a reunião com a especialista e não fechou | Perdido + nota com o motivo |

[EXISTE] O painel comercial mostra cada perda com o motivo da coluna. Se o lead voltar e marcar consulta, o
botão "Marcar consulta" tira o card da perda.

Quem disse "agora não, mais para frente": em vez de Perdido, ligar o fluxo "Retomar contato" no chat
([EXISTE] três lembretes no ano, para sozinho se o lead responder).

## 13. Métricas (mensais, por origem e por especialista)

| Métrica | Como medir hoje |
|---|---|
| Leads novos por origem (WhatsApp, Telefone, Presencial) | [EXISTE] painel comercial (`/api/comercial`) mostra a origem de cada card; contagem por origem exata: [FALTA] filtro pronto |
| Taxa de agendamento (atendimento inicial marcado / leads qualificados) | [EXISTE] histórico de movimento dos cards; consultas registradas por conversa. [FALTA] indicador pronto |
| Comparecimento | [EXISTE] status da consulta (marcada / realizada / cancelada) no botão "Marcar consulta": a SDR marca "realizada" ou "cancelada" |
| Conversão em consulta paga (Aguardando Pagamento > Reunião com Especialista) | [EXISTE] as colunas e o histórico de movimento dos cards; as consultas registradas guardam o tipo (inicial / especialista) e a especialista. [FALTA] indicador pronto; conferir com as cobranças pagas no Asaas |
| Receita de consultas (R$ 550 x pagas) | [EXISTE] Financeiro > Cobranças (Asaas) |
| Conversão em contrato (Ganho / reuniões com especialista), por especialista | [EXISTE] painel comercial conta entradas na esteira de contratação; por especialista: [FALTA] (usa o campo Responsável) |
| Perdas por motivo | [EXISTE] o painel comercial lista os cards que foram para Perdido/Desqualificado por coluna |
| Tempo até o primeiro retorno | [EXISTE] o robô responde na hora no WhatsApp; para telefone/presencial: [FALTA] |

## 14. O que falta no sistema (resumo)

Já resolvido (01/12/2026, ver `docs/AJUSTES_CRM_PENDENTES.md`): colunas "Aguardando Pagamento", "Reunião com
Especialista", "Perdido - Não agendou" e "Perdido - Não pagou a consulta" no padrão dos quadros das áreas
(banco antigo: `migrar_colunas_funil.py`); "Marcar consulta" que só avança e diferencia atendimento inicial de
reunião paga pela coluna; confirmação e lembretes citando a especialista do Responsável ou a equipe.

1. Seletor de tipo (atendimento inicial / reunião com especialista) e de especialista na tela do "Marcar
   consulta" (hoje o backend decide pela coluna do card e pelo campo Responsável).
2. Especialistas lidas de `juridico/equipe.json` (hoje vêm do `kit_boasvindas_config.json`) e
   `CONSULTA_ESPECIALISTA_VALOR` no `.env.example` (sem a variável, vale 550).
3. Cobrança da consulta de R$ 550 a partir do card (Asaas Pix) e baixa automática ao receber.
4. Cadências automáticas "não agendou" e "não pagou" (hoje os fluxos automáticos do sistema não falam de
   pagamento, por desenho).
5. Agenda por advogada e link de autoagendamento que mova o card.
6. Usuários de Renata, Laís e Luciana; `VENDEDORES` no `.env`.
7. Pasta do lead presencial no Drive no padrão `Nome_Sobrenome_Data` com a gravação.

## 15. A confirmar com a Dr. João Pedro Soares

- Quais áreas cada especialista atende (seção 6) e o link de agendamento de cada uma.
- Cor da agenda da Dr. João Pedro Soares (dourado no POP de junho; vermelho em outras anotações).
- Pix: link do Asaas por cobrança ou chave Pix fixa (e qual chave).
- Se os dados institucionais da mensagem 7.7 seguem atuais.
- Se o robô de IA atende no WhatsApp junto com as SDRs ou se fica desligado (o Juris Hub não tinha robô).
- Se o WhatsApp sai do Juris Hub e passa para o sistema (item 4 de `docs/IMPLANTACAO_SANTOS_SOARES.md`).
  Enquanto o Juris Hub continuar com o WhatsApp, este POP vale para o cadastro e o funil, mas as mensagens
  saem pelo Juris Hub.
