"""EVENTOS DO PAINEL DO GESTOR (aba "Meus agentes trabalhando").

Cada linha da tabela painel_eventos é um passo REAL de trabalho, nunca simulado:
  - o middleware do main_vps.py grava início e fim das chamadas de trabalho da API
    (gerar peça, mandar mensagem, cobrança, tarefa...);
  - os scripts agendados do SYNC podem marcar início e fim com:

        import sys; sys.path.insert(0, "/opt/escritorio/SISTEMA/backend")
        from app.painel_eventos import evento
        with evento("renatinho", alvo="asaas", texto="régua de cobrança"):
            ...  # o trabalho de sempre

Tudo aqui é à prova de falha: se o banco estiver ocupado ou a tabela não puder ser criada,
registrar() devolve None e o trabalho segue normalmente.

Campos: id, em (UTC ISO), quem (id da pessoa do escritório: lua, neo, agatha...), tipo
(inicio | passo | fim), passo (estante | porta | mesa | revisao | base), alvo, texto, usuario (e-mail).
"""
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

TIPOS = ("inicio", "passo", "fim")
PASSOS = ("estante", "porta", "mesa", "revisao", "base", "")

_criada: set[str] = set()
_trava = threading.Lock()


def caminho_db() -> str:
    """Mesmo banco do sistema: o DATABASE_URL do app (quando importado pelo backend),
    senão SISTEMA_DB (scripts do SYNC), senão o caminho padrão da VPS."""
    url = ""
    try:
        from .config import settings  # dentro do backend
        url = settings.DATABASE_URL or ""
    except Exception:
        url = os.getenv("DATABASE_URL", "")
    if url.startswith("sqlite") and ":///" in url:
        p = url.split(":///", 1)[1]
        return str(Path(p).resolve()) if p else ""
    return os.getenv("SISTEMA_DB") or "/opt/escritorio/SISTEMA/backend/sistema_esc.db"


def _con() -> sqlite3.Connection:
    db = caminho_db()
    con = sqlite3.connect(db, timeout=5)
    if db not in _criada:
        with _trava:
            con.execute(
                "CREATE TABLE IF NOT EXISTS painel_eventos ("
                " id INTEGER PRIMARY KEY AUTOINCREMENT,"
                " em TEXT NOT NULL,"
                " quem TEXT NOT NULL,"
                " tipo TEXT NOT NULL,"
                " passo TEXT DEFAULT '',"
                " alvo TEXT DEFAULT '',"
                " texto TEXT DEFAULT '',"
                " usuario TEXT DEFAULT '')"
            )
            con.execute("CREATE INDEX IF NOT EXISTS ix_painel_eventos_quem ON painel_eventos(quem)")
            con.commit()
            _criada.add(db)
    return con


def registrar(quem: str, tipo: str, passo: str = "", alvo: str = "", texto: str = "", usuario: str = ""):
    """Grava um evento. Nunca levanta exceção; devolve o id ou None."""
    try:
        tipo = tipo if tipo in TIPOS else "passo"
        passo = passo if passo in PASSOS else ""
        con = _con()
        try:
            cur = con.execute(
                "INSERT INTO painel_eventos (em, quem, tipo, passo, alvo, texto, usuario) VALUES (?,?,?,?,?,?,?)",
                (datetime.now(timezone.utc).isoformat(timespec="seconds"), str(quem or "?")[:40], tipo,
                 passo, str(alvo or "")[:80], str(texto or "")[:200], str(usuario or "")[:120]),
            )
            con.commit()
            return cur.lastrowid
        finally:
            con.close()
    except Exception:
        return None


@contextmanager
def evento(quem: str, alvo: str = "", texto: str = "", passo: str = "mesa", usuario: str = ""):
    """Marca início e fim de um trabalho. O trabalho roda igual mesmo se o registro falhar."""
    registrar(quem, "inicio", passo, alvo, texto, usuario)
    ok = False
    try:
        yield
        ok = True
    finally:
        registrar(quem, "fim", "base" if ok else "", alvo, (texto + (" (ok)" if ok else " (falhou)")).strip(), usuario)


def listar(desde: int = 0, limite: int = 200, quem_permitidos=None) -> list[dict]:
    """Eventos com id > desde (mais antigos primeiro). quem_permitidos=None = todos."""
    try:
        con = _con()
        try:
            con.row_factory = sqlite3.Row
            sql = "SELECT id, em, quem, tipo, passo, alvo, texto, usuario FROM painel_eventos WHERE id > ?"
            args: list = [int(desde or 0)]
            if quem_permitidos is not None:
                q = list(quem_permitidos)
                if not q:
                    return []
                sql += " AND quem IN (%s)" % ",".join("?" * len(q))
                args += q
            if not desde:
                # primeira carga: só os últimos, para não despejar o histórico inteiro
                sql = ("SELECT * FROM (" + sql + " ORDER BY id DESC LIMIT ?) ORDER BY id")
                args.append(int(limite))
            else:
                sql += " ORDER BY id LIMIT ?"
                args.append(int(limite))
            return [dict(r) for r in con.execute(sql, args).fetchall()]
        finally:
            con.close()
    except Exception:
        return []
