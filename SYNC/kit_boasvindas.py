# -*- coding: utf-8 -*-
"""
KIT DE BOAS-VINDAS da contratacao (Santos & Soares) - chamado pelo contratacao_watcher.py.

Quando o card entra em Contratacao > "Fechou! Boas-vindas e Documentos", o vigia da
contratacao chama `disparar_kit(nome, telefone, enviar)`: uma sequencia curta de mensagens,
com pausa entre elas, que termina pedindo os documentos do contrato. Portado em 01/12/2026
do kit de boas-vindas do sistema de origem (mesma interface), com os textos do escritorio.

Os passos sao montados do kit_boasvindas_config.json (mesma pasta):
  1. boas-vindas ................. sempre
  2. apresentacao (PDF) .......... so com apresentacao_file_id
  3. site ........................ so com site_url (ou SITE_URL no .env)
  4. artigos ..................... so com artigos_url
  5. e-book (PDF) ................ so com ebook_file_id
  6. pedido dos documentos ....... sempre, com checklist_contratacao
Item vazio na config = passo pulado. Para trocar os textos sem mexer em codigo, a config pode
trazer "kit_passos": [{"msg": "...", "anexo": null|"apresentacao"|"ebook"}, ...]
(placeholders {nome} {escritorio} {site} {artigos} {checklist}). Sem emoji, tom institucional.

Os PDFs ficam PRIVADOS no Drive do escritorio: o kit baixa com o OAuth da conta e envia o
ARQUIVO pela D-API (wa_dapi.py). Nada vira link publico.

So envia com enviar=True (o watcher passa o --executar dele) e sem ESC_SIMULAR=1; fora isso
imprime as mensagens e devolve (True, 0), e o watcher nao marca o pedido como feito.

USO avulso (teste):
  python SYNC/kit_boasvindas.py --nome "Maria Souza" --telefone 11999998888 [--enviar]
"""
import argparse
import base64
import json
import os
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

_DIR = os.path.dirname(os.path.abspath(__file__))
_RAIZ = os.path.dirname(_DIR)
if _DIR not in sys.path:
    sys.path.insert(0, _DIR)

from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.getenv("ESC_CONFIG_ENV") or os.path.join(_RAIZ, "config", ".env"))
if os.path.exists("/opt/escritorio/config/.env"):
    load_dotenv("/opt/escritorio/config/.env")

import requests  # noqa: E402
import wa_dapi  # noqa: E402  saida unica de WhatsApp (D-API)

CONFIG_PATH = os.getenv("KIT_BOASVINDAS_CONFIG") or os.path.join(_DIR, "kit_boasvindas_config.json")
CACHE_DIR = os.path.join(_DIR, "cache_boasvindas")
SIMULAR = (os.getenv("ESC_SIMULAR") or "").strip().lower() in ("1", "true", "sim")
ESCRITORIO = (os.getenv("ESCRITORIO_NOME") or "Santos & Soares Advogados").strip()

_tk = os.getenv("ESC_TOKEN_GOOGLE", "")
TOKEN_GOOGLE = _tk or (
    "/opt/escritorio/config/token.json" if os.path.exists("/opt/escritorio/config/token.json")
    else os.path.join(_RAIZ, "config", "token.json"))

# Passo -> chave da config que precisa estar preenchida (None = sempre sai).
PASSOS_PADRAO = [
    {"msg": "Olá, {nome}. Seja bem-vindo(a) ao {escritorio}. Agradecemos a confiança.\n\n"
            "A partir de agora, o seu caso será conduzido com a seriedade e o zelo que a sua "
            "confiança merece. Vamos explicar, em poucas mensagens, como funcionam os próximos "
            "passos.",
     "anexo": None, "requer": None},
    {"msg": "Preparamos uma apresentação do escritório para você conhecer a nossa equipe e a "
            "forma como conduzimos cada atendimento.",
     "anexo": "apresentacao", "requer": "apresentacao_file_id"},
    {"msg": "Este é o nosso site, onde você encontra as áreas em que atuamos e outras "
            "informações sobre o escritório: {site}",
     "anexo": None, "requer": "site_url"},
    {"msg": "Também publicamos artigos em linguagem simples sobre os temas em que atuamos. "
            "Fica o convite para a leitura: {artigos}",
     "anexo": None, "requer": "artigos_url"},
    {"msg": "Separamos também este material, que explica de forma simples os principais "
            "pontos do assunto do seu atendimento.",
     "anexo": "ebook", "requer": "ebook_file_id"},
    {"msg": "Agora vamos preparar o seu contrato. Para isso, por gentileza, envie por aqui:\n\n"
            "{checklist}\n\n"
            "Pode ser foto pelo celular mesmo. Assim que recebermos, conferimos e enviamos o "
            "contrato para assinatura digital.",
     "anexo": None, "requer": None},
]


def _cfg():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _site(cfg):
    return (cfg.get("site_url") or os.getenv("SITE_URL") or "").strip()


def passos(cfg=None):
    """Passos que saem com esta config, na ordem (os de item vazio ficam de fora)."""
    cfg = _cfg() if cfg is None else cfg
    lista = cfg.get("kit_passos")
    if isinstance(lista, list) and lista:
        return [p for p in lista if isinstance(p, dict) and (p.get("msg") or p.get("anexo"))]
    out = []
    for p in PASSOS_PADRAO:
        req = p["requer"]
        if req == "site_url":
            if not _site(cfg):
                continue
        elif req and not str(cfg.get(req) or "").strip():
            continue
        out.append(p)
    return out


def _checklist(cfg):
    itens = [i for i in (cfg.get("checklist_contratacao") or []) if str(i).strip()]
    if not itens:
        itens = ["Documento oficial com foto (RG ou CNH) e CPF", "Comprovante de endereço atual"]
    return "\n".join("%d) %s" % (n, i) for n, i in enumerate(itens, 1))


def _render(texto, nome, cfg):
    primeiro = (nome or "").strip().split()[0].title() if (nome or "").strip() else ""
    if not primeiro:
        texto = texto.replace("Olá, {nome}.", "Olá.").replace(", {nome}", "")
    return (texto.replace("{nome}", primeiro)
                 .replace("{escritorio}", ESCRITORIO)
                 .replace("{site}", _site(cfg))
                 .replace("{artigos}", str(cfg.get("artigos_url") or ""))
                 .replace("{checklist}", _checklist(cfg)))


# ---- Google Drive (REST puro) -------------------------------------------------

_TOKEN_CACHE = {"access": None, "exp": 0}


def _drive_token():
    if _TOKEN_CACHE["access"] and time.time() < _TOKEN_CACHE["exp"] - 60:
        return _TOKEN_CACHE["access"]
    with open(TOKEN_GOOGLE, encoding="utf-8") as f:
        t = json.load(f)
    r = requests.post(t.get("token_uri") or "https://oauth2.googleapis.com/token",
                      data={"client_id": t["client_id"], "client_secret": t["client_secret"],
                            "refresh_token": t["refresh_token"], "grant_type": "refresh_token"},
                      timeout=20)
    r.raise_for_status()
    _TOKEN_CACHE["access"] = r.json()["access_token"]
    _TOKEN_CACHE["exp"] = time.time() + int(r.json().get("expires_in", 3600))
    return _TOKEN_CACHE["access"]


def _drive_baixar(file_id, nome_cache):
    os.makedirs(CACHE_DIR, exist_ok=True)
    destino = os.path.join(CACHE_DIR, nome_cache)
    if os.path.exists(destino) and os.path.getsize(destino) > 0:
        with open(destino, "rb") as f:
            return f.read()
    r = requests.get(f"https://www.googleapis.com/drive/v3/files/{file_id}",
                     headers={"Authorization": "Bearer " + _drive_token()},
                     params={"alt": "media", "supportsAllDrives": "true"}, timeout=120)
    r.raise_for_status()
    with open(destino, "wb") as f:
        f.write(r.content)
    return r.content


def _anexo_pdf(qual, cfg):
    if qual == "apresentacao" and cfg.get("apresentacao_file_id"):
        return (_drive_baixar(cfg["apresentacao_file_id"], "apresentacao.pdf"),
                cfg.get("apresentacao_nome") or "Apresentacao.pdf")
    if qual == "ebook" and cfg.get("ebook_file_id"):
        return (_drive_baixar(cfg["ebook_file_id"], "ebook.pdf"),
                cfg.get("ebook_nome") or "Material.pdf")
    return None, None


# ---- kit ----------------------------------------------------------------------

def disparar_kit(nome, telefone, enviar=False):
    """Envia os passos em sequencia. Retorna (ok_todos, enviados).

    enviar=False ou ESC_SIMULAR=1: so imprime, devolve (True, 0) e nada sai."""
    cfg = _cfg()
    lista = passos(cfg)
    pausa = int(cfg.get("pausa_seg", 25) or 0)
    real = bool(enviar) and not SIMULAR
    total = len(lista)
    print(f"--- KIT BOAS-VINDAS: {nome} ({telefone}) | "
          + ("ENVIAR" if real else ("SIMULACAO (ESC_SIMULAR)" if enviar else "SIMULACAO"))
          + f" | {total} passo(s) ---")
    enviados = 0
    for i, passo in enumerate(lista, 1):
        texto = _render(passo.get("msg") or "", nome, cfg)
        if not real:
            print(f"  [{i}/{total}] simulacao:\n    " + texto.replace("\n", "\n    ")[:800])
            if passo.get("anexo"):
                print(f"    + anexo: {passo['anexo']}")
            continue
        if texto.strip():
            ok, resp = wa_dapi.enviar_texto(telefone, texto)
            print(f"  [{i}/{total}] texto -> " + ("ok" if ok else f"FALHOU {str(resp)[:160]}"))
            if not ok:
                return False, enviados
        if passo.get("anexo"):
            try:
                pdf, fname = _anexo_pdf(passo["anexo"], cfg)
                if pdf:
                    ok2, r2 = wa_dapi.enviar_documento(
                        telefone, base64.b64encode(pdf).decode(), fname, ext="pdf")
                    print(f"        anexo {passo['anexo']} -> " + ("ok" if ok2 else f"FALHOU {str(r2)[:160]}"))
            except Exception as e:
                print(f"        (anexo {passo['anexo']} falhou: {str(e)[:120]})")
        enviados = i
        if i < total and pausa:
            time.sleep(pausa)
    return True, enviados


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--nome", required=True)
    p.add_argument("--telefone", required=True)
    p.add_argument("--enviar", action="store_true")
    a = p.parse_args()
    ok, n = disparar_kit(a.nome, a.telefone, a.enviar)
    print(f"resultado: ok={ok} enviados={n}")


if __name__ == "__main__":
    main()
