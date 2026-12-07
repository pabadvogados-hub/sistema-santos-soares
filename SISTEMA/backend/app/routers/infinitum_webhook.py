"""Infinitum como CANAL de WhatsApp e como GESTAO (Clientes/Processos). Router isolado (main_vps.incluir).

WhatsApp (ATENDIMENTO_CANAL=infinitum):
  POST /api/infinitum/webhook/{segredo}       o Infinitum chama (Integracoes > Enviar Webhook, "Campo atualizado")
       -> le o card, grava a mensagem na conversa do sistema, o atendente (app/whatsapp/atendente.py) decide,
          o juridico vai para a fila de aprovacao (app/whatsapp/aprovacao.py) e o operacional sai PELO
          Infinitum (grava no card; a automacao nativa "Envie WhatsApp da organizacao" manda).
  POST /api/infinitum/aprovacoes/{id}/aprovar  aprova um item da fila e envia pelo Infinitum (conversas do canal)
  GET  /api/infinitum/status                   o que esta configurado e o que falta (admin)

Gestao (SISTEMA_JURIDICO=infinitum; fonte da verdade = cadastros do Infinitum):
  GET /api/infinitum/clientes?q=     GET /api/infinitum/ficha?q=
  GET /api/infinitum/processos?cliente=&telefone=     GET /api/infinitum/processo?numero=

Detalhes e passo a passo da tela: docs/INFINITUM_ATENDIMENTO_E_GESTAO.md.
"""
import asyncio
import logging
import sys
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from ..database import AsyncSessionLocal, Usuario, get_db
from ..deps import requer_admin, usuario_atual
from ..whatsapp import andamento as ANDAMENTO
from ..whatsapp import aprovacao, atendente
from ..whatsapp import areas as AREAS
from ..whatsapp import mensagens_padrao as MP
from ..whatsapp import zapi
from ..whatsapp.models import Aprovacao, Conversa, Mensagem, NumeroWhatsapp

_INTEG = str(Path(__file__).resolve().parents[4] / 'INTEGRACOES')
if _INTEG not in sys.path:
    sys.path.insert(0, _INTEG)
import infinitum as INF  # noqa: E402
import infinitum_whatsapp as W  # noqa: E402
import sistema_juridico as SJ  # noqa: E402

log = logging.getLogger('infinitum')
router = APIRouter(prefix='/api/infinitum', tags=['infinitum'])

AUTOR_IA = 'infinitum:ia'
AUTORES_AUTOMATICOS = ('fluxo:', aprovacao.AUTOR_ENVIO, 'consulta:', 'documentos:', 'infinitum:')
LIMITE_RESPOSTAS_IA = 12          # igual ao atendimento padrao: depois disso a IA para e pede humano
MARK_BRIEFING = '[RESUMO DE TRIAGEM]'
MARK_FALHA = '[INFINITUM]'


# ================================================================ webhook (chegada)
@router.post('/webhook/{segredo}')
async def webhook(segredo: str, request: Request, bg: BackgroundTasks):
    if not W.segredo_ok(segredo):
        raise HTTPException(404, 'nao encontrado')
    try:
        payload = await request.json()
    except Exception:
        payload = dict(await request.form()) if request.headers.get('content-type', '').startswith(
            ('application/x-www-form-urlencoded', 'multipart/')) else {}
    bg.add_task(processar_evento, payload)
    return {'ok': True}


async def _numero_infinitum(db):
    n = (await db.execute(select(NumeroWhatsapp).where(
        NumeroWhatsapp.zapi_instance.like(W.PREFIXO + '%')).limit(1))).scalars().first()
    if n:
        return n
    n = NumeroWhatsapp(nome='WhatsApp (Infinitum)', telefone=W.so_digitos(W._v('WHATSAPP_ESCRITORIO')),
                       zapi_instance=W.PREFIXO + (W._v('INFINITUM_ORG_ID') or 'org'), atende_ia=True,
                       agente='atendimento', ativo=True)
    db.add(n)
    await db.flush()
    return n


async def _conversa(db, numero, ev):
    tel = ev['telefone']
    conv = (await db.execute(select(Conversa).where(Conversa.numero_id == numero.id,
                                                    Conversa.contato_telefone == tel))).scalars().first()
    if not conv:
        cands = (await db.execute(select(Conversa).where(
            Conversa.numero_id == numero.id,
            Conversa.contato_telefone.like('%' + tel[-8:])))).scalars().all()
        conv = next((c for c in cands if W.mesmo_telefone(c.contato_telefone, tel)), None)
    if not conv:
        conv = Conversa(numero_id=numero.id, contato_telefone=tel, contato_nome=ev.get('nome') or '',
                        origem='WhatsApp (Infinitum)')
        db.add(conv)
        await db.flush()
    elif ev.get('nome') and not conv.contato_nome:
        conv.contato_nome = ev['nome']
    return conv


def historico(msgs):
    """Mensagens do sistema -> mensagens da API (user/assistant), juntando falas seguidas do mesmo lado."""
    hist = []
    for m in msgs:
        if m.origem == 'contato':
            papel = 'user'
        elif m.origem in ('ia', 'atendente'):
            papel = 'assistant'
        else:
            continue
        txt = (m.conteudo or '').strip()
        if not txt:
            continue
        if hist and hist[-1]['role'] == papel:
            hist[-1]['content'] += '\n' + txt
        else:
            hist.append({'role': papel, 'content': txt})
    while hist and hist[0]['role'] != 'user':
        hist.pop(0)
    while hist and hist[-1]['role'] != 'user':
        hist.pop()
    return hist


async def processar_evento(payload, cli=None, est=None, responder=None, sessao=None):
    """Fluxo completo de uma mensagem que chegou pelo Infinitum. Parametros injetaveis para o teste."""
    ev = await asyncio.to_thread(W.ler_evento, payload, cli, est)
    if ev.get('ignorar'):
        log.info('infinitum webhook ignorado: %s', ev['ignorar'])
        return {'ignorado': ev['ignorar']}
    async with (sessao or AsyncSessionLocal)() as db:
        numero = await _numero_infinitum(db)
        conv = await _conversa(db, numero, ev)
        db.add(Mensagem(conversa_id=conv.id, origem='contato', autor='', tipo='texto', conteudo=ev['texto'],
                        remote_id=ev['chave']))
        conv.ultima_mensagem = ev['texto'][:300]
        conv.nao_lidas = (conv.nao_lidas or 0) + 1
        conv.atualizado_em = datetime.utcnow()
        await db.commit()
        if not (numero.atende_ia and conv.ia_ativa):
            return {'ia': 'pausada', 'conversa_id': conv.id}
        msgs = (await db.execute(select(Mensagem).where(Mensagem.conversa_id == conv.id)
                                 .order_by(Mensagem.id))).scalars().all()
        # respeita o humano: se alguem da equipe ja falou nessa conversa, a IA nao entra sozinha
        if any(m.origem == 'atendente' and not (m.autor or '').startswith(AUTORES_AUTOMATICOS) for m in msgs):
            return {'ia': 'humano_na_conversa', 'conversa_id': conv.id}
        n_ia = sum(1 for m in msgs if m.origem == 'ia')
        encaminhado = any(m.origem == 'nota' and (m.conteudo or '').startswith(MARK_BRIEFING) for m in msgs)
        if n_ia >= LIMITE_RESPOSTAS_IA and not encaminhado:
            conv.ia_ativa = False
            db.add(Mensagem(conversa_id=conv.id, origem='nota', autor='sistema', tipo='texto',
                            conteudo='%s A IA atingiu %d respostas sem encaminhar. IA pausada, assumir manualmente.'
                                     % (MARK_FALHA, n_ia)))
            await db.commit()
            return {'ia': 'limite', 'conversa_id': conv.id}
        hist = historico(msgs)
        if not hist:
            return {'ia': 'sem_historico', 'conversa_id': conv.id}
        try:
            decisao = await asyncio.to_thread(responder or atendente.responder, hist, False, None,
                                              conv.contato_nome or '')
        except Exception as e:  # noqa: BLE001
            log.warning('atendente falhou conv=%s: %s', conv.id, e)
            return {'ia': 'erro', 'conversa_id': conv.id}
        return await aplicar_decisao(db, conv, numero, ev, hist, decisao, cli, est)


async def aplicar_decisao(db, conv, numero, ev, hist, decisao, cli=None, est=None):
    """A regra do contrato: juridico vai para a fila e NAO sai; operacional sai pelo Infinitum."""
    resposta = (decisao.get('enviar') or '').strip()
    novos = []
    for s in decisao.get('segurar') or []:
        item = await aprovacao.enfileirar(db, conv, s['texto'], s.get('motivo', ''), s.get('tipo', 'resposta'),
                                          decisao.get('pergunta', ''), decisao.get('area') or '', 'ia:infinitum')
        if item:
            novos.append(item)
    if decisao.get('andamento'):
        try:
            procs = await asyncio.to_thread(SJ.processos_para_andamento, conv.contato_telefone)
            rasc = ANDAMENTO.rascunho(conv.contato_nome or (procs[0].get('cliente') if procs else ''), procs)
            item = await aprovacao.enfileirar(db, conv, rasc, 'cliente pediu andamento do processo', 'andamento',
                                              decisao.get('pergunta', ''), decisao.get('area') or '', 'ia:infinitum')
            if item:
                novos.append(item)
        except Exception as e:  # noqa: BLE001
            log.warning('andamento pelo Infinitum falhou conv=%s: %s', conv.id, e)
        if not resposta or 'dra' not in AREAS.sa(resposta):
            resposta = MP.respostas_padrao()['andamento_pedido']
    area = decisao.get('area')
    if area and not AREAS.area_da_tag(conv.tag):
        conv.tag = AREAS.tag(area)
    await db.commit()
    alerta_tel = W._v('APROVACAO_ALERTA_TEL')
    for item in novos:
        await asyncio.to_thread(W.espelhar_pendente, ev.get('card_id'), item.rascunho, cli)
        if alerta_tel:
            await asyncio.to_thread(W.enviar_aviso, alerta_tel, aprovacao.texto_alerta(conv, item), cli, est)
    enviado = None
    if resposta:
        ok, info = await asyncio.to_thread(W.enviar_texto, numero, conv.contato_telefone, resposta,
                                           zapi.ASSINATURA_AUTOMACAO, ev.get('card_id'), cli, est)
        if ok:
            db.add(Mensagem(conversa_id=conv.id, origem='ia', autor=AUTOR_IA, tipo='texto', conteudo=resposta,
                            remote_id=str(info)[:80]))
            conv.ultima_mensagem = resposta[:300]
            enviado = info
        else:
            db.add(Mensagem(conversa_id=conv.id, origem='nota', autor='sistema', tipo='texto',
                            conteudo='%s resposta NAO entregue ao Infinitum: %s\nTexto: %s' % (MARK_FALHA, info, resposta)))
    ja_briefing = (await db.execute(select(Mensagem.id).where(
        Mensagem.conversa_id == conv.id, Mensagem.origem == 'nota',
        Mensagem.conteudo.like(MARK_BRIEFING + '%')).limit(1))).first()
    if decisao.get('pronto') and not ja_briefing:
        db.add(Mensagem(conversa_id=conv.id, origem='nota', autor='sistema', tipo='texto',
                        conteudo=MARK_BRIEFING + '\n' + atendente.briefing_basico(
                            hist, conv.contato_nome or 'o cliente', area, decisao.get('assunto'))))
    conv.atualizado_em = datetime.utcnow()
    await db.commit()
    return {'conversa_id': conv.id, 'enviado': enviado, 'segurados': [i.id for i in novos], 'area': area}


# ================================================================ aprovacao pelo canal Infinitum
class AprovarIn(BaseModel):
    texto: str | None = None


@router.post('/aprovacoes/{item_id}/aprovar')
async def aprovar(item_id: int, dados: AprovarIn, user: Usuario = Depends(usuario_atual), db=Depends(get_db)):
    """Mesmo efeito de aprovacao.aprovar, mas o envio sai pelo Infinitum (conversa do canal Infinitum)."""
    if not aprovacao.pode_aprovar(user):
        raise HTTPException(403, 'so a advogada aprova')
    item = (await db.execute(select(Aprovacao).where(Aprovacao.id == item_id))).scalar_one_or_none()
    if not item:
        raise HTTPException(404, 'item nao encontrado')
    ok, info = await enviar_aprovado(db, item, user, dados.texto)
    if not ok:
        raise HTTPException(400, str(info))
    return {'ok': True, 'envio_id': info}


async def enviar_aprovado(db, item, user, texto=None, cli=None, est=None):
    if item.status not in ('aguardando', 'falhou'):
        return False, 'item ja decidido (%s)' % item.status
    final = (texto if texto is not None else item.rascunho or '').strip()
    if not final:
        return False, 'texto vazio'
    if aprovacao.PENDENCIA.search(final):
        return False, 'o texto ainda tem trecho entre colchetes para completar'
    conv = (await db.execute(select(Conversa).where(Conversa.id == item.conversa_id))).scalar_one_or_none()
    numero = (await db.execute(select(NumeroWhatsapp).where(
        NumeroWhatsapp.id == conv.numero_id))).scalar_one_or_none() if conv else None
    if not (conv and numero):
        return False, 'conversa ou numero nao encontrado'
    if not W.eh_infinitum(numero):
        return False, 'conversa de outro canal: aprovar pela tela de Atendimento'
    quem = getattr(user, 'email', '') or 'advogada'
    remetente = zapi.nome_assinatura(user)
    ok, info = await asyncio.to_thread(W.enviar_texto, numero, conv.contato_telefone, final, remetente,
                                       None, cli, est)
    item.decidido_por, item.decidido_em, item.texto_final = quem, datetime.utcnow(), final
    item.obs_decisao = 'editado' if (texto is not None and final != (item.rascunho or '').strip()) else 'aprovado'
    if ok:
        item.status, item.remote_id = 'enviado', str(info)[:80]
        db.add(Mensagem(conversa_id=conv.id, origem='atendente', autor=aprovacao.AUTOR_ENVIO + quem, tipo='texto',
                        conteudo=final, remote_id=str(info)[:80]))
        conv.ultima_mensagem, conv.atualizado_em = final[:300], datetime.utcnow()
    else:
        item.status, item.obs_decisao = 'falhou', ('falha no envio: %s' % info)[:500]
    await db.commit()
    return ok, info


# ================================================================ status e gestao
@router.get('/status')
async def status(user: Usuario = Depends(requer_admin)):
    cli = INF.cliente()
    return {'canal': W.canal(), 'sistema_juridico': SJ.atual().nome,
            'falta_para_enviar': W.faltando_envio(cli),
            'webhook_configurado': bool(W._v('INFINITUM_WEBHOOK_SECRET')),
            'campos_wa': {k: bool(INF.campo(k)) for k in W.CAMPOS_WA},
            'cadastros': {'clientes': bool(W._v('INFINITUM_DB_CLIENTES')),
                          'processos': bool(W._v('INFINITUM_DB_PROCESSOS'))}}


def _sem_bruto(x):
    return {k: v for k, v in (x or {}).items() if k != 'bruto'} if isinstance(x, dict) else x


@router.get('/clientes')
async def clientes(q: str = '', user: Usuario = Depends(usuario_atual)):
    lista = await asyncio.to_thread(SJ.listar_clientes, q)
    return {'clientes': [_sem_bruto(c) for c in lista[:50]], 'total': len(lista)}


@router.get('/ficha')
async def ficha(q: str, user: Usuario = Depends(usuario_atual)):
    f = await asyncio.to_thread(SJ.ficha_cliente, q)
    if not f:
        raise HTTPException(404, 'cliente nao encontrado no Infinitum')
    return f


@router.get('/processos')
async def processos(cliente: str = '', telefone: str = '', user: Usuario = Depends(usuario_atual)):
    alvo = None
    if cliente:
        alvo = await asyncio.to_thread(SJ.buscar_cliente, cliente) or cliente
    lista = await asyncio.to_thread(SJ.listar_processos, alvo, telefone or None)
    return {'processos': [_sem_bruto(p) for p in lista[:200]], 'total': len(lista)}


@router.get('/processo')
async def processo(numero: str, user: Usuario = Depends(usuario_atual)):
    p = await asyncio.to_thread(SJ.buscar_processo, numero)
    if not p:
        raise HTTPException(404, 'processo nao encontrado no Infinitum')
    return p
