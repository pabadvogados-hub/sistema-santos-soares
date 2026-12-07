/* Bloco "Gerar peça por área" + "Analisar documentos" (contrato, itens a, b e c).
   Na tela /operacional (Gerar Peça) esconde o formulario antigo do bundle (lista fixa) e poe no mesmo
   lugar um painel proprio com duas abas:
   1) Gerar peça: Área -> Peça -> Tipo/Matéria (so quando exige_variante; titulo = rotulo_variante),
      vindos de GET /api/peca/agentes. Envia area, peca, variante (e analise_id) em POST /api/peca/gerar.
      Acompanha GET /api/peca/jobs/{id} e mostra o rotulo no acompanhamento e no historico.
   2) Analisar documentos: Área -> Tipo (tipos_analise), cliente, Drive, upload (/api/peca/upload), relato ->
      POST /api/peca/analise; acompanha o job, mostra GET /api/peca/analise/{id}, baixa o .docx e oferece
      "Gerar esta peça" (abre a aba 1 preenchida com acao_sugerida.chave e manda analise_id).
   Depende de advp-base.js (window.ESCR). Nao mexe no bundle. */
(function () {
  "use strict";
  if (window.__escPecaAgentes || !window.ESCR) return;
  window.__escPecaAgentes = true;
  var R = window.ESCR, el = R.el, ico = R.ico;
  var API = "/api/peca";
  var ROTA = "/operacional";
  var raiz = null, agentesP = null, ui = {};

  function agentes() {
    if (!agentesP) agentesP = R.api(API + "/agentes").catch(function (e) { agentesP = null; throw e; });
    return agentesP;
  }
  function areaPorId(dados, id) { return (dados.areas || []).filter(function (a) { return a.id === id; })[0] || null; }
  function pecaPorId(area, id) { return ((area && area.pecas) || []).filter(function (p) { return p.id === id; })[0] || null; }

  function pill(status) {
    var k = { pending: "k-cinza", running: "k-ambar", done: "k-verde", error: "k-vermelho" }[status] || "k-cinza";
    return el("span", { class: "ry-chip " + k, text: R.STATUS_JOB[status] || status });
  }
  function erroCaixa() { return el("div", { class: "ry-alerta erro", hidden: true, role: "alert", html: ico("alerta") + "<span></span>" }); }
  function mostrar(caixa, msg) { caixa.hidden = !msg; if (msg) caixa.querySelector("span").textContent = msg; }

  /* ------------------------------------------------------------ campo de cliente com busca no cadastro */
  function campoCliente() {
    var inp = el("input", { class: "ry-inp", placeholder: "Digite o nome do cliente", autocomplete: "off" });
    var lista = el("div", { class: "ry-ac-lista", hidden: true, role: "listbox" });
    var info = el("small", { class: "ry-ajuda", hidden: true });
    var obj = { id: "", input: inp };
    var t = null;
    inp.addEventListener("input", function () {
      obj.id = ""; info.hidden = true;
      clearTimeout(t);
      var q = inp.value.trim();
      if (q.length < 2) { lista.hidden = true; return; }
      t = setTimeout(function () {
        R.api("/api/clientes/buscar?q=" + encodeURIComponent(q)).then(function (j) {
          lista.innerHTML = "";
          (j.items || []).forEach(function (c) {
            var b = el("button", { type: "button", role: "option" }, [c.nome, el("br"), el("small", { text: [c.cpf || "sem CPF", c.telefone || ""].filter(Boolean).join(" · ") })]);
            b.addEventListener("mousedown", function (ev) { ev.preventDefault(); inp.value = c.nome; obj.id = String(c.id || ""); lista.hidden = true;
              info.hidden = false; info.textContent = "Vinculado ao cadastro (#" + c.id + ")"; });
            lista.appendChild(b);
          });
          lista.hidden = !(j.items || []).length;
        }).catch(function () { lista.hidden = true; });
      }, 350);
    });
    inp.addEventListener("blur", function () { setTimeout(function () { lista.hidden = true; }, 150); });
    obj.no = el("div", { class: "ry-ac" }, [inp, lista]);
    obj.info = info;
    obj.definir = function (nome) { inp.value = nome || ""; obj.id = ""; info.hidden = true; };
    return obj;
  }

  /* ------------------------------------------------------------ upload de anexos */
  function campoAnexos() {
    var arquivos = [];
    var inp = el("input", { type: "file", multiple: true, accept: ".pdf,.docx,.txt,.md,.jpg,.jpeg,.png,.webp", style: "display:none" });
    var lista = el("div", { class: "ry-anexos" });
    var btn = R.botao("Enviar arquivos", "anexo", "ry-peq", function () { inp.click(); });
    var estado = el("small", { class: "ry-ajuda", text: "PDF, Word, texto ou foto (a foto passa por leitura automática)." });
    function pintar() {
      lista.innerHTML = "";
      arquivos.forEach(function (a, i) {
        var linha = el("div", { class: "ry-anexo" }, [el("span", { html: ico("doc", 14) }), el("span", { text: a.nome + (a.enviando ? " (enviando...)" : "") })]);
        if (!a.enviando) linha.appendChild(el("button", { type: "button", class: "ry-icobtn", style: "width:28px;height:28px", title: "Tirar " + a.nome,
          "aria-label": "Tirar " + a.nome, html: ico("x", 14), on: { click: function () { arquivos.splice(i, 1); pintar(); } } }));
        lista.appendChild(linha);
      });
    }
    inp.addEventListener("change", function () {
      Array.prototype.forEach.call(inp.files || [], function (f) {
        var item = { nome: f.name, enviando: true };
        arquivos.push(item); pintar();
        var fd = new FormData(); fd.append("arquivo", f);
        R.api(API + "/upload", { method: "POST", body: fd }).then(function (j) {
          item.enviando = false; item.path = j.path; item.nome = j.nome || f.name; pintar();
        }).catch(function (e) {
          arquivos.splice(arquivos.indexOf(item), 1); pintar(); R.aviso("Não subiu " + f.name + ": " + e.message, "erro");
        });
      });
      inp.value = "";
    });
    return {
      no: el("div", {}, [el("div", { class: "ry-linha" }, [btn, estado]), inp, lista]),
      valor: function () { return arquivos.filter(function (a) { return a.path; }).map(function (a) { return { nome: a.nome, path: a.path }; }); },
      ocupado: function () { return arquivos.some(function (a) { return a.enviando; }); },
      limpar: function () { arquivos = []; pintar(); }
    };
  }

  /* ------------------------------------------------------------ acompanhamento de job */
  function acompanhar(caixa, jobId, aoTerminar) {
    caixa.innerHTML = "";
    caixa.hidden = false;
    var cab = el("div", { class: "ry-linha" });
    var msg = el("div", { class: "ry-p ry-muted", style: "margin-top:6px" });
    var barra = el("div", { class: "ry-progresso" }, [el("i")]);
    var fim = el("div", { style: "margin-top:12px" });
    caixa.appendChild(el("h3", { text: "Acompanhamento" }));
    caixa.appendChild(cab); caixa.appendChild(msg); caixa.appendChild(barra); caixa.appendChild(fim);
    var parar = false;
    function passo() {
      if (parar) return;
      R.api(API + "/jobs/" + jobId).then(function (j) {
        cab.innerHTML = "";
        cab.appendChild(pill(j.status));
        cab.appendChild(el("b", { text: j.rotulo || j.tipo_peca || "" }));
        if (j.cliente_nome) cab.appendChild(el("span", { class: "ry-muted", text: "· " + j.cliente_nome }));
        msg.textContent = j.progresso_msg || "";
        if (j.status === "done" || j.status === "error") {
          barra.remove();
          if (j.status === "error") fim.appendChild(el("div", { class: "ry-alerta erro", html: ico("alerta") + "<span></span>" })).querySelector("span").textContent = j.erro || "Erro ao gerar.";
          if (aoTerminar) aoTerminar(j, fim);
          carregarHistorico();
          return;
        }
        setTimeout(passo, 2500);
      }).catch(function (e) {
        barra.remove();
        fim.appendChild(el("div", { class: "ry-alerta erro", html: ico("alerta") + "<span></span>" })).querySelector("span").textContent = e.message;
      });
    }
    passo();
    return function () { parar = true; };
  }
  function botoesArquivo(j) {
    var nome = (j.cliente_nome || "Cliente") + " - " + (j.rotulo || "Peca") + ".docx";
    return el("div", { class: "ry-linha" }, [
      j.tem_docx ? R.botao("Baixar .docx", "baixar", "ry-pri ry-peq", function () {
        R.baixar(API + "/jobs/" + j.id + "/download", nome).catch(function (e) { R.aviso(e.message, "erro"); });
      }) : null,
      j.drive_url ? el("a", { class: "ry-btn ry-peq", href: j.drive_url, target: "_blank", rel: "noreferrer", html: ico("nuvem") + "<span>Abrir no Drive</span>" }) : null
    ]);
  }

  /* ------------------------------------------------------------ aba 1: gerar peca */
  function montarGerar(caixa) {
    var selArea = el("select", { class: "ry-inp" }), selPeca = el("select", { class: "ry-inp" }), selVar = el("select", { class: "ry-inp" });
    var rotVar = el("span", { class: "ry-rot", text: "Tipo" });
    var campoVar = el("label", { class: "ry-campo" }, [rotVar, selVar]);
    var cliente = campoCliente();
    var drive = el("input", { class: "ry-inp", placeholder: "Cole o link da pasta do Drive com os documentos do cliente", autocomplete: "off" });
    var dados = el("textarea", { class: "ry-inp", rows: 5, placeholder: "Fatos, pedidos, datas, o que precisa constar na peça..." });
    var juris = el("input", { class: "ry-inp", placeholder: "Ex.: BPC idoso renda per capita (opcional)" });
    var anexos = campoAnexos();
    var analiseChip = el("div", { class: "ry-alerta ok", hidden: true });
    var erro = erroCaixa();
    var enviar = R.botao("Gerar peça no timbrado", "caneta", "ry-pri", gerar);
    var acomp = el("div", { class: "ry-card", hidden: true });
    var estado = { analise_id: "", dados: null, parar: null };

    caixa.appendChild(el("div", { class: "ry-card" }, [
      el("h3", { text: "Nova peça" }),
      el("p", { class: "ry-p ry-muted", style: "margin:-4px 0 14px", text: "Escolha a área e a peça da lista do agente. Sai no timbrado da Santos & Soares para a revisão da Dr. João Pedro Soares." }),
      erro,
      el("div", { class: "ry-grade ry-grade-3", style: "margin-top:4px" }, [
        R.campo("Área", selArea), R.campo("Peça", selPeca), campoVar
      ]),
      el("div", { class: "ry-grade", style: "margin-top:12px" }, [
        el("label", { class: "ry-campo" }, [el("span", { class: "ry-rot", text: "Cliente (busca no cadastro)" }), cliente.no, cliente.info]),
        R.campo("Link da pasta do Google Drive", drive),
        R.campo("Dados do caso / instruções", dados, null, true),
        R.campo("Jurisprudência a buscar", juris, "O sistema busca só decisões verificadas, nos tribunais da área.", true),
        el("div", { class: "ry-campo ry-cheio" }, [el("span", { class: "ry-rot", text: "Anexos (opcional)" }), anexos.no])
      ]),
      el("div", { style: "margin-top:12px" }, [analiseChip]),
      el("div", { class: "ry-linha ry-fim", style: "margin-top:14px" }, [enviar])
    ]));
    caixa.appendChild(acomp);

    function opcoes(sel, lista, valor) {
      sel.innerHTML = "";
      lista.forEach(function (o) { sel.appendChild(el("option", { value: o[0], text: o[1] })); });
      if (valor != null && lista.some(function (o) { return o[0] === valor; })) sel.value = valor;
    }
    function pintarPecas(pecaId, varId) {
      var a = areaPorId(estado.dados, selArea.value);
      opcoes(selPeca, ((a && a.pecas) || []).map(function (p) { return [p.id, p.nome]; }), pecaId);
      pintarVar(varId);
    }
    function pintarVar(varId) {
      var p = pecaPorId(areaPorId(estado.dados, selArea.value), selPeca.value);
      if (p && p.exige_variante) {
        campoVar.hidden = false;
        rotVar.textContent = p.rotulo_variante || "Tipo";
        opcoes(selVar, p.variantes.map(function (v) { return [v.id, v.nome]; }), varId);
      } else { campoVar.hidden = true; selVar.innerHTML = ""; }
    }
    selArea.addEventListener("change", function () { pintarPecas(); });
    selPeca.addEventListener("change", function () { pintarVar(); });

    agentes().then(function (d) {
      estado.dados = d;
      opcoes(selArea, (d.areas || []).map(function (a) { return [a.id, a.nome]; }));
      pintarPecas();
    }).catch(function (e) { mostrar(erro, "Não consegui carregar a lista de peças: " + e.message); enviar.disabled = true; });

    function gerar() {
      mostrar(erro, "");
      var nome = cliente.input.value.trim();
      var p = pecaPorId(areaPorId(estado.dados, selArea.value), selPeca.value);
      if (!p) { mostrar(erro, "Escolha a área e a peça."); return; }
      if (!nome) { mostrar(erro, "Preencha o nome do cliente."); return; }
      if (!drive.value.trim() && !dados.value.trim() && !anexos.valor().length && !estado.analise_id) {
        mostrar(erro, "Informe o link da pasta do Drive, os dados do caso ou envie anexos."); return;
      }
      if (anexos.ocupado()) { mostrar(erro, "Espere os arquivos terminarem de subir."); return; }
      enviar.disabled = true;
      var corpo = { area: selArea.value, peca: p.id, variante: p.exige_variante ? selVar.value : "",
                    cliente_nome: nome, cliente_advbox_id: cliente.id || "", drive_link: drive.value.trim(),
                    dados_caso: dados.value.trim(), jurisprudencia: juris.value.trim(), anexos: anexos.valor(),
                    analise_id: estado.analise_id || "" };
      R.api(API + "/gerar", { method: "POST", body: corpo }).then(function (j) {
        if (estado.parar) estado.parar();
        estado.parar = acompanhar(acomp, j.job_id, function (job, fim) {
          enviar.disabled = false;
          if (job.status === "done") {
            fim.appendChild(el("div", { class: "ry-alerta ok", html: ico("check") + "<span>Peça pronta para a revisão da Dr. João Pedro Soares antes do protocolo.</span>" }));
            fim.appendChild(el("div", { style: "margin-top:10px" }, [botoesArquivo(job)]));
          }
        });
        acomp.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }).catch(function (e) { enviar.disabled = false; mostrar(erro, e.message); });
    }

    /* preenchido a partir da analise: chave "PECA:variante" */
    return {
      preencher: function (op) {
        agentes().then(function (d) {
          estado.dados = d;
          var partes = String(op.chave || "").split(":");
          if (op.area) selArea.value = op.area;
          pintarPecas(partes[0], partes[1]);
          if (op.cliente != null) cliente.definir(op.cliente);
          if (op.drive != null) drive.value = op.drive;
          estado.analise_id = op.analise_id || "";
          analiseChip.hidden = !estado.analise_id;
          analiseChip.innerHTML = ico("check") + "<span></span>";
          analiseChip.querySelector("span").textContent = "A análise de documentos deste caso vai junto para o agente" +
            (op.rotulo ? " (sugestão: " + op.rotulo + ")" : "") + ".";
          var tirar = el("button", { type: "button", class: "ry-btn ry-peq", text: "Não usar" });
          tirar.addEventListener("click", function () { estado.analise_id = ""; analiseChip.hidden = true; });
          analiseChip.appendChild(tirar);
          selArea.focus();
        });
      }
    };
  }

  /* ------------------------------------------------------------ aba 2: analisar documentos */
  var STATUS_CK = { recebido: ["Recebido", "k-verde"], incompleto: ["Incompleto", "k-ambar"], faltante: ["Faltante", "k-vermelho"],
                    provavel: ["Provável (conferir)", "k-ouro"], nao_se_aplica: ["Não se aplica", "k-cinza"] };

  function montarAnalise(caixa, irParaGerar) {
    var selArea = el("select", { class: "ry-inp" }), selTipo = el("select", { class: "ry-inp" });
    var cliente = campoCliente();
    var drive = el("input", { class: "ry-inp", placeholder: "Link da pasta do Drive (opcional)", autocomplete: "off" });
    var relato = el("textarea", { class: "ry-inp", rows: 4, placeholder: "Relato do atendimento, ficha, o que o cliente contou..." });
    var anexos = campoAnexos();
    var erro = erroCaixa();
    var enviar = R.botao("Analisar documentos", "lupa", "ry-pri", analisar);
    var acomp = el("div", { class: "ry-card", hidden: true });
    var relCaixa = el("div", { style: "margin-top:12px" });
    var dados = null, parar = null;

    caixa.appendChild(el("div", { class: "ry-card" }, [
      el("h3", { text: "Análise de documentos" }),
      el("p", { class: "ry-p ry-muted", style: "margin:-4px 0 14px", text: "Confere o checklist da área (recebido, incompleto, faltante), resume os fatos, aponta riscos e sugere a peça cabível. Uso interno." }),
      erro,
      el("div", { class: "ry-grade" }, [
        R.campo("Área", selArea), R.campo("Tipo de caso", selTipo),
        el("label", { class: "ry-campo" }, [el("span", { class: "ry-rot", text: "Cliente" }), cliente.no, cliente.info]),
        R.campo("Link da pasta do Google Drive", drive),
        el("div", { class: "ry-campo ry-cheio" }, [el("span", { class: "ry-rot", text: "Documentos" }), anexos.no]),
        R.campo("Relato do caso", relato, null, true)
      ]),
      el("div", { class: "ry-linha ry-fim", style: "margin-top:14px" }, [enviar])
    ]));
    caixa.appendChild(acomp);
    caixa.appendChild(relCaixa);

    function pintarTipos() {
      var a = areaPorId(dados, selArea.value);
      selTipo.innerHTML = "";
      selTipo.appendChild(el("option", { value: "", text: "Só os documentos comuns da área" }));
      ((a && a.tipos_analise) || []).forEach(function (t) { selTipo.appendChild(el("option", { value: t.id, text: t.nome })); });
      if (a && a.tipos_analise && a.tipos_analise.length) selTipo.value = a.tipos_analise[0].id;
    }
    selArea.addEventListener("change", pintarTipos);
    agentes().then(function (d) {
      dados = d;
      (d.areas || []).forEach(function (a) { selArea.appendChild(el("option", { value: a.id, text: a.nome })); });
      pintarTipos();
    }).catch(function (e) { mostrar(erro, "Não consegui carregar as áreas: " + e.message); enviar.disabled = true; });

    function analisar() {
      mostrar(erro, "");
      var nome = cliente.input.value.trim();
      if (!nome) { mostrar(erro, "Preencha o nome do cliente."); return; }
      if (anexos.ocupado()) { mostrar(erro, "Espere os arquivos terminarem de subir."); return; }
      if (!drive.value.trim() && !anexos.valor().length && !relato.value.trim()) {
        mostrar(erro, "Envie documentos (arquivos ou link do Drive) ou escreva o relato do caso."); return;
      }
      enviar.disabled = true;
      relCaixa.innerHTML = "";
      var corpo = { area: selArea.value, tipo: selTipo.value, cliente_nome: nome, drive_link: drive.value.trim(),
                    relato: relato.value.trim(), anexos: anexos.valor() };
      R.api(API + "/analise", { method: "POST", body: corpo }).then(function (j) {
        if (parar) parar();
        parar = acompanhar(acomp, j.job_id, function (job) {
          enviar.disabled = false;
          if (job.status === "done") mostrarRelatorio(relCaixa, job, { cliente: nome, drive: drive.value.trim(), irParaGerar: irParaGerar });
        });
      }).catch(function (e) { enviar.disabled = false; mostrar(erro, e.message); });
    }
    return {};
  }

  /* relatorio da analise (usado tambem pelo historico) */
  function mostrarRelatorio(caixa, job, op) {
    caixa.innerHTML = "";
    caixa.appendChild(el("div", { class: "ry-carregando", text: "Abrindo o relatório..." }));
    R.api(API + "/analise/" + job.id).then(function (d) {
      caixa.innerHTML = "";
      var rel = d.relatorio;
      if (!rel) { caixa.appendChild(el("div", { class: "ry-alerta", html: ico("alerta") + "<span>O relatório ainda não ficou pronto.</span>" })); return; }
      var card = el("div", { class: "ry-card ry-rel" });
      card.appendChild(el("div", { class: "ry-linha", style: "justify-content:space-between" }, [
        el("h3", { style: "margin:0", text: "Relatório — " + (rel.cliente || job.cliente_nome || "") }),
        botoesArquivo({ id: job.id, tem_docx: d.tem_docx, drive_url: d.drive_url, cliente_nome: rel.cliente || job.cliente_nome, rotulo: "Analise de Documentos" })
      ]));
      var sub = el("p", { class: "ry-p ry-muted", text: (rel.area_nome || "") + (rel.tipos && rel.tipos.length ? " — " + rel.tipos.join(", ") : "") + (rel.data ? " · " + rel.data : "") });
      card.appendChild(sub);
      agentes().then(function (dd) {
        sub.textContent = (rel.area_nome || "") + (rel.tipos && rel.tipos.length ? " — " + rel.tipos.map(function (t) { return nomeTipo(dd, rel.area, t); }).join(", ") : "") + (rel.data ? " · " + rel.data : "");
      }).catch(function () {});
      (rel.avisos || []).forEach(function (a) {
        var x = el("div", { class: "ry-alerta", style: "margin-top:8px", html: ico("alerta") + "<span></span>" }); x.querySelector("span").textContent = a; card.appendChild(x);
      });

      var ac = rel.acao_sugerida || {};
      if (ac && (ac.rotulo || ac.nome || ac.peca_id)) {
        var acao = el("div", { class: "ry-card ry-acao", style: "margin-top:14px" });
        acao.appendChild(el("h3", { text: "Ação sugerida: " + (ac.rotulo || ac.nome || ac.peca_id) }));
        [["Fundamento legal", "fundamento_legal"], ["Juízo competente", "juizo_competente"], ["Urgência", "urgencia"],
         ["Justificativa", "justificativa"], ["Fora da lista do agente", "fora_da_lista"], ["Observação do sistema", "observacao_sistema"]].forEach(function (k) {
          if (ac[k[1]]) acao.appendChild(el("p", { class: "ry-p", style: "margin-top:4px" }, [el("b", { text: k[0] + ": " }), String(ac[k[1]])]));
        });
        if (ac.chave && op.irParaGerar) {
          acao.appendChild(el("div", { class: "ry-linha", style: "margin-top:12px" }, [
            R.botao("Gerar esta peça", "caneta", "ry-pri", function () {
              op.irParaGerar({ area: rel.area, chave: ac.chave, rotulo: ac.rotulo, cliente: rel.cliente || job.cliente_nome || op.cliente || "",
                               drive: op.drive || "", analise_id: job.id });
            })
          ]));
        }
        card.appendChild(acao);
      }

      card.appendChild(el("h4", { text: "Checklist da área" }));
      var tab = el("table", { class: "ry-tabela ry-tabela-cel" });
      tab.innerHTML = "<thead><tr><th>Documento</th><th>Obrigatório</th><th>Situação</th><th>Evidência / observação</th></tr></thead>";
      var tb = el("tbody");
      (rel.checklist || []).forEach(function (c) {
        var s = STATUS_CK[c.status] || [c.status, "k-cinza"];
        tb.appendChild(el("tr", {}, [
          el("td", { "data-rot": "Documento", text: c.nome }),
          el("td", { "data-rot": "Obrigatório", text: c.obrigatorio ? "sim" : "não" }),
          el("td", { "data-rot": "Situação" }, [el("span", { class: "ry-chip " + s[1], text: s[0] })]),
          el("td", { "data-rot": "Evidência", text: [c.evidencia, c.observacao].filter(Boolean).join("; ") || "–" })
        ]));
      });
      tab.appendChild(tb);
      card.appendChild(el("div", { class: "ry-rolar" }, [tab]));

      if ((rel.documentos_recebidos || []).length) {
        card.appendChild(el("h4", { text: "Documentos recebidos" }));
        card.appendChild(el("ul", {}, rel.documentos_recebidos.map(function (x) {
          return el("li", { text: [x.arquivo, x.tipo, x.o_que_prova, x.datas_valores, x.observacao].filter(Boolean).join(" — ") });
        })));
      }
      if (rel.resumo_fatos) { card.appendChild(el("h4", { text: "Resumo dos fatos" })); card.appendChild(el("p", { class: "ry-p", style: "white-space:pre-wrap", text: rel.resumo_fatos })); }
      if ((rel.linha_do_tempo || []).length) {
        card.appendChild(el("h4", { text: "Linha do tempo" }));
        card.appendChild(el("ul", {}, rel.linha_do_tempo.map(function (f) { return el("li", { text: [f.data, f.fato, f.fonte ? "(" + f.fonte + ")" : ""].filter(Boolean).join(" — ") }); })));
      }
      if ((rel.pontos_de_risco || []).length) {
        card.appendChild(el("h4", { text: "Pontos de risco" }));
        card.appendChild(el("ul", {}, rel.pontos_de_risco.map(function (r) {
          return el("li", { text: (r.risco || "") + (r.gravidade ? " (gravidade " + r.gravidade + ")" : "") + (r.como_mitigar ? ". Como mitigar: " + r.como_mitigar : "") });
        })));
      }
      if ((rel.perguntas_ao_cliente || []).length) { card.appendChild(el("h4", { text: "Perguntas ao cliente" })); card.appendChild(el("ol", {}, rel.perguntas_ao_cliente.map(function (q) { return el("li", { text: String(q) }); }))); }
      if ((rel.proximos_passos || []).length) { card.appendChild(el("h4", { text: "Próximos passos" })); card.appendChild(el("ol", {}, rel.proximos_passos.map(function (q) { return el("li", { text: String(q) }); }))); }
      card.appendChild(el("p", { class: "ry-p ry-muted", style: "margin-top:16px", text: "Relatório de uso interno, para a revisão da Dr. João Pedro Silveira Soares. Não enviar ao cliente sem revisão." }));
      caixa.appendChild(card);
      card.scrollIntoView({ behavior: "smooth", block: "start" });
    }).catch(function (e) {
      caixa.innerHTML = "";
      var x = el("div", { class: "ry-alerta erro", html: ico("alerta") + "<span></span>" }); x.querySelector("span").textContent = e.message; caixa.appendChild(x);
    });
  }

  /* ------------------------------------------------------------ historico */
  /* "ANALISE:previdenciario:bpc_loas" -> "Análise de documentos — Previdenciário — BPC/LOAS" (nomes da lista de agentes) */
  function nomeTipo(dados, areaId, tipoId) {
    var a = areaPorId(dados || {}, areaId);
    var t = ((a && a.tipos_analise) || []).filter(function (x) { return x.id === tipoId; })[0];
    return t ? t.nome : tipoId;
  }
  function rotuloBonito(it, dados) {
    var t = String(it.tipo_peca || "");
    if (!it.analise || t.indexOf("ANALISE:") !== 0 || !dados) return it.rotulo || t;
    var p = t.split(":"), a = areaPorId(dados, p[1]);
    return ["Análise de documentos", a ? a.nome : p[1], p[2] ? nomeTipo(dados, p[1], p[2]) : ""].filter(Boolean).join(" — ");
  }
  function carregarHistorico() {
    var h = ui.hist;
    if (!h) return;
    Promise.all([R.api(API + "/historico?limit=30"), agentes().catch(function () { return null; })]).then(function (res) {
      var j = res[0], dados = res[1];
      h.innerHTML = "";
      var itens = j.items || [];
      if (!itens.length) { h.appendChild(el("p", { class: "ry-p ry-muted", text: "Nenhuma peça ainda." })); return; }
      itens.forEach(function (it) {
        var linha = el("div", { class: "ry-hist-item" }, [
          el("b", { text: it.cliente_nome || "Sem cliente" }),
          el("div", { class: "ry-rotulo", text: rotuloBonito(it, dados) }),
          el("div", { class: "ry-linha" }, [
            pill(it.status),
            it.tem_docx ? R.botao("Baixar", "baixar", "ry-peq", function () {
              R.baixar(API + "/jobs/" + it.id + "/download", (it.cliente_nome || "Cliente") + " - " + (it.rotulo || "Peca") + ".docx").catch(function (e) { R.aviso(e.message, "erro"); });
            }) : null,
            it.drive_url ? el("a", { class: "ry-btn ry-peq", href: it.drive_url, target: "_blank", rel: "noreferrer", html: ico("nuvem") + "<span>Drive</span>" }) : null,
            it.analise && it.status === "done" ? R.botao("Ver relatório", "lupa", "ry-peq", function () {
              trocarAba("analise");
              mostrarRelatorio(ui.relHist, it, { cliente: it.cliente_nome, irParaGerar: ui.irParaGerar });
            }) : null
          ])
        ]);
        h.appendChild(linha);
      });
    }).catch(function () {});
  }

  /* ------------------------------------------------------------ montagem */
  function trocarAba(id) {
    ui.abaAtual = id;
    ui.abas.querySelectorAll(".ry-aba").forEach(function (b) { b.setAttribute("aria-selected", String(b.getAttribute("data-aba") === id)); });
    ui.painelGerar.hidden = id !== "gerar";
    ui.painelAnalise.hidden = id !== "analise";
  }
  function construir() {
    raiz = el("div", { "data-esc-peca-agentes": "1" });
    ui.abas = el("div", { class: "ry-abas", role: "tablist", "aria-label": "Gerar peça ou analisar documentos" });
    [["gerar", "Gerar peça", "caneta"], ["analise", "Analisar documentos", "lupa"]].forEach(function (a) {
      var b = el("button", { type: "button", class: "ry-aba", role: "tab", "data-aba": a[0], html: ico(a[2]) + "<span></span>",
                              on: { click: function () { trocarAba(a[0]); } } });
      b.querySelector("span").textContent = a[1];
      ui.abas.appendChild(b);
    });
    ui.painelGerar = el("div", { role: "tabpanel" });
    ui.painelAnalise = el("div", { role: "tabpanel" });
    ui.relHist = el("div");
    ui.hist = el("div");
    var gerar = montarGerar(ui.painelGerar);
    ui.irParaGerar = function (op) { trocarAba("gerar"); gerar.preencher(op); ui.painelGerar.scrollIntoView({ behavior: "smooth", block: "start" }); };
    montarAnalise(ui.painelAnalise, ui.irParaGerar);
    ui.painelAnalise.appendChild(ui.relHist);
    raiz.appendChild(el("div", { class: "ry-peca-topo" }, [ui.abas]));
    raiz.appendChild(el("div", { class: "ry-peca" }, [
      el("div", {}, [ui.painelGerar, ui.painelAnalise]),
      el("aside", { class: "ry-card" }, [
        el("div", { class: "ry-linha", style: "justify-content:space-between" }, [
          el("h3", { style: "margin:0", text: "Histórico" }),
          el("button", { type: "button", class: "ry-icobtn", title: "Atualizar", "aria-label": "Atualizar o histórico", html: ico("atualizar", 16), on: { click: carregarHistorico } })
        ]),
        el("p", { class: "ry-p ry-muted", style: "margin:2px 0 6px", text: "Peças e análises mais recentes." }),
        ui.hist
      ])
    ]));
    trocarAba("gerar");
  }

  function cuidar() {
    var naRota = location.pathname === ROTA;
    if (!naRota) { if (raiz && raiz.isConnected) raiz.remove(); return; }
    var form = null;
    var forms = document.querySelectorAll(".content form.panel");
    for (var i = 0; i < forms.length; i++) {
      var h = forms[i].querySelector("h2");
      if (h && /Nova pe/.test(h.textContent || "")) { form = forms[i]; break; }
    }
    var antiga = form ? form.closest(".row") : document.querySelector("[data-esc-peca-antiga]");
    if (!antiga || !antiga.isConnected) { if (raiz && raiz.isConnected) raiz.remove(); return; }
    if (!antiga.hasAttribute("data-esc-peca-antiga")) antiga.setAttribute("data-esc-peca-antiga", "1");
    if (!raiz) construir();
    if (antiga.nextElementSibling !== raiz) {
      antiga.insertAdjacentElement("afterend", raiz);
      carregarHistorico();
    }
  }
  R.vigiar(cuidar);
  window.ESCPecaAgentes = { abrirGerar: function (op) { if (ui.irParaGerar) ui.irParaGerar(op || {}); } };
})();
