/* CLAUDE - layout da Santos & Soares com a cara do claude.ai. JS leve: so monta
   estrutura em volta do bundle, nao muda comportamento.
   (1) barra lateral: botao "Nova conversa" no topo e areas recolhiveis;
   (2) tela inicial: saudacao em serifa + caixa de pergunta (busca modulos e
       acoes; Enter pesquisa contato/conversa na tela Contatos) + chips;
   (3) cartoes de modulo com o icone do menu e o numero do dia;
   (4) botao de menu no celular. */
(function () {
  "use strict";
  var H = document.documentElement;
  if (H.getAttribute("data-visual") !== "novo" || H.getAttribute("data-visual-tema") !== "claude") return;

  var GRUPOS = [["Atendimento", 10, 19], ["Jurídico", 20, 29], ["Gestão", 30, 39], ["Administração", 40, 49]];
  var CHAVE_REC = "esc_claude_recolhidos";
  var EMOJI = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{FE0F}\u{200D}]/gu;
  var SVG = function (d, w) {
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="' + (w || 1.7) +
      '" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + "</svg>";
  };
  var I = {
    mais: SVG('<path d="M12 5v14M5 12h14"/>', 2),
    seta: SVG('<path d="M12 19V5M5 12l7-7 7 7"/>', 2),
    chev: SVG('<path d="M6 9l6 6 6-6"/>', 2),
    busca: SVG('<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>'),
    chat: SVG('<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>'),
    lead: SVG('<circle cx="9" cy="8" r="3.5"/><path d="M3 20c.8-3.4 3.2-5 6-5s5.2 1.6 6 5M17 8v6M14 11h6"/>'),
    relogio: SVG('<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>'),
    peca: SVG('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>'),
    check: SVG('<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8.5 12.5l2.5 2.5 4.5-5"/>'),
    dinheiro: SVG('<rect x="3" y="6" width="18" height="12" rx="2.5"/><circle cx="12" cy="12" r="2.5"/><path d="M7 9.5v5M17 9.5v5"/>'),
    ir: SVG('<path d="M5 12h14M13 6l6 6-6 6"/>'),
    menu: SVG('<path d="M4 7h16M4 12h16M4 17h10"/>', 2),
    fechar: SVG('<path d="M6 6l12 12M18 6L6 18"/>', 2)
  };

  function at(el, k, v) {
    if (!el) return;
    if (v == null) { if (el.hasAttribute(k)) el.removeAttribute(k); }
    else if (el.getAttribute(k) !== v) el.setAttribute(k, v);
  }
  function token() { try { return localStorage.getItem("esc_token") || ""; } catch (e) { return ""; } }
  function nomeJWT() {
    try {
      var p = token().split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
      var j = JSON.parse(decodeURIComponent(escape(atob(p + "===".slice((p.length + 3) % 4)))));
      return String(j.nome || "");
    } catch (e) { return ""; }
  }
  function ir(rota, depois) {
    if (location.pathname !== rota) { history.pushState({}, "", rota); window.dispatchEvent(new PopStateEvent("popstate")); }
    if (depois) setTimeout(depois, 450);
  }
  function clicarBotao(inicio, n) {
    if (n == null) n = 14;
    var b = Array.prototype.find.call(document.querySelectorAll(".content button"), function (x) {
      return (x.textContent || "").trim().indexOf(inicio) === 0;
    });
    if (b) { b.click(); return; }
    if (n > 0) setTimeout(function () { clicarBotao(inicio, n - 1); }, 250);
  }
  /* escreve na busca da tela Contatos e dispara a pesquisa dela */
  function buscarContato(txt, n) {
    if (n == null) n = 16;
    var inp = document.querySelector('.content input[type="search"], .content input[type="text"], .content input:not([type])');
    if (!inp) { if (n > 0) setTimeout(function () { buscarContato(txt, n - 1); }, 250); return; }
    var set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    set.call(inp, txt);
    inp.dispatchEvent(new Event("input", { bubbles: true }));
    inp.focus();
    setTimeout(function () {
      var f = inp.form;
      if (f && f.requestSubmit) f.requestSubmit();
      else inp.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    }, 120);
  }

  var ACOES = [
    { t: "Nova conversa", s: "WhatsApp do escritório", ico: "chat", faz: function () { ir("/chat", function () { clicarBotao("+ Novo cliente"); }); } },
    { t: "Novo lead", s: "Entra no funil do CRM", ico: "lead", faz: function () { ir("/crm", function () { clicarBotao("+ Novo cliente"); }); } },
    { t: "Prazos de hoje", s: "Agenda", ico: "relogio", n: "prazo", faz: function () { ir("/agenda"); } },
    { t: "Produzir peça", s: "Peças no timbrado", ico: "peca", faz: function () { ir("/pecas"); } },
    { t: "Tarefas", s: "Da equipe", ico: "check", faz: function () { ir("/tarefas"); } },
    { t: "Financeiro", s: "Cobranças e Asaas", ico: "dinheiro", faz: function () { ir("/financeiro"); } }
  ];

  /* ------------------------------------------------ (1) barra lateral */
  var ICO = {};
  function recolhidos() { try { return JSON.parse(localStorage.getItem(CHAVE_REC) || "[]"); } catch (e) { return []; } }
  function grava(l) { try { localStorage.setItem(CHAVE_REC, JSON.stringify(l)); } catch (e) {} }
  var novo = null;
  function menu() {
    var bar = document.querySelector(".sidebar");
    if (!bar) return;
    if (!novo) {
      novo = document.createElement("button");
      novo.type = "button"; novo.className = "cl-novo"; novo.title = "Nova conversa";
      novo.innerHTML = '<span class="cl-novo-ic">' + I.mais + '</span><span class="cl-novo-txt">Nova conversa</span>';
      novo.addEventListener("click", function () { ACOES[0].faz(); });
    }
    if (novo.parentElement !== bar) bar.insertBefore(novo, bar.firstChild);

    var itens = bar.querySelectorAll(".nav-item"), primeiro = {}, rec = recolhidos();
    for (var i = 0; i < itens.length; i++) {
      var a = itens[i], o = parseInt(getComputedStyle(a).order, 10) || 0, g = null;
      for (var j = 0; j < GRUPOS.length; j++) if (o >= GRUPOS[j][1] && o <= GRUPOS[j][2]) g = GRUPOS[j][0];
      if (!g && o === 45) g = "Gestão";
      a.__clG = g; a.__clO = o;
      if (g && (!primeiro[g] || o < primeiro[g].__clO)) primeiro[g] = a;
      var esconde = g && rec.indexOf(g) >= 0 && !a.classList.contains("active");
      at(a, "data-cl-oculto", esconde ? "1" : null);
    }
    GRUPOS.forEach(function (gr) {
      var nome = gr[0], alvo = primeiro[nome], b = bar.querySelector('.cl-grupo[data-g="' + nome + '"]');
      if (!alvo) { if (b) b.remove(); return; }
      if (!b) {
        b = document.createElement("button");
        b.type = "button"; b.className = "cl-grupo"; b.setAttribute("data-g", nome);
        b.innerHTML = "<span>" + nome + "</span>" + I.chev;
        b.addEventListener("click", function () {
          var l = recolhidos(), k = l.indexOf(nome);
          if (k >= 0) l.splice(k, 1); else l.push(nome);
          grava(l); menu();
        });
      }
      var aberto = rec.indexOf(nome) < 0;
      at(b, "aria-expanded", aberto ? "true" : "false");
      var ord = String(alvo.__clO);
      if (b.style.order !== ord) b.style.order = ord;
      if (b.nextElementSibling !== alvo) alvo.parentElement.insertBefore(b, alvo);
    });
    /* a casinha do Inicio repetida em outros itens vira o icone proprio */
    var casa = bar.querySelector('.nav-item[href="/"] .ico svg');
    casa = casa ? casa.innerHTML : "";
    if (casa) bar.querySelectorAll(".nav-item").forEach(function (a) {
      if (a.getAttribute("href") === "/") return;
      var sv = a.querySelector(".ico svg"), r = caminho((a.title || a.textContent || "").trim().toLowerCase());
      if (sv && r && sv.innerHTML === casa) {
        sv.setAttribute("viewBox", "0 0 24 24"); sv.setAttribute("fill", "none"); sv.setAttribute("stroke", "currentColor");
        sv.innerHTML = r[1];
      }
    });
    /* icones do menu, para reaproveitar nos cartoes */
    var comTitulo = bar.querySelectorAll(".nav-item[title]");
    for (var n = 0; n < comTitulo.length; n++) {
      var t = comTitulo[n].title.trim().toLowerCase(), svg = comTitulo[n].querySelector("svg");
      if (ICO[t] || !svg || svg.innerHTML.length < 20) continue;
      var s = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="' + (svg.getAttribute("viewBox") || "0 0 24 24") +
        '" fill="none" stroke="#000" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + svg.innerHTML + "</svg>";
      ICO[t] = 'url("data:image/svg+xml,' + encodeURIComponent(s) + '")';
    }
  }
  /* o bundle repete a casinha do Inicio em alguns modulos: icone proprio de reserva */
  var RESERVA = [
    ["contatos", '<circle cx="9" cy="8" r="3.5"/><path d="M3 20c.8-3.4 3.2-5 6-5s5.2 1.6 6 5"/><path d="M16 5.5a3.5 3.5 0 0 1 0 6M18 15c1.6.6 2.6 2.2 3 5"/>'],
    ["clientes e processos", '<rect x="3" y="7" width="18" height="13" rx="2.5"/><path d="M8 7V5.5A1.5 1.5 0 0 1 9.5 4h5A1.5 1.5 0 0 1 16 5.5V7M3 13h18"/>'],
    ["intima", '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8"/><path d="M10 20a2 2 0 0 0 4 0"/>'],
    ["agenda", '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M8 3v4M16 3v4M3.5 10h17"/>'],
    ["controladoria", '<path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z"/><path d="M9 12l2 2 4-4"/>'],
    ["comercial", '<path d="M4 19V9M10 19V5M16 19v-7M22 19H2"/>'],
    ["portal", '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M3 9h18M8 14h8"/>'],
    ["operacional", '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>']
  ];
  var RES_CACHE = {};
  function caminho(t) {
    for (var i = 0; i < RESERVA.length; i++) if (t.indexOf(RESERVA[i][0]) >= 0) return RESERVA[i];
    return null;
  }
  function reserva(t) {
    var r = caminho(t);
    if (r) {
      var k = r[0], i = RESERVA.indexOf(r);
      if (!RES_CACHE[k]) {
        var s = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + RESERVA[i][1] + "</svg>";
        RES_CACHE[k] = 'url("data:image/svg+xml,' + encodeURIComponent(s) + '")';
      }
      return RES_CACHE[k];
    }
    return "";
  }
  function modulosDoMenu() {
    var r = [], vistos = {};
    document.querySelectorAll(".sidebar .nav-item").forEach(function (a) {
      var t = (a.title || a.textContent || "").trim(), h = a.getAttribute("href") || "";
      if (!t || !h || h.charAt(0) === "#" || vistos[h]) return;
      vistos[h] = 1; r.push({ t: t, h: h });
    });
    return r;
  }

  /* ------------------------------------------------ (2) tela inicial */
  function numeros() {
    var r = {}, als = document.querySelectorAll(".esc-topo .pt-al");
    for (var i = 0; i < als.length; i++) {
      if (als[i].hidden) continue;
      var t = als[i].getAttribute("title") || "", b = als[i].querySelector("b"), v = b ? b.textContent.trim() : "";
      if (!v || v === "0") continue;
      if (/prazo/i.test(t)) r.prazo = v;
      else if (/intima/i.test(t)) r.intima = v;
      else if (/conversa/i.test(t)) r.conversa = v;
    }
    return r;
  }
  function saudacao() {
    var h = new Date().getHours(), p = h < 5 ? "Boa noite" : h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
    var nome = nomeJWT().replace(EMOJI, "").trim().split(/\s+/)[0] || "";
    return nome ? p + ", " + nome : p;
  }

  var inicio = null, titulo = null, caixa = null, sug = null, chips = null, sel = -1, opcoes = [];
  function montarInicio() {
    inicio = document.createElement("section");
    inicio.id = "cl-inicio";
    inicio.setAttribute("aria-label", "Início");
    inicio.innerHTML = '<span class="cl-marca" aria-hidden="true"></span><h2></h2>' +
      '<div id="cl-caixa"><textarea rows="1" aria-label="Pesquise um cliente, uma conversa ou um módulo" ' +
      'placeholder="Como posso ajudar o escritório hoje?"></textarea>' +
      '<div class="cl-caixa-pe"><span class="cl-caixa-dica">Digite um nome, telefone ou módulo. Enter pesquisa em contatos e conversas.</span>' +
      '<button type="button" class="cl-enviar" aria-label="Pesquisar" disabled>' + I.seta + "</button></div>" +
      '<div id="cl-sug" role="listbox" hidden></div></div><div id="cl-chips"></div>';
    caixa = inicio.querySelector("textarea");
    sug = inicio.querySelector("#cl-sug");
    chips = inicio.querySelector("#cl-chips");
    var enviar = inicio.querySelector(".cl-enviar");
    ACOES.forEach(function (ac) {
      var b = document.createElement("button");
      b.type = "button"; b.setAttribute("data-n", ac.n || "");
      b.innerHTML = I[ac.ico] + "<span>" + ac.t + "</span>";
      b.addEventListener("click", ac.faz);
      chips.appendChild(b);
    });
    caixa.addEventListener("input", function () {
      caixa.style.height = "auto"; caixa.style.height = Math.min(caixa.scrollHeight, 200) + "px";
      enviar.disabled = !caixa.value.trim();
      sugerir();
    });
    caixa.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (sug.hidden || !opcoes.length) return;
        e.preventDefault();
        sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + opcoes.length) % opcoes.length;
        marcar();
      } else if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault(); escolher(sel >= 0 ? sel : -1);
      } else if (e.key === "Escape") { sug.hidden = true; sel = -1; }
    });
    caixa.addEventListener("blur", function () { setTimeout(function () { sug.hidden = true; }, 150); });
    enviar.addEventListener("click", function () { escolher(-1); });
    titulo = document.createElement("div");
    titulo.className = "cl-mod-titulo";
    titulo.innerHTML = "<span>Módulos do escritório</span>";
  }
  function sem(s) { return s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); }
  function sugerir() {
    var q = sem(caixa.value.trim());
    sug.innerHTML = ""; opcoes = []; sel = -1;
    if (!q) { sug.hidden = true; return; }
    ACOES.forEach(function (ac) { if (sem(ac.t + " " + ac.s).indexOf(q) >= 0) opcoes.push({ t: ac.t, s: ac.s, ico: I[ac.ico], faz: ac.faz }); });
    var ja = {}; opcoes.forEach(function (o) { ja[sem(o.t)] = 1; });
    modulosDoMenu().forEach(function (m) { if (sem(m.t).indexOf(q) >= 0 && !ja[sem(m.t)]) opcoes.push({ t: m.t, s: "Abrir", ico: I.ir, faz: function () { ir(m.h); } }); });
    opcoes = opcoes.slice(0, 6);
    var txt = caixa.value.trim();
    opcoes.push({ t: "Pesquisar “" + txt + "”", s: "Contatos e conversas", ico: I.busca, faz: function () { ir("/contatos", function () { buscarContato(txt); }); } });
    opcoes.forEach(function (o, i) {
      var b = document.createElement("button");
      b.type = "button"; b.setAttribute("role", "option");
      b.innerHTML = o.ico + "<span></span><small></small>";
      b.querySelector("span").textContent = o.t;
      b.querySelector("small").textContent = o.s;
      b.addEventListener("mousedown", function (e) { e.preventDefault(); escolher(i); });
      sug.appendChild(b);
    });
    sug.hidden = false;
  }
  function marcar() { Array.prototype.forEach.call(sug.children, function (b, i) { b.setAttribute("aria-selected", i === sel ? "true" : "false"); }); }
  function escolher(i) {
    var txt = caixa.value.trim();
    if (i < 0) { if (!txt) return; i = opcoes.length - 1; if (i < 0) { sugerir(); i = opcoes.length - 1; } }
    var o = opcoes[i];
    sug.hidden = true; caixa.value = ""; caixa.style.height = "auto"; inicio.querySelector(".cl-enviar").disabled = true;
    if (o) o.faz();
  }

  function telaInicial() {
    var grade = document.querySelector(".content > .grid-mods");
    if (!grade) {
      if (inicio && inicio.isConnected) inicio.remove();
      if (titulo && titulo.isConnected) titulo.remove();
      return;
    }
    if (!inicio) montarInicio();
    var cont = grade.parentElement;
    if (inicio.parentElement !== cont || cont.firstElementChild !== inicio) cont.insertBefore(inicio, cont.firstChild);
    if (titulo.nextElementSibling !== grade) cont.insertBefore(titulo, grade);
    var h2 = inicio.querySelector("h2"), s = saudacao();
    if (h2.textContent !== s) h2.textContent = s;
    var nums = numeros();
    Array.prototype.forEach.call(chips.children, function (b) {
      var k = b.getAttribute("data-n"), v = k && nums[k], tem = b.querySelector("b");
      if (v) { if (!tem) { tem = document.createElement("b"); b.appendChild(tem); } if (tem.textContent !== v) tem.textContent = v; }
      else if (tem) tem.remove();
    });
    /* cartoes: icone do menu + numero do dia */
    var mapaN = { chat: nums.conversa, agenda: nums.prazo, "intima": nums.intima };
    grade.querySelectorAll(".mod-card").forEach(function (c) {
      var h = c.querySelector("h3"), t = h ? h.textContent.trim().toLowerCase() : "";
      var ico = ICO[t] && ICO[t] !== ICO["início"] ? ICO[t] : reserva(t);
      if (ico && c.style.getPropertyValue("--cl-ico") !== ico) c.style.setProperty("--cl-ico", ico);
      else if (!ico && c.style.getPropertyValue("--cl-ico")) c.style.removeProperty("--cl-ico");
      var v = null;
      for (var k in mapaN) if (mapaN[k] && t.indexOf(k) === 0) v = mapaN[k];
      var box = c.querySelector(":scope > .cl-num");
      if (v) {
        if (!box) { box = document.createElement("span"); box.className = "cl-num"; box.setAttribute("aria-hidden", "true"); c.appendChild(box); }
        if (box.textContent !== v) box.textContent = v;
      } else if (box) box.remove();
    });
  }

  /* ------------------------------------------------ (4) celular */
  var botao = null, veu = null;
  function abre(sim) {
    at(H, "data-cl-menu", sim ? "1" : null);
    if (botao) {
      botao.setAttribute("aria-expanded", sim ? "true" : "false");
      botao.setAttribute("aria-label", sim ? "Fechar menu" : "Abrir menu");
      botao.innerHTML = sim ? I.fechar : I.menu;
    }
  }
  function celular() {
    if (!document.body) return;
    var temBarra = !!document.querySelector(".sidebar");
    if (!botao) {
      botao = document.createElement("button");
      botao.id = "cl-menu"; botao.type = "button";
      botao.addEventListener("click", function () { abre(H.getAttribute("data-cl-menu") !== "1"); });
      veu = document.createElement("div");
      veu.id = "cl-veu";
      veu.addEventListener("click", function () { abre(false); });
      abre(false);
    }
    if (temBarra && !botao.isConnected) { document.body.appendChild(veu); document.body.appendChild(botao); }
    if (!temBarra && botao.isConnected) { abre(false); botao.remove(); veu.remove(); }
  }
  document.addEventListener("click", function (e) {
    if (H.getAttribute("data-cl-menu") !== "1") return;
    var a = e.target && e.target.closest ? e.target.closest(".sidebar .nav-item, .sidebar .su-out, .sidebar .cl-novo") : null;
    if (a) setTimeout(function () { abre(false); }, 0);
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && H.getAttribute("data-cl-menu") === "1") abre(false); });
  addEventListener("popstate", function () { abre(false); });

  function aplica() {
    try { menu(); } catch (e) {}
    try { telaInicial(); } catch (e) {}
    try { celular(); } catch (e) {}
  }
  var fila = 0;
  function agenda() { if (!fila) fila = requestAnimationFrame(function () { fila = 0; aplica(); }); }
  function liga() {
    aplica();
    new MutationObserver(agenda).observe(document.body, { childList: true, subtree: true, characterData: true });
    addEventListener("resize", agenda);
    setInterval(agenda, 60000); /* a saudacao muda com a hora */
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", liga); else liga();
})();
