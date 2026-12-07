# Sistema Santos & Soares — o que a Dr. João Pedro Soares precisa providenciar

O sistema roda num servidor só do escritório (VPS), no endereço do próprio domínio.
São três passos rápidos. Depois disso, nós instalamos tudo.

## 1. Contratar o servidor (VPS) — cerca de 10 minutos

1. Acesse **hostinger.com.br** e escolha **VPS** → plano **KVM 2** (2 vCPU, 8 GB de RAM).
2. Cadastre-se com o e-mail e o CNPJ do escritório (a conta e a cobrança ficam no seu nome).
3. Na configuração do servidor, escolha:
   - **Sistema operacional:** Ubuntu 24.04 (sem painel).
   - **Localização:** Brasil (São Paulo), se houver.
   - **Senha do root:** crie uma senha forte e guarde.
4. Ao terminar, a Hostinger mostra o **endereço IP** do servidor (quatro números, como 123.45.67.89).

**Mande para nós:** o **IP** e a **senha do root**, por um canal privado. Depois da instalação,
trocamos o acesso por chave e a senha deixa de valer.

## 2. Apontar o endereço do sistema — cerca de 5 minutos

O sistema vai ficar em **sistema.oliveiracordeiro.com.br**.

Quem cuida do domínio oliveiracordeiro.com.br (Registro.br, Hostinger, GoDaddy ou o
técnico do site) precisa criar este registro no DNS:

| Tipo | Nome | Valor | TTL |
|---|---|---|---|
| A | sistema | *IP do servidor do passo 1* | 3600 |

Não mexa nos registros de e-mail (MX) nem no site: só acrescente esta linha.

## 3. Conta da D-API (WhatsApp do sistema) — cerca de 5 minutos

O WhatsApp do escritório se liga ao sistema pela D-API.

1. Crie uma conta em **d-api.cloud** com o e-mail do escritório.
2. Assine o plano de **1 número** (cerca de R$ 60 por mês). A cobrança fica no seu nome.
3. Não precisa configurar nada. No dia da implantação criamos a conexão e lemos o QR Code juntos.

## 4. No dia da implantação, com a Dra. em mãos

- **Celular do WhatsApp do escritório e acesso à conta da D-API:** vamos ler um QR Code, como no WhatsApp Web.
- **Login do Google do escritório:** para ligar Agenda, Drive e Gmail ao sistema.
- **Asaas:** em Integrações → API, gerar a chave de API.
- **ZapSign:** em Configurações → API, copiar o token.
- **E-mails da Dra. Magda e da Dra. Carla:** para criar os acessos delas.

Pronto: o sistema fica no ar em sistema.oliveiracordeiro.com.br, com HTTPS, e cada pessoa da
equipe recebe o seu login.
