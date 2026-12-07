"""Cache do pacote do processo e fila de achados (itens 1 e 14 do pacote de Intimações).

O `refresh_cache` da controladoria chama `atualizar` a cada ciclo. Para cada publicação pendente sem
pacote guardado, lê os autos do SYNC (uma vez por processo por rodada, no máximo `limite` processos,
das publicações mais novas para as mais antigas), monta o pacote (`pacote_processo.montar`) e guarda.
Os achados entram uma vez só em `intim_achados`, por processo, tipo e data do movimento. Um achado
descartado ou já decidido não volta.

Sem rede aqui: o SYNC chega como `get_autos(processo) -> (capa, autos)` e `ler_doc(id) -> texto`.
"""
from __future__ import annotations

import json
import time

from . import pacote_processo as P

LIMITE_POR_RODADA = 5     # cada processo novo le os autos e alguns documentos no SYNC, que e lento
DECISOES = {'confirmar': 'confirmado', 'corrigir': 'confirmado', 'descartar': 'descartado'}


def garantir(con):
    con.execute('CREATE TABLE IF NOT EXISTS intim_pacote (id INTEGER PRIMARY KEY, processo TEXT, pacote TEXT, '
                'criado_em REAL)')
    con.execute('CREATE TABLE IF NOT EXISTS intim_achados (id INTEGER PRIMARY KEY AUTOINCREMENT, processo TEXT, '
                'tipo TEXT, data TEXT, titulo TEXT, movimento TEXT, motivo TEXT, grau TEXT, providencia TEXT, '
                "linha TEXT, prazo_correndo INTEGER, intimacao_id INTEGER, status TEXT DEFAULT 'pendente', "
                'criado_em REAL, decidido_por TEXT, decidido_em REAL, motivo_original TEXT, tarefa_id INTEGER, '
                'UNIQUE(processo, tipo, data))')


def ler(con, intimacao_id):
    r = con.execute('SELECT pacote FROM intim_pacote WHERE id=?', (intimacao_id,)).fetchone()
    return json.loads(r[0]) if r else None


def _resumo(p):
    return {'sem_autos': bool(p.get('sem_autos')), 'achados': len(p.get('achados') or []),
            'documentos_encontrados': sum(1 for d in p.get('documentos') or [] if d.get('encontrado')),
            'documentos_citados': len(p.get('documentos') or []), 'aviso': p.get('aviso')}


def _registrar_achados(con, processo, intimacao_id, achados):
    for a in achados or []:
        con.execute('INSERT OR IGNORE INTO intim_achados (processo, tipo, data, titulo, movimento, motivo, grau, '
                    'providencia, linha, prazo_correndo, intimacao_id, status, criado_em) '
                    'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (processo, a['tipo'], a['data'], a.get('titulo'), a.get('movimento'), a.get('motivo'),
                     a.get('grau'), a.get('providencia'), json.dumps(a.get('linha_do_tempo') or [], ensure_ascii=False),
                     1 if a.get('prazo_correndo') else 0, intimacao_id, 'pendente', time.time()))


def atualizar(con, intims, titmap, get_autos, ler_doc, limite=LIMITE_POR_RODADA, classificacoes=None, irmas_por_id=None):
    """Devolve {intimacao_id: resumo} das publicações que têm (ou tentaram ter) pacote nesta rodada."""
    garantir(con)
    out = {}
    lidos = {}                     # processo -> (capa, autos) ou None (falhou)
    for it in sorted([i for i in intims or [] if i.get('id')], key=lambda i: str(i.get('data') or ''), reverse=True):
        iid, proc = it['id'], it.get('processo') or ''
        guardado = ler(con, iid)
        if guardado is not None:
            out[iid] = _resumo(guardado)
            continue
        if proc not in lidos:
            if len(lidos) >= limite:
                continue
            try:
                lidos[proc] = get_autos(proc)
            except Exception:
                lidos[proc] = None
        dados = lidos[proc]
        capa, autos = (dados if dados else (None, None))
        p = P.montar(it, (titmap or {}).get(proc), autos, capa=capa, ler_doc=ler_doc,
                     irmas=(irmas_por_id or {}).get(iid), classificacao=(classificacoes or {}).get(iid))
        out[iid] = _resumo(p)
        if p['sem_autos']:
            continue               # SYNC fora: não guarda, tenta de novo na próxima rodada
        con.execute('INSERT OR REPLACE INTO intim_pacote (id, processo, pacote, criado_em) VALUES (?,?,?,?)',
                    (iid, proc, json.dumps(p, ensure_ascii=False), time.time()))
        _registrar_achados(con, proc, iid, p['achados'])
    con.commit()
    return out


def _achado(row, cols):
    a = dict(zip(cols, row))
    try:
        a['linha'] = json.loads(a.get('linha') or '[]')
    except Exception:
        a['linha'] = []
    a['prazo_correndo'] = bool(a.get('prazo_correndo'))
    return a


def achados_pendentes(con):
    garantir(con)
    cur = con.execute('SELECT * FROM intim_achados WHERE status=? ORDER BY prazo_correndo DESC, criado_em', ('pendente',))
    cols = [c[0] for c in cur.description]
    return [_achado(r, cols) for r in cur.fetchall()]


# ---------------------------------------------------------------- tarefas (resposta 21 da seção 10.1)
# Pessoas pelos papeis da juridico/equipe.json: a revisora confirma o achado; a controladoria acompanha.
from .juridico import equipe as _EQ


def _pessoa(papel):
    p = _EQ.pessoa_do_papel(papel)
    return (p.get('id'), p.get('nome') or papel.title())


REVISORA = _pessoa('revisora')
CONTROLADORIA = _pessoa('controladoria_humana')


def _sem_repetir(*pessoas):
    out, vistos = [], set()
    for p in pessoas:
        if p[0] is not None and p[0] not in vistos:
            vistos.add(p[0])
            out.append(p)
    return out


# providência criada no Confirmar: tipo de tarefa e responsáveis
PROVIDENCIA = {
    'suspensao': ('ACOMPANHAMENTO', _sem_repetir(CONTROLADORIA)),
    'citacao_negativa': ('PETICAO DE MEIO', _sem_repetir(REVISORA, CONTROLADORIA)),
    'decurso_sem_manifestacao': ('ANALISE', _sem_repetir(REVISORA)),
}


def _uteis_depois(hoje, n):
    import datetime as dt
    from .controladoria_motor import feriados as FER
    d = dt.date.fromisoformat(str(hoje)[:10]) if hoje else dt.date.today()
    for _ in range(n):
        d = FER._proximo_util_interno(d)
    return d.isoformat()


def _criar_tarefa(con, tipo, titulo, descricao, processo, prazo, prioridade, origem_ref, responsaveis):
    agora = time.time()
    cur = con.execute('INSERT INTO tarefas (tipo, titulo, descricao, processo_numero, data, prazo_interno, prioridade, '
                      'status, origem, origem_ref, criado_por, criado_em, atualizado_em) '
                      'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (tipo, titulo, descricao, processo, prazo, prazo, prioridade, 'aberta', 'achado', origem_ref,
                       'Sistema (achados)', agora, agora))
    tid = cur.lastrowid
    for uid, nome in responsaveis:
        con.execute('INSERT INTO tarefa_responsaveis (tarefa_id, usuario_id, nome) VALUES (?,?,?)', (tid, uid, nome))
    return tid


def _texto(a):
    linha = '\n'.join('- %s %s' % (d, m) for d, m in (a.get('linha') or []))
    return ('%s\n\nO que os autos mostram:\n%s\n\nGrau: %s.\nProvidência sugerida: %s'
            % (a.get('motivo') or '', linha or '-', a.get('grau') or '-', a.get('providencia') or '-'))


def criar_tarefas_dos_achados(con, hoje=None):
    """Para cada achado pendente ainda sem tarefa: CONFIRMAR ACHADO da revisora, no dia útil seguinte.
    Achado com prazo correndo entra como urgente. Devolve quantas tarefas criou."""
    n = 0
    for a in achados_pendentes(con):
        if a.get('tarefa_id'):
            continue
        tid = _criar_tarefa(con, 'CONFIRMAR ACHADO', 'CONFIRMAR ACHADO_%s_%s' % ((a.get('titulo') or '').upper(), a['processo']),
                            _texto(a), a['processo'], _uteis_depois(hoje, 1),
                            'urgente' if a.get('prazo_correndo') else 'importante', 'achado:%s' % a['id'], _sem_repetir(REVISORA))
        con.execute('UPDATE intim_achados SET tarefa_id=? WHERE id=?', (tid, a['id']))
        n += 1
    con.commit()
    return n


def _fechar_tarefa(con, tarefa_id, por):
    if not tarefa_id:
        return
    agora = time.time()
    con.execute("UPDATE tarefas SET status='concluida', concluida_em=?, atualizado_em=? WHERE id=? AND status='aberta'",
                (agora, agora, tarefa_id))
    con.execute('UPDATE tarefa_responsaveis SET concluido_em=? WHERE tarefa_id=? AND concluido_em IS NULL', (agora, tarefa_id))


class JaDecidido(Exception):
    """O achado nao esta mais pendente: a rota devolve 409."""


def decidir_achado(con, achado_id, decisao, por, motivo=None, hoje=None):
    """confirmar | corrigir (com o motivo certo) | descartar. Confirmar e corrigir criam a tarefa da
    providência; descartar não cria nada. Os três fecham a CONFIRMAR ACHADO. Devolve o achado atualizado."""
    if decisao not in DECISOES:
        raise ValueError('decisão inválida: use confirmar, corrigir ou descartar')
    garantir(con)
    # fiscal, 15/11/2026: so o pendente se decide (duas pessoas no mesmo achado, ou descartar depois de confirmar)
    st = con.execute('SELECT status, decidido_por FROM intim_achados WHERE id=?', (achado_id,)).fetchone()
    if st and st[0] != 'pendente':
        raise JaDecidido('Este achado já foi decidido (%s, por %s).' % (st[0], st[1] or 'alguém'))
    if decisao == 'corrigir':
        if not (motivo or '').strip():
            raise ValueError('para corrigir, escreva o motivo certo')
        con.execute('UPDATE intim_achados SET motivo_original=COALESCE(motivo_original, motivo), motivo=? WHERE id=?',
                    (motivo.strip(), achado_id))
    con.execute('UPDATE intim_achados SET status=?, decidido_por=?, decidido_em=? WHERE id=?',
                (DECISOES[decisao], por, time.time(), achado_id))
    cur = con.execute('SELECT * FROM intim_achados WHERE id=?', (achado_id,))
    cols = [c[0] for c in cur.description]
    r = cur.fetchone()
    if not r:
        raise LookupError('achado %s não existe' % achado_id)
    a = _achado(r, cols)
    tem_tarefas = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tarefas'").fetchone()
    a['providencia_tarefa_id'] = None
    if tem_tarefas:
        _fechar_tarefa(con, a.get('tarefa_id'), por)
        if decisao != 'descartar' and a['tipo'] in PROVIDENCIA:
            tipo, resp = PROVIDENCIA[a['tipo']]
            a['providencia_tarefa_id'] = _criar_tarefa(
                con, tipo, '%s_%s_%s' % (tipo, (a.get('titulo') or '').upper(), a['processo']),
                'Achado confirmado por %s.\n\n%s' % (por, _texto(a)), a['processo'], _uteis_depois(hoje, 2),
                'urgente' if a.get('prazo_correndo') else 'normal', 'achado:%s:providencia' % a['id'], resp)
    con.commit()
    return a
