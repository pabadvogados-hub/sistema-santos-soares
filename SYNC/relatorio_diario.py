# -*- coding: utf-8 -*-
"""RELATORIO DIARIO dos fluxos automaticos do escritorio -> WhatsApp da titular.

Todo dia, sozinho:
  1. le o estado dos fluxos (painel_fluxos.coletar) e tira quem ja saiu (card no quadro Clientes,
     assinatura/documentos encerrados, contratacao fora do quadro Contratacao ou em Perdido);
  2. acompanha a esteira inteira ate o protocolo: contratacao, assinatura, documentos, producao
     da peca, revisao e protocolo (quadro Producao, colunas de whatsapp/funis.py);
  3. regua dos leads quentes (quem respondeu, quem segue na regua);
  4. midia de ontem no Meta (so se o Meta estiver configurado e so no envio real);
  5. manda o resumo no WhatsApp da titular e, se configurado, atualiza um painel HTML no Drive.

Uso:
    python SYNC/relatorio_diario.py             # simula: imprime, nao envia, nao chama API externa
    python SYNC/relatorio_diario.py --enviar    # envia o WhatsApp (+ Drive, se configurado)
    python SYNC/relatorio_diario.py --ler-meta  # simula, mas le o Meta (chamada real de leitura)

Variaveis (docs/ENV_grupo_b.md): RELATORIO_DIARIO_DESTINO (padrao: ADVOGADA_RESPONSAVEL_TEL),
RELATORIO_DIARIO_PASTA_DRIVE (vazio = sem painel no Drive), RELATORIO_DIARIO_LINK, TETO_MIDIA_MES.
"""
import os
import sys
from datetime import date, timedelta

import qualidade_base as QB
from painel_fluxos import coletar

F = QB.funis()
HERE = QB.HERE
STATE = os.path.join(HERE, 'relatorio_diario_state.json')
PASTA_DRIVE = (os.getenv('RELATORIO_DIARIO_PASTA_DRIVE') or '').strip()
LINK_PADRAO = (os.getenv('RELATORIO_DIARIO_LINK') or os.getenv('PUBLIC_BASE_URL') or '').strip()
PIPE_CLIENTES, PIPE_CONTRATACAO, PIPE_PRODUCAO = F.CLIENTES, F.CONTRATACAO, F.PRODUCAO
# colunas do quadro Producao (funis.COLUNAS[PRODUCAO]): producao, revisao, protocolo
_COL_PROD = F.COLUNAS.get(F.PRODUCAO) or []
COL_PRODUCAO, COL_REVISAO, COL_PROTOCOLO = (_COL_PROD + ['', '', '', ''])[1:4]
_CRM = {}


def _crm():
    """Le o CRM uma vez por rodada. None se o banco nao responder: as listas saem sem o filtro
    e o resumo avisa (nunca some gente calado)."""
    if 'ok' not in _CRM:
        try:
            con = QB.conectar()
            rows = con.execute('select id, contato_telefone, pipeline_id, etapa from wa_conversas').fetchall()
            con.close()
        except Exception as e:
            print('  (crm: leitura do banco falhou: %s)' % str(e)[:100])
            _CRM['ok'] = False
            return None
        cards, por_tel = {}, {}
        for cid, tel, pip, etapa in rows:
            cards[str(cid)] = (pip, etapa or '')
            if QB.tel8(tel):
                por_tel.setdefault(QB.tel8(tel), []).append((pip, etapa or ''))
        _CRM.update(ok=True, cards=cards, por_tel=por_tel,
                    clientes={t for t, v in por_tel.items() if any(p == PIPE_CLIENTES for p, _ in v)})
    return _CRM if _CRM.get('ok') else None


def _contratacao():
    """Quem ESTA hoje no quadro Contratacao (fora de Perdido), com o estado gravado pelo
    contratacao_watcher (contratacao_state.json)."""
    est = QB.ler_json(os.path.join(HERE, 'contratacao_state.json'), {})
    crm = _crm()
    out = []
    for cid, c in (est.get('conversas') or {}).items():
        pip, etapa = (crm['cards'].get(str(cid), (None, '')) if crm else (PIPE_CONTRATACAO, ''))
        if pip != PIPE_CONTRATACAO or etapa == F.PERDIDO:
            continue
        nome = c.get('nome') or 'conversa %s' % cid
        if etapa.lower().startswith('liga'):
            out.append({'nome': nome, 'estado': etapa, 'encerrado': False, 'ligacao': True})
            continue
        docs = sorted(c.get('docs') or {})
        if c.get('intake') == 'ok':
            estado = 'contrato no ZapSign'
        elif c.get('intake') == 'falhou':
            estado = 'GERACAO DO CONTRATO FALHOU (ver alerta)'
        elif c.get('intake') == 'pendente':
            estado = 'documentos ok, aguardando geracao do contrato'
        elif docs:
            estado = 'recebido: ' + ', '.join(docs)
        elif c.get('pedido_em'):
            estado = 'aguardando documentos'
        else:
            estado = 'aguardando pedido'
        out.append({'nome': nome, 'estado': estado, 'encerrado': c.get('intake') == 'ok'})
    return out


def _tirar_quem_saiu(d):
    crm = _crm()
    fora = crm['clientes'] if crm else set()
    for k in ('assinatura', 'documentos'):
        d[k] = [x for x in d[k] if not x['encerrado'] and QB.tel8(x.get('telefone')) not in fora]
    return d


def _producao():
    """Cards do quadro Producao nas colunas de producao, revisao e protocolo."""
    vazio = {'producao': [], 'revisao': [], 'protocolo': []}
    try:
        con = QB.conectar()
        rows = con.execute(
            'select id, contato_nome, etapa, atualizado_em, contato_telefone from wa_conversas '
            'where pipeline_id=? and etapa in (?,?,?) order by etapa, atualizado_em',
            (PIPE_PRODUCAO, COL_PRODUCAO, COL_REVISAO, COL_PROTOCOLO)).fetchall()
        con.close()
    except Exception as e:
        print('  (producao: leitura do banco falhou: %s)' % str(e)[:100])
        return vazio
    st = QB.ler_json(os.path.join(HERE, 'producao_state.json'), {}).get('cards', {}) or {}
    hoje_iso = date.today().isoformat()
    crm = _crm()
    ja_clientes = crm['clientes'] if crm else set()
    out = {'producao': [], 'revisao': [], 'protocolo': []}
    for cid, nome, etapa, _quando, tel in rows:
        if QB.tel8(tel) in ja_clientes:
            continue                       # card duplicado de quem ja esta em Clientes
        card = st.get(str(cid), {})
        rev, prot = card.get('prazo_revisao', '') or '', card.get('prazo_protocolo', '') or ''
        nome = nome or 'card %s' % cid
        if etapa == COL_PRODUCAO:
            status = card.get('status')
            if status in ('falha', 'falhou'):
                estado = 'PRODUCAO FALHOU (ver alerta)'
            elif status == 'skill':
                estado = 'produzindo'
            elif status == 'manual':
                estado = 'producao manual (fora do robo)'
            elif card.get('alertas'):
                estado = 'aguardando insumo'
            else:
                estado = 'na fila da producao'
            out['producao'].append({'nome': nome, 'estado': estado, 'atrasado': False})
        elif etapa == COL_REVISAO:
            atrasado = bool(rev) and hoje_iso > rev
            if rev and prot:
                estado = 'revisao ate %s, protocolo %s' % (QB.ddmm(rev), QB.ddmm(prot))
            elif prot:
                estado = 'protocolo previsto %s' % QB.ddmm(prot)
            else:
                estado = 'em revisao (prazos nao registrados)'
            if atrasado:
                estado = 'REVISAO ATRASADA (era %s), protocolo %s' % (QB.ddmm(rev), QB.ddmm(prot))
            out['revisao'].append({'nome': nome, 'estado': estado, 'atrasado': atrasado})
        else:
            atrasado = bool(prot) and hoje_iso > prot
            estado = ('protocolo ate %s' % QB.ddmm(prot)) if prot else 'aguardando protocolo (prazo nao registrado)'
            if atrasado:
                estado = 'PROTOCOLO ATRASADO (era %s)' % QB.ddmm(prot)
            out['protocolo'].append({'nome': nome, 'estado': estado, 'atrasado': atrasado})
    return out


def _reaquecimento():
    """Regua dos leads quentes (fluxo_quentes_esc.py, quentes_fila.json)."""
    fila = QB.ler_json(os.path.join(HERE, 'quentes_fila.json'), {})
    if not fila:
        return None
    responderam, na_regua, descartados = [], 0, 0
    for c in fila.values():
        if c.get('classificacao') == 'ja_tem_acao':
            descartados += 1
        elif c.get('respondeu_em'):
            responderam.append({'nome': c.get('nome') or c.get('telefone'), 'telefone': c.get('telefone', ''),
                                'resposta': (c.get('resposta') or '')[:90],
                                'quando': ('%s %s' % (QB.ddmm(c.get('respondeu_em')), str(c.get('respondeu_em'))[11:16])).strip()})
        elif not c.get('encerrado'):
            na_regua += 1
    return {'responderam': responderam, 'na_regua': na_regua, 'descartados': descartados, 'total': len(fila)}


# ------------------------------------------------------------------ midia (Meta) - so leitura
def _meta():
    if not (os.getenv('META_AD_ACCOUNT') or '').strip():
        return None
    try:
        import meta_ads_integration as M
        return M if M.CONTA_PADRAO else None
    except Exception:
        return None


def _leads_de_campanha(dia):
    """Leads que entraram no CRM no dia, por campanha: origem 'Campanha ...' gravada no card ou a frase
    do anuncio (funis.FRASES_CAMPANHA) nas primeiras mensagens."""
    total, por = 0, {}
    try:
        con = QB.conectar()
        for cid, cr, org in con.execute('select id, criado_em, origem from wa_conversas'):
            d = QB.br(cr)
            if not d or d.date() != dia:
                continue
            origem = (org or '').strip()
            if not origem.startswith('Campanha'):
                txt = ' | '.join(r[0] or '' for r in con.execute(
                    "select conteudo from wa_mensagens where conversa_id=? and origem='contato' "
                    "and length(conteudo)>0 order by id limit 3", (cid,)))
                origem = F.origem_pela_frase(txt) or ''
            if origem.startswith('Campanha'):
                total += 1
                por[origem] = por.get(origem, 0) + 1
        con.close()
    except Exception as e:
        print('  (midia: leitura do banco falhou: %s)' % str(e)[:100])
    return total, por


def _midia_ontem(M):
    ontem = date.today() - timedelta(days=1)
    prim = ontem.replace(day=1)

    def _ins(a, b, level='account', fields='spend,clicks,actions'):
        return M._get('%s/insights' % M.CONTA_PADRAO, {
            'level': level, 'fields': fields,
            'time_range': '{"since":"%s","until":"%s"}' % (a, b), 'limit': 50}).get('data', [])

    def _tot(r):
        if not r:
            return None
        g = float(r[0].get('spend', 0))
        c = M.conversas(r[0].get('actions'))
        return {'gasto': g, 'conversas': c}

    try:
        dia, mes = _tot(_ins(ontem, ontem)), _tot(_ins(prim, ontem))
    except Exception as e:
        print('  (midia: Meta nao respondeu: %s)' % str(e)[:100])
        return None
    if not dia and not mes:
        return None
    camps = []
    try:
        for x in _ins(ontem, ontem, 'campaign', 'campaign_name,spend,actions'):
            g = float(x.get('spend', 0))
            if g >= 0.5:
                camps.append({'nome': (x.get('campaign_name') or '?')[:34], 'gasto': g,
                              'conversas': M.conversas(x.get('actions'))})
        camps.sort(key=lambda x: -x['gasto'])
    except Exception:
        pass
    leads, por = _leads_de_campanha(ontem)
    teto = float(os.getenv('TETO_MIDIA_MES') or 0)
    proj = (mes['gasto'] / ontem.day * 30) if (mes and ontem.day) else 0
    return {'ontem': ontem, 'dia': dia, 'mes': mes, 'leads': leads, 'por_campanha': por,
            'campanhas': camps, 'teto': teto, 'projecao': proj}


# ------------------------------------------------------------------ montagem
def montar_resumo(d, link_painel, midia=None):
    hoje = date.today().strftime('%d/%m/%Y')
    h = QB.agora_br().hour
    saud = 'Bom dia' if h < 12 else ('Boa tarde' if h < 18 else 'Boa noite')
    L = ['*%s, %s.* Resumo dos fluxos automáticos de hoje (%s):' % (saud, QB.tratamento_titular(), hoje), '']
    if _crm() is None:
        L += ['Atenção: o CRM não respondeu; as listas abaixo saem sem o filtro de quem já saiu.', '']

    def bloco(titulo, itens, marca_fn=None):
        L.append(titulo)
        if not itens:
            L.append('   (ninguém)')
        for x in itens:
            marca = marca_fn(x) if marca_fn else '-'
            L.append('   %s %s: %s' % (marca, x['nome'], x['estado']))
        L.append('')

    bloco('*Contratação*', _contratacao(),
          lambda x: '[ligar]' if x.get('ligacao') else ('[ok]' if x['encerrado'] else '-'))
    bloco('*Assinatura do contrato*', d['assinatura'])
    bloco('*Documentos*', d['documentos'])
    prod = _producao()
    bloco('*Produção da peça*', prod['producao'])
    bloco('*Revisão*', prod['revisao'], lambda x: '[atrasado]' if x.get('atrasado') else '-')
    if prod['protocolo']:
        bloco('*Aguardando protocolo*', prod['protocolo'], lambda x: '[atrasado]' if x.get('atrasado') else '-')

    rq = _reaquecimento()
    if rq:
        L.append('*Régua dos leads quentes* (%d na régua)' % rq['total'])
        if rq['responderam']:
            L.append('   *Responderam, retornar hoje: %d*' % len(rq['responderam']))
            for x in rq['responderam']:
                L.append('      - %s (%s) %s' % (x['nome'], x['telefone'], x['quando']))
                L.append('        "%s"' % x['resposta'])
        else:
            L.append('   (ninguém respondeu ainda)')
        L.append('   seguem na régua: %d; já tinham advogado ou ação: %d' % (rq['na_regua'], rq['descartados']))
        L.append('')

    if midia:
        md = midia
        L.append('*Mídia de ontem* (%s)' % md['ontem'].strftime('%d/%m'))
        if md['dia']:
            L.append('   Investido: %s, %d conversas no Meta' % (QB.brl(md['dia']['gasto']), md['dia']['conversas']))
        L.append('   Leads de campanha que entraram no CRM: *%d*' % md['leads'])
        if md['leads'] and md['dia']:
            L.append('   Custo por lead: *%s*' % QB.brl(md['dia']['gasto'] / md['leads']))
        for k, v in sorted(md['por_campanha'].items(), key=lambda x: -x[1]):
            L.append('      - %s: %d' % (k, v))
        for cx in md['campanhas']:
            cst = QB.brl(cx['gasto'] / cx['conversas']) if cx['conversas'] else 'sem conversa'
            L.append('      - %s: %s, %d conversas, %s por conversa' % (cx['nome'], QB.brl(cx['gasto']),
                                                                     cx['conversas'], cst))
        if md['mes']:
            L.append('   Mês até agora: %s em %d dia(s)' % (QB.brl(md['mes']['gasto']), md['ontem'].day))
            if md['teto']:
                sinal = 'dentro do teto' if md['projecao'] <= md['teto'] else 'ACIMA DO TETO'
                L.append('   Projeção do mês: %s (teto %s, %s)' % (QB.brl(md['projecao']), QB.brl(md['teto']), sinal))
        L.append('')

    dist = d['distribuicao']
    L.append('*Distribuição de leads*: próximo = %s (total distribuído: %s)' % (dist['proximo'], dist['total']))
    v = d['varredura']
    if v.get('quando'):
        L.append('*Varredura do ZapSign*: última %s, %s assinados baixados' % (v['quando'], v['baixados']))
    L.append('')
    if link_painel:
        L.append('Painel completo: %s' % link_painel)
    L.append('_Relatório automático do sistema %s._' % QB.NOME_CURTO)
    return '\n'.join(L)


def gerar_html(d):
    import html as H
    prod = _producao()

    def linhas(itens):
        out = []
        for x in itens:
            cor = '#B42318' if x.get('atrasado') else ('#1F7A4C' if x.get('encerrado') else '#8A5A00')
            out.append('<div class="r"><div><b>%s</b><div class="t">%s</div></div>'
                       '<span class="p" style="color:%s">%s</span></div>'
                       % (H.escape(x['nome']), H.escape(x.get('telefone', '')), cor, H.escape(x['estado'])))
        return ''.join(out) or '<div class="r"><i>(ninguém)</i></div>'

    dist, v = d['distribuicao'], d['varredura']
    varr = ('última %s, %s assinados baixados' % (v['quando'], v['baixados'])) if v.get('quando') else 'ainda não rodou'
    return """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Fluxos automáticos</title>
<style>
body{font-family:system-ui,Segoe UI,Roboto,sans-serif;background:#F6F6F4;color:#1C1C1A;margin:0;padding:24px 16px}
.wrap{max-width:720px;margin:0 auto}h1{font-size:24px;margin:0 0 4px}.sub{color:#5F5F5A;font-size:13px;margin-bottom:20px}
.card{background:#fff;border:1px solid #E2E2DE;border-radius:12px;padding:14px 16px;margin-bottom:12px}
.card h2{font-size:14px;margin:0 0 8px}.r{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-top:1px solid #EFEFEC}
.r:first-of-type{border-top:none}.t{font-family:ui-monospace,monospace;font-size:12px;color:#5F5F5A}.p{font-size:12.5px;font-weight:600}
</style></head><body><div class="wrap">
<h1>%s: fluxos automáticos</h1><div class="sub">Atualizado em %s</div>
<div class="card"><h2>Assinatura do contrato</h2>%s</div>
<div class="card"><h2>Documentos</h2>%s</div>
<div class="card"><h2>Produção da peça</h2>%s</div>
<div class="card"><h2>Revisão e protocolo</h2>%s</div>
<div class="card"><h2>Distribuição de leads</h2><div class="r"><div>Próximo a receber</div><b>%s</b></div>
<div class="r"><div>Total distribuído</div><b>%s</b></div></div>
<div class="card"><h2>Varredura de assinados</h2><div class="r"><div>ZapSign para o Drive</div><span class="p">%s</span></div></div>
</div></body></html>""" % (H.escape(QB.NOME_CURTO), date.today().strftime('%d/%m/%Y'), linhas(d['assinatura']),
                            linhas(d['documentos']), linhas(prod['producao']),
                            linhas(prod['revisao'] + prod['protocolo']), H.escape(str(dist['proximo'])),
                            dist['total'], H.escape(varr))


def salvar_drive(html_txt):
    from google_integration import autenticar_google
    from googleapiclient.http import MediaInMemoryUpload
    drive, _ = autenticar_google()
    st = QB.ler_json(STATE, {})
    media = MediaInMemoryUpload(html_txt.encode('utf-8'), mimetype='text/html')
    if st.get('file_id'):
        f = drive.files().update(fileId=st['file_id'], media_body=media, fields='id,webViewLink',
                                 supportsAllDrives=True).execute()
    else:
        f = drive.files().create(body={'name': 'PAINEL FLUXOS %s.html' % QB.NOME_CURTO.upper(),
                                       'parents': [PASTA_DRIVE]},
                                 media_body=media, fields='id,webViewLink', supportsAllDrives=True).execute()
        st['file_id'] = f['id']
        QB.salvar_json(STATE, st)
    return f.get('webViewLink')


if __name__ == '__main__':
    enviar = QB.quer_enviar()
    d = _tirar_quem_saiu(coletar())
    link = LINK_PADRAO
    if enviar and PASTA_DRIVE:
        try:
            link = salvar_drive(gerar_html(d)) or link
            print('Drive atualizado:', link)
        except Exception as e:
            print('Aviso: Drive falhou:', str(e)[:160])
    elif PASTA_DRIVE:
        print('(simulacao: painel HTML no Drive nao atualizado)')

    midia = None
    if enviar or '--ler-meta' in sys.argv:
        M = _meta()
        midia = _midia_ontem(M) if M else None
    else:
        print('(simulacao: leitura do Meta pulada; use --ler-meta para incluir)')

    resumo = montar_resumo(d, link, midia)
    print('\n----- RESUMO -----\n' + resumo + '\n------------------')
    QB.enviar(QB.destinos('RELATORIO_DIARIO_DESTINO'), resumo, enviar, 'relatorio diario')
