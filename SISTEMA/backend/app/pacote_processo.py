"""Pacote do processo: tudo o que a conferência precisa ler antes de sugerir (item 1 do pacote de Intimações).

Cadeia da conferência com leitura do processo:
  1. para quem é a ordem; 2. autos e publicações irmãs no SYNC; 3. documentos que o despacho cita;
  4. achados; 5. memória e catálogo; 6. regras; 7. sugestão; 8. quem confere decide.

Este módulo monta os passos 1 a 4 e devolve um dicionário serializável, que a tela mostra na caixa
"Leitura do processo" e que as IAs da tela (triagem e dúvidas) recebem como contexto. Não chama a rede:
quem chama passa os autos do SYNC prontos e uma função `ler_doc(id) -> texto` (markdown do documento).
Sem autos (SYNC fora), o pacote sai com o aviso "sugestão sem leitura dos autos".
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata

from .controladoria_motor import achados as A
from .controladoria_motor import classificador as C

JANELA_DIAS = 30          # resposta 1: movimentações dos últimos 30 dias
JANELA_ACHADOS = 60       # achados: só movimentos dos 60 dias antes da publicação em diante
MAX_AUTOS = 15
MAX_DOCS_LIDOS = 12
TAM_TRECHO = 600


def _norm(s) -> str:
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', s).lower().strip()


def _iso(d) -> str:
    return str(d or '')[:10]


def _br(iso: str) -> str:
    return '%s/%s/%s' % (iso[8:10], iso[5:7], iso[:4]) if len(iso) >= 10 else iso


# ------------------------------------------------------------ 3. documentos citados
_RX_ID = re.compile(r'\bId\.?\s*:?\s*([0-9a-f]{7})\b', re.I)
_RX_FLS = re.compile(r'\bfls?\.?\s*(\d{1,5})(?:\s*[/\-a]\s*\d{1,5})?\b', re.I)
_RX_EVENTO = re.compile(r'\bevento\s*(\d{1,4})\b', re.I)


def documentos_citados(texto: str) -> list[dict]:
    """Id do PJe (7 caracteres hexadecimais), folhas do TJSP e eventos do eproc citados no texto."""
    out, vistos = [], set()
    for tipo, rx in (('id', _RX_ID), ('fls', _RX_FLS), ('evento', _RX_EVENTO)):
        for m in rx.finditer(texto or ''):
            ref = m.group(1).lower()
            if tipo == 'id' and not re.search(r'[a-f]', ref) and not re.search(r'\d', ref):
                continue
            if (tipo, ref) in vistos:
                continue
            vistos.add((tipo, ref))
            out.append({'tipo': tipo, 'ref': ref})
    return out


def _docs(autos):
    return sorted([a for a in autos or [] if a.get('tipo') == 'documento' and a.get('tem_markdown') and a.get('id')],
                  key=lambda a: _iso(a.get('data')), reverse=True)


def _trecho(texto, inicio=0):
    t = re.sub(r'\s+', ' ', texto[inicio:]).strip()
    return t[:TAM_TRECHO]


def localizar_documentos(citados, autos, ler_doc, limite=MAX_DOCS_LIDOS) -> list[dict]:
    """Para cada citação, procura o documento nos autos lendo o markdown dos mais recentes."""
    cache = {}

    def ler(item):
        i = item['id']
        if i not in cache:
            try:
                cache[i] = (ler_doc(i) if ler_doc else '') or ''
            except Exception:
                cache[i] = ''
        return cache[i]

    docs = _docs(autos)[:limite]
    out = []
    for c in citados or []:
        achado = None
        for d in docs:
            t = ler(d)
            if not t:
                continue
            if c['tipo'] == 'id':
                if re.search(r'\b%s\b' % re.escape(c['ref']), t, re.I):
                    achado = (d, _trecho(t))
            elif c['tipo'] == 'fls':
                m = re.search(r'\[P[aá]gina\s*%s\]' % re.escape(c['ref']), t, re.I)
                if m:
                    achado = (d, _trecho(t, m.end()))
            elif c['tipo'] == 'evento':
                if re.search(r'\bevento\s*%s\b' % re.escape(c['ref']), (d.get('nome') or '') + ' ' + t[:3000], re.I):
                    achado = (d, _trecho(t))
            if achado:
                break
        if achado:
            d, tr = achado
            out.append({**c, 'encontrado': True, 'doc_id': d['id'], 'nome': d.get('nome') or d.get('tipo_documento'),
                        'data': _iso(d.get('data')), 'trecho': tr, 'aviso': None})
        else:
            out.append({**c, 'encontrado': False, 'doc_id': None, 'nome': None, 'data': None, 'trecho': '',
                        'aviso': 'documento citado não encontrado no SYNC: conferir no PJe'})
    return out


# ------------------------------------------------------------ 1. para quem é a ordem
_IMPERATIVO = re.compile(
    r'intime-?se|intimem-?se|notifique-?se|manifeste-?(?:m-)?se|digam?\b|junte|juntar|apresente|apresentar|pague|pagar|'
    r'deposite|depositar|cumpra|cumprir|comprove|comprovar|ciencia|ao perit|a parte|as partes|especifiquem|indique|'
    r'informe|informar|regularize|regularizar|recolha|recolher|designo|providencie')
_ATIVO = re.compile(r'\b(?:reclamante|autor[a]?|exequente|requerente|embargante|agravante|recorrente)s?\b')
_PASSIVO = re.compile(r'\b(?:reclamad[ao]s?|re|reu|res|executad[ao]s?|requerid[ao]s?|embargad[ao]s?|agravad[ao]s?|recorrid[ao]s?)\b')


def _destinatario(frase_norm, nosso_polo):
    if re.search(r'\bperit[oa]s?\b', frase_norm):
        return 'perito'
    ativo, passivo = bool(_ATIVO.search(frase_norm)), bool(_PASSIVO.search(frase_norm))
    if re.search(r'\bas partes\b|\bpartes\b', frase_norm) or (ativo and passivo):
        return 'partes'
    if ativo or passivo:
        lado = 'ativo' if ativo else 'passivo'
        if not nosso_polo:
            return 'indefinido'
        return 'nosso' if lado == nosso_polo else 'contraria'
    if re.search(r'secretaria|expeca-?se|cite-?se|oficie-?se|remetam-?se', frase_norm):
        return 'secretaria'
    return 'indefinido'


def comandos(texto: str, nosso_polo: str | None) -> list[dict]:
    """As ordens do despacho, uma por frase, com o destinatário (nosso, contraria, partes, perito,
    secretaria, indefinido) e o prazo em dias quando a frase traz."""
    corpo = C._corpo(C._norm(texto))
    frases = [f.strip() for f in re.split(r'(?<=[.;])\s+', corpo) if f.strip()]
    out = []
    for f in frases:
        if not _IMPERATIVO.search(f) or len(f) < 12:
            continue
        out.append({'destinatario': _destinatario(f, nosso_polo), 'trecho': f[:300],
                    'prazo_dias': C._dias_do_texto(f)})
    return out


# ------------------------------------------------------------ 2. autos recentes
def _autos_recentes(autos, data_pub):
    try:
        ref = dt.date.fromisoformat(_iso(data_pub))
    except ValueError:
        ref = dt.date.today()
    ini = ref - dt.timedelta(days=JANELA_DIAS)
    itens = []
    for a in autos or []:
        try:
            d = dt.date.fromisoformat(_iso(a.get('data')))
        except ValueError:
            continue
        if d >= ini:
            itens.append(a)
    itens.sort(key=lambda a: _iso(a.get('data')), reverse=True)
    return [(_br(_iso(a.get('data'))), str(a.get('nome') or a.get('descricao') or a.get('tipo_documento') or ''))
            for a in itens[:MAX_AUTOS]]


def _desde(data_pub):
    try:
        ref = dt.date.fromisoformat(_iso(data_pub))
    except ValueError:
        ref = dt.date.today()
    return (ref - dt.timedelta(days=JANELA_ACHADOS)).isoformat()


_RX_VALOR = re.compile(r'([A-Za-zÀ-ú][^.;:\n]{0,40}?):?\s*R\$\s?([\d.]+,\d{2})')


def valores_citados(pacote) -> list[str]:
    """Item 7 e D13: os valores em reais lidos nos documentos que a publicacao cita (planilha, alvara), com o
    documento e a data. Vai para a tarefa de receita do financeiro. Uma linha por documento."""
    out = []
    for d in (pacote or {}).get('documentos') or []:
        if not d.get('encontrado') or 'R$' not in (d.get('trecho') or ''):
            continue
        vals = ['%s R$ %s' % (rot.strip().rstrip(':'), v) for rot, v in _RX_VALOR.findall(d['trecho'])][:6]
        if vals:
            out.append('%s (%s): %s' % (d.get('nome') or d['ref'], _br(d.get('data') or ''), '; '.join(vals)))
    return out


# ------------------------------------------------------------ entrada
def montar(intimacao: dict, titularidade: dict | None, autos, capa=None, ler_doc=None, irmas=None,
           classificacao: dict | None = None) -> dict:
    tit = titularidade or {}
    texto = intimacao.get('texto') or intimacao.get('resumo') or ''
    nosso_polo = tit.get('nosso_polo')
    sem_autos = autos is None
    citados = documentos_citados(texto)
    if sem_autos:
        docs = [{**c, 'encontrado': False, 'doc_id': None, 'nome': None, 'data': None, 'trecho': '',
                 'aviso': 'SYNC indisponível: documento não lido'} for c in citados]
        achados = []
    else:
        docs = localizar_documentos(citados, autos, ler_doc)
        nossos = [x for x in C._lista(tit.get('clientes')) or C._lista(tit.get('cliente')) if x]
        achados = A.detectar(autos, capa=capa, ler_doc=ler_doc, nossos=nossos, desde=_desde(intimacao.get('data')))
    regras = [e for e in ((classificacao or {}).get('evidencias') or []) if re.search(r'\bR[12]\b', e)]
    return {
        'versao': 1,
        'sem_autos': sem_autos,
        'aviso': 'sugestão sem leitura dos autos (SYNC indisponível)' if sem_autos else None,
        'nosso_polo': nosso_polo,
        'ordem': comandos(texto, nosso_polo),
        'autos_recentes': [] if sem_autos else _autos_recentes(autos, intimacao.get('data')),
        'documentos': docs,
        'achados': achados,
        'irmas': list(irmas or []),
        'regras': regras,
    }
