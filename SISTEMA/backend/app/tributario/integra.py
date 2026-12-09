"""Integra Contador (SERPRO): acesso OFICIAL ao e-CAC, sem captcha. Somente leitura.

Porte de C:\\AUTOMAÇÕES CLIENTES\\TRIBUTARIO_SANTOS_SOARES\\integra\\integra_contador.py. Diferencas:
  - credenciais e certificado vem do config/.env (SERPRO_CONSUMER_KEY, SERPRO_CONSUMER_SECRET,
    CNPJ_CONTRATANTE, CERT_A1_PFX, CERT_A1_SENHA), nao do cofre da VPS;
  - o .pfx e convertido para PEM em diretorio temporario (permissao 600), apagado ao fim;
  - nao grava log em arquivo: so logging, com o CNPJ e o status, nunca token nem certificado.

Servicos usados (o cliente precisa ter autorizado o CNPJ do escritorio no e-CAC):
  SITFIS (Situacao Fiscal, PDF)            codigo de autorizacao 00002
  Parcelamentos PARCSN / PARCMEI           PEDIDOSPARC163 / PEDIDOSPARC203
  Procuracao (OBTERPROCURACAO41)           confere se a outorga existe
Os idServico/versoes vem do catalogo do conector original e NAO foram reconferidos contra o
catalogo atual do SERPRO (ver docs/TRIBUTARIO.md).
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import os
import shutil
import tempfile
import time
from datetime import date, datetime
from pathlib import Path

import requests

from ..config import settings
from .infosimples import simulado
from .util import so_digitos

log = logging.getLogger('tributario.integra')

URL_AUTH = 'https://autenticacao.sapi.serpro.gov.br/authenticate'
URL_BASE = 'https://gateway.apiserpro.serpro.gov.br/integra-contador/v1'
FIXTURES = Path(__file__).parent / 'fixtures'
PF, PJ = 1, 2
PARCELAMENTOS = {'PARCSN': 'PEDIDOSPARC163', 'PARCMEI': 'PEDIDOSPARC203'}


class ErroIntegra(Exception):
    """Falha do Integra Contador. Mensagem sem token, senha ou certificado."""


def midia_dir() -> Path:
    if settings.TRIBUTARIO_MIDIA_DIR:
        return Path(settings.TRIBUTARIO_MIDIA_DIR)
    return Path(__file__).resolve().parents[2] / 'media' / 'tributario'


def _cert_cn(cert) -> str:
    for attr in cert.subject:
        if attr.oid.dotted_string == '2.5.4.3':
            return str(attr.value)
    return cert.subject.rfc4514_string()[:120]


def _carregar_pfx():
    """Le o .pfx do escritorio. Devolve (chave, certificado) ou None se nao configurado."""
    if not settings.CERT_A1_PFX:
        return None
    from cryptography.hazmat.primitives.serialization import pkcs12
    caminho = Path(settings.CERT_A1_PFX)
    if not caminho.is_file():
        raise ErroIntegra('CERT_A1_PFX aponta para arquivo inexistente')
    chave, cert, _ = pkcs12.load_key_and_certificates(
        caminho.read_bytes(), (settings.CERT_A1_SENHA or '').encode('utf-8') or None)
    if chave is None or cert is None:
        raise ErroIntegra('o .pfx nao traz chave e certificado')
    return chave, cert


def info_certificado() -> dict | None:
    """Titular e validade do A1 do escritorio, sem rede. None se nao configurado ou ilegivel."""
    try:
        par = _carregar_pfx()
    except Exception as e:  # senha errada, arquivo corrompido
        log.warning('certificado A1 nao lido: %s', type(e).__name__)
        return None
    if par is None:
        return None
    _, cert = par
    validade = getattr(cert, 'not_valid_after_utc', None) or cert.not_valid_after
    return {'titular': _cert_cn(cert)[:120], 'valido_ate': validade.date().isoformat()}


@contextlib.contextmanager
def certificado_pem():
    """Entrega (caminho_cert.pem, caminho_key.pem) num diretorio temporario que e apagado ao sair."""
    par = _carregar_pfx()
    if par is None:
        raise ErroIntegra('certificado A1 do escritorio nao configurado (CERT_A1_PFX / CERT_A1_SENHA)')
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
    chave, cert = par
    pasta = Path(tempfile.mkdtemp(prefix='trib_a1_'))
    try:
        os.chmod(pasta, 0o700)
        arq_cert = pasta / 'cert.pem'
        arq_key = pasta / 'key.pem'
        arq_cert.write_bytes(cert.public_bytes(Encoding.PEM))
        arq_key.write_bytes(chave.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
        for arq in (arq_cert, arq_key):
            os.chmod(arq, 0o600)
        yield str(arq_cert), str(arq_key)
    finally:
        for arq in pasta.glob('*'):
            try:
                tamanho = arq.stat().st_size
                arq.write_bytes(b'\0' * tamanho)  # sobrescreve antes de apagar
            except OSError:
                pass
        shutil.rmtree(pasta, ignore_errors=True)


def erro_amigavel(servico: str, st: int, d) -> str:
    msg = f'{servico} -> HTTP {st}'
    if st == 403:
        msg += (' | 403 = sem autorizacao do cliente ao CNPJ do escritorio, sem o codigo do servico, '
                'ou autorizacao ainda nao aceita no e-CAC (prazo de 30 dias)')
    elif st == 404:
        msg += ' | 404 = contribuinte sem dados nesse servico, ou idServico incorreto'
    elif st == 401:
        msg += ' | 401 = chave/segredo SERPRO errados ou contrato inativo'
    return msg


class IntegraContador:
    """Cliente sincrono (rodar via asyncio.to_thread)."""

    def __init__(self, cert: str, key: str):
        self.cert = (cert, key)
        self.contratante = so_digitos(settings.CNPJ_CONTRATANTE)
        self.consumer_key = settings.SERPRO_CONSUMER_KEY
        self.consumer_secret = settings.SERPRO_CONSUMER_SECRET
        if not (self.consumer_key and self.consumer_secret):
            raise ErroIntegra('faltam SERPRO_CONSUMER_KEY / SERPRO_CONSUMER_SECRET (contrato na Loja SERPRO)')
        self._token = self._jwt = None
        self._expira = 0.0

    def autenticar(self, forcar: bool = False) -> None:
        if not forcar and self._token and time.time() < self._expira - 60:
            return
        basic = base64.b64encode(f'{self.consumer_key}:{self.consumer_secret}'.encode()).decode()
        r = requests.post(URL_AUTH, cert=self.cert, timeout=60, data='grant_type=client_credentials',
                          headers={'Authorization': f'Basic {basic}', 'Role-Type': 'TERCEIROS',
                                   'Content-Type': 'application/x-www-form-urlencoded'})
        if r.status_code != 200:
            raise ErroIntegra(erro_amigavel('autenticacao SERPRO', r.status_code, None))
        d = r.json()
        self._token, self._jwt = d['access_token'], d['jwt_token']
        self._expira = time.time() + int(d.get('expires_in', 1800))

    def _corpo(self, contribuinte: str, sistema: str, servico: str, versao: str, dados='') -> dict:
        n = so_digitos(contribuinte)
        return {
            'contratante': {'numero': self.contratante, 'tipo': PJ},
            'autorPedidoDados': {'numero': self.contratante, 'tipo': PJ},
            'contribuinte': {'numero': n, 'tipo': PJ if len(n) == 14 else PF},
            'pedidoDados': {'idSistema': sistema, 'idServico': servico, 'versaoSistema': versao,
                            'dados': dados if isinstance(dados, str) else json.dumps(dados, ensure_ascii=False)},
        }

    def chamar(self, rota: str, contribuinte: str, sistema: str, servico: str, versao: str, dados=''):
        """rota = Apoiar | Emitir | Consultar. Devolve (status_http, json). Renova o token uma vez em 401."""
        self.autenticar()
        corpo = self._corpo(contribuinte, sistema, servico, versao, dados)
        for tentativa in (1, 2):
            r = requests.post(f'{URL_BASE}/{rota}', cert=self.cert, timeout=120, json=corpo,
                              headers={'Authorization': f'Bearer {self._token}', 'jwt_token': self._jwt})
            if r.status_code == 401 and tentativa == 1:
                self.autenticar(forcar=True)
                continue
            break
        log.info('integra %s %s status=%s', rota, servico, r.status_code)
        try:
            d = r.json()
        except ValueError:
            d = {}
        return r.status_code, d

    @staticmethod
    def dados(d: dict):
        v = d.get('dados')
        if isinstance(v, str) and v.strip():
            try:
                return json.loads(v)
            except ValueError:
                return {'texto': v}
        return v or {}

    def situacao_fiscal(self, cnpj: str, tentativas: int = 8) -> bytes:
        """SITFIS assincrono: protocolo -> relatorio em PDF (base64)."""
        st, d = self.chamar('Apoiar', cnpj, 'SITFIS', 'SOLICITARPROTOCOLO91', '2.0')
        if st != 200:
            raise ErroIntegra(erro_amigavel('SOLICITARPROTOCOLO91', st, d))
        d1 = self.dados(d)
        protocolo = d1.get('protocoloRelatorio')
        if not protocolo:
            raise ErroIntegra('SITFIS sem protocolo na resposta')
        time.sleep(min(int(d1.get('tempoEspera', 3000)), 15000) / 1000)
        for _ in range(tentativas):
            st, d = self.chamar('Emitir', cnpj, 'SITFIS', 'RELATORIOSITFIS92', '2.0', {'protocoloRelatorio': protocolo})
            d2 = self.dados(d)
            if st == 200 and (d2.get('pdf') or d2.get('relatorio')):
                return base64.b64decode(d2.get('pdf') or d2.get('relatorio'))
            if st in (200, 202):
                time.sleep(min(int(d2.get('tempoEspera', 5000)), 15000) / 1000)
                continue
            raise ErroIntegra(erro_amigavel('RELATORIOSITFIS92', st, d))
        raise ErroIntegra('Situacao Fiscal nao ficou pronta nas tentativas')

    def parcelamentos(self, cnpj: str, sistema: str = 'PARCSN') -> list:
        if sistema not in PARCELAMENTOS:
            raise ErroIntegra(f'sistema {sistema} nao mapeado')
        st, d = self.chamar('Consultar', cnpj, sistema, PARCELAMENTOS[sistema], '1.0')
        if st == 404:  # contribuinte sem esse tipo de parcelamento
            return []
        if st != 200:
            raise ErroIntegra(erro_amigavel(sistema, st, d))
        dados = self.dados(d)
        if isinstance(dados, dict):
            lista = dados.get('parcelamentos')
            return lista if isinstance(lista, list) else ([dados] if dados else [])
        return dados if isinstance(dados, list) else []

    def procuracao(self, cnpj: str) -> dict:
        n = so_digitos(cnpj)
        st, d = self.chamar('Consultar', cnpj, 'PROCURACOES', 'OBTERPROCURACAO41', '1',
                            {'outorgante': n, 'tipoOutorgante': '2' if len(n) == 14 else '1',
                             'outorgado': self.contratante, 'tipoOutorgado': '2'})
        if st == 403:
            return {'ok': False, 'detalhe': erro_amigavel('OBTERPROCURACAO41', st, d)}
        if st != 200:
            raise ErroIntegra(erro_amigavel('OBTERPROCURACAO41', st, d))
        dados = self.dados(d)
        ok = bool(dados)
        return {'ok': ok, 'detalhe': 'procuracao localizada no e-CAC' if ok else 'sem procuracao localizada'}


def _sync_coleta(cnpj: str, o: str) -> dict:
    """Roda em thread: abre o certificado, faz procuracao, SITFIS e parcelamentos."""
    with certificado_pem() as (cert, key):
        api = IntegraContador(cert, key)
        resultado = {'procuracao': api.procuracao(cnpj), 'pdf': None, 'parcelamentos': [], 'avisos': []}
        if not resultado['procuracao'].get('ok'):
            resultado['avisos'].append('Sem procuracao ativa: SITFIS e parcelamentos nao foram consultados.')
            return resultado
        pdf = api.situacao_fiscal(cnpj)
        destino = Path(o) / f'SITUACAO_FISCAL_{so_digitos(cnpj)}_{datetime.now():%Y%m%d}.pdf'
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(pdf)
        resultado['pdf'] = destino.name
        try:
            resultado['parcelamentos'] = api.parcelamentos(cnpj, 'PARCSN')
        except ErroIntegra as e:
            resultado['avisos'].append(f'Parcelamentos nao consultados: {e}')
        return resultado


async def coletar(cnpj: str) -> dict:
    """Coleta do cliente pelo e-CAC oficial. Nunca levanta excecao: falhas viram avisos."""
    saida = {'procuracao': {'ok': None, 'detalhe': ''}, 'situacao_fiscal_pdf': None,
             'parcelamentos': [], 'avisos': []}
    if simulado():
        saida['procuracao'] = _fixture('procuracao.json')
        pdf_fixture = (FIXTURES / 'situacao_fiscal_exemplo.pdf').read_bytes()
        destino = midia_dir() / f'SITUACAO_FISCAL_{so_digitos(cnpj)}_{date.today():%Y%m%d}.pdf'
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(pdf_fixture)
        saida['situacao_fiscal_pdf'] = f'/media/tributario/{destino.name}'
        saida['parcelamentos'] = _fixture('parcelamentos.json').get('parcelamentos', [])
        saida['avisos'].append('Modo simulado: dados de exemplo do e-CAC, nada foi consultado.')
        return saida
    if not (settings.SERPRO_CONSUMER_KEY and settings.SERPRO_CONSUMER_SECRET):
        saida['procuracao']['detalhe'] = 'Integra Contador sem credenciais (SERPRO_CONSUMER_KEY/SECRET)'
        saida['avisos'].append('e-CAC: configurar o contrato Integra Contador no config/.env.')
        return saida
    if not settings.CERT_A1_PFX:
        saida['procuracao']['detalhe'] = 'certificado A1 do escritorio nao configurado'
        saida['avisos'].append('e-CAC: configurar CERT_A1_PFX e CERT_A1_SENHA no config/.env.')
        return saida
    try:
        r = await asyncio.to_thread(_sync_coleta, cnpj, str(midia_dir()))
    except ErroIntegra as e:
        saida['procuracao']['detalhe'] = str(e)[:300]
        saida['avisos'].append(f'e-CAC: {e}'[:300])
        return saida
    except Exception as e:  # rede, SSL, formato inesperado
        log.warning('integra falhou: %s', type(e).__name__)
        saida['procuracao']['detalhe'] = 'falha na consulta ao Integra Contador'
        saida['avisos'].append('e-CAC: falha de comunicacao com o Integra Contador; tentar de novo.')
        return saida
    saida['procuracao'] = r['procuracao']
    saida['parcelamentos'] = r['parcelamentos']
    saida['avisos'].extend(r['avisos'])
    if r['pdf']:
        saida['situacao_fiscal_pdf'] = f"/media/tributario/{r['pdf']}"
    return saida


def _fixture(nome: str):
    return json.loads((FIXTURES / nome).read_text(encoding='utf-8'))
