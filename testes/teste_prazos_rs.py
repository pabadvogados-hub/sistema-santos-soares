# -*- coding: utf-8 -*-
"""Teste OFFLINE do motor de prazos para o RS (Santos & Soares, Porto Alegre/RS).

Cobre:
  1) tribunais do RS (TJRS, TRF4, TRT4) cadastrados como PENDENTES no feriados_locais.json: sem calendario
     carregado o motor conta so nacional + suspensao 20/12-20/01 e emite AVISO (nunca inventa feriado);
  2) prazo de 15 dias uteis no TJRS atravessando o 20/09 (feriado estadual) e a suspensao 20/12-20/01;
  3) prazo na Justica Federal (TRF4, orgao de Porto Alegre) atravessando um feriado da JFRS;
  4) cidade padrao do escritorio = Porto Alegre quando nao configurada;
  5) deteccao por tribunal/CNJ (UF e ramo) intacta.

ATENCAO: os casos 2 e 3 usam CALENDARIO DE FIXTURE injetado em memoria (datas ficticias marcadas como FIXTURE).
Nao sao dados oficiais. Servem para provar o mecanismo; o calendario real do TJRS/TRF4 segue pendente.

    python testes/teste_prazos_rs.py   -> imprime TUDO OK
"""
import os
import sys
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'SISTEMA' / 'backend'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

os.environ['ESC_CIDADE_ESCRITORIO'] = 'Porto Alegre'

from app.controladoria_motor import prazos_tribunal as PT  # noqa: E402
from app.controladoria_motor import motor_prazos as MP  # noqa: E402

FALHAS = []
CASOS = [0]


def ok(cond, nome, extra=''):
    CASOS[0] += 1
    if not cond:
        FALHAS.append('%s %s' % (nome, extra))
    print('  [%s] %s%s' % ('ok' if cond else 'FALHA', nome, ('  -> ' + str(extra)) if (extra and not cond) else ''))


# ---- oraculo independente: feriados nacionais 2026/2027 (fixos + Sexta-feira Santa), sem o motor
NACIONAIS = {date(2026, 1, 1), date(2026, 4, 3), date(2026, 4, 21), date(2026, 5, 1), date(2026, 9, 7),
             date(2026, 10, 12), date(2026, 11, 2), date(2026, 11, 15), date(2026, 11, 20), date(2026, 12, 25),
             date(2027, 1, 1), date(2027, 3, 26), date(2027, 4, 21), date(2027, 5, 1), date(2027, 9, 7),
             date(2027, 10, 12), date(2027, 11, 2), date(2027, 11, 15), date(2027, 11, 20), date(2027, 12, 25)}


def suspenso(d):
    return (d.month == 12 and d.day >= 20) or (d.month == 1 and d.day <= 20)


def util_oraculo(d, fixture):
    return d.weekday() < 5 and not suspenso(d) and d not in NACIONAIS and d not in fixture


def termo_oraculo(inicio, n, fixture):
    """n-esimo dia util contando o inicio como dia 1."""
    d, k = inicio, 1
    while k < n:
        d += timedelta(days=1)
        if util_oraculo(d, fixture):
            k += 1
    return d


# ---- calendario de FIXTURE (ficticio, so para provar o mecanismo)
FIX_TJRS_2027 = {date(2027, 9, 20)}                     # simula feriado estadual 20/09 (fixture)
FIX_TRF4_POA_2027 = {date(2027, 2, 2)}                  # simula feriado municipal POA na JF (fixture)
FIXTURE = {
    'TJRS': {'fonte': 'FIXTURE DE TESTE (nao oficial)', 'lei_fixos': {}, 'lei_faixas': [], 'lei_pascoa': {},
             'anos': {'2027': {'fonte': 'FIXTURE', 'datas': {'2027-09-20': 'Revolucao Farroupilha (FIXTURE)'}}},
             'comarcas': {}},
    'TRF4': {'fonte': 'FIXTURE DE TESTE (nao oficial)', 'lei_fixos': {}, 'lei_faixas': [], 'lei_pascoa': {},
             'anos': {'2027': {'fonte': 'FIXTURE', 'datas': {}}},
             'comarcas': {'porto alegre': {'fonte': 'FIXTURE',
                                           'anos': {'2027': {'datas': {'2027-02-02': 'Navegantes (FIXTURE)'}}}}}},
}

_ORIG_TRIBUNAIS = PT._tribunais


def com_fixture(bloco):
    PT._tribunais = lambda: bloco
    PT._datas_tribunal.cache_clear()


def sem_fixture():
    PT._tribunais = _ORIG_TRIBUNAIS
    PT.recarregar()


print('== 1) TJRS / TRF4 / TRT4 cadastrados como PENDENTES (producao, sem calendario de ano)')
sem_fixture()
tr = PT._tribunais()
for sig in ('TJRS', 'TRF4', 'TRT4'):
    ok(sig in tr, 'tribunal %s presente no JSON' % sig)
for sig in ('TJRS', 'TRF4'):
    ok(not (tr.get(sig, {}).get('anos')), '%s sem calendario de ano carregado (pendente)' % sig)
    ok(not PT.calendario_carregado(sig, 2027), '%s 2027 nao carregado' % sig)
# TRT4 2027 cadastrado da Portaria Corregedoria TRT4 13/2026 (Anexo Unico), lida do PDF oficial em 07/12/2026
ok(PT.calendario_carregado('TRT4', 2027), 'TRT4 2027 carregado (Portaria 13/2026)')
ok(not PT.calendario_carregado('TRT4', 2026), 'TRT4 2026 ainda pendente (Portaria 8/2025 nao lida)')
_d27 = tr['TRT4']['anos']['2027']['datas']
ok('2027-09-20' in _d27 and '2027-08-11' in _d27 and '2027-10-28' in _d27,
   'TRT4 2027 tem Farroupilha (20/09), 11/08 e 28/10')
ok('2027-12-20' in _d27 and '2027-01-06' in _d27, 'TRT4 2027 tem o recesso 20/12 e 06/01')
r = PT.calcular('2027-09-13', 15, 'TJRS', 'Vara Civel de Porto Alegre', hoje=date(2027, 9, 13))
ok(any('NAO cadastrado' in a for a in r['avisos']), 'TJRS sem calendario gera AVISO', r['avisos'])
ok(r['termo_final'] is not None and r['vencimento_interno'] is not None, 'TJRS sem calendario ainda calcula')
r_mp = MP.calcular_prazo('2027-09-13', 15, tribunal='TJRS', orgao='Vara Civel de Porto Alegre')
ok(r_mp.get('calendario') == 'tribunal TJRS', 'MP.calcular_prazo roteia TJRS pelo calendario do tribunal', r_mp.get('calendario'))
ok(MP.uf_do_tribunal('TJRS') == 'RS' and MP.uf_do_tribunal('TRT4') == 'RS' and MP.uf_do_tribunal('TRT04') == 'RS',
   'UF do TJRS e do TRT4 = RS (TRT04 tambem)')
ok(PT.sigla_tribunal('trt-4') == 'TRT4' and PT.sigla_tribunal('TRF04') == 'TRF4', 'sigla normalizada TRT4/TRF4')

print('== 2) TJRS: 15 dias uteis atravessando 20/09 (feriado) e a suspensao 20/12-20/01')
com_fixture({**FIXTURE})
inicio = date(2027, 9, 15)  # disp segunda 13/09/2027 -> publicacao 14/09 -> inicio 15/09 (quarta)
r = PT.calcular('2027-09-13', 15, 'TJRS', 'Vara Civel de Porto Alegre', hoje=date(2027, 9, 13))
ok(r['publicacao'] == '2027-09-14', 'publicacao 14/09/2027', r['publicacao'])
ok(r['inicio_contagem'] == '2027-09-15', 'inicio 15/09/2027', r['inicio_contagem'])
esperado = termo_oraculo(inicio, 15, FIX_TJRS_2027)
ok(r['termo_final'] == esperado.isoformat(), 'termo 15 uteis pula 20/09 (oraculo %s)' % esperado.isoformat(), r['termo_final'])
ok(r['termo_final'] == '2027-10-06', 'termo esperado 06/10/2027 (calculo manual)', r['termo_final'])
pulados = {p['data'] for p in r.get('dias_nao_uteis', [])}
ok('2027-09-20' in pulados, '20/09 aparece como dia nao util atravessado', sorted(pulados))
ok(r['vencimento_interno'] == '2027-10-04', 'interno = termo - 2 dias = 04/10/2027 (segunda)', r['vencimento_interno'])

print('== 2b) TJRS: prazo disponibilizado em 14/12/2026 atravessa o recesso/suspensao 20/12-20/01')
r2 = PT.calcular('2026-12-14', 15, 'TJRS', 'Vara Civel de Porto Alegre', hoje=date(2026, 12, 14))
ok(r2['publicacao'] == '2026-12-15' and r2['inicio_contagem'] == '2026-12-16', 'pub 15/12 e inicio 16/12/2026',
   (r2['publicacao'], r2['inicio_contagem']))
esp2 = termo_oraculo(date(2026, 12, 16), 15, set())
ok(r2['termo_final'] == esp2.isoformat(), 'termo pula 20/12-20/01 (oraculo %s)' % esp2, r2['termo_final'])
ok(r2['termo_final'] > '2027-01-20', 'termo cai depois de 20/01/2027', r2['termo_final'])
ok(r2['termo_final'] == '2027-02-05', 'termo esperado 05/02/2027 (manual: 3 dias em 2026 + 12 em 2027)', r2['termo_final'])

print('== 3) TRF4 (JF de Porto Alegre): prazo atravessando feriado da JFRS (fixture 02/02/2027)')
com_fixture({**FIXTURE})
r3 = PT.calcular('2027-01-28', 5, 'TRF4', '1a Vara Federal de Porto Alegre', hoje=date(2027, 1, 28))
ok(r3['ramo'] == 'federal', 'ramo federal na vara federal', r3['ramo'])
ok(r3['comarca'] == 'porto alegre', 'comarca porto alegre extraida do orgao', r3['comarca'])
ok(r3['publicacao'] == '2027-01-29', 'publicacao 29/01/2027', r3['publicacao'])
ok(r3['inicio_contagem'] == '2027-02-01', 'inicio 01/02/2027 (segunda)', r3['inicio_contagem'])
esp3 = termo_oraculo(date(2027, 2, 1), 5, FIX_TRF4_POA_2027)
ok(r3['termo_final'] == esp3.isoformat() == '2027-02-08', 'termo pula 02/02 (oraculo %s)' % esp3, r3['termo_final'])
ok('2027-02-02' in {p['data'] for p in r3.get('dias_nao_uteis', [])}, '02/02 atravessado aparece', r3.get('dias_nao_uteis'))
ok(r3['vencimento_interno'] == '2027-02-05', 'interno 05/02/2027 (08/02 - 2 dias = sexta 05/02)', r3['vencimento_interno'])
# JEF na mesma JF: ramo jef, mesma contagem
r3j = PT.calcular('2027-01-28', 5, 'TRF4', 'Juizado Especial Federal de Porto Alegre', hoje=date(2027, 1, 28))
ok(r3j['ramo'] == 'jef' and r3j['termo_final'] == r3['termo_final'], 'JEF de POA: ramo jef, mesmo termo', r3j['ramo'])
# comarca fora de POA nao herda o feriado de Navegantes
r3c = PT.calcular('2027-01-28', 5, 'TRF4', 'Vara Federal de Caxias do Sul', hoje=date(2027, 1, 28))
ok(r3c['termo_final'] == '2027-02-05', 'fora de POA o 02/02 NAO e feriado (termo 05/02)', r3c['termo_final'])

print('== 4) cidade padrao do escritorio = Porto Alegre')
os.environ.pop('ESC_CIDADE_ESCRITORIO', None)
PT_env_orig = PT.env
PT.env = lambda nome, padrao='': ''
ok(PT._cidade_escritorio() == 'porto alegre', 'sem env, cidade = porto alegre', PT._cidade_escritorio())
com_fixture({**FIXTURE})
ok(PT.dia_de_expediente('2027-02-02', 'TRF4', 'porto alegre') is False, 'padrao POA: 02/02 sem expediente (JF)')
ok(PT.dia_de_expediente('2027-02-03', 'TRF4', 'porto alegre') is True, 'padrao POA: 03/02 com expediente')
PT.env = PT_env_orig
os.environ['ESC_CIDADE_ESCRITORIO'] = 'Porto Alegre'
sem_fixture()

print('== 5) deteccao por tribunal/CNJ intacta (SP e MG continuam)')
ok(PT.ramo('TRT4', '1a Vara do Trabalho de Porto Alegre') == 'trabalhista', 'TRT4 -> trabalhista')
ok(PT.ramo('TJRS', 'Vara Civel de Porto Alegre') == 'civel', 'TJRS -> civel')
ok(PT.ramo('TJRS', 'Juizado Especial Civel de Porto Alegre') == 'jec', 'TJRS juizado -> jec')
ok(MP.uf_do_tribunal('TJSP') == 'SP' and MP.uf_do_tribunal('TJMG') == 'MG', 'UF SP e MG preservadas')
ok(PT.calcular('2026-03-02', 5, 'TJSP', 'Foro Central Civel', hoje=date(2026, 3, 2))['termo_final'] == '2026-03-10',
   'TJSP preservado: 5 uteis de 02/03/2026 vencem 10/03/2026 (calendario de producao)')

print()
if FALHAS:
    print('%d FALHA(S) de %d verificacoes:' % (len(FALHAS), CASOS[0]))
    for f in FALHAS:
        print('  - ' + f)
    sys.exit(1)
print('%d verificacoes, 0 falha(s)' % CASOS[0])
print('TUDO OK')
