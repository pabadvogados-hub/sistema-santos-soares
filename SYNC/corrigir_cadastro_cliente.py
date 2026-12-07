#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CORRECAO DE CADASTRO DO CLIENTE pela esteira (Contratacao e Producao).

Cadastro torto quebra a esteira inteira: nome invertido ou so o primeiro nome, celular gravado
como "ERROR", sem DDI. Com o cadastro certo, o vigia da distribuicao acha o card pelo telefone,
o Portal do Cliente abre (ele pede CPF e manda codigo no WhatsApp) e os avisos chegam.

O que faz: varre os cards dos quadros Contratacao e Producao (IDs de app/whatsapp/funis.py) e
completa o cadastro do cliente (jur_clientes) com o que o PROPRIO SISTEMA ja sabe pelo card:
nome, telefone e e-mail.

Regras duras:
  - so preenche campo VAZIO ou claramente quebrado ("ERROR", com mascara, sem DDI);
  - nunca troca um valor valido por outro;
  - nome so e completado quando o cadastro tem um nome solto que e o primeiro nome do card;
  - para casar card e cadastro: telefone primeiro; por nome, o PRIMEIRO NOME tem que ser igual e
    precisa de dois nomes em comum, ignorando de/da/do/dos/das (so "de" + sobrenome comum casava
    pessoas diferentes);
  - CPF NUNCA e inventado: sem CPF o cadastro sai como pendencia no relatorio;
  - duplicidade de cadastro (mesmo CPF, ou mesmo telefone + mesmo primeiro nome) e AVISADA uma
    vez ao WhatsApp da equipe, para juntar na mao.

Uso:
    python corrigir_cadastro_cliente.py             mostra o que faria (padrao)
    python corrigir_cadastro_cliente.py --aplicar   grava e avisa duplicidade

Variaveis: ESC_DB/SISTEMA_DB; CADASTRO_ESTADO_DIR (historico/estado; padrao a pasta SYNC); CADASTRO_AVISO_TEL (WhatsApp que recebe o aviso de duplicidade;
padrao TEL_ALERTA_EQUIPE).
"""
import argparse
import importlib.util
import io
import json
import os
import re
import sqlite3
import sys
import unicodedata
from datetime import datetime

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.getenv('ESC_DIR') or os.path.dirname(AQUI))
if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

DB = os.getenv('ESC_DB') or os.getenv('SISTEMA_DB') or os.path.join(RAIZ, 'SISTEMA', 'backend', 'sistema_esc.db')
ESTADO_DIR = os.getenv('CADASTRO_ESTADO_DIR') or AQUI          # historico (antes/depois) e duplicidades ja avisadas
HISTORICO = os.path.join(ESTADO_DIR, 'corrigir_cadastro_cliente_hist.jsonl')
AVISADOS = os.path.join(ESTADO_DIR, 'corrigir_cadastro_cliente_dups.json')
STOP = {'DE', 'DA', 'DO', 'DOS', 'DAS', 'E', 'JR', 'FILHO', 'NETO', 'JUNIOR', 'SOBRINHO'}


def _funis():
    spec = importlib.util.spec_from_file_location(
        'funis_esc', os.path.join(RAIZ, 'SISTEMA', 'backend', 'app', 'whatsapp', 'funis.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


F = _funis()
PIPELINES = (F.CONTRATACAO, F.PRODUCAO)


def cfg(nome):
    sys.path.insert(0, os.path.join(RAIZ, 'INTEGRACOES'))
    try:
        from escritorio_config import valor
        return valor(nome)
    except Exception:
        return (os.environ.get(nome) or '').strip()


def dig(v):
    return ''.join(x for x in str(v or '') if x.isdigit())


def tel_bom(v):
    d = dig(v)
    return len(d) >= 12 and d.startswith('55')


def toks(n):
    s = unicodedata.normalize('NFKD', str(n or '')).encode('ascii', 'ignore').decode().upper()
    return [p for p in re.sub(r'[^A-Z ]', ' ', s).split() if len(p) >= 3 and p not in STOP]


def casar(card, clientes):
    """Cadastro do cliente desse card: telefone primeiro, depois nome com primeiro nome igual."""
    t8 = dig(card['contato_telefone'])[-8:]
    for cli in clientes:
        if t8 and t8 in {dig(cli['telefone'])[-8:], dig(cli['celular'])[-8:]} - {''}:
            return cli, 'telefone'
    tk = toks(card['contato_nome'])
    for cli in clientes:
        tc = toks(cli['nome'])
        if not (tc and tk and tc[0] == tk[0]):
            continue
        curto = len(tc) == 1 and dig(cli['celular']) in ('', dig(card['contato_telefone']))
        if len(set(tc) & set(tk)) >= 2 or curto:
            return cli, ('nome completo' if not curto else 'nome solto')
    return None, 'sem cadastro'


def mudancas(card, cli):
    mud = {}
    tel_card = dig(card['contato_telefone'])
    if tel_bom(tel_card):
        if not tel_bom(cli['telefone']):
            mud['telefone'] = tel_card
        if not tel_bom(cli['celular']):
            mud['celular'] = tel_card
    email_card = (card['email'] or '').strip().lower()
    email_cad = (cli['email'] or '').strip()
    if not email_cad and email_card:
        mud['email'] = email_card
    elif email_cad and email_cad != email_cad.lower():
        mud['email'] = email_cad.lower()
    nome_card = (card['contato_nome'] or '').split('(')[0].strip()
    tc, tk = toks(cli['nome']), toks(nome_card)
    if len(tc) < 2 <= len(tk) and tc and tc[0] == tk[0]:
        mud['nome'] = nome_card.upper()
    return mud


def duplicatas(con, cli, card):
    """Telefone igual NAO basta (o mesmo numero aparece em pai e filho, empresa e dono, no numero do
    escritorio). Entao: mesmo CPF sempre; telefone igual so com o MESMO PRIMEIRO NOME."""
    achados = []
    d = dig(cli['documento'])
    if len(d) == 11:
        for r in con.execute("SELECT id, nome FROM jur_clientes WHERE id<>? AND "
                             "replace(replace(replace(documento,'.',''),'-',''),'/','')=?", (cli['id'], d)):
            achados.append((r['id'], r['nome'], 'mesmo CPF'))
    t8 = dig(card['contato_telefone'])[-8:]
    if len(t8) == 8:
        meu = toks(cli['nome'])
        for r in con.execute('SELECT id, nome, telefone, celular FROM jur_clientes WHERE id<>?', (cli['id'],)):
            if t8 not in {dig(r['telefone'])[-8:], dig(r['celular'])[-8:]} - {''}:
                continue
            dele = toks(r['nome'])
            if meu and dele and meu[0] == dele[0]:
                achados.append((r['id'], r['nome'], 'mesmo telefone e mesmo primeiro nome'))
    return achados


def avisar(texto, aplicar):
    destino = dig(cfg('CADASTRO_AVISO_TEL') or cfg('TEL_ALERTA_EQUIPE'))
    if not aplicar:
        print('   (aviso a equipe: simulado)')
        return
    if not destino:
        print('   (sem CADASTRO_AVISO_TEL/TEL_ALERTA_EQUIPE no config/.env: aviso so no log)')
        return
    try:
        sys.path.insert(0, os.path.join(RAIZ, 'SISTEMA', 'backend'))
        from app.whatsapp import zapi
        con = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
        con.row_factory = sqlite3.Row
        r = con.execute('SELECT * FROM wa_numeros WHERE ativo=1 ORDER BY id LIMIT 1').fetchone()
        con.close()
        if not r:
            print('   (nenhuma linha de WhatsApp ativa: aviso so no log)')
            return

        class N:
            pass
        wa = N()
        for k in r.keys():
            setattr(wa, k, r[k])
        zapi.enviar_texto(wa, destino, texto)
    except Exception as e:
        print(f'   (nao consegui avisar: {type(e).__name__})')


def rodar(aplicar):
    agora = datetime.now()
    print(f"=== CORRECAO DE CADASTRO | {agora:%d/%m/%Y %H:%M} | {'APLICANDO' if aplicar else 'SIMULACAO'} ===")
    con = sqlite3.connect(DB if aplicar else 'file:%s?mode=ro' % DB, uri=not aplicar, timeout=30)
    con.row_factory = sqlite3.Row
    marcas = ','.join('?' * len(PIPELINES))
    cards = con.execute('SELECT id, contato_nome, contato_telefone, email, etapa, pipeline_id '
                        f'FROM wa_conversas WHERE pipeline_id IN ({marcas})', PIPELINES).fetchall()
    clientes = con.execute('SELECT * FROM jur_clientes').fetchall()
    corrigidos, sem_cadastro, sem_cpf, dups = 0, [], [], []
    try:
        vistos = json.load(open(AVISADOS, encoding='utf-8'))
    except Exception:
        vistos = {}
    for card in cards:
        nome_card = card['contato_nome'] or ''
        cli, como = casar(card, clientes)
        if not cli:
            sem_cadastro.append(f"#{card['id']} {nome_card[:26]}")
            continue
        if len(dig(cli['documento'])) != 11:
            sem_cpf.append(f"#{card['id']} {nome_card[:26]} (cliente {cli['id']})")
        for outro_id, outro_nome, motivo in duplicatas(con, cli, card):
            par = ':'.join(sorted([str(cli['id']), str(outro_id)]))
            dups.append(f"cliente {cli['id']} ({(cli['nome'] or '')[:20]}) x {outro_id} ({(outro_nome or '')[:20]}): {motivo}")
            if par not in vistos:
                avisar(f"Cadastro duplicado no sistema\n\n{nome_card}\ncliente {cli['id']} ({(cli['nome'] or '')[:30]})\n"
                       f"cliente {outro_id} ({(outro_nome or '')[:30]})\nMotivo: {motivo}\n\n"
                       "Juntar na mao, para a esteira nao escolher o cadastro errado.", aplicar)
                if aplicar:
                    vistos[par] = agora.strftime('%Y-%m-%d %H:%M')
                    with open(AVISADOS, 'w', encoding='utf-8') as f:
                        json.dump(vistos, f, ensure_ascii=False, indent=1)
        mud = mudancas(card, cli)
        if not mud:
            continue
        print(f"\n#{card['id']} {nome_card[:28]} [{(card['etapa'] or '')[:22]}] -> cliente {cli['id']} ({como})")
        for campo, novo in mud.items():
            print(f"   {campo}: {cli[campo] or 'vazio'!r} -> {novo!r}")
        if aplicar:
            antes = {c: cli[c] for c in cli.keys()}
            sets = ', '.join(f'{c}=?' for c in mud) + ', atualizado_em=?'
            con.execute(f'UPDATE jur_clientes SET {sets} WHERE id=?',
                        list(mud.values()) + [agora.isoformat(sep=' ', timespec='microseconds'), cli['id']])
            con.commit()
            with open(HISTORICO, 'a', encoding='utf-8') as f:
                f.write(json.dumps({'quando': agora.isoformat(sep=' ', timespec='seconds'), 'cliente': cli['id'],
                                    'card': card['id'], 'antes': antes, 'mudou': mud},
                                   ensure_ascii=False, default=str) + '\n')
            print('   gravado')
        corrigidos += 1
    con.close()
    print(f"\ncards olhados: {len(cards)} | cadastros {'corrigidos' if aplicar else 'a corrigir'}: {corrigidos}")
    if sem_cadastro:
        print('sem cadastro de cliente (resolver na mao): ' + '; '.join(sem_cadastro))
    if sem_cpf:
        print('sem CPF, nao entram no Portal: ' + '; '.join(sem_cpf))
    if dups:
        print('DUPLICIDADE DE CADASTRO (juntar na mao): ' + ' | '.join(dups))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--aplicar', action='store_true')
    ap.add_argument('--simular', action='store_true', help='so mostra (padrao)')
    a = ap.parse_args()
    rodar(a.aplicar and not a.simular)


if __name__ == '__main__':
    main()
