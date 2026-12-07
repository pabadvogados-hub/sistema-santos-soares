# -*- coding: utf-8 -*-
"""ONDE A TRANSCRICAO DO FECHAMENTO MORA, e como achar ela.

A transcricao da reuniao de fechamento (atendimento com a especialista) e o INSUMO-MESTRE da
esteira: sem ela nao ha ficha, nao ha peca. Dois motores precisam dela:

  - contratacao_watcher (intake)  -> acha pelo LINK na ficha do card;
  - producao_watcher (peca)       -> olha dentro das pastas do cliente, por nome;
  - checklist_documentos          -> mesma receita.

Este modulo existe para que a receita seja UMA SO e um conserto valha para todos. Aqui mora so a
DECISAO (onde olhar, em que ordem, qual arquivo e a transcricao). O download fica em cada motor,
que tem destino e nome proprios.

DUAS ARMADILHAS CONHECIDAS:

1. No Drive, `name contains` casa por PREFIXO DE PALAVRA, nao por substring (`name contains
   'ranscri'` NAO acha "Transcricao do Atendimento"). Por isso TERMOS_QUERY usa a palavra
   inteira. Ja quando o nome vem numa lista que o motor JA baixou, a comparacao e local e ai vale
   substring (`_PISTAS`, que cobre acento e meio de palavra).
2. A ficha de pre-cadastro NAO e a transcricao, e os dois links costumam ir juntos na mesma nota
   do card - por isso `_DESCARTA`.

Config (config/.env):
  GOOGLE_PASTA_TRANSCRICOES   id da pasta de ENTRADA de transcricoes no Drive do escritorio
                              (a equipe sobe ali antes de o cliente ter pasta). Vazio = nao usa.

Teste local (nao acessa o Drive):
  python SYNC/transcricao_drive.py --simular [--conversa ID]
"""
import os
import re
import sqlite3
import unicodedata

RE_DRIVE_ID = re.compile(
    r"(?:/file/d/|/document/d/|/spreadsheets/d/|[?&]id=)([A-Za-z0-9_-]{20,})")

# PASTA DE ENTRADA DE TRANSCRICOES. A equipe sobe a transcricao nesta pasta ANTES de o cliente ter
# pasta oficial; quando o intake cria a pasta do cliente, o arquivo e movido para la. Link de site
# de transcricao na ficha nao serve (costuma ficar atras de protecao anti-robo e devolver 403 para
# IP de datacenter): o que resolve e o arquivo no Drive, e esta pasta e onde ele espera.
PASTA_ENTRADA = os.getenv("GOOGLE_PASTA_TRANSCRICOES", "").strip()

# Para QUERY do Drive: sempre o inicio da palavra inteira (armadilha 1).
TERMOS_QUERY = ("(name contains 'Transcri' or name contains 'Anota' "
                "or name contains 'Reuniao')")

# Para comparacao LOCAL de nome: substring vale, e a equipe batiza a transcricao de varios jeitos.
_PISTAS = ("ranscri", "anota", "lead", "reuniao", "reunião", "atendimento", "consulta")

# O que NUNCA e a transcricao, mesmo tendo pista no nome.
_DESCARTA = ("ficha", "[mod", "contrato", "procuracao", "procuração",
             "declaracao", "declaração", "sumario", "sumário", "memoria",
             "memória", "timbrado")


def ids_da_ficha(db, cid):
    """Ids de arquivos do Drive colados na ficha do card (coluna `notas`).

    Quando o lead fecha ainda nao existe pasta do cliente, entao a transcricao sobe SOLTA no Drive
    e o link vai na ficha. E a fonte mais confiavel que existe, porque foi uma pessoa que apontou
    o arquivo daquele cliente.
    """
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=15)
        r = con.execute("select notas from wa_conversas where id=?", (cid,)).fetchone()
        con.close()
        return list(dict.fromkeys(RE_DRIVE_ID.findall(r[0] or ""))) if r else []
    except Exception:
        return []


def _descartavel(nome):
    n = (nome or "").lower()
    return any(t in n for t in _DESCARTA)


def tem_pista(nome):
    """O nome do arquivo diz, sozinho, que aquilo e uma transcricao?"""
    n = (nome or "").lower()
    return any(p in n for p in _PISTAS)


def _peso(meta):
    """Transcricao e longa; ficha e curta. Desempate por tamanho de texto."""
    mime = meta.get("mimeType", "") or ""
    textoso = (mime.startswith("text/") or "document" in mime
               or "wordprocessing" in mime or "pdf" in mime)
    return (1 if textoso else 0, int(meta.get("size") or 0))


def escolher(metas, exigir_pista=False):
    """Qual destes arquivos e a transcricao? Devolve o meta escolhido ou None.

    `exigir_pista=True` para listagem de PASTA: ali dentro ha documento pessoal, certidao, contrato
    assinado, e cair no "maior arquivo de texto" produziria uma peca a partir do contrato. Numa
    pasta, so vale arquivo cujo nome se identifica. Para os links da ficha (lista curta e curada
    por gente) o desempate por tamanho e seguro e desejavel.
    """
    candidatos = [m for m in (metas or [])
                  if not m.get("mimeType", "").endswith(".folder")
                  and not _descartavel(m.get("name"))]
    if not candidatos:
        return None
    com_pista = [m for m in candidatos if tem_pista(m.get("name"))]
    if com_pista:
        return max(com_pista, key=_peso)
    if exigir_pista:
        return None
    return max(candidatos, key=_peso)


def queries_na_pasta(pastas):
    """Listagem crua das pastas do cliente, da mais especifica para a raiz.

    De proposito SEM filtro de nome na query: o filtro acontece depois, local, pelo `escolher` -
    assim a armadilha do prefixo de palavra nao volta.
    """
    return [f"'{p}' in parents" for p in pastas if p]


def _sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower())
                   if unicodedata.category(c) != "Mn")


def _tokens_cliente(nome):
    """Pedacos do nome que valem para casar arquivo com cliente.

    Fora preposicao e inicial solta: 'Maria Aparecida de Souza' -> maria, aparecida, souza. O card
    muitas vezes traz so o primeiro nome, por isso o primeiro token e o unico OBRIGATORIO.
    """
    fora = {"de", "da", "do", "das", "dos", "e"}
    return [t for t in _sem_acento(nome).split() if len(t) >= 3 and t not in fora]


def query_na_entrada():
    """Listagem crua da pasta de entrada de transcricoes (vazia se nao houver)."""
    return f"'{PASTA_ENTRADA}' in parents" if PASTA_ENTRADA else ""


def escolher_na_entrada(metas, nome_cliente):
    """Qual arquivo da PASTA DE ENTRADA e a transcricao DESTE cliente?

    A entrada guarda transcricao de varios clientes ao mesmo tempo, entao o criterio e "e deste
    cliente". Regra: o primeiro nome tem de aparecer no arquivo; entre varios, ganha quem casar MAIS
    pedacos do nome. Empate de verdade devolve None de proposito: transcricao trocada vira peca do
    cliente errado, entao e melhor o alerta humano do que o chute.
    """
    tokens = _tokens_cliente(nome_cliente)
    if not tokens or not metas:
        return None
    candidatos = []
    for m in metas:
        if m.get("mimeType", "").endswith(".folder") or _descartavel(m.get("name")):
            continue
        alvo = _sem_acento(m.get("name"))
        if tokens[0] not in alvo:
            continue
        candidatos.append((sum(1 for t in tokens if t in alvo), _peso(m), m))
    if not candidatos:
        return None
    candidatos.sort(key=lambda c: (c[0], c[1]), reverse=True)
    if len(candidatos) > 1 and candidatos[0][:2] == candidatos[1][:2]:
        print(f"    AMBIGUO na entrada de transcricoes para '{nome_cliente}': "
              f"{[c[2].get('name') for c in candidatos[:3]]} - nao vou chutar.")
        return None
    return candidatos[0][2]


def queries_por_nome(nome):
    """Ultimo recurso: procurar no Drive inteiro pelo nome do cliente.

    SO com nome E sobrenome: a busca so pelo primeiro nome pode pegar a reuniao de OUTRA pessoa com
    o mesmo primeiro nome. Sem nome e sobrenome no arquivo, melhor o alerta humano do que o chute
    (mesma regra do `escolher_na_entrada`). Card com um nome so nao tem ultimo recurso.
    """
    tokens = [t for t in (nome or "").split()
              if len(t) > 2 and t.replace("'", "").isalpha()]
    if len(tokens) < 2:
        return []
    a, b = (t.replace("'", "\\'") for t in (tokens[0], tokens[-1]))
    return [f"name contains '{a}' and name contains '{b}' and {TERMOS_QUERY}"]


def _simular(argv=None):
    """Autoteste local: nenhuma chamada ao Drive."""
    import argparse
    ap = argparse.ArgumentParser(description="Autoteste da escolha da transcricao (sem Drive)")
    ap.add_argument("--simular", action="store_true")
    ap.add_argument("--conversa", type=int, default=0, help="le os links da ficha deste card no banco")
    a = ap.parse_args(argv)
    metas = [
        {"name": "Ficha de pre-cadastro - Maria", "mimeType": "application/vnd.google-apps.document", "size": 900},
        {"name": "Transcricao do atendimento - Maria Souza", "mimeType": "text/plain", "size": 52000},
        {"name": "Contrato de Honorarios - Maria Souza", "mimeType": "application/pdf", "size": 90000},
        {"name": "RG frente.jpg", "mimeType": "image/jpeg", "size": 300000},
    ]
    e = escolher(metas)
    print("escolher (ficha):", e and e["name"])
    print("escolher (pasta, exige pista):", (escolher(metas, True) or {}).get("name"))
    print("na entrada p/ 'Maria Aparecida Souza':",
          (escolher_na_entrada(metas, "Maria Aparecida Souza") or {}).get("name"))
    print("queries_por_nome('Maria'):", queries_por_nome("Maria"))
    print("queries_por_nome('Maria Souza'):", queries_por_nome("Maria Souza"))
    print("pasta de entrada configurada:", bool(PASTA_ENTRADA))
    if a.conversa:
        db = (os.getenv("SISTEMA_DB") or os.getenv("ESC_DB")
              or "/opt/escritorio/SISTEMA/backend/sistema_esc.db")
        print("ids na ficha do card %d: %s" % (a.conversa, ids_da_ficha(db, a.conversa)))


if __name__ == "__main__":
    _simular()
