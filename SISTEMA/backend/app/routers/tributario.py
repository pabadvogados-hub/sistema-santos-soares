"""Modulo Tributario: Raio-X por CNPJ, coleta de cliente com procuracao (e-CAC) e avaliador da CAPAG.

Todas as rotas exigem usuario logado (Bearer). Somente consulta: nada e escrito em sistema externo.

  GET  /api/tributario/status
  POST /api/tributario/raiox                       {"cnpj", "forcar"}  -> {"id", "status"}
  GET  /api/tributario/raiox?limite=50             -> {"itens": [...]}
  GET  /api/tributario/raiox/{id}                  -> relatorio do Raio-X
  POST /api/tributario/clientes/{cnpj}/coletar     -> {"id", "status"}
  GET  /api/tributario/clientes/{cnpj}             -> ultima coleta do cliente
  POST /api/tributario/capag/avaliar               body = caso (capag/exemplo_caso.json)
  GET  /media/tributario/{arquivo}                 PDF da Situacao Fiscal (router_midia; exige login)
"""
import json
import re
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..database import Usuario, get_db
from ..deps import usuario_atual
from ..tributario import capag, cliente as cliente_mod, infosimples as IS, integra, raiox as RX
from ..tributario.banco import TribConsulta
from ..tributario.util import cnpj_normalizado

router = APIRouter(prefix='/api/tributario', tags=['tributario'])
router_midia = APIRouter(tags=['tributario'])


class RaioXBody(BaseModel):
    cnpj: str
    forcar: bool = False


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec='seconds') if dt else None


def _cnpj_ou_422(valor: str) -> str:
    cnpj = cnpj_normalizado(valor)
    if not cnpj:
        raise HTTPException(422, 'CNPJ invalido (precisa de 14 digitos e digitos verificadores validos)')
    return cnpj


@router.get('/status')
async def status(_u: Usuario = Depends(usuario_atual), db: AsyncSession = Depends(get_db)):
    cert = integra.info_certificado()
    return {
        'infosimples': IS.token_configurado(),
        'integra_contador': bool(settings.SERPRO_CONSUMER_KEY and settings.SERPRO_CONSUMER_SECRET
                                 and settings.CERT_A1_PFX),
        'certificado': cert,
        'simulado': IS.simulado(),
        'gasto_mes': round(await RX.gasto_do_mes(db), 2),
        'teto_mes': round(float(settings.INFOSIMPLES_TETO_MENSAL), 2),
    }


# ---------------------------------------------------------------- Raio-X
@router.post('/raiox')
async def iniciar_raiox(corpo: RaioXBody, bg: BackgroundTasks, u: Usuario = Depends(usuario_atual),
                        db: AsyncSession = Depends(get_db)):
    cnpj = _cnpj_ou_422(corpo.cnpj)
    if not corpo.forcar:
        existente = await RX.reaproveitar_raiox(db, cnpj)
        if existente is not None:
            # Dentro de 24h: devolve o Raio-X ja feito (ou em curso) sem nova coleta nem nova cobranca
            return {'id': existente.id, 'status': existente.status, 'reaproveitado': True}
    consulta = await RX.criar_raiox(db, cnpj, u.email)
    bg.add_task(RX.executar_raiox, consulta.id, cnpj, bool(corpo.forcar))
    return {'id': consulta.id, 'status': 'rodando'}


@router.get('/raiox')
async def listar_raiox(limite: int = 50, _u: Usuario = Depends(usuario_atual),
                       db: AsyncSession = Depends(get_db)):
    limite = max(1, min(int(limite), 200))
    r = await db.execute(select(TribConsulta).where(TribConsulta.tipo == 'raiox')
                         .order_by(TribConsulta.id.desc()).limit(limite))
    itens = [{
        'id': c.id,
        'cnpj': c.cnpj,
        'razao_social': c.razao_social or None,
        'status': c.status,
        'criado_em': _iso(c.criado_em),
        'total_divida': c.total_divida if c.status == 'pronto' else None,
        'veredito': c.veredito or None,
    } for c in r.scalars().all()]
    return {'itens': itens}


@router.get('/raiox/{consulta_id}')
async def detalhe_raiox(consulta_id: int, _u: Usuario = Depends(usuario_atual),
                        db: AsyncSession = Depends(get_db)):
    c = await db.get(TribConsulta, consulta_id)
    if c is None or c.tipo != 'raiox':
        raise HTTPException(404, 'Raio-X nao encontrado')
    dados = {**RX.estrutura_vazia(), **json.loads(c.resultado or '{}')}
    return {'id': c.id, 'cnpj': c.cnpj, 'status': c.status, 'criado_em': _iso(c.criado_em),
            'erro': c.erro or None, **dados}


# ---------------------------------------------------------------- cliente com procuracao (e-CAC)
@router.post('/clientes/{cnpj}/coletar')
async def coletar_cliente(cnpj: str, bg: BackgroundTasks, u: Usuario = Depends(usuario_atual),
                          db: AsyncSession = Depends(get_db)):
    numero = _cnpj_ou_422(cnpj)
    consulta = TribConsulta(tipo='cliente', cnpj=numero, status='rodando', usuario_email=u.email,
                            criado_em=RX.agora(), atualizado_em=RX.agora(), resultado='{}')
    db.add(consulta)
    await db.commit()
    await db.refresh(consulta)
    bg.add_task(cliente_mod.executar_cliente, consulta.id, numero)
    return {'id': consulta.id, 'status': 'rodando'}


@router.get('/clientes/{cnpj}')
async def ultima_coleta_cliente(cnpj: str, _u: Usuario = Depends(usuario_atual),
                                db: AsyncSession = Depends(get_db)):
    numero = _cnpj_ou_422(cnpj)
    r = await db.execute(select(TribConsulta).where(TribConsulta.tipo == 'cliente', TribConsulta.cnpj == numero)
                         .order_by(TribConsulta.id.desc()).limit(1))
    c = r.scalar_one_or_none()
    if c is None:
        raise HTTPException(404, 'Nenhuma coleta deste cliente ainda')
    d = json.loads(c.resultado or '{}')
    return {
        'cnpj': numero,
        'status': c.status,
        'coletado_em': _iso(c.atualizado_em) if c.status == 'pronto' else None,
        'procuracao': d.get('procuracao') or {'ok': None, 'detalhe': ''},
        'situacao_fiscal_pdf': d.get('situacao_fiscal_pdf'),
        'parcelamentos': d.get('parcelamentos') or [],
        'caixa_postal': d.get('caixa_postal') or [],
        'avisos': d.get('avisos') or ([c.erro] if c.erro else []),
    }


# ---------------------------------------------------------------- CAPAG
@router.post('/capag/avaliar')
async def avaliar_capag(caso: dict = Body(...), _u: Usuario = Depends(usuario_atual)):
    try:
        return capag.avaliar(caso)
    except ValueError as e:
        raise HTTPException(422, str(e))


# ---------------------------------------------------------------- PDF da Situacao Fiscal (protegido)
@router_midia.get('/media/tributario/{arquivo}')
async def baixar_situacao_fiscal(arquivo: str, _u: Usuario = Depends(usuario_atual)):
    if not re.fullmatch(r'[A-Za-z0-9_\-]+\.pdf', arquivo):
        raise HTTPException(404, 'Arquivo nao encontrado')
    caminho = integra.midia_dir() / arquivo
    if not caminho.is_file():
        raise HTTPException(404, 'Arquivo nao encontrado')
    return FileResponse(caminho, media_type='application/pdf')
