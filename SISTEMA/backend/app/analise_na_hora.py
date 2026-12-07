"""Análise da decisão e análise processual na hora (item 16 do pacote de Intimações, respostas 23 a 25).

A análise sai na própria tela, pela IA do plano Max, com a publicação, o pacote do processo (autos do SYNC) e a
memória de conferência. Fica no histórico do processo. Não vira tarefa sozinha. É a skill nova "análise da decisão",
montada a partir da triagem das skills de embargos e de recurso ordinário (o que cabe, vício real ou inconformismo,
capítulos recorríveis, risco e custo).

Regras: só a titular (papel 'titular' da juridico/equipe.json) usa até aprovar as 3 primeiras análises reais; depois
a equipe também. Teto de 20 por dia. Sem rede aqui: a IA chega como `perguntar(prompt, sistema) -> texto`.
"""
from __future__ import annotations

import datetime as dt
import time

from . import papeis as PAP
from . import sugestao_leitura as SL

TETO_DIA = 20
APROVACOES_PARA_LIBERAR = 3

PARTES = {
    'decisao': ('O QUE FOI DECIDIDO', 'ONDE A DECISÃO ERRA', 'O QUE CABE', 'RISCO E CUSTO', 'RECOMENDAÇÃO'),
    'processual': ('FASE', 'LINHA DO TEMPO', 'VALORES', 'RISCOS', 'PRÓXIMOS ATOS'),
}
TITULO = {'decisao': 'Análise da decisão', 'processual': 'Análise processual'}

SISTEMA = (
    "Faz a análise que a advogada responsável pediria antes de decidir: com base legal, sem achismo, sem inventar. O que não está "
    "na publicação nem no pacote do processo, você diz que precisa conferir nos autos. Para embargos de declaração, "
    "separe vício real (omissão, contradição, obscuridade, erro material) de inconformismo e lembre o risco de multa. "
    "Para recurso, diga os capítulos recorríveis, o recurso cabível, o prazo e o preparo (custas e depósito). "
    "Escreva em português correto, frases curtas, sem travessão, sem markdown, sem asterisco. Cada parte começa com o "
    "título dela em maiúsculas, numa linha própria. Não calcule a data do prazo: diga o prazo em dias e de que ato conta."
)


def garantir(c):
    c.execute('CREATE TABLE IF NOT EXISTS intim_analises (id INTEGER PRIMARY KEY AUTOINCREMENT, intimacao_id INTEGER, '
              'processo TEXT, tipo TEXT, texto TEXT, por TEXT, dia TEXT, criado_em REAL, aprovada_por INTEGER, aprovada_em REAL)')
    c.execute('CREATE TABLE IF NOT EXISTS intim_analise_config (chave TEXT PRIMARY KEY, valor TEXT)')


def _hoje(hoje):
    return str(hoje or dt.date.today().isoformat())[:10]


def liberada_equipe(c) -> bool:
    garantir(c)
    r = c.execute("SELECT valor FROM intim_analise_config WHERE chave='liberada_equipe'").fetchone()
    return bool(r and r[0] == '1')


def conferir(c, usuario_id, hoje=None):
    garantir(c)
    if not PAP.modera(usuario_id) and not liberada_equipe(c):
        raise PermissionError('A análise na hora está em teste: só a advogada titular usa até aprovar as 3 primeiras.')
    n = c.execute('SELECT COUNT(*) FROM intim_analises WHERE dia=?', (_hoje(hoje),)).fetchone()[0]
    if n >= TETO_DIA:
        raise PermissionError('Teto de %d análises por dia atingido.' % TETO_DIA)


def montar_prompt(intimacao, titularidade, pacote, tipo, mem=None) -> str:
    if tipo not in PARTES:
        raise ValueError('tipo de análise: decisao ou processual')
    tit = titularidade or {}
    pedido = ('Faça a %s, nesta ordem e com estes títulos: %s.' % (TITULO[tipo].lower(), ', '.join(PARTES[tipo])))
    if tipo == 'processual':
        pedido += ' Olhe o processo inteiro pelo que o pacote mostra, não só esta publicação.'
    return '\n\n'.join(x for x in (
        'MEMÓRIA DE CONFERÊNCIA DO ESCRITÓRIO:\n' + (mem if mem is not None else SL.memoria()),
        pedido,
        'PROCESSO %s (%s). Nosso cliente: %s (polo %s). Parte adversa: %s.' % (
            intimacao.get('processo'), intimacao.get('tribunal'), tit.get('cliente') or 'não identificado',
            tit.get('nosso_polo') or 'não informado', tit.get('parte_adversa') or 'não informada'),
        SL._pacote_texto(pacote),
        'TEOR DA PUBLICAÇÃO:\n' + str(intimacao.get('texto') or intimacao.get('resumo') or '')[:12000],
    ) if x)


def gerar(c, intimacao, titularidade, pacote, tipo, por, perguntar, mem=None, hoje=None):
    """Chama a IA (pode levar 1 a 2 minutos), grava e devolve {'id', 'tipo', 'titulo', 'texto'}."""
    garantir(c)
    texto = (perguntar(montar_prompt(intimacao, titularidade, pacote, tipo, mem), SL.persona() + SISTEMA) or '').strip()
    if not texto:
        raise RuntimeError('a IA não devolveu a análise')
    cur = c.execute('INSERT INTO intim_analises (intimacao_id, processo, tipo, texto, por, dia, criado_em) VALUES (?,?,?,?,?,?,?)',
                    (intimacao.get('id'), intimacao.get('processo'), tipo, texto, por, _hoje(hoje), time.time()))
    c.commit()
    return {'id': cur.lastrowid, 'tipo': tipo, 'titulo': TITULO[tipo], 'texto': texto}


def listar(c, intimacao_id):
    garantir(c)
    cur = c.execute('SELECT id, tipo, texto, por, criado_em, aprovada_por FROM intim_analises WHERE intimacao_id=? ORDER BY id DESC',
                    (intimacao_id,))
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def aprovar(c, analise_id, usuario_id):
    """A titular aprova as primeiras; na 3a aprovação, a análise fica liberada para a equipe."""
    if not PAP.modera(usuario_id):
        raise PermissionError('Só a advogada titular aprova as análises de teste.')
    garantir(c)
    c.execute('UPDATE intim_analises SET aprovada_por=?, aprovada_em=? WHERE id=?', (usuario_id, time.time(), analise_id))
    n = c.execute('SELECT COUNT(*) FROM intim_analises WHERE aprovada_por IS NOT NULL').fetchone()[0]
    if n >= APROVACOES_PARA_LIBERAR:
        c.execute("INSERT OR REPLACE INTO intim_analise_config (chave, valor) VALUES ('liberada_equipe', '1')")
    c.commit()
    return {'aprovadas': n, 'liberada_equipe': liberada_equipe(c)}
