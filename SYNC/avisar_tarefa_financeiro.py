#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Avisa a pessoa do FINANCEIRO no WhatsApp quando entra tarefa para ela.

QUEM: o usuario do papel "financeiro" em SISTEMA/backend/app/juridico/equipe.json (ou
AVISO_FIN_USUARIO_ID no config/.env, que tem prioridade).

POR QUE UM VIGIA, E NAO UM GANCHO NA CRIACAO DA TAREFA
A tarefa para o financeiro pode nascer em mais de um lugar (tela de Tarefas, respostas,
espelho de sistema externo). Olhando a tabela `tarefas` todos os caminhos sao cobertos de uma
vez, sem encostar no caminho de criacao que ja esta no ar.

TRAVAS (para nao disparar retroativo)
  1. Na PRIMEIRA execucao toda tarefa que JA existe e selada como 'passado'.
     Instalar isto nunca dispara as tarefas antigas de uma vez.
  2. Corte de data AVISO_FIN_DESDE (AAAA-MM-DD, opcional): tarefa criada antes nao avisa.
  3. Uma tarefa avisa UMA vez, para sempre (tabela aviso_tarefa_fin).
  4. So tarefa ABERTA e nao concluida pela pessoa; nao avisa tarefa que ela mesma criou.
  5. So entre 7h30 e 20h30 de Brasilia.
  6. No maximo UMA mensagem por rodada: varias tarefas vao agrupadas numa lista.
  7. Sem --executar nao manda nada: so mostra o que mandaria.

TELEFONE: nunca escrito no codigo. Sai de AVISO_FIN_TELEFONE ou de rh_colaboradores.telefone
do usuario (modulo RH do sistema). Sem telefone o vigia avisa no log e nao faz nada.

Uso:
    /opt/escritorio/venv/bin/python /opt/escritorio/SYNC/avisar_tarefa_financeiro.py            # simula
    /opt/escritorio/venv/bin/python /opt/escritorio/SYNC/avisar_tarefa_financeiro.py --executar # manda
    ... --selar      # marca tudo que existe hoje como avisado, sem mandar nada
    ... --agora      # ignora a janela de horario (para teste)
"""
import datetime
import importlib.util
import os
import sqlite3
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]                 # /opt/escritorio
sys.path.insert(0, str(RAIZ / "SYNC"))
try:
    from dotenv import load_dotenv
    load_dotenv(os.getenv("ESC_CONFIG_ENV") or str(RAIZ / "config" / ".env"))
except Exception:
    pass

DB = os.getenv("ESC_DB") or str(RAIZ / "SISTEMA" / "backend" / "sistema_esc.db")


def _pessoa_financeiro():
    """{'id','nome'} do papel 'financeiro' na equipe.json (so leitura)."""
    try:
        arq = RAIZ / "SISTEMA" / "backend" / "app" / "juridico" / "equipe.py"
        spec = importlib.util.spec_from_file_location("equipe_esc", str(arq))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m.pessoa_do_papel("financeiro") or {}
    except Exception:
        return {}


_P = _pessoa_financeiro()
_ID_ENV = (os.getenv("AVISO_FIN_USUARIO_ID") or "").strip()
USUARIO = int(_ID_ENV) if _ID_ENV.isdigit() else _P.get("id")
NOME = (os.getenv("AVISO_FIN_NOME") or next((p for p in (_P.get("nome") or "").split()
                                              if not p.endswith(".")), "")).strip()   # pula "Dr."/"Dra."
DESDE = (os.getenv("AVISO_FIN_DESDE") or "").strip()      # AAAA-MM-DD: tarefa criada antes nao avisa
LIMITE = int(os.getenv("AVISO_FIN_LIMITE") or 8)           # tarefas por mensagem
DIAS_MAX = int(os.getenv("AVISO_FIN_DIAS") or 7)           # tarefa mais velha que isso nao e "entrou agora"
HORA_DE, HORA_ATE = 7.5, 20.5                              # janela de envio, Brasilia
BR = datetime.timezone(datetime.timedelta(hours=-3))
_BASE = (os.getenv("PUBLIC_BASE_URL") or "").strip().rstrip("/") or \
    (("https://" + os.getenv("ESCRITORIO_DOMINIO").strip()) if (os.getenv("ESCRITORIO_DOMINIO") or "").strip() else "")
SISTEMA = (_BASE + "/tarefas?tarefa=%s") if _BASE else "Tarefa #%s (aba Tarefas do sistema)"

SQL_TABELA = """
CREATE TABLE IF NOT EXISTS aviso_tarefa_fin (
    tarefa_id  INTEGER PRIMARY KEY,
    telefone   TEXT,
    status     TEXT,     -- enviado | passado | erro
    info       TEXT,
    criado_em  TEXT
)"""


# --------------------------------------------------------------------- apoio

def agora():
    return datetime.datetime.now(BR)


def no_horario():
    h = agora()
    return HORA_DE <= h.hour + h.minute / 60.0 <= HORA_ATE


def epoch(v):
    """criado_em e REAL na maioria das linhas e texto 'AAAA-MM-DD HH:MM:SS' nas antigas."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    try:
        return float(s)
    except ValueError:
        pass
    for f in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(s[:26], f).replace(
                tzinfo=datetime.timezone.utc).timestamp()
        except ValueError:
            continue
    return None


def fmt_br(d):
    t = str(d or "")[:10].split("-")
    return "%s/%s/%s" % (t[2], t[1], t[0]) if len(t) == 3 else str(d or "")


def limpa(texto, limite):
    """Corta o rodape que o espelho e as respostas grudam na descricao."""
    s = str(texto or "").replace("\r\n", "\n").strip()
    for marca in ("\n\nResposta de ", "\nResposta de "):
        p = s.find(marca)
        if p > 0:
            s = s[:p].strip()
    s = "\n".join(l.strip() for l in s.split("\n") if l.strip())
    return s[:limite].strip() + ("..." if len(s) > limite else "")


def so_digitos(s):
    return "".join(ch for ch in str(s or "") if ch.isdigit())


def sem_acento(s):
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(s))
                   if not unicodedata.combining(ch))


def log(*a):
    print(agora().strftime("%d/%m %H:%M"), *a, flush=True)


# --------------------------------------------------------------------- banco

def conectar():
    c = sqlite3.connect(DB, timeout=60)
    c.row_factory = sqlite3.Row
    return c


def telefone_do_financeiro(c):
    """Telefone do RH, nunca escrito no codigo. -> (telefone, de_onde)"""
    env = so_digitos(os.getenv("AVISO_FIN_TELEFONE"))
    if env:
        return env, "variavel AVISO_FIN_TELEFONE"
    try:
        r = c.execute("SELECT telefone, nome FROM rh_colaboradores WHERE usuario_id=?",
                      (USUARIO,)).fetchone()
    except sqlite3.Error:
        r = None
    tel = so_digitos(r["telefone"]) if r else ""
    if len(tel) in (10, 11):
        tel = "55" + tel
    if len(tel) >= 12:
        return tel, "RH > %s" % (r["nome"] or "colaborador")
    return "", "nao cadastrado"


def primeira_vez(c):
    ja = c.execute("SELECT name FROM sqlite_master WHERE type='table' "
                   "AND name='aviso_tarefa_fin'").fetchone()
    c.execute(SQL_TABELA)
    c.commit()
    return not ja


def selar(c, motivo="passado"):
    """Marca como ja avisada toda tarefa dela que existe agora. Nao manda nada."""
    n = c.execute(
        "INSERT OR IGNORE INTO aviso_tarefa_fin (tarefa_id, telefone, status, info, criado_em) "
        "SELECT t.id, '', ?, 'selada na instalacao', ? FROM tarefas t "
        "  JOIN tarefa_responsaveis r ON r.tarefa_id = t.id "
        " WHERE r.usuario_id = ?", (motivo, agora().isoformat(timespec="seconds"), USUARIO)
    ).rowcount
    c.commit()
    return n


def pendentes(c):
    """Tarefas abertas dela que ainda nao foram avisadas, da mais antiga para a mais nova."""
    linhas = c.execute(
        "SELECT t.*, r.importante, r.urgente, r.concluido_em AS resp_concluido "
        "  FROM tarefas t "
        "  JOIN tarefa_responsaveis r ON r.tarefa_id = t.id AND r.usuario_id = ? "
        "  LEFT JOIN aviso_tarefa_fin a ON a.tarefa_id = t.id "
        "       AND a.status IN ('enviado','passado') "
        " WHERE a.tarefa_id IS NULL "
        "   AND COALESCE(t.status,'aberta') = 'aberta' "
        "   AND r.concluido_em IS NULL", (USUARIO,)).fetchall()
    velho = agora().timestamp() - DIAS_MAX * 86400
    corte = None
    if DESDE:
        try:
            corte = datetime.datetime.fromisoformat(DESDE[:10]).replace(tzinfo=BR).timestamp()
        except ValueError:
            corte = None
    eu = sem_acento(NOME).lower()
    fora = []
    for r in linhas:
        # nao avisar a pessoa sobre coisa que ela mesma escreveu
        if eu and eu in sem_acento(str(r["criado_por"] or "")).lower():
            continue
        # tarefa antiga que o espelho trouxe agora nao vira aviso de "entrou"
        nasceu = epoch(r["criado_em"])
        if nasceu and nasceu < velho:
            continue
        if corte and nasceu and nasceu < corte:
            continue
        fora.append(dict(r))
    fora.sort(key=lambda t: epoch(t.get("criado_em")) or 0)
    return fora


# ------------------------------------------------------------------ mensagem

def _cabeca(t):
    tipo = (t.get("tipo") or "TAREFA").strip()
    if str(t.get("prioridade") or "").lower() == "urgente" or t.get("urgente"):
        tipo += " - URGENTE"
    return tipo


def mensagem_uma(t):
    l = [((NOME + ", e") if NOME else "E") + "ntrou uma tarefa para o financeiro.", "", _cabeca(t)]
    titulo = (t.get("titulo") or "").strip()
    corpo = limpa(t.get("descricao"), 420)
    if titulo and not corpo.startswith(titulo[:40]):
        l.append(titulo)
    if corpo:
        l += ["", corpo]
    ficha = []
    if t.get("cliente"):
        ficha.append("Cliente: %s" % str(t["cliente"])[:70])
    if t.get("processo_numero"):
        ficha.append("Processo: %s" % t["processo_numero"])
    if t.get("prazo_fatal"):
        ficha.append("Prazo fatal: %s" % fmt_br(t["prazo_fatal"]))
    elif t.get("prazo_interno"):
        ficha.append("Prazo: %s" % fmt_br(t["prazo_interno"]))
    elif t.get("data"):
        ficha.append("Data: %s" % fmt_br(t["data"]))
    quem = (t.get("criado_por") or "").strip()
    if quem and quem.upper() != "SISTEMA":
        ficha.append("Aberta por: %s" % quem)
    if ficha:
        l += [""] + ficha
    l += ["", SISTEMA % t["id"]]
    return "\n".join(l)


def mensagem_varias(ts):
    l = [((NOME + ", e") if NOME else "E") + "ntraram %d tarefas para o financeiro:" % len(ts), ""]
    for i, t in enumerate(ts, 1):
        titulo = limpa(t.get("titulo") or t.get("tipo"), 90)
        prazo = t.get("prazo_fatal") or t.get("prazo_interno")
        l.append("%d) %s - %s%s" % (i, _cabeca(t), titulo,
                                    (" (prazo %s)" % fmt_br(prazo)) if prazo else ""))
        l.append("   " + SISTEMA % t["id"])
    l += ["", "Todas estao no sistema, aba Tarefas."]
    return "\n".join(l)


# ---------------------------------------------------------------------- main

def main():
    executar = "--executar" in sys.argv
    if not USUARIO:
        log("sem usuario do financeiro (papel 'financeiro' na equipe.json ou AVISO_FIN_USUARIO_ID): nada a fazer.")
        return 0
    c = conectar()
    try:
        tem = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                       "AND name IN ('tarefas','tarefa_responsaveis')")}
        if len(tem) < 2:
            # sem as tabelas do modulo Tarefas nao cria nada: a selagem da 1a vez fica para quando existirem
            log("tabelas de Tarefas ainda nao existem neste banco: nada a fazer.")
            return 0
        nova = primeira_vez(c)
        if nova:
            n = selar(c)
            log("TABELA CRIADA AGORA: selei %d tarefa(s) que ja existiam como "
                "'passado'. Nada antigo sera disparado." % n)
        if "--selar" in sys.argv:
            log("selei %d tarefa(s) nao avisada(s). Nada enviado." % selar(c))
            return 0

        tel, de_onde = telefone_do_financeiro(c)
        fila = pendentes(c)
        if not fila:
            log("nenhuma tarefa nova para o financeiro.")
            return 0

        log("%d tarefa(s) nova(s) para o financeiro: %s"
            % (len(fila), ", ".join("#%s %s" % (t["id"], t.get("tipo")) for t in fila[:12])))

        if not tel:
            log("SEM TELEFONE do financeiro (%s). Nada enviado - as tarefas ficam na "
                "fila. Cadastre o WhatsApp em RH > Colaboradores (ou defina "
                "AVISO_FIN_TELEFONE) e o aviso comeca sozinho." % de_onde)
            return 0

        if not no_horario() and "--agora" not in sys.argv:
            log("fora da janela de %sh-%sh: %d tarefa(s) esperam a proxima rodada."
                % (HORA_DE, HORA_ATE, len(fila)))
            return 0

        lote = fila[:LIMITE]
        texto = mensagem_uma(lote[0]) if len(lote) == 1 else mensagem_varias(lote)
        log("destino %s (%s) | %d tarefa(s) nesta mensagem" % (tel, de_onde, len(lote)))
        print("-" * 60 + "\n" + texto + "\n" + "-" * 60, flush=True)

        if not executar:
            log("SIMULACAO - nada enviado. Rode com --executar para mandar.")
            return 0

        import wa_dapi
        ok, info = wa_dapi.enviar_texto(tel, texto)
        agora_iso = agora().isoformat(timespec="seconds")
        c.executemany(
            "INSERT OR REPLACE INTO aviso_tarefa_fin "
            "(tarefa_id, telefone, status, info, criado_em) VALUES (?,?,?,?,?)",
            [(t["id"], tel, "enviado" if ok else "erro", str(info)[:200], agora_iso)
             for t in lote])
        c.commit()
        log("%s: %s" % ("ENVIADO" if ok else "FALHOU", str(info)[:160]))
        return 0 if ok else 1
    finally:
        c.close()


if __name__ == "__main__":
    sys.exit(main())
