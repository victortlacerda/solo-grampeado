// Interface do solo grampeado: formulário a partir do esquema do servidor, croquis ao vivo e execução.
"use strict";
let ESQ = null, PROG = "", grupoAtivo = "", timer = null, nLog = 0, poll = null;
const $ = (s) => document.querySelector(s);
const el = (tag, attrs = {}, ...filhos) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null) e.setAttribute(k, v);
  }
  for (const f of filhos) if (f !== null && f !== undefined) e.append(f.nodeType ? f : document.createTextNode(f));
  return e;
};
const num = (v, d = 0) => { const x = parseFloat(String(v).replace(",", ".")); return isFinite(x) ? x : d; };
const br = (x, n = 2) => (x === null || x === undefined || x === "") ? "—" :
  Number(x).toLocaleString("pt-BR", { minimumFractionDigits: n, maximumFractionDigits: n });
const lista = (v) => String(v).includes(";") ? String(v).split(";").map((s) => s.trim()).filter(Boolean)
  : String(v).replace(/,/g, " ").split(/\s+/).filter(Boolean);
const listaNum = (v) => lista(v).map((s) => parseFloat(s.replace(",", "."))).filter((x) => isFinite(x));

async function api(url, corpo) {
  const r = await fetch(url, corpo === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo) });
  return r.json();
}

// ------------------------------------------------------------------ formulário
// lista com opções conhecidas: caixas de marcar (+ "outros valores" digitados, quando a lista aceita números livres)
function campoMulti(c, valor) {
  const itens = lista(Array.isArray(valor) ? valor.join(", ") : valor ?? "");
  const mesmo = (a, b) => String(a).toLowerCase() === String(b).toLowerCase()
    || (isFinite(num(a, NaN)) && num(a, NaN) === num(b, NaN));
  const oculto = el("input", { id: "f_" + c.k, type: "hidden", value: itens.join(", ") });
  const caixas = c.opcoes.map((o) => {
    const cb = el("input", { type: "checkbox", value: o });
    cb.checked = itens.some((v) => mesmo(v, o));
    return cb;
  });
  const extras = itens.filter((v) => !c.opcoes.some((o) => mesmo(v, o)));
  const outros = c.livre ? el("input", { type: "text", class: "outros", placeholder: "outros valores",
    value: extras.join(", ") }) : null;
  const atualizar = () => {
    oculto.value = [...caixas.filter((x) => x.checked).map((x) => x.value), ...(outros ? lista(outros.value) : [])].join(", ");
    agendar();
  };
  caixas.forEach((x) => x.addEventListener("change", atualizar));
  if (outros) outros.addEventListener("input", atualizar);
  const grupo = el("div", { class: "multi" }, ...caixas.map((x) => el("label", { class: "marca" }, x, " " + x.value)),
    outros, oculto);
  grupo.addEventListener("focusin", () => { grupoAtivo = c.g; desenhar(); });
  return el("div", { class: "campo largo", "data-k": c.k }, el("label", {}, c.rot), grupo, el("span", { class: "un" }, c.un || ""),
    c.aviso ? el("div", { class: "aviso campo-aviso" }, c.aviso) : null,
    c.ajuda ? el("div", { class: "ajuda" }, c.ajuda) : null);
}

function campoHTML(c, valor) {
  if (c.tipo === "lista" && c.opcoes) return campoMulti(c, valor);
  let inp;
  if (c.tipo === "opcao") {
    inp = el("select", { id: "f_" + c.k });
    for (const o of c.opcoes) inp.append(el("option", { value: o }, (c.rotulos && c.rotulos[o]) || o));
    inp.value = valor;
  } else {
    inp = el("input", { id: "f_" + c.k, type: c.k.includes("senha") ? "password" : "text", value: valor ?? "" });
  }
  inp.addEventListener("input", agendar);
  inp.addEventListener("change", agendar);
  inp.addEventListener("focus", () => { grupoAtivo = c.g; desenhar(); });
  const largo = ["txt", "lista"].includes(c.tipo) && String(valor ?? "").length > 18;
  return el("div", { class: "campo" + (largo ? " largo" : ""), "data-k": c.k },
    el("label", { for: "f_" + c.k }, c.rot), inp, el("span", { class: "un" }, c.un || ""),
    c.aviso ? el("div", { class: "aviso campo-aviso" }, c.aviso) : null,
    c.ajuda ? el("div", { class: "ajuda" }, c.ajuda) : null);
}

function tabelaCamadas(cams) {
  const cols = ESQ.camada_colunas;
  const t = el("table", { class: "tab", id: "tab-camadas" });
  t.append(el("tr", {}, ...cols.map((c) => el("th", {}, c.rot + (c.un ? ` (${c.un})` : ""))), el("th", {}, "Remover")));
  for (const cm of cams) t.append(linhaCamada(cm));
  const add = el("button", { class: "sec peq", onclick: (e) => { e.preventDefault();
    const ult = coletarCamadas().slice(-1)[0] || {};
    t.append(linhaCamada({ ...ult, nome: "Nova camada", espessura: 3 })); agendar(); } }, "+ camada");
  return el("div", { class: "tabela-camadas" }, t, el("p", {}, add,
    " A última camada continua até o fundo do modelo. E em branco: estimado pelo N_SPT conforme o tipo de solo."));
}

function linhaCamada(cm) {
  const tr = el("tr", { class: "camada" });
  for (const c of ESQ.camada_colunas) {
    let inp;
    if (c.k === "tipo") {
      inp = el("select", { "data-k": c.k });
      for (const o of ESQ.tipos_solo) inp.append(el("option", { value: o }, o));
      inp.value = cm.tipo || "silte";
    } else inp = el("input", { "data-k": c.k, value: cm[c.k] ?? "", size: c.k === "nome" ? 18 : 5,
                               title: cm[c.k] ?? "" });
    inp.addEventListener("input", agendar);
    inp.addEventListener("focus", () => { grupoAtivo = "solo"; desenhar(); });
    tr.append(el("td", {}, inp));
  }
  tr.append(el("td", {}, el("button", { class: "sec peq", title: "remover", onclick: (e) => { e.preventDefault();
    if (document.querySelectorAll("tr.camada").length > 1) { tr.remove(); agendar(); } } }, "×")));
  return tr;
}

// planilha .xlsx escolhida pelo usuário, em base64, para o servidor ler
const base64 = (arq) => new Promise((ok, falha) => { const l = new FileReader(); l.onload = () => ok(l.result.split(",")[1] || ""); l.onerror = () => falha(l.error); l.readAsDataURL(arq); });

function tabelaSondagem(son) {
  const t = el("table", { class: "tab", id: "tab-sondagem" });
  t.append(el("tr", {}, el("th", {}, "Profundidade (m)"), el("th", {}, "N_SPT"), el("th", {}, "Remover")));
  const linha = (s) => {
    const tr = el("tr", { class: "spt" }, el("td", {}, el("input", { "data-k": "prof", value: s.prof ?? "" })),
      el("td", {}, el("input", { "data-k": "N", value: s.N ?? "" })));
    tr.append(el("td", {}, el("button", { class: "sec peq", onclick: (e) => { e.preventDefault(); tr.remove(); agendar(); } }, "×")));
    tr.querySelectorAll("input").forEach((i) => i.addEventListener("input", agendar));
    return tr;
  };
  for (const s of son) t.append(linha(s));
  const add = el("button", { class: "sec peq", onclick: (e) => { e.preventDefault(); t.append(linha({})); } }, "+ ensaio");
  const aviso = el("p", { class: "dica", id: "aviso-planilha", role: "status" });
  const usar = (s) => {
    if (t.querySelector("tr.spt") && !confirm("Trocar a sondagem que está na tela pela da planilha?")) return;
    t.querySelectorAll("tr.spt").forEach((tr) => tr.remove());
    s.pontos.forEach((p) => t.append(linha({ prof: String(p.prof).replace(".", ","), N: String(p.N).replace(".", ",") })));
    aviso.className = "ok"; aviso.textContent = `Sondagem ${s.nome} importada: ${s.pontos.length} valores de N_SPT.` +
      ([...document.querySelectorAll("tr.camada [data-k=NSPT]")].some((i) => i.value.trim()) ? " Nas camadas com N_SPT médio preenchido (seção 3), o E é estimado por esse N, não pela sondagem." : ""); agendar();
  };
  const arq = el("input", { type: "file", id: "arq-planilha", accept: ".xlsx", hidden: "", onchange: async () => {
    if (!arq.files[0]) return;
    let r; try { r = await api("/api/ler_spt", { arquivo: await base64(arq.files[0]) }); } catch (e) { r = { erro: "Sem resposta do programa. A janela preta ainda está aberta?" }; }
    arq.value = "";
    if (r.erro) { aviso.className = "nok"; aviso.textContent = r.erro; return; }
    if (r.ensaios.length === 1) return usar(r.ensaios[0]);
    aviso.className = "dica"; aviso.textContent = "A planilha tem mais de uma sondagem. Qual usar? ";
    r.ensaios.forEach((s) => aviso.append(el("button", { class: "sec peq", onclick: (e) => { e.preventDefault(); usar(s); } }, s.nome), " "));
  } });
  const planilha = el("p", {}, el("a", { class: "botao-link", href: "/api/planilha_padrao_SPT.xlsx", download: "" }, "Baixar planilha padrão (.xlsx)"), " ",
    el("button", { class: "sec peq", id: "importar-planilha", onclick: (e) => { e.preventDefault(); arq.click(); } }, "Importar planilha (.xlsx)"), arq);
  return el("div", {}, planilha, aviso, t, el("p", {}, add, " Uma linha por metro de sondagem (N dos 30 cm finais). Deixe vazio para usar o N de cada camada."));
}

let abaAtiva = "modelo";
const MODOS_UI = [
  ["triagem", "1. Só triagem", "Cálculo manual (cunhas e Bishop com os grampos, deslizamento, paramento) de todas as combinações de arranjo. Não abre o programa."],
  ["unica", "2. Programa sem otimizador", "Você monta um arranjo de grampos e o PROG calcula só ele. Sem correção nem ranking."],
  ["otimizador", "3. Programa com otimizador", "Triagem de todas as combinações; as melhores vão ao PROG, as reprovadas voltam corrigidas e sai o ranking."],
];
function modoAtual() {
  const v = ($("#f_modo") || {}).value;
  return Object.keys(ESQ.modos).find((k) => ESQ.modos[k] === v) || "otimizador";
}
function nomeProg() { return ({ plaxis: "PLAXIS 2D", slide: "Slide", geo5: "GEO5 2024" })[PROG] || PROG; }
function escolherModo(k) {
  const s = $("#f_modo");
  s.value = ESQ.modos[k];
  s.dispatchEvent(new Event("change"));
}
function mostrarAba(aba) {
  const modo = modoAtual(), unica = modo === "unica";
  if (aba === "otimizador" && unica) aba = "modelo";
  abaAtiva = aba;
  document.querySelectorAll(".modos button").forEach((b) => b.classList.toggle("ativa", b.dataset.modo === modo));
  document.querySelectorAll(".abas button").forEach((b) => {
    b.classList.toggle("ativa", b.dataset.aba === aba);
    if (b.dataset.aba === "otimizador") {
      b.disabled = unica;
      b.textContent = modo === "otimizador" ? "Arranjos e otimizador" : "Arranjos da triagem";
      b.title = unica ? "No modo programa sem otimizador o arranjo é montado na aba Modelo (seção 6)." : "";
    }
  });
  document.querySelectorAll("#formulario .grupo").forEach((d) => { d.hidden = d.dataset.aba !== aba; });
  const campoModo = document.querySelector('.campo[data-k="modo"]');
  if (campoModo) campoModo.hidden = true;     // escolhido nos botões de modo acima das abas
  const prog = nomeProg();
  $("#txt-calc").textContent = {
    triagem: "Só triagem: calcula à mão (cunhas planas e Bishop com os grampos, deslizamento, paramento e deslocamento " +
      "estimado) todos os arranjos da aba Arranjos da triagem e gera a memória, sem abrir o programa (cerca de 5 s por arranjo).",
    unica: `Programa sem otimizador: calcula à mão e no ${prog} o arranjo montado na seção 6 e gera a memória com o ` +
      "resultado (FS de cada método, superfície crítica, prints" + (PROG === "plaxis" ? ", deslocamento do paramento e força nos grampos" : "") +
      "). Nada é corrigido.",
    otimizador: `Programa com otimizador: faz a triagem, leva os melhores arranjos ao ${prog}, corrige os reprovados ` +
      "nas rodadas seguintes (grampos mais longos ou mais próximos) e gera a memória com o ranking (mais econômico, equilibrado, mais conservador).",
  }[modo];
  $("#bt-rodar").textContent = { triagem: "Calcular (só triagem)", unica: `Rodar no ${prog} (arranjo único)`,
    otimizador: `Rodar no ${prog} com otimizador` }[modo];
  $("#bloco-plaxis").style.visibility = modo === "triagem" ? "hidden" : "";
  if (aba === "otimizador") grupoAtivo = "variar";
  desenhar();
}

function montarFormulario(proj) {
  const f = $("#formulario");
  f.innerHTML = "";
  const modos = el("div", { class: "modos" }, ...MODOS_UI.map(([k, tit, txt]) =>
    el("button", { class: "modo", "data-modo": k, onclick: (e) => { e.preventDefault(); escolherModo(k); } },
      el("b", {}, tit), el("span", {}, txt.replace("PROG", nomeProg())))));
  const abas = el("div", { class: "abas" },
    el("button", { class: "aba", "data-aba": "modelo", onclick: (e) => { e.preventDefault(); mostrarAba("modelo"); } }, "Modelo"),
    el("button", { class: "aba", "data-aba": "otimizador", onclick: (e) => { e.preventDefault(); mostrarAba("otimizador"); } },
      "Arranjos e otimizador"));
  f.append(abas);
  $("#modos-calc").innerHTML = ""; $("#modos-calc").append(modos);
  const cc = $("#campos-calc"); cc.innerHTML = "";     // modo e memória: na seção Calcular, acima do botão
  for (const c of ESQ.campos.filter((c) => c.g === "calcular")) cc.append(campoHTML(c, proj[c.k] ?? c.padrao));
  ESQ.grupos.forEach((g, i) => {
    const corpo = el("div", { class: "corpo" }, el("p", { class: "texto-grupo" }, g.texto));
    if (g.id === "solo") corpo.append(tabelaCamadas(proj.camadas || []));
    else if (g.id === "sondagem") corpo.append(tabelaSondagem(proj.sondagem || []));
    for (const c of ESQ.campos.filter((c) => c.g === g.id)) corpo.append(campoHTML(c, proj[c.k] ?? c.padrao));
    const det = el("details", { class: "grupo", "data-g": g.id, "data-aba": g.aba || "modelo" }, el("summary", {}, g.titulo), corpo);
    if (i < 11) det.open = true;
    det.addEventListener("toggle", () => { if (det.open) { grupoAtivo = g.id; desenhar(); } });
    f.append(det);
  });
  Terrenos.seletor($("#f_terreno_tipo"), agendar);
  condicionais();
  mostrarAba(abaAtiva);
}

function coletarCamadas() {
  return [...document.querySelectorAll("tr.camada")].map((tr) => {
    const o = {};
    tr.querySelectorAll("[data-k]").forEach((i) => { o[i.dataset.k] = i.value; });
    return o;
  });
}

function coletar() {
  const p = { programa: PROG };
  for (const c of ESQ.campos) { const i = $("#f_" + c.k); if (i) p[c.k] = i.value; }
  p.camadas = coletarCamadas();
  p.sondagem = [...document.querySelectorAll("tr.spt")].map((tr) => ({
    prof: tr.querySelector("[data-k=prof]").value, N: tr.querySelector("[data-k=N]").value })).filter((s) => s.prof !== "");
  return p;
}

// campos que só valem com certa opção (ex.: cordoalha × barra) somem quando não se aplicam
function condicionais() {
  // em cadeia: um campo some quando o campo de que ele depende tem outro valor OU está escondido
  // (ex.: um campo some quando a opção de que ele depende está escondida)
  for (let passo = 0; passo < 4; passo++) {
    for (const c of ESQ.campos) {
      if (!c.se && !c.se_pos) continue;
      const ok = Object.entries(c.se || {}).every(([k, vs]) => {
        const i = $("#f_" + k); if (!i) return true;
        const dono = document.querySelector(`.campo[data-k="${k}"]`);
        return vs.includes(i.value) && !(dono && dono.hidden);
      });
      let okPos = true;
      if (c.se_pos) { const i = $("#f_" + c.se_pos); okPos = !i || num(i.value, 0) > 0; }
      const d = document.querySelector(`.campo[data-k="${c.k}"]`);
      if (d) d.hidden = !(ok && okPos);
    }
  }
}

function agendar() {
  condicionais();
  if ($(".modos")) mostrarAba(abaAtiva);
  clearTimeout(timer);
  timer = setTimeout(async () => {
    desenhar();
    const r = await api("/api/derivados", coletar());
    $("#erros").innerHTML = "";
    for (const e of r.erros || []) $("#erros").append(el("div", { class: "e" }, "• " + e));
    const d = $("#derivados");
    d.innerHTML = "";
    for (const a of r.adotados || []) {
      const v = typeof a.valor === "number" ? br(a.valor, Math.abs(a.valor) >= 1000 ? 0 : 3) : a.valor;
      d.append(el("div", { class: "d" }, el("b", {}, a.rot + ": "), `${v} ${a.un || ""}`, el("div", { class: "conta" }, a.conta)));
    }
  }, 350);
}

// ------------------------------------------------------------------ croquis
const CORES = ["#f3e9d2", "#e6d5b8", "#cdbb9a", "#b8a682", "#a3926c", "#8f7f5c"];
const AZUL = "#1566d1", VERM = "#d62828", VERDE = "#2e9e5b", REALCE = "#ffb300";

// arranjo com o 1.º valor de cada lista (L/H, S, φ, i), igual a grampo/entrada.py (linhas, L_de) e geometria.py
function exemplo(p) {
  const unica = p.modo === ESQ.modos.unica;
  const H = num(p.H, 8), passo = num(p.passo_L, 0.5);
  const L = unica ? num(p.L_unico, 8) : Math.ceil((listaNum(p.v_LH)[0] || 1) * H / passo - 1e-9) * passo;
  const z1 = num(p.z1, 1), zf = num(p.z_fundo, 1), livre = H - z1 - zf;
  const porN = p.linhas_modo === "número de linhas informado";
  const nInf = Math.max(2, Math.round(unica ? num(p.n_unico, 5) : listaNum(p.v_n)[0] || 5));
  const Sv = porN ? Math.ceil(livre / (nInf - 1) * 1e4 - 1e-6) / 1e4 : unica ? num(p.Sv_unico, 1.5) : listaNum(p.v_S)[0] || 1.5;
  const Sh = unica ? num(p.Sh_unico, 1.5) : porN ? listaNum(p.v_Sh)[0] || 1.5 : Sv;
  const d = unica ? num(p.d_unico, 25) : listaNum(p.v_d)[0] || 25, i = unica ? num(p.i_unico, 15) : listaNum(p.v_i)[0] || 15;
  const n = livre > 0 ? Math.ceil(livre / Sv - 1e-9) + 1 : 1, sv = n > 1 ? livre / (n - 1) : Sv;
  const zs = Array.from({ length: n }, (_, k) => z1 + k * sv);
  const tb = Math.tan(num(p.beta_face, 0) * Math.PI / 180), xc = H * tb, ia = i * Math.PI / 180;
  const grampos = zs.map((z) => { const x0 = (H - z) * tb, y0 = -z; return [[x0, y0], [x0 + L * Math.cos(ia), y0 - L * Math.sin(ia)]]; });
  return { H, L, Sv, Sh, sv, d, i, n, zs, xc, grampos, cams: coletarCamadas() };
}

function desenhar() {
  if (!ESQ) return;
  const p = coletar();
  const ex = exemplo(p);
  const cr = grampoSVG(p, ex);
  Cotas.desenhar($("#croqui-corte"), cr.svg, cr.cotas);
  desenhar3D(p, ex);
  const txt = {
    geometria: "Em destaque: altura H, face, talude acima da crista e a faixa da sobrecarga.",
    agua: "Em destaque: NA (horizontal no fundo da escavação, reta até a crista, horizontal atrás).",
    solo: "Camadas na ordem da tabela, a partir da cota da crista; a última vai até o fundo.",
    grampos: "Em destaque: os grampos (linhas de z1 a H − z_fundo).",
    paramento: "Em destaque: o paramento de concreto projetado.",
    variar: "O otimizador testa todas as combinações das listas.",
    manual: "Retângulo tracejado: grelha de centros do cálculo manual" + (PROG === "slide" ? " (e do Slide)." : "."),
    contorno: "Retângulo: contorno do modelo (frente, atrás da ponta do grampo mais longo e fundo, em múltiplos de H).",
  };
  $("#legenda-croqui").textContent = (txt[grupoAtivo] || "") +
    (p.modo === ESQ.modos.unica ? " Arranjo" : " Exemplo (1.º valor de cada lista da aba Arranjos)") +
    `: ${ex.n} linhas, L = ${br(ex.L, 2)} m, S_v' = ${br(ex.sv, 2)} m × S_h = ${br(ex.Sh, 2)} m, φ${br(ex.d, 0)} mm, i = ${br(ex.i, 0)}°.`;
}

// vista 3D do arranjo (vista3d.js): trecho de 5 fileiras de grampos fora do plano
function desenhar3D(p, ex) {
  const H = ex.H, xc = ex.xc, xp = Math.max(...ex.grampos.map((g) => g[1][0]), xc);
  const xmin = -0.6 * H, xmax = xp + 0.4 * H;
  const terreno = [[xmin, -H], [0, -H], [xc, 0], ...Terrenos.perfil(p, xc, xmax)];
  const ytopo = Math.max(...terreno.map((q) => q[1]));
  const fundo = Math.min(-H - 0.25 * H, ...ex.grampos.map((g) => g[1][1] - 0.5));
  let z = 0;
  const camadas = ex.cams.map((c, k) => {
    const e = num(c.espessura, 1), o = { yTopo: k ? -z : ytopo + 1, yBase: k === ex.cams.length - 1 ? fundo : -(z + e),
      cor: CORES[k % CORES.length] };
    z += e; return o;
  });
  Vista3D.desenhar($("#croqui-3d"), { terreno, fundo, camadas, paramento: [[0, -H], [xc, 0]],
    elementos: ex.grampos.map((g) => ({ p1: g[0], p2: g[1] })), espacamento: ex.Sh, colunas: 5,
    cotas: `${ex.n} linhas × 5 colunas mostradas · S_v' = ${br(ex.sv, 2)} m · S_h = ${br(ex.Sh, 2)} m · L = ${br(ex.L, 2)} m` });
}

function grampoSVG(p, ex) {
  const H = ex.H, xc = ex.xc, cotas = [];
  const kf = num(p.k_frente, 2), kt = num(p.k_tras, 2), kb = num(p.k_fundo, 1.5);
  const xp = Math.max(...ex.grampos.map((g) => g[1][0]), xc);
  const xmin = -kf * H, xmax = xp + kt * H, ymin = -(H + kb * H);
  const grFull = p.grelha_modo === "personalizada";
  const gx1 = grFull ? num(p.grelha_x1_H, -1.5) * H : -1.5 * H, gx2 = xc + (grFull ? num(p.grelha_x2_H, 1) : 1) * H;
  const gy1 = (grFull ? num(p.grelha_y1_H, 0) : 0) * H, gy2 = (grFull ? num(p.grelha_y2_H, 2) : 2) * H;
  // terreno: fundo da escavação, face e o tipo escolhido atrás da crista (terrenos.js, par de grampo/terreno.py)
  const terreno = [[xmin, -H], [0, -H], [xc, 0], ...Terrenos.perfil(p, xc, xmax)];
  const ytopo = Math.max(...terreno.map((q) => q[1]));
  const ymax = Math.max(gy2, ytopo + 0.15 * H) + 0.5;
  const W = 480, esc = W / (xmax - xmin), Hpx = (ymax - ymin) * esc;
  const X = (x) => (x - xmin) * esc, Y = (y) => (ymax - y) * esc;
  const yT = (x) => { for (let k = 0; k < terreno.length - 1; k++) { const [x0, y0] = terreno[k], [x1, y1] = terreno[k + 1];
    if (x >= x0 && x <= x1 && x1 > x0) return y0 + (y1 - y0) * (x - x0) / (x1 - x0); } return terreno[terreno.length - 1][1]; };
  let s = `<svg viewBox="0 0 ${W} ${Hpx}" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Times New Roman" font-size="11">`;
  s += `<defs><clipPath id="solo"><polygon points="${[[xmin, ymin], ...terreno, [xmax, ymin]].map(([x, y]) => X(x) + "," + Y(y)).join(" ")}"/></clipPath>`;
  s += `<marker id="seta" viewBox="0 0 6 6" refX="3" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0,0 L6,0 L3,6 z" fill="${VERM}"/></marker></defs>`;
  let z = 0;
  ex.cams.forEach((c, k) => {
    const e = num(c.espessura, 1), yt = k ? -z : ytopo, yb = k === ex.cams.length - 1 ? ymin : Math.max(-(z + e), ymin);
    if (yt > ymin) {
      s += `<rect clip-path="url(#solo)" x="${X(xmin)}" y="${Y(yt)}" width="${X(xmax) - X(xmin)}" height="${Y(yb) - Y(yt)}" fill="${CORES[k % CORES.length]}" stroke="#8a7a5a" stroke-width="0.4"/>`;
      s += `<text x="${X(xmax) - 3}" y="${Y(Math.min(-z, 0)) + 12}" text-anchor="end" font-size="9.5" fill="${grupoAtivo === "solo" ? "#b26b00" : "#333"}">${c.nome || ""}</text>`;
    }
    z += e;
  });
  const corT = grupoAtivo === "geometria" ? REALCE : "#111";
  s += `<polyline points="${terreno.map(([x, y]) => X(x) + "," + Y(y)).join(" ")}" fill="none" stroke="${corT}" stroke-width="1.6"/>`;
  // paramento
  const corP = grupoAtivo === "paramento" ? REALCE : "#333";
  s += `<line x1="${X(0)}" y1="${Y(-H)}" x2="${X(xc)}" y2="${Y(0)}" stroke="${corP}" stroke-width="${grupoAtivo === "paramento" ? 5 : 3.5}"/>`;
  // grampos
  const corG = grupoAtivo === "grampos" || grupoAtivo === "variar" ? REALCE : "#c2185b";
  ex.grampos.forEach(([a, b], k) => {
    s += `<line x1="${X(a[0])}" y1="${Y(a[1])}" x2="${X(b[0])}" y2="${Y(b[1])}" stroke="${corG}" stroke-width="1.6"/>`;
    s += `<rect x="${X(a[0]) - 3}" y="${Y(a[1]) - 3}" width="6" height="6" fill="#333"/>`;
    s += `<text x="${X(b[0]) + 3}" y="${Y(b[1]) + 3}" font-size="9" fill="${corG}">G${k + 1}</text>`;
  });
  // NA
  if (p.na_modo === "com NA") {
    const ype = -(H + num(p.zw_pe, 0)), ycr = -num(p.zw_crista, 0);
    const corA = grupoAtivo === "agua" ? REALCE : AZUL;
    s += `<polyline points="${[[xmin, ype], [0, ype], [xc, ycr], [xmax, ycr]].map(([x, y]) => X(x) + "," + Y(y)).join(" ")}" fill="none" stroke="${corA}" stroke-width="1.4" stroke-dasharray="6 3"/>`;
    s += `<text x="${X(xmax) - 30}" y="${Y(ycr) - 4}" fill="${AZUL}">NA</text>`;
  }
  // sobrecarga
  const q = num(p.q, 0);
  if (q > 0) {
    const x1 = xc + num(p.q_x1, 0), x2 = Math.min(xc + num(p.q_x2, 0), xmax), cor = grupoAtivo === "geometria" ? REALCE : VERM;
    for (let k = 0; k <= 6; k++) { const xx = x1 + (x2 - x1) * k / 6, yy = yT(xx);
      s += `<line x1="${X(xx)}" y1="${Y(yy) - 16}" x2="${X(xx)}" y2="${Y(yy) - 2}" stroke="${cor}" stroke-width="1.2" marker-end="url(#seta)"/>`; }
    cotas.push({ campo: "q", x: X((x1 + x2) / 2), y: Y(yT((x1 + x2) / 2)) - 26, rot: "q =", un: "kPa" });
  }
  // grelha de centros
  const corR = grupoAtivo === "manual" ? REALCE : "#9467bd";
  s += `<rect x="${X(gx1)}" y="${Y(gy2)}" width="${X(gx2) - X(gx1)}" height="${Y(gy1) - Y(gy2)}" fill="none" stroke="${corR}" stroke-dasharray="4 3" stroke-width="1"/>`;
  s += `<text x="${X(gx1) + 3}" y="${Y(gy2) + 12}" fill="${corR}" font-size="9.5">grelha de centros</text>`;
  // contorno e cotas
  const corC = grupoAtivo === "contorno" ? REALCE : "#555";
  s += `<polyline points="${[[xmin, -H], [xmin, ymin], [xmax, ymin], [xmax, terreno[terreno.length - 1][1]]].map(([x, y]) => X(x) + "," + Y(y)).join(" ")}" fill="none" stroke="${corC}" stroke-width="${grupoAtivo === "contorno" ? 2 : 0.8}"/>`;
  // cotas editáveis (cotas.js): caixinhas ligadas aos campos do formulário
  const unica = p.modo === ESQ.modos.unica, porN = p.linhas_modo === "número de linhas informado";
  const dir = (campo, x, y, rot, un) => cotas.push({ campo, x, y, rot, un, alinha: "dir" });
  const xH = X(Math.max(xmin * 0.4, -0.75 * H)), xc1 = X(-0.12 * H - 0.4);
  s += Cotas.linha(xH, Y(0), xH, Y(-H), [[xH, Y(0), X(xc) - 2, Y(0)]]);
  dir("H", xH - 4, Y(-H / 2), "H =", "m");
  const zs = ex.zs, zl = zs[zs.length - 1];
  s += Cotas.linha(xc1, Y(0), xc1, Y(-zs[0])) + Cotas.linha(xc1, Y(-zl), xc1, Y(-H));
  dir("z1", xc1 - 4, Y(-zs[0] / 2), "z1", "m");
  dir("z_fundo", xc1 - 4, Y(-(zl + H) / 2), "z_f", "m");
  if (zs.length > 1) {
    s += Cotas.linha(xc1, Y(-zs[0]), xc1, Y(-zs[1]));
    const ym = Y(-(zs[0] + zs[1]) / 2);
    if (unica && porN) dir("n_unico", xc1 - 4, ym, "n =", "linhas");
    else if (unica) dir("Sv_unico", xc1 - 4, ym, "S_v ≤", "m");
    else cotas.push({ texto: `S_v' = ${br(ex.sv, 2)}`, un: "m", x: xc1 - 4, y: ym, alinha: "dir" });
  }
  dir("beta_face", xc1 - 4, Y(-H * 0.6), "β =", "°");
  if (unica && ex.grampos.length) {
    const [a, b] = ex.grampos[0], [a2, b2] = ex.grampos[ex.grampos.length - 1];
    cotas.push({ campo: "L_unico", x: (X(a[0]) + X(b[0])) / 2, y: (Y(a[1]) + Y(b[1])) / 2 - 9, rot: "L =", un: "m" });
    cotas.push({ campo: "i_unico", x: (X(a2[0]) + X(b2[0])) / 2, y: (Y(a2[1]) + Y(b2[1])) / 2 + 11, rot: "i =", un: "°" });
  }
  // terreno atrás da crista: as cotas do tipo escolhido
  const T = Terrenos.TIPOS, tt = Terrenos.tipoDe(p), t3 = terreno[3], t4 = terreno[4], t5 = terreno[5];
  const rampa = (a, b, campo) => cotas.push(campo === "omega2"
    ? { campo, x: (X(a[0]) + X(b[0])) / 2 + 8, y: (Y(a[1]) + Y(b[1])) / 2 + 10, rot: "ω2 =", un: "°", alinha: "esq" }
    : { campo, x: (X(a[0]) + X(b[0])) / 2 - 6, y: (Y(a[1]) + Y(b[1])) / 2 - 10, rot: "ω =", un: "°", alinha: "dir" });
  const alt = (x, y0, y1, campo) => { const xx = X(x) + 10; s += Cotas.linha(xx, Y(y0), xx, Y(y1));
    cotas.push({ campo, x: xx + 4, y: (Y(y0) + Y(y1)) / 2, rot: campo === "h_omega2" ? "h2 =" : "h =", un: "m", alinha: "esq" }); };
  const hor = (x0, x1, y, campo, rot) => { const yy = Y(y) - 30; s += Cotas.linha(X(x0), yy, X(x1), yy);
    cotas.push({ campo, x: (X(x0) + X(x1)) / 2, y: yy - 9, rot, un: "m" }); };
  if (tt === T.INCLINADO) rampa(terreno[2], [xc + 0.25 * H, 0.25 * H * Math.tan(num(p.omega) * Math.PI / 180)], "omega");
  else if ([T.INCL_HORIZ, T.DESCENDO].includes(tt) && t3) { rampa(terreno[2], t3, "omega"); alt(t3[0], 0, t3[1], "h_omega"); }
  else if (tt === T.HORIZ_INCL && t4) { hor(xc, t3[0], 0, "terreno_a", "a ="); rampa(t3, t4, "omega"); alt(t4[0], 0, t4[1], "h_omega"); }
  else if (tt === T.BERMA && t4) {
    rampa(terreno[2], t3, "omega"); alt(t3[0] - 0.01, 0, t3[1], "h_omega"); hor(t3[0], t4[0], t3[1], "berma_b", "b =");
    if (t5 && terreno.length > 6) { rampa(t4, t5, "omega2"); alt(t5[0], t4[1], t5[1], "h_omega2"); }
  }
  s += `<text x="${X((xmin + xmax) / 2)}" y="${Y(ymin) - 4}" text-anchor="middle" font-size="9.5">${ex.n} linhas · L = ${br(ex.L, 2)} m · S_v' = ${br(ex.sv, 2)} m · i = ${br(ex.i, 0)}°</text>`;
  return { svg: s + "</svg>", cotas };
}

// ------------------------------------------------------------------ execução
async function rodar(soTriagem, alternativas, separadas) {
  const proj = coletar();
  if (PROG === "plaxis") proj.plaxis_senha = $("#senha-plaxis").value;
  const r = await api("/api/rodar", { projeto: proj, so_triagem: soTriagem, alternativas: alternativas || "", separadas: !!separadas });
  if (!r.ok) { alert("Não foi possível iniciar:\n- " + (r.erros || []).join("\n- ")); return; }
  $("#andamento").hidden = false; $("#resultado").hidden = true; $("#log").textContent = ""; nLog = 0; pidServidor = null;
  $("#p-aviso").className = "dica";
  $("#bt-rodar").disabled = true;
  clearInterval(poll);
  poll = setInterval(acompanhar, 1000);
}

function hms(s) {
  if (s === null || s === undefined) return "—";
  s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), ss = s % 60;
  return h ? `${h} h ${String(m).padStart(2, "0")} min` : m ? `${m} min ${String(ss).padStart(2, "0")} s` : `${ss} s`;
}

let pidServidor = null, falhas = 0;
function painel(r) {
  const p = r.progresso || {};
  $("#etapa").textContent = r.etapa || p.etapa || "";
  $("#tempo").textContent = hms(r.segundos);
  $("#p-alt").textContent = p.n ? `rodada ${p.rodada} de no máximo ${p.rodadas} · ${p.k} de ${p.n} · ${p.alt}` : "—";
  $("#p-detalhe").textContent = p.detalhe || "—";
  $("#p-media").textContent = p.seg_caso ? hms(p.seg_caso) : "medindo no 1.º arranjo";
  const tot = (p.casos_feitos || 0) + (p.restantes_max || 0);
  const pct = !r.rodando ? 100 : tot ? Math.min(98, 5 + 90 * (p.casos_feitos || 0) / tot) : 3;
  $("#p-barra").style.width = pct + "%";
  if (p.eta_s && r.rodando) {
    const fim = new Date(Date.now() + p.eta_s * 1000);
    $("#p-eta").textContent = "até " + hms(p.eta_s);
    $("#p-fim").textContent = "até " + fim.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  } else { $("#p-eta").textContent = r.rodando ? "—" : "0 s"; $("#p-fim").textContent = r.rodando ? "—" : "concluído"; }
}

async function acompanhar() {
  let r;
  try { r = await api("/api/status?desde=" + nLog); falhas = 0; }
  catch (e) {
    if (++falhas >= 5) {
      clearInterval(poll);
      $("#p-aviso").className = "erro";
      $("#p-aviso").textContent = "A janela do programa foi fechada (o cálculo parou). Abra o programa de novo e clique em Rodar: " +
        "ele retoma do caso onde parou. O registro completo fica em resultados/<projeto>/execucao.log.";
      $("#bt-rodar").disabled = false;
    }
    return;
  }
  if (pidServidor === null) pidServidor = r.pid;
  if (r.pid !== pidServidor || (!r.rodando && !r.etapa && nLog > 0)) {
    clearInterval(poll);
    $("#p-aviso").className = "erro";
    $("#p-aviso").textContent = "O programa que estava calculando foi fechado e esta página agora fala com outro. " +
      "Clique em Rodar de novo: os casos já calculados não são refeitos. Registro em resultados/<projeto>/execucao.log.";
    $("#bt-rodar").disabled = false;
    return;
  }
  nLog = r.n;
  if (r.log.length) { const lg = $("#log"); lg.textContent += r.log.join("\n") + "\n"; lg.scrollTop = lg.scrollHeight; }
  painel(r);
  if (!r.rodando) {
    clearInterval(poll);
    $("#bt-rodar").disabled = false;
    if (r.resumo) mostrarResultado(r.resumo);
    carregarCalculadas();
  }
}

async function carregarCalculadas() {
  const lista = $("#lista-calculadas"); if (!lista) return;
  let r;
  try { r = await api("/api/calculadas", coletar()); } catch (e) { return; }
  const alts = r.alternativas || [];
  const marcadas = new Set([...lista.querySelectorAll("input:checked")].map((i) => i.value));
  lista.innerHTML = "";
  $("#sum-calculadas").textContent = alts.length
    ? `Arranjos já calculados no programa (${alts.length}): clique para marcar`
    : "Nenhum arranjo calculado no programa ainda para este projeto (nome do projeto e programa)";
  const grupos = [["Escolhas do ranking", (a) => a.papel], ["Aprovadas (da mais barata para a mais cara)", (a) => !a.papel && a.aprovada],
                  ["Reprovadas (da maior margem para a menor)", (a) => !a.papel && !a.aprovada]];
  for (const [tit, f] of grupos) {
    const gs = alts.filter(f); if (!gs.length) continue;
    lista.append(el("div", { class: "grupo-tit" }, tit));
    for (const a of gs) {
      const cb = el("input", { type: "checkbox", value: a.id }); cb.checked = marcadas.has(a.id);
      const info = [a.papel ? a.papel.toUpperCase() : "", a.custo ? `R$ ${br(a.custo, 0)}/m` : "", a.FS ? `FS ${br(a.FS, 3)}` : "",
        a.aprovada ? "aprovada" : "reprovada: " + a.motivos.join(", ")].filter(Boolean).join(" · ");
      lista.append(el("label", { class: "item-calc" }, cb, el("span", {}, el("b", {}, a.id), " ", el("span", { class: "dica" }, info)),
        a.descricao ? el("div", { class: "dica desc" }, a.descricao) : ""));
    }
  }
}

function mostrarResultado(rs) {
  const d = $("#resultado"); d.hidden = false; d.innerHTML = "";
  d.append(el("h2", {}, "Resultado"));
  d.append(el("p", {}, `${rs.combinacoes} arranjos; ${rs.fecham} atendem no cálculo manual; ` +
    `${rs.analisadas.length} caso(s) na tabela abaixo. Tempo: ${rs.segundos} s.`));
  const links = el("p", { class: "links" });
  const nomes = { html: "Memória (HTML)", pdf: "Memória (PDF)", docx: "Memória (Word)", triagem: "Triagem (CSV)" };
  for (const [k, v] of Object.entries(rs.arquivos || {})) {
    const simples = k.endsWith("simplificada") || String(v).includes("memoria_simplificada");
    const base = nomes[k.split(" ")[0]] || k;
    links.append(el("a", { href: "/" + v, target: "_blank" }, simples && base.startsWith("Memória") ? base.replace("Memória", "Memória simplificada") : base));
  }
  links.append(el("button", { class: "sec peq", onclick: () => api("/api/abrir_pasta", { pasta: rs.pasta }) }, "Abrir a pasta"));
  d.append(links);
  const esc = el("div", { class: "escolhas" });
  const tit = rs.escolhas.arranjo_unico ? { arranjo_unico: "Arranjo analisado" }
    : { mais_economica: "Mais econômico", equilibrada: "Equilibrado", mais_conservadora: "Mais conservador" };
  for (const k of Object.keys(tit)) {
    const e = rs.escolhas[k];
    esc.append(el("div", { class: "cartao" }, el("h3", {}, tit[k]), e ? el("div", {}, el("b", {}, e.id), el("div", {}, e.descricao))
      : el("div", { class: "nok" }, "nenhum aprovado")));
  }
  d.append(esc);
  const t = el("table", { class: "tab" });
  t.append(el("tr", {}, ...["Caso", "Variante", "Custo (R$/m)", "FS manual", "FS programa", "Governa", "|u| paramento (mm)", "Situação", "Descrição"].map((x) => el("th", {}, x))));
  for (const a of rs.analisadas) {
    const sit = a.aprovado === null ? "triagem" : a.aprovado ? "aprovado" : "reprovado: " + a.motivos.join(", ");
    const cod = a.id;
    t.append(el("tr", {}, el("td", {}, cod), el("td", {}, a.variante || ""), el("td", {}, br(a.custo, 0)),
      el("td", {}, br(a.FS_manual, 3)), el("td", {}, a.variante === "triagem" ? "—" : br(a.FS, 3)), el("td", {}, a.governa || ""),
      el("td", {}, br(a.u_max_mm, 1)), el("td", { class: a.aprovado ? "ok" : a.aprovado === false ? "nok" : "" }, sit),
      el("td", {}, a.descricao)));
  }
  d.append(t);
}

// ------------------------------------------------------------------ início
async function iniciar() {
  ESQ = await api("/api/esquema");
  PROG = ESQ.programa;
  document.body.classList.add(PROG);
  const nome = ({ plaxis: "PLAXIS 2D", slide: "Slide", geo5: "GEO5 2024" })[PROG] || PROG;
  $("#titulo").textContent = `Solo grampeado · ${nome}`;
  document.title = `Solo grampeado · ${nome}`;
  $("#rodape-prog").textContent = `programa do ${nome}`;
  montarFormulario(ESQ.padrao);
  const sel = $("#lista-projetos");
  for (const n of await api("/api/projetos")) sel.append(el("option", { value: n }, n));
  sel.addEventListener("change", async () => {
    if (!sel.value) return;
    const p = await api("/api/carregar?nome=" + encodeURIComponent(sel.value));
    if (p.erro) { alert(p.erro); return; }
    montarFormulario({ ...ESQ.padrao, ...p }); agendar(); carregarCalculadas();
  });
  $("#bt-arquivo").addEventListener("click", () => $("#arq-projeto").click());
  $("#arq-projeto").addEventListener("change", async (ev) => {
    const f = ev.target.files[0];
    if (!f) return;
    try {
      const p = JSON.parse(await f.text());
      if (!p || typeof p !== "object" || Array.isArray(p)) throw new Error("o arquivo não é um projeto");
      delete p.plaxis_senha;
      montarFormulario({ ...ESQ.padrao, ...p }); agendar(); carregarCalculadas();
      sel.value = "";
      alert(`Projeto "${p.nome || f.name}" carregado de ${f.name}. Para ele aparecer na lista, clique em Salvar projeto.`);
    } catch (e) { alert("Não consegui ler " + f.name + ": " + e.message); }
    ev.target.value = "";
  });
  $("#bt-salvar").addEventListener("click", async () => {
    const r = await api("/api/salvar", coletar());
    alert(r.ok ? `Projeto salvo em ${r.arquivo}` : "Não foi possível salvar.");
  });
  $("#bt-rodar").addEventListener("click", () => rodar(modoAtual() === "triagem"));
  $("#bt-abrir-plaxis").addEventListener("click", async () => {
    const r = await api("/api/abrir_plaxis", { exe: $("#f_plaxis_exe").value, porta: $("#f_plaxis_porta").value,
      senha: $("#senha-plaxis").value });
    alert(r.ok ? "PLAXIS aberto. Clique em Continue no aviso de licença e depois em Rodar no PLAXIS 2D." : r.erro);
  });
  agendar();
  const st = await api("/api/status");
  if (st.rodando) { $("#andamento").hidden = false; poll = setInterval(acompanhar, 1000); }
  else if (st.resumo) mostrarResultado(st.resumo);
}
iniciar();
