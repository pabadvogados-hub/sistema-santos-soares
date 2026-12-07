"""Atualizar o parceiro e comunicar a advogada parceira (itens 17 e 17b do pacote de Intimações).

Regras:
  - processo de parceiro é o ligado no cadastro de parceiros (advogados_processos.json + tarefa_parceiros).
  - WhatsApp pela linha oficial do escritório (wa_numeros id 1), no contato direto do parceiro, e e-mail pela caixa
    do escritório (app/email_escritorio.py); os dois só no clique. Nunca no grupo do cliente.
  - a equipe não vê o fatal processual. Para quem não vê, o rascunho mostra MARCADOR e a data entra só no envio.
  - carteira da advogada parceira (lista `carteira_dedicada` do advogados_processos.json): ela faz a peça, gerencia o
    prazo e protocola; a mensagem leva o fatal, pede a confirmação do recebimento e diz que a responsabilidade pelo
    prazo fatal é dela. Lista vazia = recurso desligado.
"""
from __future__ import annotations

import datetime as dt
import os
import re

MARCADOR = '[prazo fatal: preenchido no envio]'
TIPO_PARCEIRA = 'COMUNICAR A PARCEIRA'
# nome com que a advogada parceira aparece no cadastro de parceiros (tarefa_parceiros)
NOME_PARCEIRA = (os.getenv('ESC_CARTEIRA_PARCEIRA_NOME') or '').strip()


def _escritorio():
    try:
        from .config import settings
        return settings.ESCRITORIO_NOME or 'o escritório'
    except Exception:
        return 'o escritório'


def exige_confirmacao(tipo, confirmado):
    """A comunicacao a advogada parceira so conclui com a confirmacao dela (botao "Parceira confirmou")."""
    if re.sub(r'\s+', ' ', str(tipo or '')).strip().upper() == TIPO_PARCEIRA and not confirmado:
        raise ValueError('Esta tarefa so conclui com a confirmacao da advogada parceira: use o botao "Parceira confirmou".')
_RX_EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')


def _br(iso):
    s = str(iso or '')[:10]
    try:
        return dt.date.fromisoformat(s).strftime('%d/%m/%Y')
    except ValueError:
        return ''


def _digitos(t):
    return re.sub(r'\D', '', str(t or ''))


def telefone_direto(t) -> bool:
    """Só número de pessoa (12 ou 13 dígitos com o 55). Grupo do WhatsApp nunca: id com '-group', '@g.us' ou
    o id longo de grupo (18 dígitos)."""
    s = str(t or '')
    if '-group' in s or '@g.us' in s:
        return False
    d = _digitos(s)
    return d.startswith('55') and 12 <= len(d) <= 13


def garantir_email(c):
    """Coluna email em tarefa_parceiros, preenchida a partir da observação quando ela traz um e-mail. Idempotente."""
    # base nova: a tabela nasce aqui com o mesmo esquema de routers/tarefas.py (_garantir_parceiros)
    c.execute('CREATE TABLE IF NOT EXISTS tarefa_parceiros (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, '
              'telefone TEXT, observacao TEXT, ativo INTEGER DEFAULT 1, criado_em REAL)')
    cols = {r[1] for r in c.execute('PRAGMA table_info(tarefa_parceiros)')}
    if 'email' not in cols:
        c.execute('ALTER TABLE tarefa_parceiros ADD COLUMN email TEXT')
    # numero digitado novo fica "a confirmar" ate o parceiro responder por ele pela linha do escritorio
    for col, tipo in (('telefone_a_confirmar', 'TEXT'), ('telefone_a_confirmar_em', 'REAL'), ('telefone_a_confirmar_por', 'TEXT')):
        if col not in cols:
            c.execute('ALTER TABLE tarefa_parceiros ADD COLUMN %s %s' % (col, tipo))
    for pid, obs in c.execute("SELECT id, observacao FROM tarefa_parceiros WHERE COALESCE(email,'')=''").fetchall():
        m = _RX_EMAIL.findall(obs or '')
        if m:
            c.execute('UPDATE tarefa_parceiros SET email=? WHERE id=?', (m[-1], pid))
    c.commit()


def _tokens(nome):
    return [t for t in re.findall(r'[a-z]+', (nome or '').lower()) if t not in ('dr', 'dra', 'de', 'da', 'do', 'dos', 'das')]


def _por_nome(c, nome):
    """Nome igual; senao, o mesmo sobrenome e o primeiro nome parecido (grafias proximas do mesmo nome).
    Sobrenome igual com primeiro nome diferente nao conta: melhor sem telefone do que mandar para a pessoa errada."""
    alvo = _tokens(nome)
    linhas = c.execute('SELECT id, nome, telefone, email FROM tarefa_parceiros').fetchall()
    def saida(r):
        return {'id': r[0], 'nome': r[1], 'telefone': _digitos(r[2]), 'email': (r[3] or '').strip()}
    for r in linhas:
        if _tokens(r[1]) == alvo:
            return saida(r)
    if len(alvo) >= 2:
        import difflib
        for r in linhas:
            t = _tokens(r[1])
            if len(t) >= 2 and t[-1] == alvo[-1] and difflib.SequenceMatcher(None, t[0], alvo[0]).ratio() >= 0.8:
                return saida(r)
    return None


def parceiro_do_processo(c, processo, lista, motor=None):
    """{id, nome, telefone, email, modo, carteira_parceira} ou None. `lista` é o advogados_processos.json; `motor` é a
    leitura da intimacao, a mesma que a tela usa para mostrar o botao (quem ve o botao consegue enviar)."""
    lista, motor = lista or {}, motor or {}
    if processo in set(lista.get('carteira_dedicada') or []) or motor.get('carteira') == 'parceira':
        nome = NOME_PARCEIRA or 'Advogada parceira'
        p = (_por_nome(c, nome) if NOME_PARCEIRA else None) or {'id': None, 'nome': nome, 'telefone': '', 'email': ''}
        return dict(p, modo='carteira', carteira_parceira=True)
    cfg = (lista.get('parceiros') or {}).get(processo)
    if not cfg and isinstance(motor.get('parceiro'), dict) and motor['parceiro'].get('nome'):
        cfg = motor['parceiro']
    if not cfg:
        return None
    p = _por_nome(c, cfg.get('nome')) or {'id': None, 'nome': cfg.get('nome'), 'telefone': '', 'email': ''}
    return dict(p, modo=cfg.get('modo'), carteira_parceira=False)


# ---------------------------------------------------------------- contato digitado na tela
_EMAIL_OK = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _com_55(t):
    """Numero digitado com DDD e sem o pais ("(11) 90000-7777", "011 90000-7777") ganha o 55. Sem isso o WhatsApp sumia do envio sem aviso. 10 ou 11 digitos e sempre DDD + numero (com o 55 seriam 12 ou 13),
    entao o DDD 55 do RS nao se confunde. Grupo passa intacto para virar erro adiante."""
    s = str(t or '').strip()
    if not s or '-group' in s or '@g.us' in s:
        return s
    d = _digitos(s).lstrip('0')
    if s.startswith('+') and not d.startswith('55'):
        return d                      # estrangeiro ("+1 415..."): nao vira celular brasileiro
    return ('55' + d) if len(d) in (10, 11) else d


def _mesmo_numero(a, b):
    """Mesmo telefone, com ou sem 55 e com ou sem o 9 (o WhatsApp as vezes guarda sem): mesmo DDD e mesmos 8 finais.
    So os 8 finais casariam conversa de outro DDD."""
    da, db = _digitos(_com_55(a)), _digitos(_com_55(b))
    if not da or not db:
        return False
    return da == db or (len(da) >= 12 and len(db) >= 12 and da[:4] == db[:4] and da[-8:] == db[-8:])


def numero_novo(parceiro, telefone):
    """True quando o numero do envio nao e o do cadastro: a tela pede a confirmacao e o servidor confere."""
    t = _digitos(_com_55(telefone))
    return bool(t) and not _mesmo_numero(t, (parceiro or {}).get('telefone'))


def contato_do_envio(parceiro, telefone_digitado='', email_digitado=''):
    """(telefone, email, erros) para o envio: o que a pessoa digitou vence; vazio, vale o cadastro. Grupo de WhatsApp
    e e-mail invalido viram erro (e o canal fica vazio), nunca envio."""
    erros = []
    tel_d, em_d = _com_55(telefone_digitado), str(email_digitado or '').strip()
    tel = tel_d or str((parceiro or {}).get('telefone') or '')
    em = em_d or str((parceiro or {}).get('email') or '').strip()
    if tel and not telefone_direto(tel):
        erros.append('WhatsApp: "%s" nao e um numero direto com DDD (grupo nunca)' % tel[:40])
        tel = ''
    if em and not _EMAIL_OK.match(em):
        erros.append('E-mail: "%s" nao e um endereco valido' % em[:60])
        em = ''
    return _digitos(tel), em, erros


def gravar_contato(c, parceiro, telefone, email, por=''):
    """Atualiza o cadastro do parceiro com o que foi usado no envio (o registro de parceiros vai se completando a
    medida que a equipe preenche e envia). O TELEFONE novo nao vira oficial na hora, fica "a confirmar" ate o parceiro
    responder por ele pela linha oficial do escritorio
    (confirmar_telefones, a cada ciclo); o E-MAIL e atualizado no envio, porque a conta so envia e nao le respostas.
    O contato anterior, quando muda, fica na observacao com a data e quem trocou. Devolve o id do cadastro."""
    import datetime as _dt
    import time as _time
    garantir_email(c)
    pid = (parceiro or {}).get('id')
    tel = _digitos(telefone)
    if pid is None:
        cur = c.execute('INSERT INTO tarefa_parceiros (nome, telefone, email, telefone_a_confirmar, telefone_a_confirmar_em, '
                        'telefone_a_confirmar_por) VALUES (?,?,?,?,?,?)',
                        ((parceiro or {}).get('nome') or 'Parceiro', '', email or '', tel or None,
                         _time.time() if tel else None, por or None))
        c.commit()
        return cur.lastrowid
    r = c.execute('SELECT telefone, email, observacao FROM tarefa_parceiros WHERE id=?', (pid,)).fetchone()
    if not r:
        return pid
    tel_antes, em_antes, obs = _digitos(r[0]), (r[1] or '').strip(), r[2] or ''
    notas = []
    if tel and not _mesmo_numero(tel, tel_antes):
        c.execute('UPDATE tarefa_parceiros SET telefone_a_confirmar=?, telefone_a_confirmar_em=?, telefone_a_confirmar_por=? '
                  'WHERE id=?', (tel, _time.time(), por or None, pid))
    elif tel:
        # enviou ao oficial: o numero que esperava confirmacao fica descartado (senao ele derrubaria o oficial semanas
        # depois, na primeira mensagem que mandasse a linha do escritorio)
        pend = c.execute('SELECT telefone_a_confirmar FROM tarefa_parceiros WHERE id=?', (pid,)).fetchone()
        if pend and pend[0]:
            c.execute('UPDATE tarefa_parceiros SET telefone_a_confirmar=NULL, telefone_a_confirmar_em=NULL, '
                      'telefone_a_confirmar_por=NULL WHERE id=?', (pid,))
            notas.append('numero %s descartado (o envio foi ao oficial)' % pend[0])
    if email and email.strip().lower() != em_antes.lower():
        c.execute('UPDATE tarefa_parceiros SET email=? WHERE id=?', (email.strip(), pid))
        if em_antes:
            notas.append('e-mail anterior %s' % em_antes)
    if notas:
        hoje = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(hours=3)).strftime('%d/%m/%Y')
        nota = '%s: %s (trocado no envio por %s)' % (hoje, ', '.join(notas), por or 'a equipe')
        c.execute('UPDATE tarefa_parceiros SET observacao=? WHERE id=?', ((obs + '\n' if obs else '') + nota, pid))
    c.commit()
    return pid


def confirmar_telefones(c, numero_id=1):
    """Roda a cada ciclo: o parceiro respondeu pela linha do escritorio, do numero "a confirmar", depois do envio? Vira o oficial, e o
    anterior fica na observacao. Sem resposta, nada muda. Devolve quantos confirmou."""
    import datetime as _dt
    garantir_email(c)
    feitos = 0
    for pid, tel_antes, pend, quando, obs in c.execute(
            "SELECT id, telefone, telefone_a_confirmar, telefone_a_confirmar_em, observacao FROM tarefa_parceiros "
            "WHERE COALESCE(telefone_a_confirmar,'') != ''").fetchall():
        cids = _conversas(c, pend, numero_id)        # todas: card duplicado tambem vale
        if not cids:
            continue
        desde = _dt.datetime.fromtimestamp(float(quando or 0), _dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
        respostas = c.execute(
            "SELECT conteudo FROM wa_mensagens WHERE conversa_id IN (%s) AND origem='contato' AND criado_em >= ? "
            "ORDER BY criado_em, id" % ','.join('?' * len(cids)), list(cids) + [desde]).fetchall()
        hoje = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(hours=3)).strftime('%d/%m/%Y')
        for (texto,) in respostas:
            t = ' '.join(str(texto or '').lower().split())
            if _RECUSA.search(t):
                # "numero errado", "quem e?": o oficial fica e o numero sai da espera
                nota = '%s: numero %s recusado (a pessoa respondeu pela linha do escritorio: "%s"); o telefone oficial continua' % (
                    hoje, pend, str(texto or '')[:80])
                c.execute("UPDATE tarefa_parceiros SET telefone_a_confirmar=NULL, telefone_a_confirmar_em=NULL, "
                          "telefone_a_confirmar_por=NULL, observacao=? WHERE id=?", (((obs + '\n') if obs else '') + nota, pid))
                break
            if _AUTOMATICA.search(t):
                continue                              # resposta automatica nao confirma: espera a proxima
            nota = '%s: numero %s confirmado (o parceiro respondeu por ele pela linha do escritorio)%s' % (
                hoje, pend, ('; telefone anterior %s' % _digitos(tel_antes)) if _digitos(tel_antes) else '')
            c.execute("UPDATE tarefa_parceiros SET telefone=?, telefone_a_confirmar=NULL, telefone_a_confirmar_em=NULL, "
                      "telefone_a_confirmar_por=NULL, observacao=? WHERE id=?", (pend, ((obs + '\n') if obs else '') + nota, pid))
            feitos += 1
            break
    c.commit()
    return feitos


def _tratamento(nome):
    n = (nome or '').strip()
    return n.split()[0] + ' ' + n.split()[1] if len(n.split()) >= 2 and n.split()[0].lower().startswith('dr') else (n or 'Doutor(a)')


def rascunho(it, parceiro, ve_fatal, carteira_parceira=False) -> str:
    m = it.get('motor') or {}
    venc = m.get('vencimento') or it.get('data_fatal')
    prazo = _br(venc) if (ve_fatal and venc) else MARCADOR
    resumo = ' '.join(str(it.get('resumo') or '').split())[:400]
    linhas = ['%s, bom dia! Aqui é do %s.' % (_tratamento(parceiro.get('nome')), _escritorio()), '',
              'Saiu publicação no processo %s (%s): %s' % (it.get('processo') or '', m.get('cliente') or 'cliente', m.get('ato') or ''),
              '']
    if resumo:
        linhas += [resumo, '']
    if carteira_parceira:
        # 17b: a responsavel pelo prazo e a advogada parceira; ela recebe o fatal processual e, para trabalhar,
        # o prazo fatal interno do escritorio
        interno = _br(m.get('prazo_fatal_interno'))
        if interno:
            linhas.append('Para trabalhar, use o prazo fatal interno do escritório: %s.' % interno)
        linhas.append('Prazo fatal: %s.' % prazo)
    else:
        # ao parceiro, o prazo fatal interno do escritorio, nunca o processual
        interno = _br(m.get('prazo_fatal_interno'))
        linhas.append('Vamos encaminhar dentro do prazo: entregamos até %s, o prazo fatal interno do escritório.'
                      % (interno or 'o prazo fatal interno do escritório'))
    linhas.append('Seguem anexos o teor da publicação e os documentos citados.')
    if carteira_parceira:
        linhas += ['', 'Por favor, confirme o recebimento desta mensagem. Lembrando: a responsabilidade pelo prazo fatal é sua.']
    else:
        linhas += ['', 'Qualquer ajuste, nos avise.']
    linhas += ['', 'Equipe %s' % _escritorio()]
    return '\n'.join(linhas)


def preencher_fatal(texto, venc) -> str:
    """No envio: o marcador vira a data; sem marcador (apagado na edição), a linha do prazo entra no fim."""
    data = _br(venc)
    if not data:
        return texto.replace(MARCADOR, 'conferir no processo')
    if MARCADOR in texto:
        return texto.replace(MARCADOR, data)
    if data in texto:
        return texto
    return texto.rstrip() + '\n\nPrazo fatal: %s.' % data


# ---------------------------------------------------------------- confirmacao automatica
# Quando a advogada parceira responde pela linha oficial do escritorio com uma confirmacao clara, o sistema conclui
# COMUNICAR A PARCEIRA sozinho e registra a resposta. Resposta duvidosa vira anotacao para a controladoria; sem
# resposta, nada muda. O e-mail nao entra: o token do e-mail do escritorio e so de envio e nao le respostas.
_CONFIRMA = re.compile(r'\b(recebid[oa]s?|recebi|ok|okay|ciente|confirm[oa]|confirmad[oa]|obrigad[oa]|certo|beleza|'
                       r'perfeito|combinado|anotado|pode deixar|tudo certo)\b|👍|✅|🙏|👌')


# "nao recebi" tem a palavra "recebi"; negacao, ressalva ou erro nunca confirmam sozinhos
_NEGA = re.compile(r'\b(n[aã]o|nunca|nem|errad[oa]s?|faltou|falta|faltando|mas|por[eé]m)\b')


def e_confirmacao(texto):
    """True = confirmacao clara; None = duvida (pergunta, negacao, ressalva, texto longo ou sem palavra de confirmacao)."""
    t = ' '.join(str(texto or '').lower().split())
    if not t or '?' in t or len(t) > 80 or _NEGA.search(t):
        return None
    return True if _CONFIRMA.search(t) else None


def _hora_br(quando):
    """wa_mensagens.criado_em e UTC ('AAAA-MM-DD HH:MM:SS'); o texto da tarefa mostra Brasilia (UTC-3)."""
    import datetime as _dt
    try:
        d = _dt.datetime.fromisoformat(str(quando)[:19]) - _dt.timedelta(hours=3)
        return d.strftime('%d/%m/%Y %H:%M')
    except ValueError:
        return str(quando or '')[:16]


def garantir_envios(c):
    c.execute('CREATE TABLE IF NOT EXISTS intim_envio_parceiro (id INTEGER PRIMARY KEY AUTOINCREMENT, intimacao_id INTEGER, '
              'parceiro_id INTEGER, telefone TEXT, numero_id INTEGER, marco INTEGER, status TEXT, resposta TEXT, '
              'criado_em REAL, decidido_em REAL)')


def _conversas(c, telefone, numero_id):
    if not _digitos(telefone):
        return []
    return [cid for cid, tel in c.execute('SELECT id, contato_telefone FROM wa_conversas WHERE numero_id=? ORDER BY id',
                                          (numero_id,)) if _mesmo_numero(tel, telefone)]


def _conversa(c, telefone, numero_id):
    cids = _conversas(c, telefone, numero_id)
    return cids[0] if cids else None


# confirmacao do numero novo: quem diz que e engano nao confirma; resposta automatica nao conta
_RECUSA = re.compile(r'(n[uú]mero errad|engano|n[aã]o conhe[cç]|desconhe[cç]|n[aã]o sou\b|quem [eé]\b|quem fala|'
                     r'n[aã]o (?:e|é) (?:o|a|esse|este|essa|esta)\b|n[aã]o tenho advogad)')
_AUTOMATICA = re.compile(r'(mensagem autom[aá]tica|resposta autom[aá]tica|no momento n[aã]o|fora do hor[aá]rio|'
                         r'retornaremos|retornarei|estou ausente|em breve (?:retorn|respond))')


def registrar_envio(c, intimacao_id, parceiro, numero_id=1):
    """Guarda o marco (ultima mensagem da conversa) na hora do envio: so resposta depois dele conta."""
    import time
    garantir_envios(c)
    cid = _conversa(c, parceiro.get('telefone'), numero_id)
    marco = (c.execute('SELECT MAX(id) FROM wa_mensagens WHERE conversa_id=?', (cid,)).fetchone()[0] or 0) if cid else 0
    c.execute('INSERT INTO intim_envio_parceiro (intimacao_id, parceiro_id, telefone, numero_id, marco, status, criado_em) '
              'VALUES (?,?,?,?,?,?,?)', (intimacao_id, parceiro.get('id'), _digitos(parceiro.get('telefone')), numero_id,
                                         marco, 'aguardando', time.time()))
    c.commit()


def verificar_confirmacoes(c):
    """Roda a cada ciclo. Devolve {'confirmadas', 'anotadas'}."""
    import time
    garantir_envios(c)
    c.execute('CREATE TABLE IF NOT EXISTS jur_historico (id INTEGER PRIMARY KEY AUTOINCREMENT, entidade TEXT, '
              'entidade_id TEXT, acao TEXT, detalhe TEXT, por TEXT, em REAL)')
    out = {'confirmadas': 0, 'anotadas': 0}
    pendentes = c.execute("SELECT id, intimacao_id, telefone, numero_id, marco FROM intim_envio_parceiro "
                          "WHERE status='aguardando'").fetchall()
    # com mais de uma publicacao esperando resposta na mesma conversa, um "ok" nao diz qual ela recebeu; a resposta
    # vira anotacao em todas e a controladoria usa o "Parceira confirmou"
    por_conversa = {}
    for _eid, _iid, _tel, _nid, _m in pendentes:
        _cid = _conversa(c, _tel, _nid)
        if _cid:
            por_conversa[_cid] = por_conversa.get(_cid, 0) + 1
    for eid, iid, tel, nid, marco in pendentes:
        cid = _conversa(c, tel, nid)
        if not cid:
            continue
        varios = por_conversa.get(cid, 0) > 1
        msgs = c.execute("SELECT id, conteudo, criado_em FROM wa_mensagens WHERE conversa_id=? AND origem='contato' AND id>? "
                         "ORDER BY id", (cid, marco)).fetchall()
        ref = str(iid)
        agora = time.time()
        for mid, texto, quando in msgs:
            linha = '\n\nRESPOSTA DA ADVOGADA PARCEIRA PELO WHATSAPP (%s): %s' % (_hora_br(quando), str(texto or '')[:500])
            tarefas = [r[0] for r in c.execute("SELECT id FROM tarefas WHERE tipo=? AND status='aberta' AND "
                                               "origem IN ('motor','intimacao') AND (origem_ref=? OR origem_ref LIKE ?)",
                                               (TIPO_PARCEIRA, ref, ref + ':e%'))]
            for tid in tarefas:
                c.execute("UPDATE tarefas SET descricao=COALESCE(descricao,'') || ?, atualizado_em=? WHERE id=?", (linha, agora, tid))
            if e_confirmacao(texto) and not varios:
                for tid in tarefas:
                    c.execute("UPDATE tarefas SET status='concluida', concluida_em=?, atualizado_em=? WHERE id=?", (agora, agora, tid))
                    c.execute('UPDATE tarefa_responsaveis SET concluido_em=? WHERE tarefa_id=? AND concluido_em IS NULL', (agora, tid))
                    c.execute('INSERT INTO jur_historico (entidade, entidade_id, acao, detalhe, por, em) VALUES (?,?,?,?,?,?)',
                              ('tarefa', str(tid), 'parceira-confirmou', 'Parceira confirmou pelo WhatsApp em %s: "%s"'
                               % (_hora_br(quando), str(texto or '')[:300]), 'confirmacao automatica', agora))
                c.execute("UPDATE intim_envio_parceiro SET status='confirmado', resposta=?, decidido_em=?, marco=? WHERE id=?",
                          (str(texto or '')[:500], agora, mid, eid))
                out['confirmadas'] += 1
                break
            c.execute('UPDATE intim_envio_parceiro SET marco=?, resposta=? WHERE id=?', (mid, str(texto or '')[:500], eid))
            out['anotadas'] += 1
    c.commit()
    return out
