# -*- coding: utf-8 -*-
"""Teste OFFLINE do pacote de Intimacoes (sem SYNC, sem IA, sem WhatsApp, sem e-mail).

Cobre: filtro do fatal por papel (app/papeis.py), cadeias novas do motor (carteira da advogada parceira, parceiro,
nao recorrer, decisao do cliente, embargos com validacao, peticao de meio com revisao, PF corrigido), aviso ao parceiro
(marcador do fatal, contato digitado, confirmacao), publicacoes irmas, achados dos autos, pacote do processo, pedido de
peca e licoes da conferencia. Tudo ficticio: processos, nomes e numeros inventados.

    python testes/teste_intimacoes_pacote.py        -> imprime TUDO OK
"""
import datetime as dt
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'SISTEMA' / 'backend'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
TMP = Path(tempfile.mkdtemp(prefix='teste_intim_'))
os.environ['LICOES_CONFERENCIA_ARQUIVO'] = str(TMP / 'licoes.md')
os.environ['ESC_GMAIL_ESCRITORIO_TOKEN'] = str(TMP / 'sem_token.json')

from app import papeis as PAP  # noqa: E402
from app import motor_tarefas as MT  # noqa: E402
from app import aviso_parceiro as AVP  # noqa: E402
from app import irmas as IRMAS  # noqa: E402
from app import pacote_processo as PP  # noqa: E402
from app import pedido_peca as PPECA  # noqa: E402
from app import licoes_conferencia as LC  # noqa: E402
from app import sugestao_leitura as SL  # noqa: E402
from app import email_escritorio as EE  # noqa: E402
from app.controladoria_motor import achados as ACH  # noqa: E402

FALHAS = []


def ok(cond, nome):
    print('  [%s] %s' % ('ok' if cond else 'FALHA', nome))
    if not cond:
        FALHAS.append(nome)


PROC = '0000456-78.2026.8.13.0000'
HOJE = dt.date(2026, 11, 23)
M = {'ato': 'RECURSO ORDINARIO', 'trilha': 'PECA', 'titularidade': 'NOSSO', 'vencimento': '2026-12-07',
     'prazo_fatal_interno': '2026-12-03', 'responsavel': 'Advogada', 'cliente': 'CLIENTE FICTICIO',
     'parte_adversa': 'EMPRESA FICTICIA', 'prazos': []}
IT = {'id': 501, 'processo': PROC, 'data': '2026-11-20', 'resumo': 'Sentenca publicada. Prazo ate 07/12/2026.'}


def tipos(r):
    return [e['tipo'] for e in r['etapas']]


print('papeis e filtro do fatal')
coord = PAP.TITULAR
outro = 987654          # id que nao esta na equipe.json
ok(PAP.ve_fatal(coord) and not PAP.ve_fatal(outro), 'so a coordenacao ve o fatal')
f = PAP.sem_fatal({'motor': dict(M), 'resumo': 'Prazo ate 07/12/2026 e 2026-12-07.'}, outro)
ok(f['motor']['vencimento'] is None and f['motor']['prazo_fatal_interno'] == '2026-12-03', 'equipe recebe so o interno')
ok('07/12/2026' not in f['resumo'] and '2026-12-07' not in f['resumo'], 'data fatal apagada do texto')

print('cadeias do motor')
r = MT.cadeia_para(dict(M, carteira='parceira'), IT, hoje=HOJE)
ok(r['familia'] == 'parceira' and tipos(r) == [MT.COMUNICAR_PARCEIRA], 'carteira da parceira: so comunicar')
r = MT.cadeia_para(dict(M, parceiro={'nome': 'Dr. Parceiro Teste', 'modo': 'encaminhar'}), IT, hoje=HOJE)
ok(tipos(r) == [MT.INFORMAR_PARCEIRO] and '07/12/2026' not in r['etapas'][0]['texto'], 'parceiro: so informar, sem o fatal')
r = MT.cadeia_para(dict(M, decisao_recurso='NAO_RECORRER'), IT, hoje=HOJE)
ok(r['familia'] == 'nao_recorrer' and tipos(r) == [MT.VERIFICAR_RECURSO], 'nao recorrer: verificar recurso da outra parte')
r = MT.cadeia_para(dict(M, nosso_polo='passivo'), IT, hoje=HOJE)
ok(tipos(r)[0] == MT.DECISAO_DO_CLIENTE, 'polo passivo: decisao do cliente primeiro')
ok(all('07/12/2026' not in e['texto'] for e in r['etapas']), 'descricao das etapas sem o fatal processual')
r = MT.cadeia_para(dict(M, ato='EMBARGOS DE DECLARACAO', vencimento='2026-11-30', prazo_fatal_interno='2026-11-26'), IT, hoje=HOJE)
ok(tipos(r)[:3] == ['ANALISE', MT.VALIDAR_ANALISE, 'PECA'], 'embargos: analise, validacao e so depois a peca')
r = MT.cadeia_para(dict(M, ato='MANIFESTACAO GENERICA', trilha='MEIO'), IT, hoje=HOJE)
ok(tipos(r) == ['PETICAO DE MEIO', 'REVISAO', 'PROTOCOLO'], 'peticao de meio com revisao')
v = MT.validar_data_pf('2026-12-10', '2026-12-03', '2026-12-07', 'motivo suficiente')
ok(v[0] is False, 'PF depois do fatal e barrado')
v = MT.validar_data_pf('2026-12-02', '2026-12-03', '2026-12-07', 'curto')
ok(v[0] is False, 'PF corrigido exige motivo')
ok(MT.validar_data_pf('2026-12-02', '2026-12-03', '2026-12-07', 'audiencia no dia do interno')[0], 'PF corrigido com motivo passa')

print('aviso ao parceiro')
it = dict(IT, motor=dict(M))
# a rota passa o rascunho pelo filtro do fatal (o resumo da publicacao pode trazer a data do tribunal)
txt = PAP.sem_fatal_de({'t': AVP.rascunho(it, {'nome': 'Dra. Parceira Teste'}, ve_fatal=False, carteira_parceira=True)},
                       outro, it)['t']
ok(AVP.MARCADOR in txt and '07/12/2026' not in txt, 'quem nao ve o fatal recebe o marcador')
ok('07/12/2026' in AVP.preencher_fatal(txt, '2026-12-07'), 'o fatal entra no envio')
txt2 = PAP.sem_fatal_de({'t': AVP.rascunho(it, {'nome': 'Dr. Parceiro Teste'}, ve_fatal=True, carteira_parceira=False)},
                        0, it)['t']
ok('07/12/2026' not in txt2 and '03/12/2026' in txt2, 'ao parceiro vai so o interno')
tel, em, erros = AVP.contato_do_envio({'telefone': '', 'email': ''}, '(35) 90000-1111', 'x@')
ok(tel == '5535900001111' and em == '' and erros, 'numero ganha 55; e-mail invalido vira erro')
ok(not AVP.telefone_direto('120363000000000000-group'), 'grupo do WhatsApp nunca')
ok(AVP.e_confirmacao('Recebido, obrigada') is True and AVP.e_confirmacao('nao recebi') is None, 'confirmacao x negacao')
c = sqlite3.connect(':memory:')
ok(AVP.parceiro_do_processo(c, PROC, {'carteira_dedicada': []}, {}) is None, 'carteira vazia: recurso desligado')
p = AVP.parceiro_do_processo(c, PROC, {'carteira_dedicada': [PROC]}, {})
ok(p and p['carteira_parceira'] is True, 'processo na carteira da parceira')
ok(not EE.disponivel(), 'sem token, e-mail do escritorio desligado')

print('irmas, achados e pacote')
intims = [{'id': 1, 'processo': PROC, 'data': '2026-11-16'}, {'id': 2, 'processo': PROC, 'data': '2026-11-18'},
          {'id': 3, 'processo': PROC, 'data': '2026-11-30'}]
g = IRMAS.agrupar(intims, {1: {'ato': 'X'}, 2: {'ato': 'X'}, 3: {'ato': 'X'}})
ok(g.get(2, {}).get('primeira') == 1 and 3 not in g, 'irmas: mesmo ato em ate 3 dias uteis')
autos = [{'id': 10, 'tipo': 'movimento', 'nome': 'Devolvido o mandado - finalidade nao atingida', 'data': '2026-11-10'},
         {'id': 11, 'tipo': 'documento', 'nome': 'Certidao do oficial', 'data': '2026-11-10'}]
a = ACH.detectar(autos, ler_doc=lambda i: 'Certifico que o endereco e de condominio sem portaria, faltando bloco.')
ok(a and a[0]['tipo'] == 'citacao_negativa' and a[0]['grau'] == 'confirmado', 'achado: citacao negativa pela certidao')
pac = {'documentos': [{'encontrado': True, 'ref': 'abc1234', 'nome': 'Alvara', 'data': '2026-11-10',
                       'trecho': 'Valor liberado: R$ 1.234,56.'}]}
ok(PP.valores_citados(pac) and 'R$ 1.234,56' in PP.valores_citados(pac)[0], 'valores citados do alvara')

print('pedido de peca e licoes')
c = sqlite3.connect(':memory:')
try:
    PPECA.conferir(c, coord, PROC, 'CLIENTE', {'parceiros': {PROC: {'nome': 'Dr. X', 'modo': 'encaminhar'}}})
    ok(False, 'processo de parceiro bloqueia o Gerar peca')
except PermissionError:
    ok(True, 'processo de parceiro bloqueia o Gerar peca')
PPECA.conferir(c, coord, PROC, 'CLIENTE', {'parceiros': {PROC: {'nome': 'Dr. X', 'modo': 'conjunta'}}})
ok(True, 'parceria conjunta pode pedir a peca')
ok(PPECA.REVISOR_PADRAO is not None and all(s[2] and 'pab' not in s[2] for s in PPECA.SKILLS), 'skills e revisora do escritorio')
c.execute('CREATE TABLE tarefas (id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT, titulo TEXT, descricao TEXT, data TEXT, '
          'prioridade TEXT, status TEXT, origem TEXT, origem_ref TEXT, criado_por TEXT, criado_em REAL, atualizado_em REAL, '
          'concluida_em REAL, privada INTEGER)')
c.execute('CREATE TABLE tarefa_responsaveis (id INTEGER PRIMARY KEY AUTOINCREMENT, tarefa_id INTEGER, usuario_id INTEGER, '
          'nome TEXT, importante INTEGER, urgente INTEGER, concluido_em REAL)')
lic = LC.propor(c, outro, 'Equipe', 'Despacho de manifestacao sem prazo usa 5 dias, com alerta, em 20/11/2026.', hoje='2026-11-23')
try:
    LC.decidir(c, lic['registrada'], 'aprovar', outro)
    ok(False, 'so a titular decide a licao')
except PermissionError:
    ok(True, 'so a titular decide a licao')
LC.decidir(c, lic['registrada'], 'aprovar', coord, texto=None)
mem = LC.texto_memoria()
ok('5 dias' in mem and '20/11/2026' not in mem, 'licao aprovada entra na memoria, sem data')
from app.config import settings  # noqa: E402
ok(settings.ESCRITORIO_NOME in SL.persona(), 'persona da IA com o nome do escritorio da configuracao')
ok('LIÇÕES APROVADAS' in SL.memoria(), 'memoria de conferencia leva as licoes')

print('\n%s' % ('TUDO OK' if not FALHAS else '%d FALHA(S): %s' % (len(FALHAS), '; '.join(FALHAS))))
sys.exit(1 if FALHAS else 0)
