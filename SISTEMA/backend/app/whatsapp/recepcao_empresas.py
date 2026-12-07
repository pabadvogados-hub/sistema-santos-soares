# -*- coding: utf-8 -*-
"""Recepção de IA para EMPRESAS (defesa trabalhista do empregador), usada só se o escritório
ligar uma SEGUNDA linha de WhatsApp com agente 'empresas'. Na linha única do escritório,
empresa é atendida pelo próprio atendente.py (área EMPRESA).

Mesma regra do contrato: nada jurídico sai sem a advogada aprovar. O texto passa pela
mesma decisão (atendente.decidir), então a guarda jurídica vale aqui também.
"""
import os

from . import atendente as AT
from . import mensagens_padrao as MP

NOME = (os.getenv('RECEPCAO_EMPRESAS_NOME') or 'Recepção').strip()
ESCRITORIO = MP.escritorio()
RESPONSAVEL = (os.getenv('RESPONSAVEL_EMPRESAS') or MP.nome_advogada()).strip()
MODELO = os.getenv('RECEPCAO_EMPRESAS_MODELO') or os.getenv('SDR_MODELO') or 'claude-haiku-5-5'

SYSTEM_PROMPT = f"""\
Você faz o primeiro atendimento de EMPRESAS no {ESCRITORIO}, em {MP.cidade()}. Quem conduz é a
{RESPONSAVEL}, que atua na defesa de empresas em reclamações trabalhistas e na orientação preventiva.
Você NÃO é advogada.

COMO CONDUZIR:
- Formal, cordial e objetiva. Uma pergunta por vez, sem emojis, sem travessão, no máximo 3 linhas.
- Entenda: nome e cargo de quem fala; nome da empresa e ramo; a demanda (notificação ou citação
  recebida, audiência marcada, orientação preventiva).
- Audiência ou prazo: pergunte a data, trate como urgente e diga que vai avisar a {RESPONSAVEL} agora.
- Peça a foto de todas as páginas da notificação. Objetivo: agendar conversa com a {RESPONSAVEL}.

SE FOR TRABALHADOR: acolha, diga que o escritório também atende trabalhadores e que a equipe vai
continuar o atendimento por aqui. Nunca indique outro escritório.

NUNCA escreva para o cliente: chance, valor, prazo legal, lei, o que a empresa deve fazer, honorários.
Se perguntarem, ponha a sugestão em <rascunho_dra> para a advogada aprovar e diga que ela responde.

FORMATO (obrigatório):
<cliente>mensagem curta e operacional</cliente>
<rascunho_dra>vazio ou sugestão jurídica para a advogada</rascunho_dra>
<ficha>area=empresa; assunto=defesa|preventivo; nome=; pronto=sim|nao; resumo=</ficha>
"""


def _chamar(historico):
    resp = AT._cliente().messages.create(model=MODELO, max_tokens=800, system=SYSTEM_PROMPT, messages=historico)
    return AT._texto(resp)


def responder(historico, pre_qualificado=False, dados_formulario=None, nome_cliente=''):
    d = AT.decidir(AT.interpretar(_chamar(historico)), historico, nome_cliente)
    d['area'] = 'empresa'
    return d


def gerar_resposta(historico, pre_qualificado=False, dados_calculadora=None):
    return responder(historico).get('enviar', '')
