# -*- coding: utf-8 -*-
"""DJEN / Comunica API (CNJ): leitura das publicacoes pela OAB, na base oficial. So leitura, publica e gratuita.

Endpoint: https://comunicaapi.pje.jus.br/api/v1/comunicacao   (Swagger: app.swaggerhub.com/apis-docs/cnj/pcp)
Filtros usados: numeroOab + ufOab, dataDisponibilizacaoInicio/Fim (AAAA-MM-DD), pagina, itensPorPagina (max 100).
Cada item traz: id, data_disponibilizacao, siglaTribunal, nomeOrgao, tipoComunicacao, tipoDocumento, nomeClasse,
numeroprocessocommascara, texto, link, destinatarios[] (nome, polo A/P), destinatarioadvogados[] (advogado.numero_oab).

PEGADINHA (validada): para a MESMA consulta a API alterna entre "sistema muito ocupado", sucesso com count 0
(falso-vazio) e os dados certos. Por isso a 1a pagina trata ocupado e vazio como retentaveis, com espera crescente.

OABs monitoradas: PRAZOS_OABS no config/.env ("numero/UF", separadas por virgula). Sem ela, usa
ADVOGADA_RESPONSAVEL_OAB ("MG 000.000" ou "000000/MG").

CLI (so leitura, nao grava nada):
    python SYNC/djen_comunica.py --dias 3
    python SYNC/djen_comunica.py --oab 123456 --uf MG --inicio 2026-11-01 --fim 2026-11-25
"""
import argparse
import os
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'INTEGRACOES'))

BASE_URL = 'https://comunicaapi.pje.jus.br/api/v1/comunicacao'
HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; Controladoria-Escritorio/1.0)', 'Accept': 'application/json'}
POR_PAGINA = 100
MAX_TENTATIVAS = 10


def _valor(nome):
    try:
        import escritorio_config as C
        return C.valor(nome)
    except Exception:
        return (os.getenv(nome) or '').strip()


def _par_oab(txt):
    """'238431/MG', 'MG 126.126', 'OAB/MG 238431' -> ('238431', 'MG')."""
    t = str(txt or '').upper()
    uf = re.search(r'\b([A-Z]{2})\b', re.sub(r'OAB', ' ', t))
    num = re.sub(r'\D', '', t)
    if num and uf:
        return num, uf.group(1)
    return None


def oabs_monitoradas():
    bruto = _valor('PRAZOS_OABS')
    itens = [x for x in bruto.split(',') if x.strip()] if bruto else [_valor('ADVOGADA_RESPONSAVEL_OAB')]
    out = []
    for x in itens:
        p = _par_oab(x)
        if p and p not in out:
            out.append(p)
    return out


def _requisitar(params, exigir_dados=False, sessao=None):
    get = (sessao or requests).get
    espera, tentativa = 2.0, 0
    while True:
        tentativa += 1
        motivo, dados = None, None
        try:
            r = get(BASE_URL, params=params, headers=HEADERS, timeout=60)
            r.raise_for_status()
            dados = r.json()
        except (requests.RequestException, ValueError) as e:
            motivo = 'rede/parse (%s)' % e.__class__.__name__
        else:
            if dados.get('status') == 'error' and 'ocupado' in str(dados.get('message', '')).lower():
                motivo = 'ocupado'
            elif exigir_dados and not (dados.get('items') or []):
                motivo = 'falso-vazio'
        if motivo is None:
            return dados
        if tentativa >= MAX_TENTATIVAS:
            if dados is not None and dados.get('status') != 'error':
                return dados       # vazio de verdade depois de todas as tentativas
            raise RuntimeError('API Comunica indisponivel apos %d tentativas (%s)' % (tentativa, motivo))
        time.sleep(espera)
        espera = min(espera * 1.6, 20)


def consultar(oab_numero, oab_uf, data_inicio, data_fim, sessao=None):
    """Todas as comunicacoes da OAB no periodo (paginado)."""
    base = {'numeroOab': str(oab_numero), 'ufOab': str(oab_uf).upper(),
            'dataDisponibilizacaoInicio': str(data_inicio), 'dataDisponibilizacaoFim': str(data_fim),
            'itensPorPagina': POR_PAGINA}
    itens, pagina, total = [], 1, None
    while True:
        dados = _requisitar(dict(base, pagina=pagina), exigir_dados=(pagina == 1), sessao=sessao)
        if total is None:
            total = int(dados.get('count') or 0)
        lote = dados.get('items') or []
        if not lote:
            break
        itens.extend(lote)
        if len(itens) >= total:
            break
        pagina += 1
        time.sleep(0.4)
    return itens


def capturar(dias=3, hoje=None, sessao=None):
    """Publicacoes dos ultimos `dias` dias (janela com folga: a idempotencia evita duplicar) de todas as OABs.
    Itens repetidos entre OABs saem pelo id da comunicacao."""
    hoje = hoje or date.today()
    inicio = hoje - timedelta(days=max(1, int(dias)) - 1)
    vistos, out = set(), []
    for num, uf in oabs_monitoradas():
        for it in consultar(num, uf, inicio.isoformat(), hoje.isoformat(), sessao=sessao):
            if it.get('id') in vistos:
                continue
            vistos.add(it.get('id'))
            out.append(it)
    return out


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    ap = argparse.ArgumentParser(description='Publicacoes do DJEN pela OAB (so leitura)')
    ap.add_argument('--oab')
    ap.add_argument('--uf')
    ap.add_argument('--dias', type=int, default=1)
    ap.add_argument('--inicio')
    ap.add_argument('--fim')
    a = ap.parse_args()
    if a.oab and a.uf:
        fim = a.fim or date.today().isoformat()
        ini = a.inicio or (date.fromisoformat(fim) - timedelta(days=a.dias - 1)).isoformat()
        itens = consultar(a.oab, a.uf, ini, fim)
    else:
        if not oabs_monitoradas():
            raise SystemExit('Configure PRAZOS_OABS (ex.: 000000/MG) no config/.env ou passe --oab/--uf.')
        itens = capturar(a.dias)
    print('%d comunicacao(oes)' % len(itens))
    for it in itens:
        print('[%s] %s | %s | %s | %s' % (it.get('data_disponibilizacao'), it.get('siglaTribunal'),
                                         it.get('numeroprocessocommascara') or it.get('numero_processo'),
                                         it.get('tipoDocumento'), it.get('nomeOrgao')))


if __name__ == '__main__':
    main()
