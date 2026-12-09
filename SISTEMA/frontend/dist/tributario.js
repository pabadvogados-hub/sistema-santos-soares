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
  /* ?cnpj= lido na carga do script: o bundle pode reescrever a URL antes da tela abrir */
  var cnpjInicial = (function () { try { return String(new URLSearchParams(location.search).get("cnpj") || "").replace(/\D/g, "").slice(0, 14); } catch (e) { return ""; } })();

  var CSS = ".trib-tela{flex:1 1 auto;min-height:0;overflow:auto;box-sizing:border-box;width:100%;max-width:1180px;padding:26px 30px 48px;color:var(--text)}\n.trib-tela .ry-num,.trib-mono{font-family:\"JetBrains Mono\",ui-monospace,SFMono-Regular,Consolas,\"Liberation Mono\",monospace;font-variant-numeric:tabular-nums}\n.trib-cab{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:16px 24px}\n.trib-cab-txt{min-width:0;max-width:640px}\n.trib-cab h1{font-family:Merriweather,Georgia,serif;font-size:24px;line-height:1.2;margin:0;color:var(--text);letter-spacing:.005em}\n.trib-cab p{margin:6px 0 0;font-size:13.5px;line-height:1.5;color:var(--muted);max-width:72ch}\n.trib-kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;flex:1 1 560px;max-width:760px}\n.trib-kpi-card{position:relative;display:grid;gap:4px;align-content:start;padding:12px 14px 12px 16px;border-radius:14px;border:1px solid var(--border);background:var(--surface-solid,var(--surface));min-width:0;overflow:hidden}\n.trib-kpi-card::before{content:\"\";position:absolute;left:0;top:10px;bottom:10px;width:2px;border-radius:2px;background:var(--gold)}\n.trib-kpi-card .ry-rot{margin:0;font-size:10.5px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--esc-rotulo,var(--muted))}\n.trib-kpi-v{font-family:\"JetBrains Mono\",ui-monospace,Consolas,monospace;font-size:22px;font-weight:700;line-height:1.15;color:var(--text);font-variant-numeric:tabular-nums;overflow-wrap:anywhere}\n.trib-kpi-card small{font-size:12px;color:var(--muted);line-height:1.4}\n.trib-kpi-card .trib-barra{margin:6px 0 0;height:4px}\n.trib-selo{display:inline-flex;align-items:center;gap:6px;font-size:11.5px;font-weight:700;letter-spacing:.04em;color:var(--esc-ambar,var(--gold))}\n.trib-live{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--esc-verde);flex:none;animation:trib-pulso 1.8s ease-out infinite}\n@keyframes trib-pulso{0%{box-shadow:0 0 0 0 color-mix(in srgb,var(--esc-verde) 50%,transparent)}70%{box-shadow:0 0 0 7px transparent}100%{box-shadow:0 0 0 0 transparent}}\n.trib-st{display:inline-flex;align-items:center;gap:7px}\n.trib-faixa{margin:14px 0 0}\n.trib-abas-wrap{margin:18px 0}\n.trib-abas{max-width:100%}\n.trib-abas .ry-aba{white-space:nowrap;flex:0 0 auto}\n.trib-barra{height:6px;border-radius:999px;background:var(--surface-3,var(--border));overflow:hidden;margin:8px 0 4px}\n.trib-barra i{display:block;height:100%;border-radius:inherit;background:var(--tom,var(--gold));transition:width .5s ease}\n.trib-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;align-items:start}\n.trib-grid > .ry-card{margin:0;min-width:0}\n.trib-larg{grid-column:1/-1}\n.trib-cartao h3{display:flex;align-items:center;gap:8px;font-family:Merriweather,Georgia,serif;font-size:15px;font-weight:700}\n.trib-cartao h3 .ry-ico{color:var(--gold)}\n.trib-kpi{font-family:\"JetBrains Mono\",ui-monospace,Consolas,monospace;font-size:26px;font-weight:700;line-height:1.1;color:var(--text);font-variant-numeric:tabular-nums}\n.trib-kpi-rot{font-size:12px;font-weight:600;color:var(--esc-rotulo,var(--muted));margin-top:4px}\n.trib-duplas{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:12px 0}\n.trib-dupla{padding:10px 12px;border-radius:10px;background:var(--surface-2)}\n.trib-dupla b{font-family:\"JetBrains Mono\",ui-monospace,Consolas,monospace;font-size:15px;font-variant-numeric:tabular-nums}\n.trib-veredito{display:flex;gap:18px;align-items:flex-start;justify-content:space-between;flex-wrap:wrap;padding:18px 20px;border-radius:16px;border:1px solid color-mix(in srgb,var(--tom) 45%,transparent);border-top:3px solid var(--tom);background:linear-gradient(135deg,color-mix(in srgb,var(--tom) 12%,transparent),transparent 65%),var(--surface-solid)}\n.trib-veredito .trib-tit{font-family:Merriweather,Georgia,serif;font-size:21px;font-weight:900;line-height:1.2;color:var(--tom);margin:4px 0 6px}\n.trib-veredito p{margin:0;font-size:14px;line-height:1.55;color:var(--text);max-width:80ch}\n.trib-veredito .ry-rot{display:block}\n.trib-dl{display:grid;grid-template-columns:minmax(0,max-content) minmax(0,1fr);gap:7px 14px;margin:0;font-size:13.5px}\n.trib-dl dt{color:var(--esc-rotulo,var(--muted));font-weight:700;font-size:11.5px;letter-spacing:.06em;text-transform:uppercase;align-self:center}\n.trib-dl dd{margin:0;color:var(--text);min-width:0;overflow-wrap:anywhere}\n.trib-lista{margin:0;padding-left:20px;font-size:13.5px;line-height:1.55;color:var(--text)}\n.trib-lista li + li{margin-top:5px}\n.trib-lista ul{margin:4px 0 0;padding-left:18px;color:var(--muted)}\n.trib-checklist{list-style:none;margin:0;padding:0;display:grid;gap:9px;font-size:13.5px;line-height:1.5;color:var(--text)}\n.trib-checklist li{display:grid;grid-template-columns:16px minmax(0,1fr);gap:10px;align-items:start}\n.trib-marc{width:15px;height:15px;margin-top:2px;border:1.5px solid var(--gold);border-radius:5px;background:color-mix(in srgb,var(--gold) 8%,transparent)}\n.trib-recolhe{margin-top:4px}\n.trib-recolhe > summary{cursor:pointer;font-size:13px;font-weight:700;color:var(--text);padding:4px 0;list-style:none}\n.trib-recolhe > summary::-webkit-details-marker{display:none}\n.trib-recolhe > summary::after{content:\"+\";float:right;font-family:\"JetBrains Mono\",monospace;color:var(--gold)}\n.trib-recolhe[open] > summary::after{content:\"−\"}\n.trib-cert{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:10px 0;border-bottom:1px solid var(--border-soft,var(--border))}\n.trib-cert:last-child{border-bottom:0}\n.trib-cert b{min-width:120px;font-size:13.5px}\n.trib-cert small{color:var(--muted);font-size:12.5px}\n.trib-form{display:grid;gap:16px}\n.trib-fs{border:0;margin:0;padding:0;min-width:0;display:grid;gap:12px}\n.trib-fs legend{font-family:Merriweather,Georgia,serif;font-size:14px;font-weight:700;color:var(--text);padding:0;margin-bottom:4px}\n.trib-linha-form{display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap}\n.trib-linha-form > .ry-campo{flex:1 1 260px;min-width:0}\n.trib-acoes{display:flex;gap:10px;flex-wrap:wrap;align-items:center;justify-content:space-between}\n.trib-erro{display:block;font-size:12.5px;color:var(--esc-vermelho)}\n.trib-erro:empty{display:none}\n.trib-cred{display:grid;grid-template-columns:minmax(0,1.3fr) repeat(3,minmax(0,1fr)) auto;gap:8px;align-items:end;padding:10px;border-radius:10px;border:1px solid var(--border);background:var(--surface-2)}\n.trib-cred .trib-check{grid-column:1/-2}\n.trib-check{display:flex;gap:9px;align-items:flex-start;font-size:13.5px;cursor:pointer;color:var(--text)}\n.trib-check input{width:18px;height:18px;margin-top:2px;flex:none;accent-color:var(--gold)}\n.trib-docs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 14px}\n.trib-duas{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:16px;align-items:start}\n.trib-sticky{position:sticky;top:12px}\n.trib-link{background:none;border:0;padding:0;margin:0;font:inherit;font-weight:700;color:var(--esc-azul-forte,var(--gold));text-align:left;cursor:pointer;text-decoration:underline;text-underline-offset:3px}\n.trib-nota{font-size:12.5px;line-height:1.5;color:var(--muted);margin:0}\n.trib-prog{display:grid;gap:10px;padding:10px 0}\n.trib-hero{display:grid;gap:12px;padding:20px 22px;border-radius:18px;border:1px solid color-mix(in srgb,var(--gold) 28%,transparent);background:radial-gradient(520px 160px at 100% 0%,color-mix(in srgb,var(--gold) 14%,transparent),transparent 70%),var(--surface-solid)}\n.trib-hero > h3{font-family:Merriweather,Georgia,serif;font-size:18px;margin:0}\n.trib-hero .trib-linha-form{align-items:stretch}\n.trib-hero-in{font-family:\"JetBrains Mono\",ui-monospace,Consolas,monospace;font-size:20px;font-weight:700;letter-spacing:.05em;padding:13px 15px}\n.trib-hero .ry-pri{min-height:50px;padding:0 22px}\n.trib-val{display:flex;align-items:center;gap:8px;min-height:20px;font-size:13px;color:var(--muted)}\n.trib-val::before{content:\"\";width:6px;height:6px;border-radius:50%;background:currentColor;opacity:.5;flex:none}\n.trib-val.ok{color:var(--esc-verde)}\n.trib-val.ok::before{opacity:1}\n.trib-val.bad{color:var(--esc-vermelho)}\n.trib-val.bad::before{opacity:1}\n.trib-filtros{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 10px}\n.trib-filtro{display:inline-flex;align-items:center;gap:7px;appearance:none;border:1px solid var(--border);background:transparent;color:var(--muted);border-radius:999px;padding:5px 11px;font:inherit;font-size:12.5px;font-weight:600;cursor:pointer;transition:border-color .15s,color .15s,background-color .15s}\n.trib-filtro b{font-family:\"JetBrains Mono\",ui-monospace,Consolas,monospace;font-size:11.5px;font-weight:700;color:var(--text)}\n.trib-filtro:hover{border-color:var(--gold);color:var(--text)}\n.trib-filtro[aria-pressed=\"true\"]{color:var(--text);border-color:var(--gold);background:color-mix(in srgb,var(--gold) 13%,transparent)}\n.trib-filtro:focus-visible,.trib-row:focus-visible,.trib-link:focus-visible,.trib-check input:focus-visible{outline:2px solid var(--gold);outline-offset:2px}\n.trib-rows{list-style:none;margin:0;padding:0;display:grid;gap:6px}\n.trib-row{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:12px;align-items:center;width:100%;padding:11px 12px;border-radius:12px;border:1px solid transparent;background:transparent;color:var(--text);text-align:left;font:inherit;cursor:pointer;transition:background-color .15s,border-color .15s}\n.trib-row:hover{background:color-mix(in srgb,var(--gold) 7%,transparent);border-color:var(--border)}\n.trib-av{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;font-family:\"JetBrains Mono\",ui-monospace,Consolas,monospace;font-size:11.5px;font-weight:700;color:var(--esc-ambar,var(--gold));background:color-mix(in srgb,var(--gold) 14%,transparent)}\n.trib-row-txt{min-width:0}\n.trib-row-txt b{display:block;font-size:14px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.trib-row-txt small{display:flex;flex-wrap:wrap;gap:0;margin-top:3px;font-size:12px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.trib-row-txt small > span{overflow:hidden;text-overflow:ellipsis}\n.trib-row-txt small > span + span::before{content:\"\\00b7\";margin:0 7px;color:var(--gold)}\n.trib-row-dir{display:flex;flex-direction:column;align-items:flex-end;gap:6px}\n.trib-divida{font-size:14px;font-weight:700;color:var(--text)}\n.trib-vazio-acao{display:grid;justify-items:center;gap:10px;padding:26px 16px;text-align:center}\n.trib-vazio-acao p{margin:0;color:var(--muted);font-size:13.5px}\n.trib-sk{height:12px;border-radius:8px;margin:11px 0;background:linear-gradient(90deg,var(--surface-2) 0%,color-mix(in srgb,var(--gold) 12%,var(--surface-2)) 50%,var(--surface-2) 100%);background-size:200% 100%;animation:trib-brilho 1.4s linear infinite}\n@keyframes trib-brilho{from{background-position:120% 0}to{background-position:-80% 0}}\n.trib-aba-clientes h3,.trib-aba-capag h3,.trib-aba-integracoes h3{font-family:Montserrat,system-ui,sans-serif;font-size:11px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:var(--esc-rotulo,var(--muted));margin:0 0 8px}\n.trib-aba-integracoes .ry-card .trib-kpi{font-size:22px}\n.ry-nav-trib .ry-nav-txt{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.sidebar.collapsed .ry-nav-trib .ry-nav-txt{display:none}\n@media (prefers-reduced-motion:reduce){.trib-live,.trib-sk{animation:none}.trib-barra i,.trib-filtro,.trib-row{transition:none}}\n@media (max-width:900px){.trib-grid,.trib-duas{grid-template-columns:minmax(0,1fr)}.trib-sticky{position:static}.trib-tela{padding:18px 16px 40px}}\n@media (max-width:760px){.trib-duplas,.trib-docs{grid-template-columns:minmax(0,1fr)}.trib-cred{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.trib-cred .trib-c1{grid-column:1/-1}.trib-cred .trib-check{grid-column:1/-1}.trib-cab h1{font-size:21px}.trib-abas{overflow-x:auto;flex-wrap:nowrap}.trib-dl{grid-template-columns:minmax(0,1fr)}.trib-dl dt{margin-top:6px}.trib-kpi{font-size:22px}.trib-kpis{grid-template-columns:minmax(0,1fr);max-width:none;width:100%}.trib-row{grid-template-columns:auto minmax(0,1fr)}.trib-row-dir{grid-column:2;flex-direction:row;justify-content:space-between;align-items:center}.trib-cab{align-items:flex-start}.trib-hero{padding:16px}.trib-veredito{padding:16px}}\n";

  function injetarCss() {
    if (document.getElementById("ss-trib-estilos")) return;
    var s = el("style", { id: "ss-trib-estilos" });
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
    pendenteReload: location.pathname === ROTA, cnpjRx: "", cnpjCli: "",
    kpi: {}, pendCnpj: null, itensRx: null, linhas: {}, filtro: "TODOS", filtroBox: null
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
      atualizaKpis();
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

  /* O topo do bundle mostra o titulo da rota "/" ("Central"), porque o router nao conhece /tributario.
     Enquanto a tela estiver aberta, mantem "Tributario" no h1 do topo (o React pode reescrever: vigia). */
  var vigiaTitulo = null;
  function tituloTopo() {
    var h1 = document.querySelector(".topbar h1");
    if (!h1) return;
    var aplicar = function () { if (estado.aberta && h1.textContent !== "Tributário") h1.textContent = "Tributário"; };
    aplicar();
    if (vigiaTitulo) vigiaTitulo.disconnect();
    vigiaTitulo = new MutationObserver(function () {
      if (!estado.aberta) { vigiaTitulo.disconnect(); vigiaTitulo = null; return; }
      aplicar();
    });
    vigiaTitulo.observe(h1, { childList: true, characterData: true, subtree: true });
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
    tituloTopo();
    var pedidos = lerPedidos();
    if (pedidos.cnpj) { estado.pendCnpj = pedidos.cnpj; estado.aba = "raiox"; }
    desenhar();
    if (pedidos.abrir) setTimeout(function () { if (estado.aberta) abrirRaiox(pedidos.abrir); }, 0);
    lerStatus().catch(function () {});
    return true;
  }
  /* le e apaga um recado guardado pela Central na sessao (ex.: CNPJ para gerar, Raio-X para abrir) */
  function lerSessao(chave) {
    try { var v = sessionStorage.getItem(chave); sessionStorage.removeItem(chave); return v; } catch (e) { return null; }
  }
  /* recados da Central: ?cnpj=<digitos> (preenche e roda o Raio-X) e sessionStorage ss_trib_abrir (abre a gaveta de um Raio-X) */
  function lerPedidos() {
    var p = { cnpj: null, abrir: null };
    try {
      var q = String(new URLSearchParams(location.search).get("cnpj") || "").replace(/\D/g, "");
      if (q) p.cnpj = q.slice(0, 14);
    } catch (e) {}
    if (!p.cnpj && cnpjInicial) p.cnpj = cnpjInicial;
    cnpjInicial = "";
    if (p.cnpj) history.replaceState(history.state, "", ROTA);
    p.abrir = lerSessao("ss_trib_abrir");
    return p;
  }
  /* pedido chegou com a tela ja aberta */
  function aplicarPedidos(p) {
    if (p.cnpj) { estado.pendCnpj = p.cnpj; estado.aba = "raiox"; pararTimers(); desenhar(); }
    if (p.abrir) setTimeout(function () { if (estado.aberta) abrirRaiox(p.abrir); }, 0);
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
      else {
        var novos = lerPedidos();
        if (novos.cnpj || novos.abrir) aplicarPedidos(novos);
        if (estado.aberta && estado.conteudo.style.display !== "none") estado.conteudo.style.display = "none";
      }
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
    atualizaKpis();
  }
  function injetarCabecalho() {
    estado.kpi = {};
    var mes = MESES_PT[new Date().getMonth()];
    return el("header", { class: "trib-cab" }, [
      el("div", { class: "trib-cab-txt" }, [
        el("h1", { text: "Tributário" }),
        el("p", { text: "Raio-X de dívidas das empresas, clientes com procuração no e-CAC e avaliação da CAPAG." })
      ]),
      el("div", { class: "trib-kpis" }, [kpiCard("mes", "Raio-X em " + mes), kpiCard("gasto", "Gasto do mês"), kpiCard("modo", "Modo de operação")])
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
    c.className = "trib-pn trib-aba-" + estado.aba;
    if (estado.aba === "raiox") abaRaiox(c);
    else if (estado.aba === "clientes") abaClientes(c);
    else if (estado.aba === "capag") abaCapag(c);
    else abaIntegracoes(c);
  }

  /* ------------------------------------------------------------ aba 1: Raio-X */
  var MESES_PT = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
  var infoRx = {};   /* cache id -> {local}: municipio/UF vem do detalhe do Raio-X (a lista nao traz) */
  function iniciais(t) {
    var p = String(t || "?").trim().split(/\s+/);
    return ((p[0] || "?").charAt(0) + (p.length > 1 ? p[p.length - 1].charAt(0) : "")).toUpperCase();
  }
  function kpiCard(chave, rot) {
    var c = el("div", { class: "trib-kpi-card" });
    var v = el("b", { class: "trib-kpi-v", text: "–" }), s = el("small", { text: "" });
    c.appendChild(el("span", { class: "ry-rot", text: rot }));
    c.appendChild(v); c.appendChild(s);
    estado.kpi[chave] = { v: v, s: s };
    if (chave === "gasto") {
      var barra = el("div", { class: "trib-barra", role: "progressbar", "aria-label": "Gasto do mês em relação ao teto", "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": "0" });
      barra.appendChild(el("i", { style: "width:0%" }));
      c.appendChild(barra);
      estado.kpi.barra = barra;
    }
    return c;
  }
  /* cabecalho: Raio-X feitos no mes (da lista), gasto x teto e modo (do /status) */
  function atualizaKpis() {
    var k = estado.kpi;
    if (!k || !k.mes) return;
    var agora = new Date(), n = 0, urg = 0, opo = 0;
    (estado.itensRx || []).forEach(function (it) {
      var d = new Date(it.criado_em);
      if (it.status !== "pronto" || isNaN(d) || d.getMonth() !== agora.getMonth() || d.getFullYear() !== agora.getFullYear()) return;
      n++;
      var v = String(it.veredito || "").toUpperCase();
      if (v === "URGENTE") urg++;
      if (v === "OPORTUNIDADE") opo++;
    });
    k.mes.v.textContent = estado.itensRx ? String(n) : "–";
    k.mes.s.textContent = !estado.itensRx ? "" : n + (n === 1 ? " empresa" : " empresas") + " · " + urg + (urg === 1 ? " urgente" : " urgentes") + " · " + opo + (opo === 1 ? " oportunidade" : " oportunidades");
    var s = estado.status || {};
    var gasto = Number(s.gasto_mes) || 0, teto = Number(s.teto_mes) || 0;
    var pct = teto > 0 ? Math.min(100, Math.round(gasto / teto * 100)) : 0;
    k.gasto.v.textContent = estado.status ? brl(gasto) : "–";
    k.gasto.s.textContent = teto ? "de " + brl(teto) + " de teto · " + pct + "%" : "sem teto definido";
    if (k.barra) {
      var cor = !teto ? "var(--esc-cinza)" : pct >= 100 ? "var(--esc-vermelho)" : pct >= 80 ? "var(--esc-ambar)" : "var(--esc-verde)";
      k.barra.setAttribute("aria-valuenow", String(pct));
      k.barra.firstChild.style.width = pct + "%";
      k.barra.firstChild.style.background = cor;
    }
    if (estado.status) {
      k.modo.v.textContent = s.simulado ? "Simulado" : "Real";
      k.modo.s.textContent = s.simulado ? "respostas de exemplo, sem consulta real" : "consultas nas fontes reais";
    }
  }
  function preencheSub(elm, it) {
    var local = infoRx[it.id] && infoRx[it.id].local;
    var quando = R.haQuanto(it.criado_em) || R.dataBR(it.criado_em);
    elm.innerHTML = "";
    elm.appendChild(el("span", { class: "trib-mono", text: mascaraCnpj(it.cnpj) }));
    if (local) elm.appendChild(el("span", { text: local }));
    if (quando) elm.appendChild(el("span", { text: quando }));
  }
  function vazioRx() {
    var v = el("div", { class: "ry-vazio trib-vazio trib-vazio-acao" });
    v.innerHTML = ico("lupa", 26);
    v.appendChild(el("p", { text: "Nenhum Raio-X ainda. Digite um CNPJ acima e gere o primeiro." }));
    v.appendChild(R.botao("Digitar um CNPJ", "lupa", "ry-peq", function () {
      var i = document.getElementById("trib-rx-cnpj");
      if (i) { i.focus(); i.scrollIntoView({ block: "center", behavior: "smooth" }); }
    }));
    return v;
  }
  function esqueletoRx() {
    var w = el("div", { class: "trib-esq", role: "status", "aria-live": "polite" });
    w.appendChild(el("p", { class: "trib-nota", text: "Consultando PGFN, certidões, execuções e cadastro. Isso leva alguns segundos." }));
    w.appendChild(el("div", { class: "ry-progresso", role: "progressbar", "aria-label": "Consulta em andamento" }, [el("i")]));
    w.appendChild(el("div", { class: "trib-grid", style: "margin-top:12px" }, [0, 1, 2, 3].map(function () {
      return el("div", { class: "ry-card" }, [el("div", { class: "trib-sk", style: "width:42%" }), el("div", { class: "trib-sk" }), el("div", { class: "trib-sk", style: "width:72%" })]);
    })));
    return w;
  }

  function abaRaiox(c) {
    var pendente = estado.pendCnpj;
    estado.pendCnpj = null;
    var inp = el("input", { class: "ry-inp trib-hero-in", id: "trib-rx-cnpj", type: "text", inputmode: "numeric", autocomplete: "off",
      placeholder: "00.000.000/0000-00", maxlength: "18", "aria-describedby": "trib-rx-ajuda trib-rx-erro" });
    inp.value = mascaraCnpj(pendente || estado.cnpjRx);
    var erro = el("div", { id: "trib-rx-erro", class: "trib-val", role: "status", "aria-live": "polite" });
    var geral = el("div", { hidden: true });
    function valida() {
      var d = inp.value.replace(/\D/g, "");
      erro.className = "trib-val";
      if (!d) erro.textContent = "Digite os 14 números. A máscara entra sozinha.";
      else if (d.length < 14) erro.textContent = "Faltam " + (14 - d.length) + (14 - d.length === 1 ? " número." : " números.");
      else if (!cnpjValido(d)) { erro.className = "trib-val bad"; erro.textContent = "O dígito verificador não confere: confira o CNPJ."; }
      else { erro.className = "trib-val ok"; erro.innerHTML = ico("check", 15) + "<span></span>"; erro.querySelector("span").textContent = "CNPJ válido, pronto para gerar."; }
    }
    inp.addEventListener("input", function () {
      inp.value = mascaraCnpj(inp.value);
      inp.setAttribute("aria-invalid", "false");
      valida();
    });
    var bGerar = R.botao("Gerar Raio-X", "lupa", "ry-pri", function () { gerar(false); });
    var bForcar = R.botao("Forçar atualização", "atualizar", "ry-peq", function () { gerar(true); });
    function gerar(forcar) {
      var v = inp.value.replace(/\D/g, "");
      estado.cnpjRx = inp.value;
      if (!cnpjValido(v)) {
        inp.setAttribute("aria-invalid", "true");
        valida();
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
    valida();

    c.appendChild(el("section", { class: "ry-card trib-hero" }, [
      el("span", { class: "ry-rot", text: "Novo Raio-X" }),
      el("h3", { text: "Digite o CNPJ e veja a dívida da empresa" }),
      el("div", { class: "trib-linha-form" }, [R.campo("CNPJ da empresa", inp, null), bGerar]),
      erro,
      el("p", { id: "trib-rx-ajuda", class: "trib-nota", text: "O Raio-X junta dívida na PGFN, certidões, execuções e cadastro. Se a empresa foi consultada nas últimas 24 horas, o resultado anterior é reaproveitado, sem nova cobrança." }),
      el("div", { class: "trib-acoes" }, [el("span", { class: "ry-ajuda", text: "Forçar atualização faz uma nova consulta paga." }), bForcar]),
      geral
    ]));

    estado.filtroBox = el("div", { class: "trib-filtros", role: "group", "aria-label": "Filtrar por veredito" });
    var lista = el("div", { style: "margin-top:2px" });
    estado.listaRx = lista;
    var recarregar = el("button", { type: "button", class: "ry-icobtn", title: "Atualizar a lista", "aria-label": "Atualizar a lista",
      html: ico("atualizar", 17), on: { click: carregarLista } });
    c.appendChild(el("section", { class: "ry-card", style: "margin-top:12px" }, [
      el("div", { class: "ry-linha", style: "justify-content:space-between;margin-bottom:8px" }, [
        el("h3", { style: "margin:0", text: "Últimos Raio-X" }), recarregar
      ]),
      estado.filtroBox,
      lista
    ]));
    carregarLista();
    if (pendente) setTimeout(function () { if (inp.isConnected) gerar(false); }, 0);
  }

  var FILTROS = [["TODOS", "Todos"], ["URGENTE", "Urgente"], ["OPORTUNIDADE", "Oportunidade"], ["CAUTELA", "Cautela"], ["SEM_DIVIDA", "Sem dívida"]];
  function vereditoDe(it) { return String(it.veredito || "").toUpperCase(); }
  function desenharFiltros() {
    var box = estado.filtroBox;
    if (!box) return;
    box.innerHTML = "";
    var itens = estado.itensRx || [];
    if (!itens.length) return;
    FILTROS.forEach(function (f) {
      var n = f[0] === "TODOS" ? itens.length : itens.filter(function (it) { return vereditoDe(it) === f[0]; }).length;
      var b = el("button", { type: "button", class: "trib-filtro", "aria-pressed": estado.filtro === f[0] ? "true" : "false",
        on: { click: function () { estado.filtro = f[0]; desenharFiltros(); desenharLinhas(); } } });
      b.innerHTML = "<span></span><b></b>";
      b.querySelector("span").textContent = f[1];
      b.querySelector("b").textContent = String(n);
      box.appendChild(b);
    });
  }
  function linhaRx(it) {
    var vd = veredito(it.veredito), st = STATUS_RX[it.status] || [it.status || "–", "k-cinza"];
    var nome = it.razao_social || "Sem razão social";
    var sub = el("small");
    preencheSub(sub, it);
    estado.linhas[it.id] = { el: sub, it: it };
    var dir = el("span", { class: "trib-row-dir" }, [
      it.status === "pronto" ? chip(vd[0], vd[1]) : el("span", { class: "trib-st" }, [it.status === "rodando" ? el("span", { class: "trib-live", "aria-hidden": "true" }) : null, chip(st[0], st[1])]),
      el("span", { class: "trib-divida trib-mono", text: it.status === "pronto" && it.total_divida != null ? brl(it.total_divida) : "–" })
    ]);
    return el("li", {}, [el("button", { type: "button", class: "trib-row", title: "Abrir o Raio-X", on: { click: function () { abrirRaiox(it.id); } } }, [
      el("span", { class: "trib-av", "aria-hidden": "true", text: iniciais(nome) }),
      el("span", { class: "trib-row-txt" }, [el("b", { text: nome }), sub]),
      dir
    ])]);
  }
  function desenharLinhas() {
    var box = estado.listaRx;
    if (!box) return;
    var itens = estado.itensRx || [];
    box.querySelectorAll(".trib-rows, .trib-vazio").forEach(function (x) { x.remove(); });
    estado.linhas = {};
    if (!itens.length) { box.appendChild(vazioRx()); return; }
    var lista = estado.filtro === "TODOS" ? itens : itens.filter(function (it) { return vereditoDe(it) === estado.filtro; });
    if (!lista.length) {
      var v = vazio("lupa", "Nenhum Raio-X com este veredito.");
      v.classList.add("trib-vazio");
      box.appendChild(v);
      return;
    }
    var ul = el("ul", { class: "trib-rows", "aria-label": "Últimos Raio-X" });
    lista.forEach(function (it) { ul.appendChild(linhaRx(it)); });
    box.appendChild(ul);
    preencheLocais(lista);
  }
  function carregarLista() {
    var box = estado.listaRx;
    if (!box || !estado.aberta) return;
    if (!box.childNodes.length) box.appendChild(el("div", { class: "ry-carregando", text: "Carregando os últimos Raio-X..." }));
    R.api(API + "/raiox?limite=50").then(function (j) {
      if (estado.listaRx !== box) return;
      box.innerHTML = "";
      estado.itensRx = (j && j.itens) || [];
      atualizaKpis();
      desenharFiltros();
      desenharLinhas();
      if (estado.itensRx.some(function (i) { return i.status === "rodando"; })) agendarTimer(carregarLista, 5000);
    }).catch(function (e) {
      if (estado.listaRx !== box) return;
      box.innerHTML = "";
      box.appendChild(alertaEl("erro", "Não consegui carregar a lista: " + msgErro(e)));
    });
  }
  /* municipio/UF de cada Raio-X pronto: detalhe, 4 por vez, uma vez por Raio-X */
  function preencheLocais(itens) {
    var fila = itens.filter(function (x) { return x.status === "pronto" && !infoRx[x.id]; }).slice(0, 60);
    var i = 0, ativos = 0;
    function proximo() {
      while (ativos < 4 && i < fila.length) {
        (function (x) {
          ativos++;
          R.api(API + "/raiox/" + encodeURIComponent(x.id)).then(function (d) {
            var cad = (d && d.cadastro) || {};
            infoRx[x.id] = { local: [cad.municipio, cad.uf].filter(Boolean).join(" / ") };
          }).catch(function () { infoRx[x.id] = { local: "" }; })
            .then(function () {
              ativos--;
              var l = estado.linhas && estado.linhas[x.id];
              if (l && l.el.isConnected) preencheSub(l.el, l.it);
              proximo();
            });
        })(fila[i++]);
      }
    }
    proximo();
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
          g.corpo.appendChild(esqueletoRx());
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
      var ol = el("ul", { class: "trib-checklist" });
      passos.forEach(function (p) { ol.appendChild(el("li", {}, [el("span", { class: "trib-marc", "aria-hidden": "true" }), el("span", { text: txtItem(p) })])); });
      c5.appendChild(ol);
    }
    grid.appendChild(c5);

    /* Avisos e custo */
    var c6 = cartao("Avisos e custo da consulta", "relogio");
    var avisos = d.avisos || [];
    if (avisos.length) {
      var rec = el("details", { class: "trib-recolhe", open: true }, [el("summary", { text: "Avisos da consulta (" + avisos.length + ")" })]);
      avisos.forEach(function (a) { rec.appendChild(alertaEl("", txtItem(a))); });
      c6.appendChild(rec);
    }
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
