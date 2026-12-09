"""Avaliador da CAPAG: diz se vale pedir a revisao da capacidade de pagamento (Portaria PGFN 6.757/2022,
arts. 21 a 34-B). Funcao pura: recebe o caso (dict) e devolve o resultado (dict). Sem rede, sem arquivo.

Porte de C:\\AUTOMAÇÕES CLIENTES\\TRIBUTARIO_SANTOS_SOARES\\capag\\avaliar_capag.py (mesma logica).
Diferencas: erro de data levanta ValueError (a API responde 422, nao derruba o processo); o relatorio
em texto vem no campo 'relatorio'.

O que confere: prazo do art. 29 (30 dias da ciencia), trava do art. 34-B, capacidade x passivo (art. 21),
creditos irrecuperaveis (art. 25), documentos do art. 30 e DFC indireto.
NAO calcula a faixa A/B/C/D: a formula da PGFN nao e publica. A faixa sai do Regularize.
"""
from datetime import date, datetime

DOCS_ART30 = {
    'laudo': 'laudo tecnico firmado por profissional habilitado (art. 30, I)',
    'balanco': 'Balanco Patrimonial dos 2 ultimos exercicios e do exercicio em curso (art. 30, I)',
    'dre': 'DRE dos 2 ultimos exercicios e do exercicio em curso (art. 30, I)',
    'dfc': 'Demonstracao do Fluxo de Caixa dos 2 ultimos exercicios e do exercicio em curso (art. 30, I)',
    'bens': 'relacao de bens e direitos com matricula/IPTU/ITR, CRLV/IPVA e uso operacional (art. 30, II)',
    'credores': 'relacao nominal completa dos credores, com natureza, valor e vencimentos (art. 30, III)',
    'extratos': 'extratos bancarios e de aplicacoes atualizados (art. 30, IV)',
    'operacoes_credito': 'descricao das operacoes de credito e garantias (art. 30, V)',
}
SITUACOES_D = ('BAIXADA', 'BAIXADO', 'INAPTA', 'INAPTO', 'SUSPENSA', 'SUSPENSO')


def _data(valor, campo: str):
    if not valor:
        return None
    for formato in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(str(valor), formato).date()
        except ValueError:
            pass
    raise ValueError(f'{campo}: data invalida ({valor}); use AAAA-MM-DD ou DD/MM/AAAA')


def _anos(desde: date, hoje: date) -> float:
    return (hoje - desde).days / 365.25


def _brl(v: float) -> str:
    return ('R$ ' + f'{v:,.2f}').replace(',', 'X').replace('.', ',').replace('X', '.')


def avaliar(caso: dict, hoje: date | None = None) -> dict:
    if not isinstance(caso, dict):
        raise ValueError('o caso precisa ser um objeto JSON')
    hoje = hoje or date.today()
    a_favor, travas, alertas, numeros = [], [], [], []

    # 1. prazo do art. 29
    ciencia = _data(caso.get('data_ciencia_capag'), 'data_ciencia_capag')
    if ciencia:
        restam = 30 - (hoje - ciencia).days
        if restam < 0:
            travas.append(f'Prazo do art. 29 vencido ha {-restam} dias (30 dias da ciencia em '
                          f'{ciencia:%d/%m/%Y}). Conferir se houve nova ciencia antes de desistir.')
        elif restam <= 7:
            alertas.append(f'Restam {restam} dias do prazo do art. 29. Protocolo exclusivamente pelo Regularize (art. 30).')
        else:
            numeros.append(f'Prazo do art. 29: restam {restam} dias.')
    else:
        alertas.append('Data de ciencia da CAPAG nao informada: o prazo do art. 29 (30 dias) nao foi conferido.')

    # 2. trava do art. 34-B
    if caso.get('pedido_anterior_julgado'):
        fato = (caso.get('fato_superveniente') or '').strip()
        if fato:
            alertas.append('Ja houve pedido julgado. Novo pedido so com fato superveniente (art. 34-B, par. 1). '
                           f'Fato alegado: "{fato}". O pedido precisa demonstrar como ele altera a capacidade.')
        elif caso.get('mudanca_substancial_presumida'):
            alertas.append('Ja houve pedido julgado; a mudanca substancial da CAPAG presumida autoriza novo pedido '
                           '(art. 34-B, par. 2). Guardar o print da presumida anterior e da atual.')
        else:
            travas.append('Ja houve pedido julgado e nao ha fato superveniente nem mudanca substancial da presumida: '
                          'novo pedido nao cabe (art. 34-B).')

    # 3. capacidade x passivo (art. 21)
    presumida = float(caso.get('capag_presumida_valor') or 0)
    passivo = float(caso.get('passivo_total') or 0)
    fluxos = [float(x) for x in (caso.get('fluxo_caixa_livre_anual') or [])]
    estimada = caso.get('capacidade_estimada_5anos')
    if estimada is None and fluxos:
        estimada = sum(fluxos) / len(fluxos) * 5
        numeros.append(f'Capacidade estimada = media do fluxo de caixa livre ({", ".join(_brl(x) for x in fluxos)}) '
                       f'x 5 anos = {_brl(estimada)}.')
    estimada = float(estimada) if estimada is not None else None

    if presumida and passivo:
        numeros.append(f'CAPAG presumida: {_brl(presumida)}, ou {presumida / passivo * 100:.0f}% do passivo total '
                       f'de {_brl(passivo)}.')
    if estimada is not None and presumida:
        diferenca = (presumida - estimada) / presumida * 100
        if estimada >= presumida:
            travas.append(f'A capacidade estimada ({_brl(estimada)}) e IGUAL OU MAIOR que a presumida '
                          f'({_brl(presumida)}). A revisao pode piorar a classificacao: nao pedir.')
        elif diferenca < 15:
            alertas.append(f'A estimada ({_brl(estimada)}) e so {diferenca:.0f}% menor que a presumida. Ganho incerto: '
                           'confirmar no Regularize, com simulacao, se essa diferenca muda a faixa antes de pedir.')
        else:
            a_favor.append(f'A estimada ({_brl(estimada)}) e {diferenca:.0f}% menor que a presumida ({_brl(presumida)}).')
    elif estimada is None:
        alertas.append('Sem capacidade estimada (laudo ou fluxo de caixa): nao da para saber se a revisao ajuda.')

    if estimada is not None and passivo and estimada >= passivo:
        travas.append('A capacidade estimada paga o passivo inteiro em 5 anos (art. 21). Nesse cenario a tendencia e '
                      'credito de alta recuperacao (sem desconto); a revisao nao ajuda.')

    # faixa atual (informada; nao calculada aqui)
    faixa = str(caso.get('faixa_atual') or '').upper().strip()
    if faixa == 'D':
        travas.append('A faixa atual ja e D: nao ha faixa melhor para buscar com a revisao.')
    elif faixa in ('A', 'B'):
        a_favor.append(f'Faixa atual {faixa} nao tem desconto, so entrada facilitada. O desconto esta em C e D.')
    elif faixa == 'C':
        numeros.append('Faixa atual C: ja ha desconto. Revisao so se a estimada indicar D com folga.')

    # 4. art. 25 (irrecuperaveis)
    sit = str(caso.get('situacao_cadastral') or '').upper()
    if caso.get('recuperacao_judicial') or caso.get('falencia'):
        a_favor.append('Recuperacao judicial/falencia: os creditos sao irrecuperaveis pelo art. 25, III, sem revisao. '
                       'Conferir se a situacao consta no CNPJ (par. unico).')
    if any(s in sit for s in SITUACOES_D):
        alertas.append(f'Situacao cadastral "{sit}": conferir se esta na lista do art. 25, IV.')
    irrecuperaveis = []
    for cr in caso.get('creditos') or []:
        motivo = None
        di = _data(cr.get('data_inscricao'), 'data_inscricao')
        if di and _anos(di, hoje) > 15 and not cr.get('garantia_ou_suspensao'):
            motivo = f'inscrito ha {_anos(di, hoje):.0f} anos, sem garantia nem suspensao (art. 25, I)'
        sj = _data(cr.get('suspensa_judicial_desde'), 'suspensa_judicial_desde')
        if sj and _anos(sj, hoje) > 10:
            motivo = f'suspenso por decisao judicial ha {_anos(sj, hoje):.0f} anos (art. 25, II)'
        a40 = _data(cr.get('execucao_arquivada_art40_desde'), 'execucao_arquivada_art40_desde')
        if a40 and _anos(a40, hoje) > 3:
            motivo = f'execucao arquivada pelo art. 40 da LEF ha {_anos(a40, hoje):.0f} anos (art. 25, VI)'
        if motivo:
            irrecuperaveis.append(f"{cr.get('inscricao', '?')}: {motivo}")
    if irrecuperaveis:
        a_favor.append('Creditos que ja sao irrecuperaveis (tipo D) sem revisao: ' + '; '.join(irrecuperaveis) +
                       '. Conferir se o Regularize ja os classifica assim; se nao, isso vai no pedido.')

    # 5. documentos do art. 30
    docs = caso.get('documentos') or {}
    faltam = [txt for chave, txt in DOCS_ART30.items() if not docs.get(chave)]
    if faltam:
        alertas.append(f'Faltam {len(faltam)} documentos do art. 30. Sem eles a PGFN da 10 dias para sanar e, se nao '
                       'vier, nao conhece o pedido (art. 31, par. 1).')

    # 6. DFC indireto
    if str(caso.get('dfc_metodo') or '').lower().startswith('indir'):
        alertas.append('DFC pelo metodo INDIRETO: na pratica gera despacho de exigencia. Refazer pelo metodo direto.')

    if travas:
        veredito = 'NAO PEDIR A REVISAO AGORA'
    elif estimada is None or presumida == 0 or len(faltam) > 3:
        veredito = 'FALTA DADO PARA DECIDIR'
    elif a_favor:
        veredito = 'REVISAO RECOMENDADA, DEPOIS DE CONFIRMAR O GANHO DE FAIXA NO REGULARIZE'
    else:
        veredito = 'REVISAO POSSIVEL, GANHO NAO DEMONSTRADO'

    return {
        'veredito': veredito,
        'travas': travas,
        'a_favor': a_favor,
        'alertas': alertas,
        'numeros': numeros,
        'documentos_faltantes': faltam,
        'trava_art_34b': any('34-B' in t for t in travas),
        'relatorio': _relatorio(caso, veredito, travas, a_favor, alertas, numeros, hoje),
        'limites': [
            'A faixa A/B/C/D nao foi calculada: a formula da PGFN nao e publica. Ela sai do Regularize.',
            'Edital, desconto, entrada e prazo: conferir no Regularize no dia.',
        ],
    }


def _relatorio(caso, veredito, travas, a_favor, alertas, numeros, hoje) -> str:
    linhas = [f"# Avaliacao da CAPAG: {caso.get('empresa') or 'empresa'}", '',
              f"CNPJ {caso.get('cnpj') or '[CONFERIR]'} · avaliado em {hoje:%d/%m/%Y}", '',
              '## Veredito', '', f'**{veredito}**']
    for titulo, itens in (('Travas', travas), ('A favor da revisao', a_favor),
                          ('Alertas', alertas), ('Numeros e prazos', numeros)):
        if itens:
            linhas += ['', f'## {titulo}', ''] + [f'- {i}' for i in itens]
    linhas += ['', 'Minuta automatica para revisao do advogado responsavel.']
    return '\n'.join(linhas)
