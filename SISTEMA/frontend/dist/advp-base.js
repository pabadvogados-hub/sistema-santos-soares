/* Base dos blocos da Santos & Soares (aprovacoes, pecas por area, prazos do DJEN, acoes do chat).
   Carregada antes deles no index.html. Nao mexe no bundle: so oferece utilidades em window.ESCR.
   - api(): chama a API same-origin com o token do login (localStorage "esc_token", igual aos outros blocos)
   - gaveta(): painel lateral por cima da tela (fecha com Esc, com o X ou clicando fora)
   - vigiar(): chama a funcao a cada troca de rota e a cada mudanca da tela (com folga de um quadro)
   Icones: SVG de traco (mesma familia do topo do sistema). Sem emoji. */
(function () {
  "use strict";
  if (window.ESCR) return;
  var F = window.fetch.bind(window);   // fetch original: os blocos que interceptam fetch nao entram em laco

  function token() { try { return localStorage.getItem("esc_token") || ""; } catch (e) { return ""; } }
  function eu() {
    try {
      var p = token().split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
      var j = JSON.parse(decodeURIComponent(escape(atob(p + "===".slice((p.length + 3) % 4)))));
      return { email: String(j.sub || "").toLowerCase(), admin: j.papel === "admin", nome: j.nome || "" };
    } catch (e) { return { email: "", admin: false, nome: "" }; }
  }

  function erroDe(r, j) {
    var d = j && j.detail;
    if (Array.isArray(d)) d = d.map(function (x) { return x && (x.msg || JSON.stringify(x)); }).join("; ");
    return String(d || ("Erro " + r.status));
  }

  /* api("/api/x", {method, body (objeto -> JSON | FormData)}) -> Promise(json) */
  function api(caminho, op) {
    op = op || {};
    var h = { Authorization: "Bearer " + token() };
    var corpo = op.body;
    if (corpo && !(corpo instanceof FormData) && typeof corpo !== "string") {
      h["Content-Type"] = "application/json";
      corpo = JSON.stringify(corpo);
    }
    return F(caminho, { method: op.method || (corpo ? "POST" : "GET"), headers: h, body: corpo })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (!r.ok) throw new Error(erroDe(r, j));
          return j;
        });
      });
  }

  /* baixa um arquivo protegido (Authorization) */
  function baixar(caminho, nomePadrao) {
    return F(caminho, { headers: { Authorization: "Bearer " + token() } }).then(function (r) {
      if (!r.ok) return r.json().catch(function () { return {}; }).then(function (j) { throw new Error(erroDe(r, j)); });
      var cd = r.headers.get("content-disposition") || "";
      var m = /filename\*=UTF-8''([^;]+)/i.exec(cd) || /filename="?([^";]+)"?/i.exec(cd);
      var nome = m ? decodeURIComponent(m[1]) : (nomePadrao || "arquivo.docx");
      return r.blob().then(function (b) {
        var url = URL.createObjectURL(b), a = document.createElement("a");
        a.href = url; a.download = nome; document.body.appendChild(a); a.click();
        setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 1500);
      });
    });
  }

  /* el("div", {class:"x", text:"...", html:"...", on:{click:fn}, attrs...}, [filhos]) */
  function el(tag, props, filhos) {
    var n = document.createElement(tag);
    props = props || {};
    Object.keys(props).forEach(function (k) {
      var v = props[k];
      if (v == null || v === false) return;
      if (k === "class") n.className = v;
      else if (k === "text") n.textContent = v;
      else if (k === "html") n.innerHTML = v;
      else if (k === "on") Object.keys(v).forEach(function (ev) { n.addEventListener(ev, v[ev]); });
      else if (k === "style") n.style.cssText = v;
      else if (k in n && typeof v !== "string") n[k] = v;
      else n.setAttribute(k, v === true ? "" : String(v));
    });
    (filhos || []).forEach(function (f) {
      if (f == null || f === false) return;
      n.appendChild(typeof f === "string" ? document.createTextNode(f) : f);
    });
    return n;
  }

  var P = {
    sino: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/>',
    escudo: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/>',
    check: '<polyline points="20 6 9 17 4 12"/>',
    x: '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
    alerta: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    doc: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/>',
    lupa: '<circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
    baixar: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
    nuvem: '<path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z"/>',
    anexo: '<path d="M21.4 11.1 12.2 20.3a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5"/>',
    relogio: '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    calendario: '<rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>',
    pasta: '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
    raio: '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    chat: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    lista: '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>',
    seta_cima: '<polyline points="18 15 12 9 6 15"/>',
    seta_baixo: '<polyline points="6 9 12 15 18 9"/>',
    balanca: '<path d="M12 3v18"/><path d="M5 7h14"/><path d="M5 7l-3 7a3 3 0 0 0 6 0z"/><path d="M19 7l-3 7a3 3 0 0 0 6 0z"/><path d="M8 21h8"/>',
    caneta: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
    atualizar: '<polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.5 9a9 9 0 0 1 14.9-3.4L23 10M1 14l4.6 4.4A9 9 0 0 0 20.5 15"/>',
    mais: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>'
  };
  function ico(nome, tam) {
    var t = tam || 16;
    return '<svg class="ry-ico" width="' + t + '" height="' + t + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
      'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (P[nome] || "") + "</svg>";
  }
  function botao(texto, nomeIco, classe, onClick, extra) {
    var b = el("button", Object.assign({ type: "button", class: "ry-btn " + (classe || ""), on: { click: onClick } }, extra || {}));
    b.innerHTML = (nomeIco ? ico(nomeIco) : "") + "<span></span>";
    b.querySelector("span").textContent = texto;
    return b;
  }

  function aviso(txt, tipo) {
    var t = el("div", { class: "ry-toast " + (tipo === "erro" ? "ry-toast-erro" : "ry-toast-ok"), role: "status", text: txt });
    document.body.appendChild(t);
    setTimeout(function () { t.remove(); }, 4200);
  }

  var abertas = [];
  /* gaveta({titulo, sub, largura}) -> {corpo, topo, fechar, raiz} */
  function gaveta(op) {
    op = op || {};
    var cortina = el("div", { class: "ry-cortina" });
    var g = el("section", { class: "ry-gaveta", role: "dialog", "aria-modal": "true", "aria-label": op.titulo || "" });
    if (op.largura) g.style.width = "min(" + op.largura + "px, 100%)";
    var fechar = el("button", { type: "button", class: "ry-icobtn", title: "Fechar", "aria-label": "Fechar", html: ico("x", 18) });
    var topo = el("header", { class: "ry-gaveta-topo" }, [
      el("div", { class: "ry-gaveta-tit" }, [el("h2", { text: op.titulo || "" }), op.sub ? el("p", { text: op.sub }) : null]),
      el("div", { class: "ry-gaveta-acoes" }, [fechar])
    ]);
    var corpo = el("div", { class: "ry-gaveta-corpo" });
    g.appendChild(topo); g.appendChild(corpo); cortina.appendChild(g);
    document.body.appendChild(cortina);
    document.documentElement.classList.add("ry-travado");
    var obj = { raiz: g, corpo: corpo, topo: topo.querySelector(".ry-gaveta-acoes"), fechar: fecharTudo, aoFechar: null };
    function fecharTudo() {
      cortina.remove();
      abertas = abertas.filter(function (x) { return x !== obj; });
      if (!abertas.length) document.documentElement.classList.remove("ry-travado");
      if (obj.aoFechar) try { obj.aoFechar(); } catch (e) {}
    }
    fechar.addEventListener("click", fecharTudo);
    cortina.addEventListener("mousedown", function (ev) { if (ev.target === cortina) fecharTudo(); });
    abertas.push(obj);
    setTimeout(function () { fechar.focus(); }, 30);
    return obj;
  }
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && abertas.length) abertas[abertas.length - 1].fechar();
  });

  /* vigiar(fn): fn() a cada mudanca de tela/rota (no maximo uma vez por quadro) */
  var vigias = [], agendado = false;
  function rodar() { agendado = false; vigias.forEach(function (f) { try { f(); } catch (e) { if (window.console) console.warn("[ESCR]", e); } }); }
  function agendar() { if (!agendado) { agendado = true; requestAnimationFrame(rodar); } }
  ["pushState", "replaceState"].forEach(function (k) {
    var o = history[k];
    if (typeof o !== "function") return;
    history[k] = function () { var r = o.apply(this, arguments); agendar(); return r; };
  });
  window.addEventListener("popstate", agendar);
  function iniciar() { new MutationObserver(agendar).observe(document.body, { childList: true, subtree: true }); agendar(); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
  function vigiar(fn) { vigias.push(fn); agendar(); }

  function ir(rota) {
    if (location.pathname !== rota) { history.pushState({}, "", rota); window.dispatchEvent(new PopStateEvent("popstate")); }
  }

  function dataBR(v) {
    if (!v) return "";
    var s = String(v);
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
    if (m) return m[3] + "/" + m[2] + "/" + m[1];
    var d = new Date(/Z$|[+-]\d\d:\d\d$/.test(s) ? s : s.replace(" ", "T") + "Z");
    if (isNaN(d)) return s;
    var p = function (n) { return (n < 10 ? "0" : "") + n; };
    return p(d.getDate()) + "/" + p(d.getMonth() + 1) + "/" + d.getFullYear() + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }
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
  /* dias ate uma data AAAA-MM-DD (0 = hoje) */
  function diasAte(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
    if (!m) return null;
    var alvo = new Date(+m[1], +m[2] - 1, +m[3]), hoje = new Date();
    hoje = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate());
    return Math.round((alvo - hoje) / 86400000);
  }

  /* campo com rotulo */
  function campo(rotulo, controle, ajuda, cheio) {
    return el("label", { class: "ry-campo" + (cheio ? " ry-cheio" : "") }, [
      el("span", { class: "ry-rot", text: rotulo }), controle, ajuda ? el("small", { class: "ry-ajuda", text: ajuda }) : null
    ]);
  }
  function selecao(opcoes, valor, vazio) {
    var s = el("select", { class: "ry-inp" });
    if (vazio != null) s.appendChild(el("option", { value: "", text: vazio }));
    opcoes.forEach(function (o) { s.appendChild(el("option", { value: o[0], text: o[1] })); });
    if (valor != null) s.value = valor;
    return s;
  }

  var STATUS_JOB = { pending: "Na fila", running: "Gerando", done: "Pronta", error: "Erro" };

  window.ESCR = {
    token: token, eu: eu, api: api, baixar: baixar, el: el, ico: ico, botao: botao, aviso: aviso,
    gaveta: gaveta, vigiar: vigiar, ir: ir, dataBR: dataBR, haQuanto: haQuanto, diasAte: diasAte,
    campo: campo, selecao: selecao, STATUS_JOB: STATUS_JOB, fetch: F
  };
})();
