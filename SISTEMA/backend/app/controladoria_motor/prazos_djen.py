"""Controle de prazos pelo DJEN (contrato, item d): publicacao -> prazo -> Infinitum + Google Agenda -> resumo.

Fluxo de cada comunicacao lida no DJEN pela OAB da advogada:
  1. normalizar()  : item cru da Comunica API -> dict da controladoria
  2. analisar()    : classificador (ato, dias, trilha, titularidade) + prazos_tribunal (termo final pelo
                     calendario do tribunal e vencimento interno 2 dias antes, recuando para dia util)
  3. processar()   : para cada prazo nosso, 1 card no Infinitum (sistema_juridico) com 1 tarefa por prazo
                     (due_date = vencimento interno) e 1 evento de dia inteiro no Google Agenda no vencimento
                     interno. Idempotente: o estado (SQLite) guarda o que ja foi lancado e o evento tem id
                     deterministico; rodar de novo no dia seguinte nao duplica.
  4. texto_resumo(): resumo diario para a advogada (WhatsApp; e-mail opcional).

Tudo sai marcado PARA CONFERENCIA: o calculo e automatico e a responsabilidade tecnica e da advogada.
Nenhuma IA calcula data. Este modulo nao chama rede sozinho: quem chama injeta o juridico (adaptador) e a agenda.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from . import classificador as C
from . import prazos_tribunal as PT

ESTADO_PADRAO = Path(__file__).resolve().parents[2] / 'prazos_djen.db'
MARCA = 'PARA CONFERENCIA'
RODAPE = ('Calculo automatico para conferencia. A responsabilidade tecnica pelo prazo e da advogada; '
          'confira o teor da publicacao antes de agir.')

# Juizados (Lei 9.099/1995): o catalogo e de vara comum; aqui so os ajustes com base legal certa.
_AJUSTE_JUIZADO = {
    'APELACAO': ('RECURSO INOMINADO', 10, 'Lei 9.099/1995 art. 42'),
    'CONTRARRAZOES DE APELACAO': ('CONTRARRAZOES AO RECURSO INOMINADO', 10, 'Lei 9.099/1995 art. 42, par. 2o'),
}


# ---------------------------------------------------------------- util
def _data(v) -> date | None:
    return PT._como_data(v)


def _br(v) -> str:
    d = _data(v)
    return d.strftime('%d/%m/%Y') if d else '-'


def _sem_acento(s) -> str:
    import unicodedata
    return unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()


def oabs_texto(oabs) -> str:
    return ', '.join('OAB/%s %s' % (uf, num) for num, uf in (oabs or [])) or 'OAB'


# ---------------------------------------------------------------- 1. normalizar
def normalizar(item: dict) -> dict:
    partes = [(d.get('nome') or '', (d.get('polo') or '').upper()) for d in (item.get('destinatarios') or [])]
    advs = []
    for a in item.get('destinatarioadvogados') or []:
        adv = a.get('advogado') or {}
        advs.append({'nome': adv.get('nome'), 'oab': re.sub(r'\D', '', str(adv.get('numero_oab') or '')),
                     'uf': str(adv.get('uf_oab') or '').upper()})
    return {
        'id': item.get('id'),
        'processo': item.get('numeroprocessocommascara') or item.get('numero_processo') or '',
        'tribunal': PT.sigla_tribunal(item.get('siglaTribunal') or ''),
        'orgao': item.get('nomeOrgao') or '',
        'classe': item.get('nomeClasse') or '',
        'tipo_comunicacao': item.get('tipoComunicacao') or '',
        'tipo_documento': item.get('tipoDocumento') or '',
        'data': str(item.get('data_disponibilizacao') or '')[:10],
        'texto': (item.get('texto') or '').strip(),
        'link': item.get('link') or '',
        'partes': partes,
        'advogados': advs,
        'cancelada': bool(item.get('data_cancelamento') or item.get('motivo_cancelamento')),
    }


def _titularidade(n: dict) -> dict:
    """Pela OAB a comunicacao chega enderecada as partes que a advogada representa (destinatarios)."""
    polos = {p for _, p in n['partes'] if p in ('A', 'P')}
    nomes = [nome for nome, _ in n['partes'] if nome]
    tit = {'clientes': nomes, 'cliente': nomes[0] if nomes else None}
    if len(polos) == 1:
        tit['nosso_polo'] = 'ativo' if 'A' in polos else 'passivo'
    return tit


def chave_publicacao(n: dict) -> str:
    return 'djen:%s' % n['id']


def chave_prazo(n: dict, ato: str) -> str:
    return 'djen:%s:%s' % (n['id'], re.sub(r'[^A-Z0-9]+', '_', _sem_acento(ato).upper()).strip('_'))


# ---------------------------------------------------------------- 2. analisar
def analisar(item: dict, hoje=None) -> dict:
    n = item if item.get('_normalizado') else dict(normalizar(item), _normalizado=True)
    hoje = _data(hoje) or date.today()
    tit = _titularidade(n)
    cls = C.classificar({'processo': n['processo'], 'tribunal': n['tribunal'], 'orgao': n['orgao'],
                         'texto': n['texto'], 'data': n['data'], 'requer_manifestacao': False}, tit)
    ramo = PT.ramo(n['tribunal'], n['orgao'], n['classe'])
    # os avisos de calendario do motor geral nao valem aqui: as datas sao refeitas pelo calendario do tribunal
    avisos = [x for x in dict.fromkeys(cls.get('avisos') or [])
              if not x.startswith(('UF nao identificada', 'Comarca nao identificada', 'Intimacao na suspensao'))
              and 'ponto facultativo' not in x]
    prazos = []
    for p in cls.get('prazos') or []:
        if p.get('compromisso'):
            continue
        ato, dias, base = p.get('ato'), p.get('dias'), p.get('base_legal')
        if ramo in ('jec', 'jef') and ato in _AJUSTE_JUIZADO:
            novo, d2, b2 = _AJUSTE_JUIZADO[ato]
            avisos.append('Juizado: %s trocado por %s (%d dias, %s)' % (ato, novo, d2, b2))
            ato, dias, base = novo, d2, b2
        calc = PT.calcular(n['data'], dias, n['tribunal'], n['orgao'], n['classe'],
                           p.get('contagem') or 'uteis', hoje=hoje)
        prazos.append({'ato': ato, 'dias': dias, 'contagem': p.get('contagem') or 'uteis', 'base_legal': base,
                       'fatal': bool(p.get('fatal')), 'paralelo': bool(p.get('paralelo')),
                       'publicacao': calc.get('publicacao'), 'inicio': calc.get('inicio_contagem'),
                       'termo_final': calc.get('termo_final'), 'vencimento_interno': calc.get('vencimento_interno'),
                       'fundamento': calc.get('fundamento'), 'dias_nao_uteis': calc.get('dias_nao_uteis') or [],
                       'avisos': calc.get('avisos') or [], 'chave': chave_prazo(n, ato)})
    if ramo in ('jec', 'jef') and cls.get('ato') in ('RECURSO ESPECIAL / EXTRAORDINARIO', 'RECURSO DE REVISTA'):
        avisos.append('Juizado: o recurso cabivel contra acordao de Turma Recursal nao e decidido pelo catalogo; conferir.')
    trilha = cls.get('trilha')
    titular = cls.get('titularidade')
    if n['cancelada']:
        situacao = 'cancelada'
    elif titular == 'CONTRARIA':
        situacao = 'parte_contraria'
    elif trilha in ('PECA', 'MEIO') and any(p['termo_final'] for p in prazos):
        situacao = 'prazo'
    elif trilha in ('PECA', 'MEIO'):
        situacao = 'definir_prazo'     # tem providencia, mas o prazo nao saiu do texto
    else:
        situacao = 'ciencia'
    return {'publicacao': n, 'ato': cls.get('ato'), 'trilha': trilha, 'titularidade': titular, 'ramo': ramo,
            'confianca': cls.get('confianca'), 'prazos': prazos, 'audiencia': cls.get('audiencia'),
            'avisos': avisos, 'evidencias': cls.get('evidencias') or [], 'situacao': situacao,
            'chave': chave_publicacao(n)}


# ---------------------------------------------------------------- 3. payloads
def _cliente(a) -> str:
    nomes = [nome for nome, _ in a['publicacao']['partes'] if nome]
    return '; '.join(nomes[:3])


def _avisos_do(a, p=None) -> list:
    return list(dict.fromkeys((a.get('avisos') or []) + ((p or {}).get('avisos') or [])))


def dados_card(a: dict, hoje=None) -> dict:
    """Titulo, campos (por apelido), texto e data para sistema_juridico.criar_tarefa."""
    n = a['publicacao']
    hoje = _data(hoje) or date.today()
    validos = [p for p in a['prazos'] if p.get('vencimento_interno')]
    principal = min(validos, key=lambda p: p['vencimento_interno']) if validos else None
    if principal:
        titulo = '%s | %s | interno %s' % (principal['ato'], n['processo'], _br(principal['vencimento_interno']))
        data = max(_data(principal['vencimento_interno']), hoje).isoformat()
    else:
        titulo = 'DEFINIR PRAZO | %s' % n['processo']
        data = PT.proximo_dia_util(hoje, n['tribunal'], '', incluir_hoje=True).isoformat()
    linhas = ['%s - calculo automatico. Publicacao DJEN de %s (%s, %s).' % (MARCA, _br(n['data']), n['tribunal'],
                                                                          n['orgao'])]
    for p in a['prazos']:
        if p.get('termo_final'):
            linhas.append('%s: %s dias %s (%s) | termo final %s | vencimento interno %s' % (
                p['ato'], p['dias'], p['contagem'], p['fundamento'], _br(p['termo_final']),
                _br(p['vencimento_interno'])))
        else:
            linhas.append('%s: prazo nao identificado no texto - definir.' % p['ato'])
    if not a['prazos']:
        linhas.append('Ato: %s. Prazo nao identificado no texto - abrir a publicacao e definir.' % a['ato'])
    for av in _avisos_do(a, principal):
        linhas.append('Aviso: %s' % av)
    texto = '\n'.join(linhas)
    campos = {
        'PROCESSO': n['processo'], 'CLIENTE': _cliente(a), 'ATO': principal['ato'] if principal else a['ato'],
        'TRIBUNAL': ('%s - %s' % (n['tribunal'], n['orgao']))[:250], 'DISPONIBILIZACAO': n['data'],
        'TERMO_FINAL': principal['termo_final'] if principal else None,
        'VENCIMENTO_INTERNO': principal['vencimento_interno'] if principal else None,
        'FUNDAMENTO': principal['fundamento'] if principal else None, 'LINK': n['link'],
        'STATUS': MARCA, 'OBSERVACOES': texto, 'CHAVE': a['chave'],
    }
    return {'titulo': titulo, 'campos': campos, 'texto': texto, 'data': data, 'principal': principal}


def id_evento(chave: str) -> str:
    """Id deterministico aceito pelo Google (base32hex: 0-9 a-v, 5 a 1024 caracteres)."""
    return 'djen' + hashlib.sha1(chave.encode('utf-8')).hexdigest()     # so 0-9 a-v: 'djen' + hex


def corpo_evento(a: dict, p: dict, convidados=None, hoje=None) -> dict:
    """Evento de dia inteiro no VENCIMENTO INTERNO (2 dias antes do termo final)."""
    n = a['publicacao']
    hoje = _data(hoje) or date.today()
    dia = max(_data(p['vencimento_interno']), hoje)
    desc = ['%s - prazo calculado automaticamente a partir do DJEN.' % MARCA,
            'Processo: %s' % n['processo'],
            'Tribunal/orgao: %s - %s' % (n['tribunal'], n['orgao']),
            'Ato: %s (%s dias %s)' % (p['ato'], p['dias'], p['contagem']),
            'Disponibilizacao: %s | publicacao: %s | inicio: %s' % (_br(n['data']), _br(p['publicacao']), _br(p['inicio'])),
            'TERMO FINAL: %s' % _br(p['termo_final']),
            'Vencimento interno (2 dias antes): %s' % _br(p['vencimento_interno']),
            'Fundamento: %s' % p['fundamento']]
    for x in p.get('dias_nao_uteis') or []:
        desc.append('Dia nao util considerado: %s (%s)' % (_br(x['data']), x['motivo']))
    for av in _avisos_do(a, p):
        desc.append('Aviso: %s' % av)
    if n['link']:
        desc.append('Publicacao: %s' % n['link'])
    desc.append(RODAPE)
    corpo = {
        'id': id_evento(p['chave']),
        'summary': 'PRAZO INTERNO | %s | %s (termo %s)' % (p['ato'], n['processo'], _br(p['termo_final'])),
        'description': '\n'.join(desc),
        'start': {'date': dia.isoformat()},
        'end': {'date': (dia + timedelta(days=1)).isoformat()},
        'transparency': 'transparent',
        'reminders': {'useDefault': False, 'overrides': [{'method': 'popup', 'minutes': 24 * 60},
                                                         {'method': 'email', 'minutes': 24 * 60}]},
        'extendedProperties': {'private': {'chave_prazo': p['chave'], 'termo_final': p['termo_final']}},
    }
    if convidados:
        corpo['attendees'] = [{'email': e} for e in convidados]
    return corpo


# ---------------------------------------------------------------- estado (idempotencia)
class Estado:
    def __init__(self, caminho=None):
        self.caminho = str(caminho or PT.env('PRAZOS_ESTADO_DB') or ESTADO_PADRAO)
        self.con = sqlite3.connect(self.caminho, timeout=30)
        self.con.row_factory = sqlite3.Row
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS djen_publicacoes(
                chave TEXT PRIMARY KEY, comunicacao_id TEXT, processo TEXT, disponibilizacao TEXT,
                situacao TEXT, ato TEXT, card_id TEXT, analise TEXT, visto_em REAL, lancado_em REAL);
            CREATE TABLE IF NOT EXISTS djen_prazos(
                chave TEXT PRIMARY KEY, publicacao TEXT, processo TEXT, ato TEXT, termo_final TEXT,
                vencimento_interno TEXT, card_id TEXT, tarefa_ok INTEGER DEFAULT 0, evento_id TEXT,
                criado_em REAL, atualizado_em REAL);
            CREATE TABLE IF NOT EXISTS djen_resumos(dia TEXT PRIMARY KEY, enviado_em REAL, destino TEXT, texto TEXT);
        """)

    def publicacao(self, chave):
        return self.con.execute('SELECT * FROM djen_publicacoes WHERE chave=?', (chave,)).fetchone()

    def prazo(self, chave):
        return self.con.execute('SELECT * FROM djen_prazos WHERE chave=?', (chave,)).fetchone()

    def gravar_publicacao(self, a, card_id=None, lancado=False):
        n = a['publicacao']
        atual = self.publicacao(a['chave'])
        self.con.execute(
            'INSERT OR REPLACE INTO djen_publicacoes VALUES(?,?,?,?,?,?,?,?,?,?)',
            (a['chave'], str(n['id']), n['processo'], n['data'], a['situacao'], a['ato'],
             card_id or (atual['card_id'] if atual else None), json.dumps(_enxuta(a), ensure_ascii=False),
             atual['visto_em'] if atual else time.time(),
             time.time() if lancado else (atual['lancado_em'] if atual else None)))
        self.con.commit()

    def gravar_prazo(self, a, p, card_id=None, tarefa_ok=None, evento_id=None):
        atual = self.prazo(p['chave'])
        self.con.execute(
            'INSERT OR REPLACE INTO djen_prazos VALUES(?,?,?,?,?,?,?,?,?,?,?)',
            (p['chave'], a['chave'], a['publicacao']['processo'], p['ato'], p['termo_final'], p['vencimento_interno'],
             card_id or (atual['card_id'] if atual else None),
             int(tarefa_ok if tarefa_ok is not None else (atual['tarefa_ok'] if atual else 0)),
             evento_id or (atual['evento_id'] if atual else None),
             atual['criado_em'] if atual else time.time(), time.time()))
        self.con.commit()

    def proximos(self, hoje, dias=7):
        fim = (hoje + timedelta(days=dias)).isoformat()
        return self.con.execute(
            'SELECT * FROM djen_prazos WHERE vencimento_interno BETWEEN ? AND ? ORDER BY vencimento_interno',
            (hoje.isoformat(), fim)).fetchall()

    def resumo_enviado(self, dia):
        return self.con.execute('SELECT 1 FROM djen_resumos WHERE dia=?', (str(dia),)).fetchone() is not None

    def marcar_resumo(self, dia, destino, texto):
        self.con.execute('INSERT OR REPLACE INTO djen_resumos VALUES(?,?,?,?)', (str(dia), time.time(), destino, texto))
        self.con.commit()

    def ultimas(self, limite=50):
        return [dict(r) for r in self.con.execute(
            'SELECT chave, processo, disponibilizacao, situacao, ato, card_id FROM djen_publicacoes '
            'ORDER BY visto_em DESC LIMIT ?', (int(limite),))]


def _enxuta(a):
    n = a['publicacao']
    return {'processo': n['processo'], 'tribunal': n['tribunal'], 'orgao': n['orgao'], 'data': n['data'],
            'ato': a['ato'], 'situacao': a['situacao'], 'link': n['link'],
            'prazos': [{k: p.get(k) for k in ('ato', 'dias', 'termo_final', 'vencimento_interno', 'fundamento')}
                       for p in a['prazos']], 'avisos': a['avisos'][:8]}


# ---------------------------------------------------------------- 3b. processar
def processar(itens, juridico, agenda=None, estado=None, executar=False, hoje=None, convidados=None):
    """Analisa e lanca. `juridico` = adaptador (sistema_juridico.atual()); `agenda` = objeto com
    criar(corpo) -> {'id', 'ja_existia'} (ou None para nao lancar na agenda). Devolve o relatorio do dia."""
    hoje = _data(hoje) or date.today()
    estado = estado or Estado()
    rel = {'dia': hoje.isoformat(), 'lidas': 0, 'novas': 0, 'analises': [], 'lancados': [], 'erros': [],
           'executar': executar}
    vistos = set()
    for item in itens:
        n = normalizar(item)
        if n['id'] in vistos:
            continue
        vistos.add(n['id'])
        rel['lidas'] += 1
        a = analisar(dict(n, _normalizado=True), hoje)
        ja = estado.publicacao(a['chave'])
        a['nova'] = ja is None
        rel['novas'] += int(a['nova'])
        rel['analises'].append(a)
        if a['situacao'] not in ('prazo', 'definir_prazo'):
            if executar:
                estado.gravar_publicacao(a)
            continue
        # ---- card + tarefas no Infinitum (via adaptador)
        dc = dados_card(a, hoje)
        card_id = ja['card_id'] if ja else None
        ja_lancado = bool(ja and ja['lancado_em'])
        lanc = {'chave': a['chave'], 'processo': a['publicacao']['processo'], 'titulo': dc['titulo'],
                'card': None, 'eventos': [], 'tarefas': []}
        if not ja_lancado:
            r = juridico.criar_tarefa(a['publicacao']['processo'], 'PRAZO', None, dc['texto'], dc['data'],
                                      titulo=dc['titulo'], campos=dc['campos'], quadro='prazos', chave=a['chave'],
                                      titulo_tarefa='%s - %s' % (dc['principal']['ato'] if dc['principal'] else 'DEFINIR PRAZO',
                                                                 a['publicacao']['processo']),
                                      executar=executar)
            lanc['card'] = r
            card_id = r.get('card_id') or r.get('externo')
            if not r.get('ok'):
                rel['erros'].append('Infinitum %s: %s' % (a['publicacao']['processo'], r.get('motivo')))
            if r.get('aviso'):
                rel['erros'].append('Infinitum %s: %s' % (a['publicacao']['processo'], r['aviso']))
            # prazos extras (ex.: ED aberto junto com a sentenca) viram tarefas extras no mesmo card
            extras = [p for p in a['prazos'] if p.get('vencimento_interno') and p is not dc['principal']]
            if extras and hasattr(juridico, 'cli') and card_id and executar and r.get('ok'):
                pop, _ = juridico._quadro('prazos')
                for p in extras:
                    try:
                        juridico.cli.criar_tarefa_no_card(pop, card_id, '%s - %s' % (p['ato'], a['publicacao']['processo']),
                                                          max(_data(p['vencimento_interno']), hoje).isoformat(),
                                                          descricao='Termo final %s' % _br(p['termo_final']))
                        lanc['tarefas'].append(p['ato'])
                    except Exception as e:  # noqa: BLE001
                        rel['erros'].append('Infinitum tarefa %s: %s' % (p['ato'], e))
        else:
            lanc['card'] = {'ok': True, 'reaproveitado': True, 'card_id': card_id}
        if executar and not ja_lancado:
            estado.gravar_publicacao(a, card_id=card_id, lancado=bool(lanc['card'].get('ok')))
        # ---- eventos no Google Agenda (1 por prazo com data)
        for p in a['prazos']:
            if not p.get('vencimento_interno'):
                continue
            reg = estado.prazo(p['chave'])
            corpo = corpo_evento(a, p, convidados, hoje)
            ev = {'chave': p['chave'], 'corpo': corpo, 'id': reg['evento_id'] if reg else None}
            if reg and reg['evento_id']:
                ev['ja_existia'] = True
            elif agenda is not None and executar:
                try:
                    resp = agenda.criar(corpo)
                    ev.update(id=resp.get('id'), ja_existia=bool(resp.get('ja_existia')))
                except Exception as e:  # noqa: BLE001
                    rel['erros'].append('Agenda %s: %s' % (p['chave'], e))
            lanc['eventos'].append(ev)
            if executar:
                estado.gravar_prazo(a, p, card_id=card_id, tarefa_ok=bool(card_id), evento_id=ev.get('id'))
        rel['lancados'].append(lanc)
    return rel


# ---------------------------------------------------------------- 4. resumo
def texto_resumo(rel: dict, oabs=None, proximos=None) -> str:
    dia = _data(rel['dia'])
    novas = [a for a in rel['analises'] if a.get('nova', True)]
    com_prazo = [a for a in novas if a['situacao'] == 'prazo']
    definir = [a for a in novas if a['situacao'] == 'definir_prazo']
    outras = [a for a in novas if a['situacao'] not in ('prazo', 'definir_prazo')]
    L = ['*Prazos do dia - %s* (%s)' % (_br(dia), MARCA.lower()),
         'DJEN (%s): %d publicacao(oes) nova(s) | com prazo: %d | definir prazo: %d | sem prazo nosso: %d'
         % (oabs_texto(oabs), len(novas), len(com_prazo), len(definir), len(outras))]
    if com_prazo:
        L += ['', '*PRAZOS LANCADOS*']
        for i, a in enumerate(sorted(com_prazo, key=lambda x: min(p['vencimento_interno'] or '9' for p in x['prazos'])), 1):
            n = a['publicacao']
            L.append('%d) %s - %s, %s' % (i, n['processo'], n['tribunal'], n['orgao']))
            for p in a['prazos']:
                if p.get('termo_final'):
                    L.append('   %s: %s dias %s | termo final *%s* | interno *%s*' % (
                        p['ato'], p['dias'], p['contagem'], _br(p['termo_final']), _br(p['vencimento_interno'])))
            for av in _avisos_do(a, a['prazos'][0] if a['prazos'] else None)[:3]:
                L.append('   aviso: %s' % av)
    if definir:
        L += ['', '*DEFINIR O PRAZO (nao saiu do texto)*']
        for a in definir:
            n = a['publicacao']
            L.append('- %s - %s: %s (%s)' % (n['processo'], n['tribunal'], a['ato'], n['tipo_documento'] or '-'))
    if outras:
        L += ['', '*SEM PRAZO NOSSO (ciencia / parte contraria)*']
        for a in outras[:15]:
            n = a['publicacao']
            L.append('- %s - %s: %s' % (n['processo'], n['tribunal'], a['ato']))
        if len(outras) > 15:
            L.append('- ... e mais %d' % (len(outras) - 15))
    if proximos:
        L += ['', '*VENCIMENTOS INTERNOS DOS PROXIMOS DIAS*']
        for r in proximos[:15]:
            L.append('- %s: %s - %s (termo %s)' % (_br(r['vencimento_interno']), r['processo'], r['ato'],
                                                  _br(r['termo_final'])))
    if rel.get('erros'):
        L += ['', '*FALHAS A CONFERIR*'] + ['- %s' % e for e in rel['erros'][:10]]
    L += ['', '_%s_' % RODAPE]
    return '\n'.join(L)
