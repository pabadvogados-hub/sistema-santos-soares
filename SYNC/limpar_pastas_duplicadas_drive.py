# -*- coding: utf-8 -*-
"""Limpa pastas DUPLICADAS de um cliente na pasta-mae de clientes do Drive.

Quando o intake falha e e refeito, cada tentativa pode deixar uma pasta com o mesmo nome do
cliente. Com varias pastas de nome igual, o arquivador do WhatsApp se recusa a escolher, de
proposito (trava contra pôr documento de um cliente na pasta de outro), e o que o cliente manda cai
na pasta de documentos de leads.

O que este script faz, por pasta duplicada:
  1. confere que ela nao tem nada alem de arquivo solto e subpastas VAZIAS (pasta com subpasta
     cheia nao e tocada: isso e trabalho de gente);
  2. move o arquivo solto para a subpasta de versoes descartadas da pasta BOA, com o id da pasta
     antiga no nome, para ninguem confundir com a versao valida;
  3. manda a pasta para a LIXEIRA do Drive (reversivel), nunca apaga de verdade.

A pasta boa (--fica) e a que o cadastro e as notas do card apontam, e e a unica que fica.

Pasta-mae: --pasta-mae ou, sem ela, GOOGLE_PASTA_RECLAMANTE do config/.env (a pasta onde o intake
cria as pastas de cliente). Nenhum id fica escrito em codigo.

USO:
  python SYNC/limpar_pastas_duplicadas_drive.py --nome "NOME DO CLIENTE" --fica <id> --simular
        confere so os parametros, sem tocar no Drive
  python SYNC/limpar_pastas_duplicadas_drive.py --nome "NOME DO CLIENTE" --fica <id>
        le o Drive e mostra o que faria (nada e gravado)
  python SYNC/limpar_pastas_duplicadas_drive.py --nome "NOME DO CLIENTE" --fica <id> --aplicar
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
for _p in (os.path.join(RAIZ, 'INTEGRACOES'), os.path.join(RAIZ, 'SISTEMA', 'backend')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from dotenv import load_dotenv
    load_dotenv(os.getenv('ESC_CONFIG_ENV', os.path.join(RAIZ, 'config', '.env')))
except Exception:
    pass

SUB_VERSOES_PADRAO = 'VERSOES DESCARTADAS (NAO USAR)'
MIME_DIR = 'application/vnd.google-apps.folder'


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--nome', required=True, help='nome EXATO da pasta do cliente')
    ap.add_argument('--fica', required=True, help='id da pasta boa (a que fica)')
    ap.add_argument('--pasta-mae', default='', help='id da pasta-mae (padrao: GOOGLE_PASTA_RECLAMANTE)')
    ap.add_argument('--sub-versoes', default=os.getenv('DRIVE_SUBPASTA_VERSOES') or SUB_VERSOES_PADRAO,
                    help='subpasta da pasta boa que recebe os arquivos soltos das duplicadas')
    ap.add_argument('--criar-sub', action='store_true',
                    help='com --aplicar, cria a subpasta de versoes na pasta boa se ela nao existir')
    ap.add_argument('--aplicar', action='store_true')
    ap.add_argument('--simular', action='store_true', help='nao toca no Drive')
    a = ap.parse_args(argv)

    mae = (a.pasta_mae or os.getenv('GOOGLE_PASTA_RECLAMANTE') or '').strip()
    if not mae:
        sys.exit('pasta-mae vazia: passe --pasta-mae ou configure GOOGLE_PASTA_RECLAMANTE no config/.env')
    nome = a.nome.strip()

    if a.simular:
        print('SIMULACAO (Drive nao consultado)')
        print('procuraria pastas chamadas "%s" dentro da pasta-mae %s...' % (nome, mae[:6]))
        print('fica a pasta %s...; arquivos soltos das outras iriam para "%s" dentro dela'
              % (a.fica[:6], a.sub_versoes))
        print('pasta duplicada com subpasta CHEIA nao seria tocada; as demais iriam para a lixeira')
        return

    from google_integration import autenticar_google
    drive, _ = autenticar_google()

    def filhos(fid):
        return drive.files().list(q="'%s' in parents and trashed=false" % fid,
                                  fields='files(id,name,mimeType)', pageSize=200,
                                  supportsAllDrives=True, includeItemsFromAllDrives=True
                                  ).execute().get('files', [])

    q = ("'%s' in parents and mimeType='%s' and trashed=false and name='%s'"
         % (mae, MIME_DIR, nome.replace("'", "\\'")))
    pastas = drive.files().list(q=q, fields='files(id,name,createdTime)', pageSize=50,
                                supportsAllDrives=True, includeItemsFromAllDrives=True
                                ).execute().get('files', [])
    print('pastas com o nome "%s": %d' % (nome, len(pastas)))
    if len(pastas) < 2:
        print('nada a limpar.')
        return
    if a.fica not in {p['id'] for p in pastas}:
        sys.exit('ABORTADO: a pasta --fica nao e uma das pastas com esse nome nesta pasta-mae.')

    destino = next((f['id'] for f in filhos(a.fica)
                    if f['mimeType'] == MIME_DIR and f['name'] == a.sub_versoes), None)
    if not destino and a.aplicar and a.criar_sub:
        destino = drive.files().create(body={'name': a.sub_versoes, 'parents': [a.fica],
                                             'mimeType': MIME_DIR},
                                       fields='id', supportsAllDrives=True).execute()['id']
        print('subpasta "%s" criada na pasta boa' % a.sub_versoes)
    print('pasta que FICA: %s | subpasta de versoes: %s'
          % (a.fica[:14], (destino or 'NAO EXISTE')[:14]))
    if not destino:
        print('ABORTADO: nao achei a subpasta "%s" na pasta boa; nao movo arquivo para lugar '
              'incerto. Crie a subpasta ou rode com --aplicar --criar-sub.' % a.sub_versoes)
        sys.exit(1)

    for f in sorted(pastas, key=lambda x: x['createdTime']):
        if f['id'] == a.fica:
            continue
        print('\n--- duplicada %s (criada %s)' % (f['id'][:14], f['createdTime'][:16]))
        itens = filhos(f['id'])
        soltos = [i for i in itens if i['mimeType'] != MIME_DIR]
        subs = [i for i in itens if i['mimeType'] == MIME_DIR]
        cheias = []
        for s in subs:
            dentro = filhos(s['id'])
            if dentro:
                cheias.append((s['name'], len(dentro)))
        if cheias:
            print('   NAO TOCO: tem subpasta com conteudo: %s'
                  % ', '.join('%s (%d)' % c for c in cheias))
            continue
        print('   %d arquivo(s) solto(s): %s' % (len(soltos), ', '.join(i['name'] for i in soltos)))
        print('   %d subpasta(s) vazia(s): %s' % (len(subs), ', '.join(i['name'] for i in subs)))
        for i in soltos:
            novo = '[DUPLICATA %s] %s' % (f['id'][:8], i['name'])
            print('   movo "%s" -> "%s" na subpasta de versoes' % (i['name'], novo))
            if a.aplicar:
                drive.files().update(fileId=i['id'], addParents=destino, removeParents=f['id'],
                                     body={'name': novo}, supportsAllDrives=True,
                                     fields='id').execute()
        print('   mando a pasta para a lixeira (reversivel)')
        if a.aplicar:
            drive.files().update(fileId=f['id'], body={'trashed': True},
                                 supportsAllDrives=True, fields='id').execute()

    print('\n=== como ficou ===')
    pastas = drive.files().list(q=q, fields='files(id,name)', pageSize=50,
                                supportsAllDrives=True, includeItemsFromAllDrives=True
                                ).execute().get('files', [])
    print('pastas com esse nome agora: %d' % len(pastas))
    if a.aplicar:
        try:
            from app.whatsapp import drive_leads as dl
            r = dl.resolver_pasta_cliente(drive, nome)
            print('o arquivador acha a pasta do cliente agora? %s' % (r or 'NAO'))
        except Exception as e:
            print('(nao consegui conferir pelo arquivador: %s)' % str(e)[:80])
    else:
        print('(sem --aplicar: nada gravado)')


if __name__ == '__main__':
    main()
