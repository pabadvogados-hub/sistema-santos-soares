#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lembretes ao cliente: audiência, perícia e consulta agendada. Modelo fixo, ZERO token.

Mensagem OPERACIONAL (data, hora, local e orientações práticas), sem conteúdo jurídico,
por isso sai sem passar pela fila de aprovação. Os textos ficam em
SISTEMA/backend/app/whatsapp/mensagens_padrao.py (a advogada aprova o modelo uma vez).

Marcos:
  - audiência e perícia: uma SEMANA antes (desliga com LEMBRETE_SEMANA=0), na VÉSPERA e no DIA;
  - consulta agendada (tabela wa_consultas, marcada pela tela do chat): VÉSPERA e DIA.

SUSTENTAÇÃO ORAL, JULGAMENTO e PAUTA não geram lembrete: o cliente não comparece.
NÃO INVENTA ENDEREÇO: sem local cadastrado, a mensagem diz que o local será confirmado.
O telefone vem do VÍNCULO de cadastro do processo (cliente -> processo), nunca do nome.
Cliente de parceiro: quem avisa é o parceiro (vai para a lista "sem destinatário").
Idempotente por (evento, marco): rodar duas vezes no mesmo dia não reenvia.

Uso:
    python lembretes_compromisso.py --dry-run   # mostra o que mandaria
    python lembretes_compromisso.py             # manda de verdade
"""
import os
import re
import sqlite3
import sys
import unicodedata
from datetime import date, datetime, timedelta

BASE = os.environ.get("VPS_DIR") or "/opt/escritorio"
sys.path.insert(0, os.path.join(BASE, "SISTEMA", "backend"))

from app.whatsapp import zapi                  # noqa: E402
from app.whatsapp import mensagens_padrao as MP  # noqa: E402
from app.whatsapp import areas as AREAS        # noqa: E402

DB = os.environ.get("SISTEMA_DB") or os.path.join(BASE, "SISTEMA", "backend", "sistema_esc.db")
DRY = "--dry-run" in sys.argv
DIAS_FRENTE = 30

MARCOS = {1: "vespera", 0: "dia"}
if os.environ.get("LEMBRETE_SEMANA", "1") != "0":
    MARCOS[7] = "semana"
MARCOS_CONSULTA = {1: "vespera", 0: "dia"}

CNJ = re.compile(r"\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}")


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return s.upper()


def classificar(titulo):
    """audiencia | pericia | None (None = nao lembra o cliente).
    A ordem importa: 'AUDIENCIA DE PERICIA' e pericia, nao audiencia."""
    t = _norm(titulo)
    if re.match(r"^\s*(PF[_ ])?PRAZO", t):        # prazo nosso, nao compromisso do cliente
        return None
    if "SUSTENTACAO" in t or "JULGAMENTO" in t or "PAUTA" in t:
        return None
    if "PERICIA" in t or "PERICIAL" in t:
        return "pericia"
    if "AUDIENCIA" in t:
        return "audiencia"
    return None


def eh_online(ev):
    t = _norm(ev.get("titulo")) + " " + _norm(ev.get("local"))
    return ("HTTP" in t or "TELEPRESENCIAL" in t or "VIRTUAL" in t or "VIDEOCONFER" in t
            or "ZOOM" in t or "MEET" in t or "TEAMS" in t)


def numero_do_processo(ev):
    """Do extendedProperties quando o evento foi criado por nos; senao do titulo."""
    p = (ev.get("processo") or "").strip()
    if CNJ.fullmatch(p):
        return p
    m = CNJ.search(str(ev.get("titulo") or ""))
    return m.group(0) if m else ""


def _con():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS agenda_lembretes (
                   evento_id TEXT NOT NULL,
                   marco TEXT NOT NULL,
                   telefone TEXT,
                   processo TEXT,
                   enviado_em TEXT,
                   PRIMARY KEY (evento_id, marco))""")
    return c


def area_do_processo(con, numero):
    """Area do processo (campo jur_processos.area) traduzida para as areas do atendimento."""
    try:
        r = con.execute("SELECT area, tipo FROM jur_processos WHERE numero=?", (numero,)).fetchone()
    except sqlite3.OperationalError:
        return None
    if not r:
        return None
    return AREAS.detectar_area(" ".join(x or "" for x in (r["area"], r["tipo"])))


def destinatario(con, numero):
    """Cliente e telefone pelo vinculo de cadastro, nunca por nome (casar por nome ja mandaria
    o lembrete para a pessoa errada)."""
    p = con.execute("SELECT id FROM jur_processos WHERE numero=?", (numero,)).fetchone()
    if not p:
        return None
    try:
        par = con.execute(
            "SELECT nome FROM processo_contato WHERE ativo=1 AND tipo='cliente_do_parceiro' "
            "AND (processo_numero=? OR cliente_id IN "
            "(SELECT cliente_id FROM jur_processo_partes WHERE processo_id=?))",
            (numero, p["id"])).fetchone()
    except sqlite3.OperationalError:
        par = None
    if par:
        return {"parceiro": par["nome"]}
    # `papel` guarda a ORIGEM do cadastro; so PARTE CONTRARIA e adversario
    sql = ("SELECT cl.nome, cl.celular, cl.telefone "
           "FROM jur_processo_partes pp JOIN jur_clientes cl ON cl.id = pp.cliente_id "
           "WHERE pp.processo_id=? AND pp.cliente_id IS NOT NULL "
           "AND UPPER(COALESCE(pp.papel,'')) NOT LIKE 'PARTE CONTR%'")
    for r in con.execute(sql, (p["id"],)):
        tel = (r["celular"] or r["telefone"] or "").strip()
        if tel:
            return {"nome": r["nome"], "telefone": tel}
    return None


def so_digitos(t):
    d = "".join(ch for ch in str(t or "") if ch.isdigit())
    if len(d) in (10, 11):
        d = "55" + d
    return d


def adversa_do_titulo(titulo):
    """No padrao do escritorio o titulo tem CLIENTE X PARTE ADVERSA."""
    m = re.search(r"\sX\s([^_(]+)", str(titulo or ""), re.I)
    return m.group(1).strip(" -_") if m else ""


def montar(marco, tipo, ev, alvo, area=None):
    adversa = adversa_do_titulo(ev.get("titulo"))
    # nunca escrever a propria pessoa como "outra parte" (titulo invertido ou cadastro trocado)
    if adversa and _norm(adversa)[:14] == _norm(alvo["nome"])[:14]:
        adversa = ""
    return MP.lembrete_audiencia(marco, tipo, alvo["nome"], ev["data"], ev.get("hora") or "",
                                 (ev.get("local") or "").strip(), ev.get("processo_numero") or "",
                                 adversa.title() if adversa else "", area, eh_online(ev))


def _numero_whatsapp(con):
    """Linha do escritorio: a de atendimento; na falta, a primeira ativa."""
    for sql in ("SELECT zapi_instance, zapi_token, zapi_client_token FROM wa_numeros "
                "WHERE ativo=1 AND agente IN ('atendimento','reclamante') ORDER BY id LIMIT 1",
                "SELECT zapi_instance, zapi_token, zapi_client_token FROM wa_numeros WHERE ativo=1 ORDER BY id LIMIT 1"):
        r = con.execute(sql).fetchone()
        if r:
            from types import SimpleNamespace
            return SimpleNamespace(zapi_instance=r[0], zapi_token=r[1], zapi_client_token=r[2])
    return None


def enviar(con, tel, texto):
    numero = _numero_whatsapp(con)
    if not numero:
        return False, "WhatsApp do escritorio nao configurado"
    return zapi.enviar_texto(numero, tel, texto)


def _registrar(con, chave, marco, tel, processo):
    con.execute("INSERT OR REPLACE INTO agenda_lembretes"
                "(evento_id, marco, telefone, processo, enviado_em) VALUES (?,?,?,?,?)",
                (chave, marco, tel, processo, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    con.commit()


def eventos_da_agenda(con, hoje):
    """Agenda Google + audiencias do registro (audiencias_vigia.py) que nao estao na agenda."""
    eventos = []
    try:
        from app import agenda_google as AG
        eventos = AG.listar(dias_atras=0, dias_frente=DIAS_FRENTE)
    except Exception as e:
        print("AVISO: agenda Google indisponivel (%s); seguindo so com o registro" % str(e)[:120])
    try:
        na_agenda = {(numero_do_processo(e), e.get("data")) for e in eventos}
        for r in con.execute(
                "SELECT * FROM audiencia_registro WHERE status='ativa' AND data BETWEEN ? AND ?",
                (hoje.isoformat(), (hoje + timedelta(days=DIAS_FRENTE)).isoformat())):
            if (r["processo"], r["data"]) in na_agenda:
                continue
            titulo = "AUDIENCIA_%s" % (r["cliente"] or "")
            if r["adversa"]:
                titulo += " X %s" % r["adversa"]
            eventos.append({"evento_id": "aud:%s:%s" % (r["processo"], r["data"]),
                            "titulo": titulo + "_" + r["processo"],
                            "data": r["data"], "hora": r["hora"] or None,
                            "local": r["local"] or "", "processo": r["processo"]})
    except sqlite3.OperationalError:
        pass   # registro ainda nao existe
    return eventos


def lembrar_audiencias(con, hoje, ja, sem_dest):
    enviados = pulados = 0
    for ev in eventos_da_agenda(con, hoje):
        tipo = classificar(ev.get("titulo"))
        if not tipo:
            continue
        try:
            d = datetime.strptime(ev["data"], "%Y-%m-%d").date()
        except (TypeError, ValueError):
            continue
        marco = MARCOS.get((d - hoje).days)
        if not marco:
            continue
        numero = numero_do_processo(ev)
        chave = "aud:%s:%s" % (numero, ev["data"]) if numero else ev["evento_id"]
        if (chave, marco) in ja or (ev["evento_id"], marco) in ja:
            pulados += 1
            continue
        alvo = destinatario(con, numero) if numero else None
        if alvo and alvo.get("parceiro"):
            sem_dest.append("%s | %s | cliente do parceiro: quem avisa e %s" % (ev["data"], numero, alvo["parceiro"]))
            continue
        if not alvo:
            sem_dest.append("%s | %s | %s" % (ev["data"], (ev.get("titulo") or "")[:52],
                                              numero or "sem numero de processo"))
            continue
        ev["processo_numero"] = numero
        texto = montar(marco, tipo, ev, alvo, area_do_processo(con, numero))
        tel = so_digitos(alvo["telefone"])
        if len(tel) < 12:
            sem_dest.append("%s | telefone invalido no cadastro" % ev["data"])
            continue
        print("-" * 62)
        print("%s | %s | %s" % (marco.upper(), tipo, ev["data"]))
        print(texto)
        if DRY:
            continue
        ok, info = enviar(con, tel, texto)
        if not ok:
            print("  FALHOU:", str(info)[:120])
            continue
        _registrar(con, chave, marco, tel, numero)
        enviados += 1
    return enviados, pulados


def lembrar_consultas(con, hoje, ja):
    """Consultas marcadas pela tela (wa_consultas): vespera e dia."""
    enviados = pulados = 0
    periodo = (hoje.isoformat(), (hoje + timedelta(days=1)).isoformat())
    try:
        # tipo/especialista (POP comercial): o lembrete cita quem conduz, nao sempre a titular
        rows = con.execute(
            "SELECT c.id, c.data, c.hora, c.modalidade, c.local, c.tipo, c.especialista, v.responsavel, "
            "v.contato_nome, v.contato_telefone "
            "FROM wa_consultas c JOIN wa_conversas v ON v.id = c.conversa_id "
            "WHERE c.status='marcada' AND c.data BETWEEN ? AND ?", periodo).fetchall()
    except sqlite3.OperationalError:
        try:                             # banco que ainda nao ganhou as colunas novas (backend nao reiniciou)
            rows = con.execute(
                "SELECT c.id, c.data, c.hora, c.modalidade, c.local, '' AS tipo, '' AS especialista, "
                "'' AS responsavel, v.contato_nome, v.contato_telefone "
                "FROM wa_consultas c JOIN wa_conversas v ON v.id = c.conversa_id "
                "WHERE c.status='marcada' AND c.data BETWEEN ? AND ?", periodo).fetchall()
        except sqlite3.OperationalError:
            return 0, 0                  # tabela ainda nao existe (sistema novo)
    for r in rows:
        d = datetime.strptime(r["data"], "%Y-%m-%d").date()
        marco = MARCOS_CONSULTA.get((d - hoje).days)
        if not marco:
            continue
        chave = "consulta:%s" % r["id"]
        if (chave, marco) in ja:
            pulados += 1
            continue
        tel = so_digitos(r["contato_telefone"])
        if len(tel) < 12:
            continue
        tipo = r["tipo"] or "inicial"
        quem = r["especialista"] or MP.quem_da_consulta(tipo, "", r["responsavel"] or "")
        texto = MP.lembrete_consulta(marco, r["contato_nome"], r["data"], r["hora"] or "",
                                     r["modalidade"] or "presencial", r["local"] or "",
                                     com_quem=quem, tipo=tipo)
        print("-" * 62)
        print("%s | consulta | %s" % (marco.upper(), r["data"]))
        print(texto)
        if DRY:
            continue
        ok, info = enviar(con, tel, texto)
        if not ok:
            print("  FALHOU:", str(info)[:120])
            continue
        _registrar(con, chave, marco, tel, "")
        enviados += 1
    return enviados, pulados


def main():
    hoje = date.today()
    con = _con()
    ja = {(r["evento_id"], r["marco"]) for r in con.execute("SELECT evento_id, marco FROM agenda_lembretes")}
    sem_dest = []
    e1, p1 = lembrar_audiencias(con, hoje, ja, sem_dest)
    e2, p2 = lembrar_consultas(con, hoje, ja)
    print("=" * 62)
    print("enviados: %d (audiencia/pericia %d, consulta %d) | ja enviados antes: %d | sem destinatario: %d"
          % (e1 + e2, e1, e2, p1 + p2, len(sem_dest)))
    for s in sem_dest:
        print("  SEM DESTINATARIO:", s)
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
