# -*- coding: utf-8 -*-
"""SENTINELA das automacoes: "se qualquer coisa quebrar, me avise".

Roda a cada 30 min na VPS (cron) e confere, sem falar com cliente nenhum:
  1. backend no ar (GET /health do servico esc-sistema) e o proprio servico no systemd;
  2. servico cron ativo;
  3. ROTINAS: le o crontab instalado (crontab -l do usuario do servico; sem ele, deploy/crontab.txt) e,
     para cada linha ATIVA (sem # na frente), confere se o log dela foi escrito nas ultimas execucoes
     esperadas pelo proprio horario do cron e se apareceu Traceback no fim do log. Nada de nome fixo:
     rotina ligada no crontab entra sozinha na vigilancia. Rotina que nao escreve nada no log quando nao
     ha trabalho (fila vazia) vai em SENTINELA_SILENCIOSAS: dela so se cobra Traceback, nao frescor.
     SENTINELA_IGNORAR tira a rotina da vigilancia de vez;
  4. WhatsApp conectado (sessao D-API do numero oficial);
  5. Google (refresh do token em ESC_TOKEN_GOOGLE), se o arquivo existir;
  6. Claude do servidor (CLI em ESC_CLAUDE_BIN), 3 vezes por dia, so com SENTINELA_CLAUDE=1;
  7. falha de credito/chave da API da Anthropic marcada nos logs ("API falhou") nas ultimas 24h;
  8. Asaas (a conta responde), se ASAAS_API_TOKEN estiver configurada;
  9. backup do banco (backup_db.sh: BACKUP_DIR/sistema_esc_*.db.gz) recente e com tamanho plausivel;
 10. disco da VPS.

Avisa no WhatsApp (SENTINELA_DESTINO, ou a titular) SO quando algo esta errado: a 1a vez na hora,
repete a cada SENTINELA_REPETIR_H horas enquanto persistir e manda "normalizado" quando volta. Em
dia bom, fica calado. Heartbeat opcional: SENTINELA_HEARTBEAT_URL (POST) para um vigia externo.

USO:
  sentinela_automacoes.py                 simula: confere tudo o que e LOCAL, nao chama servico externo,
                                          nao envia e nao grava estado
  sentinela_automacoes.py --enviar        confere tudo (inclusive WhatsApp/Google/Asaas) e avisa
  sentinela_automacoes.py --enviar --teste   manda tambem a mensagem de "sentinela ativada"
  sentinela_automacoes.py --rotinas       so lista as rotinas lidas do crontab e o horario esperado
  sentinela_automacoes.py --todas         (simulacao) trata as linhas comentadas do crontab como ativas
"""
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta

import qualidade_base as QB

ENVIAR = QB.quer_enviar()
TESTE = '--teste' in sys.argv
TODAS = '--todas' in sys.argv and not ENVIAR
STATE = os.path.join(QB.HERE, 'sentinela_state.json')
BACKEND_URL = (os.getenv('SENTINELA_BACKEND_URL') or 'http://127.0.0.1:8000/health').strip()
SERVICO = (os.getenv('VPS_SERVICO') or 'esc-sistema.service').strip()
CRONTAB_ARQ = (os.getenv('SENTINELA_CRONTAB') or os.path.join(QB.RAIZ, 'deploy', 'crontab.txt')).strip()
IGNORAR = {x.strip() for x in (os.getenv('SENTINELA_IGNORAR') or '').split(',') if x.strip()}
# rotinas de fila que nao escrevem nada quando a fila esta vazia (conferido no codigo em 01/12/2026)
SILENCIOSAS = {x.strip() for x in (os.getenv('SENTINELA_SILENCIOSAS') or
                                   'transcrever_ligacoes.py,crm_dona.py,estudio_conteudo.py,operador_agente.py,'
                                   'pecas_agente.py,render_carrossel.py,vigia_portal.py').split(',') if x.strip()}
REPETIR_H = int(os.getenv('SENTINELA_REPETIR_H') or 6)
BACKUP_DIR = (os.getenv('BACKUP_DIR') or '/opt/escritorio/backups').strip()
BACKUP_MIN_KB = int(os.getenv('SENTINELA_BACKUP_MIN_KB') or 20)
BACKUP_LIMITE_H = 30           # o backup roda 1x/dia; so reclama depois de passar um dia e pouco
EH_LINUX = sys.platform.startswith('linux')


def agora():
    return QB.agora_br()


def log(msg):
    print('[%s] %s' % (agora().strftime('%Y-%m-%d %H:%M:%S'), msg))


def sh(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or '') + (r.stderr or '')
    except Exception as e:
        return 1, str(e)


# ------------------------------------------------------------------ crontab -> rotinas
def _campo(expr, minimo, maximo):
    """Valores de um campo do cron ('*', '*/n', 'a-b', 'a-b/n', listas)."""
    out = set()
    for parte in expr.split(','):
        passo = 1
        if '/' in parte:
            parte, p = parte.split('/', 1)
            passo = int(p)
        if parte in ('*', ''):
            a, b = minimo, maximo
        elif '-' in parte:
            a, b = (int(x) for x in parte.split('-', 1))
        else:
            a = b = int(parte)
            if passo > 1:
                b = maximo
        out.update(range(a, b + 1, passo))
    return out


class Agenda:
    def __init__(self, cinco):
        m, h, dm, mes, ds = cinco
        self.min, self.hora = _campo(m, 0, 59), _campo(h, 0, 23)
        self.dm, self.mes = _campo(dm, 1, 31), _campo(mes, 1, 12)
        self.ds = {0 if x == 7 else x for x in _campo(ds, 0, 7)}
        self.dm_livre, self.ds_livre = dm == '*', ds == '*'

    def bate(self, t):
        if t.minute not in self.min or t.hour not in self.hora or t.month not in self.mes:
            return False
        dia_ok, sem_ok = t.day in self.dm, ((t.weekday() + 1) % 7) in self.ds
        if self.dm_livre or self.ds_livre:
            return dia_ok and sem_ok
        return dia_ok or sem_ok                    # regra do cron: os dois restritos = qualquer um

    def anteriores(self, ate, n=12, limite_dias=8):
        """As n execucoes esperadas mais recentes ate o instante 'ate' (mais nova primeiro)."""
        out, t = [], ate.replace(second=0, microsecond=0)
        fim = t - timedelta(days=limite_dias)
        while t > fim and len(out) < n:
            if t.hour in self.hora and self.bate(t):
                out.append(t)
            t -= timedelta(minutes=1)
        return out


def _texto_crontab():
    """crontab instalado do usuario atual (na VPS); sem ele, o arquivo do repositorio."""
    if EH_LINUX and shutil.which('crontab'):
        rc, out = sh('crontab -l', timeout=20)
        if rc == 0 and out.strip():
            return out, 'crontab -l'
    try:
        with open(CRONTAB_ARQ, encoding='utf-8') as f:
            return f.read(), CRONTAB_ARQ
    except OSError:
        return '', ''


def rotinas():
    """[{nome, rotulo, agenda, log, linha}] das linhas ativas do crontab."""
    texto, fonte = _texto_crontab()
    variaveis, out, comentario = {}, [], ''
    rx_cron = re.compile(r'^(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(.+)$')
    for bruta in texto.splitlines():
        linha = bruta.strip()
        if not linha:
            comentario = ''
            continue
        ativa = not linha.startswith('#')
        corpo = linha if ativa else linha.lstrip('#').strip()
        mv = re.match(r'^([A-Z_][A-Z0-9_]*)=(.*)$', corpo)
        if mv and ativa:
            variaveis[mv.group(1)] = mv.group(2).strip().strip('"')
            continue
        m = rx_cron.match(corpo)
        if not m or not re.match(r'^[\d*/,\-]+$', m.group(1)):
            if not ativa:
                # 1a linha do comentario logo acima = descricao (so no --rotinas); cabecalho de secao nao conta
                if corpo.startswith(('-', '=')):
                    comentario = ''
                elif not comentario:
                    comentario = corpo
            continue
        if not ativa and not TODAS:
            continue
        cmd = m.group(6)
        for k in sorted(variaveis, key=len, reverse=True):
            cmd = cmd.replace('$' + k, variaveis[k]).replace('${%s}' % k, variaveis[k])
        mlog = re.search(r'>>\s*(\S+)', cmd)
        scripts = re.findall(r'([\w\-]+\.(?:py|sh))', cmd)
        nome = scripts[-1] if scripts else ('motor de fluxos (curl)' if 'curl' in cmd else cmd.split()[0])
        if '-m app.' in cmd:
            nome = re.search(r'-m (app\.[\w.]+)', cmd).group(1)
        try:
            agenda = Agenda(m.groups()[:5])
        except Exception:
            continue
        out.append({'nome': nome, 'rotulo': nome, 'descricao': comentario[:90], 'agenda': agenda,
                    'log': mlog.group(1) if mlog else '', 'linha': corpo, 'fonte': fonte})
        comentario = ''
    return out


def _intervalo_min(ag, ref):
    r = ag.anteriores(ref, n=2)
    return (r[0] - r[1]).total_seconds() / 60 if len(r) == 2 else 24 * 60


def checar_rotinas(prob):
    ref = agora() - timedelta(minutes=15)         # folga para a rotina terminar e escrever
    for r in rotinas():
        if r['nome'] in IGNORAR or not r['log']:
            continue
        ag = r['agenda']
        intervalo = _intervalo_min(ag, ref)
        # rotina frequente (menos de 1h entre execucoes) so vira problema depois de ~1h sem sinal
        k = 1 if intervalo >= 60 else max(3, int(60 // max(intervalo, 1)))
        esperadas = ag.anteriores(ref, n=k)
        if len(esperadas) < k:
            continue                               # nao rodou o suficiente na janela para cobrar
        limite = esperadas[k - 1] - timedelta(minutes=2)
        chave = 'rotina_%s' % re.sub(r'\W', '_', r['nome'])[:40]
        silenciosa = r['nome'] in SILENCIOSAS
        try:
            mtime = datetime.utcfromtimestamp(os.path.getmtime(r['log'])) - timedelta(hours=3)
        except OSError:
            if not silenciosa:
                prob[chave] = '%s: nunca escreveu log (%s)' % (r['rotulo'], r['log'])
            continue
        if silenciosa and agora() - mtime > timedelta(hours=24):
            continue                               # log antigo de rotina silenciosa: erro velho nao conta
        if mtime < limite and not silenciosa:
            prob[chave] = ('%s: sem sinal desde %s (esperada às %s)'
                           % (r['rotulo'], mtime.strftime('%d/%m %H:%M'), esperadas[0].strftime('%d/%m %H:%M')))
            continue
        try:
            with open(r['log'], encoding='utf-8', errors='replace') as f:
                cauda = f.readlines()[-120:]
        except OSError:
            cauda = []
        if re.search(r'Traceback|SyntaxError|ModuleNotFoundError', ''.join(cauda)):
            prob['erro_' + chave[7:]] = '%s: erro (Traceback) nas últimas execuções, ver %s' % (r['rotulo'], r['log'])


# ------------------------------------------------------------------ demais conferencias
def checar():
    """Devolve {chave: descricao} dos problemas encontrados."""
    prob = {}
    import requests

    # 1. backend + servico
    try:
        r = requests.get(BACKEND_URL, timeout=10)
        if r.status_code >= 300:
            prob['backend'] = 'sistema respondeu %s em %s' % (r.status_code, BACKEND_URL)
    except Exception as e:
        prob['backend'] = 'sistema não responde em %s (%s)' % (BACKEND_URL, type(e).__name__)
    if EH_LINUX and shutil.which('systemctl'):
        _, st = sh('systemctl is-active %s' % shlex.quote(SERVICO))
        if st.strip() != 'active':
            prob['servico'] = 'serviço %s está "%s"' % (SERVICO, st.strip())
        _, cron = sh('systemctl is-active cron')
        if cron.strip() != 'active':
            prob['cron'] = 'serviço cron PARADO: nenhuma rotina agendada roda'

    # 3. rotinas do crontab
    checar_rotinas(prob)

    # 7. API da Anthropic falhando (marca deixada pelos robos no log), nas ultimas 24h
    for arq in {r['log'] for r in rotinas() if r['log']}:
        try:
            if time.time() - os.path.getmtime(arq) > 24 * 3600:
                continue
            with open(arq, encoding='utf-8', errors='replace') as f:
                if any('API falhou' in l for l in f.readlines()[-400:]):
                    prob['anthropic'] = ('API da Anthropic falhando (crédito ou chave): ver %s; os robôs seguem '
                                         'com o plano B quando têm' % arq)
                    break
        except OSError:
            pass

    # 9. backup do banco
    arqs = sorted(glob.glob(os.path.join(BACKUP_DIR, 'sistema_esc_*.db.gz')), key=os.path.getmtime)
    if not arqs:
        prob['backup'] = 'backup do banco não existe em %s' % BACKUP_DIR
    else:
        horas = (time.time() - os.path.getmtime(arqs[-1])) / 3600
        kb = os.path.getsize(arqs[-1]) / 1024
        if horas > BACKUP_LIMITE_H:
            prob['backup'] = 'backup do banco parado há %.0fh (último: %s)' % (horas, os.path.basename(arqs[-1]))
        elif kb < BACKUP_MIN_KB:
            prob['backup_tam'] = 'backup do banco veio pequeno demais (%.0f KB): pode estar vazio' % kb
    marca = (os.getenv('BACKUP_MARCA_DRIVE') or '').strip()
    if marca:
        if not os.path.exists(marca):
            prob['backup_fora'] = 'backup nunca foi enviado para fora do servidor'
        elif (time.time() - os.path.getmtime(marca)) / 3600 > BACKUP_LIMITE_H:
            prob['backup_fora'] = 'backup não sai do servidor há mais de %dh' % BACKUP_LIMITE_H

    # 10. disco
    try:
        total, usado, _ = shutil.disk_usage('/')
        if usado / total > 0.90:
            prob['disco'] = 'disco do servidor em %d%%' % (usado * 100 // total)
    except OSError:
        pass

    if not ENVIAR:
        log('(simulacao: WhatsApp, Google, Claude e Asaas nao consultados; servicos externos so com --enviar)')
        return prob

    # 4. WhatsApp
    try:
        import wa_dapi
        s = wa_dapi.status()
        if not s.get('connected'):
            prob['whatsapp'] = 'WhatsApp (D-API) desconectado: %s' % json.dumps(s, ensure_ascii=False)[:120]
    except Exception as e:
        prob['whatsapp'] = 'WhatsApp (D-API) não respondeu (%s)' % type(e).__name__

    # 5. Google
    token = (os.getenv('ESC_TOKEN_GOOGLE') or '/opt/escritorio/config/token.json').strip()
    if os.path.exists(token):
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            c = Credentials.from_authorized_user_file(token)
            c.refresh(Request())
        except Exception as e:
            prob['google'] = 'Google (Drive/Agenda) não autentica: %s' % str(e)[:140]

    # 6. Claude do servidor (sonda 3x/dia: e ele que costuma expirar em silencio)
    claude = (os.getenv('ESC_CLAUDE_BIN') or '').strip()
    if os.getenv('SENTINELA_CLAUDE') == '1' and claude and agora().hour in (7, 13, 19) and agora().minute < 30:
        rc, out = sh("echo 'Responda: OK' | env -u ANTHROPIC_API_KEY %s -p --model sonnet" % shlex.quote(claude),
                     timeout=150)
        if rc != 0 or 'OK' not in (out or ''):
            prob['claude_cli'] = ('Claude do servidor falhou (login expirado?): produção de peças e leitura de '
                                  'documentos param até refazer o login')

    # 8. Asaas
    if (os.getenv('ASAAS_API_TOKEN') or '').strip():
        try:
            import asaas_integration as az
            if not az._request('GET', '/myAccount'):
                prob['asaas'] = 'Asaas não responde ou a chave é inválida'
        except Exception as e:
            prob['asaas'] = 'Asaas não responde: %s' % str(e)[:120]
    return prob


# ------------------------------------------------------------------ main
def main():
    if '--rotinas' in sys.argv:
        ref = agora()
        rs = rotinas()
        print('%d rotina(s) %s (fonte: %s)' % (len(rs), 'lidas' if TODAS else 'ativas', rs[0]['fonte'] if rs else '-'))
        for r in rs:
            prox = r['agenda'].anteriores(ref, n=1)
            print('  - %-32s ultima esperada %s | log %s%s%s' % (
                r['nome'][:32], prox[0].strftime('%d/%m %H:%M') if prox else '?', r['log'] or '(sem log)',
                ' | IGNORADA' if r['nome'] in IGNORAR else (' | so erro' if r['nome'] in SILENCIOSAS else ''),
                ('\n      ' + r['descricao']) if r['descricao'] else ''))
        return

    st = QB.ler_json(STATE, {})
    ativos = st.get('problemas', {})
    fones = QB.destinos('SENTINELA_DESTINO')
    if TESTE:
        QB.enviar(fones, 'Sentinela das automações do sistema %s ativada. Se uma rotina, o WhatsApp, o Google, o '
                         'Asaas ou o servidor falharem, o aviso chega aqui, e um "normalizado" quando voltar. '
                         'Em dia bom, nenhuma mensagem.' % QB.NOME_CURTO, ENVIAR, 'sentinela')
    prob = checar()
    now = agora()
    novos, persistem, resolvidos = [], [], []
    for k, desc in prob.items():
        if k not in ativos:
            novos.append((k, desc))
        else:
            try:
                ultimo = datetime.fromisoformat(ativos[k]['last_alert'])
            except Exception:
                ultimo = now - timedelta(hours=REPETIR_H)
            if now - ultimo >= timedelta(hours=REPETIR_H):
                persistem.append((k, desc))
    for k in list(ativos):
        if k not in prob:
            resolvidos.append((k, ativos[k].get('desc', k)))
    log('problemas: %d | novos: %d | persistem (re-aviso): %d | resolvidos: %d'
        % (len(prob), len(novos), len(persistem), len(resolvidos)))
    for k, d in prob.items():
        log('  x %s: %s' % (k, d))

    msgs = []
    if novos or persistem:
        linhas = ['- %s' % d for _, d in novos] + ['- (ainda) %s' % d for _, d in persistem]
        msgs.append('*Sentinela: problema nas automações* (%s)\n\n%s\n\nO que continua funcionando segue normal. '
                    'Novo aviso a cada %dh enquanto persistir.' % (now.strftime('%d/%m %H:%M'), '\n'.join(linhas),
                                                                    REPETIR_H))
    if resolvidos:
        msgs.append('*Sentinela: normalizado* (%s)\n\n%s' % (now.strftime('%d/%m %H:%M'),
                                                             '\n'.join('- %s' % d for _, d in resolvidos)))
    for m in msgs:
        if not ENVIAR:
            log('[simulacao] enviaria:\n' + m)
        QB.enviar(fones, m, ENVIAR, 'sentinela')

    if not ENVIAR:
        log('(simulacao: estado nao gravado)')
        return
    novo = {}
    repetidos = {k for k, _ in persistem}
    for k, d in prob.items():
        if k in ativos and k not in repetidos:
            novo[k] = dict(ativos[k], desc=d)
        else:
            novo[k] = {'desc': d, 'first_seen': ativos.get(k, {}).get('first_seen', now.isoformat()),
                       'last_alert': now.isoformat()}
    QB.salvar_json(STATE, {'problemas': novo, 'ultima_rodada': now.isoformat()})
    url = (os.getenv('SENTINELA_HEARTBEAT_URL') or '').strip()
    if url:
        try:
            import requests
            requests.post(url, json={'nome': 'sentinela', 'escritorio': QB.NOME_CURTO,
                                     'info': {'problemas': list(prob), 'em': now.isoformat()}}, timeout=15)
        except Exception as e:
            log('heartbeat falhou: %s' % str(e)[:120])


if __name__ == '__main__':
    main()
