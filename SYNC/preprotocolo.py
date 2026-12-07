# -*- coding: utf-8 -*-
"""PRE-PROTOCOLO (contrato, item e): peca final em PDF + documentos DOC01_Nome na pasta do caso no Drive
+ tarefa "PROTOCOLAR" no Infinitum. O protocolo continua com a advogada. Logica em
SISTEMA/backend/app/controladoria_motor/preprotocolo.py (a tela usa POST /api/controladoria/preprotocolo).

USO
  # simula (so monta os PDFs na pasta local e mostra os nomes)
  python SYNC/preprotocolo.py --cliente "NOME DO CLIENTE" --titulo "Peticao inicial" \
         --peca peca.docx --docs pasta_com_documentos/
  # de verdade: sobe para o Drive e cria a tarefa no Infinitum
  python SYNC/preprotocolo.py ... --processo 0000000-00.0000.0.00.0000 --prazo 2026-12-10 --enviar
  # um PDF com tudo dentro, separado por paginas (manifesto JSON: [{"arquivo","nome","paginas"}])
  python SYNC/preprotocolo.py --cliente "X" --titulo "Contestacao" --peca c.pdf --manifesto docs.json --enviar

--docs aceita uma pasta (ordem alfabetica dos arquivos; nome = nome do arquivo) ou arquivos separados por virgula.
--pasta-drive: id ou link da pasta do caso; sem ela, usa a pasta do cliente em GOOGLE_PASTA_RECLAMANTE.
"""
import argparse
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
for p in (RAIZ / 'INTEGRACOES', RAIZ / 'SISTEMA' / 'backend'):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import escritorio_config as CFG  # noqa: E402


def _docs(arg):
    if not arg:
        return []
    p = Path(arg)
    if p.is_dir():
        return [{'arquivo': str(x)} for x in sorted(p.iterdir()) if x.is_file() and not x.name.startswith('.')]
    return [{'arquivo': x.strip()} for x in arg.split(',') if x.strip()]


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    for k, v in CFG._arquivo().items():
        os.environ.setdefault(k, v)
    from app.controladoria_motor import preprotocolo as PP  # noqa: E402

    ap = argparse.ArgumentParser(description='Pre-protocolo: PDFs nomeados no Drive + tarefa no Infinitum')
    ap.add_argument('--cliente', required=True)
    ap.add_argument('--titulo', required=True, help='titulo da peca (ex.: "Peticao inicial")')
    ap.add_argument('--peca', help='peca final (.docx ou .pdf)')
    ap.add_argument('--docs', help='pasta ou arquivos separados por virgula')
    ap.add_argument('--manifesto', help='JSON [{"arquivo","nome","paginas"}] (substitui --docs)')
    ap.add_argument('--processo', default='')
    ap.add_argument('--prazo', help='AAAA-MM-DD da tarefa de protocolo no Infinitum')
    ap.add_argument('--pasta-drive', default='')
    ap.add_argument('--enviar', action='store_true')
    a = ap.parse_args()
    docs = json.loads(Path(a.manifesto).read_text(encoding='utf-8')) if a.manifesto else _docs(a.docs)
    rel = PP.executar(a.peca, docs, a.cliente, a.titulo, processo=a.processo, pasta_drive=a.pasta_drive,
                      prazo=a.prazo, enviar=a.enviar)
    print(rel['texto'])
    print('\nPasta local:', rel['manifesto']['pasta_local'])
    for av in rel['manifesto']['avisos']:
        print('Aviso:', av)
    if a.enviar:
        print('Drive:', rel['drive']['link'])
        inf = rel['infinitum'] or {}
        print('Infinitum:', 'ok' if inf.get('ok') else 'FALHOU (%s)' % inf.get('motivo'))
    else:
        print('\nSIMULACAO: nada foi para o Drive nem para o Infinitum (use --enviar).')


if __name__ == '__main__':
    main()
