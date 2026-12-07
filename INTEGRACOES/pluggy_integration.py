"""Pluggy (Open Finance) - cliente compartilhado. So stdlib.

Usado pelo sistema (SISTEMA/backend/app/routers/fin_pluggy.py) e por qualquer rotina que precise
ler extrato/cartao de banco. DORMENTE ate ter as credenciais no config/.env:

    PLUGGY_CLIENT_ID=...
    PLUGGY_CLIENT_SECRET=pluggy_sk_...
    PLUGGY_WEBHOOK_SECRET=whsec_...      (opcional: assinatura do webhook, Dashboard > Webhooks)

Docs: https://docs.pluggy.ai  (base https://api.pluggy.ai, header X-API-KEY, apiKey vale 2h).
Transacoes SEMPRE pelo /v2/transactions (cursor): o /transactions antigo morre em 31/12/2026.
"""
import hashlib
import hmac
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.pluggy.ai"
_lock = threading.Lock()
_cache = {"key": None, "ate": 0.0}


class PluggyErro(Exception):
    def __init__(self, status, corpo):
        self.status, self.corpo = status, corpo
        super().__init__(f"Pluggy HTTP {status}: {str(corpo)[:300]}")


def credenciais():
    return os.environ.get("PLUGGY_CLIENT_ID", "").strip(), os.environ.get("PLUGGY_CLIENT_SECRET", "").strip()


def configurado():
    cid, sec = credenciais()
    return bool(cid and sec)


def _http(metodo, caminho, corpo=None, chave=None, tentativas=3):
    url = caminho if caminho.startswith("http") else BASE + caminho
    dados = json.dumps(corpo).encode() if corpo is not None else None
    for n in range(tentativas):
        req = urllib.request.Request(url, data=dados, method=metodo)
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        if chave:
            req.add_header("X-API-KEY", chave)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                txt = r.read().decode("utf-8") or "{}"
                return json.loads(txt)
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf-8", errors="replace")
            if e.code == 429 and n < tentativas - 1:
                time.sleep(min(int(e.headers.get("Retry-After") or 60), 60))
                continue
            if e.code >= 500 and n < tentativas - 1:
                time.sleep(3 * (n + 1))
                continue
            try:
                txt = json.loads(txt)
            except Exception:
                pass
            raise PluggyErro(e.code, txt)
        except urllib.error.URLError:
            if n < tentativas - 1:
                time.sleep(3 * (n + 1))
                continue
            raise


def api_key(forcar=False):
    """apiKey reaproveitada por ~1h50 (vale 2h; /auth tem limite por IP)."""
    with _lock:
        if not forcar and _cache["key"] and time.time() < _cache["ate"]:
            return _cache["key"]
        cid, sec = credenciais()
        if not (cid and sec):
            raise PluggyErro(0, "PLUGGY_CLIENT_ID/PLUGGY_CLIENT_SECRET ausentes no config/.env")
        r = _http("POST", "/auth", {"clientId": cid, "clientSecret": sec})
        _cache["key"], _cache["ate"] = r["apiKey"], time.time() + 110 * 60
        return _cache["key"]


def chamar(metodo, caminho, corpo=None):
    try:
        return _http(metodo, caminho, corpo, api_key())
    except PluggyErro as e:
        if e.status in (401, 403) and "CLIENT_IP" not in str(e.corpo):
            return _http(metodo, caminho, corpo, api_key(forcar=True))
        raise


# ------------------------------------------------------------------ endpoints
def connect_token(item_id=None, webhook_url=None, client_user_id=None):
    """Token (30 min) para abrir o widget Pluggy Connect. item_id = reconectar/atualizar um banco."""
    corpo, opts = {}, {}
    if item_id:
        corpo["itemId"] = item_id
    if webhook_url:
        opts["webhookUrl"] = webhook_url
    if client_user_id:
        opts["clientUserId"] = client_user_id      # tem que ir DENTRO de options (na raiz e ignorado)
    if opts:
        corpo["options"] = opts
    return chamar("POST", "/connect_token", corpo)["accessToken"]


def item(item_id):
    return chamar("GET", f"/items/{item_id}")


def atualizar_item(item_id):
    """Pede nova coleta ao banco (limite 20/min; o dia a dia e o auto-sync do Pluggy)."""
    return chamar("PATCH", f"/items/{item_id}", {})


def apagar_item(item_id):
    return chamar("DELETE", f"/items/{item_id}")


def contas(item_id):
    out, pag = [], 1
    while True:
        r = chamar("GET", f"/accounts?itemId={item_id}&pageSize=500&page={pag}")
        out += r.get("results") or []
        if pag >= int(r.get("totalPages") or 1):
            return out
        pag += 1


def transacoes(account_id, de=None, ate=None, ids=None):
    """Gera todas as transacoes da conta (v2, cursor de 500 em 500)."""
    q = {"accountId": account_id}
    if ids:
        q["ids"] = ",".join(ids)
    else:
        if de:
            q["dateFrom"] = de
        if ate:
            q["dateTo"] = ate
    caminho = "/v2/transactions?" + urllib.parse.urlencode(q)
    while caminho:
        r = chamar("GET", caminho)
        for t in r.get("results") or []:
            yield t
        nxt = r.get("next")
        caminho = ("/v2/transactions" + nxt) if nxt else None


def conectores(nome=None):
    q = "?" + urllib.parse.urlencode({"name": nome}) if nome else ""
    return chamar("GET", "/connectors" + q).get("results") or []


# ------------------------------------------------------------------ webhook
def assinatura_ok(corpo_bruto: bytes, cabecalho: str, segredo=None, tolerancia=300):
    """X-Pluggy-Signature: t=<unix>,v1=<hex>; v1 = HMAC-SHA256(segredo, f"{t}.{corpo}")."""
    segredo = segredo if segredo is not None else os.environ.get("PLUGGY_WEBHOOK_SECRET", "").strip()
    if not segredo:
        return None                      # assinatura nao configurada
    try:
        partes = dict(p.split("=", 1) for p in (cabecalho or "").split(","))
        t, v1 = partes["t"], partes["v1"]
    except Exception:
        return False
    if abs(time.time() - int(t)) > tolerancia:
        return False
    calc = hmac.new(segredo.encode(), t.encode() + b"." + corpo_bruto, hashlib.sha256).hexdigest()
    return hmac.compare_digest(calc, v1)


if __name__ == "__main__":       # teste rapido: python pluggy_integration.py
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(os.path.dirname(__file__), "..", "config", ".env"))
    except Exception:
        pass
    if not configurado():
        print("Sem PLUGGY_CLIENT_ID/PLUGGY_CLIENT_SECRET no config/.env")
    else:
        api_key()
        print("Autenticou. Conectores disponiveis:", len(conectores()))
