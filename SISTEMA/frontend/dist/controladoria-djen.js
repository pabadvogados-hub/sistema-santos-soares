/* Bloco "Prazos do DJEN" e "Pré-protocolo" na Controladoria (contrato, itens d e e).
   Na tela /controladoria poe uma barra com dois botoes no topo:
   - Prazos do DJEN: lista GET /api/controladoria/prazos-djen (vencimentos internos dos proximos 15 dias e
     ultimas publicacoes lidas pela rotina diaria), sempre marcado PARA CONFERENCIA.
   - Pré-protocolo: formulario multipart para POST /api/controladoria/preprotocolo (cliente, titulo, processo,
     pasta_drive, prazo, peca, documentos + nomes/paginas em JSON, enviar=false para previa).
   Depende de advp-base.js (window.ESCR). Nao mexe no bundle. */
(function () {
  "use strict";
  if (window.__escCtrlDjen || !window.ESCR) return;
  window.__escCtrlDjen = true;
  var R = window.ESCR, el = R.el, ico = R.ico;
  var API = "/api/controladoria";
  var barra = null;

  function alerta(tipo, txt) {
    var a = el("div", { class: "ry-alerta " + (tipo || ""), html: ico(tipo === "ok" ? "check" : "alerta") + "<span></span>" });
    a.querySelector("span").textContent = txt;
    return a;
  }
  function prazoChip(iso) {
    var d = R.diasAte(iso);
    if (d == null) return el("span", { class: "ry-chip k-cinza", text: "sem data" });
    var txt = d < 0 ? "venceu há " + (-d) + (d === -1 ? " dia" : " dias") : d === 0 ? "hoje" : d === 1 ? "amanhã" : "em " + d + " dias";
    var k = d <= 1 ? "k-vermelho" : d <= 3 ? "k-ambar" : "k-verde";
    return el("span", { class: "ry-chip " + k, text: txt });
  }
  function td(rot, filho) { return el("td", { "data-rot": rot }, [typeof filho === "string" ? document.createTextNode(filho) : filho]); }

  /* ------------------------------------------------------------ prazos do DJEN */
  function abrirPrazos() {
    var g = R.gaveta({ titulo: "Prazos do DJEN", sub: "O que a rotina diária leu no Diário de Justiça pela OAB da Dr. João Pedro Soares.", largura: 960 });
    var recarregar = el("button", { type: "button", class: "ry-icobtn", title: "Atualizar", "aria-label": "Atualizar", html: ico("atualizar", 17) });
    g.topo.insertBefore(recarregar, g.topo.firstChild);
    var corpo = el("div");
    g.corpo.appendChild(corpo);
    function carregar() {
      corpo.innerHTML = "";
      corpo.appendChild(el("div", { class: "ry-carregando", text: "Carregando..." }));
      R.api(API + "/prazos-djen?limite=80").then(function (d) {
        corpo.innerHTML = "";
        corpo.appendChild(alerta("", "PARA CONFERÊNCIA. " + (d.aviso || "Cálculo automático. Confira o teor da publicação antes de agir.")));

        var c1 = el("div", { class: "ry-card", style: "margin-top:14px" }, [el("h3", { text: "Vencimentos internos nos próximos 15 dias" })]);
        var prox = d.proximos || [];
        if (!prox.length) c1.appendChild(el("div", { class: "ry-vazio", html: ico("calendario", 26) + "Nenhum vencimento interno nos próximos 15 dias." }));
        else {
          var t = el("table", { class: "ry-tabela ry-tabela-cel" });
          t.innerHTML = "<thead><tr><th>Vencimento interno</th><th></th><th>Termo final</th><th>Processo</th><th>Ato / providência</th><th>Tarefa</th></tr></thead>";
          var tb = el("tbody");
          prox.forEach(function (p) {
            tb.appendChild(el("tr", {}, [
              td("Interno", el("b", { class: "ry-num", text: R.dataBR(p.vencimento_interno) })),
              td("Falta", prazoChip(p.vencimento_interno)),
              td("Termo final", el("span", { class: "ry-num", text: R.dataBR(p.termo_final) })),
              td("Processo", el("span", { class: "ry-num", text: p.processo || "" })),
              td("Ato", p.ato || ""),
              td("Tarefa", el("span", { class: "ry-chip " + (p.tarefa_ok ? "k-verde" : "k-ambar"), text: p.tarefa_ok ? "criada no Infinitum" : "sem tarefa" }))
            ]));
          });
          t.appendChild(tb);
          c1.appendChild(el("div", { class: "ry-rolar" }, [t]));
        }
        corpo.appendChild(c1);

        var c2 = el("div", { class: "ry-card" }, [el("h3", { text: "Últimas publicações lidas" })]);
        var pubs = d.publicacoes || [];
        if (!pubs.length) c2.appendChild(el("div", { class: "ry-vazio", html: ico("doc", 26) + "A rotina ainda não leu nenhuma publicação. Ela roda de segunda a sexta (7h30 e 18h)." }));
        else {
          var SIT = { prazo: ["Com prazo", "k-ouro"], ciencia: ["Só ciência", "k-cinza"], definir: ["Definir prazo", "k-ambar"], cancelada: ["Cancelada", "k-cinza"] };
          var t2 = el("table", { class: "ry-tabela ry-tabela-cel" });
          t2.innerHTML = "<thead><tr><th>Disponibilização</th><th>Processo</th><th>Ato</th><th>Situação</th><th>Card</th></tr></thead>";
          var tb2 = el("tbody");
          pubs.forEach(function (p) {
            var s = SIT[p.situacao] || [p.situacao || "-", "k-cinza"];
            tb2.appendChild(el("tr", {}, [
              td("Disponível", el("span", { class: "ry-num", text: R.dataBR(p.disponibilizacao) })),
              td("Processo", el("span", { class: "ry-num", text: p.processo || "" })),
              td("Ato", p.ato || ""),
              td("Situação", el("span", { class: "ry-chip " + s[1], text: s[0] })),
              td("Card", p.card_id ? "no Infinitum" : "–")
            ]));
          });
          t2.appendChild(tb2);
          c2.appendChild(el("div", { class: "ry-rolar" }, [t2]));
        }
        corpo.appendChild(c2);
      }).catch(function (e) {
        corpo.innerHTML = "";
        corpo.appendChild(alerta("erro", "Não consegui carregar os prazos: " + e.message));
      });
    }
    recarregar.addEventListener("click", carregar);
    carregar();
  }

  /* ------------------------------------------------------------ pre-protocolo */
  function abrirPreprotocolo() {
    var g = R.gaveta({ titulo: "Pré-protocolo", sub: "Monta a peça em PDF e os documentos DOC01, DOC02... na pasta do caso no Drive, com a tarefa Protocolar no Infinitum. O protocolo continua com a Dra.", largura: 900 });
    var docs = [];   // {file, nome, paginas}
    var cliente = el("input", { class: "ry-inp", placeholder: "Nome do cliente" });
    var titulo = el("input", { class: "ry-inp", placeholder: "Ex.: Petição inicial" });
    var processo = el("input", { class: "ry-inp", placeholder: "0000000-00.0000.0.00.0000 (se já houver)" });
    var pasta = el("input", { class: "ry-inp", placeholder: "Link ou id da pasta do caso (vazio = pasta do cliente)" });
    var prazo = el("input", { class: "ry-inp", type: "date" });
    var peca = el("input", { type: "file", accept: ".docx,.pdf", class: "ry-inp" });
    var inpDocs = el("input", { type: "file", multiple: true, accept: ".pdf,.docx,.jpg,.jpeg,.png,.webp", style: "display:none" });
    var listaDocs = el("div", { style: "margin-top:8px" });
    var erro = alerta("erro", ""); erro.hidden = true;
    var resultado = el("div", { style: "margin-top:14px" });
    var bPrevia = R.botao("Ver prévia (não envia)", "lupa", "", function () { enviar(false); });
    var bEnviar = R.botao("Montar e enviar ao Drive", "nuvem", "ry-pri", function () {
      if (!window.confirm("Montar os PDFs, subir na pasta do caso no Drive e criar a tarefa Protocolar no Infinitum?")) return;
      enviar(true);
    });

    function semExt(n) { return String(n || "").replace(/\.[^.]+$/, ""); }
    function pintarDocs() {
      listaDocs.innerHTML = "";
      if (!docs.length) { listaDocs.appendChild(el("p", { class: "ry-p ry-muted", text: "Nenhum documento ainda. A ordem aqui vira DOC01, DOC02..." })); return; }
      docs.forEach(function (d, i) {
        var nome = el("input", { class: "ry-inp ry-doc-nome", value: d.nome, "aria-label": "Nome do DOC" + (i + 1) });
        nome.addEventListener("input", function () { d.nome = nome.value; });
        var pag = el("input", { class: "ry-inp ry-doc-pag", value: d.paginas, placeholder: "páginas (ex.: 1-3)", "aria-label": "Páginas do DOC" + (i + 1) });
        pag.addEventListener("input", function () { d.paginas = pag.value; });
        var mover = function (delta) { var j = i + delta; if (j < 0 || j >= docs.length) return; var x = docs[i]; docs[i] = docs[j]; docs[j] = x; pintarDocs(); };
        listaDocs.appendChild(el("div", { class: "ry-doc-linha" }, [
          el("span", { class: "ry-doc-ordem", text: "DOC" + (i < 9 ? "0" : "") + (i + 1) }),
          nome,
          el("span", { class: "ry-doc-arq", title: d.file.name, text: d.file.name }),
          pag,
          el("div", { class: "ry-linha", style: "gap:4px;flex-wrap:nowrap" }, [
            el("button", { type: "button", class: "ry-icobtn", style: "width:30px;height:30px", title: "Subir", "aria-label": "Subir", html: ico("seta_cima", 14), disabled: i === 0, on: { click: function () { mover(-1); } } }),
            el("button", { type: "button", class: "ry-icobtn", style: "width:30px;height:30px", title: "Descer", "aria-label": "Descer", html: ico("seta_baixo", 14), disabled: i === docs.length - 1, on: { click: function () { mover(1); } } }),
            el("button", { type: "button", class: "ry-icobtn", style: "width:30px;height:30px", title: "Tirar", "aria-label": "Tirar", html: ico("x", 14), on: { click: function () { docs.splice(i, 1); pintarDocs(); } } })
          ])
        ]));
      });
    }
    inpDocs.addEventListener("change", function () {
      Array.prototype.forEach.call(inpDocs.files || [], function (f) { docs.push({ file: f, nome: semExt(f.name), paginas: "" }); });
      inpDocs.value = ""; pintarDocs();
    });

    g.corpo.appendChild(el("div", { class: "ry-card" }, [
      erro,
      el("div", { class: "ry-grade", style: "margin-top:4px" }, [
        R.campo("Cliente", cliente), R.campo("Título da peça", titulo),
        R.campo("Número do processo", processo), R.campo("Data para protocolar", prazo, "Vira a data da tarefa no Infinitum."),
        R.campo("Pasta do caso no Drive", pasta, null, true),
        R.campo("Peça final (.docx ou .pdf)", peca, "Vira PECA_<Título>.pdf.", true)
      ]),
      el("hr", { class: "ry-sep" }),
      el("div", { class: "ry-linha", style: "justify-content:space-between" }, [
        el("span", { class: "ry-rot", text: "Documentos (na ordem do protocolo)" }),
        R.botao("Adicionar documentos", "mais", "ry-peq", function () { inpDocs.click(); })
      ]),
      el("small", { class: "ry-ajuda", text: "Um PDF com vários documentos pode ser repetido e separado por páginas. Nomes saem sem acento (ex.: DOC03_Comprovante_de_residencia.pdf)." }),
      inpDocs, listaDocs,
      el("div", { class: "ry-linha ry-fim", style: "margin-top:16px" }, [bPrevia, bEnviar])
    ]));
    g.corpo.appendChild(resultado);
    pintarDocs();

    function enviar(deVerdade) {
      erro.hidden = true;
      if (!cliente.value.trim() || !titulo.value.trim()) { erro.hidden = false; erro.querySelector("span").textContent = "Preencha o cliente e o título da peça."; return; }
      if (!peca.files.length && !docs.length) { erro.hidden = false; erro.querySelector("span").textContent = "Envie a peça final ou ao menos um documento."; return; }
      var fd = new FormData();
      fd.append("cliente", cliente.value.trim());
      fd.append("titulo", titulo.value.trim());
      fd.append("processo", processo.value.trim());
      fd.append("pasta_drive", pasta.value.trim());
      fd.append("prazo", prazo.value || "");
      fd.append("enviar", deVerdade ? "true" : "false");
      if (peca.files.length) fd.append("peca", peca.files[0]);
      docs.forEach(function (d) { fd.append("documentos", d.file); });
      fd.append("nomes", JSON.stringify(docs.map(function (d) { return d.nome.trim(); })));
      fd.append("paginas", JSON.stringify(docs.map(function (d) { return d.paginas.trim(); })));
      bPrevia.disabled = bEnviar.disabled = true;
      resultado.innerHTML = "";
      resultado.appendChild(el("div", { class: "ry-card" }, [el("div", { class: "ry-carregando", text: deVerdade ? "Montando e enviando..." : "Montando a prévia..." }), el("div", { class: "ry-progresso" }, [el("i")])]));
      R.api(API + "/preprotocolo", { method: "POST", body: fd }).then(function (r) {
        resultado.innerHTML = "";
        var c = el("div", { class: "ry-card" });
        c.appendChild(el("h3", { text: r.enviado ? "Pré-protocolo enviado" : "Prévia do pré-protocolo" }));
        c.appendChild(alerta(r.enviado ? "ok" : "", r.enviado ? "Arquivos na pasta do caso. O protocolo continua com a Dra." : "Nada foi enviado. Confira os nomes abaixo."));
        var itens = [];
        if (r.peca) itens.push(el("li", {}, [el("b", { text: r.peca })]));
        (r.documentos || []).forEach(function (d) { itens.push(el("li", { text: d.arquivo + (d.paginas ? "  (páginas " + d.paginas + ")" : "") })); });
        c.appendChild(el("h4", { style: "margin:14px 0 6px;font-size:13px", text: "Arquivos" }));
        c.appendChild(el("ul", { class: "ry-p", style: "padding-left:20px;margin:0" }, itens));
        (r.avisos || []).forEach(function (a) { var x = alerta("", String(a)); x.style.marginTop = "8px"; c.appendChild(x); });
        var dr = r.drive || {};
        if (dr.link) c.appendChild(el("div", { class: "ry-linha", style: "margin-top:12px" }, [el("a", { class: "ry-btn ry-peq", href: dr.link, target: "_blank", rel: "noreferrer", html: ico("pasta") + "<span>Abrir a pasta no Drive</span>" })]));
        else if (dr.subpasta) c.appendChild(el("p", { class: "ry-p ry-muted", style: "margin-top:10px", text: "Subpasta prevista: " + dr.subpasta }));
        var inf = r.infinitum;
        if (inf) c.appendChild(alerta(inf.ok ? "ok" : "erro", inf.ok ? "Tarefa Protocolar criada no Infinitum." : "Infinitum: " + (inf.motivo || inf.aviso || "não criou a tarefa")));
        resultado.appendChild(c);
        c.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }).catch(function (e) {
        resultado.innerHTML = "";
        resultado.appendChild(alerta("erro", e.message));
      }).then(function () { bPrevia.disabled = bEnviar.disabled = false; });
    }
  }

  /* ------------------------------------------------------------ barra na Controladoria */
  function cuidar() {
    var naRota = location.pathname === "/controladoria";
    var content = document.querySelector(".main .content");
    if (!naRota || !content) { if (barra && barra.isConnected) barra.remove(); return; }
    if (!barra) {
      barra = el("div", { class: "ry-barra-ctrl", "data-esc-ctrl-djen": "1" }, [
        el("span", { class: "ry-barra-tit", text: "Rotina do DJEN" }),
        R.botao("Prazos do DJEN", "calendario", "ry-peq", abrirPrazos),
        R.botao("Pré-protocolo", "pasta", "ry-peq", abrirPreprotocolo)
      ]);
    }
    if (content.firstElementChild !== barra) content.insertBefore(barra, content.firstChild);
  }
  R.vigiar(cuidar);
  window.ESCPrazosDjen = { prazos: abrirPrazos, preprotocolo: abrirPreprotocolo };
})();
