# -*- coding: utf-8 -*-
"""Documento anexado pela Advogada no chat do Assistente (camada I, item 41; decisão D23: guardado por 30 dias).

O arquivo fica fora da pasta web, com nome sorteado: o nome original é só rótulo. O tipo é conferido pelo conteúdo, não pela
extensão. A leitura reaproveita os leitores da camada D. O texto é conteúdo de fora: ler_anexo está em LEITURA_DE_FORA.

Camada O (12/11/2026): até 100 MB (o processo inteiro do PJe passa de 60 MB; o nginx abre 105 MB só nesta rota).
PDF guardado começa a ser lido em segundo plano (OCR que desvira), para o assistente achar pronto. Foto e página escaneada vão
ao assistente já desviradas, e o recorte usa o mesmo giro.

    python -m app.lua_anexos limpar      (cron diário: apaga o que passou de 30 dias, anexos e leituras)
    python -m app.lua_anexos preparar <id>   (o próprio sistema chama ao guardar um PDF)
"""
import io
import json
import os
import re

from . import agentes_cerebro as AC
import shlex
import subprocess
import sys
import time
import uuid
import zipfile

PASTA = os.environ.get("LUA_ANEXOS_PASTA", "/opt/escritorio/dados/lua_anexos")
LUA_UID = AC.LUA_UID
TETO_DE_BYTES = 100 * 1024 * 1024      # camada O; o nginx abre 105 MB só na rota do anexo (folga do envio)
TETO_DO_RECORTE = 20 * 1024 * 1024     # o recorte segue com o teto de antes
PREPARO = os.environ.get("LUA_ANEXOS_PREPARO", "1") == "1"
TEMPO_DO_PREPARO = 1800                # segundos: meia hora de leitura em segundo plano, no máximo
DIAS_GUARDADOS = 30
TETO_DO_NOME = 120
PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_ID = re.compile(r"[0-9a-f]{32}")


class Recusado(Exception):
    pass


def _caminhos(anexo_id):
    return os.path.join(PASTA, anexo_id + ".bin"), os.path.join(PASTA, anexo_id + ".json")


# áudio (24/11): O tipo é conferido pelo conteúdo, como os outros. O transcritor (Groq Whisper,
# agentes_voz.transcrever) aceita até 25 MB por arquivo.
TETO_DO_AUDIO = 25 * 1000 * 1000           # o limite do transcritor, em MB decimais (fiscal, 24/11)
AVISO_AUDIO = ("Transcrição automática do áudio: nomes, números e valores podem sair errados. Confira com quem mandou "
               "antes de usar um número.")
# fiscal (24/11): foto HEIC e vídeo também começam com "ftyp" ou EBML; só vai ao transcritor o que é SÓ áudio
_MARCAS_DE_FOTO = (b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1", b"avif", b"avis", b"qt  ")


def _tipo_de_audio(dados):
    import re as _re
    if dados.startswith(b"OggS"):
        return "audio/ogg"
    if (dados.startswith(b"ID3") and len(dados) > 4 and dados[3] in (2, 3, 4) and dados[4] == 0) or (
            len(dados) > 1 and dados[0] == 0xFF and dados[1] in (0xFB, 0xF3, 0xF2, 0xFA)):
        return "audio/mpeg"
    if dados[4:8] == b"ftyp":
        if dados[8:12] in _MARCAS_DE_FOTO or _re.search(b"hdlr.{8}vide", dados, _re.S):
            return None                     # foto ou vídeo: não é áudio
        return "audio/mp4" if _re.search(b"hdlr.{8}soun", dados, _re.S) else None
    if dados.startswith(b"RIFF") and dados[8:12] == b"WAVE":
        return "audio/wav"
    if dados.startswith(bytes((0x1A, 0x45, 0xDF, 0xA3))):
        if b"V_VP8" in dados or b"V_VP9" in dados or b"V_AV1" in dados or b"V_MPEG" in dados:
            return None                     # webm ou mkv com vídeo
        return "audio/webm" if (b"A_OPUS" in dados or b"A_VORBIS" in dados) else None
    if dados.startswith(b"fLaC"):
        return "audio/flac"
    return None


def _ler_audio(anexo_id, dados, meta, aviso_de_fora):
    """A transcrição do áudio, guardada no registro do anexo. O registro mantém a data de quando o anexo chegou, para a
    limpeza de 30 dias levar o áudio e a transcrição juntos (fiscal, 24/11)."""
    texto = meta.get("transcricao")
    if not texto:
        from . import agentes_voz as V
        texto = (V.transcrever(dados, meta.get("tipo") or "audio/ogg") or "").strip()
        if not texto:
            return {"erro": "não consegui entender esse áudio (sem fala clara ou o transcritor não respondeu). Peça "
                            "para mandar de novo ou escrever."}
        import tempfile as _tf
        caminho = _caminhos(anexo_id)[1]
        temporario = None
        try:
            datas = (os.path.getatime(caminho), os.path.getmtime(caminho))
            guardado = {k: v for k, v in meta.items() if k != "id"}
            guardado["transcricao"] = texto
            fd, temporario = _tf.mkstemp(dir=PASTA, prefix=anexo_id + ".", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(guardado, f, ensure_ascii=False)
            os.chmod(temporario, 0o600)
            os.utime(temporario, datas)
            os.replace(temporario, caminho)
            temporario = None
        except OSError:
            pass        # sem guardar, transcreve de novo da próxima vez
        finally:
            if temporario:
                try:
                    os.remove(temporario)
                except OSError:
                    pass
    return {"arquivo": {"nome": meta.get("nome"), "id": anexo_id}, "avisos": [aviso_de_fora, AVISO_AUDIO],
            "texto": texto}


def _tipo(nome, dados):
    if dados.startswith(b"%PDF-"):
        return PDF
    if dados.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if dados.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if dados.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(dados)) as z:
                return DOCX if "word/document.xml" in z.namelist() else None
        except zipfile.BadZipFile:
            return None
    som = _tipo_de_audio(dados)      # áudio
    if som:
        return som
    if nome.lower().endswith(".txt") and b"\x00" not in dados:
        return "text/plain"
    return None


def nome_seguro(nome):
    """Só o rótulo que aparece no chat: sem pasta, sem caractere de controle e sem os colchetes da marca do anexo."""
    nome = re.split(r"[\\/]", str(nome or ""))[-1]
    nome = re.sub(r"[\x00-\x1f\x7f\[\]:]", " ", nome).strip()[:TETO_DO_NOME].strip()
    return nome or "documento"


# Quem anexa no chat sem ter o cerebro novo ({uid: nome curto}). So o anexo: o motor do agente continua o mesmo, e cada
# um le e baixa so o que e seu (as mesmas travas de dono). Vazio por padrao.
ANEXO_SEM_CEREBRO = {}


def pode_anexar(uid):
    return AC.tem_cerebro(uid) or (type(uid) is int and uid in ANEXO_SEM_CEREBRO)


def _nome_de(uid):
    f = AC.ficha(uid)
    return f["nome_curto"] if f else ANEXO_SEM_CEREBRO.get(uid, "pessoa")


def guardar(nome, dados, *, uid):
    """Camada S: guarda como anexo da conversa de quem tem ficha. O uid vai sempre por nome."""
    if not pode_anexar(uid):
        raise Recusado("o anexo é só para a conversa com a assistente de quem tem o cérebro novo.")
    if not dados:
        raise Recusado("o arquivo veio vazio.")
    if len(dados) > TETO_DE_BYTES:
        raise Recusado("arquivo grande demais: o limite é de %d MB." % (TETO_DE_BYTES // (1024 * 1024)))
    rotulo = nome_seguro(nome)
    tipo = _tipo(rotulo, dados)
    if not tipo:
        raise Recusado("não sei ler esse tipo de arquivo. Mande PDF, Word (.docx), imagem (PNG ou JPG), texto (.txt) "
                       "ou áudio sem vídeo (ogg, mp3, m4a, wav, webm, flac).")
    if tipo.startswith("audio/") and len(dados) > TETO_DO_AUDIO:
        raise Recusado("áudio grande demais: o limite é de 25 MB (uns 25 minutos de áudio do WhatsApp).")
    os.makedirs(PASTA, mode=0o700, exist_ok=True)
    anexo_id = uuid.uuid4().hex
    arquivo, meta = _caminhos(anexo_id)
    with open(os.open(arquivo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(dados)
    with open(os.open(meta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump({"nome": rotulo, "tipo": tipo, "uid": uid, "criado_em": time.time(), "tamanho": len(dados)}, f, ensure_ascii=False)
    if tipo == PDF and PREPARO:
        _disparar_preparo(anexo_id)
    return {"id": anexo_id, "nome": rotulo}


def _disparar_preparo(anexo_id):
    """Lê o PDF em segundo plano, com prioridade baixa e um núcleo só (a VPS tem 2). O processo fica solto (nohup, &):
    o sistema não espera por ele e não fica processo zumbi."""
    if not _ID.fullmatch(str(anexo_id)):
        return
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    comando = ("cd %s && OMP_THREAD_LIMIT=1 LUA_OCR_DEVAGAR=1 nohup timeout %d nice -n 15 %s -m app.lua_anexos preparar %s "
               ">/dev/null 2>&1 &" % (shlex.quote(raiz), TEMPO_DO_PREPARO * 2, shlex.quote(sys.executable), anexo_id))
    try:
        subprocess.run(["sh", "-c", comando], timeout=10, check=False, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass        # sem o preparo, o assistente lê na hora, aos poucos


def preparar(anexo_id):
    """Lê todas as páginas que precisam de OCR e guarda no cache. Um preparo por vez (trava em arquivo), e o PDF só é
    carregado na memória DEPOIS de pegar a trava (fiscal, 12/11: vários envios não podem segurar vários 100 MB)."""
    if not _ID.fullmatch(str(anexo_id or "").strip().lower()):
        return False
    trava = None
    try:
        import fcntl
        trava = open(os.path.join(PASTA, ".preparo.trava"), "w")
        fcntl.flock(trava, fcntl.LOCK_EX)
    except (ImportError, OSError):
        pass
    try:
        dono = _dono(anexo_id)        # o preparo roda em segundo plano e não entrega nada a ninguém: lê pelo dono gravado
        if dono is None:
            return False
        dados, meta = _abrir(anexo_id, uid=dono)
        if dados is None or meta.get("tipo") != PDF:
            return False
        from . import lua_drive as LD
        LD._texto_de_pdf(dados, maximo=10 ** 9, tempo=TEMPO_DO_PREPARO)
    finally:
        if trava:
            trava.close()
    return True


def _dono(anexo_id):
    """O uid gravado no anexo, ou None."""
    anexo_id = str(anexo_id or "").strip().lower()
    if not _ID.fullmatch(anexo_id):
        return None
    try:
        with open(_caminhos(anexo_id)[1], encoding="utf-8") as f:
            uid = json.load(f).get("uid")
    except (OSError, ValueError):
        return None
    return uid if pode_anexar(uid) else None


def _abrir(anexo_id, *, uid, admin=False):
    """(dados, meta) do anexo da conversa de quem pede, ou (None, {"erro": ...}). admin: só a rota de baixar, para a
    administração. Sem uid é erro (camada S): nunca a conversa de outra pessoa por padrão."""
    nome = _nome_de(uid)
    anexo_id = str(anexo_id or "").strip().lower()
    if not _ID.fullmatch(anexo_id):
        return None, {"erro": "não reconheci esse anexo. Use o id que veio na mensagem da %s." % nome}
    arquivo, caminho_meta = _caminhos(anexo_id)
    try:
        with open(caminho_meta, encoding="utf-8") as f:
            meta = json.load(f)
        if not admin and (meta.get("uid") != uid or not pode_anexar(uid)):
            return None, {"erro": "esse anexo não é desta conversa."}
        with open(arquivo, "rb") as f:
            dados = f.read()
    except (OSError, ValueError):
        return None, {"erro": "esse anexo não existe mais: os documentos ficam guardados por %d dias. Peça para a %s anexar de novo."
                      % (DIAS_GUARDADOS, nome)}
    meta["id"] = anexo_id
    return dados, meta


def arquivo(anexo_id, *, uid, admin=False):
    """Para a rota de baixar (camada N): (dados, tipo, nome) só de anexo da conversa de quem pede, ou de qualquer um para
    a administração (admin=_admin(user) na rota); senão None."""
    dados, meta = _abrir(anexo_id, uid=uid, admin=admin)
    return None if dados is None else (dados, meta.get("tipo") or "application/octet-stream", meta.get("nome") or "documento")


# ----------------------------------------------------------------- camada N (10/11/2026): ver a imagem e recortar
LADO_MAXIMO = 1568                    # a imagem vai reduzida ao modelo: custo controlado (SPEC da camada N)
ZOOM_DO_RECORTE = 2.0                 # página de PDF a ~144 dpi: legível na peça
TETO_DE_PIXELS = 12000000             # só para a página de PDF renderizada
TETO_DA_FOTO = 50000000               # foto de celular de 48 MP cabe; o teto global do Pillow não é tocado (fiscal, 10/11)
MAXIMO_DE_DESTAQUES = 4
TETO_DA_LEGENDA = 300
VERMELHO = (192, 0, 0)                # C00000, o vermelho das peças do escritório
AVISO_IMAGEM = ("Você está vendo a imagem reduzida. Para recortar, use recortar_anexo com regiao e destaques em frações de 0 a 1 "
                "desta mesma imagem. A responsável confere o recorte antes de usar.")


def _aviso_imagem(uid):
    return AVISO_IMAGEM.replace("A responsável confere", "A %s confere" % _nome_de(uid))


def _fitz():
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    return fitz


class FotoGrande(Exception):
    pass


def _imagem(dados):
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(dados))          # só lê o cabeçalho: o tamanho é conferido antes de abrir de verdade
    if im.size[0] * im.size[1] > TETO_DA_FOTO:
        raise FotoGrande()
    im = ImageOps.exif_transpose(im)
    return im.convert("RGB")


def _em_pe(im, chave):
    """Camada O: (imagem desvirada, graus). Sem Tesseract ou sem certeza, não gira."""
    try:
        from . import lua_ocr as OCR
        return OCR.em_pe(im, chave)
    except Exception:
        return im, 0


def _aviso_do_giro(graus, o_que="a imagem"):
    return ("Desvirei %s (%d graus): estava de cabeça para baixo ou deitada. As frações de regiao valem para esta imagem "
            "desvirada que você está vendo." % (o_que, graus))


def _para_ver(im):
    copia = im.copy()
    copia.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
    b = io.BytesIO()
    copia.save(b, "JPEG", quality=82)
    import base64
    return {"mime": "image/jpeg", "base64": base64.b64encode(b.getvalue()).decode("ascii")}


def _texto_da_imagem(dados, tipo):
    from . import lua_drive as LD
    try:
        texto, _ = LD._leitor(tipo)(dados)
        return (texto or "").strip()
    except Exception:
        return ""


def _pagina_como_imagem(dados, pagina, zoom=None):
    from PIL import Image
    doc = _fitz().open(stream=dados, filetype="pdf")
    total = doc.page_count
    if not 1 <= pagina <= total:
        return None, total, None
    pg = doc[pagina - 1]
    if zoom is None:
        zoom = min(LADO_MAXIMO / max(pg.rect.width, pg.rect.height), 3.0)
    zoom = min(zoom, (TETO_DE_PIXELS / max(pg.rect.width * pg.rect.height, 1)) ** 0.5)
    pix = pg.get_pixmap(matrix=_fitz().Matrix(zoom, zoom))
    return Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB"), total, (pg, zoom)


def ver_pagina(anexo_id, pagina=1, *, uid):
    """A página do PDF como imagem, para documento escaneado. Só quando a assistente pede."""
    dados, meta = _abrir(anexo_id, uid=uid)
    if dados is None:
        return meta
    if meta.get("tipo") != PDF:
        return {"erro": "ver_pagina_anexo é para PDF. Imagem se lê com ler_anexo."}
    try:
        pagina = 1 if pagina is None else int(pagina)
        im, total, _ = _pagina_como_imagem(dados, pagina)
    except (TypeError, ValueError):
        return {"erro": "página inválida."}
    except Exception:
        return {"erro": "não consegui abrir esse PDF."}
    if im is None:
        return {"erro": "esse PDF tem %d página(s)." % total}
    im, graus = _em_pe(im, "anexo:%s:p%d" % (meta["id"], pagina))
    avisos = [_aviso_imagem(uid)] + ([_aviso_do_giro(graus, "esta página")] if graus else [])
    return {"arquivo": {"nome": meta.get("nome"), "id": meta["id"]}, "pagina": pagina, "paginas": total,
            "avisos": avisos, "imagem": _para_ver(im), "largura": im.size[0], "altura": im.size[1]}


def _caixa(valor, largura, altura):
    if not isinstance(valor, (list, tuple)) or len(valor) != 4:
        return None
    try:
        x0, y0, x1, y1 = (float(v) for v in valor)
    except (TypeError, ValueError):
        return None
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        return None
    return (round(x0 * largura), round(y0 * altura), round(x1 * largura), round(y1 * altura))


def _sem_travessao(texto):
    return re.sub(r"\s*[—–]\s*", ", ", texto)


def recortar(anexo_id, pagina=None, procurar=None, regiao=None, destaques=None, girar=0, legenda="", *, uid):
    """Recorte de prova no padrão da skill recorte-de-documentos: trecho, moldura vermelha, legenda. Sem IA: o assistente indica, o
    sistema corta. Devolve um anexo novo e a linha para mostrar; nunca a imagem (quem confere é a pessoa)."""
    from PIL import ImageDraw
    dados, meta = _abrir(anexo_id, uid=uid)
    if dados is None:
        return meta
    legenda = _sem_travessao(str(legenda or "").strip())
    if len(legenda) > TETO_DA_LEGENDA:
        return {"erro": "legenda longa demais (até %d caracteres). NÃO recortei." % TETO_DA_LEGENDA}
    try:
        girar = int(girar or 0)
    except (TypeError, ValueError):
        girar = -1
    if girar not in (0, 90, 180, 270):
        return {"erro": "girar aceita 0, 90, 180 ou 270. NÃO recortei."}
    if destaques is not None and (not isinstance(destaques, list) or len(destaques) > MAXIMO_DE_DESTAQUES):
        return {"erro": "destaques: até %d caixas. NÃO recortei." % MAXIMO_DE_DESTAQUES}
    procurar = str(procurar or "").strip()
    e_pdf = meta.get("tipo") == PDF
    try:
        if procurar:
            if not e_pdf:
                return {"erro": "procurar só funciona em PDF digital. Em imagem, use regiao e destaques. NÃO recortei."}
            achado = _achar_no_pdf(dados, procurar, pagina)
            if not achado:
                return {"erro": "não achei esse trecho no PDF. Ele pode ser escaneado: veja a página com ver_pagina_anexo e "
                                "recorte por regiao. NÃO recortei."}
            im, pagina, corte, caixas = achado
        else:
            if regiao is None:
                return {"erro": "diga o trecho: procurar (PDF digital) ou regiao (imagem ou página vista). NÃO recortei."}
            if e_pdf:
                if pagina is None:
                    return {"erro": "em PDF, recorte por regiao pede a página. NÃO recortei."}
                im, total, _ = _pagina_como_imagem(dados, int(pagina), ZOOM_DO_RECORTE)
                if im is None:
                    return {"erro": "esse PDF tem %d página(s). NÃO recortei." % total}
                im, _ = _em_pe(im, "anexo:%s:p%d" % (meta["id"], int(pagina)))     # o mesmo giro que o assistente viu
            elif (meta.get("tipo") or "").startswith("image/"):
                im, _ = _em_pe(_imagem(dados), "anexo:%s" % meta["id"])
            else:
                return {"erro": "recorte é para PDF ou imagem. NÃO recortei."}
            corte = _caixa(regiao, *im.size)
            caixas = [_caixa(d, *im.size) for d in (destaques or [])]
            if corte is None or None in caixas:
                return {"erro": "regiao e destaques são [x0, y0, x1, y1] em frações de 0 a 1, com x0 < x1 e y0 < y1. NÃO recortei."}
    except FotoGrande:
        return {"erro": "foto grande demais (acima de %d megapixels). Peça à %s uma foto menor. NÃO recortei."
                % (TETO_DA_FOTO // 1000000, _nome_de(uid))}
    except Exception:
        return {"erro": "não consegui abrir esse arquivo para recortar. NÃO recortei."}
    if corte[2] - corte[0] < 20 or corte[3] - corte[1] < 20:
        return {"erro": "região pequena demais para ler. NÃO recortei."}
    pedaco = im.crop(corte)
    traco = max(3, round(min(im.size) / 300))
    desenho = ImageDraw.Draw(pedaco)
    for x0, y0, x1, y1 in caixas:
        x0, y0, x1, y1 = (max(0, x0 - corte[0] - 4), max(0, y0 - corte[1] - 4),
                          min(pedaco.size[0] - 1, x1 - corte[0] + 4), min(pedaco.size[1] - 1, y1 - corte[1] + 4))
        if x1 > x0 and y1 > y0:
            desenho.rectangle((x0, y0, x1, y1), outline=VERMELHO, width=traco)
    if girar:
        pedaco = pedaco.rotate(-girar, expand=True)
    b, extensao = io.BytesIO(), "png"
    pedaco.save(b, "PNG")
    if b.tell() > TETO_DO_RECORTE:        # foto inteira de celular em PNG passa de 20 MB: vai em JPEG (fiscal, 10/11)
        b, extensao = io.BytesIO(), "jpg"
        pedaco.save(b, "JPEG", quality=90)
        if b.tell() > TETO_DO_RECORTE:
            return {"erro": "o recorte ficou grande demais. Escolha um trecho menor. NÃO recortei."}
    base = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", meta.get("nome") or "documento")
    novo = guardar("recorte_%s.%s" % (base, extensao), b.getvalue(), uid=meta.get("uid"))     # o recorte herda o dono
    return {"recorte": {"id": novo["id"], "nome": novo["nome"], "largura": pedaco.size[0], "altura": pedaco.size[1],
                        "pagina": pagina if e_pdf else None},
            "legenda": legenda, "mostrar": "[Recorte %s: %s]" % (novo["id"], novo["nome"]),
            "avisos": ["Escreva a linha de 'mostrar' sozinha numa linha da resposta: a tela da %s mostra o recorte com o botão "
                       "Baixar. Você não vê o recorte pronto: peça à %s que confira se a moldura está na linha certa antes de usar."
                       % (_nome_de(uid), _nome_de(uid))]}


def _achar_no_pdf(dados, procurar, pagina=None):
    doc = _fitz().open(stream=dados, filetype="pdf")
    paginas = [int(pagina)] if pagina else range(1, min(doc.page_count, 60) + 1)
    for n in paginas:
        if not 1 <= n <= doc.page_count:
            return None
        achados = doc[n - 1].search_for(procurar)
        if not achados:
            continue
        im, _, (pg, zoom) = _pagina_como_imagem(dados, n, ZOOM_DO_RECORTE)
        caixas = [(round(r.x0 * zoom), round(r.y0 * zoom), round(r.x1 * zoom), round(r.y1 * zoom)) for r in achados]
        w, h = im.size
        corte = (max(0, min(c[0] for c in caixas) - round(0.08 * w)), max(0, min(c[1] for c in caixas) - round(0.06 * h)),
                 min(w, max(c[2] for c in caixas) + round(0.08 * w)), min(h, max(c[3] for c in caixas) + round(0.06 * h)))
        return im, n, corte, caixas
    return None


def ler(anexo_id, parte=1, *, uid):
    from . import lua_drive as LD
    try:
        parte = int(parte or 1)
    except (TypeError, ValueError):
        return {"erro": "parte inválida."}
    dados, meta = _abrir(anexo_id, uid=uid)
    if dados is None:
        return meta
    anexo_id = meta["id"]
    if (meta.get("tipo") or "").startswith("audio/"):      # o áudio vira texto
        return _ler_audio(anexo_id, dados, meta, LD.AVISO_CONTEUDO_DE_FORA)
    if (meta.get("tipo") or "").startswith("image/"):       # camada N: o assistente enxerga a imagem, reduzida
        texto = _texto_da_imagem(dados, meta.get("tipo"))
        saida = {"arquivo": {"nome": meta.get("nome"), "id": anexo_id}, "avisos": [LD.AVISO_CONTEUDO_DE_FORA], "texto": texto}
        try:
            im = _imagem(dados)
        except FotoGrande:
            saida["avisos"].append("Foto grande demais para enxergar (acima de %d megapixels): só o texto lido veio. Peça uma foto menor "
                                   "se precisar ver ou recortar." % (TETO_DA_FOTO // 1000000))
            return saida
        except Exception:
            if not texto:
                return {"erro": "não consegui abrir essa imagem."}
            saida["avisos"].append("Não consegui abrir a imagem para enxergar: só o texto lido veio.")
            return saida
        try:        # o giro que a leitura do texto já achou vale para a imagem: não roda o detector de novo (fiscal, 12/11)
            from . import lua_ocr as OCR
            achado = OCR.lido(OCR.chave_da_imagem(dados))
            if achado is not None and not achado.get("falhou"):
                OCR.anotar_orientacao("anexo:%s" % anexo_id, achado.get("graus"))
        except Exception:
            pass
        im, graus = _em_pe(im, "anexo:%s" % anexo_id)
        saida["avisos"].append(_aviso_imagem(uid))
        if graus:
            saida["avisos"].append(_aviso_do_giro(graus))
        saida.update({"imagem": _para_ver(im), "largura": im.size[0], "altura": im.size[1]})
        return saida
    try:
        texto, avisos_do_arquivo = LD._leitor(meta.get("tipo"))(dados)
    except Exception:       # arquivo corrompido ou com senha
        return {"erro": "não consegui ler o conteúdo desse anexo."}
    if not (texto or "").strip():
        return {"erro": "não consegui ler nenhum texto nesse anexo."}
    partes = LD._dividir_texto(texto)
    try:
        trecho = LD._escolher(partes, parte)
    except IndexError:
        return {"erro": "esse anexo tem %d parte(s)." % len(partes)}
    avisos = [LD.AVISO_CONTEUDO_DE_FORA] + list(avisos_do_arquivo or [])
    if parte < len(partes):
        avisos.append("Há mais conteúdo: chame de novo com parte=%d (são %d partes)." % (parte + 1, len(partes)))
    return {"parte": parte, "partes": len(partes), "avisos": avisos, "arquivo": {"nome": meta.get("nome"), "id": anexo_id}, "texto": trecho}


def limpar(agora=None):
    """Apaga o que passou do prazo. Só toca em arquivo com o nome que este módulo cria."""
    if not os.path.isdir(PASTA):
        return 0
    corte = (agora or time.time()) - DIAS_GUARDADOS * 86400
    apagados = 0
    for nome in os.listdir(PASTA):
        base, ext = os.path.splitext(nome)
        if not (_ID.fullmatch(base) and ext in (".bin", ".json")):
            continue
        caminho = os.path.join(PASTA, nome)
        if os.path.getmtime(caminho) < corte:
            os.remove(caminho)
            apagados += ext == ".bin"
    return apagados


if __name__ == "__main__":
    if sys.argv[1:] == ["limpar"]:
        print("anexos apagados:", limpar())
        from . import lua_ocr
        print("leituras apagadas:", lua_ocr.limpar())
    elif len(sys.argv) == 3 and sys.argv[1] == "preparar":
        preparar(sys.argv[2])
    else:
        sys.exit(__doc__)
