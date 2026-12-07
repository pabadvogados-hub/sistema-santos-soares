#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reconciliacao @lid: junta as conversas-fantasma na conversa real do contato.

O problema: o WhatsApp as vezes entrega o contato como "@lid" (identificador anonimo) em vez do
telefone. Quando o webhook nao consegue resolver na hora, nasce um card "fantasma" com o @lid no
lugar do numero, e o historico do cliente fica partido em dois.

A solucao, SEM consulta externa: o proprio webhook grava o mapa lid -> telefone (tabela
wa_lid_map) assim que consegue resolver um @lid. Esta rotina percorre as conversas com @lid, olha
o mapa e:
  - se ja existe a conversa real (mesma linha, mesmos ultimos 8 digitos): junta a fantasma nela
    (mensagens sem repetir, fluxos, historico do quadro, tarefas...) e apaga a fantasma;
  - se nao existe: so troca o @lid pelo telefone (a fantasma VIRA a conversa real).
@lid sem mapa fica como esta (aparece no resumo para conferencia).

Uso:
    python reconciliar_lid.py                 simula (padrao)
    python reconciliar_lid.py --aplicar       grava
    python reconciliar_lid.py --dias 4        so conversas mexidas nos ultimos 4 dias

Variaveis: ESC_DB/SISTEMA_DB.
"""
import argparse
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import merge_duplicatas as md                     # noqa: E402  (DB, dig, canonico, juntar)


def rodar(aplicar, dias=None, limite=None):
    con = sqlite3.connect(md.DB if aplicar else 'file:%s?mode=ro' % md.DB, uri=not aplicar, timeout=30)
    con.row_factory = sqlite3.Row
    tem_mapa = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='wa_lid_map'").fetchone()
    if not tem_mapa:
        print('sem a tabela wa_lid_map (o webhook ainda nao gravou nenhum @lid): nada a fazer')
        return
    mapa = {r['lid']: md.dig(r['telefone']) for r in con.execute('SELECT lid, telefone FROM wa_lid_map')
            if len(md.dig(r['telefone'])) >= 10}
    sql = "SELECT id, numero_id, contato_telefone, contato_nome FROM wa_conversas WHERE contato_telefone LIKE '%@%'"
    args = []
    if dias:
        sql += ' AND atualizado_em >= ?'
        args.append((datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=dias)).isoformat(sep=' '))
    fantasmas = con.execute(sql + ' ORDER BY atualizado_em DESC', args).fetchall()
    if limite:
        fantasmas = fantasmas[:limite]
    tabelas = md.tabelas_com_conversa(con)
    print(f"conversas @lid: {len(fantasmas)} | mapa lid->numero: {len(mapa)} "
          f"{'[GRAVANDO]' if aplicar else '[SIMULACAO]'}")
    juntadas = convertidas = sem_mapa = movidas = 0
    for f in fantasmas:
        tel = mapa.get(f['contato_telefone'])
        if not tel:
            sem_mapa += 1
            continue
        canon = md.canonico(tel)
        real = con.execute("SELECT id FROM wa_conversas WHERE numero_id=? AND id<>? AND contato_telefone NOT LIKE '%@%' "
                           "AND contato_telefone LIKE ? ORDER BY atualizado_em DESC, id LIMIT 1",
                           (f['numero_id'], f['id'], '%' + canon[-8:])).fetchone()
        if real:
            n = con.execute('SELECT COUNT(*) FROM wa_mensagens WHERE conversa_id=?', (f['id'],)).fetchone()[0]
            print(f"  juntar fantasma #{f['id']} ({n} msgs) -> real #{real['id']} (***{canon[-4:]})")
            if aplicar:
                movidas += md.juntar(con, f['id'], real['id'], tabelas)
                con.commit()
            juntadas += 1
        else:
            print(f"  fantasma #{f['id']} vira a conversa de ***{canon[-4:]} (nao havia conversa real)")
            if aplicar:
                nome = f['contato_nome'] or ''
                con.execute('UPDATE wa_conversas SET contato_telefone=?, contato_nome=? WHERE id=?',
                            (canon, '' if '@' in nome else nome, f['id']))
                con.commit()
            convertidas += 1
    con.close()
    print(f'FIM: juntadas={juntadas} convertidas={convertidas} sem_mapa={sem_mapa} msgs_movidas={movidas}')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--aplicar', action='store_true', help='grava (sem isto so simula)')
    ap.add_argument('--simular', action='store_true', help='so mostra (padrao)')
    ap.add_argument('--dias', type=int, default=None)
    ap.add_argument('--limite', type=int, default=None)
    a = ap.parse_args()
    if not os.path.exists(md.DB):
        sys.exit('banco nao encontrado: ' + md.DB)
    rodar(a.aplicar and not a.simular, a.dias, a.limite)


if __name__ == '__main__':
    main()
