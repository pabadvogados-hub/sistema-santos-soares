# -*- coding: utf-8 -*-
"""Aba ENTREVISTA da ficha da EMPRESA devedora (triagem tributária, Santos & Soares).

O modal "Ficha do cliente" do chat ao vivo tem campos genéricos e um campo de
Anotações. A triagem tributária não cabe ali: são dezenas de perguntas sobre CNPJ,
débitos, execuções, parcelamentos, transações e CAPAG. Esta aba põe cada pergunta em
um campo de verdade, para a equipe EXTRAIR resposta por resposta depois.

DESENHO
- Tabela própria `ficha_entrevista`, chave/valor: (conversa_id, campo, valor).
  Acrescentar pergunta depois não exige migração nem repatch do frontend.
- O ESQUEMA das perguntas mora AQUI. O frontend só desenha o que este endpoint
  devolve, então mudar pergunta é editar este arquivo.
- Router e tabela NOVOS. Não encosta em `atendimento.py`, no modelo `Conversa`
  nem em nenhum fluxo existente.
- Dado não confirmado fica em branco: não se preenche CNPJ, CDA, valor ou data de memória.
  Faixa de CAPAG, edital e prazo são conferidos no Regularize no dia ([CONFERIR]).

TRANSCRIÇÃO
A equipe pode anexar aqui o arquivo da transcrição. Ele vai para a mesma pasta do
lead no Drive que o `subir-drive` já usa (`drive_leads`), com o nome do cliente
no arquivo, que é por onde o `transcricao_drive.py` procura.
Atenção de quem for mexer: ligação feita PELO RAMAL já é gravada e transcrita
sozinha pelo `transcrever_ligacoes.py` (cron 1/min) e anexada na conversa. Este
anexo é o plano B, para ligação feita fora do ramal.
"""
import io
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..deps import usuario_atual
from ..database import get_db, Usuario

router = APIRouter(prefix='/api/ficha-entrevista', tags=['ficha-entrevista'])

MAX_ANEXO = 20 * 1024 * 1024          # 20 MB
EXT_OK = ('.txt', '.md', '.docx', '.doc', '.pdf', '.rtf', '.odt')


def _c(cid, label, tipo='texto', obrig=False, opcoes=None):
    d = {'id': cid, 'label': label, 'tipo': tipo}
    if obrig:
        d['obrigatorio'] = True
    if opcoes:
        d['opcoes'] = opcoes
    return d


# --- O esquema. Cada bloco vira um título; cada campo, um input. -------------
# tipo: 'texto' (uma linha) | 'area' (várias linhas) | 'opcao' (select)
BLOCOS = [
    {'id': 'cliente', 'titulo': 'A empresa devedora',
     'ajuda': 'Endereço da sede aqui libera a contratação sem esperar o comprovante. '
              'Confira razão social e CNPJ no Cartão CNPJ, não na memória do cliente.',
     'campos': [
         _c('razao_social', 'Razão social completa', obrig=True),
         _c('cnpj', 'CNPJ (00.000.000/0000-00)', obrig=True),
         _c('nome_fantasia', 'Nome fantasia'),
         _c('endereco_cliente', 'Endereço completo da sede (rua, número, bairro, cidade/UF e CEP)', 'area', True),
         _c('regime_tributario', 'Regime tributário', 'opcao', True,
            ['', 'Simples Nacional', 'Lucro Presumido', 'Lucro Real', 'MEI', 'Não sabe']),
         _c('porte', 'Porte', 'opcao', False, ['', 'MEI', 'ME', 'EPP', 'Demais']),
         _c('atividade_principal', 'Atividade principal (CNAE, do Cartão CNPJ)'),
     ]},
    {'id': 'representacao', 'titulo': 'Quem assina e quem decide',
     'ajuda': 'A procuração é assinada pelo sócio administrador. Anote quem decide sobre acordo e recurso.',
     'campos': [
         _c('representante', 'Sócio administrador que assina (nome completo)', obrig=True),
         _c('representante_cpf', 'CPF do sócio que assina (000.000.000-00)', obrig=True),
         _c('socios', 'Sócios: nome, participação e cargo de cada um', 'area'),
         _c('quem_decide', 'Quem decide adesão, acordo e recurso dentro da empresa', 'area', True),
         _c('telefone', 'Telefone do contato (com DDD)'),
         _c('email', 'E-mail do contato'),
     ]},
    {'id': 'debitos', 'titulo': 'Débitos e inscrições',
     'ajuda': 'Um item por tributo ou inscrição. Peça o que a empresa recebeu da Receita ou da PGFN '
              '(CDA, carta de cobrança, extrato).',
     'campos': [
         _c('debitos', 'Tributos devidos (IRPJ, CSLL, PIS, COFINS, ICMS, ISS e outros) e valor de cada um (R$)',
            'area', True),
         _c('entes_credores', 'Ente credor: União (PGFN ou Receita), Estado ou Município', obrig=True),
         _c('inscricoes_divida_ativa', 'Número da inscrição em dívida ativa e da CDA, como está no documento', 'area'),
         _c('valor_total_divida', 'Valor total do extrato, em R$ (conferir no dia)'),
         _c('fase_divida', 'Fase da dívida', 'opcao', True,
            ['', 'Declarada, ainda não inscrita', 'Inscrita em dívida ativa, sem execução',
             'Execução fiscal ajuizada', 'Parcelada', 'Em transação', 'Discutida administrativamente', 'Não sabe']),
         _c('origem_divida', 'Origem: declaração, auto de infração, compensação não homologada, outra', 'area'),
         _c('datas_chave_prescricao', 'Datas-chave: constituição definitiva, inscrição em dívida ativa, '
                                      'despacho que ordenou a citação, ajuizamento (sem elas não se fala em prescrição)',
            'area'),
     ]},
    {'id': 'execucao', 'titulo': 'Execução fiscal',
     'ajuda': 'O prazo de embargos corre da intimação da garantia. Anote a data exata e confira no dia [CONFERIR].',
     'campos': [
         _c('execucao_ajuizada', 'Há execução fiscal ajuizada contra a empresa?', 'opcao', True,
            ['', 'Sim', 'Não', 'Não sabe']),
         _c('execucoes_fiscais', 'Número do processo (CNJ), juízo, data da citação e data da intimação da penhora',
            'area'),
         _c('garantia_execucao', 'Garantia da execução', 'opcao', False,
            ['', 'Sem garantia', 'Penhora de bens', 'Depósito', 'Seguro garantia', 'Fiança bancária',
             'Bloqueio on-line (SISBAJUD)']),
         _c('bens_penhorados', 'Bens penhorados ou bloqueados (valor e data)', 'area'),
         _c('redirecionamento', 'Sócio ou outra empresa do grupo foi incluído no polo?', 'opcao', False,
            ['', 'Não', 'Sim, sócio', 'Sim, outra empresa do grupo', 'Não sabe']),
     ]},
    {'id': 'parcelamentos', 'titulo': 'Parcelamentos e transações', 'campos': [
        _c('parcelamentos_transacoes', 'Parcelamentos ativos ou rescindidos: modalidade, número, data de adesão, '
                                       'parcelas pagas e situação atual', 'area', True),
        _c('transacao_anterior', 'Já aderiu a transação tributária antes?', 'opcao', False,
           ['', 'Nunca', 'Aderiu e cumpre', 'Aderiu e foi rescindida', 'Não sabe']),
        _c('transacao_rescindida', 'Se rescindida: data da rescisão (vedação de 2 anos, art. 18 da '
                                   'Portaria PGFN 6.757/2022 [CONFERIR])'),
        _c('creditos_a_recuperar', 'Créditos que a empresa tem a receber da Fazenda (pagamento indevido, '
                                   'prejuízo fiscal, base de cálculo errada)', 'area'),
    ]},
    {'id': 'capag', 'titulo': 'CAPAG e transação',
     'ajuda': 'A faixa é conferida no Regularize no dia da adesão. Faixas A e B não têm desconto: '
              'a estratégia muda.',
     'campos': [
         _c('capag_faixa', 'Faixa da CAPAG hoje (conferir no Regularize)', 'opcao', False,
            ['', 'A', 'B', 'C', 'D', 'Não consultou']),
         _c('capag_data_consulta', 'Data da consulta da CAPAG (DD/MM/AAAA)'),
         _c('edital_vigente', 'Edital de adesão vigente no dia (prazo, entrada e desconto: [CONFERIR] no Regularize)'),
         _c('capacidade_pagamento', 'Quanto a empresa consegue pagar por mês (R$) e de onde sai o caixa', 'area'),
     ]},
    {'id': 'contencioso', 'titulo': 'Processo administrativo e defesa',
     'ajuda': 'O prazo corre da ciência do ato. Anote a data da ciência e confira o prazo no dia [CONFERIR].',
     'campos': [
         _c('processo_administrativo', 'Auto de infração, impugnação, manifestação ou recurso: número do '
                                       'processo administrativo e fase', 'area'),
         _c('data_ciencia', 'Data da ciência do último ato (DD/MM/AAAA)'),
         _c('ja_manifestou', 'Já apresentou defesa ou recurso?', 'opcao', False,
            ['', 'Não', 'Sim, impugnação', 'Sim, recurso', 'Não sabe']),
         _c('mandado_seguranca', 'Já há mandado de segurança sobre o mesmo ponto?', 'opcao', False,
            ['', 'Não', 'Sim', 'Não sabe']),
     ]},
    {'id': 'provas', 'titulo': 'Documentos e provas',
     'ajuda': 'Anote as negativas: "não tem DCTF" e "nunca recebeu auto de infração" também entram.',
     'campos': [
         _c('documentos', 'Tem: DCTF, DARF pagas, extratos de parcelamento, CND ou CPEN, contrato social, '
                          'procuração antiga', 'area'),
         _c('negativas', 'NEGATIVAS expressas (nunca recebeu notificação, não tem parcelamento, etc.)', 'area', True),
         _c('contador', 'Contador responsável e contato'),
     ]},
    {'id': 'urgencia', 'titulo': 'Prazos e urgência',
     'ajuda': 'Se algum prazo corre agora, ele vem primeiro. Não estime prazo de memória.',
     'campos': [
         _c('prazo_fatal', 'Prazo que corre agora: qual ato, data da ciência e prazo legal [CONFERIR]', 'area', True),
         _c('penhora_iminente', 'Há penhora ou bloqueio marcado para os próximos dias?', 'opcao', False,
            ['', 'Não', 'Sim', 'Não sabe']),
     ]},
]

# Todo bloco ganha um campo de observação próprio, no fim.
for _b in BLOCOS:
    _b['campos'].append(_c(f"obs_{_b['id']}", 'Observação', 'area'))

CAMPOS_VALIDOS = {c['id'] for b in BLOCOS for c in b['campos']}
OBRIGATORIOS = [c['id'] for b in BLOCOS for c in b['campos'] if c.get('obrigatorio')]

DDL = """
create table if not exists ficha_entrevista (
  id integer primary key autoincrement,
  conversa_id integer not null,
  campo varchar(60) not null,
  valor text,
  atualizado_em datetime,
  atualizado_por varchar(200)
);
create unique index if not exists ux_ficha_entrevista
  on ficha_entrevista (conversa_id, campo);
"""


async def _garantir_tabela(db: AsyncSession):
    for comando in DDL.strip().split(';'):
        if comando.strip():
            await db.execute(text(comando))


class RespostasReq(BaseModel):
    respostas: dict


@router.get('/campos')
async def campos(user: Usuario = Depends(usuario_atual)):
    """O esquema das perguntas. O frontend desenha a partir daqui."""
    return {'blocos': BLOCOS, 'obrigatorios': OBRIGATORIOS}


@router.get('/{conversa_id}')
async def ler(conversa_id: int, user: Usuario = Depends(usuario_atual),
              db: AsyncSession = Depends(get_db)):
    await _garantir_tabela(db)
    linhas = (await db.execute(
        text('select campo, valor from ficha_entrevista where conversa_id=:c'),
        {'c': conversa_id})).fetchall()
    respostas = {campo: valor for campo, valor in linhas}
    faltando = [c for c in OBRIGATORIOS if not (respostas.get(c) or '').strip()]
    return {'ok': True, 'conversa_id': conversa_id, 'respostas': respostas,
            'faltando': faltando, 'total_obrigatorios': len(OBRIGATORIOS)}


@router.put('/{conversa_id}')
async def gravar(conversa_id: int, req: RespostasReq,
                 user: Usuario = Depends(usuario_atual),
                 db: AsyncSession = Depends(get_db)):
    """Grava so os campos do esquema. Campo desconhecido e ignorado de proposito.

    NAO toca em wa_conversas: `atualizado_em` de la e lido pela fila da vendedora
    e pelos relatorios como 'ultima atividade do lead', e preencher ficha nao e
    atividade do lead.
    """
    await _garantir_tabela(db)
    agora = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
    gravados = 0
    for campo, valor in (req.respostas or {}).items():
        if campo not in CAMPOS_VALIDOS:
            continue
        await db.execute(text(
            'insert into ficha_entrevista (conversa_id, campo, valor, atualizado_em, atualizado_por) '
            'values (:c, :k, :v, :t, :u) '
            'on conflict(conversa_id, campo) do update set '
            'valor=excluded.valor, atualizado_em=excluded.atualizado_em, '
            'atualizado_por=excluded.atualizado_por'),
            {'c': conversa_id, 'k': campo, 'v': (valor or ''), 't': agora, 'u': user.email})
        gravados += 1
    await db.commit()
    linhas = (await db.execute(
        text('select campo, valor from ficha_entrevista where conversa_id=:c'),
        {'c': conversa_id})).fetchall()
    respostas = {c: v for c, v in linhas}
    faltando = [c for c in OBRIGATORIOS if not (respostas.get(c) or '').strip()]
    return {'ok': True, 'gravados': gravados, 'faltando': faltando}


@router.post('/{conversa_id}/transcricao')
async def anexar_transcricao(conversa_id: int, arquivo: UploadFile = File(...),
                             user: Usuario = Depends(usuario_atual),
                             db: AsyncSession = Depends(get_db)):
    """Sobe o arquivo da transcricao para a pasta do lead no Google Drive.

    Nome do arquivo leva o NOME DO CLIENTE, porque e por ele que o
    `transcricao_drive.py` procura (busca por token do nome, nao por substring).
    """
    nome_arq = (arquivo.filename or 'transcricao.txt')
    if not nome_arq.lower().endswith(EXT_OK):
        raise HTTPException(400, f'Formato nao aceito. Use: {", ".join(EXT_OK)}')
    dados = await arquivo.read()
    if not dados:
        raise HTTPException(400, 'Arquivo vazio')
    if len(dados) > MAX_ANEXO:
        raise HTTPException(400, f'Arquivo maior que {MAX_ANEXO // (1024*1024)} MB')

    linha = (await db.execute(text(
        'select contato_nome, contato_telefone, drive_pasta_id from wa_conversas where id=:c'),
        {'c': conversa_id})).fetchone()
    if not linha:
        raise HTTPException(404, 'Conversa nao encontrada')
    nome_lead, telefone, pasta_id = linha[0] or '', linha[1] or '', linha[2] or ''
    if not nome_lead.strip():
        raise HTTPException(400, 'A conversa nao tem NOME do cliente. Preencha o nome na '
                                 'aba Ficha antes de anexar: a esteira procura a transcricao '
                                 'pelo nome do arquivo.')

    ext = '.' + nome_arq.rsplit('.', 1)[-1].lower()
    limpo = re.sub(r'[^\w\s-]', '', nome_lead).strip()[:60] or 'cliente'
    destino = f"Transcricao {limpo} {datetime.now().strftime('%Y-%m-%d')}{ext}"

    import sys
    sys.path.insert(0, '/opt/escritorio/INTEGRACOES')
    try:
        from google_integration import autenticar_google
        from googleapiclient.http import MediaIoBaseUpload
        from ..whatsapp import drive_leads
        drive, _ = autenticar_google()
        if pasta_id:
            pasta = {'id': pasta_id, 'url': ''}
        else:
            pasta = drive_leads.resolver_pasta_lead(drive, nome_lead, telefone)
        midia = MediaIoBaseUpload(io.BytesIO(dados), mimetype='application/octet-stream',
                                  resumable=False)
        criado = drive.files().create(
            body={'name': destino, 'parents': [pasta['id']]},
            media_body=midia, fields='id, webViewLink',
            supportsAllDrives=True).execute()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, f'Falha ao subir para o Drive: {e}')

    link = criado.get('webViewLink', '')
    await _garantir_tabela(db)
    agora = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
    await db.execute(text(
        'insert into ficha_entrevista (conversa_id, campo, valor, atualizado_em, atualizado_por) '
        'values (:c, :k, :v, :t, :u) on conflict(conversa_id, campo) do update set '
        'valor=excluded.valor, atualizado_em=excluded.atualizado_em, '
        'atualizado_por=excluded.atualizado_por'),
        {'c': conversa_id, 'k': '_transcricao_link', 'v': link, 't': agora, 'u': user.email})
    if not pasta_id and pasta.get('id'):
        await db.execute(text('update wa_conversas set drive_pasta_id=:p where id=:c'),
                         {'p': pasta['id'], 'c': conversa_id})
    await db.commit()
    return {'ok': True, 'arquivo': destino, 'link': link}
