"""Registra no painel_eventos o trabalho REAL que passa pela API (aba "Meus agentes trabalhando").

Middleware ASGI puro: não lê nem altera o corpo da requisição nem da resposta, só olha método e caminho.
Grava "inicio" antes e "fim" depois (com o status HTTP). Qualquer falha aqui é engolida: a requisição
segue exatamente como seguiria sem o painel.

Só POST/PUT/PATCH em rotas de trabalho. GET, webhooks, login, portal, telefonia e o próprio painel ficam de fora.
"""
import re

from starlette.concurrency import run_in_threadpool

from . import painel_eventos as PE

IGNORAR = ('/api/auth', '/api/portal', '/api/painel-gestor', '/api/infinitum', '/api/telefonia',
           '/api/dashboard', '/api/painel-metas', '/api/tarefas/tour', '/api/tarefas/rotinas/previa',
           '/api/agentes/ouvir', '/api/agentes/hermes', '/api/atendimento/consultas')


def classificar(metodo: str, caminho: str):
    """(quem, passo_inicio, passo_fim, alvo, texto) ou None se a rota não é trabalho de agente."""
    if metodo not in ('POST', 'PUT', 'PATCH'):
        return None
    c = caminho.rstrip('/')
    if not c.startswith('/api/') or 'webhook' in c or c.startswith(IGNORAR):
        return None

    if c.startswith('/api/peca/'):
        acao = c.split('/')[3] if len(c.split('/')) > 3 else ''
        if acao == 'gerar':
            return ('neo', 'estante', 'revisao', 'peça', 'gerar peça')
        if acao == 'analise':
            return ('neo', 'estante', 'mesa', 'análise de documentos', 'analisar documentos')
        return ('neo', 'mesa', 'mesa', 'anexo', 'receber anexo')

    if c.startswith('/api/controladoria/'):
        if c.endswith('/gerar-peca') or c.endswith('/peca/liberar'):
            return ('neo', 'estante', 'revisao', 'peça', 'peça a partir da intimação')
        if '/agenda/evento' in c:
            return ('agatha', 'mesa', 'porta', 'google', 'agenda')
        if c.endswith('/analise') or '/analises/' in c:
            return ('agatha', 'estante', 'revisao', 'análise', 'analisar decisão')
        return ('agatha', 'estante', 'mesa', 'intimação', 'controladoria')
    if c.startswith(('/api/audiencias', '/api/andamentos')):
        return ('agatha', 'mesa', 'mesa', 'processo', 'audiência/andamento')

    if c.startswith('/api/atendimento/') or c.startswith('/api/voz'):
        if c.startswith('/api/voz'):
            return ('lua', 'mesa', 'porta', 'whatsapp', 'ligação')
        if c.endswith('/fluxos/processar') or c.endswith('/fluxo') or c.endswith('/pedir-documentos'):
            return ('maya', 'mesa', 'porta', 'whatsapp', 'fluxo do CRM')
        if '/aprovacoes/' in c:
            return ('lua', 'revisao', 'porta' if c.endswith('/aprovar') else 'mesa', 'whatsapp', 'aprovação')
        if re.search(r'/(responder|audio|midia|figurinha|editar|video)$', c):
            return ('lua', 'mesa', 'porta', 'whatsapp', 'mensagem')
        if c.endswith('/subir-drive'):
            return ('lua', 'mesa', 'porta', 'google', 'subir no Drive')
        if re.search(r'/(etapa|board-trava|dados|produto|atribuir|aceitar|recusar)$', c) or \
                c.startswith(('/api/atendimento/pipelines', '/api/atendimento/stages')) or c == '/api/atendimento/conversas':
            return ('maya', 'mesa', 'mesa', 'crm', 'funil')
        return ('lua', 'mesa', 'mesa', 'conversa', 'atendimento')

    if c.startswith('/api/intake'):
        return ('maya', 'estante', 'mesa', 'contratação', 'contratação')
    if c.startswith(('/api/estudio', '/api/campanhas')):
        return ('maya', 'mesa', 'porta', 'meta', 'marketing')

    if c.startswith(('/api/agentes', '/api/assistente')):
        return ('assistente', 'mesa', 'mesa', 'pedido', 'assistente')
    if c.startswith(('/api/tarefas', '/api/roteiros')):
        return ('assistente', 'mesa', 'mesa', 'tarefa', 'tarefa')

    if c.startswith(('/api/fin', '/api/financeiro')):
        if re.search(r'(cobranca|boleto|nota)', c):
            return ('renatinho', 'mesa', 'porta', 'asaas', 'cobrança')
        return ('renatinho', 'mesa', 'mesa', 'lançamento', 'financeiro')
    return None


def _email_do_token(headers) -> str:
    try:
        auth = ''
        for k, v in headers:
            if k == b'authorization':
                auth = v.decode('latin-1')
                break
        if not auth.lower().startswith('bearer '):
            return ''
        from .security import decodificar_token
        p = decodificar_token(auth.split(' ', 1)[1].strip())
        return '' if p.get('tipo') == 'cliente' else str(p.get('sub') or '')[:120]
    except Exception:
        return ''


class EventosPainelMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get('type') != 'http':
            return await self.app(scope, receive, send)
        try:
            alvo = classificar(scope.get('method', ''), scope.get('path', ''))
        except Exception:
            alvo = None
        if not alvo:
            return await self.app(scope, receive, send)

        quem, p_ini, p_fim, objeto, texto = alvo
        usuario = _email_do_token(scope.get('headers') or [])
        try:
            await run_in_threadpool(PE.registrar, quem, 'inicio', p_ini, objeto, texto, usuario)
        except Exception:
            pass
        status = {'v': 0}

        async def _send(msg):
            if msg.get('type') == 'http.response.start':
                status['v'] = msg.get('status', 0)
            await send(msg)

        try:
            await self.app(scope, receive, _send)
        finally:
            try:
                ok = 200 <= status['v'] < 400
                await run_in_threadpool(PE.registrar, quem, 'fim', p_fim if ok else 'base', objeto,
                                        f'{texto} ({"ok" if ok else "erro " + str(status["v"])})', usuario)
            except Exception:
                pass
