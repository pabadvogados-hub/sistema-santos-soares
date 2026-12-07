# Onboarding: depois da contratação

Usado pelo kit de boas-vindas (`SYNC/kit_boasvindas_config.json`) e pela equipe. Começa quando o card vai para
"Fechou! Boas-vindas e Documentos" (Contratação) e o contrato está assinado.

## 1. Boas-vindas (automático)
- Mensagem de boas-vindas com o nome do sócio responsável e o próximo passo.
- Apresentação do escritório (arquivo a definir no Drive; se não houver, o robô pula o item).
- Lista de documentos (abaixo), com prazo.

## 2. Procuração eletrônica no e-CAC (cliente)
O cliente cadastra a procuração eletrônica no e-CAC em favor do CNPJ do escritório:
- **Serviços:** Situação Fiscal (código 00002) e os parcelamentos, conforme o tipo do caso.
- **Aceite:** o escritório aceita a autorização no e-CAC em **até 30 dias** (regra em vigor desde dez/2025).
  Sem o aceite, a equipe não consegue baixar a situação fiscal.
- Enviar ao cliente o passo a passo com print. Se ele não conseguir, a equipe agenda uma chamada de tela.

## 3. Documentos do cliente
| Documento | Para quê |
| --- | --- |
| Contrato social (ou última alteração) e cartão CNPJ | identificar a empresa e os sócios |
| RG ou CNH dos sócios que assinam, e CPF | procuração e contrato |
| Balanço, DRE e DFC (método direto) dos dois últimos exercícios e do exercício corrente | passivo e capacidade de pagamento |
| Extratos bancários dos últimos 12 meses | fluxo de caixa para a proposta |
| Relatório de situação fiscal (e-CAC) | débitos, parcelamentos e pendências |
| CDAs e processos de execução fiscal, se houver | tipo de medida e prazos |

Cobrar o que faltar pelo WhatsApp, em uma mensagem só por dia. O robô não cobra valor.

## 4. Organização no sistema
- Pasta do cliente no Drive com as subpastas padrão (ATOS INTERNOS, DOCUMENTOS DO CLIENTE, PASTA DO CLIENTE).
- Documentos assinados sincronizados para a pasta do cliente (`SYNC/sync_assinados.py`, 3 vezes por dia).
- Card na esteira: Produção do Requerimento (revisão do pedido) > Revisão > Protocolo > Protocolado.

## 5. Primeiro retorno ao cliente
Depois de baixar a situação fiscal e de conferir os documentos, o sócio responsável marca a reunião de
apresentação do plano (passivo, CAPAG, cenários e próximos passos). Honorários e prazos são confirmados por escrito.
