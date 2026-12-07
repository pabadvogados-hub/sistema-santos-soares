"""Relatório de conferidas e backup diário (itens 12 e 13 do pacote de Intimações, respostas 19 e 20).

A sync_intim_tratamento é gravada a cada conferência (quem conferiu, regra, motivo). Este módulo lê a tabela, junta
o processo (pelo texto da publicação), o cliente (cadastro), o ato (motor) e as tarefas criadas, e devolve as linhas
do relatório. `backup_do_dia` grava o CSV do dia numa pasta do servidor e, se receber `subir`, manda ao Drive.
Datas sempre no horário de Brasília (o banco guarda epoch/UTC).
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import os
import re

BR = dt.timezone(dt.timedelta(hours=-3))      # Brasilia, sem horario de verao desde 2019
_CNJ = re.compile(r'\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}')
COLUNAS = (('conferida_em', 'Conferida em'), ('processo', 'Processo'), ('cliente', 'Cliente'), ('publicacao', 'Publicação'),
           ('quem_conferiu', 'Quem conferiu'), ('tratamento', 'Tratamento'), ('motivo', 'Motivo'), ('tarefas', 'Tarefas criadas'),
           ('intimacao_id', 'Intimação'))


def _epoch_do_dia(d, fim=False):
    dia = dt.date.fromisoformat(str(d)[:10])
    t = dt.datetime.combine(dia, dt.time(23, 59, 59) if fim else dt.time(0, 0), tzinfo=BR)
    return t.timestamp()


def garantir(c):
    """A tabela de auditoria das conferencias (a rota de ciencia grava nela; numa base nova ela ainda nao existe)."""
    c.execute('CREATE TABLE IF NOT EXISTS sync_intim_tratamento (id INTEGER PRIMARY KEY, tratada INTEGER, por TEXT, '
              'regra TEXT, motivo TEXT, criado_em REAL)')
    c.execute('CREATE TABLE IF NOT EXISTS sync_intim_texto (id INTEGER PRIMARY KEY, texto TEXT, criado_em REAL)')


def listar(c, de, ate, por=None):
    garantir(c)
    sql = ('SELECT t.id, t.por, t.regra, t.motivo, t.criado_em, x.texto, m.ato FROM sync_intim_tratamento t '
           'LEFT JOIN sync_intim_texto x ON x.id = t.id LEFT JOIN sync_motor_sombra m ON m.id = t.id '
           'WHERE t.criado_em BETWEEN ? AND ?')
    args = [_epoch_do_dia(de), _epoch_do_dia(ate, fim=True)]
    if por:
        sql += ' AND t.por = ?'
        args.append(por)
    sql += ' ORDER BY t.criado_em, t.id'
    out = []
    for iid, quem, regra, motivo, quando, texto, ato in c.execute(sql, args).fetchall():
        proc = (_CNJ.search(texto or '') or [None])[0] if texto else None
        cli = None
        if proc:
            r = c.execute('SELECT cliente FROM advbox_titularidade WHERE numero=?', (proc,)).fetchone()
            cli = r[0] if r else None
        ref = str(iid)
        tar = c.execute("SELECT id, tipo FROM tarefas WHERE origem IN ('motor','intimacao') AND "
                        "(origem_ref=? OR origem_ref LIKE ?) AND COALESCE(status,'') != 'cancelada' ORDER BY id",
                        (ref, ref + ':%')).fetchall()
        out.append({
            'intimacao_id': iid,
            'conferida_em': dt.datetime.fromtimestamp(float(quando), BR).strftime('%d/%m/%Y %H:%M'),
            'processo': proc, 'cliente': cli,
            'publicacao': ato or ' '.join(str(texto or '').split())[:120],
            'quem_conferiu': quem, 'tratamento': regra, 'motivo': (motivo or '')[:300],
            'tarefas': ', '.join('#%s %s' % (a, b) for a, b in tar),
        })
    return out


def para_csv(linhas) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=';', lineterminator='\n')
    w.writerow([rot for _, rot in COLUNAS])
    for x in linhas:
        w.writerow([x.get(k) if x.get(k) is not None else '' for k, _ in COLUNAS])
    return buf.getvalue()


def dia_de_backup(d) -> bool:
    from .controladoria_motor import feriados as FER
    return FER.dia_util_interno(dt.date.fromisoformat(str(d)[:10]))


def dias_pendentes(pasta, hoje) -> list:
    """Dias que a execucao de hoje grava: do ultimo dia ja salvo (regravado inteiro, porque o backup das 20h
    perdia a noite) ate hoje, sem pular fim de semana nem feriado. Primeira vez: so hoje."""
    hoje = str(hoje)[:10]
    salvos = sorted(n[len('conferidas_'):len('conferidas_') + 10] for n in (os.listdir(pasta) if os.path.isdir(pasta) else [])
                    if n.startswith('conferidas_') and n.endswith('.csv'))
    salvos = [d for d in salvos if d <= hoje]
    d = dt.date.fromisoformat(salvos[-1] if salvos else hoje)
    fim = dt.date.fromisoformat(hoje)
    out = []
    while d <= fim:
        out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def backup_do_dia(c, dia, pasta, subir=None):
    """Grava conferidas_<dia>.csv em `pasta` (sem prazo para apagar) e, com `subir(caminho)`, sobe ao Drive."""
    linhas = listar(c, dia, dia)
    os.makedirs(pasta, exist_ok=True)
    arq = os.path.join(pasta, 'conferidas_%s.csv' % str(dia)[:10])
    with open(arq, 'w', encoding='utf-8-sig', newline='') as f:
        f.write(para_csv(linhas))
    drive = None
    if subir:
        drive = subir(arq)
    return {'arquivo': arq, 'linhas': len(linhas), 'drive': drive}
