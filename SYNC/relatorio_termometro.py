# -*- coding: utf-8 -*-
"""Relatorio diario do TERMOMETRO DE LEADS -> WhatsApp da titular (versao simples, sem IA).

Le o banco (so leitura, zero chamada de API) e monta o termometro gravado pelo
SYNC/termometro_leads.py (tabela lead_termometro), nos quadros de lead do escritorio
(Triagem + quadros das areas, ver whatsapp/funis.py):

  PRIORIDADE MAXIMA  (temperatura 'quentissimo') -> retornar ja, com resumo
  QUENTES            (temperatura 'quente')      -> lista curta
  JA COM A EQUIPE    (card ja passou da triagem: consulta, pagamento, reuniao...)
  ULTIMAS 24H        (leads novos + quem respondeu)
  TOTAIS por temperatura

Dia sem prioridade, sem quente e sem lead novo => mensagem de UMA linha.

Alternativa mais completa: relatorio_leads_aferido.py (le a trilha de cada lead com IA) +
termometro_tarefa.py (vira tarefa por vendedor). Ligar um OU outro no cron, nao os dois.

Uso:
  python SYNC/relatorio_termometro.py            # simula (imprime)
  python SYNC/relatorio_termometro.py --enviar   # manda no WhatsApp
Destino: RELATORIO_TERMOMETRO_DESTINO (padrao: ADVOGADA_RESPONSAVEL_TEL).
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone

import qualidade_base as QB

F = QB.funis()
QUADROS = QB.quadros_de_lead()
FECHADAS = QB.colunas_fechadas()
ENTRADA = QB.colunas_de_entrada()     # o que nao e entrada nem fechada = ja com a equipe
MAX_FOGO, MAX_QUENTE, MAX_EQUIPE = 12, 8, 8


def _fmt_tel(tel):
    return QB.so_digitos(tel) or '(sem tel)'


def _resp(atend):
    primeiro = (atend or '').split('@')[0].split('.')[0]
    return ' (com %s)' % primeiro.capitalize() if primeiro else ''


def _violacoes(txt):
    try:
        return ', '.join(json.loads(txt or '[]')[:4])
    except Exception:
        return ''


def montar():
    con = QB.conectar()
    if not (QB.tem_tabela(con, 'lead_termometro') and QB.tem_tabela(con, 'wa_conversas')):
        return 'Termômetro de leads: o classificador ainda não rodou (tabela ausente).', True
    marcas = ','.join('?' * len(QUADROS))
    rows = con.execute(
        'select c.contato_nome, c.contato_telefone, c.etapa, t.temperatura, t.situacao, t.violacoes, t.resumo, '
        "coalesce(replace(c.atualizado_em,'T',' '), c.criado_em), coalesce(c.atendente_email,''), c.pipeline_id "
        'from wa_conversas c join lead_termometro t on t.conversa_id = c.id '
        'where c.pipeline_id in (%s)' % marcas, QUADROS).fetchall()
    clientes = QB.sufixos_clientes(con)

    ativos, ja_clientes = [], []
    for r in rows:
        if r[2] in FECHADAS:
            continue
        nm_cli = clientes.get(QB.tel8(r[1])) if len(QB.so_digitos(r[1])) >= 8 else None
        if nm_cli and r[3] in ('quentissimo', 'quente'):
            ja_clientes.append((r[0], nm_cli))
            continue
        ativos.append(r)

    em_aberto = [r for r in ativos if r[2] in ENTRADA]
    com_equipe = [r for r in ativos if r[2] not in ENTRADA]
    fogo = sorted([r for r in em_aberto if r[3] == 'quentissimo'], key=lambda r: r[7] or '', reverse=True)
    quentes = sorted([r for r in em_aberto if r[3] == 'quente'], key=lambda r: r[7] or '', reverse=True)
    equipe = [r for r in com_equipe if r[3] == 'quentissimo'] + [r for r in com_equipe if r[3] == 'quente']
    totais = {}
    for r in rows:
        totais[r[3]] = totais.get(r[3], 0) + 1

    corte = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime('%Y-%m-%d %H:%M:%S')
    novos24 = con.execute("select count(*) from wa_conversas where pipeline_id in (%s) "
                          "and replace(criado_em,'T',' ') >= ?" % marcas, QUADROS + (corte,)).fetchone()[0]
    respostas24 = con.execute("select count(distinct m.conversa_id) from wa_mensagens m "
                              "join wa_conversas c on c.id = m.conversa_id where c.pipeline_id in (%s) "
                              "and m.origem='contato' and replace(m.criado_em,'T',' ') >= ?" % marcas,
                              QUADROS + (corte,)).fetchone()[0]
    con.close()

    hoje = QB.agora_br().strftime('%d/%m')
    linha_totais = ('prioridade máxima %d, quentes %d, mornos %d, frios %d, sem resposta %d, sem caso %d'
                    % (totais.get('quentissimo', 0), totais.get('quente', 0), totais.get('morno', 0),
                       totais.get('frio', 0), totais.get('sem_resposta', 0), totais.get('sem_caso', 0)))
    if not fogo and not quentes and not novos24:
        return 'Termômetro de leads %s: nenhum lead prioritário nem lead novo hoje. Quadros: %s.' % (
            hoje, linha_totais), True

    L = ['*TERMÔMETRO DE LEADS, %s*' % hoje, '']
    if fogo:
        L.append('*Prioridade máxima: retornar hoje (%d)*' % len(fogo))
        for nome, tel, _e, _t, _s, _v, resumo, _a, atend, pipe in fogo[:MAX_FOGO]:
            L.append('- %s, %s, %s%s' % ((nome or '(sem nome)').strip(), F.NOME.get(pipe, pipe), _fmt_tel(tel),
                                         _resp(atend)))
            if resumo:
                L.append('   %s' % resumo)
        if len(fogo) > MAX_FOGO:
            L.append('   e mais %d nos quadros' % (len(fogo) - MAX_FOGO))
        L.append('')
    if quentes:
        L.append('*Quentes (%d)*' % len(quentes))
        for nome, tel, _e, _t, _s, viol, resumo, _a, _at, pipe in quentes[:MAX_QUENTE]:
            desc = _violacoes(viol) or (resumo or '')[:60]
            L.append('- %s, %s, %s%s' % ((nome or '(sem nome)').strip(), F.NOME.get(pipe, pipe), _fmt_tel(tel),
                                         (' (%s)' % desc) if desc else ''))
        if len(quentes) > MAX_QUENTE:
            L.append('   e mais %d' % (len(quentes) - MAX_QUENTE))
        L.append('')
    if equipe:
        itens = ['%s%s em %s' % ((r[0] or '?').strip().split()[0] if (r[0] or '').strip() else '?',
                                 _resp(r[8]) or ' (sem dono)', r[2]) for r in equipe[:MAX_EQUIPE]]
        extra = '; e mais %d' % (len(equipe) - MAX_EQUIPE) if len(equipe) > MAX_EQUIPE else ''
        L.append('*Já com a equipe (%d)*, fora da lista de retorno:' % len(equipe))
        L.append('   ' + '; '.join(itens) + extra)
        L.append('')
    if ja_clientes:
        L.append('*Já é cliente, conferir o card:* ' + '; '.join(
            '%s (bate com %s)' % ((n or '?').strip(), c) for n, c in ja_clientes[:5]))
        L.append('')
    L.append('Últimas 24h: %d lead(s) novo(s), %d responderam.' % (novos24, respostas24))
    L.append('Quadros: %s.' % linha_totais)
    return '\n'.join(L), False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--enviar', action='store_true')
    ap.add_argument('--simular', action='store_true', help='forca a simulacao (padrao sem --enviar)')
    a = ap.parse_args()
    txt, _vazio = montar()
    print(txt)
    if a.enviar and not a.simular:
        fones = QB.destinos('RELATORIO_TERMOMETRO_DESTINO')
        ok = QB.enviar(fones, txt, True, 'termometro')
        sys.exit(0 if ok == len(fones) else 1)
    QB.enviar(QB.destinos('RELATORIO_TERMOMETRO_DESTINO'), txt, False, 'termometro')


if __name__ == '__main__':
    main()
