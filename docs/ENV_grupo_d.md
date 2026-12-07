# Variáveis do grupo D (backups, saúde do WhatsApp/cadastro, Portal e cérebro)

Rotinas: `backup_cofre.py`, `backup_codigo.py`, `backup_rh.py`, `backup_para_drive.py`,
`backup_conferidas.py`, `aquecer_resumos.py`, `reconciliar_lid.py`, `merge_duplicatas.py` (na raiz,
como o `backup_db.sh`) e `SYNC/corrigir_cadastro_cliente.py`, `SYNC/onboarding_trilha_o.py`,
`SYNC/cerebro_indexar.py`. Horários sugeridos em `deploy/crontab_grupo_d.txt`.

Já existentes e reaproveitadas (não repetir no `.env`): `ESC_DB`/`SISTEMA_DB` (banco),
`RH_ARQUIVOS_DIR` (pasta dos documentos do RH, a mesma do `app/routers/rh.py`), `TEL_ALERTA_EQUIPE`,
`PORTAL_VIDEOS_URL`, `WHATSAPP_ESCRITORIO`, `ESCRITORIO_NOME`/`ESCRITORIO_NOME_CURTO`.

Todas as novas são opcionais: em branco, vale o padrão indicado. Para juntar ao `config/.env.example`:

```ini
# ---------- Backups fora da VPS (grupo D) ----------
# Raiz do sistema e pasta dos segredos (padrão: a pasta dos scripts e ESC_DIR/config)
ESC_DIR=
ESC_CONFIG_DIR=
# Senha do cofre: arquivo com UMA linha (openssl rand -base64 48 > config/.cofre_pass; chmod 600).
# Guardar uma cópia FORA da VPS (gerenciador de senhas): sem ela nenhum backup cifrado abre.
COFRE_PASS_FILE=
# Pasta do Drive (nome EXATO) dos pacotes cifrados: cofre, código e RH. Padrão "COFRE - backups cifrados do sistema"
COFRE_DRIVE_PASTA=
# Quantos pacotes de cada tipo ficam no Drive (padrão 14)
COFRE_MANTER=14
# Token OAuth do Google com escopo de Drive usado pelos backups (padrão ESC_CONFIG_DIR/token.json)
GOOGLE_TOKEN_BACKUP=
# backup_para_drive.py: pasta local onde o backup_db.sh grava (padrão ESC_DIR/backups), pasta do Drive
# (padrão "BACKUPS DO SISTEMA") e dias mantidos no Drive (padrão 21). Esse envio NÃO é cifrado.
BACKUP_DIR=
BACKUP_DRIVE_PASTA=
BACKUP_DRIVE_MANTER_DIAS=21
# backup_codigo.py: repositórios git que viram bundle (vírgula; padrão ESC_DIR), pastas extras que entram
# como estão (vírgula; .env, bancos e tokens são sempre excluídos), pasta local e tamanho mínimo aceito
BACKUP_CODIGO_REPOS=
BACKUP_CODIGO_EXTRAS=
BACKUP_CODIGO_LOCAL=
BACKUP_CODIGO_MIN_KB=200
# backup_rh.py: pasta local dos pacotes cifrados do RH (padrão ESC_DIR/backups/rh)
BACKUP_RH_LOCAL=
# backup_conferidas.py: pasta dos CSVs (padrão ESC_DIR/backups/conferidas) e caminho no Drive, pastas separadas por /
CONFERIDAS_BACKUP_DIR=
CONFERIDAS_DRIVE_CAMINHO=CONTROLADORIA/BACKUP INTIMAÇÕES

# ---------- Cadastro do cliente (grupo D) ----------
# corrigir_cadastro_cliente.py: WhatsApp interno avisado de cadastro duplicado (vazio = TEL_ALERTA_EQUIPE)
# e pasta do histórico antes/depois + duplicidades já avisadas (padrão: a pasta SYNC)
CADASTRO_AVISO_TEL=
CADASTRO_ESTADO_DIR=

# ---------- Portal do Cliente: trilha O, boas-vindas pós-assinatura (grupo D) ----------
# Link do portal citado no texto (vazio = texto sem link)
PORTAL_URL=
# Arquivos dos vídeos dentro de PORTAL_VIDEOS_URL (sem PORTAL_VIDEOS_URL vai só o texto)
TRILHA_O_VIDEO_BOASVINDAS=onboarding_boasvindas.mp4
TRILHA_O_VIDEO_PORTAL=onboarding_portal.mp4
# Coluna do quadro Contratação que dispara a trilha (tem que existir em app/whatsapp/funis.py)
TRILHA_O_ETAPA=Assinado

# ---------- Cérebro dos agentes (grupo D) ----------
# Pasta do cérebro: cerebro_agentes.json, extras/*.json, documentos/<area>/*.md -> cerebro.db (padrão ESC_DIR/cerebro)
CEREBRO_DIR=
```

## Antes de ligar

1. `openssl` e `git` instalados na VPS (`apt install openssl git`).
2. Criar a senha do cofre: `openssl rand -base64 48 > /opt/escritorio/config/.cofre_pass && chmod 600 /opt/escritorio/config/.cofre_pass`
   (dono `escsistema`) e guardar uma cópia fora da VPS.
3. Rodar cada backup com `--simular` (monta, cifra, abre de volta e confere; não sobe nada).
4. Restaurar um pacote: `openssl enc -d -aes-256-cbc -pbkdf2 -in ARQ.enc -out x.tar.gz -pass file:/opt/escritorio/config/.cofre_pass`.
5. `reconciliar_lid.py`, `merge_duplicatas.py` e `SYNC/corrigir_cadastro_cliente.py` simulam por padrão;
   `SYNC/onboarding_trilha_o.py` só envia com `--enviar`.
