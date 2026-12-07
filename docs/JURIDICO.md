# Módulo de peças (jurídico)

Este módulo veio da base do sistema e gera minutas de peças trabalhistas e cíveis a partir dos agentes em
`SISTEMA/backend/app/juridico/`. **Não é o foco do Santos & Soares** (atuação tributária). Fica desligado para
o escritório até haver modelos próprios de peça tributária.

Quando for usar:
- Os modelos de peça e o timbrado do escritório entram na pasta de modelos do Drive (não versionar arquivos
  de cliente nem timbrado no git).
- Os agentes de peça (`juridico/agentes/`) precisam ser reescritos com a linguagem e os modelos tributários
  (contestação de execução, embargos, impugnação, recurso administrativo, pedido de transação), com revisão do sócio.
- Toda peça passa pela revisão do sócio responsável antes de sair.

Nada deste módulo deve ser publicado com "Dra. ..." ou com a cidade de outro escritório.
