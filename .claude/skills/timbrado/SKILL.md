---
name: timbrado
description: Coloca qualquer texto de peça no papel timbrado SANTOS_SOARES (Proxima Nova 12, entrelinha 1,5, recuo de 1,27 cm, títulos "I. DA ..." em negrito).
---

# timbrado

Use SEMPRE no último passo de qualquer peça. Nunca recrie o cabeçalho: o modelo oficial é
`SISTEMA/backend/app/juridico/modelos/TIMBRADO.docx`.

Como usar:
```
python .claude/skills/timbrado/montar_peca.py --texto PECA.txt --saida "PECA.docx"
```
O texto vai com um parágrafo por linha e sem markdown. O script reconhece sozinho:
- endereçamento e "Processo nº": negrito, sem recuo; "Origem:", "Agravante:", "Agravado:": sem recuo;
- título "I. DA ..." e subtítulo "IV.I - ...": negrito, com o recuo da 1ª linha;
- linha toda em caixa alta (nome da peça): centralizada em negrito;
- parágrafo entre aspas: citação recuada (1,5 cm, corpo 10, itálico);
- "Termos em que," / "Pede deferimento.": com recuo; "São Paulo, data do protocolo eletrônico.":
  centralizado; nome da advogada e "OAB/SP Nº 126.126": centralizados em negrito;
- o restante: justificado, Proxima Nova 12, entrelinha 1,5, recuo de 1,27 cm na primeira linha.
Padrão completo e origem de cada regra: `SISTEMA/backend/app/juridico/DNA_ESCRITORIO.md`.

