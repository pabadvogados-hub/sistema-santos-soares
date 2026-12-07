# -*- coding: utf-8 -*-
"""Unifica processo DUPLICADO no cadastro (jur_processos).

COMO A DUPLICATA NASCE: na contratacao nasce o registro do processo (as vezes espelho do sistema
juridico externo, com advbox_id e SEM numero). Na distribuicao, alguem cria um SEGUNDO registro a
mao com o numero, a parte contraria e a pasta do Drive. Resultado: dois registros do mesmo caso,
o cliente aparece com "2 processos ativos" e os vigias que contam processo por cliente travam.

REGRA DA UNIFICACAO: fica o registro mais antigo/espelhado (o que o sync atualiza; apagar ele faria
o sync recriar a duplicata na proxima rodada). Ele recebe o que faltava (numero, pasta, protocolo,
datas e valores) e as partes que so o outro tinha; tudo que apontava para o registro apagado
(processo_id em qualquer tabela) passa a apontar para o que fica. A copia e apagada, com backup em
JSON das linhas apagadas.

USO:
  python SYNC/limpar_processos_duplicados.py --detectar
        lista pares suspeitos (mesmo cliente, ativos, um sem numero e o outro com), nao grava nada
  python SYNC/limpar_processos_duplicados.py --par 739:761 [--par 736:752]
        mostra o que faria com cada par FICA:APAGA (nada e gravado)
  python SYNC/limpar_processos_duplicados.py --par 739:761 --aplicar
        unifica de verdade (backup em SYNC/backup_duplicatas_processos_<data>.json)

Banco: SISTEMA_DB / ESC_DB (teste em copia).
"""
import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
DB = (os.getenv('SISTEMA_DB') or os.getenv('ESC_DB')
      or os.path.join(RAIZ, 'SISTEMA', 'backend', 'sistema_esc.db'))
CAMPOS = ('numero', 'pasta', 'protocolo', 'data_processo', 'valor_expectativa', 'valor_honorarios')

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


def _vazio(v):
    return not str(v if v is not None else '').strip()


def detectar(con):
    """Pares (fica, apaga) suspeitos, por cliente, entre processos ativos."""
    pares = []
    por_cliente = {}
    for r in con.execute(
            "select pp.cliente_id, p.* from jur_processos p join jur_processo_partes pp on pp.processo_id=p.id "
            "where pp.cliente_id is not null and coalesce(p.encerrado,0)=0 order by p.id"):
        por_cliente.setdefault(r['cliente_id'], {})[r['id']] = r
    vistos = set()
    for cli, procs in por_cliente.items():
        lista = list(procs.values())
        for i, a in enumerate(lista):
            for b in lista[i + 1:]:
                chave = (a['id'], b['id'])
                if chave in vistos:
                    continue
                mesmo_numero = not _vazio(a['numero']) and a['numero'] == b['numero']
                um_sem_numero = _vazio(a['numero']) != _vazio(b['numero'])
                mesma_area = (a['area'] or '') == (b['area'] or '') or _vazio(a['area']) or _vazio(b['area'])
                if not (mesmo_numero or (um_sem_numero and mesma_area)):
                    continue
                # fica: o espelhado (advbox_id); empate, o mais antigo
                if bool(a['advbox_id']) != bool(b['advbox_id']):
                    fica, apaga = (a, b) if a['advbox_id'] else (b, a)
                else:
                    fica, apaga = a, b
                vistos.add(chave)
                pares.append((fica, apaga, cli, 'mesmo numero' if mesmo_numero else 'um sem numero'))
    return pares


def tabelas_com_processo(con):
    out = []
    for (nome,) in con.execute("select name from sqlite_master where type='table'"):
        cols = [r[1] for r in con.execute('pragma table_info("%s")' % nome)]
        if 'processo_id' in cols:
            out.append(nome)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--detectar', action='store_true')
    ap.add_argument('--par', action='append', default=[], help='FICA:APAGA (ids de jur_processos)')
    ap.add_argument('--aplicar', action='store_true')
    a = ap.parse_args(argv)
    if not a.detectar and not a.par:
        ap.error('use --detectar ou --par FICA:APAGA')

    escrever = a.aplicar and bool(a.par)
    con = sqlite3.connect(DB if escrever else 'file:%s?mode=ro' % DB, uri=not escrever, timeout=30)
    con.row_factory = sqlite3.Row

    if a.detectar:
        pares = detectar(con)
        print('pares suspeitos: %d' % len(pares))
        for fica, apaga, cli, motivo in pares:
            print('   cliente %s: fica %s (advbox %s, numero "%s") | apaga %s (advbox %s, numero "%s") | %s'
                  % (cli, fica['id'], fica['advbox_id'] or '-', fica['numero'] or '',
                     apaga['id'], apaga['advbox_id'] or '-', apaga['numero'] or '', motivo))
        if pares:
            print('conferir cada par antes; para unificar: --par %s' % ' --par '.join(
                '%s:%s' % (f['id'], p['id']) for f, p, _, _ in pares))
        if not a.par:
            con.close()
            return

    tabelas = tabelas_com_processo(con)
    print('tabelas que apontam para processo: %s' % ', '.join(tabelas))
    hoje = datetime.now().strftime('%d/%m/%Y')
    backup = os.path.join(os.getenv('LIMPAR_PROCESSOS_BACKUP_DIR') or HERE,
                          'backup_duplicatas_processos_%s.json' % datetime.now().strftime('%Y%m%d_%H%M%S'))
    guardado = {'quando': datetime.now().isoformat(timespec='seconds'), 'linhas': []}
    feitos = 0
    for par in a.par:
        try:
            fica, apaga = (int(x) for x in par.split(':'))
        except ValueError:
            print('\npar invalido "%s" (use FICA:APAGA)' % par)
            continue
        if fica == apaga:
            print('\npar (%s, %s): ids iguais, pulo' % (fica, apaga))
            continue
        f = con.execute('select * from jur_processos where id=?', (fica,)).fetchone()
        d = con.execute('select * from jur_processos where id=?', (apaga,)).fetchone()
        if not f or not d:
            print('\npar (%s, %s): um dos dois nao existe, pulo' % (fica, apaga))
            continue
        if not _vazio(f['numero']) and not _vazio(d['numero']) and f['numero'] != d['numero']:
            print('\npar (%s, %s): NUMEROS DIFERENTES (%s x %s). Sao processos distintos, nao unifico.'
                  % (fica, apaga, f['numero'], d['numero']))
            continue
        print('\n=== par: fica o %s (advbox %s), apaga o %s ===' % (fica, f['advbox_id'] or '-', apaga))
        campos = {c: d[c] for c in CAMPOS if _vazio(f[c]) and not _vazio(d[c])}
        print('   campos que o %s recebe do %s: %s' % (fica, apaga, campos or 'nenhum'))
        partes_f = {((r['nome'] or '').upper(), r['cliente_id']) for r in
                    con.execute('select nome, cliente_id from jur_processo_partes where processo_id=?', (fica,))}
        novas = [dict(r) for r in con.execute('select * from jur_processo_partes where processo_id=?', (apaga,))
                 if ((r['nome'] or '').upper(), r['cliente_id']) not in partes_f]
        print('   partes que mudam de registro: %s'
              % (', '.join('%s [%s]' % ((p['nome'] or '')[:34], p['papel']) for p in novas) or 'nenhuma'))
        for t in tabelas:
            if t == 'jur_processo_partes':
                continue
            n = con.execute('select count(*) from "%s" where processo_id=?' % t, (apaga,)).fetchone()[0]
            if n:
                print('   %s tem %d linha(s) apontando para o %s; repontar para o %s' % (t, n, apaga, fica))
        if not a.aplicar:
            continue
        guardado['linhas'].append({'processo': dict(d), 'fica': fica,
                                   'partes': [dict(r) for r in con.execute(
                                       'select * from jur_processo_partes where processo_id=?', (apaga,))]})
        for campo, valor in campos.items():
            con.execute('update jur_processos set %s=? where id=?' % campo, (valor, fica))
        for p in novas:
            con.execute('update jur_processo_partes set processo_id=? where id=?', (fica, p['id']))
        for t in tabelas:
            if t != 'jur_processo_partes':
                con.execute('update "%s" set processo_id=? where processo_id=?' % t, (fica, apaga))
        con.execute('delete from jur_processo_partes where processo_id=?', (apaga,))
        con.execute('delete from jur_processos where id=?', (apaga,))
        con.execute("update jur_processos set notas=coalesce(notas,'')||? where id=?",
                    ('\n[%s] Registro unificado: o duplicado %d foi incorporado aqui (%s) e apagado. '
                     'Backup em %s.' % (hoje, apaga, ', '.join(campos) or 'sem campos novos',
                                        os.path.basename(backup)), fica))
        feitos += 1
        print('   unificado e apagado.')

    if a.aplicar and feitos:
        with open(backup, 'w', encoding='utf-8') as fh:
            json.dump(guardado, fh, ensure_ascii=False, indent=1, default=str)
        con.commit()
        print('\nbackup das linhas apagadas: %s' % backup)
    elif not a.aplicar:
        print('\n(sem --aplicar: nada gravado)')
    con.close()


if __name__ == '__main__':
    main()
