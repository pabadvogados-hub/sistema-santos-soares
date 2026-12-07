#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TRILHA O: as boas-vindas de quem acabou de ASSINAR o contrato.

Entre a assinatura e o pedido dos documentos nao chegava nada ao cliente: o kit de boas-vindas
sai antes da assinatura e a cobranca de documentos chega fria. A trilha O preenche esse vao com
duas mensagens no mesmo dia:

  O1  assim que o card entra na coluna de assinatura concluida -> boas-vindas (video opcional)
  O2  20 minutos depois                                        -> o Portal do Cliente por dentro

Decisoes herdadas (valem aqui):
  - dispara na hora que constatar, sem janela de horario comercial: e a porta de entrada, nao campanha;
  - NAO entra no teto de uma mensagem por cliente por semana da regua do portal;
  - 20 s entre mensagens; video e texto em DUAS mensagens (a legenda do video nem sempre e entregue);
  - nunca recebe: lista "nao convidar", lista "nao cobrar" e o numero do proprio escritorio.

Coluna-gatilho e quadro vem de app/whatsapp/funis.py (quadro Contratacao, coluna "Assinado").
Os videos sao opcionais: sem PORTAL_VIDEOS_URL vai so o texto. Registro em portal_regua (trilha 'O'),
a mesma tabela da regua do portal, entao ninguem recebe duas vezes.

    onboarding_trilha_o.py                 mostra quem receberia (NAO envia)
    onboarding_trilha_o.py --enviar        envia
    onboarding_trilha_o.py --desde 7       olha os ultimos 7 dias (padrao 3)
    onboarding_trilha_o.py --limite 5      corta o lote

Variaveis: ESC_DB/SISTEMA_DB; PORTAL_URL (link do portal no texto); PORTAL_VIDEOS_URL (base dos videos);
TRILHA_O_VIDEO_BOASVINDAS / TRILHA_O_VIDEO_PORTAL (nome do arquivo; padrao onboarding_boasvindas.mp4 /
onboarding_portal.mp4); TRILHA_O_ETAPA (padrao "Assinado"); WHATSAPP_ESCRITORIO; ESCRITORIO_NOME_CURTO.
"""
import argparse
import importlib.util
import os
import re
import sqlite3
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.getenv('ESC_DIR') or os.path.dirname(AQUI))
DB = os.getenv('ESC_DB') or os.getenv('SISTEMA_DB') or os.path.join(RAIZ, 'SISTEMA', 'backend', 'sistema_esc.db')

sys.path.insert(0, os.path.join(RAIZ, 'INTEGRACOES'))
try:
    from escritorio_config import valor as cfg
except Exception:                                     # pragma: no cover
    def cfg(nome, padrao=''):
        return (os.environ.get(nome) or padrao).strip()


def _funis():
    spec = importlib.util.spec_from_file_location(
        'funis_esc', os.path.join(RAIZ, 'SISTEMA', 'backend', 'app', 'whatsapp', 'funis.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


F = _funis()
PIPELINE_CONTRATACAO = F.CONTRATACAO
ETAPA_GATILHO = cfg('TRILHA_O_ETAPA') or 'Assinado'
ESPERA_O2 = 20 * 60
DIAS = 3
INTERVALO = 20
_V = cfg('PORTAL_VIDEOS_URL').rstrip('/')
VIDEO_O1 = (_V + '/' + (cfg('TRILHA_O_VIDEO_BOASVINDAS') or 'onboarding_boasvindas.mp4')) if _V else None
VIDEO_O2 = (_V + '/' + (cfg('TRILHA_O_VIDEO_PORTAL') or 'onboarding_portal.mp4')) if _V else None
LINK = cfg('PORTAL_URL')
ESCRITORIO = cfg('ESCRITORIO_NOME_CURTO') or cfg('ESCRITORIO_NOME')
CASA = re.sub(r'\D', '', cfg('WHATSAPP_ESCRITORIO'))[-11:]
GENERICOS = {'contato', 'cliente', 'empresa', 'financeiro', 'rh', 'dp', 'responsavel', 'responsável'}
DDL = """CREATE TABLE IF NOT EXISTS portal_regua (
    id INTEGER PRIMARY KEY AUTOINCREMENT, trilha TEXT, passo TEXT, cliente_id INTEGER,
    contato TEXT, celular TEXT, enviado_em REAL, ok INTEGER, info TEXT)"""


def texto_o1(nome):
    extra = ('Gravamos um vídeo curto explicando ' if VIDEO_O1 else 'Em poucas palavras, ')
    casa = f' ao {ESCRITORIO}' if ESCRITORIO else ''
    return (f'{nome}, seja bem-vindo(a){casa}. Recebemos o seu contrato assinado.\n\n'
            f'{extra}como trabalhamos daqui para frente: como o seu caso anda, quais são os prazos, '
            'como tirar dúvidas e como se proteger do golpe do falso advogado. Nenhum pagamento de '
            'custas ou taxas é pedido por mensagem sem confirmação direta com a equipe do escritório.\n\n'
            'Daqui a pouco mostramos o seu Portal do Cliente.')


def texto_o2(nome):
    link = f'\n\nAcesso: {LINK}' if LINK else ''
    return (f'{nome}, este é o seu Portal do Cliente.\n\n'
            'Nele você acompanha o andamento do seu caso na hora que quiser e envia dúvidas para a '
            'equipe. O acesso é feito com o seu CPF e um código enviado aqui pelo WhatsApp.\n\n'
            'Os processos aparecem no portal quando já tiverem número na Justiça; nos casos em cartório '
            '(inventário, divórcio ou escritura extrajudicial), acompanhamos e avisamos por aqui.\n\n'
            'O próximo passo depende de você: os documentos do caso. Pode enviar por aqui mesmo, '
            f'foto pelo celular resolve.{link}')


PASSOS = {'O1': (VIDEO_O1, texto_o1), 'O2': (VIDEO_O2, texto_o2)}


def so_digitos(v):
    return re.sub(r'\D', '', v or '')


def com_ddd(tel):
    t = so_digitos(tel)
    return ('55' + t) if len(t) in (10, 11) else t


def primeiro(nome):
    p = re.sub(r'\(.*?\)', '', str(nome or '')).split()
    if not p or p[0].lower() in GENERICOS or '@' in p[0] or p[0].isdigit():
        return ''
    return p[0].title()


def ler_lista(arq):
    try:
        return {so_digitos(l.split('#')[0]) for l in open(arq, encoding='utf-8') if so_digitos(l.split('#')[0])}
    except Exception:
        return set()


def tem_tabela(con, nome):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nome,)).fetchone() is not None


def assinaram(con, dias):
    """Quem entrou na coluna-gatilho do quadro Contratacao nos ultimos `dias` (o mais recente de cada pessoa)."""
    q = ("SELECT h.criado_em, co.id, co.contato_nome, co.contato_telefone "
         "FROM wa_board_hist h JOIN wa_conversas co ON co.id = h.conversa_id "
         "WHERE h.para_etapa = ? AND (h.para_pipeline = ? OR h.para_pipeline IS NULL) "
         "AND h.criado_em >= datetime('now', ?) ORDER BY h.criado_em")
    gente = {}
    for quando, cid, nome, tel in con.execute(q, (ETAPA_GATILHO, PIPELINE_CONTRATACAO, f'-{dias} days')):
        t = com_ddd(tel)
        if t and '@' not in (tel or ''):
            gente[t] = {'quando': str(quando), 'conversa': cid, 'nome': nome, 'celular': t}
    return gente


def feitos(con, celular):
    if not tem_tabela(con, 'portal_regua'):
        return {}
    q = ("SELECT passo, MAX(enviado_em) FROM portal_regua WHERE trilha = 'O' AND ok = 1 AND celular = ? "
         "GROUP BY passo")
    return {p: t for p, t in con.execute(q, (celular,))}


def fila(con, dias):
    """O que cada um tem a receber AGORA. O O2 so entra 20 min depois do O1."""
    nao_conv = ler_lista(os.path.join(RAIZ, 'FINANCEIRO', 'portal_nao_convidar.txt'))
    nao_cobrar = ler_lista(os.path.join(RAIZ, 'FINANCEIRO', 'clientes_nao_cobrar.txt'))
    agora = time.time()
    saida = []
    for tel, g in sorted(assinaram(con, dias).items(), key=lambda x: x[1]['quando']):
        if tel[-11:] in nao_conv or tel[-11:] in nao_cobrar or (CASA and tel.endswith(CASA)):
            continue
        ja = feitos(con, tel)
        if 'O1' not in ja:
            passo = 'O1'
        elif 'O2' not in ja and agora - ja['O1'] >= ESPERA_O2:
            passo = 'O2'
        else:
            continue
        video, texto = PASSOS[passo]
        saida.append({'passo': passo, 'celular': tel, 'conversa': g['conversa'], 'nome': g['nome'],
                      'quando': g['quando'], 'video': video,
                      'texto': texto(primeiro(g['nome']) or 'Ola')})
    return saida


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--enviar', action='store_true')
    p.add_argument('--simular', action='store_true', help='so mostra (padrao)')
    p.add_argument('--desde', type=int, default=DIAS)
    p.add_argument('--limite', type=int)
    a = p.parse_args()
    enviar = a.enviar and not a.simular

    if ETAPA_GATILHO not in F.COLUNAS.get(PIPELINE_CONTRATACAO, []):
        sys.exit(f'coluna "{ETAPA_GATILHO}" nao existe no quadro {F.NOME.get(PIPELINE_CONTRATACAO)} (funis.py): '
                 'ajuste TRILHA_O_ETAPA')
    con = sqlite3.connect(DB if enviar else f'file:{DB}?mode=ro', uri=not enviar, timeout=60)
    con.row_factory = sqlite3.Row
    if enviar:
        con.execute(DDL)
        con.commit()

    f = fila(con, a.desde)
    if a.limite:
        f = f[:a.limite]
    print(f"=== TRILHA O (boas-vindas de quem assinou) | {'EXECUTAR' if enviar else 'SIMULACAO'} | "
          f"olhando {a.desde} dias | coluna '{ETAPA_GATILHO}' ===")
    if not f:
        print('ninguem a receber agora.')
        return
    for x in f:
        print(f"\n--- {x['passo']} para {x['nome']} (***{x['celular'][-4:]}), assinou em {x['quando'][:16]}")
        print(f"[video] {x['video'].rsplit('/', 1)[-1] if x['video'] else '(sem video: so texto)'}")
        print(x['texto'])
    if not enviar:
        print(f'\n({len(f)} mensagem(ns). nada enviado. use --enviar)')
        return

    sys.path.insert(0, os.path.join(RAIZ, 'SISTEMA', 'backend'))
    sys.path.insert(0, AQUI)
    import regua_portal as rp                     # envio (video + texto em duas mensagens) e linha ativa
    wa = rp.numero_wa(con)
    for i, x in enumerate(f, 1):
        ok, info = rp.enviar(wa, x['celular'], x['video'], x['texto'])
        con.execute('INSERT INTO portal_regua(trilha,passo,cliente_id,contato,celular,enviado_em,ok,info) '
                    'VALUES(?,?,?,?,?,?,?,?)',
                    ('O', x['passo'], None, x['nome'], x['celular'], time.time(), 1 if ok else 0, str(info)[:200]))
        con.commit()
        print(f"{i}/{len(f)} {x['passo']} -> {x['nome']} ***{x['celular'][-4:]}: "
              f"{'ok' if ok else 'FALHOU ' + str(info)[:140]}")
        if i < len(f):
            time.sleep(INTERVALO)
    print('fim')


if __name__ == '__main__':
    main()
