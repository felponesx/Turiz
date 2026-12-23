// Roda a busca do app (frontend/v2/turiz_v2.js) fora do navegador, com as peças do app substituídas por stubs mínimos.
// Entrada (stdin, JSON): {vocab, docs, consultas:[{q, perto, agora}], bairros}. Saída: resultados no mesmo formato de inteligencia.busca.buscar.
const fs = require("fs"), vm = require("vm"), path = require("path");
const ent = JSON.parse(fs.readFileSync(0, "utf8"));
const src = fs.readFileSync(path.join(__dirname, "..", "..", "frontend", "v2", "turiz_v2.js"), "utf8");
const noop = () => "";
const ctx = {
  console, setTimeout, clearTimeout, Promise, Map, Set, JSON, Math, Date, Intl, String, Number, Array, Object, RegExp, Error,
  fetch: () => Promise.reject(new Error("sem rede no teste")),
  document: { addEventListener() {}, getElementById: () => null, activeElement: null },
  lugarMais: r => ({}), anexarMais: () => 0, carregarMais: async () => {}, filtered: () => [], tabOf: n => n,
  V: { explore: noop, home: noop, place: noop, parties: noop, event: noop }, S: { filt: { q: "" }, route: { n: "home" }, fav: new Set(), prefs: { cuisines: new Set() } },
  P: [], PM: {}, EM: {}, MAIS: { base: "mais/" }, USER: [-23.5505, -46.6333], API_BASE: "",
  render() {}, go() {}, ic: noop, esc: s => String(s), num: String, mCard: noop, mNear: () => [], plImg: () => null, hav: () => 0, topbar: noop, toast() {},
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(src, ctx, { filename: "turiz_v2.js" });
const T2 = ctx.TURIZ_V2, v = T2.montarVocab(ent.vocab), bairros = new Set(ent.bairros || []);
const out = ent.consultas.map(c => {
  const r = T2.buscar(c.q, ent.docs, v, c.perto || null, 50, c.agora ? new Date(c.agora) : null, bairros);
  return { q: c.q, consulta: r.consulta, correcoes: r.correcoes, total: r.total, itens: r.itens };
});
process.stdout.write(JSON.stringify({ frases: [...v.frases.keys()].sort(), resultados: out }));
