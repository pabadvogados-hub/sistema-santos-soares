"""
CAIXA DE SUGESTOES e FEEDBACKS da equipe.

Duas abas novas dentro do RH, abertas a todos os logins da equipe:

1. Sugestoes de melhoria, em duas categorias:
   - "trabalho": rotina, processos, ambiente, atendimento;
   - "sistema": o proprio sistema do escritorio.
   O mural e aberto: todo mundo ve todas as sugestoes e pode apoiar (+1).
   A gestao (papel admin) muda a situacao e responde.

2. Feedback espontaneo, para a gestao ou para um colega:
   - quem recebe ve, marca como lido e pode responder;
   - quem enviou acompanha o que mandou;
   - a gestao (admin) ve todos, inclusive os entre colegas. A tela avisa isso
     no formulario, para ninguem achar que e conversa privada.

Anonimo: o autor fica gravado (para a propria pessoa acompanhar o que mandou),
mas NUNCA sai na API para outra pessoa, nem para o admin. A tela diz isso.

Em arquivo separado de proposito: o routers/rh.py segue intacto.
"""
import sqlite3
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..deps import usuario_atual

router = APIRouter(prefix="/api/rh", tags=["rh"])

_DB = str(Path(__file__).resolve().parents[2] / "sistema_esc.db")

CATEGORIAS = ("trabalho", "sistema")
STATUS_SUGESTAO = ("nova", "analise", "aprovada", "andamento", "feita", "recusada")
TIPOS_FEEDBACK = ("elogio", "construtivo", "outro")

DDL = [
    """CREATE TABLE IF NOT EXISTS rh_sugestoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        categoria TEXT NOT NULL, titulo TEXT NOT NULL, texto TEXT,
        anonima INTEGER DEFAULT 0, autor_usuario_id INTEGER, autor_nome TEXT,
        status TEXT DEFAULT 'nova', resposta TEXT, respondido_por TEXT, respondido_em REAL,
        criado_em REAL, atualizado_em REAL)""",
    """CREATE TABLE IF NOT EXISTS rh_sugestoes_apoios (
        sugestao_id INTEGER NOT NULL, usuario_id INTEGER NOT NULL, criado_em REAL,
        PRIMARY KEY (sugestao_id, usuario_id))""",
    """CREATE TABLE IF NOT EXISTS rh_feedbacks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo TEXT NOT NULL, para_gestao INTEGER DEFAULT 0, para_usuario_id INTEGER, para_nome TEXT,
        texto TEXT NOT NULL, anonimo INTEGER DEFAULT 0, autor_usuario_id INTEGER, autor_nome TEXT,
        lido_em REAL, lido_por TEXT, resposta TEXT, respondido_por TEXT, respondido_em REAL,
        criado_em REAL)""",
    "CREATE INDEX IF NOT EXISTS ix_rh_feedbacks_para ON rh_feedbacks (para_usuario_id)",
    "CREATE INDEX IF NOT EXISTS ix_rh_feedbacks_autor ON rh_feedbacks (autor_usuario_id)",
]


def _con():
    c = sqlite3.connect(_DB, timeout=30)
    c.row_factory = sqlite3.Row
    for d in DDL:
        c.execute(d)
    return c


def _admin(user):
    return (getattr(user, "papel", "") or "") == "admin"


def _nome(user):
    return getattr(user, "nome", None) or getattr(user, "email", None) or "Colaborador"


def _texto(s, campo, maximo, obrigatorio=True):
    s = (s or "").strip()
    if obrigatorio and not s:
        raise HTTPException(400, f"Escreva {campo}.")
    if len(s) > maximo:
        raise HTTPException(400, f"{campo.capitalize()} passou de {maximo} caracteres.")
    return s or None


# ======================================================================
# SUGESTOES
# ======================================================================

class SugestaoIn(BaseModel):
    categoria: str
    titulo: str
    texto: Optional[str] = None
    anonima: bool = False


class SituacaoIn(BaseModel):
    status: str
    resposta: Optional[str] = None


def _sugestao_saida(r, user, apoios, apoiei):
    minha = r["autor_usuario_id"] == user.id
    return {
        "id": r["id"], "categoria": r["categoria"], "titulo": r["titulo"], "texto": r["texto"],
        "anonima": bool(r["anonima"]),
        # anonima: nem o admin ve quem foi; so a propria pessoa
        "autor": ("Você" if minha else ("Anônimo" if r["anonima"] else r["autor_nome"])),
        "minha": minha,
        "status": r["status"], "resposta": r["resposta"], "respondido_por": r["respondido_por"],
        "respondido_em": r["respondido_em"], "criado_em": r["criado_em"],
        "apoios": apoios, "apoiei": apoiei,
    }


@router.get("/sugestoes")
def listar_sugestoes(user=Depends(usuario_atual)):
    c = _con()
    try:
        linhas = c.execute("SELECT * FROM rh_sugestoes ORDER BY criado_em DESC").fetchall()
        apoios = {}
        meus = set()
        for a in c.execute("SELECT sugestao_id, usuario_id FROM rh_sugestoes_apoios").fetchall():
            apoios[a["sugestao_id"]] = apoios.get(a["sugestao_id"], 0) + 1
            if a["usuario_id"] == user.id:
                meus.add(a["sugestao_id"])
        return {
            "admin": _admin(user),
            "sugestoes": [_sugestao_saida(r, user, apoios.get(r["id"], 0), r["id"] in meus) for r in linhas],
        }
    finally:
        c.close()


@router.post("/sugestoes")
def criar_sugestao(dados: SugestaoIn, user=Depends(usuario_atual)):
    if dados.categoria not in CATEGORIAS:
        raise HTTPException(400, "Categoria invalida (trabalho ou sistema).")
    titulo = _texto(dados.titulo, "o título", 140)
    texto = _texto(dados.texto, "a descrição", 4000, obrigatorio=False)
    agora = time.time()
    c = _con()
    try:
        cur = c.execute(
            "INSERT INTO rh_sugestoes (categoria, titulo, texto, anonima, autor_usuario_id, autor_nome, "
            "status, criado_em, atualizado_em) VALUES (?,?,?,?,?,?, 'nova', ?, ?)",
            (dados.categoria, titulo, texto, 1 if dados.anonima else 0, user.id, _nome(user), agora, agora))
        c.commit()
        return {"ok": True, "id": cur.lastrowid}
    finally:
        c.close()


@router.post("/sugestoes/{sid}/apoiar")
def apoiar_sugestao(sid: int, user=Depends(usuario_atual)):
    """Liga e desliga o +1 de quem clica."""
    c = _con()
    try:
        if not c.execute("SELECT 1 FROM rh_sugestoes WHERE id=?", (sid,)).fetchone():
            raise HTTPException(404, "Sugestao nao encontrada")
        ja = c.execute("SELECT 1 FROM rh_sugestoes_apoios WHERE sugestao_id=? AND usuario_id=?",
                       (sid, user.id)).fetchone()
        if ja:
            c.execute("DELETE FROM rh_sugestoes_apoios WHERE sugestao_id=? AND usuario_id=?", (sid, user.id))
        else:
            c.execute("INSERT INTO rh_sugestoes_apoios (sugestao_id, usuario_id, criado_em) VALUES (?,?,?)",
                      (sid, user.id, time.time()))
        c.commit()
        return {"ok": True, "apoiei": not ja}
    finally:
        c.close()


@router.post("/sugestoes/{sid}/situacao")
def mudar_situacao(sid: int, dados: SituacaoIn, user=Depends(usuario_atual)):
    if not _admin(user):
        raise HTTPException(403, "So a gestao muda a situacao da sugestao")
    if dados.status not in STATUS_SUGESTAO:
        raise HTTPException(400, "Situacao invalida")
    resposta = _texto(dados.resposta, "a resposta", 4000, obrigatorio=False)
    c = _con()
    try:
        r = c.execute("SELECT resposta FROM rh_sugestoes WHERE id=?", (sid,)).fetchone()
        if not r:
            raise HTTPException(404, "Sugestao nao encontrada")
        agora = time.time()
        if resposta is not None:
            c.execute("UPDATE rh_sugestoes SET status=?, resposta=?, respondido_por=?, respondido_em=?, "
                      "atualizado_em=? WHERE id=?", (dados.status, resposta, _nome(user), agora, agora, sid))
        else:  # so mudou a situacao: a resposta que ja existia fica
            c.execute("UPDATE rh_sugestoes SET status=?, atualizado_em=? WHERE id=?", (dados.status, agora, sid))
        c.commit()
        return {"ok": True}
    finally:
        c.close()


@router.delete("/sugestoes/{sid}")
def apagar_sugestao(sid: int, user=Depends(usuario_atual)):
    """Admin apaga qualquer uma; o autor so a sua, enquanto ninguem respondeu."""
    c = _con()
    try:
        r = c.execute("SELECT autor_usuario_id, status, resposta FROM rh_sugestoes WHERE id=?", (sid,)).fetchone()
        if not r:
            raise HTTPException(404, "Sugestao nao encontrada")
        if not _admin(user):
            if r["autor_usuario_id"] != user.id:
                raise HTTPException(403, "Voce so pode apagar a sua propria sugestao")
            if r["status"] != "nova" or r["resposta"]:
                raise HTTPException(400, "A gestao ja mexeu nesta sugestao; ela nao pode mais ser apagada")
        c.execute("DELETE FROM rh_sugestoes_apoios WHERE sugestao_id=?", (sid,))
        c.execute("DELETE FROM rh_sugestoes WHERE id=?", (sid,))
        c.commit()
        return {"ok": True}
    finally:
        c.close()


# ======================================================================
# FEEDBACKS
# ======================================================================

class FeedbackIn(BaseModel):
    para: str                 # "gestao" ou o id do usuario (login) do colega
    tipo: str = "elogio"
    texto: str
    anonimo: bool = False


class RespostaIn(BaseModel):
    resposta: str


def _destinatarios(c, user):
    """Colegas que tem login e nao estao desligados (a ficha de RH e a lista da equipe)."""
    try:
        linhas = c.execute(
            "SELECT usuario_id, nome FROM rh_colaboradores WHERE usuario_id IS NOT NULL "
            "AND COALESCE(status,'ativo') != 'desligado' ORDER BY nome").fetchall()
    except sqlite3.OperationalError:  # RH nunca aberto: tabela ainda nao existe
        linhas = []
    return [{"id": r["usuario_id"], "nome": r["nome"]} for r in linhas if r["usuario_id"] != user.id]


def _pode_receber(r, user):
    """Quem responde/marca lido: o colega destinatario; feedback a gestao, qualquer admin."""
    if r["para_gestao"]:
        return _admin(user)
    return r["para_usuario_id"] == user.id


def _feedback_saida(r, user):
    meu = r["autor_usuario_id"] == user.id
    return {
        "id": r["id"], "tipo": r["tipo"], "texto": r["texto"], "anonimo": bool(r["anonimo"]),
        "para": "Gestão" if r["para_gestao"] else (r["para_nome"] or "—"),
        "para_gestao": bool(r["para_gestao"]),
        "de": "Você" if meu else ("Anônimo" if r["anonimo"] else r["autor_nome"]),
        "enviado_por_mim": meu,
        "recebido_por_mim": (not meu) and _pode_receber(r, user),
        "lido_em": r["lido_em"], "lido_por": r["lido_por"],
        "resposta": r["resposta"], "respondido_por": r["respondido_por"], "respondido_em": r["respondido_em"],
        "criado_em": r["criado_em"],
    }


@router.get("/feedbacks")
def listar_feedbacks(user=Depends(usuario_atual)):
    c = _con()
    try:
        admin = _admin(user)
        if admin:
            linhas = c.execute("SELECT * FROM rh_feedbacks ORDER BY criado_em DESC").fetchall()
        else:
            linhas = c.execute(
                "SELECT * FROM rh_feedbacks WHERE autor_usuario_id=? OR (para_gestao=0 AND para_usuario_id=?) "
                "ORDER BY criado_em DESC", (user.id, user.id)).fetchall()
        itens = [_feedback_saida(r, user) for r in linhas]
        return {
            "admin": admin,
            "feedbacks": itens,
            "nao_lidos": sum(1 for i in itens if i["recebido_por_mim"] and not i["lido_em"]),
            "destinatarios": _destinatarios(c, user),
        }
    finally:
        c.close()


@router.post("/feedbacks")
def enviar_feedback(dados: FeedbackIn, user=Depends(usuario_atual)):
    if dados.tipo not in TIPOS_FEEDBACK:
        raise HTTPException(400, "Tipo invalido")
    texto = _texto(dados.texto, "o feedback", 4000)
    c = _con()
    try:
        para_gestao, para_id, para_nome = 0, None, None
        if dados.para == "gestao":
            para_gestao = 1
        else:
            try:
                para_id = int(dados.para)
            except (TypeError, ValueError):
                raise HTTPException(400, "Escolha para quem vai o feedback")
            if para_id == user.id:
                raise HTTPException(400, "O feedback e para outra pessoa")
            alvo = next((d for d in _destinatarios(c, user) if d["id"] == para_id), None)
            if not alvo:
                raise HTTPException(404, "Colega nao encontrado na equipe")
            para_nome = alvo["nome"]
        cur = c.execute(
            "INSERT INTO rh_feedbacks (tipo, para_gestao, para_usuario_id, para_nome, texto, anonimo, "
            "autor_usuario_id, autor_nome, criado_em) VALUES (?,?,?,?,?,?,?,?,?)",
            (dados.tipo, para_gestao, para_id, para_nome, texto, 1 if dados.anonimo else 0,
             user.id, _nome(user), time.time()))
        c.commit()
        return {"ok": True, "id": cur.lastrowid}
    finally:
        c.close()


def _feedback(c, fid):
    r = c.execute("SELECT * FROM rh_feedbacks WHERE id=?", (fid,)).fetchone()
    if not r:
        raise HTTPException(404, "Feedback nao encontrado")
    return r


@router.post("/feedbacks/{fid}/lido")
def marcar_lido(fid: int, user=Depends(usuario_atual)):
    c = _con()
    try:
        r = _feedback(c, fid)
        if not _pode_receber(r, user) or r["autor_usuario_id"] == user.id:
            raise HTTPException(403, "Este feedback nao foi enviado para voce")
        if not r["lido_em"]:
            c.execute("UPDATE rh_feedbacks SET lido_em=?, lido_por=? WHERE id=?", (time.time(), _nome(user), fid))
            c.commit()
        return {"ok": True}
    finally:
        c.close()


@router.post("/feedbacks/{fid}/responder")
def responder_feedback(fid: int, dados: RespostaIn, user=Depends(usuario_atual)):
    resposta = _texto(dados.resposta, "a resposta", 4000)
    c = _con()
    try:
        r = _feedback(c, fid)
        if not _pode_receber(r, user) or r["autor_usuario_id"] == user.id:
            raise HTTPException(403, "Este feedback nao foi enviado para voce")
        agora = time.time()
        c.execute("UPDATE rh_feedbacks SET resposta=?, respondido_por=?, respondido_em=?, "
                  "lido_em=COALESCE(lido_em, ?), lido_por=COALESCE(lido_por, ?) WHERE id=?",
                  (resposta, _nome(user), agora, agora, _nome(user), fid))
        c.commit()
        return {"ok": True}
    finally:
        c.close()


@router.delete("/feedbacks/{fid}")
def apagar_feedback(fid: int, user=Depends(usuario_atual)):
    """Admin apaga qualquer um (moderacao); quem enviou, so o seu e enquanto nao foi lido."""
    c = _con()
    try:
        r = _feedback(c, fid)
        if not _admin(user):
            if r["autor_usuario_id"] != user.id:
                raise HTTPException(403, "Voce so pode apagar o feedback que voce enviou")
            if r["lido_em"]:
                raise HTTPException(400, "Este feedback ja foi lido e nao pode mais ser apagado")
        c.execute("DELETE FROM rh_feedbacks WHERE id=?", (fid,))
        c.commit()
        return {"ok": True}
    finally:
        c.close()


@router.get("/melhorias/resumo")
def resumo(user=Depends(usuario_atual)):
    """Numeros das bolinhas das abas: sugestoes novas (gestao) e feedbacks nao lidos."""
    c = _con()
    try:
        admin = _admin(user)
        novas = c.execute("SELECT COUNT(*) FROM rh_sugestoes WHERE status='nova'").fetchone()[0] if admin else 0
        if admin:
            nl = c.execute("SELECT COUNT(*) FROM rh_feedbacks WHERE lido_em IS NULL AND autor_usuario_id != ? "
                           "AND (para_gestao=1 OR para_usuario_id=?)", (user.id, user.id)).fetchone()[0]
        else:
            nl = c.execute("SELECT COUNT(*) FROM rh_feedbacks WHERE lido_em IS NULL AND para_gestao=0 "
                           "AND para_usuario_id=? AND autor_usuario_id != ?", (user.id, user.id)).fetchone()[0]
        return {"sugestoes_novas": novas, "feedbacks_nao_lidos": nl}
    finally:
        c.close()
