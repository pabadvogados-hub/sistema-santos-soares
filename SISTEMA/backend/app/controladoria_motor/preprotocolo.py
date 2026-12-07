"""Pre-protocolo (contrato, item e): peca final em PDF + documentos separados e nomeados DOC01_Nome,
salvos numa pasta propria do caso no Google Drive, com tarefa criada no Infinitum. O protocolo e da advogada.

Entrada
  peca        .docx/.doc/.odt/.rtf (vira PDF) ou .pdf
  documentos  lista de {arquivo, nome?, paginas?}; 'paginas' ("1-3,5") separa um PDF unico em varios
              documentos. Sem nome, o nome vem do arquivo. A ORDEM da lista e a ordem DOC01, DOC02...
Saida local   <PREPROTOCOLO_DIR>/<CLIENTE>/<AAAA-MM-DD>_<Titulo>/PECA_<Titulo>.pdf, DOC01_<Nome>.pdf, ...
Drive         pasta do caso (id informado ou pasta do cliente em GOOGLE_PASTA_RECLAMANTE) ->
              subpasta PRE-PROTOCOLO_<AAAA-MM-DD>_<Titulo>; arquivo de mesmo nome e SUBSTITUIDO (nao duplica)
Infinitum     card no POP de pre-protocolo (ou no de prazos) + tarefa "PROTOCOLAR" com o prazo informado

Nomes: sem acento, sem caractere especial, palavras separadas por "_" (ex.: DOC03_Comprovante_de_residencia.pdf).
Conversao .docx -> PDF: LibreOffice (soffice) no servidor; sem ele, o proprio Google Drive converte
(sobe como Google Docs, exporta PDF e apaga o temporario).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from datetime import date
from pathlib import Path

EXT_TEXTO = {'.docx', '.doc', '.odt', '.rtf'}
EXT_IMAGEM = {'.jpg', '.jpeg', '.png', '.webp', '.tif', '.tiff', '.bmp'}
MIME_PDF = 'application/pdf'
MIME_PASTA = 'application/vnd.google-apps.folder'
MIME_GDOC = 'application/vnd.google-apps.document'


RAIZ = Path(__file__).resolve().parents[4]


def _integracoes():
    """INTEGRACOES/ no sys.path (google_integration, sistema_juridico, infinitum)."""
    import sys
    p = str(RAIZ / 'INTEGRACOES')
    if p not in sys.path:
        sys.path.insert(0, p)


class PreProtocoloErro(RuntimeError):
    pass


# ---------------------------------------------------------------- nomes
def limpar_nome(nome: str, limite: int = 80) -> str:
    """'Procuração "ad judicia" (assinada)' -> 'Procuracao_ad_judicia_assinada'."""
    s = unicodedata.normalize('NFKD', str(nome or '')).encode('ascii', 'ignore').decode()
    s = re.sub(r'\.(pdf|docx?|odt|rtf|jpe?g|png|webp|tiff?|bmp)$', '', s.strip(), flags=re.I)
    s = re.sub(r'^(DOC\d{1,3}|PECA)[_\-\s]+', '', s, flags=re.I)       # nao repete prefixo antigo
    s = re.sub(r'[^A-Za-z0-9]+', '_', s).strip('_')
    s = re.sub(r'_+', '_', s)[:limite].strip('_')
    return s or 'Documento'


def nome_doc(ordem: int, nome: str) -> str:
    return 'DOC%02d_%s.pdf' % (int(ordem), limpar_nome(nome))


def nome_peca(titulo: str) -> str:
    return 'PECA_%s.pdf' % limpar_nome(titulo)


def nome_pasta(titulo: str, dia=None) -> str:
    return 'PRE-PROTOCOLO_%s_%s' % ((dia or date.today()).isoformat(), limpar_nome(titulo, 50))


# ---------------------------------------------------------------- PDF
def _paginas(spec: str, total: int) -> list:
    """'1-3,5' -> [0,1,2,4] (base 0), validado contra o total."""
    out = []
    for parte in str(spec or '').replace(' ', '').split(','):
        if not parte:
            continue
        if '-' in parte:
            a, b = parte.split('-', 1)
            a, b = int(a), int(b or total)
        else:
            a = b = int(parte)
        if a < 1 or b > total or a > b:
            raise PreProtocoloErro('paginas "%s" fora do documento (1 a %d)' % (spec, total))
        out.extend(range(a - 1, b))
    if not out:
        raise PreProtocoloErro('paginas vazias: "%s"' % spec)
    return out


def _abrir_pdf(caminho):
    import fitz
    try:
        doc = fitz.open(str(caminho))
    except Exception as e:  # noqa: BLE001
        raise PreProtocoloErro('%s nao abriu como PDF (%s)' % (Path(caminho).name, e.__class__.__name__))
    if doc.page_count == 0:
        raise PreProtocoloErro('%s esta vazio' % Path(caminho).name)
    return doc


def imagem_para_pdf(origem, destino):
    import fitz
    img = fitz.open(str(origem))
    pdf = fitz.open('pdf', img.convert_to_pdf())
    pdf.save(str(destino), garbage=3, deflate=True)
    return Path(destino)


def soffice_para_pdf(origem, pasta_saida) -> Path | None:
    exe = shutil.which('soffice') or shutil.which('libreoffice')
    if not exe:
        return None
    subprocess.run([exe, '--headless', '--convert-to', 'pdf', '--outdir', str(pasta_saida), str(origem)],
                   capture_output=True, timeout=240)
    pdf = Path(pasta_saida) / (Path(origem).stem + '.pdf')
    return pdf if pdf.exists() else None


def drive_para_pdf(drive, origem, destino) -> Path:
    """Converte pelo Google Drive: sobe como Google Docs, exporta PDF, apaga o temporario."""
    from googleapiclient.http import MediaFileUpload
    tmp = drive.files().create(body={'name': '_tmp_preprotocolo_' + Path(origem).stem, 'mimeType': MIME_GDOC},
                               media_body=MediaFileUpload(str(origem), resumable=False), fields='id').execute()
    try:
        dados = drive.files().export(fileId=tmp['id'], mimeType=MIME_PDF).execute()
        Path(destino).write_bytes(dados)
    finally:
        try:
            drive.files().delete(fileId=tmp['id']).execute()
        except Exception:  # noqa: BLE001
            pass
    return Path(destino)


def para_pdf(origem, destino, drive=None, conversor=None) -> Path:
    """Qualquer entrada aceita -> PDF em `destino`."""
    origem, destino = Path(origem), Path(destino)
    ext = origem.suffix.lower()
    if not origem.exists():
        raise PreProtocoloErro('arquivo nao encontrado: %s' % origem.name)
    if ext == '.pdf':
        _abrir_pdf(origem).close()
        shutil.copyfile(origem, destino)
        return destino
    if ext in EXT_IMAGEM:
        return imagem_para_pdf(origem, destino)
    if ext in EXT_TEXTO:
        if conversor:
            return Path(conversor(origem, destino))
        with tempfile.TemporaryDirectory() as tmp:
            pdf = soffice_para_pdf(origem, tmp)
            if pdf:
                shutil.copyfile(pdf, destino)
                return destino
        if drive is not None and ext == '.docx':
            return drive_para_pdf(drive, origem, destino)
        raise PreProtocoloErro('sem conversor para %s: instale o LibreOffice (soffice) no servidor '
                               'ou envie a peca ja em PDF' % origem.name)
    raise PreProtocoloErro('formato nao aceito: %s (use PDF, DOCX ou imagem)' % origem.name)


def extrair_paginas(origem_pdf, spec, destino):
    import fitz
    src = _abrir_pdf(origem_pdf)
    novo = fitz.open()
    for i in _paginas(spec, src.page_count):
        novo.insert_pdf(src, from_page=i, to_page=i)
    novo.save(str(destino), garbage=3, deflate=True)
    return Path(destino)


# ---------------------------------------------------------------- montagem local
def montar(peca, documentos, saida_dir, titulo_peca='Peticao', drive=None, conversor=None) -> dict:
    """Gera os PDFs finais em `saida_dir`. Devolve o manifesto (o que virou o que)."""
    saida = Path(saida_dir)
    saida.mkdir(parents=True, exist_ok=True)
    for velho in list(saida.glob('DOC*.pdf')) + list(saida.glob('PECA_*.pdf')):
        velho.unlink()        # remontagem limpa: nao sobra DOC de versao anterior
    manifesto = {'pasta_local': str(saida), 'peca': None, 'documentos': [], 'avisos': []}
    if peca:
        destino = saida / nome_peca(titulo_peca)
        para_pdf(peca, destino, drive=drive, conversor=conversor)
        manifesto['peca'] = {'arquivo': destino.name, 'origem': Path(peca).name, 'caminho': str(destino)}
    else:
        manifesto['avisos'].append('Peca final nao enviada.')
    cache_pdf = {}
    with tempfile.TemporaryDirectory() as tmp:
        for ordem, d in enumerate(documentos or [], 1):
            d = d if isinstance(d, dict) else {'arquivo': d}
            orig = Path(d['arquivo'])
            nome = d.get('nome') or orig.stem
            destino = saida / nome_doc(ordem, nome)
            if d.get('paginas'):
                if str(orig) not in cache_pdf:
                    cache_pdf[str(orig)] = para_pdf(orig, Path(tmp) / ('src%d.pdf' % len(cache_pdf)), drive, conversor)
                extrair_paginas(cache_pdf[str(orig)], d['paginas'], destino)
            else:
                para_pdf(orig, destino, drive=drive, conversor=conversor)
            manifesto['documentos'].append({'ordem': ordem, 'nome': nome, 'arquivo': destino.name,
                                            'origem': orig.name, 'paginas': d.get('paginas'), 'caminho': str(destino)})
    nomes = [x['arquivo'] for x in manifesto['documentos']]
    if len(set(nomes)) != len(nomes):
        manifesto['avisos'].append('Ha documentos com o mesmo nome; conferir.')
    if not manifesto['documentos']:
        manifesto['avisos'].append('Nenhum documento separado.')
    return manifesto


# ---------------------------------------------------------------- Google Drive
def _esc(s):
    return str(s).replace('\\', '\\\\').replace("'", "\\'")


def garantir_pasta(drive, pai, nome) -> dict:
    achadas = drive.files().list(
        q="'%s' in parents and mimeType='%s' and trashed=false and name='%s'" % (pai, MIME_PASTA, _esc(nome)),
        fields='files(id, name, webViewLink)', pageSize=10).execute().get('files', [])
    if achadas:
        return achadas[0]
    return drive.files().create(body={'name': nome, 'mimeType': MIME_PASTA, 'parents': [pai]},
                                fields='id, name, webViewLink').execute()


def subir_arquivo(drive, pasta_id, caminho) -> dict:
    """Sobe ou SUBSTITUI (mesmo nome na mesma pasta) - idempotente."""
    from googleapiclient.http import MediaFileUpload
    nome = Path(caminho).name
    media = MediaFileUpload(str(caminho), mimetype=MIME_PDF, resumable=False)
    ja = drive.files().list(q="'%s' in parents and trashed=false and name='%s'" % (pasta_id, _esc(nome)),
                            fields='files(id)', pageSize=5).execute().get('files', [])
    if ja:
        r = drive.files().update(fileId=ja[0]['id'], media_body=media, fields='id, webViewLink').execute()
        r['substituido'] = True
        return r
    return drive.files().create(body={'name': nome, 'parents': [pasta_id]}, media_body=media,
                                fields='id, webViewLink').execute()


def pasta_do_caso(drive, cliente='', pasta_id='') -> str:
    """Pasta do caso: a informada, ou a do cliente dentro de GOOGLE_PASTA_RECLAMANTE (criada se faltar)."""
    if pasta_id:
        m = re.search(r'/folders/([A-Za-z0-9_-]+)', pasta_id)
        return m.group(1) if m else pasta_id.strip()
    if not cliente:
        raise PreProtocoloErro('informe a pasta do caso no Drive ou o nome do cliente')
    _integracoes()
    import google_integration as GI
    pid = GI.criar_pasta_cliente(drive, cliente)
    if not pid:
        raise PreProtocoloErro('nao achei/criei a pasta do cliente no Drive (GOOGLE_PASTA_RECLAMANTE?)')
    return pid


# ---------------------------------------------------------------- orquestracao
def executar(peca, documentos, cliente, titulo_peca, processo='', pasta_drive='', prazo=None,
             saida_base=None, enviar=False, drive=None, juridico=None, conversor=None, dia=None) -> dict:
    """Monta local; com enviar=True sobe para o Drive e cria a tarefa no Infinitum.
    `drive` e `juridico` sao injetaveis (testes); sem eles, usa o Google do escritorio e o adaptador do .env."""
    dia = dia or date.today()
    from .prazos_tribunal import env
    base = Path(saida_base or env('PREPROTOCOLO_DIR') or Path(env('ESC_PRODUCAO_DIR') or RAIZ / 'producao') / 'preprotocolo')
    saida = base / limpar_nome(cliente or 'SEM_CLIENTE', 60) / ('%s_%s' % (dia.isoformat(), limpar_nome(titulo_peca, 50)))
    if enviar and drive is None:
        drive = drive_do_escritorio()
    man = montar(peca, documentos, saida, titulo_peca, drive=drive, conversor=conversor)
    rel = {'manifesto': man, 'drive': None, 'infinitum': None, 'enviado': False}
    arquivos = ([man['peca']['caminho']] if man['peca'] else []) + [d['caminho'] for d in man['documentos']]
    subpasta = nome_pasta(titulo_peca, dia)
    linhas = ['PRE-PROTOCOLO - %s (%s)' % (titulo_peca, dia.strftime('%d/%m/%Y')),
              'Peca: %s' % (man['peca']['arquivo'] if man['peca'] else '(nao enviada)')]
    linhas += ['%s  <- %s%s' % (d['arquivo'], d['origem'], (' p. %s' % d['paginas']) if d['paginas'] else '')
               for d in man['documentos']]
    linhas.append('Conferir antes de protocolar. O protocolo e feito pela advogada.')
    rel['texto'] = '\n'.join(linhas)
    if not enviar:
        rel['drive'] = {'subpasta': subpasta, 'arquivos': [Path(a).name for a in arquivos], 'simulacao': True}
        return rel
    caso = pasta_do_caso(drive, cliente, pasta_drive)
    sub = garantir_pasta(drive, caso, subpasta)
    subidos = [dict(subir_arquivo(drive, sub['id'], a), nome=Path(a).name) for a in arquivos]
    link = sub.get('webViewLink') or 'https://drive.google.com/drive/folders/%s' % sub['id']
    rel['drive'] = {'pasta_caso': caso, 'subpasta_id': sub['id'], 'link': link, 'arquivos': subidos}
    if juridico is None:
        _integracoes()
        import sistema_juridico as SJ
        juridico = SJ.atual()
    rel['infinitum'] = juridico.criar_tarefa(
        processo or cliente, 'PROTOCOLAR', None, rel['texto'] + '\nPasta: %s' % link,
        (prazo or dia.isoformat()), quadro='preprotocolo',
        titulo='PROTOCOLAR | %s | %s' % (titulo_peca, processo or cliente),
        titulo_tarefa='Protocolar %s - %s' % (titulo_peca, processo or cliente),
        campos={'PROCESSO': processo or None, 'CLIENTE': cliente, 'ATO': 'PROTOCOLO: %s' % titulo_peca,
                'PASTA_DRIVE': link, 'LINK': link, 'STATUS': 'PRONTO PARA PROTOCOLO - CONFERENCIA',
                'VENCIMENTO_INTERNO': prazo or None},
        chave='preprot:%s:%s' % (limpar_nome(processo or cliente, 40), subpasta))
    rel['enviado'] = True
    return rel


def drive_do_escritorio():
    """Servico do Drive com o token do escritorio (config/token.json). Nunca abre navegador aqui."""
    _integracoes()
    import google_integration as GI
    token = Path(GI.__file__).resolve().parents[1] / 'config' / 'token.json'
    if not token.exists():
        raise PreProtocoloErro('Google Drive nao autorizado: falta config/token.json (rodar o OAuth uma vez)')
    drive, _docs = GI.autenticar_google()
    return drive
