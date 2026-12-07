"""Prazo processual por TRIBUNAL (TJSP, TRT2, TRF3; tambem TJMG, TRT3, TRF6) para a rotina diaria do DJEN.

Contrato do escritorio, item d: o termo final e calculado em dias uteis e o vencimento INTERNO
fica 2 (dois) dias antes do termo final, recuando para o dia util anterior se cair em fim de
semana ou feriado. Tudo sai "para conferencia" da advogada: a responsabilidade tecnica e dela.

Regras de contagem
  disponibilizacao no DJEN (D)
    -> publicacao = 1o dia com expediente seguinte a D  (Lei 11.419/2006, art. 4o, par. 3o; CPC art. 224, par. 2o;
                    de 07/01 a 20/01 ha expediente: publica normalmente, so a contagem fica suspensa)
      -> inicio   = 1o dia util seguinte a publicacao     (Lei 11.419/2006, art. 4o, par. 4o; CPC art. 224, par. 3o)
        -> termo final = N-esimo dia util contando o inicio como dia 1
  Fundamento da contagem em dias uteis:
    civel / previdenciario (TJMG, TRF6) .... CPC art. 219
    trabalhista (TRT) ...................... CLT art. 775
    juizado especial (JEC/JEF) ............. Lei 9.099/1995 art. 12-A (JEF: Lei 10.259/2001 art. 1o)
  Suspensao 20/12 a 20/01 ................. CPC art. 220 / CLT art. 775-A

Dia util forense = seg-sex, fora dos feriados NACIONAIS (feriados.py), fora da suspensao 20/12-20/01 e
fora do calendario do tribunal cadastrado em feriados_locais.json -> TRIBUNAIS (so fonte oficial
conferida). Ano sem calendario carregado: conta so nacional + suspensao e devolve AVISO.

O vencimento interno usa o calendario de EXPEDIENTE (fim de semana, feriado nacional, feriado do
tribunal e da comarca e feriado municipal da cidade do escritorio). A suspensao de prazos nao
tira o expediente do escritorio, entao nao entra no interno.

Nenhuma IA calcula data aqui.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from . import feriados as F
from . import motor_prazos as MP

_JSON = Path(__file__).parent / 'feriados_locais.json'
DIAS_ANTES_INTERNO = 2   # contrato: vencimento interno 2 dias antes do termo final
# Cidade do escritorio quando ESC_CIDADE_ESCRITORIO / ESCRITORIO_CIDADE nao estao preenchidas (Santos & Soares, Porto Alegre/RS).
CIDADE_PADRAO_ESCRITORIO = 'Porto Alegre'


def env(nome: str, padrao: str = '') -> str:
    """Variavel do ambiente ou, se ausente, do config/.env (o backend nao exporta o .env para o ambiente)."""
    v = os.getenv(nome)
    if v is None:
        try:
            import sys
            p = str(Path(__file__).resolve().parents[4] / 'INTEGRACOES')
            if p not in sys.path:
                sys.path.insert(0, p)
            import escritorio_config as _C
            v = _C.valor(nome, padrao)
        except Exception:  # noqa: BLE001
            v = padrao
    return (v or '').strip()


def _norm(s) -> str:
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', s).strip().lower()


@lru_cache(maxsize=1)
def _tribunais() -> dict:
    try:
        return json.loads(_JSON.read_text('utf-8')).get('TRIBUNAIS') or {}
    except Exception:
        return {}


def recarregar():
    _tribunais.cache_clear()
    _datas_tribunal.cache_clear()


def _como_data(v) -> date | None:
    if v is None or v == '':
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        pass
    m = re.match(r'(\d{2})/(\d{2})/(\d{4})', s)
    if m:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    return None


def sigla_tribunal(tribunal: str) -> str:
    """'TRT03' / 'trt-3' / 'TRT3' -> 'TRT3'; 'TJMG' -> 'TJMG'; 'TRF6' -> 'TRF6'."""
    t = re.sub(r'[^A-Z0-9]', '', _norm(tribunal).upper())
    m = re.match(r'(TRT|TRF)0*(\d{1,2})$', t)
    if m:
        return m.group(1) + m.group(2)
    return t


# ---------------------------------------------------------------- calendario do tribunal
def _bloco_ano(bloco: dict, ano: int) -> dict | None:
    return (bloco.get('anos') or {}).get(str(ano))


@lru_cache(maxsize=256)
def _datas_tribunal(sigla: str, ano: int, comarca: str) -> tuple:
    """((date, descricao, origem), ...) do tribunal no ano. origem = lei | ano | comarca."""
    cfg = _tribunais().get(sigla) or {}
    out = {}
    for mmdd, nome in (cfg.get('lei_fixos') or {}).items():
        mm, dd = mmdd.split('-')
        out.setdefault(date(ano, int(mm), int(dd)), (nome, 'lei'))
    for ini, fim, nome in (cfg.get('lei_faixas') or []):
        a = date(ano, *map(int, ini.split('-')))
        b = date(ano, *map(int, fim.split('-')))
        while a <= b:
            out.setdefault(a, (nome, 'lei'))
            a += timedelta(days=1)
    pascoa = F._pascoa(ano)
    for desloc, nome in (cfg.get('lei_pascoa') or {}).items():
        out.setdefault(pascoa + timedelta(days=int(desloc)), (nome, 'lei'))
    blk = _bloco_ano(cfg, ano)
    for iso, nome in ((blk or {}).get('datas') or {}).items():
        d = _como_data(iso)
        if d and d.year == ano:
            out.setdefault(d, (nome, 'ano'))
    if comarca:
        cc = (cfg.get('comarcas') or {}).get(_norm(comarca)) or {}
        for iso, nome in ((_bloco_ano(cc, ano) or {}).get('datas') or {}).items():
            d = _como_data(iso)
            if d and d.year == ano:
                out.setdefault(d, (nome, 'comarca'))
    return tuple(sorted((d, n, o) for d, (n, o) in out.items()))


def feriados_tribunal(sigla: str, ano: int, comarca: str = '') -> dict:
    return {d: (n, o) for d, n, o in _datas_tribunal(sigla_tribunal(sigla), int(ano), _norm(comarca))}


def calendario_carregado(sigla: str, ano: int) -> bool:
    """True quando o tribunal tem ato anual cadastrado para o ano (ou so regra de lei, como o TRF6)."""
    cfg = _tribunais().get(sigla_tribunal(sigla)) or {}
    return bool(_bloco_ano(cfg, ano))


def comarca_cadastrada(sigla: str, comarca: str, ano: int) -> bool:
    cfg = _tribunais().get(sigla_tribunal(sigla)) or {}
    cc = (cfg.get('comarcas') or {}).get(_norm(comarca)) or {}
    return bool(_bloco_ano(cc, ano))


def _nacional(d: date) -> str | None:
    """Feriado nacional (fixos + Sexta-feira Santa) do motor geral, sem estadual/comarca de outra UF."""
    return F.feriado_nome(d, '', '')


def dia_util(d, tribunal: str = '', comarca: str = '') -> bool:
    """Dia util para CONTAR prazo: seg-sex, sem feriado nacional, fora da suspensao e do calendario do tribunal."""
    d = _como_data(d)
    if d is None or d.weekday() >= 5 or F.em_suspensao(d) or _nacional(d):
        return False
    return d not in feriados_tribunal(tribunal, d.year, comarca)


def motivo_nao_util(d, tribunal: str = '', comarca: str = '') -> str | None:
    d = _como_data(d)
    if d is None:
        return None
    if d.weekday() >= 5:
        return 'fim de semana'
    n = _nacional(d)
    if n:
        return n
    info = feriados_tribunal(tribunal, d.year, comarca).get(d)
    if info:
        return info[0]
    if F.em_suspensao(d):
        return 'suspensao de prazos 20/12 a 20/01 (CPC art. 220 / CLT art. 775-A)'
    return None


def proximo_dia_util(d, tribunal='', comarca='', incluir_hoje=False) -> date:
    cur = _como_data(d)
    if not incluir_hoje:
        cur += timedelta(days=1)
    while not dia_util(cur, tribunal, comarca):
        cur += timedelta(days=1)
    return cur


def dia_de_publicacao(d, tribunal: str = '', comarca: str = '') -> bool:
    """Dia util para a PUBLICACAO (Lei 11.419/2006, art. 4o, par. 3o): dia com expediente forense. A suspensao de
    PRAZOS de 07/01 a 20/01 (CPC art. 220) nao tira o expediente: a disponibilizacao de 18/01 se considera publicada
    em 19/01 e o prazo comeca em 21/01, nao em 22/01. O recesso (20/12 a 06/01) e feriado e dia do calendario do
    tribunal tiram; a 'Suspensao de prazos' do calendario (ex.: TRT2 21-23/01/2026) so tira a contagem."""
    d = _como_data(d)
    if d is None or d.weekday() >= 5 or F.em_recesso(d) or _nacional(d):
        return False
    info = feriados_tribunal(tribunal, d.year, comarca).get(d)
    return not info or _norm(info[0]).startswith('suspensao de prazos')


def proxima_publicacao(d, tribunal='', comarca='') -> date:
    cur = _como_data(d) + timedelta(days=1)
    while not dia_de_publicacao(cur, tribunal, comarca):
        cur += timedelta(days=1)
    return cur


# ---------------------------------------------------------------- ramo e fundamento
_JUIZADO = re.compile(r'juizado|\bjef\b|\bjec\b|turma recursal|procedimento do juizado')


def ramo(tribunal: str, orgao: str = '', classe: str = '') -> str:
    """trabalhista | jef | jec | federal | civel."""
    s = sigla_tribunal(tribunal)
    alvo = _norm('%s %s' % (classe, orgao))
    eh_juizado = bool(_JUIZADO.search(_norm(classe))) or (
        'turma recursal' in alvo) or (bool(re.search(r'juizado especial', _norm(orgao))) and 'adjunto' not in _norm(orgao))
    if s.startswith('TRT') or s.startswith('TST'):
        return 'trabalhista'
    if s.startswith('TRF'):
        return 'jef' if eh_juizado else 'federal'
    return 'jec' if eh_juizado else 'civel'


FUNDAMENTO = {
    'trabalhista': 'CLT art. 775 (dias uteis); suspensao 20/12-20/01 pelo art. 775-A',
    'civel': 'CPC art. 219 (dias uteis) e art. 224; suspensao 20/12-20/01 pelo art. 220',
    'federal': 'CPC art. 219 (dias uteis) e art. 224; suspensao 20/12-20/01 pelo art. 220',
    'jec': 'Lei 9.099/1995 art. 12-A (dias uteis); CPC art. 224 e art. 220 subsidiarios',
    'jef': 'Lei 10.259/2001 art. 1o c/c Lei 9.099/1995 art. 12-A (dias uteis); CPC art. 224 e art. 220 subsidiarios',
}


# ---------------------------------------------------------------- calculo
def calcular(disponibilizacao, dias: int | None, tribunal: str, orgao: str = '', classe: str = '',
             contagem: str = 'uteis', comarca: str | None = None, hoje=None) -> dict:
    """Publicacao, inicio, termo final e vencimento interno, com fundamento, feriados e avisos."""
    disp = _como_data(disponibilizacao)
    avisos: list[str] = []
    sig = sigla_tribunal(tribunal)
    r = ramo(sig, orgao, classe)
    if comarca is None:
        comarca = MP.comarca_do_orgao(orgao, sig)
    comarca = _norm(comarca)
    out = {'tribunal': sig, 'orgao': orgao, 'comarca': comarca or None, 'ramo': r,
           'fundamento': FUNDAMENTO.get(r, FUNDAMENTO['civel']), 'contagem': contagem,
           'disponibilizacao': disp.isoformat() if disp else None, 'avisos': avisos}
    if disp is None:
        out['erro'] = 'data de disponibilizacao invalida'
        return out
    if sig not in _tribunais():
        avisos.append('Tribunal %s sem calendario cadastrado: contei so feriados nacionais e a suspensao '
                      '20/12-20/01. Conferir o calendario do tribunal.' % (sig or '?'))

    publicacao = proxima_publicacao(disp, sig, comarca)
    inicio = proximo_dia_util(publicacao, sig, comarca)
    out.update(publicacao=publicacao.isoformat(), inicio_contagem=inicio.isoformat())
    if dias is None:
        out.update(dias=None, termo_final=None, vencimento_interno=None, pendente_dias=True)
        avisos.append('Prazo em dias nao identificado no texto: abrir a publicacao e definir o prazo.')
        return out
    dias = int(dias)
    if contagem == 'corridos':
        termo = inicio + timedelta(days=dias - 1)
        if not dia_util(termo, sig, comarca):
            termo = proximo_dia_util(termo, sig, comarca, incluir_hoje=True)
        avisos.append('Prazo em dias CORRIDOS (material/excecao): conferir.')
    else:
        termo, cont = inicio, 1
        while cont < dias:
            termo = proximo_dia_util(termo, sig, comarca)
            cont += 1

    # feriados e dias nao uteis atravessados (seg-sex) = transparencia para a conferencia
    pulados, anos = [], set()
    cur = disp
    while cur <= termo:
        anos.add(cur.year)
        if cur.weekday() < 5 and not dia_util(cur, sig, comarca):
            pulados.append({'data': cur.isoformat(), 'motivo': motivo_nao_util(cur, sig, comarca)})
        cur += timedelta(days=1)
    for ano in sorted(anos):
        cfg = _tribunais().get(sig) or {}
        tem_lei = bool(cfg.get('lei_fixos') or cfg.get('lei_pascoa') or cfg.get('lei_faixas'))
        if sig in _tribunais() and not calendario_carregado(sig, ano):
            if tem_lei:
                avisos.append('%s %d: aplicados so os feriados da Lei 5.010/66 (art. 62); a portaria anual do tribunal '
                              'nao foi conferida. Conferir pontos facultativos e feriados da subsecao.' % (sig, ano))
            else:
                avisos.append('%s %d: calendario anual do tribunal NAO cadastrado (so nacional + suspensao). '
                              'Cadastrar em feriados_locais.json -> TRIBUNAIS e conferir o prazo.' % (sig, ano))
        if comarca and sig in _tribunais() and not comarca_cadastrada(sig, comarca, ano):
            avisos.append('Feriados municipais de %s (%s, %d) nao cadastrados: conferir.' % (comarca.title(), sig, ano))
    if not comarca:
        avisos.append('Comarca/municipio nao identificado pelo orgao: feriado municipal nao aplicado, conferir.')
    if sig == 'TRT3' and comarca and any(p['data'].endswith('-06-04') for p in pulados):
        avisos.append('TRT3: o 05/06 (dia seguinte ao Corpus Christi municipal) so fica sem expediente com comunicacao '
                      'previa a SGP; contei como dia util.')
    if sig == 'TRF6':
        pasc = F._pascoa(termo.year)
        cinzas = pasc - timedelta(days=46)
        if disp <= cinzas <= termo:
            avisos.append('TRF6: Quarta-feira de Cinzas (%s) contada como dia util; conferir a portaria do tribunal.'
                          % cinzas.strftime('%d/%m/%Y'))
    if F.em_suspensao(disp) or F.em_suspensao(publicacao):
        avisos.append('Disponibilizacao na suspensao 20/12-20/01: a contagem so comeca depois de 20/01.')
    # CPC art. 224, par. 1o: Quarta-feira de Cinzas com expediente so a partir da tarde (TJSP 13h, TRF3 14h) e
    # contada como dia util; se for o dia do inicio ou do vencimento, protrai para o dia util seguinte.
    for d_ in dict.fromkeys((inicio, termo)):
        cinzas = F._pascoa(d_.year) - timedelta(days=46)
        if d_ == cinzas and dia_util(cinzas, sig, comarca):
            avisos.append('Quarta-feira de Cinzas (%s) e o dia do %s e foi contada como dia util: se o expediente '
                          'comecou depois da hora normal, o %s protrai para o dia util seguinte (CPC art. 224, '
                          'par. 1o). Conferir.' % (cinzas.strftime('%d/%m/%Y'),
                                                   'inicio da contagem' if d_ == inicio else 'vencimento',
                                                   'inicio' if d_ == inicio else 'vencimento'))
    if r in ('jec', 'jef') and any('suspensao' in (p['motivo'] or '') for p in pulados):
        avisos.append('Juizado: suspensao 20/12-20/01 aplicada (CPC art. 220 subsidiario); conferir.')

    interno = vencimento_interno(termo, sig, comarca)
    out.update(dias=dias, termo_final=termo.isoformat(), vencimento_interno=interno.isoformat(),
               dias_nao_uteis=pulados)
    h = _como_data(hoje) or date.today()
    if termo < h:
        avisos.append('TERMO FINAL JA PASSOU (%s): conferir imediatamente.' % termo.strftime('%d/%m/%Y'))
    elif interno < h:
        avisos.append('Vencimento interno (%s) ja passou: tratar HOJE; termo final em %s.'
                      % (interno.strftime('%d/%m/%Y'), termo.strftime('%d/%m/%Y')))
    return out


# ---------------------------------------------------------------- vencimento interno
def _cidade_escritorio() -> str:
    return _norm(env('ESC_CIDADE_ESCRITORIO') or env('ESCRITORIO_CIDADE') or CIDADE_PADRAO_ESCRITORIO)


def dia_de_expediente(d, tribunal: str = '', comarca: str = '') -> bool:
    """Dia em que o escritorio e o tribunal trabalham: seg-sex, sem feriado nacional, do tribunal, da comarca
    e da cidade do escritorio (feriado municipal cadastrado na comarca da cidade em QUALQUER tribunal de
    TRIBUNAIS: Sao Paulo -> TJSP/TRT2). A suspensao de prazos nao conta aqui."""
    d = _como_data(d)
    if d is None or d.weekday() >= 5 or _nacional(d):
        return False
    if d in feriados_tribunal(tribunal, d.year, comarca):
        return False
    cidade = _cidade_escritorio()
    if cidade:
        for sig in _tribunais():
            if d in {x for x, (_, o) in feriados_tribunal(sig, d.year, cidade).items() if o == 'comarca'}:
                return False
    return True


def vencimento_interno(termo, tribunal: str = '', comarca: str = '', dias_antes: int = DIAS_ANTES_INTERNO) -> date:
    """Termo final menos `dias_antes` dias; se cair em fim de semana ou feriado, recua para o dia util anterior."""
    d = _como_data(termo) - timedelta(days=int(dias_antes))
    while not dia_de_expediente(d, tribunal, comarca):
        d -= timedelta(days=1)
    return d


if __name__ == '__main__':
    import sys
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    for args in (('2026-11-25', 15, 'TJMG', 'Vara Civel da Comarca de Extrema'),
                 ('2026-11-25', 8, 'TRT3', '3a Vara do Trabalho de Pouso Alegre'),
                 ('2026-11-25', 15, 'TRF6', '2a Vara Civel e JEF Adjunto de Pouso Alegre')):
        r = calcular(*args, hoje='2026-11-25')
        print(args, '->', r['publicacao'], r['inicio_contagem'], 'termo', r['termo_final'],
              'interno', r['vencimento_interno'])
        for a in r['avisos']:
            print('   aviso:', a)
