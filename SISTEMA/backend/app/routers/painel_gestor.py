"""PAINEL DO GESTOR (03/12/2026) - a frente das automações para a equipe, com login do próprio sistema.

O gestor (papel admin) vê o painel inteiro e a aba "Meus agentes trabalhando". Quem não é gestor vê só a
"Minha mesa" e os agentes dos departamentos dele. O filtro é feito AQUI, antes de enviar: a resposta de um
usuário do jurídico não leva financeiro, equipe nem comercial.

Rotas (todas exigem login):
  GET /api/painel-gestor/eu          quem sou, papel, departamentos
  GET /api/painel-gestor/resumo      números reais do banco por seção
  GET /api/painel-gestor/escritorio  pessoas (agentes), robôs (crontab), portas (integrações), livros (POPs/skills)
  GET /api/painel-gestor/eventos     movimento real (tabela painel_eventos), ?desde=<id>&limite=200
  GET /api/painel-gestor/mesa        botões da mesa (levam às telas que já existem; não disparam nada)

O painel não guarda lead, conversa nem cadastro: só lê o que o sistema já tem.
"""
import os
import re
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, Query

from ..config import ENV_CENTRAL, ENV_LOCAL, PROJETO_ROOT, settings
from ..database import Usuario
from ..deps import usuario_atual
from .. import painel_eventos as PE

router = APIRouter(prefix='/api/painel-gestor', tags=['painel-gestor'])

DEPARTAMENTOS = {
    'juridico': 'Jurídico',
    'atendimento': 'Atendimento',
    'comercial': 'Comercial',
    'financeiro': 'Financeiro',
}
# "sistema" = rotinas de infraestrutura e manuais de implantação: só o gestor vê.

# As pessoas do escritório = os agentes de IA que o sistema tem. "simbolo" é o avatar em /agentes/<simbolo>.webp.
PESSOAS = [
    {'id': 'lua', 'nome': 'Lua', 'simbolo': 'lua', 'depto': 'atendimento', 'cor': '#7C5CBF',
     'funcao': 'Atendimento no WhatsApp: responde, faz a triagem e prepara as respostas jurídicas para aprovação'},
    {'id': 'maya', 'nome': 'Comercial e CRM', 'simbolo': 'maya', 'depto': 'comercial', 'cor': '#C89763',
     'funcao': 'Funil do CRM, fluxos de acompanhamento, contratação e marketing'},
    {'id': 'agatha', 'nome': 'Controladoria', 'simbolo': 'agatha', 'depto': 'juridico', 'cor': '#0B3335',
     'funcao': 'Publicações, intimações, prazos, audiências e andamentos'},
    {'id': 'neo', 'nome': 'Produção de peças', 'simbolo': 'neo', 'depto': 'juridico', 'cor': '#2F6F8F',
     'funcao': 'Escreve as peças no DNA do escritório e no timbrado, com as skills de cada área'},
    {'id': 'assistente', 'nome': 'Assistente', 'simbolo': 'estrela', 'depto': 'juridico', 'cor': '#3E7C59',
     'funcao': 'Assistente da equipe: tarefas do dia, conferência e pedidos aos outros agentes'},
    {'id': 'renatinho', 'nome': 'Financeiro', 'simbolo': 'renatinho', 'depto': 'financeiro', 'cor': '#8A6D1F',
     'funcao': 'Lançamentos, cobranças no Asaas, boletos e nota fiscal'},
]

PORTAS = [
    # id, nome, chaves (basta uma preenchida), departamentos que usam
    ('whatsapp', 'WhatsApp (D-API)', ['DAPI_TOKEN'], ['atendimento', 'comercial']),
    ('advbox', 'ADVBOX', ['ADVBOX_API_TOKEN'], ['juridico']),
    ('sync', 'Publicações (Sync/DJEN)', ['SYNC_API_TOKEN'], ['juridico']),
    ('google', 'Google (Agenda e Drive)', ['@ESC_TOKEN_GOOGLE', '@GOOGLE_APPLICATION_CREDENTIALS', '@ESC_GOOGLE_SA'],
     ['juridico', 'atendimento', 'comercial']),
    ('claude', 'Claude (IA)', ['ANTHROPIC_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN'],
     ['juridico', 'atendimento', 'comercial', 'financeiro']),
    ('zapsign', 'ZapSign (assinatura)', ['ZAPSIGN_API_TOKEN'], ['comercial']),
    ('asaas', 'Asaas (cobrança)', ['ASAAS_API_TOKEN'], ['financeiro']),
    ('email', 'E-mail', ['ESC_SMTP_SENHA'], ['juridico', 'atendimento', 'comercial', 'financeiro']),
    ('infinitum', 'Infinitum', ['INFINITUM_PUBLIC_TOKEN'], ['juridico']),
    ('voz', 'Voz (ElevenLabs)', ['ELEVENLABS_API_KEY'], ['atendimento']),
    ('meta', 'Meta Ads', ['META_ADS_TOKEN'], ['comercial']),
]

MESA = {
    'juridico': [
        ('pecas', 'Produzir peça', 'Escolha a área e a peça; o agente escreve no timbrado e manda para revisão', '/operacional', 'neo'),
        ('intimacoes', 'Conferir intimações', 'Publicações novas, prazo calculado e providência sugerida', '/intimacoes', 'agatha'),
        ('controladoria', 'Prazos e controladoria', 'Prazos do dia e da semana, agenda e audiências', '/controladoria', 'agatha'),
        ('tarefas', 'Minhas tarefas', 'O que está aberto e o que venceu', '/tarefas', 'assistente'),
        ('processos', 'Processos', 'Carteira de processos e linha do tempo', '/processos', 'agatha'),
    ],
    'atendimento': [
        ('chat', 'Atender no WhatsApp', 'Conversas, respostas da IA e envio de documentos', '/chat', 'lua'),
        ('contatos', 'Atualizar cliente', 'Contatos e clientes do escritório', '/contatos', 'lua'),
    ],
    'comercial': [
        ('crm', 'Funil comercial', 'Leads por área e etapa', '/crm', 'maya'),
        ('intake', 'Contratação', 'Ficha, contrato e assinatura', '/intake', 'maya'),
        ('comercial', 'Painel do comercial', 'Números do funil', '/comercial', 'maya'),
        ('marketing', 'Marketing', 'Campanhas e estúdio de conteúdo', '/marketing', 'maya'),
    ],
    'financeiro': [
        ('financeiro', 'Financeiro', 'Lançamentos, cobrança, lembrete e nota fiscal', '/financeiro', 'renatinho'),
    ],
}


# ------------------------------------------------------------------ quem é quem
def _gestor(u: Usuario) -> bool:
    return (u.papel or '') == 'admin'


def _financeiro(u: Usuario) -> bool:
    return _gestor(u) or bool(getattr(u, 'acesso_financeiro', False))


def departamentos_de(u: Usuario) -> list[str]:
    if _gestor(u):
        return list(DEPARTAMENTOS)
    if (u.papel or '') == 'advogado':
        d = ['juridico', 'atendimento']
    else:
        d = ['atendimento']
    if _financeiro(u):
        d.append('financeiro')
    return d


def _quem_permitidos(u: Usuario):
    if _gestor(u):
        return None
    deps = set(departamentos_de(u))
    return [p['id'] for p in PESSOAS if p['depto'] in deps]


# ------------------------------------------------------------------ banco
def _con():
    con = sqlite3.connect(PE.caminho_db(), timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _um(con, sql, args=()):
    try:
        r = con.execute(sql, args).fetchone()
        return None if r is None else r[0]
    except Exception:
        return None


def _todos(con, sql, args=()):
    try:
        return con.execute(sql, args).fetchall()
    except Exception:
        return None


def _card(cid, rotulo, valor, detalhe, link):
    if valor is None:
        detalhe = 'sem dados'
    return {'id': cid, 'rotulo': rotulo, 'valor': None if valor is None else int(valor), 'detalhe': detalhe, 'link': link}


ABERTA = "COALESCE(t.status,'') NOT IN ('concluida','cancelada')"
VENC = "substr(COALESCE(NULLIF(t.prazo_interno,''), NULLIF(t.prazo_fatal,''), t.data),1,10)"


def _filtro_tarefas(u: Usuario):
    if _gestor(u):
        return '', []
    return ' AND t.id IN (SELECT tarefa_id FROM tarefa_responsaveis WHERE usuario_id=?)', [u.id]


def _reais(cent):
    v = (cent or 0) / 100
    return 'R$ ' + f'{v:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def _secao_juridico(con, u):
    hoje = date.today().isoformat()
    sem = (date.today() + timedelta(days=7)).isoformat()
    f, a = _filtro_tarefas(u)
    meu = '' if _gestor(u) else ' (suas)'
    cards = [
        _card('prazos_hoje', 'Prazos fatais hoje', _um(con, f"SELECT COUNT(*) FROM tarefas t WHERE {ABERTA} AND substr(t.prazo_fatal,1,10)=?{f}", [hoje] + a),
              'tarefas abertas com prazo fatal hoje' + meu, '/controladoria'),
        _card('prazos_7d', 'Prazos em 7 dias', _um(con, f"SELECT COUNT(*) FROM tarefas t WHERE {ABERTA} AND substr(t.prazo_fatal,1,10) BETWEEN ? AND ?{f}", [hoje, sem] + a),
              'prazo fatal até ' + (date.today() + timedelta(days=7)).strftime('%d/%m') + meu, '/controladoria'),
        _card('tarefas_abertas', 'Tarefas abertas', _um(con, f"SELECT COUNT(*) FROM tarefas t WHERE {ABERTA}{f}", a),
              'em aberto' + meu, '/tarefas'),
        _card('tarefas_atrasadas', 'Tarefas atrasadas', _um(con, f"SELECT COUNT(*) FROM tarefas t WHERE {ABERTA} AND {VENC} < ? AND {VENC} <> ''{f}", [hoje] + a),
              'vencidas e ainda abertas' + meu, '/tarefas'),
        _card('pecas_revisao', 'Peças em revisão', _um(con, f"SELECT COUNT(*) FROM tarefas t WHERE {ABERTA} AND t.tipo IN ('REVISAO','AJUSTES','DECISAO DA REVISAO'){f}", a),
              'tarefas de revisão e ajuste abertas' + meu, '/tarefas'),
        _card('pecas_producao', 'Peças em produção', _um(con, "SELECT COUNT(*) FROM jobs WHERE status IN ('pending','running')"),
              'na fila do agente agora', '/operacional'),
        _card('intimacoes', 'Intimações para decidir', _um(con, "SELECT COUNT(*) FROM intim_achados WHERE status='pendente'"),
              'achados da controladoria aguardando decisão', '/intimacoes'),
    ]
    lista = []
    rows = _todos(con, f"SELECT t.titulo, t.cliente, t.prazo_fatal FROM tarefas t WHERE {ABERTA} AND substr(t.prazo_fatal,1,10) BETWEEN ? AND ?{f} ORDER BY t.prazo_fatal LIMIT 8", [hoje, sem] + a) or []
    for r in rows:
        try:
            quando = datetime.fromisoformat(str(r['prazo_fatal'])[:10]).strftime('%d/%m')
        except Exception:
            quando = str(r['prazo_fatal'] or '')[:10]
        lista.append({'titulo': r['titulo'] or 'Tarefa', 'sub': ' · '.join(x for x in [r['cliente'] or '', 'prazo ' + quando] if x), 'link': '/tarefas'})
    return {'titulo': 'Jurídico', 'cards': cards, 'lista': lista}


def _secao_atendimento(con, u):
    cards = [
        _card('conversas_abertas', 'Conversas abertas', _um(con, "SELECT COUNT(*) FROM wa_conversas WHERE COALESCE(status,'aberto')='aberto'"),
              'no WhatsApp do escritório', '/chat'),
        _card('nao_lidas', 'Com mensagem não lida', _um(con, "SELECT COUNT(*) FROM wa_conversas WHERE COALESCE(nao_lidas,0)>0"),
              'conversas esperando resposta', '/chat'),
        _card('aprovacao', 'Aguardando aprovação', _um(con, "SELECT COUNT(*) FROM wa_aprovacoes WHERE status='aguardando'"),
              'respostas jurídicas preparadas pela IA', '/chat'),
    ]
    return {'titulo': 'Atendimento', 'cards': cards}


def _secao_comercial(con, u):
    desde = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
    cards = [
        _card('leads_7d', 'Leads novos em 7 dias', _um(con, "SELECT COUNT(*) FROM wa_conversas WHERE substr(criado_em,1,10) >= ?", [desde]),
              'conversas novas na semana', '/crm'),
        _card('contratacao', 'Em contratação', _um(con, "SELECT COUNT(*) FROM wa_conversas WHERE pipeline_id=20"),
              'cards no quadro Contratação', '/crm'),
        _card('movimentos_7d', 'Movimentos no funil', _um(con, "SELECT COUNT(*) FROM wa_board_hist WHERE substr(criado_em,1,10) >= ?", [desde]),
              'trocas de etapa em 7 dias', '/crm'),
    ]
    lista = []
    rows = _todos(con, "SELECT p.nome AS quadro, COALESCE(NULLIF(c.etapa,''),'sem etapa') AS etapa, COUNT(*) AS n "
                       "FROM wa_conversas c LEFT JOIN wa_pipelines p ON p.id=c.pipeline_id "
                       "GROUP BY c.pipeline_id, c.etapa ORDER BY n DESC LIMIT 12") or []
    for r in rows:
        lista.append({'titulo': f"{r['quadro'] or 'Sem quadro'} · {r['etapa']}", 'sub': f"{r['n']} card(s)", 'link': '/crm'})
    return {'titulo': 'Comercial', 'cards': cards, 'lista': lista}


def _secao_financeiro(con, u):
    hoje = date.today()
    ini = hoje.replace(day=1).isoformat()
    fim = ((hoje.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).isoformat()
    base = "FROM fin_lancamentos l WHERE COALESCE(l.excluido,0)=0 AND COALESCE(l.interno,0)=0"
    rec = _um(con, f"SELECT COALESCE(SUM(valor_cent),0) {base} AND l.tipo='receita' AND l.vencimento BETWEEN ? AND ? AND (l.pagamento IS NULL OR l.pagamento='')", [ini, fim])
    pago = _um(con, f"SELECT COALESCE(SUM(valor_cent),0) {base} AND l.tipo='receita' AND l.pagamento BETWEEN ? AND ?", [ini, fim])
    venc_n = _um(con, f"SELECT COUNT(*) {base} AND l.tipo='receita' AND l.vencimento < ? AND (l.pagamento IS NULL OR l.pagamento='')", [hoje.isoformat()])
    venc_v = _um(con, f"SELECT COALESCE(SUM(valor_cent),0) {base} AND l.tipo='receita' AND l.vencimento < ? AND (l.pagamento IS NULL OR l.pagamento='')", [hoje.isoformat()])
    pagar = _um(con, f"SELECT COALESCE(SUM(valor_cent),0) {base} AND l.tipo='despesa' AND l.vencimento BETWEEN ? AND ? AND (l.pagamento IS NULL OR l.pagamento='')", [ini, fim])
    cards = [
        _card('a_receber', 'A receber no mês', None if rec is None else round(rec / 100), _reais(rec), '/financeiro'),
        _card('recebido', 'Recebido no mês', None if pago is None else round(pago / 100), _reais(pago), '/financeiro'),
        _card('vencidas', 'Receitas vencidas', venc_n, ('total ' + _reais(venc_v)) if venc_v is not None else '', '/financeiro'),
        _card('a_pagar', 'A pagar no mês', None if pagar is None else round(pagar / 100), _reais(pagar), '/financeiro'),
    ]
    return {'titulo': 'Financeiro', 'cards': cards}


def _secao_equipe(con, u):
    hoje = date.today().isoformat()
    lista, cards = [], []
    users = _todos(con, "SELECT id, nome FROM usuarios WHERE ativo=1 ORDER BY id") or []
    for r in users:
        ab = _um(con, f"SELECT COUNT(*) FROM tarefas t JOIN tarefa_responsaveis tr ON tr.tarefa_id=t.id WHERE tr.usuario_id=? AND {ABERTA}", [r['id']])
        at = _um(con, f"SELECT COUNT(*) FROM tarefas t JOIN tarefa_responsaveis tr ON tr.tarefa_id=t.id WHERE tr.usuario_id=? AND {ABERTA} AND {VENC} < ? AND {VENC} <> ''", [r['id'], hoje])
        lista.append({'titulo': r['nome'], 'sub': f"{ab if ab is not None else '-'} abertas · {at if at is not None else '-'} atrasadas", 'link': '/tarefas'})
    cards.append(_card('pessoas', 'Pessoas ativas', len(users) if users is not None else None, 'com login no sistema', '/usuarios'))
    return {'titulo': 'Equipe', 'cards': cards, 'lista': lista}


# ------------------------------------------------------------------ inventário
def _env_tem(chave: str) -> bool:
    """True se a chave tem valor (settings, ambiente ou .env). '@CHAVE' = caminho de arquivo que precisa existir."""
    arquivo = chave.startswith('@')
    k = chave.lstrip('@')
    v = getattr(settings, k, None) or os.getenv(k)
    if not v:
        try:
            from dotenv import dotenv_values
            for f in (ENV_LOCAL, ENV_CENTRAL):
                if Path(f).exists():
                    v = dotenv_values(str(f)).get(k) or v
        except Exception:
            pass
    v = str(v or '').strip()
    if not v:
        return False
    return Path(v).exists() if arquivo else True


def _whatsapp_no_banco() -> bool:
    con = None
    try:
        con = _con()
        return bool(_um(con, "SELECT COUNT(*) FROM wa_numeros WHERE COALESCE(zapi_token,'')<>''"))
    except Exception:
        return False
    finally:
        if con:
            con.close()


SECOES_CRON = [
    (('FINANCEIRO', 'COBRAN'), 'financeiro'),
    (('PRODUCAO', 'PECAS', 'PRAZOS', 'AGENDA', 'AUDIENC', 'TAREFAS', 'AGENTES', 'CONTROLADORIA'), 'juridico'),
    (('CONTRATACAO', 'MARKETING', 'COMERCIAL', 'TERMOMETRO'), 'comercial'),
    (('ATENDIMENTO', 'WHATSAPP', 'PORTAL'), 'atendimento'),
]
SCRIPT_DEPTO = [
    (('cobranc', 'fin_', 'nota_', 'asaas', 'boleto', 'financeiro'), 'financeiro'),
    (('contratac', 'zapsign', 'kit_', 'lead', 'fluxo_', 'termometro', 'campanha', 'meta_'), 'comercial'),
    (('prazo', 'intim', 'djen', 'peca', 'pecas', 'audienc', 'tarefa', 'controlad', 'andament'), 'juridico'),
]
DIAS = {'1-5': 'seg a sex', '1-6': 'seg a sáb', '0': 'domingo', '1': 'segunda', '2': 'terça', '3': 'quarta',
        '4': 'quinta', '5': 'sexta', '6': 'sábado', '*': ''}
RE_CRON = re.compile(r'^(#\s*)?((?:[\d*/,\-]+\s+){4}[\d*/,\-]+)\s+(.+)$')


def _quando(expr: str) -> str:
    try:
        mi, h, dm, me, dw = expr.split()
    except ValueError:
        return expr
    dias = DIAS.get(dw, f'dias {dw}')
    if dm != '*':
        dias = (f'dia {dm} do mês' + (' ' + dias if dias else '')).strip()
    def horas(hh):
        if hh == '*':
            return ''
        if '-' in hh and ',' not in hh and '/' not in hh:
            a, b = hh.split('-', 1)
            return f' das {a}h às {b}h'
        return ' às ' + ' e '.join(x + 'h' for x in hh.split(','))

    if mi.startswith('*/'):
        txt = f'a cada {mi[2:]} min' + horas(h)
    elif mi == '*':
        txt = 'a cada minuto' + horas(h)
    elif h.startswith('*/'):
        txt = f'a cada {h[2:]} h'
    elif h == '*' or '-' in h:
        txt = 'de hora em hora' + horas(h)
    elif mi.isdigit():
        m = int(mi)
        txt = 'às ' + ' e '.join(f'{x}h{m:02d}' if m else f'{x}h' for x in h.split(','))
    else:
        txt = f'min {mi}' + horas(h)
    return (txt + (', ' + dias if dias else '')).strip()


def _nome_script(cmd: str) -> str:
    m = re.search(r'-m app\.([\w.]+)', cmd)
    if m:
        return 'app/' + m.group(1).replace('.', '/') + '.py'
    m = re.search(r'(SYNC/[\w/]+\.py|[\w]+\.py|[\w]+\.sh|/api/[\w/\-]+)', cmd)
    return m.group(1) if m else cmd[:60]


def _nome_legivel(script: str) -> str:
    base = Path(script).stem if not script.startswith('/api/') else script.rstrip('/').split('/')[-1]
    t = re.sub(r'_esc$', '', base).replace('_', ' ').replace('-', ' ').strip()
    return (t[:1].upper() + t[1:]) if t else script


def _secao_de(texto: str):
    t = texto.upper()
    for chaves, d in SECOES_CRON:
        if any(c in t for c in chaves):
            return d
    return None


def robos() -> list[dict]:
    """Uma entrada por linha agendada do deploy/crontab.txt (linha comentada = desligada)."""
    arq = PROJETO_ROOT / 'deploy' / 'crontab.txt'
    try:
        linhas = arq.read_text(encoding='utf-8', errors='replace').splitlines()
    except Exception:
        return []
    out, secao, bloco, vistos, espera_titulo = [], 'sistema', [], set(), False
    for ln in linhas:
        s = ln.strip()
        if s.startswith('# ----------'):
            secao = _secao_de(s) or 'sistema'
            bloco, espera_titulo = [], False
            continue
        if s.startswith('# ===') or s.startswith('# ###'):
            espera_titulo = not espera_titulo  # abre e fecha o cabecalho de grupo
            if espera_titulo:
                secao = 'sistema'
            bloco = []
            continue
        if espera_titulo and s.startswith('#'):
            secao = _secao_de(s) or secao
            continue
        m = RE_CRON.match(s)
        if m:
            cmd = m.group(3)
            script = _nome_script(cmd)
            depto = secao
            if secao == 'sistema':
                low = script.lower()
                for chaves, d in SCRIPT_DEPTO:
                    if any(c in low for c in chaves):
                        depto = d
                        break
            chave = (script, m.group(2))
            if chave not in vistos:
                vistos.add(chave)
                nome = _nome_legivel(script)
                if script.startswith('/api/') and bloco:
                    nome = bloco[0].split('(')[0].strip()[:60]
                out.append({'id': f'r{len(out) + 1}', 'nome': nome, 'script': script,
                            'descricao': (bloco[0] if bloco else '')[:160], 'quando': _quando(m.group(2)),
                            'depto': depto, 'ligado': not m.group(1)})
            bloco = []
            continue
        if s.startswith('#'):
            t = s.lstrip('#').strip()
            if t:
                bloco.append(t[0].upper() + t[1:])
        elif not s:
            bloco = []
    return out


def _depto_livro(nome: str) -> str:
    n = nome.upper()
    if any(k in n for k in ('COMERCIAL', 'CONTRAT')):
        return 'comercial'
    if any(k in n for k in ('ATENDIMENTO', 'WHATSAPP')):
        return 'atendimento'
    if any(k in n for k in ('FINANCEIRO', 'COBRAN')):
        return 'financeiro'
    if any(k in n for k in ('JURIDICO', 'PECA', 'PRAZO', 'SKILL')):
        return 'juridico'
    return 'sistema'


def _titulo_md(p: Path) -> str:
    try:
        with p.open(encoding='utf-8', errors='replace') as f:
            for i, ln in enumerate(f):
                if ln.startswith('#'):
                    return ln.lstrip('#').strip()[:100]
                if ln.startswith('name:'):
                    return ln.split(':', 1)[1].strip()[:100]
                if i > 30:
                    break
    except Exception:
        pass
    return p.stem.replace('_', ' ')


def livros() -> list[dict]:
    out = []
    raiz = PROJETO_ROOT
    for p in sorted((raiz / 'docs').glob('*.md')):
        out.append({'titulo': _titulo_md(p), 'arquivo': str(p.relative_to(raiz)).replace('\\', '/'), 'depto': _depto_livro(p.stem)})
    for p in sorted((raiz / 'docs' / 'prompts').glob('*.md')):
        out.append({'titulo': _titulo_md(p), 'arquivo': str(p.relative_to(raiz)).replace('\\', '/'), 'depto': 'juridico' if _depto_livro(p.stem) == 'sistema' else _depto_livro(p.stem)})
    for p in sorted((raiz / '.claude' / 'skills').glob('*/SKILL.md')):
        out.append({'titulo': 'Skill: ' + p.parent.name.replace('-', ' '), 'arquivo': str(p.relative_to(raiz)).replace('\\', '/'), 'depto': 'juridico'})
    for i, l in enumerate(out):
        l['id'] = f'l{i + 1}'
    return out


def pessoas() -> list[dict]:
    out = [dict(p) for p in PESSOAS]
    con = None
    try:
        con = _con()
        r = con.execute("SELECT nome, simbolo FROM agentes WHERE ativo=1 ORDER BY usuario_id LIMIT 1").fetchone()
        if r:
            for p in out:
                if p['id'] == 'assistente':
                    p['nome'] = r['nome'] or p['nome']
                    p['simbolo'] = r['simbolo'] or p['simbolo']
    except Exception:
        pass
    finally:
        if con:
            con.close()
    return out


# ------------------------------------------------------------------ rotas
@router.get('/eu')
async def eu(u: Usuario = Depends(usuario_atual)):
    return {'nome': u.nome, 'email': u.email, 'papel': u.papel, 'gestor': _gestor(u),
            'departamentos': departamentos_de(u), 'financeiro': _financeiro(u)}


@router.get('/resumo')
def resumo(u: Usuario = Depends(usuario_atual)):
    deps = set(departamentos_de(u))
    secoes = {}
    con = _con()
    try:
        if 'juridico' in deps:
            secoes['juridico'] = _secao_juridico(con, u)
        if 'atendimento' in deps:
            secoes['atendimento'] = _secao_atendimento(con, u)
        if _gestor(u):
            secoes['comercial'] = _secao_comercial(con, u)
        if _financeiro(u):
            secoes['financeiro'] = _secao_financeiro(con, u)
        if _gestor(u):
            secoes['equipe'] = _secao_equipe(con, u)
    finally:
        con.close()
    return {'gerado_em': datetime.now().isoformat(timespec='seconds'), 'secoes': secoes}


@router.get('/escritorio')
def escritorio(u: Usuario = Depends(usuario_atual)):
    g = _gestor(u)
    deps = set(departamentos_de(u))
    zap_banco = _whatsapp_no_banco()
    ps = [p for p in pessoas() if g or p['depto'] in deps]
    rs = [r for r in robos() if g or r['depto'] in deps]
    po = []
    for pid, nome, chaves, usam in PORTAS:
        if not g and not (set(usam) & deps):
            continue
        ligada = any(_env_tem(c) for c in chaves) or (pid == 'whatsapp' and zap_banco)
        po.append({'id': pid, 'nome': nome, 'ligada': ligada})
    ls = [l for l in livros() if g or l['depto'] in deps]
    return {'pessoas': ps, 'robos': rs, 'portas': po, 'livros': ls}


@router.get('/eventos')
def eventos(desde: int = Query(0, ge=0), limite: int = Query(200, ge=1, le=500), u: Usuario = Depends(usuario_atual)):
    permitidos = _quem_permitidos(u)
    evs = PE.listar(desde, limite, permitidos)
    if not _gestor(u):
        for e in evs:
            e.pop('usuario', None)
    ultimo = evs[-1]['id'] if evs else desde
    return {'eventos': evs, 'ultimo_id': ultimo}


@router.get('/mesa')
async def mesa(u: Usuario = Depends(usuario_atual)):
    out = []
    for d in departamentos_de(u):
        botoes = [{'id': b[0], 'rotulo': b[1], 'descricao': b[2], 'link': b[3], 'agente': b[4]} for b in MESA.get(d, [])]
        out.append({'id': d, 'titulo': DEPARTAMENTOS[d], 'botoes': botoes})
    return {'departamentos': out}
