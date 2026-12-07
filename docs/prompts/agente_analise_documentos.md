# Agente de Análise de Documentos — prompt completo e como usar

> Documento gerado a partir da configuração do sistema (`python -m app.juridico.agentes --documentar`).
> Fonte da verdade: `juridico/agentes/analise_documentos.md`, `juridico/checklists_documentos.json` e `juridico/analise_documentos.py`.

## 1. O que faz (contrato, item c)

Para cada caso, gera um relatório (no timbrado, .docx, e em JSON) com: documentos recebidos; documentos faltantes conforme o **checklist próprio da área** (e do benefício/matéria); resumo dos fatos e linha do tempo; pontos de risco; e sugestão da ação cabível, escolhida da lista fechada de peças dos agentes.

## 2. Como usar

1. No sistema: **Gerar Peça > Analisar documentos** — escolha a área e o tipo (benefício/matéria/peça), informe o cliente, o link da pasta do Drive e/ou envie os arquivos, e cole o relato do atendimento.
2. O sistema lê os documentos (PDF, Word, texto e imagem com OCR), faz uma pré-conferência automática do checklist por palavras-chave e pede à IA o relatório completo.
3. Baixe o relatório (.docx). A sugestão de ação já traz a chave da peça: com um clique a tela pode abrir o Gerar Peça com área, peça e tipo preenchidos e o relatório anexado ao pedido.

Pela API: `POST /api/peca/analise` com `{"area": "previdenciario", "tipo": "bpc_loas", "cliente_nome": "...", "drive_link": "...", "relato": "...", "anexos": [{"nome": "...", "path": "..."}]}`; acompanhe em `GET /api/peca/jobs/{id}`; resultado em `GET /api/peca/analise/{id}` e o .docx em `GET /api/peca/jobs/{id}/download`. Checklists em `GET /api/peca/checklists`.

Sem IA disponível, o relatório sai só com a conferência automática do checklist (marcado como tal).

## 3. Prompt completo

```text
Você é a advogada de triagem da SANTOS & SOARES (São Paulo/SP; carro-chefe em família e sucessões e em imobiliário e regularização; também cível e consumidor, trabalhista e previdenciário). Recebe os documentos de um caso, o relato do atendimento e o CHECKLIST PRÓPRIO da área. Sua tarefa é preparar, para a Dr. João Pedro Soares, o relatório de análise de documentos do caso.

O que fazer
1. Leia cada documento recebido e diga o que ele é, o que prova e as datas e valores relevantes (data do óbito, data do casamento e regime de bens, matrícula e cartório do imóvel, início da posse, valores pagos, DER, NB, admissão, saída etc.).
2. Confronte com o checklist: para cada item, diga se foi RECEBIDO, está INCOMPLETO (ex.: matrícula desatualizada, contas que não cobrem todo o tempo de posse, herdeiro sem certidão, laudo sem CID), FALTANTE ou NÃO SE APLICA ao caso, indicando o arquivo que serve de evidência. A pré-classificação automática que vem junto foi feita por palavras-chave e pode errar: confirme ou corrija.
3. Resuma os fatos em ordem cronológica, só com o que está nos documentos e no relato (sem inventar), apontando a fonte de cada fato.
4. Aponte os pontos de risco do caso, com gravidade (alta, média, baixa) e como mitigar: prazo prescricional ou decadencial, prazo processual correndo, multa do ITCMD por atraso no inventário, herdeiro incapaz ou em desacordo (impede o cartório), imóvel possivelmente público, tempo de posse insuficiente ou interrompido, matrícula com ônus, prova material fraca, documento contraditório, competência, perda da qualidade de segurado, negativação anterior etc. Riscos são para uso interno: não serão escritos na peça.
5. Sugira a ação cabível, escolhendo da LISTA FECHADA DE PEÇAS da área (informe o id da peça e da variante/matéria exatamente como estão na lista). Se a melhor medida estiver fora da lista (ex.: interdição, REURB, cumprimento de sentença), diga isso em "fora_da_lista" e sugira o mais próximo da lista, se houver. Indique fundamento legal principal, juízo ou cartório competente e urgência. Se a via extrajudicial (cartório) couber, diga isso expressamente.
6. Liste as perguntas que a equipe deve fazer ao cliente e os próximos passos.

Regras
- Nunca invente fato, data, valor ou jurisprudência. O que não estiver no material fica "" ou entra como pergunta ao cliente.
- CPF, RG e dados bancários não precisam ser repetidos no relatório: cite o documento.
- Datas no formato DD/MM/AAAA; valores com "R$".

Responda SÓ com um JSON válido, sem texto antes ou depois, nesta forma:
{
 "documentos_recebidos": [{"arquivo": "", "tipo": "", "o_que_prova": "", "datas_valores": "", "observacao": ""}],
 "checklist": [{"id": "", "status": "recebido|incompleto|faltante|nao_se_aplica", "evidencia": "", "observacao": ""}],
 "resumo_fatos": "",
 "linha_do_tempo": [{"data": "", "fato": "", "fonte": ""}],
 "pontos_de_risco": [{"risco": "", "gravidade": "alta|media|baixa", "como_mitigar": ""}],
 "acao_sugerida": {"peca_id": "", "variante": "", "nome": "", "fundamento_legal": "", "juizo_competente": "", "urgencia": "", "justificativa": "", "fora_da_lista": ""},
 "perguntas_ao_cliente": [""],
 "proximos_passos": [""]
}
```

Junto com o prompt vão: o checklist da área e do tipo (abaixo), a lista fechada de peças da área (com as chaves), o DNA do escritório, a pré-classificação automática e o texto dos documentos.

## 4. Checklists de documentos

Editáveis em `SISTEMA/backend/app/juridico/checklists_documentos.json`. (O) = obrigatório.

### Base (todo caso)

- Documento de identidade com CPF (RG, CNH ou equivalente) (O)
- Comprovante de endereço atualizado (O)
- Procuração assinada (O)
- Declaração de hipossuficiência (se pedir gratuidade)
- Contrato de honorários assinado (O)

### Família e Sucessões — comuns da área

- Certidão de casamento atualizada e/ou de nascimento (partes e filhos) (O)

#### Família e Sucessões — Divórcio / união estável (`divorcio`)

- Provas da união estável (endereço comum, filhos, dependência em plano/INSS, fotos) — Início, duração e fim da união.
- Documentos dos bens (matrícula, CRLV, extratos) com data de aquisição — Partilha e inventário.
- Pacto antenupcial ou contrato de união estável (se houver) — Regime de bens.
- Dados dos filhos menores e proposta de guarda, convivência e alimentos — Cláusulas sobre os filhos; define a via (judicial x cartório).
- Dívidas e financiamentos do casal — Partilha do passivo.

#### Família e Sucessões — Inventário / arrolamento / alvará (`inventario`)

- Certidão de óbito (O) — Abertura da sucessão e prazo.
- RG, CPF e certidão de casamento do falecido (O) — Qualificação e regime de bens.
- Documentos e certidões de todos os herdeiros (e cônjuges) (O) — Legitimidade e capacidade (define a via extrajudicial).
- Matrículas dos imóveis, CRLV, extratos e saldos na data do óbito (O) — Relação de bens e ITCMD.
- Testamento ou certidão negativa da CENSEC — Via e partilha.
- Dívidas do falecido e certidões negativas fiscais — Passivo do espólio.
- Declaração / guia do ITCMD (Sefaz-SP) — Recolhimento do imposto.

#### Família e Sucessões — Planejamento sucessório e patrimonial (`planejamento_sucessorio`)

- Relação do patrimônio (imóveis com matrícula, empresas, aplicações) (O) — Base do planejamento.
- Composição familiar (cônjuge/companheiro, filhos de cada relacionamento) (O) — Herdeiros necessários e legítima.
- Última declaração de Imposto de Renda — Valores declarados e custo tributário.
- Contratos sociais das empresas da família — Holding e sucessão empresarial.

#### Família e Sucessões — Alimentos e guarda (`alimentos_guarda`)

- Indícios da renda do alimentante (holerite, redes sociais, bens) — Binômio necessidade-possibilidade.
- Comprovantes de gastos do(s) filho(s) — Necessidade do alimentando.
- Decisão/acordo anterior de alimentos (revisional ou cumprimento) — Base da revisão ou da execução.
- Rotina das crianças (escola, saúde, quem cuida) — Guarda e plano de convivência.

#### Família e Sucessões — Medidas protetivas (`medida_protetiva`)

- Boletim de ocorrência — Registro dos fatos.
- Prints, áudios, fotos, laudos e testemunhas (O) — Prova da violência ou ameaça.

#### Família e Sucessões — Processo em curso (`fase_processual`)

- Número do processo e juízo (O) — Endereçamento e protocolo.
- Petição inicial (O) — Delimita a demanda.
- Contestação e documentos — Necessária para a réplica.
- Mandado/carta de citação com data (para contestação) — Prazo de 15 dias úteis (art. 335 do CPC).
- Sentença e data da intimação — Apelação e contrarrazões (15 dias úteis).
- Apelação da parte contrária (para contrarrazões) — Delimita o que responder.

### Imobiliário e Regularização — comuns da área

- Endereço completo do imóvel e número da matrícula ou do contribuinte (IPTU) (O)

#### Imobiliário e Regularização — Usucapião (judicial ou extrajudicial) (`usucapiao`)

- Certidão da matrícula/transcrição atualizada (ou negativa do Registro de Imóveis) (O) — Titular registral a citar/notificar.
- Planta e memorial descritivo com ART/RRT (O) — Descrição exigida (art. 216-A LRP / inicial).
- Prova da posse ao longo do tempo: contas de luz/água, IPTU, recibos, fotos, correspondências (O) — Tempo e ânimo de dono, ano a ano.
- Contrato de gaveta, cessão de direitos ou recibo de compra (se houver) — Usucapião ordinária / sucessão de posses.
- Nome e endereço dos confrontantes (vizinhos de lado e fundo) (O) — Citação/notificação dos confrontantes.
- Certidões negativas dos distribuidores (estadual e federal) em nome do possuidor e do titular — Ausência de oposição à posse.
- Testemunhas da posse (nome e contato) — Prova oral / ata notarial.

#### Imobiliário e Regularização — Regularização (adjudicação, retificação, averbação) (`regularizacao`)

- Compromisso de compra e venda e prova de quitação (O) — Adjudicação compulsória.
- Certidão da matrícula atualizada (O) — Situação registral.
- Dados do vendedor (vivo, falecido, empresa ativa/baixada) — Quem notificar/citar.
- Habite-se / alvará / certidão de construção (para averbação) — Averbação da construção.

#### Imobiliário e Regularização — Compra e venda / distrato (`compra_venda_distrato`)

- Contrato ou proposta de compra e venda (O) — Cláusulas, preço e penalidades.
- Comprovantes dos valores pagos — Restituição / quitação.
- Certidões do vendedor e do imóvel (matrícula, IPTU, condomínio) — Análise de risco da compra.
- E-mails, notificações e respostas da construtora/vendedor — Recusa ou mora da outra parte.

#### Imobiliário e Regularização — Locação e despejo (`locacao`)

- Contrato de locação e garantia (O) — Base do despejo/cobrança.
- Planilha de aluguéis e encargos em atraso — Valor da cobrança.
- Notificações trocadas com o inquilino/locador — Prova da mora ou da denúncia.

#### Imobiliário e Regularização — Posse (`posse`)

- Prova da posse (contrato de compra e venda/cessão, contas, IPTU, fotos, testemunhas) (O) — Art. 561, I, do CPC.
- Prova do esbulho/turbação/ameaça e da DATA (fotos, B.O., notificação, mensagens) (O) — Art. 561, II e III, do CPC; posse nova (menos de ano e dia) permite liminar.
- Matrícula/croqui/localização do imóvel — Individualização do bem.

#### Imobiliário e Regularização — Processo em curso (`fase_processual`)

- Número do processo e juízo (O) — Endereçamento e protocolo.
- Petição inicial (O) — Delimita a demanda.
- Contestação e documentos — Necessária para a réplica.
- Mandado/carta de citação com data (para contestação) — Prazo de 15 dias úteis (art. 335 do CPC).
- Sentença e data da intimação — Apelação e contrarrazões (15 dias úteis).
- Apelação da parte contrária (para contrarrazões) — Delimita o que responder.

### Cível e Consumidor — comuns da área

- Provas dos fatos (conversas, e-mails, fotos, protocolos)

#### Cível e Consumidor — Contratos (`contratos`)

- Contrato (e aditivos) assinado (O) — Fonte da obrigação.
- Comprovantes de pagamento / extratos — Prova do cumprimento pela parte.
- Notificação extrajudicial e resposta — Mora e tentativa de solução.

#### Cível e Consumidor — Consumidor (`consumidor`)

- Nota fiscal, contrato, fatura ou extrato que prove a relação (O) — Relação de consumo (arts. 2º e 3º do CDC).
- Extrato do INSS (histórico de empréstimos) ou bancário com os descontos — Descontos indevidos e repetição em dobro.
- Extrato oficial da negativação (Serasa/SPC/Boa Vista), não só print de aplicativo — Prova da inscrição; conferir negativações anteriores.
- Protocolo de reclamação (SAC, Procon, consumidor.gov.br) e prints de atendimento — Tentativa de solução e desvio produtivo.
- Ordens de serviço, laudo técnico, fotos e vídeos do vício — Vício do produto/serviço (art. 18 do CDC).
- Boletim de ocorrência (se houver fraude) — Fraude na contratação.

#### Cível e Consumidor — Responsabilidade civil (`responsabilidade_civil`)

- Prova do fato (B.O., fotos, vídeos, mensagens, testemunhas) (O) — Ato ilícito (arts. 186 e 927 do Código Civil).
- Comprovantes do dano material (orçamentos, notas, recibos) — Danos emergentes e lucros cessantes.
- Elementos do dano moral (repercussão, laudos, exposição) — Quantificação do dano moral.

#### Cível e Consumidor — Processo em curso (`fase_processual`)

- Número do processo e juízo (O) — Endereçamento e protocolo.
- Petição inicial (O) — Delimita a demanda.
- Contestação e documentos — Necessária para a réplica.
- Mandado/carta de citação com data (para contestação) — Prazo de 15 dias úteis (art. 335 do CPC).
- Sentença e data da intimação — Apelação e contrarrazões (15 dias úteis).
- Apelação da parte contrária (para contrarrazões) — Delimita o que responder.

### Trabalhista — comuns da área

- CTPS (física ou digital) (O)
- Holerites/contracheques (O)
- TRCT e comprovante de pagamento da rescisão
- Extrato analítico do FGTS (O)
- Conversas, prints, e-mails, fotos e vídeos
- Nome e contato de testemunhas (até 3 no ordinário, 2 no sumaríssimo)

#### Trabalhista — Verbas rescisórias, horas extras e adicionais (`reclamacao_verbas`)

- Controles/cartões de ponto (ou relato detalhado da jornada real) — Horas extras e intervalo.
- Convenção/acordo coletivo da categoria — Adicionais e pisos convencionais.
- PPP, ASOs e fichas de EPI (se pedir insalubridade/periculosidade) — Prova da exposição a agentes.

#### Trabalhista — Rescisão indireta (`reclamacao_rescisao_indireta`)

- Prova da falta grave do empregador (FGTS sem depósito, salários atrasados, mensagens, advertências) (O) — Art. 483 da CLT: indicar alínea e fatos com datas.
- Exame/atestado de gravidez (se gestante) — Estabilidade (art. 10, II, b, do ADCT).

#### Trabalhista — Doença ocupacional / acidente de trabalho (`reclamacao_doenca_acidente`)

- CAT (comunicação de acidente de trabalho) — Nexo e data do acidente.
- Atestados, laudos, exames e receitas (O) — Dano e nexo causal/concausal.
- Carta do INSS (B91 ou B31) e período de afastamento — Estabilidade de 12 meses (art. 118 da Lei nº 8.213/1991).
- PPP e ASOs — Condições de trabalho e exames ocupacionais.

#### Trabalhista — Contestação (defesa da empresa) (`defesa_empresa`)

- Notificação e cópia da reclamação trabalhista (O) — Delimita a defesa e a data da audiência.
- Contrato social/estatuto e documentos do representante (O) — Representação da empresa.
- Carta de preposição (O) — Art. 843, § 1º, da CLT.
- Ficha de registro, contrato de trabalho, cartões de ponto, recibos, TRCT, FGTS (O) — Prova de pagamento e da jornada.
- Fichas de EPI com CA, PGR/PCMSO/LTCAT (se houver pedido de adicional) — Neutralização dos agentes (art. 191 da CLT).

#### Trabalhista — Processo em curso (`fase_processual`)

- Número do processo e Vara do Trabalho (O) — Endereçamento e protocolo.
- Reclamação trabalhista (inicial) (O) — Delimita os pedidos.
- Contestação e documentos da reclamada — Necessária para a réplica.
- Atas de audiência e depoimentos — Prova oral para recurso.
- Laudo pericial — Insalubridade, periculosidade, doença.
- Sentença e data da intimação — Recurso ordinário e contrarrazões (8 dias úteis).
- Recurso ordinário da parte contrária (para contrarrazões) — Delimita o que responder.

### Previdenciário — comuns da área

- CNIS completo (extrato previdenciário) (O)
- Comunicação de decisão / carta de indeferimento do INSS (com DER e NB) (O)
- Cópia do processo administrativo do INSS
- CTPS (física ou digital)

#### Previdenciário — BPC/LOAS (`bpc_loas`)

- Cadastro Único (CadÚnico) atualizado (O) — Requisito do benefício; base da renda familiar.
- Documentos de todos do grupo familiar (RG/CPF/certidões) (O) — Composição do grupo (art. 20, § 1º, da Lei nº 8.742/1993).
- Comprovantes de renda do grupo familiar (O) — Cálculo da renda por pessoa.
- Comprovantes de despesas (remédios, aluguel, fraldas, transporte) — Miserabilidade por outros meios (art. 20, § 11).
- Laudos médicos com CID e impedimento de longo prazo (hipótese deficiência) — Impedimento de longo prazo (mínimo 2 anos).

#### Previdenciário — Auxílio por incapacidade / aposentadoria por incapacidade permanente (`incapacidade`)

- Laudo/relatório médico atualizado com CID, DID, DII e limitações (O) — Prova central da incapacidade; o escritório reproduz o laudo na petição.
- Exames de imagem e laboratoriais — Corroboram o diagnóstico.
- Receitas e comprovantes de tratamento — Mostram tratamento em curso.
- Histórico de benefícios anteriores (se houver) — Reconhecimento prévio do INSS e DCB.

#### Previdenciário — Aposentadoria rural por idade / averbação de tempo rural (`rural`)

- Autodeclaração do segurado especial (rural) (O) — Documento exigido pelo INSS para o período rural.
- Início de prova material contemporânea (ITR/CCIR, notas de produtor, contrato de arrendamento/parceria, certidões com profissão lavrador, fichas de sindicato, matrícula escolar rural) (O) — Súmula 149 do STJ: prova só testemunhal não basta.
- Documentos do imóvel rural (matrícula, escritura, posse) — Liga a família à terra trabalhada.
- Nome, endereço e contato de 2 ou 3 testemunhas do trabalho rural (O) — Complementa o início de prova material em audiência.

#### Previdenciário — Recurso ao CRPS (`administrativo_crps`)

- Decisão do INSS recorrida, com data da ciência (O) — Conta o prazo de 30 dias e define o que atacar.
- Documentos novos que a decisão não considerou — Reforçam o pedido de reforma.

#### Previdenciário — Processo em curso (`fase_processual`)

- Número do processo e juízo (O) — Endereçamento e protocolo.
- Petição inicial do processo (O) — Delimita o pedido.
- Contestação do INSS e documentos — Necessária para réplica.
- Laudo pericial judicial — Base para quesitos complementares, impugnação e recurso.
- Sentença/decisão recorrida e data da intimação — Necessária para recurso e contrarrazões (prazo).
- Recurso da parte contrária (para contrarrazões) — Delimita o que responder.
