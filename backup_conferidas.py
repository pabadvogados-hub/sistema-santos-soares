#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Backup diario das intimacoes CONFERIDAS (quem conferiu, regra, motivo, tarefas criadas).

Roda as 20h dos dias uteis: grava CONFERIDAS_BACKUP_DIR/conferidas_<dia>.csv (sem prazo para
apagar) e sobe uma copia para o Drive do escritorio, na pasta CONFERIDAS_DRIVE_CAMINHO (cria se nao
existir). Fim de semana e feriado nao rodam (calendario de app/controladoria_motor/feriados).
Regrava o ultimo dia salvo (a noite depois das 20h ficava de fora) e cobre os dias sem backup.
Falha no Drive vai para o log; o CSV local fica de qualquer jeito.

    cd SISTEMA/backend && python ../../backup_conferidas.py --simular [--dia AAAA-MM-DD]
    --simular  grava o CSV (na pasta de backup, ou em --pasta) e NAO sobe ao Drive

Variaveis: ESC_DB/SISTEMA_DB, CONFERIDAS_BACKUP_DIR (padrao ESC_DIR/backups/conferidas),
CONFERIDAS_DRIVE_CAMINHO (padrao "CONTROLADORIA/BACKUP INTIMACOES", pastas separadas por /),
GOOGLE_TOKEN_BACKUP.
"""
import argparse
import datetime as dt
import os
import sqlite3
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import backup_cofre as cofre                       # noqa: E402  (cfg, drive, achar_ou_criar_pasta)

sys.path.insert(0, os.path.join(cofre.RAIZ, 'SISTEMA', 'backend'))
from app import conferidas as CF                   # noqa: E402

DB = cofre.DB_SQLITE
PASTA = cofre.cfg('CONFERIDAS_BACKUP_DIR', os.path.join(cofre.RAIZ, 'backups', 'conferidas'))
CAMINHO_DRIVE = tuple(p.strip() for p in cofre.cfg('CONFERIDAS_DRIVE_CAMINHO',
                                                   'CONTROLADORIA/BACKUP INTIMAÇÕES').split('/') if p.strip())


def subir(caminho):
    from googleapiclient.http import MediaFileUpload
    svc = cofre.drive()
    pai = None
    for nome in CAMINHO_DRIVE:
        pai = cofre.achar_ou_criar_pasta(svc, nome, pai or 'root')
    nome = os.path.basename(caminho)
    ja = svc.files().list(q="name = '%s' and '%s' in parents and trashed = false" % (nome, pai),
                          fields='files(id)').execute().get('files') or []
    media = MediaFileUpload(caminho, mimetype='text/csv')
    if ja:
        return svc.files().update(fileId=ja[0]['id'], media_body=media, fields='id').execute()['id']
    return svc.files().create(body={'name': nome, 'parents': [pai]}, media_body=media, fields='id').execute()['id']


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--simular', action='store_true', help='grava o CSV, nao sobe ao Drive')
    ap.add_argument('--dia', default=None, help='AAAA-MM-DD (forca um dia, mesmo fim de semana)')
    ap.add_argument('--pasta', default=None, help='outra pasta para o CSV (teste)')
    a = ap.parse_args()
    pasta = a.pasta or PASTA
    hoje = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).date().isoformat()
    dia = a.dia or hoje
    if not a.dia and not CF.dia_de_backup(dia):
        print('%s: fim de semana ou feriado, sem backup' % dia)
        return
    dias = [a.dia] if a.dia else CF.dias_pendentes(pasta, dia)
    # le em modo SO LEITURA. CF.garantir cria as tabelas de auditoria quando faltam (base nova) e o relatorio
    # junta sync_motor_sombra: se faltar alguma, roda numa COPIA em memoria (o banco do sistema nao e tocado;
    # quem cria essas tabelas com o esquema completo e o proprio sistema).
    con = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    existem = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    faltam = {'sync_intim_tratamento', 'sync_intim_texto', 'sync_motor_sombra'} - existem
    if faltam:
        print('tabelas ainda inexistentes (base nova): %s; lendo de uma copia em memoria' % ', '.join(sorted(faltam)))
        mem = sqlite3.connect(':memory:')
        con.backup(mem)
        con.close()
        con = mem
        con.execute('CREATE TABLE IF NOT EXISTS sync_motor_sombra (id INTEGER PRIMARY KEY, ato TEXT)')
    try:
        for d in dias:
            r = CF.backup_do_dia(con, d, pasta, subir=None if a.simular else subir)
            print('%s: %d conferida(s) em %s%s' % (d, r['linhas'], r['arquivo'],
                                                    (' | Drive %s' % r['drive']) if r['drive'] else ' | sem Drive'))
    except Exception as e:
        print('FALHOU o backup das conferidas: %s' % str(e)[:200])
        raise
    finally:
        con.close()


if __name__ == '__main__':
    main()
