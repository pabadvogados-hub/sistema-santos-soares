"""Seed da equipe inicial do escritorio. Santos & Soares: o Dr. João Pedro Silveira Soares e o titular (admin, assina
e revisa), a automacao (id 2) e o Dr. João Pedro Ferreira Santos (id 3, socio, assina e revisa).

Nenhuma senha fica no codigo: cada uma e gerada na hora e impressa UMA vez.
Os e-mails de login vem do config/.env (EQUIPE_EMAIL_TITULAR / EQUIPE_EMAIL_SOCIO)
ou dos argumentos:

    python seed_equipe.py
    python seed_equipe.py titular@dominio                 (solo: ids 1 = Dr. João Pedro Silveira Soares, 2 = automacao)
    python seed_equipe.py titular@dominio socio@dominio   (id 3 = Dr. João Pedro Ferreira Santos)
"""
import asyncio
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from dotenv import load_dotenv  # noqa: E402

from app.config import ENV_CENTRAL, ENV_LOCAL  # noqa: E402
from seed_admin import criar_ou_atualizar  # noqa: E402

for _env in (ENV_CENTRAL, ENV_LOCAL):
    if _env.exists():
        load_dotenv(_env, override=False)


def main():
    email_titular = sys.argv[1] if len(sys.argv) > 1 else os.getenv('EQUIPE_EMAIL_TITULAR', '')
    email_socio = sys.argv[2] if len(sys.argv) > 2 else os.getenv('EQUIPE_EMAIL_SOCIO', '')
    if not email_titular:
        print('Informe o e-mail da titular (argumento ou EQUIPE_EMAIL_TITULAR no config/.env).')
        sys.exit(1)
    equipe = [
        ('João Pedro Silveira Soares', email_titular, 'admin', True),
        # usuario da automacao: o motor de tarefas assina como ele (app/juridico/equipe.json, id 2).
        # Rode este seed com o banco VAZIO para os ids sairem 1 = Dr. João Pedro Soares, 2 = automacao.
        ('Assistente IA (automacao)', os.getenv('EQUIPE_EMAIL_AUTOMACAO') or 'automacao@sistema.local', 'usuario', False),
    ]
    # socio (id 3 com o banco vazio; bate com app/juridico/equipe.json)
    if email_socio:
        equipe.append(('João Pedro Ferreira Santos', email_socio, 'advogado', False))
    print('Guarde as senhas abaixo. Elas NAO ficam salvas em lugar nenhum.\n')
    for nome, email, papel, fin in equipe:
        senha = secrets.token_urlsafe(12)
        acao = asyncio.run(criar_ou_atualizar(nome, email, senha, papel=papel, financeiro=fin))
        print(f'{acao:10} {papel:9} {email:40} senha: {senha}')


if __name__ == '__main__':
    main()
