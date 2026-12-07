"""Cria nas QUADROS DAS AREAS de um banco que ja subiu as colunas novas do funil comercial (POP da
Santos & Soares, 01/12/2026): "Aguardando Pagamento", "Reuniao com Especialista", "Perdido - Nao agendou"
e "Perdido - Nao pagou a consulta" (lista completa em app/whatsapp/funis.py > COLUNAS).

Por que existe: o seed_pipelines() e ADITIVO por quadro (so cria quadro que nao existe), entao um banco
que ja tem os quadros 40 a 44 nao ganha coluna nova sozinho. E coluna criada so pela tela fica fora da
ordem que o robo respeita (funis.COLUNAS).

Idempotente e conservador:
  - so INSERE coluna que falta (comparacao pelo nome exato); nao apaga, nao renomeia, nao move card;
  - a coluna nova entra logo depois da coluna anterior dela no funis.py que ja existe no quadro
    (ex.: "Aguardando Pagamento" depois de "Consulta Agendada"); colunas criadas pela equipe mantem a
    posicao relativa. So o campo `ordem` e renumerado, e so onde muda;
  - quadro que ainda nao existe e pulado (o seed cria inteiro quando o backend subir);
  - Empresas (30) nao tem funil de consulta: fica de fora.

Uso (na VPS, de preferencia fora do horario; nao precisa parar o servico):
    python migrar_colunas_funil.py --simular            # mostra o que faria, nao grava
    python migrar_colunas_funil.py                      # grava
    python migrar_colunas_funil.py --db /caminho/sistema_esc.db
Banco padrao: SISTEMA_DB do ambiente, senao sistema_esc.db ao lado deste arquivo.
"""
import argparse
import importlib.util
import os
import sqlite3
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent

# mesma paleta do seed (routers/atendimento.py > CORES): coluna nova nasce com a cor que o seed daria
CORES = ['#64748b', '#2563eb', '#4f46e5', '#9333ea', '#b8860b', '#1e8e5a', '#0d9488', '#c0392b']


def _funis():
    """Carrega app/whatsapp/funis.py direto do arquivo (sem importar o pacote app, que puxa o backend todo)."""
    caminho = AQUI / 'app' / 'whatsapp' / 'funis.py'
    spec = importlib.util.spec_from_file_location('funis_migracao', str(caminho))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def plano_do_quadro(existentes, desejadas):
    """existentes: nomes na ordem atual do quadro; desejadas: funis.COLUNAS[pid].
    Devolve (nova_ordem, faltando). Cada coluna que falta entra logo depois da anterior dela (na lista
    desejada) que ja esta no quadro; sem anterior, entra no comeco."""
    nova = list(existentes)
    faltando = []
    for i, nome in enumerate(desejadas):
        if nome in nova:
            continue
        pos = 0
        for anterior in reversed(desejadas[:i]):
            if anterior in nova:
                pos = nova.index(anterior) + 1
                break
        nova.insert(pos, nome)
        faltando.append(nome)
    return nova, faltando


def migrar(con, funis, simular=True, log=print):
    """Aplica (ou simula) em todos os quadros das areas. Devolve {pid: [colunas criadas]}."""
    criadas = {}
    tem_tabela = con.execute("select 1 from sqlite_master where type='table' and name='wa_stages'").fetchone()
    if not tem_tabela:
        log('wa_stages nao existe neste banco (sistema novo): nada a fazer, o seed cria tudo.')
        return criadas
    quadros = [pid for pid in funis.QUADROS_AREA if pid != funis.EMPRESAS]
    for pid in quadros:
        if not con.execute('select 1 from wa_pipelines where id=?', (pid,)).fetchone():
            log('quadro %s (%s): nao existe, pulado (o seed cria inteiro)' % (pid, funis.NOME.get(pid, '?')))
            continue
        rows = con.execute('select id, nome, ordem from wa_stages where pipeline_id=? order by ordem, id',
                           (pid,)).fetchall()
        existentes = [r[1] for r in rows]
        desejadas = funis.COLUNAS[pid]
        nova, faltando = plano_do_quadro(existentes, desejadas)
        criadas[pid] = faltando
        if not faltando:
            log('quadro %s (%s): ja tem todas as colunas' % (pid, funis.NOME.get(pid, '?')))
            continue
        log('quadro %s (%s): criar %s' % (pid, funis.NOME.get(pid, '?'), ', '.join('"%s"' % f for f in faltando)))
        if simular:
            log('   ordem final: %s' % ' | '.join(nova))
            continue
        for nome in faltando:
            si = desejadas.index(nome)
            # descricao e NOT NULL no modelo (Mapped[str]): passa '' explicito
            con.execute('insert into wa_stages (pipeline_id, nome, cor, ordem, descricao) values (?,?,?,?,?)',
                        (pid, nome, CORES[si % len(CORES)], 0, ''))
        atual = {r[1]: r[2] for r in rows}
        for i, nome in enumerate(nova):
            if nome in faltando or atual.get(nome) != i:
                con.execute('update wa_stages set ordem=? where pipeline_id=? and nome=?', (i, pid, nome))
    if not simular:
        con.commit()
    return criadas


def _bateria():
    """Autoteste sem banco real: plano de insercao e idempotencia num sqlite em memoria."""
    f = _funis()
    pid = f.FAMILIA
    antigas = [c for c in f.COLUNAS[pid] if c not in (f.AGUARDANDO_PAGAMENTO, f.REUNIAO_ESPECIALISTA,
                                                     f.PERDIDO_NAO_AGENDOU, f.PERDIDO_NAO_PAGOU)]
    # coluna da equipe no meio e uma das novas criada a mao fora do lugar: as duas ficam onde estao
    existentes = antigas[:4] + ['Coluna da equipe'] + antigas[4:] + [f.AGUARDANDO_PAGAMENTO]
    nova, faltando = plano_do_quadro(existentes, f.COLUNAS[pid])
    assert faltando == [f.REUNIAO_ESPECIALISTA, f.PERDIDO_NAO_AGENDOU, f.PERDIDO_NAO_PAGOU], faltando
    assert nova.index('Coluna da equipe') == nova.index(f.CONSULTA) + 1, nova
    assert nova.index(f.PERDIDO_NAO_AGENDOU) == nova.index(f.PERDIDO_SEM_RESPOSTA) + 1, nova
    assert nova.index(f.PERDIDO_NAO_PAGOU) == nova.index(f.PERDIDO_NAO_AGENDOU) + 1, nova
    # a criada a mao fica onde a equipe pos; a que falta segue logo depois dela
    assert nova.index(f.REUNIAO_ESPECIALISTA) == nova.index(f.AGUARDANDO_PAGAMENTO) + 1, nova
    assert plano_do_quadro(f.COLUNAS[pid], f.COLUNAS[pid]) == (f.COLUNAS[pid], [])

    con = sqlite3.connect(':memory:')
    con.execute('create table wa_pipelines (id integer primary key, nome text)')
    con.execute('create table wa_stages (id integer primary key, pipeline_id integer, nome varchar(80), '
                'cor varchar(20), ordem integer, descricao text not null)')
    velho = [c for c in f._FUNIL_AREA if c not in (f.AGUARDANDO_PAGAMENTO, f.REUNIAO_ESPECIALISTA,
                                                   f.PERDIDO_NAO_AGENDOU, f.PERDIDO_NAO_PAGOU)]
    for q in (f.FAMILIA, f.TRABALHISTA):            # so dois quadros existem; os outros sao pulados
        con.execute('insert into wa_pipelines values (?,?)', (q, f.NOME[q]))
        for i, nome in enumerate(velho):
            con.execute('insert into wa_stages (pipeline_id, nome, cor, ordem, descricao) values (?,?,?,?,?)',
                        (q, nome, '#64748b', i, ''))
    mudo = lambda *_: None
    assert migrar(con, f, simular=True, log=mudo)[f.TRABALHISTA]
    assert con.execute('select count(*) from wa_stages where pipeline_id=?', (f.TRABALHISTA,)).fetchone()[0] == len(velho)
    feitas = migrar(con, f, simular=False, log=mudo)
    assert set(feitas) == {f.FAMILIA, f.TRABALHISTA}, feitas
    ordem = [r[0] for r in con.execute('select nome from wa_stages where pipeline_id=? order by ordem',
                                       (f.TRABALHISTA,))]
    assert ordem == f.COLUNAS[f.TRABALHISTA], ordem
    fam = [r[0] for r in con.execute('select nome from wa_stages where pipeline_id=? order by ordem', (f.FAMILIA,))]
    assert [c for c in fam if c in f.COLUNAS[f.FAMILIA]] == [c for c in f.COLUNAS[f.FAMILIA] if c in fam]
    assert migrar(con, f, simular=False, log=mudo) == {f.FAMILIA: [], f.TRABALHISTA: []}   # idempotente
    print('migrar_colunas_funil: bateria OK')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--db', default=os.getenv('SISTEMA_DB') or str(AQUI / 'sistema_esc.db'))
    ap.add_argument('--simular', action='store_true', help='so mostra o que faria')
    ap.add_argument('--bateria', action='store_true', help='autoteste (nao toca em banco real)')
    a = ap.parse_args()
    if a.bateria:
        _bateria()
        return
    if not os.path.exists(a.db):
        print('banco nao encontrado: %s' % a.db)
        sys.exit(1)
    print('banco: %s%s' % (a.db, '  (SIMULACAO, nada sera gravado)' if a.simular else ''))
    con = sqlite3.connect(a.db, timeout=30)
    con.execute('pragma busy_timeout=15000')
    try:
        criadas = migrar(con, _funis(), simular=a.simular)
    finally:
        con.close()
    total = sum(len(v) for v in criadas.values())
    print('%s %d coluna(s).' % ('criaria' if a.simular else 'criou', total))


if __name__ == '__main__':
    main()
