# -*- coding: utf-8 -*-
"""Onde o robô de atendimento larga o card do lead.

  - área identificada, triagem em andamento  -> quadro da área, coluna "Em Triagem";
  - triagem terminada (robô encaminhou)      -> quadro da área, coluna "Aguardando a Dra."
                                                (na Santos & Soares: qualificado, a SDR envia a agenda);
  - área não identificada                    -> fica na Triagem para gente olhar.

Depois disso quem move é a equipe (POP comercial): Consulta Agendada -> Aguardando Pagamento ->
Reunião com Especialista -> Documentos / Contrato -> Ganho. O robô nunca move para trás
(`so_avanca`) e nunca cobra pagamento: a cobrança da consulta é manual, pela equipe.

`saiu_no_papo` continua aqui porque o painel comercial (routers/comercial_kpi.py) usa: diz se
um TRABALHADOR contou que já saiu da empresa.
"""
import re
import unicodedata

from . import funis

QUENTE = funis.QUENTE
QUALIFICADO = funis.AGUARDANDO_DRA

NEGOU = re.compile(r'(nao sai|ainda nao sai|nunca sai)')
SAIU = re.compile(r'(ja sai|sai de la|sai da empresa|sai dela|sai faz|sai tem|sai ha|sai em|sai no|sai na|'
                  r'sai dia|sai mes|sai sim|sim,? sai|^sai[ .!]*$|^sai ja|'
                  r'fui (demitido|demitida|mandado embora|mandada embora|dispensado|dispensada|desligado|desligada)|'
                  r'me (mandaram embora|demitiram|dispensaram|desligaram)|pedi (demissao|as contas|pra sair|para sair)|'
                  r'nao trabalho mais|nao (to|estou) mais (la|nela|na empresa|nessa empresa|com eles)|desempregad|'
                  r'acabou (o contrato|meu contrato)|fechou a empresa|a empresa fechou)')
FICOU = re.compile(r'(ainda (to|estou|trabalho|continuo|sigo)|continuo (la|na)|to la ainda|sigo na mesma|'
                   r'mesma empresa ainda|ainda na empresa|ainda nela|ainda sim|nao sai|ainda nao sai)')


def sa(s) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', (s or '').lower())
                   if unicodedata.category(c) != 'Mn')


def saiu_no_papo(historico) -> bool:
    """Alguma fala do cliente diz que ele já saiu da empresa."""
    for m in (historico or []):
        if (m.get('role') or '') != 'user':
            continue
        t = ' '.join(sa(m.get('content') or '').split())
        if not t or NEGOU.search(t) or FICOU.search(t):
            continue
        if SAIU.search(t):
            return True
    return False


def destino(area, pronto):
    """(quadro, coluna) para o card, ou None quando a área ainda não é conhecida."""
    pid = funis.QUADRO_DA_AREA.get(area or '')
    if not pid:
        return None
    if pid == funis.EMPRESAS:
        return pid, (funis.AGUARDANDO_DRA if pronto else funis.CAIXA)
    return pid, (funis.AGUARDANDO_DRA if pronto else funis.EM_TRIAGEM)


def coluna_da_consulta(tipo):
    """Coluna para onde o botão "Marcar consulta" leva o card.
    'inicial' = atendimento inicial gratuito (Consulta Agendada);
    'especialista' = reunião paga com a especialista (Reunião com Especialista)."""
    return funis.REUNIAO_ESPECIALISTA if (tipo or '') == 'especialista' else funis.CONSULTA


def so_avanca(pid, etapa_atual, etapa_nova) -> bool:
    """True se mover de etapa_atual para etapa_nova é avanço no funil do quadro (ou se não dá para saber).
    Usado pela automação para nunca devolver um card que já pagou para "Consulta Agendada"."""
    ordem = funis.COLUNAS.get(pid, [])
    if etapa_atual not in ordem or etapa_nova not in ordem:
        return True
    return ordem.index(etapa_nova) > ordem.index(etapa_atual)


def e_perda(etapa) -> bool:
    """Coluna de perda (Lead Desqualificado ou qualquer "Perdido...")."""
    return (etapa or '') == funis.DESQUALIFICADO or (etapa or '').startswith('Perdido')


async def escolher(db, conv, historico=None):
    """Compatibilidade com o router antigo: coluna de quem foi encaminhado."""
    return QUALIFICADO
