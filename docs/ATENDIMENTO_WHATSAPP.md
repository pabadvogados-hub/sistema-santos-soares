# Atendimento por WhatsApp

Robô de atendimento da Santos & Soares. Atende o carro-chefe do escritório — **Família e Sucessões**
(divórcio, inventário, planejamento sucessório, guarda, alimentos, medidas protetivas) e **Imobiliário e
Regularização** (usucapião, regularização, compra e venda, distrato, locação) — e as áreas secundárias
**Cível e Consumidor**, **Trabalhista** e **Previdenciário**. Empresa pedindo defesa trabalhista cai num
quadro próprio (não é foco do escritório).

## O que o robô faz sozinho

Só mensagens operacionais, sem conteúdo jurídico:

- **Triagem:** acolhe a pessoa, descobre a área e faz as perguntas de qualificação, uma por vez
  (usucapião: tempo e forma da posse, matrícula, IPTU e contas, confrontantes; inventário: quem
  faleceu, bens, herdeiros, testamento, se todos são maiores e concordam — o que abre a via do cartório;
  divórcio: casamento ou união estável, filhos menores, bens, se há acordo; distrato: empresa, valores
  pagos; trabalhista e INSS: o básico de cada um).
  Em medida protetiva o robô pergunta primeiro se a pessoa está em segurança e orienta ligar 190.
  As perguntas ficam em `SISTEMA/backend/app/whatsapp/areas.py`.
- **Respostas padrão:** horário, endereço, como funciona, valores ("a Dra. explica"), áudio.
- **Documentos:** pede a lista curta da área e confirma quando recebe ("recebi, a Dra. confere").
- **Consulta agendada:** confirmação na hora em que é marcada e lembrete na véspera e no dia.
- **Audiência e perícia:** lembrete uma semana antes, na véspera e no dia, com orientações práticas
  por área (ex.: audiência de usucapião: levar os papéis do imóvel; família: não levar as crianças).
- **CRM:** o card nasce na **Triagem WhatsApp**, vai para o quadro da área (**Família e Sucessões** 40,
  **Imobiliário e Regularização** 41, **Cível e Consumidor** 42, **Trabalhista** 43, **Previdenciário** 44
  ou **Empresas** 30) em "Em Triagem" e, quando a triagem
  termina, para "Aguardando a Dra.", com um **resumo de triagem** em nota interna.

## O que só sai com aprovação da Dra.

Tudo o que é conteúdo jurídico:

- se a pessoa tem direito, se dá processo, chance, valores, honorários;
- prazos da lei, artigos, decisões;
- o que a pessoa deve fazer (pedir demissão, assinar, fazer acordo, recorrer);
- **andamento do processo** (o robô monta o rascunho em linguagem simples, a Dra. confere).

Funciona com duas travas: o robô separa a resposta jurídica num rascunho, e um filtro
(`whatsapp/guarda_juridica.py`) relê tudo antes de enviar. Se achar conteúdo jurídico, segura a
mensagem, manda ao cliente só a parte operacional ("a Dra. te responde por aqui") e põe o
rascunho na fila **Aguardando aprovação**. Na fila, a Dra. pode **aprovar** (sai assinado com o nome
dela), **editar e aprovar** ou **rejeitar** (não sai nada). Rascunho com trecho entre colchetes
(`[Dra.: complete ...]`) não sai até ser editado.

Quem aprova: administrador, a advogada titular (`juridico/equipe.json`) ou os e-mails em `APROVACAO_EMAILS`.
Mensagem pedida ao assistente interno (agentes) por quem não aprova também cai na fila.

Campanhas (anúncio de clique para o WhatsApp) já reconhecidas pela frase pré-preenchida
(`whatsapp/funis.py`): Usucapião, Regularização de Imóvel, Inventário, Divórcio, Planejamento
Sucessório, Família, Trabalhista e Geral. O card nasce direto no quadro da área.

## Como ligar a linha

1. No `config/.env`: `ANTHROPIC_API_KEY`, `WEBHOOK_SECRET`, `PUBLIC_BASE_URL` e a linha
   (`WA_ATENDIMENTO_TELEFONE`, `WA_ATENDIMENTO_INSTANCIA`, `WA_ATENDIMENTO_TOKEN`; os nomes antigos
   `WA_RECLAMANTES_*` também valem). Na D-API, a instância é `dapi:<sessão>` e o token é a API Key.
   Também dá para cadastrar pela tela de Números (admin).
2. No painel do provedor, aponte o webhook para
   `https://<domínio>/api/atendimento/webhook/<id do número>/<WEBHOOK_SECRET>`.
3. Reinicie o serviço: os quadros do CRM são criados sozinhos (os que faltarem).
4. Cron (ver `deploy/crontab.txt`): `lembretes_compromisso.py` 1x por dia de manhã e
   `POST /api/atendimento/fluxos/processar` (cadências de assinatura e documentos).
   Teste antes com `python lembretes_compromisso.py --dry-run`.
5. Para desligar o robô numa conversa: botão IA (o atendimento humano assume). Quando alguém da
   equipe escreve pelo chat ou pelo celular, o robô sai daquela conversa.

## Variáveis opcionais

| Variável | Padrão | Para quê |
|---|---|---|
| `ATENDIMENTO_IA_NOME` | Clara | Nome com que o robô se apresenta |
| `SDR_ADVOGADA_RESPONSAVEL` | nome da titular em `equipe.json` | Como o robô cita a advogada |
| `ATENDIMENTO_HORARIO` | de segunda a sexta, das 9h às 18h | Resposta padrão de horário |
| `APROVACAO_EMAILS` | vazio | E-mails extras que podem aprovar |
| `APROVACAO_ALERTA_TEL` | vazio | WhatsApp da Dra. que recebe aviso de item novo na fila |
| `ANDAMENTO_IA` | 0 | 1 = a IA deixa o rascunho de andamento mais natural (continua indo para a fila) |
| `LEMBRETE_SEMANA` | 1 | 0 = não manda o lembrete de uma semana antes |
