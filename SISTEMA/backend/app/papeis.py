"""Quem pode o quê na tela de Intimações (pacote de Intimações).

Regra: o prazo fatal processual só aparece para a coordenação (papéis 'titular' e 'revisora' da
juridico/equipe.json, e quem é admin no sistema). O resto da equipe vê o prazo interno. A regra vale no
backend: a resposta para os outros usuários já sai sem a data; esconder só na tela não basta.

Pessoas nunca ficam no código: os ids vêm da juridico/equipe.json (mesma fonte de `motor_tarefas.EQUIPE`).
Escritório solo: a titular ocupa todos os papéis e vê tudo. Quando a equipe crescer, basta apontar o papel
para a pessoa nova na equipe.json.
"""
from .juridico import equipe as _EQ


def _ids(*papeis):
    out = set()
    for p in papeis:
        i = _EQ.pessoa_do_papel(p).get('id')
        if i is not None:
            try:
                out.add(int(i))
            except (TypeError, ValueError):
                pass
    return frozenset(out)


TITULAR = _EQ.pessoa_do_papel('titular').get('id')
REVISORA = _EQ.pessoa_do_papel('revisora').get('id')
CONTROLADORIA = _EQ.pessoa_do_papel('controladoria_humana').get('id')
FINANCEIRO = _EQ.pessoa_do_papel('financeiro').get('id')

VE_FATAL = _ids('titular', 'revisora')
DECIDE_ACHADO = _ids('titular', 'revisora')
GERA_PECA = _ids('titular', 'revisora', 'producao', 'controladoria_humana')
VE_RELATORIO_CONFERIDAS = _ids('titular', 'revisora', 'controladoria_humana')
# quem modera o que esta em teste (liberar peca, aprovar analise, licoes da conferencia): a titular
MODERA = _ids('titular')


def _id(user):
    try:
        return int(getattr(user, 'id', None) if not isinstance(user, int) else user)
    except (TypeError, ValueError):
        return None


def _admin(user):
    return not isinstance(user, int) and getattr(user, 'papel', '') == 'admin'


def ve_fatal(user) -> bool:
    return _id(user) in VE_FATAL or _admin(user)


def decide_achado(user) -> bool:
    return _id(user) in DECIDE_ACHADO or _admin(user)


def gera_peca(user) -> bool:
    return _id(user) in GERA_PECA or _admin(user)


def ve_relatorio_conferidas(user) -> bool:
    return _id(user) in VE_RELATORIO_CONFERIDAS or _admin(user)


def modera(user) -> bool:
    return _id(user) in MODERA


# ---------------------------------------------------------------- filtros das respostas (itens 3 e 10)
import copy as _copy
import re as _re

# campos que guardam o fatal processual; o prazo_fatal_interno NAO entra (a equipe ve o interno)
_CAMPOS_FATAL = {'vencimento', 'data_fatal', 'prazo_fatal', 'vencimento_motor', 'vencimento_final', 'fatal_processual',
                 'data_fatal_sync'}
_OCULTO = '(só para a coordenação)'


def _datas_fatais(obj, achadas):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in _CAMPOS_FATAL and isinstance(v, str) and _re.match(r'\d{4}-\d{2}-\d{2}', v):
                achadas.add(v[:10])
            else:
                _datas_fatais(v, achadas)
    elif isinstance(obj, list):
        for v in obj:
            _datas_fatais(v, achadas)
    return achadas


def _limpar(obj, datas):
    """Zera os campos do fatal e apaga a mesma data escrita nos textos (ISO e dd/mm/aaaa). Uma data igual a
    um fatal processual, num campo que nao e de fatal (o interno, por exemplo), fica: so o texto e limpo."""
    if isinstance(obj, dict):
        # as `datas` do SYNC sao {"id": "fatal", "valor": "AAAA-MM-DD"}; a entrada do fatal sai sempre, e qualquer
        # outra com o valor igual a um fatal desta publicacao tambem
        if 'valor' in obj:
            rotulo = str(obj.get('id') or obj.get('tipo') or '').strip().lower()
            if rotulo in ('fatal', 'prazo_fatal', 'fim_prazo', 'data_fatal') or str(obj.get('valor') or '')[:10] in datas:
                obj = dict(obj, valor=None)
        return {k: (None if k in _CAMPOS_FATAL else _limpar(v, datas)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_limpar(v, datas) for v in obj]
    if isinstance(obj, str) and len(obj) > 10:
        for d in datas:
            obj = obj.replace(d, _OCULTO).replace('%s/%s/%s' % (d[8:10], d[5:7], d[:4]), _OCULTO)
            # tambem a forma curta "20/11" (sem ano), so quando nao e o comeco de outra data
            obj = _re.sub(r'(?<![\d/])%s/%s(?![\d/])' % (d[8:10], d[5:7]), _OCULTO, obj)
        return obj
    return obj


def sem_fatal(obj, user):
    """Copia sem o fatal processual para quem nao e da coordenacao; o original nunca muda."""
    if ve_fatal(user):
        return obj
    datas = _datas_fatais(obj, set())
    return _limpar(_copy.deepcopy(obj), datas)


def sem_fatal_de(obj, user, referencia):
    """Texto que nao traz os campos do fatal (leitura do processo, analise da IA), mas pode ter a data escrita:
    apaga as datas fatais da publicacao `referencia`. Sem referencia, nao ha o que apagar."""
    if ve_fatal(user) or not referencia:
        return obj
    datas = _datas_fatais(referencia, set())
    return _limpar(_copy.deepcopy(obj), datas) if datas else obj


def filtrar_intimacoes(itens, user):
    """Publicacao por publicacao: a data apagada nos textos e so o fatal da propria publicacao (a audiencia de
    outra publicacao no mesmo dia continua visivel). Aceita a lista ou o dict {'intimacoes': [...]}."""
    if ve_fatal(user):
        return itens
    if isinstance(itens, dict) and isinstance(itens.get('intimacoes'), list):
        d = dict(itens)
        d['intimacoes'] = [sem_fatal(i, user) for i in itens['intimacoes']]
        return d
    if isinstance(itens, list):
        return [sem_fatal(i, user) for i in itens]
    return sem_fatal(itens, user)


def filtrar_fechamento(resp, user):
    return sem_fatal(resp, user)


def filtrar_resumo(resumo, user, acesso_financeiro=False):
    """Historico do processo: sem o fatal para a equipe, sem tarefa privada de outra pessoa e sem o
    financeiro para quem nao tem acesso_financeiro."""
    r = dict(resumo or {})
    uid = _id(user)
    r['tarefas'] = [t for t in (r.get('tarefas') or [])
                    if not t.get('privada') or uid in (t.get('responsaveis_ids') or [])]
    fin = r.pop('financeiro', None)
    # o vencimento das receitas nao e prazo fatal; o financeiro sai do filtro e volta inteiro
    out = sem_fatal(r, user)
    if acesso_financeiro and fin is not None:
        out = dict(out, financeiro=fin)
    return out
