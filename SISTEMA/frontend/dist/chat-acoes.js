/* Bloco "Ações" no Chat ao Vivo (atendimento por WhatsApp do sistema).
   Um botao "Ações" ao lado de "Nota interna" abre um menu simples:
   - Pedir andamento à Dra.   POST /api/atendimento/conversas/{id}/andamento  (vai para a fila de aprovacao)
   - Propor resposta à Dra.   POST /conversas/{id}/rascunho {texto}           (vai para a fila de aprovacao)
   - Pedir documentos         POST /conversas/{id}/pedir-documentos {area, fluxo}
   - Marcar consulta          POST /conversas/{id}/consulta; lista GET /conversas/{id}/consultas;
                              status POST /consultas/{id}/status
   - Respostas padrão         GET /respostas-padrao (poe o texto na caixa de mensagem para revisar e enviar)
   A conversa aberta e descoberta pelo fetch de /conversas/{id}/mensagens (igual ao chat-extras.js).
   Depende de advp-base.js (window.ESCR). Nao mexe no bundle. */
(function () {
  "use strict";
  if (window.__escChatAcoes || !window.ESCR) return;
  window.__escChatAcoes = true;
  var R = window.ESCR, el = R.el, ico = R.ico;
  var API = "/api/atendimento";
  var conversa = null, padrao = null, caixa = null;

  var antes = window.fetch;
  window.fetch = function (entrada, init) {
    try {
      var url = typeof entrada === "string" ? entrada : (entrada && entrada.url) || "";
      var m = /\/api\/atendimento\/conversas\/(\d+)\/mensagens(\?|$)/.exec(url);
      if (m && (!init || !init.method || init.method === "GET")) conversa = Number(m[1]);
    } catch (e) {}
    return antes.apply(this, arguments);
  };

  function respostasPadrao() {
    if (!padrao) padrao = R.api(API + "/respostas-padrao").catch(function (e) { padrao = null; throw e; });
    return padrao;
  }
  var ROT_PADRAO = { horario: "Horário", endereco: "Endereço", como_funciona: "Como funciona", valores: "Valores",
    documento_recebido: "Documento recebido", audio_ok: "Pode mandar áudio", fora_do_horario: "Fora do horário",
    andamento_pedido: "Andamento pedido", duvida_juridica: "Dúvida jurídica (vai para a Dra.)", encaminhado: "Encaminhado à Dra.",
    agradecimento: "Agradecimento" };

  function alerta(tipo, txt) {
    var a = el("div", { class: "ry-alerta " + (tipo || ""), html: ico(tipo === "ok" ? "check" : "alerta") + "<span></span>" });
    a.querySelector("span").textContent = txt;
    return a;
  }
  function semConversa() { if (!conversa) { R.aviso("Abra uma conversa primeiro.", "erro"); return true; } return false; }

  /* coloca o texto na caixa de mensagem do chat (campo controlado pelo React) */
  function porNaCaixa(texto) {
    var ta = document.querySelector('.content textarea[placeholder]');
    if (!ta) { R.aviso("Não achei a caixa de mensagem.", "erro"); return; }
    var set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;
    set.call(ta, texto);
    ta.dispatchEvent(new Event("input", { bubbles: true }));
    ta.focus();
  }

  function andamento() {
    if (semConversa()) return;
    R.api(API + "/conversas/" + conversa + "/andamento", { method: "POST" }).then(function (j) {
      var n = (j.processos || []).length;
      R.aviso("Rascunho do andamento na fila de aprovação" + (n ? " (" + n + " processo" + (n > 1 ? "s" : "") + ")." : ". Nenhum processo achado pelo telefone: a Dra. completa."));
      if (window.ESCAprovacoes) window.ESCAprovacoes.atualizar();
    }).catch(function (e) { R.aviso(e.message, "erro"); });
  }

  function propor() {
    if (semConversa()) return;
    var g = R.gaveta({ titulo: "Propor resposta à Dra.", sub: "O texto vai para a fila Aguardando aprovação. Só sai para o cliente quando a Dra. aprovar.", largura: 620 });
    var ta = el("textarea", { class: "ry-inp", rows: 7, placeholder: "Escreva a resposta jurídica proposta..." });
    var tipo = R.selecao([["duvida", "Dúvida jurídica"], ["resposta", "Resposta"], ["andamento", "Andamento"]], "duvida");
    var erro = alerta("erro", ""); erro.hidden = true;
    var b = R.botao("Mandar para a fila", "escudo", "ry-pri", function () {
      if (!ta.value.trim()) { erro.hidden = false; erro.querySelector("span").textContent = "Escreva o texto."; return; }
      b.disabled = true;
      R.api(API + "/conversas/" + conversa + "/rascunho", { method: "POST", body: { texto: ta.value.trim(), tipo: tipo.value } }).then(function () {
        R.aviso("Proposta na fila de aprovação."); g.fechar();
        if (window.ESCAprovacoes) window.ESCAprovacoes.atualizar();
      }).catch(function (e) { b.disabled = false; erro.hidden = false; erro.querySelector("span").textContent = e.message; });
    });
    g.corpo.appendChild(el("div", { class: "ry-card" }, [erro, el("div", { class: "ry-grade" }, [R.campo("Tipo", tipo), el("span"), R.campo("Texto", ta, null, true)]),
      el("div", { class: "ry-linha ry-fim", style: "margin-top:12px" }, [b])]));
    ta.focus();
  }

  function documentos() {
    if (semConversa()) return;
    var g = R.gaveta({ titulo: "Pedir documentos", sub: "Manda ao cliente a lista curta de documentos da área (mensagem operacional, sai na hora).", largura: 620 });
    var corpo = el("div", { class: "ry-card" }, [el("div", { class: "ry-carregando", text: "Carregando..." })]);
    g.corpo.appendChild(corpo);
    respostasPadrao().then(function (d) {
      corpo.innerHTML = "";
      var areas = Object.keys(d.areas || {}).map(function (k) { return [k, d.areas[k]]; });
      var sel = R.selecao(areas, null, "A área do card");
      var lista = el("ul", { class: "ry-p", style: "padding-left:20px;margin:6px 0 0" });
      function pintar() {
        lista.innerHTML = "";
        var docs = (d.documentos || {})[sel.value] || [];
        if (!sel.value) lista.appendChild(el("li", { class: "ry-muted", text: "Usa a lista da área já marcada na conversa." }));
        docs.forEach(function (x) { lista.appendChild(el("li", { text: typeof x === "string" ? x : (x.nome || JSON.stringify(x)) })); });
      }
      sel.addEventListener("change", pintar); pintar();
      var fluxo = el("input", { type: "checkbox" });
      var erro = alerta("erro", ""); erro.hidden = true;
      var b = R.botao("Pedir agora", "doc", "ry-pri", function () {
        b.disabled = true;
        R.api(API + "/conversas/" + conversa + "/pedir-documentos", { method: "POST", body: { area: sel.value || null, fluxo: fluxo.checked } }).then(function (j) {
          R.aviso(j.fluxo ? "Lembretes de documentos ligados (24h e 72h)." : "Lista de documentos enviada ao cliente."); g.fechar();
        }).catch(function (e) { b.disabled = false; erro.hidden = false; erro.querySelector("span").textContent = e.message; });
      });
      corpo.appendChild(erro);
      corpo.appendChild(R.campo("Área", sel));
      corpo.appendChild(lista);
      corpo.appendChild(el("label", { class: "ry-linha", style: "margin-top:12px;font-size:13.5px;cursor:pointer" }, [fluxo, "Em vez de mandar agora, ligar os lembretes automáticos (24h e 72h)"]));
      corpo.appendChild(el("div", { class: "ry-linha ry-fim", style: "margin-top:12px" }, [b]));
    }).catch(function (e) { corpo.innerHTML = ""; corpo.appendChild(alerta("erro", e.message)); });
  }

  function consulta() {
    if (semConversa()) return;
    var cid = conversa;
    var g = R.gaveta({ titulo: "Marcar consulta", sub: "Manda a confirmação ao cliente e agenda os lembretes da véspera e do dia.", largura: 680 });
    var data = el("input", { class: "ry-inp", type: "date" });
    var hora = el("input", { class: "ry-inp", type: "time" });
    var modal = R.selecao([["presencial", "Presencial"], ["online", "Online (vídeo)"], ["telefone", "Telefone"]], "presencial");
    var local = el("input", { class: "ry-inp", placeholder: "Endereço ou link (vazio = endereço do escritório)" });
    var obs = el("input", { class: "ry-inp", placeholder: "Observação (opcional)" });
    var env = el("input", { type: "checkbox", checked: true });
    var erro = alerta("erro", ""); erro.hidden = true;
    var lista = el("div");
    var b = R.botao("Marcar consulta", "calendario", "ry-pri", function () {
      if (!data.value) { erro.hidden = false; erro.querySelector("span").textContent = "Escolha a data."; return; }
      b.disabled = true;
      R.api(API + "/conversas/" + cid + "/consulta", { method: "POST", body: { data: data.value, hora: hora.value, modalidade: modal.value,
        local: local.value.trim(), observacao: obs.value.trim(), enviar: env.checked } }).then(function () {
        R.aviso(env.checked ? "Consulta marcada e confirmação enviada." : "Consulta marcada."); b.disabled = false; carregar();
      }).catch(function (e) { b.disabled = false; erro.hidden = false; erro.querySelector("span").textContent = e.message; });
    });
    g.corpo.appendChild(el("div", { class: "ry-card" }, [erro,
      el("div", { class: "ry-grade" }, [R.campo("Data", data), R.campo("Hora", hora), R.campo("Modalidade", modal), R.campo("Local / link", local), R.campo("Observação", obs, null, true)]),
      el("label", { class: "ry-linha", style: "margin-top:12px;font-size:13.5px;cursor:pointer" }, [env, "Mandar a confirmação ao cliente agora"]),
      el("div", { class: "ry-linha ry-fim", style: "margin-top:12px" }, [b])]));
    g.corpo.appendChild(el("div", { class: "ry-card" }, [el("h3", { text: "Consultas desta conversa" }), lista]));
    var ST = { marcada: ["Marcada", "k-ouro"], realizada: ["Realizada", "k-verde"], cancelada: ["Cancelada", "k-cinza"] };
    var MOD = { presencial: "Presencial", online: "Online", telefone: "Telefone" };
    function carregar() {
      R.api(API + "/conversas/" + cid + "/consultas").then(function (j) {
        lista.innerHTML = "";
        var itens = j.items || [];
        if (!itens.length) { lista.appendChild(el("p", { class: "ry-p ry-muted", text: "Nenhuma consulta marcada." })); return; }
        itens.forEach(function (c) {
          var s = ST[c.status] || [c.status, "k-cinza"];
          var mudar = function (novo) {
            R.api(API + "/consultas/" + c.id + "/status", { method: "POST", body: { status: novo } }).then(carregar).catch(function (e) { R.aviso(e.message, "erro"); });
          };
          lista.appendChild(el("div", { class: "ry-hist-item" }, [
            el("div", { class: "ry-linha" }, [el("b", { class: "ry-num", style: "display:inline", text: R.dataBR(c.data) + (c.hora ? " às " + c.hora : "") }),
              el("span", { class: "ry-chip " + s[1], text: s[0] }), el("span", { class: "ry-muted", text: [MOD[c.modalidade] || c.modalidade, c.local].filter(Boolean).join(" · ") })]),
            c.status === "marcada" ? el("div", { class: "ry-linha", style: "margin-top:6px" }, [
              R.botao("Realizada", "check", "ry-peq ry-ok", function () { mudar("realizada"); }),
              R.botao("Cancelar", "x", "ry-peq ry-perigo", function () { mudar("cancelada"); })]) : null
          ]));
        });
      }).catch(function (e) { lista.innerHTML = ""; lista.appendChild(alerta("erro", e.message)); });
    }
    carregar();
  }

  function atalhos() {
    var g = R.gaveta({ titulo: "Respostas padrão", sub: "Escolha uma: o texto vai para a caixa de mensagem para você conferir e enviar.", largura: 620 });
    var corpo = el("div", { class: "ry-card" }, [el("div", { class: "ry-carregando", text: "Carregando..." })]);
    g.corpo.appendChild(corpo);
    respostasPadrao().then(function (d) {
      corpo.innerHTML = "";
      var r = d.respostas || {};
      Object.keys(r).forEach(function (k) {
        corpo.appendChild(el("div", { class: "ry-hist-item" }, [
          el("div", { class: "ry-linha", style: "justify-content:space-between" }, [el("b", { style: "display:inline", text: ROT_PADRAO[k] || k }),
            R.botao("Usar", "chat", "ry-peq", function () { porNaCaixa(r[k]); g.fechar(); })]),
          el("p", { class: "ry-p ry-muted", style: "margin-top:4px", text: r[k] })
        ]));
      });
    }).catch(function (e) { corpo.innerHTML = ""; corpo.appendChild(alerta("erro", e.message)); });
  }

  var ITENS = [
    ["Pedir andamento à Dra.", "Monta o rascunho e põe na fila de aprovação", "balanca", andamento],
    ["Propor resposta à Dra.", "Resposta jurídica para a Dra. aprovar", "escudo", propor],
    ["Pedir documentos", "Lista curta da área, sai na hora", "doc", documentos],
    ["Marcar consulta", "Confirmação e lembretes automáticos", "calendario", consulta],
    ["Respostas padrão", "Horário, endereço, como funciona...", "lista", atalhos]
  ];

  function fecharMenu() { var m = document.querySelector(".ry-chat-acoes .ry-menu"); if (m) m.remove(); }
  document.addEventListener("mousedown", function (ev) { if (!ev.target.closest || !ev.target.closest(".ry-chat-acoes")) fecharMenu(); }, true);
  document.addEventListener("keydown", function (ev) { if (ev.key === "Escape") fecharMenu(); });

  function cuidar() {
    if (!/^\/chat(\/|$)/.test(location.pathname)) return;
    var botoes = document.querySelectorAll(".content .panel button.btn-sm");
    var nota = null;
    for (var i = 0; i < botoes.length; i++) if (/Nota interna/.test(botoes[i].textContent || "")) { nota = botoes[i]; break; }
    if (!nota) return;
    if (caixa && nota.nextElementSibling === caixa) return;
    if (!caixa) {
      caixa = el("span", { class: "ry-chat-acoes", "data-esc-chat-acoes": "1" });
      var b = el("button", { type: "button", class: "btn btn-sm", "aria-haspopup": "true", title: "Andamento, documentos, consulta e respostas padrão",
        style: "background:transparent;color:var(--muted);border:1.5px solid var(--border);display:inline-flex;align-items:center;gap:6px",
        html: ico("raio", 14) + "<span>Ações</span>" });
      b.addEventListener("click", function (ev) {
        ev.preventDefault(); ev.stopPropagation();
        if (caixa.querySelector(".ry-menu")) { fecharMenu(); return; }
        var m = el("div", { class: "ry-menu", role: "menu" });
        ITENS.forEach(function (it) {
          var o = el("button", { type: "button", role: "menuitem", html: ico(it[2], 16) + "<span><span></span><small></small></span>" });
          o.querySelector("span > span").textContent = it[0];
          o.querySelector("small").textContent = it[1];
          o.addEventListener("click", function () { fecharMenu(); it[3](); });
          m.appendChild(o);
        });
        caixa.appendChild(m);
        var p = m.querySelector("button"); if (p) p.focus();
      });
      caixa.appendChild(b);
    }
    nota.insertAdjacentElement("afterend", caixa);
  }
  R.vigiar(cuidar);
})();
