"""Modulo Tributario do Santos & Soares (nucleo tributario: Raio-X por CNPJ, e-CAC, CAPAG).

Camadas:
  util.py        CNPJ (so digitos e digito verificador)
  banco.py       tabelas trib_consultas, trib_cache, trib_gastos
  infosimples.py consultas pagas (PGFN, CND, FGTS, caixa postal) com teto de gasto e modo simulado
  integra.py     e-CAC oficial via Integra Contador (SERPRO): SITFIS em PDF, parcelamentos, procuracao
  capag.py       avaliador da CAPAG (funcao pura: dict -> dict)
  raiox.py       orquestra o Raio-X (cadastro, PGFN, certidoes, analise por IA ou regras)
  cliente.py     coleta do cliente com procuracao (e-CAC)

Somente consulta: nenhum modulo escreve em sistemas externos.
"""
