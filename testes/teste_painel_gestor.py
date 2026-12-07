# -*- coding: utf-8 -*-
"""Teste OFFLINE do Painel do Gestor (sem WhatsApp, sem IA, sem integração externa).

Roda sobre uma CÓPIA do banco (nunca o banco real) e prova:
  1. sem login o servidor recusa (401) todas as rotas do painel;
  2. o gestor (admin) recebe financeiro e equipe;
  3. a advogada (id 3) NÃO recebe financeiro, comercial nem equipe em /resumo, nem robô, porta, pessoa ou livro
     do financeiro em /escritorio, nem eventos do financeiro em /eventos (confere o JSON, não a tela);
  4. um POST de trabalho (criar tarefa) gera início e fim em /eventos;
  5. o registro manual evento() dos scripts agendados aparece em /eventos.

    python testes/teste_painel_gestor.py            -> imprime TUDO OK
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BACK = RAIZ / 'SISTEMA' / 'backend'
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

TMP = Path(tempfile.mkdtemp(prefix='teste_painel_'))
ORIG = Path(os.getenv('TESTE_DB_ORIGEM') or (BACK / 'sistema_esc.db'))
DB = TMP / 'sistema_teste.db'
if ORIG.exists():
    import sqlite3 as _sq  # cópia consistente (inclui o que ainda está no -wal), só leitura no original
    _o = _sq.connect(f'file:{ORIG.as_posix()}?mode=ro', uri=True)
    _d = _sq.connect(DB)
    _o.backup(_d)
    _d.close()
    _o.close()
os.environ['DATABASE_URL'] = 'sqlite+aiosqlite:///' + DB.as_posix()
os.environ['SISTEMA_DB'] = str(DB)
os.environ['ESC_SIMULAR'] = '1'
os.environ.setdefault('JWT_SECRET', 'teste-painel-gestor-' + 'x' * 20)
os.chdir(BACK)
sys.path.insert(0, str(BACK))

from fastapi.testclient import TestClient  # noqa: E402
from app.main_vps import app  # noqa: E402
from app.security import criar_token  # noqa: E402
from app import painel_eventos as PE  # noqa: E402

FALHAS = []


def confere(cond, msg):
    print(('  ok   ' if cond else '  FALHA ') + msg)
    if not cond:
        FALHAS.append(msg)


def tem_fin(obj):
    """Procura qualquer rastro do financeiro no JSON."""
    s = str(obj).lower()
    return any(k in s for k in ("'financeiro'", 'renatinho', 'asaas', 'a_receber', 'recebido no mês'))


with TestClient(app) as cli:
    confere(PE.caminho_db() == str(DB.resolve()), f'eventos no banco de TESTE ({PE.caminho_db()})')
    import sqlite3
    con = sqlite3.connect(DB)
    us = {r[0]: r for r in con.execute('SELECT id, email, nome, papel FROM usuarios')}
    con.close()
    adm = us[1]
    adv = next((u for u in us.values() if u[3] == 'advogado'), None)
    confere(adm[3] == 'admin' and adv is not None, f'usuarios de teste: admin={adm[1]} advogada={adv and adv[1]}')
    H_ADM = {'Authorization': 'Bearer ' + criar_token(adm[1], adm[3], adm[2])}
    H_ADV = {'Authorization': 'Bearer ' + criar_token(adv[1], adv[3], adv[2])}

    print('1. sem login')
    for rota in ('eu', 'resumo', 'escritorio', 'eventos', 'mesa'):
        r = cli.get('/api/painel-gestor/' + rota)
        confere(r.status_code == 401, f'/{rota} sem token -> {r.status_code}')

    print('2. gestor')
    eu = cli.get('/api/painel-gestor/eu', headers=H_ADM).json()
    confere(eu['gestor'] and eu['financeiro'] and 'financeiro' in eu['departamentos'], f'/eu admin: {eu["departamentos"]}')
    res = cli.get('/api/painel-gestor/resumo', headers=H_ADM)
    confere(res.status_code == 200, f'/resumo admin -> {res.status_code}')
    sec = res.json()['secoes']
    confere({'juridico', 'atendimento', 'comercial', 'financeiro', 'equipe'} <= set(sec), f'seções do gestor: {sorted(sec)}')
    esc = cli.get('/api/painel-gestor/escritorio', headers=H_ADM).json()
    confere(len(esc['pessoas']) >= 5 and len(esc['robos']) > 20 and len(esc['portas']) >= 8 and len(esc['livros']) > 10,
            f"escritório do gestor: {len(esc['pessoas'])} pessoas, {len(esc['robos'])} robôs, "
            f"{len(esc['portas'])} portas, {len(esc['livros'])} livros")
    confere(all(set(p) == {'id', 'nome', 'ligada'} and isinstance(p['ligada'], bool) for p in esc['portas']),
            'portas só com id/nome/ligada (nenhum valor de chave)')
    confere(any(r['depto'] == 'financeiro' for r in esc['robos']), 'gestor vê robôs do financeiro')
    mesa = cli.get('/api/painel-gestor/mesa', headers=H_ADM).json()
    confere([d['id'] for d in mesa['departamentos']] == ['juridico', 'atendimento', 'comercial', 'financeiro'], 'mesa do gestor: 4 departamentos')

    print('3. advogada (sem financeiro)')
    eu = cli.get('/api/painel-gestor/eu', headers=H_ADV).json()
    confere(not eu['gestor'] and not eu['financeiro'] and eu['departamentos'] == ['juridico', 'atendimento'], f'/eu advogada: {eu["departamentos"]}')
    sec = cli.get('/api/painel-gestor/resumo', headers=H_ADV).json()['secoes']
    confere(set(sec) == {'juridico', 'atendimento'}, f'seções da advogada: {sorted(sec)}')
    confere(not tem_fin(sec), 'resumo da advogada sem nenhum dado financeiro')
    esc = cli.get('/api/painel-gestor/escritorio', headers=H_ADV).json()
    confere(all(r['depto'] in ('juridico', 'atendimento') for r in esc['robos']), 'robôs só do jurídico e atendimento')
    confere(not any(p['id'] in ('asaas', 'meta', 'zapsign') for p in esc['portas']), f"portas: {[p['id'] for p in esc['portas']]}")
    confere(not any(p['depto'] in ('financeiro', 'comercial') for p in esc['pessoas']), f"pessoas: {[p['id'] for p in esc['pessoas']]}")
    confere(all(l['depto'] in ('juridico', 'atendimento') for l in esc['livros']), 'livros só do jurídico e atendimento')
    confere(not tem_fin(esc), 'escritório da advogada sem rastro do financeiro')
    mesa = cli.get('/api/painel-gestor/mesa', headers=H_ADV).json()
    confere([d['id'] for d in mesa['departamentos']] == ['juridico', 'atendimento'], 'mesa da advogada: jurídico e atendimento')

    print('4. trabalho real gera eventos')
    ultimo = cli.get('/api/painel-gestor/eventos', headers=H_ADM).json()['ultimo_id']
    r = cli.post('/api/tarefas', headers=H_ADM, json={'tipo': 'ROTEIRO', 'titulo': 'Teste do painel do gestor'})
    confere(r.status_code in (200, 201), f'POST /api/tarefas -> {r.status_code}')
    evs = cli.get(f'/api/painel-gestor/eventos?desde={ultimo}', headers=H_ADM).json()['eventos']
    tipos = [(e['quem'], e['tipo']) for e in evs]
    confere(('assistente', 'inicio') in tipos and ('assistente', 'fim') in tipos, f'eventos da tarefa: {tipos}')
    confere(any(e.get('usuario') == adm[1] for e in evs), 'evento guarda quem fez (gestor vê o usuário)')
    r = cli.post('/api/fin/cobranca/enviar', headers=H_ADM, json={})  # recusa por falta de dado, mas é trabalho do financeiro
    evs_g = cli.get(f'/api/painel-gestor/eventos?desde={ultimo}', headers=H_ADM).json()['eventos']
    confere(any(e['quem'] == 'renatinho' for e in evs_g), f'gestor vê o evento do financeiro (POST -> {r.status_code})')
    evs_adv = cli.get(f'/api/painel-gestor/eventos?desde={ultimo}', headers=H_ADV).json()['eventos']
    confere(not any(e['quem'] == 'renatinho' for e in evs_adv), 'advogada não recebe evento do financeiro')
    confere(all('usuario' not in e for e in evs_adv), 'advogada não recebe e-mail de quem fez')
    confere(any(e['quem'] == 'assistente' for e in evs_adv), 'advogada vê o evento do jurídico')
    r = cli.get('/api/tarefas', headers=H_ADM)
    evs2 = cli.get(f'/api/painel-gestor/eventos?desde={ultimo}', headers=H_ADM).json()['eventos']
    confere(len([e for e in evs2 if e['quem'] == 'assistente']) == 2, 'GET não gera evento')

    print('5. registro manual dos scripts')
    ultimo = evs2[-1]['id']
    with PE.evento('agatha', alvo='djen', texto='leitura do DJEN (teste)'):
        pass
    evs = cli.get(f'/api/painel-gestor/eventos?desde={ultimo}', headers=H_ADV).json()['eventos']
    confere([(e['quem'], e['tipo']) for e in evs] == [('agatha', 'inicio'), ('agatha', 'fim')], f'evento() manual: {[(e["quem"], e["tipo"]) for e in evs]}')
    try:
        with PE.evento('agatha', alvo='djen', texto='falha de teste'):
            raise ValueError('x')
    except ValueError:
        pass
    evs = PE.listar(ultimo)
    confere(evs[-1]['tipo'] == 'fim' and 'falhou' in evs[-1]['texto'], 'evento() marca falha e devolve a exceção')

shutil.rmtree(TMP, ignore_errors=True)
print()
print('TUDO OK' if not FALHAS else f'{len(FALHAS)} FALHA(S): ' + '; '.join(FALHAS))
sys.exit(1 if FALHAS else 0)
