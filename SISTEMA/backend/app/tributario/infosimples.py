"""Cliente da API Infosimples (v2) do modulo Tributario. CONSULTA PAGA.

Token: INFOSIMPLES_TOKEN (config/.env). Nunca logar o token.

Modo simulado (simulado()): TRIBUTARIO_SIMULAR=1, ou, sem TRIBUTARIO_SIMULAR, quando nao ha
INFOSIMPLES_TOKEN. Nesse modo nada e enviado: devolve os fixtures de app/tributario/fixtures/.

Slugs CONFIRMADOS em chamada real (08/12/2026, CNPJ do escritorio de teste):
  receita-federal/pgfn/devedores (code 612 "Nenhum devedor encontrado" = sem divida, COBRA ~R$ 0,30),
  receita-federal/pgfn/nova e caixa/regularidade (aceitos; estavam pausados pela Infosimples: code 615).
Codigos: 200 = ok; 612 = consulta feita e a fonte nao tem dados (NAO e erro e e cobrada);
615 = fonte pausada/instavel (nao cobra); 602 = consulta inexistente (slug errado).
"""
import asyncio
import json
import logging
from pathlib import Path

import requests

from ..config import settings

log = logging.getLogger('tributario.infosimples')

BASE = 'https://api.infosimples.com/api/v2/consultas'
FIXTURES = Path(__file__).parent / 'fixtures'

# fonte interna -> slug da API (a confirmar) e pagina do catalogo de onde saiu a regra
CATALOGO = {
    'pgfn_devedores': {
        'slug': 'receita-federal/pgfn/devedores',
        'pagina': 'https://infosimples.com/consultas/receita-federal-pgfn-devedores/',
        'fixture': 'pgfn_devedores.json',
    },
    'cnd_federal': {
        'slug': 'receita-federal/pgfn/nova',
        'pagina': 'https://infosimples.com/consultas/receita-federal-pgfn-nova/',
        'fixture': 'cnd_federal.json',
    },
    'fgts': {
        'slug': 'caixa/regularidade',
        'pagina': 'https://infosimples.com/consultas/caixa-regularidade/',
        'fixture': 'fgts.json',
    },
    'ecac_caixa_postal': {
        'slug': 'receita-federal/ecac-caixa-postal',
        'pagina': 'https://infosimples.com/consultas/ecac-caixa-postal/',
        'fixture': 'caixa_postal.json',
    },
}


class ErroInfosimples(Exception):
    """Falha de uma consulta Infosimples. A mensagem nao traz token nem dados sensiveis."""


def simulado() -> bool:
    flag = (settings.TRIBUTARIO_SIMULAR or '').strip().lower()
    if flag in ('1', 'true', 'sim', 'yes'):
        return True
    if flag in ('0', 'false', 'nao', 'não', 'no'):
        return False
    return not settings.INFOSIMPLES_TOKEN


def token_configurado() -> bool:
    return bool(settings.INFOSIMPLES_TOKEN)


def fixture(nome_arquivo: str):
    return json.loads((FIXTURES / nome_arquivo).read_text(encoding='utf-8'))


def preco(resposta: dict) -> float | None:
    """Preco cobrado pela resposta (campo price ou header.price); None se a resposta nao informar."""
    bruto = resposta.get('price')
    if bruto in (None, ''):
        bruto = (resposta.get('header') or {}).get('price')
    try:
        return float(bruto) if bruto not in (None, '') else None
    except (TypeError, ValueError):
        return None


def _chamar_sync(fonte: str, params: dict) -> dict:
    if not settings.INFOSIMPLES_TOKEN:
        raise ErroInfosimples('INFOSIMPLES_TOKEN nao configurado')
    info = CATALOGO[fonte]
    corpo = {'token': settings.INFOSIMPLES_TOKEN, 'timeout': 300}
    corpo.update({k: v for k, v in params.items() if v not in (None, '')})
    try:
        r = requests.post(f"{BASE}/{info['slug']}", data=corpo, timeout=330)
    except requests.RequestException as e:
        raise ErroInfosimples(f'{fonte}: sem resposta da Infosimples ({type(e).__name__})')
    try:
        resposta = r.json()
    except ValueError:
        raise ErroInfosimples(f'{fonte}: resposta invalida (HTTP {r.status_code})')
    if resposta.get('code') == 612:
        # consulta feita e cobrada; a fonte nao tem dados (ex.: PGFN "Nenhum devedor encontrado")
        resposta['_sem_dados'] = True
        resposta['data'] = []
        return resposta
    if resposta.get('code') == 615:
        raise ErroInfosimples(f'{fonte}: fonte fora do ar agora (pausada pela Infosimples), sem custo; tentar mais tarde')
    if resposta.get('code') != 200:
        msg = str(resposta.get('code_message') or '')[:200]
        raise ErroInfosimples(f"{fonte}: code {resposta.get('code')} {msg}".strip())
    return resposta


async def consultar(fonte: str, params: dict) -> dict:
    """Consulta uma fonte. Em modo simulado devolve o fixture (sem rede)."""
    if fonte not in CATALOGO:
        raise ErroInfosimples(f'fonte desconhecida: {fonte}')
    if simulado():
        return fixture(CATALOGO[fonte]['fixture'])
    return await asyncio.to_thread(_chamar_sync, fonte, params)
