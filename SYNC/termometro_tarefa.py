# -*- coding: utf-8 -*-
"""TERMOMETRO DE LEADS COMO TAREFA no Sistema Santos & Soares (pedido da Advogada em 02/10/2026).

O relatorio das 14h (relatorio_leads_aferido.py, que continua intacto e e quem le a trilha de cada lead
e reparte os leads entre as vendedoras) deixa de ir inteiro pelo WhatsApp. Agora:
  1. abre no modulo Tarefas do Sistema Santos & Soares UMA tarefa por vendedora (usuarios(): VENDEDORES do .env, ou
     a titular do equipe.json quando nao ha vendedor), com os leads
     dela e os blocos comuns (em andamento, esfriou, mudar de coluna, resumo). O aviso de tarefa nova
     aparece na tela delas (bloco_aviso_tarefas.js);
  2. manda pelo WhatsApp so um aviso curto, para a Advogada e as duas, de que o termometro foi disparado.

Regras: so ACRESCENTA tarefa (uma por vendedora por dia; rodar de novo nao duplica), nao altera nem
cancela tarefa, nao move card. WhatsApp no teto de 3 mensagens por minuto (20s entre envios).

Uso:  python3 termometro_tarefa.py                      (simulacao: mostra as tarefas e o aviso)
      python3 termometro_tarefa.py --de-arquivo T.txt    (ensaio com um relatorio salvo, sem a IA)
      python3 termometro_tarefa.py --enviar              (abre as tarefas e manda o aviso)
"""
import os
import re
import sqlite3
import sys
import time
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    import relatorio_leads_aferido as RA  # noqa: E402
except Exception as _e:                   # import protegido: sem o aferido, so o --de-arquivo funciona
    RA = None
    print('AVISO: SYNC/relatorio_leads_aferido.py ausente ou com erro de import (%s): sem relatorio do dia; '
          'so o ensaio --de-arquivo funciona.' % _e)

DB = os.getenv('SISTEMA_DB') or os.getenv('ESC_DB') or '/opt/escritorio/SISTEMA/backend/sistema_esc.db'
ORIGEM = 'termometro-leads'
TIPO = 'ENTRAR EM CONTATO COM O LEAD'
# Override manual opcional: {'Nome': (id_usuario, 'Nome no sistema')}. Vazio = vem da equipe (usuarios()).
USUARIOS = {}
INTERVALO = 20                         # segundos entre mensagens (teto de 3 por minuto)
# Marcadores de secao: os MESMOS do relatorio_leads_aferido (fonte); copia so para o caso de ele faltar.
M_VEND = getattr(RA, 'M_VEND', '[VENDEDOR]')
MARCADORES_COMUNS = getattr(RA, 'MARCADORES_COMUNS', ('[ANDAMENTO]', '[ESFRIOU]', '[MOVER]', '[RESUMO]'))
ROTULO_SEM_VENDEDOR = getattr(RA, 'ROTULO_SEM_VENDEDOR', 'Equipe')


def _equipe_json():
    for base in (os.path.join(os.path.dirname(HERE), 'SISTEMA', 'backend'), '/opt/escritorio/SISTEMA/backend'):
        arq = os.path.join(base, 'app', 'juridico', 'equipe.json')
        if os.path.exists(arq):
            import json
            with open(arq, encoding='utf-8') as fh:
                d = json.load(fh)
            for chave, p in (d.get('pessoas') or {}).items():
                env = os.getenv('ESC_USUARIO_%s_ID' % chave.upper())
                if env and env.isdigit():
                    p['id'] = int(env)
            return d
    return {'pessoas': {}, 'papeis': {}}


def _dona_das_tarefas():
    d = _equipe_json()
    pap = d.get('papeis') or {}
    p = (d.get('pessoas') or {}).get(pap.get('dona_das_tarefas') or pap.get('titular') or 'titular') or {}
    return p.get('id'), p.get('nome') or ''


def usuarios():
    """{rotulo do relatorio: (id_usuario, nome no sistema)}, pela MESMA regra de dono do relatorio_leads_aferido:
    um por vendedor de VENDEDORES (ou VENDEDORES_EMAILS) do .env, na ordem do rodizio; sem vendedor, uma tarefa
    so ('Equipe') para a dona das tarefas do equipe.json (titular). O id do vendedor vem de VENDEDORES_EMAILS
    (email:id:nome) ou do usuario com o mesmo e-mail no banco; sem id, a tarefa cai na dona das tarefas."""
    if USUARIOS:
        return dict(USUARIOS)
    dona = _dona_das_tarefas()
    vend = getattr(getattr(RA, 'ROTA', None), 'VENDEDORAS', None) or {}
    if not vend:
        return {ROTULO_SEM_VENDEDOR: dona} if dona[0] else {}
    ids = {}
    for item in (os.getenv('VENDEDORES_EMAILS') or '').split(','):
        p = [x.strip() for x in item.split(':')]
        if len(p) >= 2 and '@' in p[0] and p[1].isdigit():
            ids[p[0].lower()] = int(p[1])
    try:
        con = sqlite3.connect('file:%s?mode=ro' % DB, uri=True, timeout=20)
        for uid, email in con.execute("select id, lower(coalesce(email,'')) from usuarios"):
            if email:
                ids.setdefault(email, uid)
        con.close()
    except Exception as e:
        print('(usuarios: banco indisponivel, %s)' % str(e)[:80])
    out = {}
    for nome, v in vend.items():
        uid = ids.get((v.get('email') or '').lower())
        if uid:
            out[nome] = (uid, nome)
        else:
            print('AVISO: vendedor %s sem usuario no sistema (e-mail %s): tarefa dele vai para %s'
                  % (nome, v.get('email') or '-', dona[1] or 'ninguem'))
            if dona[0]:
                out[nome] = (dona[0], dona[1])
    return out


def _limpo(t):
    """Tira a formatacao do WhatsApp (*negrito*, _italico_), que no sistema apareceria crua."""
    t = re.sub(r'\*([^*\n]+)\*', r'\1', t)
    return re.sub(r'(^|\s)_([^_\n]+)_(?=\s|$)', r'\1\2', t, flags=re.M)


def secoes(txt, us=None):
    """Separa o relatorio em: cabecalho, uma secao por vendedora e os blocos comuns (marcadores de texto
    do relatorio_leads_aferido: M_VEND e MARCADORES_COMUNS)."""
    cab, vend, comuns, atual, chave = [], {}, [], None, None
    for linha in txt.splitlines():
        m = re.match(r'%s \*?(.+?)\*? \((\d+)\)\s*$' % re.escape(M_VEND), linha)
        if m:
            chave = next((v for v in (us or USUARIOS) if v.upper() == m.group(1).upper()), m.group(1).title())
            vend[chave] = {'n': int(m.group(2)), 'linhas': [linha]}
            atual = vend[chave]['linhas']
            continue
        if linha.startswith(tuple(MARCADORES_COMUNS)):
            atual = comuns
        if atual is None:
            cab.append(linha)
        else:
            atual.append(linha)
    return cab, vend, comuns


def montar_tarefas(txt):
    hoje = date.today()
    us = usuarios()
    if not us:
        print('AVISO: nenhum responsavel (VENDEDORES no .env nem titular no equipe.json): nenhuma tarefa montada')
    cab, vend, comuns = secoes(txt, us)
    tarefas = []
    for nome, (uid, nome_sis) in us.items():
        sec = vend.get(nome)
        n = sec['n'] if sec else 0
        corpo = cab + (sec['linhas'] if sec else [f'{M_VEND} {nome.upper()} (0)', 'Nenhum lead novo para você hoje.', '']) \
            + comuns + ['', 'Esta tarefa nasce todo dia às 14h com o termômetro de leads. Ligue nesta ordem, '
                            'atualize o card no CRM depois de cada ligação e conclua a tarefa quando terminar.']
        tarefas.append({'vend': nome, 'uid': uid, 'nome_sis': nome_sis, 'n': n,
                        'titulo': f'TERMÔMETRO DE LEADS {hoje:%d/%m} · {nome.upper()}: {n} lead(s) para trabalhar',
                        'texto': _limpo('\n'.join(corpo)).strip(),
                        'ref': f'termometro:{hoje.isoformat()}:{nome}'})
    return tarefas


def aviso(tarefas):
    partes = ' · '.join(f"{t['vend']}: {t['n']} lead(s)" for t in tarefas)
    return (f'O termômetro de leads de hoje já foi disparado. As tarefas estão no Sistema Santos & Soares, aba Tarefas '
            f'({partes}).')


def gravar(tarefas):
    con = sqlite3.connect(DB, timeout=20)
    con.execute('pragma busy_timeout=8000')
    hoje, abertas = date.today().isoformat(), []
    for t in tarefas:
        if con.execute('select id from tarefas where origem=? and origem_ref=?', (ORIGEM, t['ref'])).fetchone():
            print(f"tarefa de hoje de {t['vend']} ja existe; nada a fazer")
            continue
        agora = time.time()
        cur = con.execute(
            'INSERT INTO tarefas (tipo, titulo, descricao, data, prazo_interno, prioridade, status, '
            'origem, origem_ref, criado_por, criado_em, atualizado_em) '
            "VALUES (?,?,?,?,?,'normal','aberta',?,?,?,?,?)",
            (TIPO, t['titulo'], t['texto'], hoje, hoje, ORIGEM, t['ref'], 'Comercial (automação)', agora, agora))
        con.execute('INSERT INTO tarefa_responsaveis (tarefa_id, usuario_id, nome, importante, urgente) '
                    'VALUES (?,?,?,0,0)', (cur.lastrowid, t['uid'], t['nome_sis']))
        abertas.append((cur.lastrowid, t['vend']))
    con.commit()
    con.close()
    return abertas


if __name__ == '__main__':
    if '--de-arquivo' in sys.argv:
        txt = open(sys.argv[sys.argv.index('--de-arquivo') + 1], encoding='utf-8').read()
    else:
        if RA is None:
            print('AVISO: sem relatorio_leads_aferido.py nada a fazer (use --de-arquivo para ensaiar).')
            sys.exit(1)
        txt = RA.texto(RA.montar())
    tarefas = montar_tarefas(txt)
    for t in tarefas:
        print('=' * 70)
        print(t['titulo'])
        print('-' * 70)
        print(t['texto'])
    msg = aviso(tarefas)
    print('=' * 70)
    print('AVISO NO WHATSAPP (equipe):', msg)
    if '--enviar' in sys.argv and '--de-arquivo' not in sys.argv and RA is not None:
        for tid, vend in gravar(tarefas):
            print(f'tarefa #{tid} aberta para {vend}')
        for i, destino in enumerate(RA.DESTINOS):
            if i:
                time.sleep(INTERVALO)
            print('aviso %s: %s' % (destino, 'OK' if RA.zapi(destino, msg) else 'FALHOU'))
    else:
        print('\n(simulacao: nada gravado nem enviado)')
