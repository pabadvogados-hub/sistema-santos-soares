# -*- coding: utf-8 -*-
"""
Cobranca de DOCUMENTOS PARA O CONTRATO (pre-contrato).

Elo entre a reuniao com a especialista e a elaboracao do contrato: o card esta parado na coluna
"Documentos" do quadro da AREA (Familia e Sucessoes, Imobiliario, Civel, Trabalhista,
Previdenciario; nomes em SISTEMA/backend/app/whatsapp/funis.py). Este motor manda 1 lembrete
por dia ate:
  - o card SAIR da coluna (a equipe moveu para "Fechou! Contrato enviado" ou outra), ou
  - o contrato dele ja existir na fila da cobranca_assinatura (os documentos chegaram), ou
  - estourar MAX_TOQUES: para o automatico e AVISA a equipe no WhatsApp.

O quadro Contratacao (20) NAO entra aqui: la quem pede e cobra os documentos e o
contratacao_watcher.py, e dois robos cobrando a mesma pessoa e exatamente o que nao pode acontecer.

Fonte da verdade = o proprio CRM (sqlite do sistema, leitura somente). Inicio da contagem = quando
o card entrou na coluna (wa_board_hist); sem historico, a ultima atualizacao do card. Primeiro
lembrete so no dia seguinte a entrada. Envio pela D-API (wa_dapi.py), so em dia util e no horario
da casa. Card com IA desligada (atendimento manual) nao recebe nada: a conversa esta com gente.

USO (cron 1x/dia na VPS):
  python SYNC/cobranca_docs_contrato.py [--enviar]     # sem --enviar = simulacao
  python SYNC/cobranca_docs_contrato.py --status
Config: kit_boasvindas_config.json (checklist_contratacao, alerta_telefone) e config/.env
(COBRANCA_DOCS_ETAPA, COBRANCA_DOCS_QUADROS, COBRANCA_DOCS_MAX_TOQUES, COBRANCA_DOCS_JANELA,
TEL_ALERTA_EQUIPE). Estado: cobranca_docs_contrato_state.json (mesma pasta).
"""
import argparse
import json
import os
import sqlite3
import sys
from datetime import date, datetime, timedelta

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("America/Sao_Paulo")
except Exception:
    TZ = None

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

_DIR = os.path.dirname(os.path.abspath(__file__))
_RAIZ = os.path.dirname(_DIR)
_BACKEND = os.path.join(_RAIZ, "SISTEMA", "backend")
for _p in (os.path.join(_RAIZ, "INTEGRACOES"), _BACKEND, _DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.getenv("ESC_CONFIG_ENV", os.path.join(_RAIZ, "config", ".env")))

from app.whatsapp import funis  # noqa: E402

CONFIG_PATH = os.path.join(_DIR, "kit_boasvindas_config.json")
FILA_ASSINATURA = os.path.join(_DIR, "cobranca_fila.json")
STATE_PATH = os.getenv("COBRANCA_DOCS_STATE", os.path.join(_DIR, "cobranca_docs_contrato_state.json"))

DB = (os.getenv("SISTEMA_DB") or os.getenv("ESC_DB")
      or os.path.join(_BACKEND, "sistema_esc.db"))
ETAPA = os.getenv("COBRANCA_DOCS_ETAPA") or funis.DOCUMENTOS
_q = [int(x) for x in (os.getenv("COBRANCA_DOCS_QUADROS") or "").replace(" ", "").split(",") if x.isdigit()]
# so quadros que TEM a coluna (Empresas nao tem "Documentos") e nunca o da Contratacao
QUADROS = tuple(q for q in (_q or funis.QUADROS_AREA)
                if q != funis.CONTRATACAO and ETAPA in funis.COLUNAS.get(q, ()))
MAX_TOQUES = int(os.getenv("COBRANCA_DOCS_MAX_TOQUES") or 5)
JANELA = tuple(int(x) for x in (os.getenv("COBRANCA_DOCS_JANELA") or "9-19").split("-")[:2])

# Lembretes diarios (toque 1 a 5). Tom institucional, sem emoji e sem travessao.
LEMBRETES = [
    "Olá, {nome}. Passando para lembrar dos documentos para a elaboração do seu contrato.\n\n"
    "Por gentileza, envie quando puder:\n{checklist}\n\n"
    "Pode ser foto por aqui mesmo. Assim que recebermos, preparamos o contrato.",
    "Olá, {nome}. O seu contrato depende apenas destes documentos para ficar pronto:\n{checklist}\n\n"
    "Se tiver qualquer dificuldade com algum deles, é só nos avisar que ajudamos.",
    "{nome}, o seu atendimento está pronto para avançar. Ficam faltando:\n{checklist}\n\n"
    "Pode enviar foto por aqui mesmo.",
    "Olá, {nome}. Não queremos que o seu caso fique parado.\n\n"
    "Consegue nos enviar os documentos hoje?\n{checklist}\n\n"
    "Se tiver dúvida sobre algum deles, nos diga qual que resolvemos juntos.",
    "{nome}, este é o nosso último lembrete automático sobre os documentos.\n\n"
    "Vamos pedir para uma pessoa da nossa equipe entrar em contato para ajudar, combinado?",
]


def _cfg():
    try:
        return json.load(open(CONFIG_PATH, encoding="utf-8"))
    except Exception:
        return {}


def _json(path, default):
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            pass
    return default


def _salvar_estado(e):
    tmp = STATE_PATH + ".tmp"
    json.dump(e, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_PATH)


def _agora():
    return datetime.now(TZ) if TZ else datetime.now()


def _dia_util(d):
    try:
        from app.controladoria_motor.feriados import dia_util_interno
        return dia_util_interno(d)
    except Exception:
        return d.weekday() < 5


def _ddi(tel):
    d = "".join(c for c in str(tel) if c.isdigit())
    return d if d.startswith("55") else "55" + d


def _enviar(telefone, texto):
    """ok so com envio aceito pela D-API."""
    try:
        import wa_dapi
        ok, info = wa_dapi.enviar_texto(_ddi(telefone), texto)
        return bool(ok), {"provedor": "d-api", "body": str(info)[:200]}
    except Exception as e:
        return False, {"erro": str(e)[:200]}


def _dapi_configurado():
    try:
        import wa_dapi
        wa_dapi._cred()
        return True
    except Exception:
        return False


def _tel8(t):
    d = "".join(c for c in str(t or "") if c.isdigit())
    return d[-8:]


def _dia_de(valor):
    """'2026-12-01 10:00:00' / '2026-12-01T..' / epoch -> date."""
    if valor in (None, ""):
        return None
    try:
        return datetime.fromtimestamp(float(valor)).date()
    except (TypeError, ValueError):
        pass
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


def cards_na_etapa(con):
    """{cid: {nome, telefone, desde, ia}} dos cards na coluna de documentos dos quadros de area."""
    if not QUADROS:
        return {}
    q = ("select id, coalesce(contato_nome,''), coalesce(contato_telefone,''), pipeline_id, "
         "atualizado_em, coalesce(ia_ativa,1) from wa_conversas "
         "where etapa=? and pipeline_id in (%s) and coalesce(status,'aberto')!='fechado'"
         % ",".join("?" * len(QUADROS)))
    out = {}
    for cid, nome, tel, pip, atu, ia in con.execute(q, (ETAPA,) + QUADROS):
        r = con.execute("select max(criado_em) from wa_board_hist where conversa_id=? and para_etapa=? "
                        "and para_pipeline=?", (cid, ETAPA, pip)).fetchone()
        desde = _dia_de(r[0] if r else None) or _dia_de(atu)
        out[str(cid)] = {"nome": nome, "telefone": tel, "quadro": pip,
                         "desde": desde.isoformat() if desde else None, "ia": int(ia or 0)}
    return out


def processar(enviar=False):
    agora = _agora()
    hoje = agora.date()
    cfg = _cfg()
    modo = "ENVIAR" if enviar else "SIMULACAO"
    print(f"=== COBRANCA DOCS DO CONTRATO | {hoje} | {modo} | coluna '{ETAPA}' nos quadros {list(QUADROS)} ===")
    if not os.path.exists(DB):
        print(f"Banco do sistema nao encontrado ({DB})."); return
    if enviar and not _dapi_configurado():
        print("Credencial D-API ausente (wa_numeros / DAPI_SESSION+DAPI_TOKEN): nada enviado."); return
    if enviar and not (_dia_util(hoje) and JANELA[0] <= agora.hour < JANELA[1]):
        print(f"Fora do dia util/horario ({JANELA[0]}h-{JANELA[1]}h): nada enviado."); return

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=15)
    con.execute("pragma busy_timeout=8000")
    na_etapa = cards_na_etapa(con)
    con.close()

    # quem ja esta na fila de assinatura tem contrato pronto: os documentos ja chegaram
    fila_ass = _json(FILA_ASSINATURA, {"clientes": {}}).get("clientes") or {}
    ativos = [c for c in fila_ass.values() if not c.get("encerrado") or c.get("assinou")]
    tels_com_contrato = {_tel8(c.get("telefone")) for c in ativos if c.get("telefone")}
    nomes_com_contrato = {(c.get("nome") or "").strip().lower() for c in ativos} - {""}

    est = _json(STATE_PATH, {"leads": {}})
    est.setdefault("leads", {})
    checklist = "\n".join("- " + i for i in cfg.get("checklist_contratacao", []))
    tel_alerta = cfg.get("alerta_telefone") or os.getenv("TEL_ALERTA_EQUIPE", "")

    # quem estava na cobranca e saiu da coluna: encerra
    for cid, st in est["leads"].items():
        if not st.get("encerrado") and cid not in na_etapa:
            print(f"  [#{cid} {st.get('nome', '')}] saiu da coluna '{ETAPA}': encerrando cobranca.")
            st["encerrado"] = True

    if not na_etapa:
        print("Nenhum card na coluna. Nada a cobrar.")
    for cid, d in na_etapa.items():
        nome, tel = d["nome"], d["telefone"]
        st = est["leads"].setdefault(cid, {"toques": 0, "ultimo": None, "encerrado": False,
                                           "alertado": False, "nome": nome, "desde": d["desde"]})
        if st.get("encerrado"):
            # voltou para a coluna depois de encerrado: nova rodada so se entrou de novo depois
            if d["desde"] and d["desde"] != st.get("desde"):
                st.update({"toques": 0, "ultimo": None, "encerrado": False, "alertado": False,
                           "desde": d["desde"]})
            else:
                continue
        if not tel:
            print(f"  [#{cid} {nome}] sem telefone no card: pulo.")
            continue
        if _tel8(tel) in tels_com_contrato or nome.strip().lower() in nomes_com_contrato:
            print(f"  [#{cid} {nome}] contrato ja na fila de assinatura: encerrando.")
            st["encerrado"] = True
            continue
        if not d["ia"]:
            print(f"  [#{cid} {nome}] atendimento manual (IA desligada): a conversa esta com a equipe, pulo.")
            continue
        if d["desde"] == hoje.isoformat():
            print(f"  [#{cid} {nome}] entrou na coluna hoje. 1o lembrete amanha.")
            continue
        if st["ultimo"] == hoje.isoformat():
            print(f"  [#{cid} {nome}] ja recebeu hoje. pulo.")
            continue
        if st["toques"] >= MAX_TOQUES:
            if not st.get("alertado"):
                alerta = (f"Documentos do contrato: {nome} ({tel}), card #{cid}, recebeu "
                          f"{MAX_TOQUES} lembretes e nao enviou. Precisa de contato da equipe.")
                if enviar and tel_alerta:
                    ok, _ = _enviar(tel_alerta, alerta)
                    print(f"  [#{cid} {nome}] ALERTA a equipe -> " + ("ok" if ok else "FALHOU"))
                    st["alertado"] = bool(ok)
                else:
                    print(f"  [#{cid} {nome}] ALERTA (simulacao ou sem telefone de alerta): {alerta}")
                    if enviar:
                        st["alertado"] = True
            continue
        n = st["toques"] + 1
        primeiro = nome.split()[0].title() if nome else ""
        texto = LEMBRETES[n - 1].replace("{nome}", primeiro).replace("{checklist}", checklist)
        if not enviar:
            print(f"  [#{cid} {nome}] toque {n} -> SIMULACAO\n    " + texto.replace("\n", "\n    ")[:400])
            continue
        ok, resp = _enviar(tel, texto)
        print(f"  [#{cid} {nome}] toque {n} -> " + ("ENVIADO" if ok else f"FALHOU {resp}"))
        if ok:
            st["toques"] = n
            st["ultimo"] = hoje.isoformat()
    if enviar:
        _salvar_estado(est)
    else:
        print("(simulacao: estado nao gravado)")


def status():
    est = _json(STATE_PATH, {"leads": {}})
    if not est.get("leads"):
        print("Nenhuma cobranca iniciada."); return
    for cid, st in est["leads"].items():
        flag = "ENCERRADO" if st.get("encerrado") else ("ALERTADO" if st.get("alertado") else "ativo")
        print(f"  [{flag}] #{cid} {st.get('nome', '')} | toques {st['toques']} | ultimo {st['ultimo']}")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--enviar", action="store_true")
    p.add_argument("--status", action="store_true")
    a = p.parse_args(argv)
    if a.status:
        status()
    else:
        # ESC_SIMULAR=1 (implantacao/teste) vale mais que o --enviar do cron: nada sai para cliente
        simular = (os.getenv("ESC_SIMULAR") or "").strip().lower() in ("1", "true", "sim")
        processar(a.enviar and not simular)


if __name__ == "__main__":
    main()
