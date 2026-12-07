# -*- coding: utf-8 -*-
"""Relatorio diario da QUALIDADE das ligacoes feitas pelo WhatsApp (tela de ligacao do sistema).

So LEITURA: banco (mode=ro) e log de acesso do nginx. Le as notas que o routers/voz.py grava em cada
conversa ("Ligacao pelo WhatsApp iniciada por X", "... encerrada (m:ss de conversa ...)") e a
transcricao da ligacao, e conta: tentativas, atendidas, minutos, queixas de audio na transcricao
(cortando, "ta me ouvindo?", barulho), atraso do som e ligacoes recusadas na hora de discar.

Sem --enviar so imprime (simulacao). Com --enviar manda UMA mensagem para a titular (ou para
RELATORIO_LIGACOES_DESTINO). Pula sabado, domingo, feriado (app/controladoria_motor/feriados.py) e o
recesso da equipe (RECESSO_EQUIPE, ex.: 24/12-03/01; vazio = sem recesso). Dia sem ligacao: nao manda.

Uso:
  python SYNC/relatorio_qualidade_ligacoes.py [--dia AAAA-MM-DD] [--enviar]
"""
import argparse
import glob
import os
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

import qualidade_base as QB

FUSO = timedelta(hours=3)   # banco em UTC; Brasilia = UTC-3
NGINX_LOGS = (os.getenv('NGINX_ACCESS_LOGS') or '/var/log/nginx/*access*.log').split(',')

# Sem "travando": e comum a equipe perguntar "o que esta te travando" e isso inflava a conta
P_CORTE = re.compile(r'(cortando|cortou|cortand|ouvindo (bem )?mal|picotand)', re.I)
# "ta me ouvindo?" conta so a fala do CLIENTE (a equipe e orientada a perguntar isso)
P_OUVIR = re.compile(r'(me ouvindo|me escutando|consegue me ouvir|conseguindo me ouvir|'
                     r'n[aã]o t[oô] (te )?(ouvindo|entendendo))', re.I)
P_SALA = re.compile(r'(barulho|falando junto|pessoas falando|gente falando)', re.I)
DIAS = ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom']


def medir(db, dia):
    """Numeros de um dia (data local)."""
    ini = datetime.combine(dia, datetime.min.time()) + FUSO
    fim = ini + timedelta(days=1)
    rows = db.execute("select conversa_id, id, conteudo from wa_mensagens where autor='ligacao' and criado_em>=? "
                      "and criado_em<? and conteudo like 'Ligacao pelo WhatsApp iniciada%' order by id",
                      (str(ini), str(fim))).fetchall()
    tot, por, somseg, vistos = Counter(), defaultdict(Counter), [], set()
    for conv, mid, txt in rows:
        quem = (re.search(r'iniciada por (.+?) para \+', txt) or re.search(r'iniciada por (\S+)', txt))
        quem = quem.group(1).strip() if quem else '?'
        tot['tentativas'] += 1
        por[quem]['tentativas'] += 1
        # o "encerrada" tem de vir ANTES da proxima "iniciada" da conversa, senao e de outra ligacao
        prox_ini = db.execute("select id from wa_mensagens where conversa_id=? and id>? and autor='ligacao' and "
                              "conteudo like 'Ligacao pelo WhatsApp iniciada%' order by id limit 1",
                              (conv, mid)).fetchone()
        f = db.execute("select id, conteudo from wa_mensagens where conversa_id=? and id>? and id<? and "
                       "autor='ligacao' and conteudo like 'Ligacao pelo WhatsApp encerrada%' order by id limit 1",
                       (conv, mid, prox_ini[0] if prox_ini else 10 ** 12)).fetchone()
        if not f:
            continue
        fim_id, f = f
        m = re.search(r'\((\d+):(\d+) de conversa', f)
        if not m:
            tot['nao_atendidas'] += 1
            por[quem]['nao_atendidas'] += 1
            continue
        seg = int(m.group(1)) * 60 + int(m.group(2))
        tot['atendidas'] += 1
        por[quem]['atendidas'] += 1
        tot['seg'] += seg
        por[quem]['seg'] += seg
        s = re.search(r'som (\d+)s', f)
        if s:
            somseg.append(int(s.group(1)))
        elif 'sem som' in f:
            tot['sem_som'] += 1
        # transcricao DESTA ligacao: a primeira depois do "encerrada" e antes da proxima ligacao na conversa
        prox = db.execute("select id from wa_mensagens where conversa_id=? and id>? and autor='ligacao' and "
                          "conteudo like 'Ligacao pelo WhatsApp iniciada%' order by id limit 1",
                          (conv, fim_id)).fetchone()
        tr = db.execute("select id, conteudo from wa_mensagens where conversa_id=? and id>? and autor='transcricao' "
                        "order by id limit 1", (conv, fim_id)).fetchone()
        if tr and not (prox and tr[0] > prox[0]) and tr[0] not in vistos:
            vistos.add(tr[0])
            tot['transcritas'] += 1
            por[quem]['transcritas'] += 1
            if P_CORTE.search(tr[1] or ''):
                tot['corte'] += 1
                por[quem]['corte'] += 1
            falas_cliente = ' | '.join(l for l in (tr[1] or '').splitlines() if 'Cliente:' in l)
            if P_OUVIR.search(falas_cliente):
                tot['ouvir'] += 1
                por[quem]['ouvir'] += 1
            if P_SALA.search(tr[1] or ''):
                tot['sala'] += 1
                por[quem]['sala'] += 1
    tot['som_media'] = round(sum(somseg) / len(somseg)) if somseg else -1
    tot['som_n'] = len(somseg)
    return tot, por


def recusas(dia):
    """Respostas do POST /api/voz/wa/ligar no log do nginx: 409 linha ocupada, 422 sem WhatsApp,
    502 recusa da D-API, 500 erro do sistema."""
    meses = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    chave = '%02d/%s/%d' % (dia.day, meses[dia.month - 1], dia.year)
    c = Counter()
    arquivos = []
    for padrao in NGINX_LOGS:
        padrao = padrao.strip()
        if padrao:
            arquivos += glob.glob(padrao) + glob.glob(padrao + '.1')   # o access.log gira a meia-noite
    for arq in arquivos:
        try:
            with open(arq, encoding='utf-8', errors='ignore') as fh:
                for linha in fh:
                    if 'POST /api/voz/wa/ligar' in linha and chave in linha:
                        m = re.search(r'" (\d{3}) ', linha)
                        if m:
                            c[m.group(1)] += 1
        except OSError:
            pass
    return c


def _recesso(d):
    """RECESSO_EQUIPE="24/12-03/01" (dd/mm-dd/mm, pode virar o ano). Vazio = sem recesso."""
    bruto = (os.getenv('RECESSO_EQUIPE') or '').strip()
    m = re.fullmatch(r'(\d{1,2})/(\d{1,2})\s*-\s*(\d{1,2})/(\d{1,2})', bruto)
    if not m:
        return False
    ini, fim, x = (int(m.group(2)), int(m.group(1))), (int(m.group(4)), int(m.group(3))), (d.month, d.day)
    return (ini <= x <= fim) if ini <= fim else (x >= ini or x <= fim)


def dia_util(d):
    try:
        from app.controladoria_motor.feriados import feriado_nome
        feriado = feriado_nome(d, os.getenv('ESCRITORIO_UF') or '') is not None
    except Exception:
        feriado = False
    return d.weekday() < 5 and not feriado and not _recesso(d)


def pct(a, b):
    return '%d%%' % round(100 * a / b) if b else 'sem dado'


def montar(db, dia):
    t, por = medir(db, dia)
    rec = recusas(dia)
    ant = dia - timedelta(days=1)
    for _ in range(15):
        if dia_util(ant):
            break
        ant -= timedelta(days=1)
    ta, _ = medir(db, ant)
    linhas = ['*Qualidade das ligações, %s %s*' % (DIAS[dia.weekday()], dia.strftime('%d/%m')), '']
    linhas.append('Ligações: %d tentativas, %d atendidas (%s), %d min de conversa.' % (
        t['tentativas'], t['atendidas'], pct(t['atendidas'], t['tentativas']), round(t['seg'] / 60)))
    if t['nao_atendidas']:
        linhas.append('Não atendidas: %d.' % t['nao_atendidas'])
    if t['transcritas']:
        linhas.append('Queixas nas %d transcritas: cortando %s (dia útil anterior %s), cliente perguntando '
                      '"tá me ouvindo?" %s (%s), barulho no ambiente %s.' % (
                          t['transcritas'], pct(t['corte'], t['transcritas']), pct(ta['corte'], ta['transcritas']),
                          pct(t['ouvir'], t['transcritas']), pct(ta['ouvir'], ta['transcritas']),
                          pct(t['sala'], t['transcritas'])))
    if t['som_n']:
        linhas.append('Som do cliente chegou em média %d s depois do atendimento (%d ligações); sem som nenhum: %d.'
                      % (t['som_media'], t['som_n'], t['sem_som']))
    r = []
    if rec.get('409'):
        r.append('%d linha ocupada' % rec['409'])
    if rec.get('422'):
        r.append('%d contato sem WhatsApp ativo' % rec['422'])
    if rec.get('502'):
        r.append('%d recusa do provedor de WhatsApp' % rec['502'])
    if rec.get('500'):
        r.append('%d ERRO do sistema' % rec['500'])
    if r:
        linhas.append('Ligações que não saíram: ' + ', '.join(r) + '.')
    if por:
        linhas.append('')
        for quem, p in sorted(por.items(), key=lambda x: -x[1]['tentativas']):
            q = ''
            if p['transcritas']:
                q = '; queixas: cortando %d, "tá me ouvindo?" %d' % (p['corte'], p['ouvir'])
            linhas.append('- %s: %d tentativas, %d atendidas, %d min%s.' % (
                quem, p['tentativas'], p['atendidas'], round(p['seg'] / 60), q))
    return '\n'.join(linhas)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dia', help='AAAA-MM-DD (padrao: hoje)')
    ap.add_argument('--enviar', action='store_true')
    ap.add_argument('--simular', action='store_true', help='forca a simulacao (padrao sem --enviar)')
    a = ap.parse_args()
    dia = date.fromisoformat(a.dia) if a.dia else (datetime.utcnow() - FUSO).date()
    if not dia_util(dia):
        print('fim de semana, feriado ou recesso: nada a fazer')
        return
    db = QB.conectar()
    if not QB.tem_tabela(db, 'wa_mensagens') or not medir(db, dia)[0]['tentativas']:
        print('nenhuma ligacao no dia: nada a enviar')
        return
    texto = montar(db, dia)
    db.close()
    print(texto)
    QB.enviar(QB.destinos('RELATORIO_LIGACOES_DESTINO'), texto, a.enviar and not a.simular, 'qualidade das ligacoes')


if __name__ == '__main__':
    main()
