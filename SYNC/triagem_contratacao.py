# -*- coding: utf-8 -*-
"""TRIAGEM DO QUADRO CONTRATACAO: quem ja pode mudar de fase e quem esta a uma coisa de mudar.

Para CADA card do quadro Contratacao (id 20, colunas em SISTEMA/backend/app/whatsapp/funis.py)
diz o que esta pronto, o que falta e o veredito:
  ANDA SOZINHO   a automacao resolve na proxima rodada (ou ja resolveu e falta mover o card);
  FALTA 1 COISA  o que pedir e a quem;
  ESPERANDO      o cliente ainda nao mandou / nao assinou.

Fontes (todas so leitura): o banco do sistema, contratacao_state.json (documentos recebidos pelo
contratacao_watcher), cobranca_fila.json (contratos no ZapSign, cobranca_assinatura) e
cobranca_documentos_fila.json (documentos pos-assinatura, cobranca_documentos) e, sem --simular,
o status de cada documento no ZapSign.

NAO MOVE NADA e nao manda mensagem: so olha e lista.

USO:
  python SYNC/triagem_contratacao.py             le o ZapSign para saber quem assinou
  python SYNC/triagem_contratacao.py --simular   sem rede (assinatura aparece como "?")
"""
import argparse
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
BACKEND = os.path.join(RAIZ, 'SISTEMA', 'backend')
for _p in (os.path.join(RAIZ, 'INTEGRACOES'), BACKEND, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.getenv('ESC_CONFIG_ENV', os.path.join(RAIZ, 'config', '.env')))

from app.whatsapp import funis  # noqa: E402
from varredura_assinatura_muda import interno, nomes_internos  # noqa: E402

DB = os.getenv('SISTEMA_DB') or os.getenv('ESC_DB') or os.path.join(BACKEND, 'sistema_esc.db')
EST_CONTRATACAO = os.path.join(HERE, 'contratacao_state.json')
FILA_ASS = os.getenv('COBRANCA_FILA_ASSINATURA', os.path.join(HERE, 'cobranca_fila.json'))
FILA_DOCS = os.path.join(HERE, 'cobranca_documentos_fila.json')
QUADRO = funis.CONTRATACAO
COLS = funis.COLUNAS[QUADRO]
COL_PEDIDO, COL_FASE, COL_ZAPSIGN, COL_ASSINADO, COL_LIGACAO = COLS[:5]
DOCS_CONTRATO = ('cnh', 'comprovante_residencia')
ROTULO = {'cnh': 'documento com foto', 'comprovante_residencia': 'comprovante de endereco'}


def _json(path):
    try:
        return json.load(open(path, encoding='utf-8'))
    except Exception:
        return {}


def tel8(x):
    d = ''.join(ch for ch in str(x or '') if ch.isdigit())
    return d[-8:]


def assinou_tudo(tokens, consultar, internos):
    """True quando o CLIENTE assinou todos os documentos (assinatura do escritorio nao conta).
    None = nao sei (sem consulta, sem token ou erro)."""
    if not tokens or not consultar:
        return None
    import zapsign_integration as zs
    for t in tokens:
        tk = t.get('token') if isinstance(t, dict) else t
        try:
            j = zs.buscar_documento(tk)
        except Exception:
            return None
        if not j:
            return None
        for s in (j.get('signers') or []):
            if interno(s.get('name'), internos):
                continue
            if s.get('status') != 'signed':
                return False
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--simular', action='store_true', help='nao consulta o ZapSign')
    a = ap.parse_args(argv)
    consultar = not a.simular
    internos = nomes_internos()

    est = (_json(EST_CONTRATACAO).get('conversas')) or {}
    docs_por_tel, ass_por_tel = {}, {}
    for nome, c in ((_json(FILA_DOCS).get('clientes')) or {}).items():
        if not c.get('encerrado'):
            docs_por_tel[tel8(c.get('telefone'))] = (nome, c)
    for nome, c in ((_json(FILA_ASS).get('clientes')) or {}).items():
        ass_por_tel[tel8(c.get('telefone'))] = (nome, c)

    con = sqlite3.connect('file:%s?mode=ro' % DB, uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    cards = list(con.execute(
        "select v.id, coalesce(v.contato_nome,'') nome, v.contato_telefone tel, v.etapa, "
        " round(julianday('now') - julianday(replace(v.atualizado_em,'T',' '))) dias, "
        " coalesce(v.atendente_email,'') dono "
        "from wa_conversas v where v.pipeline_id=? and coalesce(v.etapa,'') != ? "
        "order by v.etapa, v.id", (QUADRO, funis.PERDIDO)))
    con.close()

    print('=' * 96)
    print('=== QUADRO %s (%s): %d card(s) fora de "%s"%s'
          % (QUADRO, funis.NOME[QUADRO], len(cards), funis.PERDIDO,
             '' if consultar else ' | SIMULACAO: ZapSign nao consultado'))
    print('=' * 96)
    conta = {}
    for r in cards:
        cid, t8, etapa = str(r['id']), tel8(r['tel']), r['etapa'] or ''
        print('\n#%-5s %-26s %-36s parado %sd%s' % (cid, r['nome'][:26], etapa[:36], int(r['dias'] or 0),
                                                   (' | dono: ' + r['dono']) if r['dono'] else ''))
        c = est.get(cid) or {}
        recebidos = set((c.get('docs') or {}).keys())
        nome_d, cd = docs_por_tel.get(t8, (None, {})) if t8 else (None, {})
        nome_a, ca = ass_por_tel.get(t8, (None, {})) if t8 else (None, {})
        veredito = ''
        if not t8:
            veredito = 'FALTA 1 COISA: o TELEFONE do cliente no card (sem ele nada sai)'
        elif etapa in (COL_PEDIDO, COL_LIGACAO):
            falta = [ROTULO[x] for x in DOCS_CONTRATO if x not in recebidos]
            if falta:
                veredito = 'ESPERANDO o cliente: %s' % ', '.join(falta)
                if etapa == COL_LIGACAO:
                    veredito += ' (ja passou para a ligacao da equipe)'
            else:
                veredito = 'ANDA SOZINHO: documentos na mao, o contrato sai na proxima rodada do watcher'
        elif etapa == COL_FASE:
            intake = c.get('intake')
            if nome_a:
                veredito = 'ANDA SOZINHO: contrato ja no ZapSign, falta mover para "%s"' % COL_ZAPSIGN
            elif intake and str(intake).startswith('erro'):
                veredito = 'FALTA 1 COISA: o intake falhou (%s). Rodar de novo ou montar a mao' % str(intake)[:60]
            else:
                veredito = 'ANDA SOZINHO: contrato em elaboracao (intake: %s)' % (intake or 'aguardando')
        elif etapa == COL_ZAPSIGN:
            ass = assinou_tudo(ca.get('tokens') or [], consultar, internos) if nome_a else None
            if not nome_a:
                veredito = 'FALTA 1 COISA: o card esta em "%s" mas nao ha contrato na fila de assinatura' % COL_ZAPSIGN
            elif ass is True:
                veredito = 'ANDA SOZINHO (ou precisa de empurrao): JA ASSINOU TUDO. Proxima fase: "%s"' % COL_ASSINADO
            elif ass is False:
                veredito = 'FALTA 1 COISA: a ASSINATURA do cliente (regua automatica em curso)'
            else:
                veredito = 'ESPERANDO: assinatura (status no ZapSign nao consultado)'
        elif etapa == COL_ASSINADO:
            pend = list(cd.get('checklist') or []) if nome_d else []
            if pend:
                veredito = 'ESPERANDO o cliente (documentos do processo): %s' % '; '.join(pend)[:150]
            else:
                veredito = 'ANDA SOZINHO: assinado; segue para a Producao quando os documentos estiverem completos'
        else:
            veredito = 'coluna fora do fluxo padrao ("%s"): conferir com a equipe' % etapa
        print('      na cobranca de documentos: %s | na de assinatura: %s'
              % (('sim, %d item(ns) pendente(s)' % len(cd.get('checklist') or [])) if nome_d else 'nao',
                 'sim' if nome_a else 'nao'))
        print('      ' + veredito)
        k = veredito.split(':')[0].split(' (')[0]
        conta[k] = conta.get(k, 0) + 1
    print('\nresumo: %s' % (', '.join('%s=%d' % kv for kv in sorted(conta.items())) or 'nenhum card'))


if __name__ == '__main__':
    main()
