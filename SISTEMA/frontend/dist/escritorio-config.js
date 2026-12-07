/* Configuracao do escritorio para a tela (carregada antes de tudo no index.html).
   Edite aqui quem e admin e quem e da equipe comercial; nada disso fica fixo no codigo.
   - admins: e-mails de login de quem ve tudo (CRM de todos, video gravado em teste etc.)
   - vendedores: equipe comercial. "nome" aparece nas metas e comissoes, "apelido" na saudacao,
     "email" e o login no sistema, "ramal" e o usuario do ramal na Telefonia (se houver).
   Santos & Soares Advogados: a Dr. João Pedro Soares e admin; Dra. Magda e Dra. Carla fazem consulta (preencher os e-mails). */
window.ESC_CONFIG = {
  escritorio: "Santos & Soares Advogados",
  cidade: "São Paulo/SP",
  admins: ["juridico@oliveiracordeiro.com.br"],
  vendedores: [
    { nome: "Dr. João Pedro Silveira Soares", apelido: "Cris", email: "juridico@oliveiracordeiro.com.br" }
  ],
  ramais_admin: ["titular"],
  video_gravado_teste: [],  /* vazio = vale para os admins */
  financeiro_ids: [1]       /* ids de usuario que veem o bloco financeiro da tarefa (1 = Dr. João Pedro Soares) */
};
