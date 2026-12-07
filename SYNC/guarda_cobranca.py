# -*- coding: utf-8 -*-
"""
GUARDA DE COBRANCA: antes de reenviar um lembrete, confere se o cliente ja pagou ou ja assinou.

Regra permanente: e muito chato cobrar o cliente duas vezes. Uso pelos motores de fila,
imediatamente antes de enviar cada toque:

    import guarda_cobranca
    ok, motivo = guarda_cobranca.pode_enviar(telefone, texto)
    if not ok: ...suprime o toque e registra o motivo...

O que ela faz (tudo NA HORA do envio, nunca com dado congelado):
- Texto cita PAGAMENTO (pix/pagamento/parcela/saldo/boleto/link de pagamento/R$): acha o CPF do
  cliente pelo telefone (cadastro jur_clientes) e consulta o Asaas. Cliente sem cobranca em aberto
  (PENDING/OVERDUE) e com pelo menos uma recebida => bloqueia ("pagamento ja consta").
- Texto cita ASSINATURA (assinar/assinatura/zapsign): acha os documentos do cliente na fila de
  assinatura (cobranca_fila.json) e consulta o ZapSign. O CLIENTE ja assinou tudo => bloqueia.
- Texto cita os dois: so bloqueia se os DOIS estiverem resolvidos (senao a parte pendente se perde).
- Qualquer erro de consulta => LIBERA o envio (a guarda nunca pode travar a esteira por
  indisponibilidade de API), mas registra o aviso.

Teste na mao:
  python SYNC/guarda_cobranca.py --tel 11999998888 --texto "Segue o link de pagamento"
        mostra o que seria consultado, SEM chamar Asaas/ZapSign
  python SYNC/guarda_cobranca.py --tel ... --texto ... --consultar
        consulta de verdade (so leitura)
"""
import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
for _p in (os.path.join(RAIZ, "INTEGRACOES"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from dotenv import load_dotenv
    load_dotenv(os.getenv("ESC_CONFIG_ENV", os.path.join(RAIZ, "config", ".env")))
except Exception:
    pass

DB = (os.getenv("SISTEMA_DB") or os.getenv("ESC_DB")
      or os.path.join(RAIZ, "SISTEMA", "backend", "sistema_esc.db"))
FILA_ASSINATURA = os.getenv("COBRANCA_FILA_ASSINATURA", os.path.join(HERE, "cobranca_fila.json"))

RE_PAGTO = re.compile(r"pix|pagamento|parcela|saldo|boleto|link de pagamento|R\$", re.I)
RE_ASSIN = re.compile(r"assinatur|assinar|zapsign", re.I)
PAGO = ("RECEIVED", "CONFIRMED", "RECEIVED_IN_CASH")
ABERTO = ("PENDING", "OVERDUE")


def _tail8(t):
    return re.sub(r"\D", "", str(t or ""))[-8:]


def cliente_por_telefone(tel):
    """{'nome', 'documento'} do cadastro de clientes (jur_clientes) pelo telefone; {} se nao achar."""
    t8 = _tail8(tel)
    if len(t8) < 8:
        return {}
    try:
        con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True, timeout=15)
        for nome, doc, t1, t2 in con.execute(
                "select nome, documento, telefone, celular from jur_clientes "
                "where telefone like ? or celular like ?", ("%" + t8[-4:], "%" + t8[-4:])):
            if t8 in (_tail8(t1), _tail8(t2)):
                con.close()
                return {"nome": nome or "", "documento": re.sub(r"\D", "", doc or "")}
        con.close()
    except sqlite3.Error:
        pass
    return {}


def tokens_por_telefone(tel):
    """Tokens ZapSign do cliente na fila de assinatura (cobranca_assinatura)."""
    t8 = _tail8(tel)
    try:
        fila = json.load(open(FILA_ASSINATURA, encoding="utf-8"))
    except Exception:
        return []
    out = []
    for c in (fila.get("clientes") or {}).values():
        if t8 and _tail8(c.get("telefone")) == t8:
            for t in (c.get("tokens") or c.get("docs") or []):
                tk = t.get("token") if isinstance(t, dict) else t
                if tk:
                    out.append(tk)
    return out


def _interno(nome):
    try:
        from varredura_assinatura_muda import interno
        return interno(nome)
    except Exception:
        return "advogada" in (nome or "").lower()


def pagamento_quitado(cliente):
    """True se o Asaas mostra o cliente sem cobranca em aberto e com pelo menos uma recebida."""
    if not cliente.get("documento"):
        return False
    import asaas_cobranca as ac
    import asaas_integration as ai
    cust = ac.buscar_cliente(cliente["documento"])
    if not cust:
        return False
    cobs = ai.listar_cobrancas(customer=cust["id"]) or []
    if any(c.get("status") in ABERTO for c in cobs):
        return False
    return any(c.get("status") in PAGO for c in cobs)


def cliente_assinou(tokens):
    """True se o signatario CLIENTE assinou todos os documentos (assinatura do escritorio nao conta)."""
    if not tokens:
        return False
    import zapsign_integration as zs
    for tk in tokens:
        d = zs.buscar_documento(tk)
        if not d:
            return False
        for s in d.get("signers", []):
            if _interno(s.get("name")):
                continue
            if s.get("status") != "signed":
                return False
    return True


def pode_enviar(telefone, texto):
    """(True, "") libera; (False, motivo) bloqueia o toque. Nunca levanta excecao."""
    try:
        cita_pagto = bool(RE_PAGTO.search(texto or ""))
        cita_assin = bool(RE_ASSIN.search(texto or ""))
        if not cita_pagto and not cita_assin:
            return True, ""
        pago = assinou = None
        if cita_pagto:
            try:
                cli = cliente_por_telefone(telefone)
                pago = pagamento_quitado(cli) if cli else False
            except Exception as e:
                print(f"    (guarda: Asaas indisponivel, liberando: {str(e)[:80]})")
                pago = False
        if cita_assin:
            try:
                assinou = cliente_assinou(tokens_por_telefone(telefone))
            except Exception as e:
                print(f"    (guarda: ZapSign indisponivel, liberando: {str(e)[:80]})")
                assinou = False
        if cita_pagto and cita_assin:
            if pago and assinou:
                return False, "pagamento e assinatura do cliente ja constam"
            return True, ""
        if pago:
            return False, "pagamento ja consta no Asaas (nao cobrar de novo)"
        if assinou:
            return False, "cliente ja assinou no ZapSign (nao pedir de novo)"
        return True, ""
    except Exception as e:
        print(f"    (guarda de cobranca falhou, liberando: {str(e)[:80]})")
        return True, ""


def _cli(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--tel", required=True)
    ap.add_argument("--texto", required=True)
    ap.add_argument("--consultar", action="store_true", help="consulta Asaas/ZapSign (so leitura)")
    a = ap.parse_args(argv)
    cita_pagto = bool(RE_PAGTO.search(a.texto))
    cita_assin = bool(RE_ASSIN.search(a.texto))
    print("cita pagamento: %s | cita assinatura: %s" % (cita_pagto, cita_assin))
    if cita_pagto:
        cli = cliente_por_telefone(a.tel)
        print("cliente no cadastro: %s" % ((cli.get("nome") or "?") + (" | com CPF/CNPJ" if cli.get("documento")
                                                                       else " | SEM documento") if cli else "nao achado"))
    if cita_assin:
        print("documentos na fila de assinatura: %d" % len(tokens_por_telefone(a.tel)))
    if not a.consultar:
        print("(simulacao: Asaas e ZapSign nao consultados)")
        return
    print("resultado:", pode_enviar(a.tel, a.texto))


if __name__ == "__main__":
    _cli()
