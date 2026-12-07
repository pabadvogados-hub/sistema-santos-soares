/* ATRIO - layout da Santos & Soares. JS leve: so marca/reestiliza, nao muda
   comportamento. (1) rotulos das areas no menu lateral; (2) mosaico da tela
   inicial: identifica cada cartao de modulo, poe o icone do menu e espelha os
   numeros dos alertas do topo (prazos, intimacoes, conversas) em serifa;
   (3) tira o emoji da saudacao e poe a data; (4) botao de menu no celular. */
(function () {
  "use strict";
  var H = document.documentElement;
  if (H.getAttribute("data-visual") !== "novo" || H.getAttribute("data-visual-tema") !== "atrio") return;

  var GRUPOS = [["Atendimento", 10, 19], ["Jurídico", 20, 29], ["Gestão", 30, 39], ["Administração", 40, 49]];
  /* [inicio do titulo do cartao em minusculas, id, area] */
  var MODS = [
    ["chat", "chat", "Atendimento"], ["crm", "crm", "Atendimento"], ["contatos", "contatos", "Atendimento"],
    ["comercial", "comercial", "Atendimento"], ["intake", "intake", "Atendimento"],
    ["clientes e processos", "casos", "Jurídico"], ["processos", "processos", "Jurídico"], ["tarefas", "tarefas", "Jurídico"],
    ["agenda", "agenda", "Jurídico"], ["intima", "intimacoes", "Jurídico"], ["controladoria", "controladoria", "Jurídico"],
    ["assinatura", "assinatura", "Jurídico"], ["operacional", "operacional", "Jurídico"],
    ["financeiro", "financeiro", "Gestão"], ["marketing", "marketing", "Gestão"], ["resultado", "portal", "Gestão"],
    ["rh", "rh", "Gestão"], ["usu", "usuarios", "Gestão"]
  ];
  /* alerta do topo -> cartao que mostra o numero */
  var NUMS = [
    [/conversa/i, "chat", "conversas não lidas"],
    [/prazo/i, "agenda", "prazos vencem hoje"],
    [/intima/i, "intimacoes", "intimações a tratar"]
  ];
  var EMOJI = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{FE0F}\u{200D}]/gu;
  var ICO = {};

  function at(el, k, v) {
    if (!el) return;
    if (v == null) { if (el.hasAttribute(k)) el.removeAttribute(k); }
    else if (el.getAttribute(k) !== v) el.setAttribute(k, v);
  }

  /* (1) menu lateral: rotulo da area no 1o item visivel de cada faixa de ordem */
  function menu() {
    var itens = document.querySelectorAll(".sidebar .nav-item");
    var primeiro = {};
    for (var i = 0; i < itens.length; i++) {
      var a = itens[i], o = parseInt(getComputedStyle(a).order, 10) || 0, g = null;
      if (a.offsetParent === null && getComputedStyle(a).display === "none") { at(a, "data-atrio-grupo", null); continue; }
      for (var j = 0; j < GRUPOS.length; j++) if (o >= GRUPOS[j][1] && o <= GRUPOS[j][2]) g = GRUPOS[j][0];
      if (!g && o === 45) g = "Gestão";
      a.__atG = g; a.__atO = o;
      if (g && (!primeiro[g] || o < primeiro[g].__atO)) primeiro[g] = a;
    }
    for (var k = 0; k < itens.length; k++) {
      var it = itens[k], g2 = it.__atG;
      at(it, "data-atrio-grupo", g2 && primeiro[g2] === it ? g2 : null);
    }
    /* icones do menu, para reaproveitar nos cartoes */
    var comTitulo = document.querySelectorAll(".sidebar .nav-item[title]");
    for (var n = 0; n < comTitulo.length; n++) {
      var t = comTitulo[n].title.trim().toLowerCase(), svg = comTitulo[n].querySelector("svg");
      if (ICO[t] || !svg || svg.innerHTML.length < 20) continue;
      var s = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="' + (svg.getAttribute("viewBox") || "0 0 24 24") +
        '" fill="none" stroke="#000" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + svg.innerHTML + "</svg>";
      ICO[t] = 'url("data:image/svg+xml,' + encodeURIComponent(s) + '")';
    }
  }

  /* (2) mosaico */
  function idDe(titulo) {
    for (var i = 0; i < MODS.length; i++) if (titulo.indexOf(MODS[i][0]) === 0) return MODS[i];
    return null;
  }
  function numeros() {
    var r = {}, als = document.querySelectorAll(".esc-topo .pt-al");
    for (var i = 0; i < als.length; i++) {
      if (als[i].hidden) continue; /* numero ainda nao chegou (ou a rota falhou): sem caixa vazia no cartao */
      var t = als[i].getAttribute("title") || "", b = als[i].querySelector("b");
      for (var j = 0; j < NUMS.length; j++) if (NUMS[j][0].test(t)) r[NUMS[j][1]] = { v: b ? b.textContent.trim() : "0", l: NUMS[j][2] };
    }
    return r;
  }
  function mosaico() {
    var cards = document.querySelectorAll(".grid-mods .mod-card");
    if (!cards.length) return;
    var nums = numeros();
    for (var i = 0; i < cards.length; i++) {
      var c = cards[i], h = c.querySelector("h3"), t = h ? h.textContent.trim().toLowerCase() : "";
      var m = idDe(t);
      at(c, "data-atrio-mod", m ? m[1] : null);
      at(c, "data-atrio-grupo", m ? m[2] : "Módulo");
      /* o bundle repete a casinha do Inicio em varios modulos: ai fica sem icone */
      var ico = ICO[t] && ICO[t] !== ICO["início"] ? ICO[t] : "";
      if (ico && c.style.getPropertyValue("--at-ico") !== ico) c.style.setProperty("--at-ico", ico);
      else if (!ico && c.style.getPropertyValue("--at-ico")) c.style.removeProperty("--at-ico");
      var n = m && nums[m[1]], box = c.querySelector(":scope > .atrio-num");
      if (n) {
        if (!box) {
          box = document.createElement("div");
          box.className = "atrio-num";
          box.setAttribute("aria-hidden", "true");
          box.appendChild(document.createElement("b"));
          box.appendChild(document.createElement("small"));
          c.appendChild(box);
        }
        if (box.firstChild.textContent !== n.v) box.firstChild.textContent = n.v;
        if (box.lastChild.textContent !== n.l) box.lastChild.textContent = n.l;
      } else if (box) box.remove();
    }
    /* (3) abertura: saudacao sem emoji */
    var ab = document.querySelector(".content > .grid-mods");
    ab = ab && ab.parentElement.firstElementChild;
    if (ab && ab.querySelector(":scope > h2")) {
      var h2 = ab.querySelector(":scope > h2");
      for (var k = 0; k < h2.childNodes.length; k++) {
        var no = h2.childNodes[k];
        if (no.nodeType === 3 && EMOJI.test(no.nodeValue)) { EMOJI.lastIndex = 0; no.nodeValue = no.nodeValue.replace(EMOJI, "").replace(/\s+$/, ""); }
        EMOJI.lastIndex = 0;
      }
    }
  }

  /* (4) celular: botao que abre/fecha o menu lateral */
  var botao = null, veu = null;
  function abre(sim) {
    at(H, "data-atrio-menu", sim ? "1" : null);
    if (botao) {
      botao.setAttribute("aria-expanded", sim ? "true" : "false");
      botao.setAttribute("aria-label", sim ? "Fechar menu" : "Abrir menu");
      botao.innerHTML = sim
        ? '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>'
        : '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h10"/></svg>';
    }
  }
  function celular() {
    if (!document.body) return;
    var temBarra = !!document.querySelector(".sidebar");
    if (!botao) {
      botao = document.createElement("button");
      botao.id = "atrio-menu"; botao.type = "button";
      botao.addEventListener("click", function () { abre(H.getAttribute("data-atrio-menu") !== "1"); });
      veu = document.createElement("div");
      veu.id = "atrio-veu";
      veu.addEventListener("click", function () { abre(false); });
      abre(false);
    }
    if (temBarra && !botao.isConnected) { document.body.appendChild(veu); document.body.appendChild(botao); }
    if (!temBarra && botao.isConnected) { abre(false); botao.remove(); veu.remove(); }
  }
  document.addEventListener("click", function (e) {
    if (H.getAttribute("data-atrio-menu") !== "1") return;
    var a = e.target && e.target.closest ? e.target.closest(".sidebar .nav-item, .sidebar .su-out") : null;
    if (a) setTimeout(function () { abre(false); }, 0);
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && H.getAttribute("data-atrio-menu") === "1") abre(false); });
  addEventListener("popstate", function () { abre(false); });

  function aplica() { menu(); mosaico(); celular(); }
  var fila = 0;
  function agenda() { if (!fila) fila = requestAnimationFrame(function () { fila = 0; aplica(); }); }
  function liga() {
    aplica();
    new MutationObserver(agenda).observe(document.body, { childList: true, subtree: true, characterData: true });
    addEventListener("resize", agenda);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", liga); else liga();
})();
