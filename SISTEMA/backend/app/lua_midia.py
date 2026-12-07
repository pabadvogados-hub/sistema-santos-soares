# -*- coding: utf-8 -*-
"""Foto e documento que o cliente mandou no WhatsApp (camada Q do assistente, 12/11/2026: a mídia do chat).

O ler_chat só trazia a legenda: o assistente não lia os prints nem a foto de documento que o cliente mandou. Agora a
mídia é baixada do armazenamento do WhatsApp (ou lida da pasta de mídia do próprio sistema), guardada como anexo da
conversa (30 dias) e lida como o anexo: OCR que desvira e, se for foto, a imagem para o assistente enxergar. Mesma trava
do ler_chat: board pessoal de outra pessoa não abre. É conteúdo de fora (LEITURA_DE_FORA): o turno passa a pedir prévia.

Origens aceitas: o armazenamento da D-API, a pasta de mídia do sistema (PUBLIC_BASE_URL/media, lida do disco em
MEDIA_DIR) e os prefixos https em LUA_MIDIA_ORIGENS no .env (separados por vírgula; ex.: o armazenamento da Z-API).
"""
import os
import re

from . import agentes_cerebro as AC

LUA_UID = AC.LUA_UID
TIPOS = {"imagem": "foto_do_chat.jpg", "doc": "documento_do_chat"}
_ARMAZEM_DA_DAPI = re.compile(r"^https://s3\.[a-z0-9-]+\.backblazeb2\.com/d-api-media/", re.I)
_ARQUIVO_LOCAL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}$")


def _origens_extras():
    try:
        from .juridico.contatos import CFG
        return tuple(p for p in CFG.lista("LUA_MIDIA_ORIGENS") if p.lower().startswith("https://"))
    except Exception:
        return ()


def _da_pasta_local(url):
    """Caminho do arquivo em MEDIA_DIR quando o link é da pasta de mídia do próprio sistema, ou None."""
    base = (os.getenv("PUBLIC_BASE_URL") or "").rstrip("/")
    if not base or not url.startswith(base + "/media/"):
        return None
    nome = url[len(base) + len("/media/"):].split("?")[0]
    if not _ARQUIVO_LOCAL.fullmatch(nome):
        return None                       # sem subpasta e sem ".." : só arquivo solto da pasta de mídia
    pasta = os.getenv("MEDIA_DIR") or "/opt/escritorio/media"
    caminho = os.path.join(pasta, nome)
    return caminho if os.path.isfile(caminho) else None


def _permitida(url):
    return bool(_ARMAZEM_DA_DAPI.match(url)) or any(url.startswith(p) for p in _origens_extras())
_EXTENSAO = re.compile(r"[^\\/\n]+\.(?:pdf|docx|txt|png|jpe?g)\b", re.I)


def _nome(m):
    achado = _EXTENSAO.search(str(m["conteudo"] or ""))
    return achado.group(0).strip() if achado else TIPOS[m["tipo"]]


def abrir(m, *, uid):
    """m: a linha de wa_mensagens (id, tipo, conteudo, midia_url). Devolve o mesmo que o ler_anexo, mais o anexo_id.
    Camada S: guardado como anexo da conversa de quem pediu (uid)."""
    if m["tipo"] not in TIPOS:
        return {"erro": "só abro foto e documento do chat. Áudio já vem transcrito no próprio chat; figurinha e vídeo não."}
    url = str(m["midia_url"] or "").strip()
    local = _da_pasta_local(url)
    if not local and not _permitida(url):
        return {"erro": "essa mídia não está no armazenamento do WhatsApp do escritório, então não abri."}
    from . import lua_anexos as LX
    from . import lua_drive as LD
    try:
        if local:
            if os.path.getsize(local) > LX.TETO_DE_BYTES:
                raise ValueError("arquivo grande demais")
            with open(local, "rb") as f:
                dados = f.read()
        else:
            dados = LD.baixar_link(url, LX.TETO_DE_BYTES)
    except Exception:
        return {"erro": "não consegui baixar essa mídia agora (pode ter expirado). Se precisar, peça ao cliente que mande de "
                        "novo. Não diga o que ela contém."}
    try:
        novo = LX.guardar(_nome(m), dados, uid=uid)
    except LX.Recusado as e:
        return {"erro": "não abri: %s" % e}
    saida = LX.ler(novo["id"], uid=uid)
    if "erro" in saida:
        return dict(saida, anexo_id=novo["id"])
    saida["anexo_id"] = novo["id"]
    saida.setdefault("avisos", []).append(
        "Guardei como anexo da conversa por 30 dias ([Anexo %s: %s]). Para ver uma página use ver_pagina_anexo; para recortar, "
        "recortar_anexo; para mandar assinar, enviar_para_assinatura, sempre com esse id." % (novo["id"], novo["nome"]))
    return saida


def abrir_do_banco(c, ctx, midia_id):
    if not AC.tem_cerebro(ctx.get("uid")):
        return {"erro": "abrir mídia do chat é só das assistentes do cérebro novo."}
    try:
        m = c.execute("SELECT id, conversa_id, tipo, conteudo, midia_url FROM wa_mensagens WHERE id=?", (int(midia_id),)).fetchone()
    except (TypeError, ValueError):
        return {"erro": "midia_id inválido: use o midia_id que o ler_chat trouxe."}
    if not m:
        return {"erro": "não achei essa mídia no chat."}
    w = c.execute("SELECT pipeline_id FROM wa_conversas WHERE id=?", (m["conversa_id"],)).fetchone()
    dono = c.execute("SELECT dono_email FROM wa_pipelines WHERE id=?", (w["pipeline_id"],)).fetchone() if w else None
    meu = (getattr(ctx.get("eu"), "email", "") or "").lower()
    if dono and (dono["dono_email"] or "").strip() and dono["dono_email"].lower() != meu:
        return {"erro": "essa mídia está num board pessoal de outra pessoa."}
    return abrir(m, uid=ctx["uid"])
