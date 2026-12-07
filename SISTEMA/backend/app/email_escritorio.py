"""E-mail do escritório (pacote de Intimações, itens 11, 17 e 17b).

E-mail ao cliente e ao parceiro sai da caixa do escritório, com cópia para quem precisa poder responder.
O token tem só a permissão de ENVIO (gmail.send). Sem o token, o canal fica desligado e a tela mostra
"e-mail do escritório ainda não autorizado".

Configuração (config/.env):
  ESC_GMAIL_ESCRITORIO_TOKEN   caminho do token OAuth (padrão: config/token_gmail_escritorio.json)
  ESC_EMAIL_REMETENTE          endereço que aparece no From (padrão: ESCRITORIO_EMAIL)
  ESC_EMAIL_COPIAS             cópias de todo envio, separadas por vírgula (padrão: nenhuma)
  ESC_EMAIL_COPIAS_PARCEIRA    cópias do aviso à advogada parceira, que leva o fatal (padrão: as mesmas)

Só envia quando alguém clica: quem chama é a rota do botão, nunca um robô.
"""
from __future__ import annotations

import base64
import os
import re
from email.message import EmailMessage
from pathlib import Path

try:
    from .config import settings as _settings, PROJETO_ROOT as _RAIZ
except Exception:                          # uso fora do app (teste isolado)
    _settings, _RAIZ = None, Path(__file__).resolve().parents[3]


def _lista(v):
    return tuple(x.strip() for x in str(v or '').split(',') if x.strip())


TOKEN = os.getenv('ESC_GMAIL_ESCRITORIO_TOKEN') or str(Path(_RAIZ) / 'config' / 'token_gmail_escritorio.json')
REMETENTE = (os.getenv('ESC_EMAIL_REMETENTE') or getattr(_settings, 'ESCRITORIO_EMAIL', '') or '').strip()
COPIAS = _lista(os.getenv('ESC_EMAIL_COPIAS'))
# o aviso a advogada parceira leva o prazo fatal: copia so para quem ve o fatal
COPIAS_PARCEIRA = _lista(os.getenv('ESC_EMAIL_COPIAS_PARCEIRA')) or COPIAS
_EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _nome_escritorio():
    return getattr(_settings, 'ESCRITORIO_NOME', '') or 'Escritório'


def disponivel(token=None) -> bool:
    return os.path.isfile(token or TOKEN)


def _servico(token=None):
    import json
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    info = json.load(open(token or TOKEN, encoding='utf-8'))
    cred = Credentials.from_authorized_user_info(info)
    return build('gmail', 'v1', credentials=cred, cache_discovery=False)


def montar(para, assunto, corpo, anexos=None, copias=None) -> EmailMessage:
    """anexos: [(nome, bytes, mime)]."""
    para = (para or '').strip()
    if not _EMAIL.match(para):
        raise ValueError('e-mail do destinatário inválido: %r' % para)
    m = EmailMessage()
    if REMETENTE:
        m['From'] = REMETENTE
    m['To'] = para
    cc = copias if copias is not None else COPIAS
    if cc:
        m['Cc'] = ', '.join(cc)
    m['Subject'] = (assunto or '').strip()[:200] or _nome_escritorio()
    m.set_content(corpo or '')
    for nome, dados, mime in anexos or []:
        principal, _, sub = (mime or 'application/octet-stream').partition('/')
        m.add_attachment(dados, maintype=principal, subtype=sub or 'octet-stream', filename=nome)
    return m


def enviar(para, assunto, corpo, anexos=None, servico=None, copias=None) -> dict:
    """Envia e devolve {'id', 'para', 'cc'}. Levanta erro se o Gmail recusar: quem chama mostra na tela."""
    copias = tuple(copias) if copias is not None else COPIAS
    m = montar(para, assunto, corpo, anexos, copias=copias)
    raw = base64.urlsafe_b64encode(m.as_bytes()).decode()
    r = (servico or _servico()).users().messages().send(userId='me', body={'raw': raw}).execute()
    return {'id': (r or {}).get('id'), 'para': m['To'], 'cc': list(copias)}
