# -*- coding: utf-8 -*-
"""VARREDURA DA ASSINATURA MUDA: documento no ZapSign que nunca teve como avisar o cliente.

Documento criado SEM TELEFONE e SEM E-MAIL no signatario nunca dispara aviso: fica parado em
"new" desde a criacao, enquanto o cliente diz que "nao chegou nada". Esta varredura pergunta, para
cada documento pendente da fila de assinatura (cobranca_fila.json, mantida pelo
cobranca_assinatura.py):

   * o cliente tem como ser avisado (telefone ou e-mail no signatario)?
   * quantas vezes ele abriu sem concluir (3 ou mais e pedido de socorro)?

NAO muda nada: so lista (leitura no ZapSign). O conserto e caso a caso, com o aval da advogada
responsavel; o vigia_assinatura.py e quem aplica o plano B.

Assinantes do escritorio (nao contam como cliente): ZAPSIGN_ADVOGADA_NOME e
ZAPSIGN_NOMES_INTERNOS (nomes COMPLETOS, lista por virgula).

USO:
  python SYNC/varredura_assinatura_muda.py             le o ZapSign e lista (nao grava nada)
  python SYNC/varredura_assinatura_muda.py --simular   so lista os documentos da fila, sem rede
"""
import argparse
import json
import os
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
for _p in (os.path.join(RAIZ, 'INTEGRACOES'), os.path.join(RAIZ, 'SISTEMA', 'backend')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.getenv('ESC_CONFIG_ENV', os.path.join(RAIZ, 'config', '.env')))

FILA = os.getenv('COBRANCA_FILA_ASSINATURA', os.path.join(HERE, 'cobranca_fila.json'))
TOQUES_SOCORRO = int(os.getenv('ASSINATURA_TOQUES_SOCORRO') or '3')


def _sa(t):
    return ''.join(c for c in unicodedata.normalize('NFD', (t or '').lower())
                   if unicodedata.category(c) != 'Mn')


def nomes_internos():
    """Pedacos de nome que identificam assinante do escritorio (nao e o cliente)."""
    # De proposito NAO usa os primeiros nomes da equipe.json: cliente chamado "Maria Souza" sumiria
    # da varredura. O assinante do escritorio no ZapSign e o de signatario_advogada_api()
    # (ZAPSIGN_ADVOGADA_NOME, padrao "Advogada Responsavel"); outros nomes completos vao em
    # ZAPSIGN_NOMES_INTERNOS.
    nomes = {'advogada responsavel'}
    for n in [os.getenv('ZAPSIGN_ADVOGADA_NOME', '')] + (os.getenv('ZAPSIGN_NOMES_INTERNOS', '')).split(','):
        n = _sa(n).strip()
        if len(n) >= 6:
            nomes.add(n)
    return nomes


def interno(nome_signatario, internos=None):
    n = _sa(nome_signatario)
    return any(i in n for i in (internos or nomes_internos()))


def casos_da_fila():
    try:
        fila = json.load(open(FILA, encoding='utf-8'))
    except Exception:
        fila = {}
    out = []
    for chave, c in (fila.get('clientes') or {}).items():
        if c.get('encerrado'):
            continue
        docs = c.get('tokens') or c.get('docs') or []
        out.append((c.get('nome') or chave, c.get('telefone'), docs))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--simular', action='store_true', help='nao consulta o ZapSign')
    a = ap.parse_args(argv)

    casos = casos_da_fila()
    internos = nomes_internos()
    print('fila de assinatura: %s | casos abertos: %d | assinantes internos: %s'
          % (os.path.basename(FILA), len(casos), ', '.join(sorted(internos))))
    if a.simular:
        for nome, tel, docs in casos:
            print('   %-30s tel do card: %-14s documentos: %d' % (nome[:30], tel or '-', len(docs)))
        print('(simulacao: ZapSign nao consultado)')
        return

    import zapsign_integration as zs
    mudos, socorro, ok = [], [], 0
    for nome, tel, docs in casos:
        for t in docs:
            tk = t.get('token') if isinstance(t, dict) else t
            try:
                j = zs.buscar_documento(tk) or {}
            except Exception as e:
                print('   (nao li %s: %s)' % (str(tk)[:10], str(e)[:60]))
                continue
            if not j or j.get('status') == 'signed':
                continue
            for s in j.get('signers') or []:
                if interno(s.get('name'), internos) or s.get('status') == 'signed':
                    continue
                tem_tel = bool((s.get('phone_number') or '').strip())
                tem_email = bool((s.get('email') or '').strip())
                linha = (nome, (j.get('name') or '')[:46], s.get('status'),
                         s.get('times_viewed') or 0, s.get('auth_mode'), tel)
                if not tem_tel and not tem_email:
                    mudos.append(linha)
                elif (s.get('times_viewed') or 0) >= TOQUES_SOCORRO:
                    socorro.append(linha)
                else:
                    ok += 1

    print()
    print('=' * 100)
    print('DOCUMENTOS QUE NUNCA TIVERAM COMO AVISAR O CLIENTE (sem telefone e sem e-mail): %d' % len(mudos))
    for nome, doc, st, viu, modo, tel in mudos:
        print('   %-26s %-46s %-12s aberturas=%s | tel do card: %s' % (nome[:26], doc, st, viu, tel))
    print()
    print('CLIENTES PEDINDO AJUDA (abriram %d vezes ou mais e nao concluiram): %d' % (TOQUES_SOCORRO, len(socorro)))
    for nome, doc, st, viu, modo, tel in socorro:
        print('   %-26s %-46s %-12s aberturas=%s | modo=%s' % (nome[:26], doc, st, viu, modo))
    print()
    print('pendentes sem problema aparente: %d' % ok)


if __name__ == '__main__':
    main()
