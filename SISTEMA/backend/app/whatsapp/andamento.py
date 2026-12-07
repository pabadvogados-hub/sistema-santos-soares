# -*- coding: utf-8 -*-
"""Andamento processual para o cliente, em linguagem de leigo, SEMPRE com aprovação.

Quando o cliente pergunta "como está o meu processo?", o robô:
  1. responde na hora com a frase de espera (mensagens_padrao 'andamento_pedido');
  2. acha os processos do cliente pelo TELEFONE (vínculo de cadastro, nunca por nome);
  3. monta um rascunho simples com a última movimentação e o põe na fila de aprovação.
A advogada lê, ajusta se quiser e aprova: só então sai. O texto sempre diz que a
advogada confirma (ela está, de fato, confirmando ao aprovar).

A "tradução" para leigo é por glossário fixo (zero token). Se houver chave de IA e
ANDAMENTO_IA=1, a IA reescreve o rascunho, que continua indo para a fila do mesmo jeito.
"""
import os
import re
import unicodedata

from sqlalchemy import text

from . import mensagens_padrao as MP

PERGUNTA_ANDAMENTO = re.compile(
    r'(como (esta|anda|ta|vai) (o )?(meu |o )?(processo|caso|beneficio|pedido|acao)|'
    r'(tem|teve|alguma) (novidade|noticia|andamento)|andamento|meu processo|'
    r'(saiu|ja saiu) (a )?(decisao|sentenca|resultado|beneficio|pericia|audiencia)|'
    r'quando (sai|vai sair|recebo)|numero do (meu )?processo)')

# termo da movimentação (sem acento, minúsculo) -> explicação simples, em ordem de prioridade
GLOSSARIO = [
    ('transito em julgado', 'o processo chegou ao fim da fase de recursos'),
    ('sentenca', 'o juiz deu a decisão do processo (sentença)'),
    ('acordao', 'o tribunal julgou o recurso'),
    ('conclusos para sentenca', 'o processo está com o juiz para ele dar a decisão'),
    ('conclusos para decisao', 'o processo está com o juiz para ele decidir um pedido'),
    ('conclus', 'o processo está com o juiz para ele analisar'),
    ('audiencia designada', 'foi marcada uma audiência'),
    ('audiencia', 'há movimentação sobre a audiência'),
    ('pericia designada', 'foi marcada a perícia'),
    ('laudo', 'o laudo da perícia foi entregue ao processo'),
    ('pericia', 'há movimentação sobre a perícia'),
    ('citacao', 'a outra parte foi chamada para responder no processo'),
    ('contestacao', 'a outra parte apresentou a defesa dela'),
    ('intimacao', 'o juiz pediu que alguém se manifestasse ou fez um aviso no processo'),
    ('alvara', 'foi preparada a liberação de um valor'),
    ('rpv', 'foi pedido o pagamento do valor pelo governo (RPV)'),
    ('precatorio', 'foi pedido o pagamento do valor pelo governo (precatório)'),
    ('implanta', 'foi mandado o INSS colocar o benefício para pagar'),
    ('recurso', 'foi apresentado um recurso'),
    ('juntada', 'um documento foi juntado ao processo'),
    ('peticao', 'um pedido ou documento foi juntado ao processo'),
    ('distribui', 'o processo foi aberto na Justiça'),
    ('arquiv', 'o processo foi arquivado'),
    ('remetid', 'o processo foi enviado para outro setor ou tribunal'),
    ('aguardando', 'o processo está aguardando o próximo passo'),
]


def _sa(s):
    return ''.join(c for c in unicodedata.normalize('NFD', str(s or '').lower())
                   if unicodedata.category(c) != 'Mn')


def pediu_andamento(texto) -> bool:
    return bool(PERGUNTA_ANDAMENTO.search(' '.join(_sa(texto).split())))


def em_palavras_simples(movimento) -> str:
    t = _sa(movimento)
    for termo, explicacao in GLOSSARIO:
        if termo in t:
            return explicacao
    return 'houve uma movimentação no processo'


async def _tabela_existe(db, nome):
    r = (await db.execute(text("select name from sqlite_master where type='table' and name=:n"),
                          {'n': nome})).first()
    return bool(r)


async def processos_do_contato(db, telefone):
    """Processos em que o contato é cliente (não parte contrária), pelo telefone do cadastro."""
    dig = ''.join(ch for ch in str(telefone or '') if ch.isdigit())
    if len(dig) < 8 or not await _tabela_existe(db, 'jur_clientes'):
        return []
    ult8 = dig[-8:]
    rows = (await db.execute(text(
        "select distinct p.id, p.numero, p.area, p.tipo, p.fase, p.etapa, cl.nome "
        "from jur_processos p join jur_processo_partes pp on pp.processo_id = p.id "
        "join jur_clientes cl on cl.id = pp.cliente_id "
        "where coalesce(p.encerrado, 0) = 0 "
        "and upper(coalesce(pp.papel, '')) not like 'PARTE CONTR%' "
        "and (replace(replace(replace(replace(coalesce(cl.celular,''),' ',''),'-',''),'(',''),')','') like :t "
        "  or replace(replace(replace(replace(coalesce(cl.telefone,''),' ',''),'-',''),'(',''),')','') like :t)"),
        {'t': '%' + ult8})).all()
    return [{'id': r[0], 'numero': r[1] or '', 'area': r[2] or '', 'tipo': r[3] or '', 'fase': r[4] or '',
             'etapa': r[5] or '', 'cliente': r[6] or ''} for r in rows]


async def ultimos_andamentos(db, processo_id, n=2):
    if not await _tabela_existe(db, 'jur_andamentos'):
        return []
    rows = (await db.execute(text(
        "select coalesce(data_tarefa, criado_em), tipo, texto from jur_andamentos "
        "where processo_id = :p and coalesce(removido, 0) = 0 order by coalesce(data_tarefa, criado_em) desc limit :n"),
        {'p': processo_id, 'n': n})).all()
    return [{'data': (r[0] or '')[:10], 'tipo': r[1] or '', 'texto': (r[2] or '').strip()} for r in rows]


def _data_br(iso):
    p = str(iso or '')[:10].split('-')
    return '%s/%s/%s' % (p[2], p[1], p[0]) if len(p) == 3 else str(iso or '')


def rascunho(nome, processos) -> str:
    """processos: [{'numero','tipo','fase','andamentos':[{'data','tipo','texto'}]}]."""
    adv = MP.nome_advogada()
    linhas = ['%s Aqui é do %s, sobre o seu processo.' % (MP._ola(nome), MP.escritorio()), '']
    if not processos:
        linhas += ['Não encontrei processo no seu nome por este número de telefone.',
                   '[%s: confirme o número do processo ou o cadastro antes de aprovar]' % adv]
    for p in processos:
        cab = 'Processo %s' % p['numero'] if p.get('numero') else 'Seu processo'
        if p.get('tipo'):
            cab += ' (%s)' % p['tipo']
        linhas.append(cab + ':')
        ands = p.get('andamentos') or []
        if ands:
            a = ands[0]
            linhas.append('A última movimentação foi em %s: %s.' % (_data_br(a['data']),
                                                                   em_palavras_simples(a['tipo'] + ' ' + a['texto'])))
        elif p.get('fase') or p.get('etapa'):
            linhas.append('Ele está na fase: %s.' % (p.get('etapa') or p.get('fase')))
        else:
            linhas.append('Não houve movimentação nova registrada.')
        linhas.append('')
    linhas += ['Em palavras simples: [%s: complete, se quiser, o que isso significa para o cliente]' % adv, '',
               'Quem acompanha e confirma cada passo é a %s. Qualquer novidade importante, a gente te avisa por aqui.' % adv]
    return '\n'.join(linhas)


async def montar_rascunho(db, conv):
    """Rascunho pronto para a fila, a partir do telefone da conversa."""
    procs = await processos_do_contato(db, conv.contato_telefone)
    for p in procs:
        p['andamentos'] = await ultimos_andamentos(db, p['id'])
    texto = rascunho(conv.contato_nome or (procs[0]['cliente'] if procs else ''), procs)
    if os.getenv('ANDAMENTO_IA', '0') == '1':
        try:
            texto = _reescrever_com_ia(texto) or texto
        except Exception:
            pass
    return texto, procs


def _reescrever_com_ia(texto):
    """Opcional (ANDAMENTO_IA=1): deixa o rascunho mais natural. Continua indo para a fila."""
    import anthropic
    from ..config import settings
    if not settings.ANTHROPIC_API_KEY:
        return None
    cli = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    resp = cli.messages.create(
        model=os.getenv('SDR_MODELO') or 'claude-haiku-5-5', max_tokens=800,
        system=('Reescreva o rascunho de andamento processual abaixo para um cliente leigo, '
                'em frases curtas, sem juridiquês, sem prometer resultado, sem valores e sem prazos. Mantenha os '
                'números de processo e as datas. Mantenha os trechos entre colchetes. Termine dizendo que a '
                'advogada confirma e acompanha. Devolva só o texto.'),
        messages=[{'role': 'user', 'content': texto}])
    return ''.join(b.text for b in resp.content if getattr(b, 'type', '') == 'text').strip()
