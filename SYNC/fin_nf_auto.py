#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Nota fiscal automatica DEPOIS DE PAGO, e enviada ao cliente (PDF por e-mail + WhatsApp).

NASCE DESLIGADO. Para ligar, no config/.env:
  FIN_NF_AUTO_ATIVO=1            sem isto, mesmo com --executar, so simula
  FIN_NF_DESDE=AAAA-MM-DD        corte: nada pago antes desta data vira nota, nunca
                                 (use a data em que o escritorio decidiu ligar)
  FIN_NF_SERVICO / FIN_NF_ISS    copiados de uma nota JA AUTORIZADA da conta (ver routers/fin_nota.py)
  FIN_NF_EMITIR_COBRANCAS=1      (opcional) tambem emite a nota das cobrancas do Asaas pagas sem nota
e a linha comentada no deploy/crontab.txt.

TRES PASSOS POR RODADA
  1. EMITIR  - receita do financeiro recebida desde FIN_NF_DESDE que nao nasceu de cobranca do
               Asaas e ainda nao tem nota -> emite NFS-e avulsa (routers/fin_nota.py).
               Com FIN_NF_EMITIR_COBRANCAS=1, cobranca do Asaas paga desde o corte e sem nota ->
               nota ligada a cobranca.
  2. STATUS  - nota nossa ainda nao autorizada -> consulta e atualiza nf_status.
  3. ENVIAR  - toda nota AUTORIZADA da conta desde o corte que ainda nao foi mandada ->
               link do PDF no WhatsApp e no e-mail do cliente.

TRAVAS
  * Corte FIN_NF_DESDE: nada pago antes entra, nunca. Sem data configurada, nada roda.
  * Duplicata: alem das travas do fin_nota (conciliado, mesmo valor+data), aqui a janela e de
    +-5 DIAS e tambem olha cobranca RECEBIDA no Asaas do mesmo CPF/CNPJ com o mesmo valor.
  * Carencia de 1 dia: so emite o que foi pago ate ONTEM.
  * Maximo 20 notas e 20 envios por rodada; 1 envio por nota e canal, para sempre (fin_nf_envios).
  * WhatsApp so entre 7h30 e 20h30 de Brasilia.
  * Sem --executar (ou sem FIN_NF_AUTO_ATIVO=1) nao emite nem manda: so mostra.

Uso:
  /opt/escritorio/venv/bin/python /opt/escritorio/SYNC/fin_nf_auto.py             # simula
  /opt/escritorio/venv/bin/python /opt/escritorio/SYNC/fin_nf_auto.py --executar
  ... --so-enviar   pula a emissao (so manda as autorizadas)
"""
import datetime
import importlib.util
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]                       # /opt/escritorio
try:
    from dotenv import load_dotenv
    load_dotenv(os.getenv("ESC_CONFIG_ENV") or str(RAIZ / "config" / ".env"))
except Exception:
    pass
ROUTERS = str(RAIZ / "SISTEMA" / "backend" / "app" / "routers")


def _carregar(nome):
    spec = importlib.util.spec_from_file_location(nome, "%s/%s.py" % (ROUTERS, nome))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


NF = _carregar("fin_nota")
EV = _carregar("fin_envio")

MAX_EMITIR = 20
MAX_ENVIAR = 20
JANELA = 5            # dias de tolerancia para "o Asaas ja emitiu deste dinheiro"
HORA_DE, HORA_ATE = 7.5, 20.5


def log(*a):
    print(EV.agora_br().strftime("%d/%m %H:%M"), *a, flush=True)


def no_horario():
    h = EV.agora_br()
    return HORA_DE <= h.hour + h.minute / 60.0 <= HORA_ATE


def _d(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def garantir_colunas(c):
    """Colunas de nota no fin_lancamentos (as mesmas do routers/fin_extras.py), se faltarem."""
    tem = {r[1] for r in c.execute("PRAGMA table_info(fin_lancamentos)")}
    if not tem:
        return False
    for col, tipo in (("nf_id", "TEXT"), ("nf_status", "TEXT"), ("nf_em", "REAL"), ("nf_erro", "TEXT")):
        if col not in tem:
            c.execute("ALTER TABLE fin_lancamentos ADD COLUMN %s %s" % (col, tipo))
    c.commit()
    return True


def notas_da_conta():
    return EV.asaas_todos("/invoices", {"effectiveDate[ge]": (_d(NF.NF_DESDE) - datetime.timedelta(days=JANELA)).isoformat()}, 3000)


def asaas_cobriu(lanc, notas, recebidos):
    """Ja existe nota (ou cobranca recebida que gera nota) deste dinheiro no Asaas?"""
    v, pg = round(float(lanc["valor"]), 2), _d(lanc["pagamento"])
    for n in notas:
        if n.get("status") in ("CANCELED", "CANCELLED"):
            continue
        dn = _d(n.get("effectiveDate"))
        if abs(round(float(n.get("value") or 0), 2) - v) < 0.011 and dn and pg and abs((dn - pg).days) <= JANELA:
            return "nota %s do Asaas com o mesmo valor em %s" % (n.get("number") or n.get("id"), EV.fmt_br(n.get("effectiveDate")))
    doc = EV.so_digitos(lanc.get("pessoa_doc"))
    for p in recebidos:
        dp = _d(p.get("paymentDate") or p.get("clientPaymentDate") or p.get("dueDate"))
        if abs(round(float(p.get("value") or 0), 2) - v) < 0.011 and dp and pg and abs((dp - pg).days) <= JANELA:
            cli = EV.cliente_asaas(p.get("customer"))
            if not doc or EV.so_digitos(cli.get("cpfCnpj")) == doc or EV.mesmo_nome(cli.get("name"), lanc.get("pessoa_nome")):
                return "cobranca %s recebida no Asaas (o Asaas emite a nota dela)" % p.get("id")
    return None


def emitir(c, executar, notas):
    hoje = EV.agora_br().date()
    ate = (hoje - datetime.timedelta(days=1)).isoformat()
    linhas = c.execute(
        "SELECT l.*, COALESCE(k.grupo,'operacional') AS grupo FROM fin_lancamentos l "
        "LEFT JOIN fin_categorias k ON k.id=l.categoria_id "
        "WHERE l.excluido=0 AND COALESCE(l.removido_advbox,0)=0 AND l.tipo='receita' AND l.nf_id IS NULL "
        "AND l.pagamento BETWEEN ? AND ? ORDER BY l.pagamento, l.id", (NF.NF_DESDE, ate)).fetchall()
    if not linhas:
        log("emitir: nenhuma receita recebida desde %s sem nota." % EV.fmt_br(NF.NF_DESDE))
        return
    de = (_d(NF.NF_DESDE) - datetime.timedelta(days=JANELA)).isoformat()
    recebidos = []
    for st in ("RECEIVED", "CONFIRMED", "RECEIVED_IN_CASH"):
        recebidos += EV.asaas_todos("/payments", {"status": st, "paymentDate[ge]": de}, 3000)
    indice = {(round(float(n.get("value") or 0), 2), (n.get("effectiveDate") or "")[:10]) for n in notas}
    feitas = 0
    for r in linhas:
        l = dict(r)
        l["valor"] = round((l.pop("valor_cent") or 0) / 100, 2)
        faltas = NF.pendencias(l, indice)
        cobriu = asaas_cobriu(l, notas, recebidos)
        if cobriu:
            faltas.append(cobriu)
        if faltas:
            log("  #%s %s %s: nao emite (%s)" % (l["id"], EV.moeda(l["valor"]), (l.get("pessoa_nome") or "")[:30], "; ".join(faltas)[:160]))
            continue
        if feitas >= MAX_EMITIR:
            log("  limite de %d notas por rodada; o resto fica para a proxima." % MAX_EMITIR)
            break
        feitas += 1
        if not executar:
            log("  #%s %s %s: EMITIRIA" % (l["id"], EV.moeda(l["valor"]), (l.get("pessoa_nome") or "")[:30]))
            continue
        try:
            res = NF.emitir(l, executar=True, indice=indice)
            if res.get("ok") and res.get("nota"):
                c.execute("UPDATE fin_lancamentos SET nf_id=?, nf_status=?, nf_em=?, nf_erro=NULL WHERE id=?",
                          (res["nota"], res.get("status"), time.time(), l["id"]))
                log("  #%s EMITIDA %s (%s)" % (l["id"], res["nota"], res.get("status")))
            else:
                c.execute("UPDATE fin_lancamentos SET nf_erro=? WHERE id=?", ("; ".join(res.get("faltas") or [])[:400], l["id"]))
        except Exception as e:
            c.execute("UPDATE fin_lancamentos SET nf_erro=? WHERE id=?", (str(e)[:400], l["id"]))
            log("  #%s ERRO: %s" % (l["id"], str(e)[:200]))
        c.commit()


def emitir_pagamentos(c, executar, notas):
    """Cobranca do Asaas PAGA desde o corte e sem nota -> nota LIGADA a cobranca.

    O Asaas so emite sozinho se a conta estiver configurada para isso; muitos escritorios emitem
    em lote no fim do mes. Isto faz o mesmo logo depois do pagamento. Cobranca que ja tem nota
    (de qualquer jeito) e pulada. Liga com FIN_NF_EMITIR_COBRANCAS=1."""
    c.execute("CREATE TABLE IF NOT EXISTS fin_nf_pagamentos (payment_id TEXT PRIMARY KEY, nf_id TEXT, "
              "status TEXT, erro TEXT, valor REAL, cliente TEXT, em REAL)")
    com_nota = {n.get("payment") for n in notas if n.get("payment") and n.get("status") not in ("CANCELED", "CANCELLED")}
    ja = {r[0] for r in c.execute("SELECT payment_id FROM fin_nf_pagamentos WHERE nf_id IS NOT NULL")}
    pagos = []
    for st in ("RECEIVED", "CONFIRMED", "RECEIVED_IN_CASH"):
        pagos += EV.asaas_todos("/payments", {"status": st, "paymentDate[ge]": NF.NF_DESDE}, 3000)
    pagos = [p for p in pagos if not p.get("deleted") and p["id"] not in com_nota and p["id"] not in ja
             and float(p.get("value") or 0) >= NF.VALOR_MINIMO]
    if not pagos:
        log("emitir (Asaas): nenhuma cobranca paga desde %s sem nota." % EV.fmt_br(NF.NF_DESDE))
        return
    feitas = 0
    for p in sorted(pagos, key=lambda x: x.get("paymentDate") or ""):
        if feitas >= MAX_EMITIR:
            log("  limite de %d notas por rodada; o resto fica para a proxima." % MAX_EMITIR)
            break
        feitas += 1
        cli = EV.cliente_asaas(p.get("customer"))
        nome = EV.nome_exibir(cli.get("name"))
        if not NF.dv_ok(cli.get("cpfCnpj")):
            log("  cobranca %s %s %s: nao emite (cliente sem CPF/CNPJ valido no Asaas)" % (p["id"], EV.moeda(p.get("value")), nome[:30]))
            if executar:
                c.execute("INSERT OR REPLACE INTO fin_nf_pagamentos (payment_id, status, erro, valor, cliente, em) VALUES (?,?,?,?,?,?)",
                          (p["id"], "barrada", "sem CPF/CNPJ valido", p.get("value"), nome, time.time()))
                c.commit()
            continue
        corpo = {
            "payment": p["id"],
            "serviceDescription": NF.SERVICO + ". " + ((p.get("description") or "").strip()[:300] or "Servicos advocaticios"),
            "observations": "Emitida apos o pagamento da cobranca %s." % p["id"],
            "value": round(float(p["value"]), 2), "deductions": 0,
            "effectiveDate": (p.get("paymentDate") or p.get("clientPaymentDate") or EV.agora_br().date().isoformat())[:10],
            "municipalServiceName": NF.SERVICO, "taxes": dict(NF.IMPOSTOS),
            "externalReference": "pay:%s" % p["id"],
        }
        if not executar:
            log("  cobranca %s %s %s pago %s: EMITIRIA (nota da cobranca)" % (p["id"], EV.moeda(p.get("value")), nome[:30],
                                                                          EV.fmt_br(p.get("paymentDate"))))
            continue
        try:
            n = NF._req("POST", "/invoices", corpo=corpo)
            c.execute("INSERT OR REPLACE INTO fin_nf_pagamentos (payment_id, nf_id, status, valor, cliente, em) VALUES (?,?,?,?,?,?)",
                      (p["id"], n.get("id"), n.get("status"), p.get("value"), nome, time.time()))
            log("  cobranca %s EMITIDA %s (%s)" % (p["id"], n.get("id"), n.get("status")))
        except Exception as e:
            c.execute("INSERT OR REPLACE INTO fin_nf_pagamentos (payment_id, status, erro, valor, cliente, em) VALUES (?,?,?,?,?,?)",
                      (p["id"], "erro", str(e)[:400], p.get("value"), nome, time.time()))
            log("  cobranca %s ERRO: %s" % (p["id"], str(e)[:200]))
        c.commit()


def atualizar_status(c, executar):
    for r in c.execute("SELECT id, nf_id, nf_status FROM fin_lancamentos WHERE nf_id IS NOT NULL "
                       "AND COALESCE(nf_status,'') NOT IN ('AUTHORIZED','CANCELED','CANCELLED')").fetchall():
        try:
            n = NF.sincronizar_status(r["nf_id"])
        except Exception as e:
            log("  status %s: %s" % (r["nf_id"], str(e)[:120]))
            continue
        if n.get("status") != r["nf_status"] and executar:
            c.execute("UPDATE fin_lancamentos SET nf_status=?, nf_erro=? WHERE id=?",
                      (n.get("status"), (n.get("statusDescription") or None) if n.get("status") == "ERROR" else None, r["id"]))
            c.commit()
            log("  nota %s: %s -> %s" % (r["nf_id"], r["nf_status"], n.get("status")))


def enviar(c, executar, notas):
    prontas = [n for n in notas if n.get("status") == "AUTHORIZED" and n.get("pdfUrl")
               and (n.get("effectiveDate") or "") >= NF.NF_DESDE]
    if not prontas:
        log("enviar: nenhuma nota autorizada desde %s." % EV.fmt_br(NF.NF_DESDE))
        return
    whats_ok = no_horario()
    mandadas = 0
    for n in sorted(prontas, key=lambda x: x.get("effectiveDate") or ""):
        canais_feitos = {r[0] for r in c.execute("SELECT canal FROM fin_nf_envios WHERE nf_id=? AND status IN ('enviado','sem destino')",
                                                 (n["id"],))}
        if {"whatsapp", "email"} <= canais_feitos:
            continue
        if mandadas >= MAX_ENVIAR:
            log("  limite de %d envios por rodada." % MAX_ENVIAR)
            break
        cli = EV.cliente_asaas(n.get("customer"))
        nome = EV.nome_exibir(cli.get("name") or "")
        tel, emails, _ = EV.contato_de(cli)
        lanc = c.execute("SELECT id FROM fin_lancamentos WHERE nf_id=?", (n["id"],)).fetchone()
        texto = EV.texto_nota(nome, n.get("value"), n.get("number"), n["pdfUrl"], cli.get("cpfCnpj"))
        log("  nota %s %s %s -> whats %s | email %s" % (n.get("number") or n["id"], EV.moeda(n.get("value")), nome[:30],
                                                        tel or "-", ", ".join(emails) or "-"))
        mandadas += 1
        if not executar:
            continue
        for canal, destino in (("whatsapp", tel), ("email", ", ".join(emails))):
            if canal in canais_feitos:
                continue
            if not destino:
                st, info = "sem destino", "cliente sem %s no Asaas" % ("telefone" if canal == "whatsapp" else "e-mail")
            elif canal == "whatsapp":
                if not whats_ok:
                    continue                      # fora do horario: tenta na proxima rodada
                ok, info = EV.enviar_whatsapp(tel, texto, autor=EV.AUTOR_CHAT_NF)
                st = "enviado" if ok else "erro"
                time.sleep(1.5)
            else:
                ok, info = EV.enviar_email(emails, "%s - nota fiscal%s" % (EV.nome_escritorio(),
                                           (" nº %s" % n["number"]) if n.get("number") else ""),
                                           texto, EV.html_simples(texto.split("\n\n")[:-1], [("Abrir a nota fiscal", n["pdfUrl"])]))
                st = "enviado" if ok else ("pendente" if "pendente" in info else "erro")
                if st == "pendente":
                    continue                      # e-mail ainda nao configurado: nao grava, manda quando tiver
            c.execute("INSERT OR REPLACE INTO fin_nf_envios (nf_id, canal, destino, status, info, lancamento_id, cliente, em) "
                      "VALUES (?,?,?,?,?,?,?,?)", (n["id"], canal, destino, st, str(info)[:200],
                                                   lanc[0] if lanc else None, nome, time.time()))
            c.commit()
            log("    %s: %s (%s)" % (canal, st, str(info)[:80]))


def main():
    ativo = (os.getenv("FIN_NF_AUTO_ATIVO") or "").strip() == "1"
    executar = "--executar" in sys.argv and ativo
    if "--executar" in sys.argv and not ativo:
        log("FIN_NF_AUTO_ATIVO nao e 1 no config/.env: rodando como SIMULACAO.")
    if not NF.NF_DESDE or _d(NF.NF_DESDE) is None:
        log("FIN_NF_DESDE (data de corte) nao configurada: nada a fazer.")
        return 0
    if not NF.SERVICO:
        log("FIN_NF_SERVICO nao configurado: nada a fazer (copie de uma nota autorizada da conta).")
        return 0
    c = EV.con()
    try:
        if not garantir_colunas(c):
            log("tabela fin_lancamentos ainda nao existe (abra o Financeiro uma vez): nada a fazer.")
            return 0
        EV.schema(c)
        notas = notas_da_conta()
        log("rodada %s | corte %s | %d nota(s) na conta desde o corte" % (
            "REAL" if executar else "SIMULACAO", EV.fmt_br(NF.NF_DESDE), len(notas)))
        if "--so-enviar" not in sys.argv:
            if (os.getenv("FIN_NF_EMITIR_COBRANCAS") or "").strip() == "1":
                emitir_pagamentos(c, executar, notas)
            emitir(c, executar, notas)
            atualizar_status(c, executar)
            notas = notas_da_conta() if executar else notas
        enviar(c, executar, notas)
        if not executar:
            log("SIMULACAO - nada emitido, nada enviado. Rode com --executar.")
    finally:
        c.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
