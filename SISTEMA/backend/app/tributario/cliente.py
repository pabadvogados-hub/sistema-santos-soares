"""Coleta de cliente COM procuracao ao CNPJ do escritorio (e-CAC).

  1. Integra Contador (SERPRO, oficial): confere a procuracao, baixa a Situacao Fiscal (PDF) e os
     parcelamentos do Simples (integra.coletar);
  2. caixa postal do e-CAC pela Infosimples (ecac_caixa_postal), com o A1 do escritorio, so se houver
     token ou modo simulado; passa pelo mesmo cache de 24h e teto mensal do Raio-X.

Nada e escrito em sistema externo: so consulta.
"""
import base64
import json
import logging
from pathlib import Path

from ..config import settings
from ..database import AsyncSessionLocal
from . import infosimples as IS
from . import integra
from .banco import TribConsulta
from .raiox import agora, consulta_com_custo

log = logging.getLogger('tributario.cliente')


def _parametros_certificado() -> dict | None:
    """Parametros do A1 do escritorio para a Infosimples (pkcs12_cert em base64 + senha). None se faltar."""
    if not settings.CERT_A1_PFX or not Path(settings.CERT_A1_PFX).is_file():
        return None
    return {
        'pkcs12_cert': base64.b64encode(Path(settings.CERT_A1_PFX).read_bytes()).decode('ascii'),
        'pkcs12_pass': settings.CERT_A1_SENHA or '',
        'perfil_procurador_cnpj': settings.CNPJ_CONTRATANTE,
    }


async def executar_cliente(consulta_id: int, cnpj: str) -> None:
    """Roda em background. Nunca levanta excecao: falha vira status 'erro'."""
    avisos: list = []
    custos: list = []
    async with AsyncSessionLocal() as db:
        try:
            integra_res = await integra.coletar(cnpj)
            avisos.extend(integra_res.get('avisos') or [])
            caixa = []
            if IS.simulado() or IS.token_configurado():
                cert = {} if IS.simulado() else _parametros_certificado()
                if cert is None:
                    avisos.append('caixa postal: sem A1 do escritorio (CERT_A1_PFX), nao consultada.')
                else:
                    params = {'cnpj': cnpj, **cert}
                    resp = await consulta_com_custo(db, 'ecac_caixa_postal', cnpj, params, False, avisos, custos)
                    if resp is not None:
                        caixa = [{'data': i.get('data') or '', 'assunto': i.get('assunto') or '',
                                  'lida': bool(i.get('lida'))} for i in (resp.get('data') or []) if isinstance(i, dict)]
            else:
                avisos.append('caixa postal: Infosimples sem INFOSIMPLES_TOKEN, nao consultada.')
            dados = {
                'procuracao': integra_res['procuracao'],
                'situacao_fiscal_pdf': integra_res.get('situacao_fiscal_pdf'),
                'parcelamentos': integra_res.get('parcelamentos') or [],
                'caixa_postal': caixa,
                'avisos': avisos,
                'custos': custos,
            }
            linha = await db.get(TribConsulta, consulta_id)
            linha.status = 'pronto'
            linha.resultado = json.dumps(dados, ensure_ascii=False)
            linha.atualizado_em = agora()
            await db.commit()
        except Exception as e:
            await db.rollback()
            log.warning('coleta de cliente %s falhou: %s', cnpj, type(e).__name__)
            linha = await db.get(TribConsulta, consulta_id)
            if linha is not None:
                linha.status = 'erro'
                linha.erro = 'Falha na coleta do cliente. Tentar de novo.'
                linha.atualizado_em = agora()
                await db.commit()
