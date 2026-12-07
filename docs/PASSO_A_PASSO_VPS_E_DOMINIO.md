# Servidor (VPS) e domínio: o que providenciar

O sistema roda num servidor próprio do escritório (VPS), em um domínio do escritório. Não há domínio definido
ainda: a escolha é pendência para os sócios.

## 1. Contratar o servidor (VPS)
Sugestão de porte: 2 vCPU e 8 GB de RAM, Ubuntu 24.04 (sem painel). Cadastrar a conta com o e-mail e o CNPJ do escritório
(a conta e a cobrança ficam em nome do escritório). Guardar a senha do root e o IP do servidor.
Mandar o IP e a senha por canal privado; depois da instalação o acesso passa a ser por chave.

## 2. Apontar o domínio
Escolher o endereço (exemplo: `sistema.<dominio-do-escritorio>`). Quem cuida do DNS cria um registro do tipo A
apontando para o IP do servidor. Não mexer nos registros de e-mail (MX) nem no site.

## 3. Conta do WhatsApp (D-API)
O WhatsApp do escritório se liga ao sistema pela D-API: conta com o e-mail do escritório e plano de 1 número.
Na implantação, lê-se o QR Code juntos.

## 4. No dia da implantação
- Celular do WhatsApp do escritório e acesso à conta da D-API (QR Code).
- Login do Google do escritório (Agenda, Drive e Gmail).
- Asaas: chave de API. ZapSign: token de API.
- E-mails dos dois sócios, para criar os acessos.
