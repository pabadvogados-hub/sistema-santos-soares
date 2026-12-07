# -*- coding: utf-8 -*-
"""Aviso IMEDIATO quando o backup automatico (copia do codigo para o GitHub, ou outro backup) falha.

Backup que falha em silencio so aparece no dia em que alguem precisa dele. Este script e chamado pelo
proprio script de backup, no fim de cada execucao:

    alerta_git_backup.py falha "<motivo>"   WhatsApp para a titular + tarefa urgente na tela dela
    alerta_git_backup.py aviso "<motivo>"   so o WhatsApp (ex.: a copia retirou um arquivo suspeito)
    alerta_git_backup.py ok                 se vinha falhando, avisa que voltou e conclui a tarefa
    alerta_git_backup.py --simular falha "x"   mostra o que faria, sem enviar nem gravar

Uma tarefa por sequencia de falhas (nao duplica); WhatsApp a cada falha. Exemplo de uso num script
de backup em bash:
    if git push ...; then $PY $R/SYNC/alerta_git_backup.py ok
    else $PY $R/SYNC/alerta_git_backup.py falha "git push recusado"; fi

Configuracao (docs/ENV_grupo_b.md): GIT_ALERTA_TEL (padrao: ADVOGADA_RESPONSAVEL_TEL), GIT_BACKUP_LOG
(log do backup, para anexar as ultimas linhas), GIT_ALERTA_RESPONSAVEL (papel do equipe.json que recebe
a tarefa; padrao: titular). Estado em SYNC/git_backup_alerta.state.json.
"""
import os
import sqlite3
import sys
import time

import qualidade_base as QB

SIMULAR = '--simular' in sys.argv or QB.SIMULAR_FORCADO
ESTADO = os.path.join(QB.HERE, 'git_backup_alerta.state.json')
LOG = (os.getenv('GIT_BACKUP_LOG') or '/var/log/escritorio/git-backup.log').strip()
_RESP = QB.pessoa_do_papel((os.getenv('GIT_ALERTA_RESPONSAVEL') or 'titular').strip())
RESP_UID, RESP_NOME = _RESP.get('id'), _RESP.get('nome') or 'Titular'
FONES = QB.destinos('GIT_ALERTA_TEL')
SISTEMA = 'Sistema %s' % QB.NOME_CURTO


def agora():
    return QB.agora_br()


def ler():
    return QB.ler_json(ESTADO, {})


def salvar(e):
    if not SIMULAR:
        QB.salvar_json(ESTADO, e)


def ultimas_linhas(n=5):
    try:
        with open(LOG, encoding='utf-8', errors='replace') as f:
            linhas = [x.rstrip() for x in f.readlines()[-40:] if x.strip()]
    except Exception:
        return ''
    uteis = [x for x in linhas if 'error' in x.lower() or 'rejected' in x.lower() or 'FALHA' in x
             or 'ABORTADO' in x or 'AVISO' in x]
    return '\n'.join(x[:160] for x in (uteis or linhas)[-n:])


def whatsapp(texto):
    return QB.enviar(FONES, texto, not SIMULAR, 'alerta de backup') > 0


def abrir_tarefa(titulo, texto, ref):
    if SIMULAR:
        print('[simulacao] TAREFA URGENTE para %s (usuario %s): %s' % (RESP_NOME, RESP_UID, titulo))
        return 0
    con = sqlite3.connect(QB.DB, timeout=20)
    con.execute('pragma busy_timeout=8000')
    try:
        r = con.execute('select id from tarefas where origem=? and origem_ref=?', ('git-backup', ref)).fetchone()
        if r:
            return r[0]
        hoje, t = agora().date().isoformat(), time.time()
        cur = con.execute(
            "INSERT INTO tarefas (tipo, titulo, descricao, data, prazo_interno, prioridade, status, origem, "
            "origem_ref, criado_por, criado_em, atualizado_em) VALUES (?,?,?,?,?,'urgente','aberta','git-backup',?,?,?,?)",
            ('ACOMPANHAMENTO', titulo, texto, hoje, hoje, ref, 'Backup automático (automação)', t, t))
        if RESP_UID:
            con.execute('INSERT INTO tarefa_responsaveis (tarefa_id, usuario_id, nome, importante, urgente) '
                        'VALUES (?,?,?,1,1)', (cur.lastrowid, RESP_UID, RESP_NOME))
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def concluir_tarefa(tid):
    if SIMULAR or not tid:
        return
    con = sqlite3.connect(QB.DB, timeout=20)
    con.execute('pragma busy_timeout=8000')
    try:
        t = time.time()
        con.execute("UPDATE tarefas SET status='concluida', concluida_em=?, atualizado_em=? "
                    "WHERE id=? AND status='aberta'", (t, t, tid))
        con.commit()
    finally:
        con.close()


def falha(motivo):
    e = ler()
    quando = agora().strftime('%d/%m %H:%M')
    if not e.get('falhando_desde'):
        e = {'falhando_desde': quando, 'falhas': 0}
    e['falhas'] = e.get('falhas', 0) + 1
    e['ultima'] = quando
    texto_tarefa = ('O backup automático do %s falhou (%s).\n\nMotivo: %s\nFalhas seguidas: %d, desde %s.\n\n'
                    'Enquanto isso não for resolvido, o que mudou no servidor desde o último backup existe só lá. '
                    'Peça ao suporte técnico para olhar o registro %s. A tarefa se conclui sozinha quando o '
                    'backup voltar.' % (SISTEMA, quando, motivo, e['falhas'], e['falhando_desde'], LOG))
    try:
        e['tarefa'] = abrir_tarefa('URGENTE: backup automático falhando desde %s' % e['falhando_desde'],
                                   texto_tarefa, 'git-falha:%s' % e['falhando_desde'])
    except Exception as erro:
        print('tarefa falhou: %s' % str(erro)[:160])
    msg = ('*URGENTE: o backup automático do %s FALHOU*\n\nQuando: %s\nMotivo: %s\nFalhas seguidas: %d (desde %s)\n\n'
           'Enquanto não for resolvido, o que mudou no servidor desde o último backup existe só lá.'
           % (SISTEMA, quando, motivo, e['falhas'], e['falhando_desde']))
    linhas = ultimas_linhas()
    if linhas:
        msg += '\n\nÚltimas linhas do registro:\n```%s```' % linhas
    if e.get('tarefa'):
        msg += '\n\nTarefa #%s aberta no sistema.' % e['tarefa']
    e['whatsapp_ok'] = whatsapp(msg)
    salvar(e)
    print('alerta de falha: whatsapp=%s tarefa=%s%s' % (e['whatsapp_ok'], e.get('tarefa'),
                                                          ' (simulacao)' if SIMULAR else ''))


def aviso(motivo):
    whatsapp('*Backup automático: atenção*\n\n%s\n\n(%s)' % (motivo, agora().strftime('%d/%m %H:%M')))


def ok():
    e = ler()
    if not e.get('falhando_desde'):
        print('backup ok (nada vinha falhando)')
        return
    concluir_tarefa(e.get('tarefa'))
    whatsapp('*O backup automático do %s voltou a funcionar* (%s), depois de %d falha(s) desde %s.%s'
             % (SISTEMA, agora().strftime('%d/%m %H:%M'), e.get('falhas', 0), e['falhando_desde'],
                (' Tarefa #%s concluída.' % e['tarefa']) if e.get('tarefa') else ''))
    salvar({})
    print('voltou: aviso %s' % ('simulado' if SIMULAR else 'enviado'))


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--simular']
    acao = args[0] if args else ''
    motivo = args[1] if len(args) > 1 else 'motivo não informado'
    if acao == 'falha':
        falha(motivo)
    elif acao == 'aviso':
        aviso(motivo)
    elif acao == 'ok':
        ok()
    else:
        print(__doc__)
