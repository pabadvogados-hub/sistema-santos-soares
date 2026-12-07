/* Visual GABINETE (Santos & Soares): navegacao no topo + inicio editorial.
   So marca e reestiliza: nao move nem recria os links do sistema. Os itens que nao cabem na faixa
   ganham data-gab-fora (o CSS esconde) e aparecem no menu "Mais" (no celular, "Menu" com tudo);
   clicar no menu dispara o clique do link original, entao rotas e permissoes seguem as do sistema. */
(function () {
  "use strict";
  var H = document.documentElement;
  if (H.getAttribute("data-visual") !== "novo" || H.getAttribute("data-visual-tema") !== "gabinete") return;

  var ESTREITO = window.matchMedia ? matchMedia("(max-width: 860px)") : { matches: false };
  var SETA = '<svg class="gab-seta" viewBox="0 0 24 24" aria-hidden="true"><polyline points="6 9 12 15 18 9"/></svg>';
  var HAMB = '<svg class="gab-hamb" viewBox="0 0 24 24" aria-hidden="true"><line x1="4" y1="7" x2="20" y2="7"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17" x2="20" y2="17"/></svg>';
  var EMOJI = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}\u{200D}]/gu;

  function at(el, k, v) { if (!el) return; if (v == null) { if (el.hasAttribute(k)) el.removeAttribute(k); } else if (el.getAttribute(k) !== v) el.setAttribute(k, v); }
  function barra() { return document.querySelector(".shell > .sidebar") || document.querySelector(".sidebar"); }
  function itens(sb) { return sb ? [].slice.call(sb.querySelectorAll(":scope > .nav-item")) : []; }
  function nomeDe(a) {
    if (a.classList.contains("ry-nav-aprov")) return "Aguardando aprovação";
    return (a.getAttribute("title") || a.textContent || "").trim();
  }

  /* ---------------------------------------------------------------- rota */
  function rota() {
    var r = (location.pathname.split("/")[1] || "inicio").toLowerCase();
    at(H, "data-gab-rota", r);
  }

  /* ---------------------------------------------------------------- inicio: capa editorial */
  function capa() {
    var grade = document.querySelector(".content .grid-mods");
    var hero = grade && grade.previousElementSibling;
    if (!hero || !hero.querySelector("h2")) return;
    at(hero, "data-gab", "capa");
    var tot = grade.querySelectorAll(".mod-card").length;
    var lib = grade.querySelectorAll(".mod-card:not(.locked)").length;
    at(hero, "data-gab-rotulo", "Sumário  ·  " + tot + " módulos" + (lib < tot ? ", " + lib + " liberados" : ""));
    /* sem emoji no titulo (so ajusta o texto do no, o React continua dono dele) */
    var h2 = hero.querySelector("h2"), w = document.createTreeWalker(h2, NodeFilter.SHOW_TEXT), n;
    while ((n = w.nextNode())) {
      EMOJI.lastIndex = 0;
      if (!EMOJI.test(n.nodeValue)) continue;
      var limpo = n.nodeValue.replace(EMOJI, "").replace(/\s+$/, "");
      if (limpo !== n.nodeValue) n.nodeValue = limpo;
    }
  }

  /* ---------------------------------------------------------------- faixa do topo */
  var botao = null, ultimaLarg = -1, expandiu = false;
  function garanteBotao(sb) {
    if (botao && botao.parentNode === sb) return botao;
    botao = document.getElementById("gab-mais");
    if (!botao) {
      botao = document.createElement("button");
      botao.id = "gab-mais";
      botao.type = "button";
      botao.setAttribute("aria-haspopup", "true");
      botao.setAttribute("aria-expanded", "false");
      botao.innerHTML = HAMB + '<span class="gab-rot">Mais</span>' + SETA;
      botao.addEventListener("click", function (ev) { ev.preventDefault(); ev.stopPropagation(); alterna(); });
    }
    sb.appendChild(botao);
    return botao;
  }
  function largura(el) {
    if (!el || !el.offsetParent) return 0;
    var cs = getComputedStyle(el);
    return el.getBoundingClientRect().width + (parseFloat(cs.marginLeft) || 0) + (parseFloat(cs.marginRight) || 0);
  }
  function arruma() {
    var sb = barra();
    if (!sb) return;
    /* menu recolhido em outro visual some com os nomes: abre uma vez */
    if (sb.classList.contains("collapsed") && !expandiu) {
      var tg = sb.querySelector(".sidebar-toggle");
      if (tg) { expandiu = true; tg.click(); return; }
    }
    var b = garanteBotao(sb), lista = itens(sb), estreito = ESTREITO.matches;
    var rot = b.querySelector(".gab-rot");
    if (rot) rot.textContent = estreito ? "Menu" : "Mais";
    b.setAttribute("aria-label", estreito ? "Abrir o menu de módulos" : "Mais módulos");
    var algumFora = false;
    if (estreito) {
      lista.forEach(function (a) { at(a, "data-gab-fora", "1"); });
      algumFora = lista.length > 0;
    } else {
      lista.forEach(function (a) { at(a, "data-gab-fora", null); });
      b.hidden = false;
      var cs = getComputedStyle(sb);
      var livre = sb.clientWidth - (parseFloat(cs.paddingLeft) || 0) - (parseFloat(cs.paddingRight) || 0);
      livre -= largura(sb.querySelector(".ws"));
      livre -= largura(sb.querySelector("#esc-aparencia"));
      livre -= largura(sb.querySelector(".side-user"));
      livre -= 24; /* respiro antes do grupo da direita */
      var soma = 0, ws = lista.map(largura);
      ws.forEach(function (x) { soma += x; });
      if (soma > livre) {
        var cabe = livre - largura(b), acc = 0, cortou = false;
        lista.forEach(function (a, i) {
          if (!cortou && acc + ws[i] <= cabe) { acc += ws[i]; return; }
          cortou = true; at(a, "data-gab-fora", "1"); algumFora = true;
        });
      }
    }
    b.hidden = !algumFora;
    marcaAtivo();
    medeCabecalho();
  }
  /* "Mais" sublinhado quando o modulo aberto esta dentro dele */
  function marcaAtivo() {
    if (!botao) return;
    var dentro = !ESTREITO.matches && !!document.querySelector(".sidebar > .nav-item.active[data-gab-fora]");
    at(botao, "data-ativo", dentro ? "1" : null);
  }

  /* altura da faixa + cabecalho: CRM/Chat usam a tela inteira */
  function medeCabecalho() {
    var sb = barra(), tb = document.querySelector(".main > .topbar");
    var h = (sb ? sb.getBoundingClientRect().height : 0) + (tb ? tb.getBoundingClientRect().height : 0);
    if (h > 0) { var v = Math.round(h) + "px"; if (H.style.getPropertyValue("--gb-cab") !== v) H.style.setProperty("--gb-cab", v); }
  }

  /* ---------------------------------------------------------------- menu Mais / Menu */
  var painel = null, cortina = null;
  function fecha(devolveFoco) {
    if (painel) { painel.remove(); painel = null; }
    if (cortina) { cortina.remove(); cortina = null; }
    if (botao) botao.setAttribute("aria-expanded", "false");
    if (devolveFoco && botao) botao.focus();
  }
  function alterna() { if (painel) fecha(false); else abre(); }
  function item(a, num) {
    var bt = document.createElement("button");
    bt.type = "button"; bt.className = "gab-it";
    if (a.classList.contains("active")) bt.setAttribute("aria-current", "page");
    var n = document.createElement("span"); n.className = "gab-n"; n.setAttribute("aria-hidden", "true");
    var t = document.createElement("b"); t.textContent = nomeDe(a);
    bt.appendChild(n); bt.appendChild(t);
    var selo = a.querySelector(".ry-selo:not([hidden]), .cnt");
    if (selo && selo.textContent.trim()) { var q = document.createElement("span"); q.className = "gab-q"; q.textContent = selo.textContent.trim(); bt.appendChild(q); }
    bt.addEventListener("click", function () { fecha(false); a.click(); });
    return bt;
  }
  function abre() {
    var sb = barra();
    if (!sb || !botao) return;
    var estreito = ESTREITO.matches;
    painel = document.createElement("div");
    painel.id = "gab-menu";
    painel.setAttribute("role", "dialog");
    painel.setAttribute("aria-label", estreito ? "Menu de módulos" : "Mais módulos");
    if (!estreito) {
      var tit = document.createElement("p"); tit.className = "gab-menu-tit"; tit.textContent = "Mais módulos";
      painel.appendChild(tit);
    }
    var grupo = null, lista = null, num = 0, nItens = 0;
    [].forEach.call(sb.children, function (el) {
      if (el.classList.contains("nav-sep")) { grupo = el.textContent.trim(); lista = null; return; }
      if (!el.classList.contains("nav-item")) return;
      num++;
      if (!el.hasAttribute("data-gab-fora")) return;
      if (!lista) {
        if (grupo && (estreito || nItens > 0 || grupo !== "Módulos")) {
          var g = document.createElement("span"); g.className = "gab-grupo"; g.textContent = grupo; painel.appendChild(g);
        }
        lista = document.createElement("div"); lista.className = "gab-lista"; painel.appendChild(lista);
      }
      lista.appendChild(item(el, num)); nItens++;
    });
    [].forEach.call(painel.querySelectorAll(".gab-lista"), function (l) { if (!estreito && l.children.length < 4) l.classList.add("um"); });
    if (estreito) {
      var pe = document.createElement("div"); pe.className = "gab-pe";
      var ap = document.getElementById("esc-aparencia");
      if (ap) { var b1 = document.createElement("button"); b1.type = "button"; b1.textContent = "Aparência"; b1.addEventListener("click", function (ev) { ev.stopPropagation(); fecha(false); ap.click(); }); pe.appendChild(b1); }
      [].forEach.call(sb.querySelectorAll(".side-user .su-out"), function (s) {
        var b2 = document.createElement("button"); b2.type = "button"; b2.textContent = s.getAttribute("title") || "Sair";
        b2.addEventListener("click", function () { fecha(false); s.click(); });
        pe.appendChild(b2);
      });
      painel.appendChild(pe);
      cortina = document.createElement("div"); cortina.id = "gab-cortina";
      cortina.addEventListener("click", function () { fecha(false); });
      document.body.appendChild(cortina);
    }
    document.body.appendChild(painel);
    if (!estreito) {
      var r = botao.getBoundingClientRect(), w = painel.offsetWidth;
      var esq = Math.max(12, Math.min(window.innerWidth - w - 12, r.right - w));
      painel.style.left = Math.round(esq) + "px";
    }
    botao.setAttribute("aria-expanded", "true");
    var primeiro = painel.querySelector('.gab-it[aria-current="page"]') || painel.querySelector(".gab-it");
    if (primeiro) primeiro.focus({ preventScroll: true });
  }
  document.addEventListener("click", function (ev) {
    if (!painel) return;
    if (painel.contains(ev.target) || (botao && botao.contains(ev.target))) return;
    fecha(false);
  }, true);
  document.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && painel) fecha(true); });

  /* ---------------------------------------------------------------- ciclo */
  var fila = 0, rotaAnt = "";
  function aplica() {
    rota();
    if (location.pathname !== rotaAnt) { rotaAnt = location.pathname; fecha(false); }
    capa();
    var sb = barra(), larg = sb ? sb.clientWidth : 0;
    var n = itens(sb).length + ":" + (sb && sb.classList.contains("collapsed") ? 1 : 0) + ":" + larg + ":" + (document.getElementById("esc-aparencia") ? 1 : 0);
    if (n !== ultimaLarg || !botao || !sb || botao.parentNode !== sb) { ultimaLarg = n; arruma(); }
    else { marcaAtivo(); medeCabecalho(); }
  }
  function agenda() { if (!fila) fila = requestAnimationFrame(function () { fila = 0; aplica(); }); }
  function liga() {
    aplica();
    new MutationObserver(agenda).observe(document.body, { childList: true, subtree: true });
    window.addEventListener("resize", function () { ultimaLarg = -1; fecha(false); agenda(); });
    if (ESTREITO.addEventListener) ESTREITO.addEventListener("change", function () { ultimaLarg = -1; fecha(false); agenda(); });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { ultimaLarg = -1; agenda(); });
    window.addEventListener("popstate", agenda);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", liga); else liga();
})();
