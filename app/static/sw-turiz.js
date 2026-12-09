/* Service worker do TURIZ: o manifesto da base é sempre buscado na rede (cai para o cache só offline);
   o resto de /data/ vem do cache e é revalidado em segundo plano. Não é registrado por nenhuma página ainda:
   quem servir o front precisa chamar navigator.serviceWorker.register("/static/sw-turiz.js"). */
const CACHE = "turiz-data-v1";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(
  caches.keys().then((ks) => Promise.all(ks.filter((k) => k.startsWith("turiz-data-") && k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())
));

async function redePrimeiro(req) {
  const cache = await caches.open(CACHE);
  try {
    const res = await fetch(req, { cache: "no-store" });
    if (res.ok) cache.put(req, res.clone());
    return res;
  } catch (err) {
    const guardado = await cache.match(req);
    if (guardado) return guardado;
    throw err;
  }
}

async function cachePrimeiro(req, evento) {
  const cache = await caches.open(CACHE);
  const guardado = await cache.match(req);
  const atualizar = fetch(req).then((res) => { if (res.ok) cache.put(req, res.clone()); return res; }).catch(() => null);
  if (guardado) { evento.waitUntil(atualizar); return guardado; }
  return (await atualizar) || Response.error();
}

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin || !url.pathname.includes("/data/")) return;
  e.respondWith(url.pathname.endsWith("/front_manifest.json") ? redePrimeiro(req) : cachePrimeiro(req, e));
});
