/* TURIZ — service worker SÓ para notificações no aparelho (Web Push). Não guarda páginas nem dados em cache.
   O conteúdo vem do servidor do TURIZ, cifrado pelo serviço de push do navegador; o link aberto é sempre uma rota interna. */
"use strict";
const ROTA=/^[a-z]{2,20}(:[A-Za-z0-9._-]{1,60})?$/;
/* página do app que registrou este worker (ex.: /turiz); só caminhos internos simples */
const APP=(p=>/^\/(?!\/)[A-Za-z0-9_\-/.]{0,60}$/.test(p||"")&&!(p||"").includes("..")?p:"/")(new URL(self.location.href).searchParams.get("app"));
self.addEventListener("install",()=>self.skipWaiting());
self.addEventListener("activate",e=>e.waitUntil(self.clients.claim()));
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
