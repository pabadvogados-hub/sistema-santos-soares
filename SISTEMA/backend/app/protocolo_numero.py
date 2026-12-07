# -*- coding: utf-8 -*-
"""O número do processo entra quando o protocolo da inicial é concluído.

POR QUE ESTE MÓDULO EXISTE
A esteira pode parar entre "Distribuicao" e "Distribuida" porque a saída dessa coluna
depende do número do processo, e o número precisa estar no campo que o robô lê (e não só
escrito na descrição ou no título de uma tarefa).

Quem distribuiu tem o número na mão naquele instante. É nesse momento que o sistema pede.

AS QUATRO REGRAS
- D1: só protocolo de INICIAL exige. Reconhece-se pelo processo vinculado estar sem número.
- D2: vale para todos, inclusive automação. Nem robô conclui sem o número.
- D3: número que já existe em outro processo é recusado, dizendo onde ele está.
- D4: nas tarefas antigas, o número escrito no texto pode ser gravado quando a linha diz
  que houve distribuição.
"""
import re
import sqlite3
import time

TIPO_PROTOCOLO = 'PROTOCOLO'
FASE_PROTOCOLADA = 'AÇÃO PROTOCOLADA/INICIADA'

RE_CNJ = re.compile(r'^\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}$')
RE_CNJ_NO_TEXTO = re.compile(r'\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}')

# As palavras que, na MESMA linha do número, dizem que aquele número é do caso e não um
# precedente citado. A linha é a unidade porque separa o caso distribuído de uma
# tarefa que só cita um julgado.
PALAVRAS_DE_DISTRIBUICAO = ('distribu', 'protocolad', 'autuad')

MOTIVO_MINIMO = 12          # "ok" não explica nada a quem ler isso em março


class FaltaNumero(ValueError):
    """Protocolo de inicial sem número e sem motivo escrito."""


class NumeroInvalido(ValueError):
    """Número fora do padrão CNJ."""


class NumeroDuplicado(ValueError):
    """O número já está em outro processo: recusa até alguém resolver."""


def _sem_acento(t):
    for de, para in (('á', 'a'), ('ã', 'a'), ('â', 'a'), ('é', 'e'), ('ê', 'e'), ('í', 'i'),
                     ('ó', 'o'), ('õ', 'o'), ('ô', 'o'), ('ú', 'u'), ('ç', 'c')):
        t = t.replace(de, para).replace(de.upper(), para)
    return t


def numero_sugerido(texto):
    """O número que já está escrito no texto, quando a linha dele fala de distribuição.

    Oferece, nunca grava sozinho (fora do lote da decisão D4, que tem conferência própria).
    """
    for linha in str(texto or '').split('\n'):
        achado = RE_CNJ_NO_TEXTO.search(linha)
        if not achado:
            continue
        baixa = _sem_acento(linha.lower())
        if any(p in baixa for p in PALAVRAS_DE_DISTRIBUICAO):
            return achado.group(0)
    return None


def _tarefa(con, tarefa_id):
    try:
        r = con.execute(
            "SELECT id, COALESCE(tipo,'') tipo, COALESCE(titulo,'') titulo, "
            "       COALESCE(descricao,'') descricao, COALESCE(processo_numero,'') numero, "
            "       COALESCE(lawsuits_id,'') lawsuits_id, COALESCE(status,'') status "
            "  FROM tarefas WHERE id=?", (tarefa_id,)).fetchone()
    except sqlite3.Error:
        return None
    return dict(r) if r else None


def _processo_da_tarefa(con, tarefa):
    """O processo vinculado, pelo id externo que a tarefa carrega em lawsuits_id."""
    if not (tarefa or {}).get('lawsuits_id'):
        return None
    r = con.execute(
        "SELECT id, COALESCE(numero,'') numero, COALESCE(fase,'') fase, "
        "       COALESCE(encerrado,0) encerrado FROM jur_processos WHERE advbox_id=? LIMIT 1",
        (tarefa['lawsuits_id'],)).fetchone()
    return dict(r) if r else None


def e_protocolo(tarefa):
    return (tarefa or {}).get('tipo', '').strip().upper() == TIPO_PROTOCOLO


def exige_numero(con, tarefa_id):
    """(exige, por_que). Só protocolo de INICIAL exige, que é a decisão D1 da spec."""
    t = _tarefa(con, tarefa_id)
    if not t:
        return False, 'tarefa não encontrada'
    if not e_protocolo(t):
        return False, 'não é tarefa de protocolo'
    p = _processo_da_tarefa(con, t)
    if p is None:
        return True, ('a tarefa não tem processo vinculado, então não dá para saber se o '
                      'número já existe: informe o número do processo')
    if p['numero'].strip():
        return False, ('o processo já tem número (%s): este protocolo é de um ato no caso '
                       'que já corre' % p['numero'])
    return True, ('é protocolo de inicial e o processo ainda não tem número: informe o '
                  'número que a distribuição gerou')


def _ja_existe_em_outro(con, numero, processo_id):
    r = con.execute('SELECT id FROM jur_processos WHERE numero=? AND id<>? LIMIT 1',
                    (numero, processo_id or -1)).fetchone()
    return r[0] if r else None


def _comentar(con, tarefa_id, texto, quem):
    con.execute('INSERT INTO tarefa_comentarios (tarefa_id, texto, por_nome, tipo, criado_em) '
                'VALUES (?,?,?,?,?)', (tarefa_id, texto, quem or 'sistema', 'protocolo',
                                       time.time()))


def _concluir_tarefa(con, tarefa_id, numero=None):
    campos = "status='concluida', concluida_em=?, atualizado_em=?"
    valores = [time.time(), time.time()]
    if numero:
        campos += ", processo_numero=?"
        valores.append(numero)
    con.execute('UPDATE tarefas SET ' + campos + ' WHERE id=?', valores + [tarefa_id])


def validar_e_aplicar(con, tarefa_id, numero=None, motivo='', quem=''):
    """A regra, sem mexer no status da tarefa e sem commit.

    É o que os dois caminhos de conclusão do sistema chamam (o PATCH da tarefa e o
    POST /concluir), porque cada um tem a sua própria transação e a sua própria noção de
    "concluída" (o /concluir fecha por responsável). Aqui só se valida, grava o número no
    processo e registra o comentário.

    Devolve o número limpo, ou None quando a conclusão foi com motivo escrito.
    Levanta FaltaNumero, NumeroInvalido ou NumeroDuplicado.
    """
    t = _tarefa(con, tarefa_id)
    if not t:
        raise FaltaNumero('tarefa %r não encontrada' % (tarefa_id,))
    exige, por_que = exige_numero(con, tarefa_id)
    numero = (numero or '').strip()

    if not exige:
        if numero and not RE_CNJ.match(numero):
            raise NumeroInvalido('número fora do padrão CNJ: %r' % numero)
        return numero or None

    if numero:
        if not RE_CNJ.match(numero):
            raise NumeroInvalido(
                'o número %r não está no padrão do CNJ (0000000-00.0000.0.00.0000). '
                'Confira no comprovante da distribuição.' % numero)
        p = _processo_da_tarefa(con, t)
        outro = _ja_existe_em_outro(con, numero, (p or {}).get('id'))
        if outro:
            raise NumeroDuplicado(
                'o número %s já está cadastrado no processo %s. Dois cadastros para o '
                'mesmo processo viram dois caminhos para o mesmo caso: junte os dois '
                'antes de concluir.' % (numero, outro))
        if p and not p['numero'].strip():
            fase = FASE_PROTOCOLADA if 'PROTOCOLAD' not in p['fase'].upper() else p['fase']
            con.execute('UPDATE jur_processos SET numero=?, fase=?, atualizado_em=? WHERE id=?',
                        (numero, fase, time.strftime('%Y-%m-%d %H:%M:%S'), p['id']))
        _comentar(con, tarefa_id, 'Protocolo concluído com o número %s.' % numero, quem)
        return numero

    motivo = (motivo or '').strip()
    if len(motivo) < MOTIVO_MINIMO:
        raise FaltaNumero(
            'para concluir este protocolo, informe o número do processo que a distribuição '
            'gerou. Se o protocolo não saiu, escreva em uma linha o que aconteceu (%s)'
            % por_que)
    _comentar(con, tarefa_id, 'Protocolo concluído SEM número. Motivo: %s' % motivo, quem)
    return None


def concluir(con, tarefa_id, numero=None, motivo='', quem=''):
    """A regra MAIS a conclusão da tarefa, para quem chama de fora da API.

    Levanta FaltaNumero, NumeroInvalido ou NumeroDuplicado, e nesses casos a tarefa NÃO é
    concluída e nada é gravado.
    """
    numero_limpo = validar_e_aplicar(con, tarefa_id, numero, motivo, quem)
    _concluir_tarefa(con, tarefa_id, numero_limpo)
    con.commit()
    out = {'concluida': True, 'numero': numero_limpo}
    if numero_limpo:
        out['gravou_no_processo'] = bool(_processo_da_tarefa(con, _tarefa(con, tarefa_id)))
    else:
        out['motivo'] = (motivo or '').strip() or None
    return out
