/* Configuracao do escritorio para a tela (carregada antes de tudo no index.html).
   Edite aqui quem e admin e quem e da equipe comercial; nada disso fica fixo no codigo.
   - admins: e-mails de login de quem ve tudo (CRM de todos, video gravado em teste etc.)
   - vendedores: equipe comercial. "nome" aparece nas metas e comissoes, "apelido" na saudacao,
     "email" e o login no sistema, "ramal" e o usuario do ramal na Telefonia (se houver).
   Santos & Soares Advogados: os dois socios sao admin e atendem o comercial ate haver SDR. */
window.ESC_CONFIG = {
  escritorio: "Santos & Soares Advogados",
  cidade: "Porto Alegre/RS",
  admins: ["soares@santosesoares.com", "santos@santosesoares.com"],
  vendedores: [
    { nome: "Dr. João Pedro Silveira Soares", apelido: "Soares", email: "soares@santosesoares.com" },
    { nome: "Dr. João Pedro Ferreira Santos", apelido: "Santos", email: "santos@santosesoares.com" }
  ],
  ramais_admin: ["titular"],
  video_gravado_teste: [],  /* vazio = vale para os admins */
  financeiro_ids: [1, 3]    /* ids de usuario que veem o bloco financeiro da tarefa (1 = Dr. Soares, 3 = Dr. Santos) */
};
