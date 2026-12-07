# -*- coding: utf-8 -*-
"""Rotina DIARIA de prazos (contrato, item d): DJEN pela OAB -> prazo -> Infinitum + Google Agenda -> resumo.

1. Le no DJEN (Comunica API do CNJ) as publicacoes dos ultimos N dias da(s) OAB(s) em PRAZOS_OABS.
2. Identifica ato e prazo (classificador + catalogo de atos) e calcula o termo final pelo calendario do
   tribunal (dias uteis: CPC art. 219 / CLT art. 775 / Lei 9.099 art. 12-A) e o vencimento interno
   = 2 dias antes do termo final, recuando para o dia util anterior.
3. Lanca no Infinitum (SISTEMA_JURIDICO=infinitum): 1 card no POP de prazos + tarefa com due_date no
   vencimento interno; e 1 evento de dia inteiro no Google Agenda (GCAL_ESC_ID) no vencimento interno.
   Idempotente: estado em SQLite (PRAZOS_ESTADO_DB) + id deterministico do evento; nao duplica.
4. Manda o resumo do dia pelo canal de ATENDIMENTO_CANAL (infinitum: card do telefone PRAZOS_RESUMO_TEL no
   POP de atendimento, ou tarefa no Infinitum se nao houver card; dapi: D-API) e, se configurado, por
   e-mail (PRAZOS_RESUMO_EMAIL, Gmail da caixa ligada no sistema).

Tudo "para conferencia" da advogada: a responsabilidade tecnica e dela.

USO
  python SYNC/prazos_djen_diario.py                 # SIMULA: le o DJEN, mostra prazos, payloads e o resumo; nao grava
  python SYNC/prazos_djen_diario.py --enviar        # lanca no Infinitum/Agenda e manda o resumo
  python SYNC/prazos_djen_diario.py --enviar --sem-resumo     # so lanca (rodada da tarde)
  python SYNC/prazos_djen_diario.py --fixture pub.json        # usa publicacoes salvas (lista de itens do DJEN)
  python SYNC/prazos_djen_diario.py --dias 7 --hoje 2026-11-25
"""
import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
for p in (RAIZ / 'INTEGRACOES', RAIZ / 'SYNC', RAIZ / 'SISTEMA' / 'backend'):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import escritorio_config as CFG  # noqa: E402


def carregar_env():
    """config/.env -> os.environ (sem sobrescrever o que ja veio do ambiente)."""
    for k, v in CFG._arquivo().items():
        os.environ.setdefault(k, v)


class AgendaGoogle:
    """Google Agenda da advogada pelo token de calendario (INTEGRACOES/gcalendar_esc.py --auth uma vez)."""

    def __init__(self):
        import gcalendar_esc as G
        self.G = G
        self.servico = G.autenticar(permitir_browser=False)
        self.calendario = os.getenv('GCAL_ESC_ID') or 'primary'

    def criar(self, corpo):
        from googleapiclient.errors import HttpError
        try:
            ev = self.servico.events().insert(calendarId=self.calendario, body=corpo,
                                              sendUpdates='all' if corpo.get('attendees') else 'none').execute()
            return {'id': ev.get('id'), 'link': ev.get('htmlLink'), 'ja_existia': False}
        except HttpError as e:
            if getattr(e, 'resp', None) is not None and int(e.resp.status) == 409:   # id ja usado = ja lancado
                return {'id': corpo['id'], 'ja_existia': True}
            raise


def destino_whatsapp():
    for nome in ('PRAZOS_RESUMO_TEL', 'TEL_REVISORA', 'CONTROLADORIA_ALERTA_TEL'):
        v = CFG.valor(nome)
        if v:
            return v
    return ''


def enviar_resumo(texto, dia, estado, reenviar=False):
    if estado.resumo_enviado(dia) and not reenviar:
        print('Resumo de %s ja enviado; use --reenviar-resumo para mandar de novo.' % dia)
        return
    enviados = []
    tel = destino_whatsapp()
    if tel:
        # canal escolhido em ATENDIMENTO_CANAL: infinitum (padrao; card do telefone ou tarefa) ou dapi
        try:
            import infinitum_whatsapp as W
            ok, info = W.enviar_aviso(tel, texto)
            print('WhatsApp (%s):' % W.canal(), 'enviado via %s' % info.get('via') if ok else 'FALHOU (%s)' % info)
            if ok:
                enviados.append('whatsapp:%s' % info.get('via'))
        except Exception as e:  # noqa: BLE001
            print('WhatsApp: FALHOU (%s)' % e.__class__.__name__)
    else:
        print('WhatsApp: sem destino (PRAZOS_RESUMO_TEL / TEL_REVISORA).')
    email = CFG.valor('PRAZOS_RESUMO_EMAIL')
    if email:
        try:
            from app import lua_email
            r = lua_email.enviar(email, 'Prazos do dia %s (para conferencia)' % dia,
                                 texto.replace('*', '').replace('_', ''),
                                 uid=lua_email.AC.LUA_UID)   # a caixa do assistente da titular (agentes_cerebro)
            print('E-mail:', 'enviado' if r.get('ok') else 'FALHOU (%s)' % r.get('erro'))
            if r.get('ok'):
                enviados.append('email')
        except Exception as e:  # noqa: BLE001
            print('E-mail: FALHOU (%s)' % e.__class__.__name__)
    if enviados:
        estado.marcar_resumo(dia, ','.join(enviados), texto)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    carregar_env()
    from app.controladoria_motor import prazos_djen as PD  # noqa: E402
    import djen_comunica as DJ  # noqa: E402
    import sistema_juridico as SJ  # noqa: E402

    ap = argparse.ArgumentParser(description='Prazos diarios pelo DJEN -> Infinitum + Google Agenda + resumo')
    ap.add_argument('--enviar', action='store_true', help='lanca de verdade e manda o resumo (sem isso: simula)')
    ap.add_argument('--sem-resumo', action='store_true')
    ap.add_argument('--reenviar-resumo', action='store_true')
    ap.add_argument('--dias', type=int, default=int(CFG.valor('PRAZOS_DIAS_JANELA') or 4))
    ap.add_argument('--hoje', help='AAAA-MM-DD (teste)')
    ap.add_argument('--fixture', help='JSON com a lista de itens do DJEN (ou {"items": [...]})')
    a = ap.parse_args()
    hoje = date.fromisoformat(a.hoje) if a.hoje else date.today()

    if a.fixture:
        dados = json.loads(Path(a.fixture).read_text(encoding='utf-8'))
        itens = dados.get('items', dados) if isinstance(dados, dict) else dados
    else:
        if not DJ.oabs_monitoradas():
            raise SystemExit('Configure PRAZOS_OABS no config/.env (ex.: 000000/MG).')
        itens = DJ.capturar(a.dias, hoje)
    print('%s | %s | DJEN: %d comunicacao(oes) | %s' % (hoje.isoformat(), PD.oabs_texto(DJ.oabs_monitoradas()),
                                                        len(itens), 'ENVIAR' if a.enviar else 'SIMULACAO'))

    juridico = SJ.atual()
    if juridico.nome != 'infinitum':
        print('AVISO: SISTEMA_JURIDICO=%s -> o card/tarefa NAO vai para o Infinitum.' % juridico.nome)
    agenda = None
    if a.enviar:
        try:
            agenda = AgendaGoogle()
        except Exception as e:  # noqa: BLE001
            print('AVISO: Google Agenda indisponivel (%s): eventos ficam pendentes e saem na proxima rodada.' % e)
    estado = PD.Estado()
    rel = PD.processar(itens, juridico, agenda, estado, executar=a.enviar, hoje=hoje,
                       convidados=CFG.lista('AGENDA_CONVIDADOS'))

    for lanc in rel['lancados']:
        c = lanc['card'] or {}
        print('\n- %s\n  card: %s%s' % (lanc['titulo'], 'ok' if c.get('ok') else 'FALHOU',
                                       (' (reaproveitado)' if c.get('reaproveitado') else '') +
                                       (' [simulacao]' if c.get('dry_run') else '')))
        if c.get('campos_sem_uuid'):
            print('  campos sem INFINITUM_CAMPO_*: %s' % ', '.join(c['campos_sem_uuid']))
        for ev in lanc['eventos']:
            print('  agenda: %s %s' % (ev['corpo']['start']['date'], 'ja existia' if ev.get('ja_existia') else
                                       ('ok' if ev.get('id') else 'pendente')))
    texto = PD.texto_resumo(rel, DJ.oabs_monitoradas(), estado.proximos(hoje, 7))
    print('\n' + '=' * 60 + '\n' + texto + '\n' + '=' * 60)
    if a.enviar and not a.sem_resumo:
        enviar_resumo(texto, hoje.isoformat(), estado, a.reenviar_resumo)
    if rel['erros']:
        print('\nFalhas: %d (ver acima)' % len(rel['erros']))


if __name__ == '__main__':
    main()
