"""Gerar peça pela tela de Intimações (item 5 do pacote, respostas 8 a 11 da seção 10.1).

As peças só saem pelo motor de produção, com as skills do escritório (.claude/skills). O botão cria:
  - uma ficha própria em motor_fichas (cadeia 'pedido:<intimação>:<n>'), com o ato escolhido e a publicação, para a
    automação ter o contexto mesmo depois que a intimação sair do cache;
  - a tarefa PECA de quem revisa (a revisora por padrão), onde a automação entrega a V1;
  - o pedido na producao_fila, modo 'v1', que o vigia da automação consome.
Regras:
  - cada ATO só funciona depois de passar no teste em cópia (peca_ato_liberado); antes aparece "em teste". A
    liberação é por ato, não por skill (o RO e a Apelação usam a mesma skill, mas o teste de um não prova o outro);
  - pedem: os papéis titular, revisora, produção e controladoria da juridico/equipe.json (app/papeis.py);
  - 5 peças por dia no escritório;
  - carteira da advogada parceira e processos de parceiro não têm o botão; parceria conjunta (modo "conjunta" no
    advogados_processos.json: a peça é nossa) tem.
"""
from __future__ import annotations

import datetime as dt
import json
import time

from . import papeis as PAP
from .juridico import equipe as _EQ

LIMITE_DIA = 5

# (rotulo na tela, ato da ficha, skill do motor de producao) — as de MT._SKILL_PRODUCAO
SKILLS = (
    ('Recurso ordinário', 'RECURSO ORDINARIO', 'ro-recurso-ordinario'),
    ('Apelação', 'APELACAO', 'ro-recurso-ordinario'),
    ('Embargos de declaração', 'EMBARGOS DE DECLARACAO', 'embargos-declaracao'),
    ('Contrarrazões', 'CONTRARRAZOES DE RO', 'contrarrazoes-ro'),
    ('Contraminuta', 'CONTRAMINUTA', 'contrarrazoes-ro'),
    ('Réplica', 'REPLICA', 'replica'),
    ('Razões finais por memoriais', 'RAZOES FINAIS / MEMORIAIS', 'razoes-finais'),
    ('Cálculos e liquidação', 'APRESENTACAO DE CALCULOS', 'liquidacao-previa'),
    ('Petição inicial', 'PETICAO INICIAL', 'peticao-inicial-reclamante'),
    ('Contestação', 'CONTESTACAO', 'contestacao-reclamada'),
)
SEM_SKILL = ('Recurso de revista', 'Agravo de instrumento', 'Agravo de petição', 'Agravo interno',
             'Manifestação sobre laudo', 'Impugnação aos cálculos', 'Especificação de provas')


def _revisores():
    """{id: nome} de quem pode revisar a peca pedida: revisora, producao e titular (sem repetir a mesma pessoa)."""
    out = {}
    for papel in ('revisora', 'producao', 'titular'):
        p = _EQ.pessoa_do_papel(papel)
        if p.get('id') is not None and int(p['id']) not in out:
            out[int(p['id'])] = p.get('nome') or papel.title()
    return out


REVISORES = _revisores()
REVISOR_PADRAO = next(iter(REVISORES), None)


def garantir(c):
    c.execute('CREATE TABLE IF NOT EXISTS peca_ato_liberado (ato TEXT PRIMARY KEY, liberada INTEGER, testada_em REAL, por TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS peca_pedidos (id INTEGER PRIMARY KEY AUTOINCREMENT, intimacao_id INTEGER, skill TEXT, '
              'ato TEXT, revisor_id INTEGER, tarefa_id INTEGER, por TEXT, dia TEXT, criado_em REAL)')
    c.execute('CREATE TABLE IF NOT EXISTS motor_fichas (cadeia TEXT PRIMARY KEY, ficha TEXT, criado_em REAL)')
    c.execute('CREATE TABLE IF NOT EXISTS producao_fila (id INTEGER PRIMARY KEY AUTOINCREMENT, tarefa_id INTEGER NOT NULL, '
              'intimacao_id INTEGER, processo_numero TEXT, skill TEXT, status TEXT DEFAULT \'aguardando\', resultado TEXT, '
              'criado_em REAL, iniciado_em REAL, terminado_em REAL, modo TEXT DEFAULT \'v1\')')


def _do_ato(ato):
    alvo = [x for x in SKILLS if x[1] == ato]
    if not alvo:
        raise ValueError('ato de peça desconhecido: %s' % ato)
    return alvo[0]


def liberar(c, ato, por):
    """Depois do teste em copia aprovado (P8), ato por ato."""
    _do_ato(ato)
    garantir(c)
    c.execute('INSERT OR REPLACE INTO peca_ato_liberado (ato, liberada, testada_em, por) VALUES (?,1,?,?)', (ato, time.time(), por))
    c.commit()


def _liberados(c):
    garantir(c)
    return {r[0] for r in c.execute('SELECT ato FROM peca_ato_liberado WHERE liberada=1')}


def catalogo(c, ato_sugerido=None):
    lib = _liberados(c)
    out = [{'rotulo': r, 'ato': a, 'skill': s, 'liberada': a in lib, 'sugerida': bool(ato_sugerido) and a == ato_sugerido}
           for r, a, s in SKILLS]
    out += [{'rotulo': r, 'ato': None, 'skill': None, 'liberada': False, 'sugerida': False, 'sem_skill': True} for r in SEM_SKILL]
    return out


def _hoje(hoje):
    return str(hoje or dt.date.today().isoformat())[:10]


def conferir(c, usuario_id, processo, cliente, lista, hoje=None):
    """Levanta PermissionError com a mensagem para a tela; passa em silencio quando pode pedir."""
    if not PAP.gera_peca(usuario_id):
        raise PermissionError('Gerar peça é da advogada e de quem a equipe.json indica para produção ou controladoria.')
    lista = lista or {}
    if processo in set(lista.get('carteira_dedicada') or []):
        raise PermissionError('Carteira da advogada parceira: ela faz a peça, gerencia o prazo e protocola. '
                              'Use "Comunicar a parceira".')
    cfg = (lista.get('parceiros') or {}).get(processo)
    if cfg and str((cfg or {}).get('modo') or '').strip().lower() != 'conjunta':
        raise PermissionError('Processo de parceiro: a peça é dele. Use "Atualizar o parceiro".')
    garantir(c)
    n = c.execute('SELECT COUNT(*) FROM peca_pedidos WHERE dia=?', (_hoje(hoje),)).fetchone()[0]
    if n >= LIMITE_DIA:
        raise PermissionError('Limite de %d peças por dia pelo botão já atingido hoje.' % LIMITE_DIA)


def pedir(c, intimacao, ficha_motor, ato, revisor_id, por, hoje=None):
    garantir(c)
    rotulo, ato, skill = _do_ato(ato)
    if ato not in _liberados(c):
        raise PermissionError('Esta peça ainda está em teste e não entra na fila.')
    if revisor_id not in REVISORES:
        raise ValueError('quem revisa a peça: %s' % (', '.join(REVISORES.values()) or 'ninguém configurado'))
    iid = int(intimacao['id'])
    m = ficha_motor or {}
    n = c.execute('SELECT COUNT(*) FROM peca_pedidos WHERE intimacao_id=?', (iid,)).fetchone()[0] + 1
    cadeia = 'pedido:%d:%d' % (iid, n)
    agora = time.time()
    c.execute('INSERT OR REPLACE INTO motor_fichas (cadeia, ficha, criado_em) VALUES (?,?,?)', (cadeia, json.dumps({
        'processo': intimacao.get('processo'), 'tribunal': intimacao.get('tribunal'), 'cliente': m.get('cliente'),
        'parte_adversa': m.get('parte_adversa'), 'ato': ato, 'titularidade': m.get('titularidade') or 'NOSSO',
        'vencimento': m.get('vencimento'), 'prazo_fatal_interno': m.get('prazo_fatal_interno'), 'prazos': m.get('prazos'),
        'providencia': 'Peça pedida pela tela de Intimações (Gerar peça), por %s.' % por,
        'publicacao': str(intimacao.get('texto') or intimacao.get('resumo') or '')[:6000]}, ensure_ascii=False), agora))
    interno = str(m.get('prazo_fatal_interno') or '')[:10]
    desc = ('%s: a automação redige a PRIMEIRA VERSÃO pela skill %s e deixa o link aqui. %s revisa e segue a cadeia do catálogo.%s'
            '\n\nPedido pela tela de Intimações (Gerar peça) por %s. Intimação %s.\nSkill da primeira versao: %s'
            % (rotulo, skill, REVISORES[revisor_id], (' Fatal interno %s/%s/%s.' % (interno[8:10], interno[5:7], interno[:4]))
               if len(interno) == 10 else '', por, iid, skill))
    cur = c.execute('INSERT INTO tarefas (tipo, titulo, descricao, processo_numero, cliente, parte_adversa, data, prazo_fatal, '
                    'prazo_interno, prioridade, status, origem, origem_ref, criado_por, criado_em, atualizado_em, cadeia, etapa) '
                    "VALUES ('PECA',?,?,?,?,?,?,?,?,'importante','aberta','intimacao',?,?,?,?,?,1)",
                    ('%s (Gerar peça) - %s' % (rotulo.upper(), intimacao.get('processo') or ''), desc, intimacao.get('processo'),
                     m.get('cliente'), m.get('parte_adversa'), interno or _hoje(hoje), m.get('vencimento'), interno or None,
                     '%d:p%d' % (iid, n), por, agora, agora, cadeia))
    tid = cur.lastrowid
    c.execute('INSERT INTO tarefa_responsaveis (tarefa_id, usuario_id, nome, importante, urgente) VALUES (?,?,?,1,0)',
              (tid, revisor_id, REVISORES[revisor_id]))
    c.execute("INSERT INTO producao_fila (tarefa_id, intimacao_id, processo_numero, skill, status, criado_em, modo) "
              "VALUES (?,?,?,?,'aguardando',?,'v1')", (tid, iid, intimacao.get('processo'), skill, agora))
    c.execute('INSERT INTO peca_pedidos (intimacao_id, skill, ato, revisor_id, tarefa_id, por, dia, criado_em) VALUES (?,?,?,?,?,?,?,?)',
              (iid, skill, ato, revisor_id, tid, por, _hoje(hoje), agora))
    c.commit()
    return {'tarefa_id': tid, 'cadeia': cadeia, 'skill': skill, 'ato': ato, 'revisor': REVISORES[revisor_id]}
