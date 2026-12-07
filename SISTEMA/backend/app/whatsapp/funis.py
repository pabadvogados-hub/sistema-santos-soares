# -*- coding: utf-8 -*-
"""Funil comercial do Santos & Soares (tributário, empresas): fonte única de nomes, IDs e colunas.

Os IDs são FIXOS de propósito: o seed cria cada quadro com o id abaixo, e os robôs (SYNC/*)
e as telas filtram por esses números. Os NOMES das colunas são os que aparecem no CRM.

Operação:
- Existe UM funil comercial: quadro TRIAGEM (id 10), entrada única do WhatsApp e do telefone.
  Todo lead nasce em "Caixa de Entrada" e avança pelas colunas COLUNAS[TRIAGEM].
- Os quadros de área antigos (40 a 44 e 30) não são mais criados: o funil é o mesmo para
  todas as frentes tributárias. Os símbolos ficam definidos porque routers e robôs herdados
  ainda os importam; QUADRO_DA_AREA aponta todas as áreas para a TRIAGEM.
- Contratou: Contratação (20) -> Produção (18) -> Clientes (11): esteira pós-venda comum.

Para mudar colunas: edite COLUNAS. Os robôs leem os nomes escritos à mão: se renomear uma
coluna, rode a busca de nomes antigos (grep) em SYNC/ e em routers/ antes de publicar.
"""
import os as _os
import unicodedata as _ud

# ---------------- IDs ----------------
TRIAGEM = 10            # FUNIL COMERCIAL (entrada única: WhatsApp, telefone, presencial)
CLIENTES = 11           # cliente com dívida em negociação/execução (pós-venda)
PRODUCAO = 18           # esteira do pedido/requerimento: documentos -> produção -> revisão -> protocolo
CONTRATACAO = 20        # contrato, boas-vindas, procuração no e-CAC e assinatura
EMPRESAS = 30           # legado: quadro de empresa (defesa trabalhista). Não é mais criado.
FAMILIA = 40            # legado: quadro de área, não criado. Ver QUADRO_DA_AREA.
IMOBILIARIO = 41        # legado
CIVEL = 42              # legado
TRABALHISTA = 43        # legado
PREVIDENCIARIO = 44     # legado

# nomes antigos (código e robôs herdados da base ainda importam estes)
RECLAMANTES = TRIAGEM
PALESTRA = 31           # quadro da base que este escritório não usa (não é criado)

# ---------------- Nomes ----------------
NOME = {
    TRIAGEM: 'Funil comercial',
    CONTRATACAO: 'Contratação',
    PRODUCAO: 'Produção',
    CLIENTES: 'Clientes',
}
PIPE_LEADS = NOME[TRIAGEM]
PIPE_CLIENTES = NOME[CLIENTES]
PIPE_PRODUCAO = NOME[PRODUCAO]
PIPE_CONTRATACAO = NOME[CONTRATACAO]
PIPE_EMPRESAS = 'Empresas (legado)'
PIPE_PALESTRA = 'Palestra'

# área tributária (whatsapp/areas.py) -> quadro. Todas caem no funil comercial único.
QUADRO_DA_AREA = {'divida_fiscal': TRIAGEM, 'recuperacao_creditos': TRIAGEM, 'planejamento_tributario': TRIAGEM,
                  'contencioso_fiscal': TRIAGEM, 'sed': TRIAGEM, 'empresa': TRIAGEM}
AREA_DO_QUADRO = {TRIAGEM: 'divida_fiscal'}
QUADROS_AREA = ()       # nenhum quadro de área separado: um funil só

# ---------------- Colunas do funil comercial ----------------
# Funil definido pelo escritório (POP comercial e PRODUTO_E_COMERCIAL, tributário):
#   Caixa de Entrada > Em qualificação > Qualificado > Falta agendar R1 > R1 agendada > R1 feita
#   > Parecer vendido > Parecer em elaboração > R2 agendada > Proposta > Fechou! Contrato enviado
#   > Contrato assinado > Em execução > Follow-up 48h > Perdidos > Desqualificado
# Os símbolos antigos continuam definidos (apontam para a coluna equivalente do novo funil).
# Conversa.etapa é String(60): nome curto, sem valor em reais (mudar o preço não renomeia coluna).
CAIXA = 'Caixa de Entrada'
EM_TRIAGEM = 'Em qualificação'
AGUARDANDO_DRA = 'Qualificado'                       # símbolo legado: era "Aguardando a Dra."
QUALIFICADO = AGUARDANDO_DRA
AGENDAR_R1 = 'Falta agendar R1'
CONSULTA = 'R1 agendada'                             # símbolo legado: era "Consulta Agendada"
R1_FEITA = 'R1 feita'
AGUARDANDO_PAGAMENTO = 'Parecer vendido'             # símbolo legado: era "Aguardando Pagamento"
PARECER_EM_ELABORACAO = 'Parecer em elaboração'
REUNIAO_ESPECIALISTA = PARECER_EM_ELABORACAO         # símbolo legado: era "Reunião com Especialista"
R2_AGENDADA = 'R2 agendada'
PROPOSTA = 'Proposta'
CONTRATO = 'Fechou! Contrato enviado'                # símbolo legado: era "Contrato / Assinatura"
CONTRATO_ASSINADO = 'Contrato assinado'
GANHO = CONTRATO_ASSINADO                            # símbolo legado: era "Ganho"
EM_EXECUCAO = 'Em execução'
FOLLOW_UP = 'Follow-up 48h'
DESQUALIFICADO = 'Desqualificado'
PERDIDO = 'Perdidos'
# Motivos de perda: a coluna é uma só ("Perdidos"); o motivo fica na nota do card.
PERDIDO_SEM_RESPOSTA = PERDIDO
PERDIDO_NAO_AGENDOU = PERDIDO
PERDIDO_NAO_PAGOU = PERDIDO
PERDIDO_SEM_INTERESSE = PERDIDO
# Símbolos de colunas que saíram do funil (mantidos para importação; não viram coluna):
DOCUMENTOS = 'Documentos'
QUENTE = QUALIFICADO

# Origem do lead (campo Conversa.origem).
ORIGEM_WHATSAPP = 'WhatsApp'
ORIGEM_TELEFONE = 'Telefone'
ORIGEM_PRESENCIAL = 'Presencial'
ORIGENS = (ORIGEM_WHATSAPP, ORIGEM_TELEFONE, ORIGEM_PRESENCIAL)

# Valor da R1/parecer NÃO é fixado aqui: o escritório define (variável de ambiente, opcional).
# Sem valor configurado, o robô nunca cita preço. Só referência: a cobrança é feita pela equipe.
try:
    _v = (_os.getenv('CONSULTA_ESPECIALISTA_VALOR') or '').strip()
    CONSULTA_ESPECIALISTA_VALOR = float(_v.replace(',', '.')) if _v else None
except ValueError:
    CONSULTA_ESPECIALISTA_VALOR = None

# Campanhas (anúncio de clique para o WhatsApp): origem -> área tributária
CAMPANHA_DIVIDA_PGFN = 'Campanha Dívida PGFN'
CAMPANHA_EXECUCAO = 'Campanha Execução Fiscal'
CAMPANHA_CND = 'Campanha CND e Certidão Travada'
CAMPANHA_RECUPERACAO = 'Campanha Recuperação de Créditos'
CAMPANHA_PLANEJAMENTO = 'Campanha Planejamento Tributário'
CAMPANHA_GERAL = 'Campanha Geral'

# Frase exclusiva de cada anúncio (mensagem pré-preenchida). Comparação sem acento e minúscula.
FRASES_CAMPANHA = {
    CAMPANHA_DIVIDA_PGFN: ('quero negociar minha divida com a pgfn', 'quero renegociar a divida da empresa'),
    CAMPANHA_EXECUCAO: ('estou com execucao fiscal', 'quero sair da execucao fiscal'),
    CAMPANHA_CND: ('minha cnd esta travada', 'quero regularizar minha certidao'),
    CAMPANHA_RECUPERACAO: ('quero recuperar creditos de impostos', 'quero recuperar impostos pagos'),
    CAMPANHA_PLANEJAMENTO: ('quero economizar impostos', 'quero planejamento tributario'),
    CAMPANHA_GERAL: ('vim pelo instagram', 'quero falar com o escritorio'),
}
AREA_DA_CAMPANHA = {
    CAMPANHA_DIVIDA_PGFN: 'divida_fiscal', CAMPANHA_EXECUCAO: 'contencioso_fiscal',
    CAMPANHA_CND: 'divida_fiscal', CAMPANHA_RECUPERACAO: 'recuperacao_creditos',
    CAMPANHA_PLANEJAMENTO: 'planejamento_tributario',
}

# Ordem das colunas de cada quadro (a automação só avança; nunca volta sozinha).
COLUNAS = {
    TRIAGEM: [CAIXA, EM_TRIAGEM, AGUARDANDO_DRA, AGENDAR_R1, CONSULTA, R1_FEITA, AGUARDANDO_PAGAMENTO,
              PARECER_EM_ELABORACAO, R2_AGENDADA, PROPOSTA, CONTRATO, CONTRATO_ASSINADO, EM_EXECUCAO,
              FOLLOW_UP, PERDIDO, DESQUALIFICADO],
    # Nomes lidos pelos robôs da contratação (SYNC/contratacao_watcher.py, kit_boasvindas_config.json >
    # etapa_gatilho, vigia_assinatura.py): mudar aqui = mudar lá.
    CONTRATACAO: ['Fechou! Boas-vindas e Documentos', 'Fase de Contratação', 'Contrato para Assinatura',
                  'Assinado', 'Ligação: lembrete de documentos', PERDIDO],
    PRODUCAO: ['Aguardando Documentos', 'Produção do Requerimento', 'Revisão', 'Protocolo', 'Protocolado'],
    CLIENTES: ['Novo Cliente', 'Em Atendimento', 'Em execução', 'Aguardando Órgão (PGFN/RFB)', 'Resolvido'],
}

# Colunas em que o card ainda é lead comercial (métricas e travas de "só avança").
COLUNAS_COMERCIAIS = (CAIXA, EM_TRIAGEM, AGUARDANDO_DRA, AGENDAR_R1, CONSULTA, R1_FEITA, AGUARDANDO_PAGAMENTO,
                      PARECER_EM_ELABORACAO, R2_AGENDADA, PROPOSTA)
# Coluna de perda -> motivo legível (painel comercial e relatório mensal).
MOTIVO_PERDA = {
    DESQUALIFICADO: 'Desqualificado (fora do perfil, sem CNPJ, dívida baixa ou já tem advogado tributário)',
    PERDIDO: 'Perdido (motivo na nota do card)',
}

# Coluna de entrada: todo lead nasce na Caixa de Entrada do funil comercial.
ETAPAS_ENTRADA = (CAIXA,)

# Ordem em que aparecem no CRM.
ORDEM = [TRIAGEM, CONTRATACAO, PRODUCAO, CLIENTES]

# Esteira que a automação pode AVANÇAR mesmo com o quadro fixado por gente.
ESTEIRA = [PIPE_LEADS, PIPE_CONTRATACAO, PIPE_PRODUCAO]

# Quadro padrão de cada agente (linha). Conversa nova nasce aqui.
QUADRO_DO_AGENTE = {'atendimento': TRIAGEM, 'reclamante': TRIAGEM, 'empresas': TRIAGEM}


def coluna_da_origem(origem: str):
    """Compatibilidade: campanha leva o card para o funil comercial (ver quadro_da_origem)."""
    return None


def quadro_da_origem(origem: str):
    """(quadro, coluna) de entrada para a campanha, ou None."""
    area = AREA_DA_CAMPANHA.get((origem or '').strip())
    if not area:
        return None
    return TRIAGEM, CAIXA


def origem_pela_frase(texto: str):
    """Descobre a campanha pela frase do anúncio. None se nenhuma bater."""
    t = _ud.normalize('NFKD', (texto or '').lower()).encode('ascii', 'ignore').decode()
    for origem, frases in FRASES_CAMPANHA.items():
        for f in frases:
            f2 = _ud.normalize('NFKD', f.lower()).encode('ascii', 'ignore').decode()
            if f2 in t:
                return origem
    return None
