# -*- coding: utf-8 -*-
"""RELATORIO DE LEADS AFERIDO (14h): antes de mandar ligar, confere se a equipe ja falou com o lead.

Um relatorio que lista todo lead quente como "ligar ja" todo dia, sem saber se alguem ja falou com
ele, faz a equipe ligar quatro dias seguidos para a mesma pessoa. Este, ANTES de listar, le a trilha
de cada lead quente (tabela lead_termometro, gravada pelo termometro_leads.py):
  - mensagens da equipe (autor = e-mail de quem escreveu) e do robo de atendimento;
  - notas de ligacao (quem ligou, se atendeu, se tem gravacao) e a ABA NOTAS do card;
  - mudancas de coluna (wa_board_hist) e baixas do comercial (comercial_state.json);
  - se o lead respondeu depois do ultimo contato da equipe;
e a IA interpreta a trilha: situacao real, quem esta com ele e a proxima acao, no processo comercial
do escritorio (docs/POP_COMERCIAL_SANTOS_SOARES.md: atendimento inicial gratuito, consulta paga com a
especialista, contrato).

Direcao: quem ja falou com o lead continua com ele; lead que ninguem tocou e repartido entre os
vendedores (VENDEDORES no .env, ordem do rodizio). A dona fica gravada, para o lead nao trocar de mao
todo dia. Mudanca de coluna NAO e feita aqui: vai como sugestao (decisao humana).

Quem usa: termometro_tarefa.py (RA.montar, RA.texto, RA.DESTINOS, RA.zapi) transforma o texto em uma
tarefa por vendedor. Os marcadores de secao abaixo sao os que o termometro_tarefa.secoes() procura;
mudar um lado = mudar o outro.

  (sem argumento)  mostra o relatorio, nao envia e NAO chama a IA (regra simples pelos fatos)
  --com-ia         simula com a leitura da IA (chamada real a API/CLI do Claude)
  --enviar         le com IA e manda para a titular e os vendedores com telefone no .env
  --detalhe        imprime a leitura de cada lead
"""
import hashlib
import json
import os
import re
import sys
from datetime import datetime

import qualidade_base as QB
import roteamento_vendedoras as ROTA  # noqa: E402

F = QB.funis()
HERE = QB.HERE
ESTADO = os.path.join(HERE, 'relatorio_leads_aferido_state.json')
COMERCIAL = os.path.join(HERE, 'comercial_state.json')
QUADROS = QB.quadros_de_lead()
FECHADAS = QB.colunas_fechadas()
TEMPERATURAS = ('quentissimo', 'quente')
MODELO = os.getenv('AFERIDO_MODELO', 'claude-haiku-4-5')
# saudacao automatica (anuncio/robo) que nao conta como contato da equipe; vazio = nenhuma
SAUDACAO_AUTO = QB.sem_acento(os.getenv('AFERIDO_SAUDACAO_AUTOMATICA') or '')
USAR_IA = QB.quer_enviar(flags=('--enviar', '--com-ia')) or (os.getenv('AFERIDO_IA') or '') == '1'

VENDEDORAS = tuple(ROTA.VENDEDORAS)                 # ordem do .env
ROTULO_SEM_VENDEDOR = 'Equipe'                      # quando nao ha VENDEDORES no .env
DESTINOS = []
for _f in QB.destinos('AFERIDO_DESTINO') + [v.get('tel') for v in ROTA.VENDEDORAS.values()]:
    if _f and _f not in DESTINOS:
        DESTINOS.append(_f)

STATUS = ('nao_contatado', 'tentativa_sem_sucesso', 'em_conversa', 'retorno_agendado', 'consulta_agendada',
          'aguardando_pagamento', 'aguardando_documentos', 'fechou', 'sem_interesse', 'sem_resposta',
          'desqualificado')
VERSAO = 1                 # muda quando o prompt muda: leitura antiga em cache nao vale
DIAS_ANDAMENTO = 3         # quem nao e vendedor so "segura" o lead se falou com ele nos ultimos 3 dias

# marcadores de secao lidos pelo termometro_tarefa.secoes() (01/12/2026: texto, sem emoji). Cada um abre
# uma linha. [VENDEDOR] abre a secao de um vendedor; os outros abrem os blocos comuns.
M_VEND, M_ANDAMENTO, M_ESFRIOU, M_MOVER, M_RESUMO = '[VENDEDOR]', '[ANDAMENTO]', '[ESFRIOU]', '[MOVER]', '[RESUMO]'
MARCADORES_COMUNS = (M_ANDAMENTO, M_ESFRIOU, M_MOVER, M_RESUMO)

_EQUIPE = {}   # e-mail (minusculo) -> primeiro nome, montado de usuarios + VENDEDORES


def _carregar_equipe(con):
    _EQUIPE.clear()
    if QB.tem_tabela(con, 'usuarios'):
        for email, nome in con.execute("select coalesce(email,''), coalesce(nome,'') from usuarios"):
            if email:
                partes = [p for p in nome.split() if p.lower().rstrip('.') not in ('dr', 'dra')]
                _EQUIPE[email.lower()] = (partes[0] if partes else email.split('@')[0]).title()
    for email, nome in ROTA.EMAILS.items():
        _EQUIPE[email.lower()] = nome


def quem_do_email(autor):
    a = (autor or '').lower().strip()
    if not a:
        return ''
    if a in _EQUIPE:
        return _EQUIPE[a]
    prefixo = a.split('@')[0]
    for email, nome in _EQUIPE.items():
        if email.split('@')[0] == prefixo:
            return nome
    return ''


def quem_da_ligacao(texto):
    m = re.search(r'iniciada por (.+?) para \+', texto or '') or re.search(r'iniciada por (\S+)', texto or '')
    if not m:
        return ''
    bruto = m.group(1).strip()
    if '@' in bruto:
        return quem_do_email(bruto) or bruto
    partes = [p for p in bruto.split() if QB.sem_acento(p).rstrip('.') not in ('dr', 'dra')] or bruto.split()
    primeiro = QB.sem_acento(partes[0])
    for nome in list(VENDEDORAS) + list(_EQUIPE.values()):
        if QB.sem_acento(nome.split()[0]) == primeiro:
            return nome
    return partes[0].title()


def _pessoas_da_equipe():
    return set(_EQUIPE.values()) | set(VENDEDORAS)


# ------------------------------------------------------------------ trilha de cada lead
def trilha(con, cid, baixas):
    """Linha do tempo legivel + fatos contados, a partir de tudo que ficou registrado."""
    ev, fatos = [], {'contatos_equipe': 0, 'ligacoes': 0, 'atendidas': 0, 'equipe': [], 'ult_equipe': None,
                     'ult_lead': None, 'lead_depois': False, 'dias': set()}
    msgs = con.execute('select id, origem, autor, tipo, conteudo, criado_em from wa_mensagens where conversa_id=? '
                       'order by id desc limit 70', (cid,)).fetchall()[::-1]
    for _mid, org, autor, tipo, txt, q in msgs:
        quando = QB.br(q)
        t = ' '.join((txt or '').split())
        if not t:
            continue
        if org == 'contato':
            ev.append((quando, 'LEAD', ('(audio) ' if tipo == 'audio' else '') + t[:220]))
            fatos['ult_lead'] = quando
        elif org == 'ia':
            ev.append((quando, 'ROBO DE ATENDIMENTO (IA)', t[:120]))
        elif org == 'atendente':
            if (SAUDACAO_AUTO and QB.sem_acento(t).startswith(SAUDACAO_AUTO)) or \
                    (autor or '').startswith(('fluxo', 'auto')):
                continue                                     # saudacao automatica e fluxo automatico
            nome = quem_do_email(autor) or 'equipe pelo celular'
            ev.append((quando, 'EQUIPE %s' % nome, t[:200]))
            fatos['contatos_equipe'] += 1
            fatos['ult_equipe'] = quando
            fatos['equipe'].append(nome)
        elif org == 'nota':
            if autor == 'ligacao':
                if 'iniciada por' in t:
                    nome = quem_da_ligacao(t)
                    fatos['ligacoes'] += 1
                    fatos['ult_equipe'] = quando
                    fatos['equipe'].append(nome)
                    ev.append((quando, 'LIGACAO de %s' % nome, 'ligou'))
                elif 'nao atendida' in QB.sem_acento(t):
                    ev.append((quando, 'LIGACAO', 'nao atendida'))
                elif 'de conversa' in t or 'gravacao' in QB.sem_acento(t):
                    fatos['atendidas'] += 1
                    ev.append((quando, 'LIGACAO', 'ATENDIDA'))
            elif autor in ('briefing', 'transcricao'):
                continue                                     # resumo automatico e transcricao longa
            else:
                nome = quem_do_email(autor) or autor or 'sistema'
                ev.append((quando, 'NOTA %s' % nome, t[:220]))
                if quem_do_email(autor):
                    fatos['equipe'].append(nome)
    if QB.tem_tabela(con, 'wa_board_hist'):
        for q, de, para, quem, _org in con.execute('select criado_em, de_etapa, para_etapa, quem, origem '
                                                   'from wa_board_hist where conversa_id=? and bloqueado=0 '
                                                   'order by id', (cid,)):
            nome = quem_do_email(quem) or ('automacao' if ':' in (quem or '') else quem)
            ev.append((QB.br(q), 'COLUNA', '%s -> %s (%s)' % (de, para, nome)))
    for h in baixas:
        q = QB.br(h.get('em')) if h.get('em') else None
        nome = h.get('vendedora') or h.get('vendedor') or 'comercial'
        ev.append((q, 'BAIXA %s' % nome, h.get('rotulo') or h.get('resultado')))
        fatos['equipe'].append(nome)
        fatos['ult_equipe'] = max([x for x in (fatos['ult_equipe'], q) if x], default=None)
    ev.sort(key=lambda e: e[0] or datetime(2000, 1, 1))
    pessoas = _pessoas_da_equipe()
    # tentativa = DIA em que a equipe procurou o lead (5 mensagens seguidas sao 1 tentativa, nao 5)
    fatos['dias'] = {e[0].date() for e in ev if e[0] and (e[1].startswith(('EQUIPE', 'LIGACAO de', 'BAIXA'))
                                                           or (e[1].startswith('NOTA ') and e[1][5:] in pessoas))}
    if fatos['ult_equipe'] and fatos['ult_lead']:
        fatos['lead_depois'] = fatos['ult_lead'] > fatos['ult_equipe']
    linhas = ['%s | %s | %s' % (e[0].strftime('%d/%m %H:%M') if e[0] else '--', e[1], e[2]) for e in ev[-40:]]
    # ABA NOTAS do card: o que a equipe anota a mao ("ja falei com ele", "retornar em 05/10")
    notas, resp, atend = con.execute("select coalesce(notas,''), coalesce(responsavel,''), "
                                     "coalesce(atendente_email,'') from wa_conversas where id=?", (cid,)).fetchone()
    notas = ' '.join(notas.split())
    fatos['nota_aba'] = bool(notas)
    fatos['dono_campo'] = quem_do_email(atend) or (resp if resp in VENDEDORAS else '')
    if notas:
        linhas.append('ABA NOTAS DO CARD (anotado pela equipe, sem data): %s' % notas[-1500:])
        fatos['contatos_equipe'] += 1
        if 'gravacao' in QB.sem_acento(notas) or '=== ligacao' in QB.sem_acento(notas):
            fatos['atendidas'] += 1
    return linhas, fatos


PROMPT = """Voce coordena o time comercial do escritorio de advocacia %s (areas: familia e sucessoes,
imobiliario e regularizacao, civel e consumidor, trabalhista e previdenciario). Antes do relatorio de retornos,
leia a TRILHA deste lead e diga a situacao REAL dele com a equipe. Hoje e %s.

Como o escritorio atende (POP comercial): a SDR qualifica o lead e agenda o ATENDIMENTO INICIAL, que e gratuito;
se o cliente quer seguir, a consulta de analise de viabilidade com a advogada especialista e paga (Pix) e quem fala
de honorarios e a especialista; fechando, o contrato sai pelo sistema.

Regras:
- Mensagem do ROBO DE ATENDIMENTO (IA) nao conta como contato da equipe. So conta EQUIPE, LIGACAO, NOTA de pessoa,
  BAIXA e a ABA NOTAS DO CARD (o que a equipe anota a mao). Leia a ABA NOTAS com atencao: costuma ter a informacao
  mais recente.
- nao_contatado: ninguem da equipe falou nem ligou ainda.
- tentativa_sem_sucesso: a equipe ligou ou escreveu e ele NAO respondeu depois.
- em_conversa: a equipe e o lead estao se falando (ele respondeu depois do contato da equipe).
- retorno_agendado: ficou combinado falar numa data ou horario certo.
- consulta_agendada: o atendimento inicial ou a reuniao com a especialista ja esta marcado.
- aguardando_pagamento: aceitou a consulta paga com a especialista e falta pagar ou mandar o comprovante.
- aguardando_documentos: decidiu contratar e falta mandar documento.
- fechou: fechou ou assinou contrato.
- sem_interesse: disse que nao quer seguir.
- sem_resposta: 3 ou mais tentativas da equipe, sem resposta ha mais de 7 dias.
- desqualificado: fora das areas do escritorio, nao tem caso concreto ou ja tem advogado no mesmo caso.

QUENTE DE VERDADE? Releia o que o PROPRIO LEAD escreveu (linhas LEAD e a ABA NOTAS) e diga se o termometro acertou:
quente de verdade e quem tem um caso concreto dele ou da familia, numa das areas do escritorio, sem advogado
constituido, e ainda quer conversar. NAO e quente: engano, propaganda, parente ou equipe, ja tem advogado ou acao,
disse claramente que nao quer, ou o "caso" era so duvida generica sem nada concreto.

NUNCA sugira prometer resultado, prazo, valor de causa ou dizer se a pessoa tem direito (regra da OAB). A
proxima_acao e para a SDR, curta, no imperativo (ex.: "ligar e agendar o atendimento inicial", "conferir o
comprovante da consulta", "retornar dia 05/10 como combinado", "mandar a agenda de novo e tentar amanha").

Responda SOMENTE um JSON, sem texto fora dele:
{"status": "<um dos status acima>", "quem": "<quem da equipe esta com ele, ou vazio>",
 "ultimo_contato": "<dd/mm do ultimo contato da equipe, ou vazio>", "retorno_em": "<dd/mm combinado, ou vazio>",
 "quente_de_verdade": true ou false, "porque": "<se false, o motivo em poucas palavras>",
 "proxima_acao": "<o que a SDR faz agora>", "resumo": "<uma linha: o caso e onde parou>"}

LEAD: %s | quadro: %s | coluna: %s | temperatura: %s | situacao: %s
CASO (termometro): %s
TRILHA (mais antiga para a mais nova):
%s"""


def _regra_simples(resumo, fatos):
    if not fatos['contatos_equipe'] and not fatos['ligacoes']:
        st = 'nao_contatado'
    elif fatos['lead_depois']:
        st = 'em_conversa'
    else:
        st = 'tentativa_sem_sucesso'
    return {'status': st, 'quem': (fatos['equipe'] or [''])[-1],
            'ultimo_contato': fatos['ult_equipe'].strftime('%d/%m') if fatos['ult_equipe'] else '',
            'retorno_em': '', 'proxima_acao': '', 'resumo': (resumo or '')[:140], 'sem_ia': True}


def interpretar(nome, quadro, etapa, temp, situ, resumo, linhas, fatos):
    if not USAR_IA:
        return _regra_simples(resumo, fatos)
    import mensagem_personalizada as MP
    pedido = PROMPT % (QB.NOME_CURTO, QB.agora_br().strftime('%d/%m/%Y %H:%M'), nome or 'sem nome', quadro, etapa,
                       temp, situ or 'nao informado', (resumo or '-')[:400], '\n'.join(linhas) or '(sem registro)')
    saida = MP.chamar(pedido, modelo=MODELO, max_tokens=400)
    m = re.search(r'\{.*\}', saida or '', re.S)
    try:
        r = json.loads(m.group(0)) if m else None
    except Exception:
        r = None
    if not r or r.get('status') not in STATUS:
        return _regra_simples(resumo, fatos)
    return r


# ------------------------------------------------------------------ montagem
def recente(l, dias=DIAS_ANDAMENTO):
    u = l['fatos'].get('ult_equipe')
    return bool(u) and (QB.agora_br() - u).days <= dias


def montar():
    est = QB.ler_json(ESTADO, {'leads': {}})
    est.setdefault('leads', {})
    com = QB.ler_json(COMERCIAL, {'leads': {}})
    com.setdefault('leads', {})
    hoje = QB.agora_br().strftime('%Y-%m-%d')
    con = QB.conectar()
    leads = []
    if not (QB.tem_tabela(con, 'lead_termometro') and QB.tem_tabela(con, 'wa_conversas')):
        print('(lead_termometro ainda nao existe: o termometro_leads.py nao rodou)')
        con.close()
        return leads
    _carregar_equipe(con)
    clientes = QB.sufixos_clientes(con)
    q = ('select v.id, v.contato_nome, v.contato_telefone, v.pipeline_id, v.etapa, t.temperatura, t.situacao, '
         't.resumo from wa_conversas v join lead_termometro t on t.conversa_id=v.id where v.pipeline_id in (%s) '
         "and t.temperatura in (%s) and coalesce(v.etapa,'') not in (%s)"
         % (','.join('?' * len(QUADROS)), ','.join('?' * len(TEMPERATURAS)), ','.join('?' * len(FECHADAS))))
    for cid, nome, tel, pipe, etapa, temp, situ, resumo in con.execute(q, QUADROS + TEMPERATURAS + FECHADAS).fetchall():
        d = QB.so_digitos(tel)
        if len(d) >= 8 and d[-8:] in clientes:
            continue                                         # ja e cliente: nao e lead
        baixas = (com['leads'].get(str(cid)) or {}).get('historico', [])
        notas_hash = hashlib.md5((con.execute("select coalesce(notas,'') from wa_conversas where id=?",
                                              (cid,)).fetchone()[0] or '').encode('utf-8')).hexdigest()[:10]
        hist_max = (con.execute('select max(id) from wa_board_hist where conversa_id=?', (cid,)).fetchone()[0]
                    if QB.tem_tabela(con, 'wa_board_hist') else 0)
        assin = '%s|%s|%s|%s' % (con.execute('select max(id) from wa_mensagens where conversa_id=?',
                                             (cid,)).fetchone()[0], hist_max, len(baixas), notas_hash)
        reg = est['leads'].setdefault(str(cid), {})
        linhas, fatos = trilha(con, cid, baixas)
        if (reg.get('assinatura') == assin and reg.get('leitura') and reg.get('dia') == hoje
                and reg.get('versao') == VERSAO and not reg['leitura'].get('sem_ia')):
            r = reg['leitura']                               # nada mudou desde a ultima leitura de hoje
        else:
            r = interpretar(nome, F.NOME.get(pipe, pipe), etapa, temp, situ, resumo, linhas, fatos)
            if not r.get('sem_ia'):
                reg.update({'assinatura': assin, 'leitura': r, 'dia': hoje, 'versao': VERSAO})
        if r.get('quente_de_verdade') is None:
            r['quente_de_verdade'] = True
        c = com['leads'].get(str(cid)) or {}
        leads.append({'id': cid, 'nome': (nome or 'Sem nome').strip(), 'tel': d, 'etapa': etapa, 'temp': temp,
                      'situ': situ, 'quadro': F.NOME.get(pipe, str(pipe)), 'fatos': fatos, 'r': r, 'reg': reg,
                      'fila_hoje': (c.get('vendedora') or c.get('vendedor')) if c.get('ultimo_envio') == hoje
                      else None})
    con.close()

    # ---- direcao: quem fica com cada lead
    for l in leads:
        vend_na_trilha = [n for n in l['fatos']['equipe'] if n in VENDEDORAS]
        quem = l['r'].get('quem') or ''
        if vend_na_trilha:
            dono = vend_na_trilha[-1]
        elif quem in VENDEDORAS:
            dono = quem
        elif l['fatos'].get('dono_campo') in VENDEDORAS:
            dono = l['fatos']['dono_campo']                 # dono marcado no card
        elif l['fila_hoje'] in VENDEDORAS:
            dono = l['fila_hoje']
        elif l['reg'].get('dono') in VENDEDORAS:
            dono = l['reg']['dono']
        elif (l['fatos']['equipe'] or quem) and recente(l):
            dono = (l['fatos']['equipe'] or [quem])[-1]      # outra pessoa da equipe, so se falou nos ultimos dias
        else:
            dono = None
        l['dono'] = dono
    # quem ninguem tocou: rodizio na ordem dos VENDEDORES, prioridade maxima primeiro. Quem esfriou pela
    # leitura da conversa nao vai para a lista de retorno.
    sem_dono = sorted([l for l in leads if not l['dono'] and l['r'].get('quente_de_verdade')],
                      key=lambda x: (x['temp'] != 'quentissimo', -x['id']))
    fila = list(VENDEDORAS) or [ROTULO_SEM_VENDEDOR]
    for i, l in enumerate(sem_dono):
        l['dono'] = fila[i % len(fila)]
    for l in leads:
        l['reg']['dono'] = l['dono']
    if USAR_IA:
        QB.salvar_json(ESTADO, est)                          # simulacao sem IA nao grava dono nem leitura
    return leads


def texto(leads):
    h = QB.agora_br()

    def linha(l, extra=''):
        prio = '[prioridade] ' if l['temp'] == 'quentissimo' else ''
        return '- %s%s, %s, %s%s' % (prio, l['nome'][:28], l['quadro'], l['tel'], (', ' + extra) if extra else '')

    def acao(l):
        return (l['r'].get('proxima_acao') or '').strip().rstrip('.')

    L = ['*LEADS DE HOJE, AFERIDOS*, %s' % h.strftime('%d/%m, %Hh'),
         '_Antes desta lista foram lidas a conversa, a aba Notas, as ligações e as baixas de cada lead, e '
         'reconferido se ele está quente de verdade._', '']
    destino = {'fechou': F.CONTRATO, 'sem_interesse': F.PERDIDO_SEM_INTERESSE,
               'sem_resposta': F.PERDIDO_SEM_RESPOSTA, 'desqualificado': F.DESQUALIFICADO}
    quentes = [l for l in leads if l['r'].get('quente_de_verdade') and l['r']['status'] not in destino]
    esfriou = [l for l in leads if not l['r'].get('quente_de_verdade') and l['r']['status'] not in destino]

    def status_da_lista(l):
        st = l['r']['status']
        if st == 'tentativa_sem_sucesso' and not l['fatos']['dias'] and not l['fatos'].get('nota_aba'):
            return 'nao_contatado'                            # sem nenhum rastro da equipe
        if st == 'em_conversa' and not recente(l):
            return 'retomar'                                  # conversa parada ha mais de 3 dias volta para a fila
        return st

    blocos = [('retorno_agendado', 'Retorno combinado'), ('nao_contatado', 'Retornar agora (ninguém falou ainda)'),
              ('aguardando_pagamento', 'Conferir pagamento da consulta'), ('aguardando_documentos', 'Cobrar documento'),
              ('retomar', 'Retomar conversa parada'), ('tentativa_sem_sucesso', 'Tentar de novo')]
    ordem = {b[0] for b in blocos}
    donos = list(VENDEDORAS) or [ROTULO_SEM_VENDEDOR]
    listados = []
    for vend in donos:
        meus = [l for l in quentes if l['dono'] == vend and status_da_lista(l) in ordem]
        if not meus:
            continue
        listados += meus
        L.append('%s *%s* (%d)' % (M_VEND, vend.upper(), len(meus)))
        for st, titulo in blocos:
            grupo = sorted([l for l in meus if status_da_lista(l) == st], key=lambda l: l['temp'] != 'quentissimo')
            if not grupo:
                continue
            L.append(titulo)
            for l in grupo[:10]:
                extra = []
                if st == 'retorno_agendado' and l['r'].get('retorno_em'):
                    extra.append('combinado %s' % l['r']['retorno_em'])
                if st in ('tentativa_sem_sucesso', 'retomar'):
                    n = len(l['fatos']['dias'])
                    extra.append('procurado em %d dia%s, último %s' % (n, 's' if n != 1 else '',
                                                                       l['r'].get('ultimo_contato') or '?'))
                if acao(l):
                    extra.append(acao(l))
                L.append(linha(l, ', '.join(extra)))
            if len(grupo) > 10:
                L.append('   e mais %d' % (len(grupo) - 10))
        L.append('')

    andamento = [l for l in quentes if l not in listados]
    if andamento:
        L.append('%s *Em andamento, não ligar de novo* (%d)' % (M_ANDAMENTO, len(andamento)))
        for l in andamento[:12]:
            quem = l['dono'] or l['r'].get('quem') or 'equipe'
            L.append(linha(l, 'com %s, último contato %s%s' % (quem, l['r'].get('ultimo_contato') or '?',
                                                              (', ' + acao(l)) if acao(l) else '')))
        if len(andamento) > 12:
            L.append('   e mais %d' % (len(andamento) - 12))
        L.append('')

    if esfriou:
        L.append('%s *Esfriou: a conversa mostra que não é lead quente* (%d)' % (M_ESFRIOU, len(esfriou)))
        for l in esfriou[:10]:
            L.append(linha(l, l['r'].get('porque') or 'conferir'))
        L.append('')

    mover = [l for l in leads if l['r']['status'] in destino]
    if mover:
        L.append('%s *Mudar de coluna (sugestão, nada foi movido)* (%d)' % (M_MOVER, len(mover)))
        for l in mover[:12]:
            L.append(linha(l, '%s, para *%s*' % (l['r'].get('resumo', '')[:70], destino[l['r']['status']])))
        L.append('')

    nao_falou = sum(1 for l in quentes if status_da_lista(l) == 'nao_contatado')
    sem_ia = sum(1 for l in leads if l['r'].get('sem_ia'))
    L.append('%s %d leads lidos, quentes de verdade: %d, ninguém falou ainda: %d, em andamento: %d, esfriaram: %d, '
             'para mudar de coluna: %d%s' % (M_RESUMO, len(leads), len(quentes), nao_falou, len(andamento),
                                             len(esfriou), len(mover),
                                             ('. Sem leitura da IA: %d (regra simples)' % sem_ia) if sem_ia else ''))
    return '\n'.join(L)


def zapi(fone, txt):
    """Envia pelo numero oficial (wa_dapi). Nome mantido porque o termometro_tarefa.py chama RA.zapi.
    So envia de verdade quando o processo foi chamado com --enviar."""
    return QB.enviar([fone], txt, QB.quer_enviar(), 'aferido') == 1


if __name__ == '__main__':
    leads = montar()
    txt = texto(leads)
    print(txt)
    if '--detalhe' in sys.argv:
        for l in leads:
            print('\n#%s %s [%s] dono=%s | %s' % (l['id'], l['nome'], l['temp'], l['dono'],
                                                  json.dumps(l['r'], ensure_ascii=False)))
    if QB.quer_enviar():
        for i, dest in enumerate(DESTINOS):
            if i:
                import time
                time.sleep(20)
            print('envio %s***: %s' % (dest[:4], 'OK' if zapi(dest, txt) else 'FALHOU'))
    else:
        print('\n(simulacao: nada enviado; destinatarios configurados: %d)' % len(DESTINOS))
