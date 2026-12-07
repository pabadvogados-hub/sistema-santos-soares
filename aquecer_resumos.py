#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gera com antecedencia os resumos de IA dos processos do Portal do Cliente.

Sem isso, o PRIMEIRO cliente que abre um processo espera varios segundos (duas chamadas de IA).
Com isso, abre na hora, e a IA e paga uma vez so, aqui, fora do horario de atendimento.

O cache (tabela portal_resumo_ia) tem a data do ultimo andamento na chave: rodar de novo NAO refaz
o que nao mudou, so gasta token em processo que andou. Rodar semanalmente, de madrugada.

    python aquecer_resumos.py --simular          lista o que seria aquecido (sem IA, sem consulta externa)
    python aquecer_resumos.py --limite 5         amostra valendo
    python aquecer_resumos.py                    tudo

Variaveis: ESC_DB/SISTEMA_DB (banco). A chave de IA e a do proprio portal (app/portal/resumo.py).
"""
import argparse
import os
import sys
import time

RAIZ = os.path.abspath(os.getenv('ESC_DIR') or os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'SISTEMA', 'backend'))
from app.portal import dados  # noqa: E402

DB = os.getenv('ESC_DB') or os.getenv('SISTEMA_DB')
if DB:
    dados.DB_PATH = DB          # dados._con() le o modulo na hora: o resto do portal segue o mesmo banco

from app.portal import resumo, traducao  # noqa: E402


def processos_do_portal():
    """Todo processo que algum cliente consegue abrir hoje (mesma regra de acesso do portal)."""
    vistos, saida = set(), []
    with dados._con() as con:
        linhas = [dict(r) for r in con.execute(
            "SELECT id, nome, documento, email, celular, telefone FROM jur_clientes "
            "WHERE documento IS NOT NULL AND TRIM(documento) <> ''")]
    for c in linhas:
        doc = dados.so_digitos(c['documento'])
        if not dados.documento_valido(doc):
            continue
        cli = {'id': c['id'], 'nome': c['nome'], 'cpf': doc, 'documento': doc, 'email': c['email'] or '',
               'celular': dados.so_digitos(c['celular'] or c['telefone'] or '')}
        for p in dados.processos_do_cliente(cli):
            if p['numero'] in vistos:
                continue
            vistos.add(p['numero'])
            saida.append(p)
    return saida


def ja_em_cache(numeros):
    try:
        with dados._con() as con:
            return {r[0] for r in con.execute('SELECT DISTINCT numero FROM portal_resumo_ia')} & set(numeros)
    except Exception:
        return set()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--simular', action='store_true', help='so lista; nao chama IA nem o servico de andamentos')
    ap.add_argument('--limite', type=int, default=None)
    a = ap.parse_args()

    inicio = time.time()
    lista = processos_do_portal()
    if a.limite:
        lista = lista[:a.limite]
    if a.simular:
        cache = ja_em_cache([p['numero'] for p in lista])
        print(f'[SIMULACAO] {len(lista)} processo(s) do portal; {len(cache)} ja com algum resumo em cache')
        for i, p in enumerate(lista, 1):
            j = traducao.jornada(p['etapa'], p['grupo'], p['classe'], p.get('baixado'))
            print(f"{i:3d} {p['numero']}  passo {j['passo']} {j['titulo'][:18]:20} "
                  f"{'cache' if p['numero'] in cache else 'aqueceria'}{'  (monitorado)' if p['monitorado'] else ''}")
        print('nenhuma chamada de IA feita.')
        return

    antes = resumo.custo_ate_agora()
    print(f'aquecendo {len(lista)} processos do portal\n')
    feitos = pulados = falhos = 0
    for i, p in enumerate(lista, 1):
        num = p['numero']
        try:
            esp = resumo.espelho(num, p['monitorado'])
            if not esp['eventos'] and esp['fonte'] in ('segredo', 'nenhuma'):
                pulados += 1
                print(f'{i:3d}/{len(lista)} {num}  sem dados ({esp["fonte"]})')
                continue
            rc = resumo.resumo_caso(num, esp['capa'], p['etapa'], esp['eventos'])
            primeiro = next((e for e in esp['eventos'] if e.get('descricao') or e.get('nome')), None)
            rm = resumo.resumo_movimentacao(num, primeiro)
            j = traducao.jornada(p['etapa'], p['grupo'], p['classe'], p.get('baixado'))
            feitos += 1
            print(f'{i:3d}/{len(lista)} {num}  passo {j["passo"]} {j["titulo"][:16]:18} '
                  f'{"ok" if (rc and rm) else "parcial"}')
        except Exception as e:
            falhos += 1
            print(f'{i:3d}/{len(lista)} {num}  FALHOU: {type(e).__name__} {str(e)[:70]}')
    depois = resumo.custo_ate_agora()
    print('\n' + '=' * 60)
    print(f'processos: {feitos} aquecidos | {pulados} sem dados | {falhos} falharam')
    print(f'resumos novos nesta rodada: {depois["resumos"] - antes["resumos"]}')
    print(f'custo desta rodada: US$ {depois["custo_usd"] - antes["custo_usd"]:.4f} '
          f'(acumulado: US$ {depois["custo_usd"]:.4f})')
    print(f'modelo: {depois["modelo"]} | tempo: {time.time() - inicio:.0f}s')


if __name__ == '__main__':
    main()
