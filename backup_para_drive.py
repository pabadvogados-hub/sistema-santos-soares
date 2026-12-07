#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Manda o backup do banco para o Google Drive (tira a copia de dentro da casa).

O backup_db.sh grava o banco em BACKUP_DIR (padrao /opt/escritorio/backups) DENTRO da propria
VPS. Num ransomware ou perda do servidor, o backup ia junto. Este script sobe o mais recente
(sistema_esc_*.db.gz) para uma pasta do Drive.

Cuidados (todos por causa de falha real em sistema irmao):
  - CONFERE O TAMANHO depois de subir: upload truncado que ninguem percebe e pior que nao ter backup;
  - acha a pasta por nome EXATO (`name contains` pega pasta errada);
  - token do Google vencido = FALHA ALTA, nunca segue calado;
  - nao reenvia o que ja esta la (mesmo nome e mesmo tamanho);
  - rodizio: apaga do Drive o que passou de N dias;
  - grava a MARCA DE SUCESSO (BACKUP_DIR/.ultimo_envio_drive): a sentinela das automacoes le a
    idade desse arquivo para saber se o backup saiu do servidor.

Atencao: o banco vai ABERTO (gzip, sem cifra). Se o Drive nao for so do escritorio, prefira o
backup_cofre.py (cifrado) e deixe este desligado.

Uso:
    python backup_para_drive.py --simular   mostra o que subiria (nao conecta no Drive)
    python backup_para_drive.py --listar    lista o que ja esta no Drive
    python backup_para_drive.py             sobe

Variaveis: BACKUP_DIR, BACKUP_DRIVE_PASTA (padrao "BACKUPS DO SISTEMA"), BACKUP_DRIVE_MANTER_DIAS
(padrao 21), GOOGLE_TOKEN_BACKUP (padrao config/token.json).
"""
import argparse
import glob
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backup_cofre as cofre                       # noqa: E402  (drive(), cfg())

ORIGEM = cofre.cfg('BACKUP_DIR', os.path.join(cofre.RAIZ, 'backups'))
PASTA_DRIVE = cofre.cfg('BACKUP_DRIVE_PASTA', 'BACKUPS DO SISTEMA')
try:
    MANTER_NO_DRIVE = int(cofre.cfg('BACKUP_DRIVE_MANTER_DIAS', '21'))
except ValueError:
    MANTER_NO_DRIVE = 21
MARCA_SUCESSO = os.path.join(ORIGEM, '.ultimo_envio_drive')
PADROES = ('sistema_esc_*.db.gz',)


def agora():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def ja_no_drive(svc, pasta_id):
    out, token = {}, None
    while True:
        r = svc.files().list(q=f"'{pasta_id}' in parents and trashed=false",
                             fields='nextPageToken, files(id,name,size,createdTime)', pageSize=200,
                             pageToken=token).execute()
        for f in r.get('files') or []:
            out[f['name']] = {'id': f['id'], 'size': int(f.get('size') or 0), 'criado': f.get('createdTime', '')}
        token = r.get('nextPageToken')
        if not token:
            return out


def subir(svc, pasta_id, caminho, existentes):
    nome, tamanho = os.path.basename(caminho), os.path.getsize(caminho)
    ja = existentes.get(nome)
    if ja and ja['size'] == tamanho:
        print(f'  {nome}: ja estava la, mesmo tamanho. Pulei.')
        return True
    arq = cofre.subir(svc, pasta_id, caminho, mimetype='application/gzip')
    subiu = int(arq.get('size') or 0)
    if subiu != tamanho:
        print(f'  {nome}: FALHOU. Local {tamanho} bytes, no Drive {subiu}.', file=sys.stderr)
        return False
    print(f'  {nome}: subiu ok ({tamanho / 1024:.0f} KB, conferido)')
    return True


def limpar_antigos(svc, existentes):
    corte = time.time() - MANTER_NO_DRIVE * 86400
    removidos = 0
    for nome, info in existentes.items():
        if not nome.startswith('sistema_esc_'):
            continue                      # so mexe no que este script sobe
        try:
            t = time.mktime(time.strptime((info.get('criado') or '')[:19], '%Y-%m-%dT%H:%M:%S'))
        except Exception:
            continue
        if t < corte:
            try:
                svc.files().delete(fileId=info['id']).execute()
                removidos += 1
            except Exception as e:
                print(f'  nao consegui remover {nome}: {str(e)[:70]}')
    if removidos:
        print(f'  rodizio: {removidos} backup(s) com mais de {MANTER_NO_DRIVE} dias removido(s)')


def mais_recente(padrao):
    arqs = sorted(glob.glob(os.path.join(ORIGEM, padrao)), key=os.path.getmtime)
    return arqs[-1] if arqs else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--simular', action='store_true', help='mostra o que subiria, sem conectar no Drive')
    ap.add_argument('--listar', action='store_true', help='lista o que ja esta na pasta do Drive')
    a = ap.parse_args()
    print(f'{agora()} backup do banco -> Drive ({"SIMULACAO" if a.simular else "valendo"})')

    alvos = [x for x in (mais_recente(p) for p in PADROES) if x]
    if a.simular:
        if not alvos:
            print('  ERRO: nenhum backup encontrado em ' + ORIGEM)
            sys.exit(1)
        for c in alvos:
            idade_h = (time.time() - os.path.getmtime(c)) / 3600
            print(f'  subiria {os.path.basename(c)} ({os.path.getsize(c) / 1024:.0f} KB, {idade_h:.1f} h) '
                  f'para "{PASTA_DRIVE}", rodizio de {MANTER_NO_DRIVE} dias, marca em {MARCA_SUCESSO}')
        print('  nada saiu do servidor.')
        return

    svc = cofre.drive()
    pasta_id = cofre.achar_ou_criar_pasta(svc, PASTA_DRIVE)
    existentes = ja_no_drive(svc, pasta_id)
    if a.listar:
        print(f'  {len(existentes)} arquivo(s) na pasta do Drive:')
        for nome, info in sorted(existentes.items(), key=lambda kv: kv[1]['criado'], reverse=True)[:20]:
            print(f"    {nome:44} {info['size'] / 1024:8.0f} KB  {info['criado'][:16]}")
        return
    if not alvos:
        raise SystemExit('ERRO: nenhum backup encontrado em ' + ORIGEM)
    ok = True
    for c in alvos:
        ok = subir(svc, pasta_id, c, existentes) and ok
    limpar_antigos(svc, existentes)
    if ok:
        with open(MARCA_SUCESSO, 'w') as f:
            f.write('\n'.join([agora()] + [os.path.basename(c) for c in alvos]) + '\n')
    print(f'{agora()} ' + ('concluido' if ok else 'CONCLUIDO COM FALHA'))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
