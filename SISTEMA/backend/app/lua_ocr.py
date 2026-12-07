# -*- coding: utf-8 -*-
"""OCR que desvira (camada O do assistente, 12/11/2026: ler documentos ainda que sejam enviados de forma virada ou de
ponta-cabeça). Só o Tesseract local, sem IA paga.

O detector de orientação do Tesseract (OSD) diz quantos graus a página está girada; a imagem é desvirada e lida em
português. Se o detector não tiver certeza, tenta os quatro giros e fica com o mais legível. O resultado vai para um
cache em disco, pela chave que quem chama escolhe (o hash do arquivo e a página): página lida uma vez não é lida de novo.

    python -m app.lua_ocr limpar      (vai junto com a limpeza dos anexos: apaga o que passou de 30 dias)
"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import threading
import time

PASTA_CACHE = os.environ.get("LUA_OCR_CACHE", "/opt/escritorio/dados/lua_ocr")
TEMPO_POR_LEITURA = 30                  # segundos por chamada do Tesseract
CONFIANCA_MINIMA = 2.0                  # abaixo disso o OSD não decide sozinho (página limpa dá de 13 a 15)
LEGIVEL = 0.12                          # fração de palavras comuns; português normal fica acima de 0,25
MINIMO_DE_PALAVRAS = 40                 # com menos que isso, a fração não diz nada
DIAS_GUARDADOS = 30
LADO_DO_OSD = 2400                      # o OSD não precisa de mais resolução que isso
PIXELS_DO_OCR = 12000000                # foto maior é reduzida antes do OCR (fiscal, 12/11: 48 MP levava minutos)
TETO_DA_FOTO = 50000000                 # o mesmo teto do anexo (fiscal, 10/11): acima disso nem decodifica
MINIMO_DE_PALAVRAS_PARA_GIRAR = 8        # trocar de giro pede um texto mínimo e legível
MINIMO_DE_LETRAS_PARA_GIRAR = 20        # menos é página em branco ou foto sem texto: não tenta outros giros
GIROS = (0, 180, 90, 270)
_PALAVRAS = frozenset("""
a o e é as os um uma uns umas de do da dos das no na nos nas em ao aos à às por pelo pela pelos pelas para com sem sob
que se não mais como mas ou já foi ser são está estão era tem têm ter há sua seu suas seus este esta estes estas esse
essa isso isto aquele aquela entre sobre até quando também pode bem nem nos lhe ele ela eles elas qual quais onde
cujo cuja após ante contra desde perante conforme lei art artigo processo trabalho empresa reclamante reclamada
""".split())
_TOKEN = re.compile(r"[a-zà-öø-ÿ]+", re.I)


class Lido(str):
    """O texto lido, com o giro aplicado (graus no sentido anti-horário da imagem original)."""
    graus = 0
    falhou = False          # o Tesseract não rodou (passageiro): fica guardado só por um dia

    def __new__(cls, texto, graus=0):
        obj = super().__new__(cls, texto or "")
        obj.graus = int(graus or 0)
        return obj


def legibilidade(texto):
    """Fração das palavras que são palavras comuns do português. Lixo de OCR virado fica perto de 0."""
    palavras = _TOKEN.findall(str(texto or "").lower())
    return sum(p in _PALAVRAS for p in palavras) / len(palavras) if palavras else 0


def palavras(texto):
    return len(_TOKEN.findall(str(texto or "")))


# ------------------------------------------------------------------------------------------------------------ cache
def _caminho(chave):
    return os.path.join(PASTA_CACHE, hashlib.sha256(str(chave).encode("utf-8")).hexdigest() + ".json")


def lido(chave):
    """O que já foi lido com essa chave, ou None. Sem pasta de cache configurada, nunca há nada guardado."""
    if not PASTA_CACHE:
        return None
    try:
        with open(_caminho(chave), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def guardar(chave, valor):
    """Grava sem o nome do arquivo (a chave vira hash), só para o dono (600). Falha de disco não derruba a leitura."""
    if not PASTA_CACHE:
        return
    try:
        os.makedirs(PASTA_CACHE, mode=0o700, exist_ok=True)
        destino = _caminho(chave)
        temporario = "%s.%d.%d.tmp" % (destino, os.getpid(), threading.get_ident())
        with open(os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(valor, f, ensure_ascii=False)
        os.replace(temporario, destino)
    except OSError:
        pass


def limpar(agora=None):
    if not PASTA_CACHE or not os.path.isdir(PASTA_CACHE):
        return 0
    corte = (agora or time.time()) - DIAS_GUARDADOS * 86400
    apagados = 0
    for nome in os.listdir(PASTA_CACHE):
        if not re.fullmatch(r"[0-9a-f]{64}\.json(\.\d+){0,2}(\.tmp)?", nome):
            continue
        caminho = os.path.join(PASTA_CACHE, nome)
        try:
            if os.path.getmtime(caminho) < corte:
                os.remove(caminho)
                apagados += 1
        except OSError:         # outro processo apagou ou trocou no meio
            continue
    return apagados


# ---------------------------------------------------------------------------------------------------------- Tesseract
class FotoGrande(Exception):
    pass


def _tesseract(argumentos, imagem):
    """Saída do Tesseract, ou None se ele falhou. Sempre num núcleo só (a VPS tem 2: a equipe não pode sentir)."""
    comando = ["tesseract", "stdin", "stdout"] + argumentos
    if os.environ.get("LUA_OCR_DEVAGAR") == "1":           # o preparo em segundo plano não pode deixar o sistema lento
        comando = ["nice", "-n", "15"] + comando
    try:
        feito = subprocess.run(comando, input=imagem, capture_output=True, timeout=TEMPO_POR_LEITURA, check=False,
                               env=dict(os.environ, OMP_THREAD_LIMIT="1"))
    except (OSError, subprocess.SubprocessError):
        return None
    if feito.returncode < 0:                            # morto por sinal: falhou, não é página em branco
        return None
    saida = feito.stdout.decode("utf-8", errors="replace")
    if argumentos[:2] == ["--psm", "0"]:                # o OSD escreve parte da resposta na saída de erro
        return saida + "\n" + feito.stderr.decode("utf-8", errors="replace")
    return saida if feito.returncode == 0 else None


def _reduzir(im):
    """No máximo PIXELS_DO_OCR: foto de celular de 48 MP vira 12 MP (fiscal, 12/11). Página de PDF já vem nesse teto."""
    largura, altura = im.size
    if largura * altura <= PIXELS_DO_OCR:
        return im
    escala = (PIXELS_DO_OCR / float(largura * altura)) ** 0.5
    return im.resize((max(1, int(largura * escala)), max(1, int(altura * escala))))


def _abrir(imagem):
    """Confere o tamanho pelo cabeçalho ANTES de decodificar (o teto de 50 MP do fiscal de 10/11) e já reduz."""
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(imagem))
    if im.size[0] * im.size[1] > TETO_DA_FOTO:
        raise FotoGrande()
    if im.size[0] * im.size[1] > PIXELS_DO_OCR:
        escala = (PIXELS_DO_OCR / float(im.size[0] * im.size[1])) ** 0.5
        im.draft("RGB", (int(im.size[0] * escala), int(im.size[1] * escala)))     # JPEG grande já decodifica menor
    return _reduzir(ImageOps.exif_transpose(im).convert("RGB"))


def _png(im):
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def _osd(im):
    """(graus, confiança, rodou). (0, 0, True) se o OSD não souber; rodou=False se o Tesseract falhou."""
    copia = im.copy()
    copia.thumbnail((LADO_DO_OSD, LADO_DO_OSD))
    saida = _tesseract(["--psm", "0", "-l", "osd"], _png(copia))
    if saida is None:
        return 0, 0.0, False
    giro = re.search(r"Rotate:\s*(\d+)", saida)
    confianca = re.search(r"Orientation confidence:\s*([\d.]+)", saida)
    if not giro or int(giro.group(1)) not in GIROS:
        return 0, 0.0, True
    return int(giro.group(1)), float(confianca.group(1)) if confianca else 0.0, True


def _girar(im, graus):
    return im.rotate(-graus, expand=True) if graus else im


def _ler(im, graus):
    saida = _tesseract(["-l", "por"], _png(_girar(im, graus)))
    lido = Lido((saida or "").strip(), graus)
    lido.falhou = saida is None             # timeout ou processo morto: não é página em branco (fiscal, 12/11)
    return lido


def _letras(texto):
    return sum(c.isalpha() for c in str(texto or ""))


def _bom(texto):
    return palavras(texto) >= MINIMO_DE_PALAVRAS and legibilidade(texto) >= LEGIVEL


def _melhor_giro(im, graus, confianca, prazo=None):
    """A leitura no giro do OSD e, se ela não convencer, nos outros giros, até o prazo. A legibilidade vem antes da
    confiança do OSD (fiscal, 12/11). Página em branco ou foto sem texto não tenta outros giros: só gastaria tempo."""
    primeiro = _ler(im, graus)
    if _bom(primeiro) or _letras(primeiro) < MINIMO_DE_LETRAS_PARA_GIRAR:
        return primeiro
    if confianca >= CONFIANCA_MINIMA and palavras(primeiro) < MINIMO_DE_PALAVRAS:
        return primeiro                         # pouco texto para julgar: vale o OSD seguro
    melhor = primeiro
    for outro in GIROS:
        if outro == graus or (prazo and time.monotonic() > prazo):
            continue
        tentativa = _ler(im, outro)
        if (legibilidade(tentativa), len(tentativa)) > (legibilidade(melhor), len(melhor)):
            melhor = tentativa
        if _bom(melhor):
            break
    if melhor is not primeiro and (legibilidade(melhor) < LEGIVEL or palavras(melhor) < MINIMO_DE_PALAVRAS_PARA_GIRAR):
        return primeiro                         # sem certeza não gira (fiscal, 12/11: foto em pé de CNH saía girada)
    return melhor


def chave_da_imagem(imagem):
    return "img:" + hashlib.sha256(imagem).hexdigest()


def ler_imagem(imagem, chave=None, prazo=None):
    """Texto da imagem (bytes PNG ou JPEG) já desvirada. Devolve Lido, com .graus; texto vazio se não deu para ler.
    Com chave, o resultado fica guardado, inclusive o vazio (página em branco não volta a ser lida: fiscal, 12/11).
    prazo: time.monotonic() depois do qual não tenta outro giro."""
    if chave:
        guardado = lido(chave)
        if guardado is not None:
            return Lido(guardado.get("texto"), guardado.get("graus"))
    try:
        im = _abrir(imagem)
    except Exception:
        return Lido("")
    graus, confianca, rodou = _osd(im)
    if confianca < CONFIANCA_MINIMA:            # OSD sem certeza: a primeira leitura é em pé (fiscal, 12/11)
        graus = 0
    resultado = _melhor_giro(im, graus, confianca, prazo)
    resultado.falhou = (not rodou or getattr(resultado, "falhou", False)) and not resultado
    if chave and (rodou or resultado):
        registro = {"texto": str(resultado), "graus": resultado.graus}
        if resultado.falhou:
            registro["falhou"] = time.time()
        guardar(chave, registro)
    return resultado


def orientacao(im, chave=None):
    """Quantos graus girar a imagem (PIL) para ficar em pé. Guardado pela chave. Sem certeza, 0: não gira à toa."""
    if chave:
        guardado = lido("orientacao:" + chave)
        if guardado is not None:
            return int(guardado.get("graus") or 0)
    pequena = _reduzir(im)
    graus, confianca, rodou = _osd(pequena)
    if confianca < CONFIANCA_MINIMA:
        graus = 0
        primeiro = _ler(pequena, 0)
        if _letras(primeiro) >= MINIMO_DE_LETRAS_PARA_GIRAR and not _bom(primeiro):
            notas = {0: legibilidade(primeiro)}
            notas.update({g: legibilidade(_ler(pequena, g)) for g in GIROS if g})
            if max(notas.values()) >= LEGIVEL:
                graus = max(GIROS, key=lambda g: (notas[g], g == 0))
    if chave and rodou:                         # Tesseract que falhou por acaso não deixa "0" guardado por 30 dias
        guardar("orientacao:" + chave, {"graus": graus})
    return graus


def anotar_orientacao(chave, graus):
    """Quem já leu o texto (e achou o giro) guarda, para a imagem que o assistente vê não rodar o OSD de novo."""
    if chave:
        guardar("orientacao:" + chave, {"graus": int(graus or 0)})


def em_pe(im, chave=None):
    """(imagem PIL desvirada, graus girados)."""
    graus = orientacao(im, chave)
    return _girar(im, graus), graus


if __name__ == "__main__":
    if sys.argv[1:] == ["limpar"]:
        print("leituras apagadas:", limpar())
    else:
        sys.exit(__doc__)
