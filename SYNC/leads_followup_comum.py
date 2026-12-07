# -*- coding: utf-8 -*-
"""Pecas comuns dos robos de follow-up comercial (grupo A): recuperar_vacuo, varredura_sem_resposta,
ultimo_contato, fila_quentes_tarefas e relatorio_reaquecimento.

So LE configuracao: o config/.env (ESC_CONFIG_ENV), os nomes de quadro/coluna de
SISTEMA/backend/app/whatsapp/funis.py e as pessoas de SISTEMA/backend/app/juridico/equipe.json.
Nenhum nome, telefone ou id de pessoa fica escrito aqui.

Banco: ESC_DB, senao SISTEMA_DB, senao <raiz>/SISTEMA/backend/sistema_esc.db.
WhatsApp: sai SEMPRE pela D-API (SYNC/wa_dapi.py), importada so na hora de enviar; em simulacao
nada e importado nem chamado.
"""
import importlib.util
import os
import re
import sqlite3
import sys
import unicodedata
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
for _p in (HERE, os.path.join(RAIZ, 'INTEGRACOES')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from dotenv import load_dotenv
    load_dotenv(os.getenv('ESC_CONFIG_ENV') or os.path.join(RAIZ, 'config', '.env'))
except Exception:
    pass

DB = (os.getenv('ESC_DB') or os.getenv('SISTEMA_DB')
      or os.path.join(RAIZ, 'SISTEMA', 'backend', 'sistema_esc.db'))
BACKEND_APP = os.path.join(RAIZ, 'SISTEMA', 'backend', 'app')
BR = timezone(timedelta(hours=-3))


def utf8_stdout():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


def env(nome, padrao=''):
    return (os.getenv(nome) or padrao).strip()


def env_int(nome, padrao):
    v = env(nome)
    return int(v) if v.lstrip('-').isdigit() else padrao


def _modulo(caminho, nome):
    spec = importlib.util.spec_from_file_location(nome, caminho)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# funis.py so importa "os": carregar direto do arquivo nao puxa o pacote app (FastAPI, banco etc.)
FUNIS = _modulo(os.path.join(BACKEND_APP, 'whatsapp', 'funis.py'), 'funis_esc')


def equipe():
    """Modulo app/juridico/equipe.py (le equipe.json). None se nao carregar."""
    try:
        return _modulo(os.path.join(BACKEND_APP, 'juridico', 'equipe.py'), 'equipe_esc')
    except Exception:
        return None


def escritorio():
    """Nome curto do escritorio para as mensagens (config/.env)."""
    return env('ESCRITORIO_NOME_CURTO') or env('ESCRITORIO_NOME') or ''


# Quadros comerciais: Triagem + areas. Colunas que encerram o lead (nao ha follow-up nelas).
QUADROS_LEAD = (FUNIS.TRIAGEM,) + tuple(FUNIS.QUADROS_AREA)
COLUNAS_FECHADAS = (FUNIS.GANHO, FUNIS.DESQUALIFICADO, FUNIS.PERDIDO_SEM_RESPOSTA, FUNIS.PERDIDO_NAO_AGENDOU,
                    FUNIS.PERDIDO_NAO_PAGOU, FUNIS.PERDIDO_SEM_INTERESSE, FUNIS.PERDIDO,
                    FUNIS.DOCUMENTOS, FUNIS.CONTRATO, 'Fora das áreas')


def nome_quadro(pid):
    return FUNIS.NOME.get(pid, 'quadro %s' % pid)


# ----------------------------------------------------------------- banco
def con(escrita=False):
    if escrita:
        c = sqlite3.connect(DB, timeout=30)
    else:
        c = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True, timeout=30)
    c.execute('pragma busy_timeout=30000')
    c.row_factory = sqlite3.Row
    return c


def utc_agora():
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(sep=' ', timespec='seconds')


def br(ts):
    """'AAAA-MM-DD HH:MM:SS' (UTC, como o banco grava) -> datetime de Brasilia."""
    try:
        d = datetime.fromisoformat(str(ts).replace('T', ' ')[:19])
        return d.replace(tzinfo=timezone.utc).astimezone(BR)
    except Exception:
        return None


def horas_desde(ts):
    d = br(ts)
    return (datetime.now(BR) - d).total_seconds() / 3600 if d else None


def nota(c, conversa_id, texto, autor='automacao'):
    """Nota interna no card (aparece no chat do CRM, nao vai para o cliente)."""
    c.execute("insert into wa_mensagens (conversa_id, origem, autor, tipo, conteudo, midia_url, midia_drive, "
              "remote_id, criado_em) values (?, 'nota', ?, 'texto', ?, '', '', '', ?)",
              (conversa_id, autor, texto, utc_agora()))


def tels_de_clientes(c):
    """Final (8 digitos) dos telefones de quem ja e cliente: nunca recebe follow-up de lead."""
    out = set()
    try:
        for tel, cel in c.execute('select telefone, celular from jur_clientes'):
            for t in (tel, cel):
                if tel8(t):
                    out.add(tel8(t))
    except sqlite3.Error:
        pass
    return out


# ----------------------------------------------------------------- texto
def sem_acento(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    return ''.join(ch for ch in t if unicodedata.category(ch) != 'Mn')


def digitos(x):
    return ''.join(ch for ch in str(x or '') if ch.isdigit())


def tel8(t):
    return digitos(t)[-8:]


_TITULOS = {'dr', 'dra', 'doutor', 'doutora', 'sr', 'sra'}


def primeiro_nome(nome):
    """Primeiro nome utilizavel, capitalizado; vazio se o 'nome' for numero, @lid ou lixo."""
    n = str(nome or '').strip()
    if not n or '@' in n or digitos(n) == n.replace(' ', '').replace('+', ''):
        return ''
    n = re.split(r'\s[-–—|]\s', n)[0]
    toks = [t for t in re.sub(r'[^\wÀ-ÿ\s\'-]', ' ', n).split() if t]
    while toks and toks[0].lower().strip('.') in _TITULOS:
        toks.pop(0)
    p = toks[0] if toks else ''
    return p.capitalize() if len(p) > 2 and not p.isdigit() else ''


# ----------------------------------------------------------------- WhatsApp
def enviar_whatsapp(telefone, texto, enviar):
    """(ok, info). Com enviar=False so devolve (False, 'simulacao') e nao importa nada."""
    if not enviar:
        return False, 'simulacao'
    if not digitos(telefone):
        return False, 'sem telefone'
    try:
        import wa_dapi
        ok, info = wa_dapi.enviar_texto(telefone, texto)
        return bool(ok), str(info)[:160]
    except Exception as e:
        return False, str(e)[:160]


def dentro_da_janela(janela):
    h = datetime.now(BR).hour
    return janela[0] <= h < janela[1]


def janela_env(nome, padrao):
    v = env(nome)
    try:
        a, b = (int(x) for x in v.split('-')[:2])
        return a, b
    except Exception:
        return padrao
