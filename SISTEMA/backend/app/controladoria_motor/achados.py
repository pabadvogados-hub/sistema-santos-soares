"""Achados dos autos: o que a publicação não diz, mas os autos mostram (item 14 do pacote de Intimações).

Casos que motivaram o detector (anonimizados):
  - processo suspenso um dia depois da distribuição, sem decisão juntada. Não foi acordo; o motivo
    provável é a suspensão nacional de um tema repetitivo (ex.: Tema 1389 do STF, vínculo x autônomo).
  - mandado de citação devolvido sem cumprimento. A certidão do oficial explica: condomínio de vários
    prédios, sem portaria, e a inicial não trouxe bloco nem apartamento.

O detector não decide nada: devolve o achado com o motivo provável, o grau ("confirmado" quando os autos
dizem, "provavel" quando é dedução) e a providência sugerida. Quem confirma é a revisora (fila de achados).
Nada aqui chama a rede: os autos chegam prontos e os documentos são lidos por `ler_doc(id) -> texto`.
"""
from __future__ import annotations

import re
import unicodedata

JANELA_ANTES = 45      # dias olhados antes do movimento para explicar o motivo


def _norm(s) -> str:
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', s).lower().strip()


def _dia(item) -> str:
    return str(item.get('data') or '')[:10]


def _br(iso: str) -> str:
    return '%s/%s/%s' % (iso[8:10], iso[5:7], iso[:4]) if len(iso) >= 10 else iso


def _desc(item) -> str:
    return str(item.get('nome') or item.get('descricao') or item.get('tipo_documento') or '').strip()


def _ler(ler_doc, item) -> str:
    if not ler_doc or not item.get('id'):
        return ''
    try:
        return ler_doc(item['id']) or ''
    except Exception:
        return ''


def _antes(autos, data, dias=JANELA_ANTES):
    """Itens dos autos até `data`, mais recentes primeiro, dentro da janela."""
    import datetime as dt
    try:
        ref = dt.date.fromisoformat(data)
    except ValueError:
        return []
    out = []
    for it in autos:
        d = _dia(it)
        try:
            dd = dt.date.fromisoformat(d)
        except ValueError:
            continue
        if ref - dt.timedelta(days=dias) <= dd <= ref:
            out.append(it)
    return sorted(out, key=_dia, reverse=True)


def _linha(itens, limite=6):
    return [(_dia(i), _desc(i)) for i in itens[:limite]]


# ---------------------------------------------------------------- suspensão
_SUSPENSO = re.compile(r'suspens[oa] ou sobrestad|processo suspenso|sobrestamento|suspensao do processo')
_ACORDO = re.compile(r'acordo|conciliac')
_PEDIDO_PARTES = re.compile(r'peticao de (?:suspensao|sobrestamento)|requer(?:em)? a suspensao|pedido de suspensao')
_TEMA = re.compile(r'tema\s*(?:n[.o]*\s*)?(\d{3,4})')
_VINCULO = re.compile(r'vinculo|relacao de emprego|reconhecimento de relacao|autonomo|motorista')


def _suspensao(autos, item, capa, ler_doc):
    data = _dia(item)
    antes = _antes(autos, data)
    linha = _linha(antes)
    # 1. a própria decisão juntada diz o motivo
    for it in antes:
        if it.get('tipo') == 'documento' and re.search(r'decis|despacho|sentenc|ac[oó]rd', _norm(it.get('tipo_documento') or it.get('nome'))):
            t = _norm(_ler(ler_doc, it))
            m = _TEMA.search(t)
            if m and ('susp' in t or 'sobrest' in t):
                return ('confirmado', 'Suspenso por determinação de aguardar o Tema %s (decisão de %s).' % (m.group(1), _br(_dia(it))),
                        linha, 'Acompanhar o julgamento do Tema %s e manter as datas na agenda com o aviso '
                               '"processo suspenso".' % m.group(1))
    textos = ' | '.join(_norm(_desc(i)) for i in antes)
    # 2. acordo
    if _ACORDO.search(textos):
        return ('confirmado', 'Suspenso em razão de acordo entre as partes (movimentos de acordo antes da suspensão).',
                linha, 'Conferir o cumprimento do acordo e as parcelas; avisar o cliente.')
    # 3. pedido das partes
    if _PEDIDO_PARTES.search(textos):
        return ('confirmado', 'Suspenso a pedido das partes.', linha, 'Conferir o prazo da suspensão e agendar o retorno.')
    # 4. dedução pelo assunto
    capa = capa or {}
    assunto = _norm('%s %s' % (capa.get('assunto') or '', capa.get('classe') or ''))
    distrib = str(capa.get('data_distribuicao') or '')[:10]
    dias_da_distrib = None
    if distrib:
        import datetime as dt
        try:
            dias_da_distrib = (dt.date.fromisoformat(data) - dt.date.fromisoformat(distrib)).days
        except ValueError:
            pass
    sem_peticao = not re.search(r'juntada a peticao|peticao de', textos)
    if _VINCULO.search(assunto):
        cedo = ('%d dia(s) depois da distribuição, ' % dias_da_distrib) if dias_da_distrib is not None and dias_da_distrib <= 10 else ''
        return ('provavel',
                'Suspenso %ssem decisão juntada e sem pedido das partes: não foi acordo. Motivo provável: suspensão '
                'nacional do Tema 1389 do STF (validade da contratação de autônomo), pelo assunto do processo. '
                'Conferir o complemento da movimentação no PJe.' % cedo,
                linha, 'Conferir o motivo no PJe; se for o Tema 1389, manter a audiência na agenda com o aviso '
                       '"processo suspenso, pode não ocorrer" e acompanhar o julgamento do tema.')
    motivo = 'Suspenso sem decisão juntada%s. Motivo não identificado nos autos do SYNC: conferir no PJe.' % (
        ' e sem petição das partes' if sem_peticao else '')
    return ('provavel', motivo, linha, 'Conferir o motivo da suspensão no PJe e o prazo de retorno.')


# ---------------------------------------------------------------- citação ou mandado negativo
_DEVOLVIDO = re.compile(r'devolvido o mandado.{0,40}(?:finalidade nao atingida|nao cumprido)|'
                        r'citacao negativa|notificacao negativa|mandado .{0,20}negativo')
_CERT_MOTIVOS = [
    (re.compile(r'condominio|bloco|apartamento|sem portaria|interfone'),
     'o endereço é de condomínio e faltam o bloco e o apartamento'),
    (re.compile(r'mudou-se|mudou se|nao reside|nao mais reside|ex-morador'), 'o destinatário mudou-se do endereço'),
    (re.compile(r'desconhecid|nao localizad|nao encontrad|nao foi localizad'), 'o destinatário não foi localizado no endereço'),
    (re.compile(r'endereco (?:inexistente|incompleto|insuficiente)|numero inexistente'), 'o endereço é incompleto ou não existe'),
    (re.compile(r'fechad|encerrou as atividades|empresa inativa'), 'o local está fechado ou a empresa encerrou as atividades'),
]


def _citacao(autos, item, ler_doc):
    data = _dia(item)
    perto = [i for i in _antes(autos, data, 3) if i.get('tipo') == 'documento'
             and re.search(r'certid|oficial', _norm(_desc(i)))]
    for cert in perto:
        t = _ler(ler_doc, cert)
        tn = _norm(t)
        if not tn:
            continue
        m = re.search(r'(?i:destinatario):?\s*([A-Z][A-Z .\-]{3,60}?)(?:\s+(?:CITACAO|NOTIFICACAO|INTIMACAO|CERTIFICO|CPF)|$)',
                      unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode())
        quem = (' de ' + m.group(1).strip()) if m else ''
        razao = next((txt for rx, txt in _CERT_MOTIVOS if rx.search(tn)), 'motivo não descrito com clareza na certidão')
        motivo = 'Citação%s não cumprida: %s (certidão do oficial de %s).' % (quem, razao, _br(_dia(cert)))
        return ('confirmado', motivo, _linha(_antes(autos, data, 30)), _providencia_citacao(razao))
    return ('provavel', 'Mandado devolvido sem cumprimento; a certidão do oficial não pôde ser lida no SYNC. '
                        'Conferir o motivo no PJe.', _linha(_antes(autos, data, 30)),
            'Ler a certidão do oficial no PJe e pesquisar novo endereço do destinatário.')


def _providencia_citacao(razao):
    if 'bloco' in razao:
        return ('Conseguir o endereço completo (bloco e apartamento) ou indicar outro endereço onde o destinatário '
                'se encontre, como a sede da empresa de que é sócio, e peticionar pedindo nova citação.')
    return 'Pesquisar novo endereço do destinatário e peticionar pedindo nova citação.'


# ---------------------------------------------------------------- decurso sem manifestação nossa
_DECORRIDO = re.compile(r'decorrido o prazo de (.+?) em (\d{2}/\d{2}/\d{4})')


def _eh_nosso(nome_norm, nossos):
    for n in nossos or []:
        nn = _norm(n)
        if nn and (nn in nome_norm or nome_norm in nn):
            return True
    return False


def _decurso(autos, item, nossos):
    m = _DECORRIDO.search(_norm(_desc(item)))
    if not m or not _eh_nosso(m.group(1), nossos):
        return None
    data = _dia(item)
    antes = _antes(autos, data, 30)
    # a intimação que abriu esse prazo, e se juntamos petição depois dela
    intim = next((i for i in antes if re.search(r'expedid[oa].{0,10}intimacao', _norm(_desc(i)))), None)
    desde = _dia(intim) if intim else ''
    peticao = [i for i in antes if 'juntada a peticao' in _norm(_desc(i)) and (not desde or _dia(i) >= desde)]
    if peticao:
        return None
    return ('provavel', 'Prazo do nosso cliente decorrido em %s sem petição juntada depois da intimação.' % m.group(2),
            _linha(antes), 'Conferir no PJe se havia providência pendente e o que fazer para não haver preclusão.')


# ---------------------------------------------------------------- entrada
_TIPOS = {
    'suspensao': 'Processo suspenso ou sobrestado',
    'citacao_negativa': 'Citação ou mandado devolvido sem cumprimento',
    'decurso_sem_manifestacao': 'Prazo do nosso cliente decorrido sem manifestação',
}


def detectar(autos, capa=None, ler_doc=None, nossos=None, incluir_decurso=False, desde=None):
    """autos: itens do SYNC (mais recentes primeiro ou não). Devolve a lista de achados, um por anomalia.
    O decurso fica desligado por padrão: o PJe registra "decorrido o prazo" até em intimação de pura ciência,
    e na calibração o achado disparou muitas vezes sem motivo.
    desde (AAAA-MM-DD): só movimentos a partir dessa data viram achado; o histórico antigo continua
    servindo para explicar o motivo (mandado devolvido anos antes não pode aparecer como achado novo)."""
    autos = [a for a in (autos or []) if isinstance(a, dict)]
    out, vistos = [], set()
    for it in sorted(autos, key=_dia, reverse=True):
        d = _norm(_desc(it))
        if it.get('tipo') not in (None, 'movimento'):
            continue
        if desde and _dia(it) < str(desde)[:10]:
            continue
        tipo, res = None, None
        if _SUSPENSO.search(d):
            tipo, res = 'suspensao', _suspensao(autos, it, capa, ler_doc)
        elif _DEVOLVIDO.search(d):
            tipo, res = 'citacao_negativa', _citacao(autos, it, ler_doc)
        elif incluir_decurso and _DECORRIDO.search(d):
            r = _decurso(autos, it, nossos)
            if r:
                tipo, res = 'decurso_sem_manifestacao', r
        if not tipo or tipo in vistos:
            continue
        vistos.add(tipo)
        grau, motivo, linha, prov = res
        out.append({'tipo': tipo, 'titulo': _TIPOS[tipo], 'data': _dia(it), 'movimento': _desc(it),
                    'motivo': motivo, 'grau': grau, 'linha_do_tempo': linha, 'providencia': prov,
                    'prazo_correndo': tipo == 'decurso_sem_manifestacao'})
    return out
