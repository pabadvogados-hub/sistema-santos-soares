# -*- coding: utf-8 -*-
"""Documento para assinatura no ZapSign e o vigia das assinaturas (camada P do assistente, 12/11/2026).

O assistente cria no ZapSign só com o cliente assinando, o fiscal confere o PDF antes, e o link vai pelo WhatsApp do
escritório com a prévia e o "sim" da pessoa (o ZapSign não manda nada sozinho). Ele consulta qualquer documento do
escritório, e avisa na conversa de quem mandou quando o documento for assinado.

A criação passa pelo zapsign_integration.criar_documento, o funil com o fiscal dentro. O assistente nunca assina por
ninguém: o token da assinatura da advogada não é usado aqui.

GUARDA JURÍDICA: a mensagem com o link vai pelo mesmo caminho da mensagem_cliente. Se o texto tiver conteúdo jurídico e
quem pediu não for quem aprova, a mensagem vai para a fila de aprovação da advogada (não sai direto).

    python -m app.lua_zapsign vigiar      (cron de 15 em 15 minutos, dias úteis, 8h às 19h)
"""
import base64
import datetime as dt
import hashlib
import io
import json
import math
import os
import re

from . import agentes_cerebro as AC
import sys
import time
import unicodedata

LUA_UID = AC.LUA_UID
_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
INTEGRACOES = os.environ.get("ESC_INTEGRACOES", os.path.join(_RAIZ, "INTEGRACOES"))
BANCO = os.environ.get("ESC_DB", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sistema_esc.db"))
TETO_DO_PDF = 15 * 1024 * 1024
POR_PAGINA = 25                         # o ZapSign lista 25 por página, do mais antigo para o mais novo
PAGINAS_DA_BUSCA = 8                    # 200 documentos, dos mais novos para trás
MAXIMO_DE_ACHADOS = 10
VALIDADE_DA_LISTA = 600
TURNO_MAIS_LONGO = 600                  # pedido da pessoa ainda sem resposta do assistente: o aviso espera
SILENCIO_ANTES_DO_AVISO = 120           # a rotina não atravessa a conversa: espera a pessoa parar 2 minutos
VALIDADE_DA_PREVIA = 3600
DIAS_VIGIADOS = 60
MARCA_DO_LINK = "[link]"
LINHA_DO_ESCRITORIO = 1
PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
GDOC = "application/vnd.google-apps.document"
_ANEXO = re.compile(r"^\s*(?:\[\s*Anexo\s+)?([0-9a-f]{32})(?:\s*:[^\]]*\])?\s*$", re.I)
_STATUS = {"signed": "assinado", "pending": "pendente", "refused": "recusado", "new": "pendente", "link-opened": "abriu, não assinou"}
_CACHE_LISTA = {}


class Recusado(Exception):
    pass


# ------------------------------------------------------------------------------------------------- dependências
def _zi():
    """O zapsign_integration, com a chave carregada. Sem a chave, erro claro (o módulo faria sys.exit)."""
    if INTEGRACOES not in sys.path:
        sys.path.insert(0, INTEGRACOES)
    if not os.environ.get("ZAPSIGN_API_TOKEN"):
        try:
            from .juridico.contatos import CFG          # config/.env do escritório
            chave = CFG.valor("ZAPSIGN_API_TOKEN") or CFG.valor("ZAPSIGN_TOKEN")
        except Exception:
            chave = None
        if chave:
            os.environ["ZAPSIGN_API_TOKEN"] = chave
    if not os.environ.get("ZAPSIGN_API_TOKEN"):
        raise Recusado("o ZapSign não está configurado no sistema (falta a chave ZAPSIGN_API_TOKEN). Peça à administração.")
    import zapsign_integration as ZI
    return ZI


def _fiscal():
    if INTEGRACOES not in sys.path:
        sys.path.insert(0, INTEGRACOES)
    from fiscal_documento import conferir_bytes, resumo_curto
    return conferir_bytes, resumo_curto


def _registrar_no_fiscal(nome, achados):
    try:
        if INTEGRACOES not in sys.path:
            sys.path.insert(0, INTEGRACOES)
        from fiscal_documento import registrar
        registrar(nome, achados, origem="lua_zapsign")
    except Exception:
        pass


def eh_util(dia):
    from .lua_rotinas import eh_util_real
    return eh_util_real(dia)


# ------------------------------------------------------------------------------------------------------ ajudantes
def _sem(texto):
    return "".join(c for c in unicodedata.normalize("NFD", str(texto or "").lower()) if unicodedata.category(c) != "Mn").strip()


def _sem_travessao(texto):
    return re.sub(r"\s*[—–]\s*", ", ", str(texto or ""))


def _quando(iso):
    """'2026-11-12T15:30:00Z' (UTC) -> '12/11/2026 12:30' (Brasília)."""
    if not iso:
        return None
    try:
        d = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return str(iso)[:16]
    if d.tzinfo:
        d = d.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return (d - dt.timedelta(hours=3)).strftime("%d/%m/%Y %H:%M")


def _paginas(dados):
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    with fitz.open(stream=dados, filetype="pdf") as d:
        return d.page_count


def _pasta(nome):
    return "/%s/" % re.sub(r"[/\\]+", " ", str(nome or "")).strip().upper()


def _card(c, ctx, conversa_id):
    try:
        w = c.execute("SELECT id, contato_nome, contato_telefone, pipeline_id, numero_id, ia_ativa FROM wa_conversas WHERE id=?",
                      (int(conversa_id),)).fetchone()
    except (TypeError, ValueError):
        raise Recusado("conversa_id inválido")
    if not w:
        raise Recusado("card não encontrado")
    dono = c.execute("SELECT dono_email FROM wa_pipelines WHERE id=?", (w["pipeline_id"],)).fetchone()
    meu = (getattr(ctx.get("eu"), "email", "") or "").lower()
    if dono and (dono["dono_email"] or "").strip() and dono["dono_email"].lower() != meu:
        raise Recusado("esse card está num board pessoal de outra pessoa")
    if int(w["numero_id"] or 0) != LINHA_DO_ESCRITORIO:      # o mesmo caminho da mensagem_cliente (fiscal, 12/11)
        raise Recusado("esse card é de outra linha de WhatsApp, não da linha do escritório. Use o card do cliente na linha do escritório")
    telefone = re.sub(r"\D", "", w["contato_telefone"] or "")
    if len(telefone) < 10:
        raise Recusado("o card do cliente não tem um telefone válido")
    if not (w["contato_nome"] or "").strip():
        raise Recusado("o card do cliente está sem nome")
    return w, telefone


def _converter_word(dados, drive=None):
    """Word -> PDF pelo Drive, como a contratação faz (preserva o timbrado). A cópia convertida é apagada no fim."""
    from googleapiclient.http import MediaIoBaseUpload
    from . import lua_drive as LD
    drive = drive or LD._drive()
    criado = drive.files().create(body={"name": "lua_conversao_temporaria", "mimeType": GDOC},
                                  media_body=MediaIoBaseUpload(io.BytesIO(dados), mimetype=DOCX, resumable=True),
                                  fields="id").execute()
    try:
        return drive.files().export(fileId=criado["id"], mimeType=PDF).execute()
    finally:
        try:
            drive.files().delete(fileId=criado["id"]).execute()
        except Exception as e:      # cópia do documento do cliente que sobrou no Drive: fica no log para apagar na mão
            print("lua_zapsign: NAO apaguei a copia temporaria %s do Drive: %s" % (criado["id"], str(e)[:120]), file=sys.stderr)


def _pdf_do_documento(documento, *, uid):
    """(bytes do PDF, nome sem extensão). Anexo do chat ou arquivo do Drive nas pastas liberadas (D22)."""
    documento = str(documento or "").strip()
    achado = _ANEXO.match(documento)
    if achado:
        from . import lua_anexos as LX
        dados, meta = LX._abrir(achado.group(1).lower(), uid=uid)
        if dados is None:
            raise Recusado(meta.get("erro") or "não achei esse anexo")
        nome = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", meta.get("nome") or "documento")
        if meta.get("tipo") == PDF:
            return dados, nome
        if meta.get("tipo") == DOCX:
            return _converter_word(dados), nome
        raise Recusado("para assinatura vai PDF ou Word; esse anexo é %s" % (meta.get("tipo") or "outro tipo"))
    from . import lua_drive as LD
    arquivo_id = LD.id_do_link(documento)
    if not arquivo_id:
        raise Recusado("não reconheci esse documento: mande o link do Drive ou o anexo do chat")
    drive = LD._drive()
    meta = LD._meta(drive, arquivo_id)
    if meta.get("mimeType") == LD.ATALHO:
        meta = LD._meta(drive, (meta.get("shortcutDetails") or {}).get("targetId"))
    if not LD._permitido(drive, meta, uid=uid):
        raise Recusado(LD.FORA_DA_LISTA)
    if meta.get("trashed"):
        raise Recusado("esse arquivo está na lixeira")
    nome = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", str(meta.get("name") or "documento"))
    tipo = meta.get("mimeType")
    if int(meta.get("size") or 0) > TETO_DO_PDF:
        raise Recusado("documento grande demais para assinatura (até %d MB)" % (TETO_DO_PDF // (1024 * 1024)))
    if tipo == PDF:
        return LD._baixar(drive, meta), nome
    if tipo == GDOC:
        return drive.files().export(fileId=meta["id"], mimeType=PDF).execute(), nome
    if tipo == DOCX:
        return _converter_word(LD._baixar(drive, meta), drive), nome
    raise Recusado("para assinatura vai PDF, Google Docs ou Word; esse arquivo é %s" % LD._rotulo(tipo))


def _texto_padrao(nome, documento):
    primeiro = str(nome or "").split()[0].title() if str(nome or "").split() else ""
    return ("Olá, %s! Segue %s para a sua assinatura digital: %s\nÉ só abrir o link e seguir os passos. Qualquer dúvida, "
            "estamos à disposição." % (primeiro, documento, MARCA_DO_LINK))


def _nome_do_documento(base, cliente):
    base = _sem_travessao(re.sub(r"[_]+", " ", str(base or "documento"))).strip()
    if _sem(cliente).split() and _sem(cliente).split()[0] not in _sem(base):
        base = "%s, %s" % (base, cliente)
    return base[:180]


# --------------------------------------------------------------------------------------------------------- envio
def preparar_envio(c, ctx, documento, conversa_id, texto=None, nome_documento=None):
    """Confere tudo e devolve {"args", "previa"} para o pedir_confirmacao, ou {"erro"}. Nada é criado aqui."""
    if not AC.tem_cerebro(ctx.get("uid")):
        return {"erro": "mandar para assinatura é só das assistentes do cérebro novo."}
    try:
        w, telefone = _card(c, ctx, conversa_id)
        dados, base = _pdf_do_documento(documento, uid=ctx["uid"])
    except Recusado as e:
        return {"erro": "%s. NÃO mandei nada." % e}
    except Exception:
        return {"erro": "não consegui abrir esse documento agora. NÃO mandei nada."}
    if not dados or not dados.startswith(b"%PDF-"):
        return {"erro": "o documento não virou um PDF válido. NÃO mandei nada."}
    if len(dados) > TETO_DO_PDF:
        return {"erro": "documento grande demais para assinatura (até %d MB). NÃO mandei nada." % (TETO_DO_PDF // (1024 * 1024))}
    nome_doc = _nome_do_documento(nome_documento or base, w["contato_nome"])
    conferir, resumo = _fiscal()
    aprovado, achados = conferir(dados, nome_doc)
    if not aprovado:
        _registrar_no_fiscal(nome_doc, achados)
        return {"erro": "o fiscal barrou o documento: %s. NÃO mandei nada: corrija e peça de novo." % "; ".join(resumo(achados))}
    try:
        paginas = _paginas(dados)
    except Exception:
        return {"erro": "o PDF está corrompido. NÃO mandei nada."}
    texto = _sem_travessao(str(texto or "").strip()) or _texto_padrao(w["contato_nome"], nome_doc)
    if MARCA_DO_LINK not in texto:              # a prévia mostra onde o link entra (fiscal, 12/11)
        texto = "%s\n%s" % (texto.rstrip(), MARCA_DO_LINK)
    arquivo = hashlib.sha256(dados).hexdigest()
    # o PDF que o fiscal conferiu fica guardado e é ELE que vai ao ZapSign: o Word convertido de novo no "sim" pode sair
    # com outros bytes (fiscal, 12/11)
    from . import lua_anexos as LX
    try:
        conferido = LX.guardar("%s.pdf" % nome_doc[:100], dados, uid=ctx["uid"])["id"]
    except Exception:
        return {"erro": "não consegui guardar o PDF conferido. NÃO mandei nada."}
    args = {"documento": str(documento).strip(), "conversa_id": int(w["id"]), "nome": w["contato_nome"], "telefone": telefone,
            "texto": texto, "nome_documento": nome_doc, "arquivo": arquivo, "paginas": paginas, "pdf_conferido": conferido}
    sai_o_robo = "\nAo mandar, a IA de atendimento sai desta conversa." if w["ia_ativa"] else ""
    fila = ""
    try:                                          # guarda jurídica: quem não aprova não manda texto jurídico direto
        from . import agentes_fluxos as AF
        if AF._precisa_aprovacao(c, ctx, texto):
            fila = ("\nATENÇÃO: o texto tem conteúdo jurídico. O documento é criado no ZapSign, mas a mensagem com o link "
                    "vai para a fila de aprovação da advogada (não sai direto).")
    except Exception:
        pass
    previa = ("Mandar para assinatura no ZapSign\n"
              "Documento: %s (%d página%s)\nOrigem: %s\n"
              "Assinante: %s, telefone %s (card %d). Só quem está no card assina; o ZapSign não manda nada sozinho.\n"
              "O fiscal conferiu o PDF: aprovado.\n"
              "Depois mando pelo WhatsApp do escritório (onde está %s entra o link de assinatura):\n\"%s\"%s%s\n"
              "PDF conferido: [Anexo %s]. Conferência do arquivo: %s" % (
                  nome_doc, paginas, "" if paginas == 1 else "s", args["documento"], w["contato_nome"], telefone, int(w["id"]),
                  MARCA_DO_LINK, texto, sai_o_robo, fila, conferido, arquivo))
    return {"args": args, "previa": previa}


def _garantir(c):
    c.execute("""CREATE TABLE IF NOT EXISTS lua_assinaturas (token TEXT PRIMARY KEY, nome_documento TEXT, cliente TEXT,
                 conversa_id INTEGER, criado_em REAL, avisado_em REAL, status TEXT)""")
    # camada S (13/11/2026): de quem é o envio; o que já existia é da titular
    if "usuario_id" not in [r[1] for r in c.execute("PRAGMA table_info(lua_assinaturas)")]:
        c.execute("ALTER TABLE lua_assinaturas ADD COLUMN usuario_id INTEGER DEFAULT %d" % AC.LUA_UID)


def _registrar(c, token, args, *, uid):
    AC.exigir(uid)
    _garantir(c)
    c.execute("INSERT OR IGNORE INTO lua_assinaturas (token, nome_documento, cliente, conversa_id, criado_em, usuario_id) "
              "VALUES (?,?,?,?,?,?)", (token, args["nome_documento"], args["nome"], args["conversa_id"], time.time(), uid))
    c.commit()


def executar_envio(c, ctx, args, enviar_mensagem):
    """Roda só depois do "sim" (confirmar_acao). enviar_mensagem é o _mensagem_cliente do motor."""
    try:
        _w, telefone = _card(c, ctx, args["conversa_id"])
    except Recusado as e:
        return {"erro": "%s. NÃO mandei." % e}
    from . import lua_anexos as LX
    dados, _meta = LX._abrir(args.get("pdf_conferido"), uid=ctx["uid"])
    if dados is None:
        return {"erro": "não achei mais o PDF conferido na prévia. NÃO mandei: faça a prévia de novo."}
    if hashlib.sha256(dados).hexdigest() != args["arquivo"]:
        return {"erro": "o PDF mudou depois da prévia. NÃO mandei: faça a prévia de novo com a versão final."}
    if telefone != args["telefone"]:
        return {"erro": "o telefone do card mudou depois da prévia. NÃO mandei: faça a prévia de novo."}
    try:
        ZI = _zi()
        assinante = ZI.criar_signatario(args["nome"], telefone=telefone, send_email=False, send_whatsapp=False)
        criado = ZI.criar_documento(args["nome_documento"], base64.b64encode(dados).decode("ascii"), [assinante],
                                    folder_path=_pasta(args["nome"]), external_id="lua-" + args["arquivo"][:16])
    except Recusado as e:
        return {"erro": "%s NÃO mandei." % e}
    except SystemExit:
        return {"erro": "o ZapSign não está configurado (falta a chave). NÃO mandei."}
    except ValueError as e:         # o fiscal do funil barrou
        return {"erro": "%s. NÃO mandei." % str(e)[:300]}
    except Exception as e:
        return {"erro": "o ZapSign recusou agora (%s). NÃO mandei." % str(e)[:150]}
    token = (criado or {}).get("token")
    link = ((criado or {}).get("sign_urls") or [{}])[0].get("link")
    if not token or not link:
        return {"erro": "o ZapSign não devolveu o link de assinatura. Confira no painel antes de tentar de novo."}
    try:
        _registrar(c, token, args, uid=ctx["uid"])
    except Exception:
        pass        # o vigia não avisa este, mas o documento existe: a resposta traz o token
    texto = args["texto"]
    final = texto.replace(MARCA_DO_LINK, link) if MARCA_DO_LINK in texto else "%s\n%s" % (texto.rstrip(), link)
    try:
        enviado = enviar_mensagem(c, ctx, telefone, args["nome"], final, args["conversa_id"]) or {}
    except Exception as e:
        enviado = {"erro": str(e)[:200]}
    if enviado.get("erro"):
        return {"erro": "Criei o documento no ZapSign (token %s), mas a mensagem com o link NÃO saiu: %s. Não crie outro "
                        "documento: mande este link ao cliente pela mensagem_cliente: %s" % (token, enviado["erro"], link)}
    if enviado.get("na_fila"):                  # guarda jurídica: a mensagem com o link ficou para a advogada aprovar
        if ctx.get("registrar"):
            ctx["registrar"]("enviar_para_assinatura", args["conversa_id"], "Criei %s no ZapSign para %s; a mensagem com "
                             "o link foi para a fila de aprovação" % (args["nome_documento"], args["nome"]), {"token": token})
        return {"ok": True, "token": token, "na_fila": True,
                "feito": "Criei %s no ZapSign para a assinatura de %s. A mensagem com o link tem conteúdo jurídico e foi "
                         "para a fila de aprovação da advogada: só sai quando ela aprovar." % (args["nome_documento"],
                                                                                                args["nome"])}
    if ctx.get("registrar"):
        ctx["registrar"]("enviar_para_assinatura", args["conversa_id"], "Mandei %s para assinatura de %s no ZapSign" % (
            args["nome_documento"], args["nome"]), {"token": token})
    return {"ok": True, "token": token, "texto_enviado": final,
            "feito": "Mandei %s para a assinatura de %s no ZapSign, e o link pelo WhatsApp do escritório. Eu aviso aqui "
                     "quando assinar." % (args["nome_documento"], args["nome"])}


# --------------------------------------------------------------------------------------------------------- busca
def _total_de_paginas():
    import requests
    ZI = _zi()
    r = requests.get("%s/docs/?page=1" % ZI.ZAPSIGN_BASE, headers=ZI.get_zapsign_headers(), timeout=30)
    r.raise_for_status()
    return max(1, math.ceil(int(r.json().get("count") or 0) / POR_PAGINA))


def _listar_pagina(pagina):
    import requests
    ZI = _zi()
    r = requests.get("%s/docs/?page=%d" % (ZI.ZAPSIGN_BASE, pagina), headers=ZI.get_zapsign_headers(), timeout=30)
    r.raise_for_status()
    return r.json().get("results") or []


def _pagina(pagina, ultima=False):
    if ultima:                  # a página mais nova muda a cada envio: não guarda (fiscal, 12/11)
        return _listar_pagina(pagina)
    guardado = _CACHE_LISTA.get(pagina)
    if guardado and time.time() - guardado[0] < VALIDADE_DA_LISTA:
        return guardado[1]
    docs = _listar_pagina(pagina)
    _CACHE_LISTA[pagina] = (time.time(), docs)
    return docs


def _resumo(doc):
    """Só o que a pessoa precisa: nunca link de assinatura, CPF, telefone, foto nem selfie."""
    assinantes = [{"nome": s.get("name"), "status": _STATUS.get(s.get("status"), s.get("status")),
                   "assinou_em": _quando(s.get("signed_at")), "abriu": s.get("times_viewed") or 0,
                   "ultima_vez_que_abriu": _quando(s.get("last_view_at"))} for s in (doc.get("signers") or [])]
    saida = {"token": doc.get("token"), "documento": doc.get("name"), "status": _STATUS.get(doc.get("status"), doc.get("status")),
             "criado_em": _quando(doc.get("created_at")), "assinantes": assinantes}
    if doc.get("rejected_reason"):
        saida["motivo_da_recusa"] = str(doc["rejected_reason"])[:300]
    return saida


def ver(cliente=None, documento=None):
    termo = _sem(cliente or documento)
    if not termo:
        return {"erro": "diga o nome do cliente ou do documento"}
    try:
        ultima = _total_de_paginas()
        achados = []
        for pagina in range(ultima, max(0, ultima - PAGINAS_DA_BUSCA), -1):
            for doc in reversed(_pagina(pagina, ultima=pagina == ultima)):
                if doc.get("deleted"):
                    continue
                if termo in _sem(doc.get("name")) or termo in _sem(doc.get("folder_path")):
                    achados.append(doc)
            if len(achados) >= MAXIMO_DE_ACHADOS:
                break
        ZI = _zi()
        documentos = []
        for doc in achados[:MAXIMO_DE_ACHADOS]:
            completo = ZI.buscar_documento(doc["token"]) or doc
            documentos.append(_resumo(completo))
    except Recusado as e:
        return {"erro": str(e)}
    except Exception:
        return {"erro": "o ZapSign não respondeu agora, então não consultei. Não responda de memória."}
    avisos = ["Procurei nos %d documentos mais recentes do ZapSign do escritório." % (PAGINAS_DA_BUSCA * POR_PAGINA)]
    if not documentos:
        avisos.append("Nenhum documento com esse nome. Pode estar mais antigo ou com outro nome.")
    return {"documentos": documentos, "avisos": avisos}


# --------------------------------------------------------------------------------------------------------- vigia
def _ocupada(con, agora, uid):
    """A pessoa dona do aviso está no meio de uma conversa? (camada S: cada uma espera só a sua)"""
    pendente = con.execute("SELECT COUNT(*) FROM agente_pendentes WHERE usuario_id=? AND status='aguardando' AND criado_em>?",
                           (uid, agora - VALIDADE_DA_PREVIA)).fetchone()[0]
    recente = con.execute("SELECT COUNT(*) FROM agente_mensagens WHERE usuario_id=? AND papel='user' AND criado_em>?",
                          (uid, agora - SILENCIO_ANTES_DO_AVISO)).fetchone()[0]
    ultima = con.execute("SELECT papel, criado_em FROM agente_mensagens WHERE usuario_id=? AND papel IN ('user','assistant') "
                         "ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    sem_resposta = bool(ultima) and ultima["papel"] == "user" and agora - (ultima["criado_em"] or 0) < TURNO_MAIS_LONGO
    return bool(pendente or recente or sem_resposta)


def _escrever_na_conversa(con, texto, agora, uid):
    conversa = con.execute("SELECT COALESCE(MAX(conversa), 1) FROM agente_mensagens WHERE usuario_id=?", (uid,)).fetchone()[0]
    con.execute("INSERT INTO agente_mensagens (usuario_id, conversa, papel, texto, criado_em, via) VALUES (?,?,?,?,?,?)",
                (uid, conversa, "assistant", texto, agora, "rotina"))


def vigiar(con, agora=None):
    """Avisa na conversa de quem mandou (o assistente de cada ficha) o que foi assinado ou recusado. Cada
    pessoa só segura os avisos dela. Devolve quantos avisos escreveu."""
    agora = agora or time.time()
    if not eh_util(dt.date.today()):
        return 0
    _garantir(con)
    abertos = con.execute("SELECT * FROM lua_assinaturas WHERE avisado_em IS NULL AND criado_em>?",
                          (agora - DIAS_VIGIADOS * 86400,)).fetchall()
    if not abertos:
        return 0
    ZI = _zi()
    avisos = 0
    ocupadas = {}
    for linha in abertos:
        dono = linha["usuario_id"] if "usuario_id" in linha.keys() and linha["usuario_id"] is not None else AC.LUA_UID
        if not AC.tem_cerebro(dono):
            continue
        if dono not in ocupadas:
            ocupadas[dono] = _ocupada(con, agora, dono)
        if ocupadas[dono]:
            continue
        doc = ZI.buscar_documento(linha["token"])
        if not doc:
            continue
        assinantes = doc.get("signers") or []
        if doc.get("status") == "signed" or (assinantes and all(s.get("status") == "signed" for s in assinantes)):
            quando = max((_quando(s.get("signed_at")) or "" for s in assinantes), default="") or _quando(doc.get("last_update_at"))
            texto, status = "✅ %s assinou \"%s\"%s." % (linha["cliente"], linha["nome_documento"],
                                                           " em %s" % quando if quando else ""), "assinado"
        elif doc.get("status") == "refused" or any(s.get("status") == "refused" for s in assinantes):
            motivo = str(doc.get("rejected_reason") or "").strip()
            texto, status = "⚠️ %s recusou \"%s\"%s." % (linha["cliente"], linha["nome_documento"],
                                                            ": %s" % motivo[:200] if motivo else ""), "recusado"
        else:
            continue
        marcou = con.execute("UPDATE lua_assinaturas SET avisado_em=?, status=? WHERE token=? AND avisado_em IS NULL",
                             (agora, status, linha["token"])).rowcount
        if marcou == 1:
            _escrever_na_conversa(con, texto, agora, dono)
            avisos += 1
        con.commit()
    return avisos


def main():
    if sys.argv[1:] != ["vigiar"]:
        sys.exit(__doc__)
    import sqlite3
    con = sqlite3.connect(BANCO, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        n = vigiar(con)
    except Recusado as e:
        print(time.strftime("%d/%m %H:%M"), "vigia do ZapSign:", e)
        return
    finally:
        con.close()
    if n:
        print(time.strftime("%d/%m %H:%M"), "vigia do ZapSign: %d aviso(s) nas conversas" % n)


if __name__ == "__main__":
    main()
