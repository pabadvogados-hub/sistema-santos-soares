#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Backup diario dos DOCUMENTOS DO RH, cifrado e fora da VPS.

Os arquivos que a equipe sobe no modulo de RH (RG, CPF, CTPS, ASO, contrato de trabalho) ficam em
RH_ARQUIVOS_DIR (padrao /var/lib/esc_rh, a mesma pasta que app/routers/rh.py usa), fora do
repositorio e do site. Por isso NAO entram no backup do banco, no do codigo nem no git: sem isto,
perder a VPS era perder os documentos.

Documento pessoal nao sai daqui aberto: o pacote e cifrado com a MESMA senha do cofre
(COFRE_PASS_FILE) e sobe para a pasta do cofre no Drive. Guarda N no Drive e 3 na VPS, cifrados.

Uso:
    python backup_rh.py --simular   monta, cifra e confere em pasta temporaria; nao sobe
    python backup_rh.py             monta, cifra, guarda local e sobe ao Drive

Restaurar:
    openssl enc -d -aes-256-cbc -pbkdf2 -in ARQ.enc -out rh.tar.gz -pass file:/caminho/.cofre_pass
    tar xzf rh.tar.gz -C /var/lib    (depois: chown -R escsistema:escsistema /var/lib/esc_rh)

Variaveis: RH_ARQUIVOS_DIR, BACKUP_RH_LOCAL (padrao ESC_DIR/backups/rh) + as do backup_cofre.py.
"""
import argparse
import datetime
import glob
import os
import sys
import tarfile
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backup_cofre as cofre                       # noqa: E402

ORIGEM = cofre.cfg('RH_ARQUIVOS_DIR', '/var/lib/esc_rh')
LOCAL_DIR = cofre.cfg('BACKUP_RH_LOCAL', os.path.join(cofre.RAIZ, 'backups', 'rh'))
PREFIXO = 'rh_docs_'
MANTER_LOCAL = 3
log = cofre.log


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--simular', action='store_true', help='monta, cifra e confere em pasta temporaria; nao sobe')
    a = ap.parse_args()
    if not os.path.exists(cofre.PASS_FILE):
        log('ERRO: senha do cofre nao existe em ' + cofre.PASS_FILE)
        sys.exit(1)
    arquivos = [os.path.join(r, f) for r, _, fs in os.walk(ORIGEM) for f in fs]
    if not arquivos:
        log('nada em %s: sem backup hoje' % ORIGEM)
        return
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    with tempfile.TemporaryDirectory() as tmp:
        tar_path = os.path.join(tmp, 'rh.tar.gz')
        with tarfile.open(tar_path, 'w:gz') as tar:
            tar.add(ORIGEM, arcname=os.path.basename(os.path.normpath(ORIGEM)) or 'esc_rh')
        with tarfile.open(tar_path) as tar:
            dentro = sum(1 for m in tar.getmembers() if m.isfile())
        if dentro != len(arquivos):
            log('ERRO: o pacote tem %d arquivos e a pasta %d' % (dentro, len(arquivos)))
            sys.exit(2)
        destino_dir = tmp if a.simular else LOCAL_DIR
        os.makedirs(destino_dir, mode=0o700, exist_ok=True)
        try:
            os.chmod(destino_dir, 0o700)
        except OSError:
            pass
        enc = os.path.join(destino_dir, '%s%s.tar.gz.enc' % (PREFIXO, ts))
        cofre.cifrar(tar_path, enc)
        try:
            os.chmod(enc, 0o600)
        except OSError:
            pass
        volta = cofre.conferir_cifra(enc)
        if volta != dentro:
            log('ERRO: o pacote cifrado abre com %d arquivo(s), esperado %d' % (volta, dentro))
            sys.exit(2)
        log('cifrado e conferido: %d arquivo(s), %d KB' % (dentro, os.path.getsize(enc) // 1024))
        if a.simular:
            log('[SIMULACAO] guardaria em %s e subiria para "%s". Nada saiu do servidor.'
                % (LOCAL_DIR, cofre.DRIVE_FOLDER_NOME))
            return
        ds = cofre.drive()
        pasta = cofre.achar_ou_criar_pasta(ds, cofre.DRIVE_FOLDER_NOME)
        cofre.subir_conferido(ds, pasta, enc)
        cofre.podar(ds, pasta, PREFIXO, cofre.MANTER)
    for velho in sorted(glob.glob(os.path.join(LOCAL_DIR, PREFIXO + '*.enc')))[:-MANTER_LOCAL]:
        os.remove(velho)
    log('backup do RH concluido.')


if __name__ == '__main__':
    main()
