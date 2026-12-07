# -*- coding: utf-8 -*-
"""A Lua no Hermes: o Hermes pensa, o Sistema Santos & Soares age (fatia 1).

POR QUE
A Lua de hoje enxerga só as últimas 16 mensagens e esquece o que a responsável ensinou: "nunca no
ADVBOX" foi repetido três vezes. No Hermes ela ganha memória, skills e a alma da IVA. As mãos
continuam no Sistema Santos & Soares: toda ação passa pelo executar() de hoje, com as travas de hoje.

O QUE ESTE MÓDULO GUARDA
Funções puras ou com dependências injetadas, para testar sem banco, sem rede e sem Hermes
(tests/test_lua_hermes.py, T1 a T18). O routers/agentes.py só as chama.

AS TRÊS TRAVAS QUE NASCEM AQUI
1. Rota interna: só com a chave certa, vinda de dentro do servidor, e sempre como a responsável (uid 5),
   nunca com o uid que vier no corpo.
2. Operador técnico vindo do Hermes vira prévia e só roda com o "sim" da responsável. Ele é um terminal
   por procuração, e é por ali que passaria uma ordem escondida num PDF da reclamada.
3. Trava do processual (decisão D7 da gestão): a Lua vê o prazo processual para conferir, mas a
   responsável só vê o fatal interno do escritório (D-2 úteis).

Spec: LUA_HERMES/SPEC_lua_hermes.md, seções 8, 9, 10 e 12-A.
"""
import datetime as dt
import hmac
import http.client
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

from . import agentes_cerebro as AC     # camada S (13/11/2026): a ficha de cada assistente, fonte única

LUA_UID = AC.LUA_UID
AGENTE = "%s (Hermes)" % AC.FICHAS[LUA_UID]["agente"]
SESSAO = AC.FICHAS[LUA_UID]["sessao"]
PASTA_SIGILO = os.environ.get("LUA_SIGILO_PASTA", "")      # só para teste: troca a pasta das marcas de sigilo
TAMANHO_MINIMO_DA_CHAVE = 24

INTERRUPTOR = AC.FICHAS[LUA_UID]["interruptor"]      # LUA_CEREBRO_ARQUIVO no .env
MEMORIA = AC.FICHAS[LUA_UID]["memoria"]              # LUA_MEMORIA_ARQUIVO no .env
HERMES_URL = os.environ.get("LUA_HERMES_URL", "http://127.0.0.1:8644/v1/chat/completions")

# Endereços de dentro do servidor. O MCP da Lua chama a rota direto em 127.0.0.1:8000, sem passar
# pelo nginx; por isso uma chamada com cabeçalho de proxy é tratada como vinda de fora.
_DE_DENTRO = {"127.0.0.1"}
_CABECALHOS_DE_PROXY = ("x-forwarded-for", "x-real-ip", "forwarded")

# Chaves que o Hermes nunca escolhe: o "sim" é da responsável e quem age é sempre ela.
CHAVES_PROIBIDAS = ("confirmado", "forcar", "uid", "usuario_id")

# Ferramentas que, vindas do Hermes, sempre viram prévia. As que já têm prévia no motor de hoje
# (mensagem_cliente, responder_lead, mover_lead, advbox_*, sistema_api) seguem pelo executar().
SEMPRE_PREVIA = {"operador_tecnico", "dar_ciencia", "cancelar_compromisso", "enviar_email", "encaminhar_email"}
# Decisão D26 (08/11/2026): depois de ler texto de fora no turno, nenhuma ação interna roda sem prévia e sim.
ROTULOS_DA_PREVIA = {
    # licoes da conferencia (16/11/2026): depois de ler texto de fora, a licao so vai para a titular com o sim
    "propor_licao_conferencia": "Anotar a lição para a advogada titular aprovar",
    "escrever_peca": "Pedir esta peça à produção", "revisar_peca": "Mandar a peça para a revisão",
    "marcar_checklist": "Marcar no checklist da tarefa", "conferir_tarefa": "Responder a conferência da tarefa",
    "editar_card": "Alterar o card", "girar_documentos": "Girar os documentos", "criar_tarefa": "Criar a tarefa",
    "priorizar_tarefa": "Priorizar a tarefa", "reabrir_tarefa": "Reabrir a tarefa", "criar_compromisso": "Criar o compromisso",
    "mudar_compromisso": "Mudar o compromisso", "compromisso_cumprido": "Marcar o compromisso como cumprido",
    "anotar_lead": "Anotar no card do lead", "pegar_lead": "Pegar o lead", "criar_conteudo": "Criar o conteúdo",
    "refazer_conteudo": "Refazer o conteúdo", "mudar_conteudo": "Mudar o conteúdo",
}
# Decisão D11: concluir e remarcar têm volta e seguem diretos, salvo se o turno já leu conteúdo de fora, que pode
# trazer ordem escondida.
PREVIA_SE_LEU_DE_FORA = {"concluir_tarefa", "remarcar_tarefa"} | set(ROTULOS_DA_PREVIA)
# O texto destas é de terceiros: não alimenta a trava do processual, porque um documento não pode escolher as datas.
TEXTO_SEM_VARREDURA = {"ler_documento", "ler_chat", "ver_lead", "ler_autos", "buscar_jurisprudencia", "ler_drive", "buscar_internet", "ler_email", "ler_anexo", "ler_log_vigia", "buscar_por_nome", "ver_pagina_anexo",
                       "ver_assinaturas",      # camada P: o motivo da recusa no ZapSign é texto do cliente
                       "abrir_midia_chat"}     # camada Q: foto e documento que o cliente mandou no WhatsApp
# Estas trazem texto de fora, e o turno passa a pedir prévia. As intimações vêm do tribunal e seguem alimentando a trava.
LEITURA_DE_FORA = TEXTO_SEM_VARREDURA | {"intimacoes_pendentes", "leads_quentes", "sistema_api"}
TETO_PREVIA = 9000
ARQUIVO_SIGILO = AC.FICHAS[LUA_UID]["sigilo"]        # LUA_SIGILO_ARQUIVO no .env
MARCA_DE_ANEXO = "[Anexo "
AVISO_SEGREDO = "Processo em segredo de justiça: não leve nada destes autos para fora do escritório."      # a frase de lua_autos.py
# Depois que a conversa fecha (o Hermes passou do tempo limite), a prévia não chegaria à pessoa: nada disso roda.
_ESCRITA_POR_PREVIA_NA_FERRAMENTA = {"mensagem_cliente", "responder_lead", "mover_lead", "advbox_criar_tarefa", "advbox_andamento",
                                     "enviar_para_assinatura"}     # camada P (12/11/2026): ZapSign com prévia na ferramenta

# Um turno da Lua por vez: duas abas ou voz e texto juntos embaralhariam o que cada turno fez.
TRAVA_DO_TURNO = threading.Lock()
# Camada S: uma trava por pessoa. Duas pessoas com assistente conversam ao mesmo tempo, sem fila entre elas.
_TRAVAS_DO_TURNO = {LUA_UID: TRAVA_DO_TURNO}
_TRAVA_DAS_TRAVAS = threading.Lock()


def trava_do_turno(uid):
    AC.exigir(uid)
    with _TRAVA_DAS_TRAVAS:
        return _TRAVAS_DO_TURNO.setdefault(uid, threading.Lock())


class HermesIndisponivel(Exception):
    """O Hermes não respondeu (fora do ar, erro 5xx, chave recusada ou limite de uso)."""


# ----------------------------------------------------------------- interruptor (T1, T2)
def motor_da_lua(uid, arquivo_interruptor=INTERRUPTOR):
    """'hermes' só para a Lua com o interruptor ligado. Na dúvida, o motor de hoje."""
    if uid != LUA_UID:
        return "atual"
    try:
        with open(arquivo_interruptor, encoding="utf-8") as f:
            valor = f.read().strip().lower()
    except OSError:
        return "atual"
    return "hermes" if valor == "hermes" else "atual"


def motor_do_agente(uid, pasta=None):
    """Camada S: 'hermes' (o cérebro novo) só para quem tem ficha e com o interruptor DELE ligado. Na dúvida, o de hoje.
    pasta troca a pasta dos interruptores (testes); sem ela, a titular segue lendo o mesmo arquivo de antes (LUA_CEREBRO_ARQUIVO)."""
    f = AC.ficha(uid)
    if f is None:
        return "atual"
    if pasta:
        arquivo = os.path.join(str(pasta), os.path.basename(f["interruptor"]))
    else:
        arquivo = INTERRUPTOR if uid == LUA_UID else f["interruptor"]
    try:
        with open(arquivo, encoding="utf-8") as fh:
            valor = fh.read().strip().lower()
    except OSError:
        return "atual"
    return "hermes" if valor == "hermes" else "atual"


def destino_do_cerebro(uid, env):
    """{url, chave, sessao} do cérebro de quem tem ficha, lido do .env do backend (env é um dict), ou None.
    O assistente da titular sem URL no .env usa a de sempre. Outra ficha sem URL ou sem chave fica no motor de hoje, e
    nunca é mandada à porta ou à chave da titular (fiscal, achado 3)."""
    f = AC.ficha(uid)
    if f is None:
        return None
    env = env or {}
    url = str(env.get(f["url_env"]) or "").strip()
    chave = str(env.get(f["chave_api"]) or "").strip()
    if uid == LUA_UID:
        # como antes da camada S: sem chave, o assistente tenta, o cérebro recusa, a reserva responde e a administração é avisada
        return {"url": url or HERMES_URL, "chave": chave, "sessao": f["sessao"]}
    if not url or not chave:
        return None
    if uid != LUA_UID:
        lua = AC.ficha(LUA_UID)
        if (":%d/" % lua["porta"]) in url or url.endswith(":%d" % lua["porta"]):
            return None
        if chave == str(env.get(lua["chave_api"]) or "").strip():
            return None
    return {"url": url, "chave": chave, "sessao": f["sessao"]}


# ----------------------------------------------------------------- rota interna (T3, T4, T11)
def chave_ok(recebida, certa, ip, cabecalhos=None):
    """Chave certa, não vazia, vinda de 127.0.0.1 e sem ter passado por proxy."""
    if not recebida or not certa:
        return False
    if ip not in _DE_DENTRO:
        return False
    if cabecalhos and any(cabecalhos.get(h) for h in _CABECALHOS_DE_PROXY):
        return False
    return hmac.compare_digest(str(recebida).encode("utf-8"), str(certa).encode("utf-8"))


def uid_da_chave(recebida, chaves, ip, cabecalhos=None):
    """Camada S: quem age é quem a chave diz, nunca o corpo da chamada. chaves = {uid: chave do .env}.
    Recusa (None): chave curta, chave repetida em duas fichas (erro de colagem), uid sem ficha, de fora ou por proxy."""
    if not recebida or ip not in _DE_DENTRO:
        return None
    if cabecalhos and any(v for k, v in cabecalhos.items() if str(k).lower() in _CABECALHOS_DE_PROXY):
        return None
    validas = {uid: str(c) for uid, c in (chaves or {}).items()
               if AC.tem_cerebro(uid) and c and len(str(c)) >= TAMANHO_MINIMO_DA_CHAVE}
    if len(set(validas.values())) != len(validas):
        return None
    achado = None
    for uid, certa in validas.items():
        if hmac.compare_digest(str(recebida).encode("utf-8"), certa.encode("utf-8")):
            achado = uid
    return achado


def ctx_da_rota(corpo, uid=LUA_UID):
    """Contexto de quem age pela rota. O corpo da chamada não escolhe o uid: quem escolhe é a chave (uid_da_chave)."""
    f = AC.exigir(uid)
    agente = AGENTE if uid == LUA_UID else "%s (cérebro novo)" % f["agente"]
    return {"uid": uid, "agente": agente, "via_hermes": True, "acoes": []}


# ----------------------------------------------------------------- travas das ferramentas (T5 a T7, T18)
def _limpar(entrada):
    return {k: v for k, v in (entrada or {}).items() if k not in CHAVES_PROIBIDAS}


def _previa(nome, entrada, conta=None, uid=LUA_UID):
    """conta e uid: de quem age (camada S). A caixa do original e os anexos também são os dessa pessoa."""
    conta = conta or AC.exigir(uid)["conta"] or "(caixa da equipe)"
    if nome == "enviar_email":
        from . import lua_email as LE
        return ("E-mail para enviar\nDe: %s\nPara: %s\nAssunto: %s\nAnexos: %s\n\nTexto:\n%s"
                % (conta, entrada.get("para"), entrada.get("assunto"), LE.linha_dos_anexos(entrada.get("anexos"), uid=uid),
                   entrada.get("texto")))
    if nome == "encaminhar_email":
        from . import lua_email as LE
        return ("E-mail para encaminhar\nDe: %s\nPara: %s\nComentário: %s\nId do original: %s\n\nO original:\n%s"
                % (conta, entrada.get("para"), entrada.get("comentario") or "nenhum", entrada.get("email_id"),
                   LE.resumo_para_encaminhar(entrada.get("email_id"), uid=uid)))
    if nome == "operador_tecnico":
        return "O operador técnico vai fazer no servidor: %s" % str(entrada.get("pedido") or "")[:6000]
    if nome in ROTULOS_DA_PREVIA:
        linhas = ["%s: %s" % (k, v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str))
                  for k, v in entrada.items()]
        return "%s\n%s" % (ROTULOS_DA_PREVIA[nome], "\n".join(linhas))
    return "%s com %s" % (nome, json.dumps(entrada, ensure_ascii=False, default=str))


def _pede_previa(nome, entrada, leu_de_fora):
    if nome in SEMPRE_PREVIA:
        return True
    if nome == "remarcar_tarefa" and entrada.get("prazo_fatal"):
        return True
    if nome == "concluir_tarefa" and entrada.get("para_todos"):
        return True
    return bool(leu_de_fora) and nome in PREVIA_SE_LEU_DE_FORA


def rota_limpa(rota):
    """Rota sem disfarce. O filtro de rotas proibidas olha o texto cru; '..' e '%61' viram outra rota na hora do envio."""
    return not re.search(r"\.\.|%|\?|#|//|\\", str(rota or ""))


def _folhas(valor):
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for v in valor.values():
            yield from _folhas(v)
    elif isinstance(valor, (list, tuple)):
        for v in valor:
            yield from _folhas(v)


def previa_fiel(previa, args):
    """A responsável vê tudo o que vai rodar: o que a prévia cortou entra por extenso; o que não couber, não roda."""
    vista = _sem_espacos_extras(previa)
    if all(_sem_espacos_extras(f) in vista for f in _folhas(args)):
        return previa
    dados = json.dumps(args, ensure_ascii=False, default=str)
    if len(previa) + len(dados) > TETO_PREVIA:
        raise ValueError("essa ação é grande demais para caber numa prévia; divida em partes")
    return "%s\n\nDados completos: %s" % (previa, dados)


def executar_pela_rota(nome, entrada, executar, criar_pendente, ctx=None, leu_de_fora=False):
    """Executa uma ferramenta pedida pelo Hermes, como a responsável e com as travas de hoje.

    executar(ctx, nome, entrada) é o executar() oficial do routers/agentes.py.
    criar_pendente(ctx, nome, entrada, previa) grava a prévia e devolve o código dela.
    """
    ctx = ctx or ctx_da_rota({})
    f = AC.ficha(ctx.get("uid"))
    if f is None:
        raise ValueError("a rota só age como quem tem assistente no cérebro novo")
    entrada = _limpar(entrada)
    ctx["leu_de_fora"] = bool(leu_de_fora)      # mover_lead decide a prévia lá dentro, porque resolve a coluna antes
    if _pede_previa(nome, entrada, leu_de_fora):
        previa = _previa(nome, entrada, uid=ctx["uid"])
        codigo = criar_pendente(ctx, nome, entrada, previa)
        return {"pendente": codigo, "precisa_confirmar": True, "codigo": codigo, "previa": previa,
                "instrucao": "NÃO foi feito ainda. Mostre a prévia exatamente e pergunte se pode. Só chame "
                             "confirmar_acao com esse código depois que a %s disser que sim, numa próxima mensagem."
                             % f["nome_curto"]}
    return executar(ctx, nome, entrada)


# ----------------------------------------------------------------- trava do processual (T8 a T10)
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro")
PALAVRAS_DE_PRAZO = re.compile(r"prazo|fatal|venc|processual|protocol|[úu]ltimo dia|recorrer|limite|termin|encerr|at[ée](?=\s)",
                               re.I)
_DATA_DECLARADA_INTERNA = re.compile(r"intern[oa]|escrit[óo]rio|D-2", re.I)
_FALA_DO_PROCESSUAL = re.compile(r"process", re.I)
_DITA_COMO_PROCESSUAL = re.compile(r"processual|fatal(?!\s+intern)", re.I)
PALAVRAS_DE_EVENTO = re.compile(r"audi[eê]ncia|sess[aã]o|julgamento|per[ií]cia|reuni[aã]o", re.I)
DISTANCIA = 80
_DIA_DA_SEMANA = r"(?:(?:segunda|ter[çc]a|quarta|quinta|sexta)(?:[- ]feira)?|s[áa]bado|domingo)[,:]?\s+(?:dia\s+)?"
_FIM_DE_FRASE = re.compile(r"[!?\n]|\.(?=\s|$)")
_DIAS_POR_EXTENSO = {
    1: "primeiro|um", 2: "dois", 3: "três|tres", 4: "quatro", 5: "cinco", 6: "seis", 7: "sete", 8: "oito", 9: "nove",
    10: "dez", 11: "onze", 12: "doze", 13: "treze", 14: "quatorze|catorze", 15: "quinze", 16: "dezesseis", 17: "dezessete",
    18: "dezoito", 19: "dezenove", 20: "vinte", 30: "trinta"}


def _frase(texto, inicio, fim):
    """A frase em que o trecho [inicio, fim) está."""
    comeco = 0
    for m in _FIM_DE_FRASE.finditer(texto, 0, inicio):
        comeco = m.end()
    m = _FIM_DE_FRASE.search(texto, fim)
    return texto[comeco:m.start() if m else len(texto)]


def _e_data_de_prazo(texto, inicio, fim):
    """A data só fica se a frase dela falar de evento e não falar de prazo (A2).

    Evento e prazo na mesma frase conta como prazo: mostrar o fatal interno no lugar de uma data de audiência é
    um erro que se percebe; mostrar o processual à responsável é o que a decisão D7 proíbe.
    """
    if not PALAVRAS_DE_PRAZO.search(texto, max(0, inicio - DISTANCIA), min(len(texto), fim + DISTANCIA)):
        return False
    frase = _frase(texto, inicio, fim)
    if _DATA_DECLARADA_INTERNA.search(frase) and not _FALA_DO_PROCESSUAL.search(frase):
        return False
    return bool(PALAVRAS_DE_PRAZO.search(frase)) or not PALAVRAS_DE_EVENTO.search(frase)


def _dia_por_extenso(dia):
    if dia in _DIAS_POR_EXTENSO:
        return _DIAS_POR_EXTENSO[dia]
    return "%s e (?:%s)" % (_DIAS_POR_EXTENSO[dia - dia % 10], _DIAS_POR_EXTENSO[dia % 10].split("|", 1)[-1])


def _formatos(d):
    """Os jeitos de escrever a data, do mais longo para o mais curto."""
    dia, mes = "0?%d" % d.day, "0?%d" % d.month
    sep = r"\s*[/.\-]\s*"
    nome = MESES[d.month - 1].replace("ç", "[çc]")
    mes_nome = "%s(?:%s)?" % (nome[:3], nome[3:])
    ano = r"(?:\s+de\s+%04d)?" % d.year
    return [
        r"%04d-%02d-%02d(?:[T ]\d{2}:\d{2}(?::\d{2})?)?" % (d.year, d.month, d.day),
        r"(?:%s)\s+de\s+%s\b%s" % (_dia_por_extenso(d.day), mes_nome, ano),
        r"%s%s%s%s(?:%04d|%02d)" % (dia, sep, mes, sep, d.year, d.year % 100),
        r"%s[º°]?\s+de\s+%s\b%s" % (dia, mes_nome, ano),
        r"%s%s%s\b" % (dia, sep, mes_nome),
        r"%s%s%s" % (dia, sep, mes),
    ]


def trava_processual(texto, processuais, comuns=()):
    """Troca a data processual que aparece perto de palavra de prazo pelo fatal interno (D-2).

    processuais = {data processual: fatal interno}. comuns = datas de tarefa que não são processuais (o vencimento de
    uma tarefa sem prazo processual, por exemplo). Devolve (texto, quantas trocas).
    Data igual por coincidência fica se estiver longe de palavra de prazo, ou numa frase que fale de
    evento e não de prazo (a alma também proíbe mostrar o processual: são duas camadas).
    """
    if not texto or not processuais:
        return texto, 0
    # Data que é processual de uma tarefa e interno de outra: sem a frase dizer que é processual, não dá para saber
    # qual das duas é, e trocar daria à responsável uma data errada (A21).
    ambiguas = set(processuais) & (set(processuais.values()) | set(comuns or ()))
    por_padrao = []
    for proc, interno in processuais.items():
        for f in _formatos(proc):
            por_padrao.append((f, interno, proc))
    por_padrao.sort(key=lambda p: len(p[0]), reverse=True)
    grupos = "|".join("(%s)" % p[0] for p in por_padrao)
    # o dia da semana sai junto: "terça, 26/10" viraria "terça, 22/10", errado e com pista do processual
    padrao = re.compile(r"(?<![\d/\-])(?:%s(?P<ap>\()?)?(?:%s)(?(ap)\))(?![\d/]|[.\-]\d)(?!\s+de\s+\d{4})" % (_DIA_DA_SEMANA, grupos), re.I)
    trocas = 0

    def trocar(m):
        nonlocal trocas
        if not _e_data_de_prazo(texto, m.start(), m.end()):
            return m.group(0)
        _, interno, proc = por_padrao[m.lastindex - 2]   # o grupo 1 é o parêntese opcional
        if proc in ambiguas and not _DITA_COMO_PROCESSUAL.search(_frase(texto, m.start(), m.end())):
            return m.group(0)
        trocas += 1
        return "%s (prazo do escritório, D-2)" % interno.strftime("%d/%m")

    novo = padrao.sub(trocar, texto)
    return novo, trocas


# ----------------------------------------------------------------- registro (T12)
CHAVE_DATAS_DA_TRAVA = "_datas_da_trava"     # ler_autos avisa a trava por aqui; a rota tira antes de chegar ao modelo


def menciona_data(texto, data):
    padrao = r"(?<![\d/\-])(?:%s)(?![\d/]|[.\-]\d)" % "|".join(_formatos(data))
    return bool(re.search(padrao, texto or "", re.I))


def _datas_sabidas(pares):
    return {data_de(p): data_de(i) for p, i in (pares or {}).items() if data_de(p) and data_de(i)}


def trava_data_sabida(texto, processual, interno):
    """Para texto em que a data já é sabidamente a processual (aviso de peça): troca sem exigir palavra de
    prazo. Poupa só a frase que fala de evento e não fala de prazo, porque audiência pode cair no mesmo dia (E5), e
    o dia e mês sem barra, que pode ser número de cláusula ("26.10") ou item ("5-3")."""
    if not texto:
        return texto
    # a data já trocada leva o rótulo e não troca de novo: o interno de uma pode ser o processual de outra
    padrao = re.compile(r"(?<![\d/\-])(?:%s(?P<ap>\()?)?(?:%s)(?(ap)\))(?![\d/]|[.\-]\d)(?!\s*\(prazo do escrit)(?!\s+de\s+\d{4})"
                        % (_DIA_DA_SEMANA, "|".join(_formatos(processual))), re.I)

    def trocar(m):
        frase = _frase(texto, m.start(), m.end())
        if PALAVRAS_DE_EVENTO.search(frase) and not PALAVRAS_DE_PRAZO.search(frase):
            return m.group(0)
        if re.search(r"(?:^|[\s(])\d{1,2}\s*[.\-]\s*\d{1,2}\)?$", m.group(0)):
            return m.group(0)
        return "%s (prazo do escritório, D-2)" % interno.strftime("%d/%m")

    return padrao.sub(trocar, texto)


def gravar_pergunta(con, uid, conversa, pergunta, autor_id=None):
    cur = con.execute("INSERT INTO agente_mensagens (usuario_id, conversa, papel, texto, autor_id, criado_em, via) "
                      "VALUES (?,?,?,?,?,?,?)", (uid, conversa, "user", pergunta, autor_id, time.time(), "hermes"))
    con.commit()
    return cur.lastrowid


def gravar_resposta(con, uid, conversa, resposta, acoes, fontes=None):
    cur = con.execute("INSERT INTO agente_mensagens (usuario_id, conversa, papel, texto, fontes, criado_em, acoes, via) "
                      "VALUES (?,?,?,?,?,?,?,?)",
                      (uid, conversa, "assistant", resposta, json.dumps((fontes or [])[:8], ensure_ascii=False),
                       time.time(), json.dumps(acoes or [], ensure_ascii=False), "hermes"))
    con.commit()
    return cur.lastrowid


def gravar_turno(con, uid, conversa, pergunta, resposta, acoes, autor_id=None):
    """Pergunta e resposta na mesma tabela de hoje, para a Advogada continuar lendo a conversa da Lua.

    No caminho real a pergunta é gravada ANTES de chamar o Hermes (gravar_pergunta), porque o
    confirmar_acao só aceita o "sim" que já estiver no banco. Esta função junta os dois passos.
    """
    gravar_pergunta(con, uid, conversa, pergunta, autor_id)
    gravar_resposta(con, uid, conversa, resposta, acoes)


# ----------------------------------------------------------------- contexto para o Hermes (T13, T14)
SEMANA = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")


def montar_mensagem(texto, agora, via, orientacoes, pendentes, pessoa="responsável"):
    """O que vai ao cérebro a cada mensagem: o momento, a via, as regras e as prévias abertas. pessoa: o nome curto da
    ficha de quem conversa (camada S)."""
    linhas = ["[Sistema Santos & Soares | %s | %s, %s, %s | via %s]" % (
        pessoa, SEMANA[agora.weekday()], agora.strftime("%d/%m/%Y"), agora.strftime("%H:%M"), via)]
    if via == "voz":
        linhas.append("A %s falou e vai OUVIR a resposta: no máximo 3 frases curtas, sem listas nem markdown." % pessoa)
    if orientacoes:
        linhas.append("Orientações da administração (siga sempre):")
        linhas.extend("- %s" % o for o in orientacoes)
    if pendentes:
        linhas.append("Ações esperando o SIM da %s. Se a mensagem dela for um sim para uma delas, chame "
                      "confirmar_acao com o código; se for não, cancelar_acao:" % pessoa)
        linhas.extend("- código %s: %s" % (p["id"], (p.get("previa") or "")[:400]) for p in pendentes)
    linhas.append("")
    linhas.append("[Mensagem da %s]" % pessoa)
    linhas.append(texto)
    return "\n".join(linhas)


# ----------------------------------------------------------------- Hermes e reserva (T15)
def _hoje():
    return dt.date.today()


# 10/11/2026: sem saldo, o Hermes devolve o aviso do provedor como se fosse a resposta do assistente (veio em inglês)
_AVISO_DE_COBRANCA = re.compile(r"(?is)^\s*(?:billing or credits exhausted|http 40[12]:)|openrouter reported that billing")


def perguntar(mensagem, chave, url=HERMES_URL, sessao=SESSAO, timeout=600):
    """Uma chamada ao gateway do perfil lua. Erro de rede, 5xx, 401, 403 e 429 viram HermesIndisponivel.

    10/11/2026: a sessão leva a data do dia. A conversa recomeça leve toda manhã; as lições ficam na memória do perfil.
    Aviso de cobrança do provedor também vira HermesIndisponivel, para a reserva responder."""
    sessao = "%s-%s" % (sessao, _hoje().strftime("%Y%m%d"))
    corpo = json.dumps({"model": "lua", "messages": [{"role": "user", "content": mensagem}]}).encode("utf-8")
    req = urllib.request.Request(url, data=corpo, method="POST", headers={
        "Content-Type": "application/json", "X-Hermes-Session-Id": sessao, "Authorization": "Bearer " + chave})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code >= 500 or e.code in (401, 403, 429):
            raise HermesIndisponivel("Hermes respondeu %s" % e.code) from e
        raise
    except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as e:
        raise HermesIndisponivel("Hermes fora do ar: %s" % e) from e
    try:
        texto = dados["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError, AttributeError) as e:
        raise HermesIndisponivel("resposta do Hermes sem texto") from e
    if _AVISO_DE_COBRANCA.search(texto):
        raise HermesIndisponivel("provedor recusou por cobrança ou crédito")
    return texto


def ler_memoria(arquivo=MEMORIA):
    """O MESMO arquivo de lições do Hermes, para a reserva não voltar esquecida (fonte única)."""
    try:
        with open(arquivo, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def perguntar_com_reserva(texto, perguntar_hermes, motor_atual, ler_memoria, avisar):
    """Hermes primeiro. Se ele cair, o motor de hoje responde com a mesma memória e a Advogada é avisada."""
    try:
        return perguntar_hermes(texto)
    except (HermesIndisponivel, OSError) as e:
        motivo = str(e) or e.__class__.__name__
    try:
        memoria = ler_memoria() or ""
    except Exception:
        memoria = ""
    try:
        avisar(motivo)
    except Exception:
        pass  # o aviso não pode derrubar a resposta da responsável
    return motor_atual(texto, memoria)


# ----------------------------------------------------------------- datas processuais vistas no turno (G1)
def data_de(valor):
    """Data de 'AAAA-MM-DD' (com ou sem hora), 'DD/MM/AAAA', date ou datetime. Fora disso, None."""
    if isinstance(valor, dt.datetime):
        return valor.date()
    if isinstance(valor, dt.date):
        return valor
    s = str(valor or "").strip()
    for formato, pedaco in (("%Y-%m-%d", s[:10]), ("%d/%m/%Y", s[:10])):
        try:
            return dt.datetime.strptime(pedaco, formato).date()
        except ValueError:
            continue
    return None


CHAVES_PROCESSUAL = ("prazo_fatal", "data_fatal", "vencimento")
CHAVES_INTERNO = ("prazo_interno", "prazo_fatal_interno", "compromisso")
# resposta longa de ferramenta chega cortada, como texto: o processual continua lá dentro
# qualquer grafia: aspas simples ou escapadas, maiúsculas, texto livre e ano com 2 dígitos (fiscal, 09/11)
_PROCESSUAL_EM_TEXTO = re.compile(r"""(?i)\\?["']?\b(?:prazo[_ ]fatal|data[_ ]fatal|prazo[_ ]processual|vencimento)\\?["']?\s*(?:=>|[:=])\s*\\?["']?(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{2}(?:\d{2})?)""")


CHAVES_COMUNS = ("compromisso", "prazo_interno", "prazo_fatal_interno", "data",
                 "vence_em", "pago_em", "agendado_para")      # data do dinheiro, não é prazo


def datas_comuns(saida):
    """As datas de tarefa que não são processuais, em tudo o que uma ferramenta devolveu."""
    achadas = set()

    def andar(x):
        if isinstance(x, dict):
            achadas.update(filter(None, (data_de(x.get(c)) for c in CHAVES_COMUNS)))
            for v in x.values():
                andar(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                andar(v)

    andar(saida)
    return achadas


def datas_processuais(saida, pfi):
    """{processual: fatal interno} de tudo o que uma ferramenta devolveu.

    Todo dicionário com uma das CHAVES_PROCESSUAL conta. O interno vem do próprio dicionário ou, se faltar, da conta
    oficial do escritório (pfi = tarefas_prazo.pfi_de, D-2 úteis). Processual igual ao interno não entra.
    """
    mapa = {}

    def anotar(proc, interno):
        interno = interno or data_de(pfi(proc.isoformat()))
        if interno and interno != proc:
            mapa[proc] = interno

    def andar(x):
        if isinstance(x, dict):
            for chave in CHAVES_PROCESSUAL:
                proc = data_de(x.get(chave))
                if proc:
                    anotar(proc, next(filter(None, (data_de(x.get(c)) for c in CHAVES_INTERNO)), None))
            for v in x.values():
                andar(v)
        elif isinstance(x, str):
            for m in _PROCESSUAL_EM_TEXTO.finditer(x):
                v = m.group(1)
                proc = data_de(v[:6] + "20" + v[6:] if len(v) == 8 else v)
                if proc:
                    anotar(proc, None)
        elif isinstance(x, (list, tuple)):
            for v in x:
                andar(v)

    andar(saida)
    return mapa


# ----------------------------------------------------------------- o turno (G2)
# As ferramentas rodam em outra requisição (o Hermes chama a rota interna enquanto o conversar() espera).
# O turno guarda, por pessoa, as datas processuais e as ações que essas chamadas produziram. Vale porque o
# backend roda com --workers 1 (um processo só); com mais de um processo, isto passa a ser uma tabela.
_TURNOS = {}
_TRAVA_TURNOS = threading.Lock()


def _turno_vazio():
    return {"processuais": {}, "acoes": [], "previas": [], "comuns": set()}


def abrir_turno(uid):
    with _TRAVA_TURNOS:
        _TURNOS[uid] = _turno_vazio()


def anotar_turno(uid, processuais, acoes, previas=None, comuns=None):
    with _TRAVA_TURNOS:
        turno = _TURNOS.get(uid)
        if turno is None:
            return                       # sem turno aberto: chamada fora de conversa, nada a guardar
        turno["processuais"].update(processuais or {})
        turno["acoes"].extend(acoes or [])
        turno["previas"].extend(previas or [])
        turno["comuns"].update(comuns or ())


def fechar_turno(uid):
    with _TRAVA_TURNOS:
        turno = _TURNOS.pop(uid, None) or _turno_vazio()
    turno.pop("confirmou", None)
    turno.pop("leu_de_fora", None)
    return turno


def _turno_aberto(uid=LUA_UID):
    with _TRAVA_TURNOS:
        return uid in _TURNOS


def _e_escrita(nome, entrada):
    if nome == "sistema_api":
        return str(entrada.get("metodo") or "GET").upper() != "GET"
    return nome in SEMPRE_PREVIA or nome in PREVIA_SE_LEU_DE_FORA or nome in _ESCRITA_POR_PREVIA_NA_FERRAMENTA


def _leu_de_fora(uid=LUA_UID):
    """Sem turno aberto (o Hermes seguiu depois do tempo limite), não dá para saber: vale como se tivesse lido."""
    with _TRAVA_TURNOS:
        turno = _TURNOS.get(uid)
        return turno is None or bool(turno.get("leu_de_fora"))


def _marcar_leitura_de_fora(uid=LUA_UID):
    with _TRAVA_TURNOS:
        turno = _TURNOS.get(uid)
        if turno is not None:
            turno["leu_de_fora"] = True


def _trouxe_segredo(nome, out):
    if nome not in ("ler_autos", "sistema_api", "buscar_por_nome"):
        return False
    texto = json.dumps(out, ensure_ascii=False, default=str)        # resposta longa vem como texto dentro de "parcial", com aspas escapadas
    return AVISO_SEGREDO in texto or re.search(r'(?:segredo_justica|sigiloso)\W{1,8}(?:true|1)\b', texto, re.I) is not None


def _arquivo_sigilo(uid=LUA_UID):
    """Um arquivo por pessoa (camada S): o sigilo lido por um assistente não corta a internet de outro. O da titular é o de sempre."""
    if PASTA_SIGILO:
        return os.path.join(PASTA_SIGILO, os.path.basename(AC.exigir(uid)["sigilo"]))
    return ARQUIVO_SIGILO if uid == LUA_UID else AC.exigir(uid)["sigilo"]


def _marcar_sigilo(uid=LUA_UID):
    with _TRAVA_TURNOS:
        turno = _TURNOS.get(uid)
        if turno is not None:
            turno["sigilo"] = True
    try:
        with open(_arquivo_sigilo(uid), "w", encoding="utf-8") as f:
            f.write(dt.date.today().isoformat())
    except OSError:
        pass        # continua valendo o bloqueio do turno


def _sigilo_hoje(uid=LUA_UID):
    try:
        with open(_arquivo_sigilo(uid), encoding="utf-8") as f:
            return f.read().strip() == dt.date.today().isoformat()
    except OSError:
        return False


def _motivo_sem_internet(uid=LUA_UID):
    """D21 (09/11/2026): depois de ler dado elevado ou sob segredo, sem internet pelo resto do dia.
    Sem conversa aberta, também não."""
    em_sigilo = _sigilo_hoje(uid)
    with _TRAVA_TURNOS:
        turno = _TURNOS.get(uid)
        if turno is None:
            return "a conversa com a %s já terminou. NÃO busquei." % AC.exigir(uid)["nome_curto"]
        if turno.get("sigilo") or em_sigilo:
            return ("hoje você leu processo em segredo de justiça ou dado que exigiu permissão de administração, e esse conteúdo "
                    "ainda está na conversa. NÃO busquei na internet: responda com o que já tem. A busca volta amanhã.")
    return None


def acoes_sem_processual(acoes, mapa, comuns=()):
    """O resumo das ações também vai à tela da responsável: passa pela mesma trava."""
    return [trava_processual(a, mapa, comuns)[0] for a in acoes or []]


# ----------------------------------------------------------------- o "sim" de verdade (A3 a A6)
# O motor de hoje aceita como sim qualquer frase curta com "cria", "faz" ou "manda". Pelo Hermes, em que um documento
# pode ter enganado o modelo, o servidor exige um sim sem assunto novo, para a última prévia, uma ação por sim.
_NUCLEO_DO_SIM = {"sim", "pode", "podes", "confirmo", "confirmado", "confirma", "autorizo", "ok", "okay", "isso", "claro",
                  "certo", "beleza", "blz", "positivo", "fechado", "bora", "manda", "mande", "envia", "envie", "faz",
                  "faça", "faca", "segue", "siga", "perfeito", "exato", "correto"}
_COMPLEMENTO_DO_SIM = {"mandar", "enviar", "fazer", "seguir", "ser", "por", "favor", "lua", "doutora", "mesmo", "vai", "em",
                       "frente"}
TETO_DO_SIM = 60


def e_um_sim(texto):
    """Só palavras de concordância, sem assunto novo: "pode mandar" é sim; "faz a réplica do Fulano" não é."""
    texto = (texto or "").strip().lower()
    palavras = re.findall(r"[a-zà-ú]+", texto)
    if not palavras or len(texto) > TETO_DO_SIM or re.search(r"[\d?]", texto):      # número e pergunta trazem assunto novo
        return False
    return all(p in _NUCLEO_DO_SIM | _COMPLEMENTO_DO_SIM for p in palavras) and any(p in _NUCLEO_DO_SIM for p in palavras)


def _barrar_confirmacao(entrada, ultima_msg, ultima_previa, uid=LUA_UID, chama=None):
    """Motivo para recusar um confirmar_acao vindo do Hermes, ou None. Na dúvida, recusa.
    chama(f) chama o fecho com o uid quando a rota é de várias pessoas (camada S)."""
    chama = chama or (lambda f: f())
    nome = AC.exigir(uid)["nome_curto"]
    if not ultima_msg or not ultima_previa or not e_um_sim(chama(ultima_msg)):
        return ("a última mensagem da %s não é um sim claro para a prévia. NÃO executei. Mostre a prévia e pergunte "
                "de novo." % nome)
    try:
        codigo = int(entrada.get("codigo"))
    except (TypeError, ValueError):
        return "código de prévia inválido. NÃO executei."
    atual = chama(ultima_previa)
    if codigo != atual:
        return "o sim vale só para a última prévia mostrada (código %s). NÃO executei o código %s." % (atual, codigo)
    with _TRAVA_TURNOS:
        turno = _TURNOS.get(uid)
        if turno is None:
            return "confirmação só vale dentro de uma conversa com a %s. NÃO executei." % nome
        if turno.get("confirmou"):
            return "um sim vale para uma ação só. NÃO executei; mostre a próxima prévia e espere outro sim."
        turno["confirmou"] = True
    return None


def _sem_espacos_extras(texto):
    return re.sub(r"\s+", " ", texto or "").strip()


def garantir_previas(resposta, previas):
    """Toda prévia criada no turno aparece para a responsável, mesmo que o modelo tenha omitido (A7)."""
    vista = _sem_espacos_extras(resposta)
    faltam = [p for p in previas or [] if _sem_espacos_extras(p.get("previa")) not in vista]
    if not faltam:
        return resposta
    blocos = ["Esperando o seu sim (código %s):\n%s" % (p.get("codigo"), p.get("previa")) for p in faltam]
    return ((resposta or "").rstrip() + "\n\n" + "\n\n".join(blocos)).strip()


def reserva_sem_repetir(uid, motor_atual):
    """Se o Hermes caiu DEPOIS de já agir, o motor de hoje não refaz o pedido (sairia tarefa em dobro):
    a responsável recebe a lista do que já foi feito. Sem ação feita no turno, a reserva segue normal (G10)."""
    def reserva(texto, memoria):
        with _TRAVA_TURNOS:
            turno = _TURNOS.get(uid) or {}
            feitas = list(turno.get("acoes") or [])[:12]
            feitas += ["Preparei a prévia de código %s, que espera o seu sim" % p.get("codigo") for p in turno.get("previas") or []]
        if feitas:
            return ("O Hermes caiu no meio do pedido. Antes de cair, eu já fiz:\n" +
                    "\n".join("- %s" % a for a in feitas) + "\nConfira e me diga o que falta.")
        return motor_atual(texto, memoria)
    return reserva


# ----------------------------------------------------------------- o turno da Lua no Hermes (G3, G4)
def turno_hermes(texto, via, agora, orientacoes, pendentes, perguntar_hermes, motor_atual, ler_memoria, avisar,
                 processuais, previas=None, comuns=None, pessoa="responsável"):
    """Contexto, Hermes (ou reserva), trava do processual e sem travessão. Devolve (resposta, trocas, pela_reserva).

    processuais() é chamada DEPOIS da resposta, porque as ferramentas só rodam durante a pergunta ao Hermes.
    A reserva recebe o texto original da responsável: o motor de hoje monta o próprio contexto.
    """
    mensagem = montar_mensagem(texto, agora, via, orientacoes, pendentes, pessoa=pessoa)
    pela_reserva = []

    def reserva(_mensagem, memoria):
        pela_reserva.append(True)
        return motor_atual(texto, memoria)

    resposta = perguntar_com_reserva(mensagem, perguntar_hermes, reserva, ler_memoria, avisar) or ""
    mapa = processuais()                    # fecha o turno: as prévias só ficam completas depois disso
    if previas:
        resposta = garantir_previas(resposta, previas())
    resposta, trocas = trava_processual(resposta, mapa, comuns() if comuns else ())
    return sem_travessao(resposta), trocas, bool(pela_reserva)


# ----------------------------------------------------------------- a rota interna (G5 a G7)
ARQUIVO_DA_ROTA = "/opt/escritorio/dados/lua_rota.log"


def _registrar_rota(uid, nome, status):
    """Uma linha por chamada da rota: quando, quem (uid), ferramenta e status. Nunca a entrada nem a saída. Prova, na
    subida, de que o MCP de cada ficha age como a pessoa dela (fiscal, achado 3). Falha ao gravar não derruba a rota."""
    arquivo = os.environ.get("LUA_ROTA_LOG") or ARQUIVO_DA_ROTA
    try:
        with open(arquivo, "a", encoding="utf-8") as f:
            f.write(json.dumps({"quando": dt.datetime.now().strftime("%d/%m %H:%M:%S"), "uid": uid,
                                "nome": str(nome or "")[:60], "status": status}) + "\n")
    except OSError:
        pass


def atender_rota(recebida, certa, ip, cabecalhos, corpo, ctx_factory, executar, criar_pendente, pfi, ultima_msg=None,
                 ultima_previa=None, falta_ler_autos=None):
    """O corpo da rota /api/agentes/hermes/ferramenta, com o registro de quem foi atendido. Devolve (status, resposta)."""
    quem = {"uid": None}
    status, out = _atender_rota(recebida, certa, ip, cabecalhos, corpo, ctx_factory, executar, criar_pendente, pfi,
                                ultima_msg, ultima_previa, falta_ler_autos, quem)
    _registrar_rota(quem["uid"], (corpo or {}).get("nome") if isinstance(corpo, dict) else None, status)
    return status, out


def _atender_rota(recebida, certa, ip, cabecalhos, corpo, ctx_factory, executar, criar_pendente, pfi, ultima_msg,
                  ultima_previa, falta_ler_autos, quem):
    """O corpo da rota /api/agentes/hermes/ferramenta. Devolve (status http, resposta).

    A chave é conferida antes de qualquer coisa: sem ela, nem o contexto é montado.
    certa: a chave da titular (como antes da camada S) ou {uid: chave}. Com o dict, quem age é quem a chave diz, e
    ctx_factory, ultima_msg e ultima_previa recebem esse uid.
    """
    cabecalhos = {str(k).lower(): v for k, v in (cabecalhos or {}).items()}
    varias = isinstance(certa, dict)
    if varias:
        uid = uid_da_chave(recebida, certa, ip, cabecalhos)
        if uid is None:
            return 403, {"erro": "chave inválida"}
    else:
        if not chave_ok(recebida, certa, ip, cabecalhos):
            return 403, {"erro": "chave inválida"}
        uid = LUA_UID
    chama = (lambda fecho: fecho(uid)) if varias else (lambda fecho: fecho())
    quem["uid"] = uid
    ficha = AC.exigir(uid)
    corpo = corpo if isinstance(corpo, dict) else {}
    nome = str(corpo.get("nome") or "").strip()
    entrada = corpo.get("entrada") or {}
    if not nome or not isinstance(entrada, dict):
        return 400, {"erro": "mande o nome da ferramenta e a entrada como objeto"}
    if nome in ficha["ferramentas_fora"]:
        return 200, {"erro": "essa ferramenta não é da %s." % ficha["agente"]}
    if not ficha["ve_processual"] and any(e_chave_processual(k) for k in _chaves_de(entrada)):
        return 200, {"erro": "a %s não mexe no prazo processual: quem cuida dele é a %s. Use o prazo interno."
                             % (ficha["agente"], _pessoa_titular())}
    if nome == "confirmar_acao":
        motivo = _barrar_confirmacao(entrada, ultima_msg, ultima_previa, uid=uid, chama=chama)
        if motivo:
            return 200, {"erro": motivo}
    if not _turno_aberto(uid) and _e_escrita(nome, entrada):
        return 200, {"erro": "a conversa com a %s já terminou, então ela não veria a prévia. NÃO fiz." % ficha["nome_curto"]}
    motivo = falta_ler_autos(nome, entrada) if falta_ler_autos else None      # regra D25
    if motivo:
        return 200, {"erro": motivo}
    motivo = _motivo_sem_internet(uid) if nome == "buscar_internet" else None
    if motivo:
        return 200, {"erro": motivo}
    if ultima_msg and MARCA_DE_ANEXO in str(chama(ultima_msg) or ""):    # o nome do arquivo é texto de fora dentro da fala
        _marcar_leitura_de_fora(uid)
    ctx = chama(ctx_factory)
    if (ctx or {}).get("uid") != uid:
        return 403, {"erro": "o contexto não é de quem a chave diz"}
    if AC.mostra_processual(uid) and nome != "confirmar_acao" and v_e_escrita(nome, entrada):
        try:                                           # camada V: o que o assistente escreve não leva o processual
            entrada, aviso = escrita_da_titular(uid, nome, entrada, pfi, str(chama(ultima_msg) or "") if ultima_msg else "")
        except Exception:
            return 200, {"erro": V_ERRO}
        if aviso:
            return 200, {"erro": aviso}
    try:
        out = executar_pela_rota(nome, entrada, executar, criar_pendente, ctx, leu_de_fora=_leu_de_fora(uid))
    except TypeError as e:
        out = {"erro": "parâmetros errados para %s: %s" % (nome, str(e)[:120])}
    except Exception as e:
        out = {"erro": str(e)[:200]}
    if not isinstance(out, dict):
        out = {"resultado": out}
    if nome in LEITURA_DE_FORA:
        _marcar_leitura_de_fora(uid)
    if ctx.get("leitura_elevada") or _trouxe_segredo(nome, out):
        _marcar_sigilo(uid)
    previas = [{"codigo": out.get("codigo"), "previa": out.get("previa")}] if out.get("precisa_confirmar") else []
    confiavel = nome not in TEXTO_SEM_VARREDURA     # texto de fora não escolhe quais datas a trava protege (A65)
    processuais = datas_processuais(out, pfi) if confiavel else {}
    processuais.update(_datas_sabidas(out.pop(CHAVE_DATAS_DA_TRAVA, None)) if nome == "ler_autos" else {})
    anotar_turno(uid, processuais, list(ctx.get("acoes") or []), previas, datas_comuns(out) if confiavel else ())
    if not ficha["ve_processual"]:
        out = sem_processual(out, pfi)          # D-S5: quem não vê o processual nem o recebe; a trava do turno já guardou as datas
    return 200, out


# ----------------------------------------------------------------- D-S5: quem não vê o processual (camada S)
def e_chave_processual(chave):
    """Campo processual pelo nome: os conhecidos e qualquer um com 'processual', ou com 'fatal' sem 'interno' (fiscal,
    achado 9: uma rota do sistema_api pode ter outro nome de campo)."""
    k = str(chave or "").lower()
    return k in CHAVES_PROCESSUAL or "processual" in k or ("fatal" in k and "intern" not in k)


def _chaves_de(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from _chaves_de(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _chaves_de(v)


_PALAVRA_PROCESSUAL = re.compile(r"(?i)\b(?:prazo\s+processual|processual|prazo[_ ]fatal(?![_ ]+intern)|data[_ ]fatal|"
                                 r"fatal(?![_ ]+intern)|vencimento)\b")
_DATA_SOLTA = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}|\d{2}/\d{2}/\d{2}\b)")
_FIM_DO_TRECHO = re.compile(r"[.;\n](?:\s|$)")
ALCANCE_DA_PALAVRA = 80


def _interno_no_formato(valor, pfi):
    """O fatal interno da data processual, escrito no mesmo formato. Sem como calcular, uma frase neutra."""
    proc = data_de(valor[:6] + "20" + valor[6:] if len(valor) == 8 and "/" in valor else valor)
    interno = data_de(pfi(proc.isoformat())) if proc else None
    if not interno:
        return "(prazo do escritório)"
    if "-" in valor:
        return interno.isoformat()
    return interno.strftime("%d/%m/%Y" if len(valor) == 10 else "%d/%m/%y")


def texto_sem_processual(texto, pfi):
    """Texto livre (descrição de tarefa, resumo de ação): a data que vem logo depois de 'processual' ou de 'fatal' sem
    'interno', na mesma frase, vira o fatal interno (fiscal, achado 1: a prosa do ADVBOX "Prazo processual: 28/09")."""
    if not isinstance(texto, str) or not _PALAVRA_PROCESSUAL.search(texto):
        return texto
    partes, pos = [], 0
    for m in _PALAVRA_PROCESSUAL.finditer(texto):
        inicio = max(m.end(), pos)
        limite = min(len(texto), m.end() + ALCANCE_DA_PALAVRA)
        fim_da_frase = _FIM_DO_TRECHO.search(texto, m.end(), limite)
        fim = fim_da_frase.start() if fim_da_frase else limite
        if inicio >= fim:
            continue
        partes.append(texto[pos:inicio])
        partes.append(_DATA_SOLTA.sub(lambda d: _interno_no_formato(d.group(1), pfi), texto[inicio:fim]))
        pos = fim
    partes.append(texto[pos:])
    return "".join(partes)


def sem_processual(saida, pfi):
    """Cópia da saída sem os campos processuais e sem a data processual escrita em prosa. No lugar fica o prazo_interno:
    o do próprio dado ou, se faltar, o D-2 úteis oficial (pfi = tarefas_prazo.pfi_de). A saída original não muda."""
    def limpar(x):
        if isinstance(x, str):
            return texto_sem_processual(x, pfi)
        if isinstance(x, dict):
            novo = {k: limpar(v) for k, v in x.items() if not e_chave_processual(k)}
            proc = next(filter(None, (data_de(v) for k, v in x.items() if e_chave_processual(k))), None)
            if proc and not novo.get("prazo_interno"):
                interno = next(filter(None, (data_de(x.get(c)) for c in CHAVES_INTERNO)), None) or data_de(pfi(proc.isoformat()))
                if interno:
                    novo["prazo_interno"] = interno.isoformat()
            return novo
        if isinstance(x, list):
            return [limpar(v) for v in x]
        if isinstance(x, tuple):
            return tuple(limpar(v) for v in x)
        return x
    return limpar(saida)


def trava_do_motor_antigo(resposta, saidas, processuais_do_banco, comuns, pfi):
    """O motor de hoje não tem turno: junta as datas processuais que as ferramentas trouxeram (uma tarefa só da titular,
    por exemplo) com a rede do banco e troca na resposta (fiscal, achado 6). Devolve (texto, trocas)."""
    mapa = dict(processuais_do_banco or {})
    for saida in saidas or []:
        mapa.update(datas_processuais(saida, pfi))
    return trava_processual(resposta, mapa, comuns or ())


def ferramentas_para_mcp(ferramentas):
    """Do formato do Claude (input_schema) para o do MCP (inputSchema)."""
    return [{"name": f["name"], "description": f.get("description") or "",
             "inputSchema": f.get("input_schema") or {"type": "object", "properties": {}}} for f in ferramentas]


# ----------------------------------------------------------------- regra do escritório (T17)
def sem_travessao(texto):
    """Sem travessão: no meio da frase vira vírgula, entre números vira 'a', no começo da linha sai."""
    if not texto:
        return texto
    texto = re.sub(r"(?<=\d)\s*[—–]\s*(?=\d)", " a ", texto)
    texto = re.sub(r"(?m)^[ \t]*[—–][ \t]*", "", texto)
    texto = re.sub(r"\s*[—–]\s*", ", ", texto)
    return texto


# ================================================================ camada V (24/11/2026; fiscais, A1 e 2ª e 3ª revisões)
# A titular vê o processual na conversa. O que o assistente ESCREVE para outra pessoa não pode levar o processual. A trava só
# CONFERE (não reescreve): achou, a escrita volta para o assistente com a data interna. Acusa (na dúvida, não acusa):
# 1. a data processual CONHECIDA (tarefas da pessoa no banco, turno, fala dela) numa frase com palavra forte de prazo
#    (prazo, fatal, protocolo, processual, recorrer, manifestar) e sem evento nem fato (audiência, publicação, parcela,
#    acidente, atestado, férias...);
# 2. a data logo depois de "prazo processual", "prazo fatal" ou "data fatal" (só conectivos no meio), sem evento nem fato.
# Não acusa: data marcada como interna logo depois dela ("(D-2)", "(interno)", ", interno"); data que é o interno ou a data
# comum de alguma tarefa; campo de rota, URL e busca; campo de prazo que é só uma data. Pedido de peça, revisão e lição para
# a advogada ficam de fora: precisam do processual (a tempestividade vai ao tribunal).
V_ERRO = ("não consegui conferir as datas desta escrita, então NÃO fiz. Escreva com o fatal interno do escritório (D-2) "
          "no lugar do prazo processual e tente de novo.")
V_LIBERA = "data_nao_e_prazo"
V_ESCRITAS_EXTRA = {"recortar_anexo"}                                     # legenda na imagem, que pode ser repassada
V_ISENTAS = {"escrever_peca", "revisar_peca", "propor_licao_conferencia"}  # vão à produção, à revisão e à advogada
V_CHAVES_LIVRES = {"rota", "caminho", "url", "link", "procurar", "busca", "consulta"}
_V_GATILHO = re.compile(r"(?i)\b(?:prazos?\s+processua(?:l|is)|prazos?[_ ]fata(?:l|is)|datas?[_ ]fata(?:l|is))\b"
                        r"(?![_ ]+intern)")
_V_PONTE = re.compile(r"(?i)[\s:,=\-]*(?:(?:é|e|era|será|sera|fica|ficou|vence|em|no|na|dia|até|ate|de|do|da|o|a|para|"
                      r"pra)\b[\s:,=\-]*){0,3}")
_V_DATA = re.compile(r"(\d{4}-\d{2}-\d{2}|\d{1,2}[.\-]\d{1,2}[.\-]\d{4}|\d{1,2}/\d{1,2}(?:/\d{4}|/\d{2})?)(?![\d/])")
# a marca de interna só vale fechada, sem outra data dentro: "(interno)", "[interno]", "(prazo do escritório, D-2)",
# ", interno." (3º fiscal: "10/12 (interno é 08/12)" protegia a data processual)
_V_JA_INTERNA = re.compile(r"(?i)\s*(?:[(\[]\s*(?:fatal\s+|prazo\s+(?:do\s+)?)?(?:interno|escrit[óo]rio|D-2)(?:[^()\[\]\d]|D-2){0,30}[)\]]|,?\s*(?:interno|D-2)\s*(?=[.,;:!?)\n]|$))")
_V_FORTE = re.compile(r"(?i)prazo|fatal|protocol|processual|recorr|manifest|venc|entreg")
_V_EVENTO = re.compile(
    r"(?i)audi[eê]nc|sess[aã]o|julgament|per[ií]cia|reuni[aã]o|publica|disponibiliza|ci[eê]ncia|intima[cç]|distribu|"
    r"nasc|admiss|demiss|acidente|[óo]bito|morte|falec|\berro\b|inss|afast|atestado|estabilidade|f[ée]rias|contrato|"
    r"suspens|cl[áa]usula|\bitem\b|contad|a partir|parcela|acordo|boleto|honor[áa]ri|cobran|custas|R\$|"
    r"\bpag(?:o|a|os|as|amento|ar)\b|avos")
_V_SO_DATA = re.compile(r"\s*(?:\d{4}-\d{2}-\d{2}(?:[T ][\d:.]+)?|\d{1,2}/\d{1,2}/\d{2,4})\s*")


def v_e_escrita(nome, entrada):
    return _e_escrita(nome, entrada) or nome in V_ESCRITAS_EXTRA


def _v_data(valor):
    """(data, formato) de '2026-12-10', '10/12/2026', '10.12.2026', '10-12-2026', '10/12/26' ou '10/12' (o ano mais
    provável: até 60 dias atrás). Data que não existe (31/02) devolve (None, None)."""
    try:
        valor = str(valor).strip()
        if re.fullmatch(r"\d{1,2}[.\-]\d{1,2}[.\-]\d{4}", valor):
            valor = re.sub(r"[.\-]", "/", valor)
        if "-" in valor:
            return dt.date.fromisoformat(valor[:10]), "iso"
        p = valor.split("/")
        dia, mes = int(p[0]), int(p[1])
        if len(p) == 3:
            ano = int(p[2])
            return dt.date(ano + 2000 if ano < 100 else ano, mes, dia), ("%d/%m/%Y" if len(p[2]) == 4 else "%d/%m/%y")
        hoje = dt.date.today()
        d = dt.date(hoje.year, mes, dia)
        if d < hoje - dt.timedelta(days=60):
            d = dt.date(hoje.year + 1, mes, dia)
        return d, "%d/%m"
    except (ValueError, IndexError):
        return None, None


def _v_padrao(d):
    """Os jeitos de escrever a data que a trava confere: ISO, dd/mm(/aaaa), dd.mm.aaaa, dd-mm-aaaa e 'dd de mês'. Sem
    dd.mm e dd-mm sem o ano (cláusula 10.12, '10-12 dias')."""
    mes = MESES[d.month - 1].replace("ç", "[çc]")
    return re.compile(r"(?<![\d/\-.])(?:%04d-%02d-%02d|0?%d/0?%d(?:/(?:%04d|%02d))?|0?%d[.\-]0?%d[.\-]%04d|"
                      r"0?%d\s+de\s+%s(?:%s)?)(?![\d/]|[.\-]\d)"
                      % (d.year, d.month, d.day, d.day, d.month, d.year, d.year % 100, d.day, d.month, d.year,
                         d.day, mes[:3], mes[3:]), re.I)


def _v_trecho(texto, inicio, fim):
    """O trecho entre vírgulas, ponto e vírgula, parênteses e o fim da frase em que [inicio, fim) está."""
    frase = _frase(texto, inicio, fim)
    base = texto.find(frase, max(0, inicio - len(frase))) if frase else inicio
    base = base if 0 <= base <= inicio else inicio
    pedacos = re.split(r"[,;()\[\]]", frase)
    pos = base
    for p in pedacos:
        if pos <= inicio < pos + len(p) + 1:
            return p
        pos += len(p) + 1
    return frase


def _v_achados(texto, processuais, comuns, pfi):
    """[(data como foi escrita, processual, fatal interno, regra)] que a escrita não pode levar. Regra 2 (a data colada
    em "prazo processual") não se libera: o próprio texto diz que é o prazo."""
    if not isinstance(texto, str) or not texto:
        return []
    achados = []
    internos = set(processuais.values()) | set(comuns or ())
    for proc, interno in processuais.items():                               # regra 1
        if proc in internos:
            continue                    # é o interno ou a data comum de outra tarefa: não dá para saber, não acusa
        for n, m in enumerate(_v_padrao(proc).finditer(texto)):
            if n >= 50:
                break                                                       # texto repetido: basta saber que tem
            trecho = _v_trecho(texto, m.start(), m.end())
            if _V_FORTE.search(trecho) and not _V_EVENTO.search(trecho) and not _V_JA_INTERNA.match(texto, m.end()):
                achados.append((m.group(0), proc, interno, 1))
    for m in _V_GATILHO.finditer(texto):                                     # regra 2
        ponte = _V_PONTE.match(texto, m.end()).end()
        d = _V_DATA.match(texto, ponte) if ponte - m.end() <= 30 else None
        if not d or _V_JA_INTERNA.match(texto, d.end()):
            continue
        depois = re.split(r"[,;.()\[\]\n]", texto[d.end():d.end() + 200], maxsplit=1)[0]
        if _V_EVENTO.search(depois):
            continue                    # "prazo processual: em 10/12 houve a publicação": a data é do fato
        proc, _ = _v_data(d.group(1))
        if not proc or proc in internos:
            continue
        interno = data_de(pfi(proc.isoformat()))                            # erro aqui sobe: a escrita é recusada
        if interno and interno != proc:
            achados.append((d.group(1), proc, interno, 2))
    return achados


def _v_textos(x, chave=None):
    """(chave, texto) de uma entrada. Fora: rota, URL e busca; campo de prazo processual que é só uma data."""
    if isinstance(x, str):
        if chave is not None and (str(chave).lower() in V_CHAVES_LIVRES or
                                  (e_chave_processual(chave) and _V_SO_DATA.fullmatch(x))):
            return
        yield chave, x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from _v_textos(v, k)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _v_textos(v, chave)


def _pessoa_titular():
    """O nome da advogada titular, da ficha (juridico/equipe.json)."""
    try:
        return AC.exigir(LUA_UID)["pessoa"]
    except Exception:
        return "advogada responsável"


def conferir_escrita(nome, entrada, processuais, comuns, pfi):
    """(entrada sem a marca data_nao_e_prazo, aviso para o assistente ou None). Não muda o texto.
    Campo que é só uma data (data do compromisso, prazo_interno) e é um processual conhecido também acusa (3º fiscal)."""
    entrada = dict(entrada) if isinstance(entrada, dict) else entrada
    liberadas = set()
    if isinstance(entrada, dict) and V_LIBERA in entrada:
        marca = entrada.pop(V_LIBERA)
        for v in (marca if isinstance(marca, (list, tuple)) else [marca]):
            d, _ = _v_data(v)
            if d:
                liberadas.add(d)
    if nome in V_ISENTAS:
        return entrada, None
    internos = set(processuais.values()) | set(comuns or ())
    achados, vistos = [], set()
    for chave, texto in _v_textos(entrada):
        if _V_SO_DATA.fullmatch(texto):
            proc, _ = _v_data(texto.strip()[:10])
            encontrados = ([(texto.strip(), proc, processuais[proc], 1)]
                           if proc in processuais and proc not in internos else [])
        else:
            encontrados = _v_achados(texto, processuais, comuns, pfi)
        for escrita, proc, interno, regra in encontrados:
            if (regra == 1 and proc in liberadas) or (proc, regra) in vistos:
                continue
            vistos.add((proc, regra))
            achados.append((escrita, proc, interno, regra))
    if not achados:
        return entrada, None
    datas = "; ".join("%s, que é prazo processual (o fatal interno do escritório é %s)"
                      % (e, i.strftime("%d/%m/%Y")) for e, p, i, r in achados)
    liberaveis = [p for e, p, i, r in achados if r == 1]
    aviso = ("NÃO fiz: o texto cita %s. Para a equipe e o cliente vale só o fatal interno: troque a data e mande de novo."
             % datas)
    if liberaveis:
        aviso += (" Se a data for outra coisa (audiência, parcela, fato do processo), confirme com a %s e mande "
                  "de novo igual, com \"%s\": [%s]." % (_pessoa_titular(), V_LIBERA, ", ".join(
                      '"%s"' % p.strftime("%d/%m/%Y") for p in liberaveis)))
    return entrada, aviso


def _rede_do_banco_v(uid, pfi):
    """({processual: interno}, datas comuns) das tarefas da pessoa: a mesma rede do router (_processuais_do_banco e
    _datas_comuns_do_banco)."""
    from . import agentes_nucleo as _AGN
    hoje = dt.date.today()
    de, ate = hoje - dt.timedelta(days=60), hoje + dt.timedelta(days=240)
    c = _AGN.con()
    try:
        linhas, comuns = [], set()
        for r in c.execute("SELECT t.prazo_fatal, t.prazo_interno, t.data FROM tarefas t JOIN tarefa_responsaveis r ON "
                           "r.tarefa_id=t.id WHERE r.usuario_id=?", (uid,)):
            d = data_de(r[0])
            # a data da tarefa igual ao processual dela é o próprio processual, não data comum (ensaio no ar: com
            # ela, 12 dos 46 prazos de teste nunca acusavam)
            comuns.update(x for x in (data_de(r[2]), data_de(r[1])) if x and x != d)
            if d and de <= d <= ate:
                linhas.append({"prazo_fatal": r[0], "prazo_interno": r[1]})
    finally:
        c.close()
    return datas_processuais(linhas, pfi), comuns


def escrita_da_titular(uid, nome, entrada, pfi, fala=""):
    """A escrita que o assistente pede pela rota: datas do banco, do turno e da fala da pessoa. Erro sobe (a rota recusa)."""
    with _TRAVA_TURNOS:
        turno = _TURNOS.get(uid) or {}
        processuais = dict(turno.get("processuais") or {})
        comuns = set(turno.get("comuns") or ())
    mapa, comuns_banco = _rede_do_banco_v(uid, pfi)
    mapa.update(datas_processuais(fala or "", pfi))
    mapa.update(processuais)
    return conferir_escrita(nome, entrada, mapa, comuns | comuns_banco, pfi)


def escrita_do_motor_de_hoje(nome, entrada, pfi, processuais_do_banco, comuns_do_banco):
    """O mesmo no motor de hoje (e na reserva), só com a rede do banco: devolve (entrada, erro). Com erro, não executa."""
    try:
        entrada, aviso = conferir_escrita(nome, entrada, dict(processuais_do_banco()), comuns_do_banco(), pfi)
        return entrada, aviso
    except Exception:
        return entrada, V_ERRO
