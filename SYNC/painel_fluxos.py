# -*- coding: utf-8 -*-
"""PAINEL DOS FLUXOS AUTOMATICOS do escritorio (so leitura, nao envia nada).

Mostra quem esta em cada fluxo automatico e em que ponto:
  - cobranca de ASSINATURA      (fila da cobranca_assinatura.py: cobranca_fila.json)
  - cobranca de DOCUMENTOS      (fila da cobranca_documentos.py: cobranca_documentos_fila.json)
  - DISTRIBUICAO de leads       (rodizio do roteamento_vendedoras.py; vendedores do .env)
  - VARREDURA de assinados      (sync_assinados.py: sync_assinados_log.json)

Le so os arquivos de estado que os proprios robos gravam ao lado deles em SYNC/.
O relatorio_diario.py usa coletar() daqui.

Uso:
    python SYNC/painel_fluxos.py
    python SYNC/painel_fluxos.py --dados    # imprime os dados em JSON (para painel/tela)
"""
import json
import os
import sys
from datetime import date, datetime

import qualidade_base as QB

HERE = QB.HERE
F_ASSIN = os.path.join(HERE, 'cobranca_fila.json')
F_DOCS = os.path.join(HERE, 'cobranca_documentos_fila.json')
F_DIST = os.path.join(HERE, 'roteamento_vendedoras_state.json')
F_SYNC = os.path.join(HERE, 'sync_assinados_log.json')


def _dias(desde):
    try:
        return (date.today() - date.fromisoformat(str(desde)[:10])).days
    except Exception:
        return None


def _vendedores():
    """Ordem do rodizio = ordem de VENDEDORES no .env (a mesma do roteamento_vendedoras)."""
    try:
        import roteamento_vendedoras as ROTA
        return list(ROTA.VENDEDORAS)
    except Exception:
        return []


def coletar():
    assin = QB.ler_json(F_ASSIN, {}).get('clientes', {}) or {}
    docs = QB.ler_json(F_DOCS, {}).get('clientes', {}) or {}
    dist = QB.ler_json(F_DIST, {}) or {}

    fluxo_assin = []
    for nome, c in assin.items():
        if c.get('encerrado'):
            estado = 'assinou / encerrado'
        else:
            d = _dias(c.get('data_envio'))
            estado = 'aguardando assinatura (D+%d)' % d if d is not None else 'aguardando assinatura'
        fluxo_assin.append({'nome': nome, 'telefone': c.get('telefone', ''), 'estado': estado,
                            'encerrado': bool(c.get('encerrado')),
                            'toques': len(c.get('dias_enviados') or []), 'ultimo': c.get('ultimo_envio')})

    fluxo_docs = []
    for nome, c in docs.items():
        if c.get('encerrado'):
            estado = 'documentos recebidos / encerrado'
        else:
            estado = 'aguardando documentos (toque %s)' % (c.get('toques') or 0)
        fluxo_docs.append({'nome': nome, 'telefone': c.get('telefone', ''), 'estado': estado,
                           'encerrado': bool(c.get('encerrado')),
                           'toques': c.get('toques') or 0, 'ultimo': c.get('ultimo_envio')})

    vend = _vendedores()
    ultimo = dist.get('ultimo')
    if vend:
        proximo = vend[(vend.index(ultimo) + 1) % len(vend)] if ultimo in vend else vend[0]
    else:
        proximo = '(nenhum vendedor em VENDEDORES no .env)'
    historico = dist.get('historico') or []

    varredura = {'quando': None, 'baixados': 0}
    if os.path.exists(F_SYNC):
        varredura['baixados'] = len(QB.ler_json(F_SYNC, {}).get('sincronizados') or [])
        varredura['quando'] = datetime.fromtimestamp(os.path.getmtime(F_SYNC)).strftime('%d/%m/%Y %H:%M')

    return {'assinatura': fluxo_assin, 'documentos': fluxo_docs,
            'distribuicao': {'proximo': proximo, 'historico': historico, 'total': len(historico),
                             'vendedores': vend},
            'varredura': varredura}


def imprimir(dados):
    print('=' * 60)
    print('PAINEL DOS FLUXOS AUTOMATICOS - %s' % date.today().strftime('%d/%m/%Y'))
    print('=' * 60)

    print('\nCOBRANCA DE ASSINATURA')
    if not dados['assinatura']:
        print('   (ninguem)')
    for x in dados['assinatura']:
        print('   - %-35s %s | toques: %s' % (x['nome'][:35], x['estado'], x['toques']))

    print('\nCOBRANCA DE DOCUMENTOS')
    if not dados['documentos']:
        print('   (ninguem)')
    for x in dados['documentos']:
        print('   - %-35s %s' % (x['nome'][:35], x['estado']))

    print('\nDISTRIBUICAO DE LEADS')
    d = dados['distribuicao']
    print('   Proximo a receber: %s | total distribuido: %s' % (d['proximo'], d['total']))
    for h in d['historico'][-8:]:
        print('     - %s -> %s' % (h.get('em', ''), h.get('para', '')))

    print('\nVARREDURA DE ASSINADOS (ZapSign -> Drive)')
    v = dados['varredura']
    if v.get('quando'):
        print('   Ultima varredura: %s | assinados baixados: %s' % (v['quando'], v['baixados']))
    else:
        print('   (ainda nao rodou / nada baixado)')


if __name__ == '__main__':
    dados = coletar()
    if '--dados' in sys.argv:
        print(json.dumps(dados, ensure_ascii=False, indent=2))
    else:
        imprimir(dados)
