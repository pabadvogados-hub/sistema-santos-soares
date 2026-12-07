# -*- coding: utf-8 -*-
"""O Fiscal dos Fluxos entrega o relatorio do dia para a dona das tarefas, as 11h.

O fiscal (SISTEMA/backend/app/fiscal.py) varre a operacao e aponta o que vai dar problema: card
duplicado, cliente fechado sem nome, produto divergente, card parado esperando documento, tarefa
esquecida e rotina (cron) que parou de escrever no log.

COMO ENTREGA
Como TAREFA no sistema, que e o jeito da casa para relatorio interno. NAO manda WhatsApp: isto
roda sozinho e mensagem para gente so sai com aval previo.

O QUE ELE NAO FAZ
Nao conserta nada e nao fala com cliente nenhum. Aponta, com a providencia escrita ao lado, e quem
resolve e gente.

Responsavel: o papel FISCAL_PAPEL (padrao 'dona_das_tarefas') de juridico/equipe.json.
Rotinas vigiadas pelo log: FISCAL_LOGS="nome=caminho[=minutos],..." (vazio = nao vigia nenhuma;
os caminhos padrao do app/fiscal.py sao de outra instalacao e dariam alarme falso).

    python SYNC/fiscal_diario.py              # so mostra
    python SYNC/fiscal_diario.py --entregar   # cria a tarefa (so em dia util; --forcar ignora)
"""
import argparse
import io
import os
import sqlite3
import sys
import time
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
BACKEND = os.path.join(RAIZ, 'SISTEMA', 'backend')
for _p in (BACKEND, os.path.join(RAIZ, 'INTEGRACOES')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

if hasattr(sys.stdout, 'buffer') and (getattr(sys.stdout, 'encoding', '') or '').lower().replace('-', '') != 'utf8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

try:
    from dotenv import load_dotenv
    load_dotenv(os.getenv('ESC_CONFIG_ENV', os.path.join(RAIZ, 'config', '.env')))
except Exception:
    pass

from app import fiscal  # noqa: E402

DB = os.getenv('SISTEMA_DB') or os.getenv('ESC_DB') or os.path.join(BACKEND, 'sistema_esc.db')
PAPEL = os.getenv('FISCAL_PAPEL') or 'dona_das_tarefas'


def dia_util(d):
    try:
        from app.controladoria_motor.feriados import dia_util_interno
        return dia_util_interno(d)
    except Exception:
        return d.weekday() < 5


def logs_vigiados():
    """{nome: (caminho, minutos)} de FISCAL_LOGS="nome=caminho[=minutos],...". Minutos padrao: 90.
    Rotina que roda 1x/dia precisa de minutos >= 1500, senao vira alarme falso todo dia."""
    out = {}
    for item in (os.getenv('FISCAL_LOGS') or '').split(','):
        partes = [p.strip() for p in item.split('=')]
        if len(partes) >= 2 and partes[0] and partes[1]:
            minutos = int(partes[2]) if len(partes) > 2 and partes[2].isdigit() else 90
            out[partes[0]] = (partes[1], minutos)
    return out


def responsavel():
    try:
        from app.juridico import equipe
        p = equipe.pessoa_do_papel(PAPEL) or equipe.pessoa_do_papel('dona_das_tarefas')
        return p.get('id'), p.get('nome') or ''
    except Exception:
        return None, ''


def rodar(con):
    saida = fiscal.rodar(con, incluir_esteiras=False)
    logs = logs_vigiados()
    if logs:
        try:
            extra = []
            for nome, (caminho, minutos) in logs.items():
                extra.extend(fiscal.esteira_parada(logs={nome: caminho}, minutos=minutos, so_quando_age=set()))
            saida['achados'].extend(extra)
            ordem = {fiscal.ALTA: 0, fiscal.MEDIA: 1, fiscal.BAIXA: 2}
            saida['achados'].sort(key=lambda a: (ordem.get(a['gravidade'], 9), a['tipo']))
            saida['resumo'] = fiscal.resumo(saida['achados'])
        except Exception as e:
            saida['erros'].append({'verificacao': 'esteira parada', 'erro': str(e)[:120]})
    return saida


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--entregar', action='store_true')
    ap.add_argument('--forcar', action='store_true', help='entrega mesmo fora de dia util')
    a = ap.parse_args(argv)
    hoje = datetime.now().strftime('%Y-%m-%d')
    ref = 'fiscal-diario:%s' % hoje

    # varre todo dia, entrega so em dia util: nada disso se resolve com o escritorio fechado
    if a.entregar and not a.forcar and not dia_util(date.today()):
        print('%s nao e dia util: o fiscal nao entrega relatorio hoje.' % hoje)
        return

    con = sqlite3.connect(DB if a.entregar else 'file:%s?mode=ro' % DB, uri=not a.entregar, timeout=60)
    con.execute('pragma busy_timeout=60000')
    con.row_factory = sqlite3.Row

    saida = rodar(con)
    texto = fiscal.em_texto(saida, limite_por_tipo=10)
    print(texto)
    if saida.get('erros'):
        print('\nverificacoes que falharam: %s' % '; '.join('%s (%s)' % (e['verificacao'], e['erro'])
                                                          for e in saida['erros']))

    if not a.entregar:
        print('\n(sem --entregar nao crio a tarefa)')
        con.close()
        return

    # idempotente: uma tarefa por dia, mesmo que o cron dispare duas vezes
    if con.execute('select id from tarefas where origem=? and origem_ref=? limit 1',
                   ('fiscal', ref)).fetchone():
        print('\n(a tarefa de hoje ja existe; nao crio outra)')
        con.close()
        return

    r = saida['resumo']
    altas = [x for x in saida['achados'] if x['gravidade'] == fiscal.ALTA]
    titulo = ('FISCAL DOS FLUXOS: %d ponto(s), %d pedem ação hoje' % (r['total'], len(altas))) \
        if r['total'] else 'FISCAL DOS FLUXOS: nada a apontar hoje'
    corpo = [texto, '', '---',
             'Relatório automático do Fiscal dos Fluxos, todo dia útil às 11h.',
             'Ele não conserta nada e não fala com cliente: aponta, e quem resolve é a equipe.']
    agora = time.time()
    cur = con.execute(
        "insert into tarefas (tipo, titulo, descricao, status, origem, origem_ref, prioridade, "
        "data, criado_por, criado_em, atualizado_em) "
        "values ('ACOMPANHAMENTO', ?, ?, 'aberta', 'fiscal', ?, ?, ?, 'Fiscal dos Fluxos (automação)', ?, ?)",
        (titulo[:200], '\n'.join(corpo), ref, 'alta' if altas else 'normal', hoje, agora, agora))
    tid = cur.lastrowid
    uid, nome = responsavel()
    if uid:
        con.execute('insert into tarefa_responsaveis (tarefa_id, usuario_id, nome, importante, urgente) '
                    'values (?,?,?,1,?)', (tid, uid, nome, 1 if altas else 0))
    con.commit()
    con.close()
    print('\ntarefa #%s criada para %s (%d pontos, %d de gravidade alta)'
          % (tid, nome or 'NINGUEM (papel %s sem pessoa)' % PAPEL, r['total'], len(altas)))


if __name__ == '__main__':
    main()
