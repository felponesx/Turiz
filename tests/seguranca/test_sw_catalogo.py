"""Service worker (app/static/sw-turiz.js) rodando de verdade no Node, com cache e rede simulados.
O que importa para a privacidade: ele só toca em GET da mesma origem para a lista fechada de arquivos públicos do catálogo."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SW = Path(__file__).resolve().parents[2] / "app" / "static" / "sw-turiz.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="precisa do Node")

HARNESS = r"""
const fs = require("fs");
const src = fs.readFileSync(process.argv[2], "utf8");
const handlers = {}, store = new Map(), deletados = [], rede = [], pendentes = [];
let modoRede = "ok", corpo = "v1", status = 200;
const cache = {
  async match(req) { const r = store.get(req.url); return r ? r.clone() : undefined; },
  async put(req, resp) { store.set(req.url, resp.clone()); },
  async keys() { return [...store.keys()].map(u => new Request(u)); },
  async delete(req) { return store.delete(req.url); },
};
const fakeCaches = { open: async () => cache, keys: async () => ["turiz-catalogo-v1", "turiz-catalogo-v0", "outra-coisa"], delete: async n => { deletados.push(n); return true; } };
const fakeFetch = async req => {
  rede.push(req.url);
  if (modoRede === "falha") throw new TypeError("sem rede");
  const r = new Response(corpo, { status });
  Object.defineProperty(r, "type", { value: "basic" });
  return r;
};
const self = { location: { href: "https://app.test/sw-turiz.js?app=/turiz", origin: "https://app.test" }, addEventListener: (n, f) => { handlers[n] = f; },
  skipWaiting() {}, clients: { claim: async () => {}, matchAll: async () => [], openWindow: async () => {} }, registration: { showNotification: async () => {} } };
new Function("self", "caches", "fetch", src)(self, fakeCaches, fakeFetch);

async function pedir(url, opts = {}) {
  const req = new Request(url, opts);
  let resposta = null, tomou = false;
  await handlers.fetch({ request: req, respondWith(p) { tomou = true; resposta = p; }, waitUntil(p) { pendentes.push(p); } });
  const r = resposta ? await resposta : null;
  await Promise.all(pendentes.splice(0));
  return { tomou, texto: r && r.ok !== undefined ? (r.ok ? await r.text() : "ERRO") : null };
}
(async () => {
  const out = {};
  // 1) o que é interceptado e o que nunca é
  const casos = {
    api: ["https://app.test/lugares?q=a", {}], conta: ["https://app.test/privacidade/consentimentos", {}], sem_lista: ["https://app.test/data/lugares.json", {}],
    resumo: ["https://app.test/data/receita_resumo.md", {}], post: ["https://app.test/data/front_manifest.json", { method: "POST", body: "x" }],
    outra_origem: ["https://evil.test/data/front_manifest.json", {}], range: ["https://app.test/data/fotos/12.jpg", { headers: { Range: "bytes=0-10" } }],
    foto_texto: ["https://app.test/data/fotos/abc.jpg", {}], prefixo_fundo: ["https://app.test/a/b/data/front_manifest.json", {}],
    manifesto: ["https://app.test/data/front_manifest.json", {}], manifesto_prefixo: ["https://app.test/turiz/data/front_manifest.json", {}],
    foto: ["https://app.test/data/fotos/12.jpg", {}], foto_exemplo_antiga: ["https://app.test/data/fotos_exemplo/bar-3.jpg", {}], lista: ["https://app.test/data/lugares_front.json.gz?v=a", {}],
  };
  out.interceptou = {};
  for (const [k, [u, o]] of Object.entries(casos)) { modoRede = "ok"; out.interceptou[k] = (await pedir(u, o)).tomou; }
  out.fetch_dos_nao_interceptados = rede.filter(u => /lugares\?|consentimentos|lugares\.json$|receita_resumo|evil\.test|abc\.jpg|a\/b\/data|fotos_exemplo/.test(u)).length;
  store.clear(); rede.length = 0;

  // 2) manifesto: rede primeiro; sem rede, a última cópia boa; erro do servidor não vira cópia
  modoRede = "ok"; corpo = "manifesto-v1"; out.manifesto_online = (await pedir("https://app.test/data/front_manifest.json")).texto;
  modoRede = "falha"; out.manifesto_offline = (await pedir("https://app.test/data/front_manifest.json")).texto;
  modoRede = "ok"; corpo = "manifesto-v2"; out.manifesto_novo = (await pedir("https://app.test/data/front_manifest.json")).texto;
  status = 500; corpo = "quebrado"; await pedir("https://app.test/data/front_manifest.json"); status = 200;
  modoRede = "falha"; out.manifesto_depois_do_500 = (await pedir("https://app.test/data/front_manifest.json")).texto;
  store.clear(); rede.length = 0; modoRede = "ok";

  // 3) lista versionada: imutável por versão; versão nova poda a antiga; sem ?v= nunca serve cópia velha estando online
  corpo = "lista-v1"; const L = "https://app.test/data/lugares_front.json";
  out.lista_v1 = (await pedir(L + "?v=1")).texto; out.lista_v1_de_novo = (await pedir(L + "?v=1")).texto; out.fetches_lista_v1 = rede.length;
  corpo = "lista-v2"; out.lista_v2 = (await pedir(L + "?v=2")).texto;
  out.cache_depois_da_v2 = [...store.keys()].map(u => u.split("?")[1]);
  corpo = "lista-sem-v"; out.sem_v_online = (await pedir(L)).texto; corpo = "outra"; out.sem_v_online_2 = (await pedir(L)).texto;
  store.clear(); rede.length = 0;

  // 4) fotos: responde da cópia e revalida em segundo plano; no máximo 400 fotos guardadas
  corpo = "foto-antiga"; out.foto_1 = (await pedir("https://app.test/data/fotos/7.jpg")).texto;
  corpo = "foto-nova"; out.foto_2 = (await pedir("https://app.test/data/fotos/7.jpg")).texto; out.foto_3 = (await pedir("https://app.test/data/fotos/7.jpg")).texto;
  for (let i = 100; i < 560; i++) await pedir(`https://app.test/data/fotos/${i}.jpg`);
  out.fotos_guardadas = [...store.keys()].filter(u => u.includes("/data/fotos/")).length;
  out.foto_mais_antiga_saiu = !store.has("https://app.test/data/fotos/7.jpg");

  // 5) ativação: apaga só caches antigos do catálogo (e fotos ilustrativas que versões antigas guardaram); push segue de pé
  store.set("https://app.test/data/fotos_exemplo/bar-3.jpg", new Response("antiga"));
  await handlers.activate({ waitUntil: p => pendentes.push(p) }); await Promise.all(pendentes.splice(0));
  out.exemplo_antiga_removida = !store.has("https://app.test/data/fotos_exemplo/bar-3.jpg"); out.fotos_reais_ficaram = [...store.keys()].some(u => u.includes("/data/fotos/"));
  out.apagados = deletados; out.tem_push = typeof handlers.push === "function" && typeof handlers.notificationclick === "function";
  console.log(JSON.stringify(out));
})();
"""


@pytest.fixture(scope="module")
def r(tmp_path_factory):
    js = tmp_path_factory.mktemp("sw") / "harness.js"
    js.write_text(HARNESS, encoding="utf-8")
    p = subprocess.run(["node", str(js), str(SW)], capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_so_intercepta_a_lista_fechada_de_get_da_mesma_origem(r):
    i = r["interceptou"]
    for nunca in ("api", "conta", "sem_lista", "resumo", "post", "outra_origem", "range", "foto_texto", "prefixo_fundo", "foto_exemplo_antiga"):
        assert i[nunca] is False, nunca                                  # API, conta, POST, outro site, resposta parcial e arquivos fora da lista passam direto
    for sim in ("manifesto", "manifesto_prefixo", "foto", "lista"):
        assert i[sim] is True, sim
    assert r["fetch_dos_nao_interceptados"] == 0                         # o worker nem tentou buscar o que não é dele


def test_manifesto_rede_primeiro_com_copia_offline(r):
    assert r["manifesto_online"] == "manifesto-v1" and r["manifesto_offline"] == "manifesto-v1"
    assert r["manifesto_novo"] == "manifesto-v2"
    assert r["manifesto_depois_do_500"] == "manifesto-v2"                # erro do servidor não vira a cópia guardada


def test_lista_versionada_nao_serve_dado_velho_como_novo(r):
    assert r["lista_v1"] == r["lista_v1_de_novo"] == "lista-v1" and r["fetches_lista_v1"] == 1     # a mesma versão vem do cache
    assert r["lista_v2"] == "lista-v2" and r["cache_depois_da_v2"] == ["v=2"]                         # versão nova poda a antiga
    assert r["sem_v_online"] == "lista-sem-v" and r["sem_v_online_2"] == "outra"                      # sem ?v= e com rede: sempre a da rede


def test_fotos_revalidam_em_segundo_plano_e_tem_teto(r):
    assert r["foto_1"] == "foto-antiga" and r["foto_2"] == "foto-antiga"                                # 2ª resposta sai da cópia, na hora
    assert r["foto_3"] == "foto-nova"                                                                   # a revalidação da 2ª já atualizou a cópia
    assert r["fotos_guardadas"] <= 400 and r["foto_mais_antiga_saiu"] is True


def test_ativacao_so_apaga_cache_antigo_do_catalogo_e_o_push_continua(r):
    assert r["apagados"] == ["turiz-catalogo-v0"] and r["tem_push"] is True
    assert r["exemplo_antiga_removida"] is True and r["fotos_reais_ficaram"] is True      # foto ilustrativa antiga sai do cache; foto real fica
