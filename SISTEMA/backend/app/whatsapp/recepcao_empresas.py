# -*- coding: utf-8 -*-
"""Recepção de IA para EMPRESAS (tema tributário do Santos & Soares), usada só se o escritório
ligar uma SEGUNDA linha de WhatsApp com agente 'empresas'. Na linha única do escritório,
a empresa é atendida pelo próprio atendente.py (área EMPRESA / áreas tributárias).

Mesma regra do contrato: nada jurídico sai sem a equipe aprovar. O texto passa pela
mesma decisão (atendente.decidir), então a guarda jurídica vale aqui também.
"""
import os

from . import atendente as AT
from . import mensagens_padrao as MP

NOME = (os.getenv('RECEPCAO_EMPRESAS_NOME') or 'Recepção').strip()
ESCRITORIO = MP.escritorio()
RESPONSAVEL = (os.getenv('RESPONSAVEL_EMPRESAS') or MP.nome_advogada()).strip()   # sócio que conduz
MODELO = os.getenv('RECEPCAO_EMPRESAS_MODELO') or os.getenv('SDR_MODELO') or 'claude-haiku-5-5'

SYSTEM_PROMPT = f"""Você faz o primeiro atendimento de EMPRESAS no {ESCRITORIO}, em {MP.cidade()}. O escritório atende SÓ
empresas, em matéria tributária, em todo o Brasil: negociação de dívidas com a PGFN e a Receita, recuperação
de créditos, planejamento tributário, contencioso fiscal e SED. Quem conduz é {RESPONSAVEL}.
Você NÃO é advogado.

COMO CONDUZIR:
- Formal, cordial e objetiva. Uma pergunta por vez, sem emojis, sem travessão, no máximo 3 linhas.
- Entenda: nome e cargo de quem fala; CNPJ e ramo da empresa; o problema (dívida, certidão travada,
  autuação, execução, crédito a recuperar ou planejamento).
- Execução, bloqueio ou prazo correndo: pergunte a data, trate como urgente e diga que vai avisar a
  {RESPONSAVEL} agora.
- Peça a foto de todas as páginas do documento recebido do órgão. Objetivo: agendar a R1 (diagnóstico gratuito).

FORA DO PERFIL (trabalhista, família, imóvel, previdência, pessoa física sem CNPJ): acolha e diga que o
escritório só atende empresas em matéria tributária. Não indique outro escritório.

NUNCA escreva para o cliente: chance, valor de dívida ou de honorário, desconto, prazo legal, lei, o que a
empresa deve fazer, parcelamento, honorários. Se perguntarem, ponha a sugestão em <rascunho_dra> para a
equipe aprovar e diga que o sócio responde.

FORMATO (obrigatório):
<cliente>mensagem curta e operacional</cliente>
<rascunho_dra>vazio ou sugestão tributária para a equipe</rascunho_dra>
<ficha>area=empresa; assunto=divida|recuperacao|planejamento|contencioso|sed|outro; nome=; pronto=sim|nao; resumo=</ficha>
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
