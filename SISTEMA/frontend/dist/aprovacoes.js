/* Bloco "Aguardando aprovação" (contrato, item f).
   - Item no menu lateral, logo abaixo do Chat, com selo da contagem (GET /api/atendimento/aprovacoes/contagem).
   - Clicar abre a fila (GET /api/atendimento/aprovacoes?status=...): contato, canal, pergunta do cliente,
     rascunho editavel, motivo e aviso de trecho entre colchetes.
   - Aprovar (POST /aprovacoes/{id}/aprovar, {texto} so quando editado) e Rejeitar (POST .../rejeitar, {motivo}).
   - Atalho: /qualquer-rota#aguardando-aprovacao abre a fila direto (link do aviso da Dra.).
   Depende de advp-base.js (window.ESCR). Nao mexe no bundle. */
(function () {
  "use strict";
  if (window.__escAprovacoes || !window.ESCR) return;
  window.__escAprovacoes = true;
  var R = window.ESCR, el = R.el, ico = R.ico;
  var API = "/api/atendimento";
  var PENDENCIA = /\[[^\]\n]{0,120}:[^\]\n]*\]/;     // mesma regra do backend (whatsapp/aprovacao.py)
  var HASH = "#aguardando-aprovacao";
  var contagem = null, aberta = null;

  var TIPO = { resposta: "Resposta", andamento: "Andamento do processo", duvida: "Dúvida jurídica" };
  var AREA = { previdenciario: "Previdenciário", trabalhista: "Trabalhista", civel: "Cível e Consumidor", empresa: "Empresas", familia_sucessoes: "Família e Sucessões", imobiliario: "Imobiliário e Regularização" };
  var STATUS = { aguardando: ["Aguardando", "k-ambar"], enviado: ["Enviada", "k-verde"], rejeitado: ["Rejeitada", "k-cinza"],
                 falhou: ["Falhou o envio", "k-vermelho"] };

  /* ---------------------------------------------------------------- selo do menu */
  function pintarSelo() {
    var s = document.querySelector("[data-esc-aprov] .ry-selo");
    if (!s) return;
    if (!contagem) { s.hidden = true; return; }
    s.hidden = false;
    s.textContent = contagem > 99 ? "99+" : String(contagem);
    var a = s.closest("[data-esc-aprov]");
    if (a) a.title = "Aguardando aprovação (" + contagem + ")";
  }
  function atualizarContagem() {
    if (!R.token()) return;
    R.api(API + "/aprovacoes/contagem").then(function (j) {
      contagem = Number(j && j.aguardando) || 0; pintarSelo();
    }).catch(function () {});
  }

  function montarMenu() {
    var bar = document.querySelector(".sidebar");
    if (!bar || !R.token()) return;
    var item = bar.querySelector("[data-esc-aprov]");
    var chat = bar.querySelector('a.nav-item[href="/chat"]');
    var ancora = chat || bar.querySelector(".nav-sep");
    if (!ancora) return;
    if (!item) {
      item = el("a", { class: "nav-item ry-nav-aprov", href: HASH, "data-esc-aprov": "1", role: "button",
                        title: "Aguardando aprovação",
                        on: { click: function (ev) { ev.preventDefault(); abrir(); } } });
      item.innerHTML = '<span class="ico">' + ico("escudo", 18) + '</span><span class="ry-nav-txt">Aguardando aprovação</span>' +
        '<b class="ry-selo" hidden></b>';
    }
    if (ancora.nextElementSibling !== item) { ancora.insertAdjacentElement("afterend", item); pintarSelo(); }
    var recolhida = bar.classList.contains("collapsed");
    item.querySelector(".ry-nav-txt").hidden = recolhida;
  }

  /* ---------------------------------------------------------------- fila */
  function abrir(status) {
    if (aberta) return;
    var g = R.gaveta({ titulo: "Aguardando aprovação",
                       sub: "Respostas jurídicas que o robô ou a equipe prepararam. Nada vai para o cliente sem a sua aprovação.",
                       largura: 880 });
    aberta = g;
    g.aoFechar = function () { aberta = null; if (location.hash === HASH) history.replaceState(null, "", location.pathname + location.search); };
    var atual = status || "aguardando";
    var abas = el("div", { class: "ry-abas", role: "tablist", "aria-label": "Situação" });
    [["aguardando", "Aguardando"], ["enviado", "Enviadas"], ["rejeitado", "Rejeitadas"], ["todos", "Todas"]].forEach(function (o) {
      var b = el("button", { type: "button", class: "ry-aba", role: "tab", "data-st": o[0], text: o[1],
                              on: { click: function () { atual = o[0]; marcar(); carregar(); } } });
      abas.appendChild(b);
    });
    var recarregar = el("button", { type: "button", class: "ry-icobtn", title: "Atualizar a lista", "aria-label": "Atualizar a lista",
                                    html: ico("atualizar", 17), on: { click: function () { carregar(); } } });
    g.topo.insertBefore(recarregar, g.topo.firstChild);
    var lista = el("div", { style: "margin-top:16px" });
    g.corpo.appendChild(abas);
    g.corpo.appendChild(lista);
    function marcar() {
      abas.querySelectorAll(".ry-aba").forEach(function (b) { b.setAttribute("aria-selected", String(b.getAttribute("data-st") === atual)); });
    }
    function carregar() {
      lista.innerHTML = "";
      lista.appendChild(el("div", { class: "ry-carregando", text: "Carregando a fila..." }));
      R.api(API + "/aprovacoes?status=" + encodeURIComponent(atual) + "&limit=200").then(function (j) {
        lista.innerHTML = "";
        var itens = (j && j.items) || [];
        if (!j.pode_aprovar && atual === "aguardando") {
          lista.appendChild(el("div", { class: "ry-alerta", style: "margin-bottom:12px", html: ico("alerta") + "<span>Você pode ver a fila, mas só a Dr. João Pedro Soares (ou um administrador) aprova ou rejeita.</span>" }));
        }
        if (!itens.length) {
          lista.appendChild(el("div", { class: "ry-vazio", html: ico("check", 28) + (atual === "aguardando" ? "Nada aguardando a sua aprovação." : "Nada por aqui.") }));
          return;
        }
        itens.forEach(function (it) { lista.appendChild(cartao(it, !!j.pode_aprovar, carregar)); });
      }).catch(function (e) {
        lista.innerHTML = "";
        lista.appendChild(el("div", { class: "ry-alerta erro", html: ico("alerta") + "<span></span>" }));
        lista.lastChild.querySelector("span").textContent = "Não consegui carregar a fila: " + e.message;
      });
      atualizarContagem();
    }
    marcar(); carregar();
  }

  function origemDe(it) {
    if (it.canal) return String(it.canal);
    if (it.origem) return String(it.origem);
    var c = String(it.criado_por || "");
    if (!c || c.indexOf("ia") === 0) return "Robô de atendimento";
    return "Equipe: " + c;
  }
  function tel(t) {
    var d = String(t || "").replace(/\D/g, "");
    if (d.length === 13) return "+" + d.slice(0, 2) + " (" + d.slice(2, 4) + ") " + d.slice(4, 9) + "-" + d.slice(9);
    if (d.length === 12) return "+" + d.slice(0, 2) + " (" + d.slice(2, 4) + ") " + d.slice(4, 8) + "-" + d.slice(8);
    return t || "";
  }

  function cartao(it, podeAprovar, recarregar) {
    var st = STATUS[it.status] || [it.status, "k-cinza"];
    var card = el("article", { class: "ry-card ry-aprov-item", "aria-label": "Item " + it.id });
    var chips = el("div", { class: "ry-linha" }, [
      el("span", { class: "ry-chip " + st[1], text: st[0] }),
      el("span", { class: "ry-chip", text: TIPO[it.tipo] || it.tipo || "Resposta" }),
      it.area ? el("span", { class: "ry-chip k-ciano", text: AREA[it.area] || it.area }) : null,
      el("span", { class: "ry-chip k-cinza", title: "Canal / origem do pedido", text: origemDe(it) })
    ]);
    card.appendChild(el("div", { class: "ry-aprov-cab" }, [
      el("div", { class: "ry-aprov-quem" }, [
        el("b", { text: it.contato_nome || "Contato sem nome" }),
        el("small", { text: [tel(it.contato_telefone), "#" + it.id, R.haQuanto(it.criado_em)].filter(Boolean).join("  ·  ") })
      ]),
      chips
    ]));
    if (it.pergunta) {
      card.appendChild(el("div", { class: "ry-rot", text: "O que o cliente perguntou" }));
      card.appendChild(el("p", { class: "ry-pergunta", text: it.pergunta }));
    }
    if (it.motivo) card.appendChild(el("div", { class: "ry-p ry-muted", html: "<b>Por que veio para a fila:</b> <span></span>" }))
      .querySelector("span").textContent = it.motivo;

    if (it.status !== "aguardando" && it.status !== "falhou") {
      card.appendChild(el("div", { class: "ry-rot", text: it.status === "enviado" ? "O que foi enviado" : "Rascunho" }));
      card.appendChild(el("p", { class: "ry-final", text: it.texto_final || it.rascunho }));
      var det = [it.decidido_por ? "Decidido por " + it.decidido_por : "", it.decidido_em ? R.dataBR(it.decidido_em) : "",
                 it.obs_decisao && it.obs_decisao !== "aprovado" ? "Obs.: " + it.obs_decisao : ""].filter(Boolean).join("  ·  ");
      if (det) card.appendChild(el("div", { class: "ry-p ry-muted", text: det }));
      return card;
    }

    var ta = el("textarea", { class: "ry-inp", rows: 6, "aria-label": "Texto que vai para o cliente" });
    ta.value = it.rascunho || "";
    ta.disabled = !podeAprovar;
    var pend = el("div", { class: "ry-alerta", html: ico("alerta") + "<span>Há um trecho entre colchetes para completar (ex.: [Dra.: complete ...]). Edite o texto antes de aprovar: assim ele não sai.</span>" });
    if (it.status === "falhou" && it.obs_decisao) {
      var f = el("div", { class: "ry-alerta erro", html: ico("alerta") + "<span></span>" });
      f.querySelector("span").textContent = "O envio anterior falhou (" + it.obs_decisao + "). Pode tentar de novo.";
      card.appendChild(f);
    }
    card.appendChild(el("label", { class: "ry-campo" }, [el("span", { class: "ry-rot", text: "Resposta proposta (pode editar)" }), ta]));
    card.appendChild(pend);
    var erro = el("div", { class: "ry-alerta erro", hidden: true, html: ico("alerta") + "<span></span>" });
    card.appendChild(erro);

    var bAprovar = R.botao(it.status === "falhou" ? "Tentar enviar de novo" : "Aprovar e enviar", "check", "ry-pri", aprovar);
    var bRejeitar = R.botao("Rejeitar", "x", "ry-perigo", mostrarRejeitar);
    var bVoltar = R.botao("Desfazer edição", null, "ry-peq", function () { ta.value = it.rascunho || ""; checar(); });
    var acoes = el("div", { class: "ry-linha ry-fim" }, [bVoltar, it.status === "aguardando" ? bRejeitar : null, bAprovar]);
    card.appendChild(acoes);
    var caixaRej = null;

    function editado() { return ta.value.trim() !== (it.rascunho || "").trim(); }
    function checar() {
      var tem = PENDENCIA.test(ta.value);
      pend.hidden = !tem;
      ta.classList.toggle("ry-pendente", tem);
      bAprovar.disabled = !podeAprovar || tem || !ta.value.trim();
      bAprovar.title = tem ? "Complete o trecho entre colchetes antes de aprovar" : "";
      bVoltar.hidden = !editado();
      bAprovar.querySelector("span").textContent = editado() ? "Aprovar com edição e enviar" :
        (it.status === "falhou" ? "Tentar enviar de novo" : "Aprovar e enviar");
    }
    ta.addEventListener("input", checar);
    bRejeitar.disabled = !podeAprovar;
    checar();

    function mostrarErro(msg) { erro.hidden = false; erro.querySelector("span").textContent = msg; }
    function aprovar() {
      erro.hidden = true;
      bAprovar.disabled = true; bAprovar.querySelector("span").textContent = "Enviando...";
      var corpo = editado() ? { texto: ta.value.trim() } : {};
      R.api(API + "/aprovacoes/" + it.id + "/aprovar", { method: "POST", body: corpo }).then(function (j) {
        if (j && j.ok) { R.aviso("Mensagem aprovada e enviada para " + (it.contato_nome || "o cliente") + "."); card.remove(); }
        else { mostrarErro("Não foi enviada. Confira a linha do WhatsApp e tente de novo."); checar(); }
        recarregar();
      }).catch(function (e) { mostrarErro(e.message); checar(); });
    }
    function mostrarRejeitar() {
      if (caixaRej) { caixaRej.querySelector("input").focus(); return; }
      var inp = el("input", { class: "ry-inp", placeholder: "Motivo (opcional, fica só para a equipe)", maxlength: 500 });
      var conf = R.botao("Confirmar rejeição", "x", "ry-perigo", function () {
        conf.disabled = true;
        R.api(API + "/aprovacoes/" + it.id + "/rejeitar", { method: "POST", body: { motivo: inp.value.trim() } }).then(function () {
          R.aviso("Rejeitada. Nada foi enviado ao cliente."); card.remove(); recarregar();
        }).catch(function (e) { conf.disabled = false; mostrarErro(e.message); });
      });
      var canc = R.botao("Cancelar", null, "ry-peq", function () { caixaRej.remove(); caixaRej = null; });
      caixaRej = el("div", { class: "ry-rejeitar" }, [
        el("div", { class: "ry-p", text: "Rejeitar não envia nada ao cliente. Se precisar, responda depois com outra mensagem." }),
        inp, el("div", { class: "ry-linha ry-fim" }, [canc, conf])
      ]);
      card.insertBefore(caixaRej, acoes);
      inp.focus();
    }
    return card;
  }

  /* ---------------------------------------------------------------- partida */
  R.vigiar(montarMenu);
  atualizarContagem();
  setInterval(atualizarContagem, 60000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) atualizarContagem(); });
  function pelaHash() { if (location.hash === HASH && R.token()) abrir(); }
  window.addEventListener("hashchange", pelaHash);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { setTimeout(pelaHash, 600); });
  else setTimeout(pelaHash, 600);
  window.ESCAprovacoes = { abrir: abrir, atualizar: atualizarContagem };
})();
