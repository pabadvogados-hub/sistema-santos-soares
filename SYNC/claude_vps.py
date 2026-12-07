# -*- coding: utf-8 -*-
"""Classificacao de documentos pelo Claude Code da VPS (assinatura Max).

Usado nas visoes de IA do contratacao_watcher: roda pela assinatura do Claude Code
instalado na VPS, sem gastar credito de API. O arquivo e gravado em disco e o
proprio Claude o le com a ferramenta Read (imagens e PDF).

Mesma garantia do motor da producao: ANTHROPIC_API_KEY e REMOVIDA do
ambiente do subprocesso, entao e impossivel gastar credito de API por aqui.
Retorna None em erro (os motores tratam None como "tenta de novo depois").

ESPELHO: o arquivo que roda mora em /opt/escritorio/SYNC/claude_vps.py.
"""
import json
import os
import re
import subprocess
import tempfile

CLAUDE_BIN = os.getenv("ESC_CLAUDE_BIN") or os.path.expanduser("~/.local/bin/claude")

_EXTS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
         "application/pdf": ".pdf"}


def classificar_arquivo(conteudo, ctype, instrucao, validos, timeout_s=300):
    """Classifica bytes de um documento. Retorna um valor de `validos`,
    'outro' para tipo de arquivo nao suportado, ou None em erro."""
    ext = _EXTS.get(ctype)
    if not ext:
        return "outro"
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)  # assinatura, nunca API
    fd, path = tempfile.mkstemp(prefix="esc_classif_", suffix=ext)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(conteudo)
        prompt = (f"{instrucao}\n\nLeia o arquivo {path} (use a ferramenta Read) "
                  "e responda APENAS o JSON pedido.")
        r = subprocess.run(
            [CLAUDE_BIN, "-p", "--model", "sonnet", "--allowedTools", "Read"],
            input=prompt.encode("utf-8"), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=env, cwd=tempfile.gettempdir(),
            timeout=timeout_s)
        if r.returncode != 0:
            print(f"    (claude cli rc={r.returncode}: "
                  f"{r.stderr.decode('utf-8', 'replace')[:120]})")
            return None
        m = re.search(r"\{.*\}", r.stdout.decode("utf-8", "replace"), re.S)
        tipo = json.loads(m.group(0)).get("tipo") if m else None
        return tipo if tipo in validos else "outro"
    except Exception as e:
        print(f"    (classificacao via CLI falhou: {str(e)[:120]})")
        return None
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def classificar_texto(instrucao, texto, validos, timeout_s=180):
    """Classifica um TEXTO (a fala do cliente, por exemplo) pelo Claude da assinatura.

    Mesma garantia do classificar_arquivo: a ANTHROPIC_API_KEY sai do ambiente do subprocesso,
    entao e impossivel gastar credito de API por aqui. Nao usa ferramenta nenhuma: o texto vai no
    proprio prompt. Devolve o dicionario do JSON pedido, com 'tipo' dentro de `validos`, ou None
    em erro (quem chama trata None como "nao sei", nunca como "pode seguir").
    """
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)  # assinatura, nunca API
    nl = chr(10)
    prompt = (instrucao + nl + nl + "--- FALAS DO CLIENTE ---" + nl
              + (texto or "")[:6000] + nl + "--- FIM ---")
    try:
        r = subprocess.run(
            [CLAUDE_BIN, "-p", "--model", "sonnet"],
            input=prompt.encode("utf-8"), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=env, cwd=tempfile.gettempdir(),
            timeout=timeout_s)
        if r.returncode != 0:
            print(f"    (claude cli rc={r.returncode}: "
                  f"{r.stderr.decode('utf-8', 'replace')[:120]})")
            return None
        m = re.search(r"\{.*\}", r.stdout.decode("utf-8", "replace"), re.S)
        if not m:
            return None
        d = json.loads(m.group(0))
        return d if d.get("tipo") in validos else None
    except Exception as e:
        print(f"    (classificacao de texto via CLI falhou: {str(e)[:120]})")
        return None


def nome_limpo(nome):
    """Nome vindo do CRM pode ser um codigo do WhatsApp (ex.
    '00000000000000@lid') quando o contato nao tem nome salvo. Nunca usar
    isso em mensagem ao cliente: devolve '' nesses casos."""
    n = (nome or "").strip()
    if not n or "@lid" in n.lower() or "@s.whatsapp" in n.lower():
        return ""
    if n.replace(" ", "").isdigit():
        return ""
    return n
