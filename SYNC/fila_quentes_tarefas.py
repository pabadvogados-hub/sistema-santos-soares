# -*- coding: utf-8 -*-
"""FILA DOS QUALIFICADOS VIRA TAREFA: quem terminou a triagem e ainda nao marcou o atendimento inicial.

No funil da Santos & Soares (docs/POP_COMERCIAL_SANTOS_SOARES.md, secao 4), o card que o robo qualificou fica no
quadro da area, coluna "Aguardando a Dra.", e o proximo passo e da equipe comercial: enviar a agenda e
marcar o atendimento inicial gratuito. Quando essa fila cresce, despejar tudo de uma vez desanima e os
leads mais antigos esfriam. Esta rotina transforma a fila em TAREFAS do sistema, em porcoes por dia util,
do lead que espera ha MAIS tempo para o mais novo, divididas em rodizio entre as pessoas configuradas.

A tarefa traz o que a pessoa ja contou no WhatsApp (e o resumo do termometro, quando houver), para o
contato comecar do ponto em que a conversa parou. Nao fala de valor: quem fala de honorarios e da
consulta paga e a advogada especialista, conforme o POP.

Quem recebe (primeiro que existir):
  FILA_QUENTES_USUARIOS  ids de usuarios do sistema separados por virgula (ex.: as SDRs)
  VENDEDORES_EMAILS      ids dos vendedores cadastrados no .env
  TAREFA_RESPONSAVEL_EMAIL  o usuario com esse e-mail
  papel "dona_das_tarefas" da SISTEMA/backend/app/juridico/equipe.json

Travas: uma tarefa por lead (origem 'fila-qualificados', rodar de novo nao duplica); lead que ja tem
tarefa ABERTA de qualquer origem (ex.: lead_quente_tarefa) fica de fora; quem ja e cliente fica de fora;
nao move card e nao manda mensagem.

Uso:
  fila_quentes_tarefas.py              simula (padrao): mostra a divisao por dia e por pessoa
  fila_quentes_tarefas.py --aplicar    cria as tarefas
  --por-dia N   tarefas por pessoa por dia util (padrao FILA_QUENTES_POR_DIA ou 12)
"""
import argparse
import re
import sys
from datetime import timedelta

import leads_followup_comum as C

C.utf8_stdout()

TIPO = 'ENTRAR EM CONTATO COM O LEAD'
ORIGEM = 'fila-qualificados'
POR_DIA = C.env_int('FILA_QUENTES_POR_DIA', 12)
COLUNAS = tuple(x.strip() for x in (C.env('FILA_QUENTES_COLUNAS') or C.FUNIS.AGUARDANDO_DRA).split(',') if x.strip())
PRIORIDADE = C.env('FILA_QUENTES_PRIORIDADE', 'importante')
if PRIORIDADE not in ('normal', 'importante', 'urgente'):
    PRIORIDADE = 'importante'


def dias_uteis(n, inicio=None):
    d = inicio or C.datetime.now(C.BR).date()
    out = []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def responsaveis(c):
    """[(id, nome)] de quem recebe as tarefas, na ordem do rodizio."""
    def _por_ids(ids):
        out = []
        for i in ids:
            r = c.execute('select id, nome from usuarios where id=? and coalesce(ativo,1)=1', (i,)).fetchone()
            if r:
                out.append((r['id'], r['nome'] or 'usuario %s' % r['id']))
        return out

    ids = [int(x) for x in C.env('FILA_QUENTES_USUARIOS').split(',') if x.strip().isdigit()]
    if ids:
        return _por_ids(ids)
    try:
        import escritorio_config as CFG
        ids = [v[0] for v in CFG.vendedores().values() if v[0]]
        if ids and _por_ids(ids):
            return _por_ids(ids)
    except Exception:
        pass
    email = C.env('TAREFA_RESPONSAVEL_EMAIL').lower()
    if email:
        r = c.execute('select id, nome from usuarios where lower(email)=?', (email,)).fetchone()
        if r:
            return [(r['id'], r['nome'])]
    eq = C.equipe()
    p = eq.pessoa_do_papel('dona_das_tarefas') if eq else {}
    return _por_ids([p['id']]) if p.get('id') else []


def fila(c):
    clientes = C.tels_de_clientes(c)
    q = ("select v.id, coalesce(v.contato_nome,'') nome, coalesce(v.contato_telefone,'') fone, v.pipeline_id, "
         "       v.etapa, coalesce((select max(h.criado_em) from wa_board_hist h where h.conversa_id=v.id "
         "                           and h.para_etapa=v.etapa), v.criado_em) entrou "
         "  from wa_conversas v where v.pipeline_id in (%s) and v.etapa in (%s) "
         "   and coalesce(v.contato_telefone,'') <> ''"
         % (','.join('?' * len(C.FUNIS.QUADROS_AREA)), ','.join('?' * len(COLUNAS))))
    out, fora = [], []
    for r in c.execute(q, tuple(C.FUNIS.QUADROS_AREA) + COLUNAS).fetchall():
        if C.tel8(r['fone']) in clientes:
            fora.append((r, 'ja e cliente'))
            continue
        if c.execute('select 1 from tarefas where origem=? and origem_ref=?', (ORIGEM, 'lead:%s' % r['id'])).fetchone():
            continue
        if c.execute("select 1 from tarefas where conversa_id=? and status='aberta'", (r['id'],)).fetchone():
            fora.append((r, 'ja tem tarefa aberta'))
            continue
        out.append(r)
    out.sort(key=lambda r: str(r['entrou']))
    return out, fora


def _contexto(c, cid):
    falas = [x[0] for x in c.execute("select coalesce(conteudo,'') from wa_mensagens where conversa_id=? "
                                     "and origem='contato' and length(conteudo)>1 order by id", (cid,))]
    falas = re.sub(r'\s+', ' ', ' | '.join(falas)).strip()
    if len(falas) > 420:
        falas = '...' + falas[-420:]
    termo = None
    try:
        termo = c.execute('select temperatura, resumo from lead_termometro where conversa_id=?', (cid,)).fetchone()
    except Exception:
        pass
    return falas, termo


def texto_tarefa(c, r, quem):
    falas, termo = _contexto(c, r['id'])
    entrou = C.br(r['entrou'])
    espera = (C.datetime.now(C.BR).date() - entrou.date()).days if entrou else 0
    L = ['LEAD QUALIFICADO AGUARDANDO AGENDAMENTO', '',
         '%s | %s' % (r['nome'] or 'sem nome', C.digitos(r['fone'])),
         'Quadro: %s > %s' % (C.nome_quadro(r['pipeline_id']), r['etapa']),
         'Esperando há %d dia(s)%s.' % (espera, (', desde ' + entrou.strftime('%d/%m')) if entrou else ''), '']
    if termo and (termo['resumo'] or '').strip():
        L += ['Resumo da triagem (%s): %s' % (termo['temperatura'] or 'sem temperatura', termo['resumo'].strip()[:400]), '']
    L += ['O que a pessoa já contou no WhatsApp:', falas or '(sem texto; ver a conversa no card)', '',
          'Próximo passo (POP comercial): retomar a conversa a partir do que ela já contou, sem repetir as '
          'perguntas da triagem, enviar a agenda e marcar o atendimento inicial gratuito pelo botão '
          '"Marcar consulta" do chat. Sem interesse ou sem resposta: mover para a coluna de perda e registrar '
          'o motivo em nota.', '',
          'Responsável: %s. Depois do contato, atualize o card e conclua a tarefa.' % quem]
    return '\n'.join(L)


def criar(c, r, uid, nome_resp, dia, agora):
    quem = r['nome'] or C.digitos(r['fone'])
    cur = c.execute(
        'INSERT INTO tarefas (tipo, titulo, descricao, data, prazo_interno, prioridade, status, origem, origem_ref, '
        'criado_por, criado_em, atualizado_em, contato_nome, contato_telefone, conversa_id) '
        "VALUES (?,?,?,?,?,?,'aberta',?,?,?,?,?,?,?,?)",
        (TIPO, 'AGENDAR: %s (%s)' % (quem, C.nome_quadro(r['pipeline_id'])), texto_tarefa(c, r, nome_resp),
         dia.isoformat(), dia.isoformat(), PRIORIDADE, ORIGEM, 'lead:%s' % r['id'], 'Comercial (automação)',
         agora, agora, r['nome'], r['fone'], r['id']))
    c.execute('INSERT INTO tarefa_responsaveis (tarefa_id, usuario_id, nome, importante, urgente) VALUES (?,?,?,?,?)',
              (cur.lastrowid, uid, nome_resp, 1, 1 if PRIORIDADE == 'urgente' else 0))
    return cur.lastrowid


def main():
    ap = argparse.ArgumentParser(description='Leads qualificados aguardando agendamento viram tarefas por dia util.')
    ap.add_argument('--aplicar', action='store_true', help='cria as tarefas (sem isto, so simula)')
    ap.add_argument('--simular', action='store_true', help='forca simulacao (padrao)')
    ap.add_argument('--por-dia', type=int, default=POR_DIA)
    ap.add_argument('--mostrar', type=int, default=1, help='quantos textos de tarefa imprimir na simulacao')
    a = ap.parse_args()
    aplicar = a.aplicar and not a.simular

    c = C.con(escrita=aplicar)
    resp = responsaveis(c)
    itens, fora = fila(c)
    print('colunas: %s | leads sem tarefa: %d | fora: %d' % (', '.join(COLUNAS), len(itens), len(fora)))
    for r, motivo in fora:
        print('   [FORA] #%s %s: %s' % (r['id'], r['nome'][:24], motivo))
    if not itens:
        return 0
    if not resp:
        print('ninguem para receber (FILA_QUENTES_USUARIOS, VENDEDORES_EMAILS, TAREFA_RESPONSAVEL_EMAIL '
              'ou papel dona_das_tarefas): nada criado')
        return 1
    por_rodada = a.por_dia * len(resp)
    dias = dias_uteis((len(itens) + por_rodada - 1) // por_rodada)
    print('%d por dia para cada pessoa (%s), em %d dia(s) util(eis): %s'
          % (a.por_dia, ', '.join(n for _, n in resp), len(dias), ', '.join(d.strftime('%d/%m') for d in dias)))

    plano = {}
    for i, r in enumerate(itens):
        dia = dias[i // por_rodada]
        plano.setdefault((dia, resp[i % len(resp)]), []).append(r)
    agora = C.utc_agora()
    mostrados = 0
    for (dia, (uid, nome)), lote in sorted(plano.items(), key=lambda x: (x[0][0], x[0][1][0])):
        print('%s | %-28s %2d contato(s) (mais antigo: %s)' % (dia.strftime('%d/%m'), nome[:28], len(lote),
                                                              str(lote[0]['entrou'])[:10]))
        for r in lote:
            if aplicar:
                criar(c, r, uid, nome, dia, agora)
            elif mostrados < a.mostrar:
                mostrados += 1
                print('\n--- tarefa (exemplo) ---\n%s\n------------------------\n' % texto_tarefa(c, r, nome))
    if aplicar:
        c.commit()
        print('\ntarefas criadas: %d' % len(itens))
    else:
        print('\n[simulacao] nada gravado (use --aplicar)')
    c.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
