/* PAUTA - camada leve de JS do layout "o que precisa de voce hoje".
   So marca/agrupa elementos que ja existem e acrescenta o resumo do dia na tela inicial,
   lendo os numeros que o topo (#esc-topo) ja busca. Nao chama API, nao troca rota sozinho,
   nao remove nada que o React desenhou. */
(function () {
  "use strict";
  var H = document.documentElement;
  if (H.getAttribute("data-visual") !== "novo" || H.getAttribute("data-visual-tema") !== "pauta") return;

  /* modulos que vao para a coluna "Prazos e agenda" */
  var HOJE = { "/agenda": 1, "/intimacoes": 2, "/controladoria": 3, "/tarefas": 4 };
  var LINHAS = [
    { k: "prazos", rota: "/agenda", nome: "Prazos que vencem hoje" },
    { k: "intimacoes", rota: "/intimacoes", nome: "Intimações não tratadas" },
    { k: "naoLidas", rota: "/chat", nome: "Conversas não lidas" }
  ];
  var EMOJI = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}\u{200D}]/gu;

  function at(el, k, v) { if (!el) return; if (v == null) { if (el.hasAttribute(k)) el.removeAttribute(k); } else if (el.getAttribute(k) !== v) el.setAttribute(k, v); }

  function rota() {
    var r = (location.pathname.split("/")[1] || "inicio").toLowerCase();
    at(H, "data-pa-rota", r);
  }

  /* trilho: rotulo flutuante sai do title (evita o balao nativo em dobro) */
  function trilho() {
    var itens = document.querySelectorAll(".sidebar .nav-item");
    for (var i = 0; i < itens.length; i++) {
      var a = itens[i];
      var tip = a.getAttribute("title") || a.getAttribute("data-pa-tip") || a.getAttribute("aria-label") || (a.textContent || "").trim();
      if (!tip) continue;
      at(a, "data-pa-tip", tip);
      if (!a.getAttribute("aria-label")) a.setAttribute("aria-label", tip);
      if (a.hasAttribute("title")) a.removeAttribute("title");
    }
  }

  function navPorNome(nome) {
    var itens = document.querySelectorAll(".sidebar a.nav-item");
    for (var i = 0; i < itens.length; i++) {
      var t = itens[i].getAttribute("data-pa-tip") || itens[i].getAttribute("title") || (itens[i].textContent || "").trim();
      if (t === nome) return itens[i];
    }
    return null;
  }

  function irPara(r) {
    var a = document.querySelector('.sidebar a.nav-item[href="' + r + '"]');
    if (a) { a.click(); return; }
    var b = document.querySelector('#esc-topo .pt-al[data-ir="' + r + '"]');
    if (b) b.click();
  }

  /* numeros do dia: os mesmos que o topo ja mostra */
  function numeros() {
    var out = { total: 0, conhecido: false };
    LINHAS.forEach(function (l) {
      var b = document.querySelector('#esc-topo b[data-n="' + l.k + '"]');
      var v = null;
      if (b && b.parentElement && !b.parentElement.hidden) {
        var txt = (b.textContent || "").trim();
        if (txt !== "") { v = txt === "99+" ? 99 : parseInt(txt, 10); if (isNaN(v)) v = null; }
      }
      out[l.k] = v;
      if (v != null) { out.total += v; out.conhecido = true; }
    });
    return out;
  }

  function frase(n) {
    var partes = [];
    if (n.prazos) partes.push(n.prazos + (n.prazos === 1 ? " prazo vence hoje" : " prazos vencem hoje"));
    if (n.intimacoes) partes.push(n.intimacoes + (n.intimacoes === 1 ? " intimação para tratar" : " intimações para tratar"));
    if (n.naoLidas) partes.push(n.naoLidas + (n.naoLidas === 1 ? " conversa sem resposta" : " conversas sem resposta"));
    if (!partes.length) return "Nenhum prazo vencendo, nenhuma intimação pendente e nenhuma conversa sem resposta.";
    if (partes.length === 1) return partes[0] + ".";
    return partes.slice(0, -1).join(", ") + " e " + partes[partes.length - 1] + ".";
  }

  function dataCurta() {
    try {
      var s = new Date().toLocaleDateString("pt-BR", { weekday: "short", day: "2-digit", month: "short" });
      return s.replace(/\./g, "");
    } catch (e) { return ""; }
  }

  function montaHoje() {
    var el = document.createElement("aside");
    el.className = "pa-hoje";
    el.setAttribute("aria-label", "Hoje");
    var cab = document.createElement("div");
    cab.className = "pa-hoje-cab";
    cab.innerHTML = "<b>Hoje</b><span></span>";
    el.appendChild(cab);
    LINHAS.forEach(function (l) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "pa-hoje-l";
      b.setAttribute("data-k", l.k);
      b.innerHTML = "<i aria-hidden=\"true\"></i><span></span><b>–</b>";
      b.querySelector("span").textContent = l.nome;
      b.addEventListener("click", function () { irPara(l.rota); });
      el.appendChild(b);
    });
    return el;
  }

  function montaNum() {
    var el = document.createElement("div");
    el.className = "pa-num";
    el.innerHTML = '<div class="pa-num-n" aria-hidden="true">–</div><div class="pa-num-txt"><b></b><span></span></div>';
    return el;
  }

  function pintaHoje(hero) {
    var n = numeros();
    var num = hero.querySelector(".pa-num"), hj = hero.querySelector(".pa-hoje");
    if (num) {
      var big = num.querySelector(".pa-num-n"), tit = num.querySelector(".pa-num-txt b"), sub = num.querySelector(".pa-num-txt span");
      var valor = n.conhecido ? String(n.total > 99 ? "99+" : n.total) : "–";
      if (big.textContent !== valor) big.textContent = valor;
      var t = !n.conhecido ? "Carregando o seu dia…" : (n.total === 1 ? "item precisa de você hoje" : (n.total === 0 ? "pendências para hoje" : "itens precisam de você hoje"));
      if (tit.textContent !== t) tit.textContent = t;
      var s = n.conhecido ? frase(n) : "Prazos, intimações e conversas aparecem aqui assim que chegam.";
      if (sub.textContent !== s) sub.textContent = s;
      at(num, "aria-label", n.conhecido ? valor + " " + t : null);
      at(num, "role", "status");
    }
    if (hj) {
      var d = hj.querySelector(".pa-hoje-cab span"), dc = dataCurta();
      if (d && d.textContent !== dc) d.textContent = dc;
      LINHAS.forEach(function (l) {
        var b = hj.querySelector('.pa-hoje-l[data-k="' + l.k + '"]');
        if (!b) return;
        var v = n[l.k], txt = v == null ? "–" : (v > 99 ? "99+" : String(v));
        var bb = b.querySelector("b");
        if (bb.textContent !== txt) bb.textContent = txt;
        at(b, "data-tem", v ? "1" : null);
        at(b, "aria-label", l.nome + ": " + txt);
      });
    }
  }

  function inicio() {
    var grid = document.querySelector(".content > .grid-mods");
    if (!grid) return;
    var hero = grid.previousElementSibling;
    if (hero && hero.querySelector(":scope > h2")) {
      if (!hero.classList.contains("pa-hero")) hero.classList.add("pa-hero");
      /* sem emoji no cumprimento */
      var h2 = hero.querySelector(":scope > h2");
      var w = document.createTreeWalker(h2, NodeFilter.SHOW_TEXT, null);
      var tn;
      while ((tn = w.nextNode())) {
        if (EMOJI.test(tn.nodeValue)) { EMOJI.lastIndex = 0; tn.nodeValue = tn.nodeValue.replace(EMOJI, "").replace(/\s+$/, ""); }
        EMOJI.lastIndex = 0;
      }
      if (!hero.querySelector(":scope > .pa-num")) hero.appendChild(montaNum());
      if (!hero.querySelector(":scope > .pa-hoje")) hero.appendChild(montaHoje());
      pintaHoje(hero);
    }

    var cards = grid.querySelectorAll(":scope > .mod-card");
    var grupos = { hoje: [], mods: [] };
    for (var i = 0; i < cards.length; i++) {
      var c = cards[i], h = c.querySelector("h3"), nome = h ? h.textContent.trim() : "";
      var nav = nome ? navPorNome(nome) : null, r = nav ? nav.getAttribute("href") : "";
      at(c, "data-pa-r", r || null);
      var g = HOJE[r] ? "hoje" : "mods";
      at(c, "data-pa-grupo", g);
      grupos[g].push(c);
      /* icone: o mesmo do trilho */
      var ico = c.querySelector(":scope > .pa-ico");
      if (!ico) {
        ico = document.createElement("span");
        ico.className = "pa-ico";
        ico.setAttribute("aria-hidden", "true");
        c.insertBefore(ico, c.firstChild);
      }
      if (nav && !ico.firstChild) {
        var svg = nav.querySelector(".ico svg");
        if (svg) ico.appendChild(svg.cloneNode(true));
      }
    }
    grupos.hoje.sort(function (a, b) { return HOJE[a.getAttribute("data-pa-r")] - HOJE[b.getAttribute("data-pa-r")]; });
    grupos.hoje.forEach(function (c, k) { at(c, "data-pa-ord", String(k + 1)); });
    grupos.mods.forEach(function (c) { at(c, "data-pa-ord", null); });
    ["hoje", "mods"].forEach(function (g) {
      var lista = grupos[g];
      for (var j = 0; j < lista.length; j++) {
        var pos = (j === 0 ? "ini" : "") + (j === lista.length - 1 ? (j === 0 ? " fim" : "fim") : "");
        at(lista[j], "data-pa-pos", pos || null);
      }
    });
    if (grupos.hoje.length) grid.classList.add("pa-tem-hoje"); else grid.classList.remove("pa-tem-hoje");
  }

  function aplica() { rota(); trilho(); inicio(); }

  /* rotulo do trilho acompanha o item mesmo com o trilho rolado */
  function miraTip(e) {
    var a = e.target && e.target.closest ? e.target.closest(".sidebar .nav-item") : null;
    if (!a) return;
    var r = a.getBoundingClientRect();
    a.style.setProperty("--pa-tip-y", Math.round(r.top + r.height / 2) + "px");
  }
  document.addEventListener("mouseover", miraTip, true);
  document.addEventListener("focusin", miraTip, true);

  var fila = 0;
  function agenda() { if (!fila) fila = requestAnimationFrame(function () { fila = 0; aplica(); }); }

  function vigiaTopo() {
    var t = document.getElementById("esc-topo");
    if (!t || t.__pa) return;
    t.__pa = 1;
    new MutationObserver(agenda).observe(t, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["hidden", "class"] });
  }

  ["pushState", "replaceState"].forEach(function (f) {
    var o = history[f];
    history[f] = function () { var x = o.apply(this, arguments); setTimeout(aplica, 0); return x; };
  });
  addEventListener("popstate", function () { setTimeout(aplica, 0); });

  function liga() {
    aplica();
    vigiaTopo();
    new MutationObserver(function () { agenda(); vigiaTopo(); }).observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", liga); else liga();
})();
