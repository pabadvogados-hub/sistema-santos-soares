# -*- coding: utf-8 -*-
"""
VARREDURA DE DOCUMENTOS DO CLIENTE (Santos & Soares) - roda ANTES da cobranca de documentos.

Portado do sistema de origem em 01/12/2026 e adaptado as areas do escritorio (familia e
sucessoes, imobiliario/usucapiao, civel/consumidor, trabalhista, previdenciario). Roteiro:

  1. ARQUIVA os documentos que o cliente mandou pelo WhatsApp na pasta dele no Drive
     (DOCUMENTOS DO CLIENTE), cada um na sua subpasta e em PDF, pelo organizador_drive.py
     (registro por CONVERSA e por MIDIA: nada e baixado, classificado ou subido duas vezes).
  2. ELABORA o SUMARIO DE DOCUMENTOS do cliente (DOCX no timbrado, em ATOS INTERNOS) e o
     atualiza a cada rodada com o que chegou.
  3. PODA o checklist da cobranca (cobranca_documentos_fila.json): cobra-se APENAS o que falta.
  4. Checklist do caso completo: encerra a cobranca, move o card para Producao >
     "Produção do Requerimento" e avisa a equipe (TEL_ALERTA_EQUIPE).
  5. Quem mandou arquivo ouve de volta o que chegou e o que ainda falta (aceite).

Nunca cobrar documento que o cliente ja mandou.

Funcoes usadas por outras rotinas (manter a assinatura):
  _H, pastas_cliente_completo, upload_drive, _json, _salvar, _zapi, DB, TIMBRADO
  (producao_watcher, checklist_documentos); mover_para_producao (contratacao_watcher,
  vigia_assinatura, cobranca_documentos); conversa_por_tel, texto_aceite, RX_SO_RESPONSAVEL
  (cobranca_documentos).

USO:  python SYNC/varredura_provas.py [--executar]   # sem flag = simulacao
ESC_SIMULAR=1 no ambiente forca a simulacao mesmo com --executar (nem WhatsApp, nem Drive,
nem gravacao no banco). Estado: varredura_provas_state.json (por nome, lido pela cobranca)
e varredura_provas_registro.json (por conversa e midia, do organizador_drive).
Config (config/.env): GOOGLE_PASTA_RECLAMANTE, TEL_ALERTA_EQUIPE, ESC_TOKEN_GOOGLE,
ESC_TIMBRADO_DOCX, ESC_MEDIA_DIR, SISTEMA_DB/ESC_DB, VARREDURA_PAPEL_TAREFA. Nenhum id de
pasta do Drive e nenhum telefone ficam escritos aqui.
"""
import argparse
import io
import json
import os
import re
import sqlite3
import sys
import time
import unicodedata
from datetime import datetime

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("America/Sao_Paulo")
except Exception:
    TZ = None

try:
    if (getattr(sys.stdout, "encoding", "") or "").lower().replace("-", "") != "utf8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass

_DIR = os.path.dirname(os.path.abspath(__file__))
_RAIZ = os.path.dirname(_DIR)
_BACKEND = os.path.join(_RAIZ, "SISTEMA", "backend")
for _p in (_BACKEND, _DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.getenv("ESC_CONFIG_ENV") or os.path.join(_RAIZ, "config", ".env"))
if os.path.exists("/opt/escritorio/config/.env"):
    load_dotenv("/opt/escritorio/config/.env")

import requests  # noqa: E402
import wa_dapi  # noqa: E402  saida unica de WhatsApp (D-API)

FILA_DOCS = os.path.join(_DIR, "cobranca_documentos_fila.json")
STATE = os.getenv("VARREDURA_STATE") or os.path.join(_DIR, "varredura_provas_state.json")
REGISTRO = os.getenv("VARREDURA_REGISTRO") or os.path.join(_DIR, "varredura_provas_registro.json")
DB = (os.getenv("SISTEMA_DB") or os.getenv("ESC_DB")
      or "/opt/escritorio/SISTEMA/backend/sistema_esc.db")
MEDIA_BASE = os.getenv("ESC_MEDIA_DIR", "/opt/escritorio/media")
PASTA_CLIENTES = (os.getenv("GOOGLE_PASTA_RECLAMANTE") or "").strip()   # pasta-mae dos clientes
TOKEN_GOOGLE = os.getenv("ESC_TOKEN_GOOGLE", "") or (
    "/opt/escritorio/config/token.json" if os.path.exists("/opt/escritorio/config/token.json")
    else os.path.join(_RAIZ, "config", "token.json"))
TIMBRADO = os.getenv("ESC_TIMBRADO_DOCX", "") or (
    "/opt/escritorio/config/TIMBRADO.docx" if os.path.exists("/opt/escritorio/config/TIMBRADO.docx")
    else os.path.join(_BACKEND, "app", "juridico", "modelos", "TIMBRADO.docx"))
TEL_AVISO_TIME = (os.getenv("TEL_ALERTA_EQUIPE") or "").strip()   # vazio = nao avisa
PAPEL_TAREFA = (os.getenv("VARREDURA_PAPEL_TAREFA") or "producao").strip()
SIMULAR = (os.getenv("ESC_SIMULAR") or "").strip().lower() in ("1", "true", "sim")

SUBPASTA_DOCS = "DOCUMENTOS DO CLIENTE"     # mesmos nomes do intake (ESC_SUBPASTAS_CLIENTE)
SUBPASTA_ATOS = "ATOS INTERNOS"

# Quadros (SISTEMA/backend/app/whatsapp/funis.py). Os numeros sao fixos de proposito.
try:
    from app.whatsapp import funis as _funis
    PIPELINE_PRODUCAO = _funis.PRODUCAO
    _COL_PROD = list(_funis.COLUNAS.get(_funis.PRODUCAO) or [])
    # Esteira que a automacao pode AVANCAR mesmo com o quadro fixado por gente:
    # Triagem -> quadros de area -> Contratacao -> Producao.
    ESTEIRA_IDS = [_funis.TRIAGEM, _funis.FAMILIA, _funis.IMOBILIARIO, _funis.CIVEL,
                   _funis.TRABALHISTA, _funis.PREVIDENCIARIO, _funis.CONTRATACAO, _funis.PRODUCAO]
except Exception:
    PIPELINE_PRODUCAO = 18
    _COL_PROD = ["Aguardando Documentos", "Produção do Requerimento", "Revisão", "Protocolo", "Protocolado"]
    ESTEIRA_IDS = [10, 40, 41, 42, 43, 44, 20, 18]
ETAPA_AGUARDANDO = _COL_PROD[0] if _COL_PROD else "Aguardando Documentos"
ETAPA_PRODUCAO = "Produção do Requerimento"
ETAPAS_ADIANTE = tuple(_COL_PROD[2:]) or ("Revisão", "Protocolo", "Protocolado")

# ---- tipos de documento -----------------------------------------------------
# Mesmo vocabulario do organizador_drive.DESTINO (cada tipo tem subpasta e nome falado la);
# tipo sem destino cai em "06 PROVAS".
TIPOS = (
    "rg", "cnh", "cpf", "comprovante_residencia", "conta_consumo",
    "certidao_nascimento", "certidao_casamento", "certidao_obito", "uniao_estavel",
    "pacto_antenupcial", "testamento", "sentenca_divorcio", "comprovante_renda", "despesas_filhos",
    "matricula", "escritura", "contrato_compra_venda", "iptu", "planta", "contrato_locacao",
    "ctps", "contrato_trabalho", "trct", "holerite", "folha_ponto", "extrato_fgts", "cct",
    "cnis", "carta_inss", "cadunico", "laudo_medico",
    "extrato_bancario", "comprovante_pagamento", "fatura", "contrato", "nota_fiscal",
    "documento_processual", "bo", "print_whatsapp", "foto", "video", "audio", "outro")

ID_PESSOAL = ("rg", "cnh", "cpf")
ENDERECO = ("comprovante_residencia", "conta_consumo", "fatura")
PROVAS_LIVRES = ("print_whatsapp", "foto", "video", "audio", "outro")

ROTULO = {
    "rg": "RG", "cnh": "CNH", "cpf": "CPF", "comprovante_residencia": "Comprovante de endereço",
    "conta_consumo": "Conta de consumo (luz/água)", "certidao_nascimento": "Certidão de nascimento",
    "certidao_casamento": "Certidão de casamento", "certidao_obito": "Certidão de óbito",
    "uniao_estavel": "União estável (escritura/contrato)", "pacto_antenupcial": "Pacto antenupcial",
    "testamento": "Testamento", "sentenca_divorcio": "Sentença/acordo de família",
    "comprovante_renda": "Comprovante de renda", "despesas_filhos": "Despesas dos filhos",
    "matricula": "Matrícula do imóvel", "escritura": "Escritura", "contrato_compra_venda":
    "Contrato de compra e venda", "iptu": "IPTU", "planta": "Planta/memorial descritivo",
    "contrato_locacao": "Contrato de locação", "ctps": "CTPS", "contrato_trabalho": "Contrato de trabalho",
    "trct": "TRCT / rescisão", "holerite": "Holerite", "folha_ponto": "Controle de ponto",
    "extrato_fgts": "Extrato do FGTS", "cct": "Convenção coletiva", "cnis": "CNIS",
    "carta_inss": "Carta/decisão do INSS", "cadunico": "CadÚnico", "laudo_medico": "Laudo/exame médico",
    "extrato_bancario": "Extrato bancário", "comprovante_pagamento": "Comprovante de pagamento",
    "fatura": "Fatura", "contrato": "Contrato", "nota_fiscal": "Nota fiscal",
    "documento_processual": "Documento do processo", "bo": "Boletim de ocorrência",
    "print_whatsapp": "Print de conversa", "foto": "Foto", "video": "Vídeo", "audio": "Áudio",
    "outro": "Outros"}

NOME_AMIGAVEL = {
    "rg": "o RG", "cnh": "a CNH", "cpf": "o CPF",
    "comprovante_residencia": "o comprovante de endereço", "conta_consumo": "as contas de consumo",
    "certidao_casamento": "a certidão de casamento", "certidao_nascimento": "a certidão de nascimento",
    "certidao_obito": "a certidão de óbito", "uniao_estavel": "o documento da união estável",
    "pacto_antenupcial": "o pacto antenupcial", "testamento": "o testamento",
    "sentenca_divorcio": "a decisão anterior do caso de família", "matricula": "a matrícula do imóvel",
    "escritura": "a escritura", "contrato_compra_venda": "o contrato de compra e venda",
    "iptu": "o IPTU", "planta": "a planta do imóvel", "contrato_locacao": "o contrato de locação",
    "contrato": "o contrato", "ctps": "a carteira de trabalho", "contrato_trabalho": "o contrato de trabalho",
    "trct": "o termo de rescisão", "holerite": "os holerites", "folha_ponto": "os controles de ponto",
    "extrato_fgts": "o extrato do FGTS", "cct": "a convenção coletiva", "cnis": "o CNIS",
    "carta_inss": "a carta do INSS", "cadunico": "o CadÚnico", "laudo_medico": "os laudos e exames",
    "comprovante_renda": "os comprovantes de renda", "despesas_filhos": "os comprovantes de despesas",
    "extrato_bancario": "o extrato bancário", "comprovante_pagamento": "os comprovantes de pagamento",
    "fatura": "as faturas", "nota_fiscal": "as notas fiscais",
    "documento_processual": "os documentos do processo", "bo": "o boletim de ocorrência",
    "print_whatsapp": "os prints das conversas", "foto": "as fotos", "video": "os vídeos",
    "audio": "os áudios", "outro": "os outros documentos que você enviou"}


def _sa(s):
    """minuscula e sem acento: as regras abaixo casam com o item escrito com ou sem acento."""
    s = unicodedata.normalize("NFKD", str(s or ""))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


# Testemunha nao e documento e nao segura o card: vai para a tarefa da advogada. So conta
# o item que E sobre testemunha (comeca por ela ou pede o nome), nao a prova que a cita no fim.
RX_TESTEMUNHA = re.compile(r"^\W*testemunh|\bnomes?\b[^()]*testemunh|\bcolegas?\b", re.I)

# Item do checklist -> tipos que o satisfazem (qualquer um). Casamento sobre o texto SEM acento,
# na ordem: o primeiro padrao que casa decide. None = informacao que a visao nao confere
# (conferencia humana). "EMAIL" = satisfeito por e-mail escrito na conversa.
MAPA_CHECKLIST = [
    (RX_TESTEMUNHA, None),
    (re.compile(r"relacao do patrimonio|composicao familiar|dados dos filhos|rotina das criancas"
                r"|confrontantes|dados do vendedor"), None),
    (re.compile(r"procuracao"), ("outro",)),
    (re.compile(r"honorarios"), ("contrato", "outro")),
    (re.compile(r"hipossuficiencia"), ("outro",)),
    (re.compile(r"numero do processo|peticao inicial|\binicial\b|contestacao|citacao|sentenca"
                r"|laudo pericial|atas? de audiencia|apelacao|contrarrazoes|parte contraria"
                r"|copia da reclamacao"), ("documento_processual", "sentenca_divorcio")),
    (re.compile(r"uniao estavel|pacto antenupcial"),
     ("uniao_estavel", "pacto_antenupcial", "conta_consumo", "comprovante_residencia") + PROVAS_LIVRES),
    (re.compile(r"\bposse\b|esbulho|turbacao"),
     ("conta_consumo", "comprovante_residencia", "iptu", "contrato_compra_venda", "contrato",
      "escritura", "bo") + PROVAS_LIVRES),
    (re.compile(r"prova do fato|provas dos fatos"), ("bo",) + PROVAS_LIVRES),
    (re.compile(r"falta grave"), ("extrato_fgts", "holerite", "extrato_bancario") + PROVAS_LIVRES),
    (re.compile(r"\bvicio\b|ordens? de servico"), ("nota_fiscal", "laudo_medico") + PROVAS_LIVRES),
    (re.compile(r"extrato do inss|descontos"),
     ("carta_inss", "cnis", "extrato_bancario", "print_whatsapp", "outro")),
    (re.compile(r"\bcnis\b|extrato previdenciario|meu inss"), ("cnis",)),
    (re.compile(r"\binss\b|indeferimento|comunicacao de decisao|processo administrativo"
                r"|beneficios anteriores|decisao .*recorrida"), ("carta_inss", "cnis")),
    (re.compile(r"cadastro unico|cadunico"), ("cadunico",)),
    (re.compile(r"prints?\b|conversas"), ("laudo_medico",) + PROVAS_LIVRES),
    (re.compile(r"laudo|exames?\b|atestado|receitas|relatorio medico|\bcat\b|\bppp\b|\basos?\b"
                r"|gravidez"), ("laudo_medico",)),
    (re.compile(r"matricula|escritura|registro de imoveis|transcricao|crlv|documentos? dos bens"
                r"|documentos do imovel|croqui"), ("matricula", "escritura", "iptu", "outro")),
    (re.compile(r"certidao de obito|^\W*obito"), ("certidao_obito",)),
    (re.compile(r"negativas?|distribuidores|censec|testamento"), ("testamento", "outro")),
    (re.compile(r"falecido|herdeiros"),
     ID_PESSOAL + ("certidao_casamento", "certidao_nascimento", "certidao_obito")),
    (re.compile(r"certidao de casamento|certidao de nascimento|certidoes"),
     ("certidao_casamento", "certidao_nascimento", "certidao_obito")),
    (re.compile(r"\brg\b|\bcpf\b|\bcnh\b|documento (oficial )?com foto|identidade"), ID_PESSOAL),
    (re.compile(r"comprovante de (endereco|residencia)|conta de consumo"), ENDERECO),
    (re.compile(r"contas? de (luz|agua)"), ENDERECO + ("iptu",)),
    (re.compile(r"\biptu\b|carnes?\b"), ("iptu",)),
    (re.compile(r"planta|memorial|\bart\b|\brrt\b"), ("planta",)),
    (re.compile(r"compromisso de compra|compra e venda|contrato de gaveta|cessao de direitos"
                r"|recibo de compra|distrato"),
     ("contrato_compra_venda", "contrato", "escritura", "comprovante_pagamento", "outro")),
    (re.compile(r"locacao|alugue"), ("contrato_locacao", "contrato", "comprovante_pagamento", "outro")),
    (re.compile(r"contratos? socia|estatuto|preposicao"), ("contrato", "outro")),
    (re.compile(r"habite-?se|alvara|certidao de construcao"), ("outro",)),
    (re.compile(r"\brenda\b"),
     ("comprovante_renda", "holerite", "extrato_bancario", "print_whatsapp", "foto", "outro")),
    (re.compile(r"holerite|contracheque"), ("holerite", "comprovante_renda")),
    (re.compile(r"rescisao|trct"), ("trct",)),
    (re.compile(r"carteira de trabalho|ctps|ficha de registro"), ("ctps", "contrato_trabalho")),
    (re.compile(r"fgts"), ("extrato_fgts",)),
    (re.compile(r"\bponto\b|jornada"), ("folha_ponto",)),
    (re.compile(r"convencao|acordo coletivo|\bcct\b"), ("cct",)),
    (re.compile(r"gastos|despesas"), ("despesas_filhos", "comprovante_pagamento", "nota_fiscal", "outro")),
    (re.compile(r"acordo anterior|decisao/acordo"), ("sentenca_divorcio", "documento_processual", "outro")),
    (re.compile(r"boletim de ocorrencia|\bb\.o\b"), ("bo",)),
    (re.compile(r"nota fiscal|fatura"), ("nota_fiscal", "fatura", "contrato", "outro")),
    (re.compile(r"negativacao|serasa|\bspc\b|boa vista"), ("print_whatsapp", "outro")),
    (re.compile(r"reclamacao|protocolo|procon|\bsac\b"), ("print_whatsapp", "outro")),
    (re.compile(r"comprovantes?|recibos?|\bpix\b|deposito|orcamentos|pagamento|extratos?\b"),
     ("comprovante_pagamento", "extrato_bancario", "nota_fiscal", "print_whatsapp", "foto", "outro")),
    (re.compile(r"imposto de renda|declaracao de (imposto|ir)"), ("outro",)),
    (re.compile(r"autodeclaracao|prova material|\bitr\b|ccir|produtor|arrendamento|sindicato|rural"),
     ("matricula", "escritura", "contrato", "outro")),
    (re.compile(r"notificac"), ("documento_processual", "print_whatsapp", "outro")),
    (re.compile(r"^\W*(seu )?e-?mail\b"), "EMAIL"),
    (re.compile(r"\bcontrato\b"),
     ("contrato", "contrato_compra_venda", "contrato_locacao", "contrato_trabalho", "outro")),
    (re.compile(r"fotos?\b|audios?\b|videos?\b|mensagens|e-?mails|provas?\b"), PROVAS_LIVRES),
]

EXT = {"image/jpeg": ".jpg", "image/png": ".png", "application/pdf": ".pdf",
       "image/webp": ".webp", "video/mp4": ".mp4", "video/quicktime": ".mov",
       "video/3gpp": ".3gp", "audio/ogg": ".ogg", "audio/mpeg": ".mp3", "audio/mp4": ".m4a"}
MIME_POR_EXT = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                ".webp": "image/webp", ".pdf": "application/pdf", ".mp4": "video/mp4",
                ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".m4a": "audio/mp4"}

JANELA_FALA = (9, 20)     # mesma janela das outras rotinas que falam com cliente
FOLGA_ACEITE_H = 2        # nao acusa duas vezes na mesma manha

# O QUE O ROBO NAO PEDE AO CLIENTE: extrato bancario (assusta quando vem de mensagem
# automatica). Quando falta, quem pede e a advogada responsavel, pela tarefa que a varredura
# abre quando o card anda. Mesmo filtro usado pela cobranca_documentos.
RX_SO_RESPONSAVEL = re.compile(r"extrato banc|extrato d[oa] (banco|conta)", re.I)
# O QUE NAO SEGURA O CARD: item marcado como opcional ("se tiver", "se houver") e holerite
# (a peca pode sair sem ele e a advogada complementa). Pode ser pedido, mas de leve.
RX_COMPLEMENTAR = re.compile(r"holerite|contracheque|\bse (tiver|houver)\b", re.I)

# Quem entrou na fila SEM lista do caso: o portao cai no basico de todo caso.
ESSENCIAIS = (
    ("Documento com foto (RG ou CNH) e CPF", ID_PESSOAL),
    ("Comprovante de endereço", ENDERECO),
)


# ---- utilidades -------------------------------------------------------------

def _agora():
    return (datetime.now(TZ) if TZ else datetime.now()).isoformat()


def _json(path, default):
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            pass
    return default


def _salvar(path, d):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _tel8(t):
    return "".join(c for c in str(t or "") if c.isdigit())[-8:]


def frase_lista(itens):
    itens = [i for i in dict.fromkeys(itens) if i]
    if not itens:
        return ""
    if len(itens) == 1:
        return itens[0]
    return ", ".join(itens[:-1]) + " e " + itens[-1]


def nomes_amigaveis(tipos):
    """Na ordem do dicionario, do documento que importa para o generico: comecar o
    agradecimento por "os outros documentos" soa como se nada tivesse chegado."""
    ordem = list(NOME_AMIGAVEL)
    tipos = sorted(set(t for t in tipos if t and t != "indisponivel"),
                   key=lambda t: ordem.index(t) if t in ordem else 99)
    return [NOME_AMIGAVEL.get(t, t.replace("_", " ")) for t in tipos]


# Itens herdados sem acento (CHECKLIST_PADRAO da cobranca) saem acentuados na hora de falar.
_ACENTO = {
    "rescisao": "rescisão", "bancario": "bancário", "deposito": "depósito",
    "audios": "áudios", "epoca": "época", "ocorrencia": "ocorrência", "Ocorrencia": "Ocorrência",
    "voce": "você", "horario": "horário", "numero": "número", "servico": "serviço",
    "endereco": "endereço", "certidao": "certidão", "obito": "óbito", "matricula": "matrícula",
}


def item_bonito(item):
    item = re.sub(r"\s*\(obrigat[oó]rio\)\s*$", "", str(item or ""), flags=re.I)
    for errado, certo in _ACENTO.items():
        item = re.sub(r"\b%s\b" % errado, certo, item)
    return item


def _satisfaz(item, tipos_st, email):
    """(verificavel, satisfeito) de um item do checklist."""
    txt = _sa(item)
    for rx, tipos in MAPA_CHECKLIST:
        if rx.search(txt):
            if tipos == "EMAIL":
                return True, bool(email)
            if tipos is None:
                return False, False
            return True, any(tipos_st.get(t) for t in tipos)
    return False, False


def essenciais_que_faltam(st):
    """Fallback de quem entrou na fila SEM lista do caso: o basico de todo caso."""
    tipos = st.get("tipos") or {}
    return [rot for rot, grupo in ESSENCIAIS if not any(tipos.get(t) for t in grupo)]


def _dia_util_e_hora():
    ag = datetime.now(TZ) if TZ else datetime.now()
    try:
        from app.controladoria_motor.feriados import dia_util_interno
        util = dia_util_interno(ag.date())
    except Exception:
        util = ag.weekday() < 5
    return util and JANELA_FALA[0] <= ag.hour < JANELA_FALA[1]


# ---- texto ao cliente (sem emoji, tom institucional) -------------------------

def texto_aceite(nome, chegaram, faltam, fechou, toque=0):
    """O aceite do que chegou, com o que falta pelo nome. Sem nada a agradecer ou sem nada
    a pedir, devolve vazio e ninguem fala com o cliente."""
    p = (nome or "").split()[0].title() if nome else ""
    ola = f"Olá, {p}." if p else "Olá."
    chegou = frase_lista(nomes_amigaveis(chegaram or []))
    if not chegou:
        return ""
    if fechou:
        leves = [re.sub(r"\s*\(se (tiver|houver)[^)]*\)", "", item_bonito(i), flags=re.I)
                 for i in (faltam or [])
                 if RX_COMPLEMENTAR.search(_sa(i)) and not RX_SO_RESPONSAVEL.search(i)
                 and not RX_TESTEMUNHA.search(_sa(i))]
        extra = ("\n\nSe ainda tiver algum destes, pode enviar por aqui quando puder (não é "
                 "preciso correr atrás):\n" + "\n".join(f"{n}) {i}" for n, i in enumerate(leves, 1))
                 if leves else "")
        return (f"{ola} Recebemos {chegou} e já guardamos tudo na pasta do seu atendimento. "
                f"Muito obrigado.\n\nCom isso, a advogada responsável já pode dar andamento "
                f"ao seu caso.{extra}")
    # testemunha nao trava o card e o extrato nao se pede ao cliente: os dois vao para a
    # tarefa da advogada, nunca para a mensagem
    pendentes = [item_bonito(i) for i in (faltam or [])
                 if not RX_TESTEMUNHA.search(_sa(i)) and not RX_SO_RESPONSAVEL.search(i)]
    if not pendentes:
        return ""
    if len(pendentes) == 1:
        pedido = f"Para darmos andamento, falta apenas: {pendentes[0]}."
    else:
        pedido = ("Para darmos andamento, ainda faltam:\n"
                  + "\n".join(f"{n}) {i}" for n, i in enumerate(pendentes, 1)))
    pressa = ("\n\nAssim que recebermos, a advogada responsável já dá andamento ao seu caso."
              if toque >= 3 else "")
    # do segundo toque em diante a abertura muda: repetir a mesma frase soa como mensagem
    # automatica batendo de novo
    abertura = (f"{ola} Recebemos {chegou} e já guardamos na pasta do seu atendimento. "
                f"Muito obrigado." if toque < 2 else
                f"{ola} Já estão conosco {chegou}, tudo guardado na pasta do seu atendimento.")
    return (f"{abertura}\n\n{pedido}{pressa}\n\nPode enviar foto pelo celular mesmo. Se tiver "
            f"dúvida sobre onde encontrar algum documento, é só nos chamar por aqui.")


def _zapi(tel, texto):
    """WhatsApp pelo numero oficial (D-API). Telefone vazio ou ESC_SIMULAR=1: so imprime."""
    if not str(tel or "").strip():
        print("      (sem telefone de destino: mensagem nao enviada)")
        return False
    if SIMULAR:
        print("      (ESC_SIMULAR: WhatsApp nao enviado)")
        return False
    ok, _ = wa_dapi.enviar_texto(tel, texto)
    return ok


def entregar_aceite_pendente(nome, c, st, cid, executar):
    """Aceite que ficou guardado por ter fechado fora da janela de fala."""
    p = st.get("aceite_pendente") or {}
    if not p.get("chegaram") or not _dia_util_e_hora():
        return False
    texto = texto_aceite(nome, p["chegaram"], p.get("faltam") or [], p.get("fechou"),
                         int(c.get("toques") or 0))
    if not texto:
        st.pop("aceite_pendente", None)
        return False
    print("    ACEITE GUARDADO, entregue agora:")
    print("      " + texto.replace("\n", "\n      "))
    if not executar:
        print("      (simulacao: nao enviado)")
        return False
    if _zapi(c.get("telefone"), texto):
        st["aceite_em"] = _agora()
        st.pop("aceite_pendente", None)
        return True
    return False


_FALEI_NESTA_RODADA = set()


def avisar_cliente_recebido(nome, c, st, cid, chegaram, faltam, fechou, executar):
    """Responde a quem mandou arquivo nesta rodada. Guardas: so com arquivo novo, so com o
    card ainda em Aguardando Documentos (ou no momento exato em que ele fecha), em dia util
    dentro da janela, e no maximo um aceite a cada FOLGA_ACEITE_H."""
    if not chegaram:
        # parado em silencio: ja tem documento na pasta, a cobranca nunca saiu e nenhum aceite
        # foi dado. Nesta rodada ele ouve o que ja chegou, mesmo sem arquivo novo.
        if st.get("aceite_em") or c.get("ultimo_envio") or not (st.get("tipos") or {}):
            return False
        chegaram = [t for t in (st.get("tipos") or {}) if t != "audio"]
        print("    (primeiro aceite: tem documento na pasta e nunca ouviu nada)")
        if not chegaram:
            return False
    etapa = _etapa_do_card(cid)
    if not fechou and etapa != ETAPA_AGUARDANDO:
        print(f"    (aceite nao enviado: o card esta em {etapa or 'outro quadro'})")
        return False
    ult = st.get("aceite_em") or ""
    if ult:
        try:
            agora = datetime.now(TZ) if TZ else datetime.now()
            ant = datetime.fromisoformat(ult)
            if ant.tzinfo is None and agora.tzinfo is not None:
                ant = ant.replace(tzinfo=agora.tzinfo)
            if (agora - ant).total_seconds() < FOLGA_ACEITE_H * 3600:
                print(f"    (aceite ja enviado ha menos de {FOLGA_ACEITE_H}h)")
                return False
        except Exception:
            pass
    tel11 = re.sub(r"\D", "", str(c.get("telefone") or ""))[-11:]
    if tel11 and tel11 in _FALEI_NESTA_RODADA:
        print("    (ja falei com este telefone nesta rodada)")
        return False
    if not _dia_util_e_hora():
        st["aceite_pendente"] = {"chegaram": list(chegaram), "faltam": list(faltam or []),
                                 "fechou": bool(fechou)}
        print("    (fora da janela de fala: aceite guardado para a proxima rodada)")
        return False
    pendentes = list(faltam or [])
    if not pendentes and not fechou and c.get("checklist") is None:
        pendentes = essenciais_que_faltam(st)
    texto = texto_aceite(nome, chegaram, pendentes, fechou, int(c.get("toques") or 0))
    if not texto:
        return False
    print("    ACEITE PARA O CLIENTE:")
    print("      " + texto.replace("\n", "\n      "))
    if not executar:
        print("      (simulacao: nao enviado)")
        return False
    if _zapi(c.get("telefone"), texto):
        st["aceite_em"] = _agora()
        if tel11:
            _FALEI_NESTA_RODADA.add(tel11)
        return True
    print("      ERRO no envio do aceite (D-API)")
    return False


# ---- tarefa para a advogada responsavel --------------------------------------

def _responsavel(con):
    """(id, nome) de quem recebe a tarefa: papel VARREDURA_PAPEL_TAREFA de juridico/equipe.json
    (padrao 'producao', depois 'dona_das_tarefas'); sem equipe, TAREFA_RESPONSAVEL_EMAIL ou
    REVISORA_EMAIL na tabela usuarios. (None, '') se nao houver ninguem."""
    try:
        from app.juridico import equipe
        p = equipe.pessoa_do_papel(PAPEL_TAREFA) or equipe.pessoa_do_papel("dona_das_tarefas")
        if p and p.get("id"):
            u = con.execute("select id, nome from usuarios where id=?", (p["id"],)).fetchone()
            if u:
                return u[0], u[1]
    except Exception:
        pass
    email = (os.getenv("TAREFA_RESPONSAVEL_EMAIL") or os.getenv("REVISORA_EMAIL") or "").strip().lower()
    if email:
        u = con.execute("select id, nome from usuarios where lower(email)=?", (email,)).fetchone()
        if u:
            return u[0], u[1]
    return None, ""


def tarefa_para_responsavel(cid, nome, pendentes, st, executar):
    """O que nao se pede ao cliente (extrato), o que nao segura o card (opcional, holerite) e
    testemunha viram UMA tarefa da advogada quando o card anda: ela pede na conversa dela."""
    itens = [item_bonito(i) for i in (pendentes or [])]
    if not itens or st.get("tarefa_responsavel"):
        return False
    titulo = f"Completar documentos de {(nome or '').title()} na conversa"
    corpo = ("A peça já pode ser produzida: o que faltava não segura o caso.\n\n"
             "Pedir ao cliente quando falar com ele:\n"
             + "\n".join(f"- {i}" for i in itens)
             + "\n\nO extrato bancário não é pedido pelo robô de propósito: assusta o cliente "
               "quando vem de mensagem automática.")
    print(f"    TAREFA PARA A RESPONSAVEL: {titulo} | {'; '.join(itens)}")
    if not executar or SIMULAR:
        print("      (simulacao: tarefa nao criada)")
        return False
    try:
        con = sqlite3.connect(DB, timeout=20)
        con.row_factory = sqlite3.Row
        con.execute("pragma busy_timeout=8000")
        uid, unome = _responsavel(con)
        if not uid:
            con.close()
            print("      (ninguem configurado para receber: tarefa nao criada)")
            return False
        card = con.execute("select contato_nome, contato_telefone from wa_conversas where id=?",
                           (cid,)).fetchone()
        hoje = (datetime.now(TZ) if TZ else datetime.now()).strftime("%Y-%m-%d")
        ref = f"conversa:{cid}:documentos"
        if con.execute("select 1 from tarefas where origem='varredura-provas' and origem_ref=?",
                       (ref,)).fetchone():
            con.close()
            st["tarefa_responsavel"] = hoje
            return False
        agora = _agora()
        cur = con.execute(
            "insert into tarefas (tipo, titulo, descricao, cliente, data, prazo_interno, "
            "prioridade, status, origem, origem_ref, criado_por, criado_em, atualizado_em, "
            "contato_nome, contato_telefone, conversa_id) "
            "values ('DILIGENCIA',?,?,?,?,?,'normal','aberta','varredura-provas',"
            "?,'Varredura de documentos (automacao)',?,?,?,?,?)",
            (titulo, corpo, nome, hoje, hoje, ref, agora, agora,
             (card["contato_nome"] if card else nome),
             (card["contato_telefone"] if card else ""), cid))
        con.execute("insert into tarefa_responsaveis (tarefa_id, usuario_id, nome, importante, "
                    "urgente) values (?,?,?,1,0)", (cur.lastrowid, uid, unome))
        con.commit()
        con.close()
        st["tarefa_responsavel"] = hoje
        print(f"      tarefa #{cur.lastrowid} criada para {unome}")
        return True
    except Exception as e:
        print(f"      (tarefa da responsavel falhou: {str(e)[:120]})")
        return False


# ---- Drive ------------------------------------------------------------------

_TK = {"access": None, "exp": 0}


def _gtoken():
    if _TK["access"] and time.time() < _TK["exp"] - 60:
        return _TK["access"]
    t = json.load(open(TOKEN_GOOGLE, encoding="utf-8"))
    r = requests.post(t.get("token_uri") or "https://oauth2.googleapis.com/token",
                      data={"client_id": t["client_id"], "client_secret": t["client_secret"],
                            "refresh_token": t["refresh_token"], "grant_type": "refresh_token"},
                      timeout=20)
    r.raise_for_status()
    _TK["access"] = r.json()["access_token"]
    _TK["exp"] = time.time() + int(r.json().get("expires_in", 3600))
    return _TK["access"]


def _H():
    return {"Authorization": "Bearer " + _gtoken()}


_DRIVE_Q = {"supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}


def _pasta_do_card(cid):
    """drive_pasta_id gravado no card pelo intake (vazio se nao houver)."""
    if not cid:
        return ""
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=15)
        r = con.execute("select coalesce(drive_pasta_id,'') from wa_conversas where id=?",
                        (cid,)).fetchone()
        con.close()
        return (r[0] if r else "") or ""
    except Exception:
        return ""


def pastas_cliente_completo(nome, cid=None):
    """(raiz, pasta_docs_id, pasta_atos_id) do cliente.

    A raiz vem do card (drive_pasta_id, gravado pelo intake) quando `cid` e dado; senao e a
    subpasta com o nome do cliente dentro de GOOGLE_PASTA_RECLAMANTE. Sem as subpastas
    DOCUMENTOS DO CLIENTE / ATOS INTERNOS, devolve a propria raiz no lugar delas.
    Sem pasta-mae configurada e sem pasta no card: (None, None, None), sem chamar o Drive.
    """
    raiz = _pasta_do_card(cid)
    if not raiz:
        nome = (nome or "").strip()
        if not PASTA_CLIENTES or not nome:
            return None, None, None
        primeiro = nome.split()[0].replace("'", "\\'")
        q = (f"'{PASTA_CLIENTES}' in parents and mimeType='application/vnd.google-apps.folder' "
             f"and trashed=false and name contains '{primeiro}'")
        fs = requests.get("https://www.googleapis.com/drive/v3/files", headers=_H(),
                          params=dict(_DRIVE_Q, q=q, fields="files(id,name)"),
                          timeout=30).json().get("files", [])
        alvo = next((f for f in fs if _sa(f["name"]).strip() == _sa(nome).strip()),
                    fs[0] if fs else None)
        if not alvo:
            return None, None, None
        raiz = alvo["id"]
    out = {}
    for sub in (SUBPASTA_DOCS, SUBPASTA_ATOS):
        q2 = (f"'{raiz}' in parents and name='{sub}' "
              f"and mimeType='application/vnd.google-apps.folder' and trashed=false")
        r = requests.get("https://www.googleapis.com/drive/v3/files", headers=_H(),
                         params=dict(_DRIVE_Q, q=q2, fields="files(id)"),
                         timeout=30).json().get("files", [])
        out[sub] = r[0]["id"] if r else raiz
    return raiz, out[SUBPASTA_DOCS], out[SUBPASTA_ATOS]


def pastas_cliente(nome, cid=None):
    """(pasta_docs_id, pasta_atos_id) do cliente."""
    _, docs, atos = pastas_cliente_completo(nome, cid)
    return docs, atos


def upload_drive(pasta_id, nome, conteudo, mime):
    if SIMULAR:
        print(f"      (ESC_SIMULAR: '{nome}' nao subiu para o Drive)")
        return None
    meta = json.dumps({"name": nome, "parents": [pasta_id]})
    b = "xxB"
    body = (f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n"
            f"--{b}\r\nContent-Type: {mime}\r\n\r\n").encode() + conteudo + f"\r\n--{b}--".encode()
    r = requests.post("https://www.googleapis.com/upload/drive/v3/files",
                      params={"uploadType": "multipart", "fields": "id", "supportsAllDrives": "true"},
                      headers={**_H(), "Content-Type": f"multipart/related; boundary={b}"},
                      data=body, timeout=180)
    return r.json().get("id") if r.status_code < 300 else None


def update_drive(file_id, conteudo, mime):
    if SIMULAR:
        print("      (ESC_SIMULAR: arquivo do Drive nao atualizado)")
        return False
    r = requests.patch(f"https://www.googleapis.com/upload/drive/v3/files/{file_id}",
                       params={"uploadType": "media", "supportsAllDrives": "true"},
                       headers={**_H(), "Content-Type": mime}, data=conteudo, timeout=180)
    return r.status_code < 300


# ---- classificacao ----------------------------------------------------------

INSTRUCAO_CLASSIFICACAO = (
    "Classifique o documento enviado pelo cliente de um escritorio de advocacia (familia e "
    "sucessoes, imobiliario/usucapiao, civel/consumidor, trabalhista, previdenciario). Responda "
    "APENAS JSON {\"tipo\": \"...\"} com um destes: " + ", ".join(TIPOS) + ". "
    "rg/cnh/cpf = documento pessoal; comprovante_residencia = comprovante de endereco em nome "
    "do cliente; conta_consumo = conta de luz/agua/gas (inclusive antiga, prova de posse); "
    "matricula = certidao de matricula/transcricao do Registro de Imoveis; escritura = escritura "
    "publica; contrato_compra_venda = compromisso, contrato de gaveta, cessao de direitos ou "
    "recibo de compra de imovel; planta = planta/memorial descritivo/ART/RRT; carta_inss = "
    "carta, comunicacao de decisao ou processo administrativo do INSS; cnis = extrato "
    "previdenciario; laudo_medico = laudo, exame, atestado, receita ou CAT; documento_processual "
    "= peca, decisao, citacao, intimacao ou sentenca de processo judicial; extrato_bancario = "
    "extrato de conta corrente/poupanca; comprovante_pagamento = comprovante de Pix, "
    "transferencia, deposito, boleto pago ou recibo; print_whatsapp = captura de tela de "
    "conversa; foto = fotografia que nao e documento; outro = o que nao se encaixa.")


def classificar(conteudo, ctype):
    """Pelo Claude Code da VPS (assinatura), nao pela API. None = visao indisponivel."""
    if (ctype or "").startswith("video/"):
        return "video"
    if (ctype or "").startswith("audio/"):
        return "audio"
    import claude_vps
    return claude_vps.classificar_arquivo(conteudo, ctype, instrucao=INSTRUCAO_CLASSIFICACAO,
                                          validos=TIPOS)


# ---- CRM / conversa ---------------------------------------------------------

def _etapa_do_card(cid):
    """Etapa do card no quadro Producao (None se estiver em outro quadro)."""
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=15)
        r = con.execute("select pipeline_id, etapa from wa_conversas where id=?", (cid,)).fetchone()
        con.close()
    except Exception:
        return None
    return r[1] if r and r[0] == PIPELINE_PRODUCAO else None


def conversa_por_tel(tel):
    """Id do card pelos ULTIMOS 8 digitos (o WhatsApp varia o nono digito e o DDI)."""
    alvo = _tel8(tel)
    if not alvo:
        return None
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=15)
    con.execute("pragma busy_timeout=8000")
    achado = None
    for r in con.execute("select id, contato_telefone from wa_conversas order by atualizado_em desc"):
        if _tel8(r[1]) == alvo:
            achado = r[0]
            break
    con.close()
    return achado


def midias_da_conversa(cid, desde=0):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=15)
    con.execute("pragma busy_timeout=8000")
    rows = con.execute(
        "select id, midia_url from wa_mensagens where conversa_id=? and id>? "
        "and origem='contato' and tipo in ('imagem','doc','video','audio') and midia_url != '' "
        "order by id", (cid, desde)).fetchall()
    con.close()
    return rows


def email_nos_textos(cid):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=15)
    rows = con.execute("select conteudo from wa_mensagens where conversa_id=? and "
                       "origem='contato' and tipo='texto'", (cid,)).fetchall()
    con.close()
    for (t,) in rows:
        m = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", t or "")
        if m:
            return m.group(0)
    return None


def baixar_midia(cid, mid, url):
    """Baixa a midia. Caminho /media/... e lido do disco (ESC_MEDIA_DIR); URL expirada cai no
    cache local <ESC_MEDIA_DIR>/contratacao_<conversa>/<msg>.<ext>."""
    u = str(url or "")
    if u.startswith("/media/"):
        caminho = os.path.join(MEDIA_BASE, u[len("/media/"):])
        if os.path.isfile(caminho):
            ext = os.path.splitext(caminho)[1].lower()
            return open(caminho, "rb").read(), MIME_POR_EXT.get(ext, "application/octet-stream")
    elif u.startswith(("http://", "https://")):
        try:
            r = requests.get(u, timeout=60)
            r.raise_for_status()
            ctype = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
            return r.content, ctype
        except Exception:
            pass
    pasta = os.path.join(MEDIA_BASE, f"contratacao_{cid}")
    if os.path.isdir(pasta):
        for f in os.listdir(pasta):
            base, ext = os.path.splitext(f)
            if base == str(mid) and ext.lower() in MIME_POR_EXT:
                return open(os.path.join(pasta, f), "rb").read(), MIME_POR_EXT[ext.lower()]
    return None, None


def mover_para_producao(cid, executar, etapa=None, quem="auto:varredura-provas",
                        origem="script:varredura_provas"):
    """Leva o card para Producao > `etapa` (padrao Producao da Inicial), com trilha em
    wa_board_hist. Respeita a trava do quadro (board_fixado): so avanco da esteira passa.
    Nunca puxa de volta card que ja esta adiante (Revisao, Distribuicao, Distribuida)."""
    etapa = etapa or ETAPA_PRODUCAO
    if SIMULAR:
        executar = False
    con = sqlite3.connect(DB, timeout=15)
    con.execute("pragma busy_timeout=8000")
    r = con.execute("select pipeline_id, etapa, coalesce(board_fixado,0), "
                    "coalesce(board_fixado_por,'') from wa_conversas where id=?",
                    (cid,)).fetchone()
    if not r:
        con.close()
        return
    de_pid, de_etapa, fixado, fixado_por = r
    if de_pid == PIPELINE_PRODUCAO and str(de_etapa or "") in ETAPAS_ADIANTE:
        print(f"    [{cid}] ja esta adiante ({de_etapa}): a varredura nao traz de volta")
        con.close()
        return
    if de_pid == PIPELINE_PRODUCAO and str(de_etapa or "") == etapa:
        con.close()
        return
    permitido = (de_pid == PIPELINE_PRODUCAO) or (not fixado) or (
        de_pid in ESTEIRA_IDS and PIPELINE_PRODUCAO in ESTEIRA_IDS
        and ESTEIRA_IDS.index(PIPELINE_PRODUCAO) > ESTEIRA_IDS.index(de_pid))
    agora = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    if not permitido:
        if executar:
            con.execute("insert into wa_board_hist(conversa_id,de_pipeline,de_etapa,"
                        "para_pipeline,para_etapa,quem,origem,bloqueado,criado_em) "
                        "values(?,?,?,?,?,?,?,1,?)",
                        (cid, de_pid, de_etapa, PIPELINE_PRODUCAO, etapa, quem, origem, agora))
            con.commit()
        con.close()
        print(f"    trava do quadro: card {cid} fica em {de_pid} (fixado por {fixado_por or 'humano'})")
        return
    if not executar:
        con.close()
        print(f"    (simulacao: moveria conversa {cid} para Producao > {etapa})")
        return
    con.execute("update wa_conversas set pipeline_id=?, etapa=?, atualizado_em=? where id=?",
                (PIPELINE_PRODUCAO, etapa, agora, cid))
    con.execute("insert into wa_board_hist(conversa_id,de_pipeline,de_etapa,"
                "para_pipeline,para_etapa,quem,origem,bloqueado,criado_em) "
                "values(?,?,?,?,?,?,?,0,?)",
                (cid, de_pid, de_etapa, PIPELINE_PRODUCAO, etapa, quem, origem, agora))
    con.commit()
    con.close()
    print(f"    card movido: Producao > {etapa}")


# ---- sumario de documentos (DOCX timbrado, vivo) ----------------------------

def gerar_sumario_docx(nome, st, faltam):
    from docx import Document
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    doc = Document(TIMBRADO) if os.path.exists(TIMBRADO) else Document()
    for el in list(doc.element.body):
        if not el.tag.endswith("sectPr"):
            doc.element.body.remove(el)

    def par(texto, negrito=False, tam=11, centro=False, antes=0, vermelho=False):
        p = doc.add_paragraph()
        r = p.add_run(texto)
        r.bold = negrito
        r.font.size = Pt(tam)
        if vermelho:
            r.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
        f = p.paragraph_format
        f.alignment = WD_ALIGN_PARAGRAPH.CENTER if centro else WD_ALIGN_PARAGRAPH.JUSTIFY
        f.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        if antes:
            f.space_before = Pt(antes)

    quando = (datetime.now(TZ) if TZ else datetime.now()).strftime("%d/%m/%Y %H:%M")
    par("SUMÁRIO DE DOCUMENTOS DO CLIENTE", negrito=True, tam=13, centro=True)
    par((nome or "").upper(), negrito=True, centro=True)
    par(f"Atualizado automaticamente pela varredura de documentos em {quando}. Arquivos na pasta "
        f"{SUBPASTA_DOCS}, organizados por tipo.", tam=10, centro=True)

    par("1. DOCUMENTOS RECEBIDOS E CLASSIFICADOS", negrito=True, antes=12)
    t = doc.add_table(rows=1, cols=3)
    borders = OxmlElement("w:tblBorders")
    for lado in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{lado}")
        el.set(qn("w:val"), "single"); el.set(qn("w:sz"), "4"); el.set(qn("w:color"), "999999")
        borders.append(el)
    t._tbl.tblPr.append(borders)
    cab = t.rows[0].cells
    for i, x in enumerate(["Tipo de documento", "Qtde", "Arquivos"]):
        cab[i].text = x
        for pr in cab[i].paragraphs:
            for r in pr.runs:
                r.bold = True; r.font.size = Pt(9.5)
    arquivos_por_tipo = {}
    for arq, tipo in st.get("arquivos", []):
        arquivos_por_tipo.setdefault(tipo, []).append(arq)
    for tipo in list(TIPOS) + sorted(set(arquivos_por_tipo) - set(TIPOS)):
        arqs = arquivos_por_tipo.get(tipo)
        if not arqs:
            continue
        cel = t.add_row().cells
        cel[0].text = ROTULO.get(tipo, tipo)
        cel[1].text = str(len(arqs))
        cel[2].text = ", ".join(arqs)
        for j, c in enumerate(cel):
            for pr in c.paragraphs:
                for r in pr.runs:
                    r.font.size = Pt(9)
                    if j == 0:
                        r.bold = True
    if st.get("email"):
        cel = t.add_row().cells
        cel[0].text = "E-mail informado"; cel[1].text = "1"; cel[2].text = st["email"]

    par("2. PENDÊNCIAS (a cobrança automática pede apenas isto)", negrito=True, antes=12)
    if faltam:
        for item in faltam:
            par("- " + item_bonito(item), vermelho=True)
    else:
        par("Nenhuma: documentos do caso completos. Caso movido para a produção.")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def publicar_sumario(nome, atos_id, st, faltam, executar):
    if not executar or SIMULAR:
        print("    (simulacao: sumario de documentos nao gerado)")
        return
    try:
        corpo = gerar_sumario_docx(nome, st, faltam)
    except Exception as e:
        print(f"    (sumario falhou: {str(e)[:150]})")
        return
    MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    primeiro = (nome or "CLIENTE").split()[0].upper()
    if st.get("sumario_docx_id"):
        ok = update_drive(st["sumario_docx_id"], corpo, MIME)
        print(f"    sumario de documentos ATUALIZADO ({'ok' if ok else 'FALHOU'})")
    else:
        st["sumario_docx_id"] = upload_drive(
            atos_id, f"SUMARIO_DOCUMENTOS_{primeiro}_TIMBRADO.docx", corpo, MIME)
        print(f"    sumario de documentos CRIADO em {SUBPASTA_ATOS}")


# ---- nucleo -----------------------------------------------------------------

def rodar(executar=False):
    if SIMULAR and executar:
        print("ESC_SIMULAR=1: rodando em simulacao apesar de --executar.")
        executar = False
    print(f"=== VARREDURA DE DOCUMENTOS | {_agora()[:16]} | "
          + ("EXECUTAR" if executar else "SIMULACAO") + " ===")
    import organizador_drive as org
    _FALEI_NESTA_RODADA.clear()
    fila = _json(FILA_DOCS, {"clientes": {}})
    est = _json(STATE, {"clientes": {}})
    registro = org.Registro(REGISTRO)
    drive = org.Drive(_gtoken)
    mudou_fila = False
    for nome, c in (fila.get("clientes") or {}).items():
        encerrado = bool(c.get("encerrado"))
        st = est["clientes"].setdefault(nome, {
            "conversa": None, "tipos": {}, "arquivos": [], "email": None,
            "sumario_docx_id": None})
        cid = st.get("conversa") or conversa_por_tel(c.get("telefone"))
        if not cid:
            print(f"  [{nome}] conversa nao encontrada pelo telefone {c.get('telefone')}.")
            continue
        st["conversa"] = cid
        novas = [(m, u) for m, u in midias_da_conversa(cid) if not registro.ja_tratada(cid, m)]
        # ENCERRAR A COBRANCA NAO PARA A CAPTURA: o cliente continua mandando documento depois
        # que a cobranca fecha; so pula quem, alem de encerrado, nao tem nada novo.
        if encerrado and not novas:
            if st.get("aceite_pendente"):
                entregar_aceite_pendente(nome, c, st, cid, executar)
            continue
        if SIMULAR:
            # ensaio: nem Drive, nem download, nem visao. Decide com o que o registro ja tem.
            docs_id = atos_id = "(simulacao)"
        else:
            try:
                raiz, docs_id, atos_id = pastas_cliente_completo(nome, cid)
            except Exception as e:
                print(f"  [{nome}] Drive indisponivel ({str(e)[:90]}).")
                continue
        if not docs_id:
            print(f"  [{nome}] pasta do cliente nao encontrada (card sem drive_pasta_id e "
                  f"GOOGLE_PASTA_RECLAMANTE {'vazio' if not PASTA_CLIENTES else 'sem a pasta dele'}).")
            continue
        print(f"  [{nome}] conversa {cid} | midias novas: {len(novas)}"
              + (" (cobranca ja encerrada; captando mesmo assim)" if encerrado else ""))
        houve_mudanca = bool(novas) or not st.get("sumario_docx_id")
        if SIMULAR:
            if novas:
                print(f"    (ESC_SIMULAR: {len(novas)} midia(s) nova(s) nao baixada(s) nem classificada(s))")
            res = {"arquivadas": 0, "puladas": 0, "parou": False, "tipos": {}}
        else:
            try:
                res = org.arquivar(drive, registro, cid, nome, docs_id, novas,
                                   lambda m, u, _c=cid: baixar_midia(_c, m, u), classificar,
                                   executar=executar, log=print)
            except Exception as e:
                # erro do Drive/rede num cliente (ex.: raise_for_status do garantir_subpasta) derrubava a
                # rodada inteira: ninguem depois dele era tratado e o estado/registro nao eram gravados, e
                # na rodada seguinte o aceite e o aviso "documentos completos" saiam de novo
                print(f"  [{nome}] arquivamento falhou ({str(e)[:120]}); sigo com os outros clientes.")
                continue
        chegaram_agora = [t for t, n in res["tipos"].items() for _ in range(n)]
        tipos = {k: v for k, v in registro.tipos(cid).items() if k and k != "indisponivel"}
        if not executar:       # na simulacao o registro nao e marcado: soma o que a rodada viu
            for t, n in res["tipos"].items():
                tipos[t] = tipos.get(t, 0) + n
        st["tipos"] = tipos
        st["arquivos"] = [[m.get("arquivo"), m.get("tipo")]
                          for m in (registro.dados["conversas"].get(str(cid), {})
                                    .get("midias", {}).values())
                          if m.get("arquivo") and m.get("tipo") != "indisponivel"]
        if not st.get("email"):
            st["email"] = email_nos_textos(cid)
            if st["email"]:
                print(f"    e-mail detectado nos textos: {st['email']}")
                houve_mudanca = True
        # PODA ANTES DE DECIDIR: o que o cliente disse que nao tem sai da lista com a MESMA
        # funcao da cobranca (nada de segunda regra), e o card anda na mesma rodada.
        try:
            import cobranca_documentos as _cdoc
            _antes = list(c.get("checklist") or [])
            _cdoc._podar_pelo_que_o_cliente_disse(nome, c)
            _tirados = [i for i in _antes if i not in (c.get("checklist") or [])]
            if _tirados:
                mudou_fila = True
                print("    poda pelo que o cliente disse: " + "; ".join(_tirados))
                if executar:
                    _zapi(TEL_AVISO_TIME,
                          f"{nome}: a varredura tirou da cobranca o que o cliente disse que nao "
                          f"tem: {'; '.join(_tirados)}. Se precisar de prova substituta, "
                          "combinar com ele pessoalmente.")
        except Exception as _e:
            print(f"    (poda pelo que o cliente disse indisponivel: {str(_e)[:90]})")
        faltam, nao_verificaveis = [], []
        for item in (c.get("checklist") or []):
            verificavel, satisfeito = _satisfaz(item, tipos, st.get("email"))
            if not satisfeito:
                faltam.append(item)
                if not verificavel:
                    nao_verificaveis.append(item)
        if faltam != (c.get("checklist") or []):
            print("    checklist: %d -> %d itens pendentes"
                  % (len(c.get("checklist") or []), len(faltam)))
            c["checklist"] = faltam
            mudou_fila = True
            houve_mudanca = True
        # PORTAO DA PRODUCAO: o card anda quando o checklist DO PROPRIO CLIENTE zera. Nao seguram
        # o card: testemunha, extrato bancario (nao se pede ao cliente) e item complementar/opcional.
        testemunhas = [i for i in faltam if RX_TESTEMUNHA.search(_sa(i))]
        so_da_responsavel = [i for i in faltam if not RX_TESTEMUNHA.search(_sa(i)) and (
            RX_SO_RESPONSAVEL.search(i) or RX_COMPLEMENTAR.search(_sa(i)))]
        faltam_docs = [i for i in faltam if i not in testemunhas and i not in so_da_responsavel]
        if isinstance(c.get("checklist"), list):
            caso_ok, criterio = (not faltam_docs), "documentos do checklist completos"
        else:
            caso_ok, criterio = (not essenciais_que_faltam(st)), "documentos basicos completos"
        if c.get("testemunhas_pendentes", []) != testemunhas:
            c["testemunhas_pendentes"] = testemunhas
            mudou_fila = True
        if houve_mudanca or caso_ok:
            publicar_sumario(nome, atos_id, st, faltam, executar)
        # Pendencia que a visao NAO confere sozinha (informacao, item fora do mapa): avisa a
        # equipe quando a lista pendente muda, para o card nao ficar preso em silencio.
        nv_docs = [i for i in faltam_docs if i in nao_verificaveis]
        if (not caso_ok and faltam_docs and faltam_docs == nv_docs
                and c.get("aviso_manual_itens") != faltam_docs
                and _etapa_do_card(cid) == ETAPA_AGUARDANDO and executar):
            c["aviso_manual"] = True
            c["aviso_manual_itens"] = list(faltam_docs)
            mudou_fila = True
            _zapi(TEL_AVISO_TIME,
                  f"{nome}: todos os documentos que a leitura automatica confere ja chegaram; "
                  f"restam itens de conferencia humana: {'; '.join(faltam_docs)}. Se estiver tudo "
                  f"certo, mova o card para Producao > {ETAPA_PRODUCAO} que a esteira segue de la.")
        fechou_agora = False
        if caso_ok and (not c.get("encerrado") or _etapa_do_card(cid) == ETAPA_AGUARDANDO):
            print(f"  [{nome}] DOCUMENTOS DO CASO COMPLETOS ({criterio}).")
            fechou_agora = True
            c["encerrado"] = True
            mudou_fila = True
            mover_para_producao(cid, executar)
            if executar:
                pend = ("; testemunha ainda nao indicada, vai anotada na tarefa: "
                        + "; ".join(testemunhas)) if testemunhas else ""
                _zapi(TEL_AVISO_TIME,
                      f"{nome}: documentos do caso COMPLETOS ({criterio}) e arquivados na pasta "
                      f"(sumario atualizado em {SUBPASTA_ATOS}). Cobranca encerrada; card movido "
                      f"para Producao > {ETAPA_PRODUCAO}{pend}.")
        avisar_cliente_recebido(nome, c, st, cid, chegaram_agora, faltam, fechou_agora, executar)
        if fechou_agora:
            pend = so_da_responsavel + testemunhas
            if c.get("checklist") is None:
                pend += essenciais_que_faltam(st)
            tarefa_para_responsavel(cid, nome, pend, st, executar)
    if executar:
        registro.salvar()
        _salvar(STATE, est)
        if mudou_fila:
            _salvar(FILA_DOCS, fila)
    else:
        print("  (simulacao: estado, registro e fila NAO gravados)")
    print("=== fim ===")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--executar", action="store_true")
    rodar(ap.parse_args().executar)
