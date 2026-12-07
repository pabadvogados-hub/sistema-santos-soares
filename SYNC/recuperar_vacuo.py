# -*- coding: utf-8 -*-
"""RETOMAR LEADS QUE FICARAM SEM RESPOSTA porque o atendimento automatico parou.

Para usar depois de uma queda (credito da IA zerado, WhatsApp desconectado, servidor fora do ar):
quem escreveu para o escritorio no periodo e nunca recebeu resposta nenhuma, nem da IA nem da equipe,
recebe UMA mensagem institucional pedindo desculpa pela demora e retomando a triagem. A IA da conversa
e religada para continuar o atendimento quando a pessoa responder.

Fica de fora:
  * quem ja recebeu qualquer resposta da IA ou de alguem da equipe (a saudacao automatica do WhatsApp
    Business nao conta como resposta: o inicio dela vem de SAUDACAO_WHATSAPP_BUSINESS);
  * quem ja e cliente (telefone em jur_clientes);
  * card em coluna encerrada (Ganho, Perdido, Desqualificado, Documentos, Contrato);
  * quem ja foi retomado por este robo (marca na nota do card; rodar de novo nao repete).

A mensagem nao fala de valor, nao promete resultado e nao cobra nada.

Uso (rodar a mao, nao e rotina de cron):
  recuperar_vacuo.py --desde 2026-12-01                       simula (padrao): mostra quem receberia
  recuperar_vacuo.py --desde 2026-12-01 --ate 2026-12-02      periodo fechado (datas de Brasilia)
  recuperar_vacuo.py --desde 2026-12-01 --enviar              envia de verdade (janela 8h-20h)
  --limite N       no maximo N envios nesta rodada (padrao VACUO_LIMITE ou 40)
  --sem-religar    nao religa a IA na conversa
"""
import argparse
import sys
import time
from datetime import datetime, timedelta

import leads_followup_comum as C

C.utf8_stdout()

MARCA = '[RETOMADA APOS QUEDA DO ATENDIMENTO]'
INTERVALO = C.env_int('VACUO_INTERVALO_SEG', 20)      # segundos entre um envio e outro (anti-bloqueio)
LIMITE = C.env_int('VACUO_LIMITE', 40)
JANELA = C.janela_env('VACUO_JANELA', (8, 20))
SAUDACAO = C.sem_acento(C.env('SAUDACAO_WHATSAPP_BUSINESS'))[:25]


def texto_retomada(nome):
    esc = C.escritorio()
    ia = C.env('ATENDIMENTO_IA_NOME')
    ola = 'Olá, %s.' % nome if nome else 'Olá.'
    quem = ('Aqui é %s, do atendimento %s.' % (ia, 'do ' + esc if esc else 'do escritório')) if ia else \
        ('Aqui é do atendimento %s.' % ('do ' + esc if esc else 'do escritório'))
    return (
        '%s %s\n\n'
        'Pedimos desculpas pela demora em responder a sua mensagem. Tivemos uma instabilidade no nosso '
        'atendimento e retomamos agora.\n\n'
        'Para darmos sequência, por gentileza, conte em poucas palavras qual é o assunto (por exemplo: família, '
        'inventário, imóvel, consumidor, trabalho ou aposentadoria) e o que aconteceu. Com isso já direcionamos '
        'você para a área correta.' % (ola, quem))


def _ts_utc(data_br, fim=False):
    """Data de Brasilia (AAAA-MM-DD) -> limite em UTC no formato do banco."""
    d = datetime.strptime(data_br, '%Y-%m-%d') + (timedelta(days=1) if fim else timedelta())
    return (d + timedelta(hours=3)).isoformat(sep=' ', timespec='seconds')


def alvos(c, desde, ate):
    q = ("select v.id, coalesce(v.contato_nome,'') nome, coalesce(v.contato_telefone,'') fone, "
         "       v.pipeline_id, coalesce(v.etapa,'') etapa, replace(v.criado_em,'T',' ') criado "
         "  from wa_conversas v "
         " where v.pipeline_id in (%s) and coalesce(v.contato_telefone,'') <> '' "
         "   and coalesce(v.etapa,'') not in (%s) "
         "   and exists (select 1 from wa_mensagens m where m.conversa_id=v.id and m.origem='contato' "
         "                 and replace(m.criado_em,'T',' ') >= ? and replace(m.criado_em,'T',' ') < ?) "
         "   and not exists (select 1 from wa_mensagens m where m.conversa_id=v.id and m.origem='ia') "
         "   and not exists (select 1 from wa_mensagens m where m.conversa_id=v.id and m.conteudo like ?) "
         " order by v.id" % (','.join('?' * len(C.QUADROS_LEAD)), ','.join('?' * len(C.COLUNAS_FECHADAS))))
    rows = c.execute(q, tuple(C.QUADROS_LEAD) + tuple(C.COLUNAS_FECHADAS) + (desde, ate, '%' + MARCA + '%'))
    clientes = C.tels_de_clientes(c)
    out, fora = [], []
    for r in rows.fetchall():
        humanas = [C.sem_acento(x[0]) for x in c.execute(
            "select coalesce(conteudo,'') from wa_mensagens where conversa_id=? and origem='atendente'", (r['id'],))]
        humanas = [h for h in humanas if not (SAUDACAO and h.startswith(SAUDACAO))]
        if humanas:
            continue                          # alguem da equipe ja falou: o robo nao atropela
        if C.tel8(r['fone']) in clientes:
            fora.append((r, 'ja e cliente'))
            continue
        out.append(r)
    return out, fora


def main():
    ap = argparse.ArgumentParser(description='Retoma leads que ficaram sem resposta numa queda do atendimento.')
    ap.add_argument('--desde', required=True, help='AAAA-MM-DD (Brasilia), inicio da queda')
    ap.add_argument('--ate', help='AAAA-MM-DD (Brasilia), ultimo dia da queda; padrao hoje')
    ap.add_argument('--enviar', action='store_true', help='envia de verdade (sem isto, so simula)')
    ap.add_argument('--simular', action='store_true', help='forca simulacao (padrao)')
    ap.add_argument('--limite', type=int, default=LIMITE)
    ap.add_argument('--sem-religar', action='store_true')
    a = ap.parse_args()
    enviar = a.enviar and not a.simular

    ate = a.ate or datetime.now(C.BR).strftime('%Y-%m-%d')
    c = C.con(escrita=enviar)
    fila, fora = alvos(c, _ts_utc(a.desde), _ts_utc(ate, fim=True))
    print('leads sem resposta entre %s e %s: %d (fora: %d)' % (a.desde, ate, len(fila), len(fora)))
    for r, motivo in fora:
        print('   [FORA] #%s %s: %s' % (r['id'], r['nome'][:24], motivo))
    if not fila:
        return
    if enviar and not C.dentro_da_janela(JANELA):
        print('fora da janela %dh-%dh: nada enviado' % JANELA)
        return

    ok_n = falhas = 0
    for i, r in enumerate(fila[:a.limite], 1):
        texto = texto_retomada(C.primeiro_nome(r['nome']))
        print('   %3d  #%-6s %-24s %-28s %s' % (i, r['id'], (r['nome'] or 'sem nome')[:24],
                                               C.nome_quadro(r['pipeline_id'])[:28], r['etapa']))
        if not enviar:
            if i == 1:
                print('\n--- mensagem (exemplo) ---\n%s\n--------------------------\n' % texto)
            continue
        ok, info = C.enviar_whatsapp(r['fone'], texto, True)
        if ok:
            ok_n += 1
            # a mensagem enviada entra no historico sozinha (eco messages.sent no webhook, ver wa_dapi.py)
            if not a.sem_religar:
                c.execute('update wa_conversas set ia_ativa=1 where id=?', (r['id'],))
            C.nota(c, r['id'], '%s O atendimento automático ficou sem responder a partir de %s. Mensagem de '
                               'retomada enviada%s.' % (MARCA, a.desde, '' if a.sem_religar else ' e IA religada'))
        else:
            falhas += 1
            C.nota(c, r['id'], '%s tentativa de retomada não foi enviada: %s' % (MARCA, info))
        c.commit()
        print('        %s' % ('ok' if ok else 'FALHOU ' + info))
        if i < min(len(fila), a.limite):
            time.sleep(INTERVALO)
    if len(fila) > a.limite:
        print('   ... e mais %d na proxima rodada (limite %d)' % (len(fila) - a.limite, a.limite))
    print('\n%s | retomados: %d | falhas: %d' % ('ENVIADO' if enviar else 'SIMULACAO (nada enviado)', ok_n, falhas))
    c.close()


if __name__ == '__main__':
    sys.exit(main())
