"""Acrescenta no banco as colunas que faltam no funil comercial (app/whatsapp/funis.py > COLUNAS).

Por que existe: o seed_pipelines() e ADITIVO por quadro (so cria quadro que nao existe), entao um banco
que ja tem o quadro do funil nao ganha coluna nova sozinha. E coluna criada so pela tela fica fora da
ordem que o robo respeita (funis.COLUNAS).

Idempotente e conservador:
  - so INSERE coluna que falta (comparacao pelo nome exato); nao apaga, nao renomeia, nao move card;
  - a coluna nova entra logo depois da coluna anterior dela no funis.py que ja existe no quadro;
    colunas criadas pela equipe mantem a posicao relativa. So o campo `ordem` e renumerado, e so onde muda;
  - quadro que ainda nao existe e pulado (o seed cria inteiro quando o backend subir);
  - nomes ANTIGOS da base (ex.: "Consulta Agendada", "Perdido - Sem resposta", "Lead Desqualificado") nao
    sao renomeados aqui: se existirem no banco, a equipe move os cards na mao para a coluna nova.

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


def quadros_do_funil(funis):
    """Quadros que este escritorio usa (todos com COLUNAS definidas)."""
    return [pid for pid in funis.COLUNAS]


def migrar(con, funis, simular=True, log=print):
    """Aplica (ou simula) em todos os quadros do funil. Devolve {pid: [colunas criadas]}."""
    criadas = {}
    tem_tabela = con.execute("select 1 from sqlite_master where type='table' and name='wa_stages'").fetchone()
    if not tem_tabela:
        log('wa_stages nao existe neste banco (sistema novo): nada a fazer, o seed cria tudo.')
        return criadas
    for pid in quadros_do_funil(funis):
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
    pid = f.TRIAGEM
    desejadas = f.COLUNAS[pid]
    # banco herdado: sem as colunas do meio do funil (as novas); a equipe criou uma coluna no meio
    faltantes_base = [f.R1_FEITA, f.R2_AGENDADA, f.PROPOSTA]
    antigas = [c for c in desejadas if c not in faltantes_base]
    existentes = antigas[:3] + ['Coluna da equipe'] + antigas[3:]
    nova, faltando = plano_do_quadro(existentes, desejadas)
    assert faltando == faltantes_base, faltando
    assert nova.index('Coluna da equipe') == 3, nova
    assert nova.index(f.R1_FEITA) == nova.index(f.CONSULTA) + 1, nova
    assert nova.index(f.R2_AGENDADA) == nova.index(f.PARECER_EM_ELABORACAO) + 1, nova
    assert nova.index(f.PROPOSTA) == nova.index(f.R2_AGENDADA) + 1, nova
    assert plano_do_quadro(desejadas, desejadas) == (desejadas, [])

    con = sqlite3.connect(':memory:')
    con.execute('create table wa_pipelines (id integer primary key, nome text)')
    con.execute('create table wa_stages (id integer primary key, pipeline_id integer, nome varchar(80), '
                'cor varchar(20), ordem integer, descricao text not null)')
    con.execute('insert into wa_pipelines values (?,?)', (pid, f.NOME[pid]))
    for i, nome in enumerate(antigas):
        con.execute('insert into wa_stages (pipeline_id, nome, cor, ordem, descricao) values (?,?,?,?,?)',
                    (pid, nome, '#64748b', i, ''))
    mudo = lambda *_: None
    assert migrar(con, f, simular=True, log=mudo)[pid] == faltantes_base
    assert con.execute('select count(*) from wa_stages where pipeline_id=?', (pid,)).fetchone()[0] == len(antigas)
    feitas = migrar(con, f, simular=False, log=mudo)
    assert feitas[pid] == faltantes_base, feitas
    ordem = [r[0] for r in con.execute('select nome from wa_stages where pipeline_id=? order by ordem', (pid,))]
    assert [c for c in ordem if c in desejadas] == desejadas, ordem
    assert migrar(con, f, simular=False, log=mudo)[pid] == []   # idempotente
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
