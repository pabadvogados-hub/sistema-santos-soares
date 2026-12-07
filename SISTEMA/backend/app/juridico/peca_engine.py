# -*- coding: utf-8 -*-
"""Motor de peca da Santos & Soares: texto pela IA (agente da area + DNA + modelo da Dra.) e
formatacao no TIMBRADO.docx.

Usado por routers/peca.py (Gerar Peca e Analise de Documentos), por juridico/intake_escritorio.py
(ficha do cliente) e pela skill .claude/skills/timbrado/montar_peca.py (formatar_no_timbrado).

- gerar_texto_peca(): com area/peca/variante (ou tipo_peca='PREV_INICIAL:bpc_loas') usa o AGENTE da
  area, com a lista fechada de juridico/agentes_pecas.json; sem isso, cai no modo generico (base +
  DNA), que atende a tela antiga.
- formatar_no_timbrado(): abre juridico/modelos/TIMBRADO.docx (papel timbrado SANTOS_SOARES: logo no cabecalho,
  rodape com sedes/telefone/site) e escreve o corpo no padrao das pecas reais da Dr. João Pedro Soares (ver
  DNA_ESCRITORIO.md, secao 2): Proxima Nova 12, entrelinha 1,5, justificado, recuo de 1,27 cm na primeira
  linha, margens do timbrado (sup 4 / inf 2,75 / esq e dir 1,27 cm, cabecalho a 1 cm), titulos "I. DA ..."
  em negrito e caixa alta, subtitulos "IV.I - ...", citacao entre aspas recuada (10 pt, italico, simples),
  DOC01 em negrito e azul, [PREENCHER] em amarelo, "Termos em que," / "Pede deferimento." com recuo,
  "Sao Paulo, data do protocolo eletronico." centralizado e assinatura centralizada em negrito.
"""
import os
import re
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DNA = AQUI / 'DNA_ESCRITORIO.md'
TIMBRADO = Path(os.getenv('ESC_TIMBRADO_DOCX') or (AQUI / 'modelos' / 'TIMBRADO.docx'))
MODELO = os.getenv('ESC_MODELO_PECA', 'claude-opus-5-5')
# Padrao das pecas reais da Dr. João Pedro Soares (contestacao e agravo .docx, peticao .pdf, 2024): Proxima Nova 12.
# Fallback: o .docx sai com 'Proxima Nova' (fonte comercial) e o motor registra no fontTable a alternativa
# FONTE_ALTERNATIVA (w:altName, padrao Arial), que o Word usa quando a maquina nao tem a Proxima Nova.
# Para trocar a fonte de vez (ex.: maquina/servidor sem a fonte e PDF gerado no LibreOffice): ESC_FONTE_PECA.
FONTE = os.getenv('ESC_FONTE_PECA') or 'Proxima Nova'
FONTE_ALTERNATIVA = os.getenv('ESC_FONTE_PECA_ALTERNATIVA') or 'Arial'
TAMANHO = float(os.getenv('ESC_TAMANHO_PECA') or '12')
ENTRELINHA = float(os.getenv('ESC_ENTRELINHA_PECA') or '1.5')
# recuo da 1a linha: 1,27 cm na contestacao e na peticao (o agravo usou 1,5 cm)
RECUO_CM = float(os.getenv('ESC_RECUO_PECA_CM') or '1.27')
# citacao longa (lei, decisao, ementa): padrao do agravo = recuo esquerdo 1,5 cm, 10 pt, italico, entrelinha
# simples; a contestacao usou recuo de 5 cm em 12 pt. [CONFERIR com a Dra. qual dos dois ela prefere]
CITACAO_RECUO_CM = float(os.getenv('ESC_CITACAO_RECUO_CM') or '1.5')
CITACAO_TAMANHO = float(os.getenv('ESC_CITACAO_TAMANHO') or '10')
# margens do papel timbrado SANTOS_SOARES (folha de rosto em Word): sup 4,0 / inf 2,75 / esq e dir 1,27 cm,
# cabecalho a 1,0 cm da borda. (As pecas de 2024 no timbrado antigo usavam esq 2,5 / dir 1,75.)
MARGENS_CM = {k: float(os.getenv('ESC_MARGEM_%s_CM' % k.upper()) or v)
              for k, v in (('sup', '4.0'), ('inf', '2.75'), ('esq', '1.27'), ('dir', '1.27'))}
CABECALHO_CM = float(os.getenv('ESC_CABECALHO_CM') or '1.0')
ADVOGADA = os.getenv('ESC_ADVOGADA_NOME', 'CRISTIANE DE OLIVEIRA SILVA')
OAB = os.getenv('ESC_ADVOGADA_OAB', 'OAB/SP Nº 126.126')
AZUL_DOC = '0070C0'
AVISO_SEM_TIMBRADO = ('[ATENÇÃO: papel timbrado não encontrado (%s; configure ESC_TIMBRADO_DOCX ou copie o '
                      'TIMBRADO.docx na instalação). Este arquivo saiu SEM o timbrado e não deve ser protocolado assim.]')


def timbrado_disponivel(modelo=None):
    """True quando o papel timbrado (fora do git) existe no caminho configurado."""
    return Path(modelo or TIMBRADO).is_file()


def ler_dna():
    return DNA.read_text(encoding='utf-8') if DNA.exists() else ''


def _chave_anthropic():
    try:
        from dotenv import dotenv_values
        from ..config import ENV_CENTRAL
        v = dotenv_values(str(ENV_CENTRAL)) if ENV_CENTRAL.exists() else {}
    except Exception:
        v = {}
    return (v.get('ANTHROPIC_API_KEY') or os.environ.get('ANTHROPIC_API_KEY') or '').strip()


def montar_prompt(dados_caso, tipo_peca, esqueleto='', jurisprudencia=''):
    partes = ['PEÇA PEDIDA: %s' % (tipo_peca or ''), '', 'DADOS DO CASO E DOS AUTOS:', dados_caso or '']
    if esqueleto:
        partes += ['', 'ESQUELETO / ORIENTAÇÃO DA ADVOGADA (siga a ordem dos tópicos):', esqueleto]
    if jurisprudencia:
        partes += ['', 'JURISPRUDÊNCIA VERIFICADA (use só esta):', jurisprudencia]
    from datetime import date
    partes += ['', 'Data de hoje: %s.' % data_extenso(date.today())]
    return '\n'.join(partes)


def montar_sistema_peca(dados_caso='', tipo_peca='', area=None, peca=None, variante=None, modelo_ref=None,
                        incluir_amostras=True):
    """(sistema, info, modelo_usado). info=None no modo generico (tipo de peca fora da lista dos agentes)."""
    from . import agentes
    try:
        info = agentes.resolver(tipo_peca=tipo_peca, area=area, peca=peca, variante=variante)
    except ValueError:
        if area or peca or variante:
            raise
        return agentes.sistema_generico() if incluir_amostras else agentes.ler_prompt('base_redatora.md'), None, ''
    sistema, modelo_usado = agentes.montar_sistema(info, dados_caso, modelo_ref, incluir_dna=incluir_amostras)
    return sistema, info, modelo_usado


def gerar_texto_peca(dados_caso, tipo_peca, esqueleto='', jurisprudencia='', incluir_amostras=True,
                     max_tokens=16000, area=None, peca=None, variante=None, modelo_ref=None):
    """Devolve o texto puro da peca (um paragrafo por linha)."""
    sistema, info, _ = montar_sistema_peca(dados_caso, tipo_peca, area, peca, variante, modelo_ref, incluir_amostras)
    nome = info['rotulo'] if info else tipo_peca
    msg = montar_prompt(dados_caso, nome, esqueleto, jurisprudencia)
    return limpar(chamar_ia(sistema, msg, max_tokens=max_tokens))


def chamar_ia(sistema, msg, max_tokens=16000):
    """Assinatura (claude -p) ou API Anthropic; se falhar, IA de reserva. Devolve o texto bruto."""
    chave = _chave_anthropic()
    erro = None
    modo = (os.getenv('ESC_IA_PECA') or ('api' if chave else 'cli')).lower()
    if modo == 'cli':  # Claude Code da assinatura do escritorio (sem credito de API)
        try:
            return _via_cli(sistema, msg)
        except Exception as e:
            erro = e
    if chave and modo != 'cli':
        try:
            import anthropic
            cli = anthropic.Anthropic(api_key=chave)
            r = cli.messages.create(model=MODELO, max_tokens=max_tokens, system=sistema,
                                    messages=[{'role': 'user', 'content': msg}])
            return ''.join(b.text for b in r.content if getattr(b, 'type', '') == 'text')
        except Exception as e:  # sem credito, fora do ar: tenta a reserva
            erro = e
    try:
        from .. import ia_reserva
        if ia_reserva.disponivel():
            return ia_reserva.texto(sistema, [{'role': 'user', 'content': msg}], max_tokens=max_tokens,
                                    modelo=ia_reserva.MODELO_PRO)
    except Exception as e:
        erro = erro or e
    raise RuntimeError('Nenhuma IA disponivel (%s)' % (erro or 'sem ANTHROPIC_API_KEY/GEMINI_API_KEY'))


def _via_cli(sistema, msg, timeout=None):
    """claude -p com o prompt de sistema; usa a assinatura logada na maquina (CLAUDE_CODE_OAUTH_TOKEN no servidor)."""
    import shutil
    import subprocess
    exe = os.getenv('ESC_CLAUDE_BIN') or shutil.which('claude') or '/usr/local/bin/claude'
    env = dict(os.environ)
    env.pop('ANTHROPIC_API_KEY', None)
    r = subprocess.run([exe, '-p', '--model', os.getenv('ESC_MODELO_PECA_CLI', 'opus'), '--append-system-prompt',
                        sistema], input=msg, capture_output=True, text=True, encoding='utf-8',
                       env=env, timeout=timeout or int(os.getenv('ESC_TIMEOUT_PECA') or '900'))
    if r.returncode or not r.stdout.strip():
        raise RuntimeError('claude -p falhou (%s): %s' % (r.returncode, (r.stderr or r.stdout)[-400:]))
    return r.stdout


def limpar(texto):
    t = (texto or '').replace('\r\n', '\n')
    t = re.sub(r'^\s*#+\s*', '', t, flags=re.M)
    t = t.replace('**', '')
    t = re.sub(r'^```\w*\s*$', '', t, flags=re.M)
    return re.sub(r'\n{3,}', '\n\n', t).strip()


MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro',
         'novembro', 'dezembro']


def data_extenso(d):
    return '%d de %s de %d' % (d.day, MESES[d.month - 1], d.year)


# ---------------------------------------------------------------- formatacao
_ENDERECAMENTO = re.compile(r'^(EXCELENT[IÍ]SSIM|ILUSTR[IÍ]SSIM|AO\s|AOS\s|À\s|AS\s|EGR[EÉ]GI|COLEND|MERIT[IÍ]SSIM)', re.I)
_PROCESSO = re.compile(r'^(Processo|Autos)\s*(n[º°o.]|número)', re.I)
# titulo das pecas reais: "I. DA TEMPESTIVIDADE" (romano + ponto); aceita tambem "I — DA ..."
_TITULO = re.compile(r'^[IVXL]+(\.\s+|\s*[—–-]\s+)\S')
# subtitulo das pecas reais: "IV.I - Dissolução do casamento:"; aceita tambem "IV.1 — ..."
_SUBTITULO = re.compile(r'^[IVXL]+(\.(?:[IVXL]+|\d+))+\.?\s*[—–-]\s+\S')
_ALINEA = re.compile(r'^(\[[^\]]{0,6}\]|[a-z]{1,2})\)\s')
_NUMERADO = re.compile(r'^\d{1,2}\.\s')
_PARTES = re.compile(r'^(Cliente|Área|Data|Recorrentes?|Recorrid[oa]s?(\(a\))?|Apelantes?|Apelad[oa]s?(\(a\))?|Processo de origem|Origem|'
                     r'Agravantes?|Agravad[oa]s?|Embargantes?|Embargad[oa]s?|Segurad[oa]|NB|Benefício)\s*:', re.I)
_FECHO = re.compile(r'^(Termos em que|Nestes termos|Pede deferimento)', re.I)
_DATA_PROTOCOLO = re.compile(r"^[A-ZÀ-Ú][\wÀ-ú .'/-]{1,40}, data do protocolo( eletr[oô]nico)?\.?$", re.I)
# citacao longa em linha propria, entre aspas (pode terminar com a referencia entre parenteses)
_CITACAO = re.compile(r'^[“"«].{20,}[”"»]\s*(\([^)]{0,200}\))?\.?$')
_DATA_LOCAL = re.compile(r"^[A-ZÀ-Ú][\wÀ-ú .'/-]{1,40}, (\d{1,2}º?|\[[^\]]+\]) de ([a-zç]+|\[[^\]]+\]) de (\d{4}|\[[^\]]+\])\.?$")
_OAB_LINHA = re.compile(r'^OAB/[A-Z]{2}\s*(n[º°o.]\s*)?\d{1,3}(\.\d{3})*$', re.I)
_TABELA = re.compile(r'\S\s*\|\s*\S.*\|')
_DESTAQUES = re.compile(r'(?P<doc>\bDOC\s?\d{2,3}\b)|(?P<marca>\[(?:PREENCHER|CONFERIR|ATENÇÃO|ATENCAO)[^\]]*\])')
_CAIXA_ALTA = re.compile(r"(?<![\wÀ-ú])((?:[A-ZÀ-Ý0-9][A-ZÀ-Ý0-9ºª().'/&-]*)(?:[ ]+(?:[–—-][ ]+)?[A-ZÀ-Ý0-9][A-ZÀ-Ý0-9ºª().'/&-]*)+)")


def _so_caixa_alta(s):
    letras = re.sub(r'[^A-Za-zÀ-ú]', '', s)
    return len(letras) > 3 and s.upper() == s


def _eh_titulo(p):  # compat: usado por quem importava daqui
    s = p.strip()
    return 3 < len(s) <= 160 and _so_caixa_alta(s) and not s.endswith((';', ','))


def _eh_rotulo(s):
    return (len(s) <= 80 and not s.endswith(('.', ';', ':', ',', '?', '!')) and ':' not in s and not _so_caixa_alta(s)
            and not _ALINEA.match(s) and not _NUMERADO.match(s) and len(s.split()) <= 10)


def _ajustar_marca_dagua(doc):
    """A folha timbrada vem como imagem no cabecalho centralizada na MARGEM; com margens assimetricas ela
    sairia deslocada. Passa a posicao para a PAGINA (centralizada), em todos os cabecalhos."""
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    vml = '{urn:schemas-microsoft-com:vml}shape'
    w10 = '{urn:schemas-microsoft-com:office:word}wrap'
    for rel in doc.part.rels.values():
        if rel.reltype not in (RT.HEADER, RT.FOOTER):
            continue
        el = rel.target_part.element
        for sh in el.iter(vml):
            st = sh.get('style') or ''
            st = re.sub(r'mso-position-horizontal-relative:\s*margin', 'mso-position-horizontal-relative:page', st)
            st = re.sub(r'mso-position-vertical-relative:\s*margin', 'mso-position-vertical-relative:page', st)
            st = re.sub(r'margin-(left|top):[^;]*;?', '', st)
            sh.set('style', st)
        for wr in el.iter(w10):
            for k in ('anchorx', 'anchory'):
                if wr.get(k) == 'margin':
                    wr.set(k, 'page')


def _registrar_fonte_alternativa(doc):
    """Registra FONTE no fontTable com w:altName=FONTE_ALTERNATIVA: o Word usa a alternativa quando a maquina
    nao tem a Proxima Nova (fonte comercial), em vez de cair numa fonte qualquer."""
    if not FONTE_ALTERNATIVA or FONTE_ALTERNATIVA == FONTE:
        return
    from lxml import etree
    from docx.oxml.ns import qn
    for part in doc.part.package.iter_parts():
        if str(part.partname) != '/word/fontTable.xml':
            continue
        el = getattr(part, '_element', None)
        raiz = el if el is not None else etree.fromstring(part.blob)
        fonte = next((f for f in raiz.findall(qn('w:font')) if f.get(qn('w:name')) == FONTE), None)
        if fonte is None:
            fonte = etree.SubElement(raiz, qn('w:font'))
            fonte.set(qn('w:name'), FONTE)
        alt = fonte.find(qn('w:altName'))
        if alt is None:
            alt = etree.Element(qn('w:altName'))
            fonte.insert(0, alt)
        alt.set(qn('w:val'), FONTE_ALTERNATIVA)
        # familia sem serifa e largura variavel (como a Proxima Nova): sem isso o LibreOffice cai numa serifada
        for tag, val in (('w:family', 'swiss'), ('w:pitch', 'variable')):
            if fonte.find(qn(tag)) is None:
                el_ = etree.SubElement(fonte, qn(tag))
                el_.set(qn('w:val'), val)
        if el is None:
            part._blob = etree.tostring(raiz, xml_declaration=True, encoding='UTF-8', standalone=True)
        return


def _padrao_do_documento(doc):
    """Estilo Normal e padroes do documento na fonte/tamanho/entrelinha das pecas (o timbrado vem do Google
    Docs com Calibri 11 e idioma 'pt_BR', que o Word nao reconhece para a revisao ortografica)."""
    from docx.oxml.ns import qn
    from docx.shared import Pt
    estilos = doc.styles.element
    for rf in estilos.iter(qn('w:rFonts')):
        if rf.getparent() is not None and rf.getparent().getparent() is not None                 and rf.getparent().getparent().tag == qn('w:rPrDefault'):
            for k in ('w:ascii', 'w:hAnsi', 'w:cs', 'w:eastAsia'):
                rf.set(qn(k), FONTE)
    for lg in estilos.iter(qn('w:lang')):
        for k in ('w:val', 'w:eastAsia', 'w:bidi'):
            if (lg.get(qn(k)) or '').replace('-', '_').lower() == 'pt_br':
                lg.set(qn(k), 'pt-BR')
    try:
        normal = next(st for st in doc.styles if st.type == 1 and (st.name or '').lower() == 'normal')
        normal.font.name, normal.font.size = FONTE, Pt(TAMANHO)
        rpr = normal.element.get_or_add_rPr()
        rf = rpr.find(qn('w:rFonts'))
        if rf is not None:
            for k in ('w:ascii', 'w:hAnsi', 'w:cs', 'w:eastAsia'):
                rf.set(qn(k), FONTE)
        normal.paragraph_format.line_spacing = ENTRELINHA
    except Exception:
        pass
    try:
        _registrar_fonte_alternativa(doc)
    except Exception:
        pass


def formatar_no_timbrado(texto, out_path, modelo=None):
    """Grava `texto` no timbrado do escritorio, no padrao do DNA/modelos da Dra. Devolve o caminho."""
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    base = Path(modelo or TIMBRADO)
    sem_timbrado = not base.is_file()
    if sem_timbrado:
        # o TIMBRADO.docx fica fora do git (copiar na instalacao): sem ele o arquivo sai em papel branco, e isso
        # precisa aparecer no log e no proprio documento, nunca passar calado
        import logging
        logging.getLogger('peca_engine').warning('TIMBRADO.docx nao encontrado em %s: documento sem papel timbrado', base)
    doc = Document(str(base)) if not sem_timbrado else Document()
    corpo = doc.element.body
    for el in list(corpo):  # mantem cabecalho/rodape (sectPr), limpa o corpo do modelo
        if el.tag != qn('w:sectPr'):
            corpo.remove(el)
    for s in doc.sections:
        s.top_margin, s.bottom_margin = Cm(MARGENS_CM['sup']), Cm(MARGENS_CM['inf'])
        s.left_margin, s.right_margin = Cm(MARGENS_CM['esq']), Cm(MARGENS_CM['dir'])
        s.header_distance = Cm(CABECALHO_CM)
    _ajustar_marca_dagua(doc)
    _padrao_do_documento(doc)
    doc.core_properties.author = 'Santos & Soares'
    doc.core_properties.last_modified_by = 'Santos & Soares'

    def fonte(r, tam=None):
        r.font.name = FONTE
        r.font.size = Pt(tam or TAMANHO)
        rpr = r._element.get_or_add_rPr()
        rf = rpr.find(qn('w:rFonts'))
        if rf is None:
            rf = rpr.makeelement(qn('w:rFonts'), {})
            rpr.insert(0, rf)
        for k in ('w:ascii', 'w:hAnsi', 'w:cs', 'w:eastAsia'):
            rf.set(qn(k), FONTE)

    def escrever(p, txt, negrito=False, caixa_alta_negrito=False, tam=None, italico=False):
        """Quebra o texto em runs: DOC01 negrito azul, [PREENCHER..] amarelo, nomes em CAIXA ALTA em negrito."""
        spans = []  # (ini, fim, tipo)
        for m in _DESTAQUES.finditer(txt):
            spans.append((m.start(), m.end(), 'doc' if m.group('doc') else 'marca'))
        if caixa_alta_negrito:
            for m in _CAIXA_ALTA.finditer(txt):
                trecho = m.group(1).strip(' -–—')
                if len(re.sub(r'[^A-ZÀ-Ý]', '', trecho)) < 6 or ADVOGADA in trecho or trecho.startswith('OAB'):
                    continue
                ini = m.start(1) + m.group(1).find(trecho)
                if not any(a < ini + len(trecho) and ini < b for a, b, _ in spans):
                    spans.append((ini, ini + len(trecho), 'caixa'))
        spans.sort()
        pos = 0
        pedacos = []
        for a, b, tipo in spans:
            if a > pos:
                pedacos.append((txt[pos:a], None))
            pedacos.append((txt[a:b], tipo))
            pos = b
        if pos < len(txt):
            pedacos.append((txt[pos:], None))
        for trecho, tipo in pedacos:
            r = p.add_run(trecho)
            fonte(r, tam)
            r.bold = negrito or tipo in ('doc', 'caixa')
            if italico:
                r.italic = True
            if tipo == 'doc':
                r.font.color.rgb = RGBColor.from_string(AZUL_DOC)
            elif tipo == 'marca':
                r.font.highlight_color = WD_COLOR_INDEX.YELLOW

    def par(txt, negrito=False, recuo=True, esq=0.0, alin=WD_ALIGN_PARAGRAPH.JUSTIFY, antes=0, depois=6,
            manter=False, caixa_alta_negrito=False, italico=False, tam=None, entrelinha=None):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.alignment = alin
        pf.first_line_indent = Cm(RECUO_CM) if recuo else Cm(0)
        pf.left_indent = Cm(esq)
        pf.line_spacing = entrelinha or ENTRELINHA
        pf.space_before = Pt(antes)
        pf.space_after = Pt(depois)
        if manter:
            pf.keep_with_next = True
        if txt:
            escrever(p, txt, negrito, caixa_alta_negrito, tam=tam, italico=italico)
        return p

    def tabela(linhas):
        rows = [[c.strip() for c in l.strip().strip('|').split('|')] for l in linhas]
        ncol = max(len(r) for r in rows)
        t = doc.add_table(rows=len(rows), cols=ncol)
        t.style = 'Table Grid' if 'Table Grid' in [s.name for s in doc.styles] else t.style
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, r in enumerate(rows):
            for j in range(ncol):
                cel = t.cell(i, j)
                cel.text = ''
                p = cel.paragraphs[0]
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.0
                escrever(p, r[j] if j < len(r) else '', negrito=(i == 0 or r[0].upper().startswith('TOTAL')), tam=TAMANHO - 2)
        _bordas(t)
        par('', recuo=False, depois=0)

    if sem_timbrado:
        par(AVISO_SEM_TIMBRADO % base, recuo=False, depois=12)
    linhas = [l.strip() for l in limpar(texto).split('\n')]
    linhas = [l for l in linhas if l]
    estado = 'inicio'  # inicio -> cabecalho (enderecamento/processo) -> corpo
    i = 0
    ultimo_vazio = False
    assinou = False
    while i < len(linhas):
        s = linhas[i]
        if _TABELA.search(s):
            grupo = []
            while i < len(linhas) and _TABELA.search(linhas[i]):
                if not re.fullmatch(r'[\s|:\-–—]+', linhas[i]):
                    grupo.append(linhas[i])
                i += 1
            if grupo:
                tabela(grupo)
            continue
        i += 1
        if s.upper() == ADVOGADA.upper():
            if not ultimo_vazio:
                par('', recuo=False, depois=0)
            par(s, negrito=True, recuo=False, alin=WD_ALIGN_PARAGRAPH.CENTER, depois=0, manter=True)
            assinou = True
        elif _OAB_LINHA.match(s):
            # pecas reais: "OAB/SP Nº 126.126" centralizado e em negrito, logo abaixo do nome
            par(s, negrito=True, recuo=False, alin=WD_ALIGN_PARAGRAPH.CENTER, depois=12)
        elif _DATA_PROTOCOLO.match(s) or _DATA_LOCAL.match(s):
            # "São Paulo, data do protocolo eletrônico." centralizado (contestação e petição)
            par(s, recuo=False, alin=WD_ALIGN_PARAGRAPH.CENTER, antes=12, depois=12, manter=True)
        elif estado == 'inicio' and _so_caixa_alta(s):
            # enderecamento: negrito, sem recuo, espaco grande antes do processo/qualificacao
            par(s, negrito=True, recuo=False, depois=48 if _ENDERECAMENTO.match(s) else 12)
            estado = 'cabecalho'
        elif _PROCESSO.match(s) and (estado in ('inicio', 'cabecalho') or len(s) <= 80):
            par(s, negrito=True, recuo=False, depois=12 if estado != 'corpo' else 0)
            estado = 'cabecalho'
        elif estado in ('inicio', 'cabecalho') and _PARTES.match(s) and len(s) <= 200:
            # "Origem: ...", "Agravante: ...", "Agravado: ..." logo abaixo do processo (agravo)
            par(s, recuo=False, depois=0)
        elif estado == 'cabecalho' and len(s) > 120:
            # qualificacao: com o recuo da 1a linha, nome da parte (e da acao) em negrito
            par(s, antes=12, depois=6, caixa_alta_negrito=True)
            estado = 'corpo'
        elif _SUBTITULO.match(s):
            par(s, negrito=True, antes=10, depois=6, manter=True)
            estado = 'corpo'
        elif _TITULO.match(s) and (_so_caixa_alta(s) or not re.match(r'^[IVXL]+\.\s', s)):
            # "I. DA TEMPESTIVIDADE": negrito, caixa alta, com o recuo da 1a linha (agravo)
            par(s, negrito=True, antes=18, depois=10, manter=True)
            estado = 'corpo'
        elif _so_caixa_alta(s) and len(s) <= 60 and s.endswith(','):
            # saudacao das razoes: "COLENDA CÂMARA," / "NOBRES DESEMBARGADORES,"
            par(s, negrito=True, recuo=False, depois=0, manter=True)
            estado = 'corpo'
        elif _so_caixa_alta(s) and len(s) <= 220 and not s.endswith((';', ',')):
            # nome da peca em linha propria ("CONTESTAÇÃO", "RAZÕES DO AGRAVO DE INSTRUMENTO")
            p = par(s, negrito=True, recuo=False, alin=WD_ALIGN_PARAGRAPH.CENTER, antes=12, depois=12, manter=True)
            if assinou and re.match(r'^(CONTRA)?RAZ[OÕ]ES\b', s):
                p.paragraph_format.page_break_before = True  # razoes em folha propria, depois da interposicao
            estado = 'corpo'
        elif _CITACAO.match(s) and estado == 'corpo':
            # citacao longa: recuo esquerdo, menor, italico, entrelinha simples
            par(s, recuo=False, esq=CITACAO_RECUO_CM, italico=True, tam=CITACAO_TAMANHO, entrelinha=1.0,
                antes=6, depois=12)
        elif _PARTES.match(s):
            par(s, recuo=False, depois=4)
        elif _ALINEA.match(s) or _NUMERADO.match(s):
            # alineas dos pedidos com o mesmo recuo da 1a linha do corpo (agravo)
            par(s)
        elif _FECHO.match(s):
            # "Termos em que," / "Pede deferimento." em linhas proprias, com recuo
            par(s, antes=6 if s.lower().startswith(('termos', 'nestes')) else 0, depois=0, manter=True)
        elif _eh_rotulo(s) and estado == 'corpo':
            par(s, negrito=True, recuo=False, antes=6, depois=6, manter=True)
        else:
            par(s, caixa_alta_negrito=(estado == 'cabecalho'))
            estado = 'corpo'
        ultimo_vazio = False
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    return str(out)


def _bordas(tabela):
    from docx.oxml.ns import qn
    tbl = tabela._tbl
    tblpr = tbl.tblPr
    b = tblpr.find(qn('w:tblBorders'))
    if b is None:
        b = tblpr.makeelement(qn('w:tblBorders'), {})
        tblpr.append(b)
    for lado in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        e = b.find(qn('w:' + lado))
        if e is None:
            e = b.makeelement(qn('w:' + lado), {})
            b.append(e)
        e.set(qn('w:val'), 'single')
        e.set(qn('w:sz'), '4')
        e.set(qn('w:color'), '7F7F7F')


EXEMPLO = """AO JUÍZO DE DIREITO DA [___]ª VARA DA FAMÍLIA E SUCESSÕES DO FORO REGIONAL [___] DA COMARCA DE SÃO PAULO - SP
Processo nº 0000000-00.0000.8.26.0000
FULANA DE TAL, brasileira, casada, do lar, portadora do RG nº 00.000.000-0 SSP/SP e inscrita no CPF sob nº 000.000.000-00, residente e domiciliada na Rua [PREENCHER: endereço], São Paulo - SP, vem, por intermédio de sua advogada, devidamente constituída nos autos, com escritório profissional localizado à Av. Deputado Emílio Carlos, nº 188, Limão, São Paulo - SP, onde recebe notificações e intimações, perante Vossa Excelência, apresentar:
CONTESTAÇÃO
I. SÍNTESE FÁTICA
A Requerida não se opõe ao divórcio, mas a partilha dos bens comuns precisa ser feita agora (DOC03).
II. DOS PONTOS CONTROVERSOS
II.I - Dos bens a partilhar
O imóvel da matrícula nº [PREENCHER: matrícula] foi adquirido na constância do casamento (DOC04).
Quanto aos bens móveis
1. Veículo [PREENCHER: modelo e placa].
Dispõe o Código Civil:
“Art. 1.658. No regime de comunhão parcial, comunicam-se os bens que sobrevierem ao casal, na constância do casamento, com as exceções dos artigos seguintes.”
III. DOS PEDIDOS
Diante do exposto, requer-se a Vossa Excelência:
a) a partilha dos bens comuns na proporção de 50% para cada parte;
b) a condenação do Requerente ao pagamento das custas processuais e dos honorários advocatícios.
Item | Base | Valor
Imóvel | Valor venal 2026 | R$ 180.000,00
TOTAL | – | R$ 180.000,00
IV. DAS PUBLICAÇÕES
Por fim, requer que as publicações, via imprensa oficial, sejam realizadas exclusivamente em nome de Cristiane de Oliveira Silva – OAB/SP nº 238431, sob pena de nulidade.
Termos em que,
Pede deferimento.
São Paulo, data do protocolo eletrônico.
CRISTIANE DE OLIVEIRA SILVA
OAB/SP Nº 126.126"""


if __name__ == '__main__':  # teste offline: so formatacao, sem IA
    import sys
    import tempfile
    import zipfile
    from docx import Document
    destino = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / 'teste_timbrado_advp.docx'
    out = formatar_no_timbrado(EXEMPLO, destino)
    d = Document(out)
    ps = [p for p in d.paragraphs if p.text.strip()]
    sec = d.sections[0]
    assert ps[0].runs[0].bold and ps[0].paragraph_format.first_line_indent == 0
    assert all(r.font.name == FONTE and r.font.size.pt in (TAMANHO, CITACAO_TAMANHO)
               for p in ps for r in p.runs if r.text.strip())
    citacao = next(p for p in ps if p.text.startswith('“Art. 1.658'))
    assert abs(citacao.paragraph_format.left_indent.cm - CITACAO_RECUO_CM) < 0.01 and citacao.runs[0].italic
    assert citacao.runs[0].font.size.pt == CITACAO_TAMANHO and citacao.paragraph_format.line_spacing == 1.0
    assert all(p.paragraph_format.line_spacing == ENTRELINHA for p in ps if p is not citacao)
    qualif = next(p for p in ps if p.text.startswith('FULANA DE TAL'))
    assert abs(qualif.paragraph_format.first_line_indent.cm - RECUO_CM) < 0.01
    assert [r.text for r in qualif.runs if r.bold][0] == 'FULANA DE TAL'
    corpo = next(p for p in ps if p.text.startswith('A Requerida não'))
    assert abs(corpo.paragraph_format.first_line_indent.cm - RECUO_CM) < 0.01
    assert corpo.alignment == 3  # justificado
    doc03 = next(r for r in corpo.runs if r.text == 'DOC03')
    assert doc03.bold and str(doc03.font.color.rgb) == AZUL_DOC
    assert next(p for p in ps if p.text == 'CONTESTAÇÃO').alignment == 1
    titulo = next(p for p in ps if p.text.startswith('I. SÍNTESE'))
    assert titulo.runs[0].bold
    assert next(p for p in ps if p.text.startswith('II.I - ')).runs[0].bold
    fecho = next(p for p in ps if p.text == 'Termos em que,')
    assert abs(fecho.paragraph_format.first_line_indent.cm - RECUO_CM) < 0.01
    assert next(p for p in ps if p.text.startswith('São Paulo, data do protocolo')).alignment == 1
    nome = [p for p in ps if p.text == ADVOGADA][-1]
    assert nome.alignment == 1 and nome.runs[0].bold  # centralizado
    oab = [p for p in ps if p.text == OAB][0]
    assert oab.alignment == 1 and oab.runs[0].bold
    assert d.tables and len(d.tables[0].rows) == 3
    for k, v in (('sup', sec.top_margin), ('inf', sec.bottom_margin), ('esq', sec.left_margin), ('dir', sec.right_margin)):
        assert abs(v.cm - MARGENS_CM[k]) < 0.01, (k, v.cm)
    assert abs(sec.header_distance.cm - CABECALHO_CM) < 0.01
    assert 'imagedata' in sec.header._element.xml or 'graphic' in sec.header._element.xml, 'timbrado sem imagem no cabecalho'
    with zipfile.ZipFile(out) as z:
        tabela_fontes = z.read('word/fontTable.xml').decode('utf-8')
    assert FONTE_ALTERNATIVA == FONTE or ('w:name="%s"' % FONTE in tabela_fontes and FONTE_ALTERNATIVA in tabela_fontes)
    assert not any(p.text.startswith('[ATENÇÃO: papel timbrado') for p in ps), 'aviso de timbrado com o timbrado presente'
    # sem o TIMBRADO.docx (fica fora do git): o arquivo sai, mas com o aviso destacado no topo
    sem = formatar_no_timbrado(EXEMPLO, destino.with_name('teste_sem_timbrado.docx'), modelo=destino.with_name('nao_existe.docx'))
    p0 = Document(sem).paragraphs[0]
    assert p0.text.startswith('[ATENÇÃO: papel timbrado não encontrado') and p0.runs[0].font.highlight_color == 7, p0.text
    print('ok', out, len(ps), 'paragrafos')
