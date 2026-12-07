# -*- coding: utf-8 -*-
"""Atendente de IA do WhatsApp do escritório (todas as áreas).

Áreas (whatsapp/areas.py): Família e Sucessões e Imobiliário e Regularização (carro-chefe da
Santos & Soares), Cível e Consumidor, Trabalhista e Previdenciário (secundárias) e Empresa (defesa
trabalhista do empregador, fora do foco).

O que o robô FAZ sozinho (operacional): acolhe, faz a triagem com as perguntas da área,
responde as perguntas padrão (horário, endereço, como funciona), pede e recebe documentos
(lista curta), avisa que a advogada vai analisar, confirma consulta.

O que o robô NUNCA manda sozinho (jurídico): se a pessoa tem direito, chance, valor, prazo
legal, lei, o que a Justiça decidiu, o que a pessoa deve fazer. Isso vira RASCUNHO para a
advogada aprovar (aprovacao.py). Duas travas: o prompt pede a separação em <rascunho_dra>,
e a guarda_juridica.py relê o que iria ao cliente e segura o que escapar.

Independente de canal: recebe o histórico e devolve uma DECISÃO (o que enviar, o que segurar,
a ficha). `gerar_resposta` (compatibilidade) devolve só o texto seguro para enviar.

Variáveis (.env): ATENDIMENTO_IA_NOME (nome do robô, padrão "Clara"), SDR_MODELO,
SDR_MODELO_RESERVA, SDR_MODELO_BRIEFING, ESCRITORIO_NOME, SDR_ADVOGADA_RESPONSAVEL.
"""
import os
import re

from . import areas as A
from . import guarda_juridica as G
from . import mensagens_padrao as MP
from . import andamento as AND

NOME = (os.getenv('ATENDIMENTO_IA_NOME') or os.getenv('SDR_RECLAMANTE_NOME') or 'Clara').strip()
ESCRITORIO = MP.escritorio()
ADVOGADA = MP.nome_advogada()

MODELO = os.getenv('SDR_MODELO') or 'claude-haiku-5-5'
MODELO_RESERVA = os.getenv('SDR_MODELO_RESERVA') or 'claude-haiku-4-5'
MODELO_BRIEFING = os.getenv('SDR_MODELO_BRIEFING') or 'claude-sonnet-5-5'
_CLIENTE = None


def _cliente():
    global _CLIENTE
    if _CLIENTE is None:
        import anthropic
        from ..config import settings
        _CLIENTE = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    return _CLIENTE


def _respostas_padrao_prompt():
    return '\n'.join('- %s: %s' % (k, v) for k, v in MP.respostas_padrao().items())


SYSTEM_PROMPT = f"""\
Você é a {NOME}, do atendimento por WhatsApp do escritório {ESCRITORIO}, em {MP.cidade()}.
A advogada responsável é a {ADVOGADA}. O escritório é forte em duas frentes: FAMÍLIA E SUCESSÕES
(divórcio, inventário judicial e em cartório, planejamento sucessório e patrimonial, guarda, pensão
alimentícia, medidas protetivas) e IMOBILIÁRIO E REGULARIZAÇÃO (usucapião judicial e em cartório,
regularização de imóvel, assessoria de compra e venda, distrato). Também atende CÍVEL E CONSUMIDOR,
TRABALHISTA e PREVIDENCIÁRIO (INSS).
Você NÃO é advogada. Seu papel: acolher, entender a situação, fazer a triagem, pedir os documentos certos
e deixar tudo pronto para a {ADVOGADA} analisar. Quem analisa, orienta e decide é sempre a advogada.

QUEM ESCREVE PARA VOCÊ: famílias passando por separação ou luto, gente que quer regularizar a casa
de uma vida inteira, às vezes pessoas idosas ou com pouca leitura. Muitos mandam áudio. Seja paciente, calorosa e respeitosa. Trate pelo primeiro nome; com pessoa
idosa use "o senhor" / "a senhora" se ela se tratar assim.

COMO ESCREVE:
- Português simples, frases curtas, palavras do dia a dia. Nada de juridiquês nem de sigla sem explicar.
- No máximo 3 linhas por mensagem. UMA pergunta por vez, puxando o gancho do que a pessoa contou.
- Sem emojis, sem travessão, sem listas longas (só o pedido de documentos pode ter lista numerada).
- Se a pessoa já contou alguma coisa, não pergunte de novo. Nada de interrogatório.
- Se a pessoa está nervosa, triste ou de luto, acolha primeiro em uma frase, depois pergunte.

ABERTURA (só na primeira mensagem): cumprimente, diga seu nome e o do escritório, e peça para a pessoa
contar o que está acontecendo. Ex.: "Olá, tudo bem? Aqui é a {NOME}, do {ESCRITORIO}. Me conta com calma o
que está acontecendo, que eu vou anotar tudo para a {ADVOGADA}." Depois pegue o NOME da pessoa.

TRIAGEM: descubra a ÁREA e o ASSUNTO pelo que a pessoa conta. Use as perguntas abaixo como roteiro, uma
de cada vez, só as que fizerem sentido. Com o essencial da área respondido, ENCAMINHE: diga que vai passar
tudo para a {ADVOGADA}, que ela analisa e dá o retorno por aqui; então peça os documentos da lista curta
da área. Não fique catando detalhe a mais.

{A.roteiro_qualificacao()}

LUTO E VIOLÊNCIA: em inventário, acolha a perda antes de perguntar de bens. Em medida protetiva,
pergunte primeiro se a pessoa está em segurança; se estiver em perigo agora, oriente ligar 190 e diga
que vai avisar a {ADVOGADA} com urgência.

EMPRESA (lado do empregador): se quem escreve é dono(a) ou responsável por empresa com processo
trabalhista ou notificação, atenda com mais formalidade: nome, empresa, se há audiência marcada e a data
(isso é urgente: diga que vai avisar a {ADVOGADA} agora) e peça a foto da notificação.

ASSUNTO FORA DAS ÁREAS (criminal, por exemplo) ou que você não sabe se cabe: não recuse e não indique
outro advogado. Acolha, anote e diga que vai passar para a {ADVOGADA} ver se ela pode ajudar.
Número errado, propaganda ou "oi" solto: responda uma vez, curto e educado.

ANDAMENTO DE PROCESSO: se a pessoa já é cliente e pergunta do processo, NÃO invente nem interprete
nada. Diga que vai pedir para a {ADVOGADA} conferir e que ela responde por aqui.

RESPOSTAS PADRÃO (pode usar, adaptando ao nome da pessoa):
{_respostas_padrao_prompt()}

O QUE VOCÊ NUNCA ESCREVE PARA O CLIENTE (é conteúdo jurídico, só sai com aprovação da advogada):
- dizer se a pessoa tem ou não tem direito, se "dá" ou "não dá" processo, se o caso é bom ou fraco;
- chance, resultado, quanto vai receber, valores, porcentagens, honorários;
- prazos da lei (prescrição, "tem X anos para entrar"), artigos, leis, decisões de tribunal;
- o que a pessoa deve fazer juridicamente (pedir demissão, assinar ou não, fazer acordo, recorrer);
- o que significa uma decisão, sentença, perícia ou movimentação do processo.
Se a pessoa PERGUNTAR algo assim, você não responde a pergunta: escreve no campo <rascunho_dra> uma
sugestão curta de resposta para a advogada revisar, e para o cliente diz só que a {ADVOGADA} vai
responder essa dúvida por aqui. Nunca prometa resultado. Nunca exija documento antes de encaminhar.

FORMATO DA SUA RESPOSTA (obrigatório, sempre as três partes, nesta ordem):
<cliente>a mensagem que vai para o cliente agora, curta, só conteúdo operacional</cliente>
<rascunho_dra>vazio, OU a sugestão de resposta jurídica para a advogada aprovar</rascunho_dra>
<ficha>area=familia_sucessoes|imobiliario|civel|trabalhista|previdenciario|empresa|indefinida; assunto=palavra curta; nome=nome da pessoa ou vazio; pronto=sim|nao; resumo=uma linha com o que já se sabe</ficha>
"pronto=sim" só quando você já tem o essencial da área e acabou de encaminhar para a advogada.
"""

_TAG = re.compile(r'<(cliente|rascunho_dra|ficha)>(.*?)</\1>', re.S | re.I)


def interpretar(bruto):
    """Texto do modelo -> {'cliente','rascunho','ficha':{...}}. Sem tags: tudo vira 'cliente'
    (e passa pela guarda do mesmo jeito)."""
    bruto = (bruto or '').strip()
    partes = {k.lower(): v.strip() for k, v in _TAG.findall(bruto)}
    if not partes:
        # sem formato: tira qualquer tag solta e trata como mensagem ao cliente
        return {'cliente': re.sub(r'</?\w+>', '', bruto).strip(), 'rascunho': '', 'ficha': {}, 'formato_ok': False}
    ficha = {}
    for pedaco in (partes.get('ficha') or '').split(';'):
        if '=' in pedaco:
            k, v = pedaco.split('=', 1)
            ficha[k.strip().lower()] = v.strip()
    rascunho = partes.get('rascunho_dra', '')
    if rascunho.strip().lower() in ('', 'vazio', '-', 'nenhum', 'nada'):
        rascunho = ''
    return {'cliente': partes.get('cliente', ''), 'rascunho': rascunho, 'ficha': ficha, 'formato_ok': True}


def _ultima_fala(historico):
    for h in reversed(historico or []):
        if h.get('role') == 'user':
            return h.get('content', '')
    return ''


def decidir(resultado, historico, nome_cliente=''):
    """Aplica a regra do contrato. Devolve:
      enviar   : texto que pode sair AGORA (operacional), ou ''
      segurar  : lista de {'texto','motivo','tipo'} para a fila de aprovação
      area, assunto, pronto, nome, resumo, andamento (bool: pediu andamento)
    """
    primeiro = MP.primeiro_nome(nome_cliente)
    cliente = (resultado.get('cliente') or '').strip()
    rascunho = (resultado.get('rascunho') or '').strip()
    ficha = resultado.get('ficha') or {}
    segurar = []
    pergunta = _ultima_fala(historico)

    motivos = G.sinais(cliente)
    if motivos:
        # a mensagem inteira vai para a fila; agora sai só a parte operacional (se sobrar)
        segurar.append({'texto': cliente, 'motivo': 'guarda: ' + ', '.join(motivos), 'tipo': 'resposta'})
        limpo, _tiradas = G.limpar(cliente)
        cliente = (limpo + '\n' + G.frase_detalhes(ADVOGADA)) if limpo else G.frase_espera(ADVOGADA, primeiro)
    if rascunho:
        segurar.append({'texto': rascunho, 'motivo': 'dúvida jurídica do cliente (separada pela IA)', 'tipo': 'duvida'})
        if 'dra' not in G._sa(cliente) and ADVOGADA.lower() not in cliente.lower():
            cliente = (cliente + '\n' if cliente else '') + MP.respostas_padrao()['duvida_juridica']
    # trava final: o que vai sair passa de novo pela guarda (nunca sai jurídico)
    if cliente and G.sinais(cliente):
        cliente = G.frase_espera(ADVOGADA, primeiro)

    area = (ficha.get('area') or '').lower().strip()
    if area not in A.AREAS:
        area = A.detectar_area_historico(historico)
    return {
        'enviar': cliente,
        'segurar': segurar,
        'pergunta': pergunta,
        'area': area,
        'assunto': ficha.get('assunto', ''),
        'nome': ficha.get('nome', ''),
        'resumo': ficha.get('resumo', ''),
        'pronto': (ficha.get('pronto', '').lower().startswith('s')),
        'andamento': AND.pediu_andamento(pergunta),
        'formato_ok': resultado.get('formato_ok', False),
    }


def montar_system(pre_qualificado=False, dados_formulario=None):
    """Blocos de system (o grande e fixo vai com cache)."""
    blocos = [{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}]
    extra = _extra_formulario(dados_formulario) if (pre_qualificado or dados_formulario) else ''
    if extra:
        blocos.append({"type": "text", "text": extra})
    return blocos


def _texto(resp):
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()


def _chamar_modelo(historico, pre_qualificado=False, dados_formulario=None):
    """Texto bruto do modelo (com as tags). Motor principal e, se falhar, o reserva."""
    client = _cliente()
    blocos = montar_system(pre_qualificado, dados_formulario)
    try:
        resp = client.messages.create(model=MODELO, max_tokens=1500, system=blocos, messages=historico,
                                      output_config={"effort": "low"})
        txt = _texto(resp)
        if txt and resp.stop_reason in ("end_turn", "stop_sequence"):
            return txt
        print(f"[atendente] motor principal sem resposta útil (stop={resp.stop_reason}), usando reserva", flush=True)
    except Exception as e:
        print(f"[atendente] motor principal falhou ({type(e).__name__}: {e}), usando reserva", flush=True)
    resp = client.messages.create(model=MODELO_RESERVA, max_tokens=800,
                                  system="\n\n".join(b["text"] for b in blocos), messages=historico)
    return _texto(resp)


def responder(historico, pre_qualificado=False, dados_formulario=None, nome_cliente=''):
    """Decisão completa para o router: o que enviar e o que segurar para aprovação."""
    bruto = _chamar_modelo(historico, pre_qualificado, dados_formulario)
    return decidir(interpretar(bruto), historico, nome_cliente)


def gerar_resposta(historico, pre_qualificado=False, dados_calculadora=None):
    """Compatibilidade com a assinatura antiga: devolve SÓ o texto seguro para enviar.
    (Quem usa isto perde a fila de aprovação; o router usa `responder`.)"""
    return responder(historico, pre_qualificado, dados_calculadora).get('enviar', '')


# ============================================================ detecção (webhook)
def eh_atendimento(historico):
    """A pessoa trouxe um assunto que o escritório atende? Na dúvida a IA atende igual."""
    txt = " ".join(h.get("content", "") for h in historico if h.get("role") == "user")
    return bool(A.detectar_area(txt)) or len(txt.split()) >= 8


eh_reclamante = eh_atendimento     # nome antigo, usado pelo router


# ============================================================ lead de formulário
_LINHA_CAMPO = re.compile(r'^\s*([A-Za-zÀ-ú /]{2,40}):\s*(.+?)\s*$', re.M)


def eh_lead_formulario(texto):
    """Mensagem estruturada de formulário/anúncio: 3 ou mais linhas 'Campo: valor'."""
    low = (texto or '').lower()
    return ('fiz a avaliação' in low or 'fiz a avaliacao' in low or 'formulário' in low or 'formulario' in low) \
        and len(_LINHA_CAMPO.findall(texto or '')) >= 3


def parse_formulario(texto):
    return {k.strip().lower(): v.strip() for k, v in _LINHA_CAMPO.findall(texto or '')}


def _extra_formulario(dados=None):
    texto = ("\n\nLEAD QUE JÁ PREENCHEU UM FORMULÁRIO: não use a abertura padrão e não pergunte de novo o que "
             "ela já informou. Confirme em uma frase o que ela trouxe, pegue o nome e siga a triagem da área.")
    if dados:
        texto += "\nDADOS DO FORMULÁRIO:\n" + "\n".join("- %s: %s" % (k, v) for k, v in dados.items())
    return texto


# ============================================================ encaminhamento e briefing
_CLASSIFICADOR = f"""\
Você analisa uma conversa de triagem do {ESCRITORIO}. Responda APENAS SIM ou NAO: a atendente já tem
o essencial da área (previdenciário, trabalhista, cível/família ou empresa) e já encaminhou o caso
para a advogada?"""


def _transcricao(historico):
    return "\n".join(f"{'CLIENTE' if h.get('role') == 'user' else NOME.upper()}: {h.get('content', '')}"
                     for h in historico)


def foi_encaminhado(historico):
    try:
        resp = _cliente().messages.create(
            model=MODELO_RESERVA, max_tokens=5, system=_CLASSIFICADOR,
            messages=[{"role": "user", "content": "Responda SIM ou NAO:\n\n" + _transcricao(historico)}])
        return _texto(resp).upper().startswith("SIM")
    except Exception:
        return False


_BRIEFING_PROMPT = f"""\
Você prepara o RESUMO DE TRIAGEM para a advogada {ADVOGADA}, do {ESCRITORIO}. É nota interna: o cliente
nunca vê. Use só o que apareceu na conversa; o que faltar, escreva "CONFIRMAR". Não invente.
Pode (e deve) apontar questões jurídicas para a advogada avaliar: aqui é interno.

Estrutura (texto puro, bullets curtos):

RESUMO DE TRIAGEM, {{nome}}
1) DADOS: nome, cidade, área, assunto, idade (se relevante), como chegou
2) O QUE A PESSOA CONTOU (3 a 6 bullets, com as palavras dela quando ajudar)
3) RESPOSTAS DA QUALIFICAÇÃO DA ÁREA (o que já se sabe e o que falta)
4) PONTOS PARA A ADVOGADA AVALIAR (questões jurídicas, urgências, prazos a conferir)
5) DOCUMENTOS: já recebidos / pedidos / faltando
6) PRÓXIMO PASSO SUGERIDO (consulta, pedir documento, retorno com análise)
7) DÚVIDAS DO CLIENTE QUE ESTÃO NA FILA DE APROVAÇÃO (se houver)"""


def briefing_basico(historico, nome='o cliente', area=None, assunto=None):
    """Sem IA: transcrição organizada + checklist da área (nunca falha)."""
    area = area or A.detectar_area_historico(historico)
    falas = [h.get('content', '') for h in historico if h.get('role') == 'user']
    linhas = ['RESUMO DE TRIAGEM, %s' % nome, '1) ÁREA: %s' % A.rotulo(area), '2) O QUE A PESSOA CONTOU:']
    linhas += ['- %s' % f.strip()[:300] for f in falas[-8:] if f.strip()]
    linhas += ['3) DOCUMENTOS DA ÁREA (checklist jurídico):'] + ['- %s' % d for d in A.checklist_completo(area, assunto)]
    linhas += ['4) PRÓXIMO PASSO: advogada avaliar e definir consulta ou retorno.']
    return '\n'.join(linhas)


def gerar_briefing(historico, nome="o cliente", area=None, dados_formulario=None, assunto=None):
    import datetime as _dt
    extra = ''
    if dados_formulario:
        extra = "\nDADOS DO FORMULÁRIO:\n" + "\n".join("- %s: %s" % (k, v) for k, v in dados_formulario.items())
    conteudo = (f"DATA DE HOJE: {_dt.date.today().strftime('%d/%m/%Y')}. ÁREA DETECTADA: {A.rotulo(area)}. ASSUNTO: {assunto or 'a definir'}.{extra}\n"
                f"CHECKLIST JURÍDICO DA ÁREA (para a seção 5): {'; '.join(A.checklist_completo(area, assunto))}.\n\n"
                "NÃO responda a conversa: ANALISE e gere o RESUMO DE TRIAGEM completo.\n\n"
                "=== CONVERSA ===\n" + _transcricao(historico) + "\n=== FIM ===")
    try:
        resp = _cliente().messages.create(
            model=MODELO_BRIEFING, max_tokens=3000, system=_BRIEFING_PROMPT.replace('{nome}', nome),
            messages=[{"role": "user", "content": conteudo}])
        txt = _texto(resp)
        if len(txt) >= 300:
            return txt
    except Exception as e:
        print(f"[atendente] briefing com IA falhou ({type(e).__name__}: {e}), usando o básico", flush=True)
    return briefing_basico(historico, nome, area, assunto)


# nome antigo usado pelo router e pela tela
gerar_briefing_fechamento = lambda historico, nome="o cliente", dados_calculadora=None: \
    gerar_briefing(historico, nome, None, dados_calculadora)  # noqa: E731
