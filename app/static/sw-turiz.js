/* TURIZ — service worker. Duas funções, e só estas:
   1) avisos no aparelho (Web Push). O conteúdo vem do servidor do TURIZ, cifrado pelo serviço de push do navegador; o link aberto é sempre uma rota interna.
   2) cópia offline do CATÁLOGO PÚBLICO do app estático (lista de lugares, manifesto e fotos em /data/). Lista fechada abaixo (PERMITIDO):
      nada da API, da conta, de formulários ou de qualquer outra rota é interceptado ou guardado; só GET da mesma origem, sem cookies nem tokens. */
"use strict";
const ROTA=/^[a-z]{2,20}(:[A-Za-z0-9._-]{1,60})?$/;
/* página do app que registrou este worker (ex.: /turiz); só caminhos internos simples */
const APP=(p=>/^\/(?!\/)[A-Za-z0-9_\-/.]{0,60}$/.test(p||"")&&!(p||"").includes("..")?p:"/")(new URL(self.location.href).searchParams.get("app"));
const CATALOGO="turiz-catalogo-v1",MAX_FOTOS=400;
/* únicos arquivos que podem ir para o cache: [1] = nome dentro de /data/ (com um prefixo de pasta opcional, ex.: /turiz/data/) */
const PERMITIDO=/^(?:\/[A-Za-z0-9_-]{1,40})?\/data\/(front_manifest\.json|lugares_front\.json(?:\.gz)?|fotos\/[0-9]{1,9}\.jpg)$/;
self.addEventListener("install",()=>self.skipWaiting());
self.addEventListener("activate",e=>e.waitUntil(Promise.all([
  caches.keys().then(ns=>Promise.all(ns.filter(n=>n.startsWith("turiz-catalogo-")&&n!==CATALOGO).map(n=>caches.delete(n)))),
  /* o app não usa mais fotos ilustrativas: remove as que versões antigas deste worker guardaram */
  caches.open(CATALOGO).then(async c=>{for(const k of await c.keys())if(/\/data\/fotos_exemplo\//.test(new URL(k.url).pathname))await c.delete(k)}).catch(()=>{}),
  self.clients.claim()])));
self.addEventListener("push",e=>{
  let d={};try{d=e.data?e.data.json():{}}catch(x){d={}}
  const titulo=String(d.titulo||"TURIZ").slice(0,120),corpo=String(d.corpo||"").slice(0,200),link=ROTA.test(d.link||"")?d.link:"notifs";
  e.waitUntil(self.registration.showNotification(titulo,{body:corpo,tag:"turiz-"+(d.id||Date.now()),data:{link},lang:"pt-BR"}));
});
self.addEventListener("notificationclick",e=>{
  e.notification.close();
  const link=(e.notification.data&&ROTA.test(e.notification.data.link||""))?e.notification.data.link:"notifs";
  const alvo=new URL(APP+"?n="+encodeURIComponent(link),self.location.origin).href;
  e.waitUntil(self.clients.matchAll({type:"window",includeUncontrolled:true}).then(cs=>{
    for(const c of cs){if(new URL(c.url).origin===self.location.origin&&"focus" in c){c.postMessage({turizRota:link});return c.focus()}}
    return self.clients.openWindow(alvo);
  }));
});

/* ---- catálogo público offline ---- */
const guardavel=r=>r&&r.ok&&r.status===200&&r.type==="basic";
async function guardar(req,resp){
  try{const c=await caches.open(CATALOGO);await c.put(req,resp.clone());return c}catch(x){return null}     /* cota cheia: segue sem guardar */
}
/* rede primeiro; sem rede, a última cópia boa (manifesto, e lista sem ?v=) */
async function redePrimeiro(req){
  try{const r=await fetch(req);if(guardavel(r))await guardar(req,r);return r}
  catch(x){const c=await caches.open(CATALOGO);return(await c.match(req))||Response.error()}
}
/* a lista de lugares chega com ?v=<versão do manifesto>: cada versão é uma URL só e nunca muda, então a cópia é sempre a certa (sem servir dado velho como novo) */
async function versaoImutavel(req,url){
  const c=await caches.open(CATALOGO),achou=await c.match(req);
  if(achou)return achou;
  const r=await fetch(req);
  if(guardavel(r)){
    await guardar(req,r);
    for(const k of await c.keys()){const u=new URL(k.url);if(u.pathname===url.pathname&&u.search!==url.search)await c.delete(k)}   /* só a versão atual (e a que já estava aberta) */
  }
  return r;
}
/* fotos: responde da cópia na hora e atualiza em segundo plano; no máximo MAX_FOTOS cópias (as mais antigas saem primeiro) */
async function revalidar(e,req){
  const c=await caches.open(CATALOGO),achou=await c.match(req);
  const rede=fetch(req).then(async r=>{
    if(guardavel(r)){
      await guardar(req,r);
      const fotos=(await c.keys()).filter(k=>/\/data\/fotos\//.test(new URL(k.url).pathname));
      for(const k of fotos.slice(0,Math.max(0,fotos.length-MAX_FOTOS)))await c.delete(k);
    }
    return r;
  }).catch(()=>null);
  e.waitUntil(rede);
  return achou||(await rede)||Response.error();
}
self.addEventListener("fetch",e=>{
  const r=e.request;
  if(r.method!=="GET"||r.headers.has("range"))return;                       /* só GET inteiro (nada de envio de dados, nada de resposta parcial) */
  const u=new URL(r.url);
  if(u.origin!==self.location.origin)return;                                /* outros sites: o navegador resolve */
  const m=PERMITIDO.exec(u.pathname);
  if(!m)return;                                                             /* tudo que não está na lista fechada passa direto, sem cache */
  const nome=m[1];
  if(nome==="front_manifest.json")e.respondWith(redePrimeiro(r));
  else if(nome.startsWith("lugares_front"))e.respondWith(u.searchParams.has("v")?versaoImutavel(r,u):redePrimeiro(r));
  else e.respondWith(revalidar(e,r));
});
