# -*- coding: utf-8 -*-
"""INTAKE DO ESCRITORIO (Santos & Soares, tributario) - triagem da empresa devedora -> pasta do cliente pronta.

run_intake(pdf_path, docs_extras, modo_teste, dados_crm, qualificacao, numero_contrato, dados_prontos) faz, em ordem:
  1. le a transcricao/ficha da reuniao e os documentos (pdf, docx, txt; imagem por OCR se houver);
  2. IA monta a FICHA DA EMPRESA (JSON): qualificacao (CNPJ, razao social, regime, porte, socios),
     debitos (tributo, ente, inscricao/CDA, fase, origem), execucoes fiscais, parcelamentos e transacoes,
     CAPAG e pontos a validar. Documento vence conversa: `qualificacao` (lida do Cartao CNPJ, do contrato
     social, da CDA ou do extrato) sobrescreve o que a IA ouviu;
  3. cria no Drive a pasta RAZAO SOCIAL com as subpastas padrao (ESC_SUBPASTAS_CLIENTE, por padrao
     ATOS INTERNOS, DOCUMENTOS DO CLIENTE, PASTA DO CLIENTE);
  4. gera Ficha (docx), Contrato de Honorarios e Procuracao a partir de juridico/modelos/ e sobe
     em ATOS INTERNOS; os documentos da empresa vao para DOCUMENTOS DO CLIENTE;
  5. grava empresa (cliente) + processo em FASE DE CONTRATACAO no banco do sistema;
  6. so envia para assinatura (ZapSign) com ESC_INTAKE_ZAPSIGN=1 E sem nenhum [PREENCHER] aberto.

Nada de dado inventado: campo que nao esta no material vira [PREENCHER: campo].
Tudo o que acontece sai em print (o router mostra o log na tela). modo_teste=True nao toca no
Drive nem no banco: grava os arquivos numa pasta local e devolve o resumo.
"""
import json
import os
import re
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
MODELOS = AQUI / 'modelos'
DB = Path(__file__).resolve().parents[2] / 'sistema_esc.db'
MODELO_IA = os.getenv('ESC_MODELO_INTAKE', 'claude-opus-5-5')
CIDADE = os.getenv('ESC_CIDADE_ESCRITORIO', 'Porto Alegre/RS')
RESPONSAVEL = os.getenv('ESC_RESPONSAVEL_PROCESSO', 'JOÃO PEDRO SILVEIRA SOARES')
SUBPASTAS = [s.strip() for s in os.getenv('ESC_SUBPASTAS_CLIENTE',
                                         'ATOS INTERNOS,DOCUMENTOS DO CLIENTE,PASTA DO CLIENTE').split(',') if s.strip()]
PREENCHER = '[PREENCHER: %s]'
MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro',
         'outubro', 'novembro', 'dezembro']

# Areas vigentes (espelho de juridico/agentes_pecas.json, campo 'nome' de cada area).
AREAS = ['TRANSAÇÃO TRIBUTÁRIA E CAPAG', 'EXECUÇÃO FISCAL E DEFESA', 'RECUPERAÇÃO DE CRÉDITOS TRIBUTÁRIOS',
         'CONTENCIOSO ADMINISTRATIVO FISCAL', 'MANDADO DE SEGURANÇA E PLANEJAMENTO TRIBUTÁRIO']

LISTAS = ('socios', 'debitos', 'execucoes_fiscais', 'parcelamentos_transacoes', 'pontos_a_validar',
          'pontos_atencao', 'documentos_faltantes')

CAMPOS = ['razao_social', 'cnpj', 'nome_fantasia', 'endereco', 'bairro', 'cidade', 'estado', 'cep',
          'regime_tributario', 'porte', 'atividade_principal', 'representante', 'representante_cargo',
          'representante_cpf', 'socios', 'quem_decide', 'telefone', 'email', 'debitos', 'entes_credores',
          'inscricoes_divida_ativa', 'valor_total_divida', 'fase_divida', 'datas_chave_prescricao',
          'execucoes_fiscais', 'garantia_execucao', 'parcelamentos_transacoes', 'transacao_rescindida',
          'capag_faixa', 'capag_data_consulta', 'edital_vigente', 'pontos_a_validar', 'pontos_atencao',
          'documentos_faltantes', 'resumo_caso', 'origem', 'indicante', 'area', 'tipo_acao']

PROMPT = """Você é o analista de triagem tributária da Santos & Soares Advogados (Porto Alegre/RS).
O escritório atua SOMENTE em direito tributário nacional: transação tributária e CAPAG na PGFN, execução
fiscal e defesa, recuperação de créditos tributários, contencioso administrativo fiscal, mandado de
segurança e planejamento tributário.
O cliente é a EMPRESA devedora (pessoa jurídica). A parte contrária é a Fazenda: União (PGFN ou Receita
Federal), Estado ou Município.

Leia a transcrição/ficha da reunião e os documentos e devolva SÓ um JSON com as chaves:
{CAMPOS}

Como preencher:
- "razao_social" e "cnpj" (formato 00.000.000/0000-00) vêm do Cartão CNPJ ou do contrato social.
- "regime_tributario" (Simples Nacional, Lucro Presumido, Lucro Real, MEI) e "porte" só se constarem no material.
- "representante" é o sócio administrador que assina, conforme o contrato social; "representante_cpf" no formato 000.000.000-00.
- "socios": uma frase por sócio, com nome, cargo e participação, se constarem.
- "quem_decide": quem aprova adesão, acordo ou recurso dentro da empresa.
- "debitos": um item por tributo ou inscrição, no formato "Tributo | Ente | inscrição ou CDA | fase | origem".
- "datas_chave_prescricao": as datas que o caso exige (constituição definitiva, inscrição em dívida ativa,
  despacho que ordenou a citação, ajuizamento). Nunca conclua pela prescrição sem elas.
- "capag_faixa" (A, B, C ou D) só se o material trouxer; a faixa vigente é conferida no Regularize no dia.
- "parcelamentos_transacoes" traz modalidade, número, data de adesão e situação; "transacao_rescindida" traz a data da rescisão, se houver.
- "pontos_a_validar": teses e hipóteses a conferir, cada uma terminando com [CONFERIR].
- "area": UMA destas: %AREAS%.
- "tipo_acao": o serviço ou a ação (ex.: pedido de transação por adesão, embargos à execução fiscal,
  impugnação administrativa, mandado de segurança).

Regras:
- Nunca invente CNPJ, CDA, valor, data, processo ou jurisprudência. O que não estiver no material fica "" (string vazia).
- Nunca cite edital, percentual de desconto, entrada, prazo ou faixa de CAPAG de memória: escreva [CONFERIR].
- Faixas A e B não têm desconto (só entrada facilitada); o desconto está nas faixas C e D.
- Nunca afirme prescrição sem as datas-chave.
- "socios", "debitos", "execucoes_fiscais", "parcelamentos_transacoes", "pontos_a_validar", "pontos_atencao"
  e "documentos_faltantes" são listas de frases curtas.
- Valores em R$ com vírgula decimal; datas DD/MM/AAAA.
- Responda somente o JSON, sem texto antes ou depois.""".replace('{CAMPOS}', ', '.join(CAMPOS)).replace(
    '%AREAS%', '; '.join(AREAS))


# ------------------------------------------------------------------ leitura
def extrair_texto(caminho):
    p = Path(caminho)
    ext = p.suffix.lower()
    try:
        if ext == '.pdf':
            try:
                from pypdf import PdfReader
                return '\n'.join((pg.extract_text() or '') for pg in PdfReader(str(p)).pages)
            except Exception:
                import subprocess
                return subprocess.run(['pdftotext', '-layout', str(p), '-'], capture_output=True,
                                      text=True, timeout=120).stdout
        if ext == '.docx':
            from docx import Document
            return '\n'.join(par.text for par in Document(str(p)).paragraphs)
        if ext in ('.jpg', '.jpeg', '.png', '.webp'):
            try:
                import pytesseract
                from PIL import Image
                return pytesseract.image_to_string(Image.open(str(p)), lang='por')
            except Exception:
                return '(imagem sem OCR disponível: %s)' % p.name
        return p.read_text(encoding='utf-8', errors='ignore')
    except Exception as e:
        return '(erro lendo %s: %s)' % (p.name, e)


# ------------------------------------------------------------------ IA
def analisar(texto, docs_texto):
    from .peca_engine import _chave_anthropic
    msg = 'TRANSCRIÇÃO/FICHA:\n%s\n\nDOCUMENTOS:\n%s' % (texto[:60000], docs_texto[:40000])
    bruto = ''
    chave = _chave_anthropic()
    if chave:
        import anthropic
        r = anthropic.Anthropic(api_key=chave).messages.create(
            model=MODELO_IA, max_tokens=8000, system=PROMPT, messages=[{'role': 'user', 'content': msg}])
        bruto = ''.join(b.text for b in r.content if getattr(b, 'type', '') == 'text')
    else:
        from .. import ia_reserva
        bruto = ia_reserva.texto(PROMPT, [{'role': 'user', 'content': msg}], max_tokens=8000)
    return ler_json(bruto)


def ler_json(bruto):
    m = re.search(r'\{.*\}', bruto or '', re.S)
    dados = json.loads(m.group(0)) if m else {}
    for c in CAMPOS:
        dados.setdefault(c, [] if c in LISTAS else '')
    return dados


# ------------------------------------------------------------------ documentos
def _data_extenso(d=None):
    d = d or datetime.now()
    return '%d de %s de %d' % (d.day, MESES[d.month - 1], d.year)


def _cnpj(valor):
    """Formata CNPJ (00.000.000/0000-00). Se nao tiver 14 digitos, devolve o texto como veio."""
    d = re.sub(r'\D', '', valor or '')
    if len(d) == 14:
        return '%s.%s.%s/%s-%s' % (d[:2], d[2:5], d[5:8], d[8:12], d[12:])
    return (valor or '').strip()


def qualificacao_texto(d):
    def v(c, rot=None):
        return (d.get(c) or '').strip() or PREENCHER % (rot or c)
    end = ', '.join(x for x in [(d.get('endereco') or '').strip(), (d.get('bairro') or '').strip()] if x) \
        or PREENCHER % 'endereco'
    cid = '/'.join(x for x in [(d.get('cidade') or '').strip(), (d.get('estado') or '').strip()] if x) \
        or PREENCHER % 'cidade/UF'
    cnpj = _cnpj(d.get('cnpj')) or PREENCHER % 'cnpj'
    return ('%s, pessoa jurídica de direito privado, inscrita no CNPJ sob o nº %s, com sede na %s, %s, CEP %s, '
            'neste ato representada por %s, %s, inscrito(a) no CPF sob o nº %s' % (
                v('razao_social').upper(), cnpj, end, cid, v('cep'), v('representante'),
                v('representante_cargo', 'cargo do representante'), v('representante_cpf')))


def _trocar_no_docx(origem, destino, trocas):
    """Troca texto nos paragrafos (inclusive tabelas) preservando o estilo do primeiro run."""
    from docx import Document
    doc = Document(str(origem))

    def pars(d):
        for p in d.paragraphs:
            yield p
        for t in d.tables:
            for row in t.rows:
                for cell in row.cells:
                    yield from pars(cell)

    for p in pars(doc):
        txt = p.text
        novo = txt
        for a, b in trocas:
            novo = novo.replace(a, b)
        if novo != txt and p.runs:
            p.runs[0].text = novo
            for r in p.runs[1:]:
                r.text = ''
    doc.save(str(destino))
    return str(destino)


def gerar_documentos(dados, pasta_local):
    """Contrato e procuracao a partir dos modelos do escritorio + ficha da empresa. Devolve [(rotulo, caminho)]."""
    nome = (dados.get('razao_social') or 'EMPRESA').strip()
    qual = qualificacao_texto(dados)
    data = '%s, %s.' % (CIDADE, _data_extenso())
    trocas = [('DADOS DO CLIENTE', qual), ('NOME DO CLIENTE', nome.upper()),
              ('%s, data.' % CIDADE, data), ('Cidade, data.', data)]
    saida = []
    for arq, rot in (('CONTRATO_HONORARIOS_EMPRESA.docx', 'Contrato de Honorários'),
                     ('PROCURACAO.docx', 'Procuração')):
        if (MODELOS / arq).exists():
            dst = Path(pasta_local) / ('%s - %s.docx' % (nome, rot))
            saida.append((rot, _trocar_no_docx(MODELOS / arq, dst, trocas)))
        else:
            print('   Aviso: modelo %s não encontrado em juridico/modelos/' % arq)
    saida.append(('Ficha Cliente', gerar_ficha(dados, Path(pasta_local) / (
        '%s - Ficha Cliente - %s.docx' % (nome, datetime.now().strftime('%d-%m-%Y'))))))
    return saida


def _lista(itens, vazio='-'):
    return ['- %s' % x for x in (itens or [vazio])]


def gerar_ficha(dados, destino):
    g = dados.get
    linhas = ['FICHA DA EMPRESA (TRIAGEM TRIBUTÁRIA)', '', 'QUALIFICAÇÃO', qualificacao_texto(dados), '',
              'CONTATO', 'Telefone: %s | E-mail: %s' % (g('telefone') or '-', g('email') or '-'), '',
              'REGIME E PORTE',
              'Regime: %s | Porte: %s | Atividade principal: %s' % (
                  g('regime_tributario') or '-', g('porte') or '-', g('atividade_principal') or '-'), '',
              'QUEM DECIDE', 'Quem decide: %s' % (g('quem_decide') or PREENCHER % 'quem_decide'), 'Sócios:']
    linhas += _lista(g('socios'), PREENCHER % 'socios')
    linhas += ['', 'DÉBITOS']
    linhas += _lista(g('debitos'))
    linhas += ['Entes credores: %s | Inscrições em dívida ativa: %s' % (
        g('entes_credores') or '-', g('inscricoes_divida_ativa') or '-'),
        'Valor total: %s | Fase: %s' % (g('valor_total_divida') or '-', g('fase_divida') or '-'),
        'Datas-chave para prescrição (nao concluir sem elas):']
    linhas += _lista(g('datas_chave_prescricao'))
    linhas += ['', 'EXECUÇÃO FISCAL']
    linhas += _lista(g('execucoes_fiscais'))
    linhas += ['Garantia: %s' % (g('garantia_execucao') or '-'), '', 'PARCELAMENTOS E TRANSAÇÕES']
    linhas += _lista(g('parcelamentos_transacoes'))
    linhas += ['Transação rescindida: %s (vedação de 2 anos, art. 18 da Portaria PGFN 6.757/2022 [CONFERIR])' % (
        g('transacao_rescindida') or '-'), '', 'CAPAG',
        'Faixa: %s | Data da consulta: %s [CONFERIR no Regularize]' % (
            g('capag_faixa') or '-', g('capag_data_consulta') or '-'),
        'Edital vigente: %s [CONFERIR no dia]' % (g('edital_vigente') or '-'), '',
        'RESUMO DO CASO', g('resumo_caso') or '-', '',
        'PONTOS A VALIDAR (cada um depende de conferência antes de entrar em peça)']
    linhas += _lista(g('pontos_a_validar'))
    linhas += ['', 'PONTOS DE ATENÇÃO']
    linhas += _lista(g('pontos_atencao'))
    linhas += ['', 'DOCUMENTOS QUE FALTAM']
    linhas += _lista(g('documentos_faltantes'))
    linhas += ['', 'Área: %s | Serviço: %s' % (g('area') or PREENCHER % 'area', g('tipo_acao') or '-'),
               'Origem: %s | Indicação: %s' % (g('origem') or '-', g('indicante') or '-')]
    from .peca_engine import formatar_no_timbrado
    return formatar_no_timbrado('\n'.join(l for l in linhas if l is not None), destino)


def pendencias(docs):
    """Lista os [PREENCHER: ...] ainda abertos em cada documento (trava da assinatura)."""
    from docx import Document
    out = {}
    for rot, cam in docs:
        txt = '\n'.join(p.text for p in Document(cam).paragraphs)
        achados = sorted(set(re.findall(r'\[PREENCHER: ([^\]]+)\]', txt)))
        if achados:
            out[rot] = achados
    return out


# ------------------------------------------------------------------ Drive e banco
def subir_no_drive(drive, pasta_id, caminho):
    from googleapiclient.http import MediaFileUpload
    meta = {'name': Path(caminho).name, 'parents': [pasta_id]}
    media = MediaFileUpload(str(caminho), resumable=False)
    return drive.files().create(body=meta, media_body=media, fields='id,webViewLink',
                                supportsAllDrives=True).execute()


def _subpasta(drive, pai, nome):
    q = "'%s' in parents and name='%s' and mimeType='application/vnd.google-apps.folder' and trashed=false" % (
        pai, nome.replace("'", "\\'"))
    r = drive.files().list(q=q, fields='files(id)', supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
    return (r.get('files') or [{}])[0].get('id')


def gravar_no_sistema(dados, pasta_link, origem='', db=DB):
    """Empresa (por CNPJ) + processo em FASE DE CONTRATACAO. Rodar de novo para a mesma pasta nao duplica."""
    if not Path(db).exists():
        print('   (banco do sistema não encontrado: %s)' % db)
        return None
    agora = datetime.now().isoformat(sep=' ', timespec='microseconds')
    con = sqlite3.connect(str(db), timeout=30)
    con.row_factory = sqlite3.Row
    try:
        cnpj = re.sub(r'\D', '', dados.get('cnpj') or '')
        cli = None
        if cnpj:
            for r in con.execute('SELECT * FROM jur_clientes WHERE documento IS NOT NULL'):
                if re.sub(r'\D', '', r['documento'] or '') == cnpj:
                    cli = r
                    break
        if cli:
            cid = cli['id']
        else:
            doc = _cnpj(dados.get('cnpj'))
            cur = con.execute(
                'INSERT INTO jur_clientes (nome, documento, email, telefone, celular, origem, nascimento, estado_civil, '
                'profissao, logradouro, cidade, estado, cep, notas, criado_em, atualizado_em) '
                'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                ((dados.get('razao_social') or '').upper()[:250], doc[:40], (dados.get('email') or '')[:200], '',
                 re.sub(r'\D', '', dados.get('telefone') or '')[:40], (origem or '')[:80],
                 '', '', (dados.get('atividade_principal') or '')[:120], (dados.get('endereco') or '')[:250],
                 (dados.get('cidade') or '')[:120], (dados.get('estado') or '')[:40], (dados.get('cep') or '')[:20],
                 '', agora, agora))
            cid = cur.lastrowid
        ja = con.execute('SELECT id FROM jur_processos WHERE notas LIKE ?', ('%' + pasta_link + '%',)).fetchone()
        if ja:
            pid = ja['id']
        else:
            notas = 'PASTA DO CASO: %s' % pasta_link + (('\nORIGEM DO LEAD: %s' % origem) if origem else '')
            cur = con.execute(
                'INSERT INTO jur_processos (numero, protocolo, area, tipo, fase, etapa, responsavel, encerrado, '
                'status_encerramento, data_processo, pasta, valor_expectativa, valor_honorarios, contingencia, notas, '
                'criado_em, atualizado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                ('', '', (dados.get('area') or 'A DEFINIR').upper()[:60], (dados.get('tipo_acao') or 'A DEFINIR')[:120],
                 'FASE DE CONTRATAÇÃO', 'NEGOCIAÇÃO', RESPONSAVEL, 0, '', '', '', 0.0, 0.0, 0.0, notas, agora, agora))
            pid = cur.lastrowid
            cl = con.execute('SELECT nome, documento FROM jur_clientes WHERE id=?', (cid,)).fetchone()
            con.execute('INSERT INTO jur_processo_partes (processo_id, cliente_id, nome, documento, papel) '
                        'VALUES (?,?,?,?,?)', (pid, cid, cl['nome'], cl['documento'], (origem or '')[:80]))
        con.commit()
        return {'cliente_id': cid, 'processo_id': pid}
    finally:
        con.close()


# ------------------------------------------------------------------ orquestracao
def run_intake(pdf_path, docs_extras=None, modo_teste=False, dados_crm=None, qualificacao=None, numero_contrato=None,
               dados_prontos=None):
    print('\n--- INICIANDO INTAKE DO ESCRITÓRIO (TRIBUTÁRIO) ---')
    print('1. Lendo a transcrição/ficha: %s' % pdf_path)
    texto = extrair_texto(pdf_path) if pdf_path else ''
    docs_texto = ''
    for d in docs_extras or []:
        print('   Lendo documento: %s' % Path(d).name)
        docs_texto += '\n--- DOCUMENTO: %s ---\n%s' % (Path(d).name, extrair_texto(d))

    print('\n2. Ficha da empresa pela IA...')
    dados = dict(dados_prontos) if dados_prontos else analisar(texto, docs_texto)
    for c in CAMPOS:
        dados.setdefault(c, [] if c in LISTAS else '')
    for c in ('telefone', 'email', 'origem', 'indicante'):
        if not dados.get(c) and (dados_crm or {}).get(c):
            dados[c] = dados_crm[c]
    if qualificacao:  # documento vence conversa
        trocados = [c for c, v in qualificacao.items() if v and c in CAMPOS and v != dados.get(c)]
        for c in trocados:
            dados[c] = qualificacao[c]
        if trocados:
            print('   Qualificação vinda dos DOCUMENTOS: %s' % ', '.join(trocados))
    nome = (dados.get('razao_social') or '').strip() or 'EMPRESA SEM RAZÃO SOCIAL'
    print('   Empresa: %s | CNPJ: %s | Ente credor: %s' % (
        nome, _cnpj(dados.get('cnpj')) or '(não identificado)', dados.get('entes_credores') or '(não identificado)'))

    pasta_local = Path(tempfile.mkdtemp(prefix='intake_'))
    print('\n3. Gerando Ficha, Contrato e Procuração...')
    docs = gerar_documentos(dados, pasta_local)
    abertos = pendencias(docs)
    for rot, campos in abertos.items():
        print('   %s com campo em aberto: %s' % (rot, ', '.join(campos)))

    resultado = {'nome': nome, 'dados': dados, 'documentos': [c for _, c in docs], 'pendencias': abertos,
                 'pasta_local': str(pasta_local)}
    if modo_teste:
        print('\n[MODO TESTE] Nada foi enviado ao Drive nem ao banco. Arquivos em: %s' % pasta_local)
        return resultado

    print('\n4. Criando a pasta da empresa no Google Drive...')
    import sys
    raiz = Path(__file__).resolve().parents[4]
    sys.path.insert(0, str(raiz / 'INTEGRACOES'))
    from google_integration import autenticar_google, criar_pasta_cliente
    drive, _docs = autenticar_google()
    pasta_id = criar_pasta_cliente(drive, nome)
    link = 'https://drive.google.com/drive/folders/%s' % pasta_id
    atos = _subpasta(drive, pasta_id, 'ATOS INTERNOS') or pasta_id
    docs_cli = _subpasta(drive, pasta_id, 'DOCUMENTOS DO CLIENTE') or pasta_id
    for rot, cam in docs:
        f = subir_no_drive(drive, atos, cam)
        print('   %s: %s' % (rot, f.get('webViewLink')))
    for d in docs_extras or []:
        subir_no_drive(drive, docs_cli, d)
    resultado.update(pasta_id=pasta_id, pasta_link=link)

    print('\n5. Gravando empresa e processo no sistema...')
    try:
        r = gravar_no_sistema(dados, link, dados.get('origem') or (dados_crm or {}).get('origem') or '')
        if r:
            print('   cliente #%(cliente_id)s / processo #%(processo_id)s' % r)
            resultado.update(r)
    except Exception as e:
        print('   Aviso: falha ao gravar no sistema: %s' % e)

    if os.getenv('ESC_INTAKE_ZAPSIGN', '0') == '1':
        if abertos:
            print('\n*** ASSINATURA BARRADA: há campo em aberto. Corrija na pasta da empresa e envie a mão. ***')
        else:
            print('\n6. Enviando para assinatura (ZapSign)...')
            try:
                import base64
                import subprocess
                from zapsign_integration import criar_documento, criar_signatario
                signers = [criar_signatario(dados.get('representante') or nome, dados.get('email') or None,
                                            dados.get('telefone') or None)]
                for rot, cam in docs:
                    if rot == 'Ficha Cliente':
                        continue
                    subprocess.run(['soffice', '--headless', '--convert-to', 'pdf', '--outdir', str(pasta_local), cam],
                                   capture_output=True, timeout=180)
                    pdf = Path(cam).with_suffix('.pdf')
                    if not pdf.exists():
                        print('   %s: sem PDF (instale o LibreOffice no servidor); envie a mão' % rot)
                        continue
                    r = criar_documento('%s - %s' % (nome, rot), base64.b64encode(pdf.read_bytes()).decode(), signers)
                    print('   %s: %s' % (rot, ((r or {}).get('signers') or [{}])[0].get('sign_url') or r))
            except Exception as e:
                print('   Aviso: ZapSign não enviou: %s' % e)
    print('\n--- INTAKE FINALIZADO ---\nPasta da empresa: %s\n%s' % (nome.upper(), link))
    return resultado


if __name__ == '__main__':  # teste offline, sem IA, sem Drive, sem banco
    exemplo = {'razao_social': 'EMPRESA EXEMPLO TRANSPORTES LTDA', 'cnpj': '00.000.000/0000-00',
               'endereco': 'Rua Exemplo, 100', 'bairro': 'Centro', 'cidade': 'Porto Alegre', 'estado': 'RS',
               'cep': '90000-000', 'representante': 'SÓCIO EXEMPLO', 'representante_cargo': 'sócio administrador',
               'representante_cpf': '000.000.000-00', 'quem_decide': 'sócio administrador',
               'debitos': ['IRPJ | União (PGFN) | inscrição [PREENCHER] | inscrito | autolançamento [CONFERIR]'],
               'datas_chave_prescricao': [], 'pontos_a_validar': ['verificar prescrição [CONFERIR]']}
    r = run_intake('', modo_teste=True, dados_prontos=exemplo)
    assert r['documentos'] and 'cnpj' not in ' '.join(sum(r['pendencias'].values(), [])), r['pendencias']
    sem_cnpj = dict(exemplo, cnpj='')
    r2 = run_intake('', modo_teste=True, dados_prontos=sem_cnpj)
    assert 'cnpj' in ' '.join(sum(r2['pendencias'].values(), [])), r2['pendencias']
    print('ok')
