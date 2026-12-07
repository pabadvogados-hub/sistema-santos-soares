# Sistema Santos & Soares

> **Santos & Soares Advogados** — Dr. João Pedro Soares de Oliveira Silva, OAB/RS 126.126
> (CRISTIANE DE OLIVEIRA SILVA SOCIEDADE INDIVIDUAL DE ADVOCACIA, CNPJ 55.233.303/0001-46),
> Av. Deputado Emílio Carlos, nº 188, Limão, São Paulo/SP. Equipe: Dr. João Pedro Soares (titular, admin),
> Dra. Magda e Dra. Carla. Áreas: família e sucessões, imobiliário/regularização (carro-chefe),
> cível/consumidor, trabalhista e previdenciário. Stack dela: ADVBOX, Asaas, ZapSign.
>
> Montado em 01/12/2026 a partir da versão atual do sistema-base (de 25/11/2026).
> Pendências de implantação em `docs/IMPLANTACAO_SANTOS_SOARES.md`.

Central de operação do escritório: atendimento por WhatsApp com IA, CRM de leads,
contratação com assinatura digital, cadastro de clientes e processos, controladoria
(publicações e prazos), tarefas, produção de peças no timbrado, financeiro, marketing,
RH, painel de metas e Portal do Cliente.

> Domínio de produção: `sistema.santossoares.com.br` (**A CONFIRMAR**).

## Estrutura

```
SISTEMA/
  backend/            API FastAPI (app/main_vps.py = entrada de produção)
  frontend/dist/      tela que vai para o ar (bundle + blocos .js)
  frontend/portal/    Portal do Cliente
  frontend/src_referencia/  código-fonte React antigo, só referência
  deploy/deploy.py    envio de mudanças para a VPS com trava (--puxar / --simular)
INTEGRACOES/          Google, ZapSign, Asaas, Meta, e-mail, agenda
SYNC/                 rotinas automáticas (fluxos do CRM, cobranças, vigias)
voz_ia/               ligação feita pela IA (ElevenLabs)
deploy/               instalador da VPS, systemd, nginx, crontab, Windows
config/.env.example   todas as chaves e dados do escritório (copiar para config/.env)
docs/                 COMECE_AQUI, MAPA_DO_SISTEMA, ONBOARDING
```

## Subir numa VPS nova (Ubuntu)

```bash
git clone <repositorio> /opt/escritorio
cd /opt/escritorio
cp config/.env.example config/.env && nano config/.env
bash deploy/instalar_vps.sh sistema.escritorio.adv.br email@do-escritorio
```

O instalador cria o usuário de serviço, o ambiente Python, o banco vazio, o serviço
`esc-sistema`, o nginx, o firewall e o HTTPS. As rotinas automáticas **não** são ligadas
sozinhas: veja `deploy/crontab.txt`.

Primeiro acesso:

```bash
cd /opt/escritorio/SISTEMA/backend
sudo -u escsistema ESC_CONFIG_ENV=/opt/escritorio/config/.env \
  /opt/escritorio/venv/bin/python seed_equipe.py titular@... advogada@...
```

As senhas são geradas na hora e aparecem uma única vez. Rode o `seed_equipe.py` com o banco
vazio, antes de qualquer `seed_admin.py`, para os ids (1 titular, 2 automação, 3 e 4 advogadas)
baterem com `app/juridico/equipe.json`.

Tokens do Google (`config/token*.json`) copiados depois da instalação precisam ser do usuário
de serviço, porque o backend renova e regrava o arquivo:
`chown escsistema:escsistema /opt/escritorio/config/token*.json && chmod 600 /opt/escritorio/config/token*.json`
(ou rode o instalador de novo, que faz isso).

## Rodar no Windows (teste)

Duplo clique em `deploy\windows\iniciar.bat`. Na primeira vez ele copia o
`config\.env.example`, abre para preencher e instala tudo. A tela abre em
`http://localhost:8000`.

## Mudanças depois de no ar

Sempre: `python SISTEMA/deploy/deploy.py --puxar` → mudança → `--simular` → deploy.
O script sobe só o que mudou, guarda backup na VPS e desfaz sozinho se o backend não subir.

## Segurança

- `config/.env`, banco, mídia e documentos de cliente **nunca** vão para o git (`.gitignore`).
- Em produção (`AMBIENTE=producao`) o sistema não sobe sem `JWT_SECRET`.
- A documentação da API (`/docs`) fica desligada em produção.
