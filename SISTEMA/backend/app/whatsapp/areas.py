# -*- coding: utf-8 -*-
"""Áreas tributárias do Santos & Soares: fonte única para o robô de atendimento, o CRM e os fluxos.

Atuação SÓ tributária, para EMPRESAS, nacional. Cada área tem:
  - rotulo / tag (texto que aparece no CRM e na ficha);
  - palavras que denunciam a área na fala do cliente (sem acento, minúsculas);
  - perguntas de qualificação (o robô faz UMA por vez, no fio da conversa);
  - checklist ENXUTO de documentos para pedir pelo WhatsApp (o completo é pós-contratação,
    ver docs/ONBOARDING.md e o módulo tributario-santos-soares).

Nomes: as áreas são chaves de texto ('divida_fiscal', etc.). Os símbolos FAMILIA, IMOBILIARIO,
CIVEL, TRABALHISTA e PREVIDENCIARIO são APELIDOS LEGADOS para as áreas tributárias (routers e
robôs herdados ainda importam esses nomes). Apelido não é área nova: não criar caso novo com eles.

Para ajustar perguntas ou documentos, edite AREAS abaixo: nada mais precisa mudar.
"""
import unicodedata

# ---------------- chaves das áreas ----------------
DIVIDA = 'divida_fiscal'                      # negociação de dívida com a PGFN/Receita (transação, CAPAG, parcelamento)
RECUPERACAO = 'recuperacao_creditos'          # recuperação de créditos tributários pagos a mais
PLANEJAMENTO = 'planejamento_tributario'      # economia de impostos, regime, reorganização
CONTENCIOSO = 'contencioso_fiscal'            # autuação, execução fiscal, defesa administrativa e judicial
SED = 'sed'                                   # SED: cartório e produtor rural
EMPRESA = 'empresa'                           # tema tributário ainda não identificado (triagem pergunta)

# apelidos legados (mesmo valor; NÃO são áreas novas)
FAMILIA = DIVIDA
IMOBILIARIO = RECUPERACAO
CIVEL = PLANEJAMENTO
TRABALHISTA = CONTENCIOSO
PREVIDENCIARIO = SED

AREAS = {
    DIVIDA: {
        'rotulo': 'Negociação de dívidas (PGFN e CAPAG)',
        'tag': 'DIVIDA_FISCAL',
        'palavras': (
            'pgfn', 'divida ativa', 'divida fiscal', 'divida da empresa', 'negociar divida', 'renegociar',
            'parcelamento', 'parcelar', 'refis', 'transacao', 'capag', 'certidao positiva', 'cnd',
            'certidao travada', 'receita federal', 'divida com a uniao', 'inscrita na divida', 'inscricao na divida',
            'devo imposto', 'imposto atrasado', 'imposto em atraso', 'nome na divida', 'devendo a uniao',
        ),
        'assuntos': {
            'pgfn': 'Dívida inscrita na PGFN (transação, edital, adesão)',
            'receita': 'Débito na Receita Federal (remessa à PGFN, parcelamento)',
            'capag': 'Revisão da CAPAG',
            'outro': 'Outro tema de dívida tributária',
        },
        'perguntas': {
            '_todas': [
                'Qual o CNPJ da empresa e qual o regime tributário dela: Simples, Lucro Presumido ou Lucro Real?',
                'Mais ou menos, qual é o valor total da dívida com o governo?',
                'Essa dívida já está na PGFN, em execução fiscal, parcelada ou ainda não foi inscrita?',
                'Chegou alguma coisa recente: certidão travada, bloqueio, penhora, aviso de exclusão do Simples ou carta de cobrança?',
                'Quem decide sobre a empresa, o sócio, o contador ou os dois?',
            ],
        },
        'documentos': [
            'Cartão CNPJ e contrato social (ou última alteração)',
            'Relatório de situação fiscal ou extrato da dívida (se tiver, print ou PDF do e-CAC)',
            'Cópia das CDAs ou da execução fiscal, se houver',
        ],
    },
    RECUPERACAO: {
        'rotulo': 'Recuperação de créditos tributários',
        'tag': 'RECUPERACAO',
        'palavras': (
            'recuperar imposto', 'recuperar impostos', 'credito tributario', 'creditos tributarios', 'pis',
            'cofins', 'icms', 'exclusao do icms', 'tese do seculo', 'pago a mais', 'pagamos a mais',
            'restituicao', 'compensacao', 'pagamento indevido', 'recuperacao de credito', 'recuperar credito',
        ),
        'assuntos': {
            'pis_cofins': 'PIS e COFINS pagos a mais',
            'icms': 'ICMS (exclusão da base de cálculo, substituição)',
            'outro': 'Outro crédito tributário a recuperar',
        },
        'perguntas': {
            '_todas': [
                'Qual o CNPJ da empresa, o regime tributário e o ramo de atuação?',
                'Qual o imposto que vocês acham que pagaram a mais: PIS, COFINS, ICMS ou outro?',
                'Qual o período aproximado em que isso aconteceu (ano ou últimos 5 anos)?',
                'A empresa já entrou com algum pedido de restituição ou compensação na Receita?',
                'Quem decide sobre a empresa, o sócio, o contador ou os dois?',
            ],
        },
        'documentos': [
            'Cartão CNPJ e contrato social',
            'Apurações de PIS e COFINS (ou guias pagas) dos períodos em questão',
            'Notas fiscais de venda ou um arquivo de ECF/EFD, se a empresa tiver',
        ],
    },
    PLANEJAMENTO: {
        'rotulo': 'Planejamento tributário',
        'tag': 'PLANEJAMENTO',
        'palavras': (
            'planejamento tributario', 'economizar imposto', 'economizar impostos', 'economia de imposto',
            'economia de impostos', 'reduzir imposto', 'reduzir impostos', 'pagar menos imposto', 'regime tributario',
            'lucro presumido', 'lucro real', 'simples nacional', 'reorganizacao societaria', 'mudar de regime',
            'carga tributaria', 'pagando muito imposto',
        ),
        'assuntos': {
            'regime': 'Troca ou escolha de regime tributário',
            'economia': 'Redução legal de carga tributária',
            'outro': 'Outro tema de planejamento',
        },
        'perguntas': {
            '_todas': [
                'Qual o CNPJ e o regime tributário atual da empresa: Simples, Lucro Presumido ou Lucro Real?',
                'Qual o faturamento mais ou menos por ano e quanto a empresa paga de imposto por mês?',
                'Qual o ramo de atuação e quantas pessoas trabalham na empresa?',
                'Vocês já têm contador? Ele participa das decisões?',
                'Quem decide sobre a empresa, o sócio, o contador ou os dois?',
            ],
        },
        'documentos': [
            'Cartão CNPJ e contrato social',
            'Última declaração do regime (DAS, DCTF ou apurações) dos últimos 12 meses',
            'Faturamento dos últimos 12 meses',
        ],
    },
    CONTENCIOSO: {
        'rotulo': 'Contencioso fiscal (administrativo e judicial)',
        'tag': 'CONTENCIOSO_FISCAL',
        'palavras': (
            'execucao fiscal', 'auto de infracao', 'autuacao', 'autuada', 'multa da receita', 'multa da prefeitura',
            'processo administrativo fiscal', 'carf', 'impugnacao', 'recurso administrativo', 'penhora', 'bloqueio',
            'mandado de seguranca', 'sefaz', 'fiscalizacao', 'procedimento fiscal', 'intimacao fiscal', 'intimada',
            'citacao da execucao', 'citada na execucao',
        ),
        'assuntos': {
            'execucao': 'Execução fiscal (embargos, exceção de pré-executividade, garantia)',
            'autuacao': 'Auto de infração ou autuação (defesa administrativa)',
            'bloqueio': 'Bloqueio ou penhora de conta, bens ou faturamento',
            'outro': 'Outro contencioso tributário',
        },
        'perguntas': {
            '_todas': [
                'Qual o CNPJ da empresa e em qual órgão o problema está: Receita, PGFN, prefeitura ou Sefaz?',
                'Vocês receberam algo oficial: auto de infração, intimação, citação ou aviso de execução? Qual a data?',
                'Já há bloqueio, penhora ou prazo correndo? Qual é o prazo marcado?',
                'Qual o valor envolvido, mais ou menos?',
                'Quem decide sobre a empresa, o sócio, o contador ou os dois?',
            ],
        },
        'documentos': [
            'Auto de infração, intimação, citação ou notificação recebida (foto de todas as páginas)',
            'Cartão CNPJ e contrato social',
            'Processo de execução ou andamento do processo administrativo, se tiver',
        ],
    },
    SED: {
        'rotulo': 'SED (cartório e produtor rural)',
        'tag': 'SED',
        'palavras': (
            'cartorio', 'serventia', 'tabeliao', 'registro de imoveis', 'produtor rural', 'agronegocio',
            'lavoura', 'sed',
        ),
        'assuntos': {
            'cartorio': 'Cartório (serventia extrajudicial)',
            'rural': 'Produtor rural',
            'outro': 'Outro tema da SED',
        },
        'perguntas': {
            '_todas': [
                'É um cartório (serventia) ou um produtor rural? Qual o CNPJ ou o CPF?',
                'Qual é o problema tributário: dívida, autuação, crédito a recuperar ou planejamento?',
                'Qual o valor envolvido, mais ou menos, e há algum prazo ou cobrança recente?',
                'Quem decide sobre a empresa ou a atividade, a pessoa ou o contador?',
            ],
        },
        'documentos': [
            'Documento com CPF e RG ou CNPJ e contrato social',
            'Último extrato ou relatório de situação fiscal, se tiver',
            'Qualquer notificação ou cobrança recebida do órgão',
        ],
    },
    EMPRESA: {
        'rotulo': 'Tema tributário a identificar',
        'tag': 'EMPRESA',
        'palavras': (),
        'assuntos': {'outro': 'Tema tributário ainda não identificado'},
        'perguntas': {
            '_todas': [
                'Qual o CNPJ da empresa e o nome de quem está falando?',
                'Qual é a situação com a Receita, a PGFN ou a prefeitura, em poucas palavras?',
            ],
        },
        'documentos': [
            'Cartão CNPJ e contrato social',
            'Qualquer notificação ou cobrança recebida do órgão',
        ],
    },
}

ORDEM = (DIVIDA, RECUPERACAO, PLANEJAMENTO, CONTENCIOSO, SED)


def sa(s) -> str:
    """minúscula e sem acento."""
    return ''.join(c for c in unicodedata.normalize('NFD', str(s or '').lower())
                   if unicodedata.category(c) != 'Mn')


def pontuar(texto) -> dict:
    """Quantas palavras de cada área aparecem no texto (palavra inteira, sem acento)."""
    import re
    t = ' '.join(sa(texto).split())
    return {a: sum(1 for p in AREAS[a]['palavras'] if re.search(r'(?<![a-z0-9])%s(?![a-z0-9])' % re.escape(p), t))
            for a in ORDEM}


def detectar_area(texto):
    """Área tributária mais provável pelo texto, ou None quando nada bate.

    'Simples' sozinho não basta: aparece em planejamento e em dívida. Empate sem sinal forte fica None
    e a triagem pergunta."""
    pts = pontuar(texto)
    melhor = max(ORDEM, key=lambda a: pts[a])
    return melhor if pts[melhor] > 0 else None


def detectar_area_historico(historico):
    """Área pelo que o CLIENTE falou na conversa inteira."""
    txt = ' '.join(h.get('content', '') for h in (historico or []) if h.get('role') == 'user')
    return detectar_area(txt)


def rotulo(area) -> str:
    return (AREAS.get(area) or {}).get('rotulo', 'Área a definir')


def tag(area) -> str:
    return (AREAS.get(area) or {}).get('tag', '')


def area_da_tag(t):
    t = (t or '').strip().upper()
    for a, cfg in AREAS.items():
        if cfg['tag'] == t:
            return a
    return None


def documentos_enxutos(area) -> list:
    """Checklist curto para o cliente (WhatsApp). Sem área: o básico de qualquer caso tributário."""
    cfg = AREAS.get(area)
    if not cfg:
        return ['Cartão CNPJ e contrato social', 'Qualquer notificação ou cobrança recebida do órgão']
    return list(cfg['documentos'])


def texto_documentos(area) -> str:
    return '\n'.join('%d) %s' % (i, d) for i, d in enumerate(documentos_enxutos(area), 1))


# assunto da triagem -> tipo do checklist (o checklist de peças da base não se aplica a este escritório)
TIPO_CHECKLIST = {}


def checklist_completo(area, assunto=None) -> list:
    """Checklist para a equipe. Hoje: o enxuto daqui (o checklist completo sai na contratação)."""
    return documentos_enxutos(area)


def roteiro_qualificacao() -> str:
    """As perguntas de todas as áreas, no formato que entra no prompt do robô."""
    blocos = []
    for a in ORDEM:
        cfg = AREAS[a]
        linhas = ['%s:' % cfg['rotulo'].upper()]
        for chave, perguntas in cfg['perguntas'].items():
            nome = 'em todos os casos' if chave == '_todas' else cfg['assuntos'].get(chave, chave)
            linhas.append('  %s:' % nome)
            linhas += ['    - %s' % p for p in perguntas]
        linhas.append('  Documentos para pedir (só depois da triagem, lista curta): ' + '; '.join(cfg['documentos']))
        blocos.append('\n'.join(linhas))
    return '\n\n'.join(blocos)
