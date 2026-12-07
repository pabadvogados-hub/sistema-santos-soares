# -*- coding: utf-8 -*-
"""Sobe um arquivo para uma pasta do Drive do escritorio, usando o OAuth configurado na VPS.

Se um arquivo de mesmo nome ja existir na pasta, ATUALIZA o conteudo dele em vez de criar outro,
para nao encher a pasta de copias e para o link que a equipe ja tem continuar valendo.

A pasta vem por id ou pelo NOME de uma variavel do config/.env (ex.: GOOGLE_PASTA_TRANSCRICOES):
nenhum id de pasta fica escrito em codigo.

USO:
  python SYNC/subir_para_drive.py --arquivo X.pdf --pasta <id ou VARIAVEL_DO_ENV> [--nome "Nome no Drive"]
  python SYNC/subir_para_drive.py ... --simular     # mostra o que faria, sem tocar no Drive
"""
import argparse
import mimetypes
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
for _p in (os.path.join(RAIZ, 'INTEGRACOES'), RAIZ):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from dotenv import load_dotenv
    load_dotenv(os.getenv('ESC_CONFIG_ENV', os.path.join(RAIZ, 'config', '.env')))
except Exception:
    pass


def resolver_pasta(valor):
    """Id da pasta: o proprio valor, ou o conteudo da variavel de ambiente com esse nome."""
    v = (valor or '').strip()
    if re.fullmatch(r'[A-Z][A-Z0-9_]+', v):
        try:
            import escritorio_config as CFG
            return CFG.valor(v)
        except Exception:
            return (os.getenv(v) or '').strip()
    return v


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--arquivo', required=True)
    ap.add_argument('--pasta', required=True, help='id da pasta ou nome da variavel do .env')
    ap.add_argument('--nome', default='')
    ap.add_argument('--simular', action='store_true', help='nao toca no Drive')
    a = ap.parse_args(argv)

    if not os.path.exists(a.arquivo):
        sys.exit(f'arquivo nao encontrado: {a.arquivo}')
    pasta = resolver_pasta(a.pasta)
    if not pasta:
        sys.exit(f'pasta vazia: "{a.pasta}" nao esta configurada no config/.env')

    nome = a.nome or os.path.basename(a.arquivo)
    tipo = mimetypes.guess_type(a.arquivo)[0] or 'application/octet-stream'

    if a.simular:
        print('SIMULACAO (nada enviado ao Drive)')
        print('arquivo:', a.arquivo, '(%d bytes)' % os.path.getsize(a.arquivo))
        print('pasta:', pasta[:6] + '...' if len(pasta) > 8 else pasta)
        print('nome:', nome)
        print('tipo:', tipo)
        print('regra: se ja existir "%s" na pasta, atualiza o conteudo; senao, cria.' % nome)
        return

    from google_integration import autenticar_google
    from googleapiclient.http import MediaFileUpload
    drive, _ = autenticar_google()

    seguro = nome.replace("'", "\\'")
    busca = f"name = '{seguro}' and '{pasta}' in parents and trashed = false"
    achados = drive.files().list(q=busca, fields='files(id, webViewLink)',
                                 supportsAllDrives=True,
                                 includeItemsFromAllDrives=True).execute().get('files', [])

    midia = MediaFileUpload(a.arquivo, mimetype=tipo, resumable=False)
    if achados:
        r = drive.files().update(fileId=achados[0]['id'], media_body=midia,
                                 fields='id, webViewLink',
                                 supportsAllDrives=True).execute()
        print('ATUALIZADO (o link antigo continua valendo)')
    else:
        r = drive.files().create(body={'name': nome, 'parents': [pasta]},
                                 media_body=midia, fields='id, webViewLink',
                                 supportsAllDrives=True).execute()
        print('CRIADO')
    print('nome:', nome)
    print('tipo:', tipo)
    print('link:', r.get('webViewLink', ''))


if __name__ == '__main__':
    main()
