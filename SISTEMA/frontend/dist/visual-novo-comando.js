/* COMANDO - layout "central de comando" da Santos & Soares (petróleo + cobre).
   JS so monta estrutura em volta do bundle; nao muda o comportamento dele.
   (1) trilho lateral: botao "Nova conversa", areas recolhiveis, icones proprios;
   (2) topo: relogio ao vivo, pontos de status das integracoes, comando Ctrl K;
   (3) paleta de comandos global (Ctrl/Cmd + K): modulos, acoes, busca;
   (4) inicio = "o que precisa de voce agora": numero dominante, fila priorizada
       (prazos, tarefas, intimacoes, conversas, Raio-X, R1) com acao de um clique,
       campo Gerar Raio-X por CNPJ, agentes trabalhando agora, frase do dia
       (assistente, ou regras); modulos em cartoes com icone;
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
    balanca: SVG('<path d="M12 3v18M5 7h14M5 7l-3 7a3 3 0 0 0 6 0zM19 7l-3 7a3 3 0 0 0 6 0zM8 21h8"/>'),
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
  var DADOS = { resumo: undefined, escritorio: null, eventos: [], ultimo: 0, erroAg: false, emResumo: 0, emEsc: 0, emEv: 0,
    dia: undefined, raiox: undefined, r1: undefined, ai: "", emDia: 0, emRx: 0, emR1: 0, emAi: 0 };
  function carregaResumo(forca) {
    if (!token()) return;
    if (!forca && Date.now() - DADOS.emResumo < 60000) return;
    DADOS.emResumo = Date.now();
    api("/api/painel-gestor/resumo").then(function (j) { DADOS.resumo = j; pintaCentro(); }).catch(function () { DADOS.resumo = null; pintaCentro(); });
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
  var CSS_CENTRAL = [
    'html[data-visual-tema="comando"] #cm-central{position:relative}',
    'html[data-visual-tema="comando"] #cm-central [hidden]{display:none !important}',
    'html[data-visual-tema="comando"] #cm-central .ss-frase{display:flex;align-items:flex-start;gap:10px;margin:-4px 0 16px;max-width:880px;font:500 15px/1.55 var(--cm-sans,Montserrat,sans-serif);color:var(--cm-ink-2,#c9d3d3)}',
    'html[data-visual-tema="comando"] #cm-central .ss-frase i{flex:none;width:8px;height:8px;margin-top:7px;border-radius:50%;background:var(--cm-ouro,#C89763);box-shadow:0 0 0 3px rgba(200,151,99,.18),0 0 12px var(--cm-ouro,#C89763);animation:ss-vivo 2.4s ease-in-out infinite}',
    'html[data-visual-tema="comando"] #cm-central .ss-frase span{min-width:0;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}',
    'html[data-visual-tema="comando"] #cm-central .cm-bento{grid-template-columns:repeat(12,minmax(0,1fr))}',
    'html[data-visual-tema="comando"] #cm-central .ss-principal{grid-column:span 8;display:flex;flex-direction:column;gap:14px;min-width:0}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx{grid-column:span 4;min-width:0}',
    'html[data-visual-tema="comando"] #cm-central .cm-b-agentes{grid-column:span 12;grid-row:auto;min-width:0}',
    'html[data-visual-tema="comando"] #cm-central .ss-com{grid-column:span 4;min-width:0;display:flex;flex-direction:column}',
    'html[data-visual-tema="comando"] #cm-central .cm-ag-lista{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}',
    'html[data-visual-tema="comando"] #cm-central .cm-b-acoes{grid-column:span 8;min-width:0}',
    'html[data-visual-tema="comando"] #cm-central .cm-b-integ{grid-column:span 12}',
    'html[data-visual-tema="comando"] #cm-central .cm-acoes{grid-template-columns:repeat(3,minmax(0,1fr))}',
    'html[data-visual-tema="comando"] #cm-central .cm-bt button{font:600 10.5px/1 var(--cm-mono,monospace);letter-spacing:.12em;text-transform:uppercase;color:var(--cm-ouro,#C89763);background:none;border:0;padding:4px 0;cursor:pointer;display:inline-flex;align-items:center;gap:6px}',
    'html[data-visual-tema="comando"] #cm-central .cm-bt button svg{width:13px;height:13px}',
    'html[data-visual-tema="comando"] #cm-central .ss-foco{display:flex;align-items:center;gap:18px;padding:2px 0 14px;border-bottom:1px solid var(--cm-borda,rgba(255,255,255,.08))}',
    'html[data-visual-tema="comando"] #cm-central .ss-foco strong{font:600 62px/1 var(--cm-mono,monospace);letter-spacing:-.04em;font-variant-numeric:tabular-nums;color:var(--cm-numero,#f4efe6);text-shadow:0 0 28px rgba(200,151,99,.18);min-width:1.2ch;animation:ss-entra .18s ease both}',
    'html[data-visual-tema="comando"] #cm-central .ss-foco span{display:block;font:600 15px/1.35 var(--cm-sans,Montserrat,sans-serif);color:var(--cm-ink,#f4efe6)}',
    'html[data-visual-tema="comando"] #cm-central .ss-foco small{display:block;margin-top:4px;font:500 11.5px/1.45 var(--cm-mono,monospace);letter-spacing:.03em;color:var(--cm-ink-3,#8a9696)}',
    'html[data-visual-tema="comando"] #cm-central .ss-fila{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:7px}',
    'html[data-visual-tema="comando"] #cm-central .ss-fi{display:grid;grid-template-columns:8px minmax(0,1fr) auto;gap:12px;align-items:center;padding:10px 12px;border-radius:12px;border:1px solid var(--cm-borda,rgba(255,255,255,.07));background:var(--cm-sup-2,rgba(255,255,255,.025));animation:ss-entra .18s ease both;animation-delay:calc(var(--i,0) * 40ms);transition:border-color .2s ease,background .2s ease}',
    'html[data-visual-tema="comando"] #cm-central .ss-fi:hover{border-color:var(--cm-borda-on,rgba(200,151,99,.45));background:rgba(200,151,99,.05)}',
    'html[data-visual-tema="comando"] #cm-central .ss-fi .ss-dot{width:8px;height:8px;border-radius:50%;background:var(--tom,#8a9696)}',
    'html[data-visual-tema="comando"] #cm-central .ss-fi.crit{--tom:var(--cm-critico,#E5484D)} html[data-visual-tema="comando"] #cm-central .ss-fi.warn{--tom:#E3A23B} html[data-visual-tema="comando"] #cm-central .ss-fi.ok{--tom:var(--cm-ok,#3FB984)}',
    'html[data-visual-tema="comando"] #cm-central .ss-fi.crit .ss-dot{box-shadow:0 0 0 3px color-mix(in srgb,var(--tom) 20%,transparent),0 0 10px var(--tom);animation:ss-vivo 2s ease-in-out infinite}',
    'html[data-visual-tema="comando"] #cm-central .ss-fi b{display:block;font:600 14px/1.3 var(--cm-sans,Montserrat,sans-serif);color:var(--cm-ink,#f4efe6);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
    'html[data-visual-tema="comando"] #cm-central .ss-fi small{display:block;margin-top:2px;font:400 12px/1.4 var(--cm-sans,Montserrat,sans-serif);color:var(--cm-ink-3,#8a9696);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
    'html[data-visual-tema="comando"] #cm-central .ss-fa{display:inline-flex;align-items:center;gap:6px;padding:7px 11px;border-radius:9px;border:1px solid var(--cm-borda-on,rgba(200,151,99,.4));background:transparent;color:var(--cm-ouro-claro,#e0b98a);font:600 12px/1 var(--cm-sans,Montserrat,sans-serif);cursor:pointer;white-space:nowrap}',
    'html[data-visual-tema="comando"] #cm-central .ss-fa svg{width:13px;height:13px}',
    'html[data-visual-tema="comando"] #cm-central .ss-fa:hover{background:rgba(200,151,99,.12)}',
    'html[data-visual-tema="comando"] #cm-central .ss-fa:focus-visible,html[data-visual-tema="comando"] #cm-central .ss-rx-linha:focus-visible,html[data-visual-tema="comando"] #cm-central button:focus-visible{outline:2px solid var(--cm-ouro,#C89763);outline-offset:2px}',
    'html[data-visual-tema="comando"] #cm-central .ss-vazio{display:flex;align-items:center;gap:12px;padding:16px 14px;border-radius:12px;border:1px dashed var(--cm-borda-on,rgba(200,151,99,.35));font:500 13px/1.5 var(--cm-sans,Montserrat,sans-serif);color:var(--cm-ink-2,#c9d3d3)}',
    'html[data-visual-tema="comando"] #cm-central .ss-vazio svg{flex:none;width:22px;height:22px;padding:6px;border-radius:50%;color:var(--cm-ok,#3FB984);background:rgba(63,185,132,.1)}',
    'html[data-visual-tema="comando"] #cm-central .ss-vazio .ss-fa{margin-left:auto;flex:none}',
    'html[data-visual-tema="comando"] #cm-central .ss-vazio-p{margin:0;padding:14px 4px;font:500 12.5px/1.5 var(--cm-sans,Montserrat,sans-serif);color:var(--cm-ink-3,#8a9696)}',
    'html[data-visual-tema="comando"] #cm-central .ss-sk{height:54px;border-radius:12px;background:linear-gradient(90deg,rgba(255,255,255,.025) 25%,rgba(255,255,255,.07) 50%,rgba(255,255,255,.025) 75%);background-size:200% 100%;animation:ss-brilho 1.4s linear infinite}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-form{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;align-items:end}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-campo{display:grid;gap:6px;min-width:0}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-campo > span{font:500 10.5px/1 var(--cm-mono,monospace);letter-spacing:.12em;text-transform:uppercase;color:var(--cm-ink-3,#8a9696)}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-in{width:100%;min-width:0;box-sizing:border-box;padding:12px 14px;border-radius:12px;border:1px solid var(--cm-borda-on,rgba(200,151,99,.4));background:rgba(0,0,0,.22);color:var(--cm-ink,#f4efe6);font:600 18px/1.2 var(--cm-mono,monospace);letter-spacing:.05em;font-variant-numeric:tabular-nums}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-in:focus{outline:2px solid var(--cm-ouro,#C89763);outline-offset:1px}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-go{padding:13px 14px;border-radius:12px;border:0;background:linear-gradient(135deg,var(--cm-ouro-claro,#e0b98a),var(--cm-ouro,#C89763));color:#0b1f20;font:700 13px/1 var(--cm-sans,Montserrat,sans-serif);cursor:pointer;white-space:nowrap;transition:opacity .2s ease}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-go:disabled{opacity:.4;cursor:not-allowed}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-msg{margin:9px 0 12px;font:500 12.5px/1.45 var(--cm-sans,Montserrat,sans-serif);color:var(--cm-ink-3,#8a9696)}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-msg.ok{color:var(--cm-ok,#3FB984)}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-msg.bad{color:var(--cm-critico,#E5484D)}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-ult{display:flex;flex-direction:column;gap:4px;border-top:1px solid var(--cm-borda,rgba(255,255,255,.08));padding-top:8px}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-linha{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:10px;align-items:center;width:100%;padding:8px;border-radius:10px;border:1px solid transparent;background:transparent;color:inherit;text-align:left;cursor:pointer;font:inherit}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-linha:hover{background:rgba(200,151,99,.06);border-color:var(--cm-borda,rgba(255,255,255,.08))}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-linha b{display:block;min-width:0;font:600 13px/1.25 var(--cm-sans,Montserrat,sans-serif);color:var(--cm-ink,#f4efe6);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
    'html[data-visual-tema="comando"] #cm-central .ss-rx-linha small{display:block;margin-top:2px;font:400 11px/1.3 var(--cm-mono,monospace);color:var(--cm-ink-3,#8a9696)}',
    'html[data-visual-tema="comando"] #cm-central .ss-av{width:30px;height:30px;border-radius:9px;display:grid;place-items:center;font:700 11px/1 var(--cm-mono,monospace);color:var(--cm-ouro-claro,#e0b98a);background:rgba(200,151,99,.12)}',
    'html[data-visual-tema="comando"] #cm-central .ss-pill{display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:999px;font:600 11px/1.2 var(--cm-sans,Montserrat,sans-serif);font-style:normal;color:var(--tom);background:color-mix(in srgb,var(--tom) 13%,transparent);border:1px solid color-mix(in srgb,var(--tom) 35%,transparent);white-space:nowrap}',
    'html[data-visual-tema="comando"] #cm-central .ss-pill::before{content:"";width:6px;height:6px;border-radius:50%;background:var(--tom)}',
    'html[data-visual-tema="comando"] #cm-central .ss-com-num{display:flex;align-items:center;gap:14px;padding:4px 0 14px}',
    'html[data-visual-tema="comando"] #cm-central .ss-com-num strong{font:600 46px/1 var(--cm-mono,monospace);letter-spacing:-.03em;color:var(--cm-numero,#f4efe6);font-variant-numeric:tabular-nums}',
    'html[data-visual-tema="comando"] #cm-central .ss-com-num span{display:block;font:600 14px/1.3 var(--cm-sans,Montserrat,sans-serif);color:var(--cm-ink,#f4efe6)}',
    'html[data-visual-tema="comando"] #cm-central .ss-com-num small{display:block;margin-top:3px;font:400 12px/1.4 var(--cm-sans,Montserrat,sans-serif);color:var(--cm-ink-3,#8a9696)}',
    'html[data-visual-tema="comando"] #cm-central .ss-com-acoes{margin-top:auto;display:flex;gap:8px;flex-wrap:wrap}',
    'html[data-visual-tema="comando"] #cm-central .ss-com-acoes button{padding:8px 12px;border-radius:9px;border:1px solid var(--cm-borda-on,rgba(200,151,99,.4));background:transparent;color:var(--cm-ouro-claro,#e0b98a);font:600 12px/1 var(--cm-sans,Montserrat,sans-serif);cursor:pointer}',
    'html[data-visual-tema="comando"] #cm-central .ss-com-acoes button:hover{background:rgba(200,151,99,.1)}',
    '@keyframes ss-entra{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}',
    '@keyframes ss-vivo{0%,100%{opacity:1}50%{opacity:.45}}',
    '@keyframes ss-brilho{from{background-position:200% 0}to{background-position:-200% 0}}',
    '@media (max-width:1100px){html[data-visual-tema="comando"] #cm-central .ss-principal,html[data-visual-tema="comando"] #cm-central .ss-rx,html[data-visual-tema="comando"] #cm-central .cm-b-agentes,html[data-visual-tema="comando"] #cm-central .cm-b-acoes,html[data-visual-tema="comando"] #cm-central .ss-com{grid-column:span 12}html[data-visual-tema="comando"] #cm-central .cm-ag-lista{grid-template-columns:repeat(2,minmax(0,1fr))}html[data-visual-tema="comando"] #cm-central .cm-acoes{grid-template-columns:repeat(2,minmax(0,1fr))}}',
    '@media (max-width:760px){html[data-visual-tema="comando"] #cm-central .ss-foco strong{font-size:48px}html[data-visual-tema="comando"] #cm-central .cm-ag-lista{grid-template-columns:minmax(0,1fr)}html[data-visual-tema="comando"] #cm-central .cm-acoes{grid-template-columns:minmax(0,1fr)}html[data-visual-tema="comando"] #cm-central .ss-rx-form{grid-template-columns:minmax(0,1fr)}}',
    '@media (prefers-reduced-motion:reduce){html[data-visual-tema="comando"] #cm-central *,html[data-visual-tema="comando"] #cm-central *::before{animation:none !important;transition:none !important}}'
  ].join("\n");

  function injetaEstilos() {
    if (document.getElementById("ss-central-estilos")) return;
    var s = document.createElement("style");
    s.id = "ss-central-estilos"; s.textContent = CSS_CENTRAL;
    (document.head || H).appendChild(s);
  }
  function setHtml(n, h) { if (n && n.__h !== h) { n.__h = h; n.innerHTML = h; } }
  function setTxt(n, t) { if (n && n.textContent !== t) n.textContent = t; }
  function cnpjDig(v) { return String(v || "").replace(/\D/g, ""); }
  function mascaraCnpj(v) {
    var d = cnpjDig(v).slice(0, 14);
    if (d.length > 12) return d.slice(0, 2) + "." + d.slice(2, 5) + "." + d.slice(5, 8) + "/" + d.slice(8, 12) + "-" + d.slice(12);
    if (d.length > 8) return d.slice(0, 2) + "." + d.slice(2, 5) + "." + d.slice(5, 8) + "/" + d.slice(8);
    if (d.length > 5) return d.slice(0, 2) + "." + d.slice(2, 5) + "." + d.slice(5);
    if (d.length > 2) return d.slice(0, 2) + "." + d.slice(2);
    return d;
  }
  function cnpjOk(d) {
    if (!/^\d{14}$/.test(d) || /^(\d)\1{13}$/.test(d)) return false;
    function dv(base, pesos) { var s = 0; for (var i = 0; i < pesos.length; i++) s += Number(base.charAt(i)) * pesos[i]; var r = s % 11; return r < 2 ? 0 : 11 - r; }
    var d1 = dv(d.slice(0, 12), [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]);
    var d2 = dv(d.slice(0, 12) + d1, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]);
    return d1 === Number(d.charAt(12)) && d2 === Number(d.charAt(13));
  }
  function dataCurta(iso) { var m = /^\d{4}-(\d{2})-(\d{2})/.exec(String(iso || "")); return m ? m[2] + "/" + m[1] : ""; }
  function haQuanto(v) {
    if (!v) return "";
    var s = String(v), t = Date.parse(/Z$|[+-]\d\d:\d\d$/.test(s) ? s : s.replace(" ", "T") + "Z");
    if (isNaN(t)) return "";
    var min = Math.round((Date.now() - t) / 60000);
    if (min < 1) return "agora";
    if (min < 60) return "há " + min + " min";
    var h = Math.round(min / 60);
    if (h < 24) return "há " + h + " h";
    var d = Math.round(h / 24);
    return d === 1 ? "ontem" : "há " + d + " dias";
  }
  var VEREDITO = { URGENTE: ["Urgente", "crit"], CAUTELA: ["Cautela", "warn"], OPORTUNIDADE: ["Oportunidade", "ok"], SEM_DIVIDA: ["Sem dívida", "ok"] };
  var TOM = { crit: "var(--cm-critico,#E5484D)", warn: "#E3A23B", ok: "var(--cm-ok,#3FB984)", neutro: "var(--cm-ink-3,#8a9696)" };
  function veredito(v) { var k = String(v || "").toUpperCase(); return VEREDITO[k] || (v ? [String(v), "neutro"] : ["Em análise", "neutro"]); }
  function pill(tom, txt) { return '<em class="ss-pill" style="--tom:' + TOM[tom] + '">' + esc(txt) + "</em>"; }
  function ini(t) { var p = String(t || "?").trim().split(/\s+/); return esc(((p[0] || "?").charAt(0) + (p.length > 1 ? p[p.length - 1].charAt(0) : "")).toUpperCase()); }

  var central = null, titulo = null, ref = {};
  function montaCentral() {
    injetaEstilos();
    central = document.createElement("section");
    central.id = "cm-central"; central.setAttribute("aria-label", "Central de comando");
    central.innerHTML =
      '<div class="cm-cab"><div><div class="cm-rot"><i></i>Central de comando · Santos & Soares</div><h2></h2></div><div class="cm-data"></div></div>' +
      '<p class="ss-frase" aria-live="polite"><i aria-hidden="true"></i><span></span></p>' +
      '<button type="button" id="cm-cmd">' + I.cmd + "<span>Buscar cliente, abrir módulo ou executar uma ação…</span><kbd>" + ATALHO + "</kbd></button>" +
      '<div class="cm-bento">' +
        '<section class="cm-b ss-principal" aria-label="O que precisa de você agora"><div class="cm-bt"><b>' + I.alvo + 'O que precisa de você agora</b><button type="button" data-ir="/agenda">Agenda ' + I.ir + "</button></div>" +
          '<div class="ss-foco"><strong data-ref="total">—</strong><div><span data-ref="foco">Montando a sua mesa…</span><small data-ref="foco-sub"></small></div></div>' +
          '<ol class="ss-fila" data-ref="fila"></ol></section>' +
        '<section class="cm-b ss-rx" aria-label="Raio-X por CNPJ"><div class="cm-bt"><b>' + I.balanca + 'Raio-X por CNPJ</b><button type="button" data-ir="/tributario">Tributário ' + I.ir + "</button></div>" +
          '<form class="ss-rx-form" novalidate><label class="ss-rx-campo"><span>CNPJ da empresa</span><input id="ss-rx-cnpj" class="ss-rx-in" type="text" inputmode="numeric" autocomplete="off" placeholder="00.000.000/0000-00" maxlength="18" aria-describedby="ss-rx-msg"></label><button type="submit" class="ss-rx-go" disabled>Gerar Raio-X</button></form>' +
          '<p class="ss-rx-msg" id="ss-rx-msg" aria-live="polite">Digite os 14 números. A máscara entra sozinha.</p>' +
          '<div class="ss-rx-ult" data-ref="rxult"></div></section>' +
        '<div class="cm-b cm-b-agentes" hidden><div class="cm-bt"><b>' + I.robo + 'Agentes de IA</b><button type="button" data-ir="/painel-gestor.html">Escritório ' + I.ir + '</button></div><div class="cm-ag-lista"></div><div class="cm-feed"></div></div>' +
        '<section class="cm-b ss-com" aria-label="Comercial"><div class="cm-bt"><b>' + I.lead + 'Comercial</b></div>' +
          '<div class="ss-com-num"><strong data-ref="r1">—</strong><div><span>R1 agendadas</span><small data-ref="r1sub">diagnóstico gratuito marcado no funil</small></div></div>' +
          '<div class="ss-com-acoes"><button type="button" data-ir="/crm">Abrir funil</button><button type="button" data-ir="/chat">Conversas</button></div></section>' +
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
    ref = {
      total: central.querySelector('[data-ref="total"]'), foco: central.querySelector('[data-ref="foco"]'),
      focoSub: central.querySelector('[data-ref="foco-sub"]'), fila: central.querySelector('[data-ref="fila"]'),
      rxUlt: central.querySelector('[data-ref="rxult"]'), r1: central.querySelector('[data-ref="r1"]'),
      r1Sub: central.querySelector('[data-ref="r1sub"]'),
      frase: central.querySelector(".ss-frase span")
    };
    var rxIn = central.querySelector("#ss-rx-cnpj"), rxMsg = central.querySelector("#ss-rx-msg"), rxGo = central.querySelector(".ss-rx-go");
    function validaRx() {
      var d = cnpjDig(rxIn.value), ok = cnpjOk(d);
      rxMsg.className = "ss-rx-msg";
      if (!d) rxMsg.textContent = "Digite os 14 números. A máscara entra sozinha.";
      else if (d.length < 14) rxMsg.textContent = "Faltam " + (14 - d.length) + (14 - d.length === 1 ? " número." : " números.");
      else if (!ok) { rxMsg.className = "ss-rx-msg bad"; rxMsg.textContent = "O dígito verificador não confere. Confira o CNPJ."; }
      else { rxMsg.className = "ss-rx-msg ok"; rxMsg.textContent = "CNPJ válido. Pronto para gerar o Raio-X."; }
      rxGo.disabled = !ok;
    }
    rxIn.addEventListener("input", function () { rxIn.value = mascaraCnpj(rxIn.value); validaRx(); });
    central.querySelector(".ss-rx-form").addEventListener("submit", function (e) {
      e.preventDefault();
      var d = cnpjDig(rxIn.value);
      if (!cnpjOk(d)) { validaRx(); rxIn.focus(); return; }
      /* o Tributario le ?cnpj=<digitos> da URL e gera o Raio-X */
      history.pushState({}, "", "/tributario?cnpj=" + d);
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    /* acoes da central: um ouvinte so (os itens sao refeitos a cada atualizacao) */
    central.addEventListener("click", function (e) {
      var t = e.target && e.target.closest ? e.target.closest("[data-ir],[data-rx],[data-act]") : null;
      if (!t) return;
      e.preventDefault();
      if (t.hasAttribute("data-rx")) abreRaioX(t.getAttribute("data-rx"));
      else if (t.hasAttribute("data-act")) { if (t.getAttribute("data-act") === "retry") carregaResumo(true); }
      else ir(t.getAttribute("data-ir"));
    });
    central.querySelector('[data-pal="1"]').addEventListener("click", abrePaleta);
    titulo = document.createElement("div");
    titulo.className = "cm-mod-titulo";
    titulo.textContent = "Módulos do escritório";
  }
  function abreRaioX(id) {
    try { sessionStorage.setItem("ss_trib_abrir", String(id)); } catch (x) {}
    ir("/tributario");
  }
  var ORDEM_SEV = { crit: 0, warn: 1, ok: 2 };
  /* a fila: o que pede a pessoa agora, do mais urgente ao acompanhamento (so itens reais) */
  function montaFila() {
    var sec = (DADOS.resumo && DADOS.resumo.secoes) || {}, cards = {}, it = [];
    Object.keys(sec).forEach(function (k) { ((sec[k] && sec[k].cards) || []).forEach(function (c) { cards[c.id] = c; }); });
    function card(id) { return cards[id] && Number(cards[id].valor) > 0 ? cards[id] : null; }
    var c, dia = DADOS.dia, rx = Array.isArray(DADOS.raiox) ? DADOS.raiox.slice(0, 12) : [];
    var atr = (dia && dia.tarefas && dia.tarefas.atrasadas) || [], hoje = (dia && dia.tarefas && dia.tarefas.hoje) || [];
    if ((c = card("prazos_hoje"))) it.push({ sev: "crit", t: c.valor + (c.valor === 1 ? " prazo fatal hoje" : " prazos fatais hoje"), d: c.detalhe || "", acao: "Abrir agenda", href: c.link || "/agenda" });
    atr.slice(0, 3).forEach(function (t) {
      it.push({ sev: "crit", t: t.titulo || "Tarefa atrasada", d: "venceu " + (dataCurta(t.compromisso) || "antes de hoje") + (t.cliente ? " · " + t.cliente : ""), acao: "Abrir tarefa", href: "/tarefas" });
    });
    if (!atr.length && (c = card("tarefas_atrasadas"))) it.push({ sev: "crit", t: c.valor + (c.valor === 1 ? " tarefa atrasada" : " tarefas atrasadas"), d: c.detalhe || "", acao: "Ver tarefas", href: c.link || "/tarefas" });
    rx.forEach(function (x) {
      if (x.status === "pronto" && String(x.veredito || "").toUpperCase() === "URGENTE") it.push({ sev: "crit", t: "Raio-X urgente: " + (x.razao_social || mascaraCnpj(x.cnpj)), d: "dívida de " + (x.total_divida != null ? Number(x.total_divida).toLocaleString("pt-BR", { style: "currency", currency: "BRL" }) : "–") + " · " + haQuanto(x.criado_em), acao: "Abrir Raio-X", rx: x.id });
    });
    if ((c = card("intimacoes"))) it.push({ sev: "warn", t: c.valor + (c.valor === 1 ? " intimação para decidir" : " intimações para decidir"), d: c.detalhe || "", acao: "Decidir", href: c.link || "/intimacoes" });
    if ((c = card("nao_lidas"))) it.push({ sev: "warn", t: c.valor + (c.valor === 1 ? " conversa com mensagem sem resposta" : " conversas com mensagem sem resposta"), d: c.detalhe || "", acao: "Responder", href: "/chat" });
    rx.forEach(function (x) {
      if (x.status === "pronto" && String(x.veredito || "").toUpperCase() === "OPORTUNIDADE") it.push({ sev: "ok", t: "Oportunidade no Raio-X: " + (x.razao_social || mascaraCnpj(x.cnpj)), d: haQuanto(x.criado_em), acao: "Abrir Raio-X", rx: x.id });
    });
    if (Array.isArray(DADOS.r1) && DADOS.r1.length) it.push({ sev: "ok", t: DADOS.r1.length + (DADOS.r1.length === 1 ? " R1 agendada" : " R1 agendadas"), d: "diagnóstico gratuito marcado no funil", acao: "Abrir funil", href: "/crm" });
    hoje.slice(0, 2).forEach(function (t) { it.push({ sev: "ok", t: t.titulo || "Tarefa para hoje", d: t.cliente || "para hoje", acao: "Abrir tarefa", href: "/tarefas" }); });
    if ((c = card("prazos_7d")) && !card("prazos_hoje")) it.push({ sev: "ok", t: c.valor + (c.valor === 1 ? " prazo nos próximos 7 dias" : " prazos nos próximos 7 dias"), d: c.detalhe || "", acao: "Abrir agenda", href: c.link || "/agenda" });
    it.sort(function (a, b) { return ORDEM_SEV[a.sev] - ORDEM_SEV[b.sev]; });
    return it;
  }
  function itemFila(s, i) {
    var alvo = s.rx ? ' data-rx="' + esc(s.rx) + '"' : ' data-ir="' + esc(s.href) + '"';
    return '<li class="ss-fi ' + s.sev + '" style="--i:' + i + '"><span class="ss-dot" aria-hidden="true"></span><div style="min-width:0"><b>' + esc(s.t) +
      '</b>' + (s.d ? "<small>" + esc(s.d) + "</small>" : "") + '</div><button type="button" class="ss-fa"' + alvo + ">" + esc(s.acao) + I.ir + "</button></li>";
  }
  function fraseRegra(f) {
    if (DADOS.resumo === undefined && DADOS.dia === undefined) return "Montando o seu dia…";
    if (DADOS.resumo === null && !DADOS.dia) return "Não consegui atualizar o dia agora. Os números voltam sozinhos em instantes.";
    var crit = f.filter(function (x) { return x.sev === "crit"; }).length, warn = f.filter(function (x) { return x.sev === "warn"; }).length;
    if (!crit && !warn) return "Dia tranquilo: nada vencido e nenhuma intimação esperando decisão.";
    var partes = [];
    if (crit) partes.push(crit + (crit === 1 ? " urgente" : " urgentes"));
    if (warn) partes.push(warn + " para decidir ou responder");
    return "Hoje: " + partes.join(" e ") + ". Comece pela primeira linha da fila.";
  }
  function pintaCentro() {
    if (!central) return;
    var f = montaFila(), crit = f.filter(function (x) { return x.sev === "crit"; }).length, warn = f.filter(function (x) { return x.sev === "warn"; }).length;
    var pend = crit + warn, carregando = DADOS.resumo === undefined && DADOS.dia === undefined;
    setTxt(ref.total, carregando ? "—" : String(pend));
    setTxt(ref.foco, carregando ? "Montando a sua mesa…" : pend === 0 ? "Nada pede você agora" : pend === 1 ? "item pede você agora" : "itens pedem você agora");
    setTxt(ref.focoSub, carregando ? "" : pend === 0 ? "Tudo em dia. O restante é acompanhamento." : crit + " urgente" + (crit === 1 ? "" : "s") + " · " + warn + " para decidir");
    var h;
    if (carregando) h = '<li class="ss-sk" aria-hidden="true"></li><li class="ss-sk" aria-hidden="true"></li><li class="ss-sk" aria-hidden="true"></li>';
    else if (DADOS.resumo === null && !f.length) h = '<li class="ss-vazio">Não consegui atualizar a mesa agora. <button type="button" class="ss-fa" data-act="retry">Tentar de novo</button></li>';
    else if (!f.length) h = '<li class="ss-vazio">' + I.check + "<span>Sem pendências na sua mesa. Use o tempo para adiantar peças ou o funil do CRM.</span></li>";
    else h = f.slice(0, 9).map(itemFila).join("");
    setHtml(ref.fila, h);
    setTxt(ref.frase, DADOS.ai || fraseRegra(f));
    pintaRxUlt();
    setTxt(ref.r1, DADOS.r1 === undefined ? "—" : DADOS.r1 === null ? "?" : String(DADOS.r1.length));
    setTxt(ref.r1Sub, DADOS.r1 === null ? "não consegui ler agora" : "diagnóstico gratuito marcado no funil");
  }
  function pintaRxUlt() {
    if (!ref.rxUlt) return;
    var it = DADOS.raiox, h;
    if (it === undefined) h = '<div class="ss-sk" aria-hidden="true"></div>';
    else if (it === null) h = '<p class="ss-vazio-p">Não consegui carregar os Raio-X agora.</p>';
    else if (!it.length) h = '<p class="ss-vazio-p">Nenhum Raio-X ainda. Digite um CNPJ acima e gere o primeiro.</p>';
    else h = it.slice(0, 3).map(function (x) {
      var nome = x.razao_social || mascaraCnpj(x.cnpj), st;
      if (x.status === "pronto") st = veredito(x.veredito);
      else if (x.status === "erro") st = ["Erro", "crit"];
      else st = ["Em andamento", "neutro"];
      return '<button type="button" class="ss-rx-linha" data-rx="' + esc(x.id) + '"><span class="ss-av" aria-hidden="true">' + ini(nome) + '</span><span style="min-width:0"><b>' +
        esc(nome) + "</b><small>" + esc(mascaraCnpj(x.cnpj) + " · " + haQuanto(x.criado_em)) + "</small></span>" + pill(st[1], st[0]) + "</button>";
    }).join("");
    setHtml(ref.rxUlt, h);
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
    var linhas = pes.map(function (p) {
      var e = ult[p.id], on = !!e && e.tipo !== "fim" && (Date.now() - new Date(e.em).getTime()) < 15 * 60000;
      return { p: p, e: e, on: on };
    });
    linhas.sort(function (a, b) { return (b.on ? 1 : 0) - (a.on ? 1 : 0); });
    var h = linhas.slice(0, 6).map(function (x) {
      var p = x.p, e = x.e;
      var av = RETRATOS[p.simbolo] ? ' style="background-image:url(/agentes/' + esc(p.simbolo) + '_busto.webp)"' : "";
      var ini1 = RETRATOS[p.simbolo] ? "" : esc((p.nome || "?").charAt(0));
      var sub = x.on ? (e.texto || e.alvo || "trabalhando") + " · " + quando(e.em) : (p.funcao || "pronto para o próximo pedido");
      return '<a class="cm-ag' + (x.on ? " on" : "") + '" href="/painel-gestor.html" data-ir="/painel-gestor.html"><span class="cm-ag-av"' + av + ">" + ini1 + "</span>" +
        "<span><b>" + esc(p.nome) + "</b><small>" + esc(sub) + "</small></span><em>" + (x.on ? "trabalhando" : "pronto") + "</em></a>";
    }).join("");
    setHtml(box.querySelector(".cm-ag-lista"), h);
    var ev = DADOS.eventos.slice(-3).reverse();
    var f = ev.length ? ev.map(function (e) {
      var d = new Date(e.em);
      return "<div><time>" + (isNaN(d) ? "--:--" : hora(d)) + "</time><span>" + esc((nomes[e.quem] || e.quem) + " · " + (e.texto || e.alvo || e.tipo)) + "</span></div>";
    }).join("") : '<div class="cm-vazio">Nenhuma atividade registrada ainda. Cada ação no sistema aparece aqui na hora.</div>';
    setHtml(box.querySelector(".cm-feed"), f);
  }
  function pintaInteg() {
    if (!central) return;
    var box = central.querySelector(".cm-b-integ");
    var p = (DADOS.escritorio && DADOS.escritorio.portas) || [];
    if (!p.length) { box.hidden = true; return; }
    box.hidden = false;
    var lig = p.filter(function (x) { return x.ligada; }).length;
    var h = p.map(function (x) { return '<span class="' + (x.ligada ? "on" : "") + '"><i></i>' + esc(x.nome) + "</span>"; }).join("");
    setHtml(box.querySelector(".cm-integ"), h);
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
    if (novoAgora) { pintaCentro(); pintaAgentes(); pintaInteg(); }
    carregaResumo(false); carregaEventos(); carregaDia(false); carregaRaiox(false); carregaR1(); carregaFrase();
    grade.querySelectorAll(".mod-card").forEach(function (c) {
      var hh = c.querySelector("h3"), t = hh ? hh.textContent.trim().toLowerCase() : "";
      var ico = ICO[t] && ICO[t] !== ICO["início"] ? ICO[t] : reserva(t);
      if (ico && c.style.getPropertyValue("--cm-ico") !== ico) c.style.setProperty("--cm-ico", ico);
      else if (!ico && c.style.getPropertyValue("--cm-ico")) c.style.removeProperty("--cm-ico");
    });
  }

  function saudacao() {
    var h = new Date().getHours(), p = h < 5 ? "Boa noite" : h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
    var nome = nomeJWT().replace(EMOJI, "").trim().split(/\s+/)[0] || "";
    return nome ? p + ", <em>" + esc(nome) + "</em>" : p;
  }
  function carregaDia(forca) {
    if (!token()) return;
    if (!forca && Date.now() - DADOS.emDia < 120000) return;
    DADOS.emDia = Date.now();
    api("/api/assistente/meu-dia?sem_texto=true").then(function (j) { DADOS.dia = j; pintaCentro(); pintaAgentes(); })
      .catch(function () { DADOS.dia = null; pintaCentro(); });
  }
  function carregaRaiox(forca) {
    if (!token()) return;
    if (!forca && Date.now() - DADOS.emRx < 60000) return;
    DADOS.emRx = Date.now();
    api("/api/tributario/raiox?limite=12").then(function (j) { DADOS.raiox = (j && j.itens) || []; pintaCentro(); })
      .catch(function () { DADOS.raiox = null; pintaCentro(); });
  }
  function carregaR1() {
    if (!token() || Date.now() - DADOS.emR1 < 120000) return;
    DADOS.emR1 = Date.now();
    api("/api/atendimento/conversas?etapa=" + encodeURIComponent("R1 agendada")).then(function (j) { DADOS.r1 = Array.isArray(j) ? j : []; pintaCentro(); })
      .catch(function () { DADOS.r1 = null; pintaCentro(); });
  }
  /* frase do dia: o texto do assistente (uma vez por dia, guardado na sessao); sem ele, a frase sai pelas regras */
  function carregaFrase() {
    if (!token()) return;
    var hoje = new Date().toDateString();
    try {
      var g = JSON.parse(sessionStorage.getItem("ss_frase") || "null");
      if (g && g.dia === hoje) { if (DADOS.ai !== g.texto) { DADOS.ai = g.texto; pintaCentro(); } return; }
    } catch (e) {}
    if (Date.now() - DADOS.emAi < 600000) return;
    DADOS.emAi = Date.now();
    var ctl = typeof AbortController === "function" ? new AbortController() : null;
    var t = setTimeout(function () { if (ctl) ctl.abort(); }, 9000);
    fetch("/api/assistente/meu-dia", { headers: { Authorization: "Bearer " + token() }, cache: "no-store", signal: ctl ? ctl.signal : undefined })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        clearTimeout(t);
        var tx = j && typeof j.texto === "string" ? j.texto.trim() : "";
        if (!tx) return;
        DADOS.ai = tx; pintaCentro();
        try { sessionStorage.setItem("ss_frase", JSON.stringify({ dia: hoje, texto: tx })); } catch (e) {}
      })
      .catch(function () { clearTimeout(t); });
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
