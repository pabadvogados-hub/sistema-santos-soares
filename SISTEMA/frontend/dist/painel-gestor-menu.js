/* Item "Painel do Gestor" no menu lateral (logo abaixo do Início).
   Abre o painel DENTRO do sistema (menu e topo continuam), num quadro sobre a área de conteúdo:
   /painel-gestor.html?embed=1 (visão geral, minha mesa e "Meus agentes trabalhando").
   Endereço direto: /#painel-gestor. Fecha ao trocar de tela.
   Depende de advp-base.js (window.ESCR). Não mexe no bundle. */
(function () {
  "use strict";
  if (window.__escPainelGestor || !window.ESCR) return;
  window.__escPainelGestor = true;
  var R = window.ESCR, el = R.el;
  var HASH = "#painel-gestor";
  var VER = "20261203_r5";
  var ICO = '<svg class="ry-ico" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="7" height="9" rx="1.5"/>' +
    '<rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/>' +
    '<rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>';
  var quadro = null, rotaAberta = "";

  /* navegação do sistema sem recarregar a página (usada também pelo painel embutido) */
  window.ESC_IR = function (rota) {
    fechar();
    if (/\.html($|\?)/.test(rota)) { location.href = rota; return; }
    if (location.pathname !== rota) { history.pushState({}, "", rota); window.dispatchEvent(new PopStateEvent("popstate")); }
  };

  function posicionar() {
    if (!quadro) return;
    var sb = document.querySelector(".sidebar"), tb = document.querySelector(".topbar");
    var esq = sb ? Math.max(0, Math.round(sb.getBoundingClientRect().right)) : 0;
    var topo = tb ? Math.max(0, Math.round(tb.getBoundingClientRect().bottom)) : 0;
    if (window.innerWidth < 760) esq = 0;            // celular: o menu vira flutuante
    // trilho que expande no hover (layout comando) fica por cima: usa a largura recolhida
    if (sb && document.documentElement.getAttribute("data-visual-tema") === "comando" && esq > 120) esq = 68;
    quadro.style.left = esq + "px";
    quadro.style.top = topo + "px";
  }

  function abrir() {
    rotaAberta = location.pathname;
    if (!quadro) {
      quadro = el("div", { id: "esc-pg-quadro" });
      quadro.style.cssText = "position:fixed;right:0;bottom:0;left:0;top:0;z-index:5;";
      var fr = document.createElement("iframe");
      fr.title = "Painel do Gestor";
      fr.src = "/painel-gestor.html?embed=1&v=" + VER;
      fr.style.cssText = "border:0;width:100%;height:100%;display:block;background:transparent";
      fr.setAttribute("allowtransparency", "true");
      quadro.appendChild(fr);
      document.body.appendChild(quadro);
      window.addEventListener("resize", posicionar);
    }
    quadro.hidden = false;
    var cor = getComputedStyle(document.body).backgroundColor;
    quadro.style.background = (cor && cor !== "rgba(0, 0, 0, 0)") ? cor : (localStorage.getItem("esc_tema") === "claro" ? "#F6F3F1" : "#0A0809");
    document.documentElement.setAttribute("data-pg-aberto", "1");
    if (location.hash !== HASH) history.replaceState(history.state, "", location.pathname + location.search + HASH);
    posicionar(); setTimeout(posicionar, 300);
    marcar();
  }

  function fechar() {
    if (!quadro || quadro.hidden) return;
    quadro.hidden = true;
    document.documentElement.removeAttribute("data-pg-aberto");
    if (location.hash === HASH) history.replaceState(history.state, "", location.pathname + location.search);
    marcar();
  }
  window.ESC_PAINEL_ABRIR = abrir;

  var apagados = [];
  function marcar() {
    var aberto = !!(quadro && !quadro.hidden);
    var item = document.querySelector(".sidebar [data-esc-painel-gestor]");
    if (item) item.classList.toggle("active", aberto);
    if (aberto) {
      // so o Painel do Gestor fica aceso enquanto ele estiver aberto
      document.querySelectorAll(".sidebar a.nav-item.active:not([data-esc-painel-gestor])").forEach(function (a) {
        a.classList.remove("active"); if (apagados.indexOf(a) < 0) apagados.push(a);
      });
    } else if (apagados.length) {
      apagados.forEach(function (a) { if (a.isConnected && a.getAttribute("href") === location.pathname) a.classList.add("active"); });
      apagados = [];
    }
  }

  function montarMenu() {
    var bar = document.querySelector(".sidebar");
    if (!bar || !R.token()) return;
    var item = bar.querySelector("[data-esc-painel-gestor]");
    var ancora = bar.querySelector('a.nav-item[href="/"]') || bar.querySelector("a.nav-item");
    if (!ancora) return;
    if (!item) {
      item = el("a", { class: "nav-item ry-nav-aprov", href: "/" + HASH, "data-esc-painel-gestor": "1",
                        title: "Painel do Gestor", role: "button",
                        on: { click: function (ev) { ev.preventDefault(); abrir(); } } });
      item.innerHTML = '<span class="ico">' + ICO + '</span><span class="ry-nav-txt">Painel do Gestor</span>';
    }
    if (ancora.nextElementSibling !== item) ancora.insertAdjacentElement("afterend", item);
    item.querySelector(".ry-nav-txt").hidden = bar.classList.contains("collapsed");
    // trocou de tela (clique em outro item do menu): fecha o painel
    if (quadro && !quadro.hidden && location.pathname !== rotaAberta) fechar();
    // endereço direto /#painel-gestor
    if (location.hash === HASH && (!quadro || quadro.hidden)) abrir();
    marcar();
    posicionar();
  }

  // qualquer link para a página antiga do painel abre embutido
  document.addEventListener("click", function (ev) {
    var a = ev.target && ev.target.closest && ev.target.closest('a[href^="/painel-gestor.html"]');
    if (!a || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
    ev.preventDefault(); abrir();
  }, true);
  // clique em item do menu com o painel aberto e já na mesma rota (ex.: Início estando em /)
  document.addEventListener("click", function (ev) {
    if (!quadro || quadro.hidden) return;
    var a = ev.target && ev.target.closest && ev.target.closest(".sidebar a.nav-item:not([data-esc-painel-gestor])");
    if (a) fechar();
  }, true);
  document.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && quadro && !quadro.hidden && !document.querySelector("[data-aberta]")) fechar(); });

  R.vigiar(montarMenu);
})();
