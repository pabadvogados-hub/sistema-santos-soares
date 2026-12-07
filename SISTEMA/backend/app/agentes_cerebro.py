# -*- coding: utf-8 -*-
"""A ficha de cada assistente que pensa pelo cérebro próprio (camada S): um assistente por pessoa, cada um com a sua
memória, a sua sessão, a sua chave de rota, a sua caixa de e-mail e as suas pastas do Drive.

Fonte única: nenhum módulo escreve o uid ou o nome da pessoa no código; todos perguntam à ficha. Uid sem ficha fica fora
de tudo (segue no motor de hoje, sem anexo, sem e-mail, sem Drive, sem mídia do chat e sem ZapSign).

Quem tem ficha:
- a advogada titular (juridico/equipe.json, papel 'titular'; LUA_UID no .env troca o id), com os valores LUA_* do .env;
- quem estiver em CEREBRO_FICHAS_ARQUIVO (JSON opcional, para quando a equipe crescer). Formato:
    {"7": {"agente": "Aurora", "pessoa": "Fulana de Tal", "conta": "fulana@...", "porta": 8645,
           "drive_raizes": ["<id da pasta>"], "ve_processual": false,
           "ferramentas_fora": ["ler_log_vigia"], "ferramentas_permitidas": ["minhas_tarefas", "..."]}}
  O que faltar ganha o padrão (sessão, interruptor, chaves CEREBRO_<uid>_*, memória e sigilo em /opt/escritorio).

Variáveis do .env (todas opcionais):
  LUA_UID, LUA_AGENTE_NOME (padrão "Assistente"), LUA_PESSOA_NOME, LUA_PESSOA_CURTO, LUA_EMAIL_REMETENTE ou
  CAIXA_PECAS_EMAIL (a conta do e-mail), LUA_GMAIL_TOKEN, LUA_SESSAO, LUA_CEREBRO_ARQUIVO, LUA_HERMES_URL,
  LUA_MEMORIA_ARQUIVO, LUA_SIGILO_ARQUIVO, LUA_DRIVE_RAIZES, LUA_DRIVE_BLOQUEADOS, LUA_MOSTRA_PROCESSUAL (padrão 1),
  CEREBRO_FICHAS_ARQUIVO.
"""
import copy
import json
import os
import re

try:                                    # como pacote (app.agentes_cerebro)
    from .juridico import equipe as _EQ
    from .juridico.contatos import CFG as _CFG
except ImportError:                     # como script (o MCP sobe com a pasta app no sys.path)
    from juridico import equipe as _EQ
    from juridico.contatos import CFG as _CFG

PASTA_BASE = "/opt/escritorio"


def _cfg(nome, padrao=""):
    try:
        return _CFG.valor(nome, padrao) or padrao
    except Exception:
        return (os.environ.get(nome) or padrao).strip()


def _lista(nome):
    return tuple(x.strip() for x in _cfg(nome).split(",") if x.strip())


def _inteiro(valor, padrao):
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return padrao


def _nome_curto(nome):
    """'Dra. Fulana de Tal' -> 'Fulana'."""
    partes = re.sub(r"^\s*(?:dr\(?a?\)?\.?|dra\.?|doutora|doutor)\s+", "", str(nome or ""), flags=re.I).split()
    return partes[0] if partes else "responsável"


def _porta(url, padrao):
    achado = re.search(r":(\d{2,5})(?:/|$)", str(url or ""))
    return int(achado.group(1)) if achado else padrao


_TITULAR = _EQ.pessoa_do_papel("titular") or {}
LUA_UID = _inteiro(_cfg("LUA_UID"), _inteiro(_TITULAR.get("id"), 1))
_PESSOA = _cfg("LUA_PESSOA_NOME") or _TITULAR.get("nome") or "Advogada titular"

FICHAS = {
    LUA_UID: {
        "agente": _cfg("LUA_AGENTE_NOME") or "Assistente", "pessoa": _PESSOA,
        "nome_curto": _cfg("LUA_PESSOA_CURTO") or _nome_curto(_PESSOA),
        "conta": _cfg("LUA_EMAIL_REMETENTE") or _cfg("CAIXA_PECAS_EMAIL"),
        "gmail_token": _cfg("LUA_GMAIL_TOKEN") or PASTA_BASE + "/config/token_gmail_caixa_pecas.json",
        "sessao": _cfg("LUA_SESSAO") or "lua", "porta": _porta(_cfg("LUA_HERMES_URL"), 8644),
        "interruptor": _cfg("LUA_CEREBRO_ARQUIVO") or PASTA_BASE + "/config/lua_cerebro",
        "chave_rota": "LUA_HERMES_CHAVE", "chave_api": "LUA_HERMES_API_KEY", "url_env": "LUA_HERMES_URL",
        "memoria": _cfg("LUA_MEMORIA_ARQUIVO") or "/opt/hermes/home/profiles/lua/memories/MEMORY.md",
        "sigilo": _cfg("LUA_SIGILO_ARQUIVO") or PASTA_BASE + "/dados/lua_sigilo_dia.txt",
        "drive_raizes": _lista("LUA_DRIVE_RAIZES"), "drive_bloqueados": _lista("LUA_DRIVE_BLOQUEADOS"),
        "ve_processual": True,      # o assistente da titular vê o processual para conferir
        # a titular é a advogada: vê o prazo processual ao lado do fatal interno (camada V). 0 no .env esconde.
        "mostra_processual": _cfg("LUA_MOSTRA_PROCESSUAL", "1") != "0",
        "ferramentas_fora": (),
        "skills_fora": (),
    },
}

_CAMPOS_LISTA = ("drive_raizes", "drive_bloqueados", "ferramentas_fora", "skills_fora", "ferramentas_extra",
                 "ferramentas_permitidas")


def _carregar_extras():
    """Fichas a mais, de CEREBRO_FICHAS_ARQUIVO. Erro no arquivo não derruba o sistema: só a titular fica."""
    arquivo = _cfg("CEREBRO_FICHAS_ARQUIVO")
    if not arquivo:
        return
    try:
        with open(arquivo, encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError) as e:
        print("[agentes_cerebro] não li %s (%s): só a ficha da titular vale" % (arquivo, e), flush=True)
        return
    for chave, extra in (dados or {}).items():
        uid = _inteiro(chave, None)
        if uid is None or uid in FICHAS or not isinstance(extra, dict):
            continue
        agente = str(extra.get("agente") or "Assistente")
        pessoa = str(extra.get("pessoa") or "")
        base = re.sub(r"[^a-z0-9]+", "-", agente.lower()).strip("-") or "assistente"
        ficha = {
            "agente": agente, "pessoa": pessoa, "nome_curto": extra.get("nome_curto") or _nome_curto(pessoa),
            "conta": str(extra.get("conta") or ""),
            "gmail_token": extra.get("gmail_token") or "%s/config/token_gmail_cerebro_%d.json" % (PASTA_BASE, uid),
            "sessao": extra.get("sessao") or "%s-%d" % (base, uid), "porta": _inteiro(extra.get("porta"), 8644 + uid),
            "interruptor": extra.get("interruptor") or "%s/config/cerebro_%d" % (PASTA_BASE, uid),
            "chave_rota": "CEREBRO_%d_CHAVE_ROTA" % uid, "chave_api": "CEREBRO_%d_API_KEY" % uid,
            "url_env": "CEREBRO_%d_URL" % uid,
            "memoria": extra.get("memoria") or "%s/dados/cerebro_%d/MEMORY.md" % (PASTA_BASE, uid),
            "sigilo": extra.get("sigilo") or "%s/dados/cerebro_%d_sigilo_dia.txt" % (PASTA_BASE, uid),
            "ve_processual": bool(extra.get("ve_processual", False)),
            "mostra_processual": bool(extra.get("mostra_processual", False)),
        }
        for campo in _CAMPOS_LISTA:
            if campo in extra or campo in ("drive_raizes", "drive_bloqueados", "ferramentas_fora", "skills_fora"):
                ficha[campo] = tuple(str(x) for x in (extra.get(campo) or ()))
        FICHAS[uid] = ficha


_carregar_extras()


def _universo():
    """Todo nome de ferramenta que o sistema monta hoje, das três fontes: a lista da rota (routers/agentes.FERRAMENTAS),
    as do motor por área (agentes_fluxos.FERRAMENTAS, FERRAMENTAS_TOTAL) e as das fichas (FERRAMENTAS_LUA,
    FERRAMENTAS_FICHA). Import tardio: só roda com o sistema carregado."""
    from . import agentes_fluxos as AF
    from .routers import agentes as RA
    listas = [RA.FERRAMENTAS, AF.FERRAMENTAS_TOTAL, AF.FERRAMENTAS_LUA, getattr(AF, "FERRAMENTAS_FICHA", [])]
    listas += list(AF.FERRAMENTAS.values())
    return {f["name"] for lista in listas for f in lista if isinstance(f, dict) and f.get("name")}


class _SoAsPermitidas(list):
    """Lista de fora quando o universo não pôde ser lido: percorrida, é a lista explícita (a rota faz set dela);
    perguntada ("nome in fora"), barra TUDO o que não está na lista do que pode. Falha fechada."""

    def __init__(self, explicita, permitidas):
        super().__init__(sorted(explicita))
        self._permitidas = frozenset(permitidas)

    def __contains__(self, nome):
        return nome not in self._permitidas or list.__contains__(self, nome)


def _fora_da_lista(f):
    """Lista do que fica de fora para quem tem a lista do que pode: tudo do universo que não está nela, somado à lista
    explícita. Se o universo não puder ser lido, a resposta barra tudo o que não está na lista do que pode."""
    explicita, permitidas = set(f["ferramentas_fora"]), set(f["ferramentas_permitidas"])
    try:
        universo = _universo()
        if not isinstance(universo, (set, frozenset, list, tuple)) or not universo:
            raise ValueError("universo vazio ou estranho: %r" % type(universo))
        universo = {n for n in universo if isinstance(n, str)}
    except Exception as e:
        print("[agentes_cerebro] não li o universo das ferramentas (%s): só a lista do que pode vale" % e, flush=True)
        return _SoAsPermitidas(explicita, permitidas)
    return sorted((universo - permitidas) | explicita)


def _uid_valido(uid):
    # bool é int em Python: True não pode virar o usuário 1, nem "5" o 5
    return type(uid) is int and uid in FICHAS


def ficha(uid):
    """Cópia da ficha (quem recebe não altera a fonte), ou None."""
    if not _uid_valido(uid):
        return None
    f = copy.deepcopy(FICHAS[uid])
    f["drive_raizes"] = list(f["drive_raizes"])
    f["drive_bloqueados"] = list(f["drive_bloqueados"])
    if "ferramentas_permitidas" in f:
        f["ferramentas_fora"] = _fora_da_lista(f)
        f["ferramentas_permitidas"] = list(f["ferramentas_permitidas"])
    else:
        f["ferramentas_fora"] = list(f["ferramentas_fora"])
    f["skills_fora"] = list(f["skills_fora"])
    if "ferramentas_extra" in f:
        f["ferramentas_extra"] = list(f["ferramentas_extra"])
    return f


def tem_cerebro(uid):
    return _uid_valido(uid)


def uids():
    return set(FICHAS)


def exigir(uid):
    """A ficha, ou erro: quem não tem ficha não passa daqui."""
    f = ficha(uid)
    if f is None:
        raise PermissionError("este usuário não tem assistente no cérebro novo")
    return f


def campo_da_chave_valido(nome):
    """True só para o nome exato de uma chave de rota de alguma ficha (o MCP não lê variável qualquer do .env)."""
    return isinstance(nome, str) and any(nome == f["chave_rota"] for f in FICHAS.values())


def pela_sessao(chave_de_sessao):
    """O uid dono de uma chave de sessão ("lua-3-20261113"), ou None."""
    texto = str(chave_de_sessao or "")
    for uid, f in FICHAS.items():
        if texto.startswith(f["sessao"] + "-"):
            return uid
    return None


def mostra_processual(uid):
    """A resposta à pessoa mostra o prazo processual? Só para quem tem a marca na ficha (a titular, por padrão)."""
    return _uid_valido(uid) and bool(FICHAS[uid].get("mostra_processual"))
