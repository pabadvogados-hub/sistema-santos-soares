# -*- coding: utf-8 -*-
"""MENSAGEM DE ULTIMO CONTATO: encerramento cordial de quem fechou e nao deu mais sinal.

Para o card da Contratacao que esta em "Ligação: lembrete de documentos" (o cliente disse que ia
contratar, nao mandou os documentos e nao respondeu aos lembretes nem a ligacao). Quem decide mandar e
a equipe, card por card: este script NAO escolhe sozinho e nao roda em cron.

A mensagem informa, com respeito, que o atendimento sera encerrado por falta de retorno, lembra de
forma neutra que medidas judiciais tem prazo legal e deixa claro que basta responder para retomar.
Nao pede documento, nao fala de valor, nao cobra pagamento e nao promete resultado.

Depois do envio, o card fica marcado no estado do contratacao_watcher.py (SYNC/contratacao_state.json,
campos `ultimo_contato_em` e `msg_no_ultimo_contato`). A `fase_perda` do watcher le essa marca: sem
resposta ate o dia seguinte, o card vai para Contratação > Perdido; QUALQUER mensagem nova do cliente
cancela a perda.

Uso:
  ultimo_contato.py --cards 481,1005              simula (padrao): mostra o texto de cada um
  ultimo_contato.py --cards 481,1005 --executar   envia e marca (aceita tambem --enviar)
  --forcar   manda tambem para card fora de "Ligação: lembrete de documentos" (sem perda automatica)
"""
import argparse
import json
import os
import sys

import leads_followup_comum as C

C.utf8_stdout()

ESTADO = os.path.join(C.HERE, 'contratacao_state.json')       # o mesmo arquivo do contratacao_watcher.py
ETAPA_LIGAR = 'Ligação: lembrete de documentos'                  # funis.py > COLUNAS[CONTRATACAO]
assert ETAPA_LIGAR in C.FUNIS.COLUNAS[C.FUNIS.CONTRATACAO], 'coluna de lembrete renomeada em funis.py'


def texto(nome):
    esc = C.escritorio()
    ola = 'Olá, %s.' % nome if nome else 'Olá.'
    return (
        '%s Aqui é da equipe %s.\n\n'
        'Como não recebemos os documentos nem um retorno seu nos últimos dias, estamos encerrando hoje o '
        'seu atendimento.\n\n'
        'Entendemos que você pode ter decidido não seguir neste momento, e respeitamos a sua decisão.\n\n'
        'Registramos apenas que as medidas judiciais têm prazos definidos em lei, que continuam correndo '
        'independentemente do atendimento.\n\n'
        'Se quiser retomar, basta responder a esta mensagem.' % (ola, ('do ' + esc) if esc else 'do escritório'))


def _estado():
    try:
        with open(ESTADO, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {'conversas': {}}


def _salvar(e):
    tmp = ESTADO + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(e, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ESTADO)


def _ultima_msg_do_contato(c, cid):
    """Id da ultima mensagem do CLIENTE (o marco que a fase_perda compara depois)."""
    r = c.execute("select coalesce(max(id),0) from wa_mensagens where conversa_id=? and origem='contato'",
                  (cid,)).fetchone()
    return int(r[0] if r else 0)


def rodar(cids, executar, forcar=False):
    est = _estado()
    c = C.con()
    hoje = C.datetime.now(C.BR).date().isoformat()
    marcados = 0
    for cid in cids:
        v = c.execute('select contato_nome, contato_telefone, pipeline_id, etapa from wa_conversas where id=?',
                      (cid,)).fetchone()
        print('=' * 62)
        if not v:
            print('#%s: card nao encontrado no CRM.' % cid)
            continue
        nome = C.primeiro_nome(v['contato_nome'])
        ultima = _ultima_msg_do_contato(c, cid)
        reg = est.setdefault('conversas', {}).get(str(cid))
        print('#%s %s | %s | %s > %s | ultima msg do cliente: %s'
              % (cid, nome or '(sem nome)', v['contato_telefone'], C.nome_quadro(v['pipeline_id']), v['etapa'], ultima))
        avisos = []
        fora_da_coluna = v['pipeline_id'] != C.FUNIS.CONTRATACAO or v['etapa'] != ETAPA_LIGAR
        if fora_da_coluna:
            avisos.append('o card nao esta em %s > %s: a fase_perda do watcher NAO vai olhar este card'
                          % (C.nome_quadro(C.FUNIS.CONTRATACAO), ETAPA_LIGAR))
        if reg is None:
            avisos.append('card fora do estado do contratacao_watcher: a mensagem sai, mas nada e marcado')
        if reg and reg.get('ultimo_contato_em'):
            avisos.append('ja recebeu a mensagem de ultimo contato em %s' % reg['ultimo_contato_em'])
        for x in avisos:
            print('  ATENCAO: ' + x)
        msg = texto(nome)
        print(msg)
        if not executar:
            print('>> (simulacao: nada enviado)')
            continue
        if reg and reg.get('ultimo_contato_em'):
            print('>> pulado: ja enviado antes')
            continue
        if fora_da_coluna and not forcar:
            print('>> pulado: card fora da coluna de lembrete (use --forcar para mandar assim mesmo)')
            continue
        ok, info = C.enviar_whatsapp(v['contato_telefone'], msg, True)
        if ok and reg is not None:
            reg['ultimo_contato_em'] = hoje
            reg['msg_no_ultimo_contato'] = ultima
            marcados += 1
            print('>> enviado e marcado. Sem resposta ate amanha = perda (contratacao_watcher).')
        elif ok:
            print('>> enviado (sem marca: card fora do estado do watcher).')
        else:
            print('>> FALHOU o envio: %s. Nada marcado.' % info)
    c.close()
    if executar and marcados:
        _salvar(est)


def main():
    ap = argparse.ArgumentParser(description='Mensagem de ultimo contato para cards escolhidos pela equipe.')
    ap.add_argument('--cards', required=True, help='ids das conversas, separados por virgula')
    ap.add_argument('--executar', '--enviar', dest='executar', action='store_true', help='envia de verdade')
    ap.add_argument('--simular', action='store_true', help='forca simulacao (padrao)')
    ap.add_argument('--forcar', action='store_true', help='manda mesmo com o card fora da coluna de lembrete')
    a = ap.parse_args()
    cids = [int(x) for x in a.cards.replace(' ', '').split(',') if x.isdigit()]
    if not cids:
        ap.error('informe ao menos um id em --cards')
    rodar(cids, a.executar and not a.simular, a.forcar)


if __name__ == '__main__':
    main()
