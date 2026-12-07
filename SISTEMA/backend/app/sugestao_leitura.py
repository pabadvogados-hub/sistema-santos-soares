"""Sugestão com leitura do processo: a triagem por IA que recebe o pacote (itens 1 e 15 do pacote de Intimações).

Na calibração, a leitura com o pacote do SYNC, a memória de conferência e as regras R1 e R2 bateu com a
conferência humana muito mais vezes que o motor por regras sozinho. Este módulo faz essa leitura para
cada publicação nova: monta o pedido (publicação + pacote + memória + regras aprovadas), chama a IA do
plano Max e devolve uma sugestão estruturada. A IA sugere; quem confere decide. Ela não calcula a data
do prazo (o motor calcula) e não cria tarefa.

Sem rede aqui: quem chama passa `perguntar_json(prompt, system) -> dict`.
"""
from __future__ import annotations

import json
from pathlib import Path

_MEMORIA_DIR = Path(__file__).parent / 'controladoria_motor' / 'memoria_conferencia'


def _escritorio():
    try:
        from .config import settings
        return settings.ESCRITORIO_NOME or 'escritório'
    except Exception:
        return 'escritório'


def _titular():
    """'Dra. Fulana (OAB/UF n)' pela juridico/equipe.json; sem cadastro, 'a advogada responsável'."""
    try:
        from .juridico import equipe as _EQ
        p = _EQ.pessoa_do_papel('titular')
    except Exception:
        p = {}
    nome = (p.get('nome') or '').strip()
    if not nome:
        return 'a advogada responsável'
    return '%s (%s)' % (nome, p['oab']) if p.get('oab') else nome


def persona():
    """Abertura do prompt das IAs da conferência, com o escritório e a titular da configuração."""
    return 'Você é a IVA, advogada sênior do %s, ao lado de %s. ' % (_escritorio(), _titular())

TRATAMENTOS = (
    'CIENCIA', 'ACOMPANHAMENTO', 'ATUALIZAR CLIENTE', 'AUDIENCIA', 'ANALISE', 'EMBARGOS DE DECLARACAO',
    'RECURSO ORDINARIO', 'RECURSO DE REVISTA', 'AGRAVO DE INSTRUMENTO', 'AGRAVO DE PETICAO', 'AGRAVO INTERNO',
    'APELACAO', 'CONTRARRAZOES', 'CONTRAMINUTA', 'MANIFESTACAO', 'MANIFESTACAO SOBRE LAUDO PERICIAL',
    'ESPECIFICACAO DE PROVAS', 'RAZOES FINAIS', 'REPLICA', 'CONTESTACAO', 'CALCULOS', 'IMPUGNACAO AOS CALCULOS',
    'PETICAO DE MEIO', 'JUNTADA DE DOCUMENTOS', 'ROL DE TESTEMUNHAS', 'ALVARA / LEVANTAMENTO',
    'PEDIDO DE EXPEDICAO DE MLE', 'PAGAMENTO', 'TENTATIVA DE ACORDO', 'DILIGENCIA', 'CONFERIR NOS AUTOS',
)
PARA_QUEM = ('nosso', 'contraria', 'ambos', 'ciencia')

REGRAS_APROVADAS = """REGRAS DA CONFERÊNCIA (padrão do sistema; as lições aprovadas pela advogada valem acima delas):
R1. Decisão monocrática de relator: sempre ANALISE com prazo de cautela (15 dias úteis no cível, 8 no trabalhista), salvo quando o próprio texto já aponta o agravo interno.
R2. Cópia endereçada à parte contrária com decisão contra nós: abre a nossa providência, salvo se a intimação dirigida a nós já gerou a tarefa (veja as publicações irmãs no pacote).
Contraminuta: somos o agravado (cabeçalho "Agravado: nosso cliente" ou "cumpra-se o art. 1.019, II") = CONTRAMINUTA, nunca interpor agravo. 8 dias no trabalhista, 15 no cível.
D1. Impugnação à sentença de liquidação: 5 dias. Contestar cálculos (art. 879, 2o, CLT): 8 dias.
D3. Manifestação sobre embargos de declaração: 5 dias quando o despacho não fixa outro.
D5. Recurso adesivo fica dentro das contrarrazões.
D6. RO da reclamada (somos a reclamada e perdemos): a primeira etapa é a decisão do cliente, recorrer ou liquidar.
D7. Petição de meio: a advogada (ou quem a equipe indicar) escreve; a controladoria protocola.
D8. Agravo de petição só quando o texto pede de forma explícita ou quando é decisão em embargos à execução ou em impugnação.
D9. Decisão contra nós: RO ou RR nosso. A parte contrária recorreu: contrarrazões. Decisão a nosso favor: ciência e acompanhar se a outra parte recorre.
D10. Audiência: diga a espécie (inicial, una, instrução, conciliação) e a data.
D11. Determinação de acordo: atualizar o cliente, proposta do cliente, tentativa pela advogada, parcelamento por último.
D13. Determinação de pagamento: atendendo o reclamante, é receita a prever (alvará e expedição do MLE); atendendo a reclamada, é fila de acordo.
Ordem para a parte contrária, perito ou secretaria não abre prazo nosso: é ciência, e o prazo da contrária só se acompanha em pagamento, depósito e obrigação com multa.
Prazo contado a partir de outro ato (por exemplo, testemunhas até 5 dias antes da audiência) não conta da publicação."""

def _sistema():
    return persona() + SISTEMA


SISTEMA = (
    "Faz a conferência das publicações como a controladoria do escritório faz: lê a publicação inteira e o pacote do "
    "processo (para quem é cada ordem, autos recentes do SYNC, documentos citados, achados e publicações irmãs), "
    "consulta a memória de conferência do escritório e aplica as regras aprovadas. Não inventa: o que não está no "
    "texto nem no pacote, você diz que precisa conferir nos autos.\n\n"
    "Escreva em português correto, frases curtas, sem travessão, sem markdown, sem asterisco.\n\n"
    "Responda SOMENTE um JSON válido, sem texto fora dele, no formato:\n"
    '{"para_quem":"nosso|contraria|ambos|ciencia","tratamento":"um dos tratamentos da lista",'
    '"ato":"o ato que a publicação exige, em poucas palavras","prazo_dias":numero_ou_null,'
    '"contagem":"uteis|corridos|null","conta_de":"publicacao|outro ato (diga qual)",'
    '"providencia":"a providência concreta para a equipe, em até três frases",'
    '"alertas":["datas de audiência ou perícia, achados, o que conferir"],"confianca":0.0,'
    '"categoria":"ciencia|manifestacao|sentenca|recurso|audiencia|despacho|outro","urgencia":"alta|media|baixa",'
    '"requer_acao":true,"resumo":"até seis frases para a ficha: o que a decisão determina, de quem é o prazo, '
    'o que cabe e por quê"}\n'
    "prazo_dias é o prazo NOSSO, em dias, pelo texto ou pela lei; null quando não há prazo nosso. "
    "confianca vai de 0 a 1: abaixo de 0,6 quando faltou ler algo nos autos."
)


def memoria(max_chars=70000) -> str:
    partes = []
    # licoes da conferencia aprovadas pela advogada: primeiro, para o corte do teto nunca levar a correcao mais recente
    try:
        from . import licoes_conferencia as _LC
        lic = _LC.texto_memoria()
    except Exception:
        lic = ''
    if lic:
        partes.append('=== LIÇÕES APROVADAS PELA ADVOGADA (valem acima dos padrões abaixo) ===\n%s' % lic)
    for nome in ('SKILL.md', 'padroes-aprendidos.md', 'armadilhas.md'):
        p = _MEMORIA_DIR / nome
        if p.exists():
            partes.append('=== %s ===\n%s' % (nome, p.read_text('utf-8')))
    return '\n\n'.join(partes)[:max_chars]


def _pacote_texto(pacote):
    if not pacote:
        return 'PACOTE DO PROCESSO: indisponível (SYNC fora). Sugira com base só na publicação e baixe a confiança.'
    linhas = ['PACOTE DO PROCESSO (leitura do SYNC):']
    if pacote.get('aviso'):
        linhas.append('Aviso: %s' % pacote['aviso'])
    linhas.append('Nosso polo no cadastro: %s' % (pacote.get('nosso_polo') or 'não informado'))
    for c in pacote.get('ordem') or []:
        linhas.append('- Ordem para %s%s: %s' % (c['destinatario'], (' (%s dias)' % c['prazo_dias']) if c.get('prazo_dias') else '',
                                                c['trecho']))
    if pacote.get('autos_recentes'):
        linhas.append('Autos recentes:')
        linhas += ['- %s %s' % (d, m) for d, m in pacote['autos_recentes']]
    for d in pacote.get('documentos') or []:
        if d.get('encontrado'):
            linhas.append('Documento citado (%s %s), %s de %s: %s' % (d['tipo'], d['ref'], d.get('nome'), d.get('data'), d.get('trecho')))
        else:
            linhas.append('Documento citado (%s %s): %s' % (d['tipo'], d['ref'], d.get('aviso')))
    for a in pacote.get('achados') or []:
        linhas.append('ACHADO (%s): %s Providência sugerida: %s' % (a['grau'], a['motivo'], a['providencia']))
    for i in pacote.get('irmas') or []:
        linhas.append('Publicação irmã: %s' % (i if isinstance(i, str) else json.dumps(i, ensure_ascii=False)))
    for r in pacote.get('regras') or []:
        linhas.append('Regra do motor: %s' % r)
    return '\n'.join(linhas)


def montar_prompt(intimacao, titularidade, pacote, motor=None, mem=None, max_teor=9000) -> str:
    tit = titularidade or {}
    teor = intimacao.get('texto') or intimacao.get('resumo') or ''
    if len(teor) > max_teor:
        teor = teor[:3000] + '\n[... trecho do meio omitido ...]\n' + teor[-(max_teor - 3000):]
    motor_txt = ''
    if motor:
        motor_txt = 'Classificação do motor por regras (pode estar errada, confira): ato %s, titularidade %s, %s dias.' % (
            motor.get('ato'), motor.get('titularidade'), motor.get('dias'))
    return '\n\n'.join(x for x in (
        'MEMÓRIA DE CONFERÊNCIA DO ESCRITÓRIO:\n' + (mem if mem is not None else memoria()),
        REGRAS_APROVADAS,
        'TRATAMENTOS POSSÍVEIS (use exatamente um destes nomes): ' + ', '.join(TRATAMENTOS),
        'PUBLICAÇÃO: processo %s, tribunal %s, órgão %s, disponibilizada em %s.' % (
            intimacao.get('processo'), intimacao.get('tribunal'), intimacao.get('orgao'), str(intimacao.get('data') or '')[:10]),
        'Nosso cliente: %s (polo %s). Parte adversa: %s.' % (tit.get('cliente') or 'não identificado',
                                                             tit.get('nosso_polo') or 'não informado',
                                                             tit.get('parte_adversa') or 'não informada'),
        motor_txt,
        _pacote_texto(pacote),
        'TEOR DA PUBLICAÇÃO:\n' + teor,
    ) if x)


def interpretar(resp) -> dict | None:
    """Normaliza a resposta da IA. Tratamento fora da lista vira CONFERIR NOS AUTOS, com a confiança baixa."""
    if not isinstance(resp, dict):
        return None
    t = str(resp.get('tratamento') or '').strip().upper()
    fora = t not in TRATAMENTOS
    pq = str(resp.get('para_quem') or '').strip().lower()
    try:
        conf = max(0.0, min(1.0, float(resp.get('confianca') or 0)))
    except (TypeError, ValueError):
        conf = 0.0
    dias = resp.get('prazo_dias')
    dias = dias if isinstance(dias, int) and 0 < dias <= 365 else None
    return {
        'para_quem': pq if pq in PARA_QUEM else 'ciencia',
        'tratamento': 'CONFERIR NOS AUTOS' if fora else t,
        'tratamento_original': t if fora else None,
        'ato': str(resp.get('ato') or '')[:200],
        'prazo_dias': dias,
        'contagem': resp.get('contagem') if resp.get('contagem') in ('uteis', 'corridos') else None,
        'conta_de': str(resp.get('conta_de') or 'publicacao')[:120],
        'providencia': str(resp.get('providencia') or '')[:700],
        'alertas': [str(a)[:300] for a in (resp.get('alertas') or []) if a][:6],
        'confianca': min(conf, 0.5) if fora else conf,
        'categoria': resp.get('categoria') if resp.get('categoria') in (
            'ciencia', 'manifestacao', 'sentenca', 'recurso', 'audiencia', 'despacho', 'outro') else 'outro',
        'urgencia': resp.get('urgencia') if resp.get('urgencia') in ('alta', 'media', 'baixa') else 'media',
        'requer_acao': bool(resp.get('requer_acao')),
        'resumo': str(resp.get('resumo') or '')[:1200],
    }


def sugerir(intimacao, titularidade, pacote, perguntar_json, motor=None, mem=None):
    """Chama a IA e devolve a sugestão normalizada, ou None quando a IA não respondeu."""
    try:
        resp = perguntar_json(montar_prompt(intimacao, titularidade, pacote, motor, mem), _sistema())
    except Exception:
        return None
    return interpretar(resp)
