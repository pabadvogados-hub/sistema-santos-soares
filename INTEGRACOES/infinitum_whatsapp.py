# -*- coding: utf-8 -*-
"""Canal de WhatsApp pelo INFINITUM (ATENDIMENTO_CANAL=infinitum, padrao).

A linha de WhatsApp da advogada esta conectada no Infinitum (Atendimento). A API PUBLICA do Infinitum
NAO tem rota de WhatsApp, conversa, mensagem nem webhook (docs.infinitum.app.br, 61 rotas, conferido em
25/11/2026). Por isso o canal usa o que a TELA oferece sem codigo, ligado ao card do contato:

  CHEGADA  automacao nativa do POP de atendimento:
             "Sempre que: Mensagem no WhatsApp"  ->  "Faca isso: Atualize um campo" (WA_MENSAGEM = mensagem)
           integracao nativa do mesmo POP (Navegacao > Integracoes > Enviar Webhook):
             "Campo atualizado" (WA_MENSAGEM)  ->  POST https://<sistema>/api/infinitum/webhook/<segredo>
           -> nosso webhook le o card (GET /cards/{id}), pega telefone e mensagem, e o atendente responde.
  SAIDA    nosso sistema grava a resposta no card (PUT com merge): WA_RESPOSTA = texto, WA_ENVIO_ID = id novo
           automacao nativa: "Sempre que: Campo atualizado (WA_ENVIO_ID)" -> "Envie WhatsApp da organizacao"
             com a mensagem = variavel do campo WA_RESPOSTA.
           O WA_ENVIO_ID muda a cada envio: assim duas respostas iguais seguidas tambem disparam.

O QUE AINDA DEPENDE DE TESTE COM O TOKEN E A TELA DELA (ver docs/INFINITUM_ATENDIMENTO_E_GESTAO.md):
  - se "Atualize um campo" aceita a variavel da mensagem recebida;
  - se "Envie WhatsApp da organizacao" aceita a variavel de um campo do card no texto;
  - o formato exato do corpo do webhook (o leitor abaixo aceita varios formatos e sempre rele o card).
"Entregue" aqui = gravado no card; quem manda pelo WhatsApp e a automacao nativa.

Campos do POP de atendimento (INFINITUM_CAMPO_<APELIDO>, uuid do pop-field):
  WA_TELEFONE (telefone do contato), WA_MENSAGEM (ultima mensagem recebida), WA_MENSAGEM_ID (opcional:
  id/horario da mensagem, melhora a deduplicacao), WA_RESPOSTA (texto a enviar), WA_ENVIO_ID (gatilho),
  WA_PENDENTE (opcional: espelho do que esta aguardando aprovacao da advogada).
Outras variaveis: ATENDIMENTO_CANAL (infinitum|dapi), INFINITUM_POP_ATENDIMENTO, INFINITUM_WEBHOOK_SECRET.
"""
import hashlib
import os
import re
import sqlite3
import sys
import threading
import time
from functools import wraps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import escritorio_config as _CFG  # noqa: E402
import infinitum as I  # noqa: E402

PREFIXO = 'infinitum:'           # wa_numeros.zapi_instance do numero que e o canal Infinitum
JANELA_REPETIDA = 30 * 60        # mesma mensagem no mesmo card dentro disso = evento repetido
ESTADO_PADRAO = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'SISTEMA', 'backend',
                             'infinitum_atendimento.db')

CAMPOS_WA = {
    'WA_TELEFONE': 'telefone do contato no card de atendimento',
    'WA_MENSAGEM': 'ultima mensagem recebida (gravada pela automacao nativa)',
    'WA_MENSAGEM_ID': 'opcional: id/horario da mensagem recebida (deduplicacao)',
    'WA_RESPOSTA': 'texto que o sistema quer enviar',
    'WA_ENVIO_ID': 'gatilho do envio: muda a cada resposta',
    'WA_PENDENTE': 'opcional: o que aguarda aprovacao da advogada',
}
I.CAMPOS.update(CAMPOS_WA)


def _v(nome, padrao=''):
    return _CFG.valor(nome, padrao)


def canal():
    """'infinitum' (padrao) ou 'dapi'."""
    c = (_v('ATENDIMENTO_CANAL') or 'infinitum').strip().lower()
    return c if c in ('infinitum', 'dapi') else 'infinitum'


def eh_infinitum(numero) -> bool:
    return str(getattr(numero, 'zapi_instance', '') or '').startswith(PREFIXO)


def so_digitos(t):
    return re.sub(r'\D', '', str(t or ''))


def tel_norm(t):
    d = so_digitos(t)
    if len(d) in (10, 11):
        d = '55' + d
    return d


def mesmo_telefone(a, b) -> bool:
    """Compara telefones com e sem 55 e com e sem o nono digito."""
    da, db = so_digitos(a), so_digitos(b)
    if not da or not db:
        return False
    da = da[2:] if len(da) >= 12 and da.startswith('55') else da
    db = db[2:] if len(db) >= 12 and db.startswith('55') else db
    if da == db:
        return True
    if len(da) == 11 and len(db) == 10:
        return da[:2] + da[3:] == db
    if len(db) == 11 and len(da) == 10:
        return db[:2] + db[3:] == da
    return False


# ---------------------------------------------------------------- estado local
def _travado(f):
    """O webhook roda em threads (asyncio.to_thread): uma conexao, uma trava."""
    @wraps(f)
    def _f(self, *a, **k):
        with self._trava:
            return f(self, *a, **k)
    return _f


class Estado:
    def __init__(self, caminho=None):
        self.caminho = caminho or _v('INFINITUM_ESTADO_DB') or ESTADO_PADRAO
        self._trava = threading.RLock()
        self.con = sqlite3.connect(self.caminho, timeout=30, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS inf_contatos(telefone TEXT PRIMARY KEY, card_id TEXT, nome TEXT,
                ultima_hash TEXT, ultima_em REAL, atualizado REAL);
            CREATE TABLE IF NOT EXISTS inf_eventos(chave TEXT PRIMARY KEY, criado REAL);
            CREATE TABLE IF NOT EXISTS inf_envios(envio_id TEXT PRIMARY KEY, card_id TEXT, telefone TEXT,
                texto TEXT, criado REAL);
        """)

    @_travado
    def card_do_telefone(self, telefone):
        for r in self.con.execute('SELECT * FROM inf_contatos'):
            if mesmo_telefone(r['telefone'], telefone):
                return r['card_id']
        return None

    @_travado
    def contato(self, telefone):
        for r in self.con.execute('SELECT * FROM inf_contatos'):
            if mesmo_telefone(r['telefone'], telefone):
                return r
        return None

    @_travado
    def guardar_contato(self, telefone, card_id, nome=''):
        atual = self.contato(telefone)
        tel = atual['telefone'] if atual else tel_norm(telefone)
        self.con.execute('INSERT OR REPLACE INTO inf_contatos VALUES(?,?,?,?,?,?)',
                         (tel, card_id, nome or (atual['nome'] if atual else ''),
                          atual['ultima_hash'] if atual else None, atual['ultima_em'] if atual else None, time.time()))
        self.con.commit()

    @_travado
    def ja_processado(self, chave, telefone, hash_texto, agora=None):
        """True se o evento ja foi tratado (mesma chave, ou mesma mensagem do mesmo contato ha pouco)."""
        agora = agora or time.time()
        if self.con.execute('SELECT 1 FROM inf_eventos WHERE chave=?', (chave,)).fetchone():
            return True
        c = self.contato(telefone)
        if c and c['ultima_hash'] == hash_texto and c['ultima_em'] and agora - c['ultima_em'] < JANELA_REPETIDA:
            return True
        return False

    @_travado
    def marcar_processado(self, chave, telefone, hash_texto, agora=None):
        agora = agora or time.time()
        self.con.execute('INSERT OR IGNORE INTO inf_eventos VALUES(?,?)', (chave, agora))
        c = self.contato(telefone)
        if c:
            self.con.execute('UPDATE inf_contatos SET ultima_hash=?, ultima_em=? WHERE telefone=?',
                             (hash_texto, agora, c['telefone']))
        self.con.commit()

    @_travado
    def visto(self, chave):
        return self.con.execute('SELECT 1 FROM inf_eventos WHERE chave=?', (chave,)).fetchone() is not None

    @_travado
    def registrar_envio(self, envio_id, card_id, telefone, texto):
        self.con.execute('INSERT OR REPLACE INTO inf_envios VALUES(?,?,?,?,?)',
                         (envio_id, card_id, tel_norm(telefone), texto, time.time()))
        self.con.commit()


_ESTADO = None


def estado():
    global _ESTADO
    if _ESTADO is None:
        _ESTADO = Estado()
    return _ESTADO


# ---------------------------------------------------------------- configuracao
def faltando_envio(cli=None):
    cli = cli or I.cliente()
    falta = [n for n, v in (('INFINITUM_PUBLIC_TOKEN', cli.token), ('INFINITUM_ORG_ID', cli.org),
                            ('INFINITUM_POP_ATENDIMENTO', _v('INFINITUM_POP_ATENDIMENTO')),
                            ('INFINITUM_CAMPO_WA_RESPOSTA', I.campo('WA_RESPOSTA')),
                            ('INFINITUM_CAMPO_WA_ENVIO_ID', I.campo('WA_ENVIO_ID'))) if not v]
    return falta


def novo_envio_id(card_id, texto):
    h = hashlib.sha1(('%s|%s|%s' % (card_id, texto, time.time())).encode('utf-8')).hexdigest()[:10]
    return 'env-%d-%s' % (int(time.time() * 1000), h)


def valores_envio(texto, envio_id):
    """O que vai no PUT do card (por uuid de campo) para a automacao nativa mandar o WhatsApp."""
    return {I.campo('WA_RESPOSTA'): texto, I.campo('WA_ENVIO_ID'): envio_id}


# ---------------------------------------------------------------- card do contato
def achar_card(telefone, cli=None, est=None):
    """Card do contato no POP de atendimento: primeiro o cache local, depois varre o POP pelo WA_TELEFONE."""
    cli, est = cli or I.cliente(), est or estado()
    card = est.card_do_telefone(telefone)
    if card:
        return card
    pop, uuid = _v('INFINITUM_POP_ATENDIMENTO'), I.campo('WA_TELEFONE')
    if not (pop and uuid):
        return None
    for c in cli.cards(pop):
        if mesmo_telefone(cli.valores(c).get(uuid), telefone):
            est.guardar_contato(telefone, c.get('id'), c.get('title') or '')
            return c.get('id')
    return None


# ---------------------------------------------------------------- envio
def _assinar(texto, remetente):
    nome = str(remetente or '').strip()
    if not nome or str(texto).lstrip().startswith('*%s' % nome):
        return texto
    return '*%s:*\n%s' % (nome, texto)


def enviar_texto(numero, telefone, mensagem, remetente=None, card_id=None, cli=None, est=None):
    """Mesma assinatura do zapi.enviar_texto: devolve (ok, info). ok = gravado no card para a automacao
    nativa enviar; info = envio_id (ou o motivo da falha)."""
    texto = _assinar(str(mensagem or '').strip(), remetente)
    if not texto:
        return False, 'texto vazio'
    cli, est = cli or I.cliente(), est or estado()
    falta = faltando_envio(cli)
    if falta:
        return False, 'canal Infinitum nao configurado: falta %s' % ', '.join(falta)
    try:
        card = card_id or achar_card(telefone, cli, est)
    except I.InfinitumErro as e:
        return False, str(e)
    if not card:
        return False, 'contato %s sem card no POP de atendimento do Infinitum' % tel_norm(telefone)
    envio_id = novo_envio_id(card, texto)
    try:
        cli.atualizar_valores(card, valores_envio(texto, envio_id))
    except I.InfinitumErro as e:
        return False, str(e)
    est.registrar_envio(envio_id, card, telefone, texto)
    return True, envio_id


def espelhar_pendente(card_id, texto, cli=None):
    """Opcional: mostra no card o que esta aguardando aprovacao (campo WA_PENDENTE). Melhor esforco."""
    uuid = I.campo('WA_PENDENTE')
    if not (uuid and card_id):
        return False
    try:
        (cli or I.cliente()).atualizar_valores(card_id, {uuid: texto[:4000]})
        return True
    except I.InfinitumErro:
        return False


def enviar_aviso(telefone, texto, cli=None, est=None):
    """Aviso dos robos (resumo diario, alerta de aprovacao) pelo canal escolhido.
    infinitum: grava no card do telefone; sem card, vira TAREFA para INFINITUM_RESPONSAVEL_ID (ela ve no
    Infinitum). dapi: numero oficial pela D-API (SYNC/wa_dapi.py)."""
    if canal() == 'dapi':
        try:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'SYNC'))
            import wa_dapi
            ok, info = wa_dapi.enviar_texto(telefone, texto)
            return ok, {'via': 'dapi', 'info': info}
        except Exception as e:  # noqa: BLE001
            return False, {'via': 'dapi', 'info': e.__class__.__name__}
    cli = cli or I.cliente()
    ok, info = (enviar_texto(None, telefone, texto, cli=cli, est=est) if telefone else (False, 'sem telefone'))
    if ok:
        return True, {'via': 'infinitum_card', 'info': info}
    if not (cli.token and cli.org):
        return False, {'via': 'infinitum', 'info': info}
    try:
        t = cli.criar_tarefa_org(str(texto).split('\n')[0][:120] or 'Aviso do sistema', None, descricao=texto,
                                 prioridade='high')
        return True, {'via': 'infinitum_tarefa', 'info': t.get('id'), 'motivo_card': info}
    except I.InfinitumErro as e:
        return False, {'via': 'infinitum', 'info': '%s / tarefa: %s' % (info, e)}


# ---------------------------------------------------------------- chegada (webhook)
_CHAVES_CARD = ('card_id', 'cardId', 'cardID', 'pop_card_id')
_CHAVES_TEXTO = ('mensagem', 'message', 'text', 'texto', 'body', 'conteudo', 'content')
_CHAVES_TEL = ('telefone', 'phone', 'from', 'whatsapp', 'contato_telefone', 'numero')
_CHAVES_MSGID = ('message_id', 'messageId', 'mensagem_id', 'wamid')


def _procurar(obj, chaves, prof=0):
    """Primeiro valor (str/num) cujo nome esta em `chaves`, em qualquer nivel do JSON."""
    if prof > 6:
        return None
    if isinstance(obj, dict):
        for k in chaves:
            v = obj.get(k)
            if isinstance(v, (str, int)) and str(v).strip():
                return str(v).strip()
        for v in obj.values():
            r = _procurar(v, chaves, prof + 1)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _procurar(v, chaves, prof + 1)
            if r:
                return r
    return None


def _id_sob(obj, nome, prof=0):
    """id de um objeto chamado `nome` em qualquer nivel: {"data": {"card": {"id": ...}}}."""
    if prof > 6:
        return None
    if isinstance(obj, dict):
        sub = obj.get(nome)
        if isinstance(sub, dict) and sub.get('id'):
            return str(sub['id'])
        for v in obj.values():
            r = _id_sob(v, nome, prof + 1)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _id_sob(v, nome, prof + 1)
            if r:
                return r
    return None


def _card_id(payload):
    """Ordem: card_id/cardId explicito > objeto "card" > objeto "data"/"payload" > id da raiz."""
    cid = _procurar(payload, _CHAVES_CARD) or _id_sob(payload, 'card')
    if cid:
        return cid
    for k in ('data', 'payload'):
        sub = payload.get(k) if isinstance(payload, dict) else None
        if isinstance(sub, dict) and sub.get('id'):
            return str(sub['id'])
    return str(payload.get('id')) if isinstance(payload, dict) and payload.get('id') else None


def hash_texto(texto):
    return hashlib.sha1(re.sub(r'\s+', ' ', str(texto or '').strip().lower()).encode('utf-8')).hexdigest()[:16]


def ler_evento(payload, cli=None, est=None, agora=None):
    """Corpo do webhook do Infinitum -> {'card_id','telefone','nome','texto','chave','hash'} ou
    {'ignorar': motivo}. Sempre rele o card (o corpo do webhook nao e documentado)."""
    cli, est = cli or I.cliente(), est or estado()
    if not isinstance(payload, dict):
        return {'ignorar': 'corpo invalido'}
    card_id = _card_id(payload)
    card, vals = {}, {}
    if card_id:
        try:
            card = cli.card(card_id) or {}
            vals = cli.valores(card)
        except I.InfinitumErro as e:
            return {'ignorar': 'card %s nao lido: %s' % (card_id, e)}
    u_tel, u_msg, u_id = I.campo('WA_TELEFONE'), I.campo('WA_MENSAGEM'), I.campo('WA_MENSAGEM_ID')
    telefone = (vals.get(u_tel) if u_tel else None) or _procurar(payload, _CHAVES_TEL)
    texto = (vals.get(u_msg) if u_msg else None) or _procurar(payload, _CHAVES_TEXTO)
    msg_id = (vals.get(u_id) if u_id else None) or _procurar(payload, _CHAVES_MSGID)
    if not texto:
        return {'ignorar': 'sem mensagem (campo WA_MENSAGEM vazio ou nao mapeado)', 'card_id': card_id}
    if not so_digitos(telefone):
        return {'ignorar': 'sem telefone (campo WA_TELEFONE vazio ou nao mapeado)', 'card_id': card_id}
    h = hash_texto(texto)
    chave = 'inf:%s:%s' % (card_id or tel_norm(telefone), msg_id or h)
    ev = {'card_id': card_id, 'telefone': tel_norm(telefone), 'nome': (card.get('title') or '').strip(),
          'texto': str(texto).strip(), 'chave': chave[:80], 'hash': h, 'msg_id': msg_id}
    if card_id:
        est.guardar_contato(ev['telefone'], card_id, ev['nome'])
    if est.ja_processado(ev['chave'], ev['telefone'], h, agora) and not msg_id:
        return {'ignorar': 'evento repetido (mesma mensagem ha pouco)', **ev}
    if msg_id and est.visto(ev['chave']):
        return {'ignorar': 'evento repetido (mesmo id de mensagem)', **ev}
    est.marcar_processado(ev['chave'], ev['telefone'], h, agora)
    return ev


def segredo_ok(recebido) -> bool:
    import hmac
    esperado = _v('INFINITUM_WEBHOOK_SECRET')
    return bool(esperado) and hmac.compare_digest(str(recebido or ''), esperado)
