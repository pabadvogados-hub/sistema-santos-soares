# -*- coding: utf-8 -*-
"""Agentes tributarios por area (transacao e CAPAG, execucao fiscal, recuperacao de creditos, contencioso administrativo, mandado de seguranca e planejamento) com lista FECHADA de pecas.

Fonte da verdade (editavel sem mexer em codigo):
  juridico/agentes_pecas.json        areas -> pecas -> variantes/materias -> modelos de referencia
  juridico/checklists_documentos.json checklist de documentos por area/tipo (Analise de Documentos)
  juridico/agentes/*.md              prompts: base_redatora + um por area + analise_documentos
  juridico/DNA_ESCRITORIO.md         padrao de escrita do escritorio
  juridico/modelos/pecas/*.docx      modelos do escritorio (copiados na instalacao)

Uso pelo motor (peca_engine.gerar_texto_peca) e pelo router (routers/peca.py):
  resolver(tipo_peca=..., area=..., peca=..., variante=...) -> dict da peca (ou ValueError)
  montar_sistema(info, dados_caso) -> prompt de sistema completo do agente

Linha de comando (na pasta SISTEMA/backend):
  python -m app.juridico.agentes --conferir      valida a configuracao e os modelos
  python -m app.juridico.agentes --documentar    regera docs/prompts/*.md (entregavel contratual)
"""
import json
import os
import re
import unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ARQ_AGENTES = AQUI / 'agentes_pecas.json'
ARQ_CHECKLISTS = AQUI / 'checklists_documentos.json'
DIR_PROMPTS = AQUI / 'agentes'
MODELOS_PECAS = Path(os.getenv('ESC_MODELOS_PECAS_DIR') or (AQUI / 'modelos' / 'pecas'))
DNA = AQUI / 'DNA_ESCRITORIO.md'
RAIZ_PROJETO = AQUI.parents[3]  # .../SISTEMA/backend/app/juridico -> raiz do repositorio
MAX_MODELO = int(os.getenv('ESC_MAX_CHARS_MODELO') or '24000')

_cache = {}


def _ler_json(p):
    chave = (str(p), p.stat().st_mtime if p.exists() else 0)
    if chave not in _cache:
        _cache[chave] = json.loads(p.read_text(encoding='utf-8'))
    return _cache[chave]


def config():
    return _ler_json(ARQ_AGENTES)


def checklists():
    return _ler_json(ARQ_CHECKLISTS)


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', s).strip()


def ler_prompt(nome):
    p = DIR_PROMPTS / nome
    return p.read_text(encoding='utf-8').strip() if p.exists() else ''


def ler_dna():
    return DNA.read_text(encoding='utf-8') if DNA.exists() else ''


# ------------------------------------------------------------------ lista fechada
def _variantes(area_cfg, peca):
    """Variantes da peca: as proprias ou, se 'por_materia', as materias da area."""
    if peca.get('por_materia'):
        return [dict(m, por_materia=True) for m in area_cfg.get('materias') or []]
    return peca.get('variantes') or []


def listar():
    """Estrutura para a tela: areas -> pecas -> variantes, com a chave a mandar em /api/peca/gerar."""
    out = []
    for aid, a in config()['areas'].items():
        pecas = []
        for p in a['pecas']:
            vs = [{'id': v['id'], 'nome': v['nome'], 'chave': '%s:%s' % (p['id'], v['id']),
                   'rotulo': rotulo('%s:%s' % (p['id'], v['id']))} for v in _variantes(a, p)]
            pecas.append({'id': p['id'], 'nome': p['nome'], 'chave': p['id'], 'variantes': vs,
                          'exige_variante': bool(vs), 'rotulo_variante': 'Matéria' if p.get('por_materia') else
                          'Tipo', 'tem_modelo_proprio': _tem_modelo_proprio(a, p)})
        out.append({'id': aid, 'nome': a['nome'], 'agente': a['agente'], 'pecas': pecas,
                    'materias': [{'id': m['id'], 'nome': m['nome']} for m in a.get('materias') or []]})
    return out


def _tem_modelo_proprio(area_cfg, peca):
    if peca.get('modelos'):
        return True
    if peca.get('modelos_por_materia'):
        return True
    return any(v.get('modelos') for v in peca.get('variantes') or [])


def chaves_validas():
    ch = []
    for a in listar():
        for p in a['pecas']:
            ch += [v['chave'] for v in p['variantes']] if p['variantes'] else [p['chave']]
    return ch


def _achar_peca(peca_id):
    for aid, a in config()['areas'].items():
        for p in a['pecas']:
            if p['id'].upper() == (peca_id or '').upper():
                return aid, a, p
    return None, None, None


def resolver(tipo_peca=None, area=None, peca=None, variante=None):
    """Resolve o pedido na lista fechada. Aceita: peca='EF_EXCECAO' + variante='nulidade_cda', ou
    tipo_peca='TRANS_CAPAG:via_efetiva', ou o rotulo exibido ('Transação Tributária e CAPAG — Pedido de revisão da CAPAG — ...').
    Levanta ValueError com a explicacao quando a peca nao esta na lista do agente."""
    chave = (peca or '').strip()
    if not chave and tipo_peca:
        t = tipo_peca.strip()
        if ':' in t or _achar_peca(t)[2]:
            chave = t
        else:  # rotulo exibido na tela
            for c in chaves_validas():
                if _norm(rotulo(c)) == _norm(t):
                    chave = c
                    break
            chave = chave or t
    if not chave:
        raise ValueError('Peca nao informada')
    if ':' in chave and not variante:
        chave, variante = chave.split(':', 1)
    aid, a, p = _achar_peca(chave)
    if not p:
        raise ValueError('Peca "%s" nao esta na lista fechada dos agentes (%s)' % (chave, ', '.join(chaves_validas())))
    if area and _norm(area) not in (aid, _norm(a['nome'])):
        raise ValueError('Peca %s e da area %s, nao de %s' % (p['id'], a['nome'], area))
    vs = _variantes(a, p)
    v = None
    if vs:
        v = next((x for x in vs if x['id'] == (variante or '').strip()), None)
        if not v:
            raise ValueError('%s exige %s: %s' % (p['nome'], 'materia' if p.get('por_materia') else 'tipo',
                                                  ', '.join(x['id'] for x in vs)))
    elif variante:
        raise ValueError('%s nao tem variantes' % p['nome'])
    # modelos de referencia: da variante, da materia (por_materia) ou da peca
    if p.get('modelos_por_materia') and v is not None:
        modelos = list(p['modelos_por_materia'].get(v['id']) or [])
    elif v is not None and v.get('modelos') is not None and not v.get('por_materia'):
        modelos = list(v.get('modelos') or [])
    else:
        modelos = list(p.get('modelos') or [])
    estrutura = (v or {}).get('estrutura') or p.get('estrutura') or ''
    apoio = list((v or {}).get('apoio') or p.get('apoio') or [])
    instr = list(p.get('instrucoes') or []) + list((v or {}).get('instrucoes') or [])
    if v is not None and p.get('instrucoes_por_materia'):
        instr += list(p['instrucoes_por_materia'].get(v['id']) or [])
    # checklist: da variante/materia, senao da peca; pecas de processo em curso somam 'fase_processual'
    ck = [x for x in [(v or {}).get('checklist'), p.get('checklist')] if x]
    if p.get('por_materia') and p['id'] != _primeira_peca(a)['id']:
        ck.append('fase_processual')
    ck = list(dict.fromkeys(ck))
    c = p['id'] + (':' + v['id'] if v else '')
    return {'area': aid, 'area_nome': a['nome'], 'agente': a['agente'], 'prompt_area': a.get('prompt', ''),
            'peca_id': p['id'], 'peca_nome': p['nome'], 'variante_id': (v or {}).get('id', ''),
            'variante_nome': (v or {}).get('nome', ''), 'por_materia': bool(p.get('por_materia')),
            'chave': c, 'rotulo': rotulo(c), 'modelos': modelos, 'estrutura': estrutura, 'apoio': apoio,
            'instrucoes': instr, 'checklists': ck, 'tribunais': a.get('tribunais_jurisprudencia') or []}


def _primeira_peca(area_cfg):
    return area_cfg['pecas'][0]


def rotulo(chave):
    """'TRANS_CAPAG:via_efetiva' -> 'Transação Tributária e CAPAG — Pedido de revisão da CAPAG — ...'. Chave fora da lista volta igual."""
    pid, _, vid = (chave or '').partition(':')
    aid, a, p = _achar_peca(pid)
    if not p:
        return chave or ''
    partes = [a['nome'], p['nome']]
    if vid:
        v = next((x for x in _variantes(a, p) if x['id'] == vid), None)
        if v:
            partes.append(v['nome'])
    return ' — '.join(partes)


def nome_arquivo(chave):
    """Rotulo seguro para nome de arquivo (sem : / \\ etc.)."""
    r = rotulo(chave) if chave else ''
    r = re.sub(r'[\\/:*?"<>|]+', ' ', r or chave or 'Peca')
    return re.sub(r'\s+', ' ', r).strip()[:120]


# ------------------------------------------------------------------ modelos de referencia
def _arquivo_modelo(nome):
    p = MODELOS_PECAS / nome
    return p if p.exists() else None


def texto_modelo(nome):
    """(apontamentos_internos, corpo) do .docx de modelo. A caixa vermelha (borda C00000) vira apontamentos."""
    p = _arquivo_modelo(nome)
    if not p:
        return '', ''
    chave = ('modelo', str(p), p.stat().st_mtime)
    if chave in _cache:
        return _cache[chave]
    from docx import Document
    from docx.oxml.ns import qn
    doc = Document(str(p))
    apont, corpo = [], []
    for par in doc.paragraphs:
        t = par.text.strip()
        if not t:
            continue
        ppr = par._p.pPr
        caixa = ppr is not None and ppr.find(qn('w:pBdr')) is not None and 'C00000' in ppr.xml
        (apont if caixa else corpo).append(t)
    for tab in doc.tables:
        for row in tab.rows:
            corpo.append(' | '.join(c.text.strip() for c in row.cells))
    res = ('\n'.join(apont), '\n'.join(corpo))
    _cache[chave] = res
    return res


def escolher_modelo(modelos, dados_caso=''):
    """Entre os modelos da variante, escolhe o que mais combina com os dados do caso (palavras)."""
    if not modelos:
        return None
    if len(modelos) == 1:
        return modelos[0]
    txt = _norm(dados_caso)
    melhor, pontos = modelos[0], -1
    for m in modelos:
        n = sum(txt.count(_norm(w)) for w in m.get('palavras') or [])
        if n > pontos:
            melhor, pontos = m, n
    return melhor


def bloco_modelo(info, dados_caso='', modelo_ref=None):
    """Texto do modelo de referencia (ou da estrutura emprestada) para o prompt."""
    escolhido = None
    if modelo_ref:
        escolhido = next((m for m in info['modelos'] if m['arquivo'] == modelo_ref), {'arquivo': modelo_ref})
    else:
        escolhido = escolher_modelo(info['modelos'], dados_caso)
    blocos = []
    if escolhido:
        ap, corpo = texto_modelo(escolhido['arquivo'])
        uso = 'SÓ A ESTRUTURA (o escritório ainda não tem modelo próprio desta peça)' \
            if escolhido.get('uso') == 'estrutura' else 'modelo desta peça'
        if corpo:
            blocos.append('MODELO DE REFERÊNCIA — %s — %s (ponto de partida, não regra)' % (escolhido['arquivo'], uso))
            if ap:
                blocos.append('Apontamentos internos do modelo (seguir; NÃO reproduzir na peça):\n' + ap)
            blocos.append('Esqueleto do modelo:\n' + corpo[:MAX_MODELO])
        else:
            blocos.append('[Modelo %s não encontrado em juridico/modelos/pecas/: seguir o DNA.]' % escolhido['arquivo'])
    elif info.get('estrutura'):
        ap, corpo = texto_modelo(info['estrutura'])
        if corpo:
            blocos.append('ESTRUTURA EMPRESTADA — %s (o escritório ainda não tem modelo próprio desta peça: use só a '
                          'organização dos tópicos, o padrão de abertura, pedidos e fecho)' % info['estrutura'])
            blocos.append(corpo[:MAX_MODELO])
    for extra in info.get('apoio') or []:
        ap, corpo = texto_modelo(extra)
        if corpo:
            blocos.append('MODELO DE APOIO — %s (argumentos e quesitos aproveitáveis):\n%s' % (extra, corpo[:MAX_MODELO // 2]))
    return '\n\n'.join(blocos), (escolhido or {}).get('arquivo') or info.get('estrutura') or ''


# ------------------------------------------------------------------ prompt do agente
def bloco_checklist(info):
    """Checklist de documentos da peca (para o agente saber o que deveria haver no caso)."""
    linhas = []
    for item in itens_checklist(info['area'], info['checklists']):
        linhas.append('- %s%s' % (item['nome'], ' (obrigatório)' if item.get('obrigatorio') else ''))
    return '\n'.join(linhas)


def itens_checklist(area, tipos, incluir_base=True):
    ck = checklists()
    itens = list(ck.get('base') or []) if incluir_base else []
    a = (ck.get('areas') or {}).get(area) or {}
    itens += list(a.get('comuns') or [])
    for t in tipos or []:
        itens += list(((a.get('tipos') or {}).get(t) or {}).get('itens') or [])
    vistos, out = set(), []
    for i in itens:
        if i['id'] not in vistos:
            vistos.add(i['id'])
            out.append(i)
    return out


def montar_sistema(info, dados_caso='', modelo_ref=None, incluir_dna=True):
    """Prompt de sistema completo do agente para a peca resolvida. Devolve (texto, modelo_usado)."""
    modelo_txt, modelo_usado = bloco_modelo(info, dados_caso, modelo_ref)
    peca = info['peca_nome'] + (' — ' + info['variante_nome'] if info['variante_nome'] else '')
    partes = [ler_prompt('base_redatora.md'),
              '===== %s =====\n%s' % (info['agente'].upper(), ler_prompt(Path(info['prompt_area']).name)),
              '===== PEÇA SOLICITADA =====\n%s (%s)' % (peca, info['chave'])]
    if info['instrucoes']:
        partes.append('Orientações específicas desta peça:\n' + '\n'.join('- ' + x for x in info['instrucoes']))
    ck = bloco_checklist(info)
    if ck:
        partes.append('Documentos que o caso deveria ter (checklist da área; se faltar algo essencial, '
                      'marque [PREENCHER] ou [ATENÇÃO SÓCIO]):\n' + ck)
    if incluir_dna:
        partes.append('===== DNA DO ESCRITÓRIO =====\n' + ler_dna())
    if modelo_txt:
        partes.append('===== MODELO DO ESCRITÓRIO =====\n' + modelo_txt)
    return '\n\n'.join(p for p in partes if p), modelo_usado


def sistema_generico():
    """Modo legado (tela antiga, tipo de peca livre): base + DNA, sem agente de area."""
    return ler_prompt('base_redatora.md') + '\n\n===== DNA DO ESCRITÓRIO =====\n' + ler_dna()


# ------------------------------------------------------------------ conferencia e documentacao
def conferir():
    """Valida a configuracao. Devolve lista de problemas (vazia = ok)."""
    prob = []
    cfg = config()
    n = cfg.get('pecas_por_area')
    ck = checklists()
    for aid, a in cfg['areas'].items():
        if n and len(a['pecas']) != n:
            prob.append('%s tem %d pecas (contrato: %d)' % (aid, len(a['pecas']), n))
        if not (DIR_PROMPTS / Path(a.get('prompt', '')).name).exists():
            prob.append('%s: prompt %s nao existe' % (aid, a.get('prompt')))
        tipos = ((ck.get('areas') or {}).get(aid) or {}).get('tipos') or {}
        for p in a['pecas']:
            arquivos = [m['arquivo'] for m in p.get('modelos') or []]
            arquivos += [m['arquivo'] for ms in (p.get('modelos_por_materia') or {}).values() for m in ms]
            for v in _variantes(a, p):
                arquivos += [m['arquivo'] for m in v.get('modelos') or []]
                arquivos += [x for x in [v.get('estrutura')] + list(v.get('apoio') or []) if x]
                c = v.get('checklist')
                if c and c not in tipos:
                    prob.append('%s:%s checklist "%s" nao existe' % (p['id'], v['id'], c))
            arquivos += [x for x in [p.get('estrutura')] + list(p.get('apoio') or []) if x]
            if p.get('checklist') and p['checklist'] not in tipos:
                prob.append('%s checklist "%s" nao existe' % (p['id'], p['checklist']))
            for arq in set(arquivos):
                if not _arquivo_modelo(arq):
                    prob.append('%s: modelo %s ausente em %s' % (p['id'], arq, MODELOS_PECAS))
    if not (DIR_PROMPTS / 'analise_documentos.md').exists():
        prob.append('prompt analise_documentos.md nao existe')
    return prob


def documentar(destino=None):
    """Gera docs/prompts/*.md com o prompt COMPLETO de cada agente e como usar (entregavel contratual)."""
    destino = Path(destino or (RAIZ_PROJETO / 'docs' / 'prompts'))
    destino.mkdir(parents=True, exist_ok=True)
    cfg = config()
    gerados = []
    for aid, a in cfg['areas'].items():
        L = ['# %s — prompt completo e como usar' % a['agente'], '',
             '> Documento gerado a partir da configuração do sistema (`python -m app.juridico.agentes --documentar`).',
             '> Fonte da verdade: `SISTEMA/backend/app/juridico/agentes_pecas.json`, '
             '`juridico/agentes/%s` e `juridico/DNA_ESCRITORIO.md`. Para mudar o agente, edite esses arquivos e '
             'gere este documento de novo.' % Path(a['prompt']).name, '',
             '## 1. O que o agente faz', '',
             'Produz, no papel timbrado da Santos & Soares, as peças da lista '
             'fechada abaixo. Cada peça sai em .docx para a revisão final do sócio responsável.', '',
             '## 2. Lista fechada de peças (%d)' % len(a['pecas']), '',
             '| # | Peça | Tipo/matéria (chave para a API) | Modelo do escritório usado como referência |', '|---|---|---|---|']
        for i, p in enumerate(a['pecas'], 1):
            vs = _variantes(a, p)
            if not vs:
                info = resolver(peca=p['id'])
                L.append('| %d | %s | `%s` | %s |' % (i, p['nome'], p['id'], _desc_modelos(info)))
            for v in vs:
                info = resolver(peca=p['id'], variante=v['id'])
                L.append('| %d | %s | %s — `%s` | %s |' % (i, p['nome'], v['nome'], info['chave'], _desc_modelos(info)))
        L += ['', 'Para trocar a composição (permitido no briefing, mantendo a quantidade), edite '
              '`agentes_pecas.json` e rode `python -m app.juridico.agentes --conferir`.', '',
              '## 3. Como usar', '',
              '1. No sistema, abra **Gerar Peça**, escolha a área **%s**, a peça e o tipo/matéria.' % a['nome'],
              '2. Informe o cliente e cole o link da pasta do Drive com os documentos (ou digite os dados do caso). '
              'Se já houver uma Análise de Documentos do caso, informe-a: o resumo e os riscos entram no pedido.',
              '3. Opcional: esqueleto/orientação (ordem dos tópicos, tese principal) e termos para buscar '
              'jurisprudência verificada.',
              '4. O sistema monta o prompt abaixo, gera o texto, formata no timbrado e devolve o .docx (e salva '
              'na pasta do cliente no Drive, se houver link).',
              '5. O sócio responsável revisa: procure `[PREENCHER: ...]`, `[CONFERIR ...]` e `[ATENÇÃO SÓCIO ...]` '
              '(destacados em amarelo). Peça com marcação aberta não vai para protocolo.', '',
              'Pela API (para integrações): `POST /api/peca/gerar` com `{"area": "%s", "peca": "<id>", '
              '"variante": "<tipo ou matéria>", "cliente_nome": "...", "drive_link": "...", "dados_caso": "..."}` '
              '— lista em `GET /api/peca/agentes`.' % aid, '',
              '## 4. Prompt completo', '',
              'O prompt de sistema enviado à IA é a soma, nesta ordem, de: (a) instruções da redatora; (b) prompt '
              'do agente; (c) a peça pedida e as orientações dela; (d) o checklist de documentos; (e) o DNA do '
              'escritório; (f) o texto do modelo do escritório escolhido para o caso. A mensagem do usuário leva os dados '
              'do caso, os documentos lidos do Drive, o esqueleto e a jurisprudência verificada.', '',
              '### 4.1 Instruções da redatora (comuns aos três agentes)', '', '```text', ler_prompt('base_redatora.md'),
              '```', '', '### 4.2 Prompt do %s' % a['agente'], '', '```text', ler_prompt(Path(a['prompt']).name), '```',
              '', '### 4.3 Orientações por peça', '']
        for p in a['pecas']:
            for v in (_variantes(a, p) or [None]):
                info = resolver(peca=p['id'], variante=v['id'] if v else None)
                if info['instrucoes']:
                    L.append('**%s**' % info['rotulo'])
                    L += ['- ' + x for x in info['instrucoes']]
                    L.append('')
        L += ['### 4.4 DNA do escritório', '', 'Íntegra em `SISTEMA/backend/app/juridico/DNA_ESCRITORIO.md` '
              '(entra inteiro no prompt).', '',
              '### 4.5 Modelos de referência', '',
              'Os modelos .docx do escritório ficam em `SISTEMA/backend/app/juridico/modelos/pecas/` (fora do git). O '
              'sistema lê o texto do modelo indicado na tabela do item 2; quando há mais de um (ex.: tipo de transação, '
              'consumidor), escolhe pelo assunto do caso. A caixa vermelha "REQUISITOS E APONTAMENTOS" orienta a IA '
              'e nunca vai para a peça.', '',
              '### 4.6 Exemplo do prompt montado', '',
              'Exemplo real do prompt de sistema para **%s** (trecho do DNA e do modelo encurtado):' %
              resolver(peca=a['pecas'][0]['id'], variante=(_variantes(a, a['pecas'][0]) or [{}])[0].get('id'))['rotulo'],
              '', '```text', _exemplo(a), '```', '']
        arq = destino / ('agente_%s.md' % aid)
        arq.write_text('\n'.join(L), encoding='utf-8')
        gerados.append(arq)
    gerados.append(_documentar_analise(destino))
    return gerados


def _desc_modelos(info):
    if info['modelos']:
        return ', '.join('`%s`%s' % (m['arquivo'], ' (só estrutura)' if m.get('uso') == 'estrutura' else '')
                         for m in info['modelos'])
    if info['estrutura']:
        return 'sem modelo próprio — estrutura de `%s`' % info['estrutura']
    return 'sem modelo — DNA'


def _exemplo(a):
    p = a['pecas'][0]
    vs = _variantes(a, p)
    info = resolver(peca=p['id'], variante=vs[0]['id'] if vs else None)
    txt, _ = montar_sistema(info, '', incluir_dna=False)
    corte = txt.find('===== MODELO DO ESCRITÓRIO =====')
    if corte > 0:
        txt = txt[:corte] + '===== DNA DO ESCRITÓRIO =====\n[íntegra do DNA_ESCRITORIO.md]\n\n' + \
            txt[corte:corte + 1500] + '\n[... restante do modelo ...]'
    return txt


def _documentar_analise(destino):
    ck = checklists()
    L = ['# Agente de Análise de Documentos — prompt completo e como usar', '',
         '> Documento gerado a partir da configuração do sistema (`python -m app.juridico.agentes --documentar`).',
         '> Fonte da verdade: `juridico/agentes/analise_documentos.md`, `juridico/checklists_documentos.json` e '
         '`juridico/analise_documentos.py`.', '',
         '## 1. O que faz (contrato, item c)', '',
         'Para cada caso, gera um relatório (no timbrado, .docx, e em JSON) com: documentos recebidos; documentos '
         'faltantes conforme o **checklist próprio da área** (e do benefício/matéria); resumo dos fatos e linha do '
         'tempo; pontos de risco; e sugestão da ação cabível, escolhida da lista fechada de peças dos agentes.', '',
         '## 2. Como usar', '',
         '1. No sistema: **Gerar Peça > Analisar documentos** — escolha a área e o tipo (benefício/matéria/peça), '
         'informe o cliente, o link da pasta do Drive e/ou envie os arquivos, e cole o relato do atendimento.',
         '2. O sistema lê os documentos (PDF, Word, texto e imagem com OCR), faz uma pré-conferência automática '
         'do checklist por palavras-chave e pede à IA o relatório completo.',
         '3. Baixe o relatório (.docx). A sugestão de ação já traz a chave da peça: com um clique a tela pode '
         'abrir o Gerar Peça com área, peça e tipo preenchidos e o relatório anexado ao pedido.', '',
         'Pela API: `POST /api/peca/analise` com `{"area": "execucao_fiscal_defesa", "tipo": "EF_EMBARGOS", "cliente_nome": '
         '"...", "drive_link": "...", "relato": "...", "anexos": [{"nome": "...", "path": "..."}]}`; acompanhe em '
         '`GET /api/peca/jobs/{id}`; resultado em `GET /api/peca/analise/{id}` e o .docx em '
         '`GET /api/peca/jobs/{id}/download`. Checklists em `GET /api/peca/checklists`.', '',
         'Sem IA disponível, o relatório sai só com a conferência automática do checklist (marcado como tal).', '',
         '## 3. Prompt completo', '', '```text', ler_prompt('analise_documentos.md'), '```', '',
         'Junto com o prompt vão: o checklist da área e do tipo (abaixo), a lista fechada de peças da área '
         '(com as chaves), o DNA do escritório, a pré-classificação automática e o texto dos documentos.', '',
         '## 4. Checklists de documentos', '',
         'Editáveis em `SISTEMA/backend/app/juridico/checklists_documentos.json`. (O) = obrigatório.', '',
         '### Base (todo caso)', '']
    L += ['- %s%s' % (i['nome'], ' (O)' if i.get('obrigatorio') else '') for i in ck['base']]
    for aid, a in ck['areas'].items():
        nome = config()['areas'].get(aid, {}).get('nome', aid)
        L += ['', '### %s — comuns da área' % nome, '']
        L += ['- %s%s' % (i['nome'], ' (O)' if i.get('obrigatorio') else '') for i in a.get('comuns') or []]
        for tid, t in (a.get('tipos') or {}).items():
            L += ['', '#### %s — %s (`%s`)' % (nome, t['nome'], tid), '']
            L += ['- %s%s — %s' % (i['nome'], ' (O)' if i.get('obrigatorio') else '', i.get('por_que', ''))
                  for i in t['itens']]
    arq = destino / 'agente_analise_documentos.md'
    arq.write_text('\n'.join(L) + '\n', encoding='utf-8')
    return arq


if __name__ == '__main__':
    import sys
    if '--documentar' in sys.argv:
        for g in documentar():
            print('gerado', g)
    probs = conferir()
    for x in probs:
        print('PROBLEMA:', x)
    total = sum(len(a['pecas']) for a in listar())
    print('%d areas, %d pecas, %d chaves; %s' % (len(listar()), total, len(chaves_validas()),
                                                  'ok' if not probs else '%d problema(s)' % len(probs)))
    sys.exit(1 if probs and '--conferir' in sys.argv else 0)
