#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cofre do escritorio: backup CIFRADO e FORA DA VPS dos segredos + banco.

Resolve o furo "segredos so existem na VPS": empacota config/.env, os .json de credenciais
(token do Google etc.) e um backup consistente do SQLite do sistema, cifra com AES-256
(openssl, senha num arquivo FORA do pacote) e sobe para uma pasta do Google Drive.
Mantem os ultimos N no Drive.

Sem a senha do arquivo COFRE_PASS_FILE o pacote no Drive e inutil. GUARDE a senha tambem
fora da VPS (gerenciador de senhas): se a VPS morrer, e ela que abre o backup.

Este arquivo tambem e a BIBLIOTECA dos outros backups (backup_codigo.py, backup_rh.py):
cifrar(), drive(), achar_ou_criar_pasta(), subir(), podar().

Uso:
    python backup_cofre.py --simular   monta e cifra num diretorio temporario, confere e NAO sobe (padrao seguro p/ teste)
    python backup_cofre.py             monta, cifra e sobe ao Drive

Restaurar:
    openssl enc -d -aes-256-cbc -pbkdf2 -in ARQ.enc -out cofre.tar.gz -pass file:/caminho/.cofre_pass

Variaveis (config/.env ou ambiente; ver docs/ENV_grupo_d.md):
    ESC_DIR             raiz do sistema (padrao: a pasta deste arquivo)
    ESC_DB / SISTEMA_DB banco SQLite (padrao: SISTEMA/backend/sistema_esc.db)
    ESC_CONFIG_DIR      pasta dos segredos (padrao: ESC_DIR/config)
    COFRE_PASS_FILE     arquivo com a senha (padrao: ESC_CONFIG_DIR/.cofre_pass, chmod 600)
    COFRE_DRIVE_PASTA   nome EXATO da pasta no Drive (padrao: "COFRE - backups cifrados do sistema")
    COFRE_MANTER        quantos pacotes ficam no Drive (padrao 14)
    GOOGLE_TOKEN_BACKUP token OAuth do Drive (padrao: ESC_CONFIG_DIR/token.json)
"""
import argparse
import datetime
import glob
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile

RAIZ = os.path.abspath(os.getenv('ESC_DIR') or os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'INTEGRACOES'))
try:
    from escritorio_config import valor as _cfg       # le config/.env sem valor padrao no codigo
except Exception:                                     # pragma: no cover
    def _cfg(nome, padrao=''):
        return (os.environ.get(nome) or padrao).strip()


def cfg(nome, padrao=''):
    return _cfg(nome) or padrao


CONFIG_DIR = cfg('ESC_CONFIG_DIR', os.path.join(RAIZ, 'config'))
PASS_FILE = cfg('COFRE_PASS_FILE', os.path.join(CONFIG_DIR, '.cofre_pass'))
DB_SQLITE = os.getenv('ESC_DB') or os.getenv('SISTEMA_DB') or os.path.join(RAIZ, 'SISTEMA', 'backend', 'sistema_esc.db')
DRIVE_FOLDER_NOME = cfg('COFRE_DRIVE_PASTA', 'COFRE - backups cifrados do sistema')
TOKEN = cfg('GOOGLE_TOKEN_BACKUP', os.path.join(CONFIG_DIR, 'token.json'))
ESCOPO = ['https://www.googleapis.com/auth/drive']
PREFIXO = 'cofre_esc_'
try:
    MANTER = int(cfg('COFRE_MANTER', '14'))
except ValueError:
    MANTER = 14


def log(m):
    print(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {m}", flush=True)


def openssl():
    """Caminho do openssl, ou None (a cifra depende dele: sem openssl o backup NAO sobe aberto)."""
    return shutil.which('openssl')


def cifrar(tar_path, enc_path, pass_file=None):
    """AES-256-CBC + PBKDF2, compativel com `openssl enc -d`. Senha lida do ARQUIVO (nunca na linha
    de comando, onde apareceria no `ps`)."""
    exe = openssl()
    if not exe:
        raise RuntimeError('openssl nao encontrado no PATH: sem cifra nao ha backup')
    subprocess.run([exe, 'enc', '-aes-256-cbc', '-pbkdf2', '-salt', '-in', tar_path, '-out', enc_path,
                    '-pass', 'file:' + (pass_file or PASS_FILE)], check=True)


def conferir_cifra(enc_path, pass_file=None):
    """Abre o pacote cifrado de volta e confere que o tar e legivel (backup que nao abre nao e backup)."""
    exe = openssl()
    with tempfile.TemporaryDirectory() as tmp:
        volta = os.path.join(tmp, 'volta.tar.gz')
        subprocess.run([exe, 'enc', '-d', '-aes-256-cbc', '-pbkdf2', '-in', enc_path, '-out', volta,
                        '-pass', 'file:' + (pass_file or PASS_FILE)], check=True)
        with tarfile.open(volta) as t:
            return sum(1 for m in t.getmembers() if m.isfile())


def drive():
    """Drive autenticado pelo token existente. Nunca abre navegador; token vencido sem refresh = falha alta."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    if not os.path.exists(TOKEN):
        raise SystemExit('ERRO: token do Google nao encontrado em ' + TOKEN)
    creds = Credentials.from_authorized_user_file(TOKEN, ESCOPO)
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            with open(TOKEN, 'w') as f:
                f.write(creds.to_json())
        else:
            raise SystemExit('ERRO: token do Google vencido e sem refresh. Reautorize antes que o backup pare.')
    return build('drive', 'v3', credentials=creds, cache_discovery=False)


def achar_ou_criar_pasta(ds, nome, pai=None):
    """Por nome EXATO (`name contains` pega pasta errada)."""
    q = "mimeType='application/vnd.google-apps.folder' and trashed=false and name='%s'" % nome.replace("'", "\\'")
    if pai:
        q += " and '%s' in parents" % pai
    for f in ds.files().list(q=q, fields='files(id,name)', pageSize=10).execute().get('files', []):
        if f['name'] == nome:
            return f['id']
    meta = {'name': nome, 'mimeType': 'application/vnd.google-apps.folder'}
    if pai:
        meta['parents'] = [pai]
    return ds.files().create(body=meta, fields='id').execute()['id']


def subir(ds, pasta_id, caminho, mimetype='application/octet-stream'):
    from googleapiclient.http import MediaFileUpload
    media = MediaFileUpload(caminho, mimetype=mimetype, resumable=True)
    return ds.files().create(body={'name': os.path.basename(caminho), 'parents': [pasta_id]},
                             media_body=media, fields='id,name,size').execute()


def podar(ds, pasta_id, prefixo, manter):
    q = "'%s' in parents and trashed=false and name contains '%s'" % (pasta_id, prefixo)
    itens = ds.files().list(q=q, fields='files(id,name,createdTime)', orderBy='createdTime desc',
                            pageSize=200).execute().get('files', [])
    for it in itens[manter:]:
        try:
            ds.files().delete(fileId=it['id']).execute()
            log('podado no Drive: %s' % it['name'])
        except Exception as e:
            log('AVISO nao podou %s: %s' % (it['name'], e))


def subir_conferido(ds, pasta_id, enc_path):
    """Sobe e CONFERE o tamanho: upload truncado que ninguem percebe e pior que nao ter backup."""
    f = subir(ds, pasta_id, enc_path)
    if int(f.get('size') or 0) != os.path.getsize(enc_path):
        log('ERRO: tamanho no Drive (%s) diferente do local (%s)' % (f.get('size'), os.path.getsize(enc_path)))
        sys.exit(3)
    log('OK no Drive: %s (%d KB, conferido)' % (f['name'], os.path.getsize(enc_path) // 1024))
    return f


def segredos():
    """Arquivos de segredo que entram no cofre (nunca a propria senha do cofre)."""
    out = []
    for padrao in ('.env', '*.env', '*.json'):
        for p in glob.glob(os.path.join(CONFIG_DIR, padrao)):
            if os.path.isfile(p) and os.path.abspath(p) != os.path.abspath(PASS_FILE) and p not in out:
                out.append(p)
    return sorted(out)


def montar_tar(caminho_tar, tmp):
    """Segredos + copia consistente do SQLite (API de backup: nao copia arquivo pela metade)."""
    fresh = os.path.join(tmp, 'sistema_esc.db')
    s = sqlite3.connect('file:%s?mode=ro' % DB_SQLITE, uri=True)
    d = sqlite3.connect(fresh)
    s.backup(d)
    d.close()
    s.close()
    itens = segredos()
    with tarfile.open(caminho_tar, 'w:gz') as tar:
        for p in itens:
            tar.add(p, arcname='config/' + os.path.basename(p))
        tar.add(fresh, arcname='bancos/sistema_esc.db')
    return len(itens) + 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--simular', action='store_true', help='monta, cifra e confere em pasta temporaria; nao sobe')
    a = ap.parse_args()
    if not os.path.exists(DB_SQLITE):
        log('ERRO: banco nao existe em ' + DB_SQLITE)
        sys.exit(1)
    if not os.path.exists(PASS_FILE):
        log('ERRO: senha do cofre nao existe em %s (crie com: openssl rand -base64 48 > %s; chmod 600)'
            % (PASS_FILE, PASS_FILE))
        sys.exit(1)
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    with tempfile.TemporaryDirectory() as tmp:
        tar_path = os.path.join(tmp, 'cofre.tar.gz')
        enc_path = os.path.join(tmp, f'{PREFIXO}{ts}.tar.gz.enc')
        log('montando o pacote de segredos + banco...')
        n = montar_tar(tar_path, tmp)
        log(f'pacote ok: {n} arquivo(s), {os.path.getsize(tar_path) // 1024} KB; cifrando...')
        cifrar(tar_path, enc_path)
        volta = conferir_cifra(enc_path)
        if volta != n:
            log(f'ERRO: o pacote cifrado abre com {volta} arquivo(s), esperado {n}')
            sys.exit(2)
        log(f'cifrado e conferido ({os.path.getsize(enc_path) // 1024} KB, abre com {volta} arquivo(s))')
        if a.simular:
            log(f'[SIMULACAO] subiria {os.path.basename(enc_path)} para a pasta "{DRIVE_FOLDER_NOME}" '
                f'e manteria os ultimos {MANTER}. Nada saiu do servidor.')
            return
        ds = drive()
        pasta = achar_ou_criar_pasta(ds, DRIVE_FOLDER_NOME)
        subir_conferido(ds, pasta, enc_path)
        podar(ds, pasta, PREFIXO, MANTER)
    log('cofre concluido.')


if __name__ == '__main__':
    main()
