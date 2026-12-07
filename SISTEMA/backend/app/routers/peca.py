"""Modulo Gerar Peca - agentes juridicos por area (Familia e Sucessoes, Imobiliario, Civel,
Trabalhista, Previdenciario) com lista FECHADA de pecas, no timbrado da Santos & Soares, e Analise de Documentos por caso.

Endpoints:
  GET  /api/peca/agentes           areas -> pecas -> variantes/materias (chaves para /gerar)
  GET  /api/peca/checklists        checklists de documentos por area (e tipos para /analise)
  GET  /api/peca/tipos             compat: {'tipos': lista antiga, 'agentes': ...}
  POST /api/peca/gerar             {area, peca, variante} (ou tipo_peca='PREV_INICIAL:bpc_loas'); tipo antigo
                                   da tela sem area continua aceito (modo generico)
  POST /api/peca/analise           relatorio de documentos recebidos/faltantes, fatos, riscos e acao sugerida
  GET  /api/peca/analise/{id}      relatorio em JSON
  GET  /api/peca/jobs/{id}         status (peca ou analise); /download baixa o .docx
"""
import json
import uuid
import asyncio
from pathlib import Path
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, UploadFile, File
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..deps import usuario_atual
from ..database import get_db, Job, Usuario
from ..juridico.jurisprudencia import bloco_verificado
from ..juridico import agentes
from ..juridico.peca_engine import gerar_texto_peca, formatar_no_timbrado  # noqa: F401

PROJETO_ROOT = Path(__file__).parent.parent.parent.parent.parent
BASE_DIR = Path(__file__).parent.parent.parent  # SISTEMA/backend
UPLOADS_DIR = BASE_DIR / 'uploads'
UPLOADS_DIR.mkdir(exist_ok=True)
PECAS_DIR = BASE_DIR / 'pecas_geradas'
PECAS_DIR.mkdir(exist_ok=True)

router = APIRouter(prefix='/api/peca', tags=['peca'])

# Lista da tela antiga (modo generico, sem agente de area). A tela nova usa /api/peca/agentes.
TIPOS_PECA = [
    'PETICAO INICIAL', 'CONTESTACAO', 'REPLICA', 'RAZOES FINAIS',
    'RECURSO ORDINARIO', 'RECURSO DE REVISTA', 'CONTRARRAZOES',
    'EMBARGOS DE DECLARACAO', 'AGRAVO DE INSTRUMENTO', 'MANIFESTACAO',
]
PREFIXO_ANALISE = 'ANALISE:'


class GerarPecaRequest(BaseModel):
    tipo_peca: Optional[str] = ''     # chave 'PREV_INICIAL:bpc_loas', rotulo exibido ou tipo antigo da tela
    area: Optional[str] = ''          # previdenciario | trabalhista | civel
    peca: Optional[str] = ''          # id da peca na lista fechada (ex.: PREV_INICIAL)
    variante: Optional[str] = ''      # tipo/materia (ex.: bpc_loas, consumidor)
    modelo_ref: Optional[str] = ''    # opcional: forca um modelo da Dra. (arquivo em juridico/modelos/pecas)
    analise_id: Optional[str] = ''    # opcional: id de uma Analise de Documentos do caso (entra no pedido)
    cliente_nome: str
    cliente_advbox_id: Optional[str] = ''
    drive_link: Optional[str] = ''   # link da pasta do Drive com os documentos do cliente
    dados_caso: Optional[str] = ''
    jurisprudencia: Optional[str] = ''
    esqueleto: Optional[str] = ''
    anexos: Optional[list] = None  # [{nome, path}] devolvidos por /upload


class AnaliseRequest(BaseModel):
    area: str                         # previdenciario | trabalhista | civel
    tipo: Optional[str] = ''          # checklist/variante/chave (ex.: bpc_loas, consumidor, TRAB_RECLAMACAO:verbas)
    cliente_nome: str
    drive_link: Optional[str] = ''
    relato: Optional[str] = ''        # relato do atendimento / ficha
    anexos: Optional[list] = None     # [{nome, path}] devolvidos por /upload


def _rotulo_job(tipo_peca):
    t = tipo_peca or ''
    if t.startswith(PREFIXO_ANALISE):
        partes = t.split(':')
        area = agentes.config()['areas'].get(partes[1] if len(partes) > 1 else '', {}).get('nome', '')
        return 'Análise de documentos' + (' — ' + area if area else '') + (' — ' + partes[2] if len(partes) > 2 and partes[2] else '')
    r = agentes.rotulo(t)
    return r if r != t else t.title()


def _nome_arquivo(job):
    if (job.tipo_peca or '').startswith(PREFIXO_ANALISE):
        base = 'Analise de Documentos'
    elif agentes.rotulo(job.tipo_peca) != job.tipo_peca:
        base = agentes.nome_arquivo(job.tipo_peca)
    else:
        base = (job.tipo_peca or 'Peca').title()
    nome = '%s - %s.docx' % (job.cliente_nome or 'Cliente', base)
    for c in '\\/:*?"<>|':
        nome = nome.replace(c, ' ')
    return nome


def _anexos_seguros(anexos):
    """So aceita arquivos enviados por /upload (dentro de uploads/): nada de caminho arbitrario do servidor."""
    base = UPLOADS_DIR.resolve()
    out = []
    for ax in anexos or []:
        if not isinstance(ax, dict):
            continue
        try:
            p = Path(str(ax.get('path') or '')).resolve()
        except Exception:
            continue
        if p.is_file() and base in p.parents:
            out.append({'nome': str(ax.get('nome') or p.name)[:200], 'path': str(p)})
    return out


def _texto_anexos(anexos):
    from ..juridico.intake_escritorio import extrair_texto
    out = ''
    for ax in anexos or []:
        p = Path(ax.get('path', ''))
        if p.exists():
            try:
                out += f'\n\n=== {ax.get("nome")} ===\n' + (extrair_texto(str(p)) or '')[:10000]
            except Exception:
                pass
    return out


@router.get('/tipos')
async def tipos(user: Usuario = Depends(usuario_atual)):
    return {'tipos': TIPOS_PECA, 'agentes': agentes.listar()}


@router.get('/agentes')
async def listar_agentes(user: Usuario = Depends(usuario_atual)):
    """Lista fechada de pecas por area, com a chave a mandar em /gerar e os tipos da analise."""
    from ..juridico.analise_documentos import tipos_da_area
    areas = agentes.listar()
    for a in areas:
        a['tipos_analise'] = tipos_da_area(a['id'])
    return {'areas': areas, 'padrao': agentes.config().get('padrao_contratual', ''),
            'versao': agentes.config().get('versao', '')}


@router.get('/checklists')
async def listar_checklists(area: Optional[str] = None, user: Usuario = Depends(usuario_atual)):
    from ..juridico.analise_documentos import listar_checklists as _lc
    ck = _lc()
    if area:
        if area not in ck['areas']:
            raise HTTPException(404, 'Area nao encontrada')
        return {'base': ck['base'], 'area': area, **ck['areas'][area]}
    return ck


async def _processar_job(job_id: str, extras: Optional[dict] = None):
    from ..database import AsyncSessionLocal
    extras = extras or {}
    async with AsyncSessionLocal() as db:
        job = await db.get(Job, job_id)
        if not job:
            return
        try:
            job.status = 'running'
            await db.commit()
            try:
                info = agentes.resolver(tipo_peca=job.tipo_peca)
            except ValueError:
                info = None  # tipo antigo da tela: modo generico

            # 1) Le a pasta do Google Drive (documentos do cliente), se informada
            drive_texto = ''
            if job.drive_link:
                job.progresso_msg = 'Lendo documentos da pasta do Drive...'
                await db.commit()
                from ..drive_reader import ler_pasta
                res = await asyncio.to_thread(ler_pasta, job.drive_link)
                if res['ok']:
                    drive_texto = (
                        f'DOCUMENTOS DO CLIENTE (lidos da pasta do Google Drive — '
                        f'{res["qtd"]} arquivo(s): {", ".join(res["nomes"])}):\n\n' + res['texto']
                    )
                else:
                    job.progresso_msg = f'Aviso Drive: {res["erro"]} — seguindo com os dados digitados'
                    await db.commit()

            # 2) Anexos enviados manualmente (pdf, docx, txt, imagem com OCR)
            anexos_texto = await asyncio.to_thread(_texto_anexos, _anexos_seguros(job.anexos))

            # 3) Analise de Documentos do caso, se informada
            analise_texto = ''
            if extras.get('analise_id'):
                an = await db.get(Job, extras['analise_id'])
                if an and (an.tipo_peca or '').startswith(PREFIXO_ANALISE) and an.peca_texto:
                    from ..juridico.analise_documentos import texto_relatorio
                    try:
                        analise_texto = 'ANÁLISE DE DOCUMENTOS DO CASO (uso interno):\n' + \
                            texto_relatorio(json.loads(an.peca_texto))
                    except Exception:
                        pass

            # 4) Jurisprudencia REAL (Jurisprudencias.ai) a partir do que foi digitado no campo
            # jurisprudencia - nunca deixa a IA inventar processo/ementa/tribunal
            jurisprudencia_final = job.jurisprudencia or ''
            if jurisprudencia_final.strip():
                job.progresso_msg = 'Buscando jurisprudencia verificada (Jurisprudencias.ai)...'
                await db.commit()
                # sem area (tela antiga): TJSP e STJ, os tribunais das areas principais do escritorio
                tribunais = tuple((info or {}).get('tribunais') or ('tjsp', 'stj'))
                bloco = await asyncio.to_thread(bloco_verificado, jurisprudencia_final, tribunais)
                if bloco:
                    jurisprudencia_final = bloco + '\n\nObservacoes adicionais informadas:\n' + job.jurisprudencia

            job.progresso_msg = ('%s escrevendo a peca...' % info['agente']) if info else 'Escrevendo a peca...'
            await db.commit()
            partes = [x for x in (drive_texto, job.dados_caso, anexos_texto, analise_texto) if x and x.strip()]
            dados_completo = '\n\n'.join(partes)

            texto = await asyncio.to_thread(
                gerar_texto_peca,
                dados_caso=dados_completo,
                tipo_peca=job.tipo_peca,
                esqueleto=job.esqueleto or '',
                jurisprudencia=jurisprudencia_final,
                incluir_amostras=True,
                modelo_ref=extras.get('modelo_ref') or None,
            )
            job.peca_texto = texto
            job.progresso_msg = 'Formatando no timbrado Santos & Soares...'
            await db.commit()

            nome_arq = _nome_arquivo(job)
            out_path = PECAS_DIR / f'{job.id}_{nome_arq}'
            await asyncio.to_thread(formatar_no_timbrado, texto, out_path)
            job.docx_path = str(out_path)
            await db.commit()
            await _subir_drive(db, job, out_path, nome_arq)

            from ..juridico.peca_engine import timbrado_disponivel
            job.progresso_msg = ('Concluida — revisao final da Dr. João Pedro Soares antes do protocolo'
                                 if timbrado_disponivel() else
                                 'Concluida SEM o papel timbrado (TIMBRADO.docx nao esta no servidor: copiar o arquivo '
                                 'ou configurar ESC_TIMBRADO_DOCX) — revisao final da Dr. João Pedro Soares antes do protocolo')
            job.status = 'done'
            job.finalizado_em = datetime.utcnow()
            await db.commit()
        except Exception as e:
            job.status = 'error'
            job.erro = f'{type(e).__name__}: {e}'
            job.finalizado_em = datetime.utcnow()
            await db.commit()


async def _subir_drive(db, job, out_path, nome_arq):
    """Salva na pasta do cliente no Drive (subpasta de pecas), se houver link."""
    if not job.drive_link:
        return
    job.progresso_msg = 'Salvando na pasta do cliente no Drive...'
    await db.commit()
    from ..drive_writer import salvar_peca_na_pasta
    up = await asyncio.to_thread(salvar_peca_na_pasta, job.drive_link, str(out_path), nome_arq)
    if up['ok']:
        job.drive_url = up['url']
    else:
        job.progresso_msg = f'Aviso: arquivo gerado, mas nao subiu ao Drive ({up["erro"]})'
    await db.commit()


@router.post('/gerar')
async def gerar(
    payload: GerarPecaRequest,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(usuario_atual),
):
    if payload.area or payload.peca or payload.variante or (payload.tipo_peca or '') not in TIPOS_PECA:
        try:
            info = agentes.resolver(tipo_peca=payload.tipo_peca, area=payload.area or None,
                                    peca=payload.peca or None, variante=payload.variante or None)
        except ValueError as e:
            raise HTTPException(400, f'Peca fora da lista dos agentes: {e}')
        tipo = info['chave']
        if payload.modelo_ref and payload.modelo_ref not in [m['arquivo'] for m in info['modelos']]:
            raise HTTPException(400, 'modelo_ref nao pertence a esta peca')
    else:
        tipo = payload.tipo_peca  # tela antiga: modo generico (base + DNA)
    job = Job(
        id=str(uuid.uuid4()),
        usuario_email=user.email,
        tipo_peca=tipo,
        cliente_nome=payload.cliente_nome,
        cliente_advbox_id=payload.cliente_advbox_id or '',
        drive_link=payload.drive_link or '',
        dados_caso=payload.dados_caso or '',
        jurisprudencia=payload.jurisprudencia or '',
        esqueleto=payload.esqueleto or '',
        anexos=_anexos_seguros(payload.anexos),
        status='pending',
        progresso_msg='Enfileirada',
    )
    db.add(job)
    await db.commit()
    background.add_task(_processar_job, job.id, {'modelo_ref': payload.modelo_ref, 'analise_id': payload.analise_id})
    return {'job_id': job.id, 'status': job.status, 'tipo_peca': tipo, 'rotulo': _rotulo_job(tipo)}


# ------------------------------------------------------------------ Analise de Documentos (item c)
async def _processar_analise(job_id: str, area: str, tipo: str):
    from ..database import AsyncSessionLocal
    from ..juridico.analise_documentos import analisar, gerar_docx
    async with AsyncSessionLocal() as db:
        job = await db.get(Job, job_id)
        if not job:
            return
        try:
            job.status = 'running'
            job.progresso_msg = 'Lendo os documentos e conferindo o checklist da area...'
            await db.commit()
            rel = await asyncio.to_thread(analisar, area, tipo, _anexos_seguros(job.anexos), job.drive_link or '',
                                          job.dados_caso or '', job.cliente_nome or '')
            job.peca_texto = json.dumps(rel, ensure_ascii=False)
            job.progresso_msg = 'Gerando o relatorio no timbrado...'
            await db.commit()
            nome_arq = _nome_arquivo(job)
            out_path = PECAS_DIR / f'{job.id}_{nome_arq}'
            await asyncio.to_thread(gerar_docx, rel, out_path)
            job.docx_path = str(out_path)
            await db.commit()
            await _subir_drive(db, job, out_path, nome_arq)
            job.progresso_msg = 'Concluida' + ('' if rel.get('ia') else ' (sem IA: so a conferencia do checklist)')
            job.status = 'done'
            job.finalizado_em = datetime.utcnow()
            await db.commit()
        except Exception as e:
            job.status = 'error'
            job.erro = f'{type(e).__name__}: {e}'
            job.finalizado_em = datetime.utcnow()
            await db.commit()


@router.post('/analise')
async def analise(
    payload: AnaliseRequest,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    user: Usuario = Depends(usuario_atual),
):
    from ..juridico.analise_documentos import _tipos_normalizados
    if payload.area not in agentes.config()['areas']:
        raise HTTPException(400, 'Area invalida: use %s' % ', '.join(agentes.config()['areas']))
    try:
        _tipos_normalizados(payload.area, payload.tipo or '')
    except ValueError as e:
        raise HTTPException(400, f'Tipo invalido para a area: {e}')
    if not (payload.drive_link or _anexos_seguros(payload.anexos) or (payload.relato or '').strip()):
        raise HTTPException(400, 'Envie documentos (anexos ou link do Drive) ou o relato do caso')
    job = Job(
        id=str(uuid.uuid4()),
        usuario_email=user.email,
        tipo_peca=(PREFIXO_ANALISE + payload.area + ':' + (payload.tipo or ''))[:60],
        cliente_nome=payload.cliente_nome,
        drive_link=payload.drive_link or '',
        dados_caso=payload.relato or '',
        anexos=_anexos_seguros(payload.anexos),
        status='pending',
        progresso_msg='Enfileirada',
    )
    db.add(job)
    await db.commit()
    background.add_task(_processar_analise, job.id, payload.area, payload.tipo or '')
    return {'job_id': job.id, 'status': job.status}


@router.get('/analise/{job_id}')
async def resultado_analise(job_id: str, db: AsyncSession = Depends(get_db), user: Usuario = Depends(usuario_atual)):
    job = await db.get(Job, job_id)
    if not job or not (job.tipo_peca or '').startswith(PREFIXO_ANALISE):
        raise HTTPException(404, 'Analise nao encontrada')
    if job.usuario_email != user.email and user.papel != 'admin':
        raise HTTPException(403, 'Acesso negado')
    if job.status != 'done' or not job.peca_texto:
        return {'id': job.id, 'status': job.status, 'progresso_msg': job.progresso_msg, 'erro': job.erro}
    return {'id': job.id, 'status': job.status, 'relatorio': json.loads(job.peca_texto),
            'tem_docx': bool(job.docx_path), 'drive_url': job.drive_url or ''}


# ------------------------------------------------------------------ jobs
@router.get('/jobs/{job_id}')
async def status_job(job_id: str, db: AsyncSession = Depends(get_db), user: Usuario = Depends(usuario_atual)):
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(404, 'Job nao encontrado')
    if job.usuario_email != user.email and user.papel != 'admin':
        raise HTTPException(403, 'Acesso negado')
    return {
        'id': job.id,
        'tipo_peca': job.tipo_peca,
        'rotulo': _rotulo_job(job.tipo_peca),
        'analise': (job.tipo_peca or '').startswith(PREFIXO_ANALISE),
        'cliente_nome': job.cliente_nome,
        'status': job.status,
        'progresso_msg': job.progresso_msg,
        'erro': job.erro,
        'criado_em': job.criado_em.isoformat() if job.criado_em else None,
        'finalizado_em': job.finalizado_em.isoformat() if job.finalizado_em else None,
        'tem_docx': bool(job.docx_path),
        'drive_url': job.drive_url or '',
    }


@router.get('/jobs/{job_id}/download')
async def download_job(job_id: str, db: AsyncSession = Depends(get_db), user: Usuario = Depends(usuario_atual)):
    job = await db.get(Job, job_id)
    if not job or not job.docx_path:
        raise HTTPException(404, 'Arquivo nao disponivel')
    if job.usuario_email != user.email and user.papel != 'admin':
        raise HTTPException(403, 'Acesso negado')
    p = Path(job.docx_path)
    if not p.exists():
        raise HTTPException(404, 'Arquivo removido do servidor')
    return FileResponse(
        p,
        filename=_nome_arquivo(job),
        media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )


@router.get('/historico')
async def historico(limit: int = 30, db: AsyncSession = Depends(get_db), user: Usuario = Depends(usuario_atual)):
    if user.papel == 'admin':
        q = select(Job).order_by(Job.criado_em.desc()).limit(limit)
    else:
        q = select(Job).where(Job.usuario_email == user.email).order_by(Job.criado_em.desc()).limit(limit)
    res = await db.execute(q)
    jobs = res.scalars().all()
    return {
        'items': [{
            'id': j.id,
            'tipo_peca': j.tipo_peca,
            'rotulo': _rotulo_job(j.tipo_peca),
            'analise': (j.tipo_peca or '').startswith(PREFIXO_ANALISE),
            'cliente_nome': j.cliente_nome,
            'status': j.status,
            'criado_em': j.criado_em.isoformat() if j.criado_em else None,
            'tem_docx': bool(j.docx_path),
            'drive_url': j.drive_url or '',
            'usuario_email': j.usuario_email,
        } for j in jobs]
    }


@router.post('/upload')
async def upload_anexo(arquivo: UploadFile = File(...), user: Usuario = Depends(usuario_atual)):
    ext = Path(arquivo.filename).suffix
    dest = UPLOADS_DIR / f'{uuid.uuid4()}{ext}'
    content = await arquivo.read()
    dest.write_bytes(content)

    extracted = ''
    if ext.lower() in ('.pdf', '.docx', '.txt', '.md', '.jpg', '.jpeg', '.png', '.webp'):
        try:
            from ..juridico.intake_escritorio import extrair_texto
            extracted = (await asyncio.to_thread(extrair_texto, str(dest)))[:8000]
        except Exception as e:
            extracted = f'(erro ao extrair: {e})'

    return {
        'nome': arquivo.filename,
        'path': str(dest),
        'tamanho': len(content),
        'preview': extracted[:500],
        'texto_extraido': extracted,
    }
