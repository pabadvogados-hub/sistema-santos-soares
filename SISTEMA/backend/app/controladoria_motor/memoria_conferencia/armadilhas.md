# Armadilhas da conferência: erros conhecidos e pegadinhas

Cada item traz o erro, como reconhecer e o que fazer. São armadilhas gerais de qualquer controladoria. Os
casos reais do escritório entram aqui com o tempo (sem nome de cliente nem número de processo), com a
aprovação da advogada.

## 1. Prazo da parte contrária tratado como nosso

O despacho manda o OUTRO fazer algo e a publicação chega na nossa OAB porque somos advogados no processo.
Como reconhecer: o comando nomeia a parte ("deve a requerente", "manifeste-se o autor") e essa parte não é o
nosso cliente. O que fazer: o teste de polo da seção 2 da skill, antes de qualquer conta.

## 2. "Intimem-se as partes" lido como prazo comum ou alheio

É fórmula de quase todo despacho. Prazo COMUM só com expressão explícita ("ambas as partes", "prazo comum",
"prazo sucessivo"). Depois de sentença, significa que nós também temos prazo, para recorrer.

## 3. Publicação duplicada

O mesmo ato chega uma vez por advogado ou por parte intimada. Agrupar por processo + texto antes de conferir:
uma ficha, com os ids agrupados. A tela mostra as publicações irmãs.

## 4. Trilha MEIO que é fatal: custas e preparo

Não recolher custas e preparo no prazo é deserção (CPC art. 1.007; CLT art. 789). Trilha diz quem faz;
`fatal` diz o que acontece se falhar. A ficha marca FATAL mesmo sendo MEIO.

## 5. Aviso de sistema não é intimação

Push do PJe ou e-mail do tribunal não abre prazo. Nunca calcular data a partir do aviso: abrir os autos e medir.

## 6. Intimação eletrônica não aberta vale no 10º dia

Lei 11.419/2006, art. 5º, § 3º. Intimação sem abertura registrada entra na ficha com a data-limite do 10º dia.

## 7. Sustentação oral tem inscrição prévia com prazo próprio do tribunal

Pauta de julgamento não é só data na agenda: confirmar com a advogada se haverá sustentação, calcular a
hora-limite de inscrição pela regra do tribunal (contando feriado) e conferir o acesso ao sistema antes do
último dia. Senha nunca vai no texto da tarefa.

## 8. Disponibilização confundida com publicação

A data do DJEN é disponibilização. Trocar uma pela outra desloca tudo em um dia útil, para o lado que perde prazo.

## 9. CIÊNCIA que esconde providência

Despacho que manda expedir alvará, repartir valores, transferir, implantar ou cumprir gera providência, ainda
que o texto comece com "ciência". Ler o dispositivo antes de fechar.

## 10. A classe do processo contaminando o ato

Em processo cuja classe é "cumprimento de sentença", o gatilho pode casar com a classe e não com o dispositivo.
Ato se decide pelo dispositivo; classe e cabeçalho só orientam.

## 11. Audiência designada no mesmo despacho que abre prazo

Agendar a audiência não fecha a intimação: o prazo (defesa, documentos, rol de testemunhas) vai como linha
própria na ficha.

## 12. Sentença abre dois prazos, e a decisão dos embargos reinicia o recursal

Ficha com as duas linhas (embargos e recurso), a que vence primeiro em cima. Intimada a decisão dos embargos,
nova ficha e nova contagem do zero.

## 13. Prazo genérico da plataforma no lugar do legal

O `prazo_dias` que a plataforma manda é genérico. Vale a lei do ramo; a divergência fica anotada na ficha.

## 14. Despacho com número diferente da tabela

Com prazo legal, prevalece o MENOR. Sem prazo legal, o despacho fixa.

## 15. Prazo em dobro do lado errado

A prerrogativa pode ser do adversário (ente público). Dobrar o nosso prazo por isso é perder o prazo pela metade.

## 16. Feriado: o viés certo é não considerar

Considerar feriado o que não é ADIA o vencimento, que é o erro que perde prazo. Só entra feriado da régua
(`feriados_locais.json`); conferir o andamento oficial antes de lançar na agenda.

## 17. Polo lido de cadastro automático

Quando o polo vem de cadastro automático, olhar o nome do cliente na ficha antes de confiar; casar parte só
por semelhança de nome pode trocar cliente com adversário.

## 18. Atualização do cliente: destinatário e momento

O destinatário sai do vínculo real do processo, nunca do nome. Na dúvida sobre o momento, atualização
condicional em data marcada, com os cenários prontos.

## 19. Processo fora do cadastro

É furo de cadastro e o prazo corre do mesmo jeito: a ficha sai com PARTES e POLO como pendência e o furo é
comunicado no mesmo dia.

## 20. Recorrer não é decisão da conferência

A conferência conta os prazos, abre a análise e para. Escrever "vamos recorrer" ou "não cabe recurso" na
ficha ou na tarefa é tomar a decisão da advogada.
