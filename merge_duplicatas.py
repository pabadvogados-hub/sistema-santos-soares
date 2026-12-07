#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Junta conversas DUPLICADAS do WhatsApp (mesmo numero real, casando pelos ULTIMOS 8 digitos).

Por que: o mesmo contato pode ganhar dois cards (numero com e sem o 9, com e sem 55, dois webhooks
juntos na primeira mensagem antes da trava). Card duplicado divide o historico, faz robo mandar
mensagem duas vezes e some com lead da contagem.

O que faz, por linha de WhatsApp (numero_id):
  - mantem a conversa com MAIS mensagens (empate: a mais antiga);
  - move as mensagens das outras (sem repetir a mesma remote_id);
  - move TODA tabela com coluna conversa_id (fluxos, historico do quadro, tarefas, casos...);
  - canoniza o telefone (55 + DDD + numero) e herda o nome se o principal estava sem nome;
  - apaga a casca duplicada.
Nomes diferentes no mesmo numero (pai e filho, empresa e dono) sao AVISADOS e, por padrao,
NAO juntados: use --forcar-nomes depois de conferir.

Uso:
    python merge_duplicatas.py               simula (padrao)
    python merge_duplicatas.py --aplicar     grava

Variaveis: ESC_DB/SISTEMA_DB.
Este arquivo tambem exporta juntar(con, de_id, para_id), usado pelo reconciliar_lid.py.
"""
import argparse
import os
import re
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timezone

RAIZ = os.path.abspath(os.getenv('ESC_DIR') or os.path.dirname(os.path.abspath(__file__)))
DB = os.getenv('ESC_DB') or os.getenv('SISTEMA_DB') or os.path.join(RAIZ, 'SISTEMA', 'backend', 'sistema_esc.db')
NAO_MOVER = {'wa_conversas', 'wa_mensagens'}


def dig(s):
    return re.sub(r'\D', '', s or '')


def canonico(tel):
    d = dig(tel)
    return ('55' + d) if (not d.startswith('55') and len(d) in (10, 11)) else d


def tabelas_com_conversa(con):
    out = []
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        if t in NAO_MOVER or t.startswith('sqlite_'):
            continue
        if any(r[1] == 'conversa_id' for r in con.execute('PRAGMA table_info("%s")' % t)):
            out.append(t)
    return out


def juntar(con, de_id, para_id, tabelas=None):
    """Move tudo da conversa de_id para para_id e apaga de_id. Devolve quantas mensagens moveu.
    NAO faz commit (quem chama decide)."""
    existentes = {x[0] for x in con.execute(
        "SELECT remote_id FROM wa_mensagens WHERE conversa_id=? AND COALESCE(remote_id,'')!=''", (para_id,))}
    movidas = 0
    for mid, rid in con.execute('SELECT id, remote_id FROM wa_mensagens WHERE conversa_id=?', (de_id,)).fetchall():
        if rid and rid in existentes:
            con.execute('DELETE FROM wa_mensagens WHERE id=?', (mid,))
        else:
            con.execute('UPDATE wa_mensagens SET conversa_id=? WHERE id=?', (para_id, mid))
            movidas += 1
    for t in (tabelas if tabelas is not None else tabelas_com_conversa(con)):
        # UPDATE OR IGNORE: tabela com conversa_id UNICO (1 linha por conversa) mantem a do principal;
        # o que sobrar da duplicada e apagado junto com ela
        con.execute('UPDATE OR IGNORE "%s" SET conversa_id=? WHERE conversa_id=?' % t, (para_id, de_id))
        con.execute('DELETE FROM "%s" WHERE conversa_id=?' % t, (de_id,))
    con.execute('UPDATE wa_conversas SET atualizado_em=? WHERE id=?',
                (datetime.now(timezone.utc).replace(tzinfo=None).isoformat(sep=' '), para_id))      # espaco, nao T: o banco usa espaco
    con.execute('DELETE FROM wa_conversas WHERE id=?', (de_id,))
    return movidas


def _sem_nome(n):
    n = (n or '').strip()
    return not n or '@' in n or dig(n) == n


def rodar(aplicar, forcar_nomes=False):
    con = sqlite3.connect(DB if aplicar else 'file:%s?mode=ro' % DB, uri=not aplicar, timeout=30)
    con.row_factory = sqlite3.Row
    tabelas = tabelas_com_conversa(con)
    g = defaultdict(list)
    for r in con.execute("SELECT id, numero_id, contato_nome, contato_telefone FROM wa_conversas "
                         "WHERE contato_telefone NOT LIKE '%@%'"):
        d = dig(r['contato_telefone'])
        if len(d) >= 8:
            g[(r['numero_id'], d[-8:])].append(dict(r))
    grupos = [v for v in g.values() if len(v) > 1]
    print(f"grupos duplicados: {len(grupos)} {'[GRAVANDO]' if aplicar else '[SIMULACAO]'}")
    removidas = movidas = pulados = 0
    for v in grupos:
        for x in v:
            x['_n'] = con.execute('SELECT COUNT(*) FROM wa_mensagens WHERE conversa_id=?', (x['id'],)).fetchone()[0]
        prim = sorted(v, key=lambda x: (-x['_n'], x['id']))[0]
        canon = max((canonico(x['contato_telefone']) for x in v), key=lambda d: (d.startswith('55'), len(d)))
        secs = [x for x in v if x['id'] != prim['id']]
        nomes = [x['contato_nome'] for x in v if not _sem_nome(x['contato_nome'])]
        conflito = len({n.strip().lower() for n in nomes}) > 1
        print(f"  linha {prim['numero_id']} final ***{dig(prim['contato_telefone'])[-4:]}: manter #{prim['id']} "
              f"({prim['_n']} msgs) juntar {[s['id'] for s in secs]} -> ***{canon[-4:]}"
              f"{'  ATENCAO: nomes diferentes' if conflito else ''}")
        if conflito and not forcar_nomes:
            pulados += 1
            print('    pulado: nomes diferentes no mesmo numero (conferir na mao; --forcar-nomes junta)')
            continue
        if not aplicar:
            removidas += len(secs)
            continue
        for s in secs:
            movidas += juntar(con, s['id'], prim['id'], tabelas)
            removidas += 1
        if _sem_nome(prim['contato_nome']) and nomes:
            con.execute('UPDATE wa_conversas SET contato_nome=? WHERE id=?', (nomes[0], prim['id']))
        con.execute('UPDATE wa_conversas SET contato_telefone=? WHERE id=?', (canon, prim['id']))
        con.commit()
    con.close()
    print(f"FIM: conversas duplicadas {'removidas' if aplicar else 'a remover'}={removidas} "
          f"msgs_movidas={movidas} grupos_pulados={pulados}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--aplicar', action='store_true', help='grava (sem isto so simula)')
    ap.add_argument('--simular', action='store_true', help='so mostra (padrao)')
    ap.add_argument('--forcar-nomes', action='store_true', help='junta mesmo com nomes diferentes')
    a = ap.parse_args()
    if not os.path.exists(DB):
        sys.exit('banco nao encontrado: ' + DB)
    rodar(a.aplicar and not a.simular, a.forcar_nomes)


if __name__ == '__main__':
    main()
