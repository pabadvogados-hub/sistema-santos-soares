# -*- coding: utf-8 -*-
"""Licoes da conferencia pela Lua, com a moderacao da advogada titular.

A equipe aponta a Lua quando uma publicacao foi tratada errado; a Lua registra a licao aqui (`propor`), e cada licao
abre uma tarefa PRIVADA da titular (papel 'titular' da juridico/equipe.json), so com o link. So ela decide: aprovada, a
licao entra na memoria de conferencia (leitura das publicacoes e analise) pelo arquivo ARQUIVO; recusada, fica so no
historico. Nada entra em memoria sem o clique dela.

Cuidados: datas viram "[data]" (o fatal nunca passa por aqui), caracteres invisiveis saem, a decisao confere o status
no proprio UPDATE (duas abas), o arquivo e gravado ANTES do commit (falhou, nada muda) e o bloco tem teto, guardando as
licoes mais recentes.
"""
import datetime as _dt
import os
import re
import tempfile
import time
import unicodedata
from pathlib import Path

from . import papeis as PAP
from .controladoria_motor import feriados as FER
from .juridico import equipe as _EQ

# o arquivo que a leitura das publicacoes (sugestao_leitura.memoria) le; fora do git (dados do escritorio)
ARQUIVO = os.environ.get('LICOES_CONFERENCIA_ARQUIVO') or str(Path(__file__).resolve().parents[1] / 'dados'
                                                              / 'licoes_conferencia_aprovadas.md')


def _link(lid):
    try:
        from .config import settings
        dom = (settings.ESCRITORIO_DOMINIO or '').strip().rstrip('/')
    except Exception:
        dom = ''
    return ('https://%s' % dom if dom and '://' not in dom else dom) + '/intimacoes?licao=%d' % lid


def _uf():
    try:
        from .config import settings
        return settings.ESCRITORIO_UF or ''
    except Exception:
        return ''
TETO_TEXTO = 600            # por licao (a tela limita a caixa ao mesmo tamanho)
TETO_MEMORIA = 15000        # bloco inteiro: as mais recentes ficam, as mais antigas saem do corte

_DATA = re.compile(r'\b\d{4}-\d{1,2}-\d{1,2}\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b')


class JaDecidida(Exception):
    """A licao nao esta mais pendente: a rota devolve 409."""


class MemoriaIndisponivel(Exception):
    """Nao deu para gravar o arquivo das licoes: a decisao nao vale e nada muda (a rota devolve 500 com o motivo)."""


def garantir(c):
    c.execute('CREATE TABLE IF NOT EXISTS intim_licoes (id INTEGER PRIMARY KEY AUTOINCREMENT, licao TEXT, chave TEXT, '
              'o_certo TEXT, o_que_o_sistema_fez TEXT, processo TEXT, intimacao_id INTEGER, por_uid INTEGER, por TEXT, '
              "status TEXT DEFAULT 'pendente', texto_final TEXT, motor INTEGER DEFAULT 0, motivo TEXT, decidido_em REAL, "
              'tarefa_id INTEGER, criado_em REAL)')


def _chave(t):
    return re.sub(r'\W+', ' ', str(t or '').lower()).strip()


def _limpo(t, teto):
    """Sem caracteres invisiveis (formatacao Unicode, tags, bidi) e com as datas trocadas por [data]."""
    s = ''.join(ch for ch in str(t or '') if unicodedata.category(ch) not in ('Cf', 'Co', 'Cs'))
    s = _DATA.sub('[data]', s)
    return ' '.join(s.split())[:teto]


def _hoje():
    return (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(hours=3)).date().isoformat()


def _cols(c, tabela):
    return {r[1] for r in c.execute('PRAGMA table_info(%s)' % tabela)}


def propor(c, por_uid, por_nome, licao, o_certo='', o_que_o_sistema_fez='', processo='', intimacao_id=None, hoje=None):
    """Registra a licao e abre a tarefa da titular. Licao igual ainda pendente devolve a mesma, sem outra tarefa."""
    garantir(c)
    licao = _limpo(licao, TETO_TEXTO)
    if len(licao) < 15:
        raise ValueError('Escreva a lição numa frase completa (o que o sistema deve fazer daqui para frente).')
    chave = _chave(licao)
    ja = c.execute("SELECT id, tarefa_id FROM intim_licoes WHERE chave=? AND status='pendente'", (chave,)).fetchone()
    if ja:
        return {'registrada': ja[0], 'tarefa': ja[1], 'ja_estava': True,
                'diga': 'Essa lição já estava anotada para a advogada aprovar.'}
    agora = time.time()
    o_certo, fez = _limpo(o_certo, TETO_TEXTO), _limpo(o_que_o_sistema_fez, TETO_TEXTO)
    processo = re.sub(r'[^\d.\-]', '', str(processo or ''))[:30]
    cur = c.execute('INSERT INTO intim_licoes (licao, chave, o_certo, o_que_o_sistema_fez, processo, intimacao_id, por_uid, '
                    'por, criado_em) VALUES (?,?,?,?,?,?,?,?,?)',
                    (licao, chave, o_certo, fez, processo, intimacao_id, por_uid, _limpo(por_nome, 80), agora))
    lid = cur.lastrowid
    dia = FER.proximo_dia_util(_dt.date.fromisoformat(hoje or _hoje()), _uf(), incluir_hoje=True).isoformat()
    # so o link: o texto fica na tela que so a titular abre (a descricao da tarefa aparece no modulo Tarefas)
    desc = ('Há uma lição da conferência de intimações esperando a sua decisão (aprovar, editar ou recusar): %s\n\n'
            'A tarefa se conclui sozinha quando a senhora decidir.' % _link(lid))
    campos = ['tipo', 'titulo', 'descricao', 'data', 'prioridade', 'status', 'origem', 'origem_ref', 'criado_por',
              'criado_em', 'atualizado_em']
    valores = ['REVISAO', 'APROVAR LIÇÃO DA LUA (nº %d)' % lid, desc, dia, 'normal', 'aberta', 'licao_lua',
               'licao:%d' % lid, 'Lua', agora, agora]
    if 'privada' in _cols(c, 'tarefas'):
        campos.append('privada')
        valores.append(1)
    tid = c.execute('INSERT INTO tarefas (%s) VALUES (%s)' % (', '.join(campos), ', '.join('?' * len(campos))),
                    valores).lastrowid
    tit = _EQ.pessoa_do_papel('titular')
    c.execute('INSERT INTO tarefa_responsaveis (tarefa_id, usuario_id, nome, importante, urgente) VALUES (?,?,?,0,0)',
              (tid, tit.get('id'), tit.get('nome') or 'Titular'))
    c.execute('UPDATE intim_licoes SET tarefa_id=? WHERE id=?', (tid, lid))
    c.commit()
    return {'registrada': lid, 'tarefa': tid,
            'diga': 'Anotei a lição para a advogada aprovar. Só depois da aprovação dela ela vira regra da conferência.'}


_CAMPOS = ('id, licao, o_certo, o_que_o_sistema_fez, processo, intimacao_id, por, status, texto_final, motor, motivo, '
           'decidido_em, tarefa_id, criado_em')


def _linha(r):
    return dict(zip([x.strip() for x in _CAMPOS.split(',')], tuple(r)))


def listar(c, usuario_id):
    if not PAP.modera(usuario_id):
        raise PermissionError('Só a advogada titular modera as lições da conferência.')
    garantir(c)
    pend = c.execute("SELECT %s FROM intim_licoes WHERE status='pendente' ORDER BY id" % _CAMPOS).fetchall()
    dec = c.execute("SELECT %s FROM intim_licoes WHERE status!='pendente' ORDER BY decidido_em DESC LIMIT 20" % _CAMPOS).fetchall()
    return {'pendentes': [_linha(r) for r in pend], 'decididas': [_linha(r) for r in dec]}


def decidir(c, licao_id, decisao, usuario_id, texto=None, motor=False, motivo=None):
    if not PAP.modera(usuario_id):
        raise PermissionError('Só a advogada titular decide as lições da conferência.')
    if decisao not in ('aprovar', 'recusar'):
        raise ValueError('decisão: aprovar ou recusar')
    garantir(c)
    r = c.execute('SELECT status, licao, tarefa_id FROM intim_licoes WHERE id=?', (licao_id,)).fetchone()
    if not r:
        raise KeyError('lição não encontrada')
    if r[0] != 'pendente':
        raise JaDecidida('Essa lição já foi decidida.')
    status = 'aprovada' if decisao == 'aprovar' else 'recusada'
    final = None
    if status == 'aprovada':
        final = _limpo(texto, TETO_TEXTO) if texto is not None else r[1]
        if len(final) < 15:
            raise ValueError('O texto da lição ficou vazio ou curto demais para aprovar.')
    agora = time.time()
    # o status e conferido de novo no proprio UPDATE: a segunda aba que leu "pendente" nao grava por cima
    cur = c.execute("UPDATE intim_licoes SET status=?, texto_final=?, motor=?, motivo=?, decidido_em=? "
                    "WHERE id=? AND status='pendente'",
                    (status, final, 1 if (motor and status == 'aprovada') else 0, _limpo(motivo, 300) or None, agora,
                     licao_id))
    if cur.rowcount != 1:
        c.rollback()
        raise JaDecidida('Essa lição já foi decidida.')
    if r[2]:
        c.execute("UPDATE tarefas SET status='concluida', concluida_em=?, atualizado_em=? WHERE id=? AND status='aberta'",
                  (agora, agora, r[2]))
        c.execute('UPDATE tarefa_responsaveis SET concluido_em=? WHERE tarefa_id=? AND concluido_em IS NULL', (agora, r[2]))
    try:
        gravar_arquivo(c)              # antes do commit: se o arquivo nao grava, a decisao nao vale
    except OSError as e:
        c.rollback()
        raise MemoriaIndisponivel('Não consegui gravar a memória das lições (%s). Nada mudou; tente de novo.'
                                  % e.__class__.__name__)
    c.commit()
    return {'id': licao_id, 'status': status, 'texto_final': final}


def gravar_arquivo(c):
    """Regrava o arquivo inteiro com as licoes aprovadas (idempotente), das mais recentes para tras ate o teto, em
    ordem de aprovacao. Arquivo temporario proprio na mesma pasta e troca atomica."""
    linhas = c.execute("SELECT texto_final, decidido_em FROM intim_licoes WHERE status='aprovada' AND texto_final IS NOT NULL "
                       "ORDER BY decidido_em DESC, id DESC").fetchall()
    escolhidas, total = [], 0
    for t, q in linhas:
        item = '- %s (aprovada em %s)\n' % (t, time.strftime('%d/%m/%Y', time.gmtime(float(q) - 3 * 3600)))
        if total + len(item) > TETO_MEMORIA:
            break
        escolhidas.append(item)
        total += len(item)
    corpo = ''.join(reversed(escolhidas))
    pasta = os.path.dirname(ARQUIVO) or '.'
    os.makedirs(pasta, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.licoes_', suffix='.tmp', dir=pasta)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            fh.write(corpo)
        os.chmod(tmp, 0o644)
        os.replace(tmp, ARQUIVO)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def texto_memoria():
    """As licoes aprovadas, como entram na memoria de conferencia. Sem arquivo: vazio. Nunca passa do teto."""
    try:
        with open(ARQUIVO, encoding='utf-8') as fh:
            return fh.read().strip()[-TETO_MEMORIA:]
    except OSError:
        return ''


def para_o_motor(c):
    """As aprovadas que a titular marcou como erro de regra: a correcao vai para o motor, com teste."""
    garantir(c)
    return [_linha(r) for r in c.execute("SELECT %s FROM intim_licoes WHERE status='aprovada' AND motor=1 ORDER BY id" % _CAMPOS)]
