"""Raio-X por CNPJ: cadastro (BrasilAPI), PGFN (Lista de Devedores), certidoes (CND federal, FGTS),
analise (IA ou regras) e custo.

Regras de custo (o que mais importa aqui):
  - cache de 24h por CNPJ+fonte (trib_cache): dentro do prazo nao cobra de novo, salvo forcar=true;
  - teto mensal INFOSIMPLES_TETO_MENSAL: se o gasto do mes + estimativa passar do teto, a fonte e pulada
    com aviso (o Raio-X sai parcial, nunca erro);
  - cada consulta paga vira linha em trib_gastos logo apos a resposta (commit imediato).
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta

import requests
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..database import AsyncSessionLocal
from . import infosimples as IS
from .banco import TribCache, TribConsulta, TribGasto

log = logging.getLogger('tributario.raiox')

CACHE_HORAS = 24
VEREDITOS = ('OPORTUNIDADE', 'CAUTELA', 'URGENTE', 'SEM_DIVIDA')
BRASILAPI = 'https://brasilapi.com.br/api/cnpj/v1/{cnpj}'


class ErroCadastro(Exception):
    pass


def agora() -> datetime:
    return datetime.utcnow()


def estrutura_vazia() -> dict:
    """Formato do GET /raiox/{id} mesmo enquanto o Raio-X ainda esta rodando."""
    return {
        'cadastro': {},
        'pgfn': {'total': 0.0, 'inscricoes': [], 'por_natureza': {}, 'ajuizado': 0.0,
                 'nao_ajuizado': 0.0, 'separado': False},
        'certidoes': {'cnd_federal': {'status': None, 'validade': None, 'url': None},
                      'fgts': {'status': None, 'validade': None, 'url': None}},
        'execucoes': [],
        'analise': {'veredito': None, 'resumo': '', 'pontos': [], 'proximos_passos': [], 'modo': None},
        'custos': [],
        'avisos': [],
    }


# ---------------------------------------------------------------- cache e teto (banco)
async def gasto_do_mes(db: AsyncSession) -> float:
    inicio = agora().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    r = await db.execute(select(func.coalesce(func.sum(TribGasto.valor), 0.0)).where(TribGasto.data >= inicio))
    return float(r.scalar() or 0.0)


async def cache_obter(db: AsyncSession, cnpj: str, fonte: str):
    limite = agora() - timedelta(hours=CACHE_HORAS)
    r = await db.execute(select(TribCache).where(
        TribCache.cnpj == cnpj, TribCache.fonte == fonte, TribCache.obtido_em >= limite
    ).order_by(TribCache.obtido_em.desc()).limit(1))
    linha = r.scalar_one_or_none()
    return json.loads(linha.payload) if linha else None


async def cache_gravar(db: AsyncSession, cnpj: str, fonte: str, payload: dict) -> None:
    await db.execute(delete(TribCache).where(TribCache.cnpj == cnpj, TribCache.fonte == fonte))
    db.add(TribCache(cnpj=cnpj, fonte=fonte, obtido_em=agora(), payload=json.dumps(payload, ensure_ascii=False)))


async def consulta_com_custo(db: AsyncSession, fonte: str, cnpj: str, params: dict, forcar: bool,
                             avisos: list, custos: list):
    """Consulta paga com cache de 24h e teto mensal. Devolve a resposta, ou None (aviso preenchido)."""
    if not forcar:
        cache = await cache_obter(db, cnpj, fonte)
        if cache is not None:
            return cache
    simular = IS.simulado()
    if not simular:
        gasto = await gasto_do_mes(db)
        estimativa = settings.INFOSIMPLES_CUSTO_ESTIMADO
        if gasto + estimativa > settings.INFOSIMPLES_TETO_MENSAL:
            avisos.append(f'{fonte}: pulada, teto mensal da Infosimples atingido '
                          f'(gasto no mes R$ {gasto:.2f} de R$ {settings.INFOSIMPLES_TETO_MENSAL:.2f})')
            return None
    try:
        resposta = await IS.consultar(fonte, params)
    except IS.ErroInfosimples as e:
        avisos.append(str(e)[:300])
        return None
    if simular:
        valor = 0.0
    else:
        preco = IS.preco(resposta)
        valor = preco if preco is not None else settings.INFOSIMPLES_CUSTO_ESTIMADO
    custos.append({'fonte': fonte, 'valor': round(valor, 2)})
    if not simular:
        db.add(TribGasto(fonte=fonte, cnpj=cnpj, valor=valor, data=agora()))
    await cache_gravar(db, cnpj, fonte, resposta)
    await db.commit()  # o gasto e o cache ficam gravados mesmo se a coleta falhar depois
    return resposta


# ---------------------------------------------------------------- cadastro (BrasilAPI, gratis)
def _brasilapi_sync(cnpj: str) -> dict:
    r = requests.get(BRASILAPI.format(cnpj=cnpj), timeout=30)
    if r.status_code == 404:
        raise ErroCadastro('CNPJ nao encontrado na BrasilAPI')
    if r.status_code != 200:
        raise ErroCadastro(f'BrasilAPI respondeu HTTP {r.status_code}')
    return r.json()


def mapear_cadastro(b: dict) -> dict:
    return {
        'razao_social': b.get('razao_social') or '',
        'nome_fantasia': b.get('nome_fantasia') or '',
        'situacao': b.get('descricao_situacao_cadastral') or '',
        'porte': b.get('porte') or '',
        'simples': bool(b.get('opcao_pelo_simples')),
        'mei': bool(b.get('opcao_pelo_mei')),
        'cnae': b.get('cnae_fiscal_descricao') or '',
        'municipio': b.get('municipio') or '',
        'uf': b.get('uf') or '',
        'socios': [s.get('nome_socio') for s in (b.get('qsa') or []) if s.get('nome_socio')],
    }


async def cadastro_cnpj(cnpj: str) -> dict:
    if IS.simulado():
        return mapear_cadastro(IS.fixture('cadastro.json'))
    return mapear_cadastro(await asyncio.to_thread(_brasilapi_sync, cnpj))


# ---------------------------------------------------------------- mapeamento das respostas
def _primeiro(resposta: dict | None) -> dict:
    dados = (resposta or {}).get('data') or []
    return dados[0] if dados and isinstance(dados[0], dict) else {}


def mapear_pgfn(resposta: dict | None) -> dict:
    d = _primeiro(resposta)
    inscricoes = []
    for i in d.get('inscricoes') or []:
        inscricoes.append({
            'numero': str(i.get('numero') or ''),
            'natureza': i.get('natureza') or '',
            'situacao': i.get('situacao') or '',
            'valor': float(i.get('valor') or 0),
            'ajuizada': bool(i.get('ajuizada')),
            'data_inscricao': i.get('data_inscricao') or '',
            'devedor_tipo': i.get('devedor_tipo') or '',
        })
    separado = bool(inscricoes)
    ajuizado = round(sum(i['valor'] for i in inscricoes if i['ajuizada']), 2)
    nao_ajuizado = round(sum(i['valor'] for i in inscricoes if not i['ajuizada']), 2)
    total = float(d.get('total_divida') or 0) or round(sum(i['valor'] for i in inscricoes), 2)
    por_natureza = {}
    for n in d.get('naturezas_debitos') or []:
        chave = n.get('descricao') or n.get('debitos') or 'outros'
        por_natureza[chave] = float(n.get('total') or 0)
    return {
        'total': round(total, 2),
        'inscricoes': inscricoes,
        'por_natureza': por_natureza,
        'ajuizado': ajuizado,
        'nao_ajuizado': nao_ajuizado,
        'separado': separado,
        'nome': d.get('nome') or '',
    }


def mapear_certidao(resposta: dict | None) -> dict:
    if resposta is None:  # pulada pelo teto ou com erro: nao e "desconhecido", e "nao consultada"
        return {'status': 'nao consultada', 'validade': None, 'url': None}
    d = _primeiro(resposta)
    recibos = (resposta or {}).get('site_receipts') or []
    return {
        'status': d.get('situacao') or d.get('status') or 'desconhecido',
        'validade': d.get('validade'),
        'url': recibos[0] if recibos else None,
    }


# ---------------------------------------------------------------- analise
def analise_por_regras(pgfn: dict, certidoes: dict) -> dict:
    total, ajuizado, nao = pgfn['total'], pgfn['ajuizado'], pgfn['nao_ajuizado']
    limite = settings.TRIBUTARIO_LIMITE_URGENTE
    pontos = [f'Divida total R$ {total:,.2f}; ajuizada R$ {ajuizado:,.2f}; nao ajuizada R$ {nao:,.2f}.']
    proximos = []
    if total <= 0:
        veredito = 'SEM_DIVIDA'
        proximos.append('Sem divida inscrita na PGFN: manter o cliente monitorado.')
    elif not pgfn['separado']:
        veredito = 'CAUTELA'
        pontos.append('Divida sem separacao entre ajuizada e nao ajuizada nesta coleta.')
        proximos.append('Conferir as inscricoes antes de qualquer decisao.')
    elif ajuizado >= limite:
        veredito = 'URGENTE'
        pontos.append(f'Divida ajuizada acima de R$ {limite:,.2f}: risco de penhora.')
        proximos.append('Verificar penhora, garantia e prazo de embargos antes de qualquer proposta.')
    elif ajuizado > 0:
        veredito = 'CAUTELA'
        pontos.append('Ha divida ajuizada: a execucao pode estar em curso.')
        proximos.append('Conferir execucoes e a situacao das inscricoes ajuizadas.')
    else:
        veredito = 'OPORTUNIDADE'
        proximos.append('Avaliar a CAPAG no Regularize e a via de transacao (edital conferido no dia).')
    cnd = certidoes.get('cnd_federal', {}).get('status')
    if cnd:
        pontos.append(f'CND federal: {cnd}.')
    return {'veredito': veredito, 'resumo': '(sem IA) Analise por regras simples sobre os dados coletados.',
            'pontos': pontos, 'proximos_passos': proximos, 'modo': 'regras'}


SYS_ANALISE = (
    'Voce e tributarista do Santos & Soares Advogados (Porto Alegre/RS). Analise SOMENTE os dados JSON '
    'enviados, sem inventar. Responda SOMENTE com um JSON: '
    '{"veredito":"OPORTUNIDADE|CAUTELA|URGENTE|SEM_DIVIDA","resumo":"ate 4 frases",'
    '"pontos":["..."],"proximos_passos":["..."]}. '
    'Regras: OPORTUNIDADE = divida so nao ajuizada; CAUTELA = ha ajuizada ou dados incompletos; '
    'URGENTE = ajuizada de valor alto ou risco de penhora; SEM_DIVIDA = nada inscrito. '
    'Faixas A e B nao tem desconto (so entrada facilitada); o desconto esta nas faixas C e D. '
    'Nunca cite edital, percentual, desconto ou data de corte de memoria: diga "conferir no Regularize no dia". '
    'Revisao da CAPAG so se houver ganho de faixa confirmado. Nao invente numero de processo.'
)


def _analise_ia_sync(dados: dict) -> dict | None:
    from .. import claude_plano
    texto = json.dumps(dados, ensure_ascii=False)[:12000]
    try:
        r = claude_plano.perguntar_json(f'DADOS COLETADOS:\n{texto}', system=SYS_ANALISE,
                                        model='sonnet', origem='tributario-raiox', timeout=240)
    except Exception as e:  # ponte fora do ar, pausa do plano, etc.
        log.info('analise por IA indisponivel: %s', type(e).__name__)
        return None
    return r if isinstance(r, dict) else None


def _validar_ia(r: dict, pgfn: dict) -> dict | None:
    veredito = str(r.get('veredito') or '').upper().strip()
    if veredito not in VEREDITOS:
        return None
    if pgfn['total'] <= 0:
        veredito = 'SEM_DIVIDA'  # regra dura: sem divida nao ha outro veredito
    return {
        'veredito': veredito,
        'resumo': str(r.get('resumo') or '')[:800],
        'pontos': [str(p)[:300] for p in (r.get('pontos') or [])][:8],
        'proximos_passos': [str(p)[:300] for p in (r.get('proximos_passos') or [])][:6],
        'modo': 'ia',
    }


async def analisar(pgfn: dict, certidoes: dict, cadastro: dict, avisos: list) -> dict:
    if IS.simulado():
        resultado = analise_por_regras(pgfn, certidoes)
        resultado['resumo'] = '(sem IA: modo simulado, nenhuma IA foi chamada) ' + resultado['resumo']
        return resultado
    dados = {'cadastro': {k: cadastro.get(k) for k in ('situacao', 'porte', 'simples', 'mei', 'cnae', 'uf')},
             'pgfn': {k: pgfn[k] for k in ('total', 'ajuizado', 'nao_ajuizado', 'por_natureza', 'separado')}
                     | {'inscricoes': pgfn['inscricoes'][:30]},
             'certidoes': certidoes}
    r = await asyncio.to_thread(_analise_ia_sync, dados)
    if r is not None:
        validado = _validar_ia(r, pgfn)
        if validado is not None:
            return validado
    avisos.append('IA indisponivel ou resposta fora do formato: analise feita por regras simples.')
    return analise_por_regras(pgfn, certidoes)


# ---------------------------------------------------------------- orquestracao
async def criar_raiox(db: AsyncSession, cnpj: str, usuario_email: str) -> TribConsulta:
    consulta = TribConsulta(tipo='raiox', cnpj=cnpj, status='rodando', usuario_email=usuario_email,
                            criado_em=agora(), atualizado_em=agora(), resultado='{}')
    db.add(consulta)
    await db.commit()
    await db.refresh(consulta)
    return consulta


async def reaproveitar_raiox(db: AsyncSession, cnpj: str) -> TribConsulta | None:
    """Raio-X do mesmo CNPJ criado nas ultimas 24h (pronto ou ainda rodando)."""
    limite = agora() - timedelta(hours=CACHE_HORAS)
    r = await db.execute(select(TribConsulta).where(
        TribConsulta.tipo == 'raiox', TribConsulta.cnpj == cnpj,
        TribConsulta.status.in_(('pronto', 'rodando')), TribConsulta.criado_em >= limite,
    ).order_by(TribConsulta.id.desc()).limit(1))
    return r.scalar_one_or_none()


async def executar_raiox(consulta_id: int, cnpj: str, forcar: bool) -> None:
    """Roda em background. Nunca levanta excecao: falha vira status 'erro' na consulta."""
    avisos: list = []
    custos: list = []
    async with AsyncSessionLocal() as db:
        try:
            try:
                cadastro = await cadastro_cnpj(cnpj)
            except Exception as e:
                cadastro = {}
                avisos.append(f'Cadastro nao obtido ({type(e).__name__}); dados da Receita ausentes.')
            pgfn_resp = await consulta_com_custo(db, 'pgfn_devedores', cnpj, {'cnpj': cnpj}, forcar, avisos, custos)
            if pgfn_resp is None:
                avisos.append('PGFN nao consultada nesta coleta.')
            pgfn = mapear_pgfn(pgfn_resp)
            lista_vazia = pgfn_resp is not None and bool(pgfn_resp.get('_sem_dados'))
            if lista_vazia:
                # A Lista de Devedores da PGFN so mostra divida EXIGIVEL. Divida negociada (SISPAR/transacao),
                # parcelada, garantida ou suspensa NAO aparece. Conferido em 08/12/2026: empresa com
                # R$ 21,8 mi negociados no SISPAR veio "Nenhum devedor encontrado". Logo, 612 NAO prova
                # "sem divida": prova so "sem divida exigivel na lista".
                pgfn.update({'total': 0.0, 'inscricoes': [], 'por_natureza': {}, 'ajuizado': 0.0,
                             'nao_ajuizado': 0.0, 'separado': True, 'lista_devedores': 'sem_divida_exigivel'})
                avisos.append('PGFN: nenhuma divida EXIGIVEL na Lista de Devedores. Divida negociada, parcelada, '
                              'garantida ou suspensa nao aparece nessa lista: confirmar na Situacao Fiscal '
                              '(procuracao) ou nos dados abertos da PGFN antes de dizer que nao ha divida.')
            elif pgfn_resp is not None and not pgfn['separado']:
                avisos.append('A PGFN nao trouxe as inscricoes: ajuizado e nao ajuizado nao foram separados.')
            cnd_resp = await consulta_com_custo(db, 'cnd_federal', cnpj, {'cnpj': cnpj}, forcar, avisos, custos)
            fgts_resp = await consulta_com_custo(db, 'fgts', cnpj, {'cnpj': cnpj}, forcar, avisos, custos)
            certidoes = {'cnd_federal': mapear_certidao(cnd_resp), 'fgts': mapear_certidao(fgts_resp)}
            avisos.append('execucoes: conferir no DJEN (busca automatica de execucao fiscal nao integrada nesta versao).')
            if lista_vazia:
                analise = {'veredito': 'CAUTELA',
                           'resumo': 'Nenhuma divida exigivel na Lista de Devedores da PGFN. Isso nao exclui divida '
                                     'ja negociada, parcelada ou suspensa, nem debitos ainda na Receita Federal.',
                           'pontos': ['Lista de Devedores da PGFN sem registro exigivel.',
                                      'Divida negociada/parcelada/suspensa nao aparece nessa lista.'],
                           'proximos_passos': ['Pedir a procuracao no e-CAC e puxar a Situacao Fiscal (Receita + PGFN).',
                                               'Perguntar ao cliente sobre parcelamentos e transacoes em andamento.'],
                           'modo': 'regras'}
            elif pgfn_resp is None:
                # sem a PGFN nao ha base para dizer "sem divida": nao pode sair SEM_DIVIDA por falta de dado
                analise = {'veredito': 'CAUTELA',
                           'resumo': '(sem IA) PGFN nao consultada nesta coleta: nao ha base para o veredito.',
                           'pontos': ['Lista de Devedores da PGFN ausente nesta coleta.'],
                           'proximos_passos': ['Refazer a coleta com forcar=true, quando o teto mensal permitir.'],
                           'modo': 'regras'}
            else:
                analise = await analisar(pgfn, certidoes, cadastro, avisos)
            resultado = {
                'cadastro': cadastro,
                'pgfn': {k: v for k, v in pgfn.items() if k != 'nome'},
                'certidoes': certidoes,
                'execucoes': [],
                'analise': analise,
                'custos': custos,
                'avisos': avisos,
            }
            linha = await db.get(TribConsulta, consulta_id)
            linha.status = 'pronto'
            linha.razao_social = cadastro.get('razao_social') or pgfn.get('nome') or ''
            linha.total_divida = pgfn['total']
            linha.veredito = analise['veredito']
            linha.resultado = json.dumps(resultado, ensure_ascii=False)
            linha.atualizado_em = agora()
            await db.commit()
        except Exception as e:
            await db.rollback()
            log.warning('raiox %s falhou: %s', cnpj, type(e).__name__)
            linha = await db.get(TribConsulta, consulta_id)
            if linha is not None:
                linha.status = 'erro'
                linha.erro = 'Falha na coleta. Tentar de novo (com forcar=true se o cache atrapalhar).'
                linha.atualizado_em = agora()
                await db.commit()
