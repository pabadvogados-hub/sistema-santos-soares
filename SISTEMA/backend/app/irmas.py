"""Publicações irmãs (item 4 do pacote de Intimações, respostas 6 e 7 da seção 10.1).

O DJEN manda uma cópia por intimado: a mesma decisão chega duas ou três vezes no mesmo processo. Irmãs são
publicações do mesmo processo, com o mesmo ato e até 3 dias úteis de diferença (decisão diferente no mesmo processo não pode sumir do alarme).
A tela mostra na irmã a tarefa que a primeira já abriu ("tarefa da 1ª: TIPO · interno dd/mm") e oferece o botão "Mesma providência, dar ciência". O sistema
não dá ciência sozinho: a pessoa clica.
"""
from __future__ import annotations

import datetime as dt

from .controladoria_motor import feriados as FER

JANELA_UTEIS = 3


def _dia(it):
    try:
        return dt.date.fromisoformat(str(it.get('data') or '')[:10])
    except ValueError:
        return None


def _uteis_entre(a, b):
    """Dias úteis (calendário interno) depois de a até b, contando b."""
    if a > b:
        a, b = b, a
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        if FER.dia_util_interno(d):
            n += 1
    return n


def _ato(it, motor):
    m = (motor or {}).get(it.get('id')) or it.get('motor') or {}
    return str(m.get('ato') or '').strip().upper() or None


def agrupar(intims, motor=None):
    """{id: {'primeira': id_mais_antiga, 'irmas': [ids das outras]}} só para quem tem irmã. Mesmo processo e mesmo
    ato (do mapa `motor` ou da ficha da própria publicação); sem ato conhecido, não agrupa."""
    por_proc = {}
    for it in intims or []:
        ato = _ato(it, motor)
        if it.get('id') and it.get('processo') and _dia(it) and ato:
            por_proc.setdefault((it['processo'], ato), []).append(it)
    out = {}
    for itens in por_proc.values():
        if len(itens) < 2:
            continue
        itens = sorted(itens, key=lambda i: (_dia(i), i['id']))
        for it in itens:
            outras = [o for o in itens if o is not it and _uteis_entre(_dia(it), _dia(o)) <= JANELA_UTEIS]
            if outras:
                grupo = sorted([it] + outras, key=lambda i: (_dia(i), i['id']))
                out[it['id']] = {'primeira': grupo[0]['id'], 'irmas': [o['id'] for o in outras]}
    return out


def tarefas_da(c, intimacao_id):
    """Tarefas vivas abertas por uma intimação, inclusive as de etapa repetida (origem_ref '<id>:e<n>')."""
    ref = str(int(intimacao_id))
    try:
        rows = c.execute("SELECT id, tipo, status, prazo_interno FROM tarefas WHERE origem IN ('motor','intimacao') "
                         "AND (origem_ref=? OR origem_ref LIKE ?) AND COALESCE(status,'') != 'cancelada' "
                         "AND COALESCE(privada,0)=0 ORDER BY id", (ref, ref + ':%')).fetchall()
    except Exception:
        return []
    return [{'id': r[0], 'tipo': r[1], 'status': r[2], 'prazo_interno': r[3]} for r in rows]


def rotulo(tarefas):
    if not tarefas:
        return None
    t = tarefas[0]
    pi = str(t.get('prazo_interno') or '')[:10]
    interno = (' · interno %s/%s' % (pi[8:10], pi[5:7])) if len(pi) == 10 else ''
    return 'tarefa da 1ª: %s%s' % (t['tipo'], interno)
