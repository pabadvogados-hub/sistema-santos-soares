# -*- coding: utf-8 -*-
"""Analise de Documentos por caso (contrato, item c): documentos recebidos e faltantes conforme o
checklist PROPRIO da area tributaria, resumo dos fatos, pontos de risco e sugestao da acao cabivel.

Reaproveita a leitura de documentos do sistema: intake_escritorio.extrair_texto (pdf, docx, txt e
imagem com OCR) para arquivos enviados e drive_reader.ler_pasta para a pasta do cliente no Drive.

Fluxo de analisar():
  1. le os documentos e o relato do atendimento;
  2. pre-confere o checklist por palavras-chave (nome do arquivo + texto) e identifica o tipo de
     cada documento (CDA, DARF, extrato PGFN, situacao fiscal do e-CAC...) — funciona sem IA;
  3. pede a IA o relatorio (prompt juridico/agentes/analise_documentos.md + checklist + lista fechada
     de pecas da area + DNA) e junta com a pre-conferencia;
  4. devolve o relatorio em dict e, com gerar_docx(), no timbrado.

Teste offline (sem IA, sem Drive):  python -m app.juridico.analise_documentos
"""
import json
import re
from datetime import date
from pathlib import Path

from . import agentes

MAX_DOC = 15000
MAX_TOTAL = 90000
STATUS_ROTULO = {'recebido': 'RECEBIDO', 'incompleto': 'INCOMPLETO', 'faltante': 'FALTANTE',
                 'nao_se_aplica': 'NÃO SE APLICA', 'provavel': 'PROVÁVEL (conferir)'}

# Tipos de documento tributario, pela pre-classificacao (nome do arquivo + inicio do texto).
# Os termos ficam sem acento e em minusculas (ver agentes._norm). A IA confirma ou corrige.
TIPOS_DOCUMENTO = [
    ('Certidão de dívida ativa (CDA)', ['cda', 'certidao de divida ativa']),
    ('DARF / documento de arrecadação', ['darf', 'documento de arrecadacao']),
    ('Extrato da dívida ativa (PGFN / Regularize)', ['regularize', 'pgfn', 'divida ativa', 'sispar']),
    ('Situação fiscal no e-CAC', ['e-cac', 'ecac', 'situacao fiscal']),
    ('DCTF / EFD-Contribuições / EFD-Reinf', ['dctf', 'efd', 'sped', 'reinf']),
    ('Auto de infração / notificação de lançamento', ['auto de infracao', 'notificacao de lancamento', 'nld']),
    ('Execução fiscal (petição, citação, penhora ou bloqueio)', ['execucao fiscal', 'vara federal', 'sisbajud', 'penhora']),
    ('Decisão da DRJ ou do CARF', ['drj', 'carf', 'acordao', 'ementa']),
    ('Balanço, DRE ou DFC', ['balanco', 'dre', 'dfc', 'demonstracao']),
    ('Parcelamento ou transação (com datas de rescisão)', ['parcelamento', 'transacao', 'rescisao', 'rescindido']),
    ('Procuração', ['procuracao', 'outorgante', 'ad judicia']),
    ('Contrato social / cartão CNPJ', ['contrato social', 'cnpj', 'alteracao contratual']),
    ('Documento de identidade', ['cpf', 'carteira de identidade', 'cnh', 'registro geral']),
]


# ------------------------------------------------------------------ tipos de analise
def tipos_da_area(area):
    """Tipos de checklist da area (transacao, execucao, credito...) para a tela escolher."""
    a = (agentes.checklists().get('areas') or {}).get(area)
    if not a:
        raise ValueError('Area invalida: %s (use %s)' % (area, ', '.join(agentes.config()['areas'])))
    return [{'id': k, 'nome': v['nome']} for k, v in (a.get('tipos') or {}).items()]


def listar_checklists():
    ck = agentes.checklists()
    out = {'base': ck.get('base') or [], 'areas': {}}
    for aid, a in (ck.get('areas') or {}).items():
        out['areas'][aid] = {'nome': agentes.config()['areas'].get(aid, {}).get('nome', aid),
                             'comuns': a.get('comuns') or [],
                             'tipos': {k: v for k, v in (a.get('tipos') or {}).items()}}
    return out


def _tipos_normalizados(area, tipo):
    """Aceita o id do checklist ('execucao'), a chave de uma peca ('EF_RECURSO:apelacao') ou vazio."""
    validos = {t['id'] for t in tipos_da_area(area)}
    if not tipo:
        return []
    if tipo in validos:
        return [tipo]
    cfg = agentes.config()['areas'][area]
    for p in cfg['pecas']:  # id de variante ('apelacao', 'via_vetor') -> checklist dela
        for v in agentes._variantes(cfg, p):
            if v['id'] == tipo:
                info = agentes.resolver(peca=p['id'], variante=v['id'])
                return [t for t in info['checklists'] if t in validos]
    info = agentes.resolver(tipo_peca=tipo, area=area)
    return [t for t in info['checklists'] if t in validos]


# ------------------------------------------------------------------ leitura
def ler_documentos(arquivos=None, drive_link=''):
    """[{arquivo, texto, origem}] dos anexos (path local) e da pasta do Drive."""
    docs = []
    from .intake_escritorio import extrair_texto
    for a in arquivos or []:
        nome, caminho = (a.get('nome'), a.get('path')) if isinstance(a, dict) else (Path(a).name, a)
        p = Path(caminho or '')
        if p.exists():
            docs.append({'arquivo': nome or p.name, 'texto': (extrair_texto(str(p)) or '').strip()[:MAX_DOC],
                         'origem': 'anexo'})
    aviso = ''
    if drive_link:
        try:
            from ..drive_reader import ler_pasta
            res = ler_pasta(drive_link)
            if res.get('ok'):
                for bloco in re.split(r'(?m)^===== DOCUMENTO: ', res['texto']):
                    if not bloco.strip():
                        continue
                    nome, _, txt = bloco.partition(' =====\n')
                    docs.append({'arquivo': nome.strip(), 'texto': txt.strip()[:MAX_DOC], 'origem': 'drive'})
            else:
                aviso = 'Drive: %s' % res.get('erro')
        except Exception as e:
            aviso = 'Drive indisponível: %s' % e
    return docs, aviso


# ------------------------------------------------------------------ pre-conferencia (sem IA)
def _casa(palavra, texto):
    w = agentes._norm(palavra).strip()
    if not w:
        return False
    if len(w) <= 4:  # sigla/palavra curta: palavra inteira (aceita plural)
        return re.search(r'(?<![a-z0-9])%ss?(?![a-z0-9])' % re.escape(w), texto) is not None
    return re.search(r'(?<![a-z0-9])%s' % re.escape(w), texto) is not None


def tipo_documento(doc):
    """Tipo tributario provavel do documento (pelo nome e pelo inicio do texto), ou ''."""
    t = agentes._norm(doc['arquivo'] + ' ' + doc['texto'][:4000])
    for rotulo, termos in TIPOS_DOCUMENTO:
        if any(_casa(w, t) for w in termos):
            return rotulo
    return ''


def pre_conferir(itens, docs, relato=''):
    """Para cada item do checklist, os arquivos que parecem atende-lo (palavras no nome ou no inicio do texto)."""
    norm = [(d['arquivo'], agentes._norm(d['arquivo'] + ' ' + d['texto'][:4000])) for d in docs]
    out = []
    for it in itens:
        achados = [arq for arq, t in norm if any(_casa(w, t) for w in it.get('palavras') or [])]
        out.append({'id': it['id'], 'nome': it['nome'], 'obrigatorio': bool(it.get('obrigatorio')),
                    'por_que': it.get('por_que', ''), 'status': 'provavel' if achados else 'faltante',
                    'evidencia': ', '.join(achados[:5]), 'observacao': ''})
    return out


# ------------------------------------------------------------------ IA
def montar_prompt(area, tipos, itens, docs, relato='', pre=None):
    cfg = agentes.config()['areas'][area]
    lista = []
    for p in agentes.listar():
        if p['id'] != area:
            continue
        for pc in p['pecas']:
            if pc.get('variantes'):
                lista += ['- %s | variante: %s (%s)' % (pc['id'], v['id'], v['nome']) for v in pc['variantes']]
            else:
                lista.append('- %s (%s)' % (pc['id'], pc['nome']))
    sistema = '\n\n'.join([
        agentes.ler_prompt('analise_documentos.md'),
        '===== ÁREA: %s =====' % cfg['nome'],
        'CHECKLIST PRÓPRIO (id | documento | obrigatório):\n' + '\n'.join(
            '- %s | %s | %s' % (i['id'], i['nome'], 'sim' if i.get('obrigatorio') else 'não') for i in itens),
        'LISTA FECHADA DE PEÇAS DO AGENTE %s (peca_id | variante):\n%s' % (cfg['nome'].upper(), '\n'.join(lista)),
        '===== DNA DO ESCRITÓRIO (para competência, endereçamento e padrões) =====\n' + agentes.ler_dna()])
    blocos = ['TIPO DE CASO INFORMADO: %s' % (', '.join(tipos) or 'não informado'),
              'DATA DE HOJE: %s' % date.today().strftime('%d/%m/%Y'), '',
              'RELATO DO ATENDIMENTO:', relato or '(não informado)', '',
              'PRÉ-CONFERÊNCIA AUTOMÁTICA (por palavras-chave; confirme ou corrija):']
    blocos += ['- %s: %s%s' % (c['id'], c['status'], (' (%s)' % c['evidencia']) if c['evidencia'] else '')
               for c in pre or []]
    blocos += ['', 'DOCUMENTOS RECEBIDOS (%d):' % len(docs)]
    total = 0
    for d in docs:
        t = d['texto'] or '(sem texto extraível: documento digitalizado/imagem — avaliar pelo nome)'
        t = t[:max(0, min(MAX_DOC, MAX_TOTAL - total))]
        total += len(t)
        blocos += ['===== %s =====' % d['arquivo'], t]
    return sistema, '\n'.join(blocos)


def _ler_json(bruto):
    m = re.search(r'\{.*\}', bruto or '', re.S)
    return json.loads(m.group(0)) if m else {}


# ------------------------------------------------------------------ orquestracao
def analisar(area, tipo='', arquivos=None, drive_link='', relato='', cliente_nome='', usar_ia=True, docs=None):
    """Relatorio da analise (dict). usar_ia=False: so a conferencia automatica do checklist."""
    if area not in agentes.config()['areas']:
        raise ValueError('Area invalida: %s' % area)
    tipos = _tipos_normalizados(area, tipo)
    itens = agentes.itens_checklist(area, tipos)
    aviso = ''
    if docs is None:
        docs, aviso = ler_documentos(arquivos, drive_link)
    pre = pre_conferir(itens, docs, relato)
    rel = {'cliente': cliente_nome, 'area': area, 'area_nome': agentes.config()['areas'][area]['nome'],
           'tipos': tipos, 'data': date.today().strftime('%d/%m/%Y'), 'avisos': [x for x in [aviso] if x],
           'documentos_recebidos': [{'arquivo': d['arquivo'], 'tipo': tipo_documento(d), 'o_que_prova': '',
                                     'datas_valores': '',
                                     'observacao': '' if d['texto'] else 'sem texto extraível'} for d in docs],
           'checklist': pre, 'resumo_fatos': '', 'linha_do_tempo': [], 'pontos_de_risco': [],
           'acao_sugerida': {}, 'perguntas_ao_cliente': [], 'proximos_passos': [], 'ia': False}
    if not usar_ia:
        rel['avisos'].append('Relatório sem IA: só a conferência automática do checklist (por palavras-chave).')
        return rel
    sistema, msg = montar_prompt(area, tipos, itens, docs, relato, pre)
    try:
        from .peca_engine import chamar_ia
        ia = _ler_json(chamar_ia(sistema, msg, max_tokens=8000))
    except Exception as e:
        rel['avisos'].append('IA indisponível (%s): relatório só com a conferência automática.' % e)
        return rel
    return juntar(rel, ia)


def juntar(rel, ia):
    """Junta a resposta da IA ao relatorio-base, mantendo o checklist completo e na ordem do arquivo."""
    rel = dict(rel)
    por_id = {c.get('id'): c for c in ia.get('checklist') or [] if isinstance(c, dict)}
    ck = []
    for c in rel['checklist']:
        x = por_id.get(c['id'])
        if x:
            c = dict(c, status=(x.get('status') or c['status']).lower(), evidencia=x.get('evidencia') or c['evidencia'],
                     observacao=x.get('observacao') or '')
        ck.append(c)
    rel['checklist'] = ck
    for k in ('resumo_fatos', 'linha_do_tempo', 'pontos_de_risco', 'perguntas_ao_cliente', 'proximos_passos'):
        if ia.get(k):
            rel[k] = ia[k]
    if ia.get('documentos_recebidos'):
        rel['documentos_recebidos'] = ia['documentos_recebidos']
    ac = ia.get('acao_sugerida') or {}
    if ac.get('peca_id'):
        try:
            info = agentes.resolver(peca=ac['peca_id'], variante=ac.get('variante') or None, area=rel['area'])
            ac['chave'], ac['rotulo'] = info['chave'], info['rotulo']
        except ValueError as e:
            ac['chave'] = ''
            ac['observacao_sistema'] = 'Sugestão fora da lista fechada: %s' % e
    rel['acao_sugerida'] = ac
    rel['ia'] = True
    return rel


# ------------------------------------------------------------------ relatorio no timbrado
def texto_relatorio(rel):
    L = ['RELATÓRIO DE ANÁLISE DE DOCUMENTOS',
         'Cliente: %s' % (rel.get('cliente') or '[PREENCHER: cliente]'),
         'Área: %s%s' % (rel['area_nome'], (' — ' + ', '.join(rel['tipos'])) if rel.get('tipos') else ''),
         'Data: %s' % rel['data']]
    for a in rel.get('avisos') or []:
        L.append('[ATENÇÃO: %s]' % a)
    L.append('I. DOS DOCUMENTOS RECEBIDOS')
    if rel['documentos_recebidos']:
        L.append('Arquivo | Tipo | O que prova | Datas e valores')
        for d in rel['documentos_recebidos']:
            L.append(' | '.join(_cel(d.get(k)) for k in ('arquivo', 'tipo', 'o_que_prova', 'datas_valores')))
    else:
        L.append('Nenhum documento recebido.')
    L.append('II. DA CONFERÊNCIA DO CHECKLIST DA ÁREA')
    L.append('Documento | Obrigatório | Situação | Evidência / observação')
    for c in rel['checklist']:
        L.append(' | '.join([_cel(c['nome']), 'sim' if c.get('obrigatorio') else 'não',
                             STATUS_ROTULO.get(c['status'], c['status'].upper()),
                             _cel('; '.join(x for x in [c.get('evidencia'), c.get('observacao')] if x) or '–')]))
    falt = [c for c in rel['checklist'] if c['status'] in ('faltante', 'incompleto')]
    L.append('II.I - Documentos a pedir ao cliente')
    if falt:
        L += ['%s) %s%s%s' % (_alinea(i), c['nome'], ' (obrigatório)' if c.get('obrigatorio') else '',
                              (' — ' + c['por_que']) if c.get('por_que') else '') + (';' if i < len(falt) - 1 else '.')
              for i, c in enumerate(falt)]
    else:
        L.append('Nenhum documento do checklist em falta.')
    L.append('III. DO RESUMO DOS FATOS')
    L.append(rel.get('resumo_fatos') or '[PREENCHER: resumo dos fatos — IA indisponível]')
    if rel.get('linha_do_tempo'):
        L.append('Data | Fato | Fonte')
        for f in rel['linha_do_tempo']:
            L.append(' | '.join(_cel(f.get(k)) for k in ('data', 'fato', 'fonte')))
    L.append('IV. DOS PONTOS DE RISCO')
    if rel.get('pontos_de_risco'):
        L += ['%s) %s (gravidade %s)%s' % (_alinea(i), r.get('risco', ''), r.get('gravidade', '-'),
                                           ('. Como mitigar: ' + r['como_mitigar']) if r.get('como_mitigar') else '')
              + (';' if i < len(rel['pontos_de_risco']) - 1 else '.') for i, r in enumerate(rel['pontos_de_risco'])]
    else:
        L.append('[PREENCHER: pontos de risco — IA indisponível]')
    L.append('V. DA AÇÃO CABÍVEL SUGERIDA')
    ac = rel.get('acao_sugerida') or {}
    if ac:
        L.append('Peça sugerida: %s%s.' % (ac.get('rotulo') or ac.get('nome') or ac.get('peca_id', ''),
                                           (' (chave %s)' % ac['chave']) if ac.get('chave') else ''))
        for rot, k in (('Fundamento legal', 'fundamento_legal'), ('Juízo competente', 'juizo_competente'),
                       ('Urgência', 'urgencia'), ('Justificativa', 'justificativa'),
                       ('Fora da lista do agente', 'fora_da_lista'), ('Observação do sistema', 'observacao_sistema')):
            if ac.get(k):
                L.append('%s: %s' % (rot, ac[k]))
    else:
        L.append('[PREENCHER: ação cabível — IA indisponível]')
    if rel.get('perguntas_ao_cliente'):
        L.append('VI. DAS PERGUNTAS AO CLIENTE')
        L += ['%d. %s' % (i, q) for i, q in enumerate(rel['perguntas_ao_cliente'], 1)]
    if rel.get('proximos_passos'):
        L.append('VII. DOS PRÓXIMOS PASSOS')
        L += ['%d. %s' % (i, q) for i, q in enumerate(rel['proximos_passos'], 1)]
    L.append('Relatório de uso interno, para a revisão do sócio responsável. Não enviar ao cliente sem revisão.')
    return '\n'.join(L)


def _cel(v):
    return re.sub(r'\s*\|\s*', ' / ', str(v or '–')).replace('\n', ' ')


def _alinea(i):
    return 'abcdefghijklmnopqrstuvwxyz'[i] if i < 26 else 'z%d' % i


def gerar_docx(rel, destino):
    from .peca_engine import formatar_no_timbrado
    return formatar_no_timbrado(texto_relatorio(rel), destino)


if __name__ == '__main__':  # teste offline: sem IA, sem Drive
    import sys
    import tempfile
    pasta = Path(tempfile.mkdtemp(prefix='analise_'))
    exemplos = {'CDA_inscricao.txt': 'Certidão de Dívida Ativa. Inscrição 80 1 00 000000-00. Execução fiscal.',
                'Extrato_Regularize.txt': 'Regularize PGFN. Extrato da dívida ativa. Parcelamento rescindido em 2025.',
                'RG.txt': 'Registro Geral - Carteira de Identidade',
                'Procuracao_ad_judicia.txt': 'Procuração ad judicia. Outorgante: representante legal.'}
    arqs = []
    for nome, txt in exemplos.items():
        (pasta / nome).write_text(txt, encoding='utf-8')
        arqs.append({'nome': nome, 'path': str(pasta / nome)})
    rel = analisar('execucao_fiscal_defesa', 'execucao', arquivos=arqs, relato='Execução fiscal com penhora de conta.',
                   cliente_nome='CLIENTE TESTE', usar_ia=False)
    st = {c['id']: c['status'] for c in rel['checklist']}
    assert st['cda_execucao'] == 'provavel' and st['documento_representante'] == 'provavel'
    assert st['procuracao'] == 'provavel' and st['situacao_fiscal_ecac'] == 'faltante'
    assert st['cnpj_contrato_social'] == 'faltante' and st['processo_execucao'] == 'provavel'
    assert 'cadunico' not in st and 'bpc_loas' not in str(st)  # nada de checklist de outra area
    tipos_doc = {d['arquivo']: d['tipo'] for d in rel['documentos_recebidos']}
    assert tipos_doc['CDA_inscricao.txt'] == 'Certidão de dívida ativa (CDA)'
    assert tipos_doc['Extrato_Regularize.txt'].startswith('Extrato da dívida ativa')
    assert _tipos_normalizados('execucao_fiscal_defesa', 'execucao') == ['execucao']
    assert _tipos_normalizados('execucao_fiscal_defesa', 'apelacao') == ['recurso_ef']
    assert _tipos_normalizados('transacao_capag', 'via_efetiva') == ['capag']
    assert _tipos_normalizados('recuperacao_creditos', 'memoria_calculo') == ['parecer_credito']
    falso_ia = {'checklist': [{'id': 'procuracao', 'status': 'faltante', 'observacao': 'pedir assinatura digital'}],
                'resumo_fatos': 'Executado com CDA inscrita e penhora de conta bancária.',
                'pontos_de_risco': [{'risco': 'prazo de embargos corrente', 'gravidade': 'alta',
                                     'como_mitigar': 'protocolar antes do vencimento do prazo [CONFERIR]'}],
                'acao_sugerida': {'peca_id': 'EF_EMBARGOS', 'variante': '', 'nome': 'Embargos à execução'}}
    rel2 = juntar(rel, falso_ia)
    assert rel2['acao_sugerida']['chave'] == 'EF_EMBARGOS'
    out = gerar_docx(rel2, Path(sys.argv[1]) if len(sys.argv) > 1 else pasta / 'relatorio.docx')
    print('ok', out)
