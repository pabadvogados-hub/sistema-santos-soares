# -*- coding: utf-8 -*-
"""Fila "aguardando aprovação da advogada".

Tudo o que é conteúdo jurídico e iria para o cliente passa por aqui:
  - resposta da IA que a guarda jurídica segurou (guarda_juridica.py);
  - rascunho que a própria IA separou em <rascunho_dra> (dúvida de direito do cliente);
  - rascunho de andamento processual em linguagem simples (andamento.py).

Ciclo: aguardando -> (aprovar, com ou sem edição) enviado | falhou ; aguardando -> rejeitado.
Só quem pode aprovar (pode_aprovar) tira algo da fila. O envio sai assinado com o nome de quem
aprovou e fica registrado na conversa com autor 'aprovacao:<email>' (não silencia a IA).

Nada aqui é chamado por robô para enviar: o envio só acontece em `aprovar`, que exige usuário.
"""
import asyncio
import os
import re
from datetime import datetime

from sqlalchemy import select

from .models import Aprovacao, Conversa, Mensagem, NumeroWhatsapp
from . import zapi

MARK = '[AGUARDANDO APROVAÇÃO]'
PENDENCIA = re.compile(r'\[[^\]\n]{0,120}:[^\]\n]*\]')   # "[Dra. Fulana: complete aqui]"
AUTOR_ENVIO = 'aprovacao:'


def _ids_aprovadores():
    """ids (tabela usuarios) de quem aprova, pela equipe.json: titular e revisora."""
    ids = set()
    try:
        from ..juridico import equipe as EQ
        for papel in ('titular', 'revisora'):
            i = EQ.pessoa_do_papel(papel).get('id')
            if isinstance(i, int):
                ids.add(i)
    except Exception:
        pass
    return ids


def pode_aprovar(user) -> bool:
    """Admin, a advogada (papéis titular/revisora em equipe.json) ou e-mail em APROVACAO_EMAILS."""
    if (getattr(user, 'papel', '') or '') == 'admin':
        return True
    if getattr(user, 'id', None) in _ids_aprovadores():
        return True
    lista = {e.strip().lower() for e in (os.getenv('APROVACAO_EMAILS') or '').split(',') if e.strip()}
    return (getattr(user, 'email', '') or '').lower() in lista


async def enfileirar(db, conv, rascunho, motivo='', tipo='resposta', pergunta='', area='', criado_por='ia'):
    """Põe um rascunho na fila e deixa nota interna na conversa. Não commita. Idempotente
    para o mesmo texto ainda aguardando na mesma conversa."""
    rascunho = (rascunho or '').strip()
    if not rascunho:
        return None
    ja = (await db.execute(select(Aprovacao).where(
        Aprovacao.conversa_id == conv.id, Aprovacao.status == 'aguardando',
        Aprovacao.rascunho == rascunho).limit(1))).scalars().first()
    if ja:
        return ja
    item = Aprovacao(conversa_id=conv.id, tipo=tipo, area=area or '', pergunta=(pergunta or '')[:4000],
                     rascunho=rascunho, motivo=(motivo or '')[:300], status='aguardando',
                     criado_por=criado_por)
    db.add(item)
    await db.flush()
    db.add(Mensagem(conversa_id=conv.id, origem='nota', autor='sistema', tipo='texto',
                    conteudo='%s #%s (%s)\nMotivo: %s\nRascunho para a advogada revisar:\n%s'
                             % (MARK, item.id, tipo, motivo or 'conteúdo jurídico', rascunho)))
    return item


def texto_alerta(conv, item) -> str:
    nome = (getattr(conv, 'contato_nome', '') or 'cliente').strip()
    base = (os.getenv('PUBLIC_BASE_URL') or '').rstrip('/')
    link = ('\n%s' % base) if base else ''
    return ('Mensagem aguardando a sua aprovação (#%s, %s): %s. Abra Atendimento > Aguardando aprovação.%s'
            % (item.id, item.tipo, nome, link))


async def avisar_advogada(numero, conv, item):
    """Aviso opcional no WhatsApp pessoal da advogada (APROVACAO_ALERTA_TEL). Melhor esforço."""
    tel = ''.join(ch for ch in (os.getenv('APROVACAO_ALERTA_TEL') or '') if ch.isdigit())
    if not tel or not numero:
        return False
    try:
        ok, _ = await asyncio.to_thread(zapi.enviar_texto, numero, tel, texto_alerta(conv, item))
        return ok
    except Exception:
        return False


async def aprovar(db, item, user, texto=None):
    """Envia o texto (editado ou o rascunho) ao cliente. Só aqui algo da fila sai.
    Devolve (ok, info). Commita."""
    if item.status not in ('aguardando', 'falhou'):        # 'falhou' pode ser reenviado
        return False, 'item ja decidido (%s)' % item.status
    final = (texto if texto is not None else item.rascunho or '').strip()
    if not final:
        return False, 'texto vazio'
    if PENDENCIA.search(final):
        # rascunho de andamento traz "[Dra.: complete ...]": não pode sair assim para o cliente
        return False, 'o texto ainda tem trecho entre colchetes para completar'
    conv = (await db.execute(select(Conversa).where(Conversa.id == item.conversa_id))).scalar_one_or_none()
    if not conv:
        return False, 'conversa nao encontrada'
    numero = (await db.execute(select(NumeroWhatsapp).where(
        NumeroWhatsapp.id == conv.numero_id))).scalar_one_or_none()
    if not numero:
        return False, 'numero de WhatsApp nao encontrado'
    quem = getattr(user, 'email', '') or 'advogada'
    ok, info = await asyncio.to_thread(zapi.enviar_texto, numero, conv.contato_telefone, final,
                                       zapi.nome_assinatura(user))
    item.decidido_por = quem
    item.decidido_em = datetime.utcnow()
    item.texto_final = final
    item.obs_decisao = 'editado' if (texto is not None and final != (item.rascunho or '').strip()) else 'aprovado'
    if ok:
        item.status = 'enviado'
        item.remote_id = info or ''
        db.add(Mensagem(conversa_id=conv.id, origem='atendente', autor=AUTOR_ENVIO + quem, tipo='texto',
                        conteudo=final, remote_id=(info or '')))
        conv.ultima_mensagem = final[:300]
        conv.atualizado_em = datetime.utcnow()
    else:
        item.status = 'falhou'
        item.obs_decisao = ('falha no envio: %s' % info)[:500]
    await db.commit()
    return ok, info


async def rejeitar(db, item, user, motivo=''):
    if item.status != 'aguardando':
        return False
    item.status = 'rejeitado'
    item.decidido_por = getattr(user, 'email', '') or ''
    item.decidido_em = datetime.utcnow()
    item.obs_decisao = (motivo or '')[:500]
    db.add(Mensagem(conversa_id=item.conversa_id, origem='nota', autor='sistema', tipo='texto',
                    conteudo='[APROVAÇÃO] #%s rejeitado por %s, nada foi enviado ao cliente.%s'
                             % (item.id, item.decidido_por, (' Motivo: ' + motivo) if motivo else '')))
    await db.commit()
    return True
