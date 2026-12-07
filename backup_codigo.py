#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Backup diario do CODIGO, cifrado e fora da VPS.

O banco ja tem corrente propria (backup_db.sh as 3h; backup_cofre.py com os segredos). Faltava o
CODIGO: o que roda em /opt/escritorio (inclusive ajuste feito direto no servidor e ainda nao
levado ao GitHub). Aqui cada repositorio git da lista vira um `git bundle --all` (historico
inteiro, restauravel com `git clone ARQ.bundle`), e cada pasta extra (ex.: copia da memoria/
regras dos agentes, prompts) entra como esta. Tudo num tar.gz cifrado com a MESMA senha do cofre
e enviado para a pasta do cofre no Drive. Guarda N no Drive e 3 na VPS.

Uso:
    python backup_codigo.py --simular   monta, cifra e confere em pasta temporaria; nao sobe
    python backup_codigo.py             monta, cifra, guarda local e sobe ao Drive

Restaurar:
    openssl enc -d -aes-256-cbc -pbkdf2 -in ARQ.enc -out codigo.tar.gz -pass file:/caminho/.cofre_pass
    tar xzf codigo.tar.gz && git clone git/sistema.bundle sistema

Variaveis (alem das do backup_cofre.py; ver docs/ENV_grupo_d.md):
    BACKUP_CODIGO_REPOS   repositorios git, separados por virgula (padrao: ESC_DIR)
    BACKUP_CODIGO_EXTRAS  pastas que entram como estao, separadas por virgula (padrao: nenhuma)
    BACKUP_CODIGO_LOCAL   pasta local dos pacotes (padrao: ESC_DIR/backups/codigo)
    BACKUP_CODIGO_MIN_KB  abaixo disso o pacote veio oco e o script falha alto (padrao 200)
"""
import argparse
import datetime
import glob
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backup_cofre as cofre                       # noqa: E402  (cifrar, drive, pasta, subir, podar)

PREFIXO = 'codigo_esc_'
MANTER_LOCAL = 3
IGNORAR = {'node_modules', '.git', '__pycache__', 'venv', '.venv', 'uploads', 'backups', 'media'}


def _lista(nome, padrao=''):
    return [x.strip() for x in cofre.cfg(nome, padrao).split(',') if x.strip()]


REPOS = _lista('BACKUP_CODIGO_REPOS', cofre.RAIZ)
EXTRAS = _lista('BACKUP_CODIGO_EXTRAS')
LOCAL_DIR = cofre.cfg('BACKUP_CODIGO_LOCAL', os.path.join(cofre.RAIZ, 'backups', 'codigo'))
try:
    MIN_KB = int(cofre.cfg('BACKUP_CODIGO_MIN_KB', '200'))
except ValueError:
    MIN_KB = 200
log = cofre.log


def _filtro(ti):
    """Pasta extra entra sem lixo e SEM segredo (segredo vai no cofre, nao aqui)."""
    partes = ti.name.replace('\\', '/').split('/')
    if any(p in IGNORAR for p in partes):
        return None
    base = partes[-1]
    if base == '.env' or base.endswith('.env') or base.endswith(('.db', '.db-wal', '.db-shm', '.sql', '.sql.gz')):
        return None
    if base in ('token.json', 'credentials.json', 'oauth_credentials.json', '.cofre_pass'):
        return None
    return ti


def bundle(repo, destino):
    r = subprocess.run(['git', '-C', repo, 'bundle', 'create', destino, '--all'], capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(destino):
        raise RuntimeError('bundle falhou em %s: %s' % (repo, (r.stderr or '').strip()[:200]))
    return os.path.getsize(destino) // 1024


def _nome(caminho):
    n = os.path.basename(os.path.normpath(caminho)) or 'raiz'
    return 'sistema' if os.path.abspath(caminho) == os.path.abspath(cofre.RAIZ) else n


def montar(tar_path, tmp):
    partes = []
    with tarfile.open(tar_path, 'w:gz') as tar:
        for repo in REPOS:
            if not os.path.isdir(os.path.join(repo, '.git')) and not os.path.isfile(os.path.join(repo, 'HEAD')):
                log('AVISO: %s nao e repositorio git (pulado)' % repo)
                continue
            try:
                b = os.path.join(tmp, _nome(repo) + '.bundle')
                kb = bundle(repo, b)
                tar.add(b, arcname='git/%s.bundle' % _nome(repo))
                partes.append('%s(%d KB)' % (_nome(repo), kb))
            except Exception as e:
                log('AVISO: %s' % e)
        for pasta in EXTRAS:
            if os.path.isdir(pasta):
                tar.add(pasta, arcname='extras/' + _nome(pasta), filter=_filtro)
                partes.append('extra:' + _nome(pasta))
            else:
                log('AVISO: pasta extra %s nao existe (pulada)' % pasta)
    return partes


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--simular', action='store_true', help='monta, cifra e confere em pasta temporaria; nao sobe')
    a = ap.parse_args()
    if not os.path.exists(cofre.PASS_FILE):
        log('ERRO: senha do cofre nao existe em ' + cofre.PASS_FILE)
        sys.exit(1)
    if not shutil.which('git'):
        log('ERRO: git nao encontrado no PATH')
        sys.exit(1)
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    with tempfile.TemporaryDirectory() as tmp:
        tar_path = os.path.join(tmp, 'codigo.tar.gz')
        partes = montar(tar_path, tmp)
        kb = os.path.getsize(tar_path) // 1024
        log('pacote: %s | %d KB' % (', '.join(partes) or 'vazio', kb))
        if kb < MIN_KB:
            log('ERRO: pacote pequeno demais (%d KB < %d KB): nao vou guardar backup oco' % (kb, MIN_KB))
            sys.exit(2)
        destino_dir = tmp if a.simular else LOCAL_DIR
        os.makedirs(destino_dir, mode=0o700, exist_ok=True)
        enc = os.path.join(destino_dir, '%s%s.tar.gz.enc' % (PREFIXO, ts))
        cofre.cifrar(tar_path, enc)
        cofre.conferir_cifra(enc)
        log('cifrado e conferido: %s (%d KB)' % (os.path.basename(enc), os.path.getsize(enc) // 1024))
        if a.simular:
            log('[SIMULACAO] guardaria em %s e subiria para "%s" (mantendo %d). Nada saiu do servidor.'
                % (LOCAL_DIR, cofre.DRIVE_FOLDER_NOME, cofre.MANTER))
            return
        ds = cofre.drive()
        pasta = cofre.achar_ou_criar_pasta(ds, cofre.DRIVE_FOLDER_NOME)
        cofre.subir_conferido(ds, pasta, enc)
        cofre.podar(ds, pasta, PREFIXO, cofre.MANTER)
    for velho in sorted(glob.glob(os.path.join(LOCAL_DIR, PREFIXO + '*.enc')))[:-MANTER_LOCAL]:
        os.remove(velho)
    log('backup de codigo concluido.')


if __name__ == '__main__':
    main()
