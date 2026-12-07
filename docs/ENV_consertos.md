# Variáveis de ambiente usadas pelos consertos de 01/12/2026

Consertos em rotinas já existentes (SYNC e `app/fiscal.py`). Nenhuma variável é obrigatória: sem elas a rotina
cai no padrão indicado. As que já estão no `config/.env.example` aparecem só para registrar quem passou a lê-las.

| Variável | Quem lê agora | Padrão | Para que serve |
|---|---|---|---|
| `ESC_CONFIG_ENV` | `contratacao_watcher`, `producao_watcher`, `cobranca_documentos`, `cobranca_assinatura`, `termometro_leads` | `<raiz do repo>/config/.env` | Caminho do `.env`. Antes o padrão era o `.env` de outra instalação (`C:\AUTOMAÇÕES\AUTOMACOES_PROJETO_COMPLETO_...`). |
| `ESC_TOKEN_GOOGLE` | `contratacao_watcher` | `/opt/escritorio/config/token.json`, senão `<raiz>/config/token.json` | Token do Google (Drive). Já está no `.env.example`. |
| `ZAPSIGN_ADVOGADA_NOME` | `cobranca_assinatura` (novo leitor) | vazio | Nome completo de quem assina pelo escritório no ZapSign. Não conta como cliente. **Falta no `.env.example`.** |
| `ADVOGADA_RESPONSAVEL_NOME`, `ADVOGADO_TITULAR_NOME` | `cobranca_assinatura` (novo leitor) | vazio | Também contam como signatários do escritório. Já estão no `.env.example`. |
| `ZAPSIGN_NOMES_INTERNOS` | `cobranca_assinatura` (novo leitor) | vazio | Outros nomes COMPLETOS do escritório, separados por vírgula. Nome de uma palavra só é ignorado: o robô nunca compara só pelo primeiro nome. |
| `SISTEMA_DB` | `fluxo_quentes_esc`, `termometro_tarefa` (novos leitores) | `/opt/escritorio/SISTEMA/backend/sistema_esc.db` | Caminho do banco. Antes o caminho estava escrito no código. |
| `ESCRITORIO_NOME_CURTO` / `ESCRITORIO_NOME` | `fluxo_quentes_esc`, `termometro_leads` | `Santos & Soares` | Nome usado nos textos ao lead e no prompt do termômetro. Já estão no `.env.example`. |
| `FISCAL_LOGS` | `app/fiscal.py` `esteira_parada()` (novo leitor) e `SYNC/fiscal_diario.py` | vazio = não vigia nenhuma rotina | `nome=caminho[=minutos],...` (padrão: 90 min). A lista fixa da base (logs do GR e do trabalhista de outra instalação) foi removida. Já está no `.env.example`. |
| `VENDEDORES` / `VENDEDORES_EMAILS` | `termometro_tarefa` (novo leitor, mesma regra do `relatorio_leads_aferido`) | vazio | Uma tarefa por vendedor. O id do usuário vem de `VENDEDORES_EMAILS` (`email:id:nome`) ou do usuário com o mesmo e-mail no sistema. Se não houver vendedor ou o vendedor não tiver usuário, a tarefa vai para a dona das tarefas do `equipe.json` (titular). |
| `ESC_USUARIO_<CHAVE>_ID` | `termometro_tarefa` (novo leitor) | id do `equipe.json` | Sobrescreve o id da pessoa do `equipe.json`, como em `qualidade_base`. |
