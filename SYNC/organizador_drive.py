# -*- coding: utf-8 -*-
"""
organizador_drive.py  -  cada documento na SUA subpasta, em PDF, uma vez so.

Biblioteca usada por quem arquiva no Drive o que o cliente manda pelo WhatsApp (varredura de
documentos/provas). Regras:

  1. o documento vai para a subpasta certa da pasta do cliente, ja em PDF, com nome falado
     ("RG - Maria Souza.pdf", "Holerite 03 - Maria Souza.pdf");
  2. a varredura NAO recomeca do zero quando o card muda de fase ou o nome do cliente e corrigido:
     o registro e por CONVERSA (id do card, estavel) e por MIDIA, nunca por nome. Recomecar do zero
     significa baixar, reclassificar (gasto de IA) e subir tudo de novo, em duplicata;
  3. antes de subir, confere o que ja existe NA PASTA. Se o arquivo esta la, nao sobe de novo nem
     manda para a visao.

Arrumacao padrao das subpastas (multiarea: familia/sucessoes, imobiliario, civel, trabalhista,
previdenciario). Para trocar sem mexer em codigo, aponte ORGANIZADOR_DRIVE_LAYOUT (config/.env)
para um JSON no formato:
  {"subpastas": ["01 PESSOAIS", ...], "destino": {"rg": ["01 PESSOAIS", "RG"], ...},
   "subpasta_padrao": "06 PROVAS", "nome_padrao": "Documento"}

Autoteste local (sem Drive, sem rede):
  python SYNC/organizador_drive.py --simular
"""

import io
import json
import os
import re

# ------------------------------------------------------- a arrumacao -------
SUBPASTAS = (
    u"01 PESSOAIS",
    u"02 FAMILIA E SUCESSOES",
    u"03 IMOVEL",
    u"04 TRABALHO E PREVIDENCIA",
    u"05 FINANCEIRO",
    u"06 PROVAS",
    u"07 CONTRATACAO",
)

# tipo classificado pela visao -> (subpasta, nome falado do arquivo)
DESTINO = {
    # 01 PESSOAIS
    "cnh":                    (u"01 PESSOAIS", u"CNH"),
    "rg":                     (u"01 PESSOAIS", u"RG"),
    "cpf":                    (u"01 PESSOAIS", u"CPF"),
    "comprovante_residencia": (u"01 PESSOAIS", u"Comprovante de endereço"),
    "certidao_nascimento":    (u"01 PESSOAIS", u"Certidão de nascimento"),
    "certidao_casamento":     (u"01 PESSOAIS", u"Certidão de casamento"),
    "titulo_eleitor":         (u"01 PESSOAIS", u"Título de eleitor"),
    # 02 FAMILIA E SUCESSOES
    "certidao_obito":         (u"02 FAMILIA E SUCESSOES", u"Certidão de óbito"),
    "uniao_estavel":          (u"02 FAMILIA E SUCESSOES", u"Escritura de união estável"),
    "pacto_antenupcial":      (u"02 FAMILIA E SUCESSOES", u"Pacto antenupcial"),
    "testamento":             (u"02 FAMILIA E SUCESSOES", u"Testamento"),
    "sentenca_divorcio":      (u"02 FAMILIA E SUCESSOES", u"Sentença de divórcio"),
    "comprovante_renda":      (u"02 FAMILIA E SUCESSOES", u"Comprovante de renda"),
    "despesas_filhos":        (u"02 FAMILIA E SUCESSOES", u"Despesas dos filhos"),
    # 03 IMOVEL
    "matricula":              (u"03 IMOVEL", u"Matrícula do imóvel"),
    "escritura":              (u"03 IMOVEL", u"Escritura"),
    "contrato_compra_venda":  (u"03 IMOVEL", u"Contrato de compra e venda"),
    "iptu":                   (u"03 IMOVEL", u"IPTU"),
    "planta":                 (u"03 IMOVEL", u"Planta"),
    "contrato_locacao":       (u"03 IMOVEL", u"Contrato de locação"),
    "conta_consumo":          (u"03 IMOVEL", u"Conta de consumo"),
    # 04 TRABALHO E PREVIDENCIA
    "ctps":                   (u"04 TRABALHO E PREVIDENCIA", u"CTPS"),
    "contrato_trabalho":      (u"04 TRABALHO E PREVIDENCIA", u"Contrato de trabalho"),
    "trct":                   (u"04 TRABALHO E PREVIDENCIA", u"TRCT"),
    "aviso_previo":           (u"04 TRABALHO E PREVIDENCIA", u"Aviso prévio"),
    "holerite":               (u"04 TRABALHO E PREVIDENCIA", u"Holerite"),
    "folha_ponto":            (u"04 TRABALHO E PREVIDENCIA", u"Folha de ponto"),
    "folha_de_ponto":         (u"04 TRABALHO E PREVIDENCIA", u"Folha de ponto"),
    "extrato_fgts":           (u"04 TRABALHO E PREVIDENCIA", u"Extrato FGTS"),
    "cct":                    (u"04 TRABALHO E PREVIDENCIA", u"Convenção coletiva"),
    "cnis":                   (u"04 TRABALHO E PREVIDENCIA", u"CNIS"),
    "carta_inss":             (u"04 TRABALHO E PREVIDENCIA", u"Carta do INSS"),
    "laudo_medico":           (u"04 TRABALHO E PREVIDENCIA", u"Laudo médico"),
    # 05 FINANCEIRO
    "extrato_bancario":       (u"05 FINANCEIRO", u"Extrato bancário"),
    "comprovante_pagamento":  (u"05 FINANCEIRO", u"Comprovante de pagamento"),
    "fatura":                 (u"05 FINANCEIRO", u"Fatura"),
    "contrato":               (u"05 FINANCEIRO", u"Contrato"),
    "nota_fiscal":            (u"05 FINANCEIRO", u"Nota fiscal"),
    # 06 PROVAS
    "foto":                   (u"06 PROVAS", u"Foto"),
    "print_whatsapp":         (u"06 PROVAS", u"Print de conversa"),
    "audio":                  (u"06 PROVAS", u"Áudio"),
    "bo":                     (u"06 PROVAS", u"Boletim de ocorrência"),
    "video":                  (u"06 PROVAS", u"Vídeo"),
    # 07 CONTRATACAO
    "contrato_honorarios":    (u"07 CONTRATACAO", u"Contrato de honorários"),
    "procuracao":             (u"07 CONTRATACAO", u"Procuração"),
    "declaracao_hipo":        (u"07 CONTRATACAO", u"Declaração de hipossuficiência"),
}
SUBPASTA_PADRAO = u"06 PROVAS"
NOME_PADRAO = u"Documento"


def _carregar_layout():
    """Troca a arrumacao padrao pela do JSON de ORGANIZADOR_DRIVE_LAYOUT, se houver."""
    global SUBPASTAS, DESTINO, SUBPASTA_PADRAO, NOME_PADRAO
    caminho = (os.getenv("ORGANIZADOR_DRIVE_LAYOUT") or "").strip()
    if not caminho:
        return
    try:
        with io.open(caminho, encoding="utf-8") as f:
            cfg = json.load(f)
        if cfg.get("subpastas"):
            SUBPASTAS = tuple(cfg["subpastas"])
        if cfg.get("destino"):
            DESTINO = {k.lower(): tuple(v) for k, v in cfg["destino"].items()}
        SUBPASTA_PADRAO = cfg.get("subpasta_padrao") or SUBPASTA_PADRAO
        NOME_PADRAO = cfg.get("nome_padrao") or NOME_PADRAO
    except Exception as e:
        print("    (organizador: layout %s invalido, usando o padrao: %s)" % (caminho, str(e)[:80]))


_carregar_layout()


def destino_do_tipo(tipo):
    """(subpasta, rotulo) de um tipo classificado. Tipo novo cai em PROVAS."""
    return DESTINO.get((tipo or "").lower().strip(),
                       (SUBPASTA_PADRAO, NOME_PADRAO))


def nome_do_arquivo(tipo, cliente, seq=1, ext=".pdf"):
    """Nome falado, do jeito que a equipe le: 'RG - Fulano.pdf', 'Holerite 03 - Fulano.pdf'.
    Sem id de midia no nome visivel."""
    _, rotulo = destino_do_tipo(tipo)
    parte = rotulo if seq <= 1 else u"%s %02d" % (rotulo, seq)
    nome = u"%s - %s" % (parte, (cliente or u"cliente").strip())
    nome = re.sub(r'[\\/:*?"<>|]', "-", nome)
    return nome[:180] + ext


# --------------------------------------------------------- para PDF -------

def para_pdf(conteudo, ctype):
    """Bytes recebidos no WhatsApp -> bytes de PDF.

    PDF passa direto. Imagem vira PDF com recorte de borda best-effort (so corta quando o corte e
    sensato, entre 30% e 95% da area, senao mantem inteira). O que nao da para converter volta
    como veio, e quem chama mantem a extensao original.
    """
    if (ctype or "").lower() == "application/pdf" or _parece_pdf(conteudo):
        return conteudo, ".pdf"
    try:
        from PIL import Image, ImageFilter, ImageOps
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(conteudo))).convert("RGB")
        cinza = img.convert("L").filter(ImageFilter.GaussianBlur(2))
        for claro in (True, False):
            bw = cinza.point(lambda p, c=claro: 255 if ((p > 140) == c) else 0)
            caixa = bw.getbbox()
            if caixa:
                area = (((caixa[2] - caixa[0]) * (caixa[3] - caixa[1]))
                        / float(img.width * img.height))
                if 0.30 <= area <= 0.95:
                    img = img.crop(caixa)
                    break
        buf = io.BytesIO()
        img.save(buf, "PDF", resolution=150)
        return buf.getvalue(), ".pdf"
    except Exception as e:
        print("    (conversao para PDF falhou: %s; sobe como veio)" % str(e)[:90])
        ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
               "audio/ogg": ".ogg", "video/mp4": ".mp4"}.get(
                   (ctype or "").lower(), ".bin")
        return conteudo, ext


def _parece_pdf(conteudo):
    return bool(conteudo) and conteudo[:5] == b"%PDF-"


# ------------------------------------------------------------ a regua -----

class Registro(object):
    """O que ja foi feito, por CONVERSA e por MIDIA.

    Guardado em disco como {"conversas": {"1485": {"midias": {"31789": {...}}}}}. A chave e o id da
    conversa no CRM, que nunca muda. Nunca o nome: era o nome que fazia a varredura recomecar do
    zero quando o cliente era renomeado.
    """

    def __init__(self, caminho):
        self.caminho = caminho
        try:
            with io.open(caminho, encoding="utf-8") as f:
                self.dados = json.load(f)
        except Exception:
            self.dados = {"conversas": {}}
        self.dados.setdefault("conversas", {})

    def _conv(self, cid):
        return self.dados["conversas"].setdefault(str(cid), {"midias": {}, "pasta": None})

    def ja_tratada(self, cid, mid):
        """True = esta midia ja foi classificada E arquivada. Nao baixa de novo, nao gasta visao,
        nao sobe de novo."""
        return str(mid) in self._conv(cid).get("midias", {})

    def marcar(self, cid, mid, tipo, nome_arquivo, file_id):
        self._conv(cid)["midias"][str(mid)] = {
            "tipo": tipo, "arquivo": nome_arquivo, "drive_id": file_id}

    def tipos(self, cid):
        """Quantas midias de cada tipo esta conversa ja tem arquivadas."""
        contagem = {}
        for m in self._conv(cid).get("midias", {}).values():
            t = m.get("tipo")
            contagem[t] = contagem.get(t, 0) + 1
        return contagem

    def proxima_seq(self, cid, tipo):
        return self.tipos(cid).get(tipo, 0) + 1

    def pasta(self, cid, valor=None):
        c = self._conv(cid)
        if valor:
            c["pasta"] = valor
        return c.get("pasta")

    def salvar(self):
        tmp = self.caminho + ".tmp"
        with io.open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(self.dados, ensure_ascii=False, indent=1))
        os.replace(tmp, self.caminho)


# ------------------------------------------------- conversa com o Drive ----

class Drive(object):
    """O minimo de Drive que este modulo precisa, com o token do projeto.

    `listar_pasta` existe para a segunda trava: antes de subir, olha o que ja esta la. Registro
    perdido ou trocado nao pode virar arquivo repetido.
    """

    def __init__(self, token_fn, requests_mod=None):
        self._token = token_fn
        self._req = requests_mod
        if self._req is None:
            import requests as _r
            self._req = _r
        self._cache_sub = {}

    def _h(self):
        return {"Authorization": "Bearer " + self._token()}

    def listar_pasta(self, pasta_id):
        """{nome_do_arquivo: id} do que ja existe na pasta."""
        out, token = {}, None
        while True:
            p = {"q": "'%s' in parents and trashed=false" % pasta_id,
                 "fields": "nextPageToken,files(id,name)", "pageSize": 200,
                 "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}
            if token:
                p["pageToken"] = token
            r = self._req.get("https://www.googleapis.com/drive/v3/files",
                              headers=self._h(), params=p, timeout=60)
            r.raise_for_status()
            j = r.json()
            for f in j.get("files", []):
                out[f["name"]] = f["id"]
            token = j.get("nextPageToken")
            if not token:
                return out

    def garantir_subpasta(self, pasta_pai, nome):
        """Id da subpasta, criando se nao existir. Idempotente e com cache."""
        chave = (pasta_pai, nome)
        if chave in self._cache_sub:
            return self._cache_sub[chave]
        q = ("'%s' in parents and mimeType='application/vnd.google-apps.folder' "
             "and trashed=false and name='%s'" % (pasta_pai, nome.replace("'", "\\'")))
        r = self._req.get("https://www.googleapis.com/drive/v3/files",
                          headers=self._h(),
                          params={"q": q, "fields": "files(id,name)",
                                  "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"},
                          timeout=60)
        r.raise_for_status()
        achados = r.json().get("files", [])
        if achados:
            self._cache_sub[chave] = achados[0]["id"]
            return achados[0]["id"]
        r = self._req.post(
            "https://www.googleapis.com/drive/v3/files",
            headers=dict(self._h(), **{"Content-Type": "application/json"}),
            json={"name": nome, "parents": [pasta_pai],
                  "mimeType": "application/vnd.google-apps.folder"},
            params={"fields": "id", "supportsAllDrives": "true"}, timeout=60)
        r.raise_for_status()
        novo = r.json()["id"]
        self._cache_sub[chave] = novo
        return novo

    def subir(self, pasta_id, nome, conteudo, mime="application/pdf"):
        fronteira = "===escdocs==="
        corpo = ((u"--%s\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
                  % fronteira).encode("utf-8")
                 + json.dumps({"name": nome, "parents": [pasta_id]}).encode("utf-8")
                 + (u"\r\n--%s\r\nContent-Type: %s\r\n\r\n" % (fronteira, mime)).encode("utf-8")
                 + conteudo
                 + (u"\r\n--%s--" % fronteira).encode("utf-8"))
        r = self._req.post(
            "https://www.googleapis.com/upload/drive/v3/files",
            params={"uploadType": "multipart", "fields": "id", "supportsAllDrives": "true"},
            headers=dict(self._h(), **{
                "Content-Type": "multipart/related; boundary=%s" % fronteira}),
            data=corpo, timeout=180)
        r.raise_for_status()
        return r.json().get("id")


# --------------------------------------------------------- o arquivador ----

def arquivar(drive, registro, cid, cliente, pasta_cliente_id, midias,
             baixar, classificar, executar=False, log=print):
    """Arquiva as midias novas de UMA conversa, cada uma na sua subpasta, em PDF.

    midias ...... [(mid, url), ...] em ordem
    baixar ...... callable(mid, url) -> (bytes, content_type) ou (None, None)
    classificar . callable(bytes, content_type) -> tipo | None em falha

    A regua, na ordem em que roda:
      1. midia no registro          -> pula, sem baixar e sem visao;
      2. arquivo ja na subpasta     -> registra e pula, sem subir de novo;
      3. classificacao indisponivel -> PARA e retoma desta mesma midia depois (nada e pulado em
         silencio).

    Devolve {"arquivadas": n, "puladas": n, "parou": bool, "tipos": {...}}.
    """
    res = {"arquivadas": 0, "puladas": 0, "parou": False, "tipos": {}}
    if pasta_cliente_id:
        registro.pasta(cid, pasta_cliente_id)
    existentes = {}          # subpasta -> {nome: id}, carregado sob demanda

    for mid, url in midias:
        # --- trava 1: ja tratada -----------------------------------------
        if registro.ja_tratada(cid, mid):
            res["puladas"] += 1
            continue

        conteudo, ctype = baixar(mid, url)
        if conteudo is None:
            log(u"    midia %s: indisponivel (link expirado e sem cache)." % mid)
            registro.marcar(cid, mid, "indisponivel", "", "")
            continue

        tipo = classificar(conteudo, ctype)
        if tipo is None:
            # falha nossa (visao fora do ar). NAO marca: retoma daqui.
            log(u"    classificacao indisponivel; retomo desta midia na proxima rodada.")
            res["parou"] = True
            break

        subpasta, _ = destino_do_tipo(tipo)
        conteudo_pdf, ext = para_pdf(conteudo, ctype)
        # na simulacao nada e marcado no registro: soma o que esta rodada ja "arquivou" do mesmo tipo
        seq = registro.proxima_seq(cid, tipo) + (0 if executar else res["tipos"].get(tipo, 0))
        nome = nome_do_arquivo(tipo, cliente, seq, ext)

        if not executar:
            log(u"    midia %s -> %s -> %s/%s (simulacao)" % (mid, tipo, subpasta, nome))
            res["arquivadas"] += 1
            res["tipos"][tipo] = res["tipos"].get(tipo, 0) + 1
            continue

        sub_id = drive.garantir_subpasta(pasta_cliente_id, subpasta)

        # --- trava 2: o arquivo ja esta na pasta -------------------------
        if subpasta not in existentes:
            try:
                existentes[subpasta] = drive.listar_pasta(sub_id)
            except Exception as e:
                log(u"    (nao consegui listar %s: %s)" % (subpasta, str(e)[:80]))
                existentes[subpasta] = {}
        if nome in existentes[subpasta]:
            log(u"    midia %s -> %s ja estava na pasta, nao subi de novo." % (mid, nome))
            registro.marcar(cid, mid, tipo, nome, existentes[subpasta][nome])
            res["puladas"] += 1
            continue

        try:
            fid = drive.subir(sub_id, nome, conteudo_pdf,
                              "application/pdf" if ext == ".pdf" else
                              (ctype or "application/octet-stream"))
        except Exception as e:
            log(u"    (upload de %s falhou: %s)" % (nome, str(e)[:100]))
            continue

        existentes[subpasta][nome] = fid
        registro.marcar(cid, mid, tipo, nome, fid)
        res["arquivadas"] += 1
        res["tipos"][tipo] = res["tipos"].get(tipo, 0) + 1
        log(u"    midia %s -> %s -> %s/%s" % (mid, tipo, subpasta, nome))

    return res


# --------------------------------------------------------- autoteste ------

class _DriveFalso(object):
    """Drive em memoria, so para o autoteste: nenhuma chamada de rede."""

    def __init__(self, ja_existe=None):
        self.pastas = {}
        self.ja_existe = ja_existe or {}
        self.subidos = []

    def garantir_subpasta(self, pai, nome):
        return self.pastas.setdefault((pai, nome), "sub-%d" % (len(self.pastas) + 1))

    def listar_pasta(self, sub_id):
        return dict(self.ja_existe.get(sub_id, {}))

    def subir(self, sub_id, nome, conteudo, mime):
        self.subidos.append((sub_id, nome, mime, len(conteudo)))
        return "arq-%d" % len(self.subidos)


def _simular():
    import tempfile
    tmp = tempfile.mkdtemp(prefix="organizador_")
    reg = Registro(os.path.join(tmp, "registro.json"))
    midias = [(1, "u1"), (2, "u2"), (3, "u3"), (4, "u4")]
    tipos = {1: "rg", 2: "matricula", 3: "holerite", 4: "holerite"}

    def baixar(mid, url):
        return b"%PDF-1.4 teste " + str(mid).encode(), "application/pdf"

    def classificar(conteudo, ctype):
        return tipos[int(conteudo.split(b" ")[-1])]

    print("== 1a rodada, simulacao ==")
    print(arquivar(None, reg, 77, "Maria Souza", "pasta-x", midias, baixar, classificar, executar=False))
    falso = _DriveFalso(ja_existe={"sub-1": {"RG - Maria Souza.pdf": "id-antigo"}})
    print("== 1a rodada, Drive falso (RG ja estava na pasta) ==")
    print(arquivar(falso, reg, 77, "Maria Souza", "pasta-x", midias, baixar, classificar, executar=True))
    print("subidos:", falso.subidos)
    reg.salvar()
    reg2 = Registro(os.path.join(tmp, "registro.json"))
    print("== 2a rodada (registro relido do disco): nada novo ==")
    print(arquivar(falso, reg2, 77, "Maria Souza Renomeada", "pasta-x", midias, baixar, classificar, executar=True))
    print("subpastas:", SUBPASTAS)


if __name__ == "__main__":
    _simular()
