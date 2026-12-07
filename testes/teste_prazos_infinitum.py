# -*- coding: utf-8 -*-
"""Teste OFFLINE (sem token, sem rede) dos itens d) e e) do contrato:

  d) captura simulada do DJEN -> prazo calculado pelo calendario do tribunal -> payload do card/tarefa do
     Infinitum e do evento do Google Agenda corretos -> idempotencia (2a rodada nao duplica) -> resumo.
  e) pre-protocolo com arquivos ficticios: peca .docx -> PDF, documentos DOC01_Nome sem acento, PDF unico
     separado por paginas, subida para um Drive falso (substitui, nao duplica) e tarefa no Infinitum falso.

Tudo ficticio: processos, nomes e IDs inventados. Qualquer chamada de rede derruba o teste.

    python testes/teste_prazos_infinitum.py        -> imprime TUDO OK
"""
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
for p in (RAIZ / 'INTEGRACOES', RAIZ / 'SYNC', RAIZ / 'SISTEMA' / 'backend'):
    sys.path.insert(0, str(p))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

TMP = Path(tempfile.mkdtemp(prefix='teste_prazos_'))
AMBIENTE = {
    'SISTEMA_JURIDICO': 'infinitum', 'INFINITUM_PUBLIC_TOKEN': 'token-ficticio-de-teste',
    'INFINITUM_ORG_ID': 'org-teste', 'INFINITUM_POP_PRAZOS': 'pop-prazos', 'INFINITUM_FASE_PRAZOS': 'fase-entrada',
    'INFINITUM_POP_PREPROTOCOLO': 'pop-preprot', 'INFINITUM_FASE_PREPROTOCOLO': 'fase-preprot',
    'INFINITUM_RESPONSAVEL_ID': 'user-teste', 'ESC_CIDADE_ESCRITORIO': 'Extrema',
    'PRAZOS_ESTADO_DB': str(TMP / 'estado.db'), 'PREPROTOCOLO_DIR': str(TMP / 'saida'),
}
os.environ.update(AMBIENTE)

# ---- nenhuma chamada de rede pode sair daqui
import requests  # noqa: E402


def _sem_rede(*a, **k):
    raise AssertionError('chamada de rede no teste offline: %s' % (a[:2],))


requests.request = requests.get = requests.post = requests.put = _sem_rede
requests.Session.request = _sem_rede

import infinitum as INF  # noqa: E402
import sistema_juridico as SJ  # noqa: E402
from app.controladoria_motor import prazos_tribunal as PT  # noqa: E402
from app.controladoria_motor import prazos_djen as PD  # noqa: E402
from app.controladoria_motor import preprotocolo as PP  # noqa: E402

for apelido in INF.CAMPOS:
    os.environ['INFINITUM_CAMPO_' + apelido] = 'campo-' + apelido.lower()

FALHAS = []
CASOS = [0]


def ok(cond, nome, extra=''):
    CASOS[0] += 1
    if not cond:
        FALHAS.append('%s %s' % (nome, extra))
    print('  [%s] %s%s' % ('ok' if cond else 'FALHA', nome, ('  -> ' + str(extra)) if (extra and not cond) else ''))


# =====================================================================================================
# Infinitum falso (guarda cards e tarefas em memoria, responde como a API publica)
# =====================================================================================================
class InfinitumFalso:
    def __init__(self):
        self.cards, self.tarefas, self.chamadas = {}, [], []

    def __call__(self, method, url, headers, params, json):
        assert headers.get('X-Public-Token') == 'token-ficticio-de-teste'
        path = url.split('/api/v1/public', 1)[1]
        self.chamadas.append((method, path, json))
        if method == 'POST' and path == '/cards':
            for k in ('organization_id', 'pop_id', 'phase_id', 'title', 'values'):
                assert k in json, k
            cid = 'card-%d' % (len(self.cards) + 1)
            self.cards[cid] = {'id': cid, 'title': json['title'], 'phase_id': json['phase_id'],
                               'pop_id': json['pop_id'], 'values': [dict(v) for v in json['values']]}
            return 201, {'data': self.cards[cid]}
        m = re.match(r'^/cards/([^/]+)$', path)
        if m and method == 'GET':
            return 200, {'data': self.cards[m.group(1)]}
        if m and method == 'PUT':
            self.cards[m.group(1)]['values'] = [dict(v) for v in json['values']]
            return 200, {'message': 'ok'}
        if method == 'GET' and path == '/cards':
            assert params.get('organization_id') == 'org-teste'
            if int(params.get('page') or 1) > 1:
                return 200, {'data': []}
            return 200, {'data': [c for c in self.cards.values() if c['pop_id'] == params.get('pop_id')]}
        m = re.match(r'^/pops/([^/]+)/cards/([^/]+)/tasks$', path)
        if m and method == 'POST':
            assert json.get('organization_id') == 'org-teste'
            tid = 'task-%d' % (len(self.tarefas) + 1)
            self.tarefas.append(dict(json, id=tid, card_id=m.group(2), pop_id=m.group(1)))
            return 201, {'data': {'id': tid, 'title': json['title'], 'level': 'card'}}
        return 404, {'message': 'rota nao simulada: %s %s' % (method, path)}

    def posts(self, path):
        return [c for c in self.chamadas if c[0] == 'POST' and c[1] == path]


class AgendaFalsa:
    def __init__(self):
        self.eventos = {}

    def criar(self, corpo):
        if corpo['id'] in self.eventos:          # o Google responde 409 para id repetido
            return {'id': corpo['id'], 'ja_existia': True}
        self.eventos[corpo['id']] = corpo
        return {'id': corpo['id'], 'ja_existia': False}


def juridico_falso():
    falso = InfinitumFalso()
    return SJ._Infinitum(cli=INF.Infinitum(transporte=falso)), falso


# =====================================================================================================
# Publicacoes ficticias no formato da Comunica API
# =====================================================================================================
def item(i, trib, orgao, classe, tipo, proc, texto, parte, polo='A', data='2026-11-25'):
    return {'id': i, 'data_disponibilizacao': data, 'siglaTribunal': trib, 'nomeOrgao': orgao, 'nomeClasse': classe,
            'tipoDocumento': tipo, 'tipoComunicacao': 'Intimacao', 'numeroprocessocommascara': proc, 'texto': texto,
            'link': 'https://exemplo.invalido/publicacao/%d' % i, 'meio': 'D',
            'destinatarios': [{'nome': parte, 'polo': polo}],
            'destinatarioadvogados': [{'advogado': {'nome': 'ADVOGADA FICTICIA', 'numero_oab': '000000', 'uf_oab': 'MG'}}]}


P_CIVEL = '5000001-11.2026.8.13.0251'
P_TRAB = '0010001-22.2026.5.03.0075'
P_JEF = '1000001-33.2026.4.06.3810'
P_CIENCIA = '5000002-44.2026.8.13.0251'
FIXTURE = [
    item(900001, 'TJMG', 'Vara Unica da Comarca de Extrema', 'PROCEDIMENTO COMUM CIVEL', 'Despacho', P_CIVEL,
         'Intime-se a parte autora para apresentar replica a contestacao, no prazo de 15 (quinze) dias.',
         'FULANA DE TESTE'),
    item(900002, 'TRT3', '3a Vara do Trabalho de Pouso Alegre', 'ACAO TRABALHISTA - RITO ORDINARIO', 'Sentenca', P_TRAB,
         'PODER JUDICIARIO JUSTICA DO TRABALHO 3a VARA DO TRABALHO DE POUSO ALEGRE ATOrd ' + P_TRAB +
         ' RECLAMANTE: CICLANO DE TESTE RECLAMADO: EMPRESA FICTICIA LTDA SENTENCA. Julgo PROCEDENTES EM PARTE os '
         'pedidos e condeno a reclamada ao pagamento de horas extras.', 'CICLANO DE TESTE'),
    item(900003, 'TRF6', '02a Vara Civel e JEF Adjunto de Pouso Alegre', 'PROCEDIMENTO DO JUIZADO ESPECIAL CIVEL',
         'Sentenca', P_JEF, 'SENTENCA. Ante o exposto, JULGO PROCEDENTE o pedido para condenar o INSS a conceder o '
         'beneficio de aposentadoria. Sem custas e honorarios nesta instancia.', 'BELTRANA DE TESTE'),
    item(900004, 'TJMG', 'Vara Unica da Comarca de Extrema', 'PROCEDIMENTO COMUM CIVEL', 'Certidao', P_CIENCIA,
         'Certifico que os autos foram redistribuidos. Nada mais.', 'FULANA DE TESTE'),
]
# a mesma comunicacao repetida (veio por duas OABs) nao pode virar dois cards
FIXTURE.append(dict(FIXTURE[0]))


# =====================================================================================================
print('\n1) Calendario e contagem (conferidos a mao)')
# =====================================================================================================
c = PT.calcular('2026-11-25', 8, 'TRT3', '3a Vara do Trabalho de Pouso Alegre', hoje='2026-11-25')
ok(c['publicacao'] == '2026-11-26' and c['inicio_contagem'] == '2026-11-27', 'DJEN: publicacao D+1 util, inicio D+2 util')
ok(c['termo_final'] == '2026-12-09', 'TRT3 8 dias uteis pula 08/12 (Dia da Justica)', c['termo_final'])
ok(c['vencimento_interno'] == '2026-12-07', 'interno = 2 dias antes do termo', c['vencimento_interno'])
ok('CLT art. 775' in c['fundamento'], 'fundamento trabalhista = CLT art. 775')
c = PT.calcular('2026-11-25', 15, 'TJMG', 'Vara Unica da Comarca de Extrema', hoje='2026-11-25')
ok(c['termo_final'] == '2027-01-21', 'TJMG 15 dias: 07/12 e 08/12 sem expediente + suspensao 20/12-20/01', c['termo_final'])
ok(c['vencimento_interno'] == '2027-01-19', 'TJMG interno 19/01/2027', c['vencimento_interno'])
ok('CPC art. 219' in c['fundamento'], 'fundamento civel = CPC art. 219')
ok(any('2027' in a for a in c['avisos']), 'aviso: calendario 2027 do TJMG ainda nao cadastrado')
c = PT.calcular('2026-02-12', 5, 'TJMG', 'Vara Unica da Comarca de Extrema', hoje='2026-02-12')
ok(c['inicio_contagem'] == '2026-02-19' and c['termo_final'] == '2026-02-25',
   'TJMG Carnaval + Cinzas 2026 (PC 1.798/2026) fora da contagem', (c['inicio_contagem'], c['termo_final']))
c1 = PT.calcular('2026-09-15', 5, 'TJMG', 'Vara Unica da Comarca de Extrema', hoje='2026-09-15')
c2 = PT.calcular('2026-09-15', 5, 'TJMG', '1a Vara Civel da Comarca de Pouso Alegre', hoje='2026-09-15')
ok(c1['termo_final'] == '2026-09-24' and c2['termo_final'] == '2026-09-23',
   'feriado municipal de Extrema (18/09) so vale na comarca de Extrema', (c1['termo_final'], c2['termo_final']))
c = PT.calcular('2026-11-25', 10, 'TRF6', '02a Vara Civel e JEF Adjunto de Pouso Alegre',
                'PROCEDIMENTO DO JUIZADO ESPECIAL CIVEL', hoje='2026-11-25')
ok(c['ramo'] == 'jef' and 'Lei 9.099/1995 art. 12-A' in c['fundamento'], 'JEF: Lei 9.099 art. 12-A')
ok(c['termo_final'] == '2026-12-11', 'TRF6 10 dias pula 08/12 (Lei 5.010/66, art. 62, IV)', c['termo_final'])
ok(PT.dia_util('2026-04-01', 'TRF6') is False and PT.dia_util('2026-03-31', 'TRF6') is True,
   'TRF6: quarta-feira santa e feriado (Lei 5.010/66, art. 62, II)')
ok(str(PT.vencimento_interno('2026-12-14', 'TJMG', 'pouso alegre')) == '2026-12-11',
   'interno cai no sabado -> recua para sexta')
ok(str(PT.vencimento_interno('2026-11-04', 'TRT3', 'pouso alegre')) == '2026-10-29',
   'interno cai em Finados -> recua; 30/10 tambem e feriado no TRT3 -> 29/10')
ok(str(PT.vencimento_interno('2026-09-21', 'TRT3', 'pouso alegre')) == '2026-09-17',
   'interno no aniversario de Extrema (cidade do escritorio) -> recua para 17/09')
ok(PT.calcular('2026-11-25', 5, 'TJRJ', 'Foro de Teste', hoje='2026-11-25')['avisos'][0].startswith('Tribunal TJRJ sem calendario'),
   'tribunal sem calendario cadastrado gera aviso (nao chuta feriado)')

# ---- Sao Paulo (Santos & Soares): TJSP, TRT2, TRF3, conferidos a mao contra os calendarios de feriados_locais.json
from app.controladoria_motor import feriados as FER  # noqa: E402
from app.controladoria_motor import motor_prazos as MP  # noqa: E402
ok(str(FER._pascoa(2026)) == '2026-04-05' and str(FER._pascoa(2027)) == '2027-03-28', 'Pascoa 2026 = 05/04, 2027 = 28/03')
c = PT.calcular('2027-01-18', 5, 'TJSP', 'Foro Central Civel - 10a Vara Civel', hoje='2027-01-18')
ok((c['publicacao'], c['inicio_contagem'], c['termo_final']) == ('2027-01-19', '2027-01-21', '2027-01-28'),
   'TJSP: disponibilizado 18/01 publica 19/01 (ha expediente na suspensao), conta de 21/01 e pula 25/01 (SP)',
   (c['publicacao'], c['inicio_contagem'], c['termo_final']))
ok(c['comarca'] == 'sao paulo', 'TJSP Foro Central = comarca de Sao Paulo', c['comarca'])
c = PT.calcular('2026-12-18', 5, 'TJSP', 'Foro Regional XII - Nossa Senhora do O', hoje='2026-12-18')
ok((c['publicacao'], c['inicio_contagem']) == ('2027-01-07', '2027-01-21'),
   'TJSP: disponibilizado 18/12 publica 07/01 (volta do recesso) e conta de 21/01', (c['publicacao'], c['inicio_contagem']))
c = PT.calcular('2027-01-18', 8, 'TRT2', '5ª VARA DO TRABALHO DE SÃO PAULO', hoje='2027-01-18')
ok((c['comarca'], c['inicio_contagem'], c['termo_final']) == ('sao paulo', '2027-01-26', '2027-02-04'),
   'TRT2: orgao em caixa alta acha a comarca; 21-22/01 suspensos (Portaria GP/CR 30/2026) e 25/01 (SP)',
   (c['comarca'], c['inicio_contagem'], c['termo_final']))
ok(PT.calcular('2026-06-01', 5, 'TJSP', 'Comarca de Sao Paulo', hoje='2026-06-01')['termo_final'] == '2026-06-11',
   'TJSP: Corpus Christi 04/06/2026 e 05/06 sem expediente')
ok(PT.calcular('2026-07-07', 5, 'TJSP', 'Comarca de Sao Paulo', hoje='2026-07-07')['termo_final'] == '2026-07-17',
   'TJSP: 09/07 (Data Magna) e 10/07 sem expediente')
ok(PT.calcular('2026-11-17', 5, 'TJSP', 'Comarca de Sao Paulo', hoje='2026-11-17')['termo_final'] == '2026-11-26',
   'TJSP: 20/11 Consciencia Negra')
c = PT.calcular('2026-12-14', 15, 'TJSP', 'Comarca de Sao Paulo', hoje='2026-12-14')
ok(c['termo_final'] == '2027-02-10' and any('Cinzas' in a and '224' in a for a in c['avisos']),
   'TJSP: Carnaval 08-09/02/2027 pulado; vencimento na Quarta de Cinzas gera aviso do CPC art. 224, par. 1o', c['termo_final'])
ok(any(a.startswith('TRF3 2027') for a in PT.calcular('2027-08-09', 5, 'TRF3', '5a Vara Civel Federal de Sao Paulo',
                                                     hoje='2027-08-09')['avisos']),
   'TRF3 2027 sem portaria conferida: sai com AVISO')
r = MP.calcular_prazo('2027-01-18', 5, tribunal='TJSP', orgao='Foro Regional II - Santo Amaro')
ok((r['publicacao'], r['inicio_contagem'], r['comarca']) == ('2027-01-19', '2027-01-21', 'sao paulo'),
   'motor geral: a mesma regra da publicacao na suspensao', (r['publicacao'], r['inicio_contagem'], r['comarca']))
r = MP.calcular_prazo('2026-12-01', 5, tribunal='TJSP', orgao='Comarca de Sao Paulo')
ok(r['vencimento'] == '2026-12-11' == PT.calcular('2026-12-01', 5, 'TJSP', 'Comarca de Sao Paulo')['termo_final'],
   'Conferencia = DJEN no TJSP: 07/12 e 08/12 sem expediente -> 11/12 (antes 09/12)', r['vencimento'])
r = MP.calcular_prazo('2027-02-03', 5, tribunal='TRT2', orgao='45a Vara do Trabalho de Sao Paulo')
ok(r['vencimento'] == '2027-02-16' == PT.calcular('2027-02-03', 5, 'TRT2', '45a Vara do Trabalho de Sao Paulo')['termo_final'],
   'Conferencia = DJEN no TRT2: Carnaval e Cinzas 08-10/02/2027 -> 16/02 (antes 11/02)', r['vencimento'])
r = MP.calcular_prazo('2026-11-25', 5, tribunal='TJRJ', orgao='Comarca de Niteroi')
ok(r['vencimento'] == '2026-12-03' and 'calendario' not in r, 'tribunal sem calendario: Conferencia segue o calculo por UF')
os.environ['ESC_CIDADE_ESCRITORIO'] = 'São Paulo'
ok(str(PT.vencimento_interno('2027-01-27', 'TRF3', 'sao paulo')) == '2027-01-22',
   'interno no aniversario de Sao Paulo (cidade do escritorio, calendario do TJSP) -> recua para 22/01')
os.environ['ESC_CIDADE_ESCRITORIO'] = AMBIENTE['ESC_CIDADE_ESCRITORIO']

# =====================================================================================================
print('\n2) Analise das publicacoes ficticias')
# =====================================================================================================
an = {it['id']: PD.analisar(it, '2026-11-25') for it in FIXTURE[:4]}
ok(an[900001]['situacao'] == 'prazo' and an[900001]['prazos'][0]['dias'] == 15, 'despacho civel: prazo de 15 dias lido do texto')
trab = {p['ato']: p for p in an[900002]['prazos']}
ok(set(trab) == {'RECURSO ORDINARIO', 'EMBARGOS DE DECLARACAO'}, 'sentenca trabalhista abre RO (8) e ED (5)', list(trab))
ok(trab['RECURSO ORDINARIO']['termo_final'] == '2026-12-09' and trab['EMBARGOS DE DECLARACAO']['termo_final'] == '2026-12-03',
   'termos do RO (09/12) e dos ED (03/12)')
jef = {p['ato']: p for p in an[900003]['prazos']}
ok('RECURSO INOMINADO' in jef and jef['RECURSO INOMINADO']['dias'] == 10, 'JEF: apelacao vira recurso inominado de 10 dias')
ok(an[900004]['situacao'] == 'ciencia' and not an[900004]['prazos'], 'certidao sem prazo = ciencia (sem card)')

# =====================================================================================================
print('\n3) Lancamento no Infinitum + Google Agenda (1a rodada)')
# =====================================================================================================
jur, falso = juridico_falso()
agenda = AgendaFalsa()
estado = PD.Estado(TMP / 'estado.db')
rel = PD.processar(FIXTURE, jur, agenda, estado, executar=True, hoje='2026-11-25')
ok(rel['lidas'] == 4, 'comunicacao repetida conta uma vez', rel['lidas'])
cards = falso.posts('/cards')
ok(len(cards) == 3, '3 cards (as 3 publicacoes com prazo; a ciencia fica fora)', len(cards))
corpo = [c[2] for c in cards if P_TRAB in c[2]['title']][0]
vals = {v['field_id']: v['value'] for v in corpo['values']}
ok(corpo['organization_id'] == 'org-teste' and corpo['pop_id'] == 'pop-prazos' and corpo['phase_id'] == 'fase-entrada',
   'card no POP/fase do .env')
ok(vals['campo-processo'] == P_TRAB and vals['campo-termo_final'] == '2026-12-03'
   and vals['campo-vencimento_interno'] == '2026-12-01', 'card traz processo, termo e interno do prazo mais curto (ED)', vals)
ok(vals['campo-status'] == 'PARA CONFERENCIA' and vals['campo-chave'] == 'djen:900002', 'card marcado PARA CONFERENCIA + chave')
ok('RECURSO ORDINARIO' in vals['campo-observacoes'] and '09/12/2026' in vals['campo-observacoes'],
   'observacoes listam todos os prazos da publicacao')
tarefas = falso.tarefas
ok(len(tarefas) == 5, '5 tarefas (1 por prazo: replica, RO, ED, RI, ED)', len(tarefas))
t_ro = [t for t in tarefas if t['title'].startswith('RECURSO ORDINARIO')][0]
ok(t_ro['due_date'] == '2026-12-07' and t_ro['assigned_to_ids'] == ['user-teste'] and t_ro['pop_id'] == 'pop-prazos',
   'tarefa do RO com due_date = interno e responsavel do .env', t_ro)
ok(len(agenda.eventos) == 5, '5 eventos na agenda (1 por prazo)', len(agenda.eventos))
ev = [e for e in agenda.eventos.values() if 'RECURSO ORDINARIO' in e['summary']][0]
ok(ev['start'] == {'date': '2026-12-07'} and ev['end'] == {'date': '2026-12-08'}, 'evento de dia inteiro no interno')
ok(re.fullmatch(r'[0-9a-v]{5,1024}', ev['id']) is not None, 'id do evento valido para o Google (base32hex)')
ok('09/12/2026' in ev['summary'] and 'PARA CONFERENCIA' in ev['description'] and 'CLT art. 775' in ev['description'],
   'evento mostra termo final, fundamento e PARA CONFERENCIA')
ok(not rel['erros'], 'sem falhas', rel['erros'])

# =====================================================================================================
print('\n4) Idempotencia: a mesma captura no dia seguinte nao duplica')
# =====================================================================================================
antes_cards, antes_tarefas = len(falso.posts('/cards')), len(falso.tarefas)
rel2 = PD.processar(FIXTURE, jur, agenda, estado, executar=True, hoje='2026-11-26')
ok(len(falso.posts('/cards')) == antes_cards and len(falso.tarefas) == antes_tarefas, 'nenhum card/tarefa novo')
ok(len(agenda.eventos) == 5 and all(e.get('ja_existia') for l in rel2['lancados'] for e in l['eventos']),
   'nenhum evento novo (estado guarda o id)')
ok(rel2['novas'] == 0, '2a rodada: zero publicacoes novas no resumo')
# estado perdido: o Infinitum acha o card pela CHAVE e o Google recusa o id repetido
jur3 = SJ._Infinitum(cli=INF.Infinitum(transporte=falso))
rel3 = PD.processar(FIXTURE, jur3, agenda, PD.Estado(TMP / 'estado_vazio.db'), executar=True, hoje='2026-11-26')
ok(len(falso.posts('/cards')) == antes_cards and len(agenda.eventos) == 5,
   'mesmo sem o estado local: card reaproveitado pela chave e evento nao duplica')

# =====================================================================================================
print('\n5) Adaptador SISTEMA_JURIDICO=infinitum')
# =====================================================================================================
ok(SJ.atual().nome == 'infinitum', 'SISTEMA_JURIDICO=infinitum escolhe o adaptador do Infinitum')
achado = jur.buscar_processo(P_CIVEL.replace('-', '').replace('.', ''))
ok(achado and achado['card_id'], 'buscar_processo acha o card pelo numero (so digitos)')
n_campos = len(falso.cards[achado['card_id']]['values'])
r = jur.lancar_andamento(P_CIVEL, 'Replica protocolada', '2026-11-30')
put = [c for c in falso.chamadas if c[0] == 'PUT'][-1][2]['values']
ok(r['ok'] and len(put) == n_campos + 1, 'lancar_andamento faz MERGE (mantem os campos e acrescenta o andamento)')
ok(any(v['field_id'] == 'campo-andamentos' and 'Replica protocolada' in v['value'] for v in put), 'andamento gravado')
dry = SJ._Infinitum(cli=INF.Infinitum(transporte=lambda *a: (_ for _ in ()).throw(AssertionError('chamou')))).criar_tarefa(
    P_CIVEL, 'PRAZO', None, 'texto', '2026-12-01', executar=False)
ok(dry['ok'] and dry['dry_run'] and dry['tarefa']['due_date'] == '2026-12-01', 'executar=False so devolve os payloads')
os.environ['INFINITUM_FASE_PRAZOS'] = ''
r = SJ._Infinitum(cli=INF.Infinitum(transporte=falso)).criar_tarefa(P_CIVEL, 'PRAZO', None, 'x', '2026-12-01')
os.environ['INFINITUM_FASE_PRAZOS'] = 'fase-entrada'
ok(not r['ok'] and 'INFINITUM_FASE' in r['motivo'], 'sem ID no .env: nao inventa, devolve o motivo')

# =====================================================================================================
print('\n6) Resumo diario')
# =====================================================================================================
texto = PD.texto_resumo(rel, [('000000', 'MG')], estado.proximos(date(2026, 11, 25), 30))
ok('PRAZOS LANCADOS' in texto and P_TRAB in texto and '07/12/2026' in texto, 'resumo lista processo, termo e interno')
ok('para conferencia' in texto.lower() and 'responsabilidade tecnica' in texto, 'resumo marcado para conferencia')
ok('SEM PRAZO NOSSO' in texto and P_CIENCIA in texto, 'resumo mostra a ciencia separada')
ok('VENCIMENTOS INTERNOS DOS PROXIMOS DIAS' in texto, 'resumo traz os proximos vencimentos internos')

# =====================================================================================================
print('\n7) Pre-protocolo com arquivos ficticios')
# =====================================================================================================
import fitz  # noqa: E402
from PIL import Image  # noqa: E402

ent = TMP / 'entrada'
ent.mkdir()


def pdf_ficticio(caminho, paginas):
    d = fitz.open()
    for i in range(paginas):
        d.new_page().insert_text((72, 72), 'Documento ficticio pagina %d' % (i + 1))
    d.save(str(caminho))


import docx  # noqa: E402
dx = docx.Document()
dx.add_paragraph('PETICAO INICIAL FICTICIA PARA TESTE')
dx.save(str(ent / 'Petição inicial (versão final).docx'))
pdf_ficticio(ent / 'procuração assinada.pdf', 1)
Image.new('RGB', (300, 200), 'white').save(ent / 'foto rg.jpg')
Image.new('RGB', (300, 200), 'white').save(ent / 'conta de luz.png')
pdf_ficticio(ent / 'documentos juntos.pdf', 3)


def conversor_falso(origem, destino):    # no servidor quem converte e o LibreOffice (ou o Google Drive)
    pdf_ficticio(destino, 2)
    return destino


docs = [{'arquivo': str(ent / 'procuração assinada.pdf'), 'nome': 'Procuração "ad judicia"'},
        {'arquivo': str(ent / 'foto rg.jpg'), 'nome': 'RG/CPF'},
        {'arquivo': str(ent / 'conta de luz.png'), 'nome': 'Comprovante de residência (conta de luz)'},
        {'arquivo': str(ent / 'documentos juntos.pdf'), 'nome': 'Contrato de trabalho', 'paginas': '1-2'},
        {'arquivo': str(ent / 'documentos juntos.pdf'), 'nome': 'Termo de rescisão (TRCT)', 'paginas': '3'}]
rel_pp = PP.executar(str(ent / 'Petição inicial (versão final).docx'), docs, 'Cliente Ficticia de Teste',
                     'Petição inicial', processo='', conversor=conversor_falso, dia=date(2026, 11, 25))
nomes = [d['arquivo'] for d in rel_pp['manifesto']['documentos']]
esperado = ['DOC01_Procuracao_ad_judicia.pdf', 'DOC02_RG_CPF.pdf', 'DOC03_Comprovante_de_residencia_conta_de_luz.pdf',
            'DOC04_Contrato_de_trabalho.pdf', 'DOC05_Termo_de_rescisao_TRCT.pdf']
ok(nomes == esperado, 'documentos nomeados DOC01_Nome sem acento/especial, na ordem', nomes)
ok(rel_pp['manifesto']['peca']['arquivo'] == 'PECA_Peticao_inicial.pdf', 'peca .docx vira PECA_Peticao_inicial.pdf')
pasta = Path(rel_pp['manifesto']['pasta_local'])
ok(all(re.fullmatch(r'(PECA|DOC\d{2})_[A-Za-z0-9_]+\.pdf', p.name) for p in pasta.iterdir()), 'so ASCII e "_" nos nomes')
ok(fitz.open(str(pasta / 'DOC04_Contrato_de_trabalho.pdf')).page_count == 2
   and fitz.open(str(pasta / 'DOC05_Termo_de_rescisao_TRCT.pdf')).page_count == 1, 'PDF unico separado por paginas')
ok(fitz.open(str(pasta / 'DOC02_RG_CPF.pdf')).page_count == 1, 'imagem vira PDF')
ok(rel_pp['drive']['simulacao'] and rel_pp['infinitum'] is None, 'sem --enviar: nada sobe nem vai ao Infinitum')
try:
    PP.extrair_paginas(ent / 'documentos juntos.pdf', '2-9', TMP / 'x.pdf')
    ok(False, 'pagina inexistente deveria falhar')
except PP.PreProtocoloErro:
    ok(True, 'pagina fora do documento e recusada')


class _Exec:
    def __init__(self, f):
        self.f = f

    def execute(self):
        return self.f()


class DriveFalso:
    def __init__(self):
        self.arquivos = {}

    def files(self):
        return self

    def list(self, q, fields=None, pageSize=None):
        pai = re.search(r"'([^']+)' in parents", q).group(1)
        nome = re.search(r"name='((?:[^'\\]|\\.)*)'", q).group(1).replace("\\'", "'")
        pasta = 'folder' in q

        def r():
            return {'files': [dict(id=i, **{k: v for k, v in a.items() if k != 'conteudo'})
                              for i, a in self.arquivos.items()
                              if pai in a['parents'] and a['name'] == nome
                              and (not pasta or a['mimeType'].endswith('folder'))]}
        return _Exec(r)

    def create(self, body, media_body=None, fields=None):
        def r():
            fid = 'arq-%d' % (len(self.arquivos) + 1)
            self.arquivos[fid] = {'name': body['name'], 'parents': body.get('parents', []),
                                  'mimeType': body.get('mimeType', 'application/pdf'),
                                  'webViewLink': 'https://drive.invalido/%s' % fid,
                                  'conteudo': Path(media_body._filename).read_bytes() if media_body else b''}
            return {'id': fid, 'webViewLink': self.arquivos[fid]['webViewLink'], 'name': body['name']}
        return _Exec(r)

    def update(self, fileId, media_body=None, fields=None):
        def r():
            self.arquivos[fileId]['conteudo'] = Path(media_body._filename).read_bytes()
            return {'id': fileId, 'webViewLink': self.arquivos[fileId]['webViewLink']}
        return _Exec(r)


drive = DriveFalso()
drive.arquivos['pasta-caso'] = {'name': 'CLIENTE FICTICIA', 'parents': ['raiz'], 'mimeType': PP.MIME_PASTA,
                                'webViewLink': '', 'conteudo': b''}
jur_pp, falso_pp = juridico_falso()
for rodada in (1, 2):
    rel_pp = PP.executar(str(ent / 'Petição inicial (versão final).docx'), docs, 'Cliente Ficticia de Teste',
                         'Petição inicial', processo=P_CIVEL, pasta_drive='https://drive.google.com/drive/folders/pasta-caso',
                         prazo='2026-12-10', enviar=True, drive=drive, juridico=jur_pp, conversor=conversor_falso,
                         dia=date(2026, 11, 25))
sub = [a for a in drive.arquivos.values() if a['mimeType'].endswith('folder') and 'pasta-caso' in a['parents']]
ok(len(sub) == 1 and sub[0]['name'] == 'PRE-PROTOCOLO_2026-11-25_Peticao_inicial',
   'subpasta propria do caso no Drive (criada uma vez)', [s['name'] for s in sub])
pdfs = [a for a in drive.arquivos.values() if a['name'].endswith('.pdf')]
ok(len(pdfs) == 6, '6 PDFs no Drive mesmo rodando 2 vezes (substitui, nao duplica)', len(pdfs))
ok(all(a['conteudo'].startswith(b'%PDF') for a in pdfs), 'conteudo enviado e PDF')
cards_pp = falso_pp.posts('/cards')
ok(len(cards_pp) == 1 and cards_pp[0][2]['pop_id'] == 'pop-preprot', 'card no POP de pre-protocolo (1, nao duplica)')
v = {x['field_id']: x['value'] for x in cards_pp[0][2]['values']}
ok(v.get('campo-pasta_drive', '').startswith('https://drive.invalido/') and v.get('campo-processo') == P_CIVEL,
   'card traz o link da pasta e o processo')
ok(len(falso_pp.tarefas) == 1 and falso_pp.tarefas[0]['due_date'] == '2026-12-10'
   and falso_pp.tarefas[0]['title'].startswith('Protocolar'), 'tarefa "Protocolar" com o prazo informado')
ok('DOC05_Termo_de_rescisao_TRCT.pdf' in rel_pp['texto'], 'texto da tarefa lista os documentos')

# =====================================================================================================
print('\n%d verificacoes, %d falha(s)' % (CASOS[0], len(FALHAS)))
if FALHAS:
    for f in FALHAS:
        print('FALHOU:', f)
    sys.exit(1)
print('TUDO OK')
