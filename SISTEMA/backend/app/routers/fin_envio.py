"""
ENVIO PARA O CLIENTE - cobranca e nota fiscal do financeiro.

So biblioteca padrao + o wa_dapi do SYNC, de proposito: este arquivo e usado por DOIS
lugares, o router fin_mais.py (botao "Enviar cobrancas") e o vigia SYNC/fin_nf_auto.py
(nota fiscal depois de pago), e o vigia roda fora do FastAPI.

O QUE ELE RESOLVE
1. ACHAR O BOLETO. O boleto mora no Asaas. Casamos receita x cobranca do Asaas por
   cliente (CPF/CNPJ, e na falta o nome) + valor (centavo) + vencimento (+-5 dias).
2. NAO COBRAR QUEM NAO DEVE. Lista FINANCEIRO/clientes_nao_cobrar.txt (opcional; um nome
   ou id cus_... por linha) e cobranca aberta com OUTRA do mesmo cliente e mesmo valor
   ja paga perto da data (cadastro duplicado no Asaas, nao inadimplencia).
3. NAO DESLIGAR A IA DO CLIENTE. Mensagem que sai pelo numero do escritorio volta pelo
   webhook como "fromMe" e o atendimento entende que um humano assumiu (ia_ativa=0).
   Grava a mensagem no chat com o id da D-API (o eco cai no dedup) e, se mesmo assim o
   eco desligou a IA e ninguem da equipe falou no meio, religa.
4. E-MAIL do financeiro: FIN_SMTP_USUARIO + FIN_SMTP_SENHA (+ FIN_SMTP_HOST, padrao
   smtp.gmail.com, porta FIN_SMTP_PORTA 587). Sem eles usa o remetente geral do
   escritorio (INTEGRACOES/email_esc.py) se estiver configurado; sem nenhum, o e-mail fica
   "pendente" e o WhatsApp segue sozinho.
"""
import datetime
import difflib
import json
import os
import re
import smtplib
import sqlite3
import ssl
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

PROJ = Path(__file__).resolve().parents[4]                       # /opt/escritorio
DB = os.getenv("ESC_DB") or str(Path(__file__).resolve().parents[2] / "sistema_esc.db")
ASAAS = "https://api.asaas.com/v3"
UA = "SistemaEscritorio-Financeiro/1.0"
AUTOR_CHAT = "fluxo:financeiro-cobranca"
AUTOR_CHAT_NF = "fluxo:financeiro-nota"
BR = datetime.timezone(datetime.timedelta(hours=-3))

DIAS_VENC = 5            # tolerancia de vencimento no casamento receita x boleto
DIAS_REPETIR = 3         # a mesma receita nao recebe cobranca de novo antes disso
DIAS_JA_PAGO = 15        # outra cobranca igual PAGA nessa janela = provavel duplicada


class EnvioErro(Exception):
    pass


# ------------------------------------------------------------------ ambiente
def env(chave, padrao=""):
    v = os.getenv(chave, "").strip()
    if v:
        return v.strip('"').replace("$$", "$")
    for cand in [Path(p) for p in (os.getenv("ESC_CONFIG_ENV"),) if p] + [PROJ / "config" / ".env",
                                                                       Path(__file__).resolve().parents[3] / ".env"]:
        try:
            for linha in open(cand, encoding="utf-8", errors="replace"):
                if linha.startswith(chave + "="):
                    return linha.split("=", 1)[1].strip().strip('"').replace("$$", "$")
        except OSError:
            continue
    return padrao


def nome_escritorio():
    return env("ESCRITORIO_NOME_CURTO") or env("ESCRITORIO_NOME") or "Santos & Soares"


REMETENTE_WHATS = "Financeiro " + nome_escritorio()     # assinatura "*Financeiro <escritorio>:*"


def agora_br():
    return datetime.datetime.now(BR)


def so_digitos(s):
    return re.sub(r"\D", "", str(s or ""))


def sem_acento(s):
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(s or ""))
                   if not unicodedata.combining(ch))


def nome_limpo(s):
    """'FULANO DE TAL_P_A' -> 'FULANO DE TAL' (sufixos internos de comissao)."""
    t = sem_acento(s).upper()
    t = re.sub(r"(_[A-Z]{1,2})+\b", " ", t)
    t = re.sub(r"[^A-Z0-9 ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def mesmo_nome(a, b):
    a, b = nome_limpo(a), nome_limpo(b)
    if not a or not b:
        return False
    if a == b:
        return True
    ta, tb = a.split(), b.split()
    if len(ta) >= 2 and len(tb) >= 2 and ta[0] == tb[0] and ta[-1] == tb[-1]:
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.88


def fmt_br(d):
    t = str(d or "")[:10].split("-")
    return "%s/%s/%s" % (t[2], t[1], t[0]) if len(t) == 3 else str(d or "")


def moeda(v):
    s = "%.2f" % float(v or 0)
    inteiro, cent = s.split(".")
    neg = inteiro.startswith("-")
    inteiro = inteiro.lstrip("-")
    grupos = []
    while len(inteiro) > 3:
        grupos.insert(0, inteiro[-3:])
        inteiro = inteiro[:-3]
    grupos.insert(0, inteiro)
    return ("-" if neg else "") + "R$ " + ".".join(grupos) + "," + cent


def primeiro_nome(nome):
    p = nome_limpo(nome).split()
    return p[0].capitalize() if p else ""


# ------------------------------------------------------------------ asaas
def asaas(metodo, rota, params=None, corpo=None):
    tok = env("ASAAS_API_TOKEN")
    if not tok:
        raise EnvioErro("ASAAS_API_TOKEN nao encontrado")
    url = ASAAS + rota + (("?" + urllib.parse.urlencode(params, doseq=True)) if params else "")
    dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8") if corpo is not None else None
    cab = {"access_token": tok, "Accept": "application/json", "User-Agent": UA}
    if dados:
        cab["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=dados, headers=cab, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        bruto = e.read().decode("utf-8", "replace")
        raise EnvioErro("Asaas %s %s: %s" % (e.code, rota, bruto[:300]))


def asaas_todos(rota, params, limite=2000):
    out, off = [], 0
    while off < limite:
        p = dict(params)
        p.update(limit=100, offset=off)
        d = asaas("GET", rota, p)
        lote = d.get("data") or []
        out += lote
        off += len(lote)
        if not lote or not d.get("hasMore"):
            break
    return out


_CLIENTES = {}


def cliente_asaas(cid):
    if cid not in _CLIENTES:
        try:
            _CLIENTES[cid] = asaas("GET", "/customers/" + cid)
        except EnvioErro:
            _CLIENTES[cid] = {}
    return _CLIENTES[cid]


def _tel_ok(d):
    """Recusa numero de mentira (ex.: 0000000000 no cadastro do Asaas)."""
    if len(d) in (12, 13) and d.startswith("55"):
        d = d[2:]
    if len(d) not in (10, 11) or d[0] == "0" or len(set(d)) <= 2:
        return ""
    return "55" + d


def telefone_de(cli):
    for k in ("mobilePhone", "phone"):
        t = _tel_ok(so_digitos(cli.get(k)))
        if t:
            return t
    return ""


def contatos_extra():
    """FINANCEIRO/contatos_cobranca.txt: quem se cobra por OUTRO contato.
    Uma linha por cliente:  NOME (ou cus_...) | telefone | email1, email2
    Ex.: empresa sem telefone no Asaas que se cobra pelo contato do financeiro dela. Arquivo opcional."""
    out = []
    try:
        for l in open(PROJ / "FINANCEIRO" / "contatos_cobranca.txt", encoding="utf-8", errors="replace"):
            l = l.split("#", 1)[0].strip()
            if not l or "|" not in l:
                continue
            p = [x.strip() for x in l.split("|")]
            out.append((p[0], _tel_ok(so_digitos(p[1] if len(p) > 1 else "")),
                        [e.strip().lower() for e in (p[2] if len(p) > 2 else "").split(",") if "@" in e]))
    except OSError:
        pass
    return out


def contato_de(cli, nome_lanc=""):
    """(telefone, emails, de_onde). O arquivo de excecoes ganha do Asaas."""
    for chave, tel, emails in contatos_extra():
        if (chave.startswith("cus_") and chave == cli.get("id")) or \
           (not chave.startswith("cus_") and nome_limpo(chave) and
                (nome_limpo(chave) in nome_limpo(cli.get("name")) or nome_limpo(chave) in nome_limpo(nome_lanc))):
            return tel or telefone_de(cli), emails or emails_de(cli), "contatos_cobranca.txt"
    return telefone_de(cli), emails_de(cli), "Asaas"


def nome_exibir(nome):
    """'EMPRESA X LTDA_ATUAL' -> 'EMPRESA X LTDA' (sufixos internos fora)."""
    return re.sub(r"(_[A-Za-z]+)+\s*$", "", str(nome or "")).strip()


def eh_empresa(nome, doc=""):
    d = so_digitos(doc)
    if len(d) == 14:
        return True
    if len(d) == 11:
        return False
    return bool(re.search(r"\b(LTDA|EIRELI|S\.?A\.?|ME|EPP|MEI|CONDOMINIO|ASSOCIACAO|COOPERATIVA|TRANSPORTES?|LOGISTICA|INDUSTRIA|COMERCIO)\b",
                          nome_limpo(nome)))


def emails_de(cli):
    out = []
    for e in [cli.get("email")] + str(cli.get("additionalEmails") or "").split(","):
        e = (e or "").strip()
        if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e) and e.lower() not in out:
            out.append(e.lower())
    return out


# ------------------------------------------------------------------ quem nao cobrar
def nao_cobrar():
    """Nomes (ou cus_...) da FINANCEIRO/clientes_nao_cobrar.txt. Fonte da verdade e o arquivo."""
    itens = []
    for cand in (PROJ / "FINANCEIRO" / "clientes_nao_cobrar.txt",):
        try:
            for l in open(cand, encoding="utf-8", errors="replace"):
                l = l.split("#", 1)[0].strip()
                if l:
                    itens.append(l)
        except OSError:
            pass
    return itens


def bloqueado(nome, cliente_id, lista):
    n = nome_limpo(nome)
    for x in lista:
        if x.startswith("cus_"):
            if x == cliente_id:
                return x
        elif nome_limpo(x) and nome_limpo(x) in n:
            return x
    return None


# ------------------------------------------------------------------ casar receita x boleto
def boletos_abertos(de, ate):
    """Cobrancas PENDING/OVERDUE do Asaas com vencimento na janela."""
    itens = []
    for st in ("PENDING", "OVERDUE"):
        itens += asaas_todos("/payments", {"status": st, "dueDate[ge]": de, "dueDate[le]": ate})
    return [p for p in itens if not p.get("deleted")]


def _dias(a, b):
    try:
        return abs((datetime.date.fromisoformat(str(a)[:10]) -
                    datetime.date.fromisoformat(str(b)[:10])).days)
    except ValueError:
        return 999


def casar(lanc, boletos):
    """Melhor cobranca do Asaas para esta receita, ou (None, motivo)."""
    doc = so_digitos(lanc.get("pessoa_doc"))
    valor = round(float(lanc.get("valor") or 0), 2)
    cands = []
    for p in boletos:
        if abs(round(float(p.get("value") or 0), 2) - valor) > 0.011:
            continue
        dd = _dias(p.get("dueDate"), lanc.get("vencimento"))
        if dd > DIAS_VENC:
            continue
        cli = cliente_asaas(p.get("customer"))
        doc_cli = so_digitos(cli.get("cpfCnpj"))
        if doc and doc_cli:
            if doc != doc_cli:
                continue
            nota = 0
        elif mesmo_nome(lanc.get("pessoa_nome"), cli.get("name")):
            nota = 1
        else:
            continue
        cands.append((nota, dd, p, cli))
    if not cands:
        return None, None, "sem boleto no Asaas com este cliente, valor e vencimento"
    cands.sort(key=lambda x: (x[0], x[1]))
    if len(cands) > 1 and cands[0][:2] == cands[1][:2] and cands[0][2]["id"] != cands[1][2]["id"]:
        return None, None, "dois boletos iguais no Asaas para este cliente: conferir a mao"
    return cands[0][2], cands[0][3], None


def ja_pago_em_outra(boleto, cli):
    """Cobranca fantasma: o mesmo cliente tem OUTRA cobranca
    de mesmo valor ja paga perto da data? Entao esta aberta e duplicada, nao divida."""
    try:
        venc = datetime.date.fromisoformat(boleto["dueDate"])
    except (KeyError, ValueError):
        return None
    de = (venc - datetime.timedelta(days=DIAS_JA_PAGO)).isoformat()
    ate = (venc + datetime.timedelta(days=DIAS_JA_PAGO)).isoformat()
    for st in ("RECEIVED", "CONFIRMED", "RECEIVED_IN_CASH"):
        try:
            pagos = asaas_todos("/payments", {"customer": boleto["customer"], "status": st,
                                              "dueDate[ge]": de, "dueDate[le]": ate}, 300)
        except EnvioErro:
            continue
        for p in pagos:
            if p["id"] != boleto["id"] and abs(float(p.get("value") or 0) - float(boleto.get("value") or 0)) < 0.011:
                return "o cliente ja pagou outra cobranca igual em %s" % fmt_br(p.get("paymentDate") or p.get("dueDate"))
    return None


# ------------------------------------------------------------------ banco
def con(ro=False):
    if ro:
        c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True, timeout=30)
    else:
        c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    return c


DDL = [
    """CREATE TABLE IF NOT EXISTS fin_cobranca_envios (
        id INTEGER PRIMARY KEY AUTOINCREMENT, lancamento_id INTEGER, asaas_payment TEXT,
        canal TEXT, destino TEXT, status TEXT, info TEXT, por TEXT, em REAL)""",
    "CREATE INDEX IF NOT EXISTS ix_fin_cob_lanc ON fin_cobranca_envios (lancamento_id)",
    """CREATE TABLE IF NOT EXISTS fin_nf_envios (
        nf_id TEXT, canal TEXT, destino TEXT, status TEXT, info TEXT, lancamento_id INTEGER,
        cliente TEXT, em REAL, PRIMARY KEY (nf_id, canal))""",
]


def schema(c):
    for d in DDL:
        c.execute(d)
    c.commit()


# ------------------------------------------------------------------ whatsapp (sem desligar a IA)
def _wa():
    sync = str(PROJ / "SYNC")
    if sync not in sys.path:
        sys.path.insert(0, sync)
    import wa_dapi
    return wa_dapi


def _conversa(c, tel):
    """Conversa do cliente na linha do escritorio (a mesma por onde o wa_dapi manda)."""
    d = so_digitos(tel)
    if not d:
        return None
    fim = d[-8:]
    numero = int(os.getenv("DAPI_NUMERO_ID") or 1)
    for r in c.execute("SELECT id, contato_telefone, ia_ativa FROM wa_conversas "
                       "WHERE numero_id=? AND contato_telefone LIKE ? ORDER BY atualizado_em DESC",
                       (numero, "%" + fim)):
        t = so_digitos(r["contato_telefone"])
        if t.endswith(d[-10:]) or d.endswith(t[-10:]):
            return r
    return None


def enviar_whatsapp(tel, texto, autor=AUTOR_CHAT):
    """-> (ok, info). Grava no chat do cliente e religa a IA se o eco a desligou."""
    wa = _wa()
    c = con()
    try:
        conv = _conversa(c, tel)
        ia_antes = bool(conv["ia_ativa"]) if conv else False
        ultimo = 0
        if conv:
            r = c.execute("SELECT COALESCE(MAX(id),0) FROM wa_mensagens WHERE conversa_id=?",
                          (conv["id"],)).fetchone()
            ultimo = r[0]
        ok, info = wa.enviar_texto(tel, texto, remetente=REMETENTE_WHATS)
        mid = (info.get("messageId") or info.get("id") or "") if isinstance(info, dict) else ""
        if not ok:
            return False, str(info)[:200]
        if conv and mid:
            quando = datetime.datetime.utcnow().isoformat(sep=" ", timespec="microseconds")
            texto_chat = wa.assinar(texto, REMETENTE_WHATS)
            ja = c.execute("SELECT COUNT(*) FROM wa_mensagens WHERE conversa_id=? AND remote_id=?",
                           (conv["id"], mid)).fetchone()[0]
            if ja:
                c.execute("UPDATE wa_mensagens SET autor=? WHERE conversa_id=? AND remote_id=?",
                          (autor, conv["id"], mid))
            else:
                c.execute("INSERT INTO wa_mensagens (conversa_id, origem, autor, tipo, conteudo, midia_url, "
                          "remote_id, criado_em) VALUES (?,?,?,?,?,?,?,?)",
                          (conv["id"], "atendente", autor, "texto", texto_chat, "", mid, quando))
            c.commit()
            if ia_antes:
                time.sleep(3)          # tempo do eco chegar
                ia = c.execute("SELECT ia_ativa FROM wa_conversas WHERE id=?", (conv["id"],)).fetchone()[0]
                if not ia:
                    outros = c.execute(
                        "SELECT COUNT(*) FROM wa_mensagens WHERE conversa_id=? AND id>? AND remote_id<>? AND "
                        "(origem='ligacao' OR (origem='atendente' AND substr(COALESCE(autor,''),1,6)<>'fluxo:'))",
                        (conv["id"], ultimo, mid)).fetchone()[0]
                    if not outros:
                        c.execute("UPDATE wa_conversas SET ia_ativa=1 WHERE id=?", (conv["id"],))
                        c.commit()
        return True, mid or "enviado"
    finally:
        c.close()


# ------------------------------------------------------------------ e-mail do financeiro
def _email_geral():
    """INTEGRACOES/email_esc.py (remetente geral do escritorio), ou None."""
    integ = str(PROJ / "INTEGRACOES")
    if integ not in sys.path:
        sys.path.insert(0, integ)
    try:
        import email_esc
        return email_esc if email_esc.backend_disponivel() else None
    except Exception:
        return None


def email_configurado():
    return bool(env("FIN_SMTP_USUARIO") and env("FIN_SMTP_SENHA")) or _email_geral() is not None


def enviar_email(para, assunto, texto, html=None):
    usuario = env("FIN_SMTP_USUARIO")
    senha = env("FIN_SMTP_SENHA").replace(" ", "")
    if not (usuario and senha):
        geral = _email_geral()
        if geral is None:
            return False, "pendente: e-mail do financeiro nao configurado (FIN_SMTP_USUARIO/FIN_SMTP_SENHA)"
        ok, erro = geral.enviar(para, assunto, texto, html=html, executar=True)
        return (True, "enviado") if ok else (False, str(erro or "erro")[:200])
    msg = EmailMessage()
    msg["Subject"] = assunto
    msg["From"] = formataddr(("Financeiro " + nome_escritorio(), usuario))
    msg["To"] = ", ".join(para) if isinstance(para, (list, tuple)) else para
    msg["Reply-To"] = usuario
    msg.set_content(texto)
    if html:
        msg.add_alternative(html, subtype="html")
    try:
        with smtplib.SMTP(env("FIN_SMTP_HOST", "smtp.gmail.com"), int(env("FIN_SMTP_PORTA", "587") or 587),
                          timeout=40) as s:
            s.starttls(context=ssl.create_default_context())
            s.login(usuario, senha)
            s.send_message(msg)
        return True, "enviado"
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, str(e)[:160])


def html_simples(paragrafos, links=()):
    """E-mail sobrio: texto + botoes de link. Sem imagem externa (cai em spam)."""
    esc = lambda s: (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    corpo = "".join("<p style='margin:0 0 14px'>%s</p>" % esc(p).replace("\n", "<br>") for p in paragrafos)
    bots = "".join(
        "<p style='margin:0 0 10px'><a href='%s' style='display:inline-block;background:#1d4ed8;color:#fff;"
        "text-decoration:none;padding:10px 16px;border-radius:6px;font-weight:600'>%s</a></p>" % (u, esc(r))
        for r, u in links)
    contato = env("FIN_SMTP_USUARIO") or env("ESCRITORIO_EMAIL")
    return ("<div style='font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.5;color:#1f2937;"
            "max-width:560px'>%s%s<p style='margin:24px 0 0;color:#6b7280;font-size:13px'>%s - "
            "Financeiro%s</p></div>" % (corpo, bots, esc(nome_escritorio()), ("<br>" + esc(contato)) if contato else ""))


# ------------------------------------------------------------------ textos
def saudacao(nome, doc=""):
    """Pessoa: 'Olá, Fulana!'. Empresa (CNPJ): so 'Olá!' (primeiro nome de empresa nao serve)."""
    if eh_empresa(nome, doc) or not primeiro_nome(nome):
        return "Olá! Aqui é o financeiro do %s." % nome_escritorio()
    return "Olá, %s! Aqui é o financeiro do %s." % (primeiro_nome(nome), nome_escritorio())


def texto_cobranca(nome, itens, doc=""):
    """itens: [{descricao, valor, vencimento, link}] do MESMO cliente -> uma mensagem so."""
    hoje = agora_br().date().isoformat()
    l = [saudacao(nome, doc), ""]
    if len(itens) == 1:
        i = itens[0]
        verbo = "venceu em" if i["vencimento"] < hoje else "vence em"
        l.append("Segue o link para pagamento de %s, que %s %s:" % (moeda(i["valor"]), verbo, fmt_br(i["vencimento"])))
        l += ["", i["link"]]
    else:
        l.append("Seguem os links para pagamento:")
        for i in itens:
            verbo = "venceu" if i["vencimento"] < hoje else "vence"
            l += ["", "%s - %s em %s" % (moeda(i["valor"]), verbo, fmt_br(i["vencimento"])), i["link"]]
    l += ["", "Se já pagou, desconsidere esta mensagem. Qualquer dúvida, é só responder aqui."]
    return "\n".join(l)


def texto_nota(nome, valor, numero, link, doc=""):
    l = [saudacao(nome, doc), "",
         "Recebemos o seu pagamento de %s, obrigado!" % moeda(valor),
         "Segue a nota fiscal%s:" % ((" nº %s" % numero) if numero else ""), "", link]
    return "\n".join(l)
