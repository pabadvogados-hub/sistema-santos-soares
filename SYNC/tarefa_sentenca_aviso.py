# -*- coding: utf-8 -*-
"""Transitou e falta atualizar o cliente: tarefa para a equipe.

O assistente do Portal do Cliente (app/portal/assistente_sentenca.py) grava em
portal_sentenca_aviso quando o cliente pergunta do resultado e a trava esta fechada SO porque falta
a atualizacao do cliente (o tribunal ja registrou o transito em julgado). Esta rotina abre UMA
tarefa por decisao, no sistema (tabela tarefas, origem 'portal', tipo ATUALIZAR CLIENTE), para a
pessoa do papel TAREFA_SENTENCA_PAPEL (padrao 'dona_das_tarefas', em juridico/equipe.json).

Concluir a tarefa conta como atualizacao na rodada seguinte (vai para portal_atualizacao_cliente),
o que libera o assistente a explicar o resultado. Antes de abrir, confere de novo: se a
atualizacao ja apareceu, ou se saiu decisao nova, nao abre.

    tarefa_sentenca_aviso.py                 simula (consulta os andamentos, nao grava)
    tarefa_sentenca_aviso.py --simular       lista os avisos pendentes, sem consultar nada fora
    tarefa_sentenca_aviso.py --executar      abre as tarefas no sistema
    tarefa_sentenca_aviso.py --teste NUMERO  mostra o texto que sairia para esse processo

Banco: SISTEMA_DB / ESC_DB (teste em copia).
"""
import argparse
import datetime as dt
import os
import re
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
BACKEND = os.environ.get('ESC_BACKEND', os.path.join(RAIZ, 'SISTEMA', 'backend'))
for _p in (BACKEND, os.path.join(RAIZ, 'INTEGRACOES')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

try:
    from dotenv import load_dotenv
    load_dotenv(os.getenv('ESC_CONFIG_ENV', os.path.join(RAIZ, 'config', '.env')))
except Exception:
    pass

DB = os.getenv('SISTEMA_DB') or os.getenv('ESC_DB') or os.path.join(BACKEND, 'sistema_esc.db')
TIPO = 'ATUALIZAR CLIENTE'
PRAZO_UTEIS = int(os.getenv('TAREFA_SENTENCA_PRAZO_UTEIS') or 2)
PAPEL = os.getenv('TAREFA_SENTENCA_PAPEL') or 'dona_das_tarefas'

_MODS = {}


def _portal():
    """Modulos do portal carregados sob demanda, apontados para o banco certo."""
    if not _MODS:
        from app.portal import assistente_sentenca as cs, dados, resumo as r_ia, traducao
        dados.DB_PATH = DB
        cs.DB = DB
        _MODS.update(cs=cs, dados=dados, r_ia=r_ia, traducao=traducao)
    return _MODS


def responsavel():
    """(usuario_id, nome) da pessoa do papel configurado; (None, '') se nao houver."""
    try:
        from app.juridico import equipe
        p = equipe.pessoa_do_papel(PAPEL) or equipe.pessoa_do_papel('dona_das_tarefas')
        return p.get('id'), p.get('nome') or ''
    except Exception:
        return None, ''


def _con(escrever=False):
    if escrever:
        c = sqlite3.connect(DB, timeout=60)
    else:
        c = sqlite3.connect('file:%s?mode=ro' % DB, uri=True, timeout=60)
    c.row_factory = sqlite3.Row
    return c


def _preparar(con):
    cs = _portal()['cs']
    con.execute(cs.DDL_AVISO)
    con.execute(cs.DDL)
    tem = {r[1] for r in con.execute('PRAGMA table_info(portal_sentenca_aviso)')}
    for col, tipo in (('tarefa_id', 'INTEGER'),):
        if col not in tem:
            con.execute('ALTER TABLE portal_sentenca_aviso ADD COLUMN %s %s' % (col, tipo))


def _uteis(n, de=None):
    d = de or dt.date.today()
    try:
        from app.controladoria_motor.feriados import dia_util_interno as util
    except Exception:
        def util(x):
            return x.weekday() < 5
    while n:
        d += dt.timedelta(days=1)
        if util(d):
            n -= 1
    return d


def _br(iso):
    try:
        return dt.date.fromisoformat(str(iso)[:10]).strftime('%d/%m/%Y')
    except ValueError:
        return str(iso)


def textos(numero, av, cliente, pergunta, quando):
    """(titulo, texto) da tarefa."""
    m = _portal()
    cs, traducao = m['cs'], m['traducao']
    d, tr = av['decisao'], av['transito']
    tit = traducao.traduzir_evento(d).get('titulo') or ''
    tipo = 'a decisão do tribunal (acórdão)' if tit.startswith(('Tribunal', 'Recurso julgado')) else 'a sentença'
    reg = (tr.get('descricao') or tr.get('nome') or '').strip().split('\n')[0][:120]
    nome = re.sub(r'(_[A-Z]{1,3})+$', '', (cliente or 'Cliente').strip())   # tira marca interna do cadastro
    titulo = 'Atualizar cliente: decisão definitiva (%s)' % nome.split()[0].title()
    texto = (
        'ATUALIZAR CLIENTE (aviso do Portal do Cliente)\n'
        'Cliente: %s\nProcesso: %s\n\n'
        'O cliente perguntou no Portal sobre o resultado do processo em %s: "%s".\n\n'
        'O motivo do aviso: %s de %s já é definitiva (registro do tribunal: "%s"), mas não '
        'encontramos atualização do cliente concluída depois dessa decisão.\n'
        'Enquanto isso, o assistente do Portal não conta o resultado: diz que o escritório vai '
        'conversar com o cliente.\n\n'
        'O que fazer:\n'
        '1. Atualizar o cliente sobre o resultado (sem valor antes do cálculo final).\n'
        '2. Concluir esta tarefa. É a conclusão que libera o assistente do Portal a explicar o '
        'resultado (vale em até meia hora).'
        % (nome, numero, quando, (pergunta or '').strip()[:300], tipo, _br(cs._dia(d.get('data'))), reg))
    return titulo, texto


def abrir_tarefa(con, numero, decisao_em, cliente, titulo, texto):
    agora = time.time()
    ref = 'sentenca|%s|%s' % (numero, decisao_em)
    ja = con.execute("SELECT id FROM tarefas WHERE origem='portal' AND origem_ref=? AND tipo=?",
                     (ref, TIPO)).fetchone()
    if ja:
        return ja[0]
    cur = con.execute(
        'INSERT INTO tarefas (tipo, titulo, descricao, processo_numero, cliente, data, '
        'prazo_interno, prioridade, status, origem, origem_ref, criado_por, criado_em, atualizado_em) '
        "VALUES (?,?,?,?,?,?,?,'normal','aberta','portal',?,?,?,?)",
        (TIPO, titulo, texto, numero, cliente, dt.date.today().isoformat(),
         _uteis(PRAZO_UTEIS).isoformat(), ref, 'Portal do Cliente (automação)', agora, agora))
    tid = cur.lastrowid
    uid, nome = responsavel()
    if uid:
        con.execute('INSERT OR REPLACE INTO tarefa_responsaveis (tarefa_id, usuario_id, nome, importante, urgente) '
                    'VALUES (?,?,?,0,0)', (tid, uid, nome))
    return tid


def baixas_do_sistema(con):
    """Tarefa ATUALIZAR CLIENTE concluida no sistema = cliente atualizado: grava para a trava ler."""
    novas = 0
    for t in con.execute("SELECT id, processo_numero, lawsuits_id, concluida_em FROM tarefas "
                         "WHERE tipo=? AND status='concluida' AND concluida_em IS NOT NULL "
                         "AND TRIM(COALESCE(processo_numero,'')) != ''", (TIPO,)).fetchall():
        try:
            quando = dt.datetime.fromtimestamp(float(t['concluida_em'])).strftime('%Y-%m-%d %H:%M:%S')
        except (TypeError, ValueError):
            quando = str(t['concluida_em'])[:19].replace('T', ' ')
        c = con.execute('INSERT OR IGNORE INTO portal_atualizacao_cliente(numero,lawsuit_id,post_id,task_id,'
                        'tarefa,concluida_em,origem,observacao,lido_em) VALUES(?,?,?,?,?,?,?,?,?)',
                        (t['processo_numero'], t['lawsuits_id'], -t['id'], 0, 'ATUALIZAR CLIENTE (sistema)',
                         quando, 'sistema', 'tarefa %d do sistema' % t['id'], time.time()))
        novas += c.rowcount
    return novas


def avaliar(numero):
    m = _portal()
    ev = m['r_ia'].espelho(numero, True)['eventos']
    return m['cs'].avaliar(numero, ev, m['traducao'].traduzir_evento)


def teste(numero):
    av = avaliar(numero)
    print('trava:', av.get('motivo'))
    if not av.get('avisar'):
        print('(este processo nao geraria tarefa agora)')
    if not av.get('decisao') or not av.get('transito'):
        return
    titulo, texto = textos(numero, av, 'NOME DO CLIENTE', 'Como terminou esse processo?',
                           time.strftime('%d/%m/%Y às %H:%M'))
    print('responsavel:', responsavel(), '| prazo interno:', _br(_uteis(PRAZO_UTEIS)))
    print('TITULO:', titulo)
    print(texto)


def _grupos(con):
    try:
        cols = {r[1] for r in con.execute('PRAGMA table_info(portal_sentenca_aviso)')}
        tarefa = 'MAX(tarefa_id)' if 'tarefa_id' in cols else 'NULL'
        return con.execute(
            'SELECT numero, decisao_em, MIN(cliente_id) cliente_id, MIN(criado_em) primeiro, '
            '%s tarefa_id, '
            '(SELECT pergunta FROM portal_sentenca_aviso b WHERE b.numero=a.numero AND b.decisao_em=a.decisao_em '
            ' ORDER BY criado_em LIMIT 1) pergunta '
            'FROM portal_sentenca_aviso a GROUP BY numero, decisao_em' % tarefa).fetchall()
    except sqlite3.OperationalError:
        return []                                     # tabela ainda nao existe: ninguem perguntou


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--executar', action='store_true')
    ap.add_argument('--simular', action='store_true', help='so lista os avisos, sem consultar andamentos')
    ap.add_argument('--teste', default='')
    a = ap.parse_args(argv)
    if a.teste:
        return teste(a.teste)
    executar = a.executar and not a.simular

    con = _con(escrever=executar)
    if executar:
        _preparar(con)
        con.commit()
    grupos = _grupos(con)
    uid, nome_resp = responsavel()
    print(time.strftime('%d/%m %H:%M'), 'avisos (processo + decisao):', len(grupos),
          '| responsavel: %s (%s)' % (nome_resp or 'NAO CONFIGURADO', PAPEL),
          '| modo:', 'EXECUTAR' if executar else ('SIMULACAO OFFLINE' if a.simular else 'SIMULACAO'))
    for g in grupos:
        numero, decisao_em = g['numero'], g['decisao_em']
        if g['tarefa_id'] is not None:
            continue
        if a.simular:
            print('  %s (%s): tarefa pendente de abertura (pergunta: "%s")'
                  % (numero, decisao_em, (g['pergunta'] or '')[:80]))
            continue
        av = avaliar(numero)
        atual = str(_portal()['cs']._dia(av['decisao'].get('data'))) if av.get('decisao') else None
        if not av.get('avisar') or atual != decisao_em:
            print('  %s (%s): dispensado, %s' % (numero, decisao_em, av.get('motivo')))
            if executar:
                con.execute('UPDATE portal_sentenca_aviso SET tarefa_id=COALESCE(tarefa_id,0), avisado_em=? '
                            'WHERE numero=? AND decisao_em=?', (time.time(), numero, decisao_em))
                con.commit()
            continue
        cli = con.execute('SELECT nome FROM jur_clientes WHERE id=?', (g['cliente_id'],)).fetchone()
        quando = dt.datetime.fromtimestamp(g['primeiro']).strftime('%d/%m/%Y às %H:%M')
        titulo, texto = textos(numero, av, cli[0] if cli else '', g['pergunta'], quando)
        print('  %s (%s): abrir tarefa' % (numero, decisao_em))
        if not executar:
            print('    ' + texto.replace('\n', '\n    '))
            continue
        tid = abrir_tarefa(con, numero, decisao_em, cli[0] if cli else None, titulo, texto)
        print('    tarefa', tid)
        con.execute('UPDATE portal_sentenca_aviso SET tarefa_id=?, avisado_em=? '
                    'WHERE numero=? AND decisao_em=?', (tid, time.time(), numero, decisao_em))
        con.commit()
    if executar:
        n = baixas_do_sistema(con)
        con.commit()
        if n:
            print('  concluidas no sistema, gravadas como atualizacao:', n)
    con.close()


if __name__ == '__main__':
    main()
