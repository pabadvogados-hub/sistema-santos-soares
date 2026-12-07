# -*- coding: utf-8 -*-
"""Nome antigo do robô de atendimento (era a SDR trabalhista da base). Mantido só para
compatibilidade de import: o atendimento de todas as áreas agora mora em atendente.py."""
from .atendente import *  # noqa: F401,F403
from .atendente import (NOME, ESCRITORIO, ADVOGADA, MODELO, MODELO_RESERVA, MODELO_BRIEFING,  # noqa: F401
                        gerar_resposta, responder, eh_reclamante, eh_atendimento, eh_lead_formulario,
                        parse_formulario, foi_encaminhado, gerar_briefing, gerar_briefing_fechamento)
