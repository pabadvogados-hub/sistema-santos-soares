"""
FINANCEIRO - dia a dia: Agendado/Pago, anexos, cobranca em 1 clique e tarefa -> despesa paga.

Router ADITIVO: nao altera fin.py, fin_rotinas.py, fin_extras.py nem tarefas.py. So acrescenta
colunas (ALTER TABLE idempotente) e tabelas novas.

  POST /api/fin/lancamentos/{id}/agendar          caixinha "Agendado" (+ data do agendamento)
  GET  /api/fin/lancamentos/{id}/anexos           boleto, comprovante, guia...
  POST /api/fin/lancamentos/{id}/anexos           anexar (multipart: arquivo, tipo)
  POST /api/fin/anexos/contagem                   {ids:[...]} -> {id: n} para o clipe da lista
  GET  /api/fin/anexos/{aid}/arquivo              baixar
  DELETE /api/fin/anexos/{aid}                    tirar (logico: o arquivo fica no disco)

  GET  /api/fin/cobranca/previa                   quem recebe cobranca, com o boleto do Asaas
  POST /api/fin/cobranca/enviar                   manda (WhatsApp + e-mail), 1 mensagem por cliente
  GET  /api/fin/cobranca/envios/{id}              historico de envios do lancamento

  GET  /api/fin/tarefa/{tid}                      o que o financeiro ja fez nesta tarefa
  POST /api/fin/tarefa/{tid}/concluir             comprovante + baixa da despesa + conclui a tarefa

Agendar e anexar nao marcam editado_local (a copia de um sistema externo, se houver, so
reescreve as colunas dela). Editar valor/data/descricao continua pelo PATCH do fin.py.

Conta sugerida na tarefa -> despesa: FIN_CONTA_PADRAO_TAREFA (trecho do nome da conta, ex.:
"BANCO X"); vazio = a tela pede a conta.
Quem acessa: admin ou quem tem acesso_financeiro.
"""
import mimetypes
import os
import re
import time
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..deps import requer_financeiro
from .fin import BASE_VIVOS, PROJ, _alterar, _cent, _con, _data, _hist, _linha, _mapas, _nome, _schema
from . import fin_envio as EV

router = APIRouter(prefix="/api/fin", tags=["financeiro-proprio"])

ANEXOS_DIR = Path(os.getenv("FIN_ANEXOS_DIR") or (PROJ / "dados" / "fin_anexos"))
MAX_ANEXO = 15 * 1024 * 1024
EXT_OK = {"pdf", "png", "jpg", "jpeg", "webp", "heic", "xml", "txt", "ofx", "csv", "xlsx", "xls", "doc", "docx", "zip"}
TIPOS_ANEXO = ("boleto", "comprovante", "guia", "nota", "outro")
CONTA_PADRAO_TAREFA = (os.getenv("FIN_CONTA_PADRAO_TAREFA") or "").strip().upper()

COLUNAS = {
    "agendado": "INTEGER DEFAULT 0",
    "agendado_para": "TEXT",              # data em que o banco vai debitar
    "agendado_por": "TEXT",
    "agendado_em": "REAL",
    "tarefa_id": "INTEGER",               # tarefa que originou / concluiu este lancamento
}

DDL = [
    """CREATE TABLE IF NOT EXISTS fin_anexos (
        id INTEGER PRIMARY KEY AUTOINCREMENT, lancamento_id INTEGER, tarefa_id INTEGER,
        tipo TEXT, nome TEXT, mime TEXT, tamanho INTEGER, arquivo TEXT,
        por TEXT, em REAL, excluido INTEGER DEFAULT 0, excluido_por TEXT, excluido_em REAL)""",
    "CREATE INDEX IF NOT EXISTS ix_fin_anexo_lanc ON fin_anexos (lancamento_id)",
    "CREATE INDEX IF NOT EXISTS ix_fin_anexo_tarefa ON fin_anexos (tarefa_id)",
]


def _schema_mais(c):
    _schema(c)
    tem = {r[1] for r in c.execute("PRAGMA table_info(fin_lancamentos)")}
    for col, tipo in COLUNAS.items():
        if col not in tem:
            c.execute(f"ALTER TABLE fin_lancamentos ADD COLUMN {col} {tipo}")
    for d in DDL:
        c.execute(d)
    EV.schema(c)
    c.commit()


def _lanc(c, lid):
    r = c.execute("SELECT * FROM fin_lancamentos WHERE id=? AND excluido=0", (lid,)).fetchone()
    if not r:
        raise HTTPException(404, "Lancamento nao encontrado")
    return r


# ==================================================================== AGENDADO
class AgendarIn(BaseModel):
    agendado: bool
    data: Optional[str] = None            # vazio = o proprio vencimento


@router.post("/lancamentos/{lid}/agendar")
def agendar(lid: int, p: AgendarIn, user=Depends(requer_financeiro)):
    c = _con()
    try:
        _schema_mais(c)
        r = _lanc(c, lid)
        if p.agendado:
            quando = _data(p.data, "data do agendamento") or r["vencimento"]
            c.execute("UPDATE fin_lancamentos SET agendado=1, agendado_para=?, agendado_por=?, agendado_em=? "
                      "WHERE id=?", (quando, _nome(user), time.time(), lid))
            _hist(c, lid, "agendado", {"para": quando}, _nome(user))
        else:
            c.execute("UPDATE fin_lancamentos SET agendado=0, agendado_para=NULL WHERE id=?", (lid,))
            _hist(c, lid, "agendamento desfeito", None, _nome(user))
        c.commit()
        contas, cats, centros = _mapas(c)
        return _linha(c.execute("SELECT * FROM fin_lancamentos WHERE id=?", (lid,)).fetchone(),
                      contas, cats, centros)
    finally:
        c.close()


# ==================================================================== ANEXOS
def _anexo_dict(r):
    d = dict(r)
    d.pop("arquivo", None)
    return d


def _gravar_arquivo(c, arq: UploadFile, tipo, lancamento_id, tarefa_id, user):
    nome = os.path.basename(arq.filename or "arquivo")[:180] or "arquivo"
    ext = nome.rsplit(".", 1)[-1].lower() if "." in nome else ""
    if ext not in EXT_OK:
        raise HTTPException(400, "Tipo de arquivo nao aceito (%s). Use PDF, imagem, XML ou planilha." % (ext or "sem extensao"))
    dados = arq.file.read(MAX_ANEXO + 1)
    if len(dados) > MAX_ANEXO:
        raise HTTPException(400, "Arquivo maior que 15 MB")
    if not dados:
        raise HTTPException(400, "Arquivo vazio")
    ANEXOS_DIR.mkdir(parents=True, exist_ok=True)
    chave = uuid.uuid4().hex + "." + ext
    (ANEXOS_DIR / chave).write_bytes(dados)
    tipo = tipo if tipo in TIPOS_ANEXO else "outro"
    cur = c.execute("INSERT INTO fin_anexos (lancamento_id, tarefa_id, tipo, nome, mime, tamanho, arquivo, por, em) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (lancamento_id, tarefa_id, tipo, nome,
                     arq.content_type or mimetypes.guess_type(nome)[0] or "application/octet-stream",
                     len(dados), chave, _nome(user), time.time()))
    if lancamento_id:
        _hist(c, lancamento_id, "anexo", {"tipo": tipo, "nome": nome}, _nome(user))
    return cur.lastrowid


@router.get("/lancamentos/{lid}/anexos")
def anexos(lid: int, user=Depends(requer_financeiro)):
    c = _con()
    try:
        _schema_mais(c)
        return [_anexo_dict(r) for r in c.execute(
            "SELECT * FROM fin_anexos WHERE lancamento_id=? AND excluido=0 ORDER BY id DESC", (lid,))]
    finally:
        c.close()


@router.post("/lancamentos/{lid}/anexos")
def anexar(lid: int, arquivo: UploadFile = File(...), tipo: str = Form("boleto"),
           user=Depends(requer_financeiro)):
    c = _con()
    try:
        _schema_mais(c)
        r = _lanc(c, lid)
        aid = _gravar_arquivo(c, arquivo, tipo, lid, r["tarefa_id"] if "tarefa_id" in r.keys() else None, user)
        c.commit()
        return _anexo_dict(c.execute("SELECT * FROM fin_anexos WHERE id=?", (aid,)).fetchone())
    finally:
        c.close()


class IdsIn(BaseModel):
    ids: List[int] = []


@router.post("/anexos/contagem")
def anexos_contagem(p: IdsIn, user=Depends(requer_financeiro)):
    ids = [int(x) for x in (p.ids or [])][:6000]
    if not ids:
        return {}
    c = _con()
    try:
        _schema_mais(c)
        out = {}
        for i in range(0, len(ids), 900):
            lote = ids[i:i + 900]
            for r in c.execute("SELECT lancamento_id, COUNT(*) FROM fin_anexos WHERE excluido=0 AND lancamento_id IN (%s) "
                               "GROUP BY lancamento_id" % ",".join("?" * len(lote)), lote):
                out[str(r[0])] = r[1]
        return out
    finally:
        c.close()


@router.get("/anexos/{aid}/arquivo")
def anexo_arquivo(aid: int, user=Depends(requer_financeiro)):
    c = _con()
    try:
        _schema_mais(c)
        r = c.execute("SELECT * FROM fin_anexos WHERE id=? AND excluido=0", (aid,)).fetchone()
        if not r:
            raise HTTPException(404, "Anexo nao encontrado")
        caminho = ANEXOS_DIR / r["arquivo"]
        if not caminho.exists():
            raise HTTPException(404, "Arquivo nao esta mais no disco")
        return FileResponse(str(caminho), media_type=r["mime"] or "application/octet-stream", filename=r["nome"])
    finally:
        c.close()


@router.delete("/anexos/{aid}")
def anexo_tirar(aid: int, user=Depends(requer_financeiro)):
    c = _con()
    try:
        _schema_mais(c)
        r = c.execute("SELECT * FROM fin_anexos WHERE id=? AND excluido=0", (aid,)).fetchone()
        if not r:
            raise HTTPException(404, "Anexo nao encontrado")
        c.execute("UPDATE fin_anexos SET excluido=1, excluido_por=?, excluido_em=? WHERE id=?",
                  (_nome(user), time.time(), aid))
        if r["lancamento_id"]:
            _hist(c, r["lancamento_id"], "anexo removido", {"nome": r["nome"]}, _nome(user))
        c.commit()
        return {"ok": True}
    finally:
        c.close()


# ==================================================================== COBRANCA
def _receitas_para_cobrar(c, ids=None, dias=7, atraso=90):
    """Receitas em aberto (vencidas ate `atraso` dias + a vencer em `dias`), fora interno,
    transferencia e repasse. Com ids, so aquelas."""
    hoje = date.today()
    sql = ("SELECT l.*, COALESCE(k.grupo,'operacional') AS grupo FROM fin_lancamentos l "
           "LEFT JOIN fin_categorias k ON k.id=l.categoria_id WHERE " + BASE_VIVOS +
           " AND l.tipo='receita' AND l.pagamento IS NULL AND l.interno=0 AND l.valor_cent>=100 "
           " AND COALESCE(k.grupo,'operacional') NOT IN ('transferencia','repasse')")
    args = []
    if ids:
        sql += " AND l.id IN (%s)" % ",".join("?" * len(ids))
        args += ids
    else:
        sql += " AND l.vencimento BETWEEN ? AND ?"
        args += [(hoje - timedelta(days=atraso)).isoformat(), (hoje + timedelta(days=dias)).isoformat()]
    sql += " ORDER BY l.vencimento"
    out = []
    for r in c.execute(sql, args):
        d = dict(r)
        d["valor"] = round((d.pop("valor_cent") or 0) / 100, 2)
        if re.search(r"\bCANCELAD|NAO LANCAR|NÃO LANÇAR", (d.get("descricao") or "").upper()):
            continue
        out.append(d)
    return out


def _ultimo_envio(c, lid):
    r = c.execute("SELECT em, canal, status FROM fin_cobranca_envios WHERE lancamento_id=? AND status='enviado' "
                  "ORDER BY em DESC LIMIT 1", (lid,)).fetchone()
    return dict(r) if r else None


def _montar_previa(c, ids=None, dias=7, atraso=90):
    rec = _receitas_para_cobrar(c, ids, dias, atraso)
    if not rec:
        return []
    vencs = [x["vencimento"] for x in rec]
    de = (date.fromisoformat(min(vencs)) - timedelta(days=EV.DIAS_VENC)).isoformat()
    ate = (date.fromisoformat(max(vencs)) + timedelta(days=EV.DIAS_VENC)).isoformat()
    boletos = EV.boletos_abertos(de, ate)
    lista_nao = EV.nao_cobrar()
    agora = time.time()
    saida = []
    for l in rec:
        it = {"id": l["id"], "descricao": l.get("descricao"), "pessoa": l.get("pessoa_nome"),
              "valor": l["valor"], "vencimento": l["vencimento"],
              "vencida": l["vencimento"] < date.today().isoformat(),
              "boleto": None, "telefone": "", "emails": [], "motivo": None, "aviso": None,
              "ultimo_envio": _ultimo_envio(c, l["id"])}
        bol, cli, motivo = EV.casar(l, boletos)
        if bol:
            it["boleto"] = {"id": bol["id"], "status": bol.get("status"), "link": bol.get("invoiceUrl"),
                            "pdf": bol.get("bankSlipUrl"), "forma": bol.get("billingType"),
                            "vencimento": bol.get("dueDate"), "descricao": bol.get("description")}
            it["cliente_id"] = bol.get("customer")
            it["cliente_nome"] = EV.nome_exibir(cli.get("name"))
            it["cliente_doc"] = cli.get("cpfCnpj") or l.get("pessoa_doc")
            it["telefone"], it["emails"], it["contato_de"] = EV.contato_de(cli, l.get("pessoa_nome"))
            bloq = EV.bloqueado(l.get("pessoa_nome") or cli.get("name"), bol.get("customer"), lista_nao)
            if bloq:
                motivo = "na lista de quem nao se cobra (%s)" % bloq
            else:
                motivo = EV.ja_pago_em_outra(bol, cli)
            if not motivo and not it["telefone"] and not it["emails"]:
                motivo = "cliente sem telefone e sem e-mail no Asaas"
        it["motivo"] = motivo
        ue = it["ultimo_envio"]
        if ue and agora - (ue["em"] or 0) < EV.DIAS_REPETIR * 86400:
            it["aviso"] = "ja recebeu cobranca em %s" % time.strftime("%d/%m", time.localtime(ue["em"]))
        it["pode"] = not motivo
        it["sugerido"] = it["pode"] and not it["aviso"]
        saida.append(it)
    return saida


@router.get("/cobranca/previa")
def cobranca_previa(ids: Optional[str] = None, dias: int = 7, atraso: int = 90,
                    user=Depends(requer_financeiro)):
    """Nada e enviado aqui. Mostra quem receberia, com o link do boleto, e por que os outros nao."""
    lista = [int(x) for x in re.findall(r"\d+", ids or "")][:400] or None
    c = _con()
    try:
        _schema_mais(c)
        try:
            itens = _montar_previa(c, lista, max(0, min(dias, 60)), max(0, min(atraso, 365)))
        except EV.EnvioErro as e:
            raise HTTPException(502, "Nao consegui ler o Asaas: %s" % e)
        return {"itens": itens, "email_configurado": EV.email_configurado(),
                "total": len(itens), "podem": sum(1 for x in itens if x["pode"]),
                "sugeridos": sum(1 for x in itens if x["sugerido"])}
    finally:
        c.close()


class EnviarIn(BaseModel):
    ids: List[int]
    whatsapp: bool = True
    email: bool = True
    executar: bool = False               # False = so mostra as mensagens, de proposito


@router.post("/cobranca/enviar")
def cobranca_enviar(p: EnviarIn, user=Depends(requer_financeiro)):
    ids = [int(x) for x in p.ids][:150]
    if not ids:
        raise HTTPException(400, "Escolha ao menos uma cobranca")
    c = _con()
    try:
        _schema_mais(c)
        try:
            itens = [x for x in _montar_previa(c, ids) if x["pode"]]
        except EV.EnvioErro as e:
            raise HTTPException(502, "Nao consegui ler o Asaas: %s" % e)
        # uma mensagem por CLIENTE, juntando as parcelas (sem encher o WhatsApp do cliente)
        grupos = {}
        for x in itens:
            grupos.setdefault(x["cliente_id"], []).append(x)
        resultado = []
        for cid, xs in grupos.items():
            nome = xs[0].get("cliente_nome") or xs[0].get("pessoa")
            linhas = [{"descricao": x["descricao"], "valor": x["valor"], "vencimento": x["boleto"]["vencimento"] or x["vencimento"],
                       "link": x["boleto"]["link"] or x["boleto"]["pdf"]} for x in xs]
            texto = EV.texto_cobranca(nome, linhas, xs[0].get("cliente_doc"))
            r = {"cliente": nome, "ids": [x["id"] for x in xs], "texto": texto,
                 "whatsapp": None, "email": None}
            tel, emails = xs[0]["telefone"], xs[0]["emails"]
            if p.executar:
                if p.whatsapp and tel:
                    ok, info = EV.enviar_whatsapp(tel, texto)
                    r["whatsapp"] = {"ok": ok, "destino": tel, "info": info}
                    for x in xs:
                        c.execute("INSERT INTO fin_cobranca_envios (lancamento_id, asaas_payment, canal, destino, status, info, por, em) "
                                  "VALUES (?,?,?,?,?,?,?,?)", (x["id"], x["boleto"]["id"], "whatsapp", tel,
                                                               "enviado" if ok else "erro", str(info)[:200], _nome(user), time.time()))
                    time.sleep(1.5)
                if p.email and emails:
                    venc = min(l["vencimento"] for l in linhas)
                    links = [("Pagar %s" % EV.moeda(l["valor"]), l["link"]) for l in linhas]
                    ok, info = EV.enviar_email(emails, "%s - pagamento com vencimento em %s"
                                               % (EV.nome_escritorio(), EV.fmt_br(venc)),
                                               texto, EV.html_simples(texto.split("\n\n")[:-1] if len(linhas) == 1 else
                                                                      [texto.split("\n")[0], "Seguem os links para pagamento."],
                                                                      links))
                    r["email"] = {"ok": ok, "destino": ", ".join(emails), "info": info}
                    for x in xs:
                        c.execute("INSERT INTO fin_cobranca_envios (lancamento_id, asaas_payment, canal, destino, status, info, por, em) "
                                  "VALUES (?,?,?,?,?,?,?,?)", (x["id"], x["boleto"]["id"], "email", ", ".join(emails),
                                                               "enviado" if ok else ("pendente" if "pendente" in info else "erro"),
                                                               str(info)[:200], _nome(user), time.time()))
                for x in xs:
                    _hist(c, x["id"], "cobranca enviada", {"whatsapp": r["whatsapp"], "email": r["email"]}, _nome(user))
                c.commit()
            resultado.append(r)
        return {"executado": p.executar, "clientes": len(resultado), "cobrancas": len(itens),
                "fora": len(ids) - len(itens), "resultado": resultado}
    finally:
        c.close()


@router.get("/cobranca/envios/{lid}")
def cobranca_envios(lid: int, user=Depends(requer_financeiro)):
    c = _con()
    try:
        _schema_mais(c)
        return [dict(r) for r in c.execute("SELECT canal, destino, status, info, por, em FROM fin_cobranca_envios "
                                           "WHERE lancamento_id=? ORDER BY em DESC LIMIT 30", (lid,))]
    finally:
        c.close()


# ==================================================================== TAREFA -> DESPESA
def _tarefa(c, tid):
    t = c.execute("SELECT * FROM tarefas WHERE id=?", (tid,)).fetchone()
    if not t:
        raise HTTPException(404, "Tarefa nao encontrada")
    return t


def _valor_do_texto(*textos):
    """'Reembolso de R$ 894,00 (metade...)' -> 894.0 (o primeiro R$ do titulo/descricao)."""
    for t in textos:
        m = re.search(r"R\$\s*([\d.]+,\d{2})", t or "")
        if m:
            return float(m.group(1).replace(".", "").replace(",", "."))
    return None


@router.get("/tarefa/{tid}")
def tarefa_fin(tid: int, user=Depends(requer_financeiro)):
    """Sugestao para o bloco Financeiro da tarefa: valor lido do texto, conta padrao (FIN_CONTA_PADRAO_TAREFA),
    categoria de reembolso, e o que ja foi lancado/anexado por esta tarefa."""
    c = _con()
    try:
        _schema_mais(c)
        t = _tarefa(c, tid)
        contas, cats, centros = _mapas(c)
        lancs = [_linha(r, contas, cats, centros) for r in c.execute(
            "SELECT * FROM fin_lancamentos WHERE tarefa_id=? AND excluido=0 ORDER BY id", (tid,))]
        anx = [_anexo_dict(r) for r in c.execute(
            "SELECT * FROM fin_anexos WHERE tarefa_id=? AND excluido=0 ORDER BY id DESC", (tid,))]
        texto = " ".join(str(t[k] or "") for k in ("tipo", "titulo", "descricao")).upper()
        conta_pad = next((k["id"] for k in contas.values()
                          if CONTA_PADRAO_TAREFA and CONTA_PADRAO_TAREFA in (k.get("nome") or "").upper()), None)
        cat = None
        if "REEMBOLS" in texto:
            alvo = "REEMBOLSO DE CONDENA" if ("CONDENA" in texto or "ACORDO" in texto) else "REEMBOLS"
            cat = next((k["id"] for k in cats.values()
                        if k.get("natureza") == "despesa" and alvo in sem(k.get("nome"))), None)
            if not cat:
                cat = next((k["id"] for k in cats.values()
                            if k.get("natureza") == "despesa" and "REEMBOLS" in sem(k.get("nome"))), None)
        return {"tarefa": {"id": t["id"], "tipo": t["tipo"], "titulo": t["titulo"], "cliente": t["cliente"],
                           "status": t["status"]},
                "sugestao": {"valor": _valor_do_texto(t["titulo"], t["descricao"]), "conta_id": conta_pad,
                             "categoria_id": cat, "pessoa_nome": t["cliente"],
                             "descricao": (t["titulo"] or t["tipo"] or "")[:200],
                             "pagamento": date.today().isoformat()},
                "lancamentos": lancs, "anexos": anx}
    finally:
        c.close()


def sem(s):
    return EV.sem_acento(s).upper()


@router.post("/tarefa/{tid}/concluir")
def tarefa_concluir(tid: int,
                    comprovante: Optional[UploadFile] = File(None),
                    valor: Optional[str] = Form(None),
                    conta_id: Optional[int] = Form(None),
                    categoria_id: Optional[int] = Form(None),
                    centro_id: Optional[int] = Form(None),
                    pagamento: Optional[str] = Form(None),
                    descricao: Optional[str] = Form(None),
                    pessoa_nome: Optional[str] = Form(None),
                    obs: Optional[str] = Form(None),
                    lancamento_id: Optional[int] = Form(None),
                    tipo: str = Form("despesa"),
                    concluir: bool = Form(True),
                    user=Depends(requer_financeiro)):
    """O financeiro pagou: anexa o comprovante, a despesa nasce (ou a existente
    recebe a baixa) ja paga, com o comprovante junto, e a tarefa e concluida para ela.

    Com lancamento_id: da baixa naquele lancamento (o que ja estava no financeiro).
    Sem: cria a despesa paga, ligada a tarefa (tarefa_id)."""
    if tipo not in ("despesa", "receita"):
        raise HTTPException(400, "tipo: despesa ou receita")
    quando = _data(pagamento, "pagamento") or date.today().isoformat()
    c = _con()
    try:
        _schema_mais(c)
        t = _tarefa(c, tid)
        if lancamento_id:
            r = _lanc(c, lancamento_id)
            campos = {"pagamento": quando}
            if conta_id:
                campos["conta_id"] = conta_id
            if valor:
                campos["valor_cent"] = _cent(valor)
            _alterar(c, lancamento_id, campos, user, "baixa")
            c.execute("UPDATE fin_lancamentos SET tarefa_id=COALESCE(tarefa_id, ?) WHERE id=?", (tid, lancamento_id))
            if obs:
                c.execute("UPDATE fin_lancamentos SET obs=TRIM(COALESCE(obs,'') || char(10) || ?) WHERE id=?",
                          (obs, lancamento_id))
            lid = lancamento_id
        else:
            v = _cent(valor) if valor else None
            if not v or v <= 0:
                raise HTTPException(400, "Informe o valor pago")
            if not conta_id:
                raise HTTPException(400, "Escolha a conta de onde saiu o dinheiro")
            if not categoria_id:
                raise HTTPException(400, "Escolha a categoria")
            agora = time.time()
            x = {"tipo": tipo, "descricao": (descricao or t["titulo"] or t["tipo"] or "")[:300],
                 "valor_cent": v, "vencimento": quando, "competencia": quando[:7], "pagamento": quando,
                 "conta_id": conta_id, "categoria_id": categoria_id, "centro_id": centro_id or None,
                 "pessoa_nome": (pessoa_nome or t["cliente"] or None), "processo_numero": t["processo_numero"],
                 "obs": obs or None, "origem": "manual", "tarefa_id": tid, "ref": "tarefa:%d" % tid,
                 "criado_por": _nome(user), "criado_em": agora, "atualizado_por": _nome(user), "atualizado_em": agora}
            ja = c.execute("SELECT id FROM fin_lancamentos WHERE ref=? AND excluido=0", (x["ref"],)).fetchone()
            if ja:
                raise HTTPException(409, "Esta tarefa ja lancou a despesa #%d. Abra-a no financeiro para mudar." % ja[0])
            cur = c.execute("INSERT INTO fin_lancamentos (%s) VALUES (%s)" % (", ".join(x), ", ".join("?" * len(x))),
                            list(x.values()))
            lid = cur.lastrowid
            _hist(c, lid, "criado pela tarefa", {"tarefa": tid}, _nome(user))
        aid = None
        if comprovante is not None and (comprovante.filename or ""):
            aid = _gravar_arquivo(c, comprovante, "comprovante", lid, tid, user)
        # registro na linha do tempo da tarefa (o mesmo _evento que a tela de Tarefas mostra)
        try:
            from . import tarefas as TT
            TT._evento(c, tid, t["processo_numero"], "financeiro",
                       "pago em %s: lancamento #%d no financeiro%s" % (EV.fmt_br(quando), lid,
                                                                      ", comprovante anexado" if aid else ""),
                       _nome(user))
        except Exception:
            pass
        c.commit()
        feita = None
        if concluir and t["status"] == "aberta":
            from . import tarefas as TT
            try:
                import inspect
                extra = {k: v for k, v in (("numero", ""), ("motivo", ""), ("confirmado", False))
                         if k in inspect.signature(TT.concluir).parameters}
                feita = TT.concluir(tid, todos=False, user=user, **extra)
            except HTTPException as e:
                if e.status_code != 403:          # 403 = ela nao e responsavel: o lancamento fica, a tarefa nao fecha
                    raise
                feita = {"aviso": "lancado, mas a tarefa nao foi concluida: %s" % e.detail}
        contas, cats, centros = _mapas(c)
        return {"ok": True, "lancamento": _linha(c.execute("SELECT * FROM fin_lancamentos WHERE id=?", (lid,)).fetchone(),
                                                 contas, cats, centros),
                "anexo_id": aid, "tarefa": feita}
    finally:
        c.close()
