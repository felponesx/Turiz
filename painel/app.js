/* TURIZ Bot Control — painel mobile-first. Sem frameworks; todo texto de fora entra por textContent (sem innerHTML).
   Lê: status/<bot>.json (branch bot-status) e control/*.json (branch bot-control). Comanda o Core disparando o workflow nucleo.yml com um comando em JSON
   (o Core valida tudo; o painel nunca escreve nos arquivos de controle). */
(() => {
"use strict";
const REG = window.BOTS_REGISTRY || { grupos: [], bots: [] };
const PARAMS = new URLSearchParams(location.search);
const PADRAO = { repo: "felponesx/Turiz", branch: "bot-status", ctl: "bot-control", dados: "main", token: "" };
const $main = document.getElementById("main");
const STALE_MIN = 20;
const TZ = "America/Sao_Paulo";

/* ---------- utilidades ---------- */
/* O token do GitHub NUNCA vai para o localStorage (que fica no aparelho para sempre e é lido por qualquer script da página):
   fica só no sessionStorage desta aba e some quando o app é fechado. Configurações sem segredo (repositório, ramos) ficam no localStorage. */
const CHAVE_TOKEN = "turiz-painel-token";
const lerToken = () => { try { return sessionStorage.getItem(CHAVE_TOKEN) || ""; } catch { return ""; } };
const lerCfg = () => {
  let c = { ...PADRAO };
  try { c = { ...PADRAO, ...JSON.parse(localStorage.getItem("turiz-painel") || "{}") }; } catch { /* sem armazenamento */ }
  if (c.token) {             /* versões antigas guardavam o token no localStorage: move para a sessão e apaga do aparelho */
    try { sessionStorage.setItem(CHAVE_TOKEN, c.token); } catch { /* sem armazenamento */ }
    const { token: _t, ...resto } = c; try { localStorage.setItem("turiz-painel", JSON.stringify(resto)); } catch { /* sem armazenamento */ }
  }
  return { ...c, token: lerToken() || c.token || "" };
};
const salvarCfg = (c) => {
  const { token, ...resto } = c;
  try { localStorage.setItem("turiz-painel", JSON.stringify(resto)); } catch { /* sem armazenamento */ }
  try { token ? sessionStorage.setItem(CHAVE_TOKEN, token) : sessionStorage.removeItem(CHAVE_TOKEN); } catch { /* sem armazenamento */ }
};
let cfg = lerCfg();
if (PARAMS.get("repo")) cfg.repo = PARAMS.get("repo");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k === "value") el.value = v;
    else if (k === "checked") el.checked = !!v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) el.append(c.nodeType ? c : document.createTextNode(String(c)));
  return el;
}
const ICONES = {
  pin: '<path d="M12 21s6.5-5.6 6.5-11a6.5 6.5 0 1 0-13 0c0 5.4 6.5 11 6.5 11z"/><circle cx="12" cy="10" r="2.3"/>',
  building: '<path d="M5 21V5l9-2v18M14 8h5v13M3 21h18M8 8h2M8 12h2M8 16h2"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
  star: '<path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/>',
  map: '<path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2zM9 4v14M15 6v14"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M4 17l5-4.5 3.5 3 3-2.5 4.5 4"/>',
  share: '<circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="6" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8.2 10.8l7.6-3.6M8.2 13.2l7.6 3.6"/>',
  menu: '<path d="M7 3v7a2 2 0 0 0 4 0V3M9 10v11M16 21V3c-2 2-3 5-3 8h3"/>',
  photo: '<path d="M4 8h3l1.5-2h7L17 8h3v11H4z"/><circle cx="12" cy="13.5" r="3.5"/>',
  calendar: '<rect x="4" y="5.5" width="16" height="14.5" rx="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>',
  rocket: '<path d="M5 19c0-4 1-7 4-10s7-4.5 10-4.5c0 3-1.5 7-4.5 10s-6 4-9.5 4.5zM9.5 14.5l-3 3M14.5 9.5a1.3 1.3 0 1 0 0 .01"/>',
  back: '<path d="M15 5l-7 7 7 7"/>', play: '<path d="M8 5l11 7-11 7z"/>', stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  pause: '<path d="M8 5v14M16 5v14"/>', ext: '<path d="M14 4h6v6M20 4l-9 9M18 14v5H5V6h5"/>', next: '<path d="M9 5l7 7-7 7"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>', check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"/>',
};
function icone(nome) { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("class", "i"); s.setAttribute("aria-hidden", "true"); s.innerHTML = ICONES[nome] || ICONES.globe; return s; }
const num = (n) => (n == null || isNaN(n)) ? "—" : Number(n).toLocaleString("pt-BR");
const FMT = new Intl.DateTimeFormat("pt-BR", { timeZone: TZ, day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const FMT_DIA = new Intl.DateTimeFormat("pt-BR", { timeZone: TZ, day: "2-digit", month: "2-digit" });
const chaveDia = (d) => new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(d);
const dh = (iso) => { try { return iso ? FMT.format(new Date(iso)).replace(",", "") : "—"; } catch { return "—"; } };
const hora = (iso) => { try { return new Date(iso).toLocaleTimeString("pt-BR", { timeZone: TZ, hour: "2-digit", minute: "2-digit", second: "2-digit" }); } catch { return ""; } };
function quando(iso) {
  if (!iso) return "nunca";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < -60) return "em " + (s > -3600 ? Math.round(-s / 60) + " min" : s > -86400 ? Math.round(-s / 3600) + " h" : Math.round(-s / 86400) + " d");
  if (s < 45) return "agora"; if (s < 3600) return `há ${Math.round(s / 60)} min`;
  if (s < 86400) return `há ${Math.round(s / 3600)} h`; return `há ${Math.round(s / 86400)} d`;
}
const duracao = (s) => s == null ? "—" : s < 90 ? `${s}s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`.replace(".", ",");
const seguro = (u) => (typeof u === "string" && /^https:\/\/[^\s"'<>]+$/.test(u)) ? u : null;
let avisoTimer;
function aviso(txt) { const a = document.getElementById("aviso"); a.textContent = txt; a.classList.add("on"); clearTimeout(avisoTimer); avisoTimer = setTimeout(() => a.classList.remove("on"), 5200); }

/* ---------- tema (claro ou escuro), lembrado neste aparelho ---------- */
const TEMA_PADRAO = typeof window !== "undefined" && window.TEMA_PADRAO || "claro";
function aplicarTema(t) { document.documentElement.setAttribute("data-tema", t); const m = document.querySelector('meta[name="theme-color"]'); if (m) m.content = t === "claro" ? "#ffffff" : "#121212"; }
let TEMA = TEMA_PADRAO; try { TEMA = localStorage.getItem("turiz-tema") || TEMA_PADRAO; } catch { /* sem armazenamento */ }
aplicarTema(TEMA);
function alternarTema() { TEMA = TEMA === "claro" ? "escuro" : "claro"; aplicarTema(TEMA); try { localStorage.setItem("turiz-tema", TEMA); } catch { /* sem armazenamento */ } }

/* ---------- dados ---------- */
const ROTULO = { pausado: "Pausado", externo: "Automático", rodando: "Rodando", concluido: "Concluído", avisos: "Concluído com avisos", erro: "Erro", aguardando_credencial: "Aguardando chave", aguardando_config: "Aguardando ajuste", semsinal: "Sem sinal", nunca: "Ainda não rodou", ocioso: "Parado" };
const ST = {};                                        // id -> status do bot (ou null)
let REV = null;                                       // resumo do Review (data/revisao_resumo.json), ou null
const CTL = { bots: null, fila: null, resumo: null, config: null };
let redeErro = false, ultimaBusca = 0, buscando = false, ctlOk = false;

async function lerJson(branch, caminho, base, alias) {
  let url, init = { cache: "no-store" };
  if (base) url = base + (alias || caminho.split("/").pop());
  else if (cfg.token) { url = `https://api.github.com/repos/${cfg.repo}/contents/${caminho}?ref=${branch}`; init.headers = { Authorization: `Bearer ${cfg.token}`, Accept: "application/vnd.github.raw+json" }; }
  else url = `https://raw.githubusercontent.com/${cfg.repo}/${branch}/${caminho}?t=${Date.now()}`;
  const r = await fetch(url, init);
  if (r.status === 404) return null;
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}
const meta = (id) => REG.bots.find((b) => b.id === id) || { id, nome: id, descricao: "", grupo: "", icone: "globe", agenda: "", requer: [], saidas: [] };
const ctlBot = (id) => ((CTL.bots && CTL.bots.bots) || []).find((b) => b.id === id) || null;
const conf = (id) => (ctlBot(id) || {}).config || { ativo: true, gerenciado: false, prioridade: "normal", agenda: { tipo: "manual" }, depende_de: [], max_tentativas: 3, limites: { max_minutos: 180, lote: null }, categorias: [], reprocessar: "ignorar_existentes" };
const global = () => (CTL.config && CTL.config.global) || (CTL.resumo && CTL.resumo.global) || { pausado: false, max_concorrencia: 1 };
const tarefas = () => (CTL.fila && CTL.fila.tarefas) || [];
const dlq = () => (CTL.fila && CTL.fila.dlq) || [];

function efetivo(s) {
  if (!s) return "nunca";
  if (s.estado === "rodando" && s.atualizado_em && (Date.now() - new Date(s.atualizado_em).getTime()) / 60000 > STALE_MIN) return "semsinal";
  return s.estado || "ocioso";
}
async function atualizar(manual) {
  if (buscando) return; buscando = true;
  const btn = document.getElementById("btn-atualizar"); btn.classList.add("gira");
  let falhas = 0;
  await Promise.all(REG.bots.map(async (b) => {
    try {
      ST[b.id] = await lerJson(cfg.branch, `status/${b.id}.json`, PARAMS.get("base"));
      if (!ST[b.id] && b.externo) ST[b.id] = { estado: "externo", percentual: 0, mensagem: "Roda sozinho todo dia às 11:07 (Brasília) e avisa por notificação no celular." };
    } catch { falhas++; }
  }));
  try { REV = await lerJson(cfg.dados, "data/revisao_resumo.json", PARAMS.get("base")); } catch { /* ainda não gerado */ }
  try { MAPE.dados = await lerJson(cfg.dados, "data/mapeamento.json", PARAMS.get("base")); } catch { /* ainda não gerado */ }
  try { V2R.dados = await lerJson(cfg.dados, "data/inteligencia/resumo.json", PARAMS.get("base"), "inteligencia_resumo.json"); } catch { /* ainda não gerado */ }
  try { const l = await lerJson(cfg.dados, "data/app_atualizacoes.json", PARAMS.get("base")); if (l) ATU.lista = l; } catch { /* sem registro */ }
  const ctlBase = PARAMS.get("ctl");
  try {
    const [bots, fila, resumo, config] = await Promise.all(["bots", "fila", "resumo", "config"].map((n) => lerJson(cfg.ctl, `control/${n}.json`, ctlBase)));
    Object.assign(CTL, { bots, fila, resumo, config }); ctlOk = !!(bots || fila || resumo);
  } catch { /* Core indisponível: o painel segue só com os status */ }
  redeErro = falhas === REG.bots.length; ultimaBusca = Date.now(); buscando = false;
  btn.classList.remove("gira");
  if (manual && redeErro) aviso("Sem conexão com o GitHub. Mostrando o último estado conhecido.");
  if (!["ajustes", "config"].includes(rota().tela) && !document.activeElement?.closest?.("form")) desenhar();
}
const algumRodando = () => REG.bots.some((b) => efetivo(ST[b.id]) === "rodando") || tarefas().some((t) => t.estado === "executando");

/* ---------- ações (precisam do token; o Core valida) ---------- */
async function gh(caminho, opcoes = {}) {
  return fetch(`https://api.github.com${caminho}`, { ...opcoes, headers: { Authorization: `Bearer ${cfg.token}`, Accept: "application/vnd.github+json", ...(opcoes.headers || {}) } });
}
function exigirToken() { if (cfg.token) return true; aviso("Para comandar os bots, cole o token do GitHub em Ajustes."); location.hash = "#/ajustes"; return false; }
async function comando(obj, opts = {}) {
  if (opts.confirmar && !window.confirm(opts.confirmar)) return false;
  if (!exigirToken()) return false;
  const t0 = Date.now();
  const r = await gh(`/repos/${cfg.repo}/actions/workflows/nucleo.yml/dispatches`, { method: "POST", body: JSON.stringify({ ref: cfg.dados, inputs: { comando: JSON.stringify(obj) } }) });
  if (r.status !== 204) { aviso(r.status === 403 || r.status === 404 ? "O token não tem permissão de Actions (leitura e escrita)." : `GitHub respondeu ${r.status}`); return false; }
  aviso("Comando enviado. O Core aplica em cerca de 1 minuto.");
  aguardarResultado(t0);
  return true;
}
async function aguardarResultado(t0) {
  for (let i = 0; i < 22; i++) {
    await sleep(7000);
    try {
      const f = await lerJson(cfg.ctl, "control/fila.json", PARAMS.get("ctl"));
      const uc = f && f.meta && f.meta.ultimo_comando;
      if (uc && new Date(uc.em).getTime() >= t0 - 10000) { aviso((uc.ok ? "✓ " : "✗ ") + uc.mensagem); await atualizar(); return; }
    } catch { /* tenta de novo */ }
  }
  aviso("O Core ainda está aplicando. Atualize em instantes.");
}
async function cancelarLegado(s) {     // execução fora do Core (cron/cadeia): cancela direto no GitHub
  if (!exigirToken() || !window.confirm("Cancelar a execução em andamento?")) return;
  const m = /\/actions\/runs\/(\d+)/.exec(s.run_url || ""); if (!m) return aviso("Não achei a execução para cancelar.");
  const r = await gh(`/repos/${cfg.repo}/actions/runs/${m[1]}/cancel`, { method: "POST" });
  aviso(r.status === 202 ? "Cancelamento pedido." : `Não consegui cancelar (${r.status}).`);
  setTimeout(() => atualizar(), 6000);
}

/* ---------- componentes ---------- */
function barra(pct) { return h("div", { class: "barra", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": pct }, h("i", { style: `width:${Math.max(0, Math.min(100, pct))}%` })); }
const kpi = (rot, v, sub) => h("div", { class: "kpi" }, h("b", { text: typeof v === "number" ? num(v) : v }), h("span", { text: rot }), sub ? h("div", { class: "sub", text: sub }) : null);
const secao = (titulo, ...c) => h("div", { class: "secao" }, titulo ? h("h2", { text: titulo }) : null, ...c);
const chip = (txt, cls = "") => h("span", { class: `chip ${cls}`, text: txt });
const ROT_CONTA = { captados: "Captados", novos: "Novos", atualizados: "Atualizados", falhas: "Falhas", bloqueados: "Bloqueados (robots)", completados: "Completados", consultados: "Consultados", pendentes: "Pendentes",
  baixadas: "Baixadas", ja_existiam: "Já existiam", duplicados: "Duplicados", candidatos: "Candidatos", sites_para_visitar: "Sites a visitar", lugares_para_visitar: "Lugares a visitar", para_processar: "A processar", fotos: "Fotos", rejeitados: "Rejeitados" };
const ROT_TOTAL = { lugares: "Lugares", eventos: "Eventos", imagens: "Imagens", vinculos: "Redes sociais", cardapios: "Cardápios", fotos: "Fotos", lugares_receita: "Lugares da Receita",
  com_bairro: "Com bairro", com_cep: "Com CEP", com_rua: "Com rua", confirmados: "Confirmados", lugares_com_imagem: "Lugares com imagem", lugares_com_rede: "Lugares com rede", fontes: "Fontes", temas: "Temas", tamanho_kb: "KB de fotos" };
const bonito = (k) => k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
const PRIO = { critica: "Crítica", alta: "Alta", normal: "Normal", baixa: "Baixa" };
const ESTADO_T = { criada: "Criada", aguardando: "Aguardando", programada: "Programada", executando: "Executando", em_revisao: "Em revisão", concluida: "Concluída", concluida_parcial: "Concluída parcialmente", falhou: "Falhou", pausada: "Pausada", cancelada: "Cancelada", expirada: "Expirada" };
const CLS_T = { executando: "run", concluida: "ok", concluida_parcial: "warn", falhou: "err", pausada: "warn", cancelada: "", expirada: "", aguardando: "", programada: "ouro" };

function minis(contagem) {
  const itens = Object.entries(contagem || {}).filter(([, v]) => typeof v === "number" && v > 0).slice(0, 4);
  return itens.length ? h("div", { class: "minis" }, itens.map(([k, v]) => h("span", {}, `${ROT_CONTA[k] || bonito(k)} `, h("b", { text: num(v) })))) : null;
}
function cartao(b) {
  const s = ST[b.id], e = efetivo(s), c = conf(b.id), pct = s ? (s.percentual || 0) : 0, sem = e === "nunca" || e === "externo";
  let linha;
  if (e === "rodando") linha = h("div", { class: "captando" }, h("em", { text: "Captando agora: " }), s.atual || s.etapa || "iniciando…");
  else if (e === "externo") linha = h("div", { class: "captando" }, s.mensagem);
  else if (e === "nunca") linha = h("div", { class: "captando" }, h("em", { text: b.agenda ? `Agenda: ${b.agenda}` : "Ainda não rodou" }));
  else linha = h("div", { class: "captando" }, h("em", { text: `Último resultado ${quando(s.finalizado_em || s.atualizado_em)}${s.mensagem ? " — " : ""}` }), s.mensagem || "");
  const chips = h("div", { class: "linha-chips" }, c.ativo === false ? chip("Desligado", "warn") : null, c.gerenciado ? chip("Core", "ouro") : chip("Horário fixo"), chip(PRIO[c.prioridade] || "Normal"));
  return h("a", { class: `cartao est-${e}`, href: `#/bot/${b.id}`, "aria-label": `${b.nome}: ${ROTULO[e]}, ${pct}%` },
    h("div", { class: "cabeca" }, h("div", { class: "ic" }, icone(b.icone)), h("div", { class: "titulo" }, h("b", { text: b.nome }), h("small", { text: b.fonte })), h("span", { class: "selo", text: ROTULO[e] })),
    sem ? null : barra(pct),
    sem ? null : h("div", { class: "linha-p" }, h("span", {}, s && s.etapa && e === "rodando" ? s.etapa : (s && s.iniciado_em ? `Iniciou ${quando(s.iniciado_em)}` : "")), h("b", { text: pct + "%" })),
    linha, s ? minis(s.contagem) : null, chips);
}
function linhaTarefa(t, acoes = true) {
  const m = meta(t.bot);
  const btns = [];
  if (acoes) {
    if (["aguardando", "programada", "criada"].includes(t.estado)) btns.push(h("button", { class: "btn peq", onclick: () => comando({ acao: "pausar_tarefa", id: t.id }) }, "Pausar"), h("button", { class: "btn peq", onclick: () => comando({ acao: "cancelar_tarefa", id: t.id }, { confirmar: "Cancelar esta tarefa?" }) }, "Cancelar"));
    if (t.estado === "pausada") btns.push(h("button", { class: "btn peq", onclick: () => comando({ acao: "retomar_tarefa", id: t.id }) }, "Retomar"), h("button", { class: "btn peq", onclick: () => comando({ acao: "cancelar_tarefa", id: t.id }, { confirmar: "Cancelar esta tarefa?" }) }, "Cancelar"));
    if (t.estado === "executando") btns.push(h("button", { class: "btn peq", onclick: () => comando({ acao: "cancelar_execucao", id: t.id }, { confirmar: "Cancelar a execução em andamento? O que já foi captado é mantido." }) }, "Cancelar execução"));
    if (t.dlq) btns.push(h("button", { class: "btn peq", onclick: () => comando({ acao: "reprocessar", id: t.id }) }, "Reprocessar"));
  }
  const c = t.contagens || {};
  return h("div", { class: "tarefa" },
    h("div", { class: "topo-t" }, h("div", {}, h("b", { text: m.nome }), h("div", { class: "sub", text: `${(t.tipo || "executar").replace(/_/g, " ")} · origem ${t.origem}` })),
      h("div", { style: "text-align:right" }, chip(ESTADO_T[t.estado] || t.estado, CLS_T[t.estado] || ""), h("div", { style: "margin-top:4px" }, chip(PRIO[t.prioridade] || t.prioridade)))),
    h("div", { class: "meta-t", text: [`criada ${dh(t.criada_em)}`, t.programada_para && t.estado === "programada" ? `roda ${dh(t.programada_para)}` : null, t.duracao_s != null ? `duração ${duracao(t.duracao_s)}` : null, `tentativa ${t.tentativas}/${t.max_tentativas}`,
      c.captados ? `captados ${num(c.captados)}` : null, c.novos ? `novos ${num(c.novos)}` : null].filter(Boolean).join(" · ") }),
    t.erro ? h("div", { class: "meta-t", style: "color:var(--err)", text: t.erro }) : null,
    btns.length ? h("div", { class: "acoes", style: "margin-top:8px" }, btns) : null);
}

/* ---------- telas ---------- */
function historicoGeral() {
  // execuções passadas de todos os bots (status.historico) + tarefas finalizadas do Core, mais recentes primeiro
  const itens = [];
  for (const b of REG.bots) for (const x of ((ST[b.id] || {}).historico || [])) itens.push({ bot: b.id, fim: x.fim, inicio: x.inicio, estado: x.estado, msg: x.mensagem, cont: x.contagem || {}, run_url: x.run_url });
  return itens.filter((x) => x.fim).sort((a, b) => (b.fim > a.fim ? 1 : -1));
}
function detalhes(chave, titulo, conteudo) {
  const d = h("details", {}, h("summary", { text: titulo }), conteudo);
  if (abertos.has(chave)) d.open = true;
  d.addEventListener("toggle", () => { d.open ? abertos.add(chave) : abertos.delete(chave); });
  return d;
}
function detalheBot(id) {
  const b = REG.bots.find((x) => x.id === id);
  if (!b) return h("p", { class: "vazio", text: "Bot não encontrado." });
  const s = ST[id], e = efetivo(s), pct = s ? (s.percentual || 0) : 0, c = conf(id), cb = ctlBot(id), est = (cb && cb.estatisticas) || null, sem = e === "nunca" || e === "externo";
  const raiz = h("div", { class: `est-${e}` });
  raiz.append(h("a", { class: "voltar", href: "#/bots" }, icone("back"), "Todos os bots"));
  raiz.append(h("div", { class: "cabeca", style: "margin:6px 0 4px" }, h("div", { class: "ic" }, icone(b.icone)), h("div", { class: "titulo" }, h("h1", { style: "font-size:1.3rem", text: b.nome }), h("small", { text: `${b.fonte} · ${b.id}` })), h("span", { class: "selo", text: ROTULO[e] })));
  raiz.append(h("p", { class: "desc", text: b.descricao }));
  raiz.append(h("div", { class: "cartao", style: "cursor:default" },
    h("div", { class: "linha-p" }, h("span", { text: e === "nunca" ? "Ainda não rodou" : e === "externo" ? "Automático" : (s.etapa || "Progresso") }), h("span", { class: "grande", text: sem ? "–" : pct + "%" })),
    sem ? null : barra(pct),
    e === "rodando" ? h("div", { class: "captando" }, h("em", { text: "Captando agora: " }), s.atual || "iniciando…") : null,
    s && s.total ? h("div", { class: "linha-p" }, h("span", { text: "Itens" }), h("b", { text: `${num(s.feitos)} de ${num(s.total)}` })) : null,
    s ? h("div", { class: "linha-p" }, h("span", { text: "Última atualização" }), h("b", { text: quando(s.atualizado_em) })) : null,
    s && s.mensagem ? h("p", { class: "desc", style: "margin-bottom:0", text: s.mensagem }) : null));
  const botoes = h("div", { class: "acoes" });
  if (b.workflow) botoes.append(h("button", { class: "btn prim", onclick: () => comando({ acao: "enfileirar", bot: id, prioridade: "alta" }) }, icone("play"), "Executar agora"));
  botoes.append(h("button", { class: "btn", onclick: () => comando({ acao: "config_bot", bot: id, campos: { ativo: c.ativo === false } }, { confirmar: c.ativo === false ? null : "Desligar este bot? Ele não inicia mais (nem pelo horário fixo) até você ligar de novo." }) }, icone("pause"), c.ativo === false ? "Ligar bot" : "Pausar bot"));
  if (b.workflow) botoes.append(h("button", { class: "btn", onclick: () => comando({ acao: "reiniciar_bot", bot: id }, { confirmar: "Reiniciar? As tarefas em espera deste bot são canceladas e uma nova é criada com prioridade alta." }) }, "Reiniciar"));
  const exec = tarefas().find((t) => t.bot === id && t.estado === "executando");
  if (e === "rodando") botoes.append(h("button", { class: "btn", onclick: () => exec ? comando({ acao: "cancelar_execucao", id: exec.id }, { confirmar: "Cancelar a execução em andamento?" }) : cancelarLegado(s) }, icone("stop"), "Cancelar execução"));
  const link = s && seguro(s.run_url); if (link) botoes.append(h("a", { class: "btn", href: link, target: "_blank", rel: "noopener" }, icone("ext"), "Ver no GitHub"));
  raiz.append(botoes);
  raiz.append(h("div", { class: "linha-chips" }, c.ativo === false ? chip("Desligado", "warn") : chip("Ativo", "ok"), c.gerenciado ? chip("Agendado pelo Core", "ouro") : chip("Horário fixo: " + (b.agenda || "—")), chip("Prioridade " + (PRIO[c.prioridade] || "normal")),
    cb && cb.proxima_execucao ? chip("Próxima " + dh(cb.proxima_execucao)) : null, b.requer.length ? chip("Precisa de " + b.requer.join(", "), "warn") : null));
  raiz.append(secao("Estatísticas", h("div", { class: "grade" },
    kpi("Execuções (Core)", est ? est.execucoes : 0), kpi("Com sucesso", est ? est.sucessos : 0), kpi("Falhas", est ? est.falhas : 0), kpi("Duração média", est ? duracao(est.duracao_media_s) : "—"),
    ...Object.entries((est && est.contagens) || {}).filter(([, v]) => v).map(([k, v]) => kpi((ROT_CONTA[k] || bonito(k)) + " (total)", v)))));
  if (s && s.contagem && Object.keys(s.contagem).length) raiz.append(secao("Última execução — quantos captou", h("div", { class: "grade" }, Object.entries(s.contagem).map(([k, v]) => kpi(ROT_CONTA[k] || bonito(k), v)))));
  if (s && s.totais && Object.keys(s.totais).length) raiz.append(secao("Total no sistema Turiz", h("div", { class: "grade" }, Object.entries(s.totais).map(([k, v]) => kpi(ROT_TOTAL[k] || bonito(k), v)))));
  if (s && s.fontes && s.fontes.length) raiz.append(secao(`Fontes (${s.fontes.length})`, h("div", { class: "lista" }, s.fontes.map((f) =>
    h("div", {}, h("span", {}, h("b", { text: f.nome }), f.mensagem ? h("div", { class: "dica", text: f.mensagem }) : null, f.novos != null ? h("div", { class: "dica", text: `${num(f.coletados)} coletados · ${num(f.novos)} novos` }) : null), h("small", { text: f.estado }))))));
  raiz.append(secao("O que está sendo captado", s && s.itens && s.itens.length
    ? h("div", { class: "lista" }, s.itens.slice(0, 20).map((i) => h("div", {}, h("span", { text: i.txt }), h("small", { text: hora(i.t) }))))
    : h("div", { class: "lista" }, h("div", { class: "vazio", text: e === "nunca" ? "Quando o bot rodar, o que ele captar aparece aqui em tempo real." : "Nada novo nesta execução." }))));
  const minhas = tarefas().filter((t) => t.bot === id).slice(-6).reverse().concat(dlq().filter((t) => t.bot === id).map((t) => ({ ...t, dlq: true })));
  if (minhas.length) raiz.append(secao("Tarefas deste bot (Core)", minhas.map((t) => linhaTarefa(t))));
  if (s && s.avisos && s.avisos.length) raiz.append(secao("Avisos", h("div", { class: "lista" }, s.avisos.map((a) => h("div", {}, h("span", { text: a }))))));
  raiz.append(detalhes("cfg", "Configuração do bot", formConfig(id)));
  if (s && s.log && s.log.length) raiz.append(detalhes("log", "Registro (log)", h("div", { class: "log", id: "log-caixa", text: s.log.map((l) => `${hora(l.t)}  ${l.txt}`).join("\n") })));
  if (s && s.historico && s.historico.length) raiz.append(detalhes("hist", `Últimas execuções (${s.historico.length})`, h("div", { class: "lista", style: "margin-bottom:12px" }, s.historico.map((x) => {
    const l = seguro(x.run_url); return h("div", {}, h("span", {}, h("b", { text: ROTULO[x.estado] || x.estado }), h("div", { class: "dica", text: (x.mensagem || "") + (x.contagem && x.contagem.novos ? ` · ${x.contagem.novos} novos` : "") })), l ? h("a", { href: l, target: "_blank", rel: "noopener", text: quando(x.fim) }) : h("small", { text: quando(x.fim) }));
  }))));
  return raiz;
}

/* ---------- configuração persistente por bot ---------- */
const DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"];
function formConfig(id) {
  const c = conf(id), m = meta(id), ag = c.agenda || { tipo: "manual" };
  const f = (nome, el) => h("div", {}, h("label", { text: nome }), el);
  const ativo = h("input", { type: "checkbox", checked: c.ativo !== false }), ger = h("input", { type: "checkbox", checked: !!c.gerenciado });
  const prio = h("select", {}, ...["critica", "alta", "normal", "baixa"].map((p) => h("option", { value: p, text: PRIO[p], ...(p === (c.prioridade || "normal") ? { selected: true } : {}) })));
  const tipo = h("select", {}, ...[["manual", "Só manual"], ["intervalo", "A cada N minutos"], ["diaria", "Todo dia"], ["semanal", "Dias da semana"], ["apos", "Depois de outro bot"]].map(([v, t]) => h("option", { value: v, text: t, ...(v === ag.tipo ? { selected: true } : {}) })));
  const minutos = h("input", { type: "number", min: 5, max: 43200, value: ag.minutos || 360 });
  const horas = h("input", { value: (ag.horas || ["06:00"]).join(", "), placeholder: "06:00, 18:30", autocapitalize: "none" });
  const dias = DIAS.map((d, i) => h("label", {}, h("input", { type: "checkbox", value: i, checked: (ag.dias || [0]).includes(i) }), d));
  const apos = REG.bots.filter((b) => b.id !== id).map((b) => h("label", {}, h("input", { type: "checkbox", value: b.id, checked: (ag.bots || []).includes(b.id) }), b.nome));
  const gMin = f("Intervalo (minutos)", minutos), gHoras = f("Horários (Brasília, HH:MM separados por vírgula)", horas), gDias = f("Dias da semana", h("div", { class: "dias" }, dias)), gApos = f("Depois de", h("div", { class: "dias" }, apos));
  const mostrar = () => { const t = tipo.value; gMin.hidden = t !== "intervalo"; gHoras.hidden = !["diaria", "semanal"].includes(t); gDias.hidden = t !== "semanal"; gApos.hidden = t !== "apos"; aviso_.hidden = !(t !== "manual" && !ger.checked && m.agenda); };
  const aviso_ = h("div", { class: "aviso-caixa", text: "Este bot já roda por horário fixo (cron/cadeia). Para esta agenda valer, ligue “Agendado pelo Core”; mas então ele pode rodar duas vezes até você retirar o horário fixo antigo. Sem ligar, vale o horário fixo atual." });
  tipo.addEventListener("change", mostrar); ger.addEventListener("change", mostrar);
  const prioridade = prio, maxT = h("input", { type: "number", min: 1, max: 10, value: c.max_tentativas || 3 });
  const maxMin = h("input", { type: "number", min: 5, max: 720, value: (c.limites || {}).max_minutos || 180 }), lote = h("input", { type: "number", min: 1, value: (c.limites || {}).lote ?? "", placeholder: "sem limite" });
  const regiao = h("input", { value: c.regiao || "", placeholder: "ex.: Pinheiros (opcional)" }), cats = h("input", { value: (c.categorias || []).join(", "), placeholder: "pizza, bar (opcional)" });
  const repro = h("select", {}, ...[["ignorar_existentes", "Ignorar o que já existe"], ["atualizar_existentes", "Atualizar o que já existe"], ["tudo", "Reprocessar tudo"]].map(([v, t]) => h("option", { value: v, text: t, ...(v === (c.reprocessar || "ignorar_existentes") ? { selected: true } : {}) })));
  const form = h("form", { class: "form-bot", onsubmit: (ev) => {
    ev.preventDefault();
    let agenda = { tipo: tipo.value };
    if (agenda.tipo === "intervalo") agenda.minutos = parseInt(minutos.value, 10);
    if (["diaria", "semanal"].includes(agenda.tipo)) agenda.horas = horas.value.split(",").map((x) => x.trim()).filter(Boolean);
    if (agenda.tipo === "semanal") agenda.dias = dias.filter((l) => l.firstChild.checked).map((l) => +l.firstChild.value);
    if (agenda.tipo === "apos") agenda.bots = apos.filter((l) => l.firstChild.checked).map((l) => l.firstChild.value);
    comando({ acao: "config_bot", bot: id, campos: { ativo: ativo.checked, gerenciado: ger.checked, prioridade: prio.value, agenda, max_tentativas: parseInt(maxT.value, 10) || 3,
      limites: { max_minutos: parseInt(maxMin.value, 10) || 180, lote: lote.value ? parseInt(lote.value, 10) : null }, regiao: regiao.value.trim() || null,
      categorias: cats.value.split(",").map((x) => x.trim()).filter(Boolean), reprocessar: repro.value } }, { confirmar: "Salvar esta configuração? Ela passa a valer nos próximos ciclos do Core." });
  } },
    h("div", { class: "interruptor" }, h("span", { text: "Bot ligado" }), ativo), h("div", { class: "interruptor" }, h("span", { text: "Agendado pelo Core" }), ger),
    f("Prioridade", prio), f("Agenda", tipo), gMin, gHoras, gDias, gApos, aviso_,
    f("Tentativas antes de ir para a dead-letter", maxT), f("Tempo máximo por execução (min)", maxMin), f("Tamanho do lote", lote), f("Região", regiao), f("Categorias", cats), f("Reprocessamento", repro),
    h("div", { class: "acoes" }, h("button", { class: "btn prim", type: "submit" }, "Salvar configuração")),
    h("p", { class: "dica", text: "As configurações ficam guardadas no Core (persistentes). Região, categorias e lote passam a ser usados pelos bots de descoberta das próximas fases." }));
  mostrar();
  return form;
}

/* ---------- agenda / fila / mais ---------- */

/* ---------- Agenda: calendário de eventos, feriados e movimento esperado ---------- */
const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const DIAS_SEM = ["domingo", "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado"];
const hojeChave = () => new Intl.DateTimeFormat("sv-SE", { timeZone: TZ }).format(new Date());
const CALST = { ano: +hojeChave().slice(0, 4), mes: +hojeChave().slice(5, 7), sel: hojeChave(), eventos: null, carregando: false, erro: null, camada: { eventos: true, feriados: true, movimento: true } };
async function carregarEventosCal() {
  if (CALST.carregando || CALST.eventos) return; CALST.carregando = true;
  try { const l = await lerJson(cfg.dados, "data/eventos.json", PARAMS.get("base"), "eventos_lista.json"); CALST.eventos = Array.isArray(l) ? l : []; }
  catch (e) { CALST.erro = String(e.message || e); CALST.eventos = []; }
  CALST.carregando = false; desenhar();
}
function mudarMes(delta) { let m = CALST.mes + delta, a = CALST.ano; if (m < 1) { m = 12; a--; } if (m > 12) { m = 1; a++; } CALST.mes = m; CALST.ano = a; CALST.sel = `${a}-${String(m).padStart(2, "0")}-01`; desenhar(); }
function irHoje() { const k = hojeChave(); CALST.ano = +k.slice(0, 4); CALST.mes = +k.slice(5, 7); CALST.sel = k; desenhar(); }
const fmtDataLonga = (k) => { const d = new Date(k + "T12:00:00Z"); return `${DIAS_SEM[d.getUTCDay()]}, ${d.getUTCDate()} de ${MESES[d.getUTCMonth()]} de ${d.getUTCFullYear()}`; };
const horaEvento = (e) => { const t = (e.inicio || "").slice(11, 16); return t && t !== "00:00" ? t : null; };
function telaAgenda() {
  const raiz = h("div", { class: "cal" });
  if (!CALST.eventos) { carregarEventosCal(); raiz.append(h("div", { class: "aviso-caixa", text: "Carregando o calendário…" })); return raiz; }
  const porDia = CAL.agruparEventos(CALST.eventos), ate = CALST.eventos.reduce((a, e) => (e.inicio && e.inicio > a ? e.inicio : a), ""), desde = CALST.eventos.reduce((a, e) => (e.inicio && (!a || e.inicio < a) ? e.inicio : a), "");
  const dias = CAL.diasDoMes(CALST.ano, CALST.mes), hoje = hojeChave();
  const nEv = (k) => (porDia[k] || []).length;
  const mesChave = `${CALST.ano}-${String(CALST.mes).padStart(2, "0")}`;
  raiz.append(h("div", { class: "cal-cab" }, h("button", { class: "icone-btn", onclick: () => mudarMes(-1), "aria-label": "Mês anterior" }, icone("back")), h("div", { class: "cal-mes" }, h("b", { text: `${MESES[CALST.mes - 1]} ${CALST.ano}` }), h("small", { text: "horário de Brasília" })),
    h("button", { class: "icone-btn", onclick: () => mudarMes(1), "aria-label": "Próximo mês" }, icone("next")), h("button", { class: "btn", onclick: irHoje }, "Hoje")));
  const camadas = h("div", { class: "filtros", role: "group", "aria-label": "O que mostrar" }, [["eventos", "Eventos"], ["feriados", "Feriados"], ["movimento", "Movimento esperado"]].map(([k, t]) =>
    h("button", { "aria-pressed": CALST.camada[k], onclick: () => { CALST.camada[k] = !CALST.camada[k]; desenhar(); } }, t)));
  raiz.append(camadas);
  const grade = h("div", { class: "cal-grade", role: "grid", "aria-label": `Calendário de ${MESES[CALST.mes - 1]} de ${CALST.ano}` }, ["D", "S", "T", "Q", "Q", "S", "S"].map((d, i) => h("div", { class: "cal-sem", role: "columnheader", "aria-label": DIAS_SEM[i], text: d })));
  for (const d of dias) {
    const n = nEv(d.chave), info = CAL.infoDia(d.chave), mv = CAL.movimento(d.chave, n);
    const rot = `${fmtDataLonga(d.chave)}: ${n} eventos${info ? ", " + info.nome : ""}, movimento esperado ${mv.rotulo.toLowerCase()}`;
    grade.append(h("button", { class: `cal-dia${d.doMes ? "" : " fora"}${d.chave === hoje ? " hoje" : ""}${d.chave === CALST.sel ? " sel" : ""}${CAL.ehFeriado(info) ? " feriado" : ""}`, role: "gridcell", "aria-label": rot, "aria-selected": d.chave === CALST.sel, onclick: () => { CALST.sel = d.chave; if (!d.doMes) { CALST.ano = +d.chave.slice(0, 4); CALST.mes = +d.chave.slice(5, 7); } desenhar(); } },
      h("span", { class: "n", text: d.dia }),
      CALST.camada.eventos && n ? h("span", { class: "ev", text: n }) : null,
      CALST.camada.feriados && info ? h("i", { class: `fer fer-${info.tipo}`, title: info.nome }) : null,
      CALST.camada.movimento ? h("span", { class: `mov mov-${mv.nivel}`, "aria-hidden": "true" }, ...Array.from({ length: 4 }, (_, i) => h("i", { class: i < CAL.barras(mv.nivel) ? "on" : "" }))) : null));
  }
  raiz.append(grade);
  raiz.append(h("div", { class: "cal-legenda" }, h("span", {}, h("b", { class: "ev-ex", text: "3" }), " eventos no dia"), h("span", {}, h("i", { class: "fer fer-feriado_nacional" }), " feriado"), h("span", {}, h("i", { class: "fer fer-data_especial" }), " data de grande consumo"), h("span", {}, h("span", { class: "mov mov-alto" }, ...[1, 1, 1, 0].map((o) => h("i", { class: o ? "on" : "" }))), " movimento esperado (1 a 4 barras)")));
  // dia selecionado
  const k = CALST.sel, evs = (porDia[k] || []).slice().sort((a, b) => (a.inicio > b.inicio ? 1 : -1)), info = CAL.infoDia(k), mv = CAL.movimento(k, evs.length);
  const cobertura = k > ate.slice(0, 10) || k < desde.slice(0, 10);
  raiz.append(h("section", { class: "cal-detalhe" }, h("h3", { text: fmtDataLonga(k) }),
    h("div", { class: "linha-chips" }, info ? chip(`${info.nome} · ${CAL.ROTULO_TIPO[info.tipo]}`, CAL.ehFeriado(info) ? "ouro" : "") : null, h("span", { class: `chip mv-${mv.nivel}`, text: `Movimento esperado: ${mv.rotulo}` })),
    h("div", { class: "razoes" }, mv.razoes.map((r) => h("div", {}, h("span", { text: r.txt }), h("b", { text: r.pts ? `+${r.pts}` : "0" }))), h("div", { class: "total" }, h("span", { text: "Total de pontos" }), h("b", { text: mv.pts }))),
    h("h4", { text: `Eventos (${evs.length})` }),
    evs.length ? h("div", { class: "lista" }, evs.slice(0, 40).map((e) => h("div", { style: "display:block" }, h("b", { text: e.titulo }), h("small", { style: "display:block", text: [horaEvento(e), e.local_nome, e.status === "encerrado" ? "encerrado" : null].filter(Boolean).join(" · ") || "horário e local não informados" }),
      h("div", { class: "linha-chips" }, e.categoria ? chip(e.categoria) : null, e.gratuito ? chip("Grátis", "ok") : e.preco_min ? chip("a partir de R$ " + String(e.preco_min).replace(".", ",")) : null, e.data_incerta ? chip("data a confirmar", "warn") : null, seguro(e.url) ? h("a", { class: "chip ouro", href: seguro(e.url), target: "_blank", rel: "noopener", text: "ver evento" }) : null))))
      : h("div", { class: "vazio", text: cobertura ? `Sem dados de eventos neste dia: a coleta atual cobre de ${dh(desde).slice(0, 5)} a ${dh(ate).slice(0, 5)}.` : "Nenhum evento captado para este dia." })));
  // feriados e picos do mês
  const doMes = dias.filter((d) => d.doMes);
  const fer = doMes.filter((d) => CAL.infoDia(d.chave)).map((d) => ({ ...d, info: CAL.infoDia(d.chave) }));
  raiz.append(secao("Feriados e datas do mês", fer.length ? h("div", { class: "lista" }, fer.map((f) => h("button", { class: "linha-cv", style: "width:100%;text-align:left;background:none;border:0;font:inherit;color:inherit", onclick: () => { CALST.sel = f.chave; desenhar(); } }, h("span", {}, h("b", { text: `${String(f.dia).padStart(2, "0")}/${String(CALST.mes).padStart(2, "0")} · ${f.info.nome}` }), h("small", { style: "display:block", text: `${DIAS_SEM[CAL.diaSemana(f.chave)]} · ${CAL.ROTULO_TIPO[f.info.tipo]}` }))))) : h("div", { class: "vazio", text: "Nenhum feriado ou data especial neste mês." })));
  const picos = doMes.map((d) => ({ ...d, mv: CAL.movimento(d.chave, nEv(d.chave)), n: nEv(d.chave) })).sort((a, b) => b.mv.pts - a.mv.pts || b.n - a.n || (a.chave > b.chave ? 1 : -1)).slice(0, 5);
  raiz.append(secao("Dias de maior movimento esperado", h("div", { class: "lista" }, picos.map((p) => h("button", { class: "linha-cv", style: "width:100%;text-align:left;background:none;border:0;font:inherit;color:inherit", onclick: () => { CALST.sel = p.chave; desenhar(); } }, h("span", {}, h("b", { text: `${String(p.dia).padStart(2, "0")}/${String(CALST.mes).padStart(2, "0")} · ${DIAS_SEM[CAL.diaSemana(p.chave)]}` }), h("small", { style: "display:block", text: `${p.n} eventos · ${p.mv.razoes.filter((r) => r.pts).map((r) => r.txt).slice(0, 2).join(", ")}` })), h("span", { class: `chip mv-${p.mv.nivel}`, text: p.mv.rotulo }))))));
  raiz.append(h("div", { class: "aviso-caixa" }, h("b", { text: "Como o movimento é estimado" }), h("p", { text: "É uma estimativa por regras: dia da semana (quinta 1, sexta e sábado 2, domingo 1), eventos captados (1–2: 1 ponto, 3–5: 2, 6 ou mais: 3), feriado, véspera ou emenda (1) e datas de grande consumo, como Dia dos Namorados e Réveillon (1). Soma 0–1 baixo, 2–3 moderado, 4–5 alto, 6 ou mais muito alto." }),
    h("p", { text: "O movimento real dos bares no Google Maps (horários de pico) ainda não está conectado: a API oficial do Google não fornece esse dado, e coletá-lo de outra forma violaria os termos. Para usar dado real é preciso uma fonte autorizada, que posso integrar quando você escolher uma." }),
    h("p", { text: `Eventos: ${num(CALST.eventos.length)} captados, de ${dh(desde).slice(0, 5)} a ${dh(ate).slice(0, 5)}. Dias fora desse período aparecem sem eventos por falta de coleta, não por não haver eventos.` })));
  return raiz;
}

function telaAgendaBots() {
  const agora = Date.now(), linhas = REG.bots.map((b) => ({ b, c: conf(b.id), cb: ctlBot(b.id) }));
  const raiz = h("div", {}, h("p", { class: "sub", text: "Horários em Brasília (America/Sao_Paulo). Bots “Core” seguem a agenda editável; os demais seguem o horário fixo dos workflows." }));
  const prox = linhas.filter((l) => l.c.gerenciado && l.cb && l.cb.proxima_execucao).sort((a, b) => (a.cb.proxima_execucao > b.cb.proxima_execucao ? 1 : -1));
  const conflitos = new Set();
  for (let i = 1; i < prox.length; i++) if (new Date(prox[i].cb.proxima_execucao) - new Date(prox[i - 1].cb.proxima_execucao) < 10 * 60000) { conflitos.add(prox[i].b.id); conflitos.add(prox[i - 1].b.id); }
  raiz.append(secao("Agenda dos bots", linhas.map(({ b, c, cb }) => {
    const e = efetivo(ST[b.id]), atrasada = c.gerenciado && cb && cb.proxima_execucao && new Date(cb.proxima_execucao).getTime() < agora - 15 * 60000;
    const espera = (c.depende_de || []).length ? `aguarda ${(c.depende_de || []).map((i) => meta(i).nome).join(", ")}` : (c.agenda && c.agenda.tipo === "apos" ? `depois de ${(c.agenda.bots || []).map((i) => meta(i).nome).join(", ")}` : null);
    return h("a", { class: "tarefa", href: `#/bot/${b.id}`, style: "display:block;text-decoration:none;color:inherit" },
      h("div", { class: "topo-t" }, h("div", {}, h("b", { text: b.nome }), h("div", { class: "sub", text: c.gerenciado ? (cb ? cb.agenda_texto : "—") : `Horário fixo: ${b.agenda || "—"}` })), chip(ROTULO[e] || e, e === "rodando" ? "run" : e === "erro" ? "err" : "")),
      h("div", { class: "linha-chips" }, c.ativo === false ? chip("Desligado", "warn") : null, c.gerenciado ? chip("Core", "ouro") : chip("Horário fixo"), cb && cb.proxima_execucao ? chip("Próxima " + dh(cb.proxima_execucao) + " (" + quando(cb.proxima_execucao) + ")") : null,
        cb && cb.estatisticas && cb.estatisticas.duracao_media_s ? chip("~" + duracao(cb.estatisticas.duracao_media_s)) : null, conflitos.has(b.id) ? chip("Conflito de horário", "warn") : null, atrasada ? chip("Atrasada", "err") : null, espera ? chip(espera, "warn") : null));
  })));
  raiz.append(h("p", { class: "dica", text: "Toque em um bot para editar horário, dias, intervalo, prioridade e dependências." }));
  return raiz;
}
function telaFila() {
  const filtro = telaFila.filtro || "ativas";
  const ativas = tarefas().filter((t) => ["criada", "aguardando", "programada", "executando", "pausada"].includes(t.estado));
  const fin = tarefas().filter((t) => ["concluida", "concluida_parcial", "cancelada", "expirada", "falhou"].includes(t.estado)).sort((a, b) => ((b.finalizada_em || "") > (a.finalizada_em || "") ? 1 : -1));
  const grupos = { ativas, concluidas: fin.filter((t) => t.estado.startsWith("concluida")), problemas: fin.filter((t) => ["cancelada", "expirada", "falhou"].includes(t.estado)), dlq: dlq().map((t) => ({ ...t, dlq: true })) };
  const raiz = h("div", {});
  const r = CTL.resumo && CTL.resumo.fila;
  raiz.append(h("div", { class: "kpis g4" }, kpi("Na fila", r ? r.na_fila : 0), kpi("Executando", r ? r.executando : 0), kpi("Dead-letter", grupos.dlq.length), kpi("Concorrência máx.", global().max_concorrencia || 1)));
  const filtros = h("div", { class: "filtros", role: "group", "aria-label": "Filtrar tarefas" }, ...[["ativas", "Ativas"], ["concluidas", "Concluídas"], ["problemas", "Canceladas/expiradas"], ["dlq", "Dead-letter"]].map(([k, t]) =>
    h("button", { "aria-pressed": String(filtro === k), onclick: () => { telaFila.filtro = k; desenhar(); } }, `${t} (${grupos[k].length})`)));
  raiz.append(h("div", { style: "margin-top:16px" }, filtros));
  const lista = grupos[filtro];
  raiz.append(...(lista.length ? lista.slice(0, 60).map((t) => linhaTarefa(t)) : [h("div", { class: "lista" }, h("div", { class: "vazio", text: filtro === "dlq" ? "Nenhuma tarefa na dead-letter queue." : "Nenhuma tarefa aqui." }))]));
  raiz.append(h("div", { class: "acoes" }, h("button", { class: "btn", onclick: () => comando({ acao: "cancelar_fila" }, { confirmar: "Cancelar todas as tarefas em espera?" }) }, icone("stop"), "Cancelar fila"), h("button", { class: "btn", onclick: () => comando({ acao: "limpar" }, { confirmar: "Remover tarefas antigas?" }) }, "Limpar antigas")));
  raiz.append(h("p", { class: "dica", text: "A fila é compartilhada: uma tarefa por bot por vez, prioridade crítica > alta > normal > baixa. Falhas são tentadas de novo com espera crescente (backoff com variação) e, esgotadas as tentativas, vão para a dead-letter, de onde você pode reprocessar." }));
  return raiz;
}
const FAIXA_ROT = { alta: "Alta (90–100)", confiavel: "Confiável (75–89)", necessita_revisao: "Necessita revisão (50–74)", baixa_confianca: "Baixa confiança (25–49)", nao_confirmado: "Não confirmado (0–24)" };
const FLAG_ROT = { coordenadas_invalidas: "Coordenadas inválidas", fora_da_area: "Fora da área de São Paulo", coordenada_aproximada: "Coordenada aproximada", endereco_incompleto: "Sem rua", sem_numero: "Sem número", sem_bairro: "Sem bairro", sem_cep: "Sem CEP", cep_invalido: "CEP inválido", cep_fora_de_sp: "CEP fora de SP capital" };
const DUP_ROT = { duplicado_confirmado: "Duplicados confirmados", possivel_duplicado: "Possíveis duplicados", unidade_diferente: "Unidades diferentes (não unidas)" };
function telaRevisao() {
  const raiz = h("div", {});
  if (!REV) return raiz.append(h("div", { class: "aviso-caixa", text: "O Revisor ainda não rodou. Abra Bots → Revisor → Executar agora. Nenhum número aparece antes de haver dados reais." })) || raiz;
  raiz.append(h("div", { class: "kpis g4" }, kpi("Lugares analisados", REV.total), kpi("Publicáveis", REV.publicaveis, "score ≥ " + REV.config.minimo_para_publicar), kpi("Para revisar", REV.aguardando_revisao),
    kpi("Confiabilidade média", String(REV.medias.confiabilidade).replace(".", ","), "de 100"), kpi("Completude média", String(REV.medias.completude).replace(".", ","), "de 100"), kpi("Duplicados ligados", REV.duplicados_relacionados)));
  const max = Math.max(1, ...Object.values(REV.faixas));
  const linhas = (obj, rot) => h("div", { class: "barras-dia" }, Object.entries(obj).sort((a, b) => b[1] - a[1]).map(([k, v]) => h("div", {}, h("span", { text: rot[k] || bonito(k) }), h("i", { style: `width:${Math.max(2, (v / Math.max(1, ...Object.values(obj))) * 100)}%` }), h("b", { style: "color:var(--ink)", text: num(v) }))));
  raiz.append(secao("Confiabilidade (0–100)", linhas(REV.faixas, FAIXA_ROT)));
  raiz.append(secao("Problemas de localização", Object.keys(REV.flags).length ? linhas(REV.flags, FLAG_ROT) : h("div", { class: "vazio", text: "Nenhum problema encontrado." })));
  raiz.append(secao("Duplicidade", Object.keys(REV.duplicidade).length ? linhas(REV.duplicidade, DUP_ROT) : h("div", { class: "vazio", text: "Nenhum par encontrado." })));
  raiz.append(secao("Por fonte", h("div", { class: "lista" }, Object.entries(REV.por_fonte).map(([f, c]) => h("div", { style: "display:block" }, h("b", { text: f }), h("div", { class: "minis" }, Object.entries(c).map(([k, v]) => h("span", {}, `${FAIXA_ROT[k] || k} `, h("b", { text: num(v) }))))))))); 
  raiz.append(h("p", { class: "dica", text: `Gerado em ${dh(REV.gerado_em)}. O score soma: fontes independentes (até ${REV.config.pesos.fontes}), nome (${REV.config.pesos.nome}), localização (${REV.config.pesos.geo}), endereço (${REV.config.pesos.endereco}), foto rastreável (${REV.config.pesos.visual}) e atualidade (${REV.config.pesos.atualidade}). Fontes copiadas entre si contam uma vez só; faltar Instagram, cardápio ou telefone não tira pontos. A lista caso a caso e os botões Aprovar/Rejeitar ainda não existem.` }));
  return raiz;
}

/* ---------- Inteligência → Cobertura geográfica ---------- */
const COB = { carregado: false, carregando: false, erro: null, resumo: null, bairros: null, metricas: null, categorias: null, prioridades: null, historico: null };
const FILTRO_COB = { zona: null, status: null };
const CV_ROT = { muito_boa: "Muito boa", boa: "Boa", moderada: "Moderada", baixa: "Baixa", critica: "Crítica", desconhecida: "Desconhecida" };
const TERR_ROT = { confirmed: "Confirmado", probable: "Provável", approximate: "Aproximado", unknown: "Desconhecido", boundary_conflict: "Perto da divisa" };
const SCANNER_ROT = (s) => s.nome + (s.disponivel ? "" : " (ainda não existe)");
async function lerGz(caminho) {
  const base = PARAMS.get("base"); let url, init = { cache: "no-store" };
  if (base) url = base + caminho.split("/").pop();
  else if (cfg.token) { url = `https://api.github.com/repos/${cfg.repo}/contents/${caminho}?ref=${cfg.dados}`; init.headers = { Authorization: `Bearer ${cfg.token}`, Accept: "application/vnd.github.raw+json" }; }
  else url = `https://raw.githubusercontent.com/${cfg.repo}/${cfg.dados}/${caminho}?t=${Date.now()}`;
  const r = await fetch(url, init);
  if (r.status === 404) return null;
  if (!r.ok) throw new Error("HTTP " + r.status);
  if (typeof DecompressionStream === "undefined") throw new Error("Este navegador não abre arquivos .gz");
  return new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).json();
}
async function carregarCobertura() {
  if (COB.carregando || COB.carregado) return; COB.carregando = true;
  try {
    const [resumo, bairros, metricas, categorias, prioridades, historico] = await Promise.all([lerJson(cfg.dados, "data/coverage_summary.json", PARAMS.get("base")),
      ...["neighborhoods", "metrics", "categories", "priorities", "history"].map((n) => lerGz(`data/coverage_${n}.json.gz`))]);
    Object.assign(COB, { resumo, bairros, metricas, categorias, prioridades, historico, carregado: !!(resumo && bairros && metricas), erro: resumo ? null : "nao-gerado" });
  } catch (e) { COB.erro = String(e.message || e); }
  COB.carregando = false; desenhar();
}
const mCob = (id) => ((COB.metricas && COB.metricas.metricas) || []).find((m) => m.id === id);
const bCob = (id) => ((COB.bairros && COB.bairros.distritos) || []).find((b) => b.id === id);
const rotCat = (c) => ({ eventos: "Eventos gastronômicos" }[c]) || (COB.resumo && (COB.resumo.categorias_rotulos || {})[c]) || bonito(c);
function mapaSvg(onClick) {
  const ds = COB.bairros.distritos, NS = "http://www.w3.org/2000/svg";
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (const d of ds) for (const pol of d.geometry) for (const [x, y] of pol[0]) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
  const k = Math.cos((-23.55 * Math.PI) / 180), K = 1000 / ((x1 - x0) * k), H = (y1 - y0) * K;
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", `0 0 1000 ${H.toFixed(0)}`); svg.setAttribute("class", "mapa-cv"); svg.setAttribute("role", "group"); svg.setAttribute("aria-label", "Mapa de cobertura dos distritos de São Paulo");
  for (const d of ds) {
    const m = mCob(d.id) || { status: "desconhecida" };
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", d.geometry.map((pol) => pol.map((anel) => "M" + anel.map(([x, y]) => `${((x - x0) * k * K).toFixed(1)},${((y1 - y) * K).toFixed(1)}`).join("L") + "Z").join("")).join(""));
    p.setAttribute("fill-rule", "evenodd"); p.setAttribute("class", `cv cv-${m.status}` + (FILTRO_COB.zona && d.zone !== FILTRO_COB.zona || FILTRO_COB.status && m.status !== FILTRO_COB.status ? " apagado" : ""));
    p.setAttribute("tabindex", "0"); p.setAttribute("role", "link");
    const rot = `${d.name}, zona ${d.zone}: cobertura ${CV_ROT[m.status].toLowerCase()}` + (m.coverage_score != null ? `, score ${m.coverage_score}` : "");
    p.setAttribute("aria-label", rot);
    const t = document.createElementNS(NS, "title"); t.textContent = rot; p.append(t);
    p.addEventListener("click", () => onClick(d.id)); p.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onClick(d.id); } });
    svg.append(p);
  }
  return svg;
}
function telaCobertura() {
  const raiz = h("div", {});
  if (!COB.carregado) { carregarCobertura(); return raiz.append(h("div", { class: "aviso-caixa", text: COB.erro === "nao-gerado" ? "A análise de cobertura ainda não foi gerada. Abra Bots → Cobertura geográfica → Executar agora." : COB.erro ? "Não consegui carregar a cobertura: " + COB.erro : "Carregando o mapa e os indicadores…" })) || raiz; }
  const r = COB.resumo, ms = COB.metricas.metricas;
  raiz.append(h("p", { class: "dica", style: "margin-top:0", text: r.situacao }));
  raiz.append(h("div", { class: "kpis g4" }, kpi("Distritos mapeados", r.distritos_mapeados, "fonte oficial da Prefeitura"), kpi("Pesquisados", r.distritos_pesquisados, "nenhuma busca por distrito ainda"), kpi("Score médio", String(r.score_medio).replace(".", ","), "de 100"),
    kpi("Lugares analisados", r.lugares_total), kpi("Confiáveis", r.lugares_confiaveis, "score ≥ 75"), kpi("Aguardando revisão", r.lugares_aguardando_revisao), kpi("Categorias", r.categorias_identificadas), kpi("Bairro confirmado", 0, "sem malha oficial de bairros")));
  const mk = (campo, itens) => h("div", { class: "filtros", role: "group", "aria-label": "Filtro " + campo }, h("button", { "aria-pressed": FILTRO_COB[campo] == null, onclick: () => { FILTRO_COB[campo] = null; desenhar(); } }, "Todos"),
    ...itens.map(([v, t, n]) => h("button", { "aria-pressed": FILTRO_COB[campo] === v, onclick: () => { FILTRO_COB[campo] = FILTRO_COB[campo] === v ? null : v; desenhar(); } }, n != null ? `${t} (${n})` : t)));
  raiz.append(secao("Mapa", mk("status", Object.keys(CV_ROT).map((k) => [k, CV_ROT[k], r.faixas[k] || 0])), mk("zona", ["Centro", "Norte", "Sul", "Leste", "Oeste"].map((z) => [z, z, r.por_zona[z].distritos])), h("div", { class: "mapa-caixa" }, mapaSvg((id) => { location.hash = "#/cobertura/" + id; })),
    h("p", { class: "dica", text: "Toque num distrito para abrir. A cor indica a faixa; o nome da faixa também aparece nos filtros e nas listas." })));
  const linha = (m) => h("a", { class: "linha-cv", href: "#/cobertura/" + m.id }, h("span", {}, h("b", { text: m.nome }), h("small", { text: ` ${m.zona} · ${num(m.lugares)} lugares` })), h("span", { class: `chip cvchip-${m.status}`, text: `${CV_ROT[m.status]} · ${m.score}` }));
  raiz.append(secao("Maiores lacunas de cobertura", h("div", { class: "lista" }, r.maiores_lacunas.map(linha))));
  raiz.append(secao("Mais bem cobertos", h("div", { class: "lista" }, r.melhores.map(linha))));
  raiz.append(secao("Para onde ir primeiro", h("div", { class: "lista" }, r.regioes_para_explorar.map((x) => h("a", { class: "linha-cv", href: "#/cobertura/" + x.id, style: "display:block" }, h("b", { text: `Prioridade ${x.prioridade} — ${x.nome}` }), h("small", { style: "display:block", text: x.motivo }))))));
  raiz.append(secao("Categorias menos encontradas", h("div", { class: "lista" }, r.categorias_menos_encontradas.map((c) => h("div", {}, h("span", { text: c.rotulo }), h("b", { text: num(c.lugares) + " lugares" }))))));
  raiz.append(secao("Scanners sugeridos", h("div", { class: "lista" }, r.scanners_sugeridos.map((s) => h("div", {}, h("span", { text: s.nome }), h("small", { text: s.disponivel ? `${s.distritos} dos 5 distritos prioritários` : `${s.distritos} dos 5 · ainda não construído` }))))));
  if (r.comparacao) raiz.append(secao("Desde o snapshot anterior", h("p", { class: "dica", text: `${r.comparacao.de} → ${r.comparacao.para}: ${r.comparacao.melhoraram.length} distritos melhoraram, ${r.comparacao.pioraram.length} pioraram, ${num(r.comparacao.novos_lugares)} lugares novos.` })));
  else raiz.append(secao("Evolução", h("p", { class: "dica", text: "O histórico começou agora. A comparação aparece a partir do segundo dia de análise." })));
  raiz.append(h("p", { class: "dica", text: "Limites: " + r.limites.join(" ") + ` Dados geográficos: ${r.fonte_geografica}. Gerado em ${dh(r.gerado_em)}.` }));
  return raiz;
}
function detalheCobertura(id) {
  const raiz = h("div", {}, h("a", { class: "voltar", href: "#/cobertura" }, icone("back"), "Cobertura"));
  if (!COB.carregado) { carregarCobertura(); return raiz.append(h("div", { class: "aviso-caixa", text: "Carregando…" })) || raiz; }
  const b = bCob(id), m = mCob(id);
  if (!b || !m) return raiz.append(h("div", { class: "vazio", text: "Distrito não encontrado." })) || raiz;
  const cats = COB.categorias.categorias.filter((c) => c.neighborhood_id === id), pri = COB.prioridades.prioridades.filter((p) => p.neighborhood_id === id);
  const pd = pri.find((p) => p.category == null);
  raiz.append(h("h2", { style: "margin:8px 0 2px", text: b.name }), h("div", { class: "linha-chips" }, chip(`Zona ${b.zone}`), chip(b.subprefecture ? "Subprefeitura " + b.subprefecture : "Subprefeitura —"), h("span", { class: `chip cvchip-${m.status}`, text: `Cobertura ${CV_ROT[m.status].toLowerCase()}${m.coverage_score != null ? " · " + m.coverage_score : ""}` })));
  raiz.append(h("div", { class: "kpis g4", style: "margin-top:10px" }, kpi("Lugares", m.total_places), kpi("Publicáveis", m.publishable_places), kpi("Para revisar", m.review_places), kpi("Baixa confiança", m.low_confidence_places),
    kpi("Localização aproximada", m.approximate_location_places), kpi("Sem bairro confirmado", m.unconfirmed_neighborhood_places, "distrito é o nível oficial"), kpi("Diversidade", String(m.diversity_score).replace(".", ","), `${m.category_count} categorias`), kpi("Prioridade de coleta", pd ? pd.priority_score : "—")));
  if (m.coverage_score == null) raiz.append(h("div", { class: "aviso-caixa", text: "Poucos dados para avaliar. Isso é falta de informação, não ausência de gastronomia." }));
  else raiz.append(secao("Como o score foi composto", h("div", { class: "barras-dia" }, Object.entries(m.componentes).map(([k, v]) => h("div", {}, h("span", { text: ({ densidade: "Densidade", diversidade: "Diversidade", confiabilidade: "Confiabilidade", precisao: "Precisão", experiencias: "Experiências", atualidade: "Atualidade" })[k] }), h("i", { style: `width:${Math.max(2, v * 100)}%` }), h("b", { style: "color:var(--ink)", text: `${Math.round(v * 100)}%` })))), h("p", { class: "dica", text: `Densidade ${String(m.density_per_km2).replace(".", ",")} lugares/km² (meta relativa da cidade ${String(COB.metricas.meta_densidade_por_km2).replace(".", ",")}). Concentração: ${m.dominant_category ? rotCat(m.dominant_category) + ", índice " + String(m.concentration_index).replace(".", ",") : "—"}.` })));
  const presentes = cats.filter((c) => c.place_count > 0).sort((a, c) => c.place_count - a.place_count), falta = cats.filter((c) => c.place_count === 0);
  const maxc = Math.max(1, ...presentes.map((c) => c.place_count));
  raiz.append(secao("Categorias presentes", presentes.length ? h("div", { class: "barras-dia" }, presentes.map((c) => h("div", {}, h("span", { text: rotCat(c.category) }), h("i", { style: `width:${Math.max(2, (c.place_count / maxc) * 100)}%` }), h("b", { style: "color:var(--ink)", text: num(c.place_count) })))) : h("div", { class: "vazio", text: "Nenhuma categoria detectada." })));
  raiz.append(secao("Categorias ausentes", falta.length ? h("div", { class: "linha-chips" }, falta.map((c) => chip(rotCat(c.category)))) : h("div", { class: "vazio", text: "Nenhuma categoria da cidade está ausente aqui." })));
  if (pd) raiz.append(secao("Recomendação de coleta", h("div", { class: "lista" }, h("div", { style: "display:block" }, h("b", { text: `Prioridade ${pd.priority_score}` }), h("small", { style: "display:block", text: pd.priority_reason }), h("small", { style: "display:block", text: "Objetivo: " + pd.objective }), h("small", { style: "display:block", text: "Scanners: " + pd.recommended_scanners.map(SCANNER_ROT).join(", ") })))));
  const lac = pri.filter((p) => p.category).slice(0, 6);
  if (lac.length) raiz.append(secao("Possíveis lacunas por categoria", h("div", { class: "lista" }, lac.map((p) => h("div", { style: "display:block" }, h("b", { text: `${rotCat(p.category)} · ${p.priority_score}` }), h("small", { style: "display:block", text: p.priority_reason }),
    pesquisaveis.has(p.category) ? h("button", { class: "btn", style: "margin-top:6px", onclick: () => comando({ acao: "enfileirar", bot: "geo_scanner", prioridade: "normal", parametros: { distrito: id, categoria: p.category, max_tarefas: "1" } }, { confirmar: `Pesquisar ${rotCat(p.category)} em ${b.name} no OpenStreetMap?` }) }, icone("play"), "Pesquisar esta categoria") : h("small", { style: "display:block", text: "Sem fonte automática para esta categoria ainda." }))))));
  const hist = COB.historico.snapshots.filter((s) => s.distritos[id]);
  raiz.append(secao("Histórico", hist.length ? h("div", { class: "lista" }, hist.slice(-8).reverse().map((s) => h("div", {}, h("span", { text: s.snapshot_date }), h("small", { text: `${num(s.distritos[id].total_places)} lugares · cobertura ${s.distritos[id].coverage_score ?? "—"}` })))) : h("div", { class: "vazio", text: "Sem snapshots." }),
    (() => { const bs = COB.historico.buscas.filter((x) => x.neighborhood_id === id).slice(-6).reverse(); return bs.length ? h("div", { class: "lista" }, bs.map((x) => h("div", {}, h("span", { text: `${(x.search_started_at || "").slice(0, 10)} · ${rotCat(x.category)}` }), h("small", { text: x.status === "concluida" ? `${x.results_found} achados · ${x.new_places} novos` : "falhou" })))) : h("p", { class: "dica", text: "Nenhuma busca por distrito foi feita aqui ainda." }); })()));
  const pesquisaveis = new Set(COB.resumo.geo_categorias || []);
  raiz.append(h("div", { class: "acoes" },
    h("button", { class: "btn prim", onclick: () => comando({ acao: "enfileirar", bot: "geo_scanner", prioridade: "normal", parametros: { distrito: id, max_tarefas: "3" } }, { confirmar: `Pesquisar ${b.name} no OpenStreetMap? Roda até 3 buscas das categorias mais prioritárias; o resultado vira descoberta aguardando validação.` }) }, icone("play"), "Pesquisar este distrito"),
    h("button", { class: "btn", onclick: () => comando({ acao: "enfileirar", bot: "cobertura", prioridade: "normal" }) }, icone("refresh"), "Atualizar análise"),
    h("button", { class: "btn", onclick: () => { const blob = new Blob([JSON.stringify({ distrito: { ...b, geometry: undefined }, metricas: m, categorias: cats, prioridades: pri, historico: hist }, null, 1)], { type: "application/json" }); const a = h("a", { href: URL.createObjectURL(blob), download: `cobertura-${id}.json` }); document.body.append(a); a.click(); a.remove(); } }, icone("ext"), "Exportar dados")));
  raiz.append(h("p", { class: "dica", text: "A cobertura só recomenda. Pesquisar dispara apenas o Geo Scanner (OpenStreetMap), com confirmação; Web e Instagram ainda não existem." }));
  return raiz;
}

/* ---------- Descobertas ---------- */
const DESC = { carregado: false, carregando: false, erro: null, lista: [] };
const FILTRO_DESC = { status: null, zona: null };
async function carregarDescobertas() {
  if (DESC.carregando || DESC.carregado) return; DESC.carregando = true;
  try { const o = await lerGz("data/descobertas.json.gz"); DESC.lista = o ? o.descobertas : []; DESC.carregado = true; DESC.erro = o ? null : "nao-gerado"; if (!COB.carregado) await carregarCobertura(); } catch (e) { DESC.erro = String(e.message || e); }
  DESC.carregando = false; desenhar();
}
function telaDescobertas() {
  const raiz = h("div", {});
  if (!DESC.carregado) { carregarDescobertas(); return raiz.append(h("div", { class: "aviso-caixa", text: DESC.erro === "nao-gerado" ? "Nenhuma descoberta ainda. Abra Bots → Geo Scanner → Executar agora." : DESC.erro ? "Não consegui carregar: " + DESC.erro : "Carregando…" })) || raiz; }
  const l = DESC.lista, r = COB.resumo;
  const filtradas = l.filter((x) => (!FILTRO_DESC.status || x.status === FILTRO_DESC.status) && (!FILTRO_DESC.zona || x.zona === FILTRO_DESC.zona)).sort((a, b) => b.descoberto_em.localeCompare(a.descoberto_em));
  raiz.append(h("div", { class: "kpis g4" }, kpi("Descobertas", l.length), kpi("Novas", l.filter((x) => x.status === "novo").length), kpi("Possível duplicado", l.filter((x) => x.status === "possivel_duplicado").length),
    kpi("Buscas feitas", r && r.buscas ? r.buscas.total : "—"), kpi("Buscas com falha", r && r.buscas ? r.buscas.falhas : "—"), kpi("Distritos pesquisados", r ? r.distritos_pesquisados : "—", "de 96")));
  const mk = (campo, itens) => h("div", { class: "filtros", role: "group" }, h("button", { "aria-pressed": FILTRO_DESC[campo] == null, onclick: () => { FILTRO_DESC[campo] = null; desenhar(); } }, "Todos"), ...itens.map(([v, t]) => h("button", { "aria-pressed": FILTRO_DESC[campo] === v, onclick: () => { FILTRO_DESC[campo] = FILTRO_DESC[campo] === v ? null : v; desenhar(); } }, t)));
  raiz.append(secao("Filtros", mk("status", [["novo", "Novas"], ["possivel_duplicado", "Possível duplicado"]]), mk("zona", ["Centro", "Norte", "Sul", "Leste", "Oeste"].map((z) => [z, z]))));
  const rotD = (id) => { const b = bCob(id); return b ? b.name : id; };
  raiz.append(secao(`Mais recentes (${num(filtradas.length)})`, filtradas.length ? h("div", { class: "lista" }, filtradas.slice(0, 80).map((x) => h("div", { style: "display:block" },
    h("b", { text: x.nome }), h("small", { style: "display:block", text: `${rotD(x.distrito)} · zona ${x.zona} · ${x.categorias.map(rotCat).join(", ")}` }),
    h("div", { class: "linha-chips" }, chip(x.status === "novo" ? "Nova" : "Possível duplicado", x.status === "novo" ? "ok" : "warn"), chip("Aguardando validação"), /^(node|way|relation)\/\d+$/.test(x.fonte_id) ? h("a", { href: `https://www.openstreetmap.org/${x.fonte_id}`, target: "_blank", rel: "noopener", class: "chip ouro", text: "ver no OpenStreetMap" }) : null)))) : h("div", { class: "vazio", text: "Nenhuma descoberta com esses filtros." })));
  raiz.append(h("p", { class: "dica", text: "Descobertas são lugares que o Geo Scanner achou no OpenStreetMap e que ainda não estão na base. Nenhuma é publicada no app automaticamente: ficam aguardando validação. Os botões Aprovar, Rejeitar e Vincular ainda não existem." }));
  return raiz;
}

/* ---------- Chat: monitor no estilo Telegram (conversa por bot + feed geral). Só mostra o que os bots e o Core registraram de verdade ---------- */
const CHAVE_VISTO = "turiz-chat-visto", CHAVE_INI = "turiz-chat-inicio";
const lerVisto = () => { try { return JSON.parse(localStorage.getItem(CHAVE_VISTO) || "{}"); } catch { return {}; } };
let VISTO = lerVisto();
try { if (!localStorage.getItem(CHAVE_INI)) localStorage.setItem(CHAVE_INI, new Date().toISOString()); } catch { /* sem armazenamento */ }
const INICIO_CHAT = (() => { try { return localStorage.getItem(CHAVE_INI) || ""; } catch { return ""; } })();
function marcarVisto(id) { VISTO[id] = new Date().toISOString(); try { localStorage.setItem(CHAVE_VISTO, JSON.stringify(VISTO)); } catch { /* sem armazenamento */ } }
const RES_CONT = { captados: "captados", novos: "novos", atualizados: "atualizados", duplicados: "duplicados", falhas: "falhas" };
function resumoContagem(c) { return Object.entries(c || {}).filter(([, v]) => v).slice(0, 4).map(([k, v]) => `${num(v)} ${(RES_CONT[k] || k.replace(/_/g, " "))}`).join(" · "); }
function mensagensBot(id) {
  const m = [], s = ST[id];
  if (s) {
    for (const x of s.historico || []) {
      if (!x.fim) continue;
      const resumo = resumoContagem(x.contagem), d = x.inicio ? Math.max(0, Math.round((new Date(x.fim) - new Date(x.inicio)) / 1000)) : null;
      m.push({ bot: id, t: x.fim, tipo: x.estado === "erro" ? "erro" : x.estado === "avisos" ? "aviso" : "ok", txt: `${ROTULO[x.estado] || x.estado}${resumo ? " — " + resumo : ""}${d != null ? " · " + duracao(d) : ""}${x.mensagem ? "\n" + x.mensagem : ""}`, link: seguro(x.run_url) });
    }
    if (s.iniciado_em) m.push({ bot: id, t: s.iniciado_em, tipo: "info", txt: "Execução iniciada" });
    for (const l of s.log || []) {
      const t = l.txt || "";
      if (!l.t || t === "início") continue;
      m.push({ bot: id, t: l.t, tipo: /^AVISO/i.test(t) ? "aviso" : /^(ERRO|FALHA)/i.test(t) ? "erro" : "info", txt: t.replace(/^AVISO:\s*/i, "") });
    }
    for (const l of s.itens || []) if (l.t && l.txt) m.push({ bot: id, t: l.t, tipo: "item", txt: l.txt });
  }
  for (const x of tarefas().filter((x) => x.bot === id).slice(-8)) {
    if (x.criada_em) m.push({ bot: id, t: x.criada_em, tipo: "core", txt: `Core: tarefa criada (${x.origem || "—"}, prioridade ${PRIO[x.prioridade] || x.prioridade})` });
    if (x.iniciada_em) m.push({ bot: id, t: x.iniciada_em, tipo: "core", txt: `Core: tarefa iniciada (tentativa ${x.tentativas})` });
    if (x.finalizada_em) m.push({ bot: id, t: x.finalizada_em, tipo: "core", txt: `Core: tarefa ${(x.estado || "").replace(/_/g, " ")}${x.erro ? " — " + String(x.erro).slice(0, 120) : ""}` });
  }
  return m.filter((x) => x.t && !isNaN(new Date(x.t))).sort((a, b) => new Date(a.t) - new Date(b.t));
}
const diaRot = (iso) => { const d = FMT_DIA.format(new Date(iso)), hoje = FMT_DIA.format(new Date()), ontem = FMT_DIA.format(new Date(Date.now() - 864e5)); return d === hoje ? "Hoje" : d === ontem ? "Ontem" : d; };
const hm = (iso) => { try { return new Date(iso).toLocaleTimeString("pt-BR", { timeZone: TZ, hour: "2-digit", minute: "2-digit" }); } catch { return ""; } };
function avatar(b, e) { return h("div", { class: `avatar av-${e}` }, icone(b.icone)); }
function statusLinha(b) {
  const s = ST[b.id], e = efetivo(s);
  if (e === "rodando") return `rodando · ${s.percentual ?? 0}%${s.atual ? " · " + s.atual : ""}`;
  if (e === "nunca") return "ainda não rodou";
  if (s && s.finalizado_em) return `${(ROTULO[e] || e).toLowerCase()} · ${quando(s.finalizado_em)}`;
  return (ROTULO[e] || e).toLowerCase();
}
function atualizarPontinho() {
  const pt = document.getElementById("pt-chat"); if (!pt) return;
  const nao = REG.bots.some((b) => mensagensBot(b.id).some((x) => x.t > Math.max(VISTO[b.id] || "", INICIO_CHAT) && x.tipo !== "core" && x.tipo !== "info"));
  pt.hidden = !nao || rota().tela === "chat";
}

/* ---------- ícones SVG dos bots (traço fino, 24×24): um desenho para cada bot ---------- */
const SVG_BOT = {
  osm: '<path d="M3 6.5l6-2.5 6 2.5 6-2.5v13.5l-6 2.5-6-2.5-6 2.5z"/><path d="M9 4v13.5M15 6.5V20"/>',
  receita: '<path d="M3 10l9-6 9 6zM4 20h16M6.5 20V10.5M10.2 20V10.5M13.8 20V10.5M17.5 20V10.5"/>',
  sites: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.8 2.5 2.8 15.5 0 18M12 3c-2.8 2.5-2.8 15.5 0 18"/>',
  google: '<path d="M12 21s6.5-5.6 6.5-11a6.5 6.5 0 1 0-13 0c0 5.4 6.5 11 6.5 11z"/><path d="M12 6.8l1.3 2.6 2.8.4-2 2 .5 2.8-2.6-1.4-2.6 1.4.5-2.8-2-2 2.8-.4z"/>',
  enderecos: '<path d="M12 3v18M8 21h8"/><path d="M12 5h6.5l1.8 2.5-1.8 2.5H12zM12 12H5.5L3.7 14.2 5.5 16.5H12"/>',
  imagens: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M4 17l5-4.5 3.5 3 3-2.5 4.5 4"/>',
  instagram: '<circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="6" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8.2 10.8l7.6-3.6M8.2 13.2l7.6 3.6"/>',
  cardapios: '<path d="M7 3v7a2 2 0 0 0 4 0V3M9 10v11M16 21V3c-2 2-3 5-3 8h3"/>',
  fotos: '<path d="M4 8h3l1.5-2h7L17 8h3v11H4z"/><circle cx="12" cy="13.5" r="3.5"/>',
  eventos: '<rect x="4" y="5.5" width="16" height="14.5" rx="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/><path d="M12 12.4l1 2 2.2.3-1.6 1.5.4 2.2-2-1.1-2 1.1.4-2.2-1.6-1.5 2.2-.3z"/>',
  deduplicador: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  location_check: '<path d="M12 21s6.5-5.6 6.5-11a6.5 6.5 0 1 0-13 0c0 5.4 6.5 11 6.5 11z"/><path d="M9.2 10l2 2 3.6-3.8"/>',
  revisor: '<path d="M12 3l7 3v5.5c0 4.5-3 8-7 9.5-4-1.5-7-5-7-9.5V6z"/><path d="M8.7 12l2.3 2.3 4.4-4.6"/>',
  cobertura: '<path d="M4 4h16v16H4zM4 9.3h16M4 14.7h16M9.3 4v16M14.7 4v16"/><path d="M9.3 9.3h5.4v5.4H9.3z"/>',
  geo_scanner: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.2"/><path d="M12 12l5.5-5.5M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3"/>',
  mapeamento: '<path d="M12 3l9 4.8-9 4.8-9-4.8z"/><path d="M3 12.3l9 4.8 9-4.8M3 16.8l9 4.8 9-4.8"/>',
  turiz_app: '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M10.5 18.5h3"/><path d="M10 8.5h4M10 11.5h4"/>',
  inteligencia: '<path d="M4 18l4.5-5 3.5 3 6-7"/><circle cx="18" cy="9" r="1.6"/><path d="M4 21h16"/><path d="M9.5 5.5l1 -2 1 2 2 1-2 1-1 2-1-2-2-1z"/>',
  omnidata: '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="3.8" r="1.6"/><circle cx="19.1" cy="16.1" r="1.6"/><circle cx="4.9" cy="16.1" r="1.6"/><path d="M12 5.4V9M17.7 15.3l-3.1-1.8M6.3 15.3l3.1-1.8"/>',
  editorial: '<path d="M5 4.5h11.5v15H6.5A1.5 1.5 0 0 1 5 18z"/><path d="M16.5 8H19v10a1.5 1.5 0 0 1-3 0M8 8.5h5.5M8 11.5h5.5M8 14.5h3.5"/>',
  enriquecimento: '<circle cx="11" cy="11" r="7"/><path d="M4 11h14M11 4c2.2 2 2.2 12 0 14M11 4c-2.2 2-2.2 12 0 14"/><path d="M16.2 16.2l4.3 4.3"/>',
  descoberta_sites: '<circle cx="12" cy="12" r="8.5"/><path d="M15.6 8.4l-2.1 5.1-5.1 2.1 2.1-5.1z"/><path d="M12 3.5v1.8M12 18.7v1.8M3.5 12h1.8M18.7 12h1.8"/>',
  wikidata: '<path d="M4 6v12M7.5 6v12M11 6v12"/><path d="M14.5 6.5l2.2 11 2.3-11"/><path d="M19.5 6v12"/>',
  social: '<rect x="3.5" y="5" width="11" height="8" rx="2"/><path d="M6.5 13v3l3-3"/><rect x="11" y="10" width="9.5" height="7" rx="2"/><path d="M17.5 17v2.5l-2.5-2.5"/>',
  todos: '<path d="M4 6h16M4 12h16M4 18h10"/>',
};
function iconeBot(id, estado) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("class", "i"); s.setAttribute("aria-hidden", "true"); s.innerHTML = SVG_BOT[id] || ICONES[meta(id).icone] || ICONES.globe;     // só desenhos estáticos deste arquivo
  return h("span", { class: `bicon${estado === "rodando" ? " viva" : ""}` }, s, estado ? h("i", { class: `sdot ${estado}`, title: ROTULO[estado] || estado }) : null);
}

/* ---------- Mapeamento de itens (data/mapeamento.json): quanto de cada item já está na base do Turiz ---------- */
const MAPE = { dados: null };
const botMape = (id) => (MAPE.dados && MAPE.dados.bots && MAPE.dados.bots[id]) || null;
const ITEM_ABERTO = new Set();
const pctTxt = (v) => `${String(v).replace(".", ",")}%`;
function itemMapeado(chaveBot, it) {
  const chave = chaveBot + ":" + it.id + (it.chave || ""), nao = it.coletado === false, tem = it.pct != null;
  const largura = nao ? 0 : tem ? Math.max(it.pct > 0 ? 1.5 : 0, Math.min(100, it.pct)) : 0;
  return h("details", { class: `item${nao ? " nao-coletado" : ""}`, ...(ITEM_ABERTO.has(chave) ? { open: true } : {}), ontoggle: (e) => { if (e.target.open) ITEM_ABERTO.add(chave); else ITEM_ABERTO.delete(chave); } },
    h("summary", {}, h("div", { class: "topo-i" }, h("span", { class: "nome", text: it.nome }), h("span", { class: `pct${nao ? " nada" : ""}`, text: nao ? "ainda não coletado" : tem ? pctTxt(it.pct) : num(it.n) })),
      h("div", { class: "barra", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": tem ? it.pct : 0, "aria-label": it.nome }, h("i", { style: `width:${largura}%` })),
      h("div", { class: "contagem" }, h("span", { text: nao ? "o bot ainda não busca este item" : it.total != null ? `${num(it.n)} de ${num(it.total)}` : num(it.n) }), h("span", { text: it.zonas ? "por zona ▾" : "" }))),
    h("div", { class: "miolo" }, it.zonas ? Object.entries(it.zonas).map(([z, v]) => h("div", { class: "zona" }, h("span", { text: z }), h("i", { style: `width:${Math.max(v.pct > 0 ? 1.5 : 0, v.pct)}%` }), h("b", { text: pctTxt(v.pct) }))) : null,
      it.nota ? h("p", { class: "nota", text: it.nota }) : null, !it.zonas && !it.nota ? h("p", { class: "nota", text: "Sem detalhe por zona para este item." }) : null));
}
const NOME_CHAVE_BOT = (id) => meta(id).nome;

/* ---------- Início ---------- */
function telaGeral() {
  const ids = REG.bots.map((b) => b.id), g = global(), raiz = h("div", {}), hist = historicoGeral();
  const rodando = REG.bots.filter((b) => efetivo(ST[b.id]) === "rodando");
  const problemas = REG.bots.filter((b) => ["erro", "semsinal"].includes(efetivo(ST[b.id])));
  const espera = REG.bots.filter((b) => efetivo(ST[b.id]).startsWith("aguardando"));
  const base = MAPE.dados && MAPE.dados.base;
  if (redeErro) raiz.append(h("div", { class: "alerta" }, h("b", { text: "Sem conexão" }), "Não consegui falar com o GitHub agora; o que aparece pode estar desatualizado."));
  if (g.pausado) raiz.append(h("div", { class: "alerta" }, h("b", { text: "Automação pausada" }), "Nenhum bot inicia enquanto a pausa geral estiver ligada. Retome em Sistema."));
  raiz.append(h("div", { class: "destaque" },
    h("div", {}, h("b", {}, base ? String(base.pct_medio).replace(".", ",") : "—", h("em", { text: "%" })), h("span", { text: "da base mapeada" })),
    h("div", {}, h("b", { text: MAPE.dados ? num(MAPE.dados.total_lugares) : "—" }), h("span", { text: "lugares" })),
    h("div", {}, h("b", { text: MAPE.dados ? num(MAPE.dados.total_eventos) : (ST.eventos && ST.eventos.totais && ST.eventos.totais.eventos) || "—" }), h("span", { text: "eventos" }))));
  if (base) raiz.append(h("p", { class: "dica", text: `Média de ${base.itens.length} itens-chave de cada lugar (endereço, telefone, site, horário, imagem, cardápio, Instagram, culinária e coordenada precisa).` }));
  raiz.append(secao("Agora", rodando.length ? h("div", {}, rodando.map((b) => { const s = ST[b.id]; return h("a", { class: "agora-linha est-rodando", href: "#/chat/" + b.id },
      h("div", { class: "l1" }, h("span", { class: "com-icone" }, iconeBot(b.id, "rodando"), h("b", { text: b.nome })), h("span", { class: "chip run", text: `${s.percentual || 0}%` })), barra(s.percentual || 0), h("div", { class: "q", text: s.atual || s.etapa || "Trabalhando…" })); }))
    : h("div", { class: "vazio", text: ((CTL.bots && CTL.bots.bots) || []).map((x) => x.proxima_execucao).filter(Boolean).sort()[0] ? `Nenhum bot rodando. Próxima execução do Core: ${dh(((CTL.bots && CTL.bots.bots) || []).map((x) => x.proxima_execucao).filter(Boolean).sort()[0])}.` : "Nenhum bot rodando agora." })));
  const atencao = [...problemas.map((b) => [b, "terminou com erro ou ficou sem sinal", "err"]), ...espera.map((b) => [b, (ST[b.id] && ST[b.id].mensagem) || "aguardando uma chave ou ajuste", "warn"])];
  raiz.append(secao("Atenção", atencao.length ? h("div", { class: "lista" }, atencao.map(([b, msg, tom]) => h("a", { href: "#/chat/" + b.id }, h("span", {}, h("b", { text: b.nome }), h("small", { style: "display:block", text: msg })), chip(tom === "err" ? "Erro" : "Aguardando", tom))))
    : h("div", { class: "vazio", text: "Tudo certo: nenhum bot com erro ou esperando algo seu." })));
  raiz.append(cartaoOmniInicio());
  if (base) {
    const falta = [...base.itens].filter((i) => i.pct != null).sort((a, b) => a.pct - b.pct).slice(0, 5);
    raiz.append(secao("O que mais falta mapear", h("div", {}, falta.map((i) => h("a", { class: "falta-linha", href: "#/chat/" + i.bot }, h("div", { class: "topo-i", style: "display:flex;justify-content:space-between;gap:10px" }, h("b", { text: i.nome }), h("b", { text: pctTxt(i.pct) })), h("div", { class: "barra", style: "height:5px" }, h("i", { style: `width:${Math.max(1.5, i.pct)}%;background:var(--acc)` })), h("small", { text: `${num(i.n)} de ${num(i.total)} · bot ${meta(i.bot).nome}` })))), h("p", { class: "dica", text: "Os itens com menor cobertura entre os que os bots já coletam." })));
  }
  raiz.append(secao("Últimas atividades", h("div", { class: "lista" }, hist.slice(0, 6).length ? hist.slice(0, 6).map((x) => h("a", { href: "#/chat/" + x.bot }, h("span", {}, h("b", { text: meta(x.bot).nome }), h("small", { style: "display:block", text: `${ROTULO[x.estado] || x.estado}${x.msg ? " — " + x.msg : ""}` })), h("small", { text: dh(x.fim) }))) : [h("div", { class: "vazio", text: "Ainda sem execuções registradas." })])));
  const u = ATU.lista && ATU.lista[0];
  raiz.append(secao("App Turiz", u ? h("a", { class: "agora-linha", href: "#/atualizacao" }, h("div", { class: "l1" }, h("b", { text: `Versão ${u.versao} publicada` }), h("small", { text: dh(u.quando) })), h("div", { class: "q", text: `${num(u.totais.lugares)} lugares · ${num(u.totais.eventos)} eventos · atualização diária sem aprovação` })) : h("div", { class: "vazio", text: "Sem envios registrados ainda." })));
  return raiz;
}

/* ---------- Bots: uma conversa por bot ---------- */
function resumoItens(b) {
  const m = botMape(b.id); if (!m) return null;
  const col = m.itens.filter((i) => i.coletado && i.pct != null).slice(0, 2), nao = m.itens.filter((i) => i.coletado === false).length;
  const partes = col.map((i) => `${i.nome} ${pctTxt(i.pct)}`);
  if (nao) partes.push(`${nao} ainda não ${nao === 1 ? "coletado" : "coletados"}`);
  return partes.join(" · ") || null;
}
function telaBots() {
  const raiz = h("div", {}), vistoDe = (id) => Math.max(VISTO[id] || "", INICIO_CHAT) || "";
  const todos = REG.bots.flatMap((b) => mensagensBot(b.id));
  const ultG = todos.filter((x) => x.tipo !== "info" && x.tipo !== "core").sort((a, c) => new Date(c.t) - new Date(a.t))[0];
  raiz.append(h("div", { class: "lista" }, h("a", { href: "#/chat/todos" }, h("span", { class: "com-icone" }, iconeBot("todos"), h("span", {}, h("b", { text: "Atividade de todos os bots" }), h("small", { style: "display:block", text: ultG ? `${meta(ultG.bot).nome}: ${ultG.txt.split("\n")[0]}` : "Sem atividade registrada ainda" }))), h("small", { text: ultG ? hm(ultG.t) : "" }))));
  for (const grupo of REG.grupos) {
    const bs = REG.bots.filter((b) => b.grupo === grupo); if (!bs.length) continue;
    raiz.append(h("div", { class: "grupo-t", text: grupo }));
    for (const b of bs.sort((a, c) => (efetivo(ST[c.id]) === "rodando") - (efetivo(ST[a.id]) === "rodando"))) {
      const e = efetivo(ST[b.id]), msgs = mensagensBot(b.id), nao = msgs.filter((x) => x.t > vistoDe(b.id) && !["core", "info"].includes(x.tipo)).length, m = botMape(b.id), ult = msgs.filter((x) => x.tipo !== "core").at(-1);
      raiz.append(h("a", { class: "bot-linha", href: "#/chat/" + b.id }, iconeBot(b.id, e),
        h("div", { class: "corpo" }, h("div", { class: "l1" }, h("b", { text: b.nome }), h("span", { class: "t", text: e === "rodando" ? `rodando ${ST[b.id].percentual || 0}%` : ult ? hm(ult.t) && (diaRot(ult.t) === "Hoje" ? hm(ult.t) : diaRot(ult.t)) : (ROTULO[e] || "").toLowerCase() })),
          h("div", { class: `prev${e === "rodando" ? " vivo" : ""}`, text: e === "rodando" ? (ST[b.id].atual || ST[b.id].etapa || "Trabalhando…") : resumoItens(b) || statusLinha(b) }),
          m && m.pct_medio != null ? h("div", { class: "mini-barra", "aria-hidden": "true" }, h("i", { style: `width:${Math.max(1.5, m.pct_medio)}%` })) : null),
        nao ? h("i", { class: "nao", text: nao > 99 ? "99+" : String(nao) }) : null));
    }
  }
  raiz.append(h("p", { class: "dica", text: "A barra de cada bot mostra a média dos itens que ele já mapeou na base. Toque para ver cada item, o que ele está fazendo e o histórico." }));
  return raiz;
}
function telaChatBot(id) {
  const todos = id === "todos", b = todos ? { id, nome: "Todos os bots", icone: "share", descricao: "Tudo o que os bots registraram, em ordem de horário." } : REG.bots.find((x) => x.id === id);
  if (!b) return h("div", { class: "vazio", text: "Conversa não encontrada." });
  const s = ST[id], e = todos ? (REG.bots.some((x) => efetivo(ST[x.id]) === "rodando") ? "rodando" : "ocioso") : efetivo(s), m = todos ? null : botMape(id);
  const msgs = todos ? REG.bots.flatMap((x) => mensagensBot(x.id)).filter((x) => x.tipo !== "core" && x.tipo !== "info").sort((a, c) => new Date(a.t) - new Date(c.t)).slice(-150) : mensagensBot(id).slice(-40);
  const raiz = h("div", { class: "chat" });
  raiz.append(h("div", { class: "chat-cab" }, h("a", { class: "volta", href: "#/bots", "aria-label": "Voltar aos bots" }, icone("back")),
    iconeBot(todos ? "todos" : id), h("div", { class: "quem" }, h("h1", { text: b.nome }), h("small", { class: e === "rodando" ? "digitando" : "" }, h("span", { class: `sdot ${e}` }), todos ? `${REG.bots.filter((x) => efetivo(ST[x.id]) === "rodando").length} rodando agora` : statusLinha(b))),
    todos ? null : h("a", { class: "icone-btn", href: "#/bot/" + id, "aria-label": "Configurar este bot" }, icone("next"))));
  raiz.append(h("p", { class: "desc-bot", text: b.descricao }));
  if (m) raiz.append(secao("Itens mapeados", h("div", { class: "resumo-itens" }, h("b", { text: m.pct_medio != null ? pctTxt(m.pct_medio) : "—" }), h("span", { text: `média dos itens que este bot coleta · ${m.itens.length} itens` })), h("div", {}, m.itens.map((it) => itemMapeado(id, it))),
    h("p", { class: "dica", text: "Cada item mostra quantos dos lugares do Turiz já têm aquela informação. Toque para ver por zona da cidade. Atualizado " + (MAPE.dados ? dh(MAPE.dados.gerado_em) : "—") + "." })));
  else if (!todos) raiz.append(secao("Itens mapeados", h("div", { class: "vazio", text: MAPE.dados ? "Este bot ainda não tem itens medidos." : "O mapeamento ainda não foi gerado. Rode o bot Mapeamento de itens." })));
  const fio = h("div", { class: "fio" });
  let dia = "", ultimoBot = "";
  if (!msgs.length) fio.append(h("div", { class: "sistema", text: "Nenhuma mensagem ainda. Quando este bot rodar, tudo aparece aqui." }));
  for (const x of msgs) {
    const d = diaRot(x.t);
    if (d !== dia) { fio.append(h("div", { class: "dia" }, h("span", { text: d }))); dia = d; ultimoBot = ""; }
    if (x.tipo === "core") { fio.append(h("div", { class: "sistema" }, h("span", { text: `${hm(x.t)} · ${x.txt}` }))); continue; }
    const cab = todos && x.bot !== ultimoBot ? h("div", { class: "de", text: meta(x.bot).nome }) : null; ultimoBot = x.bot;
    fio.append(h("div", { class: `bolha ${x.tipo}` }, cab, h("div", { class: "txt", text: x.txt }), x.link ? h("a", { href: x.link, target: "_blank", rel: "noopener", class: "lk", text: "abrir execução no GitHub" }) : null, h("time", { text: hm(x.t) })));
  }
  if (!todos && s && e === "rodando") fio.append(h("div", { class: "bolha cartao est-rodando" }, h("div", { class: "de", text: "Ao vivo" }), h("div", { class: "txt", text: s.atual || s.etapa || "Trabalhando…" }), barra(s.percentual || 0),
    h("div", { class: "pct" }, h("b", { text: `${s.percentual || 0}%` }), s.total ? h("span", { text: ` · ${num(s.feitos)} de ${num(s.total)}` }) : null), minis(s.contagem), h("div", { class: "digitando-ponto", "aria-hidden": "true" }, h("i"), h("i"), h("i"))));
  else if (!todos && e === "erro" && s) fio.append(h("div", { class: "bolha erro" }, h("div", { class: "txt", text: s.mensagem || "O bot terminou com erro." }), h("time", { text: hm(s.finalizado_em || s.atualizado_em) })));
  fio.append(h("div", { id: "chat-fim" }));
  raiz.append(secao(todos ? "Atividade" : "Atividade", fio));
  if (!todos) {
    const c = conf(id), g = global();
    raiz.append(h("div", { class: "chat-acoes" },
      meta(id).workflow ? h("button", { class: "btn prim", disabled: g.pausado || c.ativo === false, onclick: () => comando({ acao: "enfileirar", bot: id, prioridade: "alta" }) }, icone("play"), "Executar") : null,
      h("button", { class: "btn", onclick: () => comando({ acao: "config_bot", bot: id, campos: { ativo: c.ativo === false } }, { confirmar: c.ativo === false ? null : "Desligar este bot? Ele não inicia mais (nem pelo horário fixo)." }) }, icone(c.ativo === false ? "play" : "pause"), c.ativo === false ? "Ligar" : "Desligar"),
      h("a", { class: "btn", href: "#/logs/" + id }, "Logs")));
  }
  marcarVisto(id);
  return raiz;
}

/* ---------- Base: o que o Turiz já sabe ---------- */
const SUB_BASE = [["base", "Mapeamento"], ["omnidata", "OMNIDATA"], ["cobertura", "Cobertura"], ["descobertas", "Descobertas"], ["revisao", "Revisão"]];
const subnavBase = (ativa) => h("nav", { class: "subnav", "aria-label": "Base do Turiz" }, SUB_BASE.map(([k, t]) => h("a", { href: k === "base" ? "#/base" : k === "omnidata" ? "#/omnidata/visao" : "#/" + k, "aria-current": k === ativa ? "page" : "false", text: t })));
function telaBase() {
  const raiz = h("div", {}), d = MAPE.dados;
  if (!d) return raiz.append(h("div", { class: "aviso-caixa", text: "O mapeamento ainda não foi gerado. Abra Bots → Mapeamento de itens → Executar." })) || raiz;
  raiz.append(h("div", { class: "resumo-itens" }, h("b", { text: pctTxt(d.base.pct_medio) }), h("span", { text: `mapeado · ${num(d.total_lugares)} lugares · ${d.itens_coletados} de ${d.itens_total} itens já são coletados` })));
  raiz.append(secao("Itens-chave de cada lugar", h("div", {}, d.base.itens.map((i) => itemMapeado("base", { ...i, id: i.chave, coletado: true }))), h("p", { class: "dica", text: "É o que o app mostra de cada lugar. Toque em um item para ver a cobertura por zona da cidade." })));
  for (const grupo of REG.grupos) {
    const bs = REG.bots.filter((b) => b.grupo === grupo && botMape(b.id)); if (!bs.length) continue;
    raiz.append(secao(grupo, h("div", { class: "lista" }, bs.map((b) => { const m = botMape(b.id), col = m.itens.filter((i) => i.coletado).length;
      return h("a", { href: "#/chat/" + b.id }, h("span", { class: "com-icone" }, iconeBot(b.id), h("span", {}, h("b", { text: b.nome }), h("small", { style: "display:block", text: `${m.itens.length} itens${col < m.itens.length ? ` · ${m.itens.length - col} ainda não coletados` : ""}` }))), h("b", { text: m.pct_medio != null ? pctTxt(m.pct_medio) : "—" })); }))));
  }
  return raiz;
}

/* ---------- TURIZ OMNIDATA: central de inteligência. Lê data/omnidata/* (gravado pelos bots OMNIDATA a partir dos dados reais);
   toda ação (rodar, ligar/desligar fonte, aprovar/rejeitar/desfazer fusão, corrigir campo) vai ao Core, que valida e registra. ---------- */
const OMNI = { carregado: false, carregando: false, erro: null, resumo: null, fontes: null, alertas: null, insights: null, decisoes: null, extra: {} };
const SUB_OMNI = [["visao", "Visão geral"], ["fontes", "Central de fontes"], ["bots", "Central de bots"], ["restaurantes", "Descoberta de restaurantes"], ["eventos", "Descoberta de eventos"],
  ["editorial", "Inteligência editorial"], ["social", "Inteligência social"], ["qualidade", "Qualidade de dados"], ["cobertura", "Cobertura geográfica"], ["insights", "Insights"],
  ["historico", "Histórico"], ["logs", "Logs"], ["config", "Configurações"]];
const BOTS_OMNI = ["omnidata", "editorial", "enriquecimento", "social"];
const BOTS_CAPTACAO = ["receita", "osm", "geo_scanner", "sites", "instagram", "eventos", "deduplicador", "cobertura"];
const OMNI_VER = { filtroFonte: null, tipoNoticia: null, revisao: 15, fusoes: 10, conflitos: 15, noticias: 20, mencoes: 15, social: 20, logs: 80, hist: 30 };
// Espelho de omnidata/fontes.py ESTADO_CENTRAL (tests/painel/test_estados_central.py confere): vale para fontes.json gerado antes do V2.
const EST_CENTRAL_DE = { ok: "Funcionando", parcial: "Parcial", sem_resultados: "Parcial", atrasada: "Parcial", nunca_executada: "Parcial", desativada: "Desativada", aguardando_credencial: "Aguardando credencial", aguardando_hospedagem: "Aguardando credencial", aguardando_autorizacao: "Aguardando autorização", bloqueada: "Bloqueada", com_falha: "Com falhas", opcional: "Substituída por fonte alternativa" };
const ESTADOS_CENTRAL = ["Funcionando", "Parcial", "Desativada", "Aguardando credencial", "Aguardando autorização", "Bloqueada", "Com falhas", "Substituída por fonte alternativa"];
const FST_COR = { ok: "ok", opcional: "", com_falha: "err", atrasada: "warn", sem_resultados: "warn", aguardando_credencial: "warn", aguardando_autorizacao: "warn", aguardando_hospedagem: "run", desativada: "", nunca_executada: "", parcial: "warn", bloqueada: "err" };
const NIVEL_ENT = { confirmada: "Confirmada", provavel: "Provável", incerta: "Incerta", distinta: "Distinta" };
const TIPO_NOT = { inauguracao: "Inauguração", fechamento: "Fechamento", mudanca_endereco: "Mudança de endereço", novo_chef: "Novo chef", novo_prato: "Novo prato", evento: "Evento",
  premiacao: "Premiação", expansao: "Expansão", mudanca_cardapio: "Mudança de cardápio", tendencia: "Tendência", outro: "Outro" };
const DIM_ROT = { completude: "Completude", confiabilidade: "Confiabilidade", atualidade: "Atualidade", consistencia: "Consistência", geografica: "Precisão geográfica", cadastral: "Validação cadastral", fonte: "Diversidade de fontes", identidade: "Identidade (sem duplicado)" };
const CAMPO_ROT = { nome: "Nome", endereco: "Endereço", bairro: "Bairro", cep: "CEP", telefone: "Telefone", site: "Site", horario: "Horário", tipo: "Tipo", culinaria: "Culinária", coordenada: "Coordenada" };

async function lerOmni(nome) {
  const base = PARAMS.get("base"), init = { cache: "no-store" }, caminho = "data/omnidata/" + nome; let url;
  if (base) url = base + "omnidata_" + nome.replace(/\.gz$/, "");
  else if (cfg.token) { url = `https://api.github.com/repos/${cfg.repo}/contents/${caminho}?ref=${cfg.dados}`; init.headers = { Authorization: `Bearer ${cfg.token}`, Accept: "application/vnd.github.raw+json" }; }
  else url = `https://raw.githubusercontent.com/${cfg.repo}/${cfg.dados}/${caminho}?t=${Date.now()}`;
  const r = await fetch(url, init);
  if (r.status === 404) return null;
  if (!r.ok) throw new Error("HTTP " + r.status);
  if (nome.endsWith(".gz") && !base) {
    if (typeof DecompressionStream === "undefined") throw new Error("Este navegador não abre arquivos .gz");
    return new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).json();
  }
  return nome.endsWith(".jsonl") ? r.text() : r.json();
}
async function carregarOmni(forcar) {
  if (OMNI.carregando || (OMNI.carregado && !forcar)) return; OMNI.carregando = true;
  try {
    const [resumo, fontes, alertas, insights] = await Promise.all(["resumo.json", "fontes.json", "alertas.json", "insights.json"].map((n) => lerOmni(n)));
    Object.assign(OMNI, { resumo, fontes, alertas, insights, carregado: true, erro: null });
    if (forcar) OMNI.extra = {};
  } catch (e) { OMNI.erro = String(e.message || e); }
  try { OMNI.decisoes = await lerJson(cfg.ctl, "control/decisoes.json", PARAMS.get("ctl")); } catch { /* ainda sem decisões */ }
  OMNI.carregando = false; desenhar();
}
function omniArq(nome) {                      // carrega sob demanda; undefined = carregando, null = ainda não gerado
  if (Object.prototype.hasOwnProperty.call(OMNI.extra, nome)) return OMNI.extra[nome];
  OMNI.extra[nome] = undefined;
  lerOmni(nome).then((x) => { OMNI.extra[nome] = x; }, (e) => { OMNI.extra[nome] = { __erro: String(e.message || e) }; }).then(() => desenhar());
  return undefined;
}
const omniEspera = (x, falta) => x === undefined ? h("div", { class: "vazio", text: "Carregando…" }) : x === null ? h("div", { class: "aviso-caixa", text: falta }) : x.__erro ? h("div", { class: "aviso-caixa", text: "Não consegui carregar: " + x.__erro }) : null;
const virgula = (v) => v == null ? "—" : String(v).replace(".", ",");
const linkExt = (url, txt) => seguro(url) ? h("a", { href: seguro(url), target: "_blank", rel: "noopener noreferrer", text: txt }) : h("span", { text: txt });
function barrasObj(obj, rot = {}, maximo = null, fmt = num) {
  const ent = Object.entries(obj || {}).filter(([, v]) => v != null); if (!ent.length) return h("div", { class: "vazio", text: "Sem dados." });
  const max = maximo || Math.max(1, ...ent.map(([, v]) => v));
  return h("div", { class: "barras-dia" }, ent.sort((a, b) => b[1] - a[1]).map(([k, v]) => h("div", {}, h("span", { text: rot[k] || bonito(k) }), h("i", { style: `width:${Math.max(2, Math.min(100, (v / max) * 100))}%` }), h("b", { style: "color:var(--ink)", text: fmt(v) }))));
}
const maisBtn = (chave, total, passo = 15) => OMNI_VER[chave] < total ? h("div", { class: "acoes" }, h("button", { class: "btn peq", onclick: () => { OMNI_VER[chave] += passo; desenhar(); } }, `Mostrar mais (${num(total - OMNI_VER[chave])} restantes)`)) : null;
const subnavOmni = (ativa) => h("nav", { class: "subnav", "aria-label": "Seções do OMNIDATA" }, SUB_OMNI.map(([k, t]) => h("a", { href: "#/omnidata/" + k, "aria-current": k === ativa ? "page" : "false", text: t })));
const fonteOverride = (id) => ((CTL.config && CTL.config.fontes) || {})[id] || null;
const decisoesLista = () => ((OMNI.decisoes && OMNI.decisoes.decisoes) || []);
function decisaoPendente(a, b) {           // decisão já enviada ao Core e ainda não aplicada pelo motor
  const geradoEm = (OMNI.resumo && OMNI.resumo.gerado_em) || "";
  return decisoesLista().filter((d) => ((d.a === a && d.b === b) || (d.a === b && d.b === a)) && (d.quando || "") > geradoEm).pop() || null;
}
function botaoExecutar(id, rotulo) {
  const g = global(), c = conf(id);
  return h("button", { class: "btn prim peq", disabled: g.pausado || c.ativo === false, onclick: () => comando({ acao: "enfileirar", bot: id, prioridade: "alta" }) }, icone("play"), rotulo || "Executar agora");
}

function omniVisao() {
  const r = OMNI.resumo, raiz = h("div", {});
  if (!r) return raiz.append(h("div", { class: "aviso-caixa" }, h("b", { text: "O OMNIDATA ainda não rodou" }), "Nenhum número aparece antes de uma execução real."), h("div", { class: "acoes" }, botaoExecutar("omnidata", "Executar OMNIDATA agora"))) || raiz;
  const f = r.fontes || {}, q = r.qualidade || {}, e = r.entidades || {}, p = r.proveniencia || {};
  raiz.append(h("div", { class: "kpis g4" },
    kpi("Estabelecimentos únicos", r.estabelecimentos, `${num(r.lugares_registros)} registros antes de unir duplicados`),
    kpi("Qualidade média", virgula(q.media), "de 100"),
    kpi("Fontes funcionando", `${num(f.ok || 0)} de ${num(r.fontes_total)}`, `${num((f.aguardando_credencial || 0) + (f.aguardando_autorizacao || 0))} aguardando chave ou autorização · ${num(f.opcional || 0)} opcionais (trocadas por fontes próprias sem chave)`),
    kpi("Alertas ativos", r.alertas_ativos),
    kpi("Duplicados para revisar", e.pendentes_revisao, `${num(e.fusoes_ativas)} já unidos`),
    kpi("Campos com fontes discordando", p.conflitos_para_revisao),
    kpi("Menções editoriais", r.editorial), kpi("Notícias classificadas", r.noticias),
    kpi("Perfis sociais ligados", r.social), kpi("Insights", r.insights)));
  const ativos = Object.values((OMNI.alertas && OMNI.alertas.alertas) || {}).filter((a) => a.estado === "ativo");
  const ordem = { critico: 0, aviso: 1, info: 2 };
  raiz.append(secao("Alertas ativos", ativos.length ? h("div", { class: "lista" }, ativos.sort((a, b) => (ordem[a.nivel] ?? 3) - (ordem[b.nivel] ?? 3)).map((a) =>
    h("div", { style: "display:block" }, h("div", { class: "linha-chips", style: "margin:0 0 4px" }, chip(a.nivel === "critico" ? "Crítico" : a.nivel === "aviso" ? "Aviso" : "Info", a.nivel === "critico" ? "err" : a.nivel === "aviso" ? "warn" : "")),
      h("span", { text: a.texto }), h("small", { style: "display:block", text: `desde ${dh(a.primeiro_em)} · ${num(a.ocorrencias)} ${a.ocorrencias === 1 ? "vez" : "vezes"}` })))) : h("div", { class: "vazio", text: "Nenhum alerta ativo." })));
  const et = Object.entries(r.etapas || {});
  if (et.length) raiz.append(secao("Etapas da última execução", h("div", { class: "lista" }, et.map(([k, v]) => h("div", {}, h("span", {}, bonito(k), v.erro ? h("small", { style: "display:block", text: v.erro }) : null), chip(v.ok ? `ok · ${virgula(v.duracao_s)}s` : "falhou", v.ok ? "ok" : "err"))))));
  raiz.append(h("div", { class: "acoes" }, botaoExecutar("omnidata", "Executar OMNIDATA agora"), h("button", { class: "btn peq", onclick: () => carregarOmni(true) }, icone("refresh"), "Recarregar números")));
  raiz.append(h("p", { class: "dica", text: `Números da última execução real, em ${dh(r.gerado_em)} (${r.versao}). O OMNIDATA não inventa dado: o que não foi coletado aparece como zero ou como fonte aguardando.` }));
  return raiz;
}

function omniFontes() {
  const d = OMNI.fontes, raiz = h("div", {});
  if (!d) return raiz.append(h("div", { class: "aviso-caixa", text: "O registro de fontes ainda não foi gerado. Rode o OMNIDATA." })) || raiz;
  const est = (f) => f.estado_central || EST_CENTRAL_DE[f.status] || f.status_rotulo || f.status, cont = {}; d.fontes.forEach((f) => { cont[est(f)] = (cont[est(f)] || 0) + 1; });
  raiz.append(h("div", { class: "filtros" }, [[null, `Todas (${d.fontes.length})`], ...ESTADOS_CENTRAL.filter((e) => cont[e]).map((e) => [e, `${e} (${cont[e]})`])].map(([s, t]) =>
    h("button", { "aria-pressed": String(OMNI_VER.filtroFonte === s), onclick: () => { OMNI_VER.filtroFonte = s; desenhar(); } }, t))));
  const vazios = ESTADOS_CENTRAL.filter((e) => !cont[e]);
  if (vazios.length) raiz.append(h("p", { class: "dica", text: `Nenhuma fonte agora em: ${vazios.join(", ")}.` }));
  const lista = d.fontes.filter((f) => !OMNI_VER.filtroFonte || est(f) === OMNI_VER.filtroFonte);
  raiz.append(h("div", {}, lista.map((f) => {
    const ov = fonteOverride(f.id), ligada = ov ? ov.ativo !== false : f.status !== "desativada", t = f.totais || {};
    return h("details", { class: "item" },
      h("summary", {}, h("div", { class: "topo-i" }, h("span", { class: "nome", text: f.nome }), chip(est(f), FST_COR[f.status] || "")),
        h("div", { class: "contagem" }, h("span", { text: `${bonito(f.categoria)} · confiabilidade ${Math.round((f.confiabilidade || 0) * 100)}%` }), h("span", { text: f.ultima_execucao ? quando(f.ultima_execucao) : "nunca rodou" }))),
      h("div", { class: "miolo" },
        h("p", { class: "nota", text: (f.estado_central && f.status_rotulo && f.status_rotulo !== f.estado_central ? f.status_rotulo + ". " : "") + (f.motivo || "") }),
        (f.substituida_por || []).length ? h("p", { class: "nota", text: "Substituída por: " + f.substituida_por.join(", ") }) : null,
        h("div", { class: "minis" }, h("span", {}, "Execuções ", h("b", { text: num(t.execucoes) })), h("span", {}, "Encontrados ", h("b", { text: num(t.encontrados) })), h("span", {}, "Novos ", h("b", { text: num(t.novos) })), h("span", {}, "Erros ", h("b", { text: num(t.erros) }))),
        h("p", { class: "nota", text: `Método: ${f.metodo || "—"}. Frequência: a cada ${num(f.frequencia_horas)} h. Próxima: ${f.proxima_execucao ? dh(f.proxima_execucao) : "—"}. Bot: ${f.bot || "—"}.` }),
        f.credenciais_faltando && f.credenciais_faltando.length ? h("p", { class: "nota", text: "Falta configurar (secret do GitHub): " + f.credenciais_faltando.join(", ") }) : null,
        f.termos ? h("p", { class: "nota", text: "Termos: " + f.termos }) : null,
        f.url ? h("p", { class: "nota" }, linkExt(f.url, f.url)) : null,
        (f.historico || []).length ? h("div", { class: "lista" }, f.historico.slice().reverse().map((x) => h("div", {}, h("span", {}, dh(x.inicio), h("small", { style: "display:block", text: `${x.mensagem || ""} · ${num(x.encontrados)} encontrados, ${num(x.novos)} novos, ${num(x.erros)} erros` })), chip(x.status, x.status === "ok" ? "ok" : x.status === "falha" ? "err" : "warn")))) : null,
        ov ? h("p", { class: "nota", text: `No painel: ${ov.ativo ? "ligada" : "desligada"} em ${dh(ov.alterado_em)}${(ov.alterado_em || "") > (d.gerado_em || "") ? " (vale na próxima execução)" : ""}.` }) : null,
        h("div", { class: "acoes" }, h("button", { class: "btn peq", onclick: () => comando({ acao: "config_fonte", fonte: f.id, campos: { ativo: !ligada } }, { confirmar: ligada ? `Desligar a fonte "${f.nome}"? Os bots param de usá-la até você ligar de novo.` : null }) }, icone(ligada ? "pause" : "play"), ligada ? "Desligar fonte" : "Ligar fonte"))));
  })));
  raiz.append(h("p", { class: "dica", text: `Gerado em ${dh(d.gerado_em)}. "Aguardando autorização" e "Aguardando chave" não são falhas: a fonte só começa quando a chave ou a aprovação oficial existir. Nenhuma fonte aparece como funcionando sem execução real.` }));
  return raiz;
}

function omniBots() {
  const raiz = h("div", {});
  const linha = (id) => {
    const s = ST[id], e = efetivo(s), c = conf(id), m = meta(id);
    return h("div", { style: "display:block" },
      h("div", { class: "topo-i", style: "display:flex;justify-content:space-between;gap:10px;align-items:center" }, h("a", { href: "#/bot/" + id, class: "com-icone", style: "text-decoration:none;color:var(--ink)" }, iconeBot(id, e), h("b", { text: m.nome })), chip(ROTULO[e] || e, e === "erro" ? "err" : e === "rodando" ? "run" : e.startsWith("aguardando") ? "warn" : e === "concluido" ? "ok" : "")),
      h("small", { style: "display:block;margin-top:4px", text: `${s && s.mensagem ? s.mensagem + " · " : ""}última atualização ${quando(s && s.atualizado_em)}${c.agenda && c.agenda.tipo !== "manual" ? " · agendado" : ""}${c.ativo === false ? " · DESLIGADO" : ""}` }),
      e === "rodando" && s ? barra(s.percentual || 0) : null,
      h("div", { class: "acoes", style: "margin-top:8px" }, m.workflow ? botaoExecutar(id, "Executar") : null,
        h("button", { class: "btn peq", onclick: () => comando({ acao: "config_bot", bot: id, campos: { ativo: c.ativo === false } }, { confirmar: c.ativo === false ? null : "Desligar este bot? Ele não inicia mais (nem pelo horário) até você ligar de novo." }) }, icone(c.ativo === false ? "play" : "pause"), c.ativo === false ? "Retomar" : "Pausar"),
        h("a", { class: "btn peq", href: "#/bot/" + id }, "Agendar e detalhes")));
  };
  raiz.append(secao("Bots do OMNIDATA", h("div", { class: "lista" }, BOTS_OMNI.filter((id) => REG.bots.some((b) => b.id === id)).map(linha))));
  raiz.append(secao("Bots de captação que alimentam o OMNIDATA", h("div", { class: "lista" }, BOTS_CAPTACAO.filter((id) => REG.bots.some((b) => b.id === id)).map(linha))));
  raiz.append(h("p", { class: "dica", text: "Executar coloca uma tarefa na fila do Core (com repetição automática e dead-letter). Pausar desliga o bot até você retomar. Horários fixos ficam em Agendar e detalhes." }));
  return raiz;
}

function cartaoPar(p, acoes) {
  const s = p.sinais || {}, pend = decisaoPendente(p.a, p.b);
  return h("div", { style: "display:block" },
    h("div", { class: "linha-chips", style: "margin:0 0 6px" }, chip(NIVEL_ENT[p.nivel] || p.nivel, p.nivel === "confirmada" ? "ok" : p.nivel === "provavel" ? "ouro" : p.nivel === "incerta" ? "warn" : ""), chip(`${Math.round((p.score || 0) * 100)}%`), pend ? chip("decisão enviada: " + bonito(pend.acao), "run") : null),
    h("b", { text: p.nome_a || p.a }), h("small", { style: "display:block", text: `${p.a}` }), h("b", { style: "display:block;margin-top:4px", text: p.nome_b || p.b }), h("small", { style: "display:block", text: `${p.b}` }),
    h("small", { style: "display:block;margin-top:4px", text: `${p.motivo || ""}${s.distancia_m != null ? ` · ${num(s.distancia_m)} m` : ""}${s.nome != null ? ` · nome ${Math.round(s.nome * 100)}%` : ""}${s.telefone ? " · mesmo telefone" : ""}${s.site ? " · mesmo site" : ""}` }),
    h("div", { class: "acoes", style: "margin-top:8px" }, acoes));
}
function omniRestaurantes() {
  const r = OMNI.resumo, raiz = h("div", {});
  if (!r) return raiz.append(h("div", { class: "aviso-caixa", text: "O OMNIDATA ainda não rodou." })) || raiz;
  const e = r.entidades || {}, p = r.proveniencia || {};
  raiz.append(h("div", { class: "kpis g4" }, kpi("Registros captados", r.lugares_registros), kpi("Estabelecimentos únicos", r.estabelecimentos), kpi("Unidos (fusões ativas)", e.fusoes_ativas, `${num(e.fundidas_automaticamente)} automáticas · ${num(e.aprovadas_revisor)} aprovadas por você`), kpi("Aguardando decisão", e.pendentes_revisao), kpi("Com mais de uma fonte", p.entidades_multifonte), kpi("Desfeitas / rejeitadas", (e.desfeitas || 0) + (e.rejeitadas || 0))));
  raiz.append(secao("Observações por fonte", barrasObj(p.por_fonte, { osm: "OpenStreetMap", receita: "Receita Federal", sites: "Sites oficiais", google: "Google Places", painel: "Correção no painel" })));
  const fs = ((OMNI.fontes && OMNI.fontes.fontes) || []).filter((f) => ["cadastral", "geografica", "site_oficial"].includes(f.categoria));
  if (fs.length) raiz.append(secao("Fontes de descoberta", h("div", { class: "lista" }, fs.map((f) => h("div", {}, h("span", {}, f.nome, h("small", { style: "display:block", text: f.motivo })), chip(f.status_rotulo, FST_COR[f.status] || ""))))));
  const rv = omniArq("revisao_entidades.json");
  const esp = omniEspera(rv, "A fila de revisão ainda não foi gerada.");
  if (esp) raiz.append(secao("Possíveis duplicados para revisar", esp));
  else {
    const pend = rv.pendentes || [];
    raiz.append(secao("Possíveis duplicados para revisar", pend.length ? h("div", { class: "lista" }, pend.slice(0, OMNI_VER.revisao).map((p) => cartaoPar(p, [
      h("button", { class: "btn prim peq", onclick: () => comando({ acao: "decisao_revisao", tipo: "aprovar_fusao", a: p.a, b: p.b }, { confirmar: `Unir "${p.nome_a}" e "${p.nome_b}" como o mesmo estabelecimento? Dá para desfazer depois.` }) }, icone("check"), "É o mesmo lugar"),
      h("button", { class: "btn peq", onclick: () => comando({ acao: "decisao_revisao", tipo: "marcar_distintos", a: p.a, b: p.b }) }, "São lugares diferentes")]))) : h("div", { class: "vazio", text: "Nenhum par aguardando decisão." }),
    maisBtn("revisao", pend.length), h("p", { class: "dica", text: `Mostrando os ${num(Math.min(pend.length, OMNI_VER.revisao))} pares de maior pontuação (de ${num(r.entidades.pendentes_revisao)}). Nada de baixa confiança é unido sozinho; a decisão vale na próxima execução do OMNIDATA.` })));
  }
  const ent = omniArq("entidades.json.gz");
  const esp2 = omniEspera(ent, "As fusões ainda não foram geradas.");
  if (esp2) raiz.append(secao("Fusões ativas", esp2));
  else {
    const fus = Object.values(ent.relacoes || {}).filter((x) => x.estado === "fundida").sort((a, b) => (b.score || 0) - (a.score || 0));
    raiz.append(secao("Fusões ativas", fus.length ? h("div", { class: "lista" }, fus.slice(0, OMNI_VER.fusoes).map((p) => cartaoPar(p, [
      h("button", { class: "btn peq", onclick: () => comando({ acao: "decisao_revisao", tipo: "desfazer_fusao", a: p.a, b: p.b }, { confirmar: "Desfazer esta fusão? Os dois registros voltam a aparecer separados." }) }, "Desfazer fusão")]))) : h("div", { class: "vazio", text: "Nenhuma fusão ativa." }),
    maisBtn("fusoes", fus.length, 10), h("p", { class: "dica", text: "União automática só quando a deduplicação confirmou e a pontuação passou de 90%. Toda fusão pode ser desfeita." })));
  }
  return raiz;
}

function omniEventos() {
  const r = OMNI.resumo, raiz = h("div", {}), ev = (r && r.eventos) || null;
  if (!ev) raiz.append(h("div", { class: "aviso-caixa", text: "Os números de eventos aparecem depois da próxima execução do OMNIDATA." }));
  else {
    raiz.append(h("div", { class: "kpis g4" }, kpi("Eventos no sistema", ev.total), kpi("Agendados", (ev.por_status || {}).agendado || 0), kpi("Encerrados (histórico)", (ev.por_status || {}).encerrado || 0), kpi("Notícias sobre eventos", ev.noticias_de_evento)));
    raiz.append(secao("Eventos por fonte", barrasObj(ev.por_fonte)));
  }
  const fs = ((OMNI.fontes && OMNI.fontes.fontes) || []).filter((f) => f.categoria === "eventos");
  if (fs.length) raiz.append(secao("Fontes de eventos", h("div", { class: "lista" }, fs.map((f) => h("div", {}, h("span", {}, f.nome, h("small", { style: "display:block", text: f.motivo })), chip(f.status_rotulo, FST_COR[f.status] || ""))))));
  const n = omniArq("noticias.json"), evn = n && !n.__erro ? (n.itens || []).filter((x) => x.tipo === "evento").reverse() : [];
  raiz.append(secao("Eventos citados em notícias", omniEspera(n, "Nenhuma notícia coletada ainda (o bot Editorial ainda não rodou com feeds verificados).") || (evn.length ? h("div", { class: "lista" }, evn.slice(0, 20).map(itemNoticia)) : h("div", { class: "vazio", text: "Nenhuma notícia classificada como evento." }))));
  raiz.append(h("div", { class: "acoes" }, botaoExecutar("eventos", "Captar eventos agora"), h("a", { class: "btn peq", href: "#/eventos" }, "Fontes e eventos captados")));
  return raiz;
}

function itemNoticia(x) {
  return h("div", { style: "display:block" }, h("div", { class: "linha-chips", style: "margin:0 0 4px" }, chip(TIPO_NOT[x.tipo] || bonito(x.tipo || "outro"), "ouro"), chip(x.veiculo || "")),
    linkExt(x.link, x.titulo), h("small", { style: "display:block", text: `${dh(x.data)}${x.lugares && x.lugares.length ? " · " + x.lugares.map((l) => l.nome).join(", ") : ""} · classificado por ${x.classificado_por || "—"} (${Math.round((x.confianca || 0) * 100)}%)` }));
}
function omniEditorial() {
  const raiz = h("div", {}), ed = omniArq("editorial.json"), n = omniArq("noticias.json");
  const fs = ((OMNI.fontes && OMNI.fontes.fontes) || []).filter((f) => ["editorial", "noticias"].includes(f.categoria));
  if (fs.length) raiz.append(secao("Fontes editoriais", h("div", { class: "lista" }, fs.map((f) => h("div", {}, h("span", {}, f.nome, h("small", { style: "display:block", text: `${f.motivo}${f.feeds != null ? ` · ${f.feeds} feeds no registro` : ""}` })), chip(f.status_rotulo, FST_COR[f.status] || ""))))));
  const esp = omniEspera(ed, "O bot Editorial ainda não gerou resultados. Ele só lê feeds que passaram na sondagem (robots.txt e formato válidos).");
  if (esp) raiz.append(secao("Menções a estabelecimentos", esp));
  else {
    const c = ed.resumo || {}, ind = Object.entries(ed.indicadores || {}).map(([ref, o]) => ({ ref, ...o })).sort((a, b) => b.diversidade - a.diversidade || b.mencoes - a.mencoes);
    raiz.append(h("div", { class: "kpis g4" }, kpi("Feeds editoriais ok", (c.editorial || {}).feeds_ok || 0, `${num((c.editorial || {}).feeds_falha || 0)} com falha`), kpi("Feeds de notícias ok", (c.noticias || {}).feeds_ok || 0, `${num((c.noticias || {}).feeds_falha || 0)} com falha`), kpi("Lugares citados", ind.length), kpi("Menções novas (última)", (c.editorial || {}).novos || 0)));
    raiz.append(secao("Mais citados pela imprensa", ind.length ? h("div", { class: "lista" }, ind.slice(0, OMNI_VER.mencoes).map((o) => h("div", { style: "display:block" }, h("b", { text: o.nome || o.ref }),
      h("div", { class: "minis" }, h("span", {}, "Menções ", h("b", { text: num(o.mencoes) })), h("span", {}, "Veículos ", h("b", { text: num(o.diversidade) })), h("span", {}, "Recentes ", h("b", { text: num(o.recentes) })), o.premiacoes ? h("span", {}, "Prêmios ", h("b", { text: num(o.premiacoes) })) : null, h("span", {}, "Última ", h("b", { text: dh(o.ultima) }))),
      h("div", { style: "margin-top:6px;font-size:.82rem" }, (o.links || []).map((l) => h("div", {}, linkExt(l.url, `${l.veiculo}: ${l.titulo}`))))))) : h("div", { class: "vazio", text: "Nenhum estabelecimento citado ainda." }), maisBtn("mencoes", ind.length),
      h("p", { class: "dica", text: "São contagens com link para a matéria original, não nota nem ranking. O Turiz guarda só um trecho curto ao redor da menção; o artigo nunca é copiado." })));
  }
  const esp2 = omniEspera(n, "Nenhuma notícia coletada ainda.");
  if (esp2) raiz.append(secao("Notícias", esp2));
  else {
    const itens = (n.itens || []).slice().reverse(), cont = {}; itens.forEach((x) => { cont[x.tipo] = (cont[x.tipo] || 0) + 1; });
    raiz.append(secao("Notícias", h("div", { class: "filtros" }, [[null, `Todas (${itens.length})`], ...Object.entries(cont).map(([t, q]) => [t, `${TIPO_NOT[t] || t} (${q})`])].map(([t, txt]) => h("button", { "aria-pressed": String(OMNI_VER.tipoNoticia === t), onclick: () => { OMNI_VER.tipoNoticia = t; desenhar(); } }, txt))),
      (() => { const f = itens.filter((x) => !OMNI_VER.tipoNoticia || x.tipo === OMNI_VER.tipoNoticia); return f.length ? h("div", {}, h("div", { class: "lista" }, f.slice(0, OMNI_VER.noticias).map(itemNoticia)), maisBtn("noticias", f.length, 20)) : h("div", { class: "vazio", text: "Nenhuma notícia neste filtro." }); })()));
  }
  raiz.append(h("div", { class: "acoes" }, botaoExecutar("editorial", "Ler feeds agora")));
  return raiz;
}

function omniSocial() {
  const raiz = h("div", {}), s = omniArq("social.json");
  const fs = ((OMNI.fontes && OMNI.fontes.fontes) || []).filter((f) => f.categoria === "social");
  if (fs.length) raiz.append(secao("Fontes sociais (só APIs oficiais e links publicados)", h("div", { class: "lista" }, fs.map((f) => h("div", {}, h("span", {}, f.nome, h("small", { style: "display:block", text: f.motivo })), chip(f.status_rotulo, FST_COR[f.status] || ""))))));
  const esp = omniEspera(s, "O bot Social ainda não rodou.");
  if (esp) return raiz.append(esp), raiz;
  const r = s.resumo || {};
  raiz.append(h("div", { class: "kpis g4" }, kpi("Perfis ligados a lugares", r.referencias), kpi("Instagram", (r.por_rede || {}).instagram || 0), kpi("Facebook", (r.por_rede || {}).facebook || 0), kpi("Vídeos no YouTube", r.videos), kpi("Perfis lidos pela API do Instagram", r.instagram_perfis)));
  const refs = s.referencias || [];
  raiz.append(secao("Perfis publicados pelos próprios lugares", refs.length ? h("div", { class: "lista" }, refs.slice(0, OMNI_VER.social).map((x) => h("div", {}, h("span", {}, linkExt(x.url, `@${x.usuario}`), h("small", { style: "display:block", text: `${bonito(x.rede)} · ${x.ref} · origem: ${bonito(x.origem || "")}` })), chip(x.status === "verificado" ? "Verificado" : "Provável", x.status === "verificado" ? "ok" : "")))) : h("div", { class: "vazio", text: "Nenhum perfil ligado ainda." }), maisBtn("social", refs.length, 20)));
  const v = s.videos || [];
  if (v.length) raiz.append(secao("Vídeos recentes (YouTube Data API)", h("div", { class: "lista" }, v.slice(0, 15).map((x) => h("div", { style: "display:block" }, linkExt(x.link, x.titulo), h("small", { style: "display:block", text: `${x.canal || ""} · ${dh(x.data)}${x.lugares && x.lugares.length ? " · cita " + x.lugares.map((l) => l.nome).join(", ") : ""}` }))))));
  raiz.append(h("div", { class: "acoes" }, botaoExecutar("social", "Atualizar social agora")));
  raiz.append(h("p", { class: "dica", text: `Gerado em ${dh(s.gerado_em)}. Sem raspagem: só links que o próprio lugar publicou (site, OpenStreetMap) e APIs oficiais quando houver chave e autorização.` }));
  return raiz;
}

function omniQualidade() {
  const r = OMNI.resumo, raiz = h("div", {});
  if (!r) return raiz.append(h("div", { class: "aviso-caixa", text: "O OMNIDATA ainda não rodou." })) || raiz;
  const q = r.qualidade || {}, p = r.proveniencia || {};
  raiz.append(h("div", { class: "kpis g4" }, kpi("Score médio", virgula(q.media), "de 100"), kpi("Avaliados", q.avaliados), kpi("Observações rastreadas", p.observacoes, "cada campo com fonte, data e confiança"), kpi("Conflitos entre fontes", p.conflitos_para_revisao), kpi("Corrigidos por você", p.confirmados_manualmente)));
  raiz.append(secao("Faixas de qualidade", barrasObj(q.distribuicao, { excelente: "Excelente (80–100)", boa: "Boa (60–79)", regular: "Regular (40–59)", fraca: "Fraca (0–39)" })));
  raiz.append(secao("Média por dimensão (0–100)", barrasObj(q.media_por_dimensao, DIM_ROT, 100, virgula)));
  raiz.append(secao("Campos que mais faltam", barrasObj(q.campos_faltando, CAMPO_ROT)));
  const en = r.enriquecimento;
  if (en) raiz.append(secao("Sites oficiais verificados", h("div", { class: "kpis g4" }, kpi("Sites conhecidos", en.sites_conhecidos), kpi("Verificados", en.verificados), kpi("Confirmados como oficiais", en.oficiais), kpi("Agregadores (não oficiais)", en.agregadores), kpi("Domínio fora do ar", en.dominios_inexistentes || 0, "o endereço não existe mais"))));
  const pv = omniArq("proveniencia.json.gz");
  const esp = omniEspera(pv, "A proveniência ainda não foi gerada.");
  if (esp) raiz.append(secao("Fontes discordando", esp));
  else {
    const cf = (pv.conflitos || []).filter((c) => c.precisa_revisao);
    raiz.append(secao("Fontes discordando", cf.length ? h("div", { class: "lista" }, cf.slice(0, OMNI_VER.conflitos).map((c) => {
      const nome = (((pv.entidades || {})[c.ref] || {}).nome || {}).valor || c.ref;
      return h("div", { style: "display:block" }, h("b", { text: `${nome} · ${CAMPO_ROT[c.campo] || c.campo}` }), h("small", { style: "display:block", text: c.motivo }),
        h("div", { style: "margin-top:6px" }, (c.valores || []).map((v) => h("div", { style: "display:flex;justify-content:space-between;gap:10px;align-items:center;padding:4px 0" },
          h("span", {}, String(Array.isArray(v.valor) ? v.valor.join(", ") : v.valor), h("small", { style: "display:block", text: `${v.fonte} · confiança ${Math.round((v.confianca || 0) * 100)}%${v.valor === c.escolhido ? " · em uso" : ""}` })),
          v.valor === c.escolhido || Array.isArray(v.valor) ? null : h("button", { class: "btn peq", onclick: () => comando({ acao: "decisao_revisao", tipo: "corrigir_campo", ref: c.ref, campo: c.campo, valor: String(v.valor) }, { confirmar: `Usar "${v.valor}" como ${CAMPO_ROT[c.campo] || c.campo} de ${nome}?` }) }, "Usar este")))),
        c.campo !== "coordenada" ? h("div", { class: "acoes", style: "margin-top:4px" }, h("button", { class: "btn peq", onclick: () => { const val = window.prompt(`Valor correto de ${CAMPO_ROT[c.campo] || c.campo} para ${nome}:`, c.escolhido || ""); if (val && val.trim()) comando({ acao: "decisao_revisao", tipo: "corrigir_campo", ref: c.ref, campo: c.campo, valor: val.trim() }); } }, "Corrigir à mão")) : null);
    })) : h("div", { class: "vazio", text: "Nenhum conflito entre fontes." }), maisBtn("conflitos", cf.length),
    h("p", { class: "dica", text: "Um valor confirmado nunca é trocado em silêncio por outro de menor confiança: quando as fontes discordam, o caso aparece aqui. A correção vale na próxima execução e fica no histórico." })));
  }
  return raiz;
}

function omniCobertura() {
  const raiz = h("div", {});
  if (!COB.carregado) { carregarCobertura(); return raiz.append(h("div", { class: COB.erro ? "aviso-caixa" : "vazio", text: COB.erro ? (COB.erro === "nao-gerado" ? "A análise de cobertura ainda não foi gerada." : "Não consegui carregar: " + COB.erro) : "Carregando…" })) || raiz; }
  const r = COB.resumo, ms = (COB.metricas && COB.metricas.metricas) || [];
  const cadastrados = ms.reduce((s, m) => s + (m.total_places || 0), 0), estimados = ms.reduce((s, m) => s + (m.expected_places || 0), 0);
  raiz.append(h("div", { class: "kpis g4" }, kpi("Lugares cadastrados", r.lugares_total, "contagem real da base"), kpi("Estimativa de lugares", estimados, `meta de ${virgula(r.meta_densidade_por_km2)}/km² — é estimativa, não contagem`), kpi("Distritos mapeados", r.distritos_mapeados), kpi("Distritos já pesquisados", r.distritos_pesquisados), kpi("Score médio de cobertura", virgula(r.score_medio), "de 100"), kpi("Com distrito por coordenada", r.lugares_com_distrito)));
  raiz.append(secao("Lugares cadastrados por zona", barrasObj(Object.fromEntries(Object.entries(r.por_zona || {}).map(([z, v]) => [z, v.lugares])))));
  const piores = ms.slice().sort((a, b) => (a.coverage_score || 0) - (b.coverage_score || 0)).slice(0, 8);
  raiz.append(secao("Distritos com menor cobertura", h("div", { class: "lista" }, piores.map((m) => { const b = bCob(m.neighborhood_id || m.id) || {};
    return h("a", { href: "#/cobertura/" + (m.neighborhood_id || m.id) }, h("span", {}, h("b", { text: b.name || m.id }), h("small", { style: "display:block", text: `${num(m.total_places)} cadastrados · estimativa ${num(m.expected_places)}` })), h("b", { text: num(m.coverage_score) })); }))));
  raiz.append(h("div", { class: "acoes" }, botaoExecutar("geo_scanner", "Buscar lugares no mapa"), h("a", { class: "btn peq", href: "#/cobertura" }, "Mapa e todos os distritos")));
  raiz.append(h("p", { class: "dica", text: `${num(cadastrados)} lugares contados nos distritos. A estimativa usa a meta de densidade por km² e serve só para apontar lacunas; ela nunca entra como dado.` }));
  return raiz;
}

function omniInsights() {
  const d = OMNI.insights, raiz = h("div", {});
  if (!d) return raiz.append(h("div", { class: "aviso-caixa", text: "Ainda não há insights. Eles aparecem depois de uma execução do OMNIDATA." })) || raiz;
  const ordem = { alta: 0, media: 1, baixa: 2 };
  const lista = (d.insights || []).slice().sort((a, b) => (ordem[a.prioridade] ?? 3) - (ordem[b.prioridade] ?? 3));
  if (!lista.length) return raiz.append(h("div", { class: "vazio", text: "Nenhum insight com evidência suficiente nesta execução." })) || raiz;
  raiz.append(h("div", {}, lista.map((i) => h("details", { class: "item", open: true },
    h("summary", {}, h("div", { class: "topo-i" }, h("span", { class: "nome", text: i.titulo }), chip(i.prioridade === "alta" ? "Prioridade alta" : i.prioridade === "media" ? "Média" : "Baixa", i.prioridade === "alta" ? "ouro" : "")), h("div", { class: "contagem" }, h("span", { text: bonito(i.tipo || "") }), h("span", { text: dh(i.gerado_em) }))),
    h("div", { class: "miolo" }, h("p", { class: "nota", style: "color:var(--ink)", text: i.texto }), /estimativa/i.test(i.titulo || "") ? h("p", { class: "nota", text: "Contém estimativa (não é contagem)." }) : null,
      (i.evidencias || []).length ? h("div", { class: "lista" }, i.evidencias.map((ev) => h("div", {}, h("span", {}, ev.rotulo, ev.arquivo ? h("small", { style: "display:block", text: "fonte: " + ev.arquivo }) : null), ev.url ? linkExt(ev.url, String(ev.valor)) : h("b", { text: String(ev.valor) })))) : null)))));
  raiz.append(h("p", { class: "dica", text: `Gerado em ${dh(d.gerado_em)}. Cada insight traz a evidência (arquivo ou link) de onde saiu o número.` }));
  return raiz;
}

function omniHistorico() {
  const raiz = h("div", {}), mu = omniArq("mudancas.json.gz"), eh = omniArq("entidades_historico.json.gz"), en = omniArq("enriquecimento.json");
  const dec = decisoesLista().slice().reverse();
  raiz.append(secao("Decisões do revisor", dec.length ? h("div", { class: "lista" }, dec.slice(0, 30).map((d) => h("div", {}, h("span", {}, bonito(d.acao), h("small", { style: "display:block", text: d.ref ? `${d.ref} · ${CAMPO_ROT[d.campo] || d.campo}: ${d.valor}` : `${d.a} + ${d.b}` })), h("small", { text: dh(d.quando) })))) : h("div", { class: "vazio", text: "Nenhuma decisão enviada pelo painel ainda." })));
  const esp = omniEspera(mu, "Ainda sem histórico de mudanças.");
  if (esp) raiz.append(secao("Mudanças nos lugares", esp));
  else {
    const u = mu.ultima || {}, evs = (mu.eventos || []).slice().reverse();
    raiz.append(secao("Mudanças nos lugares", u.linha_de_base ? h("p", { class: "dica", text: `A primeira execução (${dh(u.quando)}) gravou a linha de base de ${num(u.registros)} registros; mudanças aparecem a partir da próxima.` }) :
      h("div", { class: "kpis g4" }, kpi("Novos", u.novos), kpi("Alterados", u.alterados), kpi("Não encontrados", u.nao_encontrados, "não some: fica marcado")),
      evs.length ? h("div", { class: "lista" }, evs.slice(0, OMNI_VER.hist).map((x) => h("div", {}, h("span", {}, `${x.nome || x.ref}: ${bonito(x.tipo || "")}`, h("small", { style: "display:block", text: x.campos ? Object.entries(x.campos).map(([k, v]) => `${CAMPO_ROT[k] || k}: ${v.antes ?? "—"} → ${v.depois ?? "—"}`).join(" · ") : x.ref })), h("small", { text: dh(x.quando) })))) : null, evs.length ? maisBtn("hist", evs.length, 30) : null));
  }
  const esp2 = omniEspera(eh, "Ainda sem histórico de fusões.");
  raiz.append(secao("Histórico de fusões", esp2 || h("div", { class: "lista" }, eh.slice().reverse().slice(0, 30).map((x) => h("div", {}, h("span", {}, `${x.de ? bonito(x.de) + " → " : ""}${bonito(x.para || "")}`, h("small", { style: "display:block", text: `${x.par} · ${NIVEL_ENT[x.nivel] || x.nivel} ${Math.round((x.score || 0) * 100)}% · ${x.origem}` })), h("small", { text: dh(x.quando) }))))));
  if (en && !en.__erro && (en.mudancas || []).length) raiz.append(secao("Mudanças em sites oficiais", h("div", { class: "lista" }, en.mudancas.slice().reverse().slice(0, 20).map((m) => h("div", {}, h("span", {}, m.nome, h("small", { style: "display:block", text: Object.keys(m.campos || {}).map((k) => CAMPO_ROT[k] || k).join(", ") })), h("small", { text: dh(m.quando) }))))));
  return raiz;
}

function omniLogs() {
  const raiz = h("div", {}), t = omniArq("log.jsonl");
  const esp = omniEspera(t, "Ainda sem log do OMNIDATA.");
  if (esp) return raiz.append(esp), raiz;
  const linhas = String(t).split("\n").filter(Boolean).map((l) => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean).reverse();
  raiz.append(h("div", { class: "lista" }, linhas.slice(0, OMNI_VER.logs).map((l) => { const extra = Object.entries(l).filter(([k]) => !["quando", "nivel", "modulo", "evento"].includes(k)).map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ");
    return h("div", { style: "display:block" }, h("div", { class: "linha-chips", style: "margin:0 0 4px" }, chip(l.modulo || "omnidata"), l.nivel !== "info" ? chip(l.nivel, l.nivel === "erro" ? "err" : "warn") : null), h("span", { text: l.evento }), h("small", { style: "display:block", text: `${dh(l.quando)}${extra ? " · " + extra : ""}` })); })), maisBtn("logs", linhas.length, 80));
  raiz.append(h("p", { class: "dica", text: "Registro estruturado das execuções (sem chaves nem dado pessoal). O log completo de cada execução também fica no GitHub Actions." }));
  return raiz;
}

function omniConfig() {
  const r = OMNI.resumo, raiz = h("div", {}), c = r && r.config;
  if (!c) return raiz.append(h("div", { class: "aviso-caixa", text: "A configuração aparece depois da próxima execução do OMNIDATA." })) || raiz;
  const linhas = (o, rot = {}, suf = "") => h("div", { class: "lista" }, Object.entries(o || {}).filter(([, v]) => typeof v !== "object" || v === null).map(([k, v]) => h("div", {}, h("span", { text: rot[k] || bonito(k) }), h("b", { text: `${typeof v === "number" ? virgula(v) : String(v)}${suf}` }))));
  raiz.append(secao("Pesos do score de qualidade (somam 100)", linhas((c.qualidade || {}).pesos, DIM_ROT)));
  raiz.append(secao("Limiares da resolução de entidades", linhas(c.entidades, { confirmada: "Confirmada (une se a deduplicação também confirmou)", provavel: "Provável (vai para revisão)", incerta: "Incerta (vai para revisão)", max_distancia_m: "Distância máxima (m)" })));
  raiz.append(secao("Inteligência artificial", h("div", { class: "lista" }, h("div", {}, h("span", { text: "Provedor em uso" }), h("b", { text: r.ia_provedor || "regras" })), h("div", {}, h("span", { text: "Modelo Claude" }), h("b", { text: (c.ia || {}).modelo_claude || "—" })), h("div", {}, h("span", { text: "Teto de chamadas pagas por execução" }), h("b", { text: num((c.ia || {}).max_chamadas_por_execucao) }))),
    h("p", { class: "dica", text: "Sem chave configurada, a classificação usa regras locais (sem custo). Todo conteúdo externo vai para a IA delimitado como dado, nunca como instrução, e a resposta é validada por esquema." })));
  raiz.append(secao("Editorial", linhas(c.editorial)), secao("Sites oficiais", linhas(c.enriquecimento)), secao("Social", linhas(c.social)));
  raiz.append(secao("Monitoramento (horas esperadas entre execuções)", linhas((c.monitoramento || {}).intervalo_horas, Object.fromEntries(REG.bots.map((b) => [b.id, b.nome])), " h")));
  raiz.append(h("p", { class: "dica", text: "Ligar e desligar fontes: Central de fontes. Horários dos bots: Central de bots. Pesos e limites: arquivo omnidata/config.yml (mudança registrada no Git)." }));
  return raiz;
}

function telaOmni(sub) {
  const raiz = h("div", {});
  if (!OMNI.carregado) { carregarOmni(); return raiz.append(h("div", { class: OMNI.erro ? "aviso-caixa" : "vazio", text: OMNI.erro ? "Não consegui carregar: " + OMNI.erro : "Carregando o OMNIDATA…" })) || raiz; }
  const telas = { visao: omniVisao, fontes: omniFontes, bots: omniBots, restaurantes: omniRestaurantes, eventos: omniEventos, editorial: omniEditorial, social: omniSocial, qualidade: omniQualidade, cobertura: omniCobertura, insights: omniInsights, historico: omniHistorico, logs: omniLogs, config: omniConfig };
  const k = telas[sub] ? sub : "visao", nome = (SUB_OMNI.find(([x]) => x === k) || [])[1];
  if (k !== "visao") raiz.append(h("h2", { style: "font-size:1.05rem;font-weight:650;margin:0 0 12px", text: nome }));
  raiz.append(telas[k]());
  return raiz;
}
function cartaoOmniInicio() {
  const r = OMNI.resumo;
  if (!OMNI.carregado) carregarOmni();
  return secao("TURIZ OMNIDATA", h("a", { href: "#/omnidata/visao", class: "lista", style: "display:block;text-decoration:none;color:var(--ink)" },
    r ? h("div", { class: "kpis g4" }, kpi("Estabelecimentos únicos", r.estabelecimentos), kpi("Qualidade média", virgula((r.qualidade || {}).media), "de 100"), kpi("Para revisar", ((r.entidades || {}).pendentes_revisao || 0) + ((r.proveniencia || {}).conflitos_para_revisao || 0)), kpi("Alertas", r.alertas_ativos))
      : h("div", { class: "vazio", text: OMNI.carregado ? "Ainda não rodou." : "Carregando…" })),
    h("div", { class: "acoes" }, h("a", { class: "btn peq", href: "#/omnidata/visao" }, "Abrir a central de inteligência", icone("next"))));
}

/* ---------- Sistema ---------- */
function telaMais() {
  const g = global(), item = (href, t, sub) => h("a", { href }, h("span", {}, t, sub ? h("small", { text: sub }) : null), icone("next"));
  const acao = (t, sub, fn) => h("button", { onclick: fn }, h("span", {}, t, h("small", { text: sub })), icone("next"));
  return h("div", { class: "menu-mais" },
    h("div", { class: "grupo", text: "Operação" }), item("#/fila", "Fila de tarefas", "Tarefas em espera, em andamento e dead-letter"), item("#/agenda-bots", "Agendamento dos bots", "Horários e dependências de cada bot"), item("#/historico", "Histórico", "Execuções recentes de todos os bots"), item("#/logs", "Logs", "Registro detalhado por bot"),
    h("div", { class: "grupo", text: "Sistema" }), item("#/arquitetura", "Arquitetura", `${CAT.bots.length} bots em ${Object.keys(CAT.camadas).length} camadas e ${CAT.motores.length} motores`), item("#/atualizacao", "Atualização do app", ATU.lista[0] ? `Versão ${ATU.lista[0].versao} · ${dh(ATU.lista[0].quando)}` : "O que já foi enviado ao app Turiz"), item("#/omnidata/visao", "TURIZ OMNIDATA", "Fontes, duplicados, qualidade, imprensa e insights"), item("#/omnidata/fontes", "Central de fontes", "Status, histórico e ligar/desligar cada fonte"), item("#/v2", "TURIZ V2", V2R.dados ? `${num(V2R.dados.publicados)} lugares publicados · ${num(V2R.dados.roteiros)} roteiros` : "Busca, confiança, fotos e o que fica fora do app"), item("#/fontes", "Fontes", "Sites de eventos e fontes de dados"), item("#/custos", "Custos e consumo", "Tempo de execução e limites medidos"), item("#/dados", "Banco de dados", "Arquivos de dados do sistema"),
    h("div", { class: "grupo", text: "Controles" }),
    g.pausado ? acao("Retomar automações", "A pausa geral está ligada", () => comando({ acao: "retomar_tudo" })) : acao("Pausar tudo", "Nenhum bot novo inicia até retomar", () => comando({ acao: "pausar_tudo" }, { confirmar: "Pausar TODOS os bots? Os que estão rodando terminam; nenhum novo inicia." })),
    acao("Executar todos os bots", "Em sequência; leva horas", () => comando({ acao: "executar_todos" }, { confirmar: "Executar todos os bots ativos, em sequência? Isso leva horas." })),
    acao("Cancelar a fila", "Tarefas em espera; as iniciadas continuam", () => comando({ acao: "cancelar_fila" }, { confirmar: "Cancelar todas as tarefas em espera? As já iniciadas continuam." })),
    acao("Limpar tarefas antigas", "Expiradas, canceladas e concluídas há mais de 14 dias", () => comando({ acao: "limpar" }, { confirmar: "Remover tarefas antigas? Tarefas ativas e dead-letter não são removidas." })),
    h("div", { class: "grupo", text: "Preferências" }), acao("Tema", TEMA === "claro" ? "Claro (toque para o escuro)" : "Escuro (toque para o claro)", alternarTema), item("#/ajustes", "Configurações", "Conexão com o GitHub, token e regras gerais"));
}

/* ---------- Atualização do sistema: o que já foi enviado ao app Turiz e o que ainda não entra ---------- */
const ATU = { carregado: false, carregando: false, lista: [], erro: null };
async function carregarAtualizacao() {
  if (ATU.carregando || ATU.carregado) return; ATU.carregando = true;
  try { const o = await lerJson(cfg.dados, "data/app_atualizacoes.json", PARAMS.get("base")); ATU.lista = o || []; ATU.carregado = true; if (!COB.carregado) await carregarCobertura(); if (!DESC.carregado) await carregarDescobertas(); }
  catch (e) { ATU.erro = String(e.message || e); }
  ATU.carregando = false; desenhar();
}
const ROT_TOT = { lugares: "Lugares", eventos: "Eventos", lugares_com_imagem: "Com imagem", lugares_com_rede: "Com rede social", lugares_com_cardapio: "Com cardápio" };
function telaAtualizacao() {
  const raiz = h("div", {});
  if (!ATU.carregado) { carregarAtualizacao(); return raiz.append(h("div", { class: "aviso-caixa", text: ATU.erro ? "Não consegui carregar: " + ATU.erro : "Carregando…" })) || raiz; }
  const l = ATU.lista, u = l[0];
  if (!u) return raiz.append(h("div", { class: "vazio", text: "Nenhuma atualização do app registrada ainda." })) || raiz;
  raiz.append(h("div", { class: "cartao-atu" }, h("div", { class: "linha-chips" }, chip(u.estado === "publicado" ? "Publicado" : u.estado, u.estado === "publicado" ? "ok" : "warn"), chip("App versão " + u.versao, "ouro")),
    h("b", { class: "grande", text: dh(u.quando) }), h("small", { text: u.origem }), h("p", { class: "dica", text: u.resumo })));
  raiz.append(secao("O que foi enviado ao app", h("div", { class: "kpis g4" }, Object.entries(u.totais).map(([k, v]) => kpi(ROT_TOT[k] || bonito(k), v)))));
  const ant = l[1];
  if (ant) { const dif = Object.entries(u.totais).map(([k, v]) => [k, v - (ant.totais[k] || 0)]).filter(([, d]) => d); raiz.append(secao("Mudou desde o envio anterior", dif.length ? h("div", { class: "lista" }, dif.map(([k, d]) => h("div", {}, h("span", { text: ROT_TOT[k] || k }), h("b", { text: (d > 0 ? "+" : "") + num(d) })))) : h("p", { class: "dica", text: `Nada mudou em relação à versão ${ant.versao} (${dh(ant.quando)}).` }))); }
  const r = COB.resumo, rv = REV, nd = DESC.lista || [];
  raiz.append(secao("Ainda fora do app, por regra", h("div", { class: "lista" },
    h("div", { style: "display:block" }, h("b", { text: `${num(nd.length)} descobertas do Geo Scanner` }), h("small", { style: "display:block", text: "Achadas no OpenStreetMap e aguardando validação do Revisor. Não entram no app." })),
    rv ? h("div", { style: "display:block" }, h("b", { text: `${num(rv.aguardando_revisao)} lugares abaixo de 75 pontos` }), h("small", { style: "display:block", text: "Já estão no app como antes. O filtro de publicação pela nota só será ligado na Fase 9." })) : null,
    r ? h("div", { style: "display:block" }, h("b", { text: "Cobertura geográfica" }), h("small", { style: "display:block", text: "Análise interna do painel. Não vai para o app." })) : null)));
  raiz.append(secao("Histórico de envios", h("div", { class: "lista" }, l.map((x) => h("div", { style: "display:block" }, h("b", { text: `Versão ${x.versao} · ${dh(x.quando)}` }), h("small", { style: "display:block", text: `${x.origem} · ${num(x.totais.lugares)} lugares, ${num(x.totais.eventos)} eventos` }))))));
  raiz.append(h("p", { class: "dica", text: "A tarefa diária atualiza o app às 11:07 (Brasília), sem aprovação, trocando só os dados e nunca o visual. O app Turiz abre a versão mais recente pelo mesmo link." }));
  return raiz;
}

/* ---------- Arquitetura: as 6 camadas, os 37 bots e os 5 motores, com o estado real de cada um ---------- */
const CAT = (typeof window !== "undefined" && window.CATALOGO_BOTS) || { camadas: {}, bots: [], motores: [] };
const EST_ROT = { existente: "Existe", parcial: "Em parte", planejado: "Planejado", bloqueado: "Bloqueado" };
function telaArquitetura() {
  const raiz = h("div", { class: "arq" }, h("a", { class: "voltar", href: "#/mais" }, icone("back"), "Sistema"));
  const cont = { existente: 0, parcial: 0, planejado: 0, bloqueado: 0 }; CAT.bots.forEach((b) => cont[b.estado]++);
  
  raiz.append(h("div", { class: "kpis g4" }, kpi("Bots na arquitetura", CAT.bots.length), kpi("Existem", cont.existente, "rodam hoje"), kpi("Em parte", cont.parcial, "parte já existe"), kpi("Planejados", cont.planejado), kpi("Bloqueados", cont.bloqueado, "privacidade"), kpi("Motores", CAT.motores.length, "compartilhados")));
  const fluxo = (t, sub) => h("div", { class: "arq-no" }, h("i", { class: "ponto" }), h("div", {}, h("b", { text: t }), h("small", { text: sub })));
  raiz.append(secao("Como a informação anda", h("div", { class: "arq-fluxo" }, fluxo("Fontes", "OpenStreetMap · Receita (dados abertos) · sites · eventos · Google (com chave)"), h("div", { class: "seta", "aria-hidden": "true", text: "↓" }),
    fluxo("Orquestrador (Core)", "agenda, fila com prioridade, retry, dead-letter, pausa"), h("div", { class: "seta", "aria-hidden": "true", text: "↓" }),
    fluxo("6 camadas de bots", "captação → inteligência e qualidade → enriquecimento → território"), h("div", { class: "seta", "aria-hidden": "true", text: "↓" }),
    fluxo("Banco e app", "arquivos versionados no GitHub → app Turiz (atualização diária, sem aprovação)"))));
  const botVivo = (id) => { const e = efetivo(ST[id]); return e === "rodando" ? `rodando ${ST[id].percentual || 0}%` : e === "erro" ? "com erro" : null; };
  for (const [k, nome] of Object.entries(CAT.camadas)) {
    const bs = CAT.bots.filter((b) => b.camada === k);
    raiz.append(h("section", { class: "arq-camada" }, h("div", { class: "arq-cab" }, h("i", { class: "ponto" }), h("div", {}, h("b", { text: nome }), h("small", { text: `${bs.length} bots · ${bs.filter((b) => b.estado === "existente" || b.estado === "parcial").length} já têm base` }))),
      h("div", { class: "arq-bots" }, bs.map((b) => {
        const vivos = (b.bot_atual || []).map(botVivo).filter(Boolean);
        return h("div", { class: `arq-bot est-${b.estado}` }, h("div", { class: "l1" }, h("b", { text: b.nome }), h("span", { class: `chip ${b.estado === "existente" ? "ok" : b.estado === "parcial" ? "warn" : b.estado === "bloqueado" ? "err" : ""}`, text: EST_ROT[b.estado] })),
          h("small", { text: b.funcao }),
          b.bot_atual.length ? h("div", { class: "arq-links" }, b.bot_atual.map((id) => h("a", { href: "#/chat/" + id, text: meta(id).nome }))) : null,
          vivos.length ? h("div", { class: "chip run", text: vivos[0] }) : null,
          b.restricao ? h("small", { class: "arq-restr", text: b.restricao }) : null);
      }))));
  }
  raiz.append(secao("Motores compartilhados", h("div", { class: "arq-bots" }, CAT.motores.map((m) => h("div", { class: `arq-bot est-${m.estado}` }, h("div", { class: "l1" }, h("b", { text: m.nome }), h("span", { class: `chip ${m.estado === "existente" ? "ok" : m.estado === "parcial" ? "warn" : ""}`, text: EST_ROT[m.estado] })), h("small", { text: m.funcao }), h("small", { class: "arq-restr", text: "Base: " + m.base_atual }))))));
  raiz.append(secao("Contrato entre bots", h("p", { class: "dica", text: "Cada bot recebe uma tarefa (alvo, o que procurar, fontes autorizadas, resultado esperado) e devolve achados com fonte original, data, evidência e confiança. CNPJ, CPF e e-mail nunca trafegam. Trocar o método de um bot não muda o resto do sistema." })));
  return raiz;
}
function telaEmBreve(nome) {
  const t = { descobertas: ["Descobertas", "Aqui aparecerão os estabelecimentos e perfis novos achados pelos scanners (Instagram, Geo, Web e Social), com a origem e a cobertura por região e categoria."],
  }[nome] || ["Em breve", ""];
  return h("div", {}, h("div", { class: "aviso-caixa", text: t[1] + " Esta etapa ainda não foi construída; nenhum número é mostrado até haver dados reais." }));
}
function telaDados() {
  const raiz = h("div", {}, secao("O que cada bot já guardou no sistema", null));
  const lista = h("div", { class: "lista" });
  for (const b of REG.bots) {
    const t = ST[b.id] && ST[b.id].totais;
    if (!t || !Object.keys(t).length) continue;
    lista.append(h("div", { style: "display:block" }, h("b", { text: b.nome }), h("div", { class: "minis" }, Object.entries(t).map(([k, v]) => h("span", {}, `${ROT_TOTAL[k] || bonito(k)} `, h("b", { text: num(v) }))))));
  }
  if (!lista.children.length) lista.append(h("div", { class: "vazio", text: "Os totais aparecem depois da primeira execução de cada bot." }));
  raiz.append(lista);
  const arquivos = REG.bots.flatMap((b) => b.saidas).filter((v, i, a) => a.indexOf(v) === i);
  raiz.append(secao("Arquivos de dados", h("div", { class: "lista" }, arquivos.map((p) => h("div", {}, h("span", { text: p }), h("a", { href: `https://github.com/${cfg.repo}/blob/${cfg.dados}/${p}`, target: "_blank", rel: "noopener", text: "abrir" }))))));
  raiz.append(h("p", { class: "dica", text: "Tudo que os bots captam entra direto no sistema Turiz, sem aprovação. O app Turiz recebe esses dados automaticamente todo dia." }));
  return raiz;
}
function telaEventos() {
  const s = ST.eventos;
  const raiz = h("div", {}, h("a", { class: "voltar", href: "#/mais" }, icone("back"), "Sistema"));
  if (!s) return raiz.appendChild(h("div", { class: "aviso-caixa", text: "O bot de eventos ainda não rodou." })) && raiz;
  raiz.append(h("div", { class: "kpis g4" }, kpi("Eventos no sistema", (s.totais || {}).eventos), kpi("Fontes", (s.totais || {}).fontes), kpi("Captados (última)", (s.contagem || {}).captados), kpi("Novos", (s.contagem || {}).novos)));
  raiz.append(secao("Fontes e situação", h("div", { class: "lista" }, (s.fontes || []).map((f) => h("div", {}, h("span", {}, h("b", { text: f.nome }), f.mensagem ? h("div", { class: "dica", text: f.mensagem }) : null, f.novos != null ? h("div", { class: "dica", text: `${num(f.coletados)} coletados · ${num(f.novos)} novos` }) : null), h("small", { text: f.estado }))))));
  raiz.append(h("div", { class: "acoes" }, h("a", { class: "btn", href: "#/bot/eventos" }, "Abrir o bot de eventos")));
  raiz.append(h("p", { class: "dica", text: "Eventos expirados saem das listagens ativas, mas ficam no histórico (nada é apagado)." }));
  return raiz;
}
function telaHistorico() {
  const hist = historicoGeral().slice(0, 60);
  const fin = tarefas().filter((t) => ["concluida", "concluida_parcial", "falhou", "cancelada", "expirada"].includes(t.estado)).sort((a, b) => ((b.finalizada_em || "") > (a.finalizada_em || "") ? 1 : -1)).slice(0, 20);
  return h("div", {}, h("a", { class: "voltar", href: "#/mais" }, icone("back"), "Sistema"),
    fin.length ? secao("Tarefas do Core", fin.map((t) => linhaTarefa(t, false))) : null,
    secao("Execuções dos bots", h("div", { class: "lista" }, hist.length ? hist.map((x) => { const l = seguro(x.run_url);
      return h("div", {}, h("span", {}, h("b", { text: meta(x.bot).nome }), h("div", { class: "dica", text: `${ROTULO[x.estado] || x.estado} · ${duracao(Math.max(0, Math.round((new Date(x.fim) - new Date(x.inicio)) / 1000)))}${x.cont.novos ? ` · ${x.cont.novos} novos` : ""}${x.msg ? " — " + x.msg : ""}` })), l ? h("a", { href: l, target: "_blank", rel: "noopener", text: dh(x.fim) }) : h("small", { text: dh(x.fim) })); })
      : h("div", { class: "vazio", text: "Sem execuções registradas." }))));
}
function telaLogs(id) {
  const sel = h("select", { onchange: (e) => { location.hash = `#/logs/${e.target.value}`; } }, ...REG.bots.map((b) => h("option", { value: b.id, text: b.nome, ...(b.id === (id || "osm") ? { selected: true } : {}) })));
  const alvo = id || "osm", s = ST[alvo];
  const t = tarefas().filter((x) => x.bot === alvo).slice(-5).flatMap((x) => (x.logs || []).map((l) => `[tarefa ${x.id}] ${l}`));
  return h("div", {}, h("a", { class: "voltar", href: "#/mais" }, icone("back"), "Sistema"), h("label", { text: "Bot" }), sel,
    secao("Registro da última execução", h("div", { class: "log", text: s && s.log && s.log.length ? s.log.map((l) => `${hora(l.t)}  ${l.txt}`).join("\n") : "Sem registro ainda." })),
    t.length ? secao("Registro das tarefas do Core", h("div", { class: "log", text: t.join("\n") })) : null);
}
function telaFontes() {
  const s = ST.eventos;
  return h("div", {}, h("a", { class: "voltar", href: "#/mais" }, icone("back"), "Sistema"),
    secao("Fontes de eventos", h("div", { class: "lista" }, s && s.fontes && s.fontes.length ? s.fontes.map((f) => h("div", {}, h("span", {}, h("b", { text: f.nome }), f.mensagem ? h("div", { class: "dica", text: f.mensagem }) : null), h("small", { text: f.estado }))) : h("div", { class: "vazio", text: "Sem fontes registradas ainda." }))),
    h("h2", { style: "margin:24px 0 4px", text: "Adicionar site de eventos" }), formFonte());
}
/* ---------- TURIZ V2 (data/inteligencia/resumo.json): o que o app V2 publica, o que fica de fora e por quê ---------- */
const V2R = { dados: null };
const ROT_FAIXA = { alta: "Alta (90 ou mais)", confiavel: "Confiável (75 a 89)", necessita_revisao: "Precisa de revisão (50 a 74)" };
const ROT_FOTO = { verificada: "Verificada", com_ressalva: "Com ressalva (site oficial, sem autorização formal registrada)", pendente: "Pendente de revisão", rejeitada: "Rejeitada" };
function telaV2() {
  const r = V2R.dados, raiz = h("div", {}, h("a", { class: "voltar", href: "#/mais" }, icone("back"), "Sistema"));
  if (!r) return raiz.append(h("div", { class: "aviso-caixa", text: "O bot de Inteligência ainda não gerou data/inteligencia/resumo.json. Rode o workflow inteligencia.yml." })) || raiz;
  const pct = (n) => r.publicados ? `${String(Math.round((n / r.publicados) * 1000) / 10).replace(".", ",")}% dos publicados` : "";
  raiz.append(h("div", { class: "kpis g4" }, kpi("Publicados no V2", r.publicados, `de ${num(r.base_total)} registros na base`), kpi("Com especialidade", r.com_especialidade, pct(r.com_especialidade)),
    kpi("Com prato", r.com_prato, pct(r.com_prato)), kpi("Com experiência", r.com_experiencia, pct(r.com_experiencia))));
  raiz.append(h("div", { class: "kpis g4" }, kpi("Com faixa de preço", r.com_preco, r.com_preco ? pct(r.com_preco) : "nenhum cardápio com preço publicado ainda"), kpi("Com foto revisada", r.com_foto, "verificada ou com ressalva"),
    kpi("Roteiros a pé", r.roteiros), kpi("Fora de grandes redes", r.descobertas_fora_de_rede)));
  raiz.append(secao("Por que um registro fica fora do app", barrasObj(r.excluidos || {}), h("p", { class: "dica", text: "Nada é apagado da base: esses registros só não aparecem no app até ganharem nome comercial, localização ou confiança suficiente." })));
  raiz.append(secao("Confiança dos publicados", barrasObj(r.faixas_confianca || {}, ROT_FAIXA), h("p", { class: "dica", text: "A nota soma fonte, confirmação por outra fonte, atualidade e campos completos. Cada lugar mostra no app os fatores que formaram a nota." })));
  const est = (o) => barrasObj(o || {}, { observado: "Observado (visto no site, cardápio ou mapa)", declarado: "Declarado (pelo próprio lugar ou cadastro)", inferido: "Inferido (pelo nome ou categoria)", confirmado: "Confirmado" });
  raiz.append(secao("Especialidades por estado", est(r.estados_especialidades)), secao("Pratos por estado", est(r.estados_pratos)), secao("Experiências por estado", est(r.estados_experiencias)));
  raiz.append(secao("Fotos (verificação de imagens)", barrasObj(r.fotos_verificacao || {}, ROT_FOTO), h("p", { class: "dica", text: "Só fotos verificadas ou com ressalva entram no app, sempre com crédito. Pedidos de remoção chegam pela fila de sugestões (tipo remocao_imagem) da API." })));
  raiz.append(secao("Eventos por estado", barrasObj(r.eventos || {}, { confirmado: "Confirmado", anunciado: "Anunciado", cancelado: "Cancelado", encerrado: "Encerrado", incompleto: "Incompleto" })));
  raiz.append(secao("Fontes pelos 8 estados da Central", barrasObj(r.fontes || {}), h("a", { class: "btn peq", href: "#/omnidata/fontes" }, "Abrir a Central de fontes")));
  raiz.append(secao("Publicados por zona", barrasObj(r.por_zona || {})), secao("Publicados por fonte de origem", barrasObj(r.por_fonte || {}, { osm: "OpenStreetMap", receita: "Receita Federal (dados abertos)" })));
  raiz.append(h("p", { class: "dica", text: `Gerado em ${dh(r.gerado_em)} pelo bot Inteligência (sem rede e sem IA paga). A fila de revisão de sugestões e pedidos de remoção fica em GET /admin/sugestoes na API, com chave de moderação.` }));
  return raiz;
}

function telaCustos() {
  const hist = historicoGeral(), por = {};
  for (const x of hist) { const d = Math.max(0, (new Date(x.fim) - new Date(x.inicio)) / 1000); por[x.bot] = por[x.bot] || { n: 0, s: 0 }; por[x.bot].n++; por[x.bot].s += d; }
  const linhas = Object.entries(por).sort((a, b) => b[1].s - a[1].s);
  const total = linhas.reduce((a, [, v]) => a + v.s, 0);
  return h("div", {}, h("a", { class: "voltar", href: "#/mais" }, icone("back"), "Sistema"),
    h("div", { class: "kpis g4" }, kpi("Tempo nas últimas execuções", duracao(Math.round(total))), kpi("Execuções registradas", hist.length), kpi("Custo em dinheiro", "R$ 0", "GitHub Actions é grátis em repositório público"), kpi("Chaves pagas", "0", "Google/Ticketmaster aguardando chave")),
    secao("Tempo de execução por bot", h("div", { class: "lista" }, linhas.length ? linhas.map(([id, v]) => h("div", {}, h("span", {}, h("b", { text: meta(id).nome }), h("div", { class: "dica", text: `${v.n} execuções · média ${duracao(Math.round(v.s / v.n))}` })), h("small", { text: duracao(Math.round(v.s)) }))) : h("div", { class: "vazio", text: "Sem execuções registradas." }))),
    h("p", { class: "dica", text: "Mostra o que foi medido de verdade. Consumo de cotas de APIs pagas será medido quando as chaves existirem." }));
}

/* ---------- fontes de eventos: adicionar site (valida e edita fontes_eventos.yml; precisa de Contents: escrita) ---------- */
function formFonte() {
  const url = h("input", { id: "f-url", placeholder: "https://site-de-eventos.com.br/agenda", inputmode: "url", autocapitalize: "none" });
  const nome = h("input", { id: "f-nome", placeholder: "Nome da fonte (ex.: Agenda do Sesc)" });
  const lista = h("input", { id: "f-lista", type: "checkbox" });
  const padrao = h("input", { id: "f-padrao", placeholder: "Padrão dos links, ex.: ^/evento/", autocapitalize: "none" });
  const ok = h("input", { id: "f-ok", type: "checkbox" });
  return h("div", {},
    h("p", { class: "dica", text: "O bot lê os dados estruturados (schema.org) das páginas e respeita o robots.txt do site. Se o site bloquear robôs, a fonte aparece como bloqueada. Para adicionar o token precisa também de “Contents: leitura e escrita”." }),
    h("label", { for: "f-url", text: "Endereço da página" }), url, h("label", { for: "f-nome", text: "Nome" }), nome,
    h("div", { class: "cx" }, lista, h("label", { for: "f-lista", style: "margin:0", text: "É uma lista: seguir o link de cada evento" })), padrao,
    h("div", { class: "cx" }, ok, h("label", { for: "f-ok", style: "margin:0", text: "Posso coletar eventos deste site" })),
    h("div", { class: "acoes" }, h("button", { class: "btn prim", onclick: () => adicionarFonte({ url: url.value.trim(), nome: nome.value.trim(), lista: lista.checked, padrao: padrao.value.trim(), ok: ok.checked }) }, "Adicionar fonte")));
}
function trechoFonte(f) {
  const u = new URL(f.url);
  if (u.protocol !== "https:") throw new Error("Use um endereço https://");
  if (!/^[\w.\-]+$/.test(u.hostname)) throw new Error("Endereço inválido.");
  const slug = u.hostname.replace(/^www\./, "").replace(/[^a-z0-9]+/gi, "-").toLowerCase().replace(/^-|-$/g, "").slice(0, 40);
  const nome = (f.nome || u.hostname).replace(/[\r\n]/g, " ").slice(0, 80);
  const cfgl = `{url: ${JSON.stringify(u.href)}, cidade: "São Paulo"${f.lista ? `, listagem: true, padrao_link: ${JSON.stringify(f.padrao || "^/")}, limite: 40, pausa: 2` : ""}}`;
  return { slug, texto: `\n  - slug: ${slug}\n    nome: ${JSON.stringify(nome)}\n    conector: jsonld\n    ativo: true\n    intervalo_horas: 24\n    prioridade: 40\n    autorizacao: autorizada       # adicionado pelo painel do celular\n    config: ${cfgl}\n` };
}
async function adicionarFonte(f) {
  if (!exigirToken()) return;
  if (!f.ok) return aviso("Marque que pode coletar deste site.");
  let t; try { t = trechoFonte(f); } catch (e) { return aviso(e.message || "Endereço inválido."); }
  const g = await gh(`/repos/${cfg.repo}/contents/fontes_eventos.yml?ref=${cfg.dados}`);
  if (!g.ok) return aviso(`Não consegui ler o cadastro (${g.status}).`);
  const arq = await g.json();
  const atual = new TextDecoder().decode(Uint8Array.from(atob(arq.content.replace(/\n/g, "")), (c) => c.charCodeAt(0)));
  if (new RegExp(`^\\s*- slug: ${t.slug}\\s*$`, "m").test(atual)) return aviso("Essa fonte já existe.");
  const novo = (atual.endsWith("\n") ? atual : atual + "\n") + t.texto;
  const bytes = new TextEncoder().encode(novo); let bin = ""; bytes.forEach((b) => { bin += String.fromCharCode(b); });
  const r = await gh(`/repos/${cfg.repo}/contents/fontes_eventos.yml`, { method: "PUT", body: JSON.stringify({ message: `fonte de eventos adicionada pelo painel: ${t.slug}`, content: btoa(bin), sha: arq.sha, branch: cfg.dados }) });
  aviso(r.ok ? "Fonte adicionada. Ela entra na próxima coleta de eventos." : `Não consegui gravar (${r.status}).`);
}

/* ---------- ajustes ---------- */
function telaAjustes() {
  const repo = h("input", { id: "f-repo", value: cfg.repo, autocapitalize: "none", autocomplete: "off", spellcheck: "false" });
  const tok = h("input", { id: "f-tok", type: "password", value: cfg.token, placeholder: "github_pat_…", autocomplete: "off", spellcheck: "false" });
  const g = global();
  const conc = h("input", { type: "number", min: 1, max: 4, value: g.max_concorrencia || 1 }), ttl = h("input", { type: "number", min: 1, max: 168, value: g.ttl_espera_horas || 24 }), ret = h("input", { type: "number", min: 1, max: 90, value: g.retencao_dias || 14 });
  return h("div", {}, h("a", { class: "voltar", href: "#/mais" }, icone("back"), "Sistema"), h("h2", { style: "margin-bottom:4px", text: "Conexão com o GitHub" }),
    h("label", { for: "f-repo", text: "Repositório" }), repo, h("label", { for: "f-tok", text: "Token do GitHub (opcional)" }), tok,
    h("p", { class: "dica", text: "Sem token você só acompanha. Com token também comanda os bots (executar, pausar, agendar, cancelar). Crie em GitHub → Settings → Developer settings → Fine-grained tokens, só para este repositório, com Actions: leitura e escrita (e Contents: leitura e escrita só se for adicionar sites de eventos). Por segurança, fica só enquanto o app está aberto: ao fechar, o token é apagado e você cola de novo. Use um token com validade curta." }),
    h("div", { class: "acoes" },
      h("button", { class: "btn prim", onclick: () => { cfg = { ...cfg, repo: repo.value.trim(), token: tok.value.trim() }; salvarCfg(cfg); aviso("Salvo."); atualizar(true); } }, "Salvar"),
      h("button", { class: "btn", onclick: async () => { cfg = { ...cfg, repo: repo.value.trim(), token: tok.value.trim() };
        try { const r = await fetch(`https://api.github.com/repos/${cfg.repo}`, cfg.token ? { headers: { Authorization: `Bearer ${cfg.token}` } } : {}); aviso(r.ok ? "Conexão ok." : `GitHub respondeu ${r.status}.`); } catch { aviso("Sem conexão com o GitHub."); } } }, "Testar")),
    h("h2", { style: "margin:28px 0 4px", text: "Regras gerais do Core" }),
    h("div", { class: "interruptor" }, h("span", { text: "Fuso dos horários" }), h("b", { text: g.timezone || TZ })),
    h("label", { text: "Bots rodando ao mesmo tempo (1 a 4)" }), conc, h("label", { text: "Tarefa esperando na fila expira em (horas)" }), ttl, h("label", { text: "Guardar histórico de tarefas por (dias)" }), ret,
    h("div", { class: "acoes" }, h("button", { class: "btn prim", onclick: () => comando({ acao: "config_global", campos: { max_concorrencia: parseInt(conc.value, 10), ttl_espera_horas: parseInt(ttl.value, 10), retencao_dias: parseInt(ret.value, 10) } }, { confirmar: "Salvar as regras gerais?" }) }, "Salvar regras")),
    h("p", { class: "dica", text: "Com mais de 1 bot ao mesmo tempo, workflows que gravam os mesmos arquivos de dados ainda se enfileiram no GitHub; deixe em 1 enquanto a cadeia antiga estiver ativa." }));
}

/* ---------- rotas ---------- */
const ChatEstado = { id: null, colado: true };
const rota = () => { const p = location.hash.replace(/^#\/?/, "").split("/"); return { tela: p[0] || "geral", id: p[1] }; };
const PAGINAS = {
  geral: ["Início", "Central de inteligência gastronômica de São Paulo"], bots: ["Bots", "Cada bot é uma conversa. Toque para ver o que ele mapeou e o que está fazendo."], chat: ["Bots", "Cada bot é uma conversa. Toque para ver o que ele mapeou e o que está fazendo."],
  agenda: ["Calendário", "Eventos, feriados e movimento esperado"], base: ["Base", "O que o Turiz já sabe sobre os lugares"], cobertura: ["Base", "O que o Turiz já sabe sobre os lugares"], descobertas: ["Base", "O que o Turiz já sabe sobre os lugares"], revisao: ["Base", "O que o Turiz já sabe sobre os lugares"],
  mais: ["Sistema", "Operação, controles e preferências"], fila: ["Fila de tarefas", "Tarefas em espera, em andamento e dead-letter"], "agenda-bots": ["Agendamento dos bots", "Horários em Brasília e dependências"], historico: ["Histórico", "Execuções recentes"], logs: ["Logs", "Registro detalhado por bot"],
  fontes: ["Fontes", "Sites de eventos e fontes de dados"], custos: ["Custos e consumo", "O que foi medido de verdade"], v2: ["TURIZ V2", "O que o app V2 publica, com que confiança, e o que fica de fora"], dados: ["Banco de dados", "Arquivos de dados do sistema"], eventos: ["Eventos", "Fontes e eventos captados"], ajustes: ["Configurações", "Conexão e regras gerais"],
  atualizacao: ["Atualização do app", "O que já foi enviado ao app Turiz"], arquitetura: ["Arquitetura", "Descobrir. Validar. Recomendar."],
  omnidata: ["TURIZ OMNIDATA", "Inteligência de dados: fontes, qualidade, duplicados, imprensa e insights"] };
const ABA = { geral: "geral", bots: "bots", chat: "bots", bot: "bots", logs: "bots", agenda: "agenda", base: "base", cobertura: "base", descobertas: "base", revisao: "base", omnidata: "base" };
const SEM_CABECALHO = (r) => (r.tela === "chat" && r.id) || r.tela === "bot" || (r.tela === "cobertura" && r.id) || r.tela === "em-breve";
function desenhar() {
  const r = rota();
  document.querySelectorAll(".abas a").forEach((a) => a.setAttribute("aria-current", a.dataset.tela === (ABA[r.tela] || "mais") ? "page" : "false"));
  const caixa = document.getElementById("log-caixa"), colado = caixa && caixa.scrollTop + caixa.clientHeight >= caixa.scrollHeight - 8, y = window.scrollY;
  ChatEstado.colado = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 140;
  const telas = { base: telaBase, chat: telaBots, "agenda-bots": telaAgendaBots, arquitetura: telaArquitetura, atualizacao: telaAtualizacao, descobertas: telaDescobertas, cobertura: telaCobertura, revisao: telaRevisao, geral: telaGeral, bots: telaBots, agenda: telaAgenda, fila: telaFila, mais: telaMais, dados: telaDados, eventos: telaEventos, historico: telaHistorico, fontes: telaFontes, v2: telaV2, custos: telaCustos, ajustes: telaAjustes };
  const tela = r.tela === "bot" ? detalheBot(r.id) : r.tela === "logs" ? telaLogs(r.id) : r.tela === "em-breve" ? telaEmBreve(r.id) : r.tela === "cobertura" && r.id ? detalheCobertura(r.id) : r.tela === "chat" && r.id ? telaChatBot(r.id) : r.tela === "omnidata" ? telaOmni(r.id) : (telas[r.tela] || telaGeral)();
  const topo = [];
  if (!SEM_CABECALHO(r)) {
    const [t, sub] = PAGINAS[r.tela] || ["", ""];
    if (t) topo.push(h("div", { class: "pg" }, h("h1", { text: t }), sub ? h("p", { text: sub }) : null));
    if (["base", "cobertura", "descobertas", "revisao"].includes(r.tela)) topo.push(subnavBase(r.tela));
    if (r.tela === "omnidata") topo.push(subnavOmni(r.id || "visao"));
  }
  $main.replaceChildren(...topo, tela);
  const sn = $main.querySelector(".subnav"), at = sn && sn.querySelector('a[aria-current="page"]');
  if (at) sn.scrollLeft = Math.max(0, at.offsetLeft - sn.offsetLeft - (sn.clientWidth - at.clientWidth) / 2);
  const nova = document.getElementById("log-caixa"); if (nova && colado !== false) nova.scrollTop = nova.scrollHeight;
  const fim = document.getElementById("chat-fim");
  if (fim) { if (ChatEstado.id !== r.id || ChatEstado.colado) fim.scrollIntoView({ block: "end" }); else window.scrollTo(0, y); ChatEstado.id = r.id; }
  else { window.scrollTo(0, y); ChatEstado.id = null; }
  atualizarPontinho();
  document.getElementById("titulo").textContent = (PAGINAS[r.tela] || ["Turiz"])[0];
}
window.addEventListener("hashchange", () => { window.scrollTo(0, 0); desenhar(); if (!["ajustes"].includes(rota().tela)) atualizar(); });
document.getElementById("btn-atualizar").addEventListener("click", () => atualizar(true));
const btnTema = document.getElementById("btn-tema"); if (btnTema) btnTema.addEventListener("click", alternarTema);
document.addEventListener("visibilitychange", () => { if (!document.hidden) atualizar(); });
setInterval(() => { if (!document.hidden && Date.now() - ultimaBusca >= (algumRodando() || ["bot", "fila", "chat"].includes(rota().tela) ? 6000 : 45000)) atualizar(); }, 4000);

if ("serviceWorker" in navigator && location.protocol.startsWith("http")) navigator.serviceWorker.register("sw.js").catch(() => {});
$main.replaceChildren(h("p", { class: "carregando", text: "Carregando os bots…" }));
atualizar();
window.__painel = { ST, CTL, desenhar };   // usado nos testes
})();
