# -*- coding: utf-8 -*-
"""VIGIA DA COLUNA FANTASMA: devolve para o quadro o card que esta numa coluna que nao existe.

Card em coluna que nao existe no quadro dele desaparece do board E sai do alcance das esteiras,
porque cada fase procura os cards pelo nome da coluna (whatsapp/funis.py). Acontece quando um robo
ou um script escreve o nome de uma coluna de outro quadro, ou quando uma coluna e renomeada com
cards dentro. Este vigia tira o card do limbo: devolve para a coluna de ONDE ELE VEIO (trilha do
board, wa_board_hist), registra a volta na mesma trilha e avisa a equipe.

O que ele NAO faz: nao inventa destino. Se a coluna de origem tambem nao existe mais, usa a primeira
coluna do quadro; se o quadro nao tem coluna nenhuma, so avisa (uma vez por dia por card). Nao fala
com cliente e nao troca o card de quadro, so de coluna dentro do mesmo quadro (a trava do board vale
para troca de quadro).

USO:
  vigia_coluna_fantasma.py              mostra o que faria (simulacao)
  vigia_coluna_fantasma.py --aplicar    devolve os cards e avisa
Aviso: FANTASMA_ALERTA_TEL, ou TEL_ALERTA_EQUIPE, ou o telefone da titular (ADVOGADA_RESPONSAVEL_TEL).
"""
import argparse
import os
from datetime import datetime, timezone

import qualidade_base as QB

ESTADO = os.path.join(QB.HERE, 'vigia_coluna_fantasma_state.json')


def agora():
    return QB.agora_br().isoformat(sep=' ', timespec='seconds')


def fantasmas(con):
    return list(con.execute("""
        select v.id, v.contato_nome nome, v.pipeline_id pipe, v.etapa,
               coalesce(v.board_fixado, 0) fixado, coalesce(v.board_fixado_por, '') por,
               coalesce(p.nome, '') quadro
          from wa_conversas v
          left join wa_pipelines p on p.id = v.pipeline_id
         where v.etapa is not null and v.etapa <> ''
           and not exists (select 1 from wa_stages s
                            where s.pipeline_id = v.pipeline_id and s.nome = v.etapa)
         order by v.atualizado_em desc"""))


def existe(con, pipe, etapa):
    return bool(etapa) and bool(con.execute(
        'select 1 from wa_stages where pipeline_id=? and nome=?', (pipe, etapa)).fetchone())


def destino(con, cid, pipe):
    """De onde o card veio, pela trilha do board. Devolve (coluna, por_que)."""
    for de_pipe, de_etapa, quem, quando in con.execute(
            'select de_pipeline, de_etapa, quem, criado_em from wa_board_hist '
            'where conversa_id=? order by id desc limit 8', (cid,)):
        if de_pipe == pipe and existe(con, pipe, de_etapa):
            return de_etapa, 'veio de la em %s, movido por %s' % ((quando or '')[:16], quem or '?')
    primeira = con.execute('select nome from wa_stages where pipeline_id=? order by ordem, id limit 1',
                           (pipe,)).fetchone()
    if primeira:
        return primeira[0], 'a coluna de origem tambem nao existe mais: uso a primeira do quadro'
    return '', ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--aplicar', action='store_true')
    ap.add_argument('--simular', action='store_true', help='forca a simulacao (padrao sem --aplicar)')
    a = ap.parse_args()
    aplicar = a.aplicar and not a.simular and not QB.SIMULAR_FORCADO
    fones = QB.destinos('FANTASMA_ALERTA_TEL', 'TEL_ALERTA_EQUIPE')

    est = QB.ler_json(ESTADO, {'cards': {}})
    est.setdefault('cards', {})
    hoje = QB.agora_br().strftime('%Y-%m-%d')
    con = QB.conectar(leitura=not aplicar)
    achados = devolvidos = 0
    avisos = []

    print('=== VIGIA DA COLUNA FANTASMA | %s | %s ===' % (agora(), 'APLICANDO' if aplicar else 'SIMULANDO'))
    for cid, nome, pipe, etapa, fixado, por, quadro in fantasmas(con):
        achados += 1
        reg = est['cards'].setdefault(str(cid), {})
        print('\n#%s %s | quadro %s (%s) | coluna "%s" NAO existe' % (cid, (nome or '')[:28], pipe, quadro[:24], etapa))
        if fixado:
            print('   (board fixado por %s; devolver dentro do mesmo quadro segue livre)' % (por or 'alguem'))
        alvo, porque = destino(con, cid, pipe)
        if not alvo:
            print('   nao sei para onde devolver: o quadro nao tem coluna nenhuma')
            if reg.get('avisado_sem_destino') != hoje:
                avisos.append('Card invisível: %s (card %s) está na coluna "%s", que não existe no quadro %s, '
                              'e não há coluna para onde devolver. Conferir no CRM.'
                              % (nome or 'sem nome', cid, etapa, quadro or pipe))
                reg['avisado_sem_destino'] = hoje
            continue
        print('   devolvo para "%s" (%s)' % (alvo, porque))
        if aplicar:
            agora_utc = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
            con.execute('update wa_conversas set etapa=?, atualizado_em=? where id=?', (alvo, agora_utc, cid))
            con.execute('insert into wa_board_hist (conversa_id, de_pipeline, de_etapa, para_pipeline, para_etapa, '
                        'quem, origem, bloqueado, criado_em) values (?,?,?,?,?,?,?,0,?)',
                        (cid, pipe, etapa, pipe, alvo, 'auto:coluna-fantasma', 'script:vigia_coluna_fantasma',
                         agora_utc))
            con.commit()
            reg.update({'quando': agora(), 'de': etapa, 'para': alvo, 'quadro': pipe})
        devolvidos += 1
        # um aviso por card por dia: se algum robo empurrar de novo, a equipe precisa saber que repetiu
        if reg.get('avisado_em') != hoje:
            avisos.append('Card invisível corrigido: %s (card %s) estava na coluna "%s", que não existe no quadro '
                          '%s, e por isso nenhum fluxo o via. Devolvido para "%s".'
                          % (nome or 'sem nome', cid, etapa, quadro or pipe, alvo))
            reg['avisado_em'] = hoje

    con.close()
    for t in avisos:
        print('   AVISO: ' + t[:170])
    if avisos:
        QB.enviar(fones, '*Vigia da coluna fantasma*\n\n' + '\n\n'.join(avisos), aplicar, 'aviso coluna fantasma')
    if aplicar:
        QB.salvar_json(ESTADO, est)
    print('\n%d card(s) em coluna fantasma, %d devolvido(s). %s'
          % (achados, devolvidos, 'estado gravado.' if aplicar else '(simulacao: nada gravado nem enviado)'))


if __name__ == '__main__':
    main()
