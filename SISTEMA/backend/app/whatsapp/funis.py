# -*- coding: utf-8 -*-
"""Funis (quadros) do CRM do escritório: fonte única de nomes, IDs e colunas.

Os IDs são FIXOS de propósito: o seed cria cada quadro com o id abaixo, e os robôs (SYNC/*)
e as telas filtram por esses números.

Operação:
- A linha de WhatsApp do escritório cai no quadro TRIAGEM (id 10, o mesmo id da antiga
  "entrada" da base, para não quebrar os robôs que filtram por ele).
- Assim que o robô de atendimento identifica a área, o card vai para o quadro da ÁREA
  (Família e Sucessões, Imobiliário e Regularização, Cível e Consumidor, Trabalhista,
  Previdenciário), na coluna "Em Triagem". Quando a triagem
  termina, vai para "Aguardando a Dra.".
- Contratou: Contratação -> Produção -> Clientes (esteira comum às áreas).
- Empresa (defesa trabalhista do empregador) tem quadro próprio (não é foco da Santos & Soares;
  o quadro existe para não perder o contato se aparecer).

Para mudar colunas: edite COLUNAS. O seed cria o que faltar num banco novo e acrescenta
quadros padrão ausentes num banco existente (não apaga nem renomeia nada que a equipe criou).
"""

# ---------------- IDs ----------------
TRIAGEM = 10            # entrada única do WhatsApp (todas as áreas) até a área ser identificada
CLIENTES = 11           # cliente com processo/atendimento em curso
PRODUCAO = 18           # esteira da peça: documentos -> produção -> revisão -> protocolo
CONTRATACAO = 20        # contrato, documentos e assinatura
EMPRESAS = 30           # defesa trabalhista de empresas
FAMILIA = 40           # carro-chefe
IMOBILIARIO = 41       # carro-chefe
CIVEL = 42
TRABALHISTA = 43
PREVIDENCIARIO = 44

# nomes antigos (código e robôs herdados da base ainda importam estes)
RECLAMANTES = TRIAGEM
PALESTRA = 31           # quadro da base que este escritório não usa (não é criado)

# ---------------- Nomes ----------------
NOME = {
    TRIAGEM: 'Triagem WhatsApp',
    FAMILIA: 'Família e Sucessões',
    IMOBILIARIO: 'Imobiliário e Regularização',
    CIVEL: 'Cível e Consumidor',
    TRABALHISTA: 'Trabalhista',
    PREVIDENCIARIO: 'Previdenciário',
    EMPRESAS: 'Empresas (defesa trabalhista)',
    CONTRATACAO: 'Contratação',
    PRODUCAO: 'Produção',
    CLIENTES: 'Clientes',
}
PIPE_LEADS = NOME[TRIAGEM]
PIPE_CLIENTES = NOME[CLIENTES]
PIPE_PRODUCAO = NOME[PRODUCAO]
PIPE_CONTRATACAO = NOME[CONTRATACAO]
PIPE_EMPRESAS = NOME[EMPRESAS]
PIPE_PALESTRA = 'Palestra'

# área (whatsapp/areas.py) -> quadro
QUADRO_DA_AREA = {'familia_sucessoes': FAMILIA, 'imobiliario': IMOBILIARIO, 'civel': CIVEL,
                  'trabalhista': TRABALHISTA, 'previdenciario': PREVIDENCIARIO, 'empresa': EMPRESAS}
AREA_DO_QUADRO = {v: k for k, v in QUADRO_DA_AREA.items()}
QUADROS_AREA = (FAMILIA, IMOBILIARIO, CIVEL, TRABALHISTA, PREVIDENCIARIO, EMPRESAS)

# ---------------- Colunas ----------------
# Funil comercial da Santos & Soares (POP de 17/06/2026, docs/POP_COMERCIAL_SANTOS_SOARES.md). Etapas do POP:
#   Novo Lead = CAIXA | Em Atendimento = EM_TRIAGEM | qualificado, falta agendar = AGUARDANDO_DRA
#   Consulta Agendada (atendimento inicial gratuito) = CONSULTA
#   Aguardando Pagamento (consulta com a especialista, Pix) = AGUARDANDO_PAGAMENTO
#   Reunião com Especialista (pagou e marcou) = REUNIAO_ESPECIALISTA
# Conversa.etapa é String(60): nome de coluna curto e sem valor em reais (mudar o preço não renomeia coluna).
# Não renomear Caixa de Entrada, Em Triagem, Lead Desqualificado nem os "Perdido - ...": há robôs
# (SYNC/*) com o nome escrito à mão.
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

# Valor da consulta paga com a especialista (textos em SYNC/kit_boasvindas_config.json).
# Só referência: a cobrança é feita pela equipe, o robô não fala de valor nem cobra.
import os as _os
try:
    CONSULTA_ESPECIALISTA_VALOR = float(_os.getenv('CONSULTA_ESPECIALISTA_VALOR') or 550)
except ValueError:
    CONSULTA_ESPECIALISTA_VALOR = 550.0

# Campanhas (anúncio de clique para o WhatsApp): origem -> (área, frases)
CAMPANHA_USUCAPIAO = 'Campanha Usucapião'
CAMPANHA_REGULARIZACAO = 'Campanha Regularização de Imóvel'
CAMPANHA_INVENTARIO = 'Campanha Inventário'
CAMPANHA_DIVORCIO = 'Campanha Divórcio'
CAMPANHA_PLANEJAMENTO = 'Campanha Planejamento Sucessório'
CAMPANHA_FAMILIA = 'Campanha Família'
CAMPANHA_TRABALHISTA = 'Campanha Trabalhista'
CAMPANHA_GERAL = 'Campanha Geral'

# Frase exclusiva de cada anúncio (mensagem pré-preenchida). Comparação sem acento e minúscula.
FRASES_CAMPANHA = {
    CAMPANHA_USUCAPIAO: ('quero saber sobre usucapiao', 'imovel sem escritura'),
    CAMPANHA_REGULARIZACAO: ('quero regularizar meu imovel', 'quero saber sobre regularizacao'),
    CAMPANHA_INVENTARIO: ('quero saber sobre inventario', 'quero fazer o inventario'),
    CAMPANHA_DIVORCIO: ('quero saber sobre divorcio', 'quero me divorciar'),
    CAMPANHA_PLANEJAMENTO: ('quero saber sobre planejamento sucessorio', 'quero proteger meu patrimonio'),
    CAMPANHA_FAMILIA: ('quero saber sobre pensao alimenticia', 'quero saber sobre guarda'),
    CAMPANHA_TRABALHISTA: ('quero saber meus direitos trabalhistas', 'fui demitido e quero saber'),
    CAMPANHA_GERAL: ('vim pelo instagram', 'quero falar com a doutora', 'quero falar com a dra'),
}
AREA_DA_CAMPANHA = {
    CAMPANHA_USUCAPIAO: 'imobiliario', CAMPANHA_REGULARIZACAO: 'imobiliario',
    CAMPANHA_INVENTARIO: 'familia_sucessoes', CAMPANHA_DIVORCIO: 'familia_sucessoes',
    CAMPANHA_PLANEJAMENTO: 'familia_sucessoes', CAMPANHA_FAMILIA: 'familia_sucessoes',
    CAMPANHA_TRABALHISTA: 'trabalhista',
}

_FUNIL_AREA = [CAIXA, EM_TRIAGEM, AGUARDANDO_DRA, CONSULTA, AGUARDANDO_PAGAMENTO, REUNIAO_ESPECIALISTA,
               DOCUMENTOS, CONTRATO, GANHO,
               DESQUALIFICADO, PERDIDO_SEM_RESPOSTA, PERDIDO_NAO_AGENDOU, PERDIDO_NAO_PAGOU,
               PERDIDO_SEM_INTERESSE, PERDIDO]
_G = _FUNIL_AREA.index(GANHO)          # colunas próprias de cada área entram antes de "Ganho"


def _area(*extras):
    """Funil comum das áreas com as colunas próprias da área logo antes de "Ganho".
    Corte pela POSIÇÃO DE GANHO (não por número fixo): coluna nova no funil comum não desloca as extras."""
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
    # Nomes lidos pelos robôs da contratação (SYNC/contratacao_watcher.py, kit_boasvindas_config.json >
    # etapa_gatilho, vigia_assinatura.py): mudar aqui = mudar lá.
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

# Coluna de entrada de cada campanha: o card nasce direto no quadro da área.
ETAPAS_ENTRADA = (CAIXA,)

# Ordem em que aparecem no CRM. O primeiro é o padrão da linha do escritório.
ORDEM = [TRIAGEM, FAMILIA, IMOBILIARIO, CIVEL, TRABALHISTA, PREVIDENCIARIO, EMPRESAS, CONTRATACAO, PRODUCAO,
         CLIENTES]

# Esteira que a automação pode AVANÇAR mesmo com o quadro fixado por gente.
ESTEIRA = [PIPE_LEADS, NOME[FAMILIA], NOME[IMOBILIARIO], NOME[CIVEL], NOME[TRABALHISTA], NOME[PREVIDENCIARIO],
           PIPE_CONTRATACAO, PIPE_PRODUCAO]

# Quadro padrão de cada agente (linha). Conversa nova nasce aqui.
QUADRO_DO_AGENTE = {'atendimento': TRIAGEM, 'reclamante': TRIAGEM, 'empresas': EMPRESAS}


def coluna_da_origem(origem: str):
    """Compatibilidade: campanha agora leva o card ao quadro da área (ver quadro_da_origem)."""
    return None


def quadro_da_origem(origem: str):
    """(quadro, coluna) de entrada para a campanha, ou None."""
    area = AREA_DA_CAMPANHA.get((origem or '').strip())
    if not area:
        return None
    return QUADRO_DA_AREA[area], EM_TRIAGEM


def origem_pela_frase(texto: str):
    """Descobre a campanha pela frase do anúncio. None se nenhuma bater."""
    import unicodedata
    t = unicodedata.normalize('NFKD', (texto or '').lower()).encode('ascii', 'ignore').decode()
    for origem, frases in FRASES_CAMPANHA.items():
        for f in frases:
            f2 = unicodedata.normalize('NFKD', f.lower()).encode('ascii', 'ignore').decode()
            if f2 in t:
                return origem
    return None
