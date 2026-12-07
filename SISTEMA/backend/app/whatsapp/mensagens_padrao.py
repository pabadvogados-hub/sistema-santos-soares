# -*- coding: utf-8 -*-
"""Respostas padrão e modelos de mensagem do atendimento por WhatsApp. Texto fixo, zero token.

Tudo aqui é OPERACIONAL (sem conteúdo jurídico), por isso pode sair sem aprovação:
horário, endereço, como funciona o atendimento, pedido e recebimento de documentos,
confirmação e lembrete de consulta, lembrete de audiência/perícia com orientações práticas.
Qualquer texto que diga se a pessoa tem direito, quanto recebe, qual a chance ou o que a
Justiça decidiu NÃO mora aqui: vai para a fila de aprovação (aprovacao.py).

Nomes vêm do .env e de juridico/equipe.json; nada de nome de pessoa fixo no código.
Linguagem: simples, respeitosa, frases curtas (público com muita gente idosa e da roça).
"""
import json
import os
import re
import unicodedata
from datetime import date, datetime

from . import areas as A

SEMANA = ['segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado', 'domingo']


def escritorio() -> str:
    return (os.getenv('ESCRITORIO_NOME') or 'Santos & Soares').strip()


def nome_advogada() -> str:
    """Como o robô cita a advogada: .env > equipe.json (papel titular) > genérico."""
    for k in ('SDR_ADVOGADA_RESPONSAVEL', 'ADVOGADA_RESPONSAVEL_NOME'):
        v = (os.getenv(k) or '').strip()
        if v:
            return v
    try:
        from ..juridico import equipe as EQ
        n = (EQ.pessoa_do_papel('titular').get('nome') or '').strip()
        if n:
            return n
    except Exception:
        pass
    return 'a advogada'


def cidade() -> str:
    c = (os.getenv('ESCRITORIO_CIDADE') or '').strip()
    uf = (os.getenv('ESCRITORIO_UF') or '').strip()
    if not c or c.lower() == 'cidade':
        return 'São Paulo/SP'
    return '%s/%s' % (c, uf) if uf else c


def horario() -> str:
    return (os.getenv('ATENDIMENTO_HORARIO') or 'de segunda a sexta, das 9h às 18h').strip()


def endereco() -> str:
    return (os.getenv('ESCRITORIO_ENDERECO') or '').strip()


def primeiro_nome(nome) -> str:
    partes = [p for p in str(nome or '').split() if len(p) > 1 and '@' not in p]
    return partes[0].capitalize() if partes else ''


def _ola(nome):
    n = primeiro_nome(nome)
    return ('Olá, %s.' % n) if n else 'Olá.'


# ------------------------------------------------------------------ processo comercial (POP da Santos & Soares)
# Textos institucionais e especialistas: SYNC/kit_boasvindas_config.json (blocos especialistas e
# mensagens_comerciais), fonte única que a equipe também copia. Sem o arquivo, valem os textos de reserva
# abaixo. Nada aqui cobra pagamento nem fala valor da consulta: isso é manual, pela equipe.
_KIT_PADRAO = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', 'SYNC',
                           'kit_boasvindas_config.json')

_RESERVA = {
    'confirmacao_agendamento':
        'Olá, {nome}. Aqui é do {escritorio}.\n\nConfirmamos o seu atendimento:\n\nData: {data} ({dia_semana})\n'
        'Horário: {hora}\n{onde}\nCom: {com_quem}\n\nSe possível, traga ou envie antes um documento com foto e os '
        'papéis que tiver sobre o assunto. Caso precise remarcar, basta nos avisar por aqui com antecedência.',
    'confirmacao_reuniao_especialista':
        'Olá, {nome}. Aqui é do {escritorio}.\n\nConfirmamos a sua reunião com a {especialista}:\n\n'
        'Data: {data} ({dia_semana})\nHorário: {hora}\n{onde}\n\nSe possível, envie antes por aqui os documentos '
        'que tiver sobre o caso; assim a reunião rende mais. Caso precise remarcar, basta nos avisar com antecedência.',
    'resposta_valores':
        'Esse primeiro atendimento não tem custo. Valores de eventuais fases seguintes são informados pela advogada '
        'especialista, com clareza, antes de qualquer contratação.',
}


def _kit() -> dict:
    """kit_boasvindas_config.json (KIT_BOASVINDAS_CONFIG no .env, ou SYNC/ do próprio sistema). {} se faltar."""
    for c in ((os.getenv('KIT_BOASVINDAS_CONFIG') or '').strip(), _KIT_PADRAO):
        if c and os.path.isfile(c):
            try:
                with open(c, encoding='utf-8') as fh:
                    return json.load(fh) or {}
            except Exception:
                return {}
    return {}


def _texto_comercial(chave) -> str:
    t = ((_kit().get('mensagens_comerciais') or {}).get(chave) or '').strip()
    return t or _RESERVA.get(chave, '')


def _sem_acento(s) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', str(s or '').lower())
                   if unicodedata.category(c) != 'Mn')


def especialista_do_card(responsavel) -> str:
    """Nome da especialista a partir do campo Responsável do card ('Dra. Magda', 'Magda', 'magda').
    Vazio quando o campo não aponta uma advogada (vazio, e-mail, nome da SDR): aí ninguém é citado errado."""
    r = ' '.join(str(responsavel or '').split())
    if not r or '@' in r:
        return ''
    palavras = [p for p in re.split(r'[\s.]+', _sem_acento(r)) if p and p not in ('dr', 'dra')]
    for e in (_kit().get('especialistas') or []):
        nome = (e.get('nome') or '').strip()
        chave = _sem_acento(e.get('chave') or '')
        do_nome = set(p for p in re.split(r'[\s.]+', _sem_acento(nome)) if p)
        if nome and palavras and (chave in palavras or set(palavras) <= do_nome):
            return nome
    if _sem_acento(r).startswith(('dra.', 'dra ', 'dr.', 'dr ')):
        return r
    return ''


def quem_da_consulta(tipo, especialista='', responsavel='') -> str:
    """Quem conduz a consulta, para a confirmação e os lembretes.
    'especialista' (reunião paga): a especialista da consulta > a do card (Responsável) > a titular.
    'inicial' (atendimento gratuito): a especialista só se foi escolhida na consulta; senão, a equipe."""
    esp = especialista_do_card(especialista) or ' '.join(str(especialista or '').split())
    if (tipo or '') == 'especialista':
        return esp or especialista_do_card(responsavel) or nome_advogada()
    return esp or 'Equipe %s' % escritorio()


def _com(quem) -> str:
    """'Dra. Magda' -> 'a Dra. Magda'; 'Dr. João' -> 'o Dr. João'; 'a advogada' fica como está."""
    q = ' '.join(str(quem or '').split())
    b = _sem_acento(q)
    if b.startswith(('a ', 'o ', 'as ', 'os ')):
        return q
    if b.startswith(('dr.', 'dr ')):
        return 'o ' + q
    if b.startswith('equipe'):
        return 'a ' + q[:1].lower() + q[1:]
    return 'a ' + q


class _Vazio(dict):
    def __missing__(self, k):
        return ''


def _preencher(tpl, nome, **campos) -> str:
    """Placeholders entre chaves; sem nome, 'Olá, {nome}.' vira 'Olá.'; linha 'Horário:'/'Com:' vazia sai."""
    n = primeiro_nome(nome)
    if not n:
        tpl = tpl.replace('Olá, {nome}.', 'Olá.').replace('{nome}, ', '')
    campos['nome'] = n
    campos.setdefault('escritorio', escritorio())
    txt = tpl.format_map(_Vazio(campos))
    return '\n'.join(l for l in txt.split('\n') if not re.fullmatch(r'(Horário|Com):\s*', l))


# ------------------------------------------------------------------ respostas padrão
def respostas_padrao() -> dict:
    """Atalhos do chat (a tela pode listar e o robô conhece). Chave -> texto."""
    adv = nome_advogada()
    end = endereco()
    return {
        'horario': 'O escritório atende %s. Pelo WhatsApp você pode mandar mensagem a qualquer hora, '
                   'e a gente responde assim que possível.' % horario(),
        'endereco': ('O escritório fica em %s: %s. Se preferir, a consulta também pode ser online, '
                     'por chamada de vídeo.' % (cidade(), end)) if end else
                    ('O escritório fica em %s. Se preferir, a consulta também pode ser online, por chamada de vídeo. '
                     'Antes da consulta a gente confirma o endereço certinho com você.' % cidade()),
        'como_funciona': 'Funciona assim: primeiro eu entendo a sua situação e anoto tudo. Depois a %s '
                         'analisa com cuidado e te dá o retorno. Se for o caso, a gente marca uma consulta e '
                         'combina os documentos. Tudo pode ser resolvido por aqui, sem pressa.' % adv,
        # POP comercial, regra de ouro 2: o primeiro atendimento é gratuito e valor só com a especialista.
        'valores': _texto_comercial('resposta_valores'),
        'documento_recebido': 'Recebi, obrigado. Vou deixar guardado no seu atendimento e a %s confere. '
                              'Se faltar alguma coisa, eu te aviso por aqui.' % adv,
        'audio_ok': 'Pode mandar áudio sim, eu escuto e anoto tudo.',
        'fora_do_horario': 'Recebi a sua mensagem. Agora estamos fora do horário (%s), mas amanhã cedo a '
                           'gente continua. Pode ir me contando, eu anoto tudo.' % horario(),
        'andamento_pedido': 'Já pedi para a %s conferir como está o seu processo. Ela confirma e te responde '
                            'por aqui, com calma.' % adv,
        'duvida_juridica': 'Essa é uma pergunta importante e quem responde é a %s, com segurança. '
                           'Já deixei a sua dúvida com ela, e ela te responde por aqui.' % adv,
        'encaminhado': 'Obrigado por me contar tudo. Já passei a sua história para a %s. Ela analisa '
                       'com cuidado e te dá o retorno por aqui.' % adv,
        'agradecimento': 'Por nada. Qualquer coisa, é só chamar por aqui.',
    }


def pedido_documentos(area, nome=None) -> str:
    """Checklist ENXUTO por área para o cliente."""
    abre = ('%s, para a %s' % (primeiro_nome(nome), nome_advogada())) if primeiro_nome(nome) else \
        'Para a %s' % nome_advogada()
    return ('%s olhar o seu caso direitinho, preciso de alguns documentos. Pode mandar foto aqui mesmo, '
            'um de cada vez, sem pressa:\n\n%s\n\nSe não tiver algum, me avise que a gente vê outro jeito.'
            % (abre, A.texto_documentos(area)))


# ------------------------------------------------------------------ consulta agendada
def _data_br(iso):
    d = datetime.strptime(iso, '%Y-%m-%d').date()
    return d.strftime('%d/%m/%Y'), SEMANA[d.weekday()]


def _onde(modalidade, local):
    mod = (modalidade or 'presencial').lower()
    if mod == 'online':
        return ('Será por chamada de vídeo. O link: %s' % local) if local else \
            'Será por chamada de vídeo. O link eu mando aqui antes do horário.'
    if mod == 'telefone':
        # não cita nome: quem liga pode ser a equipe (atendimento inicial) ou a especialista
        return 'Será por ligação, para este número, no horário marcado.'
    if local:
        return 'Local: %s' % local
    end = endereco()
    return ('Local: %s (%s)' % (end, cidade())) if end else \
        'Local: escritório em %s. Confirmo o endereço com você antes.' % cidade()


def consulta_agendada(nome, data_iso, hora='', modalidade='presencial', local='', com_quem='',
                      tipo='inicial') -> str:
    """Confirmação enviada quando a consulta é marcada (textos 7.4 e 7.8 do POP).
    tipo 'inicial' = atendimento inicial gratuito ("Com: <com_quem>", padrão a equipe);
    tipo 'especialista' = reunião paga com a especialista (com_quem; sem ele, a titular).
    Quem resolve com_quem a partir do card é quem_da_consulta()."""
    dia, sem = _data_br(data_iso)
    campos = {'data': dia, 'dia_semana': sem, 'hora': hora or '', 'onde': _onde(modalidade, local)}
    if (tipo or '') == 'especialista':
        quem = com_quem or nome_advogada()
        tpl = _texto_comercial('confirmacao_reuniao_especialista').replace('com a {especialista}',
                                                                           'com {com_especialista}')
        return _preencher(tpl, nome, especialista=quem, com_especialista=_com(quem), **campos)
    return _preencher(_texto_comercial('confirmacao_agendamento'), nome,
                      com_quem=com_quem or 'Equipe %s' % escritorio(), **campos)


def lembrete_consulta(marco, nome, data_iso, hora='', modalidade='presencial', local='', com_quem='',
                      tipo='inicial') -> str:
    """marco: 'vespera' | 'dia'. tipo e com_quem como em consulta_agendada()."""
    dia, sem = _data_br(data_iso)
    if (tipo or '') == 'especialista':
        quem = _com(com_quem or nome_advogada())
        o_que, do_que = 'a sua reunião com %s' % quem, 'da sua reunião com %s' % quem
    else:
        quem = (' com %s' % _com(com_quem)) if com_quem else ''
        o_que, do_que = 'o seu atendimento' + quem, 'do seu atendimento' + quem
    abertura = ('Passando para lembrar: %s é amanhã.' % o_que) if marco == 'vespera' \
        else 'Hoje é o dia %s.' % do_que
    linhas = ['%s Aqui é do %s.' % (_ola(nome), escritorio()), '', abertura, '',
              'Data: %s (%s)' % (dia, sem)]
    if hora:
        linhas.append('Horário: %s' % hora)
    linhas.append(_onde(modalidade, local))
    linhas += ['', 'Caso precise remarcar, basta nos avisar por aqui.']
    return '\n'.join(linhas)


# ------------------------------------------------------------------ audiência e perícia
ORIENTACOES = {
    # (tipo, area) -> lista; area None = qualquer
    ('pericia', A.PREVIDENCIARIO): [
        'Leve documento com foto (RG ou CNH).',
        'Leve TODOS os laudos, exames, receitas e atestados que tiver, os mais novos e os antigos.',
        'Se toma remédio, leve as caixas ou a receita.',
        'Conte ao perito com calma e com sinceridade o que você sente e o que não consegue mais fazer no dia a dia.',
        'Chegue com 30 minutos de antecedência.',
    ],
    ('pericia', None): [
        'Leve documento com foto (RG ou CNH).',
        'Leve laudos, exames, receitas e atestados que tiver.',
        'Chegue com 30 minutos de antecedência.',
    ],
    ('audiencia', A.TRABALHISTA): [
        'Leve documento com foto (RG ou CNH) e a carteira de trabalho.',
        'Testemunha só vai se a %s tiver combinado com você antes.',
        'Chegue com 40 minutos de antecedência.',
        'Use roupa discreta.',
        'Não converse sobre o processo com ninguém da empresa no dia.',
    ],
    ('audiencia', A.FAMILIA): [
        'Leve documento com foto (RG ou CNH).',
        'Não precisa levar as crianças, a não ser que a %s tenha pedido.',
        'Chegue com 40 minutos de antecedência.',
        'Use roupa discreta.',
        'Se a outra parte puxar conversa sobre acordo, não feche nada sem falar com a %s.',
    ],
    ('audiencia', A.IMOBILIARIO): [
        'Leve documento com foto (RG ou CNH) e os papéis do imóvel que tiver (contrato, recibos, IPTU).',
        'Testemunha só vai se a %s tiver combinado com você antes.',
        'Chegue com 40 minutos de antecedência.',
        'Use roupa discreta.',
    ],
    ('audiencia', A.CIVEL): [
        'Leve documento com foto (RG ou CNH).',
        'Se for assunto de filhos, não precisa levar as crianças, a não ser que a %s tenha pedido.',
        'Chegue com 40 minutos de antecedência.',
        'Use roupa discreta.',
        'Se a outra parte puxar conversa sobre acordo, não feche nada sem falar com a %s.',
    ],
    ('audiencia', A.PREVIDENCIARIO): [
        'Leve documento com foto (RG ou CNH) e os papéis que comprovam o seu trabalho ou a sua situação.',
        'Testemunha só vai se a %s tiver combinado com você antes.',
        'Chegue com 40 minutos de antecedência.',
        'Use roupa discreta.',
    ],
    ('audiencia', None): [
        'Leve documento com foto (RG ou CNH).',
        'Chegue com 40 minutos de antecedência.',
        'Use roupa discreta.',
    ],
}
ORIENTACOES_ONLINE = [
    'A audiência é por vídeo: entre no link uns 15 minutos antes, em lugar calmo e com o celular carregado.',
    'Tenha o documento com foto em mãos para mostrar na câmera.',
]


def orientacoes(tipo, area=None, online=False):
    base = ORIENTACOES.get((tipo, area)) or ORIENTACOES.get((tipo, None)) or ORIENTACOES[('audiencia', None)]
    itens = [o % nome_advogada() if '%s' in o else o for o in base]
    if online and tipo == 'audiencia':
        itens = [i for i in itens if 'antecedência' not in i and 'roupa' not in i] + ORIENTACOES_ONLINE
    return itens


def lembrete_audiencia(marco, tipo, nome, data_iso, hora='', local='', processo='', outra_parte='',
                       area=None, online=False) -> str:
    """marco: 'semana' | 'vespera' | 'dia'; tipo: 'audiencia' | 'pericia'.
    NÃO inventa endereço: sem local cadastrado, diz que vai confirmar."""
    dia, sem = _data_br(data_iso)
    rotulo = 'perícia' if tipo == 'pericia' else 'audiência'
    if marco == 'semana':
        abertura = 'Passando para lembrar que falta uma semana para a sua %s.' % rotulo
    elif marco == 'vespera':
        abertura = 'Está chegando: a sua %s é amanhã.' % rotulo
    else:
        abertura = 'Hoje é o dia da sua %s.' % rotulo
    linhas = ['%s Aqui é do %s.' % (_ola(nome), escritorio()), '', abertura, '']
    if outra_parte:
        linhas.append('Outra parte: %s' % outra_parte)
    if processo:
        linhas.append('Processo: %s' % processo)
    linhas.append('Data: %s (%s)' % (dia, sem))
    if hora:
        linhas.append('Horário: %s' % hora)
    if local:
        linhas.append(('Link: %s' if online else 'Local: %s') % local)
    else:
        linhas.append('Vamos confirmar o %s com você antes da data.' % ('link' if online else 'local'))
    linhas += ['', 'Orientações importantes:'] + orientacoes(tipo, area, online)
    linhas += ['', 'Qualquer dúvida, é só chamar por aqui. A %s acompanha você.' % nome_advogada()]
    return '\n'.join(linhas)


def hoje_iso():
    return date.today().isoformat()
