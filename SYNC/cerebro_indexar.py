#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Indexa o CEREBRO dos agentes do escritorio (teses, POPs, regras de pecas, modelos, procedimentos).

Monta CEREBRO_DIR/cerebro.db, com busca por texto (FTS5, sem acento), que os agentes
(app/routers/agentes.py, SYNC/pecas_agente.py) leem em modo so leitura. Cada documento vira
trechos de ate ~2.500 caracteres cortados nos titulos (#, ##, ###), para o agente receber so a
parte que interessa.

Fontes, todas opcionais e somadas:
  1. CEREBRO_DIR/cerebro_agentes.json   {"gerado_em": "...", "documentos": [{caminho, titulo, area, texto}]}
  2. CEREBRO_DIR/extras/*.json          mesmo formato (sobrevivem a cada nova montagem do item 1)
  3. CEREBRO_DIR/documentos/<area>/**/*.md|*.txt
     o jeito simples: a equipe salva o POP/tese em Markdown na pasta da area
     (ex.: documentos/familia_sucessoes/inventario_extrajudicial.md). Titulo = primeiro "# " do
     arquivo (ou o nome do arquivo); area = nome da primeira subpasta.

Banco separado do sistema_esc.db de proposito: e reconstruido inteiro a cada rodada (troca
atomica, quem esta lendo nao ve banco pela metade).

Uso:
    python cerebro_indexar.py --simular   monta num arquivo temporario, mostra a contagem e NAO troca o banco
    python cerebro_indexar.py             monta e troca

Variaveis: CEREBRO_DIR (padrao ESC_DIR/cerebro).
"""
import argparse
import glob
import json
import os
import re
import sqlite3
import sys
import tempfile
import time

RAIZ = os.path.abspath(os.getenv('ESC_DIR') or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PASTA = os.getenv('CEREBRO_DIR') or os.path.join(RAIZ, 'cerebro')
ENTRADA = os.path.join(PASTA, 'cerebro_agentes.json')
EXTRAS = os.path.join(PASTA, 'extras')
DOCS = os.path.join(PASTA, 'documentos')
DESTINO = os.path.join(PASTA, 'cerebro.db')
TAM = 2500


def trechos(texto):
    """Corta nos titulos e, se ainda ficar grande, em paragrafos."""
    partes, atual, secao = [], [], ''
    for linha in texto.splitlines():
        m = re.match(r'^(#{1,3})\s+(.+)$', linha)
        if m and atual:
            partes.append((secao, '\n'.join(atual).strip()))
            atual = []
        if m:
            secao = m.group(2).strip()
        atual.append(linha)
    if atual:
        partes.append((secao, '\n'.join(atual).strip()))
    out = []
    for secao, bloco in partes:
        while len(bloco) > TAM:
            corte = bloco.rfind('\n\n', 0, TAM)
            corte = corte if corte > TAM // 3 else TAM
            out.append((secao, bloco[:corte].strip()))
            bloco = bloco[corte:].strip()
        if len(bloco) > 40:
            out.append((secao, bloco))
    return out


def docs_da_pasta():
    out = []
    for arq in sorted(glob.glob(os.path.join(DOCS, '**', '*.*'), recursive=True)):
        if not arq.lower().endswith(('.md', '.txt')):
            continue
        rel = os.path.relpath(arq, DOCS).replace('\\', '/')
        area = rel.split('/')[0] if '/' in rel else 'geral'
        try:
            texto = open(arq, encoding='utf-8').read()
        except UnicodeDecodeError:
            texto = open(arq, encoding='latin-1').read()
        m = re.search(r'^#\s+(.+)$', texto, re.M)
        titulo = m.group(1).strip() if m else os.path.splitext(os.path.basename(arq))[0].replace('_', ' ')
        out.append({'caminho': 'documentos/' + rel, 'titulo': titulo, 'area': area, 'texto': texto})
    return out


def juntar_fontes():
    dados = {'gerado_em': None, 'documentos': []}
    if os.path.exists(ENTRADA):
        base = json.load(open(ENTRADA, encoding='utf-8'))
        dados['gerado_em'] = base.get('gerado_em')
        dados['documentos'] += base.get('documentos', [])
    for extra in sorted(glob.glob(os.path.join(EXTRAS, '*.json'))):
        dados['documentos'] += json.load(open(extra, encoding='utf-8')).get('documentos', [])
    dados['documentos'] += docs_da_pasta()
    return dados


def montar(dados, arquivo):
    if os.path.exists(arquivo):
        os.remove(arquivo)
    c = sqlite3.connect(arquivo)
    c.execute("CREATE VIRTUAL TABLE trechos USING fts5(titulo, secao, area UNINDEXED, caminho UNINDEXED, texto, "
              "tokenize = 'unicode61 remove_diacritics 2')")
    c.execute("CREATE TABLE documentos (caminho TEXT PRIMARY KEY, titulo TEXT, area TEXT, texto TEXT)")
    c.execute("CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT)")
    n = 0
    for d in dados['documentos']:
        c.execute('INSERT OR REPLACE INTO documentos VALUES (?,?,?,?)', (d['caminho'], d['titulo'], d['area'], d['texto']))
        for secao, t in trechos(d['texto']):
            c.execute('INSERT INTO trechos (titulo, secao, area, caminho, texto) VALUES (?,?,?,?,?)',
                      (d['titulo'], secao, d['area'], d['caminho'], t))
            n += 1
    c.execute("INSERT INTO meta VALUES ('gerado_em', ?), ('indexado_em', ?), ('documentos', ?), ('trechos', ?)",
              (dados.get('gerado_em') or '', time.strftime('%Y-%m-%d %H:%M:%S'), str(len(dados['documentos'])), str(n)))
    c.commit()
    c.close()
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--simular', action='store_true', help='monta em arquivo temporario e nao troca o banco')
    a = ap.parse_args()
    dados = juntar_fontes()
    if not dados['documentos']:
        print('nenhum documento em %s (cerebro_agentes.json, extras/ ou documentos/): nada a indexar' % PASTA)
        return
    if a.simular:
        with tempfile.TemporaryDirectory() as tmp:
            arq = os.path.join(tmp, 'cerebro.db')
            n = montar(dados, arq)
            c = sqlite3.connect(arq)
            areas = c.execute('SELECT area, COUNT(*) FROM documentos GROUP BY area ORDER BY 2 DESC').fetchall()
            c.close()
        print('[SIMULACAO] %d documentos, %d trechos; areas: %s. %s NAO foi trocado.'
              % (len(dados['documentos']), n, ', '.join('%s=%d' % x for x in areas), DESTINO))
        return
    os.makedirs(PASTA, exist_ok=True)
    tmp = DESTINO + '.novo'
    n = montar(dados, tmp)
    try:
        os.chmod(tmp, 0o644)
    except OSError:
        pass
    os.replace(tmp, DESTINO)
    print('cerebro indexado: %d documentos, %d trechos -> %s' % (len(dados['documentos']), n, DESTINO))


if __name__ == '__main__':
    sys.exit(main())
