/* Modulo "Tributario" da Santos & Soares (tela /tributario, 4 abas).
   1. Raio-X: CNPJ -> POST /api/tributario/raiox; lista dos ultimos; gaveta com o detalhe
      (polling a cada 3 s enquanto status = rodando).
   2. Clientes (com procuracao): coleta no e-CAC; procuracao, situacao fiscal, parcelamentos, caixa postal.
   3. CAPAG: formulario do avaliador -> POST /capag/avaliar. A faixa A/B/C/D vem do Regularize.
   4. Integracoes: GET /status (Infosimples, Integra Contador, certificado A1, gasto do mes, modo simulado).
   Item "Tributario" no menu lateral, logo depois de "Clientes e Processos" (grupo de modulos).
   A rota nao existe no bundle: a tela e montada sobre a area de conteudo (menu e topo continuam).
   Depende de advp-base.js (window.ESCR). Nao mexe no bundle. Sem emoji: icones pelo ico(). */
(function () {
  "use strict";
  if (window.__escTributario || !window.ESCR) return;
  window.__escTributario = true;
  var R = window.ESCR, el = R.el, ico = R.ico;
  var API = "/api/tributario", ROTA = "/tributario";

  var CSS = [
    ".trib-tela{flex:1 1 auto;min-height:0;overflow:auto;box-sizing:border-box;width:100%;max-width:1180px;padding:26px 30px 48px;color:var(--text)}",
    ".trib-cab h1{font-family:Merriweather,Georgia,serif;font-size:24px;line-height:1.2;margin:0;color:var(--text)}",
    ".trib-cab p{margin:6px 0 0;font-size:13.5px;line-height:1.5;color:var(--muted);max-width:72ch}",
    ".trib-faixa{margin:14px 0 0}",
    ".trib-abas-wrap{margin:18px 0}",
    ".trib-abas{max-width:100%}",
    ".trib-abas .ry-aba{white-space:nowrap;flex:0 0 auto}",
    ".trib-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;align-items:start}",
    ".trib-grid > .ry-card{margin:0;min-width:0}",
    ".trib-larg{grid-column:1/-1}",
    ".trib-cartao h3{display:flex;align-items:center;gap:8px;font-family:Merriweather,Georgia,serif;font-size:15px;font-weight:700}",
    ".trib-cartao h3 .ry-ico{color:var(--gold)}",
    ".trib-kpi{font-family:Merriweather,Georgia,serif;font-size:26px;font-weight:900;line-height:1.1;color:var(--text);font-variant-numeric:tabular-nums}",
    ".trib-kpi-rot{font-size:12px;font-weight:700;color:var(--esc-rotulo,var(--muted));margin-top:4px}",
    ".trib-duplas{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:12px 0}",
    ".trib-dupla{padding:10px 12px;border-radius:10px;background:var(--surface-2)}",
    ".trib-veredito{display:flex;gap:18px;align-items:flex-start;justify-content:space-between;flex-wrap:wrap;padding:16px 18px;border-radius:14px;border:1px solid var(--tom);border-left:6px solid var(--tom);background:color-mix(in srgb,var(--tom) 9%,var(--surface-solid))}",
    ".trib-veredito .trib-tit{font-family:Merriweather,Georgia,serif;font-size:21px;font-weight:900;line-height:1.2;color:var(--tom);margin:4px 0 6px}",
    ".trib-veredito p{margin:0;font-size:14px;line-height:1.55;color:var(--text);max-width:80ch}",
    ".trib-veredito .ry-rot{display:block}",
    ".trib-barra{height:10px;border-radius:999px;background:var(--surface-3,var(--border));overflow:hidden;margin:8px 0 4px}",
    ".trib-barra i{display:block;height:100%;border-radius:inherit;background:var(--tom,var(--gold))}",
    ".trib-dl{display:grid;grid-template-columns:minmax(0,max-content) minmax(0,1fr);gap:7px 14px;margin:0;font-size:13.5px}",
    ".trib-dl dt{color:var(--esc-rotulo,var(--muted));font-weight:700;font-size:12.5px;align-self:center}",
    ".trib-dl dd{margin:0;color:var(--text);min-width:0;overflow-wrap:anywhere}",
    ".trib-lista{margin:0;padding-left:20px;font-size:13.5px;line-height:1.55;color:var(--text)}",
    ".trib-lista li + li{margin-top:5px}",
    ".trib-lista ul{margin:4px 0 0;padding-left:18px;color:var(--muted)}",
    ".trib-cert{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:10px 0;border-bottom:1px solid var(--border-soft,var(--border))}",
    ".trib-cert:last-child{border-bottom:0}",
    ".trib-cert b{min-width:120px;font-size:13.5px}",
    ".trib-cert small{color:var(--muted);font-size:12.5px}",
    ".trib-form{display:grid;gap:16px}",
    ".trib-fs{border:0;margin:0;padding:0;min-width:0;display:grid;gap:12px}",
    ".trib-fs legend{font-family:Merriweather,Georgia,serif;font-size:14px;font-weight:700;color:var(--text);padding:0;margin-bottom:4px}",
    ".trib-linha-form{display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap}",
    ".trib-linha-form > .ry-campo{flex:1 1 260px;min-width:0}",
    ".trib-acoes{display:flex;gap:10px;flex-wrap:wrap;align-items:center;justify-content:space-between}",
    ".trib-erro{display:block;font-size:12.5px;color:var(--esc-vermelho)}",
    ".trib-erro:empty{display:none}",
    ".trib-cred{display:grid;grid-template-columns:minmax(0,1.3fr) repeat(3,minmax(0,1fr)) auto;gap:8px;align-items:end;padding:10px;border-radius:10px;border:1px solid var(--border);background:var(--surface-2)}",
    ".trib-cred .trib-check{grid-column:1/-2}",
    ".trib-check{display:flex;gap:9px;align-items:flex-start;font-size:13.5px;cursor:pointer;color:var(--text)}",
    ".trib-check input{width:18px;height:18px;margin-top:2px;flex:none;accent-color:var(--gold)}",
    ".trib-docs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 14px}",
    ".trib-duas{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:16px;align-items:start}",
    ".trib-sticky{position:sticky;top:12px}",
    ".trib-link{background:none;border:0;padding:0;margin:0;font:inherit;font-weight:700;color:var(--esc-azul-forte,var(--gold));text-align:left;cursor:pointer;text-decoration:underline;text-underline-offset:3px}",
    ".trib-link:focus-visible,.trib-check input:focus-visible{outline:2px solid var(--gold);outline-offset:2px;border-radius:4px}",
    ".trib-linha-clicavel{cursor:pointer}",
    ".trib-linha-clicavel:hover td{background:color-mix(in srgb,var(--gold) 6%,transparent)}",
    ".trib-nota{font-size:12.5px;line-height:1.5;color:var(--muted);margin:0}",
    ".trib-prog{display:grid;gap:10px;padding:10px 0}",
    ".ry-nav-trib .ry-nav-txt{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    ".sidebar.collapsed .ry-nav-trib .ry-nav-txt{display:none}",
    "@media (max-width:900px){.trib-grid,.trib-duas{grid-template-columns:minmax(0,1fr)}.trib-sticky{position:static}.trib-tela{padding:18px 16px 40px}}",
    "@media (max-width:760px){.trib-duplas,.trib-docs{grid-template-columns:minmax(0,1fr)}.trib-cred{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.trib-cred .trib-c1{grid-column:1/-1}.trib-cred .trib-check{grid-column:1/-1}.trib-cab h1{font-size:21px}.trib-abas{overflow-x:auto;flex-wrap:nowrap}.trib-dl{grid-template-columns:minmax(0,1fr)}.trib-dl dt{margin-top:6px}.trib-kpi{font-size:22px}}"
  ].join("\n");

  function injetarCss() {
    if (document.getElementById("esc-trib-css")) return;
    var s = el("style", { id: "esc-trib-css" });
    s.textContent = CSS;
    (document.head || document.documentElement).appendChild(s);
  }

  var ABAS = [["raiox", "Raio-X", "lupa"], ["clientes", "Clientes (procuração)", "pasta"], ["capag", "CAPAG", "balanca"], ["integracoes", "Integrações", "anexo"]];
  var STATUS_RX = { rodando: ["Em andamento", "k-ambar"], pronto: ["Pronto", "k-verde"], erro: ["Erro", "k-vermelho"] };
  var VEREDITOS = {
    OPORTUNIDADE: ["Oportunidade", "k-verde", "verde"],
    CAUTELA: ["Cautela", "k-ambar", "ambar"],
    URGENTE: ["Urgente", "k-vermelho", "vermelho"],
    SEM_DIVIDA: ["Sem dívida", "k-verde", "verde"]
  };
  var DOCS = [
    ["laudo", "Laudo técnico", "firmado por profissional habilitado (art. 30, I)"],
    ["balanco", "Balanço patrimonial", "dois últimos exercícios e o corrente (art. 30, I)"],
    ["dre", "DRE", "dois últimos exercícios e o corrente (art. 30, I)"],
    ["dfc", "Demonstração do fluxo de caixa", "dois últimos exercícios e o corrente (art. 30, I)"],
    ["bens", "Relação de bens e direitos", "matrícula, IPTU/ITR, CRLV/IPVA, uso operacional (art. 30, II)"],
    ["credores", "Relação nominal de credores", "natureza, valor e vencimentos (art. 30, III)"],
    ["extratos", "Extratos bancários e de aplicações", "atualizados (art. 30, IV)"],
    ["operacoes_credito", "Operações de crédito e garantias", "descrição das operações (art. 30, V)"]
  ];

  var estado = {
    aberta: false, raiz: null, conteudo: null, displayAnterior: "", aba: "raiox",
    status: null, faixa: null, corpo: null, listaRx: null, timers: [], gaveta: null,
    pendenteReload: location.pathname === ROTA, cnpjRx: "", cnpjCli: ""
  };

  /* ------------------------------------------------------------ utilitarios */
  function brl(v) {
    if (v == null || v === "" || isNaN(Number(v))) return "–";
    return Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
  }
  function num(v) {
    if (v == null || v === "") return null;
    if (typeof v === "number") return isFinite(v) ? v : null;
    var s = String(v).replace(/[R$\s]/g, "");
    var n = s.indexOf(",") >= 0 ? Number(s.replace(/\./g, "").replace(",", ".")) : Number(s.replace(/\.(?=\d{3}(\D|$))/g, ""));
    return isFinite(n) ? n : null;
  }
  function fmtNum(n) { return n == null || n === "" ? "" : Number(n).toLocaleString("pt-BR"); }
  function simNao(v) {
    if (v === true) return "Sim";
    if (v === false) return "Não";
    return v == null || v === "" ? "–" : String(v);
  }
  function txtItem(x) {
    if (x == null) return "";
    if (typeof x !== "object") return String(x);
    if (x.nome || x.nome_socio || x.name) return String(x.nome || x.nome_socio || x.name);
    return Object.keys(x).map(function (k) { return k + ": " + (x[k] == null ? "–" : x[k]); }).join(" · ");
  }
  function mascaraCnpj(v) {
    var d = String(v || "").replace(/\D/g, "").slice(0, 14);
    if (d.length > 12) return d.slice(0, 2) + "." + d.slice(2, 5) + "." + d.slice(5, 8) + "/" + d.slice(8, 12) + "-" + d.slice(12);
    if (d.length > 8) return d.slice(0, 2) + "." + d.slice(2, 5) + "." + d.slice(5, 8) + "/" + d.slice(8);
    if (d.length > 5) return d.slice(0, 2) + "." + d.slice(2, 5) + "." + d.slice(5);
    if (d.length > 2) return d.slice(0, 2) + "." + d.slice(2);
    return d;
  }
  /* digitos verificadores do CNPJ */
  function cnpjValido(d) {
    if (!/^\d{14}$/.test(d) || /^(\d)\1{13}$/.test(d)) return false;
    var p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], p2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2];
    function dv(base, pesos) {
      var s = 0, i;
      for (i = 0; i < pesos.length; i++) s += Number(base.charAt(i)) * pesos[i];
      var r = s % 11;
      return r < 2 ? 0 : 11 - r;
    }
    var d1 = dv(d.slice(0, 12), p1);
    var d2 = dv(d.slice(0, 12) + d1, p2);
    return d1 === Number(d.charAt(12)) && d2 === Number(d.charAt(13));
  }
  function msgErro(e) {
    var m = String((e && e.message) || e || "");
    if (/Failed to fetch|NetworkError|Load failed/i.test(m)) return "Não consegui falar com o servidor agora. Verifique a conexão e tente de novo.";
    var c = /^Erro (\d{3})$/.exec(m);
    if (c) {
      var s = Number(c[1]);
      if (s === 401) return "Sua sessão expirou. Entre de novo no sistema.";
      if (s === 403) return "Você não tem acesso a esta função.";
      if (s === 404) return "Não encontrei este dado no sistema.";
      if (s === 429) return "Limite de consultas atingido. Aguarde um pouco e tente de novo.";
      if (s >= 500) return "O servidor teve um problema ao processar. Tente de novo em instantes.";
    }
    return m || "Algo não deu certo. Tente de novo.";
  }
  function alertaEl(tipo, txt) {
    var a = el("div", { class: "ry-alerta " + (tipo || ""), role: tipo === "erro" ? "alert" : "status" });
    a.innerHTML = ico(tipo === "ok" ? "check" : "alerta") + "<span></span>";
    a.querySelector("span").textContent = txt;
    return a;
  }
  function chip(txt, cor) { return el("span", { class: "ry-chip " + cor, text: txt }); }
  function td(rot, filho) {
    return el("td", { "data-rot": rot }, [typeof filho === "string" ? document.createTextNode(filho) : filho]);
  }
  function vazio(icone, txt) {
    var v = el("div", { class: "ry-vazio" });
    v.innerHTML = ico(icone, 26);
    v.appendChild(document.createTextNode(txt));
    return v;
  }
  function cartao(titulo, icone, larg) {
    var c = el("section", { class: "ry-card trib-cartao" + (larg ? " trib-larg" : "") });
    var h = el("h3");
    h.innerHTML = ico(icone, 16) + "<span></span>";
    h.querySelector("span").textContent = titulo;
    c.appendChild(h);
    return c;
  }
  function dl(pares) {
    var d = el("dl", { class: "trib-dl" });
    pares.forEach(function (p) {
      d.appendChild(el("dt", { text: p[0] }));
      var dd = el("dd");
      if (p[1] && typeof p[1] === "object" && p[1].nodeType) dd.appendChild(p[1]);
      else dd.textContent = p[1] == null || p[1] === "" ? "–" : String(p[1]);
      d.appendChild(dd);
    });
    return d;
  }
  function lista(itens, vazioTxt) {
    if (!itens || !itens.length) return el("p", { class: "trib-nota", text: vazioTxt || "Nada a registrar." });
    var ul = el("ul", { class: "trib-lista" });
    itens.forEach(function (x) { ul.appendChild(el("li", { text: txtItem(x) })); });
    return ul;
  }
  function veredito(v) {
    var k = String(v || "").toUpperCase();
    return VEREDITOS[k] || (v ? [String(v), "k-cinza", "cinza"] : ["Sem veredito", "k-cinza", "cinza"]);
  }
  /* semaforo da certidao: positiva com efeito de negativa = ambar; positiva = vermelho; negativa/regular = verde */
  function semaforoCert(st) {
    var s = String(st || "").toLowerCase();
    if (!s) return ["Sem dados", "k-cinza", "cinza"];
    if (s.indexOf("positiva") >= 0 && s.indexOf("efeito") >= 0) return [st, "k-ambar", "ambar"];
    if (s.indexOf("positiva") >= 0 || s.indexOf("irregular") >= 0 || s.indexOf("vencid") >= 0 || s.indexOf("erro") >= 0) return [st, "k-vermelho", "vermelho"];
    if (s.indexOf("negativa") >= 0 || s.indexOf("regular") >= 0 || s.indexOf("valid") >= 0) return [st, "k-verde", "verde"];
    return [st, "k-cinza", "cinza"];
  }
  function validadeTxt(iso) {
    if (!iso) return "sem validade informada";
    var d = R.diasAte(iso);
    var base = "válida até " + R.dataBR(iso);
    if (d == null) return base;
    if (d < 0) return "vencida em " + R.dataBR(iso);
    if (d <= 30) return base + " (faltam " + d + (d === 1 ? " dia" : " dias") + ")";
    return base;
  }
  function faixaSimulado() {
    return alertaEl("", "Dados de exemplo (modo simulado). Nenhuma consulta real foi feita.");
  }

  /* ------------------------------------------------------------ timers e status */
  function agendarTimer(fn, ms) {
    var t = setTimeout(fn, ms);
    estado.timers.push(t);
    return t;
  }
  function pararTimers() {
    estado.timers.forEach(function (t) { clearTimeout(t); });
    estado.timers = [];
  }
  /* GET que devolve {ok, status, corpo} sem jogar erro: 404 vira estado vazio, nao erro */
  function lerSemErro(caminho) {
    return R.fetch(caminho, { headers: { Authorization: "Bearer " + R.token() } }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (r.ok) return { ok: true, status: r.status, corpo: j };
        if (r.status === 404) return { ok: false, status: 404, corpo: null };
        throw new Error(String((j && j.detail) || ("Erro " + r.status)));
      });
    });
  }
  /* PDF protegido (Authorization): busca com token, abre o Blob em nova aba */
  function abrirPdfProtegido(caminho, aba) {
    return R.fetch(caminho, { headers: { Authorization: "Bearer " + R.token() } }).then(function (r) {
      if (!r.ok) throw new Error(r.status === 401 ? "Sua sessão expirou. Entre de novo no sistema." : "Não consegui abrir o PDF (erro " + r.status + ").");
      return r.blob();
    }).then(function (b) {
      var url = URL.createObjectURL(b);
      if (aba) aba.location.href = url; else window.open(url, "_blank", "noopener");
      setTimeout(function () { URL.revokeObjectURL(url); }, 60000);
    });
  }
  function lerStatus() {
    return R.api(API + "/status").then(function (s) {
      estado.status = s || {};
      if (estado.faixa) {
        estado.faixa.innerHTML = "";
        if (estado.status.simulado) estado.faixa.appendChild(faixaSimulado());
      }
      return estado.status;
    });
  }

  /* ------------------------------------------------------------ menu lateral */
  function marcarMenu(ativo) {
    var item = document.querySelector("[data-esc-trib]");
    if (!item) return;
    if (ativo) {
      document.querySelectorAll(".sidebar a.nav-item.active").forEach(function (a) { if (a !== item) a.classList.remove("active"); });
      item.classList.add("active");
    } else item.classList.remove("active");
  }
  function montarMenu() {
    var bar = document.querySelector(".sidebar");
    if (!bar || !R.token()) return;
    var item = bar.querySelector("[data-esc-trib]");
    if (!item) {
      item = el("a", { class: "nav-item ry-nav-trib", href: ROTA, "data-esc-trib": "1", title: "Tributário", "aria-label": "Tributário",
        on: { click: function (ev) { ev.preventDefault(); if (location.pathname !== ROTA) history.pushState({}, "", ROTA); } } });
      item.innerHTML = '<span class="ico">' + ico("balanca", 18) + '</span><span class="ry-nav-txt"></span>';
      item.querySelector(".ry-nav-txt").textContent = "Tributário";
    }
    var casos = bar.querySelector('a.nav-item[href="/casos"]');
    if (casos) {
      if (casos.nextElementSibling !== item) casos.insertAdjacentElement("afterend", item);
    } else {
      /* sem "Clientes e Processos" para este usuario: fim do grupo de modulos (antes de Administracao) */
      var seps = bar.querySelectorAll(".nav-sep");
      var adm = Array.prototype.find.call(seps, function (s) { return /Administra/i.test(s.textContent); });
      if (adm) { if (adm.previousElementSibling !== item) adm.parentNode.insertBefore(item, adm); }
      else {
        var itens = bar.querySelectorAll("a.nav-item");
        var ult = itens[itens.length - 1];
        if (ult && ult.nextElementSibling !== item) ult.insertAdjacentElement("afterend", item);
      }
    }
    if (estado.aberta) item.classList.add("active");
  }

  /* ------------------------------------------------------------ tela */
  function abrirTela() {
    var main = document.querySelector(".main");
    var conteudo = main && main.querySelector(".content");
    if (!conteudo || !R.token()) return false;
    estado.conteudo = conteudo;
    estado.displayAnterior = conteudo.style.display;
    conteudo.style.display = "none";
    estado.raiz = el("div", { class: "trib-tela", "data-esc-trib-tela": "1" });
    conteudo.parentNode.insertBefore(estado.raiz, conteudo);
    estado.aberta = true;
    marcarMenu(true);
    desenhar();
    lerStatus().catch(function () {});
    return true;
  }
  function fecharTela() {
    pararTimers();
    if (estado.gaveta) { var g = estado.gaveta; estado.gaveta = null; g.fechar(); }
    if (estado.raiz) estado.raiz.remove();
    if (estado.conteudo) estado.conteudo.style.display = estado.displayAnterior;
    estado.raiz = null; estado.conteudo = null; estado.aberta = false;
    estado.listaRx = null; estado.faixa = null;
    marcarMenu(false);
  }
  /* roda a cada mudanca de tela (advp-base): abre, fecha ou mantem a tela de /tributario */
  function sincronizar() {
    var p = location.pathname;
    if (p === ROTA) {
      if (!R.token()) { if (estado.aberta) fecharTela(); return; }
      if (estado.aberta && (!estado.raiz || !estado.raiz.isConnected || !estado.conteudo || !estado.conteudo.isConnected)) {
        estado.aberta = false;   /* o React trocou a area: monta de novo */
        estado.raiz = null; estado.conteudo = null;
      }
      if (!estado.aberta) abrirTela();
      else if (estado.conteudo.style.display !== "none") estado.conteudo.style.display = "none";
      marcarMenu(true);
      return;
    }
    /* recarga em /tributario: o bundle manda para "/" (rota desconhecida); volta o endereco e mantem a tela */
    if (p === "/" && estado.pendenteReload) {
      estado.pendenteReload = false;
      history.replaceState(history.state, "", ROTA);
      return;
    }
    estado.pendenteReload = false;
    if (estado.aberta) fecharTela();
  }

  function desenhar() {
    var raiz = estado.raiz;
    if (!raiz) return;
    raiz.innerHTML = "";
    raiz.appendChild(injetarCabecalho());
    estado.faixa = el("div", { class: "trib-faixa" });
    raiz.appendChild(estado.faixa);
    if (estado.status && estado.status.simulado) estado.faixa.appendChild(faixaSimulado());
    var abas = el("div", { class: "ry-abas trib-abas", role: "tablist", "aria-label": "Seções do Tributário" });
    ABAS.forEach(function (a) {
      var sel = a[0] === estado.aba;
      var b = el("button", { type: "button", class: "ry-aba", role: "tab", id: "trib-tab-" + a[0], "aria-controls": "trib-pn",
        "aria-selected": String(sel), tabindex: sel ? "0" : "-1",
        on: { click: function () { mostrarAba(a[0]); }, keydown: function (ev) { teclaAba(ev, a[0]); } } });
      b.innerHTML = ico(a[2], 15) + "<span></span>";
      b.querySelector("span").textContent = a[1];
      abas.appendChild(b);
    });
    raiz.appendChild(el("div", { class: "trib-abas-wrap" }, [abas]));
    estado.corpo = el("div", { class: "trib-pn", role: "tabpanel", id: "trib-pn", "aria-labelledby": "trib-tab-" + estado.aba });
    raiz.appendChild(estado.corpo);
    renderAba();
  }
  function injetarCabecalho() {
    return el("header", { class: "trib-cab" }, [
      el("h1", { text: "Tributário" }),
      el("p", { text: "Raio-X de dívidas das empresas, clientes com procuração no e-CAC e avaliação da CAPAG." })
    ]);
  }
  function mostrarAba(k) {
    if (k === estado.aba) return;
    estado.aba = k;
    pararTimers();
    estado.listaRx = null;
    var raiz = estado.raiz;
    if (!raiz) return;
    raiz.querySelectorAll(".ry-aba").forEach(function (b) {
      var sel = b.id === "trib-tab-" + k;
      b.setAttribute("aria-selected", String(sel));
      b.tabIndex = sel ? 0 : -1;
    });
    estado.corpo.setAttribute("aria-labelledby", "trib-tab-" + k);
    renderAba();
  }
  function teclaAba(ev, k) {
    var i = ABAS.findIndex ? ABAS.findIndex(function (a) { return a[0] === k; }) : -1;
    var j = -1;
    if (ev.key === "ArrowRight") j = (i + 1) % ABAS.length;
    else if (ev.key === "ArrowLeft") j = (i - 1 + ABAS.length) % ABAS.length;
    else if (ev.key === "Home") j = 0;
    else if (ev.key === "End") j = ABAS.length - 1;
    if (j < 0) return;
    ev.preventDefault();
    var alvo = ABAS[j][0];
    mostrarAba(alvo);
    var b = document.getElementById("trib-tab-" + alvo);
    if (b) b.focus();
  }
  function renderAba() {
    var c = estado.corpo;
    if (!c) return;
    c.innerHTML = "";
    if (estado.aba === "raiox") abaRaiox(c);
    else if (estado.aba === "clientes") abaClientes(c);
    else if (estado.aba === "capag") abaCapag(c);
    else abaIntegracoes(c);
  }

  /* ------------------------------------------------------------ aba 1: Raio-X */
  function abaRaiox(c) {
    var inp = el("input", { class: "ry-inp", id: "trib-rx-cnpj", type: "text", inputmode: "numeric", autocomplete: "off",
      placeholder: "00.000.000/0000-00", maxlength: "18", "aria-describedby": "trib-rx-ajuda trib-rx-erro" });
    inp.value = mascaraCnpj(estado.cnpjRx);
    var erro = el("small", { id: "trib-rx-erro", class: "trib-erro", role: "alert" });
    var geral = el("div", { hidden: true });
    inp.addEventListener("input", function () {
      inp.value = mascaraCnpj(inp.value);
      inp.setAttribute("aria-invalid", "false");
      erro.textContent = "";
    });
    var bGerar = R.botao("Gerar Raio-X", "lupa", "ry-pri", function () { gerar(false); });
    var bForcar = R.botao("Forçar atualização", "atualizar", "ry-peq", function () { gerar(true); });
    function gerar(forcar) {
      var v = inp.value.replace(/\D/g, "");
      estado.cnpjRx = inp.value;
      if (!cnpjValido(v)) {
        inp.setAttribute("aria-invalid", "true");
        erro.textContent = v.length === 14 ? "CNPJ inválido: confira os números (o dígito verificador não confere)." : "Informe os 14 números do CNPJ.";
        inp.focus();
        return;
      }
      if (forcar && !window.confirm("Forçar atualização faz uma nova consulta paga nas fontes, com custo. Continuar?")) return;
      geral.hidden = true;
      bGerar.disabled = bForcar.disabled = true;
      R.api(API + "/raiox", { method: "POST", body: { cnpj: v, forcar: !!forcar } }).then(function (r) {
        bGerar.disabled = bForcar.disabled = false;
        R.aviso(r && r.status === "pronto" ? "Raio-X pronto." : "Raio-X em andamento. Acompanhe pela gaveta.");
        if (r && r.id) abrirRaiox(r.id);
        carregarLista();
      }).catch(function (e) {
        bGerar.disabled = bForcar.disabled = false;
        geral.hidden = false;
        geral.innerHTML = "";
        geral.appendChild(alertaEl("erro", msgErro(e)));
      });
    }
    inp.addEventListener("keydown", function (ev) { if (ev.key === "Enter") { ev.preventDefault(); gerar(false); } });

    c.appendChild(el("div", { class: "ry-card" }, [
      el("h3", { text: "Gerar um Raio-X" }),
      el("div", { class: "trib-form" }, [
        el("div", { class: "trib-linha-form" }, [
          R.campo("CNPJ da empresa", inp, null),
          bGerar
        ]),
        erro,
        el("p", { id: "trib-rx-ajuda", class: "trib-nota", text: "Digite só os números: a máscara é colocada sozinha. O Raio-X junta dívida na PGFN, certidões, execuções e cadastro." }),
        el("div", { class: "trib-acoes" }, [
          el("span", { class: "ry-ajuda", text: "Gera custo: a consulta só é refeita nas fontes pagas quando você força." }),
          bForcar
        ]),
        geral
      ])
    ]));

    var lista = el("div", { style: "margin-top:12px" });
    estado.listaRx = lista;
    var recarregar = el("button", { type: "button", class: "ry-icobtn", title: "Atualizar a lista", "aria-label": "Atualizar a lista",
      html: ico("atualizar", 17), on: { click: carregarLista } });
    c.appendChild(el("div", { class: "ry-card", style: "margin-top:12px" }, [
      el("div", { class: "ry-linha", style: "justify-content:space-between;margin-bottom:6px" }, [
        el("h3", { style: "margin:0", text: "Últimos Raio-X" }), recarregar
      ]),
      lista
    ]));
    carregarLista();
  }

  function carregarLista() {
    var box = estado.listaRx;
    if (!box || !estado.aberta) return;
    if (!box.childNodes.length) box.appendChild(el("div", { class: "ry-carregando", text: "Carregando os últimos Raio-X..." }));
    R.api(API + "/raiox?limite=50").then(function (j) {
      if (estado.listaRx !== box) return;
      box.innerHTML = "";
      var itens = (j && j.itens) || [];
      if (!itens.length) { box.appendChild(vazio("lupa", "Nenhum Raio-X ainda. Informe um CNPJ acima para começar.")); return; }
      var tbody = el("tbody");
      itens.forEach(function (it) {
        var st = STATUS_RX[it.status] || [it.status || "–", "k-cinza"];
        var vd = veredito(it.veredito);
        var nome = el("button", { type: "button", class: "trib-link", text: it.razao_social || "Sem razão social",
          on: { click: function (ev) { ev.stopPropagation(); abrirRaiox(it.id); } } });
        var tr = el("tr", { class: "trib-linha-clicavel", title: "Abrir o Raio-X" }, [
          td("Empresa", nome),
          td("CNPJ", el("span", { class: "ry-num", text: mascaraCnpj(it.cnpj) })),
          td("Dívida total", el("span", { class: "ry-num", text: it.total_divida == null ? "–" : brl(it.total_divida) })),
          td("Veredito", chip(vd[0], vd[1])),
          td("Data", el("span", { class: "ry-num", text: R.dataBR(it.criado_em) })),
          td("Status", chip(st[0], st[1]))
        ]);
        tr.addEventListener("click", function () { abrirRaiox(it.id); });
        tbody.appendChild(tr);
      });
      var t = el("table", { class: "ry-tabela ry-tabela-cel" });
      t.innerHTML = "<thead><tr><th>Empresa</th><th>CNPJ</th><th>Dívida total</th><th>Veredito</th><th>Data</th><th>Status</th></tr></thead>";
      t.appendChild(tbody);
      box.appendChild(el("div", { class: "ry-rolar" }, [t]));
      if (itens.some(function (i) { return i.status === "rodando"; })) agendarTimer(carregarLista, 5000);
    }).catch(function (e) {
      if (estado.listaRx !== box) return;
      box.innerHTML = "";
      box.appendChild(alertaEl("erro", "Não consegui carregar a lista: " + msgErro(e)));
    });
  }

  /* gaveta do Raio-X: polling de 3 s enquanto estiver rodando */
  function abrirRaiox(id) {
    if (estado.gaveta) { var velha = estado.gaveta; estado.gaveta = null; velha.fechar(); }
    var g = R.gaveta({ titulo: "Raio-X", sub: "Consultando as fontes...", largura: 1040 });
    estado.gaveta = g;
    g.aoFechar = function () {
      if (estado.gaveta === g) estado.gaveta = null;
      if (estado.aberta && estado.aba === "raiox") carregarLista();
    };
    var atualizar = el("button", { type: "button", class: "ry-icobtn", title: "Atualizar", "aria-label": "Atualizar", html: ico("atualizar", 17), on: { click: carregar } });
    g.topo.insertBefore(atualizar, g.topo.firstChild);

    function cabecalho(d) {
      var h = g.raiz.querySelector("h2"), p = g.raiz.querySelector(".ry-gaveta-tit p");
      var nome = (d.cadastro && d.cadastro.razao_social) || mascaraCnpj(d.cnpj);
      if (h) h.textContent = nome;
      if (p) p.textContent = mascaraCnpj(d.cnpj) + "  ·  consultado em " + R.dataBR(d.criado_em);
    }
    function carregar() {
      R.api(API + "/raiox/" + encodeURIComponent(id)).then(function (d) {
        if (estado.gaveta !== g) return;
        cabecalho(d);
        g.corpo.innerHTML = "";
        if (d.status === "rodando") {
          g.corpo.appendChild(el("div", { class: "ry-card" }, [
            el("div", { class: "ry-carregando", text: "Consultando PGFN, certidões, execuções e cadastro. Isso leva alguns segundos." }),
            el("div", { class: "ry-progresso", role: "progressbar", "aria-label": "Consulta em andamento" }, [el("i")])
          ]));
          agendarTimer(carregar, 3000);
          return;
        }
        if (d.status === "erro") {
          var motivo = d.erro || ((d.avisos && d.avisos.length) ? d.avisos.map(txtItem).join(" ") : "");
          g.corpo.appendChild(alertaEl("erro", "A consulta não foi concluída." + (motivo ? " " + motivo : " Tente forçar a atualização.")));
          return;
        }
        renderRaioxCompleto(g.corpo, d);
      }).catch(function (e) {
        if (estado.gaveta !== g) return;
        g.corpo.innerHTML = "";
        g.corpo.appendChild(alertaEl("erro", "Não consegui carregar o Raio-X: " + msgErro(e)));
      });
    }
    carregar();
  }

  function renderRaioxCompleto(corpo, d) {
    if (estado.status && estado.status.simulado) corpo.appendChild(faixaSimulado());
    var an = d.analise || {};
    var pg = d.pgfn || {};
    var vd = veredito(an.veredito);
    var topo = el("section", { class: "trib-veredito", style: "--tom:var(--esc-" + vd[2] + ")" });
    var textoTopo = el("div", { style: "flex:1 1 360px;min-width:0" }, [
      el("span", { class: "ry-rot", text: "Veredito" }),
      an.modo === "regras" ? el("div", { style: "margin:0 0 6px" }, [chip("análise por regras, sem IA", "k-cinza")]) : null,
      el("div", { class: "trib-tit", text: vd[0] }),
      el("p", { text: an.resumo || "Sem resumo da análise." })
    ]);
    if (an.pontos && an.pontos.length) textoTopo.appendChild(lista(an.pontos));
    topo.appendChild(textoTopo);
    topo.appendChild(el("div", { style: "text-align:right" }, [
      el("div", { class: "trib-kpi", text: pg.lista_devedores === "sem_divida_exigivel" ? "Nada exigível" : brl(pg.total) }),
      el("div", { class: "trib-kpi-rot", text: pg.lista_devedores === "sem_divida_exigivel"
        ? "na Lista de Devedores (negociada ou parcelada não aparece)" : "dívida na PGFN" })
    ]));
    corpo.appendChild(topo);

    var grid = el("div", { class: "trib-grid", style: "margin-top:12px" });
    corpo.appendChild(grid);

    /* Divida PGFN */
    var c1 = cartao("Dívida PGFN", "balanca");
    if (pg.separado === false) {
      c1.appendChild(el("p", { class: "trib-nota", style: "margin:10px 0 12px", text: "Ajuizado x não ajuizado: não informado pela fonte." }));
    } else {
      c1.appendChild(el("div", { class: "trib-duplas" }, [
        el("div", { class: "trib-dupla" }, [el("div", { class: "trib-kpi-rot", text: "Ajuizado" }), el("b", { class: "ry-num", text: brl(pg.ajuizado) })]),
        el("div", { class: "trib-dupla" }, [el("div", { class: "trib-kpi-rot", text: "Não ajuizado" }), el("b", { class: "ry-num", text: brl(pg.nao_ajuizado) })])
      ]));
    }
    var nat = pg.por_natureza;
    var natPares = [];
    if (Array.isArray(nat)) nat.forEach(function (x) { natPares.push([x.natureza || x.nome || "–", brl(x.valor)]); });
    else if (nat && typeof nat === "object") Object.keys(nat).forEach(function (k) { natPares.push([k, typeof nat[k] === "number" ? brl(nat[k]) : nat[k]]); });
    if (natPares.length) { c1.appendChild(el("p", { class: "ry-rot", text: "Por natureza" })); c1.appendChild(dl(natPares)); }
    var ins = pg.inscricoes || [];
    if (ins.length) {
      var tb = el("tbody");
      ins.forEach(function (x) {
        tb.appendChild(el("tr", {}, [
          td("Inscrição", el("span", { class: "ry-num", text: x.numero || "–" })), td("Natureza", x.natureza || "–"),
          td("Situação", x.situacao || "–"), td("Valor", el("span", { class: "ry-num", text: brl(x.valor) })),
          td("Ajuizada", x.ajuizada == null ? "–" : (x.ajuizada ? "Sim" : "Não")),
          td("Inscrita em", el("span", { class: "ry-num", text: R.dataBR(x.data_inscricao) || "–" })),
          td("Devedor", x.devedor_tipo || "–")
        ]));
      });
      var t = el("table", { class: "ry-tabela ry-tabela-cel", style: "margin-top:10px" });
      t.innerHTML = "<thead><tr><th>Inscrição</th><th>Natureza</th><th>Situação</th><th>Valor</th><th>Ajuizada</th><th>Inscrita em</th><th>Devedor</th></tr></thead>";
      t.appendChild(tb);
      c1.appendChild(el("div", { class: "ry-rolar" }, [t]));
    } else c1.appendChild(el("p", { class: "trib-nota", text: "Nenhuma inscrição na PGFN." }));
    grid.appendChild(c1);

    /* Certidoes */
    var c2 = cartao("Certidões", "check");
    var certs = d.certidoes || {};
    [["cnd_federal", "CND federal"], ["fgts", "FGTS"]].forEach(function (par) {
      var c = certs[par[0]] || {};
      var sem = semaforoCert(c.status);
      var linha = el("div", { class: "trib-cert" }, [
        el("b", { text: par[1] }), chip(sem[0], sem[1]),
        el("small", { text: c.status || c.validade ? validadeTxt(c.validade) : "Sem consulta" })
      ]);
      if (c.url && /^https?:\/\//.test(c.url)) linha.appendChild(el("a", { class: "ry-btn ry-peq", href: c.url, target: "_blank", rel: "noopener noreferrer", html: ico("anexo", 14) + "<span>Abrir certidão</span>" }));
      c2.appendChild(linha);
    });
    grid.appendChild(c2);

    /* Execucoes */
    var c3 = cartao("Execuções fiscais", "doc");
    var exs = d.execucoes || [];
    if (!exs.length) c3.appendChild(el("p", { class: "trib-nota", text: "Nenhuma execução fiscal encontrada nas consultas." }));
    else {
      var tb3 = el("tbody");
      exs.forEach(function (x) {
        tb3.appendChild(el("tr", {}, [td("Processo", el("span", { class: "ry-num", text: x.processo || "–" })), td("Tribunal", x.tribunal || "–"),
          td("Data", el("span", { class: "ry-num", text: R.dataBR(x.data) || "–" })), td("Resumo", x.resumo || "–")]));
      });
      var t3 = el("table", { class: "ry-tabela ry-tabela-cel" });
      t3.innerHTML = "<thead><tr><th>Processo</th><th>Tribunal</th><th>Data</th><th>Resumo</th></tr></thead>";
      t3.appendChild(tb3);
      c3.appendChild(el("div", { class: "ry-rolar" }, [t3]));
    }
    grid.appendChild(c3);

    /* Cadastro */
    var cad = d.cadastro || {};
    var socios = (cad.socios || []).length ? lista(cad.socios) : null;
    var c4 = cartao("Cadastro", "doc");
    c4.appendChild(dl([
      ["Situação", cad.situacao], ["Porte", cad.porte], ["Simples Nacional", simNao(cad.simples)], ["MEI", simNao(cad.mei)],
      ["CNAE", cad.cnae], ["Município / UF", [cad.municipio, cad.uf].filter(Boolean).join(" / ")],
      ["Sócios", socios || "–"]
    ]));
    grid.appendChild(c4);

    /* Proximos passos */
    var c5 = cartao("Próximos passos", "caneta");
    var passos = an.proximos_passos || [];
    if (!passos.length) c5.appendChild(el("p", { class: "trib-nota", text: "Sem próximos passos sugeridos." }));
    else {
      var ol = el("ol", { class: "trib-lista" });
      passos.forEach(function (p) { ol.appendChild(el("li", { text: txtItem(p) })); });
      c5.appendChild(ol);
    }
    grid.appendChild(c5);

    /* Avisos e custo */
    var c6 = cartao("Avisos e custo da consulta", "relogio");
    (d.avisos || []).forEach(function (a) { c6.appendChild(alertaEl("", txtItem(a))); });
    var custos = d.custos || [];
    if (custos.length) {
      var soma = 0;
      var tb6 = el("tbody");
      custos.forEach(function (x) {
        soma += Number(x.valor) || 0;
        tb6.appendChild(el("tr", {}, [td("Fonte", x.fonte || "–"), td("Valor", el("span", { class: "ry-num", text: brl(x.valor) }))]));
      });
      tb6.appendChild(el("tr", {}, [td("Total", el("b", { text: "Total" })), td("Valor", el("b", { class: "ry-num", text: brl(soma) }))]));
      var t6 = el("table", { class: "ry-tabela ry-tabela-cel", style: "margin-top:8px" });
      t6.innerHTML = "<thead><tr><th>Fonte</th><th>Valor</th></tr></thead>";
      t6.appendChild(tb6);
      c6.appendChild(el("div", { class: "ry-rolar" }, [t6]));
    } else c6.appendChild(el("p", { class: "trib-nota", text: "Sem custo registrado nesta consulta." }));
    grid.appendChild(c6);

    corpo.appendChild(el("p", { class: "trib-nota", style: "margin-top:14px", text: "A análise é apoio para a decisão do advogado: confira os dados nas fontes antes de agir." }));
  }

  /* ------------------------------------------------------------ aba 2: Clientes com procuracao */
  function abaClientes(c) {
    var inp = el("input", { class: "ry-inp", id: "trib-cli-cnpj", type: "text", inputmode: "numeric", autocomplete: "off",
      placeholder: "00.000.000/0000-00", maxlength: "18", "aria-describedby": "trib-cli-ajuda trib-cli-erro" });
    inp.value = mascaraCnpj(estado.cnpjCli);
    inp.addEventListener("input", function () { inp.value = mascaraCnpj(inp.value); inp.setAttribute("aria-invalid", "false"); erro.textContent = ""; });
    var erro = el("small", { id: "trib-cli-erro", class: "trib-erro", role: "alert" });
    var saida = el("div", { style: "margin-top:12px", "aria-live": "polite" });
    var bColetar = R.botao("Coletar no e-CAC", "nuvem", "ry-pri", function () { coletar(); });
    var bVer = R.botao("Ver último resultado", "lupa", "ry-peq", function () { ver(); });

    function validar() {
      var v = inp.value.replace(/\D/g, "");
      estado.cnpjCli = inp.value;
      if (!cnpjValido(v)) {
        inp.setAttribute("aria-invalid", "true");
        erro.textContent = v.length === 14 ? "CNPJ inválido: confira os números." : "Informe os 14 números do CNPJ.";
        inp.focus();
        return null;
      }
      return v;
    }
    function ver() {
      var v = validar(); if (!v) return;
      saida.innerHTML = "";
      saida.appendChild(el("div", { class: "ry-carregando", text: "Buscando o último resultado..." }));
      lerSemErro(API + "/clientes/" + v).then(function (r) {
        saida.innerHTML = "";
        if (!r.ok) saida.appendChild(vazio("pasta", "Ainda não coletado: este CNPJ não teve coleta no e-CAC. Use Coletar no e-CAC."));
        else renderCliente(saida, r.corpo);
      }).catch(function (e) {
        saida.innerHTML = "";
        saida.appendChild(alertaEl("erro", msgErro(e)));
      });
    }
    function coletar() {
      var v = validar(); if (!v) return;
      bColetar.disabled = true; bVer.disabled = true;
      saida.innerHTML = "";
      var anterior = null;
      var prog = el("div", { class: "trib-prog" }, [el("div", { class: "ry-carregando", text: "Coletando no e-CAC. Pode levar alguns minutos." }), el("div", { class: "ry-progresso" }, [el("i")])]);
      saida.appendChild(prog);
      lerSemErro(API + "/clientes/" + v).then(function (r) { anterior = r.ok ? (r.corpo.coletado_em || "") : ""; }, function () { anterior = ""; })
        .then(function () { return R.api(API + "/clientes/" + v + "/coletar", { method: "POST" }); })
        .then(function () {
          var tent = 0;
          (function esperar() {
            if (estado.corpo !== c) return;
            tent++;
            lerSemErro(API + "/clientes/" + v).then(function (r) {
              if (estado.corpo !== c) return;
              var d = r.ok ? r.corpo : null;
              if (d && d.coletado_em && d.coletado_em !== anterior) {
                saida.innerHTML = "";
                renderCliente(saida, d);
                R.aviso("Coleta concluída.");
                bColetar.disabled = false; bVer.disabled = false;
              } else if (tent < 40) agendarTimer(esperar, 3000);
              else {
                saida.innerHTML = "";
                saida.appendChild(alertaEl("", "A coleta ainda está rodando no servidor. Clique em Ver último resultado em alguns minutos."));
                bColetar.disabled = false; bVer.disabled = false;
              }
            }).catch(function () {
              if (tent < 40) agendarTimer(esperar, 3000);
              else { bColetar.disabled = false; bVer.disabled = false; }
            });
          })();
        })
        .catch(function (e) {
          bColetar.disabled = false; bVer.disabled = false;
          saida.innerHTML = "";
          saida.appendChild(alertaEl("erro", msgErro(e)));
        });
    }
    inp.addEventListener("keydown", function (ev) { if (ev.key === "Enter") { ev.preventDefault(); coletar(); } });

    c.appendChild(el("div", { class: "ry-card" }, [
      el("h3", { text: "Clientes com procuração no e-CAC" }),
      el("p", { class: "trib-nota", text: "Para ler a situação fiscal, os parcelamentos e a caixa postal, a empresa precisa ter dado ao escritório procuração eletrônica no e-CAC, aceita ao CNPJ do escritório. Sem ela, a coleta não traz esses dados." }),
      el("div", { class: "trib-form", style: "margin-top:12px" }, [
        el("div", { class: "trib-linha-form" }, [
          R.campo("CNPJ do cliente", inp, null),
          bColetar, bVer
        ]),
        erro,
        el("p", { id: "trib-cli-ajuda", class: "trib-nota", text: "A coleta pode demorar alguns minutos e usa o certificado A1 do escritório." })
      ])
    ]));
    c.appendChild(saida);
  }

  function renderCliente(box, d) {
    var proc = d.procuracao || {};
    var ok = !!proc.ok;
    var pSit = el("div", { class: "ry-card" }, [
      el("h3", { text: "Situação no e-CAC" }),
      ok ? null : alertaEl("erro", "Sem procuração ativa para o escritório. " + (proc.detalhe || "O e-CAC não libera os dados desta empresa sem ela.")),
      dl([
        ["Procuração", chip(ok ? "Ativa" : "Não encontrada", ok ? "k-verde" : "k-vermelho")],
        ["Última coleta", R.dataBR(d.coletado_em) || "–"],
        ["Situação fiscal", d.situacao_fiscal_pdf ? el("button", { type: "button", class: "ry-btn ry-peq", html: ico("doc", 14) + "<span>Abrir situação fiscal (PDF)</span>",
          on: { click: function (ev) {
            /* a janela abre ja no clique (evita bloqueio de pop-up); o PDF entra quando chega com o token */
            var aba = window.open("", "_blank");
            abrirPdfProtegido(d.situacao_fiscal_pdf, aba).catch(function (e) {
              if (aba) aba.close();
              R.aviso(msgErro(e), "erro");
            });
          } } }) : "Não disponível"]
      ])
    ]);
    var parc = d.parcelamentos || [];
    var pParc = cartao("Parcelamentos", "calendario");
    pParc.appendChild(parc.length ? lista(parc) : el("p", { class: "trib-nota", text: "Nenhum parcelamento encontrado." }));
    var cx = d.caixa_postal || [];
    var pCx = cartao("Caixa postal", "chat");
    if (!cx.length) pCx.appendChild(el("p", { class: "trib-nota", text: "Caixa postal sem mensagens." }));
    else {
      var tb = el("tbody");
      cx.forEach(function (m) {
        tb.appendChild(el("tr", {}, [
          td("Data", el("span", { class: "ry-num", text: R.dataBR(m.data) || "–" })),
          td("Assunto", m.assunto || "–"),
          td("Situação", chip(m.lida ? "Lida" : "Não lida", m.lida ? "k-cinza" : "k-ambar"))
        ]));
      });
      var t = el("table", { class: "ry-tabela ry-tabela-cel" });
      t.innerHTML = "<thead><tr><th>Data</th><th>Assunto</th><th>Situação</th></tr></thead>";
      t.appendChild(tb);
      pCx.appendChild(el("div", { class: "ry-rolar" }, [t]));
    }
    var wrap = el("div", { class: "trib-grid" }, [pSit, pParc]);
    box.appendChild(wrap);
    var extra = el("div", { class: "trib-grid", style: "margin-top:12px" }, [pCx]);
    (d.avisos || []).forEach(function (a) { extra.appendChild(el("div", { class: "trib-larg" }, [alertaEl("", txtItem(a))])); });
    box.appendChild(extra);
  }

  /* ------------------------------------------------------------ aba 3: CAPAG */
  function abaCapag(c) {
    var campos = {};
    var linhasCred = el("div", { class: "trib-linhas-cred" });
    var salvo = {};
    try { salvo = JSON.parse(localStorage.getItem("esc_trib_capag_rascunho") || "{}") || {}; } catch (e) { salvo = {}; }
    var saida = el("div", { "aria-live": "polite" });
    saida.appendChild(el("div", { class: "ry-card" }, [el("p", { class: "trib-nota", text: "Preencha ao lado e avalie. O veredito, as travas e os alertas aparecem aqui." })]));

    function txt(nome, rot, ajuda, o) {
      o = o || {};
      var i = el("input", { class: "ry-inp", id: "trib-cap-" + nome, type: o.data ? "date" : "text", autocomplete: "off",
        placeholder: o.ph || "", inputmode: o.num ? "decimal" : null });
      i.value = o.data ? (salvo[nome] || "") : (o.num ? fmtNum(salvo[nome]) : (salvo[nome] || ""));
      campos[nome] = i;
      return R.campo(rot, i, ajuda || null, !!o.cheio);
    }
    function sel(nome, rot, opcoes, ajuda) {
      var s = el("select", { class: "ry-inp", id: "trib-cap-" + nome });
      opcoes.forEach(function (op) { s.appendChild(el("option", { value: op[0], text: op[1] })); });
      s.value = salvo[nome] != null ? salvo[nome] : (opcoes[0] ? opcoes[0][0] : "");
      campos[nome] = s;
      return R.campo(rot, s, ajuda || null);
    }
    function marca(nome, texto) {
      var i = el("input", { type: "checkbox", id: "trib-cap-" + nome });
      i.checked = !!salvo[nome];
      campos[nome] = i;
      return el("label", { class: "trib-check" }, [i, el("span", { text: texto })]);
    }
    function grade(filhos) { return el("div", { class: "ry-grade" }, filhos); }

    var blocoAnterior = el("div", { class: "ry-grade", style: "display:none" }, [
      txt("fato_superveniente", "Fato superveniente", "o que mudou depois do julgamento", { cheio: true, ph: "Ex.: nova escrituração, alteração de faixa" }),
      marca("mudanca_substancial_presumida", "A CAPAG presumida mudou de forma substancial")
    ]);
    var marcaJulgado = marca("pedido_anterior_julgado", "Já houve pedido de revisão julgado");
    campos.pedido_anterior_julgado.addEventListener("change", function () { blocoAnterior.style.display = campos.pedido_anterior_julgado.checked ? "" : "none"; });
    blocoAnterior.style.display = campos.pedido_anterior_julgado.checked ? "" : "none";

    var docsBox = el("div", { class: "trib-docs" });
    DOCS.forEach(function (d) {
      var i = el("input", { type: "checkbox", id: "trib-cap-doc_" + d[0] });
      i.checked = !!(salvo.documentos || {})[d[0]];
      campos["doc_" + d[0]] = i;
      docsBox.appendChild(el("label", { class: "trib-check", title: d[2] }, [i, el("span", { text: d[1] })]));
    });

    function linhaCred(cr) {
      cr = cr || {};
      var row = el("div", { class: "trib-cred", "data-cred": "1" });
      /* cada campo do credito: input com data-c = nome do campo (lido em lerCaso) */
      var campo = function (k, rot, tipo, ph) {
        var i = el("input", { class: "ry-inp", type: tipo || "text", placeholder: ph || "", "data-c": k, "aria-label": rot });
        i.value = cr[k] || "";
        return el("label", { class: "ry-campo" }, [el("span", { class: "ry-rot", text: rot }), i]);
      };
      row.appendChild(campo("inscricao", "Inscrição", "text", "80 6 09 000001-01"));
      row.appendChild(campo("data_inscricao", "Inscrita em", "date"));
      row.appendChild(campo("suspensa_judicial_desde", "Suspensa por juiz desde", "date"));
      row.appendChild(campo("execucao_arquivada_art40_desde", "Arquivada (art. 40) desde", "date"));
      var rm = el("button", { type: "button", class: "ry-icobtn", title: "Tirar esta inscrição", "aria-label": "Tirar esta inscrição", html: ico("x", 16),
        on: { click: function () { row.remove(); } } });
      row.appendChild(rm);
      var g = el("label", { class: "trib-check", style: "grid-column:1/-2" }, [el("input", { type: "checkbox", "data-c": "garantia_ou_suspensao" }), el("span", { text: "Tem garantia ou exigibilidade suspensa" })]);
      g.querySelector("input").checked = !!cr.garantia_ou_suspensao;
      row.appendChild(g);
      return row;
    }
    (salvo.creditos && salvo.creditos.length ? salvo.creditos : []).forEach(function (cr) { linhasCred.appendChild(linhaCred(cr)); });
    var bAddCred = R.botao("Adicionar inscrição", "mais", "ry-peq", function () { linhasCred.appendChild(linhaCred({})); });

    function lerCaso() {
      var v = function (n) { return campos[n] ? String(campos[n].value || "").trim() : ""; };
      var ck = function (n) { return !!(campos[n] && campos[n].checked); };
      var caso = {
        empresa: v("empresa"), cnpj: v("cnpj"), faixa_atual: v("faixa_atual"),
        capag_presumida_valor: num(v("capag_presumida_valor")), data_ciencia_capag: v("data_ciencia_capag"),
        passivo_total: num(v("passivo_total")),
        fluxo_caixa_livre_anual: ["fc0", "fc1", "fc2"].map(function (n) { return num(v(n)); }).filter(function (x) { return x !== null; }),
        capacidade_estimada_5anos: num(v("capacidade_estimada_5anos")),
        pedido_anterior_julgado: ck("pedido_anterior_julgado"), fato_superveniente: v("fato_superveniente"),
        mudanca_substancial_presumida: ck("mudanca_substancial_presumida"), dfc_metodo: v("dfc_metodo"),
        situacao_cadastral: v("situacao_cadastral") || "ATIVA", recuperacao_judicial: ck("recuperacao_judicial"), falencia: ck("falencia"),
        documentos: {}, creditos: []
      };
      DOCS.forEach(function (d) { caso.documentos[d[0]] = ck("doc_" + d[0]); });
      linhasCred.querySelectorAll("[data-cred]").forEach(function (row) {
        var cr = {};
        row.querySelectorAll("[data-c]").forEach(function (i) { cr[i.getAttribute("data-c")] = i.type === "checkbox" ? i.checked : String(i.value || "").trim(); });
        if (cr.inscricao || cr.data_inscricao || cr.suspensa_judicial_desde || cr.execucao_arquivada_art40_desde) caso.creditos.push(cr);
      });
      return caso;
    }
    function guardarRascunho() {
      try { localStorage.setItem("esc_trib_capag_rascunho", JSON.stringify(lerCaso())); } catch (e) {}
    }

    var bAvaliar = R.botao("Avaliar CAPAG", "check", "ry-pri", function () { avaliar(); });
    var bLimpar = R.botao("Limpar", "x", "ry-peq", function () {
      try { localStorage.removeItem("esc_trib_capag_rascunho"); } catch (e) {}
      estado.aba = "capag"; renderAba();
    });
    var erroGeral = el("div", { hidden: true });

    var form = el("form", { class: "trib-form", autocomplete: "off", novalidate: true });
    form.addEventListener("submit", function (ev) { ev.preventDefault(); avaliar(); });
    form.addEventListener("input", guardarRascunho);
    form.addEventListener("change", guardarRascunho);
    form.appendChild(el("fieldset", { class: "trib-fs" }, [
      el("legend", { text: "Empresa e classificação" }),
      grade([txt("empresa", "Empresa", "razão social"), txt("cnpj", "CNPJ", null, { ph: "00.000.000/0001-00" }),
        sel("faixa_atual", "Faixa atual no Regularize", [["", "não sei"], ["A", "A"], ["B", "B"], ["C", "C"], ["D", "D"]]),
        txt("data_ciencia_capag", "Ciência da CAPAG", "prazo de 30 dias (art. 29)", { data: true }),
        txt("capag_presumida_valor", "CAPAG presumida (R$)", null, { num: true, ph: "1.800.000" }),
        txt("passivo_total", "Passivo total (R$)", "PGFN + Receita + FGTS", { num: true, ph: "2.400.000" })])
    ]));
    form.appendChild(el("fieldset", { class: "trib-fs" }, [
      el("legend", { text: "Capacidade estimada" }),
      grade([txt("fc0", "Fluxo de caixa livre, exercício 1 (R$)", null, { num: true }), txt("fc1", "Exercício 2 (R$)", null, { num: true }),
        txt("fc2", "Exercício corrente (R$)", null, { num: true }),
        txt("capacidade_estimada_5anos", "Ou capacidade em 5 anos, do laudo (R$)", "se preencher, este valor vale", { num: true }),
        sel("dfc_metodo", "DFC feito pelo método", [["", "ainda não feito"], ["direto", "direto"], ["indireto", "indireto"]])])
    ]));
    form.appendChild(el("fieldset", { class: "trib-fs" }, [
      el("legend", { text: "Pedido anterior (art. 34-B)" }),
      marcaJulgado, blocoAnterior
    ]));
    form.appendChild(el("fieldset", { class: "trib-fs" }, [
      el("legend", { text: "Situação da empresa (art. 25)" }),
      grade([sel("situacao_cadastral", "Situação cadastral", [["ATIVA", "ATIVA"], ["INAPTA", "INAPTA"], ["SUSPENSA", "SUSPENSA"], ["BAIXADA", "BAIXADA"]]),
        el("div", { class: "ry-campo", style: "justify-content:flex-end;gap:8px" }, [marca("recuperacao_judicial", "Recuperação judicial"), marca("falencia", "Falência")])])
    ]));
    form.appendChild(el("fieldset", { class: "trib-fs" }, [
      el("legend", { text: "Documentos do art. 30 que a empresa já tem" }), docsBox
    ]));
    form.appendChild(el("fieldset", { class: "trib-fs" }, [
      el("legend", { text: "Créditos inscritos" }),
      linhasCred,
      el("div", { class: "trib-acoes" }, [bAddCred])
    ]));
    form.appendChild(el("div", { class: "trib-acoes" }, [bLimpar, bAvaliar]));

    c.appendChild(el("p", { class: "trib-nota", style: "margin:0 0 14px", html: ico("alerta", 15) + "<span></span>" }));
    c.querySelector(".trib-nota span").textContent = "A faixa A/B/C/D vem do Regularize; o sistema não calcula.";
    c.appendChild(el("div", { class: "trib-duas" }, [
      el("div", { class: "ry-card" }, [form, erroGeral]),
      el("div", { class: "trib-sticky" }, [saida])
    ]));

    function avaliar() {
      erroGeral.hidden = true;
      var caso = lerCaso();
      guardarRascunho();
      bAvaliar.disabled = true;
      saida.innerHTML = "";
      saida.appendChild(el("div", { class: "ry-card" }, [el("div", { class: "ry-carregando", text: "Avaliando o caso..." })]));
      R.api(API + "/capag/avaliar", { method: "POST", body: caso }).then(function (r) {
        bAvaliar.disabled = false;
        saida.innerHTML = "";
        saida.appendChild(resultadoCapag(r || {}, caso));
      }).catch(function (e) {
        bAvaliar.disabled = false;
        saida.innerHTML = "";
        erroGeral.hidden = false;
        erroGeral.innerHTML = "";
        erroGeral.appendChild(alertaEl("erro", msgErro(e)));
        saida.appendChild(alertaEl("erro", "Não consegui avaliar: " + msgErro(e)));
      });
    }
  }

  function itemCapag(x) {
    var li = el("li");
    if (x && typeof x === "object" && Array.isArray(x.sub)) {
      li.appendChild(document.createTextNode(String(x.t || x.nome || "")));
      var ul = el("ul");
      x.sub.forEach(function (s) { ul.appendChild(el("li", { text: txtItem(s) })); });
      li.appendChild(ul);
    } else li.textContent = txtItem(x);
    return li;
  }
  function resultadoCapag(r, caso) {
    var v = String(r.veredito || "Sem veredito");
    var tom = /N.O PEDIR/i.test(v) ? "vermelho" : /FALTA/i.test(v) ? "ambar" : /RECOMEND/i.test(v) ? "verde" : "ambar";
    var wrap = el("div", { style: "display:grid;gap:12px" });
    wrap.appendChild(el("section", { class: "trib-veredito", style: "--tom:var(--esc-" + tom + ")" }, [
      el("div", { style: "min-width:0;flex:1 1 220px" }, [
        el("span", { class: "ry-rot", text: "Veredito" + (caso.empresa ? "  ·  " + caso.empresa : "") }),
        el("div", { class: "trib-tit", text: v })
      ])
    ]));
    var blocos = [
      ["Travas", r.travas, "vermelho"],
      ["A favor da revisão", r.a_favor || r.aFavor, "verde"],
      ["Alertas", r.alertas, "ambar"],
      ["Números e prazos", r.out || r.numeros, "cinza"],
      ["Documentos faltantes (art. 30)", r.documentos_faltantes, "ambar"]
    ];
    blocos.forEach(function (b) {
      if (!Array.isArray(b[1]) || !b[1].length) return;
      var card = el("div", { class: "ry-card" });
      card.appendChild(el("h3", { text: b[0] + "  (" + b[1].length + ")" }));
      var ul = el("ul", { class: "trib-lista" });
      b[1].forEach(function (x) { ul.appendChild(itemCapag(x)); });
      card.appendChild(ul);
      wrap.appendChild(card);
    });
    wrap.appendChild(el("p", { class: "trib-nota", text: "A faixa A/B/C/D vem do Regularize; o sistema não calcula. Edital, desconto e prazo: conferir no Regularize no dia. O juízo final é do advogado responsável." }));
    return wrap;
  }

  /* ------------------------------------------------------------ aba 4: Integracoes */
  function abaIntegracoes(c) {
    var box = el("div", { "aria-live": "polite" });
    var bAtual = R.botao("Atualizar", "atualizar", "ry-peq", carregar);
    c.appendChild(el("div", { class: "ry-linha", style: "justify-content:space-between;margin-bottom:12px" }, [
      el("p", { class: "trib-nota", text: "Como estão as ligações deste módulo. As configurações ficam no arquivo .env do servidor." }), bAtual
    ]));
    c.appendChild(box);
    carregar();
    function carregar() {
      box.innerHTML = "";
      box.appendChild(el("div", { class: "ry-carregando", text: "Lendo o estado das integrações..." }));
      R.api(API + "/status").then(function (s) {
        if (estado.corpo !== c) return;
        box.innerHTML = "";
        box.appendChild(desenharIntegracoes(s || {}));
      }).catch(function (e) {
        if (estado.corpo !== c) return;
        box.innerHTML = "";
        box.appendChild(alertaEl("erro", "Não consegui ler o estado: " + msgErro(e)));
      });
    }
  }
  function selo(ligado, txtOn, txtOff) {
    return chip(ligado ? (txtOn || "Ligado") : (txtOff || "Desligado"), ligado ? "k-verde" : "k-cinza");
  }
  function desenharIntegracoes(s) {
    var grid = el("div", { class: "trib-grid" });
    grid.appendChild(el("section", { class: "ry-card" }, [
      el("h3", { text: "Infosimples" }),
      el("p", { class: "trib-nota", text: "Consultas de dados públicos usadas no Raio-X." }),
      el("div", { style: "margin-top:10px" }, [selo(!!s.infosimples)])
    ]));
    grid.appendChild(el("section", { class: "ry-card" }, [
      el("h3", { text: "Integra Contador (SERPRO)" }),
      el("p", { class: "trib-nota", text: "Coleta no e-CAC dos clientes com procuração." }),
      el("div", { style: "margin-top:10px" }, [selo(!!s.integra_contador)])
    ]));
    var cert = s.certificado;
    var certBox = el("div", { style: "margin-top:10px" });
    if (cert && cert.valido_ate) {
      var dias = R.diasAte(cert.valido_ate);
      var cor = dias == null ? "k-cinza" : dias < 0 ? "k-vermelho" : dias <= 30 ? "k-ambar" : "k-verde";
      var txtV = dias == null ? "" : dias < 0 ? "vencido" : dias === 0 ? "vence hoje" : "faltam " + dias + (dias === 1 ? " dia" : " dias");
      certBox.appendChild(dl([["Titular", cert.titular || "–"], ["Válido até", R.dataBR(cert.valido_ate)]]));
      certBox.appendChild(el("div", { style: "margin-top:8px" }, [chip(txtV || "ok", cor)]));
    } else certBox.appendChild(chip("Não configurado", "k-cinza"));
    grid.appendChild(el("section", { class: "ry-card" }, [el("h3", { text: "Certificado A1" }), certBox]));

    var gasto = Number(s.gasto_mes) || 0, teto = Number(s.teto_mes) || 0;
    var pct = teto > 0 ? Math.min(100, Math.round(gasto / teto * 100)) : 0;
    var corG = !teto ? "var(--esc-cinza)" : pct >= 100 ? "var(--esc-vermelho)" : pct >= 80 ? "var(--esc-ambar)" : "var(--esc-verde)";
    var barra = el("div", { class: "trib-barra", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": "100",
      "aria-valuenow": String(pct), "aria-label": "Gasto do mês em relação ao teto", style: "--tom:" + corG });
    barra.appendChild(el("i", { style: "width:" + pct + "%" }));
    grid.appendChild(el("section", { class: "ry-card" }, [
      el("h3", { text: "Gasto do mês" }),
      el("p", { class: "trib-kpi", style: "font-size:22px", text: brl(gasto) }),
      el("div", { class: "trib-kpi-rot", text: teto ? "de " + brl(teto) + " de teto (" + pct + "%)" : "Sem teto definido" }),
      barra
    ]));

    grid.appendChild(el("section", { class: "ry-card" }, [
      el("h3", { text: "Modo de operação" }),
      el("div", { style: "margin-top:6px" }, [chip(s.simulado ? "Simulado" : "Real", s.simulado ? "k-ambar" : "k-verde")]),
      el("p", { class: "trib-nota", style: "margin-top:10px", text: s.simulado ? "As respostas são de exemplo: nenhuma consulta real é feita." : "As consultas usam as fontes reais." })
    ]));
    return grid;
  }

  /* ------------------------------------------------------------ partida */
  injetarCss();
  R.vigiar(function () {
    try { montarMenu(); sincronizar(); } catch (e) { if (window.console) console.warn("[tributario]", e); }
  });
  window.ESCTributario = { abrir: function () { if (location.pathname !== ROTA) history.pushState({}, "", ROTA); } };
})();
