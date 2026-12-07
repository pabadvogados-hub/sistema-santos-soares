"""Financeiro x Pluggy (Open Finance): extrato dos bancos e cartoes entra SOZINHO na conciliacao.

DORMENTE: sem PLUGGY_CLIENT_ID / PLUGGY_CLIENT_SECRET no config/.env as rotas respondem 503 e
nada e coletado. Nenhum banco, conta ou chave vem pre-configurado.

Como encaixa (ADITIVO, nao muda nada de fin.py / fin_rotinas.py):
  - cada transacao do Pluggy vira uma linha em `fin_extrato` (a mesma tabela do upload de extrato
    do banco e do extrato do Asaas), com ref "pluggy:<id>";
  - conta corrente do banco cujo nome de conector contem PLUGGY_BANCO_CONCILIACAO (ex.: "ITAU")
    entra com a fonte da aba de extrato bancario da Conciliacao que ja existe; os demais bancos/
    cartoes entram com fonte "pluggy" / "pluggy_cartao" (lista em /api/fin/pluggy/extrato). A fonte de
    cada conta pode ser trocada na pagina /api/fin/pluggy/conectar.

Rotas (/api/fin/pluggy):
  GET  /conectar          pagina que abre o widget do Pluggy (usa o login do sistema)
  GET  /status            configurado? bancos conectados, contas, saldos, ultima coleta
  POST /connect-token     token de 30 min para o widget
  POST /itens             registra o banco conectado (onSuccess do widget) e puxa 90 dias
  POST /sincronizar       puxa de novo (todas as contas ou ?item_id=)
  POST /contas/{id}       liga a conta do Pluggy a uma conta do financeiro / muda a fonte
  DELETE /itens/{id}      desconecta o banco no Pluggy
  GET  /extrato           linhas que vieram do Pluggy
  POST /webhook           (publico) eventos do Pluggy; assinatura conferida se PLUGGY_WEBHOOK_SECRET
"""
import json
import logging
import os
import sys
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from ..deps import requer_financeiro
from .fin import _agora, _con, _nome
from .fin_rotinas import _schema2

PROJ = Path(__file__).resolve().parents[4]           # /opt/escritorio
sys.path.insert(0, str(PROJ / "INTEGRACOES"))
import pluggy_integration as pg  # noqa: E402

log = logging.getLogger("fin_pluggy")
router = APIRouter(prefix="/api/fin/pluggy", tags=["financeiro-pluggy"])
# fonte da aba de extrato bancario da Conciliacao existente (fin_rotinas.py: conciliacao(fonte=...))
FONTE_BANCO = "c6"            # id interno herdado do fin_rotinas.py (nao e o banco em uso)
CLIENT_USER_ID = "escritorio-financeiro"


def _webhook_url():
    v = (os.environ.get("PLUGGY_WEBHOOK_URL") or "").strip()
    if v:
        return v
    base = (os.environ.get("PUBLIC_BASE_URL") or "").strip().rstrip("/")
    if not base and (os.environ.get("ESCRITORIO_DOMINIO") or "").strip():
        base = "https://" + os.environ["ESCRITORIO_DOMINIO"].strip()
    return (base + "/api/fin/pluggy/webhook") if base else None
DIAS_INICIAIS = 90
_sync_lock = threading.Lock()
_env_ok = False


def _env():
    global _env_ok
    if not _env_ok:
        try:
            from dotenv import load_dotenv
            load_dotenv(os.getenv("ESC_CONFIG_ENV") or str(PROJ / "config" / ".env"))
        except Exception:
            pass
        _env_ok = True


DDL = [
    """CREATE TABLE IF NOT EXISTS fin_pluggy_itens (
        item_id TEXT PRIMARY KEY, connector_id INTEGER, connector_nome TEXT, status TEXT,
        execution_status TEXT, erro TEXT, ultima_coleta TEXT, sincronizado_em REAL,
        criado_por TEXT, criado_em REAL, removido INTEGER DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS fin_pluggy_contas (
        account_id TEXT PRIMARY KEY, item_id TEXT, tipo TEXT, subtipo TEXT, nome TEXT, numero TEXT,
        saldo REAL, fonte TEXT, fin_conta_id INTEGER, ultima_data TEXT, atualizado_em REAL)""",
    """CREATE TABLE IF NOT EXISTS fin_pluggy_eventos (
        id INTEGER PRIMARY KEY AUTOINCREMENT, evento TEXT, item_id TEXT, payload TEXT,
        recebido_em REAL, resultado TEXT)""",
]


def _schema(c):
    _schema2(c)                       # garante fin_extrato
    for d in DDL:
        c.execute(d)


def _exigir_config():
    _env()
    if not pg.configurado():
        raise HTTPException(503, "Pluggy ainda nao configurado: falta PLUGGY_CLIENT_ID e PLUGGY_CLIENT_SECRET "
                                 "no config/.env (Dashboard do Pluggy > Aplicacao).")


# ------------------------------------------------------------------ conversao
def _data_brt(iso):
    """Pluggy manda a data em UTC; o extrato do banco e em horario de Brasilia."""
    if not iso:
        return None
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if d.tzinfo:
            d = d.astimezone(timezone(timedelta(hours=-3)))
        return d.date().isoformat()
    except Exception:
        return iso[:10]


def _fonte_padrao(conta, connector_nome):
    if conta.get("type") == "CREDIT":
        return "pluggy_cartao"
    banco = (os.environ.get("PLUGGY_BANCO_CONCILIACAO") or "").strip().upper()
    if banco and banco in (connector_nome or "").upper():
        return FONTE_BANCO            # cai direto na aba de extrato bancario da Conciliacao
    return "pluggy"


def _linha(t, conta_tipo):
    """Transacao do Pluggy -> item do _gravar_extrato (valor: + entra, - sai)."""
    amt = float(t.get("amount") or 0)
    if conta_tipo == "CREDIT":
        valor = -amt                  # cartao: positivo = compra (divida) -> saida do caixa
    else:
        valor = -abs(amt) if t.get("type") == "DEBIT" else abs(amt)
    pd = t.get("paymentData") or {}
    outro = (pd.get("payer") if valor > 0 else pd.get("receiver")) or {}
    desc = (t.get("description") or t.get("descriptionRaw") or "").strip()
    nome = (outro.get("name") or "").strip()
    if nome and nome.upper() not in desc.upper():
        desc = f"{desc} - {nome}"
    cc = t.get("creditCardMetadata") or {}
    if cc.get("totalInstallments") and int(cc["totalInstallments"]) > 1:
        desc += f" ({cc.get('installmentNumber')}/{cc['totalInstallments']})"
    return {"data": _data_brt(t.get("date")), "valor": round(valor, 2), "descricao": desc[:400],
            "tipo": t.get("operationType") or pd.get("paymentMethod") or t.get("type"),
            "ref": "pluggy:" + t["id"]}


def _gravar(c, fonte, itens):
    from .fin_rotinas import _gravar_extrato
    itens = [i for i in itens if i["data"]]
    n = _gravar_extrato(c, fonte, itens)
    # se a conta mudou de destino (ex.: pluggy -> extrato bancario), o que ainda esta pendente vai junto
    refs = [i["ref"] for i in itens]
    for k in range(0, len(refs), 400):
        lote = refs[k:k + 400]
        c.execute("UPDATE fin_extrato SET fonte=? WHERE status='pendente' AND fonte<>? AND ref IN (%s)"
                  % ",".join("?" * len(lote)), [fonte, fonte] + lote)
    return n


# ------------------------------------------------------------------ coleta
def _salvar_item(c, it, por=None):
    con = it.get("connector") or {}
    err = it.get("error") or {}
    c.execute("""INSERT INTO fin_pluggy_itens (item_id, connector_id, connector_nome, status, execution_status, erro,
                 ultima_coleta, criado_por, criado_em) VALUES (?,?,?,?,?,?,?,?,?)
                 ON CONFLICT(item_id) DO UPDATE SET connector_id=excluded.connector_id,
                 connector_nome=excluded.connector_nome, status=excluded.status,
                 execution_status=excluded.execution_status, erro=excluded.erro,
                 ultima_coleta=excluded.ultima_coleta, removido=0""",
              (it["id"], con.get("id"), con.get("name"), it.get("status"), it.get("executionStatus"),
               (err.get("message") or err.get("code")) if err else None, it.get("lastUpdatedAt"),
               por, _agora()))


def sincronizar_item(item_id, dias=None, ids_por_conta=None):
    """Atualiza item + contas e grava as transacoes POSTED em fin_extrato. Devolve resumo."""
    _env()
    it = pg.item(item_id)
    resumo = {"item_id": item_id, "status": it.get("status"), "contas": 0, "lidas": 0, "novas": 0}
    with _sync_lock:
        c = _con()
        try:
            _schema(c)
            _salvar_item(c, it)
            nome_con = (it.get("connector") or {}).get("name")
            for conta in pg.contas(item_id):
                resumo["contas"] += 1
                atual = c.execute("SELECT * FROM fin_pluggy_contas WHERE account_id=?", (conta["id"],)).fetchone()
                fonte = atual["fonte"] if atual and atual["fonte"] else _fonte_padrao(conta, nome_con)
                c.execute("""INSERT INTO fin_pluggy_contas (account_id, item_id, tipo, subtipo, nome, numero, saldo,
                             fonte, atualizado_em) VALUES (?,?,?,?,?,?,?,?,?)
                             ON CONFLICT(account_id) DO UPDATE SET tipo=excluded.tipo, subtipo=excluded.subtipo,
                             nome=excluded.nome, numero=excluded.numero, saldo=excluded.saldo,
                             atualizado_em=excluded.atualizado_em""",
                          (conta["id"], item_id, conta.get("type"), conta.get("subtype"),
                           conta.get("marketingName") or conta.get("name"), conta.get("number"),
                           conta.get("balance"), fonte, _agora()))
                if ids_por_conta is not None:
                    ids = ids_por_conta.get(conta["id"])
                    if not ids:
                        continue
                    trs = list(pg.transacoes(conta["id"], ids=ids))
                else:
                    ult = atual["ultima_data"] if atual else None
                    if dias:
                        de = (date.today() - timedelta(days=dias)).isoformat()
                    elif ult:
                        de = (date.fromisoformat(ult) - timedelta(days=7)).isoformat()   # janela p/ atrasados
                    else:
                        de = (date.today() - timedelta(days=DIAS_INICIAIS)).isoformat()
                    trs = list(pg.transacoes(conta["id"], de=de))
                itens = [_linha(t, conta.get("type")) for t in trs if t.get("status", "POSTED") == "POSTED"]
                resumo["lidas"] += len(itens)
                resumo["novas"] += _gravar(c, fonte, itens)
                datas = [i["data"] for i in itens if i["data"]]
                if datas:
                    c.execute("UPDATE fin_pluggy_contas SET ultima_data=MAX(COALESCE(ultima_data,''), ?) WHERE account_id=?",
                              (max(datas), conta["id"]))
            c.execute("UPDATE fin_pluggy_itens SET sincronizado_em=? WHERE item_id=?", (_agora(), item_id))
            c.commit()
        finally:
            c.close()
    return resumo


def sincronizar_tudo(dias=None):
    c = _con()
    try:
        _schema(c)
        c.commit()
        itens = [r[0] for r in c.execute("SELECT item_id FROM fin_pluggy_itens WHERE removido=0")]
    finally:
        c.close()
    out = []
    for i in itens:
        try:
            out.append(sincronizar_item(i, dias=dias))
        except Exception as e:
            log.warning("pluggy sync %s: %s", i, e)
            out.append({"item_id": i, "erro": str(e)[:300]})
    return out


def _apagar_transacoes(ids):
    """transactions/deleted: tira so o que ainda esta pendente; conciliado ganha nota."""
    c = _con()
    try:
        _schema(c)
        for tid in ids:
            ref = "pluggy:" + tid
            c.execute("DELETE FROM fin_extrato WHERE ref=? AND status='pendente'", (ref,))
            c.execute("UPDATE fin_extrato SET nota=COALESCE(nota,'')||' [banco removeu este movimento]' "
                      "WHERE ref=? AND status<>'pendente'", (ref,))
        c.commit()
    finally:
        c.close()


# ------------------------------------------------------------------ rotas
@router.get("/status")
def status(user=Depends(requer_financeiro)):
    _env()
    c = _con()
    try:
        _schema(c)
        c.commit()
        itens = [dict(r) for r in c.execute("SELECT * FROM fin_pluggy_itens WHERE removido=0 ORDER BY criado_em")]
        contas = [dict(r) for r in c.execute(
            "SELECT p.*, f.nome AS fin_conta_nome "
            "FROM fin_pluggy_contas p LEFT JOIN fin_contas f ON f.id=p.fin_conta_id ORDER BY p.item_id, p.tipo")]
        tot = c.execute("SELECT COUNT(*), SUM(status='pendente') FROM fin_extrato WHERE ref LIKE 'pluggy:%'").fetchone()
        return {"configurado": pg.configurado(), "webhook_url": _webhook_url(),
                "assinatura_webhook": bool(os.environ.get("PLUGGY_WEBHOOK_SECRET")),
                "itens": itens, "contas": contas, "linhas": tot[0] or 0, "pendentes": tot[1] or 0}
    finally:
        c.close()


class TokenIn(BaseModel):
    item_id: Optional[str] = None


@router.post("/connect-token")
def connect_token(dados: TokenIn = TokenIn(), user=Depends(requer_financeiro)):
    _exigir_config()
    try:
        tok = pg.connect_token(item_id=dados.item_id, webhook_url=_webhook_url(), client_user_id=CLIENT_USER_ID)
    except pg.PluggyErro as e:
        raise HTTPException(502, f"Pluggy recusou: {e.corpo}")
    return {"accessToken": tok}


class ItemIn(BaseModel):
    item_id: str


@router.post("/itens")
def registrar_item(dados: ItemIn, user=Depends(requer_financeiro)):
    _exigir_config()
    try:
        it = pg.item(dados.item_id)
    except pg.PluggyErro as e:
        raise HTTPException(400, f"Item nao encontrado no Pluggy: {e.corpo}")
    c = _con()
    try:
        _schema(c)
        _salvar_item(c, it, _nome(user))
        c.commit()
    finally:
        c.close()
    if it.get("status") in ("UPDATED", "OUTDATED") or it.get("executionStatus") in ("SUCCESS", "PARTIAL_SUCCESS"):
        try:
            return {"ok": True, "sync": sincronizar_item(dados.item_id, dias=DIAS_INICIAIS)}
        except pg.PluggyErro as e:
            return {"ok": True, "sync": None, "aviso": f"Registrado; coleta falhou agora: {e.corpo}"}
    return {"ok": True, "sync": None, "aviso": f"Banco ainda coletando ({it.get('status')}). "
                                                "Quando terminar o Pluggy avisa e entra sozinho."}


@router.post("/sincronizar")
def sincronizar(item_id: Optional[str] = None, dias: Optional[int] = None, pedir_ao_banco: bool = False,
                user=Depends(requer_financeiro)):
    _exigir_config()
    if dias is not None and not (1 <= dias <= 365):
        raise HTTPException(400, "dias: 1 a 365")
    if pedir_ao_banco and item_id:
        try:
            pg.atualizar_item(item_id)       # coleta nova no banco; o webhook traz o resultado
        except pg.PluggyErro as e:
            raise HTTPException(502, f"Pluggy recusou: {e.corpo}")
        return {"ok": True, "aviso": "Coleta pedida ao banco. Quando terminar entra sozinho."}
    try:
        res = [sincronizar_item(item_id, dias=dias)] if item_id else sincronizar_tudo(dias=dias)
    except pg.PluggyErro as e:
        raise HTTPException(502, f"Pluggy recusou: {e.corpo}")
    return {"ok": True, "resultado": res}


class ContaIn(BaseModel):
    fin_conta_id: Optional[int] = None
    fonte: Optional[str] = None


@router.post("/contas/{account_id}")
def configurar_conta(account_id: str, dados: ContaIn, user=Depends(requer_financeiro)):
    if dados.fonte and dados.fonte not in (FONTE_BANCO, "asaas", "pluggy", "pluggy_cartao"):
        raise HTTPException(400, "fonte: %s (extrato bancario), asaas, pluggy ou pluggy_cartao" % FONTE_BANCO)
    c = _con()
    try:
        _schema(c)
        r = c.execute("SELECT * FROM fin_pluggy_contas WHERE account_id=?", (account_id,)).fetchone()
        if not r:
            raise HTTPException(404, "Conta nao encontrada")
        if dados.fin_conta_id is not None:
            c.execute("UPDATE fin_pluggy_contas SET fin_conta_id=? WHERE account_id=?", (dados.fin_conta_id or None, account_id))
        if dados.fonte and dados.fonte != r["fonte"]:
            # ultima_data zerada: o proximo "Puxar" relê 90 dias e leva as pendentes para a fonte nova
            # (as ja conciliadas ficam onde estao)
            c.execute("UPDATE fin_pluggy_contas SET fonte=?, ultima_data=NULL WHERE account_id=?",
                      (dados.fonte, account_id))
        c.commit()
        return {"ok": True}
    finally:
        c.close()


@router.delete("/itens/{item_id}")
def remover_item(item_id: str, user=Depends(requer_financeiro)):
    _exigir_config()
    try:
        pg.apagar_item(item_id)
    except pg.PluggyErro as e:
        if e.status != 404:
            raise HTTPException(502, f"Pluggy recusou: {e.corpo}")
    c = _con()
    try:
        _schema(c)
        c.execute("UPDATE fin_pluggy_itens SET removido=1 WHERE item_id=?", (item_id,))
        c.commit()      # o extrato ja importado fica (pode estar conciliado)
    finally:
        c.close()
    return {"ok": True}


@router.get("/extrato")
def extrato(fonte: Optional[str] = None, mes: Optional[str] = None, user=Depends(requer_financeiro)):
    c = _con()
    try:
        _schema(c)
        q, p = "SELECT * FROM fin_extrato WHERE ref LIKE 'pluggy:%'", []
        if fonte:
            q += " AND fonte=?"
            p.append(fonte)
        if mes:
            q += " AND substr(data,1,7)=?"
            p.append(mes)
        return {"linhas": [dict(r) for r in c.execute(q + " ORDER BY data DESC, id DESC LIMIT 2000", p)]}
    finally:
        c.close()


def _tratar_evento(ev):
    nome, item_id = ev.get("event"), ev.get("itemId")
    c = _con()
    try:
        _schema(c)
        conhecido = item_id and c.execute("SELECT 1 FROM fin_pluggy_itens WHERE item_id=?", (item_id,)).fetchone()
    finally:
        c.close()
    # Open Finance as vezes nao dispara o onSuccess da tela (autorizacao pendente no banco):
    # item criado pela NOSSA tela (clientUserId) e registrado aqui. pg.item() so acha item do
    # nosso app no Pluggy, entao evento forjado nao cria nada.
    nosso = ev.get("clientUserId") == CLIENT_USER_ID
    if not conhecido and not (nosso and nome in ("item/created", "item/updated", "item/login_succeeded")):
        return "item desconhecido, ignorado"
    if nome in ("item/created", "item/updated", "item/login_succeeded"):
        if not conhecido:
            c = _con()
            try:
                _salvar_item(c, pg.item(item_id), "webhook")
                c.commit()
            finally:
                c.close()
        return json.dumps(sincronizar_item(item_id))     # idempotente (ref unica)
    if nome in ("item/error", "item/waiting_user_input", "item/waiting_user_action", "item/deleted"):
        c = _con()
        try:
            err = ev.get("error") or {}
            c.execute("UPDATE fin_pluggy_itens SET status=?, erro=? WHERE item_id=?",
                      ({"item/deleted": "DELETED"}.get(nome, nome.split("/")[1].upper()),
                       err.get("message") or err.get("code"), item_id))
            if nome == "item/deleted":
                c.execute("UPDATE fin_pluggy_itens SET removido=1 WHERE item_id=?", (item_id,))
            c.commit()
        finally:
            c.close()
        return "status gravado"
    if nome == "transactions/created":
        return json.dumps(sincronizar_item(item_id))
    if nome == "transactions/updated":
        return json.dumps(sincronizar_item(item_id, ids_por_conta={ev.get("accountId"): ev.get("transactionIds") or []}))
    if nome == "transactions/deleted":
        _apagar_transacoes(ev.get("transactionIds") or [])
        return "removidas"
    return "evento sem acao"


def _processar(eid):
    c = _con()
    try:
        ev = json.loads(c.execute("SELECT payload FROM fin_pluggy_eventos WHERE id=?", (eid,)).fetchone()[0])
    finally:
        c.close()
    try:
        _env()
        res = _tratar_evento(ev)
    except Exception as e:
        log.warning("pluggy webhook %s: %s", eid, e)
        res = "ERRO: " + str(e)[:400]
    c = _con()
    try:
        c.execute("UPDATE fin_pluggy_eventos SET resultado=? WHERE id=?", (str(res)[:1000], eid))
        c.commit()
    finally:
        c.close()


@router.post("/webhook")
async def webhook(request: Request, tarefas: BackgroundTasks):
    """Publico (o Pluggy chama). Responde em ms; a coleta roda depois. So age sobre itens nossos."""
    _env()
    bruto = await request.body()
    ok = pg.assinatura_ok(bruto, request.headers.get("X-Pluggy-Signature", ""))
    if ok is False:
        raise HTTPException(401, "assinatura invalida")
    try:
        ev = json.loads(bruto or b"{}")
    except Exception:
        raise HTTPException(400, "json invalido")
    c = _con()
    try:
        _schema(c)
        eid = c.execute("INSERT INTO fin_pluggy_eventos (evento, item_id, payload, recebido_em) VALUES (?,?,?,?)",
                        (ev.get("event"), ev.get("itemId"), bruto.decode("utf-8", "replace")[:20000], _agora())).lastrowid
        c.commit()
    finally:
        c.close()
    tarefas.add_task(_processar, eid)
    return {"ok": True}


PAGINA = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Conectar banco</title>
<style>
:root{--bg:#0f1b2d;--card:#16263f;--tx:#e8eef7;--mu:#9fb0c8;--li:#27406a;--ac:#3b82f6;--ok:#22c55e;--er:#f87171}
@media (prefers-color-scheme: light){:root{--bg:#f4f6fa;--card:#fff;--tx:#14213d;--mu:#5b6b84;--li:#dfe5ef;--ac:#1d4ed8;--ok:#15803d;--er:#b3261e}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.45 system-ui,Segoe UI,Arial}
main{max-width:860px;margin:0 auto;padding:24px 16px}h1{font-size:22px;margin:0 0 4px}p.mu{color:var(--mu);margin:0 0 18px}
.card{background:var(--card);border:1px solid var(--li);border-radius:10px;padding:16px;margin-bottom:14px}
button{background:var(--ac);color:#fff;border:0;border-radius:8px;padding:9px 14px;font:inherit;cursor:pointer}
button.sec{background:transparent;color:var(--tx);border:1px solid var(--li)}button:disabled{opacity:.5;cursor:default}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:7px 6px;border-bottom:1px solid var(--li);text-align:left;vertical-align:top}
th{color:var(--mu);font-weight:600}.ok{color:var(--ok)}.er{color:var(--er)}#msg{min-height:22px;margin:8px 0}
select{background:var(--card);color:var(--tx);border:1px solid var(--li);border-radius:6px;padding:4px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.wrap{overflow-x:auto}
</style></head><body><main>
<h1>Bancos conectados (Open Finance)</h1>
<p class="mu">O extrato entra sozinho na Conciliacao do Financeiro. Em "Vai para", escolha "extrato bancario" para a conta cair na aba de extrato da Conciliacao.</p>
<div class="card"><div class="row"><button id="bt">Conectar banco</button>
<button class="sec" id="sy">Puxar agora</button><a href="/financeiro" style="color:var(--mu)">voltar ao Financeiro</a></div>
<div id="msg"></div></div>
<div class="card"><b>Bancos</b><div class="wrap"><table id="it"></table></div></div>
<div class="card"><b>Contas</b><div class="wrap"><table id="ct"></table></div></div>
</main>
<script type="module">
const T=localStorage.getItem("esc_token")||"";const $=s=>document.querySelector(s);
const msg=(t,c="")=>{$("#msg").className=c;$("#msg").textContent=t};
if(!T){msg("Entre no sistema primeiro e volte nesta pagina.","er")}
async function api(p,o={}){const r=await fetch("/api/fin/pluggy"+p,{...o,headers:{"Content-Type":"application/json",Authorization:"Bearer "+T}});
 const j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.detail||("HTTP "+r.status));return j}
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const dt=x=>x?new Date(x*1000).toLocaleString("pt-BR"):"-";
let FONTES=[["__BANCO__","extrato bancario"],["asaas","asaas"],["pluggy","pluggy"],["pluggy_cartao","cartao"]];
async function carregar(){try{const s=await api("/status");
 if(!s.configurado){msg("Falta configurar as chaves do Pluggy no servidor (PLUGGY_CLIENT_ID / PLUGGY_CLIENT_SECRET).","er");$("#bt").disabled=true;$("#sy").disabled=true}
 $("#it").innerHTML="<tr><th>Banco</th><th>Status</th><th>Ultima coleta</th><th></th></tr>"+s.itens.map(i=>`<tr><td>${esc(i.connector_nome)}</td>
 <td class="${i.status==="UPDATED"?"ok":"er"}">${esc(i.status)} ${i.erro?"- "+esc(i.erro):""}</td><td>${dt(i.sincronizado_em)}</td>
 <td class="row"><button class="sec" data-re="${esc(i.item_id)}">Reconectar</button><button class="sec" data-sy="${esc(i.item_id)}">Puxar</button></td></tr>`).join("");
 $("#ct").innerHTML="<tr><th>Conta</th><th>Tipo</th><th>Saldo</th><th>Vai para</th></tr>"+s.contas.map(c=>`<tr><td>${esc(c.nome)} ${esc(c.numero||"")}</td>
 <td>${esc(c.subtipo||c.tipo)}</td><td>${c.saldo==null?"-":Number(c.saldo).toLocaleString("pt-BR",{style:"currency",currency:"BRL"})}</td>
 <td><select data-fo="${esc(c.account_id)}">${FONTES.map(([v,t])=>`<option value="${v}" ${v===c.fonte?"selected":""}>${t}</option>`).join("")}</select></td></tr>`).join("");
 if(s.configurado&&!s.itens.length)msg("Nenhum banco conectado ainda. Clique em Conectar banco.");
}catch(e){msg(e.message,"er")}}
async function abrir(itemId){try{msg("Abrindo o Pluggy...");
 const {accessToken}=await api("/connect-token",{method:"POST",body:JSON.stringify({item_id:itemId||null})});
 const {PluggyConnect}=await import("https://cdn.jsdelivr.net/npm/pluggy-connect-sdk@2.15.0/+esm");
 const pc=new PluggyConnect({connectToken:accessToken,language:"pt",updateItem:itemId||undefined,
  onSuccess:async({item})=>{msg("Banco conectado. Puxando os ultimos 90 dias...");
   try{const r=await api("/itens",{method:"POST",body:JSON.stringify({item_id:item.id})});
    msg(r.sync?`Pronto: ${r.sync.contas} conta(s), ${r.sync.novas} movimento(s) novo(s).`:(r.aviso||"Registrado."),"ok")}catch(e){msg(e.message,"er")}carregar()},
  onError:e=>msg("Pluggy: "+(e.message||"erro"),"er")});
 pc.init();msg("")}catch(e){msg(e.message,"er")}}
$("#bt").onclick=()=>abrir();
$("#sy").onclick=async()=>{msg("Puxando...");try{const r=await api("/sincronizar",{method:"POST"});
 msg("Feito: "+r.resultado.map(x=>x.erro?("erro: "+x.erro):`${x.novas} novo(s)`).join(" | "),"ok")}catch(e){msg(e.message,"er")}carregar()};
document.addEventListener("click",async e=>{const re=e.target.dataset.re,sy=e.target.dataset.sy;
 if(re)abrir(re);if(sy){msg("Puxando...");try{const r=await api("/sincronizar?item_id="+encodeURIComponent(sy),{method:"POST"});
 msg(`Feito: ${r.resultado[0].novas} novo(s).`,"ok")}catch(er){msg(er.message,"er")}carregar()}});
document.addEventListener("change",async e=>{const id=e.target.dataset.fo;if(!id)return;
 try{await api("/contas/"+encodeURIComponent(id),{method:"POST",body:JSON.stringify({fonte:e.target.value})});msg("Salvo. Clique em Puxar para trazer de novo.","ok")}catch(er){msg(er.message,"er")}});
carregar();
</script></body></html>"""


@router.get("/conectar", response_class=HTMLResponse)
def pagina_conectar():
    return HTMLResponse(PAGINA.replace("__BANCO__", FONTE_BANCO))
