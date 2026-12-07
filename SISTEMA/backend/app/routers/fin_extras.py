"""
FINANCEIRO - complementos da tela do Financeiro (KPIs, contas, grafico, parcelado, transferencia, NF).

Arquivo aditivo: nao altera fin.py nem fin_rotinas.py. Reaproveita a conexao, o schema e a regra
de visibilidade de la.

  GET  /api/fin/saldos                  saldo de cada conta e o saldo total
  GET  /api/fin/serie                   receitas x despesas mes a mes (grafico de barras)
  GET  /api/fin/painel                  agregacoes do Painel (serie, saldo, categorias, atraso, mapa)
  POST /api/fin/lancamentos/parcelado   divide um TOTAL em N parcelas (sobra na ultima)
  POST /api/fin/transferencia           move dinheiro entre duas contas
  GET  /api/fin/nota/pendentes          o que viraria nota fiscal (nao emite)
  POST /api/fin/nota/emitir             emite nota (SIMULA por padrao)

O POST /api/fin/lancamentos do fin.py aceita "parcelas" e repete o valor em cada uma
(3x de R$ 100,00); o /parcelado divide o total (33,33 + 33,33 + 33,34). Use
valor_por_parcela=true aqui para o comportamento antigo com os campos de rastreio.

Acrescenta a fin_lancamentos as colunas parcela, total_parcelas, grupo_parcela e nf_*
via ALTER TABLE idempotente. DINHEIRO EM CENTAVOS (inteiro), igual ao fin.py.
Quem acessa: admin ou quem tem acesso_financeiro.
"""
import time
import uuid
from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..deps import requer_financeiro
from .fin import BASE_VIVOS, _con, _schema

router = APIRouter(prefix="/api/fin", tags=["financeiro-proprio"])


# --------------------------------------------------------------- schema extra
# Colunas que o parcelamento precisa. ALTER TABLE so do que faltar, a cada
# chamada, igual ao resto do projeto (nao ha Alembic aqui).
COLUNAS_EXTRA = {
    "parcela": "INTEGER",                 # 3, em "3/12"
    "total_parcelas": "INTEGER",          # 12, em "3/12"
    "grupo_parcela": "TEXT",              # mesmo id nas 12 parcelas, para achar as irmas
}


def _schema_extra(c):
    _schema(c)
    tem = {r[1] for r in c.execute("PRAGMA table_info(fin_lancamentos)")}
    for col, tipo in COLUNAS_EXTRA.items():
        if col not in tem:
            c.execute(f"ALTER TABLE fin_lancamentos ADD COLUMN {col} {tipo}")
    c.execute("CREATE INDEX IF NOT EXISTS ix_fin_grupo_parc "
              "ON fin_lancamentos (grupo_parcela)")
    c.commit()


def _fim_do_mes(mes):
    """'2026-11' -> '2026-11-30'"""
    ini = date.fromisoformat(mes[:7] + "-01")
    return ((ini.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).isoformat()


def _soma_mes(mes, n):
    """Anda n meses em cima de 'AAAA-MM'."""
    a, m = int(mes[:4]), int(mes[5:7])
    t = a * 12 + (m - 1) + n
    return f"{t // 12:04d}-{t % 12 + 1:02d}"


def _cent(v):
    return int(round(float(v) * 100))


# -------------------------------------------------------------------- saldos
@router.get("/saldos")
def saldos(ate: Optional[str] = None, user=Depends(requer_financeiro)):
    """
    Saldo por conta = o que JA foi pago/recebido naquela conta ate a data.

    Conta so o que tem pagamento preenchido (dinheiro que de fato entrou ou
    saiu). Diferente do cartao "previsto", que olha vencimento.

    Aqui, ao contrario de /resumo, NAO se exclui o grupo transferencia: mover
    dinheiro de uma conta para outra nao muda o total, mas muda o saldo de
    cada uma das duas. Registro interno tambem entra, porque ele existe
    justamente para fechar o saldo da conta.
    """
    ate = (ate or date.today().isoformat())[:10]
    c = _con()
    try:
        _schema_extra(c)
        linhas = c.execute(
            "SELECT k.id, k.nome, k.instituicao, k.ativo, "
            "       COALESCE(SUM(CASE WHEN l.tipo='receita' THEN l.valor_cent "
            "                         ELSE -l.valor_cent END), 0) AS saldo_cent, "
            "       COUNT(l.id) AS movimentos "
            "  FROM fin_contas k "
            "  LEFT JOIN fin_lancamentos l "
            "         ON l.conta_id = k.id AND " + BASE_VIVOS +
            "        AND l.pagamento IS NOT NULL AND l.pagamento <= ? "
            " GROUP BY k.id ORDER BY k.ativo DESC, k.nome", (ate,)).fetchall()

        contas = [{"id": r["id"], "nome": r["nome"], "instituicao": r["instituicao"],
                   "ativo": bool(r["ativo"]), "movimentos": r["movimentos"],
                   "saldo": round(r["saldo_cent"] / 100, 2)} for r in linhas]

        # ATRASADO = venceu ate a data e continua sem pagamento, de QUALQUER mes; alimenta o
        # "previsto" (saldo + atrasado a receber - atrasado a pagar). O futuro em aberto nao entra.
        # Fora do grupo transferencia e fora de registro interno, como no /resumo.
        atr = c.execute(
            "SELECT COALESCE(SUM(CASE WHEN l.tipo='receita' THEN l.valor_cent END), 0) AS rec, "
            "       COALESCE(SUM(CASE WHEN l.tipo<>'receita' THEN l.valor_cent END), 0) AS desp "
            "  FROM fin_lancamentos l "
            "  LEFT JOIN fin_categorias k ON k.id = l.categoria_id "
            " WHERE " + BASE_VIVOS +
            "   AND l.pagamento IS NULL AND l.vencimento <= ? "
            "   AND l.interno = 0 "
            "   AND COALESCE(k.grupo,'operacional') <> 'transferencia'", (ate,)).fetchone()
        a_receber = round((atr["rec"] or 0) / 100, 2)
        a_pagar = round((atr["desp"] or 0) / 100, 2)
        total = round(sum(x["saldo"] for x in contas), 2)
        return {"ate": ate, "contas": contas, "total": total,
                "atrasado_a_receber": a_receber,
                "atrasado_a_pagar": a_pagar,
                "previsto": round(total + a_receber - a_pagar, 2)}
    finally:
        c.close()


# --------------------------------------------------------------------- serie
@router.get("/serie")
def serie(meses: int = 5, ate: Optional[str] = None, por: str = "vencimento",
          user=Depends(requer_financeiro)):
    """
    Receitas x despesas mes a mes, para o grafico de barras.

    Mesma regra de corte do /resumo (fin.py): fora registro interno e fora
    categoria do grupo transferencia, senao o grafico conta dinheiro que so
    mudou de bolso.

    por = vencimento | pagamento | competencia
    """
    meses = max(1, min(int(meses), 24))
    fim_mes = (ate or date.today().isoformat())[:7]
    campo = {"pagamento": "l.pagamento", "competencia": "l.competencia"}.get(por, "l.vencimento")
    corte = 7 if por == "competencia" else 10

    c = _con()
    try:
        _schema_extra(c)
        primeiro = _soma_mes(fim_mes, -(meses - 1))
        ini = primeiro + "-01"
        fim = _fim_do_mes(fim_mes)
        if por == "competencia":
            ini, fim = primeiro, fim_mes

        linhas = c.execute(
            f"SELECT substr({campo}, 1, 7) AS mes, l.tipo, "
            "        COALESCE(SUM(l.valor_cent), 0) AS cent, COUNT(*) AS qtd "
            "  FROM fin_lancamentos l "
            "  LEFT JOIN fin_categorias k ON k.id = l.categoria_id "
            " WHERE " + BASE_VIVOS +
            "   AND l.interno = 0 "
            "   AND COALESCE(k.grupo, 'operacional') <> 'transferencia' "
            f"  AND {campo} IS NOT NULL "
            f"  AND substr({campo}, 1, {corte}) >= ? AND substr({campo}, 1, {corte}) <= ? "
            " GROUP BY mes, l.tipo", (ini[:corte], fim[:corte])).fetchall()

        caixa = {}
        for r in linhas:
            d = caixa.setdefault(r["mes"], {"receita": 0, "despesa": 0,
                                            "qtd_receita": 0, "qtd_despesa": 0})
            d[r["tipo"]] = round(r["cent"] / 100, 2)
            d["qtd_" + r["tipo"]] = r["qtd"]

        # devolve os meses em sequencia, inclusive os vazios (o grafico precisa
        # da barra zerada, senao o eixo X pula mes)
        saida = []
        for i in range(meses):
            m = _soma_mes(primeiro, i)
            d = caixa.get(m, {"receita": 0, "despesa": 0, "qtd_receita": 0, "qtd_despesa": 0})
            saida.append({"mes": m, "receita": d["receita"], "despesa": d["despesa"],
                          "saldo": round(d["receita"] - d["despesa"], 2),
                          "qtd_receita": d["qtd_receita"], "qtd_despesa": d["qtd_despesa"]})
        return {"por": por, "meses": saida}
    finally:
        c.close()


# ---------------------------------------------------------------- parcelado
class Parcelado(BaseModel):
    tipo: str                              # receita | despesa
    valor: float                           # valor TOTAL, dividido entre as parcelas
    vencimento: str                        # AAAA-MM-DD da 1a parcela
    parcelas: int
    descricao: Optional[str] = None
    competencia: Optional[str] = None      # AAAA-MM da 1a; as outras andam junto
    conta_id: Optional[int] = None
    categoria_id: Optional[int] = None
    centro_id: Optional[int] = None
    pessoa_nome: Optional[str] = None
    pessoa_doc: Optional[str] = None
    processo_numero: Optional[str] = None
    lawsuit_id: Optional[int] = None
    responsavel: Optional[str] = None
    interno: int = 0
    obs: Optional[str] = None
    valor_por_parcela: bool = False        # True = 'valor' ja e o de CADA parcela


@router.post("/lancamentos/parcelado")
def criar_parcelado(p: Parcelado, user=Depends(requer_financeiro)):
    """
    Cria as N parcelas de uma vez ("Parcelado" do modal de lancamento).

    O vencimento anda de mes em mes. Dia 31 em mes curto cai no ultimo dia do
    mes (31/01 -> 28/02), que e como banco e cartao fazem.

    A sobra da divisao vai na ULTIMA parcela, para a soma bater exatamente com
    o total pedido (3 parcelas de R$ 100,00 = 33,33 + 33,33 + 33,34).
    """
    if p.tipo not in ("receita", "despesa"):
        raise HTTPException(400, "tipo deve ser receita ou despesa")
    n = int(p.parcelas)
    if n < 2 or n > 360:
        raise HTTPException(400, "parcelas deve ser de 2 a 360")
    try:
        venc0 = date.fromisoformat(p.vencimento[:10])
    except ValueError:
        raise HTTPException(400, "vencimento deve ser AAAA-MM-DD")

    total_cent = _cent(p.valor)
    if total_cent <= 0:
        raise HTTPException(400, "valor deve ser maior que zero")
    if p.valor_por_parcela:
        cada, sobra = total_cent, 0
    else:
        cada, sobra = divmod(total_cent, n)
        if cada <= 0:
            raise HTTPException(400, "valor pequeno demais para esse tanto de parcela")

    comp0 = (p.competencia or p.vencimento[:7])[:7]
    grupo = uuid.uuid4().hex[:12]
    agora = time.time()
    quem = getattr(user, "email", None) or getattr(user, "nome", None) or "sistema"

    c = _con()
    try:
        _schema_extra(c)
        ids = []
        for i in range(n):
            # anda i meses sem estourar o ultimo dia do mes
            alvo = _soma_mes(venc0.isoformat()[:7], i)
            ultimo = int(_fim_do_mes(alvo)[8:10])
            venc = f"{alvo}-{min(venc0.day, ultimo):02d}"
            cent = cada + (sobra if i == n - 1 else 0)
            desc = (p.descricao or "").strip()
            desc = f"{desc} ({i + 1}/{n})" if desc else f"Parcela {i + 1}/{n}"

            cur = c.execute(
                "INSERT INTO fin_lancamentos "
                "(tipo, descricao, valor_cent, vencimento, competencia, conta_id, categoria_id, "
                " centro_id, pessoa_nome, pessoa_doc, processo_numero, lawsuit_id, responsavel, "
                " interno, recorrente, origem, obs, parcela, total_parcelas, grupo_parcela, "
                " criado_por, criado_em) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,'manual',?,?,?,?,?,?)",
                (p.tipo, desc, cent, venc, _soma_mes(comp0, i), p.conta_id, p.categoria_id,
                 p.centro_id, p.pessoa_nome, p.pessoa_doc, p.processo_numero, p.lawsuit_id,
                 p.responsavel, int(bool(p.interno)), p.obs, i + 1, n, grupo, quem, agora))
            ids.append(cur.lastrowid)
            c.execute("INSERT INTO fin_historico (lancamento_id, acao, detalhe, por, em) "
                      "VALUES (?,?,?,?,?)",
                      (cur.lastrowid, "criado", f"parcela {i + 1}/{n} (grupo {grupo})", quem, agora))
        c.commit()
        return {"ok": True, "grupo_parcela": grupo, "parcelas": n, "ids": ids,
                "total": round(total_cent / 100, 2) if not p.valor_por_parcela
                         else round(cada * n / 100, 2)}
    finally:
        c.close()


# ------------------------------------------------------------- transferencia
class Transferencia(BaseModel):
    conta_origem_id: int
    conta_destino_id: int
    valor: float
    data: str                              # AAAA-MM-DD
    descricao: Optional[str] = None
    categoria_id: Optional[int] = None     # se vazio, procura uma do grupo transferencia
    centro_id: Optional[int] = None
    pago: bool = True                      # transferencia normalmente ja aconteceu


@router.post("/transferencia")
def transferir(t: Transferencia, user=Depends(requer_financeiro)):
    """
    Botao da seta dupla: tira de uma conta e poe na outra.

    Vira um PAR de lancamentos (uma despesa na origem, uma receita
    no destino) com categoria do grupo 'transferencia'. Fica compativel com o
    fechamento, que ja sabe ignorar esse grupo (fin.py, GRUPOS) - o dinheiro so
    mudou de bolso, nao e receita nem despesa do escritorio.

    Os dois lancamentos compartilham o mesmo grupo_parcela, para dar para achar
    um a partir do outro e estornar os dois juntos.
    """
    if t.conta_origem_id == t.conta_destino_id:
        raise HTTPException(400, "conta de origem e destino sao a mesma")
    cent = _cent(t.valor)
    if cent <= 0:
        raise HTTPException(400, "valor deve ser maior que zero")
    try:
        dia = date.fromisoformat(t.data[:10]).isoformat()
    except ValueError:
        raise HTTPException(400, "data deve ser AAAA-MM-DD")

    c = _con()
    try:
        _schema_extra(c)
        origem = c.execute("SELECT nome FROM fin_contas WHERE id=?", (t.conta_origem_id,)).fetchone()
        destino = c.execute("SELECT nome FROM fin_contas WHERE id=?", (t.conta_destino_id,)).fetchone()
        if not origem or not destino:
            raise HTTPException(404, "conta nao encontrada")

        cat = t.categoria_id
        if not cat:
            r = c.execute("SELECT id FROM fin_categorias WHERE grupo='transferencia' AND ativo=1 "
                          "ORDER BY (nome LIKE '%TRANSFER%') DESC, nome LIMIT 1").fetchone()
            if not r:
                raise HTTPException(400, "nao ha categoria do grupo transferencia cadastrada; "
                                         "crie uma ou informe categoria_id")
            cat = r["id"]

        base = (t.descricao or "").strip() or "Transferencia entre contas"
        grupo = uuid.uuid4().hex[:12]
        agora = time.time()
        quem = getattr(user, "email", None) or getattr(user, "nome", None) or "sistema"
        pago = dia if t.pago else None
        ids = []

        for tipo, conta_id, rotulo in (
                ("despesa", t.conta_origem_id, f"{base} -> {destino['nome']}"),
                ("receita", t.conta_destino_id, f"{base} <- {origem['nome']}")):
            cur = c.execute(
                "INSERT INTO fin_lancamentos "
                "(tipo, descricao, valor_cent, vencimento, competencia, pagamento, conta_id, "
                " categoria_id, centro_id, interno, origem, grupo_parcela, criado_por, criado_em) "
                "VALUES (?,?,?,?,?,?,?,?,?,0,'manual',?,?,?)",
                (tipo, rotulo, cent, dia, dia[:7], pago, conta_id, cat, t.centro_id,
                 grupo, quem, agora))
            ids.append(cur.lastrowid)
            c.execute("INSERT INTO fin_historico (lancamento_id, acao, detalhe, por, em) "
                      "VALUES (?,?,?,?,?)",
                      (cur.lastrowid, "criado",
                       f"transferencia {origem['nome']} -> {destino['nome']} (grupo {grupo})",
                       quem, agora))
        c.commit()
        return {"ok": True, "grupo": grupo, "ids": ids,
                "valor": round(cent / 100, 2),
                "de": origem["nome"], "para": destino["nome"]}
    finally:
        c.close()


# --------------------------------------------------------------------- painel
# As agregacoes do Painel. Vem do servidor, nao do navegador, por dois motivos:
# a tela carrega no maximo 5.000 lancamentos do MES filtrado, e o painel precisa
# de varios meses e de TODO o atrasado; e somar 5.000 linhas no navegador a cada
# troca de filtro e desperdicio. Mesma regra de corte do /resumo: fora registro
# interno e fora o grupo transferencia, senao dinheiro que so mudou de bolso
# aparece como receita e despesa.
FAIXAS_ATRASO = ((1, 30), (31, 60), (61, 90), (91, 365), (366, 99999))


@router.get("/painel")
def painel(meses: int = 6, ate: Optional[str] = None, topo: int = 8,
           user=Depends(requer_financeiro)):
    ate = (ate or date.today().isoformat())[:10]
    meses = max(1, min(24, int(meses or 6)))
    topo = max(3, min(20, int(topo or 8)))
    mes_fim = ate[:7]
    mes_ini = _soma_mes(mes_fim, -(meses - 1))
    ini = mes_ini + "-01"
    fim = _fim_do_mes(mes_fim)

    c = _con()
    try:
        _schema_extra(c)
        VIVO = (" FROM fin_lancamentos l "
                " LEFT JOIN fin_categorias k ON k.id = l.categoria_id "
                " WHERE " + BASE_VIVOS + " AND l.interno = 0 "
                "   AND COALESCE(k.grupo,'operacional') <> 'transferencia' ")

        # 1) receita x despesa por mes de vencimento
        linhas = c.execute(
            "SELECT substr(l.vencimento,1,7) AS mes, l.tipo, SUM(l.valor_cent) AS t"
            + VIVO + " AND l.vencimento BETWEEN ? AND ? GROUP BY mes, l.tipo",
            (ini, fim)).fetchall()
        mapa = {}
        for r in linhas:
            d = mapa.setdefault(r["mes"], {"receita": 0, "despesa": 0})
            d["receita" if r["tipo"] == "receita" else "despesa"] += r["t"] or 0
        serie_meses = []
        m = mes_ini
        for _ in range(meses):
            d = mapa.get(m, {"receita": 0, "despesa": 0})
            serie_meses.append({"mes": m,
                                "receita": round(d["receita"] / 100, 2),
                                "despesa": round(d["despesa"] / 100, 2),
                                "resultado": round((d["receita"] - d["despesa"]) / 100, 2)})
            m = _soma_mes(m, 1)

        # 2) saldo no fim de cada mes: tudo que foi PAGO ate aquele dia.
        # Acumulado desde sempre, nao do periodo - senao a linha comeca do zero
        # e parece que o escritorio nasceu seis meses atras.
        saldo = []
        for x in serie_meses:
            f = _fim_do_mes(x["mes"])
            r = c.execute(
                "SELECT COALESCE(SUM(CASE WHEN l.tipo='receita' THEN l.valor_cent "
                "                         ELSE -l.valor_cent END),0) AS s"
                + VIVO + " AND l.pagamento IS NOT NULL AND l.pagamento <= ?",
                (f,)).fetchone()
            saldo.append({"mes": x["mes"], "saldo": round((r["s"] or 0) / 100, 2)})

        # 3) por categoria, no periodo, topo N + "Outras"
        def por_categoria(tipo):
            rs = c.execute(
                "SELECT COALESCE(k.nome,'(sem categoria)') AS nome, SUM(l.valor_cent) AS t"
                + VIVO + " AND l.tipo = ? AND l.vencimento BETWEEN ? AND ? "
                " GROUP BY nome ORDER BY t DESC", (tipo, ini, fim)).fetchall()
            itens = [{"nome": r["nome"], "valor": round((r["t"] or 0) / 100, 2)} for r in rs]
            if len(itens) > topo:
                resto = round(sum(x["valor"] for x in itens[topo:]), 2)
                itens = itens[:topo] + [{"nome": "Outras (%d)" % (len(itens) - topo),
                                         "valor": resto}]
            return itens

        # 4) atrasado por idade do vencimento (so o que nao foi pago)
        aging = []
        for de, ate_d in FAIXAS_ATRASO:
            r = c.execute(
                "SELECT COALESCE(SUM(CASE WHEN l.tipo='receita' THEN l.valor_cent END),0) AS rec, "
                "       COALESCE(SUM(CASE WHEN l.tipo<>'receita' THEN l.valor_cent END),0) AS desp, "
                "       COUNT(*) AS n"
                + VIVO + " AND l.pagamento IS NULL "
                "   AND julianday(?) - julianday(l.vencimento) BETWEEN ? AND ?",
                (ate, de, ate_d)).fetchone()
            rotulo = ("%d a %d dias" % (de, ate_d)) if ate_d < 99999 else "mais de 1 ano"
            if (de, ate_d) == (91, 365):
                rotulo = "3 a 12 meses"
            aging.append({"faixa": rotulo,
                          "receber": round((r["rec"] or 0) / 100, 2),
                          "pagar": round((r["desp"] or 0) / 100, 2),
                          "qtd": r["n"] or 0})

        # 5) matriz mes x categoria (despesa) para o mapa de calor: mostra em que mes
        # cada categoria pesou, o que nem a serie nem o anel mostram.
        nomes = [x["nome"] for x in por_categoria("despesa") if not x["nome"].startswith("Outras")]
        matriz = []
        if nomes:
            marcas = ",".join("?" * len(nomes))
            rs = c.execute(
                "SELECT COALESCE(k.nome,'(sem categoria)') AS nome, "
                "       substr(l.vencimento,1,7) AS mes, SUM(l.valor_cent) AS t"
                + VIVO + " AND l.tipo='despesa' AND l.vencimento BETWEEN ? AND ? "
                "   AND COALESCE(k.nome,'(sem categoria)') IN (" + marcas + ") "
                " GROUP BY nome, mes", [ini, fim] + nomes).fetchall()
            celas = {}
            for r in rs:
                celas[(r["nome"], r["mes"])] = round((r["t"] or 0) / 100, 2)
            for nome in nomes:
                linha = [celas.get((nome, x["mes"]), 0) for x in serie_meses]
                matriz.append({"nome": nome, "valores": linha,
                               "total": round(sum(linha), 2)})

        rec_t = round(sum(x["receita"] for x in serie_meses), 2)
        desp_t = round(sum(x["despesa"] for x in serie_meses), 2)
        return {
            "de": mes_ini, "ate": mes_fim, "meses": serie_meses, "saldo": saldo,
            "despesa_categoria": por_categoria("despesa"),
            "receita_categoria": por_categoria("receita"),
            "aging": aging,
            "matriz": matriz,
            "matriz_meses": [x["mes"] for x in serie_meses],
            "resumo": {"receita": rec_t, "despesa": desp_t,
                       "resultado": round(rec_t - desp_t, 2),
                       "pct_despesa": round(desp_t / rec_t * 100, 1) if rec_t else None},
        }
    finally:
        c.close()


# ----------------------------------------------------------------- nota fiscal
# Emissao a partir do lancamento. Nota de cobranca do Asaas sai pelo proprio Asaas;
# aqui entra o lancamento que nao nasceu de cobranca (digitado a mao, importado,
# extrato do banco, dinheiro). Ver fin_nota.py.
COLUNAS_NF = {
    "nf_id": "TEXT",            # inv_000... do Asaas
    "nf_status": "TEXT",        # AUTHORIZED | SCHEDULED | ERROR | CANCELLED
    "nf_em": "REAL",            # quando emitimos
    "nf_erro": "TEXT",          # ultima recusa, para a tela mostrar
}


def _schema_nf(c):
    tem = {r[1] for r in c.execute("PRAGMA table_info(fin_lancamentos)")}
    for col, tipo in COLUNAS_NF.items():
        if col not in tem:
            c.execute(f"ALTER TABLE fin_lancamentos ADD COLUMN {col} {tipo}")
    c.commit()


def _lanc_para_nota(c, onde="", args=(), limite=200):
    """Lancamentos com o que a nota precisa, incluindo o grupo da categoria."""
    sql = ("SELECT l.id, l.tipo, l.descricao, l.valor_cent, l.vencimento, l.pagamento, "
           "       l.competencia, l.pessoa_nome, l.pessoa_doc, l.processo_numero, "
           "       l.interno, l.origem, l.conciliado_ref, "
           "       l.nf_id, l.nf_status, l.nf_erro, "
           "       COALESCE(k.grupo,'operacional') AS grupo "
           "  FROM fin_lancamentos l "
           "  LEFT JOIN fin_categorias k ON k.id = l.categoria_id "
           " WHERE " + BASE_VIVOS + (" AND " + onde if onde else "") +
           " ORDER BY l.pagamento DESC, l.id DESC LIMIT ?")
    saida = []
    for r in c.execute(sql, list(args) + [limite]).fetchall():
        d = dict(r)
        d["valor"] = round((d.pop("valor_cent") or 0) / 100, 2)
        saida.append(d)
    return saida


@router.get("/nota/pendentes")
def nota_pendentes(limite: int = 50, user=Depends(requer_financeiro)):
    """O que viraria nota, e o que falta no que nao vira. Nao emite nada."""
    from . import fin_nota as NF
    c = _con()
    try:
        _schema_extra(c)
        _schema_nf(c)
        itens = _lanc_para_nota(c, "l.tipo='receita' AND l.nf_id IS NULL", (), 4000)
        try:
            idx = NF.indice_notas_emitidas()
        except NF.NotaErro as e:
            raise HTTPException(503, 'Nota fiscal indisponivel: %s' % str(e)[:160])
        prontos, barrados = [], []
        for l in itens:
            faltas = NF.pendencias(l, idx)
            alvo = barrados if faltas else prontos
            alvo.append({"id": l["id"], "descricao": l["descricao"], "valor": l["valor"],
                         "pagamento": l["pagamento"], "cliente": l["pessoa_nome"],
                         "doc": l["pessoa_doc"], "origem": l["origem"],
                         "faltas": faltas})
        return {"prontos": prontos[:limite], "total_prontos": len(prontos),
                "barrados": barrados[:limite], "total_barrados": len(barrados),
                "valor_pronto": round(sum(x["valor"] for x in prontos), 2)}
    finally:
        c.close()


class EmitirNota(BaseModel):
    ids: Optional[list] = None      # vazio = todos os prontos
    executar: bool = False          # False = simula, e o padrao de proposito
    limite: int = 20


@router.post("/nota/emitir")
def nota_emitir(p: EmitirNota, user=Depends(requer_financeiro)):
    """Emite a nota. SIMULA por padrao: `executar` tem de vir true de propósito.

    Nota fiscal nao se desfaz com Ctrl+Z, entao o caminho e: ver em
    /nota/pendentes, simular aqui, e so depois executar.
    """
    from . import fin_nota as NF
    c = _con()
    try:
        _schema_extra(c)
        _schema_nf(c)
        if p.ids:
            marcas = ",".join("?" * len(p.ids))
            itens = _lanc_para_nota(c, "l.id IN (" + marcas + ")", p.ids, len(p.ids))
        else:
            itens = _lanc_para_nota(c, "l.tipo='receita' AND l.nf_id IS NULL", (), 4000)
            idx = NF.indice_notas_emitidas()
            itens = [x for x in itens if not NF.pendencias(x, idx)]
        limite = max(1, min(int(p.limite or 20), NF.MAX_POR_RODADA))
        itens = itens[:limite]
        if not p.ids:
            pass
        else:
            idx = NF.indice_notas_emitidas()
        saida = []
        for l in itens:
            try:
                r = NF.emitir(l, executar=bool(p.executar), indice=idx)
            except NF.NotaErro as e:
                r = {"ok": False, "id": l["id"], "faltas": [str(e)]}
                if p.executar:
                    c.execute("UPDATE fin_lancamentos SET nf_erro=? WHERE id=?",
                              (str(e)[:400], l["id"]))
            if p.executar and r.get("ok") and r.get("nota"):
                c.execute("UPDATE fin_lancamentos SET nf_id=?, nf_status=?, nf_em=?, "
                          "nf_erro=NULL WHERE id=?",
                          (r["nota"], r.get("status"), time.time(), l["id"]))
            saida.append(r)
        c.commit()
        return {"executado": bool(p.executar), "quantas": len(saida),
                "limite_aplicado": limite, "resultado": saida}
    finally:
        c.close()
