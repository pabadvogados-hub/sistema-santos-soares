"""Seed da equipe inicial do escritorio. Santos & Soares: a Dr. João Pedro Soares e a titular (admin, assina
e revisa), o 2o usuario e a automacao, e as advogadas Dra. Magda (id 3) e Dra. Carla (id 4).

Nenhuma senha fica no codigo: cada uma e gerada na hora e impressa UMA vez.
Os e-mails de login vem do config/.env (EQUIPE_EMAIL_TITULAR / EQUIPE_EMAIL_ADVOGADA)
(e EQUIPE_EMAIL_MAGDA / EQUIPE_EMAIL_CARLA) ou dos argumentos:

    python seed_equipe.py
    python seed_equipe.py titular@dominio                 (solo: ids 1 = Dr. João Pedro Soares, 2 = automacao)
    python seed_equipe.py titular@dominio magda@dominio carla@dominio   (ids 3 = Dra. Magda, 4 = Dra. Carla)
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
    email_magda = sys.argv[2] if len(sys.argv) > 2 else (os.getenv('EQUIPE_EMAIL_MAGDA') or os.getenv('EQUIPE_EMAIL_ADVOGADA', ''))
    email_carla = sys.argv[3] if len(sys.argv) > 3 else os.getenv('EQUIPE_EMAIL_CARLA', '')
    if not email_titular:
        print('Informe o e-mail da titular (argumento ou EQUIPE_EMAIL_TITULAR no config/.env).')
        sys.exit(1)
    equipe = [
        ('João Pedro Silveira Soares', email_titular, 'admin', True),
        # usuario da automacao: o motor de tarefas assina como ele (app/juridico/equipe.json, id 2).
        # Rode este seed com o banco VAZIO para os ids sairem 1 = Dr. João Pedro Soares, 2 = automacao.
        ('Assistente IA (automacao)', os.getenv('EQUIPE_EMAIL_AUTOMACAO') or 'automacao@sistema.local', 'usuario', False),
    ]
    # advogadas da equipe (ids 3 e 4 com o banco vazio; batem com app/juridico/equipe.json)
    if email_magda:
        equipe.append(('Magda', email_magda, 'advogado', False))
    if email_carla:
        equipe.append(('Carla', email_carla, 'advogado', False))
    print('Guarde as senhas abaixo. Elas NAO ficam salvas em lugar nenhum.\n')
    for nome, email, papel, fin in equipe:
        senha = secrets.token_urlsafe(12)
        acao = asyncio.run(criar_ou_atualizar(nome, email, senha, papel=papel, financeiro=fin))
        print(f'{acao:10} {papel:9} {email:40} senha: {senha}')


if __name__ == '__main__':
    main()
