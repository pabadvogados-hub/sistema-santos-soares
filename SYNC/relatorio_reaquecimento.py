# -*- coding: utf-8 -*-
"""RELATORIO DA REGUA DE REAQUECIMENTO DOS LEADS QUENTES (complemento do SYNC/fluxo_quentes_esc.py).

A regua (fluxo_quentes_esc.py) manda os toques e grava em SYNC/quentes_fila.json quem respondeu. Este
relatorio avisa a equipe comercial, no WhatsApp interno, para ninguem esperar o fim do dia:

  --parcial     (padrao) so quem respondeu desde o ultimo aviso, com uma SUGESTAO de resposta pronta
                para copiar. Sem novidade, nao manda nada.
  --fechamento  consolidado do dia: quem respondeu, quantos toques sairam, quem segue na regua,
                quem saiu por ja ter advogado ou acao, e quem ainda espera contato.

A sugestao de resposta e escrita pelo Claude Code do servidor (ESC_CLAUDE_BIN, assinatura, nunca a API)
SO quando o relatorio vai ser enviado; em simulacao usa o texto padrao. A sugestao segue o POP: tom
institucional, sem emoji, objetivo unico de combinar o atendimento inicial gratuito, sem prometer
resultado e sem falar de valor, honorarios ou pagamento (o robo nunca cobra).

So LE a fila da regua; nao move card e nao fala com lead. Grava apenas quem ja foi avisado
(SYNC/reaquecimento_reportados.json), e so quando o envio deu certo.

Uso:
  relatorio_reaquecimento.py                       parcial, simulacao
  relatorio_reaquecimento.py --enviar              parcial, envia para QUENTES_AVISO_TEL (ou TEL_ALERTA_EQUIPE)
  relatorio_reaquecimento.py --fechamento --enviar
  --fila ARQ   le outra fila (teste); padrao QUENTES_FILA_ARQ ou SYNC/quentes_fila.json
"""
import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime

import leads_followup_comum as C

C.utf8_stdout()

FILA = C.env('QUENTES_FILA_ARQ') or os.path.join(C.HERE, 'quentes_fila.json')
ESTADO = os.path.join(C.HERE, 'reaquecimento_reportados.json')
DESTINOS = [d.strip() for d in (C.env('QUENTES_AVISO_TEL') or C.env('TEL_ALERTA_EQUIPE')).split(',') if d.strip()]
CLAUDE_BIN = C.env('ESC_CLAUDE_BIN') or os.path.expanduser('~/.local/bin/claude')
AREAS = 'família e sucessões, imobiliário e regularização, cível e consumidor, trabalhista e previdenciário'


def _json(path, padrao):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return padrao


def _salvar(path, dados):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def conversa_recente(conversa_id, limite=8):
    try:
        c = C.con()
        rows = c.execute("select origem, conteudo from wa_mensagens where conversa_id=? and origem <> 'nota' "
                         "and length(conteudo)>1 order by id desc limit ?", (conversa_id, limite)).fetchall()
        c.close()
    except sqlite3.Error:
        return ''
    quem = {'contato': 'LEAD', 'ia': 'ESCRITORIO', 'atendente': 'ESCRITORIO'}
    return '\n'.join('%s: %s' % (quem.get(o, o), ' '.join((t or '').split())[:180]) for o, t in reversed(rows))


def sugestao_padrao(c):
    nome = C.primeiro_nome(c.get('nome'))
    return ('Olá%s, agradecemos o retorno. Vamos encaminhar a sua mensagem para a nossa equipe, que vai falar com '
            'você por este número para combinar o atendimento inicial, que é gratuito. Pode ser ainda hoje, ou '
            'prefere amanhã pela manhã?' % ((', ' + nome) if nome else ''))


def sugerir_resposta(c, usar_ia):
    if not usar_ia:
        return sugestao_padrao(c)
    esc = C.escritorio() or 'o escritório'
    prompt = (
        'Você escreve mensagens de WhatsApp para %s, escritório de advocacia tributária em Porto Alegre/RS que atende empresas. '
        'Escreva a próxima mensagem que o escritório deve mandar para este lead, que acabou de responder.\n\n'
        'REGRAS OBRIGATÓRIAS:\n'
        '- objetivo único: combinar dia e horário do atendimento inicial gratuito com a equipe\n'
        '- tom institucional, cordial e respeitoso; sem emoji; sem gíria\n'
        '- NUNCA prometer resultado ou ganho de causa (Provimento 205/2021 da OAB)\n'
        '- NUNCA falar de valor, honorários, consulta paga, Pix ou pagamento\n'
        '- não dar orientação jurídica sobre o caso\n'
        '- não usar travessão como pontuação\n'
        '- no máximo 4 linhas curtas\n'
        '- se a pessoa deu um horário, confirme esse horário; se perguntou algo, responda de forma breve e '
        'leve para o atendimento\n\n'
        'LEAD: %s\nSITUAÇÃO: %s\nASSUNTO: %s\nÚLTIMA RESPOSTA: "%s"\n\nCONVERSA RECENTE:\n%s\n\n'
        'Responda APENAS o texto da mensagem, sem aspas e sem explicação.'
        % (esc, AREAS, c.get('nome') or 'sem nome', c.get('situacao') or 'não informado',
           c.get('violacao') or 'não detalhado', (c.get('resposta') or '')[:300],
           conversa_recente(c['conversa_id'])[:1500]))
    env = dict(os.environ)
    env.pop('ANTHROPIC_API_KEY', None)          # assinatura, nunca API
    try:
        r = subprocess.run([CLAUDE_BIN, '-p', '--model', 'sonnet', '--tools', '',
                            '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}'],
                           input=prompt.encode('utf-8'), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env=env, cwd=tempfile.gettempdir(), timeout=150)
        if r.returncode == 0:
            t = re.sub(r'^["\']|["\']$', '', r.stdout.decode('utf-8', 'replace').strip()).strip()
            if 10 < len(t) < 700:
                return t.replace(' — ', ', ').replace('—', ',')
    except Exception as e:
        print('  (Claude Code indisponivel para a sugestao: %s)' % str(e)[:90])
    return sugestao_padrao(c)


def responderam(fila):
    """Quem respondeu e nao disse que ja tem advogado/acao: e quem a equipe precisa chamar."""
    out = [c for c in fila.values() if c.get('respondeu_em') and c.get('classificacao') != 'ja_tem_acao']
    out.sort(key=lambda c: c.get('respondeu_em') or '')
    return out


def bloco_lead(c, sugestao):
    return '\n'.join([
        '*%s* | %s' % (c.get('nome') or 'Sem nome', C.digitos(c.get('telefone'))),
        'Termômetro: %s | %s' % (c.get('temperatura') or '-',
                                 (c.get('situacao') or 'situação não informada').replace('_', ' ')),
        'Assunto: %s' % (c.get('violacao') or 'ver conversa'),
        '',
        'Respondeu:',
        '"%s"' % (c.get('resposta') or '')[:220],
        '',
        '*Sugestão de resposta:*',
        sugestao])


def _enviar(texto, enviar):
    if not enviar:
        print('\n[simulacao] nada enviado (use --enviar)')
        return False
    if not DESTINOS:
        print('\nsem destino (QUENTES_AVISO_TEL / TEL_ALERTA_EQUIPE vazios): nada enviado')
        return False
    ok_algum = False
    for d in DESTINOS:
        ok, info = C.enviar_whatsapp(d, texto, True)
        print('[envio -> %s] %s' % (d[-4:], 'ok' if ok else 'FALHOU ' + info))
        ok_algum = ok_algum or ok
    return ok_algum


def parcial(enviar):
    fila = _json(FILA, {})
    estado = _json(ESTADO, {'ja_avisados': []})
    novos = [c for c in responderam(fila) if str(c.get('conversa_id')) not in estado['ja_avisados']]
    if not novos:
        print('nenhuma resposta nova, nada a avisar')
        return
    n = len(novos)
    partes = ['*Reaquecimento: %d lead%s*' % (n, 's responderam' if n > 1 else ' respondeu'), '']
    for c in novos:
        partes += [bloco_lead(c, sugerir_resposta(c, usar_ia=enviar)), '', '- - -', '']
    partes.append('_Responder pelo chat do sistema, no card de cada lead._')
    texto = '\n'.join(partes)
    print(texto)
    if _enviar(texto, enviar):
        estado['ja_avisados'].extend(str(c.get('conversa_id')) for c in novos)
        estado['ultimo_envio'] = datetime.now(C.BR).isoformat(timespec='seconds')
        _salvar(ESTADO, estado)


def fechamento(enviar):
    fila = _json(FILA, {})
    if not fila:
        print('fila da regua vazia (%s)' % FILA)
        return
    hoje = datetime.now(C.BR).date().isoformat()
    resp_hoje = [c for c in responderam(fila) if (c.get('respondeu_em') or '').startswith(hoje)]
    descartados = [c for c in fila.values() if c.get('classificacao') == 'ja_tem_acao']
    na_regua = [c for c in fila.values() if not c.get('encerrado')]
    toques_hoje = sum(1 for c in fila.values() for t in c.get('toques', []) if (t.get('em') or '').startswith(hoje))
    L = ['*Fechamento do reaquecimento* | %s' % datetime.now(C.BR).strftime('%d/%m'), '',
         'Responderam hoje: *%d*' % len(resp_hoje),
         'Toques enviados hoje: %d' % toques_hoje,
         'Seguem na régua: %d' % len(na_regua),
         'Saíram por já ter advogado ou ação: %d' % len(descartados),
         'Total na régua desde o início: %d' % len(fila), '']
    if resp_hoje:
        L.append('*Quem respondeu hoje:*')
        for c in resp_hoje:
            L.append('- %s (%s) %s' % (c.get('nome') or c.get('telefone'), C.digitos(c.get('telefone')),
                                       (c.get('respondeu_em') or '')[11:16]))
            L.append('  "%s"' % (c.get('resposta') or '')[:80])
        L.append('')
    aguardando = [c for c in responderam(fila) if not c.get('ligado')]
    if aguardando:
        L.append('*Aguardando contato da equipe: %d*' % len(aguardando))
        for c in aguardando:
            L.append('- %s | %s | %s' % (c.get('nome') or c.get('telefone'), C.digitos(c.get('telefone')),
                                         c.get('temperatura') or '-'))
        L.append('')
    if descartados:
        L.append('*Saíram da régua (já têm advogado ou ação):*')
        L += ['- %s' % (c.get('nome') or c.get('telefone')) for c in descartados]
    texto = '\n'.join(L).rstrip()
    print(texto)
    _enviar(texto, enviar)


def main():
    global FILA
    ap = argparse.ArgumentParser(description='Avisos da regua de reaquecimento dos leads quentes.')
    ap.add_argument('--parcial', action='store_true', help='so quem respondeu desde o ultimo aviso (padrao)')
    ap.add_argument('--fechamento', action='store_true', help='consolidado do dia')
    ap.add_argument('--enviar', action='store_true', help='envia no WhatsApp interno (sem isto, so simula)')
    ap.add_argument('--simular', action='store_true', help='forca simulacao (padrao)')
    ap.add_argument('--fila', help='arquivo da fila (teste)')
    a = ap.parse_args()
    if a.fila:
        FILA = a.fila
    enviar = a.enviar and not a.simular
    if a.fechamento:
        fechamento(enviar)
    else:
        parcial(enviar)


if __name__ == '__main__':
    sys.exit(main())
