# -*- coding: utf-8 -*-
"""INFINITUM (Kanban/CRM) - cliente da API publica, usado pelo adaptador sistema_juridico (SISTEMA_JURIDICO=infinitum).

Base:  https://public.infinitum.app.br/api/v1/public       (INFINITUM_BASE_URL muda, se precisar)
Auth:  header X-Public-Token: <INFINITUM_PUBLIC_TOKEN>      (gerado na tela: Integracoes -> API Publica)
Docs:  docs.infinitum.app.br  (o swagger/doc.json publico esta velho: so 13 rotas)

Hierarquia: organizacao -> POPs (procedimentos/quadros) -> fases -> cards; cada POP tem campos proprios
(pop-fields) e o card guarda os dados em values[] = [{field_id: <uuid do campo>, value: ...}].

O QUE A API FAZ (rotas de cards testadas com token real em 2026; Tasks documentadas, ainda sem teste real):
  GET  /organizations/my                     valida o token
  GET  /organizations/{org}/pops             procedimentos (so os nao restritos)
  GET  /pops/{id}                            detalhe; as fases vem em phases[]
  GET  /pop-fields/by-pop?pop_id=            campos do POP (uuid, label, type)
  GET  /organization-users?organization_id=  membros (user_id vai em assigned_to_ids)
  GET  /cards?organization_id=&pop_id=       organization_id e OBRIGATORIO
  POST /cards                                {organization_id, pop_id, phase_id, title, values[]}
  PUT  /cards/{id}                           values[]: SOBRESCREVE a lista inteira -> sempre MERGE (atualizar_valores)
  PUT  /cards/{id}/move                      {"new_phase_id": ..., "position": 0}; position e obrigatorio
  POST /pops/{pop}/cards/{card}/tasks        tarefa no card {organization_id, title, due_date, assigned_to_ids, priority}
  POST /organizations/{org}/tasks            tarefa solta na organizacao
  POST /tasks/{id}/complete                  conclui
  GET  /databases?organization_id=           cadastros (Clientes, Processos...) -> database_id
  GET  /database-fields?database_id=         campos do cadastro (field_id = chave em values)
  GET  /database-records?database_id=        registros, PAGINADO e SEM filtro de busca (a busca e feita aqui)
  POST /database-records                     {database_id, title, values:{field_id: valor}}
  POST /database-records/values              {record_id, values:{...}} salva/atualiza valores de um registro
  PUT  /database-records/{id}                {title, values}

NAO EXISTE na API publica (conferido em docs.infinitum.app.br, 61 rotas, 25/11/2026): nada de WhatsApp,
conversas, mensagens ou webhook. O canal de WhatsApp pelo Infinitum esta em infinitum_whatsapp.py
(webhook nativo da tela + automacao nativa "Envie WhatsApp da organizacao").

LIMITES CONHECIDOS
  - `description` do card NAO persiste (aceita 200 e fica vazio): nada de texto livre ali; usar campo do POP.
  - phase_id no PUT do card e ignorado: mover so pelo /move.
  - Nao ha DELETE de card documentado.
  - O card nao tem "data de vencimento" propria: o prazo vai num campo do tipo data do POP e na tarefa (due_date).

IDs (nunca no codigo; todos no config/.env):
  INFINITUM_ORG_ID, INFINITUM_POP_PRAZOS, INFINITUM_FASE_PRAZOS, INFINITUM_POP_PREPROTOCOLO,
  INFINITUM_FASE_PREPROTOCOLO, INFINITUM_RESPONSAVEL_ID e INFINITUM_CAMPO_<APELIDO> (uuid de cada campo).
  `python INTEGRACOES/infinitum.py --mapa` lista tudo e imprime as linhas prontas para o .env.

  Cadastros: INFINITUM_DB_CLIENTES, INFINITUM_DB_PROCESSOS e o mapeamento de campos em
  config/infinitum_campos.json (gerado por --mapa --gravar-mapa; editavel a mao).

CLI:
  python INTEGRACOES/infinitum.py --testar
  python INTEGRACOES/infinitum.py --mapa [--gravar-mapa]
"""
import os
import re
import sys
import time

try:
    import escritorio_config as _CFG
except Exception:      # chamado de fora de INTEGRACOES
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import escritorio_config as _CFG

BASE_PADRAO = 'https://public.infinitum.app.br/api/v1/public'

# Apelidos dos campos que as rotinas gravam. Cada um vira INFINITUM_CAMPO_<APELIDO> no .env.
CAMPOS = {
    'PROCESSO': 'numero do processo (texto)',
    'CLIENTE': 'cliente / parte (texto)',
    'ATO': 'ato ou providencia (texto)',
    'TRIBUNAL': 'tribunal e orgao (texto)',
    'DISPONIBILIZACAO': 'data de disponibilizacao no DJEN (data)',
    'TERMO_FINAL': 'termo final do prazo (data)',
    'VENCIMENTO_INTERNO': 'vencimento interno, 2 dias antes (data)',
    'FUNDAMENTO': 'fundamento da contagem (texto)',
    'LINK': 'link da publicacao / pasta (url)',
    'PASTA_DRIVE': 'pasta do caso no Google Drive (url)',
    'STATUS': 'situacao do robo, ex. PARA CONFERENCIA (texto)',
    'OBSERVACOES': 'avisos para a conferencia (texto longo)',
    'ANDAMENTOS': 'historico de andamentos lancados (texto longo)',
    'CHAVE': 'chave de idempotencia do robo (texto; evita card duplicado)',
}


def _v(nome, padrao=''):
    return _CFG.valor(nome, padrao)


def campo(apelido):
    """uuid do campo configurado para o apelido (INFINITUM_CAMPO_<APELIDO>) ou ''."""
    return _v('INFINITUM_CAMPO_' + str(apelido).upper())


def values_de(campos_por_apelido):
    """{'PROCESSO': '...', ...} -> ([{field_id, value}], [apelidos sem uuid])."""
    values, faltando = [], []
    for apelido, valor in (campos_por_apelido or {}).items():
        if valor is None or valor == '':
            continue
        uuid = campo(apelido)
        if not uuid:
            faltando.append(apelido)
            continue
        values.append({'field_id': uuid, 'value': valor})
    return values, faltando


def payload_card(titulo, campos_por_apelido=None, pop='', fase='', org=''):
    """Corpo do POST /cards (puro, testavel sem token)."""
    values, faltando = values_de(campos_por_apelido)
    return {'organization_id': org or _v('INFINITUM_ORG_ID'), 'pop_id': pop, 'phase_id': fase,
            'title': str(titulo)[:250], 'values': values}, faltando


def payload_tarefa(titulo, data=None, responsavel_ids=None, prioridade='high', descricao='', org=''):
    """Corpo do POST /pops/{pop}/cards/{card}/tasks (puro, testavel sem token)."""
    corpo = {'organization_id': org or _v('INFINITUM_ORG_ID'), 'title': str(titulo)[:250], 'priority': prioridade,
             'status': 'pendente'}
    if data:
        corpo['due_date'] = str(data)[:10]
    ids = responsavel_ids if responsavel_ids is not None else [x for x in [_v('INFINITUM_RESPONSAVEL_ID')] if x]
    if ids:
        corpo['assigned_to_ids'] = list(ids)
    if descricao:
        corpo['description'] = str(descricao)[:4000]
    return corpo


def _lista(resp):
    if isinstance(resp, list):
        return resp
    if isinstance(resp, dict):
        for k in ('data', 'items', 'cards', 'results'):
            if isinstance(resp.get(k), list):
                return resp[k]
    return []


def _dado(resp):
    if isinstance(resp, dict) and isinstance(resp.get('data'), dict):
        return resp['data']
    return resp if isinstance(resp, dict) else {}


def so_digitos(t):
    return re.sub(r'\D', '', str(t or ''))


class InfinitumErro(RuntimeError):
    pass


class Infinitum:
    """Cliente com cache curto de leitura. `transporte(method, url, headers, params, json)` -> (status, dict)
    pode ser trocado nos testes (nenhuma chamada real)."""

    def __init__(self, token=None, base=None, org=None, transporte=None, cache_seg=300):
        self.token = token if token is not None else _v('INFINITUM_PUBLIC_TOKEN')
        self.base = (base or _v('INFINITUM_BASE_URL') or BASE_PADRAO).rstrip('/')
        self.org = org if org is not None else _v('INFINITUM_ORG_ID')
        self._transporte = transporte or self._http
        self._cache, self._ttl = {}, cache_seg
        self.log = []            # (method, path, json) de cada escrita, para conferencia/teste

    # ------------------------------------------------------------ http
    def configurado(self):
        return bool(self.token)

    @staticmethod
    def _http(method, url, headers, params, json):
        import requests
        for tentativa in range(3):
            try:
                r = requests.request(method, url, headers=headers, params=params, json=json, timeout=30)
            except requests.RequestException as e:
                if tentativa == 2:
                    raise InfinitumErro('Infinitum sem resposta (%s)' % e.__class__.__name__)
                time.sleep(3)
                continue
            if r.status_code == 429 and tentativa < 2:
                time.sleep(min(30, int(r.headers.get('Retry-After') or 10)))
                continue
            if r.status_code >= 500 and tentativa < 2:
                time.sleep(3)
                continue
            try:
                corpo = r.json() if r.text else {}
            except ValueError:
                corpo = {'texto': r.text[:300]}
            return r.status_code, corpo
        return 599, {}

    def _req(self, method, path, params=None, json=None):
        if not self.token:
            raise InfinitumErro('INFINITUM_PUBLIC_TOKEN ausente no config/.env')
        headers = {'X-Public-Token': self.token, 'Content-Type': 'application/json', 'Accept': 'application/json'}
        st, corpo = self._transporte(method, self.base + path, headers, params, json)
        if st >= 400:
            msg = corpo.get('message') or corpo.get('error') or corpo.get('texto') if isinstance(corpo, dict) else corpo
            raise InfinitumErro('Infinitum %s %s -> HTTP %s: %s' % (method, path, st, str(msg)[:200]))
        return corpo

    def _get(self, path, params=None):
        chave = (path, tuple(sorted((params or {}).items())))
        hit = self._cache.get(chave)
        if hit and time.time() - hit[0] < self._ttl:
            return hit[1]
        r = self._req('GET', path, params=params)
        self._cache[chave] = (time.time(), r)
        return r

    def _escrever(self, method, path, json):
        self.log.append((method, path, json))
        r = self._req(method, path, json=json)
        self._cache.clear()        # qualquer escrita invalida as leituras
        return r

    # ------------------------------------------------------------ leitura
    def minhas_orgs(self):
        return _lista(self._get('/organizations/my')) or [_dado(self._get('/organizations/my'))]

    def pops(self, org=None):
        return _lista(self._get('/organizations/%s/pops' % (org or self.org), {'limit': 100}))

    def pop(self, pop_id):
        return _dado(self._get('/pops/%s' % pop_id))

    def fases(self, pop_id):
        f = self.pop(pop_id).get('phases')
        return f if isinstance(f, list) else _lista(self._get('/pops/%s/phases' % pop_id))

    def campos(self, pop_id):
        return _lista(self._get('/pop-fields/by-pop', {'pop_id': pop_id, 'limit': 200}))

    def usuarios(self, org=None):
        return _lista(self._get('/organization-users', {'organization_id': org or self.org, 'limit': 100}))

    def cards(self, pop_id, fase_id=None, por_pagina=100, max_paginas=30):
        out = []
        for pagina in range(1, max_paginas + 1):
            params = {'organization_id': self.org, 'pop_id': pop_id, 'limit': por_pagina, 'page': pagina}
            if fase_id:
                params['fase_id'] = fase_id
            lote = _lista(self._get('/cards', params))
            out.extend(lote)
            if len(lote) < por_pagina:
                break
        return out

    def card(self, card_id):
        return _dado(self._get('/cards/%s' % card_id))

    @staticmethod
    def valores(card):
        """values[] -> {field_id: valor} (com field_label tambem, para leitura facil)."""
        out = {}
        for v in (card or {}).get('values') or []:
            if v.get('field_id'):
                out[str(v['field_id'])] = v.get('value')
            if v.get('field_label'):
                out[str(v['field_label'])] = v.get('value')
        return out

    def achar_card(self, pop_id, apelido, valor, comparar_digitos=False):
        """Primeiro card do POP cujo campo `apelido` bate com `valor` (ou cujo titulo contem o numero)."""
        uuid = campo(apelido)
        alvo = so_digitos(valor) if comparar_digitos else str(valor).strip()
        if not alvo:
            return None
        for c in self.cards(pop_id):
            vals = self.valores(c)
            got = vals.get(uuid) if uuid else None
            if got is not None:
                got = so_digitos(got) if comparar_digitos else str(got).strip()
                if got == alvo:
                    return c
            if comparar_digitos and alvo in so_digitos(c.get('title')):
                return c
        return None

    # ------------------------------------------------------------ escrita
    def criar_card(self, pop_id, fase_id, titulo, campos_por_apelido=None):
        corpo, faltando = payload_card(titulo, campos_por_apelido, pop_id, fase_id, self.org)
        r = _dado(self._escrever('POST', '/cards', corpo))
        return r, faltando

    def atualizar_valores(self, card_id, novos_por_uuid):
        """MERGE: le o card, junta os valores atuais com os novos e manda a lista inteira (o PUT sobrescreve)."""
        atuais = {}
        for v in self.card(card_id).get('values') or []:
            if v.get('field_id'):
                atuais[str(v['field_id'])] = v.get('value')
        atuais.update({k: v for k, v in (novos_por_uuid or {}).items() if k})
        corpo = {'values': [{'field_id': k, 'value': v} for k, v in atuais.items()]}
        return self._escrever('PUT', '/cards/%s' % card_id, corpo)

    def mover(self, card_id, fase_id, posicao=0):
        return self._escrever('PUT', '/cards/%s/move' % card_id, {'new_phase_id': fase_id, 'position': int(posicao)})

    def criar_tarefa_no_card(self, pop_id, card_id, titulo, data=None, descricao='', prioridade='high'):
        corpo = payload_tarefa(titulo, data, prioridade=prioridade, descricao=descricao, org=self.org)
        return _dado(self._escrever('POST', '/pops/%s/cards/%s/tasks' % (pop_id, card_id), corpo))

    def criar_tarefa_org(self, titulo, data=None, descricao='', prioridade='high'):
        corpo = payload_tarefa(titulo, data, prioridade=prioridade, descricao=descricao, org=self.org)
        corpo.pop('organization_id', None)
        return _dado(self._escrever('POST', '/organizations/%s/tasks' % self.org, corpo))

    def tarefas_do_card(self, pop_id, card_id):
        return _lista(self._get('/pops/%s/cards/%s/tasks' % (pop_id, card_id), {'organization_id': self.org}))

    def concluir_tarefa(self, tarefa_id):
        return self._escrever('POST', '/tasks/%s/complete?organization_id=%s' % (tarefa_id, self.org), {})

    # ------------------------------------------------------------ cadastros (databases)
    def databases(self, org=None):
        r = self._get('/databases', {'organization_id': org or self.org, 'limit': 100})
        return r.get('databases') if isinstance(r, dict) and isinstance(r.get('databases'), list) else _lista(r)

    def campos_database(self, database_id):
        r = self._get('/database-fields', {'database_id': database_id})
        return r.get('fields') if isinstance(r, dict) and isinstance(r.get('fields'), list) else _lista(r)

    def registros(self, database_id, por_pagina=100, max_paginas=100):
        """Todos os registros do cadastro (a API nao filtra: pagina tudo e guarda no cache curto)."""
        out = []
        for pagina in range(1, max_paginas + 1):
            r = self._get('/database-records', {'database_id': database_id, 'limit': por_pagina, 'page': pagina})
            lote = r.get('records') if isinstance(r, dict) and isinstance(r.get('records'), list) else _lista(r)
            out.extend(lote)
            total = (r.get('pagination') or {}).get('total') if isinstance(r, dict) else None
            if len(lote) < por_pagina or (total is not None and len(out) >= int(total)):
                break
        return out

    def criar_registro(self, database_id, titulo, valores):
        return _dado(self._escrever('POST', '/database-records',
                                    {'database_id': database_id, 'title': titulo, 'values': dict(valores or {})}))

    def salvar_valores_registro(self, record_id, valores):
        """Salva/atualiza so os campos enviados (rota /database-records/values)."""
        return self._escrever('POST', '/database-records/values', {'record_id': record_id, 'values': dict(valores or {})})

    # ------------------------------------------------------------ diagnostico
    def testar(self):
        if not self.token:
            print('INFINITUM: sem INFINITUM_PUBLIC_TOKEN no config/.env')
            return False
        try:
            orgs = self.minhas_orgs()
        except InfinitumErro as e:
            print('INFINITUM: FALHOU (%s)' % e)
            return False
        print('INFINITUM OK - %d organizacao(oes) no token:' % len(orgs))
        for o in orgs:
            print('   %s  %s' % (o.get('id'), o.get('name')))
        if self.org and self.org not in [o.get('id') for o in orgs]:
            print('ATENCAO: INFINITUM_ORG_ID do .env nao esta entre as organizacoes do token.')
        return True

    def mapa(self):
        """Lista organizacoes, POPs, fases, campos e usuarios e sugere as linhas do .env."""
        if not self.testar():
            return
        if not self.org:
            orgs = self.minhas_orgs()
            if len(orgs) == 1:
                self.org = orgs[0].get('id')
                print('\nINFINITUM_ORG_ID=%s' % self.org)
            else:
                print('\nEscolha a organizacao e grave INFINITUM_ORG_ID no .env; depois rode --mapa de novo.')
                return
        print('\n== Usuarios (INFINITUM_RESPONSAVEL_ID = user_id de quem recebe as tarefas)')
        try:
            for u in self.usuarios():
                print('   user_id=%s  %s <%s> %s' % (u.get('user_id'), u.get('name'), u.get('email'), u.get('role')))
        except InfinitumErro as e:
            print('   (nao listou: %s)' % e)
        for p in self.pops():
            print('\n== POP %s  %s' % (p.get('id'), p.get('name')))
            try:
                for f in self.fases(p.get('id')):
                    print('     fase  %s  %s' % (f.get('id'), f.get('name')))
                for c in self.campos(p.get('id')):
                    sug = _sugestao(c.get('label') or '')
                    print('     campo %s  [%s] %s%s' % (c.get('id'), c.get('type'), c.get('label'),
                                                       ('   -> INFINITUM_CAMPO_%s' % sug) if sug else ''))
            except InfinitumErro as e:
                print('     (nao listou: %s)' % e)
        sugestao = {'clientes': {}, 'processos': {}}
        try:
            for d in self.databases():
                nome = _sem_acento(d.get('name')).lower()
                qual = 'clientes' if 'client' in nome else ('processos' if 'process' in nome else '')
                print('\n== CADASTRO %s  %s%s' % (d.get('id'), d.get('name'),
                                                   ('   -> INFINITUM_DB_%s' % qual.upper()) if qual else ''))
                for c in self.campos_database(d.get('id')):
                    alvo = _sugestao_cadastro(qual, c.get('field_id'), c.get('label'))
                    print('     campo field_id=%s  [%s] %s%s' % (c.get('field_id'), c.get('type'), c.get('label'),
                                                               ('   -> %s.%s' % (qual, alvo)) if alvo else ''))
                    if qual and alvo and alvo not in sugestao[qual]:
                        sugestao[qual][alvo] = c.get('field_id')
        except InfinitumErro as e:
            print('\n(cadastros nao listados: %s)' % e)
        print('\nPreencha no config/.env: INFINITUM_POP_PRAZOS, INFINITUM_FASE_PRAZOS (fase de entrada), '
              'INFINITUM_POP_PREPROTOCOLO, INFINITUM_FASE_PREPROTOCOLO, INFINITUM_POP_ATENDIMENTO, '
              'INFINITUM_DB_CLIENTES, INFINITUM_DB_PROCESSOS e os INFINITUM_CAMPO_* acima.')
        return sugestao


def _sugestao(label):
    l = re.sub(r'[^a-z ]', '', _sem_acento(label).lower())
    regras = [('processo', 'PROCESSO'), ('cliente', 'CLIENTE'), ('parte', 'CLIENTE'), ('ato', 'ATO'),
              ('providencia', 'ATO'), ('tribunal', 'TRIBUNAL'), ('disponibiliz', 'DISPONIBILIZACAO'),
              ('termo', 'TERMO_FINAL'), ('fatal', 'TERMO_FINAL'), ('interno', 'VENCIMENTO_INTERNO'),
              ('fundamento', 'FUNDAMENTO'), ('pasta', 'PASTA_DRIVE'), ('drive', 'PASTA_DRIVE'), ('link', 'LINK'),
              ('status', 'STATUS'), ('situacao', 'STATUS'), ('observ', 'OBSERVACOES'), ('aviso', 'OBSERVACOES'),
              ('andamento', 'ANDAMENTOS'), ('chave', 'CHAVE')]
    for pista, apelido in regras:
        if pista in l.split() or l.startswith(pista):
            return apelido
    return ''


def _sem_acento(s):
    import unicodedata
    return unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()


# ---------------------------------------------------------------- mapa dos cadastros (Clientes / Processos)
# chave do sistema -> pistas no field_id/label do Infinitum (a primeira que bater)
CHAVES_CADASTRO = {
    'clientes': {'nome': ['nome', 'name'], 'cpf': ['cpf', 'documento', 'cnpj'],
                 'telefone': ['telefone', 'celular', 'whatsapp', 'fone', 'phone'], 'email': ['email', 'e-mail'],
                 'endereco': ['endereco', 'logradouro'], 'cidade': ['cidade', 'municipio'],
                 'nascimento': ['nascimento'], 'profissao': ['profissao', 'ocupacao'],
                 'estado_civil': ['estado_civil', 'estado civil'], 'rg': ['rg ', 'identidade'],
                 'observacoes': ['observ']},
    'processos': {'parte_contraria': ['contraria', 'adverso', 'reclamad', 'requerid'],
                  'data_movimentacao': ['data_mov', 'data da mov', 'data do andamento'],
                  'numero': ['numero', 'cnj', 'autos'], 'cliente': ['cliente', 'parte'],
                  'area': ['area', 'materia'], 'tipo': ['tipo', 'acao', 'classe'], 'tribunal': ['tribunal'],
                  'vara': ['vara', 'orgao', 'juizo', 'comarca'], 'fase': ['fase', 'etapa', 'status', 'situacao'],
                  'ultima_movimentacao': ['movimentacao', 'andamento'],
                  'observacoes': ['observ']},
}


def _sugestao_cadastro(qual, field_id, label):
    if not qual:
        return ''
    alvo = _sem_acento('%s %s ' % (field_id or '', label or '')).lower()
    for chave, pistas in CHAVES_CADASTRO[qual].items():
        if any(p in alvo for p in pistas):
            return chave
    return ''


def caminho_mapa():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'config', 'infinitum_campos.json')


def mapa_cadastros(arquivo=None):
    """{'clientes': {chave_do_sistema: field_id}, 'processos': {...}} de config/infinitum_campos.json.
    Sem arquivo: o padrao (field_id igual a chave do sistema)."""
    import json
    padrao = {q: {k: k for k in v} for q, v in CHAVES_CADASTRO.items()}
    try:
        with open(arquivo or caminho_mapa(), encoding='utf-8') as f:
            dados = json.load(f)
        for q in padrao:
            padrao[q].update({k: v for k, v in (dados.get(q) or {}).items() if v})
    except (OSError, ValueError):
        pass
    return padrao


def gravar_mapa(sugestao, arquivo=None):
    """Grava a sugestao do --mapa sem sobrescrever o que ja foi ajustado a mao."""
    import json
    arquivo = arquivo or caminho_mapa()
    atual = {}
    try:
        with open(arquivo, encoding='utf-8') as f:
            atual = json.load(f)
    except (OSError, ValueError):
        pass
    for q, campos in (sugestao or {}).items():
        atual.setdefault(q, {})
        for k, v in campos.items():
            atual[q].setdefault(k, v)
    atual['_doc'] = ('chave do sistema -> field_id do cadastro no Infinitum. Gerado por infinitum.py --mapa '
                     '--gravar-mapa; ajuste a mao se precisar.')
    with open(arquivo, 'w', encoding='utf-8') as f:
        json.dump(atual, f, ensure_ascii=False, indent=1)
    return arquivo


_PADRAO = None


def cliente():
    """Instancia compartilhada (cache entre chamadas do mesmo processo)."""
    global _PADRAO
    if _PADRAO is None:
        _PADRAO = Infinitum()
    return _PADRAO


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    if '--mapa' in sys.argv:
        sug = cliente().mapa()
        if '--gravar-mapa' in sys.argv and sug:
            print('\nMapa dos cadastros gravado em %s' % gravar_mapa(sug))
    elif '--testar' in sys.argv:
        sys.exit(0 if cliente().testar() else 1)
    else:
        print(__doc__)
