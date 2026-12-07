# Implantação — Santos & Soares Advogados

Montado em 01/12/2026 a partir da versão atual do sistema (a do sistema-base, com os
módulos de 25/11/2026: financeiro novo, RH, tarefas, controladoria/DJEN, Portal do Cliente,
assistente, agentes de peça, análise de documentos, fila de aprovação do WhatsApp).

## Já configurado

| Item | Onde | Valor |
|---|---|---|
| Marca | `config/.env.example`, telas, peças | Santos & Soares Advogados (curto: Santos & Soares) |
| Pessoa jurídica | `.env` | CRISTIANE DE OLIVEIRA SILVA SOCIEDADE INDIVIDUAL DE ADVOCACIA, CNPJ 55.233.303/0001-46 |
| Titular | `.env`, `equipe.json` | Dr. João Pedro Soares de Oliveira Silva, OAB/RS 126.126 |
| Endereço | `.env`, peças | Av. Deputado Emílio Carlos, nº 188, Limão, São Paulo/SP, CEP [CONFERIR: 02721-000 na mensagem da Dra., 02720-000 na procuração] |
| E-mail | `.env`, `escritorio-config.js` | juridico@oliveiracordeiro.com.br (login admin) |
| Equipe | `equipe.json`, `seed_equipe.py` | Dr. João Pedro Soares (id 1, admin) · automação (id 2) · Dra. Magda (id 3) · Dra. Carla (id 4) |
| Visual | `identidade-advp.css`, logos `logo-esc-*`, `icone*`, portal | logo oficial SANTOS_SOARES (tirada do timbrado), bordô #0B3335 e dourado #C89763 |
| Peças | `juridico/DNA_ESCRITORIO.md`, `peca_engine.py` | estilo das peças reais dela (Proxima Nova 12, 1,5, fecho "São Paulo, data do protocolo eletrônico."); timbrado em `juridico/modelos/TIMBRADO.docx` (fora do git) |
| CRM | `whatsapp/funis.py` | quadros 40 Família e Sucessões, 41 Imobiliário, 42 Cível/Consumidor, 43 Trabalhista, 44 Previdenciário; consulta gratuita -> Aguardando Pagamento (R$ 550) -> Reunião com Especialista. POP em `docs/POP_COMERCIAL_SANTOS_SOARES.md` |
| Prazos | `controladoria_motor/feriados_locais.json` | TJSP 2026/2027, TRT2 2026/2027, TRF3 2026 de atos oficiais (TRF3 2027 pendente) |
| WhatsApp | `ATENDIMENTO_CANAL=dapi` | linha própria do escritório pelo sistema |
| Sistema jurídico externo | `SISTEMA_JURIDICO=nenhum` | cadastro de clientes/processos e tarefas no próprio sistema |
| DJEN | `PRAZOS_OABS=238431/SP` | publicações e prazos pela OAB dela |

## Falta para ligar (pedir à Dr. João Pedro Soares)

1. **6 modelos de peça** que ela mandou em Google Docs (conversa da implantação) e o **timbrado em
   Word** → `SISTEMA/backend/app/juridico/modelos/` (fora do git) e reescrever o `DNA_ESCRITORIO.md`
   com eles. Até lá, fonte/espaçamento das peças estão marcados [CONFERIR].
2. **Nome completo, OAB e e-mail** da Dra. Magda e da Dra. Carla (`equipe.json`, `EQUIPE_EMAIL_MAGDA/CARLA`).
3. **Domínio** do sistema (assumido `sistema.santossoares.com.br`) e a **VPS**.
4. **Número de WhatsApp** do escritório para a sessão D-API (`DAPI_*`). Hoje o atendimento dela roda
   no Juris Hub: decidir se o sistema assume o WhatsApp ou se o Juris Hub continua.
5. **Tokens**: Asaas (`ASAAS_API_TOKEN`), ZapSign (`ZAPSIGN_*`), ADVBOX (`ADVBOX_API_TOKEN`, se ela quiser
   manter o ADVBOX em paralelo), OAuth Google (Agenda/Drive/Gmail), chave da IA.
6. **TRF3 2027**: carregar quando a portaria do 1º grau (CJF3R 867/2026) estiver acessível; até lá o prazo
   do TRF3 em 2027 sai com AVISO. Os 3 modelos de peça restritos no Drive dela (pedir "qualquer pessoa com o link").
7. **Escopo do Anexo I** do contrato (R$ 19.999,00, proposta 008/2026): confirmar quais módulos entram
   e conferir contra esta entrega.

## Subir

Igual ao README: `git clone` na VPS → `config/.env` → `bash deploy/instalar_vps.sh <dominio> <email>` →
`seed_equipe.py juridico@oliveiracordeiro.com.br <magda> <carla>` (banco vazio, para os ids baterem com o `equipe.json`).
