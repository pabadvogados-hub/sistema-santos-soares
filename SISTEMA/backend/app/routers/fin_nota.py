"""
NOTA FISCAL AVULSA (NFS-e pelo Asaas) a partir do lancamento do financeiro.

Cobranca do Asaas paga ja pode ter nota emitida pelo proprio Asaas (atrelada ao `payment`).
Este modulo cobre o lancamento que NAO nasceu de cobranca Asaas (digitado a mao, importado,
extrato do banco, dinheiro): emite nota avulsa pelo cliente (`customer`).

CONFIGURACAO (config/.env) - sem ela nada e emitido:
  FIN_NF_SERVICO        descricao/codigo do servico como aparece numa nota JA AUTORIZADA da
                        conta Asaas do escritorio (ex.: "17.14/... - SERVICOS DE ADVOCACIA")
  FIN_NF_ISS            aliquota de ISS em % (ex.: 2.0); copiar de nota autorizada, com o contador
  FIN_NF_RETER_ISS      1 = ISS retido pelo tomador (padrao 0)
  FIN_NF_DESDE          DATA DE CORTE AAAA-MM-DD: nada recebido antes dela vira nota, nunca.
                        Vazia = nenhuma nota sai (trava contra emissao retroativa em massa).
Imposto de nota fiscal nao e lugar para palpite: os valores vem de nota real, com o contador sabendo.
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

BASE = "https://api.asaas.com/v3"
UA = "SistemaEscritorio-Financeiro/1.0"
_PROJ = Path(__file__).resolve().parents[4]


def _env(chave, padrao=""):
    v = os.getenv(chave, "").strip()
    if v:
        return v.strip('"').replace("$$", "$")
    for cand in (os.getenv("ESC_CONFIG_ENV") or "", str(_PROJ / "config" / ".env"), "/opt/escritorio/config/.env"):
        if not cand:
            continue
        try:
            for linha in open(cand, encoding="utf-8", errors="replace"):
                if linha.startswith(chave + "="):
                    return linha.split("=", 1)[1].strip().strip('"').replace("$$", "$")
        except OSError:
            continue
    return padrao


def _num(chave, padrao=0.0):
    try:
        return float((_env(chave) or str(padrao)).replace(",", "."))
    except ValueError:
        return padrao


SERVICO = _env("FIN_NF_SERVICO")
IMPOSTOS = {
    "retainIss": _env("FIN_NF_RETER_ISS") == "1",
    "iss": _num("FIN_NF_ISS", 0.0),
    "inss": 0.0,
    "ir": 0.0,
    "csll": 0.0,
    "pis": 0.0,
    "cofins": 0.0,
}

# --- travas -------------------------------------------------------------------
# Nota fiscal e documento com efeito legal e cancelar depois da trabalho. Por isso:
MAX_POR_RODADA = 20          # nunca dispara em lote grande sem alguem olhando
VALOR_MINIMO = 1.00          # centavo solto nao merece nota

# DATA DE CORTE - a trava mais importante deste arquivo. Ligar a emissao sem corte emitiria
# anos de nota retroativa de uma vez, criando imposto sobre competencia ja fechada.
# Nada com pagamento ANTES desta data entra, nunca, nem manualmente. Sem data = nada entra.
NF_DESDE = _env("FIN_NF_DESDE")

# Origem que o Asaas JA cobre. Atencao: se o financeiro e alimentado por importacao, a origem
# nao e 'asaas'; o que barra duplicata de verdade sao as travas de conciliacao e de
# valor+data em pendencias() (e a janela de dias no SYNC/fin_nf_auto.py).
ORIGENS_QUE_O_ASAAS_JA_EMITE = ("asaas",)


class NotaErro(Exception):
    pass


def _token():
    tok = _env("ASAAS_API_TOKEN")
    if tok:
        return tok
    raise NotaErro("ASAAS_API_TOKEN nao encontrado")


def _req(metodo, rota, params=None, corpo=None):
    url = BASE + rota + (("?" + urllib.parse.urlencode(params)) if params else "")
    dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8") if corpo is not None else None
    cab = {"access_token": _token(), "Accept": "application/json", "User-Agent": UA}
    if dados:
        cab["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=dados, headers=cab, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        bruto = e.read().decode("utf-8", "replace")
        try:
            j = json.loads(bruto)
            msg = "; ".join(x.get("description", "") for x in (j.get("errors") or [])) or bruto
        except Exception:
            msg = bruto
        raise NotaErro("Asaas %s %s: %s" % (e.code, rota, msg[:300]))


def so_digitos(v):
    return re.sub(r"\D", "", str(v or ""))


def dv_ok(doc):
    """CPF/CNPJ com digito verificador conferido. Documento errado reprova no
    Asaas depois de a nota ja estar na fila - melhor barrar antes."""
    d = so_digitos(doc)

    def calc(nums, pesos):
        s = sum(int(n) * p for n, p in zip(nums, pesos))
        r = s % 11
        return 0 if r < 2 else 11 - r

    if len(d) == 11:
        if d == d[0] * 11:
            return False
        p1 = calc(d[:9], range(10, 1, -1))
        p2 = calc(d[:10], range(11, 1, -1))
        return d[9:] == "%d%d" % (p1, p2)
    if len(d) == 14:
        if d == d[0] * 14:
            return False
        pa = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        p1 = calc(d[:12], pa)
        p2 = calc(d[:13], [6] + pa)
        return d[12:] == "%d%d" % (p1, p2)
    return False


def achar_ou_criar_cliente(nome, doc, email=None, telefone=None):
    """Acha o cliente no Asaas pelo CPF/CNPJ; cria se nao existir.

    Procurar antes de criar nao e detalhe: criar duplicado espalha o historico
    do mesmo cliente em duas fichas e a conta ja tem duplicados assim.
    """
    d = so_digitos(doc)
    if not dv_ok(d):
        raise NotaErro("CPF/CNPJ invalido ou ausente (%r)" % doc)
    r = _req("GET", "/customers", {"cpfCnpj": d, "limit": 1})
    itens = r.get("data") or []
    if itens:
        return itens[0]["id"], False
    if not nome:
        raise NotaErro("cliente novo exige nome")
    novo = _req("POST", "/customers", corpo={
        "name": nome, "cpfCnpj": d,
        "email": email or None, "mobilePhone": so_digitos(telefone) or None,
        "externalReference": "fin:doc:" + d,
        "notificationDisabled": True,   # a nota nao deve disparar cobranca ao cliente
    })
    return novo["id"], True


def montar(lanc, cliente_id):
    """Monta o corpo da nota a partir do lancamento."""
    desc = (lanc.get("descricao") or "").strip() or "Servicos advocaticios"
    proc = (lanc.get("processo_numero") or "").strip()
    partes = [desc]
    if proc:
        partes.append("Processo " + proc)
    comp = (lanc.get("competencia") or "")[:7]
    if comp:
        partes.append("Competencia " + comp[5:7] + "/" + comp[:4])
    return {
        "customer": cliente_id,
        "serviceDescription": SERVICO + ". " + " - ".join(partes),
        "observations": "Emitida a partir do lancamento %s do financeiro." % lanc["id"],
        "value": round(float(lanc["valor"]), 2),
        "deductions": 0,
        "effectiveDate": (lanc.get("pagamento") or lanc.get("vencimento")
                          or date.today().isoformat())[:10],
        "municipalServiceName": SERVICO,
        "taxes": dict(IMPOSTOS),
        "externalReference": "fin:%s" % lanc["id"],
    }


def ja_tem_nota_no_asaas(valor, data, indice):
    """O Asaas ja emitiu nota deste dinheiro?

    `indice` vem de `indice_notas_emitidas()`. A chave e valor + data efetiva:
    e grosseira, mas erra para o lado seguro - no maximo deixa de emitir uma
    nota que poderia, e isso se conserta a mao; o contrario cria documento
    fiscal duplicado, que nao se conserta a mao.
    """
    if not indice:
        return False
    return (round(float(valor or 0), 2), (data or "")[:10]) in indice


def indice_notas_emitidas(limite=4000):
    """Baixa as notas da conta e devolve o conjunto (valor, data) delas."""
    idx, off = set(), 0
    while off < limite:
        d = _req("GET", "/invoices", {"limit": 100, "offset": off})
        lote = d.get("data") or []
        for n in lote:
            idx.add((round(float(n.get("value") or 0), 2),
                     (n.get("effectiveDate") or "")[:10]))
        off += len(lote)
        if not lote or off >= int(d.get("totalCount") or 0):
            break
    return idx


def pendencias(lanc, indice=None):
    """Por que este lancamento NAO pode virar nota. Lista vazia = pode."""
    faltas = []
    if not NF_DESDE:
        faltas.append("data de corte FIN_NF_DESDE nao configurada (nenhuma nota sai sem ela)")
    if not SERVICO:
        faltas.append("servico da nota (FIN_NF_SERVICO) nao configurado")
    pg = (lanc.get("pagamento") or "")[:10]
    if pg and NF_DESDE and pg < NF_DESDE:
        faltas.append("recebido em %s, antes do corte de %s (nao emitimos "
                      "retroativo)" % (pg, NF_DESDE))
    if (lanc.get("conciliado_ref") or ""):
        # conciliado contra o extrato do Asaas: a cobranca existe la e o Asaas
        # ja emitiu a nota dela
        faltas.append("conciliado com o Asaas (%s): a nota ja saiu de la"
                      % str(lanc.get("conciliado_ref"))[:40])
    if ja_tem_nota_no_asaas(lanc.get("valor"), lanc.get("pagamento"), indice):
        faltas.append("ja existe nota no Asaas com este valor e esta data")
    if lanc.get("tipo") != "receita":
        faltas.append("nao e receita")
    if not lanc.get("pagamento"):
        # emitir nota de dinheiro que ainda nao entrou cria imposto a pagar
        # sobre receita que pode nunca chegar
        faltas.append("ainda nao foi recebido")
    if float(lanc.get("valor") or 0) < VALOR_MINIMO:
        faltas.append("valor abaixo de R$ %.2f" % VALOR_MINIMO)
    if lanc.get("interno"):
        faltas.append("registro interno")
    if (lanc.get("grupo") or "operacional") == "transferencia":
        faltas.append("transferencia entre contas")
    if (lanc.get("origem") or "") in ORIGENS_QUE_O_ASAAS_JA_EMITE:
        faltas.append("veio de cobranca Asaas (o Asaas ja emite; emitir aqui duplicaria)")
    if not dv_ok(lanc.get("pessoa_doc")):
        faltas.append("sem CPF/CNPJ valido do cliente")
    if lanc.get("nf_id"):
        faltas.append("ja tem nota (%s)" % lanc.get("nf_id"))
    return faltas


def emitir(lanc, executar=False, indice=None):
    """Emite a nota de UM lancamento. Com executar=False so devolve o que faria.

    Devolve dict com: ok, motivo/faltas, corpo (o que seria enviado) e, quando
    executar, o id e o status da nota.
    """
    faltas = pendencias(lanc, indice)
    if faltas:
        return {"ok": False, "id": lanc["id"], "faltas": faltas}
    cliente_id, criado = achar_ou_criar_cliente(
        lanc.get("pessoa_nome"), lanc.get("pessoa_doc"),
        lanc.get("pessoa_email"), lanc.get("pessoa_tel")) if executar else ("(simulado)", False)
    corpo = montar(lanc, cliente_id)
    if not executar:
        return {"ok": True, "simulado": True, "id": lanc["id"], "corpo": corpo}
    nota = _req("POST", "/invoices", corpo=corpo)
    return {"ok": True, "id": lanc["id"], "cliente": cliente_id, "cliente_novo": criado,
            "nota": nota.get("id"), "status": nota.get("status"),
            "numero": nota.get("number"), "pdf": nota.get("pdfUrl"),
            "corpo": corpo}


def sincronizar_status(nf_id):
    """Status atual de uma nota (para a tela mostrar AUTORIZADA / erro)."""
    return _req("GET", "/invoices/" + nf_id)


def cancelar(nf_id):
    """Cancela a nota (se o municipio aceitar: supportsCancellation). Para desfazer disparo errado."""
    return _req("POST", "/invoices/%s/cancel" % nf_id)
