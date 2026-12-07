# -*- coding: utf-8 -*-
"""
Termometro de leads da Santos & Soares: Triagem WhatsApp (quadro 10) e quadros de area
(40 Familia e Sucessoes, 41 Imobiliario, 42 Civel/Consumidor, 43 Trabalhista, 44 Previdenciario).
O quadro 30 (Empresas) fica FORA de proposito: e defesa de empresa, nao esta no POP comercial e
o contato e tratado pela equipe. IDs e colunas vem de SISTEMA/backend/app/whatsapp/funis.py.

Le as conversas do Sistema Santos & Soares (sqlite local na VPS), classifica cada lead com
Claude Haiku pelo POP comercial (docs/POP_COMERCIAL_SANTOS_SOARES.md) e grava em lead_termometro:

  temperatura: quentissimo (caso concreto numa das areas + urgencia ou quer marcar ja)
               quente      (caso concreto numa das areas, sem urgencia)
               morno       (indicio de caso, falta informacao)
               frio        (sem indicio de caso; so clicou no anuncio)
               sem_caso    (fora das areas do escritorio ou nao e lead)
               sem_resposta(lead nunca mandou texto: classificado SEM gastar API)
  situacao:    saiu | trabalhando | nao_informado (so faz sentido no trabalhista; demais = nao_informado)
  violacoes:   JSON com os TEMAS do caso (nome do campo mantido por compatibilidade)
  resumo:      1 linha pronta para a SDR/advogada ligar

INCREMENTAL: so reclassifica conversa que tem mensagem nova desde a ultima
rodada (compara max(id) de wa_mensagens).

Efeitos no board (salvo com --dry):
  - tag do card ganha o marcador de temperatura (preserva o texto da tag existente;
    os marcadores sao lidos por comercial.py, lead_quente_tarefa.py e fluxo_saiu_esc.py);
  - lead quentissimo na Caixa de Entrada de um quadro de AREA sobe para "Aguardando a Dra."
    (qualificado, falta agendar). Na Triagem nao move: la nao existe essa coluna;
  - ja tem advogado no mesmo caso: card das colunas de entrada/triagem vai para
    "Lead Desqualificado" (motivo do POP); fora delas so ganha nota;
  - lead com 12+ contatos nossos SEM resposta e inscrito no fluxo 'reaquecimento'.

USO (VPS):
  /opt/escritorio/venv/bin/python SYNC/termometro_leads.py            # classifica + aplica
  /opt/escritorio/venv/bin/python SYNC/termometro_leads.py --dry      # so imprime, nao grava
  /opt/escritorio/venv/bin/python SYNC/termometro_leads.py --max 15   # limita o lote
Cron: 13h30, antes do relatorio das 14h (relatorio_leads_aferido.py / termometro_tarefa.py).
"""
import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from dotenv import load_dotenv
load_dotenv(os.getenv("ESC_CONFIG_ENV") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", ".env"))
load_dotenv("/opt/escritorio/config/.env")  # ANTHROPIC_API_KEY (nao sobrescreve o que ja veio)

DB = os.getenv("SISTEMA_DB", "/opt/escritorio/SISTEMA/backend/sistema_esc.db")
MODELO = "claude-haiku-4-5"
ESCRITORIO = os.getenv("ESCRITORIO_NOME_CURTO") or os.getenv("ESCRITORIO_NOME") or "Santos & Soares"


def _funis():
    """SISTEMA/backend/app/whatsapp/funis.py carregado pelo caminho (sem importar o pacote app)."""
    import importlib.util
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for base in (os.path.join(raiz, "SISTEMA", "backend"), "/opt/escritorio/SISTEMA/backend"):
        arq = os.path.join(base, "app", "whatsapp", "funis.py")
        if os.path.exists(arq):
            spec = importlib.util.spec_from_file_location("funis_escritorio", arq)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise RuntimeError("funis.py nao encontrado em SISTEMA/backend/app/whatsapp")


F = _funis()
PIPELINE_ESC_LEADS = F.TRIAGEM                    # 10 (nome mantido: outros scripts podem importar)
QUADROS_AREA_LEAD = (F.FAMILIA, F.IMOBILIARIO, F.CIVEL, F.TRABALHISTA, F.PREVIDENCIARIO)
PIPELINES = (F.TRIAGEM,) + QUADROS_AREA_LEAD
ETAPA_CAIXA = F.CAIXA
ETAPAS_ENTRADA = tuple(F.ETAPAS_ENTRADA)          # (Caixa de Entrada,)
ETAPA_LEAD_QUENTE = F.AGUARDANDO_DRA              # destino do quentissimo (so existe nos quadros de area)
ETAPAS_FECHADAS = tuple(F.MOTIVO_PERDA) + (F.DOCUMENTOS, F.CONTRATO, F.GANHO, "Fora das áreas")
# colunas em que o robo pode mover sozinho (lead ainda na entrada/triagem); nas outras o card esta com o time
ETAPAS_MOVIVEIS = (F.CAIXA, F.EM_TRIAGEM, "Área a definir")
ETAPA_DESQUALIFICADO = F.DESQUALIFICADO           # POP: "ja tem advogado no mesmo caso" = Desqualificado
FLUXO_BIMESTRAL = "reaquecimento_bimestral"   # passa a ser anual: 4, 8 e 12 meses
MIN_CONTATOS_REAQUECIMENTO = 12


def _coluna_existe(pipe, etapa):
    return etapa in (F.COLUNAS.get(pipe) or [])


MARCADOR = {"quentissimo": "🔥", "quente": "🟡", "morno": "⚪"}
TEMPS_VALIDAS = {"quentissimo", "quente", "morno", "frio", "sem_caso"}
COMERCIAL_VALIDOS = {"segue", "ja_tem_advogado", "nao_quer", "adiar"}

DDL = """
create table if not exists lead_termometro (
    conversa_id     integer primary key,
    temperatura     text,
    situacao        text,
    violacoes       text,
    resumo          text,
    ultima_msg_id   integer,
    classificado_em text,
    modelo          text
)
"""

PROMPT = """Você é o classificador de leads do escritório de advocacia %s (São Paulo/SP).
Áreas do escritório: família e sucessões (divórcio, guarda, pensão, inventário, planejamento sucessório),
imobiliário e regularização (usucapião, escritura, regularização, locação), cível e consumidor,
trabalhista e previdenciário (INSS: aposentadoria, auxílio, BPC, salário-maternidade, revisão).

Como o escritório atende (POP comercial): a SDR qualifica o lead e marca o ATENDIMENTO INICIAL, que é
gratuito; se a pessoa quer seguir, a consulta de análise com a advogada especialista é paga e quem fala de
honorários é a especialista. Você NÃO fala com o lead: só classifica.

Você recebe a conversa de WhatsApp de um lead com o escritório e devolve APENAS um JSON válido, sem markdown, no formato:
{"temperatura":"quentissimo|quente|morno|frio|sem_caso","situacao":"saiu|trabalhando|nao_informado","comercial":"segue|ja_tem_advogado|nao_quer|adiar","violacoes":["..."],"resumo":"..."}

REGRAS DE TEMPERATURA:
- "quentissimo": caso concreto dele ou da família numa das áreas E (urgência atual, como prazo correndo,
  citação, audiência marcada, despejo, benefício negado ou cortado, demissão recente, falecimento recente com
  bens a inventariar; OU pediu para marcar o atendimento ou falar com a advogada agora).
- "quente": caso concreto numa das áreas, sem urgência atual.
- "morno": há indício de caso numa das áreas, mas falta informação essencial.
- "frio": sem indício de caso (conversa morreu no começo, só cumprimentos, curiosidade genérica).
- "sem_caso": assunto fora das áreas do escritório, ou não é lead (fornecedor, parceria, propaganda, engano, spam).

SITUAÇÃO: só no trabalhista ("saiu" = já saiu da empresa; "trabalhando" = ainda trabalha). Nas outras áreas,
"nao_informado".

VIOLACOES (nome antigo do campo; aqui são os TEMAS do caso, curtos): ex.: "divórcio com partilha", "guarda",
"pensão alimentícia", "inventário", "usucapião", "imóvel sem escritura", "cobrança indevida",
"verbas rescisórias", "aposentadoria negada", "BPC". Não avalie mérito.

RESUMO: 1 linha (máx. 110 caracteres), telegráfica, o que a equipe precisa saber para ligar e marcar o
atendimento inicial. Ex.: "Divórcio, 2 filhos menores, quer acordo de guarda; urgente, mudança de cidade".
Não prometa resultado nem diga se a pessoa tem direito. Sem emoji.

CAMPO "comercial", a intenção do lead decide o destino dele:
- "ja_tem_advogado": ele disse que JÁ TEM advogado ou ação em andamento sobre ESTE caso. Sai de pauta.
- "nao_quer": recusou de vez (não quer seguir, pediu para parar de mandar mensagem, sem interesse definitivo).
- "adiar": tem interesse mas NÃO AGORA ("mais pra frente", "depois eu vejo").
- "segue": nenhum dos anteriores (é o padrão; na dúvida, "segue").

CONTEXTO DO CARD: junto da conversa você recebe a ETAPA no CRM e as NOTAS que o time escreveu no card.
Use-as para classificar: se a nota diz que já foi contatado, que tem advogado, que desistiu etc., isso vale
tanto quanto a fala do lead. Não contradiga o que o time registrou.

ATENÇÃO, CTA DO ANÚNCIO: a primeira mensagem do lead costuma ser o botão pré-preenchido da campanha
(ex.: "Quero saber sobre usucapião", "Quero saber sobre divórcio", "Quero saber meus direitos trabalhistas",
"Quero falar com a doutora", "Vim pelo Instagram").
Isso é frase pronta do anúncio, NÃO é relato do caso.
Se a conversa tiver só isso (ou quase só isso), classifique "frio" com resumo tipo "Só clicou no anúncio, não contou o caso".
Temas e situação só valem quando o lead relata com as palavras dele.
Baseie-se SÓ no que está na conversa. Não invente."""


def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def transcricao(cur, conversa_id, max_msgs=60, max_chars=7000):
    rows = cur.execute(
        "select origem, tipo, conteudo from wa_mensagens "
        "where conversa_id=? and length(conteudo)>0 order by id desc limit ?",
        (conversa_id, max_msgs)).fetchall()
    rows.reverse()
    linhas = []
    for origem, tipo, cont in rows:
        quem = {"contato": "LEAD", "ia": "IA", "atendente": ESCRITORIO, "nota": "NOTA"}.get(origem, origem)
        c = " ".join(cont.split())[:400]
        if tipo != "texto":
            c = f"[{tipo}] {c}"
        linhas.append(f"{quem}: {c}")
    return "\n".join(linhas)[-max_chars:]


def classificar(client, nome, tag, texto, etapa="", notas=""):
    msg = (f"Lead: {nome or '(sem nome)'}\nTag atual: {tag or '-'}\n"
           f"ETAPA NO CRM: {etapa or '-'}\n"
           f"NOTAS DO TIME NO CARD: {(' '.join((notas or '').split())[:400]) or '-'}\n"
           f"\nCONVERSA:\n{texto}")
    for tentativa in (1, 2):
        resp = client.messages.create(
            model=MODELO, max_tokens=300, system=PROMPT % ESCRITORIO,
            messages=[{"role": "user", "content": msg}])
        bruto = resp.content[0].text
        m = re.search(r"\{.*\}", bruto, re.S)
        if not m:
            continue
        try:
            d = json.loads(m.group(0))
        except Exception:
            continue
        if d.get("temperatura") in TEMPS_VALIDAS:
            d.setdefault("situacao", "nao_informado")
            d.setdefault("violacoes", [])
            d.setdefault("resumo", "")
            if d.get("comercial") not in COMERCIAL_VALIDOS:
                d["comercial"] = "segue"
            return d
    return None


def _nota(cur, cid, texto):
    """Nota interna na conversa (aparece no chat ao vivo), padrao do vigia."""
    cur.execute(
        "insert into wa_mensagens (conversa_id, origem, autor, tipo, conteudo, "
        "midia_url, midia_drive, remote_id, criado_em) "   # midia_drive e NOT NULL no schema atual
        "values (?,'nota','termometro','texto',?,'','','',?)", (cid, texto, utcnow()))


def marcar_tag(tag_atual, temperatura):
    base = (tag_atual or "").strip()
    for emoji in MARCADOR.values():
        base = base.replace(emoji, "")
    base = base.strip()
    emoji = MARCADOR.get(temperatura)
    if not emoji:
        return base
    return f"{emoji} {base}".strip() if base else emoji


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="nao grava nada, so imprime")
    ap.add_argument("--max", type=int, default=0, help="limita quantas conversas classificar via API")
    a = ap.parse_args()

    import anthropic
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    con = sqlite3.connect(DB, timeout=15)
    con.execute("pragma busy_timeout=8000")
    cur = con.cursor()
    cur.execute(DDL)
    try:  # campo comercial: segue | ja_tem_advogado | nao_quer | adiar
        cur.execute("alter table lead_termometro add column comercial text")
    except sqlite3.OperationalError:
        pass  # coluna ja existe
    con.commit()

    convs = cur.execute(
        "select id, contato_nome, contato_telefone, etapa, tag, coalesce(notas,''), pipeline_id "
        "from wa_conversas "
        "where pipeline_id in (%s) and upper(trim(coalesce(tag,''))) not in ('EMPRESA', 'PARCEIRO') "
        "order by id" % ",".join("?" * len(PIPELINES)), PIPELINES).fetchall()  # empresa/parceiro nao e lead:
    # nao recebe termometro nem tem a etiqueta reescrita pelo marcador de temperatura

    feitos_api = 0
    novos_fogo = []
    desqualificados = []
    adiados = []
    contagem = {}
    for cid, nome, tel, etapa, tag, notas, pipe in convs:
        ultima = cur.execute(
            "select max(id) from wa_mensagens where conversa_id=?", (cid,)).fetchone()[0] or 0
        prev = cur.execute(
            "select ultima_msg_id from lead_termometro where conversa_id=?", (cid,)).fetchone()
        if prev is not None and (prev[0] or 0) >= ultima:
            continue  # nada novo desde a ultima classificacao

        tem_texto_lead = cur.execute(
            "select 1 from wa_mensagens where conversa_id=? and origem='contato' "
            "and length(conteudo)>0 limit 1", (cid,)).fetchone()

        if not tem_texto_lead:
            d = {"temperatura": "sem_resposta", "situacao": "nao_informado",
                 "comercial": "segue", "violacoes": [],
                 "resumo": "Lead nunca respondeu com texto"}
            modelo_usado = "regra"
        else:
            if a.max and feitos_api >= a.max:
                continue
            try:
                d = classificar(client, nome, tag, transcricao(cur, cid), etapa, notas)
            except anthropic.BadRequestError as e:
                if "credit balance" in str(e):
                    print("[ABORTADO] chave Anthropic SEM CREDITOS — recarregar no "
                          "console.anthropic.com (mesma chave da SDR). "
                          "O que ja foi classificado ficou salvo; a proxima rodada continua de onde parou.")
                    break
                raise
            except anthropic.APIError as e:
                print(f"  [erro de API] conversa {cid}: {str(e)[:120]} — pulei")
                continue
            feitos_api += 1
            modelo_usado = MODELO
            if d is None:
                print(f"  [erro de parse] conversa {cid} ({nome}) — pulei sem gravar")
                continue

        contagem[d["temperatura"]] = contagem.get(d["temperatura"], 0) + 1
        if a.dry:
            print(f"  {cid:>4} {d['temperatura']:<12} {d['situacao']:<14} "
                  f"{(nome or '')[:25]:<25} {d['resumo'][:70]}")
            continue

        cur.execute(
            "insert into lead_termometro (conversa_id, temperatura, situacao, violacoes, "
            "resumo, ultima_msg_id, classificado_em, modelo, comercial) "
            "values (?,?,?,?,?,?,?,?,?) "
            "on conflict(conversa_id) do update set temperatura=excluded.temperatura, "
            "situacao=excluded.situacao, violacoes=excluded.violacoes, resumo=excluded.resumo, "
            "ultima_msg_id=excluded.ultima_msg_id, classificado_em=excluded.classificado_em, "
            "modelo=excluded.modelo, comercial=excluded.comercial",
            (cid, d["temperatura"], d["situacao"], json.dumps(d["violacoes"], ensure_ascii=False),
             d["resumo"][:200], ultima, utcnow(), modelo_usado, d.get("comercial", "segue")))

        # REGRA COMERCIAL: quem ja tem advogado ou recusou de
        # vez sai de pauta sozinho; quem quer "depois" entra na regua bimestral.
        comercial = d.get("comercial", "segue")
        if comercial == "ja_tem_advogado":
            # POP da Santos & Soares: "ja tem advogado no mesmo caso" e motivo de Lead Desqualificado
            # (funis.MOTIVO_PERDA). So move da entrada/triagem; com o time, so anota.
            motivo = "ja tem advogado/acao sobre o caso"
            if etapa in ETAPAS_MOVIVEIS and _coluna_existe(pipe, ETAPA_DESQUALIFICADO):
                cur.execute("update wa_conversas set etapa=?, atualizado_em=? where id=?",
                            (ETAPA_DESQUALIFICADO, utcnow(), cid))
                _nota(cur, cid, f"Termômetro: {motivo}. Card para "
                                f"'{ETAPA_DESQUALIFICADO}'. Resumo: {d['resumo'][:120]}")
                desqualificados.append(f"{cid} {nome or tel}: {motivo}")
            elif etapa not in ETAPAS_FECHADAS:
                _nota(cur, cid, f"Termômetro detectou: {motivo}. Card está com o time "
                                f"({etapa}), então NÃO movi — conferir.")
        elif comercial in ("nao_quer", "adiar"):
            ja_tem = cur.execute(
                "select 1 from wa_fluxos where conversa_id=? and tipo=?",
                (cid, FLUXO_BIMESTRAL)).fetchone()
            if not ja_tem and etapa not in ETAPAS_FECHADAS:
                cur.execute(
                    "insert into wa_fluxos (conversa_id, tipo, ativo, iniciado_em, "
                    "etapas_enviadas, criado_por) values (?,?,1,?,'','auto:adiar')",
                    (cid, FLUXO_BIMESTRAL, utcnow()))
                _nota(cur, cid, "Lead não quer agora ou pediu para falar mais para frente: "
                                "inscrito no reaquecimento anual, 3 toques em 4, 8 e 12 meses; "
                                "para sozinho se ele responder.")
                adiados.append(f"{cid} {nome or tel}")

        nova_tag = marcar_tag(tag, d["temperatura"])
        if nova_tag != (tag or "").strip():
            cur.execute("update wa_conversas set tag=? where id=?", (nova_tag, cid))
        if (comercial == "segue" and d["temperatura"] == "quentissimo"
                and etapa in ETAPAS_ENTRADA and _coluna_existe(pipe, ETAPA_LEAD_QUENTE)):
            cur.execute("update wa_conversas set etapa=?, atualizado_em=? where id=?",
                        (ETAPA_LEAD_QUENTE, utcnow(), cid))
            novos_fogo.append(f"{nome or tel}: {d['resumo'][:80]}")
        con.commit()

    print(f"[{utcnow()} UTC] classificadas agora: {sum(contagem.values())} "
          f"(API: {feitos_api}) | por temperatura: {contagem or 'nada novo'}")
    if novos_fogo:
        print(f"Novos quentissimos movidos para {ETAPA_LEAD_QUENTE}:")
        for linha in novos_fogo:
            print("  " + linha)
    if desqualificados:
        print(f"Desqualificados automaticamente (já tem advogado / não quer): {len(desqualificados)}")
        for linha in desqualificados[:15]:
            print("  " + linha)
    if adiados:
        print(f"Inscritos no reaquecimento bimestral (quer depois): {len(adiados)}")
        for linha in adiados[:15]:
            print("  " + linha)

    inscritos = inscrever_reaquecimento(cur, dry=a.dry)
    if not a.dry:
        con.commit()
    if inscritos:
        print(f"Inscritos no reaquecimento (12+ contatos sem resposta): {len(inscritos)}")
        for linha in inscritos[:15]:
            print("  " + linha)
    con.close()


def inscrever_reaquecimento(cur, dry=False):
    """Lead da Triagem ou de quadro de area (e_reclamante = lead que a IA atende) com MIN_CONTATOS_REAQUECIMENTO+ mensagens nossas
    depois da ultima fala dele (ou desde sempre, se nunca falou) entra no fluxo
    'reaquecimento'. Uma unica vez por conversa; pula quem tem outro fluxo ativo
    e quem o termometro marcou como sem_caso. Exige 48h de silencio nosso antes
    de inscrever, pra nao emendar no mesmo dia o fim de um fluxo com o comeco do outro."""
    from datetime import timedelta
    corte48 = (datetime.now(timezone.utc) - timedelta(hours=48)).strftime("%Y-%m-%d %H:%M:%S")
    marcas = ",".join("?" for _ in ETAPAS_FECHADAS)  # placeholders acompanham a tupla
    pipes = ",".join("?" for _ in PIPELINES)
    convs = cur.execute(
        "select c.id, c.contato_nome from wa_conversas c "
        f"where c.pipeline_id in ({pipes}) and c.e_reclamante=1 "
        f"and c.etapa not in ({marcas}) "
        "and not exists (select 1 from wa_fluxos f where f.conversa_id=c.id "
        "                and (f.tipo='reaquecimento' or f.ativo=1)) "
        "and not exists (select 1 from lead_termometro t where t.conversa_id=c.id "
        "                and (t.temperatura='sem_caso' "
        "                     or coalesce(t.comercial,'segue')<>'segue'))",
        (*PIPELINES, *ETAPAS_FECHADAS)).fetchall()
    inscritos = []
    for cid, nome in convs:
        ult_lead = cur.execute(
            "select coalesce(max(id),0) from wa_mensagens "
            "where conversa_id=? and origem='contato'", (cid,)).fetchone()[0]
        nossos = cur.execute(
            "select count(*) from wa_mensagens where conversa_id=? "
            "and origem in ('ia','atendente') and id>?", (cid, ult_lead)).fetchone()[0]
        if nossos < MIN_CONTATOS_REAQUECIMENTO:
            continue
        ult_out = cur.execute(
            "select max(replace(criado_em,'T',' ')) from wa_mensagens "
            "where conversa_id=? and origem in ('ia','atendente')", (cid,)).fetchone()[0]
        if ult_out and ult_out > corte48:
            continue  # nossa ultima mensagem e recente demais; espera esfriar 48h
        if not dry:
            cur.execute(
                "insert into wa_fluxos (conversa_id, tipo, ativo, iniciado_em, "
                "etapas_enviadas, criado_por) values (?,'reaquecimento',1,?,'',"
                "'auto:12contatos')", (cid, utcnow()))
        inscritos.append(f"{cid} {(nome or '').strip()}".strip())
    return inscritos


if __name__ == "__main__":
    main()
