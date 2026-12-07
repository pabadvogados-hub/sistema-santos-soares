# -*- coding: utf-8 -*-
"""Adaptador do SISTEMA JURIDICO externo do escritorio.

O banco do proprio sistema e a fonte da verdade (clientes, processos, tarefas, agenda). Um
sistema juridico externo, quando houver, so recebe copia. Escolha por .env:

    SISTEMA_JURIDICO=nenhum     (padrao) nada sai do sistema; cada chamada so registra no log
    SISTEMA_JURIDICO=infinitum  Infinitum (Kanban/CRM): card no POP + tarefa com prazo dentro do card
                                (cliente em INTEGRACOES/infinitum.py; IDs no .env, ver docs/INFINITUM_E_PRAZOS.md)
    SISTEMA_JURIDICO=astrea     Astrea: depende da API liberada no plano contratado (pendente)

Interface unica para os robos:
    criar_tarefa(processo, tipo, responsavel, texto, data=None, **extra) -> dict
    lancar_andamento(processo, texto, data=None, **extra)              -> dict
    buscar_processo(numero)                                             -> dict | None
    buscar_cliente(termo)            nome, CPF/CNPJ ou telefone         -> dict | None
    listar_clientes(termo)                                              -> [dict]
    listar_processos(cliente=None, telefone=None)                       -> [dict]
    ficha_cliente(termo)             cliente + processos (peca, analise de documentos, andamento) -> dict | None

GESTAO no Infinitum (SISTEMA_JURIDICO=infinitum): Clientes e Processos sao lidos dos CADASTROS (databases)
do Infinitum, que sao a fonte da verdade; nada de cadastro paralelo. IDs em INFINITUM_DB_CLIENTES e
INFINITUM_DB_PROCESSOS; campos em config/infinitum_campos.json (python INTEGRACOES/infinitum.py --mapa
--gravar-mapa). Formato devolvido:
    cliente  = {id, titulo, nome, cpf, telefone, email, endereco, cidade, ..., bruto}
    processo = {id, titulo, numero, cliente, cliente_ids, area, tipo, tribunal, vara, fase, parte_contraria,
                ultima_movimentacao, data_movimentacao, origem: 'cadastro'|'card', bruto}

Extras aceitos pelo Infinitum em criar_tarefa:
    titulo='...'            titulo do card (padrao: "<tipo> | <processo>")
    campos={'APELIDO': v}   valores dos campos do POP (apelidos em infinitum.CAMPOS -> INFINITUM_CAMPO_<APELIDO>)
    quadro='prazos'|'preprotocolo'   POP/fase de destino (INFINITUM_POP_* / INFINITUM_FASE_*)
    chave='...'             idempotencia: se ja existe card com essa chave (campo CHAVE), reaproveita
    executar=False          simulacao: devolve os payloads sem chamar a API

PUBLICACOES (entrada das intimacoes), tambem por .env:
    ESC_FONTE_PUBLICACOES=djen        DJEN/Comunica PJe pela OAB (padrao; rotina SYNC/prazos_djen_diario.py)
    ESC_FONTE_PUBLICACOES=snc         SNC: esqueleto, pendente de credencial (SNC_API_URL, SNC_TOKEN)
    ESC_FONTE_PUBLICACOES=djen,snc    as duas
"""
import logging
import os

log = logging.getLogger('sistema_juridico')


def _escolha():
    return (os.getenv('SISTEMA_JURIDICO') or _cfg('SISTEMA_JURIDICO') or 'nenhum').strip().lower()


def _cfg(nome):
    try:
        import escritorio_config as C
        return C.valor(nome)
    except Exception:
        return ''


class _Nenhum:
    nome = 'nenhum'

    def criar_tarefa(self, processo, tipo, responsavel, texto, data=None, **extra):
        log.info('[sistema_juridico=nenhum] tarefa %s / %s / %s (fica so no sistema)', processo, tipo, responsavel)
        return {'ok': True, 'externo': None, 'motivo': 'SISTEMA_JURIDICO=nenhum'}

    def lancar_andamento(self, processo, texto, data=None, **extra):
        log.info('[sistema_juridico=nenhum] andamento %s (fica so no sistema)', processo)
        return {'ok': True, 'externo': None, 'motivo': 'SISTEMA_JURIDICO=nenhum'}

    def buscar_processo(self, numero):
        return None

    def buscar_cliente(self, termo):
        return None

    def listar_clientes(self, termo=''):
        return []

    def listar_processos(self, cliente=None, telefone=None):
        return []

    def ficha_cliente(self, termo):
        c = self.buscar_cliente(termo)
        return {'cliente': c, 'processos': self.listar_processos(cliente=c)} if c else None


class _Astrea(_Nenhum):
    nome = 'astrea'
    MSG = ('Integracao com o Astrea pendente: depende da API liberada no plano contratado pelo escritorio '
           '(confirmar com o suporte do Astrea). Enquanto isso use SISTEMA_JURIDICO=nenhum: tudo segue no sistema.')

    def criar_tarefa(self, *a, **k):
        raise NotImplementedError(self.MSG)

    def lancar_andamento(self, *a, **k):
        raise NotImplementedError(self.MSG)

    def buscar_processo(self, numero):
        raise NotImplementedError(self.MSG)


class _Infinitum(_Nenhum):
    """Card no POP + tarefa com due_date dentro do card. Sem token ou sem IDs: nao inventa, devolve ok=False
    com o motivo (o robo registra e segue)."""
    nome = 'infinitum'
    QUADROS = {'prazos': ('INFINITUM_POP_PRAZOS', 'INFINITUM_FASE_PRAZOS'),
               'preprotocolo': ('INFINITUM_POP_PREPROTOCOLO', 'INFINITUM_FASE_PREPROTOCOLO')}

    def __init__(self, cli=None):
        import infinitum as I
        self.I = I
        self.cli = cli or I.cliente()

    def _quadro(self, nome):
        pop_var, fase_var = self.QUADROS.get(nome or 'prazos', self.QUADROS['prazos'])
        pop, fase = _cfg(pop_var), _cfg(fase_var)
        if nome == 'preprotocolo' and not pop:        # sem quadro proprio: cai no de prazos
            pop, fase = _cfg('INFINITUM_POP_PRAZOS'), _cfg('INFINITUM_FASE_PRAZOS')
        return pop, fase

    def _faltando(self, pop, fase):
        falta = [n for n, v in (('INFINITUM_PUBLIC_TOKEN', self.cli.token), ('INFINITUM_ORG_ID', self.cli.org),
                                ('INFINITUM_POP_*', pop), ('INFINITUM_FASE_*', fase)) if not v]
        return falta

    def criar_tarefa(self, processo, tipo, responsavel, texto, data=None, **extra):
        I = self.I
        executar = extra.get('executar', True)
        pop, fase = self._quadro(extra.get('quadro'))
        titulo = extra.get('titulo') or ('%s | %s' % (tipo, processo))
        campos = dict(extra.get('campos') or {})
        campos.setdefault('PROCESSO', processo)
        if extra.get('chave'):
            campos.setdefault('CHAVE', extra['chave'])
        if texto:
            campos.setdefault('OBSERVACOES', texto)
        corpo_card, sem_uuid = I.payload_card(titulo, campos, pop, fase, self.cli.org)
        tarefa_titulo = extra.get('titulo_tarefa') or ('%s - %s' % (tipo, processo))
        corpo_tarefa = I.payload_tarefa(tarefa_titulo, data, descricao=texto, org=self.cli.org)
        out = {'ok': False, 'externo': None, 'card': corpo_card, 'tarefa': corpo_tarefa,
               'campos_sem_uuid': sem_uuid, 'responsavel': responsavel}
        if not executar:
            out.update(ok=True, dry_run=True)
            return out
        falta = self._faltando(pop, fase)
        if falta:
            out['motivo'] = 'Infinitum nao configurado: falta %s no config/.env' % ', '.join(falta)
            log.warning(out['motivo'])
            return out
        try:
            existente = self.cli.achar_card(pop, 'CHAVE', extra['chave']) if (extra.get('chave') and I.campo('CHAVE')) else None
            if existente:
                card = existente
                out['reaproveitado'] = True
            else:
                card, _ = self.cli.criar_card(pop, fase, titulo, campos)
            card_id = card.get('id')
            out.update(ok=bool(card_id), externo=card_id, card_id=card_id)
        except I.InfinitumErro as e:
            out['motivo'] = str(e)
            log.warning('Infinitum: card nao criado (%s)', e)
            return out
        if out.get('reaproveitado'):
            return out
        try:
            t = self.cli.criar_tarefa_no_card(pop, card_id, tarefa_titulo, data, descricao=texto)
            out['tarefa_id'] = t.get('id')
        except I.InfinitumErro as e:
            # o prazo continua no card (campo de data); a tarefa e reforco
            out['aviso'] = 'card criado, mas a tarefa com prazo falhou: %s' % e
            log.warning(out['aviso'])
        return out

    # ------------------------------------------------------------ gestao: cadastros Clientes / Processos
    def _cadastro(self, qual):
        db = _cfg('INFINITUM_DB_%s' % qual.upper())
        return db, self.I.mapa_cadastros().get(qual) or {}

    @staticmethod
    def _ids_e_nomes(v):
        """Valor de campo de relacao (cadastro): id, [ids], {id,title} ou [{...}] -> (ids, nomes)."""
        ids, nomes = [], []
        itens = v if isinstance(v, list) else [v]
        for x in itens:
            if isinstance(x, dict):
                if x.get('id') or x.get('record_id'):
                    ids.append(str(x.get('id') or x.get('record_id')))
                if x.get('title') or x.get('name') or x.get('nome'):
                    nomes.append(str(x.get('title') or x.get('name') or x.get('nome')))
            elif x not in (None, ''):
                sx = str(x)
                (ids if _parece_id(sx) else nomes).append(sx)
        return ids, nomes

    def _normalizar(self, qual, rec, mapa):
        vals = rec.get('values') if isinstance(rec.get('values'), dict) else {}
        if not vals and isinstance(rec.get('values'), list):       # [{field_id, value}]
            vals = {str(x.get('field_id')): x.get('value') for x in rec['values'] if isinstance(x, dict)}
        out = {'id': rec.get('id'), 'titulo': rec.get('title') or '', 'bruto': vals}
        for chave, fid in mapa.items():
            out[chave] = vals.get(fid)
        if qual == 'clientes' and not out.get('nome'):
            out['nome'] = out['titulo']
        if qual == 'processos':
            bruto_rel = out.get('cliente')
            ids, nomes = self._ids_e_nomes(bruto_rel)
            # id de registro que nao tem cara de UUID tambem pode ser a relacao: guarda os textos crus
            crus = [str(x) for x in (bruto_rel if isinstance(bruto_rel, list) else [bruto_rel])
                    if isinstance(x, (str, int)) and str(x)]
            out['cliente_ids'] = ids + [c for c in crus if c not in ids]
            out['cliente'] = '; '.join(nomes) if nomes else (out.get('cliente') if not ids else '')
            if not out.get('numero'):
                out['numero'] = out['titulo']
            out['origem'] = 'cadastro'
        return out

    def _todos(self, qual):
        db, mapa = self._cadastro(qual)
        if not (db and self.cli.token):
            return []
        try:
            regs = [self._normalizar(qual, r, mapa) for r in self.cli.registros(db)]
        except self.I.InfinitumErro as e:
            log.warning('Infinitum: cadastro %s nao lido (%s)', qual, e)
            return []
        if qual == 'processos' and any(p['cliente_ids'] for p in regs):
            # relacao por id: troca o id pelo nome do cliente (cadastro Clientes, se configurado)
            nomes = {c['id']: c.get('nome') or c.get('titulo') for c in self._todos('clientes')}
            for p in regs:
                achados = [nomes[i] for i in p['cliente_ids'] if i in nomes]
                if achados:
                    p['cliente'] = '; '.join(achados)
                elif p['cliente'] in p['cliente_ids']:
                    p['cliente'] = ''
        return regs

    def listar_clientes(self, termo=''):
        todos = self._todos('clientes')
        if not termo:
            return todos
        dig = self.I.so_digitos(termo)
        if len(dig) >= 10:
            por_doc = [c for c in todos if dig and self.I.so_digitos(c.get('cpf')) == dig]
            if por_doc:
                return por_doc
            import infinitum_whatsapp as W
            por_tel = [c for c in todos if W.mesmo_telefone(c.get('telefone'), dig)]
            if por_tel:
                return por_tel
        palavras = _norm(termo).split()
        return [c for c in todos if palavras and all(p in _norm(c.get('nome') or c.get('titulo')) for p in palavras)]

    def buscar_cliente(self, termo):
        achados = self.listar_clientes(termo) if termo else []
        if not achados:
            return None
        exato = [c for c in achados if _norm(c.get('nome')) == _norm(termo)]
        return (exato or achados)[0]

    def listar_processos(self, cliente=None, telefone=None):
        todos = self._todos('processos')
        if telefone and not cliente:
            cliente = self.buscar_cliente(telefone)
            if not cliente:
                return []
        if not cliente:
            return todos
        cid = cliente.get('id') if isinstance(cliente, dict) else None
        nome = _norm(cliente.get('nome') if isinstance(cliente, dict) else cliente)
        return [p for p in todos if (cid and cid in (p.get('cliente_ids') or []))
                or (nome and nome in _norm(p.get('cliente')))]

    def buscar_processo(self, numero):
        if not (self.cli.token and self.cli.org):
            return None
        dig = self.I.so_digitos(numero)
        for p in self._todos('processos'):
            if dig and self.I.so_digitos(p.get('numero')) == dig:
                return p
        return self._card_do_processo(numero)       # sem cadastro: o card do POP de prazos/pre-protocolo

    def _card_do_processo(self, numero):
        if not (self.cli.token and self.cli.org):
            return None
        for quadro in ('prazos', 'preprotocolo'):
            pop, _ = self._quadro(quadro)
            if not pop:
                continue
            c = self.cli.achar_card(pop, 'PROCESSO', numero, comparar_digitos=True)
            if c:
                return {'card_id': c.get('id'), 'titulo': c.get('title'), 'pop_id': pop, 'origem': 'card',
                        'numero': numero, 'fase_id': c.get('phase_id'), 'valores': self.cli.valores(c)}
        return None

    def lancar_andamento(self, processo, texto, data=None, **extra):
        executar = extra.get('executar', True)
        linha = str(texto or '').strip()
        if data:
            linha = '%s - %s' % (str(data)[:10], linha)
        if not executar:
            return {'ok': True, 'dry_run': True, 'linha': linha}
        achado = self._card_do_processo(processo)
        if not achado:
            return {'ok': False, 'externo': None, 'motivo': 'processo sem card no Infinitum'}
        uuid = self.I.campo('ANDAMENTOS')
        try:
            if uuid:
                atual = str(achado['valores'].get(uuid) or '')
                novo = (atual + '\n' + linha).strip() if atual else linha
                self.cli.atualizar_valores(achado['card_id'], {uuid: novo[-20000:]})
            else:
                self.cli.criar_tarefa_no_card(achado['pop_id'], achado['card_id'], 'Andamento: %s' % linha[:200],
                                              data, descricao=linha, prioridade='low')
        except self.I.InfinitumErro as e:
            return {'ok': False, 'externo': achado['card_id'], 'motivo': str(e)}
        return {'ok': True, 'externo': achado['card_id']}


def _norm(s):
    import unicodedata
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return ' '.join(s.replace('.', ' ').replace(',', ' ').split())


def _parece_id(s):
    import re
    return bool(re.fullmatch(r'[0-9a-fA-F-]{20,40}', s or ''))


def atual():
    e = _escolha()
    if e == 'astrea':
        return _Astrea()
    if e == 'infinitum':
        return _Infinitum()
    return _Nenhum()


def criar_tarefa(processo, tipo, responsavel, texto, data=None, **extra):
    return atual().criar_tarefa(processo, tipo, responsavel, texto, data, **extra)


def lancar_andamento(processo, texto, data=None, **extra):
    return atual().lancar_andamento(processo, texto, data, **extra)


def buscar_processo(numero):
    return atual().buscar_processo(numero)


def buscar_cliente(termo):
    return atual().buscar_cliente(termo)


def listar_clientes(termo=''):
    return atual().listar_clientes(termo)


def listar_processos(cliente=None, telefone=None):
    return atual().listar_processos(cliente, telefone)


def ficha_cliente(termo):
    return atual().ficha_cliente(termo)


def processos_para_andamento(telefone):
    """Processos do contato no formato de app/whatsapp/andamento.rascunho():
    [{'numero','tipo','fase','andamentos':[{'data','tipo','texto'}]}]."""
    out = []
    for p in listar_processos(telefone=telefone):
        ands = []
        if p.get('ultima_movimentacao'):
            ands.append({'data': str(p.get('data_movimentacao') or '')[:10], 'tipo': '',
                         'texto': str(p['ultima_movimentacao'])})
        out.append({'numero': p.get('numero'), 'tipo': p.get('tipo') or p.get('area') or '',
                    'fase': p.get('fase') or '', 'andamentos': ands, 'cliente': p.get('cliente')})
    return out


# ------------------------------------------------------------------ publicacoes
def fontes_publicacoes():
    return [f.strip().lower() for f in (os.getenv('ESC_FONTE_PUBLICACOES') or 'djen').split(',') if f.strip()]


def buscar_publicacoes_snc(desde=None):
    """SNC (publicacoes e autos). Esqueleto: liga quando houver SNC_API_URL e SNC_TOKEN e o contrato da API."""
    url, tok = os.getenv('SNC_API_URL'), os.getenv('SNC_TOKEN')
    if not (url and tok):
        log.info('SNC sem credencial (SNC_API_URL/SNC_TOKEN): nada a buscar')
        return []
    raise NotImplementedError('SNC: credencial presente, mas o formato da API ainda nao foi mapeado '
                              '(pedir a documentacao ao SNC e implementar aqui).')


if __name__ == '__main__':
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    os.environ['SISTEMA_JURIDICO'] = 'nenhum'
    assert criar_tarefa('1', 'PROTOCOLO', 'Advogada', 'x')['ok'] and buscar_processo('1') is None
    os.environ['SISTEMA_JURIDICO'] = 'astrea'
    try:
        criar_tarefa('1', 'PROTOCOLO', 'Advogada', 'x')
        raise SystemExit('astrea deveria levantar NotImplementedError')
    except NotImplementedError as e:
        assert 'Astrea' in str(e)
    os.environ['SISTEMA_JURIDICO'] = 'infinitum'
    r = criar_tarefa('0000000-00.2026.0.00.0000', 'PRAZO', 'Advogada', 'x', '2026-12-01', executar=False)
    assert r['ok'] and r['dry_run'] and r['tarefa']['due_date'] == '2026-12-01', r
    os.environ.pop('SNC_TOKEN', None)
    assert buscar_publicacoes_snc() == [] and fontes_publicacoes() == ['djen']
    print('ok')
