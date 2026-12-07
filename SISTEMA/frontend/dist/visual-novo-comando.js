/* COMANDO - layout "central de comando" da Santos & Soares (petróleo + cobre).
   JS so monta estrutura em volta do bundle; nao muda o comportamento dele.
   (1) trilho lateral: botao "Nova conversa", areas recolhiveis, icones proprios;
   (2) topo: relogio ao vivo, pontos de status das integracoes, comando Ctrl K;
   (3) paleta de comandos global (Ctrl/Cmd + K): modulos, acoes, busca;
   (4) inicio = central de comando em bento: Hoje (numeros reais do
       /api/painel-gestor/resumo), Agentes de IA ao vivo (/escritorio + /eventos),
       acoes rapidas e integracoes; modulos em cartoes com icone;
   (5) botao de menu no celular.
   Nada e simulado: sem dado, o bloco some ou mostra "sem dados". */
(function () {
  "use strict";
  var H = document.documentElement;
  if (H.getAttribute("data-visual") !== "novo" || H.getAttribute("data-visual-tema") !== "comando") return;

  var GRUPOS = [["Atendimento", 10, 19], ["Jurídico", 20, 29], ["Gestão", 30, 39], ["Administração", 40, 49]];
  var CHAVE_REC = "esc_comando_recolhidos";
  var EMOJI = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{FE0F}\u{200D}]/gu;
  var MAC = /Mac|iPhone|iPad/.test(navigator.platform || "");
  var ATALHO = MAC ? "⌘ K" : "Ctrl K";
  var SVG = function (d, w) {
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="' + (w || 1.7) +
      '" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + "</svg>";
  };
  var I = {
    mais: SVG('<path d="M12 5v14M5 12h14"/>', 2),
    chev: SVG('<path d="M6 9l6 6 6-6"/>', 2),
    busca: SVG('<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>'),
    cmd: SVG('<path d="M9 6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3z"/>'),
    chat: SVG('<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>'),
    lead: SVG('<circle cx="9" cy="8" r="3.5"/><path d="M3 20c.8-3.4 3.2-5 6-5s5.2 1.6 6 5M17 8v6M14 11h6"/>'),
    relogio: SVG('<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>'),
    peca: SVG('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>'),
    check: SVG('<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8.5 12.5l2.5 2.5 4.5-5"/>'),
    dinheiro: SVG('<rect x="3" y="6" width="18" height="12" rx="2.5"/><circle cx="12" cy="12" r="2.5"/><path d="M7 9.5v5M17 9.5v5"/>'),
    ir: SVG('<path d="M5 12h14M13 6l6 6-6 6"/>'),
    menu: SVG('<path d="M4 7h16M4 12h16M4 17h10"/>', 2),
    fechar: SVG('<path d="M6 6l12 12M18 6L6 18"/>', 2),
    raio: SVG('<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>'),
    robo: SVG('<rect x="5" y="8" width="14" height="11" rx="3"/><path d="M12 4v4M9 13h.01M15 13h.01M9.5 16h5"/>'),
    grade: SVG('<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>'),
    plug: SVG('<path d="M9 2v6M15 2v6M6 8h12v3a6 6 0 0 1-12 0zM12 17v5"/>'),
    lua: SVG('<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>'),
    alvo: SVG('<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1"/>')
  };

  function at(el, k, v) {
    if (!el) return;
    if (v == null) { if (el.hasAttribute(k)) el.removeAttribute(k); }
    else if (el.getAttribute(k) !== v) el.setAttribute(k, v);
  }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function token() { try { return localStorage.getItem("esc_token") || ""; } catch (e) { return ""; } }
  function nomeJWT() {
    try {
      var p = token().split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
      var j = JSON.parse(decodeURIComponent(escape(atob(p + "===".slice((p.length + 3) % 4)))));
      return String(j.nome || "");
    } catch (e) { return ""; }
  }
  function api(url) {
    return fetch(url, { headers: { Authorization: "Bearer " + token() }, cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("erro " + r.status);
      var ct = r.headers.get("content-type") || "";
      if (ct.indexOf("json") < 0) throw new Error("sem json");
      return r.json();
    });
  }
  function ir(rota, depois) {
    if (/^\/painel-gestor\.html/.test(rota) && window.ESC_PAINEL_ABRIR) { window.ESC_PAINEL_ABRIR(); return; }
    if (/\.html($|\?)/.test(rota)) { location.href = rota; return; }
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
    { t: "Prazos e agenda", s: "Prazos calculados e audiências", ico: "relogio", faz: function () { ir("/agenda"); } },
    { t: "Produzir peça", s: "Peças no timbrado", ico: "peca", faz: function () { ir("/operacional"); } },
    { t: "Tarefas", s: "Da equipe, com prazo", ico: "check", faz: function () { ir("/tarefas"); } },
    { t: "Financeiro", s: "Cobranças e Asaas", ico: "dinheiro", faz: function () { ir("/financeiro"); } }
  ];

  /* ------------------------------------------------ (1) trilho lateral */
  var ICO = {};
  function recolhidos() { try { return JSON.parse(localStorage.getItem(CHAVE_REC) || "[]"); } catch (e) { return []; } }
  function grava(l) { try { localStorage.setItem(CHAVE_REC, JSON.stringify(l)); } catch (e) {} }
  var novo = null;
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
    if (!r) return "";
    if (!RES_CACHE[r[0]]) {
      var s = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + r[1] + "</svg>";
      RES_CACHE[r[0]] = 'url("data:image/svg+xml,' + encodeURIComponent(s) + '")';
    }
    return RES_CACHE[r[0]];
  }
  function menu() {
    var bar = document.querySelector(".sidebar");
    if (!bar) return;
    if (!novo) {
      novo = document.createElement("button");
      novo.type = "button"; novo.className = "cm-novo"; novo.title = "Nova conversa";
      novo.innerHTML = I.mais + '<span class="cm-novo-txt">Nova conversa</span>';
      novo.addEventListener("click", function () { ACOES[0].faz(); });
    }
    if (novo.parentElement !== bar) bar.insertBefore(novo, bar.firstChild);

    var itens = bar.querySelectorAll(".nav-item"), primeiro = {}, rec = recolhidos();
    for (var i = 0; i < itens.length; i++) {
      var a = itens[i], o = parseInt(getComputedStyle(a).order, 10) || 0, g = null;
      for (var j = 0; j < GRUPOS.length; j++) if (o >= GRUPOS[j][1] && o <= GRUPOS[j][2]) g = GRUPOS[j][0];
      if (!g && o === 45) g = "Gestão";
      a.__cmO = o;
      if (g && (!primeiro[g] || o < primeiro[g].__cmO)) primeiro[g] = a;
      var esconde = g && rec.indexOf(g) >= 0 && !a.classList.contains("active");
      at(a, "data-cm-oculto", esconde ? "1" : null);
      /* rotulo do trilho: o title do item (o selo de aprovacao tem contagem no title) */
      if (!a.getAttribute("title")) { var tx = (a.textContent || "").trim(); if (tx) a.setAttribute("title", tx); }
    }
    GRUPOS.forEach(function (gr) {
      var nome = gr[0], alvo = primeiro[nome], b = bar.querySelector('.cm-grupo[data-g="' + nome + '"]');
      if (!alvo) { if (b) b.remove(); return; }
      if (!b) {
        b = document.createElement("button");
        b.type = "button"; b.className = "cm-grupo"; b.setAttribute("data-g", nome);
        b.innerHTML = "<span>" + nome + "</span>" + I.chev;
        b.addEventListener("click", function () {
          var l = recolhidos(), k = l.indexOf(nome);
          if (k >= 0) l.splice(k, 1); else l.push(nome);
          grava(l); menu();
        });
      }
      at(b, "aria-expanded", rec.indexOf(nome) < 0 ? "true" : "false");
      var ord = String(alvo.__cmO);
      if (b.style.order !== ord) b.style.order = ord;
      if (b.nextElementSibling !== alvo) alvo.parentElement.insertBefore(b, alvo);
    });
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
    var comTitulo = bar.querySelectorAll(".nav-item[title]");
    for (var n = 0; n < comTitulo.length; n++) {
      var t = comTitulo[n].title.trim().toLowerCase(), svg = comTitulo[n].querySelector("svg");
      if (ICO[t] || !svg || svg.innerHTML.length < 20) continue;
      var s = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="' + (svg.getAttribute("viewBox") || "0 0 24 24") +
        '" fill="none" stroke="#000" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + svg.innerHTML + "</svg>";
      ICO[t] = 'url("data:image/svg+xml,' + encodeURIComponent(s) + '")';
    }
  }
  function modulosDoMenu() {
    var r = [], vistos = {};
    document.querySelectorAll(".sidebar .nav-item").forEach(function (a) {
      var t = (a.getAttribute("title") || a.textContent || "").replace(/\s*\(\d+\)$/, "").trim(), h = a.getAttribute("href") || "";
      if (!t || !h || vistos[h]) return;
      vistos[h] = 1; r.push({ t: t, h: h, el: a, svg: (a.querySelector(".ico") || {}).innerHTML || I.ir });
    });
    return r;
  }

  /* ------------------------------------------------ dados reais (painel do gestor) */
  var DADOS = { resumo: null, escritorio: null, eventos: [], ultimo: 0, erroAg: false, emResumo: 0, emEsc: 0, emEv: 0 };
  function carregaResumo(forca) {
    if (!token()) return;
    if (!forca && Date.now() - DADOS.emResumo < 60000) return;
    DADOS.emResumo = Date.now();
    api("/api/painel-gestor/resumo").then(function (j) { DADOS.resumo = j; pintaHoje(); }).catch(function () { DADOS.resumo = null; pintaHoje(); });
  }
  function carregaEscritorio() {
    if (!token() || Date.now() - DADOS.emEsc < 300000) return;
    DADOS.emEsc = Date.now();
    api("/api/painel-gestor/escritorio").then(function (j) { DADOS.escritorio = j; DADOS.erroAg = false; pintaPontos(); pintaAgentes(); pintaInteg(); })
      .catch(function () { DADOS.erroAg = true; pintaPontos(); pintaAgentes(); pintaInteg(); });
  }
  function carregaEventos() {
    if (!token() || DADOS.erroAg) return;
    if (Date.now() - DADOS.emEv < 7000) return;
    DADOS.emEv = Date.now();
    api("/api/painel-gestor/eventos?desde=" + (DADOS.ultimo || 0) + "&limite=200").then(function (j) {
      var ev = (j && j.eventos) || [];
      if (ev.length) { DADOS.eventos = DADOS.eventos.concat(ev).slice(-300); }
      if (j && j.ultimo_id) DADOS.ultimo = j.ultimo_id;
      pintaAgentes();
    }).catch(function () {});
  }

  /* ------------------------------------------------ (2) topo */
  var status = null, relogio = null, pontos = null;
  var DIAS = ["DOM", "SEG", "TER", "QUA", "QUI", "SEX", "SÁB"], MESES = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"];
  function dois(n) { return (n < 10 ? "0" : "") + n; }
  function hora(d) { return dois(d.getHours()) + ":" + dois(d.getMinutes()); }
  function pintaRelogio() {
    if (!relogio) return;
    var d = new Date(), t = hora(d) + '<small>' + DIAS[d.getDay()] + " " + dois(d.getDate()) + " " + MESES[d.getMonth()] + "</small>";
    if (relogio.innerHTML !== t) relogio.innerHTML = t;
  }
  function pintaPontos() {
    if (!pontos) return;
    var p = (DADOS.escritorio && DADOS.escritorio.portas) || [];
    if (!p.length) { pontos.innerHTML = ""; pontos.hidden = true; return; }
    pontos.hidden = false;
    var h = p.map(function (x) { return '<i class="' + (x.ligada ? "on" : "") + '" title="' + esc(x.nome) + (x.ligada ? ": ligada" : ": sem chave") + '"></i>'; }).join("");
    if (pontos.innerHTML !== h) pontos.innerHTML = h;
  }
  function topo() {
    var box = document.getElementById("esc-topo");
    if (!box) return;
    if (!status) {
      status = document.createElement("div");
      status.id = "cm-status";
      status.innerHTML = '<div id="cm-pontos" aria-label="Integrações" hidden></div><div id="cm-relogio" aria-label="Hora"></div>';
      relogio = status.querySelector("#cm-relogio"); pontos = status.querySelector("#cm-pontos");
      pintaRelogio(); pintaPontos();
    }
    var alertas = box.querySelector(".pt-alertas");
    if (alertas && status.nextElementSibling !== alertas) box.insertBefore(status, alertas);
    var ask = box.querySelector(".pt-ask");
    if (ask && !ask.__cm) {
      ask.__cm = 1;
      var sp = ask.querySelector("span"), i = ask.querySelector("i");
      if (sp) sp.textContent = "Buscar ou comando…";
      if (i) i.textContent = ATALHO;
      ask.title = "Paleta de comandos (" + ATALHO + ")";
      ask.removeAttribute("data-ir");
    }
  }
  document.addEventListener("click", function (e) {
    var a = e.target && e.target.closest ? e.target.closest(".pt-ask, #cm-cmd") : null;
    if (!a) return;
    e.preventDefault(); e.stopPropagation(); abrePaleta();
  }, true);

  /* ------------------------------------------------ (3) paleta de comandos */
  var pal = null, palIn = null, palLista = null, palItens = [], palSel = 0;
  function sem(s) { return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); }
  function montaPaleta() {
    pal = document.createElement("div");
    pal.id = "cm-paleta"; pal.setAttribute("role", "dialog"); pal.setAttribute("aria-modal", "true"); pal.setAttribute("aria-label", "Paleta de comandos");
    pal.innerHTML = '<div class="cm-pal"><div class="cm-pal-in">' + I.busca +
      '<input type="text" autocomplete="off" spellcheck="false" placeholder="Digite um módulo, uma ação ou um nome para pesquisar" aria-label="Comando">' +
      "<kbd>Esc</kbd></div><div class=\"cm-pal-lista\" role=\"listbox\"></div>" +
      '<div class="cm-pal-pe"><span><kbd>↑</kbd><kbd>↓</kbd>navegar</span><span><kbd>Enter</kbd>abrir</span><span><kbd>Esc</kbd>fechar</span></div></div>';
    palIn = pal.querySelector("input"); palLista = pal.querySelector(".cm-pal-lista");
    pal.addEventListener("mousedown", function (e) { if (e.target === pal) fechaPaleta(); });
    palIn.addEventListener("input", function () { palSel = 0; listaPaleta(); });
    palIn.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (!palItens.length) return;
        palSel = (palSel + (e.key === "ArrowDown" ? 1 : -1) + palItens.length) % palItens.length; marcaPaleta();
      } else if (e.key === "Enter") { e.preventDefault(); executa(palSel); }
      else if (e.key === "Escape") { e.preventDefault(); fechaPaleta(); }
    });
    document.body.appendChild(pal);
  }
  function listaPaleta() {
    var q = sem(palIn.value.trim()), grupos = [];
    var acoes = ACOES.map(function (a) { return { t: a.t, s: a.s, ico: I[a.ico], faz: a.faz }; });
    acoes.push({ t: "Painel do Gestor", s: "Agentes trabalhando", ico: I.grade, faz: function () { ir("/painel-gestor.html"); } });
    acoes.push({ t: "Alternar claro / escuro", s: "Aparência", ico: I.lua, faz: function () {
      if (window.ESCAparencia) window.ESCAparencia.aplicar(H.getAttribute("data-tema") === "claro" ? "escuro" : "claro");
    } });
    var mods = modulosDoMenu().map(function (m) { return { t: m.t, s: m.h, ico: m.svg, faz: function () { if (m.h.charAt(0) === "#") m.el.click(); else ir(m.h); } }; });
    function filtra(l) { return q ? l.filter(function (x) { return sem(x.t + " " + x.s).indexOf(q) >= 0; }) : l; }
    var fa = filtra(acoes), fm = filtra(mods);
    if (fa.length) grupos.push(["Ações", fa]);
    if (fm.length) grupos.push(["Módulos", fm]);
    var txt = palIn.value.trim();
    if (txt) grupos.push(["Pesquisar", [{ t: "Pesquisar “" + txt + "”", s: "contatos e conversas", ico: I.busca, faz: function () { ir("/contatos", function () { buscarContato(txt); }); } }]]);
    palItens = []; palLista.innerHTML = "";
    grupos.forEach(function (g) {
      var cab = document.createElement("div"); cab.className = "cm-pal-g"; cab.textContent = g[0]; palLista.appendChild(cab);
      g[1].forEach(function (it) {
        var k = palItens.length, b = document.createElement("button");
        b.type = "button"; b.className = "cm-pal-it"; b.setAttribute("role", "option");
        b.innerHTML = it.ico + "<span></span><small></small>";
        b.querySelector("span").textContent = it.t; b.querySelector("small").textContent = it.s;
        b.addEventListener("mousemove", function () { if (palSel !== k) { palSel = k; marcaPaleta(); } });
        b.addEventListener("click", function () { executa(k); });
        palLista.appendChild(b); palItens.push({ it: it, el: b });
      });
    });
    if (palSel >= palItens.length) palSel = 0;
    marcaPaleta();
  }
  function marcaPaleta() {
    palItens.forEach(function (p, i) { p.el.setAttribute("aria-selected", i === palSel ? "true" : "false"); });
    var s = palItens[palSel]; if (s && s.el.scrollIntoView) s.el.scrollIntoView({ block: "nearest" });
  }
  function executa(i) { var p = palItens[i]; if (!p) return; fechaPaleta(); p.it.faz(); }
  function abrePaleta() {
    if (!document.body) return;
    if (!pal) montaPaleta();
    if (pal.getAttribute("data-aberta") === "1") return;
    pal.setAttribute("data-aberta", "1"); palIn.value = ""; palSel = 0; listaPaleta();
    setTimeout(function () { palIn.focus(); }, 0);
  }
  function fechaPaleta() { if (pal) pal.removeAttribute("data-aberta"); }
  document.addEventListener("keydown", function (e) {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.key === "k" || e.key === "K")) {
      if (!document.querySelector(".sidebar")) return; /* so dentro do sistema (nao no login) */
      e.preventDefault(); e.stopPropagation();
      if (pal && pal.getAttribute("data-aberta") === "1") fechaPaleta(); else abrePaleta();
    }
  }, true);

  /* ------------------------------------------------ (4) inicio: central de comando */
  function saudacao() {
    var h = new Date().getHours(), p = h < 5 ? "Boa noite" : h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
    var nome = nomeJWT().replace(EMOJI, "").trim().split(/\s+/)[0] || "";
    return nome ? p + ", <em>" + esc(nome) + "</em>" : p;
  }
  var central = null, titulo = null;
  function montaCentral() {
    central = document.createElement("section");
    central.id = "cm-central"; central.setAttribute("aria-label", "Central de comando");
    central.innerHTML =
      '<div class="cm-cab"><div><div class="cm-rot"><i></i>Central de comando · Santos & Soares</div><h2></h2></div><div class="cm-data"></div></div>' +
      '<button type="button" id="cm-cmd">' + I.cmd + "<span>Buscar cliente, abrir módulo ou executar uma ação…</span><kbd>" + ATALHO + "</kbd></button>" +
      '<div class="cm-bento">' +
        '<div class="cm-b cm-b-hoje" hidden><div class="cm-bt"><b>' + I.alvo + 'Hoje</b><a href="/painel-gestor.html">Painel do gestor ' + I.ir + '</a></div><div class="cm-nums"></div></div>' +
        '<div class="cm-b cm-b-agentes" hidden><div class="cm-bt"><b>' + I.robo + 'Agentes de IA</b><a href="/painel-gestor.html">Escritório ' + I.ir + '</a></div><div class="cm-ag-lista"></div><div class="cm-feed"></div></div>' +
        '<div class="cm-b cm-b-acoes"><div class="cm-bt"><b>' + I.raio + 'Ações rápidas</b><button type="button" data-pal="1">Todas ' + I.ir + '</button></div><div class="cm-acoes"></div></div>' +
        '<div class="cm-b cm-b-integ" hidden><div class="cm-bt"><b>' + I.plug + 'Integrações</b></div><div class="cm-integ"></div><div class="cm-integ-nota"></div></div>' +
      "</div>";
    var ac = central.querySelector(".cm-acoes");
    ACOES.forEach(function (a) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "cm-acao";
      b.innerHTML = I[a.ico] + "<span><b></b><small></small></span>";
      b.querySelector("b").textContent = a.t; b.querySelector("small").textContent = a.s;
      b.addEventListener("click", a.faz);
      ac.appendChild(b);
    });
    central.querySelector('[data-pal="1"]').addEventListener("click", abrePaleta);
    titulo = document.createElement("div");
    titulo.className = "cm-mod-titulo";
    titulo.textContent = "Módulos do escritório";
  }
  var ORDEM_HOJE = [
    ["prazos_hoje", "Prazos fatais hoje", "/agenda", true],
    ["tarefas_atrasadas", "Tarefas atrasadas", "/tarefas", true],
    ["intimacoes", "Intimações para decidir", "/intimacoes", false],
    ["nao_lidas", "Conversas não lidas", "/chat", false],
    ["tarefas_abertas", "Tarefas abertas", "/tarefas", false],
    ["prazos_7d", "Prazos em 7 dias", "/agenda", false],
    ["conversas_abertas", "Conversas abertas", "/chat", false]
  ];
  function pintaHoje() {
    if (!central) return;
    var box = central.querySelector(".cm-b-hoje"), nums = box.querySelector(".cm-nums");
    var sec = DADOS.resumo && DADOS.resumo.secoes;
    if (!sec) { box.hidden = true; return; }
    var cards = {};
    Object.keys(sec).forEach(function (k) { ((sec[k] && sec[k].cards) || []).forEach(function (c) { cards[c.id] = c; }); });
    var usar = ORDEM_HOJE.filter(function (o) { return cards[o[0]]; }).slice(0, 4);
    if (!usar.length) { box.hidden = true; return; }
    box.hidden = false;
    var h = usar.map(function (o) {
      var c = cards[o[0]], v = c.valor, alerta = o[3] && v > 0;
      return '<button type="button" class="cm-num" data-ir="' + esc(c.link || o[2]) + '"><small>' + esc(o[1]) + "</small><strong" + (alerta ? ' class="cm-alerta"' : "") + ">" +
        (v == null ? "—" : esc(v)) + "</strong><span>" + esc(v == null ? "sem dados" : (c.detalhe || "")) + "</span></button>";
    }).join("");
    if (nums.__h !== h) {
      nums.__h = h; nums.innerHTML = h;
      nums.querySelectorAll("[data-ir]").forEach(function (b) { b.addEventListener("click", function () { ir(b.getAttribute("data-ir")); }); });
    }
  }
  var RETRATOS = { lua: 1, maya: 1, agatha: 1, neo: 1, renatinho: 1 };
  function quando(iso) {
    var d = new Date(iso); if (isNaN(d)) return "";
    var s = (Date.now() - d.getTime()) / 1000;
    if (s < 60) return "agora";
    if (s < 3600) return "há " + Math.floor(s / 60) + " min";
    if (s < 86400) return "há " + Math.floor(s / 3600) + " h";
    return dois(d.getDate()) + "/" + dois(d.getMonth() + 1);
  }
  function pintaAgentes() {
    if (!central) return;
    var box = central.querySelector(".cm-b-agentes");
    var pes = (DADOS.escritorio && DADOS.escritorio.pessoas) || [];
    if (DADOS.erroAg || !pes.length) { box.hidden = true; return; }
    box.hidden = false;
    var ult = {}, nomes = {};
    pes.forEach(function (p) { nomes[p.id] = p.nome; });
    DADOS.eventos.forEach(function (e) { ult[e.quem] = e; });
    var h = pes.slice(0, 6).map(function (p) {
      var e = ult[p.id], on = e && e.tipo !== "fim" && (Date.now() - new Date(e.em).getTime()) < 15 * 60000;
      var av = RETRATOS[p.simbolo] ? ' style="background-image:url(/agentes/' + esc(p.simbolo) + '_busto.webp)"' : "";
      var ini = RETRATOS[p.simbolo] ? "" : esc((p.nome || "?").charAt(0));
      var sub = e ? (e.texto || e.alvo || "") + " · " + quando(e.em) : (p.funcao || "");
      return '<a class="cm-ag' + (on ? " on" : "") + '" href="/painel-gestor.html"><span class="cm-ag-av"' + av + ">" + ini + "</span>" +
        "<span><b>" + esc(p.nome) + "</b><small>" + esc(sub) + "</small></span><em>" + (on ? "trabalhando" : "pronto") + "</em></a>";
    }).join("");
    var lista = box.querySelector(".cm-ag-lista");
    if (lista.__h !== h) { lista.__h = h; lista.innerHTML = h; }
    var feed = box.querySelector(".cm-feed"), ev = DADOS.eventos.slice(-4).reverse();
    var f = ev.length ? ev.map(function (e) {
      var d = new Date(e.em);
      return "<div><time>" + (isNaN(d) ? "--:--" : hora(d)) + "</time><span>" + esc((nomes[e.quem] || e.quem) + " · " + (e.texto || e.alvo || e.tipo)) + "</span></div>";
    }).join("") : '<div class="cm-vazio">Nenhuma atividade registrada ainda. Cada ação no sistema aparece aqui na hora.</div>';
    if (feed.__h !== f) { feed.__h = f; feed.innerHTML = f; }
  }
  function pintaInteg() {
    if (!central) return;
    var box = central.querySelector(".cm-b-integ");
    var p = (DADOS.escritorio && DADOS.escritorio.portas) || [];
    if (!p.length) { box.hidden = true; return; }
    box.hidden = false;
    var lig = p.filter(function (x) { return x.ligada; }).length;
    var h = p.map(function (x) { return '<span class="' + (x.ligada ? "on" : "") + '"><i></i>' + esc(x.nome) + "</span>"; }).join("");
    var l = box.querySelector(".cm-integ");
    if (l.__h !== h) { l.__h = h; l.innerHTML = h; }
    var nota = lig + " de " + p.length + " ligadas" + (lig < p.length ? ". As que faltam recebem a chave na implantação." : ".");
    var n = box.querySelector(".cm-integ-nota"); if (n.textContent !== nota) n.textContent = nota;
  }
  function telaInicial() {
    var grade = document.querySelector(".content > .grid-mods");
    if (!grade) {
      if (central && central.isConnected) central.remove();
      if (titulo && titulo.isConnected) titulo.remove();
      return;
    }
    var novoAgora = !central;
    if (novoAgora) montaCentral();
    var cont = grade.parentElement;
    if (central.parentElement !== cont || cont.firstElementChild !== central) cont.insertBefore(central, cont.firstChild);
    if (titulo.nextElementSibling !== grade) cont.insertBefore(titulo, grade);
    var h2 = central.querySelector("h2"), s = saudacao();
    if (h2.innerHTML !== s) h2.innerHTML = s;
    var d = new Date(), dt = DIAS[d.getDay()] + " · " + dois(d.getDate()) + " " + MESES[d.getMonth()] + " " + d.getFullYear();
    var cd = central.querySelector(".cm-data"); if (cd.textContent !== dt) cd.textContent = dt;
    if (novoAgora) { pintaHoje(); pintaAgentes(); pintaInteg(); }
    carregaResumo(false); carregaEventos();
    grade.querySelectorAll(".mod-card").forEach(function (c) {
      var hh = c.querySelector("h3"), t = hh ? hh.textContent.trim().toLowerCase() : "";
      var ico = ICO[t] && ICO[t] !== ICO["início"] ? ICO[t] : reserva(t);
      if (ico && c.style.getPropertyValue("--cm-ico") !== ico) c.style.setProperty("--cm-ico", ico);
      else if (!ico && c.style.getPropertyValue("--cm-ico")) c.style.removeProperty("--cm-ico");
    });
  }

  /* ------------------------------------------------ (5) celular */
  var botao = null, veu = null;
  function abre(sim) {
    at(H, "data-cm-menu", sim ? "1" : null);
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
      botao.id = "cm-menu"; botao.type = "button";
      botao.addEventListener("click", function () { abre(H.getAttribute("data-cm-menu") !== "1"); });
      veu = document.createElement("div");
      veu.id = "cm-veu";
      veu.addEventListener("click", function () { abre(false); });
      abre(false);
    }
    if (temBarra && !botao.isConnected) { document.body.appendChild(veu); document.body.appendChild(botao); }
    if (!temBarra && botao.isConnected) { abre(false); botao.remove(); veu.remove(); }
  }
  document.addEventListener("click", function (e) {
    if (H.getAttribute("data-cm-menu") !== "1") return;
    var a = e.target && e.target.closest ? e.target.closest(".sidebar .nav-item, .sidebar .su-out, .sidebar .cm-novo") : null;
    if (a) setTimeout(function () { abre(false); }, 0);
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && H.getAttribute("data-cm-menu") === "1") abre(false); });
  addEventListener("popstate", function () { abre(false); });

  function aplica() {
    try { menu(); } catch (e) {}
    try { topo(); } catch (e) {}
    try { telaInicial(); } catch (e) {}
    try { celular(); } catch (e) {}
    if (token() && document.querySelector(".sidebar")) carregaEscritorio();
  }
  var fila = 0;
  function agenda() { if (!fila) fila = requestAnimationFrame(function () { fila = 0; aplica(); }); }
  function liga() {
    aplica();
    new MutationObserver(agenda).observe(document.body, { childList: true, subtree: true, characterData: true });
    addEventListener("resize", agenda);
    setInterval(pintaRelogio, 5000);
    var voltas = 0;
    setInterval(function () {
      if (central && central.isConnected) {
        carregaEventos(); carregaResumo(false);
        if (++voltas % 4 === 0) pintaAgentes(); /* refaz o "ha X min" */
      }
    }, 8000);
    setInterval(agenda, 60000);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", liga); else liga();
})();
