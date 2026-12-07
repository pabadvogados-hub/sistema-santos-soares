# -*- coding: utf-8 -*-
"""VARREDURA DOS LEADS NO VACUO: o lead falou por ultimo e ninguem respondeu.

Relatorio para a equipe comercial (SDR) olhar e responder a mao. Pensado para depois de uma queda do
atendimento automatico, mas serve como conferencia diaria: nao usa IA (funciona com o credito zerado),
nao move card e nao manda nada para lead. So le o banco e, com --enviar, manda o relatorio para o
WhatsApp interno da equipe.

O que entra: cards dos quadros comerciais (Triagem WhatsApp e quadros das areas) fora das colunas
encerradas (Ganho, Perdido, Desqualificado, Documentos, Contrato), cuja ULTIMA mensagem da conversa
e do lead, enviada desde --desde. Quem ja e cliente (jur_clientes) fica de fora.

Como separa (palavra-chave nas mensagens do proprio lead, sem IA):
  URGENTE       citou prazo, audiencia, citacao, intimacao, liminar, despejo, penhora, bloqueio etc.
  NUNCA ATENDIDO  a IA e a equipe nunca responderam essa conversa
  ENGAJADO      3 mensagens ou mais do lead, sem sinal de urgencia
  DEMAIS        o resto
Dentro de cada grupo, quem espera ha mais tempo vem primeiro.

Uso:
  varredura_sem_resposta.py                      imprime (padrao: ultimas 72h)
  varredura_sem_resposta.py --desde 2026-12-01   desde a data (Brasilia)
  varredura_sem_resposta.py --enviar             manda para RELATORIO_VACUO_DESTINO (ou TEL_ALERTA_EQUIPE)
"""
import argparse
import json
import sys
from datetime import datetime, timedelta

import leads_followup_comum as C

C.utf8_stdout()

DESTINOS = [d.strip() for d in (C.env('RELATORIO_VACUO_DESTINO') or C.env('TEL_ALERTA_EQUIPE')).split(',')
            if d.strip()]
HORAS_PADRAO = C.env_int('VACUO_HORAS_PADRAO', 72)
MAX_POR_GRUPO = {'urgente': 20, 'nunca': 15, 'engajado': 10, 'demais': 8}
URGENTE = ('prazo', 'audiencia', 'citacao', 'citado', 'citada', 'intimacao', 'intimado', 'intimada',
           'oficial de justica', 'liminar', 'despejo', 'penhora', 'bloqueio', 'bloquearam', 'leilao',
           'mandado', 'urgente', 'urgencia', 'amanha cedo', 'vence', 'vencendo', 'reintegracao',
           'pensao atrasada', 'prisao', 'faleceu', 'obito', 'acidente', 'internado', 'cirurgia')


def _achados(blob, chaves, n=3):
    return [k for k in chaves if k in blob][:n]


def _linha(r, extra=''):
    tel = C.digitos(r['fone']) or '(sem tel)'
    h = r['horas']
    parado = ('%.0fh' % h) if h is not None and h < 72 else ('%.0f dias' % (h / 24) if h else '?')
    nome = (r['nome'] if C.primeiro_nome(r['nome']) else '') or '(sem nome)'
    s = '- %s, %s (%s, esperando %s)' % (nome.strip()[:28], tel, r['quadro'], parado)
    return s + ('\n   %s' % extra if extra else '')


def coletar(desde_utc):
    c = C.con()
    clientes = C.tels_de_clientes(c)
    q = ("select id, coalesce(contato_nome,'') nome, coalesce(contato_telefone,'') fone, pipeline_id, "
         "       coalesce(etapa,'') etapa from wa_conversas "
         " where pipeline_id in (%s) and coalesce(etapa,'') not in (%s)"
         % (','.join('?' * len(C.QUADROS_LEAD)), ','.join('?' * len(C.COLUNAS_FECHADAS))))
    grupos = {'urgente': [], 'nunca': [], 'engajado': [], 'demais': []}
    por_quadro = {}
    for v in c.execute(q, tuple(C.QUADROS_LEAD) + tuple(C.COLUNAS_FECHADAS)).fetchall():
        ult = c.execute("select origem, replace(criado_em,'T',' ') from wa_mensagens where conversa_id=? "
                        "and origem <> 'nota' order by id desc limit 1", (v['id'],)).fetchone()
        if not ult or ult[0] != 'contato' or (ult[1] or '') < desde_utc:
            continue
        if C.tel8(v['fone']) and C.tel8(v['fone']) in clientes:
            continue
        msgs = [m[0] for m in c.execute("select coalesce(conteudo,'') from wa_mensagens where conversa_id=? "
                                        "and origem='contato' order by id", (v['id'],))]
        respostas = c.execute("select count(*) from wa_mensagens where conversa_id=? and origem in ('ia','atendente')",
                              (v['id'],)).fetchone()[0]
        blob = C.sem_acento(' \n '.join(msgs))
        item = {'id': v['id'], 'nome': v['nome'], 'fone': v['fone'], 'quadro': C.nome_quadro(v['pipeline_id']),
                'etapa': v['etapa'], 'horas': C.horas_desde(ult[1]), 'n': len(msgs), 'sinais': _achados(blob, URGENTE)}
        por_quadro[item['quadro']] = por_quadro.get(item['quadro'], 0) + 1
        if item['sinais']:
            grupos['urgente'].append(item)
        elif not respostas:
            grupos['nunca'].append(item)
        elif len(msgs) >= 3:
            grupos['engajado'].append(item)
        else:
            grupos['demais'].append(item)
    c.close()
    for g in grupos.values():
        g.sort(key=lambda x: -(x['horas'] or 0))
    return grupos, por_quadro


def montar(desde_br, grupos, por_quadro):
    total = sum(len(g) for g in grupos.values())
    L = ['*Leads sem resposta desde %s* (%d esperando)' % (desde_br.strftime('%d/%m %Hh'), total), '']
    if not total:
        L.append('Nenhum lead esperando resposta. Tudo em dia.')
        return '\n'.join(L)
    L.append('Por quadro: ' + '; '.join('%s %d' % (k, v) for k, v in sorted(por_quadro.items(), key=lambda x: -x[1])))
    L.append('')
    titulos = {'urgente': 'URGENTE: citou prazo, audiência ou medida judicial',
               'nunca': 'Nunca atendidos (IA e equipe nunca responderam)',
               'engajado': 'Engajados (3 ou mais mensagens), sem resposta',
               'demais': 'Demais'}
    for g in ('urgente', 'nunca', 'engajado', 'demais'):
        itens = grupos[g]
        if not itens:
            continue
        L.append('*%s (%d)*' % (titulos[g], len(itens)))
        for it in itens[:MAX_POR_GRUPO[g]]:
            extra = ('citou: ' + ', '.join(it['sinais'])) if it['sinais'] else ''
            L.append(_linha(it, extra))
        if len(itens) > MAX_POR_GRUPO[g]:
            L.append('   ... e mais %d' % (len(itens) - MAX_POR_GRUPO[g]))
        L.append('')
    L.append('Separação por palavra-chave, sem IA. Responder pelo chat do sistema, em cada card.')
    return '\n'.join(L)


def main():
    ap = argparse.ArgumentParser(description='Relatorio dos leads que falaram por ultimo e ficaram sem resposta.')
    ap.add_argument('--desde', help='AAAA-MM-DD (Brasilia); padrao: ultimas VACUO_HORAS_PADRAO horas (72)')
    ap.add_argument('--enviar', action='store_true', help='manda o relatorio no WhatsApp interno da equipe')
    ap.add_argument('--simular', action='store_true', help='so imprime (padrao)')
    ap.add_argument('--json', action='store_true', help='saida em JSON (para outra rotina ler)')
    a = ap.parse_args()

    if a.desde:
        desde_br = datetime.strptime(a.desde, '%Y-%m-%d').replace(tzinfo=C.BR)
    else:
        desde_br = datetime.now(C.BR) - timedelta(hours=HORAS_PADRAO)
    desde_utc = desde_br.astimezone(C.timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    grupos, por_quadro = coletar(desde_utc)
    if a.json:
        print(json.dumps({'grupos': grupos, 'por_quadro': por_quadro}, ensure_ascii=False, indent=1))
        return 0
    txt = montar(desde_br, grupos, por_quadro)
    print(txt)
    if not a.enviar or a.simular:
        print('\n[simulacao] relatorio nao enviado (use --enviar)')
        return 0
    if not DESTINOS:
        print('\nsem destino (RELATORIO_VACUO_DESTINO / TEL_ALERTA_EQUIPE vazios): nada enviado')
        return 0
    falhas = 0
    for d in DESTINOS:
        ok, info = C.enviar_whatsapp(d, txt, True)
        print('[envio -> %s] %s' % (d[-4:], 'ok' if ok else 'FALHOU ' + info))
        falhas += 0 if ok else 1
    return 1 if falhas else 0


if __name__ == '__main__':
    sys.exit(main())
