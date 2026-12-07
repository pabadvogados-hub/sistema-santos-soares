# -*- coding: utf-8 -*-
"""Base comum dos relatorios e vigias de qualidade do Sistema (rotinas do grupo B).

Usado por: painel_fluxos, relatorio_diario, relatorio_termometro, relatorio_leads_aferido,
relatorio_qualidade_ligacoes, vigia_coluna_fantasma, sentinela_automacoes, alerta_git_backup.

O que fica aqui, num lugar so:
  - carga do config/.env (ESC_CONFIG_ENV, depois config/.env ao lado do repo, depois /opt/escritorio);
  - caminho do banco (SISTEMA_DB, ou ESC_DB, ou o padrao da VPS);
  - nomes de quadros e colunas lidos de SISTEMA/backend/app/whatsapp/funis.py (nada escrito a mao);
  - equipe lida de SISTEMA/backend/app/juridico/equipe.json (titular = papel 'titular');
  - destinatario dos relatorios: a variavel propria de cada rotina e, se vazia, o telefone da
    titular (ADVOGADA_RESPONSAVEL_TEL). Sem nenhum dos dois, a rotina so imprime;
  - envio de WhatsApp pelo numero oficial (wa_dapi), SEMPRE simulado quando a rotina nao recebeu
    a flag de envio ou quando ESC_SIMULAR=1 esta no ambiente.
"""
import importlib.util
import json
import os
import re
import sqlite3
import sys
import unicodedata
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(HERE)
BACKEND = os.path.join(RAIZ, 'SISTEMA', 'backend')
for _p in (HERE, os.path.join(RAIZ, 'INTEGRACOES'), BACKEND,
           '/opt/escritorio/SYNC', '/opt/escritorio/INTEGRACOES', '/opt/escritorio/SISTEMA/backend'):
    if _p not in sys.path and os.path.isdir(_p):
        sys.path.append(_p)

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

try:
    from dotenv import load_dotenv
    for _env in (os.getenv('ESC_CONFIG_ENV'), os.path.join(RAIZ, 'config', '.env'),
                 '/opt/escritorio/config/.env'):
        if _env and os.path.exists(_env):
            load_dotenv(_env, override=False)
except ImportError:
    pass

DB = os.getenv('SISTEMA_DB') or os.getenv('ESC_DB') or '/opt/escritorio/SISTEMA/backend/sistema_esc.db'
NOME_CURTO = (os.getenv('ESCRITORIO_NOME_CURTO') or os.getenv('ESCRITORIO_NOME') or 'Escritório').strip()
SIMULAR_FORCADO = (os.getenv('ESC_SIMULAR') or '').strip() in ('1', 'true', 'sim')


# ------------------------------------------------------------------ tempo
def agora_br():
    """Horario de Brasilia sem depender de tzdata (o banco grava em UTC)."""
    return datetime.utcnow() - timedelta(hours=3)


def br(valor):
    """Texto de data UTC do banco -> datetime de Brasilia (None se nao der)."""
    try:
        return datetime.strptime(str(valor)[:19].replace('T', ' '), '%Y-%m-%d %H:%M:%S') - timedelta(hours=3)
    except Exception:
        return None


def ddmm(iso):
    s = str(iso or '')
    return '%s/%s' % (s[8:10], s[5:7]) if len(s) >= 10 else ''


# ------------------------------------------------------------------ texto
def sem_acento(t):
    return ''.join(c for c in unicodedata.normalize('NFD', (t or '').lower()) if unicodedata.category(c) != 'Mn')


def so_digitos(t):
    return ''.join(c for c in str(t or '') if c.isdigit())


def tel8(t):
    return so_digitos(t)[-8:]


def brl(v):
    return ('R$ %s' % format(float(v or 0), ',.2f')).replace(',', 'X').replace('.', ',').replace('X', '.')


# ------------------------------------------------------------------ json
def ler_json(path, padrao):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return padrao


def salvar_json(path, dados):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ------------------------------------------------------------------ banco
def conectar(leitura=True):
    if leitura:
        con = sqlite3.connect('file:%s?mode=ro' % DB, uri=True, timeout=20)
    else:
        con = sqlite3.connect(DB, timeout=20)
    con.execute('pragma busy_timeout=8000')
    return con


def tem_tabela(con, nome):
    return bool(con.execute("select 1 from sqlite_master where type='table' and name=?", (nome,)).fetchone())


def sufixos_clientes(con):
    """{ultimos 8 digitos: nome} de quem ja e cliente (jur_clientes). Vazio se a tabela nao existe."""
    out = {}
    if not tem_tabela(con, 'jur_clientes'):
        return out
    for nome, t1, t2 in con.execute("select nome, coalesce(telefone,''), coalesce(celular,'') from jur_clientes"):
        for t in (t1, t2):
            if len(so_digitos(t)) >= 8:
                out[tel8(t)] = nome
    return out


# ------------------------------------------------------------------ funis (quadros e colunas)
_FUNIS = None


def funis():
    """O funis.py do backend, carregado pelo caminho (nao importa o pacote app.whatsapp inteiro)."""
    global _FUNIS
    if _FUNIS is None:
        for base in (BACKEND, '/opt/escritorio/SISTEMA/backend'):
            arq = os.path.join(base, 'app', 'whatsapp', 'funis.py')
            if os.path.exists(arq):
                spec = importlib.util.spec_from_file_location('funis_escritorio', arq)
                _FUNIS = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(_FUNIS)
                break
        else:
            raise RuntimeError('funis.py nao encontrado em SISTEMA/backend/app/whatsapp')
    return _FUNIS


def quadros_de_lead():
    """Quadros onde mora o lead comercial: Triagem + quadros das areas."""
    F = funis()
    return (F.TRIAGEM,) + tuple(F.QUADROS_AREA)


def colunas_fechadas():
    """Colunas em que o card deixou de ser lead em aberto: perdas, desqualificado e o que ja virou contrato."""
    F = funis()
    return tuple(F.MOTIVO_PERDA) + (F.DOCUMENTOS, F.CONTRATO, F.GANHO, 'Fora das áreas')


def colunas_de_entrada():
    """Colunas em que o lead ainda nao foi trabalhado pela equipe."""
    F = funis()
    return (F.CAIXA, F.EM_TRIAGEM, F.AGUARDANDO_DRA, F.QUENTE, 'Área a definir')


# ------------------------------------------------------------------ equipe
def equipe():
    """equipe.json do juridico, com ESC_USUARIO_<CHAVE>_ID do .env sobrescrevendo o id."""
    for base in (BACKEND, '/opt/escritorio/SISTEMA/backend'):
        arq = os.path.join(base, 'app', 'juridico', 'equipe.json')
        if os.path.exists(arq):
            d = ler_json(arq, {})
            for chave, p in (d.get('pessoas') or {}).items():
                env = os.getenv('ESC_USUARIO_%s_ID' % chave.upper())
                if env and env.isdigit():
                    p['id'] = int(env)
            return d
    return {'pessoas': {}, 'papeis': {}}


def pessoa_do_papel(papel):
    d = equipe()
    chave = (d.get('papeis') or {}).get(papel) or papel
    p = dict((d.get('pessoas') or {}).get(chave) or {})
    p.setdefault('nome', '')
    p.setdefault('id', None)
    return p


def titular():
    return pessoa_do_papel('titular')


def tratamento_titular():
    """'Dr. João Pedro Soares' a partir de 'Dr. João Pedro Silveira Soares' (equipe.json)."""
    nome = (titular().get('nome') or '').split()
    if not nome:
        return 'Doutora'
    if nome[0].lower().startswith(('dr.', 'dra.', 'dr', 'dra')) and len(nome) > 1:
        return '%s %s' % (nome[0], nome[1])
    return nome[0]


# ------------------------------------------------------------------ destino e envio
def destinos(*variaveis):
    """Telefones das variaveis dadas (a primeira preenchida vale); sem nenhuma, o da titular."""
    for v in variaveis + ('ADVOGADA_RESPONSAVEL_TEL',):
        bruto = (os.getenv(v) or '').strip()
        if bruto:
            out = []
            for t in bruto.split(','):
                d = so_digitos(t)
                if len(d) >= 10 and d not in out:
                    out.append(d)
            if out:
                return out
    return []


def enviar(fones, texto, enviar_de_verdade=False, rotulo='WhatsApp'):
    """Manda o texto para cada telefone. Sem enviar_de_verdade (ou com ESC_SIMULAR=1) so imprime.
    Devolve quantos envios deram certo (na simulacao, conta como certo)."""
    fones = [f for f in (fones or []) if f]
    if not fones:
        print('[%s] sem destinatario configurado (variavel da rotina ou ADVOGADA_RESPONSAVEL_TEL): nada enviado'
              % rotulo)
        return 0
    if not enviar_de_verdade or SIMULAR_FORCADO:
        for f in fones:
            print('[simulacao] %s para %s***%s (%d caracteres): nada enviado' % (rotulo, f[:4], f[-2:], len(texto)))
        return len(fones)
    import time
    import wa_dapi  # saida unica de WhatsApp (D-API); so carregado quando vai enviar de verdade
    ok_total = 0
    for i, f in enumerate(fones):
        if i:
            time.sleep(20)   # teto de 3 mensagens por minuto por numero
        try:
            ok, info = wa_dapi.enviar_texto(f, texto)
        except Exception as e:
            ok, info = False, {'erro': str(e)[:160]}
        print('[%s] %s***%s: %s' % (rotulo, f[:4], f[-2:], 'OK' if ok else 'FALHOU %s' % str(info)[:160]))
        ok_total += 1 if ok else 0
    return ok_total


def quer_enviar(argv=None, flags=('--enviar',)):
    argv = sys.argv if argv is None else argv
    return any(f in argv for f in flags) and '--simular' not in argv and not SIMULAR_FORCADO


def limpar_whatsapp(t):
    """Tira *negrito* e _italico_ do WhatsApp (para texto que vai para tela ou HTML)."""
    t = re.sub(r'\*([^*\n]+)\*', r'\1', t or '')
    return re.sub(r'(^|\s)_([^_\n]+)_(?=\s|$)', r'\1\2', t, flags=re.M)
