# -*- coding: utf-8 -*-
"""Teste OFFLINE (sem token, sem rede) do Infinitum como CANAL de WhatsApp e como GESTAO.

  1. canal: leitura do evento do webhook (varios formatos), deduplicacao, envio = gravar WA_RESPOSTA +
     WA_ENVIO_ID no card com MERGE, card achado pelo telefone (com/sem 55 e nono digito), aviso dos robos
     (card ou tarefa; canal dapi).
  2. gestao: Clientes e Processos lidos dos cadastros do Infinitum (busca por nome, CPF, telefone; processos
     do cliente por relacao; processo por numero; mapa de campos do JSON).
  3. fluxo do webhook com banco em memoria e o atendente de verdade (so a chamada ao modelo e simulada):
     operacional sai pelo Infinitum, juridico fica na fila de aprovacao, andamento vira rascunho, aprovacao
     sai pelo Infinitum, humano na conversa cala a IA, evento repetido nao responde duas vezes.

Precisa das dependencias do backend (requirements.txt: sqlalchemy, aiosqlite, pydantic-settings, fastapi).

    python testes/teste_infinitum_atendimento.py      -> imprime TUDO OK
"""
import asyncio
import json
import os
import re
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
for p in (RAIZ / 'INTEGRACOES', RAIZ / 'SYNC', RAIZ / 'SISTEMA' / 'backend'):
    sys.path.insert(0, str(p))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

TMP = Path(tempfile.mkdtemp(prefix='teste_inf_atend_'))
os.environ.update({
    'SISTEMA_JURIDICO': 'infinitum', 'ATENDIMENTO_CANAL': 'infinitum',
    'INFINITUM_PUBLIC_TOKEN': 'token-ficticio-de-teste', 'INFINITUM_ORG_ID': 'org-teste',
    'INFINITUM_POP_ATENDIMENTO': 'pop-atend', 'INFINITUM_RESPONSAVEL_ID': 'user-teste',
    'INFINITUM_DB_CLIENTES': 'db-clientes', 'INFINITUM_DB_PROCESSOS': 'db-processos',
    'INFINITUM_WEBHOOK_SECRET': 'segredo-de-teste', 'INFINITUM_ESTADO_DB': str(TMP / 'inf.db'),
    'APROVACAO_ALERTA_TEL': '35 90000-0001', 'ANTHROPIC_API_KEY': '',
    'DATABASE_URL': 'sqlite+aiosqlite:///' + str(TMP / 'sistema.db').replace('\\', '/'),
})
for apelido in ('WA_TELEFONE', 'WA_MENSAGEM', 'WA_MENSAGEM_ID', 'WA_RESPOSTA', 'WA_ENVIO_ID', 'WA_PENDENTE'):
    os.environ['INFINITUM_CAMPO_' + apelido] = 'f-' + apelido.lower()
os.environ['INFINITUM_CAMPO_WA_MENSAGEM_ID'] = ''          # sem id de mensagem: dedup pela janela

import requests  # noqa: E402


def _sem_rede(*a, **k):
    raise AssertionError('chamada de rede no teste offline: %s' % (a[:2],))


requests.request = requests.get = requests.post = requests.put = _sem_rede
requests.Session.request = _sem_rede

import infinitum as INF  # noqa: E402
import infinitum_whatsapp as W  # noqa: E402
import sistema_juridico as SJ  # noqa: E402

FALHAS, CASOS = [], [0]


def ok(cond, nome, extra=''):
    CASOS[0] += 1
    if not cond:
        FALHAS.append('%s %s' % (nome, extra))
    print('  [%s] %s%s' % ('ok' if cond else 'FALHA', nome, ('  -> %s' % (extra,)) if (extra and not cond) else ''))


# ===================================================================== Infinitum falso
TEL_A = '5535988887777'          # contato ficticio 1 (com nono digito)
TEL_B = '553533334444'           # contato ficticio 2 (fixo)


class InfinitumFalso:
    def __init__(self):
        self.cards = {
            'card-a': {'id': 'card-a', 'title': 'Maria Ficticia', 'pop_id': 'pop-atend', 'values': [
                {'field_id': 'f-wa_telefone', 'value': TEL_A},
                {'field_id': 'f-wa_mensagem', 'value': 'Oi, boa tarde'},
                {'field_id': 'f-outro', 'value': 'campo que nao pode sumir'}]},
            'card-b': {'id': 'card-b', 'title': 'Joao Ficticio', 'pop_id': 'pop-atend', 'values': [
                {'field_id': 'f-wa_telefone', 'value': '(35) 3333-4444'}]},
        }
        self.registros = {
            'db-clientes': [
                {'id': 'rec-c1', 'title': 'Maria Ficticia da Silva', 'values': {
                    'nome_completo': 'Maria Ficticia da Silva', 'documento': '000.000.001-91',
                    'celular': '(35) 98888-7777', 'email_cli': 'maria@exemplo.invalido'}},
                {'id': 'rec-c2', 'title': 'Joao Ficticio Souza', 'values': {
                    'nome_completo': 'Joao Ficticio Souza', 'documento': '000.000.002-72', 'celular': '35 3333-4444'}}],
            'db-processos': [
                {'id': 'rec-p1', 'title': 'Aposentadoria rural', 'values': {
                    'numero_cnj': '1000001-33.2026.4.06.3810', 'cliente_rel': [{'id': 'rec-c1', 'title': 'Maria Ficticia da Silva'}],
                    'area_proc': 'Previdenciario', 'fase_proc': 'Aguardando pericia',
                    'ult_mov': 'Pericia designada', 'data_ult_mov': '2026-11-20'}},
                {'id': 'rec-p2', 'title': 'Reclamacao trabalhista', 'values': {
                    'numero_cnj': '0010001-22.2026.5.03.0075', 'cliente_rel': 'rec-c2', 'area_proc': 'Trabalhista'}}],
        }
        self.chamadas, self.tarefas = [], []

    def __call__(self, method, url, headers, params, json):
        assert headers.get('X-Public-Token') == 'token-ficticio-de-teste'
        path = url.split('/api/v1/public', 1)[1]
        self.chamadas.append((method, path, json))
        m = re.match(r'^/cards/([^/]+)$', path)
        if m and method == 'GET':
            c = self.cards.get(m.group(1))
            return (200, {'data': c}) if c else (404, {'message': 'nao existe'})
        if m and method == 'PUT':
            self.cards[m.group(1)]['values'] = [dict(v) for v in json['values']]
            return 200, {'message': 'ok'}
        if method == 'GET' and path == '/cards':
            if int(params.get('page') or 1) > 1:
                return 200, {'data': []}
            return 200, {'data': [c for c in self.cards.values() if c['pop_id'] == params.get('pop_id')]}
        if method == 'GET' and path == '/database-records':
            regs = self.registros.get(params['database_id'], [])
            if int(params.get('page') or 1) > 1:
                return 200, {'records': [], 'pagination': {'total': len(regs)}}
            return 200, {'records': regs, 'pagination': {'page': 1, 'limit': 100, 'total': len(regs)}}
        if method == 'POST' and path == '/organizations/org-teste/tasks':
            self.tarefas.append(json)
            return 201, {'data': {'id': 'task-%d' % len(self.tarefas)}}
        return 404, {'message': 'rota nao simulada %s %s' % (method, path)}

    def valor(self, card, fid):
        return {v['field_id']: v['value'] for v in self.cards[card]['values']}.get(fid)

    def puts(self):
        return [c for c in self.chamadas if c[0] == 'PUT']


FAKE = InfinitumFalso()
INF._PADRAO = INF.Infinitum(transporte=FAKE)        # todo mundo (canal, adaptador) usa o falso
W._ESTADO = W.Estado(str(TMP / 'inf.db'))
mapa = TMP / 'infinitum_campos.json'
mapa.write_text(json.dumps({'clientes': {'nome': 'nome_completo', 'cpf': 'documento', 'telefone': 'celular',
                                         'email': 'email_cli'},
                            'processos': {'numero': 'numero_cnj', 'cliente': 'cliente_rel', 'area': 'area_proc',
                                          'fase': 'fase_proc', 'ultima_movimentacao': 'ult_mov',
                                          'data_movimentacao': 'data_ult_mov'}}), encoding='utf-8')
INF.caminho_mapa = lambda: str(mapa)

# =====================================================================
print('\n1) Canal: chegada pelo webhook')
# =====================================================================
ok(W.mesmo_telefone('5535988887777', '(35) 98888-7777') and W.mesmo_telefone('3588887777', '35988887777')
   and not W.mesmo_telefone('35988887777', '35988887770'), 'telefone com/sem 55 e com/sem nono digito')
ev = W.ler_evento({'event': 'card.field_updated', 'data': {'card': {'id': 'card-a', 'name': 'Maria Ficticia'}}})
ok(ev.get('card_id') == 'card-a' and ev.get('telefone') == TEL_A and ev.get('texto') == 'Oi, boa tarde',
   'webhook com o id do card aninhado: rele o card e pega telefone e mensagem', ev)
ev2 = W.ler_evento({'event': 'card.updated', 'data': {'card': {'id': 'card-a'}}})
ok(ev2.get('ignorar', '').startswith('evento repetido'), 'mesmo evento de novo (ex.: o nosso PUT disparou o webhook) e ignorado')
ev3 = W.ler_evento({'cardId': 'card-b', 'mensagem': 'Quero saber do meu processo'})
ok(ev3.get('texto') == 'Quero saber do meu processo' and ev3.get('telefone') == '553533334444',
   'formato alternativo: cardId + mensagem no corpo (campo vazio no card)', ev3)
ok(W.ler_evento({'card_id': 'card-x'}).get('ignorar', '').startswith('card card-x nao lido'), 'card inexistente: ignora sem quebrar')
ok(W.ler_evento('lixo').get('ignorar') == 'corpo invalido', 'corpo invalido: ignora')
ok(W.segredo_ok('segredo-de-teste') and not W.segredo_ok('errado') and not W.segredo_ok(''), 'segredo do webhook conferido')

# =====================================================================
print('\n2) Canal: saida pelo Infinitum')
# =====================================================================
okk, envio = W.enviar_texto(None, '(35) 98888-7777', 'Ola! Recebi sua mensagem.')
put = FAKE.puts()[-1]
vals = {v['field_id']: v['value'] for v in put[2]['values']}
ok(okk and put[1] == '/cards/card-a', 'envio acha o card pelo telefone e grava no card', put[1])
ok(vals.get('f-wa_resposta') == 'Ola! Recebi sua mensagem.' and vals.get('f-wa_envio_id') == envio,
   'WA_RESPOSTA = texto e WA_ENVIO_ID = id novo (gatilho da automacao nativa)')
ok(vals.get('f-outro') == 'campo que nao pode sumir' and vals.get('f-wa_mensagem') == 'Oi, boa tarde',
   'PUT com MERGE: os outros campos do card continuam')
okk2, envio2 = W.enviar_texto(None, TEL_A, 'Ola! Recebi sua mensagem.')
ok(okk2 and envio2 != envio, 'a mesma resposta de novo gera outro WA_ENVIO_ID (dispara de novo)')
ok(W.enviar_texto(None, TEL_A, '  ')[0] is False, 'texto vazio nao vai')
r_sem = W.enviar_texto(None, '5511900000000', 'teste')
ok(r_sem[0] is False and 'sem card' in r_sem[1], 'telefone sem card no POP: falha com motivo (nao inventa)')
salvo = os.environ.pop('INFINITUM_CAMPO_WA_ENVIO_ID')
r_cfg = W.enviar_texto(None, TEL_A, 'x')
os.environ['INFINITUM_CAMPO_WA_ENVIO_ID'] = salvo
ok(r_cfg[0] is False and 'INFINITUM_CAMPO_WA_ENVIO_ID' in r_cfg[1], 'sem o campo gatilho no .env: falha com o motivo')
a_ok, a_info = W.enviar_aviso('5511900000000', 'Prazos do dia - resumo ficticio')
ok(a_ok and a_info['via'] == 'infinitum_tarefa' and FAKE.tarefas[-1]['description'].startswith('Prazos do dia')
   and FAKE.tarefas[-1]['assigned_to_ids'] == ['user-teste'], 'aviso sem card do telefone vira tarefa no Infinitum')
ok(W.enviar_aviso(TEL_B, 'aviso')[1]['via'] == 'infinitum_card', 'aviso para telefone com card sai pelo card')
os.environ['ATENDIMENTO_CANAL'] = 'dapi'


class _DapiFalso:
    enviados = []

    @staticmethod
    def enviar_texto(tel, texto):
        _DapiFalso.enviados.append((tel, texto))
        return True, {'id': 'x'}


sys.modules['wa_dapi'] = _DapiFalso
r_dapi = W.enviar_aviso('35988887777', 'resumo')
os.environ['ATENDIMENTO_CANAL'] = 'infinitum'
ok(r_dapi[0] and r_dapi[1]['via'] == 'dapi' and _DapiFalso.enviados, 'ATENDIMENTO_CANAL=dapi usa a D-API')
ok(W.canal() == 'infinitum', 'canal padrao = infinitum')

# =====================================================================
print('\n3) Gestao: cadastros do Infinitum')
# =====================================================================
ok(INF.mapa_cadastros()['clientes']['cpf'] == 'documento', 'mapa de campos lido do JSON')
ok(SJ.buscar_cliente('maria ficticia')['id'] == 'rec-c1', 'busca cliente pelo nome (sem acento, parcial)')
ok(SJ.buscar_cliente('000.000.002-72')['id'] == 'rec-c2', 'busca cliente pelo CPF')
ok(SJ.buscar_cliente('35 98888-7777')['nome'] == 'Maria Ficticia da Silva', 'busca cliente pelo telefone')
ok(SJ.buscar_cliente('Fulano Inexistente') is None, 'cliente inexistente = None')
procs = SJ.listar_processos(cliente=SJ.buscar_cliente('maria'))
ok([p['numero'] for p in procs] == ['1000001-33.2026.4.06.3810'] and procs[0]['cliente'] == 'Maria Ficticia da Silva',
   'processos do cliente pela relacao do cadastro', procs)
ok([p['id'] for p in SJ.listar_processos(telefone='553533334444')] == ['rec-p2'], 'processos pelo telefone do cliente (relacao por id)')
ok(SJ.buscar_processo('00100012220265030075')['id'] == 'rec-p2', 'processo pelo numero (so digitos)')
f = SJ.ficha_cliente('Maria')
ok(f and f['cliente']['email'] == 'maria@exemplo.invalido' and len(f['processos']) == 1, 'ficha: cliente + processos')
anda = SJ.processos_para_andamento(TEL_A)
ok(anda and anda[0]['andamentos'][0]['texto'] == 'Pericia designada' and anda[0]['fase'] == 'Aguardando pericia',
   'processos no formato do rascunho de andamento')
gravado = TMP / 'mapa_novo.json'
gravado.write_text(json.dumps({'clientes': {'nome': 'ajuste_manual'}}), encoding='utf-8')
INF.gravar_mapa({'clientes': {'nome': 'nome', 'cpf': 'cpf'}}, str(gravado))
g = json.loads(gravado.read_text(encoding='utf-8'))
ok(g['clientes'] == {'nome': 'ajuste_manual', 'cpf': 'cpf'}, '--gravar-mapa nao sobrescreve ajuste feito a mao')
ok(INF._sugestao_cadastro('processos', 'parte_contraria', 'Parte contraria') == 'parte_contraria'
   and INF._sugestao_cadastro('clientes', 'cpf_cnpj', 'CPF/CNPJ') == 'cpf', 'sugestao de campo do --mapa')

# =====================================================================
print('\n4) Fluxo do webhook com o atendente (banco em memoria)')
# =====================================================================
try:
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from app.database import Base
    from app.routers import infinitum_webhook as R
    from app.whatsapp import atendente
    from app.whatsapp.models import Aprovacao, Conversa, Mensagem
except ImportError as e:
    print('\nFALTA DEPENDENCIA DO BACKEND (%s): instale SISTEMA/backend/requirements.txt' % e)
    sys.exit(2)

RESPOSTAS = []


def responder_falso(hist, pre=False, dados=None, nome=''):
    """So a chamada ao modelo e simulada; interpretar() + decidir() (guarda juridica) sao os de verdade."""
    bruto = RESPOSTAS.pop(0)
    return atendente.decidir(atendente.interpretar(bruto), hist, nome)


async def fluxo():
    eng = create_async_engine(os.environ['DATABASE_URL'])
    async with eng.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    Sessao = async_sessionmaker(eng, expire_on_commit=False)

    def muda_msg(card, texto):
        for v in FAKE.cards[card]['values']:
            if v['field_id'] == 'f-wa_mensagem':
                v['value'] = texto
                return
        FAKE.cards[card]['values'].append({'field_id': 'f-wa_mensagem', 'value': texto})

    # (a) operacional: sai pelo Infinitum
    muda_msg('card-a', 'Boa tarde, meu pai foi negado no INSS')
    RESPOSTAS.append('<cliente>Oi! Aqui e a Clara. Qual o nome do seu pai?</cliente><rascunho_dra></rascunho_dra>'
                     '<ficha>area=previdenciario; assunto=bpc; nome=; pronto=nao; resumo=pai negado</ficha>')
    n_puts = len(FAKE.puts())
    r = await R.processar_evento({'data': {'card': {'id': 'card-a'}}}, responder=responder_falso, sessao=Sessao)
    ok(r.get('enviado') and len(FAKE.puts()) == n_puts + 1, 'resposta operacional saiu pelo Infinitum', r)
    ok('Qual o nome do seu pai' in FAKE.valor('card-a', 'f-wa_resposta'), 'texto gravado em WA_RESPOSTA')
    ok(FAKE.valor('card-a', 'f-wa_resposta').startswith('*'), 'mensagem assinada como o atendimento padrao')
    async with Sessao() as db:
        conv = (await db.execute(select(Conversa))).scalars().first()
        msgs = (await db.execute(select(Mensagem).where(Mensagem.conversa_id == conv.id))).scalars().all()
        ok(conv.contato_telefone == TEL_A and conv.tag, 'conversa criada no sistema com a area', (conv.contato_telefone, conv.tag))
        ok([m.origem for m in msgs] == ['contato', 'ia'], 'mensagem recebida e resposta gravadas na conversa')

    # (b) o mesmo webhook de novo (nosso PUT dispara "card atualizado"): nao responde duas vezes
    r = await R.processar_evento({'data': {'card': {'id': 'card-a'}}}, responder=responder_falso, sessao=Sessao)
    ok(r.get('ignorado', '').startswith('evento repetido') and not RESPOSTAS, 'evento repetido nao chama a IA de novo')

    # (c) juridico: a guarda segura, vai para a fila, o cliente recebe a frase neutra
    muda_msg('card-a', 'Ele tem direito ao BPC?')
    RESPOSTAS.append('<cliente>Sim, ele tem direito ao BPC e vai receber R$ 1.518,00 por mes.</cliente>'
                     '<rascunho_dra></rascunho_dra><ficha>area=previdenciario; assunto=bpc; nome=; pronto=nao; resumo=x</ficha>')
    n_tarefas = len(FAKE.tarefas)
    r = await R.processar_evento({'data': {'card': {'id': 'card-a'}}}, responder=responder_falso, sessao=Sessao)
    enviado = FAKE.valor('card-a', 'f-wa_resposta')
    ok(r.get('segurados') and 'direito' not in enviado.lower() and 'R$' not in enviado,
       'conteudo juridico NAO sai; vai para a fila de aprovacao', enviado)
    ok('direito' in (FAKE.valor('card-a', 'f-wa_pendente') or ''), 'pendente espelhado no card (WA_PENDENTE)')
    ok(len(FAKE.tarefas) == n_tarefas + 1 and 'aguardando a sua aprova' in FAKE.tarefas[-1]['description'],
       'aviso de aprovacao para a advogada pelo canal (sem card do telefone dela -> tarefa)')
    async with Sessao() as db:
        item = (await db.execute(select(Aprovacao))).scalars().first()
        ok(item and item.status == 'aguardando' and 'direito' in item.rascunho, 'item aguardando na fila')

        class Adv:
            id, email, nome, papel = 999, 'advogada@exemplo.invalido', 'Dra. Ficticia', 'admin'
        ok_ap, info = await R.enviar_aprovado(db, item, Adv(), 'Seu pai pode ter direito; vou te explicar na consulta.')
        ok(ok_ap and item.status == 'enviado' and 'vou te explicar' in FAKE.valor('card-a', 'f-wa_resposta')
           and FAKE.valor('card-a', 'f-wa_resposta').startswith('*Dra. Ficticia:*'),
           'aprovado: sai pelo Infinitum assinado por quem aprovou', info)
        ok((await R.enviar_aprovado(db, item, Adv()))[0] is False, 'item ja enviado nao sai de novo')

    # (d) andamento: rascunho com os processos do cadastro do Infinitum, na fila
    muda_msg('card-a', 'Como esta o meu processo?')
    RESPOSTAS.append('<cliente>Vou pedir para a Dra. conferir.</cliente><rascunho_dra></rascunho_dra>'
                     '<ficha>area=previdenciario; assunto=andamento; nome=Maria; pronto=nao; resumo=x</ficha>')
    r = await R.processar_evento({'data': {'card': {'id': 'card-a'}}}, responder=responder_falso, sessao=Sessao)
    async with Sessao() as db:
        itens = (await db.execute(select(Aprovacao).where(Aprovacao.tipo == 'andamento'))).scalars().all()
        ok(itens and '1000001-33.2026.4.06.3810' in itens[0].rascunho and 'marcada a per' in itens[0].rascunho,
           'andamento: rascunho com o processo do cadastro do Infinitum, na fila', [i.rascunho[:80] for i in itens])

    # (e) humano assumiu a conversa: a IA nao responde
    async with Sessao() as db:
        conv = (await db.execute(select(Conversa))).scalars().first()
        db.add(Mensagem(conversa_id=conv.id, origem='atendente', autor='equipe@exemplo.invalido', tipo='texto',
                        conteudo='Oi, aqui e da equipe.'))
        await db.commit()
    muda_msg('card-a', 'Obrigada!')
    RESPOSTAS.append('<cliente>nao deveria sair</cliente><rascunho_dra></rascunho_dra><ficha>area=; pronto=nao</ficha>')
    r = await R.processar_evento({'data': {'card': {'id': 'card-a'}}}, responder=responder_falso, sessao=Sessao)
    ok(r.get('ia') == 'humano_na_conversa' and RESPOSTAS, 'humano na conversa: a IA fica quieta')
    RESPOSTAS.clear()
    await eng.dispose()


asyncio.run(fluxo())

# =====================================================================
print('\n%d verificacoes, %d falha(s)' % (CASOS[0], len(FALHAS)))
if FALHAS:
    for f in FALHAS:
        print('FALHOU:', f)
    sys.exit(1)
print('TUDO OK')
