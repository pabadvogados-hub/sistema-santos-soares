# -*- coding: utf-8 -*-
"""Áreas de atuação do escritório: fonte única para o robô de atendimento, o CRM e os fluxos.

Cada área tem:
  - rotulo / quadro (ID fixo em funis.py);
  - palavras que denunciam a área na fala do cliente (sem acento, minúsculas);
  - perguntas de qualificação (o robô faz UMA por vez, no fio da conversa);
  - checklist ENXUTO de documentos para pedir ao cliente pelo WhatsApp.

O checklist jurídico completo (o que a advogada precisa para a peça) é de outro módulo,
em app/juridico/. `checklist_completo(area, assunto)` tenta usá-lo e, se ainda não existir,
devolve o enxuto daqui. Ponto de integração: ver `_checklist_juridico`.

Para ajustar perguntas ou documentos, edite AREAS abaixo: nada mais precisa mudar.
"""
import importlib
import unicodedata

FAMILIA = 'familia_sucessoes'   # carro-chefe: divórcio, inventário, planejamento sucessório, guarda, alimentos
IMOBILIARIO = 'imobiliario'     # carro-chefe: usucapião, regularização, compra e venda, distrato
CIVEL = 'civel'                 # cível e consumidor
TRABALHISTA = 'trabalhista'     # secundária
PREVIDENCIARIO = 'previdenciario'  # secundária
EMPRESA = 'empresa'          # empresa pedindo defesa trabalhista (lado do empregador); não é foco do escritório

AREAS = {
    PREVIDENCIARIO: {
        'rotulo': 'Previdenciário',
        'tag': 'PREVIDENCIARIO',
        'palavras': (
            'inss', 'aposentad', 'aposentar', 'bpc', 'loas', 'beneficio', 'auxilio doenca', 'auxilio-doenca',
            'auxilio por incapacidade', 'auxilio acidente', 'auxilio-acidente', 'pericia', 'pensao por morte',
            'pensao do meu marido', 'pensao da minha esposa', 'faleceu', 'viuva', 'viuvo', 'rural', 'roca',
            'lavoura', 'trabalhador rural', 'sitio', 'deficiencia', 'deficiente', 'autismo', 'autista',
            'cadunico', 'cad unico', 'bolsa familia', 'idoso', '65 anos', 'cnis', 'meu inss', 'invalidez',
            'incapacidade', 'afastado pelo inss', 'beneficio negado', 'indeferid', 'salario maternidade',
            'salario-maternidade', 'revisao da aposentadoria', 'tempo de contribuicao', 'carne do inss',
        ),
        'assuntos': {
            'bpc': 'BPC/LOAS (idoso ou pessoa com deficiência)',
            'incapacidade': 'Benefício por incapacidade (auxílio-doença, aposentadoria por invalidez)',
            'rural': 'Aposentadoria rural',
            'pensao': 'Pensão por morte',
            'aposentadoria': 'Aposentadoria (idade, tempo, especial)',
            'outro': 'Outro assunto do INSS',
        },
        'perguntas': {
            'bpc': [
                'Qual a idade da pessoa que precisa do benefício? Ou ela tem alguma deficiência ou doença de longa duração?',
                'Quantas pessoas moram na mesma casa e qual a renda total da família por mês, mais ou menos?',
                'A família tem cadastro no CadÚnico (aquele do CRAS) e ele está atualizado?',
                'Já pediu o benefício no INSS? Se pediu, foi negado e quando?',
            ],
            'incapacidade': [
                'Qual é o problema de saúde e desde quando ele impede você de trabalhar?',
                'Você está afastado do trabalho agora? Recebe ou já recebeu algum auxílio do INSS?',
                'Você tem laudos, exames ou atestados recentes do médico?',
                'Contribui para o INSS hoje (carteira assinada, carnê ou MEI)? Consegue ver o seu CNIS no Meu INSS?',
                'Fez perícia no INSS? Se fez, qual foi o resultado e quando?',
            ],
            'rural': [
                'Qual a sua idade?',
                'Por quantos anos trabalhou na roça e em qual cidade ou região?',
                'Trabalhava em terra própria, como meeiro, arrendatário ou como empregado?',
                'Tem algum papel dessa época: notas de produtor, contrato, declaração do sindicato, certidão com profissão de lavrador?',
            ],
            'pensao': [
                'Quem faleceu e qual era o parentesco com você? Quando foi o falecimento?',
                'A pessoa trabalhava, contribuía para o INSS ou já era aposentada?',
                'Vocês moravam juntos? Se era união estável, tem algum papel que mostre a convivência?',
                'Já pediu a pensão no INSS?',
            ],
            'aposentadoria': [
                'Qual a sua idade e mais ou menos quantos anos de contribuição você tem?',
                'Trabalhou em alguma atividade com barulho, produto químico ou outro risco à saúde?',
                'Já fez o pedido no INSS ou quer saber primeiro se já pode se aposentar?',
            ],
            'outro': [
                'Me conta um pouco mais: qual é a situação com o INSS?',
            ],
        },
        'documentos': [
            'Documento com foto (RG ou CNH) e CPF',
            'Comprovante de endereço',
            'Senha do Meu INSS ou o extrato CNIS (se tiver)',
            'Carta do INSS (se o pedido foi negado)',
            'Laudos, exames e receitas (se for por doença ou deficiência)',
        ],
    },
    TRABALHISTA: {
        'rotulo': 'Trabalhista',
        'tag': 'TRABALHISTA',
        'palavras': (
            'empresa', 'patrao', 'chefe', 'carteira assinada', 'registro', 'clt', 'demiti', 'demissao',
            'mandado embora', 'mandaram embora', 'justa causa', 'rescis', 'aviso previo', 'fgts', 'salario atrasado',
            'hora extra', 'horas extras', 'banco de horas', 'intervalo', 'acidente de trabalho', 'acidente no trabalho',
            'assedio', 'humilh', 'insalubr', 'periculos', 'sem registro', 'sem carteira', 'trabalhei', 'trabalho na',
            'trabalho no', 'trabalhava', 'acerto', 'seguro desemprego', 'seguro-desemprego', 'ferias', '13o', 'decimo terceiro',
        ),
        'assuntos': {
            'verbas': 'Verbas da saída (acerto, FGTS, multa, férias, 13º)',
            'vinculo': 'Trabalho sem carteira assinada',
            'jornada': 'Horas extras, intervalo, domingos e feriados',
            'acidente': 'Acidente ou doença do trabalho',
            'assedio': 'Assédio ou humilhação no trabalho',
            'outro': 'Outro problema do trabalho',
        },
        'perguntas': {
            '_todas': [
                'Você ainda trabalha na empresa ou já saiu? Se saiu, em que mês e ano?',
                'Como foi a saída: pediu as contas, foi mandado embora, acordo ou justa causa?',
                'Tinha carteira assinada? Se não tinha, trabalhava todo dia, com horário e recebendo salário?',
                'Quanto tempo trabalhou lá e em qual função?',
                'Qual é o principal problema, com as suas palavras?',
            ],
            'acidente': [
                'O acidente ou a doença aconteceu quando? Houve afastamento e a empresa abriu a CAT?',
                'Recebeu algum auxílio do INSS por causa disso?',
            ],
        },
        'documentos': [
            'Documento com foto (RG ou CNH) e CPF',
            'Carteira de trabalho (pode ser a digital)',
            'Comprovante de endereço',
            'Termo de rescisão e holerites (se tiver)',
            'Prints de conversas, fotos ou atestados que mostrem o que aconteceu (se tiver)',
        ],
    },
    FAMILIA: {
        'rotulo': 'Família e Sucessões',
        'tag': 'FAMILIA',
        'palavras': (
            'divorcio', 'divorciar', 'separar', 'separacao', 'uniao estavel', 'casamento', 'casad', 'conjuge',
            'marido', 'esposa', 'partilha', 'inventario', 'heranca', 'herdeiro', 'espolio', 'faleceu', 'falecid',
            'obito', 'testamento', 'planejamento sucessorio', 'planejamento patrimonial', 'holding', 'doacao',
            'usufruto', 'pensao alimenticia', 'pensao para', 'pensao do meu filho', 'pensao da minha filha',
            'alimentos', 'guarda', 'visita', 'convivencia', 'paternidade', 'dna', 'medida protetiva',
            'violencia domestica', 'maria da penha', 'agressao', 'ameaca',
        ),
        'assuntos': {
            'divorcio': 'Divórcio ou fim de união estável',
            'inventario': 'Inventário e herança',
            'planejamento': 'Planejamento sucessório e patrimonial (testamento, doação, holding)',
            'alimentos': 'Pensão alimentícia (pedir, revisar ou cobrar)',
            'guarda': 'Guarda e convivência dos filhos',
            'protetiva': 'Medida protetiva (violência doméstica)',
            'outro': 'Outro assunto de família',
        },
        'perguntas': {
            'divorcio': [
                'Vocês são casados no papel ou vivem em união estável? Desde quando e em qual regime de bens, se souber?',
                'Têm filhos menores de idade ou algum filho que dependa de vocês?',
                'Têm bens para dividir, como imóvel, carro, empresa ou dinheiro aplicado?',
                'Vocês dois estão de acordo com o divórcio e com a divisão, ou não há acordo?',
            ],
            'inventario': [
                'Quem faleceu, qual era o parentesco com você e quando foi o falecimento?',
                'A pessoa deixou bens, como imóvel, carro, dinheiro no banco ou empresa? Deixou testamento?',
                'Quantos herdeiros são? Todos são maiores de idade e estão de acordo com a divisão?',
                'Já foi aberto algum inventário, no cartório ou na Justiça?',
            ],
            'planejamento': [
                'O que você quer organizar: deixar os bens encaminhados para os filhos, proteger o patrimônio ou evitar briga no inventário?',
                'Quais bens entram nisso, mais ou menos (imóveis, empresas, aplicações)?',
                'Você é casado(a) ou vive em união estável? Tem filhos de mais de um relacionamento?',
            ],
            'alimentos': [
                'A pensão é para quem e qual a idade da criança ou das crianças?',
                'Hoje já existe pensão combinada ou decidida pelo juiz? A outra parte paga alguma coisa?',
                'Sabe se a outra parte trabalha, onde, e mais ou menos quanto ganha?',
            ],
            'guarda': [
                'Quantos filhos e qual a idade de cada um?',
                'Com quem as crianças moram hoje e como está a convivência com o outro lado?',
                'Já existe algum acordo ou decisão da Justiça sobre a guarda?',
            ],
            'protetiva': [
                'Você está em segurança agora? Se estiver em perigo, ligue 190 primeiro.',
                'O que aconteceu e quando foi a última vez? Já fez boletim de ocorrência?',
                'A pessoa mora com você ou sabe onde você mora?',
            ],
            '_todas': [
                'Me conta com calma o que está acontecendo e desde quando.',
            ],
        },
        'documentos': [
            'Documento com foto (RG ou CNH) e CPF',
            'Comprovante de endereço',
            'Certidão de casamento ou de nascimento (e a de óbito, se for inventário)',
            'Documentos dos bens: matrícula do imóvel, documento do carro, extratos (se tiver)',
        ],
    },
    IMOBILIARIO: {
        'rotulo': 'Imobiliário e Regularização',
        'tag': 'IMOBILIARIO',
        'palavras': (
            'usucapiao', 'escritura', 'matricula', 'registro de imoveis', 'cartorio', 'regularizar', 'regularizacao',
            'imovel', 'apartamento', 'terreno', 'lote', 'posse', 'contrato de gaveta', 'compra e venda',
            'comprei', 'vendi', 'vender a casa', 'comprar uma casa', 'financiamento', 'distrato', 'desistir da compra',
            'construtora', 'incorporadora', 'loteadora', 'adjudicacao', 'iptu', 'averbacao', 'reurb',
            'desmembramento', 'inquilino', 'aluguel', 'despejo', 'locacao', 'vizinho', 'condominio',
        ),
        'assuntos': {
            'usucapiao': 'Usucapião (imóvel sem escritura, posse há muitos anos)',
            'regularizacao': 'Regularização de imóvel (escritura, matrícula, averbação, contrato de gaveta)',
            'compra_venda': 'Assessoria na compra ou venda de imóvel',
            'distrato': 'Distrato ou desistência de compra (construtora, loteadora)',
            'locacao': 'Aluguel, despejo ou condomínio',
            'outro': 'Outro assunto de imóvel',
        },
        'perguntas': {
            'usucapiao': [
                'Há quanto tempo você está no imóvel e como entrou nele (comprou de alguém, herdou, ocupou)?',
                'Mora ou usa o imóvel sem ninguém reclamar durante todo esse tempo?',
                'O imóvel tem matrícula no cartório? Sabe em nome de quem está?',
                'Tem algum papel: contrato de gaveta, recibos, contas de luz e água, carnê de IPTU no seu nome?',
                'Os vizinhos de lado e de fundo conhecem você como dono(a)? Seria fácil falar com eles?',
            ],
            'regularizacao': [
                'Qual é o problema do imóvel: falta escritura, a matrícula está em nome de outra pessoa, construção não averbada?',
                'Como você adquiriu o imóvel e quando?',
                'Quem vendeu ainda está vivo e pode ser encontrado?',
            ],
            'compra_venda': [
                'Você está comprando ou vendendo? Qual o tipo de imóvel e em qual cidade?',
                'Já tem contrato ou proposta assinada? Vai ter financiamento?',
                'Quer que a advogada analise a documentação antes de fechar?',
            ],
            'distrato': [
                'Com qual empresa foi a compra e quando assinou o contrato?',
                'Quanto já pagou, mais ou menos, e por que quer desistir?',
                'A empresa já respondeu alguma coisa sobre devolução?',
            ],
            'locacao': [
                'Você é o dono do imóvel ou o inquilino?',
                'Qual o problema: atraso de aluguel, despejo, reforma, devolução do imóvel ou condomínio?',
                'Tem contrato de locação assinado?',
            ],
            '_todas': [
                'Em qual cidade e bairro fica o imóvel?',
            ],
        },
        'documentos': [
            'Documento com foto (RG ou CNH) e CPF',
            'Comprovante de endereço',
            'Matrícula ou escritura do imóvel (se tiver)',
            'Contrato de compra e venda, recibos e carnês de IPTU (se tiver)',
            'Contas de luz e água antigas no endereço do imóvel (se for usucapião)',
        ],
    },
    CIVEL: {
        'rotulo': 'Cível e Consumidor',
        'tag': 'CIVEL',
        'palavras': (
            'contrato', 'cobranca', 'consumidor', 'cobranca indevida', 'nome sujo', 'negativad',
            'serasa', 'banco', 'emprestimo', 'consignado', 'golpe', 'indenizacao', 'batida', 'acidente de carro',
            'acidente de transito', 'dano moral', 'plano de saude', 'voo', 'produto com defeito', 'loja',
        ),
        'assuntos': {
            'consumidor': 'Problema com empresa, banco ou compra (consumidor)',
            'contratos': 'Contrato ou cobrança',
            'responsabilidade': 'Indenização por dano (acidente, prejuízo)',
            'outro': 'Outro assunto cível',
        },
        'perguntas': {
            'consumidor': [
                'Qual empresa ou banco está envolvido e o que aconteceu?',
                'Quando isso aconteceu? Você já reclamou com a empresa? Tem número de protocolo?',
                'Tem comprovantes, contrato, prints ou faturas?',
            ],
            '_todas': [
                'Me conta com calma o que está acontecendo e desde quando.',
                'Em qual cidade isso aconteceu ou onde mora a outra pessoa envolvida?',
            ],
        },
        'documentos': [
            'Documento com foto (RG ou CNH) e CPF',
            'Comprovante de endereço',
            'Contrato, comprovantes, prints ou fotos do problema (se tiver)',
        ],
    },
    EMPRESA: {
        'rotulo': 'Empresa (defesa trabalhista)',
        'tag': 'EMPRESA',
        'palavras': (
            'sou empresa', 'minha empresa', 'meu funcionario', 'minha funcionaria', 'ex-funcionario',
            'ex funcionario', 'reclamacao trabalhista contra', 'recebi uma notificacao', 'fui notificad',
            'citacao', 'citado', 'audiencia marcada', 'processo contra a empresa', 'sou dono', 'sou dona',
            'cnpj', 'empregador',
        ),
        'assuntos': {'defesa': 'Defesa em reclamação trabalhista', 'preventivo': 'Orientação preventiva'},
        'perguntas': {
            '_todas': [
                'Qual o seu nome e o nome da empresa?',
                'A empresa recebeu notificação de processo? Tem audiência marcada? Qual a data?',
                'Qual era a função do ex-funcionário e quanto tempo ele trabalhou?',
            ],
        },
        'documentos': [
            'Notificação ou citação recebida (foto de todas as páginas)',
            'Contrato social ou cartão CNPJ',
            'Documentos do funcionário: ficha de registro, contracheques, controle de ponto e rescisão',
        ],
    },
}

ORDEM = (FAMILIA, IMOBILIARIO, CIVEL, TRABALHISTA, PREVIDENCIARIO, EMPRESA)


def sa(s) -> str:
    """minúscula e sem acento."""
    return ''.join(c for c in unicodedata.normalize('NFD', str(s or '').lower())
                   if unicodedata.category(c) != 'Mn')


def pontuar(texto) -> dict:
    """Quantas palavras de cada área aparecem no texto."""
    t = ' ' + ' '.join(sa(texto).split()) + ' '
    return {a: sum(1 for p in AREAS[a]['palavras'] if p in t) for a in ORDEM}


def detectar_area(texto):
    """Área mais provável pelo texto, ou None quando nada bate.

    Empresa só ganha quando o texto fala claramente de empregador; "pensão" só vira
    previdenciário quando aparece junto de morte/INSS (senão é alimentos, família)."""
    pts = pontuar(texto)
    t = sa(texto)
    if 'pensao' in t and not any(k in t for k in ('morte', 'viuv', 'inss')):
        pts[FAMILIA] += 2
    if pts[EMPRESA] and pts[EMPRESA] >= pts[TRABALHISTA]:
        return EMPRESA
    melhor = max(ORDEM, key=lambda a: pts[a])
    return melhor if pts[melhor] > 0 else None


def detectar_area_historico(historico):
    """Área pelo que o CLIENTE falou na conversa inteira."""
    txt = ' '.join(h.get('content', '') for h in (historico or []) if h.get('role') == 'user')
    return detectar_area(txt)


def rotulo(area) -> str:
    return (AREAS.get(area) or {}).get('rotulo', 'Área a definir')


def tag(area) -> str:
    return (AREAS.get(area) or {}).get('tag', '')


def area_da_tag(t):
    t = (t or '').strip().upper()
    for a, cfg in AREAS.items():
        if cfg['tag'] == t:
            return a
    return None


def documentos_enxutos(area) -> list:
    """Checklist curto para o cliente (WhatsApp). Sem área: o básico de qualquer caso."""
    cfg = AREAS.get(area)
    if not cfg:
        return ['Documento com foto (RG ou CNH) e CPF', 'Comprovante de endereço',
                'Qualquer papel, print ou foto ligado ao seu caso']
    return list(cfg['documentos'])


def texto_documentos(area) -> str:
    return '\n'.join('%d) %s' % (i, d) for i, d in enumerate(documentos_enxutos(area), 1))


# assunto da triagem -> tipo do checklist jurídico (juridico/checklists_documentos.json)
TIPO_CHECKLIST = {
    PREVIDENCIARIO: {'bpc': 'bpc_loas', 'incapacidade': 'incapacidade', 'rural': 'rural'},
    TRABALHISTA: {'verbas': 'reclamacao_verbas', 'vinculo': 'reclamacao_verbas', 'jornada': 'reclamacao_verbas',
                  'acidente': 'reclamacao_doenca_acidente', 'assedio': 'reclamacao_rescisao_indireta'},
    FAMILIA: {'divorcio': 'divorcio', 'inventario': 'inventario', 'planejamento': 'planejamento_sucessorio',
              'alimentos': 'alimentos_guarda', 'guarda': 'alimentos_guarda', 'protetiva': 'medida_protetiva'},
    IMOBILIARIO: {'usucapiao': 'usucapiao', 'regularizacao': 'regularizacao', 'compra_venda': 'compra_venda_distrato',
                  'distrato': 'compra_venda_distrato', 'locacao': 'locacao'},
    CIVEL: {'consumidor': 'consumidor', 'contratos': 'contratos', 'responsabilidade': 'responsabilidade_civil'},
    EMPRESA: {'defesa': 'defesa_empresa', 'preventivo': 'defesa_empresa', '': 'defesa_empresa'},
}


def _checklist_juridico():
    """PONTO DE INTEGRAÇÃO com o checklist jurídico completo (app/juridico/, mantido por outro módulo).

    Usa `juridico.agentes.itens_checklist(area, tipos)` (lê juridico/checklists_documentos.json).
    Se ele não existir ou falhar, devolve None e o atendimento usa o checklist enxuto daqui."""
    try:
        mod = importlib.import_module('..juridico.agentes', package=__package__)
    except Exception:
        return None
    fn = getattr(mod, 'itens_checklist', None)
    if not callable(fn):
        return None

    def checklist(area, assunto=None):
        area_ck = TRABALHISTA if area == EMPRESA else area
        tipo = TIPO_CHECKLIST.get(area, {}).get((assunto or '').lower())
        itens = fn(area_ck, [tipo] if tipo else [])
        return ['%s%s' % (i.get('nome', ''), ' (obrigatório)' if i.get('obrigatorio') else '') for i in itens]
    return checklist


def checklist_completo(area, assunto=None) -> list:
    """Checklist jurídico completo (para a equipe), com recuo para o enxuto."""
    fn = _checklist_juridico()
    if fn:
        try:
            itens = fn(area, assunto)
            if itens:
                return list(itens)
        except Exception:
            pass
    return documentos_enxutos(area)


def roteiro_qualificacao() -> str:
    """As perguntas de todas as áreas, no formato que entra no prompt do robô."""
    blocos = []
    for a in ORDEM:
        cfg = AREAS[a]
        linhas = ['%s:' % cfg['rotulo'].upper()]
        for chave, perguntas in cfg['perguntas'].items():
            nome = 'em todos os casos' if chave == '_todas' else cfg['assuntos'].get(chave, chave)
            linhas.append('  %s:' % nome)
            linhas += ['    - %s' % p for p in perguntas]
        linhas.append('  Documentos para pedir (só depois da triagem, lista curta): ' + '; '.join(cfg['documentos']))
        blocos.append('\n'.join(linhas))
    return '\n\n'.join(blocos)
