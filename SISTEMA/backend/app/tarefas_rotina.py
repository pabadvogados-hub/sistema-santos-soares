# -*- coding: utf-8 -*-
"""TAREFAS DE ROTINA (recorrentes).

- repete todo dia util, toda semana (dias escolhidos, seg a sex) ou todo mes (dia 1 a 28);
- sabado, domingo e feriado pulam para o proximo dia util (calendario do prazo
  interno: feriados nacionais) e as ferias coletivas da equipe tambem nao geram;
- nasce as 6h do dia como tarefa comum (origem 'rotina', selo ROTINA na tela);
- nao concluida ACUMULA: a do dia seguinte nasce e a anterior continua aberta;
- cada pessoa cadastra para si; para outra pessoa so admin e a coordenacao
  (papel 'coordenacao' da juridico/equipe.json ou TAREFAS_COORDENACAO_IDS no .env).

Idempotente: a tarefa leva origem='rotina' e origem_ref='<rotina>:<AAAA-MM-DD>'.
O indice UNIQUE(origem, origem_ref, tipo) da tabela tarefas impede duplicar.

Uso (cron as 6h, todo dia; so gera em dia util):
  python -m app.tarefas_rotina gerar               (grava)
  python -m app.tarefas_rotina gerar --simular     (so mostra)
  python -m app.tarefas_rotina gerar --data 2026-11-16
"""
import json
import os
import re
import sqlite3
import sys
import time
from datetime import date, timedelta
from pathlib import Path

from .controladoria_motor import feriados as FER

_DB = str(Path(__file__).resolve().parents[1] / "sistema_esc.db")

FREQUENCIAS = ("diaria", "semanal", "mensal")
NOMES_DIA = {1: "segunda", 2: "terça", 3: "quarta", 4: "quinta", 5: "sexta"}
# Coordenacao que pode criar rotina para outra pessoa, alem do papel admin.
# Vem da configuracao, nunca de id fixo: papel 'coordenacao' na juridico/equipe.json
# e/ou TAREFAS_COORDENACAO_IDS=5,7 no config/.env.
def _coordenacao_ids():
    ids = {int(x) for x in re.findall(r"\d+", os.environ.get("TAREFAS_COORDENACAO_IDS", ""))}
    try:
        from .juridico import equipe as _EQ
        if "coordenacao" in (_EQ.PAPEIS or {}):
            p = _EQ.pessoa_do_papel("coordenacao")
            if p.get("id"):
                ids.add(int(p["id"]))
    except Exception:
        pass
    return ids


COORDENACAO_IDS = _coordenacao_ids()

DDL = """
CREATE TABLE IF NOT EXISTS tarefa_rotinas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo TEXT NOT NULL,
    tipo TEXT NOT NULL,
    descricao TEXT,
    prioridade TEXT DEFAULT 'normal',
    responsaveis TEXT NOT NULL,
    frequencia TEXT NOT NULL,
    dias_semana TEXT,
    dia_mes INTEGER,
    inicio TEXT NOT NULL,
    fim TEXT,
    ativa INTEGER DEFAULT 1,
    criado_por TEXT,
    criado_por_id INTEGER,
    criado_em REAL,
    atualizado_em REAL,
    ultima_geracao TEXT
)
"""


def garantir(c):
    c.execute(DDL)


def pode_para_outros(papel, usuario_id):
    return papel == "admin" or usuario_id in COORDENACAO_IDS


def _d(v):
    if v is None or v == "":
        return None
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def dia_util(d):
    """Dia em que rotina nasce: seg-sex, sem feriado nacional, fora das ferias coletivas."""
    return FER.dia_util_interno(d) and not FER.ferias_equipe(d)


def proximo_util(d):
    """A propria data se for util; senao o proximo dia util."""
    while not dia_util(d):
        d += timedelta(days=1)
    return d


def _dias(r):
    v = r.get("dias_semana")
    if isinstance(v, str):
        v = json.loads(v or "[]")
    return sorted({int(x) for x in (v or []) if 1 <= int(x) <= 5})


def _alvo_do_mes(ano, mes, dia_mes):
    return proximo_util(date(ano, mes, dia_mes))


def ocorre_em(r, d):
    """A rotina `r` (dict) gera tarefa no dia `d`?"""
    d = _d(d)
    ini, fim = _d(r.get("inicio")), _d(r.get("fim"))
    if not d or not ini or d < ini or (fim and d > fim) or not dia_util(d):
        return False
    freq = r.get("frequencia")
    if freq == "diaria":
        return True
    if freq == "semanal":
        dias = _dias(r)
        # o dia marcado que caiu em feriado vai para o proximo dia util: olha os 14 dias anteriores
        for k in range(0, 15):
            x = d - timedelta(days=k)
            if x < ini:
                break
            if x.isoweekday() in dias and proximo_util(x) == d:
                return True
        return False
    if freq == "mensal":
        n = int(r.get("dia_mes") or 0)
        if not 1 <= n <= 28:
            return False
        for ano, mes in ((d.year, d.month), ((d.year - 1, 12) if d.month == 1 else (d.year, d.month - 1))):
            base = date(ano, mes, n)
            if base >= ini and _alvo_do_mes(ano, mes, n) == d:
                return True
        return False
    return False


def primeiro_dia_de_previa(agora=None):
    """Depois das 6h a geracao do dia ja passou: a proxima tarefa so pode nascer amanha."""
    from datetime import datetime
    agora = agora or datetime.now()
    return agora.date() + timedelta(days=1) if agora.hour >= 6 else agora.date()


def proximas(r, a_partir, n=6, limite_dias=400):
    out, d = [], _d(a_partir)
    for _ in range(limite_dias):
        if len(out) >= n:
            break
        if ocorre_em(r, d):
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def descrever(r):
    freq = r.get("frequencia")
    if freq == "diaria":
        return "Todo dia útil"
    if freq == "semanal":
        nomes = [NOMES_DIA[x] for x in _dias(r)]
        return "Toda " + (", ".join(nomes[:-1]) + " e " + nomes[-1] if len(nomes) > 1 else (nomes[0] if nomes else "?"))
    if freq == "mensal":
        return "Todo dia %s do mês" % r.get("dia_mes")
    return freq or ""


def validar(dados):
    """Confere o cadastro. Devolve a mensagem de erro ou None."""
    if not (dados.get("titulo") or "").strip():
        return "Escreva o título da rotina"
    if not (dados.get("tipo") or "").strip():
        return "Escolha o tipo da tarefa"
    if dados.get("frequencia") not in FREQUENCIAS:
        return "Escolha como a rotina repete"
    if dados.get("frequencia") == "semanal":
        brutos = dados.get("dias_semana")
        if isinstance(brutos, str):
            brutos = json.loads(brutos or "[]")
        try:
            if any(not 1 <= int(x) <= 5 for x in (brutos or [])):
                return "Os dias da semana vão de segunda (1) a sexta (5)"
        except (TypeError, ValueError):
            return "Dia da semana inválido"
        if not _dias(dados):
            return "Marque pelo menos um dia da semana"
    if dados.get("frequencia") == "mensal":
        try:
            n = int(dados.get("dia_mes") or 0)
        except (TypeError, ValueError):
            n = 0
        if not 1 <= n <= 28:
            return "O dia do mês vai de 1 a 28"
    try:
        ini = _d(dados.get("inicio"))
        fim = _d(dados.get("fim"))
    except ValueError:
        return "Data inválida"
    if not ini:
        return "Informe quando a rotina começa"
    if fim and fim < ini:
        return "O fim não pode ser antes do início"
    if not dados.get("responsaveis"):
        return "Escolha quem faz"
    return None


def _ja_existe(c, rid, dia, tipo=None):
    """Uma tarefa por rotina por dia, mesmo que o tipo da rotina mude no meio do dia (fiscal, 13/11)."""
    return c.execute("SELECT id FROM tarefas WHERE origem='rotina' AND origem_ref=?",
                     ("%s:%s" % (rid, dia),)).fetchone()


def gerar_uma(c, r, dia):
    """Cria a tarefa da rotina `r` no dia `dia` (sem commit). Devolve o id ou None se ja existia."""
    dia = _d(dia).isoformat()
    if _ja_existe(c, r["id"], dia, r["tipo"]):
        return None
    agora = time.time()
    desc = (r.get("descricao") or "").strip()
    rodape = "Tarefa de rotina (%s). Nasce sozinha às 6h; se não for concluída, continua aberta." % descrever(r)
    cur = c.execute(
        "INSERT INTO tarefas (tipo, titulo, descricao, data, prazo_interno, prioridade, status, "
        "origem, origem_ref, criado_por, criado_em, atualizado_em, privada) "
        "VALUES (?,?,?,?,?,?,'aberta','rotina',?,?,?,?,0)",
        (r["tipo"], r["titulo"], (desc + "\n\n" if desc else "") + rodape, dia, dia,
         r.get("prioridade") or "normal", "%s:%s" % (r["id"], dia),
         "Rotina #%s" % r["id"], agora, agora))
    tid = cur.lastrowid
    resp = r["responsaveis"]
    if isinstance(resp, str):
        resp = json.loads(resp or "[]")
    for p in resp:
        c.execute("INSERT INTO tarefa_responsaveis (tarefa_id, usuario_id, nome, importante, urgente) "
                  "VALUES (?,?,?,?,?)", (tid, p.get("usuario_id"), p.get("nome"),
                                         1 if (r.get("prioridade") == "importante") else 0,
                                         1 if (r.get("prioridade") == "urgente") else 0))
    c.execute("UPDATE tarefa_rotinas SET ultima_geracao=? WHERE id=?", (dia, r["id"]))
    return tid


def gerar(c, dia, simular=False):
    """Gera as tarefas de todas as rotinas ativas que ocorrem em `dia`. Uma transacao por rotina."""
    garantir(c)
    dia = _d(dia)
    feitas, puladas = [], []
    if not dia_util(dia):
        return {"dia": dia.isoformat(), "dia_util": False, "criadas": [], "ja_existiam": []}
    for row in c.execute("SELECT * FROM tarefa_rotinas WHERE ativa=1 ORDER BY id").fetchall():
        r = dict(row)
        if not ocorre_em(r, dia):
            continue
        if simular:
            (puladas if _ja_existe(c, r["id"], dia.isoformat(), r["tipo"]) else feitas).append(r["id"])
            continue
        try:
            tid = gerar_uma(c, r, dia)
            c.commit()
        except sqlite3.IntegrityError:
            c.rollback()
            tid = None
        (feitas if tid else puladas).append(tid or r["id"])
    return {"dia": dia.isoformat(), "dia_util": True, "criadas": feitas, "ja_existiam": puladas}


def _main(argv):
    if not argv or argv[0] != "gerar":
        print(__doc__)
        return 2
    simular = "--simular" in argv
    dia = date.today()
    if "--data" in argv:
        dia = _d(argv[argv.index("--data") + 1])
    c = sqlite3.connect(_DB, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        out = gerar(c, dia, simular=simular)
    finally:
        c.close()
    print(time.strftime("%Y-%m-%d %H:%M:%S"), ("SIMULACAO " if simular else "") + json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
