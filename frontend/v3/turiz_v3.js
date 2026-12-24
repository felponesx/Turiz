/* ===== TURIZ V3: camada visual =====
   Roda depois do app e do módulo V2 e usa as mesmas peças (P, PM, S, V, E, render, go, ic, esc, heart, plImg, plMedia, TURIZ_V2...).
   Muda só a estrutura das telas Início, Explorar e Lugar, no padrão de apps de guia e reserva (busca em pílula, trilho de categorias,
   carrosséis com foto, listas compactas, página do lugar com ações rápidas). Os dados, as ações (data-act, data-go, data-v2x),
   a busca e as regras de honestidade são as do V2: sem nota, preço, foto ou horário inventados; o que é inferido aparece como "provável". */
(function(){
"use strict";
const T2=window.TURIZ_V2;if(!T2||typeof V==="undefined")return;
const _home=V.home,_explore=V.explore,_place=V.place;

/* ---------- utilidades ---------- */
const nm=p=>esc(v2Limpa(p.name));
const aqui=()=>[V2L.lat!=null?V2L.lat:USER[0],V2L.lon!=null?V2L.lon:USER[1]];
const kmDe=p=>{const[a,b]=aqui();return V2L.lat!=null?hav(a,b,p.lat,p.lon):p.dist};
const kmTxt=p=>{const x=kmDe(p),m=Math.max(50,Math.round(x*20)*50);return m<1000?m+" m":x.toFixed(1).replace(".",",")+" km"};
const docDe=p=>{try{return T2.docDe(p)}catch(e){return null}};
const aberto=p=>{if(!p.hours||p.hours==="Horário não informado"||!T2.ohParse)return null;try{const h=T2.ohParse(p.hours);return h?T2.ohAberto(h):null}catch(e){return null}};
const DIA={Mo:"Seg",Tu:"Ter",We:"Qua",Th:"Qui",Fr:"Sex",Sa:"Sáb",Su:"Dom",PH:"Feriados"};
function horas(h){if(!h||h==="Horário não informado")return[];const s=h.trim();if(s==="24/7")return["Aberto 24 horas"];
  return s.split(";").map(x=>x.trim()).filter(Boolean).map(x=>x.replace(/\b(Mo|Tu|We|Th|Fr|Sa|Su|PH)\b/g,d=>DIA[d])
    .replace(/(Seg|Ter|Qua|Qui|Sex|Sáb|Dom)-(Seg|Ter|Qua|Qui|Sex|Sáb|Dom)/g,"$1 a $2").replace(/\b(off|closed)\b/gi,"fechado")
    .replace(/(\d)\s*-\s*(\d)/g,"$1–$2").replace(/\s*,\s*/g,", "))}
/* cozinha no cartão só quando veio de fonte (cadastro, site, cardápio); a deduzida pelo nome fica só nos Destaques, marcada como provável */
const TIPO_COZ=["pizzaria","hamburgueria","lanchonete","sorveteria","street_food","mercado"];
function cozinhaSlug(p){const d=docDe(p);if(!d)return null;const k=Object.keys(d.esp).find(s=>d.esp[s]!=="inferido");if(k)return["culinarias",k];
  const t=TIPO_COZ.find(s=>d.tipos[s]&&d.tipos[s]!=="inferido");return t?["tipos",t]:["",""]}
function cozinha(p){const c=cozinhaSlug(p);if(!c)return p.cuisine&&p.cuisine!==p.type?p.cuisine:"";return c[0]?T2.rotulo(c[0],c[1]):""}
const meta=p=>[cozinha(p)||p.type||"Lugar",p.hood||p.region].filter(Boolean).map(esc).join(" · ");
const DOT='<span class="v3-dot" aria-hidden="true">·</span>';
function linha2(p){const ab=aberto(p);return[`<span>${kmTxt(p)}</span>`,ab===true?`<span class="v3-ok">Aberto agora</span>`:ab===false?`<span>Fechado agora</span>`:"",p.price?`<span>${"$".repeat(Math.min(4,+p.price||0))}</span>`:""].filter(Boolean).join(DOT)}
const motivo=m=>m&&m.length?`<p class="v3-why">${ic("check")}<span>${esc(m.map(x=>x.replace(/ \(inferido\)/g," (provável)").replace(/ \((observado|declarado|verificado|confirmado)\)/g,"")).join(" · "))}</span></p>`:"";

/* ---------- ícones e miniaturas ---------- */
const ICO_PRATO={pizza:"v3pizza",sushi:"v3sushi",ramen:"v3ramen",yakisoba:"v3ramen",pho:"v3ramen",hamburguer:"v3burger",pastrami:"v3burger",feijoada:"v3pot",moqueca:"v3pot",curry:"v3pot",paella:"v3pot",cuscuz:"v3pot",fondue:"v3pot",
  esfiha:"v3esfiha",falafel:"v3esfiha",churrasco:"v3grill",kebab:"v3grill",frango_coreano:"v3grill",pastel:"v3pastel",empanada:"v3pastel",crepe:"v3pastel",acai:"v3acai",cafe:"coffee",brunch:"v3egg",
  cerveja_artesanal:"v3beer",doces:"cake",coxinha:"v3coxinha",acaraje:"v3coxinha",sorvete:"v3icecream",drinks:"v3cocktail",massa:"v3pasta",risoto:"v3pasta",poke:"v3bowl",bibimbap:"v3bowl",
  hot_dog:"v3hotdog",taco:"v3taco",tapioca:"v3taco",frutos_do_mar:"v3fish",bacalhau:"v3fish",ceviche:"v3fish",dim_sum:"v3dumpling",gyoza:"v3dumpling",pao_de_queijo:"bread",croissant:"bread"};
const ICO_CUL={japonesa:"v3sushi",coreana:"v3bowl",chinesa:"v3dumpling",tailandesa:"v3ramen",vietnamita:"v3ramen",indiana:"v3pot",italiana:"v3pasta",arabe:"v3esfiha",judaica:"v3esfiha",mexicana:"v3taco",
  americana:"v3burger",churrascaria:"v3grill",argentina:"v3grill",frutos_do_mar:"v3fish",portuguesa:"v3fish",peruana:"v3fish",vegetariana:"v2leaf",saudavel:"v2leaf",brasileira:"v3pot",nordestina:"v3pot",mineira:"v3pot"};
const ICO_COZ={Japonesa:"v3sushi",Italiana:"v3pasta",Pizzarias:"v3pizza",Pizzaria:"v3pizza",Hamburguerias:"v3burger",Americana:"v3burger",Lanchonetes:"v3burger","Árabe":"v3esfiha",Churrasco:"v3grill",
  Chinesa:"v3dumpling",Sorveterias:"v3icecream",Brasileira:"v3pot",Nordestina:"v3pot",Mineira:"v3pot","Frutos do mar":"v3fish",Mexicana:"v3taco",Cafeteria:"coffee",Confeitaria:"cake","Vegetariana e vegana":"v2leaf"};
const ICO_TIPO={Restaurante:"fork",Bar:"v3beer",Padaria:"bread",Doceria:"cake",Cafeteria:"coffee",Rooftop:"v2tower","Casa de show":"mic",Balada:"music"};
const ICO_EXP={tematico:"flag",musica_ao_vivo:"music",karaoke:"mic",rooftop:"v2tower",ao_ar_livre:"sun",pet:"heart",vegetariano:"v2leaf",vegano:"v2leaf",sem_gluten:"v2leaf",halal:"check",kosher:"check",
  acessivel:"v2access",reserva:"calendar",wifi:"v3wifi",delivery:"v3bike",para_levar:"v3bag",drive_thru:"route",experiencia_gastronomica:"star"};
const TOM={Restaurante:"a",Bar:"b",Padaria:"c",Doceria:"d",Cafeteria:"e"};
const ICO_TCOZ={pizzaria:"v3pizza",hamburgueria:"v3burger",lanchonete:"v3burger",sorveteria:"v3icecream",street_food:"v3hotdog",mercado:"v3store"};
function icone(p){const d=docDe(p);if(!d)return ICO_COZ[p.cuisine]||ICO_TIPO[p.type]||"fork";
  const k=Object.keys(d.pratos).find(x=>d.pratos[x]!=="inferido"&&ICO_PRATO[x]);if(k)return ICO_PRATO[k];
  const c=cozinhaSlug(p);return(c[0]==="culinarias"?ICO_CUL[c[1]]:c[0]==="tipos"?ICO_TCOZ[c[1]]:"")||ICO_TIPO[p.type]||"fork"}
const tile=p=>`<div class="v3-tile v3-t${TOM[p.type]||"a"}" role="img" aria-label="${esc(p.type||"Lugar")} sem foto">${ic(icone(p))}</div>`;
const media=p=>plImg(p)?plMedia(p):tile(p);
const lg=p=>typeof logoBadge==="function"?logoBadge(p):"";

/* ---------- cartões ---------- */
const card=p=>`<article class="v3-card" data-go="place:${p.id}" tabindex="0" role="link"><div class="v3-ph">${media(p)}${heart(favKey("p",p.id),"v3-heart")}${lg(p)}</div>
<div class="v3-cb"><h4>${nm(p)}</h4>${mNota(p)}<p class="v3-m">${meta(p)}</p><p class="v3-m2">${linha2(p)}</p></div></article>`;
const row=(p,m)=>`<article class="v3-row" data-go="place:${p.id}" tabindex="0" role="link"><div class="v3-th">${media(p)}</div>
<div class="v3-rb"><h4>${nm(p)}</h4>${mNota(p)}<p class="v3-m">${meta(p)}</p><p class="v3-m2">${linha2(p)}</p>${motivo(m)}</div>${heart(favKey("p",p.id),"v3-heart sm")}</article>`;
function evCard(e){const l=evLoc(e)||{},pr=evPrice(e),q=[e.day==="hoje"?"Hoje":e.day==="amanha"?"Amanhã":"",e.time].filter(Boolean).join(" · ");
  return`<article class="v3-card v3-evc" data-go="event:${e.id}" tabindex="0" role="link"><div class="v3-ph v3-evph">${evMedia(e)}${e.d?`<span class="v3-date"><b>${esc(e.d)}</b>${esc(e.m||"")}</span>`:""}${heart(favKey("e",e.id),"v3-heart")}</div>
<div class="v3-cb"><h4>${esc(e.name)}</h4><p class="v3-m">${esc(l.name||"Local a confirmar")}</p><p class="v3-m2">${[q,pr].filter(Boolean).map(esc).join(" · ")}</p></div></article>`}
const quando=e=>{const v=e.ini;return typeof v==="number"?v:(Date.parse(v||"")||0)};
const sec=(t,sub,acao,corpo,cls="")=>`<section class="v3-sec ${cls}"><div class="v3-sh"><div><h2>${t}</h2>${sub?`<p>${sub}</p>`:""}</div>${acao||""}</div>${corpo}</section>`;
const mais=(attr,txt="Ver todos")=>`<button class="v3-more" ${attr}>${txt}${ic("next")}</button>`;
const trilho=(itens,cls="")=>`<div class="hscroll v3-rail ${cls}">${itens}</div>`;

/* ---------- local (mesmo estado V2L do app: GPS, bairro escolhido ou posição simulada) ---------- */
let _loc=null;
function local(){const k=[P.length,V2L.lat,V2L.lon,V2L.bairro].join("|");if(_loc&&_loc.k===k)return _loc;const L=v2Local();_loc={k,bairro:L.bairro,zona:L.zona,real:L.real,manual:L.manual,bairros:L.bairros};return _loc}
function localSheet(){const L=local();
  return`<div class="grab"></div><div class="row between"><h2>Onde você está?</h2><button class="iconbtn" data-act="close" aria-label="Fechar">${ic("close")}</button></div>
<p class="sub" style="margin:6px 0 16px">As distâncias e o que aparece primeiro partem deste ponto. A localização fica só neste aparelho.</p>
<div class="v3-opts"><button class="v3-opt" data-v2loc="gps">${ic("pin")}<span><b>Usar minha localização</b><small>Pede permissão ao navegador</small></span></button>
<label class="v3-opt">${ic("map")}<span><b>Escolher um bairro</b><select class="v3-sel" data-v2sel aria-label="Escolher bairro"><option value="">Selecione…</option>${L.bairros.map(b=>`<option value="${esc(b)}"${b===L.bairro&&L.manual?" selected":""}>${esc(b)}</option>`).join("")}</select></span></label>
${L.manual||L.real?`<button class="v3-opt" data-v2loc="auto">${ic("back")}<span><b>Voltar ao automático</b><small>Praça da Sé (posição simulada)</small></span></button>`:""}</div>`}

/* ---------- Início ---------- */
const CATS=[["Restaurantes","fork","cat:explore:Restaurante"],["Bares","v3beer","cat:explore:Bar"],["Cafés","coffee","cat:explore:Cafeteria"],["Padarias","bread","cat:explore:Padaria"],
  ["Docerias","cake","cat:explore:Doceria"],["Pizzarias","v3pizza","cat:explore:cuisine:Pizzaria"],["Temáticos","flag","cat:explore:tematico"],["Festas","v3party","cat:go:parties"],["Eventos","ticket","cat:go:parties:fds"],["Franquias","v3store","cat:go:franquias"]];
const PRATOS=["pizza","hamburguer","sushi","ramen","acai","pastel","churrasco","doces","cafe","sorvete","esfiha","feijoada","brunch","poke","cerveja_artesanal","drinks"];
const ZONAS=["Centro","Oeste","Sul","Leste","Norte"];
function zonaSVG(z){const c=50,r0=13,r1=40,pt=(a,r)=>[c+r*Math.cos(a*Math.PI/180),c-r*Math.sin(a*Math.PI/180)].map(v=>v.toFixed(1)).join(" ");
  const fat=(a,b)=>`M${pt(a,r1)}A${r1} ${r1} 0 ${b-a>180?1:0} 0 ${pt(b,r1)}L${pt(b,r0)}A${r0} ${r0} 0 ${b-a>180?1:0} 1 ${pt(a,r0)}Z`;
  const Z={Leste:[-15,45],Norte:[45,135],Oeste:[135,200],Sul:[200,345]};
  return`<svg class="v3-zmap" viewBox="0 0 100 100" aria-hidden="true">${Object.entries(Z).map(([k,[a,b]])=>`<path d="${fat(a,b)}" class="${k===z?"on":""}"/>`).join("")}<circle cx="50" cy="50" r="${r0-2}" class="${z==="Centro"?"on":""}"/></svg>`}
function rotCard(r){const n=r.paradas.map(i=>PM["api-"+i]).filter(Boolean),dn=(T2.dist[r.distrito]||{}).nome||"";
  return`<article class="v3-rot" data-go="v2roteiro:${r.distrito}-${r.paradas[0]}" tabindex="0" role="link"><div class="v3-rot-h"><span class="v3-rot-i">${ic("route")}</span><div><b>${esc(dn)}</b><small>${n.length} paradas · ${num(r.metros_em_linha_reta)} m a pé</small></div></div>
<ol>${n.map(p=>`<li>${nm(p)}</li>`).join("")}</ol></article>`}
function badalados(){const d=typeof BAD!=="undefined"&&BAD.dados;if(!d||!Array.isArray(d.cidade)||!d.cidade.length)return"";
  const abas=["Cidade",...Object.keys(d.zonas||{}),"Bairros"].filter(a=>badItens(a).length);if(!abas.length)return"";if(!abas.includes(S.v3bad))S.v3bad=abas[0];
  const it=badItens(S.v3bad).slice(0,8);
  return sec("Os mais badalados","Só entra quem tem prêmio ou citação publicada","",`<div class="v3-tabs" role="tablist" aria-label="Recorte">${abas.map(a=>`<button role="tab" aria-selected="${a===S.v3bad}" data-v3bad="${esc(a)}">${esc(a)}</button>`).join("")}</div>
<ol class="v3-rank">${it.map((x,i)=>{const p=badAcha(x),pv=(x.pv||[])[0],loc=[x.b,x.z].filter(Boolean).map(sanT).join(" · ");
  return`<li class="v3-rk"${p?` data-go="place:${p.id}" tabindex="0" role="link"`:""}><span class="v3-rk-n">${i+1}</span>${p?`<div class="v3-th sm">${media(p)}</div>`:""}<div class="v3-rk-b"><b>${esc(sanT(x.n))}</b>${loc?`<p class="v3-m">${esc(loc)}</p>`:""}${pv?`<p class="v3-rk-c">${esc(sanT(pv))}</p>`:""}</div></li>`}).join("")}</ol>`,"v3-bad")}
function home(){const L=local(),[la,lo]=aqui();
  const com=P.filter(p=>plImg(p)&&v2Ok(p)).map(p=>[p,hav(la,lo,p.lat,p.lon)]).sort((a,b)=>a[1]-b[1]).map(x=>x[0]).slice(0,12);
  const usados=new Set(com.map(p=>p.id)),viz=mNear().filter(p=>v2Ok(p)&&!usados.has(p.id)),bons=viz.filter(p=>{const d=docDe(p);return d&&T2.descoberta(d)});
  const perto=[...bons,...viz.filter(p=>!bons.includes(p))].slice(0,6).sort((a,b)=>kmDe(a)-kmDe(b));
  const evs=E.filter(e=>{if(!e.real)return false;const s=T2.estadoEv?T2.estadoEv(e):"";return s!=="encerrado"&&s!=="cancelado"}).sort((a,b)=>quando(a)-quando(b)).slice(0,10);
  const rec=T2.v?T2.recomendar(10):null;
  const voc=T2.voc,cc=T2.contCidade;
  if(T2.rot===null&&T2.carregarJson)T2.carregarJson("rot","v2/roteiros.json").then(T2.atualizar);
  const rots=Array.isArray(T2.rot)?T2.rot.map(r=>[r,PM["api-"+r.paradas[0]]]).filter(([r,p])=>p&&r.paradas.every(i=>PM["api-"+i])).map(([r,p])=>[r,hav(la,lo,p.lat,p.lon)]).sort((a,b)=>a[1]-b[1]).slice(0,8).map(x=>x[0]):[];
  const origem=L.manual?"Bairro escolhido":L.real?"Sua localização":"Posição simulada";
  const hoje=typeof ctxSecHome==="function"?(()=>{try{return ctxSecHome()}catch(e){return""}})():"";
  return`<header class="v3-hh"><button class="v3-loc" data-v3="local" aria-haspopup="dialog" aria-label="Local: ${esc(L.bairro||"São Paulo")}. Trocar">
<span class="v3-loc-k">${esc(origem)}</span><span class="v3-loc-v">${ic("pin")}<b>${esc(L.bairro||"São Paulo")}<span class="v3-loc-c">, São Paulo</span></b>${ic("v3down")}</span></button>
<button class="v3-ib" data-go="favs" aria-label="Favoritos: ${S.fav.size}">${ic("heart")}${S.fav.size?`<i>${S.fav.size}</i>`:""}</button></header>
<form class="v3-search" id="homeq" role="search">${ic("search")}<input id="hq" placeholder="Restaurantes, pratos, bairros…" aria-label="Buscar lugares, pratos ou bairros" autocomplete="off"><button type="submit" class="v3-sgo" aria-label="Buscar">${ic("next")}</button></form>
<nav class="v3-cats" aria-label="Categorias">${CATS.map(([l,i,a])=>`<button class="v3-cat" data-act="${a}"><span class="v3-cat-i">${ic(i)}</span><span>${l}</span></button>`).join("")}</nav>
${hoje?`<div class="v3-hoje">${hoje}</div>`:""}
${com.length?sec("Em destaque perto de você","Lugares com foto conferida e crédito",mais('data-v3="perto"'),trilho(com.map(card).join(""),"v3-rail-lg")):""}
${voc?sec("O que você quer comer?","","",`<div class="v3-dishes">${PRATOS.filter(s=>voc.facetas.pratos.includes(s)).map(s=>{const l=voc.rotulos.pratos[s]||s;return`<button class="v3-dish" data-v2x="q:${esc(l)}"><span class="v3-dc">${ic(ICO_PRATO[s]||"fork")}</span><span>${esc(l)}</span></button>`}).join("")}</div>`):""}
${rec&&rec.length?sec("Para você","Com base nos seus favoritos e preferências, neste aparelho","",trilho(rec.slice(0,10).map(([,p])=>card(p)).join(""))):""}
${perto.length?sec("Perto de você","",mais('data-v3="perto"'),`<div class="v3-list v3-list-x">${perto.map(p=>row(p)).join("")}</div>`):""}
${evs.length?sec("Próximos eventos","Com data, local e link da bilheteria ou do organizador",mais('data-go="parties"'),trilho(evs.map(evCard).join(""))):""}
${sec("Explorar por região",cc?"Lugares publicados em cada zona da cidade":"Os 96 distritos oficiais, por zona","",`<div class="v3-zones">${ZONAS.map(z=>`<button class="v3-zone" data-go="v2regiao:${z}">${zonaSVG(z)}<span><b>${z==="Centro"?"Centro":"Zona "+z}</b><small>${cc&&cc.zonas&&cc.zonas[z]?num(cc.zonas[z])+" lugares":"Ver distritos"}</small></span></button>`).join("")}</div>`)}
${rots.length?sec("Roteiros a pé","Três ou quatro paradas perto umas das outras","",trilho(rots.map(rotCard).join(""))):""}
${badalados()}
<footer class="v3-foot"><p><b>De onde vêm os dados.</b> Lugares: OpenStreetMap, Receita Federal e IBGE (dados abertos). Distritos: Prefeitura de São Paulo (GeoSampa). Fotos com crédito e licença. Nota, preço e horário só aparecem quando foram publicados por uma fonte.</p></footer>`}

/* ---------- Explorar ---------- */
let _ord=null;
function ordenar(l,q){if(q)return l;const[a,b]=aqui(),k=[l.length,l[0]&&l[0].id,a,b,P.length,S.xlsig].join("|");if(_ord&&_ord.k===k)return _ord.l;
  const o=l.filter(v2Ok).map(p=>[p,V2L.lat!=null?hav(a,b,p.lat,p.lon):p.dist]).sort((x,y)=>x[1]-y[1]).map(x=>x[0]);_ord={k,l:o};return o}
function explore(){const f=S.filt,n=filtCount(),sig=JSON.stringify([f.q,[...f.types],[...f.prices],f.maxDist,f.minRating,[...f.cuisines]]);if(S.xlsig!==sig){S.xlsig=sig;S.xl=30}
  const q=(f.q||"").trim(),l=ordenar(filtered(),q),shown=l.slice(0,S.xl),r=q?T2.res:null,mapa=!!S.v3mapa;
  const chips=[["Restaurante","Restaurantes","qtype"],["Bar","Bares","qtype"],["Padaria","Padarias","qtype"],["Doceria","Docerias","qtype"],["Cafeteria","Cafeterias","qtype"],["tematico","Temáticos","qtem"],...CUISINES.slice(0,6).map(c=>[c,c,"qcui"])];
  const pins=shown.slice(0,15),[la,lo]=aqui(),pr=fitProj([[la,lo],...pins.map(p=>[p.lat,p.lon])]),mp=pins.map(p=>{const[x,y]=pr(p.lat,p.lon);return{...p,x,y}}),me=pr(la,lo);
  let info="";if(r){const cor=r.correcoes&&r.correcoes.length?`<p class="v3-cor">Mostrando resultados para ${r.correcoes.map(c=>`<b>${esc(c.para)}</b>`).join(", ")}. Você digitou ${r.correcoes.map(c=>`“${esc(c.de)}”`).join(", ")}.</p>`:"";
    const ent=r.consulta&&r.consulta.length?`<p class="v3-ent">Buscando ${r.consulta.map(x=>`<span title="${esc(x)}">${esc(String(x).replace(/^[^:]{1,24}:\s*/,""))}</span>`).join("")}</p>`:"";info=cor+ent}
  const fl=T2.faltam?T2.faltam():[],cidade=q&&fl.length&&!T2.todas?(T2.carregando?`<div class="v3-load" role="status"><i></i>Carregando mais distritos: ${num(T2.feitos)} de ${num(T2.total)}</div>`
    :`<button class="v3-city" data-v2x="tudo">${ic("search")}<span><b>Buscar também no resto da cidade</b><small>${num(fl.length)} distritos ainda não carregados, cerca de ${T2.mb(fl)} MB</small></span></button>`):"";
  const evq=(()=>{if(q.length<3)return"";const nl=evNL(q);if(!nl.info.length)return"";const ev=evFilter(E,nl.f).slice(0,8);if(!ev.length)return"";
    return sec("Eventos","",mais(`data-act="pq:${esc(q)}"`),trilho(ev.map(evCard).join("")))})();
  const vazio=`<div class="v3-empty">${ic("search")}<h3>Nada encontrado${q?` para “${esc(q)}”`:" com esses filtros"}</h3><p>Tente um prato (ramen, feijoada), uma cozinha (coreana), um bairro ou uma experiência (música ao vivo).</p>${n?`<button class="v3-btn ghost" data-act="clearfilt">Limpar filtros</button>`:""}</div>`;
  return`<h1 class="sr">Explorar</h1><div class="v3-xh"><form class="v3-search sm" id="exq" role="search">${ic("search")}<input id="xq" value="${esc(f.q)}" placeholder="Buscar prato, cozinha ou bairro" aria-label="Buscar prato, cozinha, bairro ou experiência" autocomplete="off">${q?`<button type="button" class="v3-clr" data-v3="limpar" aria-label="Limpar busca">${ic("close")}</button>`:""}</form>
<button class="v3-fbtn${n?" on":""}" data-act="filters" aria-label="Filtros${n?`: ${n} ativos`:""}">${ic("sliders")}<span>Filtros</span>${n?`<i>${n}</i>`:""}</button></div>
<div class="v3-chips" role="group" aria-label="Filtros rápidos"><button class="v3-chip" aria-pressed="${!f.types.size&&!f.cuisines.size&&!f.tematico}" data-act="qall">Todos</button>${chips.map(([k,t,a])=>`<button class="v3-chip" aria-pressed="${a==="qtype"?f.types.has(k):a==="qtem"?!!f.tematico:f.cuisines.has(k)}" data-act="${a}:${esc(k)}">${esc(t)}</button>`).join("")}</div>
${info}${evq}
<div class="v3-xbar"><p><b>${num(l.length)}</b> ${l.length===1?"lugar":"lugares"}<span>${q?"por relevância":"do mais perto ao mais longe"}</span></p><button class="v3-mapt" data-v3="mapa" aria-pressed="${mapa}">${ic(mapa?"list":"map")}${mapa?"Lista":"Mapa"}</button></div>
<div class="v3-xs${mapa?" mapa":""}"><div class="v3-xmap map">${mapSVG(mp,{me})}<p class="v3-xmap-n">Os ${mp.length} primeiros da lista</p></div>
<div class="v3-xl">${l.length?`<div class="v3-list v3-list-x">${shown.map(p=>row(p,q&&T2.motivo?T2.motivo.get(p.id):null)).join("")}</div>`:vazio}
${l.length>shown.length?`<button class="v3-btn ghost block" data-act="more">Mostrar mais ${num(Math.min(30,l.length-shown.length))}</button>`:""}${cidade}
<p class="v3-note">Mapa: © colaboradores do OpenStreetMap. Distâncias em linha reta a partir de ${V2L.lat!=null?"sua localização":"Praça da Sé (posição simulada)"}.</p></div></div>`}

/* ---------- Lugar ---------- */
function destaques(p){const d=docDe(p);if(!d)return[];const o=[];
  for(const[s,e]of Object.entries(d.esp))o.push([ICO_CUL[s]||"fork","Culinária "+T2.rotulo("culinarias",s).toLowerCase(),e]);
  for(const[s,e]of Object.entries(d.pratos))o.push([ICO_PRATO[s]||"fork",T2.rotulo("pratos",s),e]);
  for(const[s,e]of Object.entries(d.exp))if(s!=="diferente")o.push([ICO_EXP[s]||"star",T2.rotulo("experiencias",s),e]);
  return o.sort((a,b)=>(a[2]==="inferido")-(b[2]==="inferido")).slice(0,8)}
const acao=(tag,attrs,i,t)=>`<${tag} class="v3-act" ${attrs}><span>${ic(i)}</span>${t}</${tag}>`;
function info(i,t,corpo,extra=""){return`<div class="v3-irow"><span class="v3-ii">${ic(i)}</span><div class="v3-ib2"><b>${t}</b>${corpo}</div>${extra}</div>`}
function place(){const p=PM[S.route.id];if(!p)return _place();
  const t=S.tab.place||"sobre",k=favKey("p",p.id),evs=placeEvents(p),vis=visited().has(p.id),foto=plImg(p),ab=aberto(p),fav=isFav(k);
  const botoes=`<div class="v3-hero-a"><button class="v3-cbtn" data-act="back" aria-label="Voltar">${ic("back")}</button><span><button class="v3-cbtn" data-act="share" aria-label="Compartilhar">${ic("share")}</button><button class="v3-cbtn" data-act="fav:${k}" aria-pressed="${fav}" aria-label="Favoritar">${ic("heart")}</button></span></div>`;
  const topo=foto?`<div class="v3-hero">${plMedia(p,true)}${botoes}</div>`:`<div class="v3-banner v3-t${TOM[p.type]||"a"}">${botoes}<div class="v3-banner-i">${ic(icone(p))}</div></div>`;
  const tel=p.tel?p.tel.replace(/[^0-9+]/g,""):"",site=typeof urlSeg==="function"?urlSeg(p.site||""):"";
  const acoes=`<div class="v3-acts">${acao("button",`data-go="directions:${p.id}"`,"route","Rota")}${tel?acao("a",`href="tel:${esc(tel)}"`,"phone","Ligar"):""}${site?acao("a",`href="${esc(site)}" target="_blank" rel="noopener noreferrer"`,"v3globe","Site"):""}
${acao("button",`data-act="fav:${k}" aria-pressed="${fav}"`,"heart",fav?"Salvo":"Salvar")}${acao("button",'data-act="share"',"share","Compartilhar")}</div>`;
  let body="";
  if(t==="sobre"){const ds=destaques(p),hs=horas(p.hours),redes=(REDES[p.id]||[]);
    const dest=ds.length?`<section class="v3-psec"><h2>Destaques</h2><ul class="v3-feat">${ds.map(([i,txt,e])=>`<li>${ic(i)}<span>${esc(txt)}${e==="inferido"?` <em title="Deduzido por regra (ex.: o nome); não confirmado">provável</em>`:""}</span></li>`).join("")}</ul></section>`:"";
    const inf=`<section class="v3-psec"><h2>Informações</h2><div class="v3-info">
${info("clock","Horário",hs.length?`<ul class="v3-hrs">${hs.map(h=>`<li>${esc(h)}</li>`).join("")}</ul>`:`<p>Não informado</p>`,ab===true?`<span class="v3-tag ok">Aberto agora</span>`:ab===false?`<span class="v3-tag">Fechado agora</span>`:"")}
${info("pin","Endereço",`<p>${esc(p.addr?p.addr+(p.region?" · "+p.region:""):p.hood||"Não informado")}</p>`,`<button class="v3-link" data-act="mapa:p:${p.id}">Abrir no mapa</button>`)}
${p.tel?info("phone","Telefone",`<p><a href="tel:${esc(tel)}">${esc(p.tel)}</a></p>`):""}
${site?info("v3globe","Site",`<p><a href="${esc(site)}" target="_blank" rel="noopener noreferrer">${esc(site.replace(/^https?:\/\/(www\.)?/,"").replace(/\/$/,""))}</a></p>`):""}
${redes.map(r0=>{const u=typeof urlSeg==="function"?urlSeg(r0[1]):"";return u?info("share",r0[0]==="instagram"?"Instagram":esc(r0[0]),`<p><a href="${esc(u)}" target="_blank" rel="noopener noreferrer">@${esc(r0[2]||"perfil")}</a>${r0[3]!=="confirmado"?` <em class="v3-prov">provável</em>`:""}</p>`):""}).join("")}</div></section>`;
    const pratos=p.dishes&&p.dishes.length?`<section class="v3-psec"><div class="v3-sh"><h2>Mais pedidos</h2><button class="v3-link" data-act="tab:place:cardapio">Ver cardápio</button></div><div class="list card">${p.dishes.slice(0,2).map((d,i)=>dishRow(p,d,i)).join("")}</div></section>`:"";
    let extra="";try{extra=(window.PNLPUB&&PNLPUB.secao?PNLPUB.secao(p):"")+placePreview(p,evs)+(typeof ctxSecLugar==="function"?ctxSecLugar(p):"")}catch(e){}
    let dados="";try{dados=T2.sobreDados?T2.sobreDados(p):""}catch(e){}
    const fonte=(typeof srcNoteP==="function"&&srcNoteP(p))||(typeof srcNote==="function"?srcNote():"");
    body=dest+inf+pratos+extra+`<details class="v3-about"${S.v3sobre?" open":""}><summary>${ic("shield")}<span><b>Sobre estas informações</b><small>Fonte, data, o que foi confirmado e o que é provável</small></span>${ic("v3down")}</summary><div class="v3-about-b">${dados}${fonte?`<p class="note">${esc(fonte)}</p>`:""}</div></details>`}
  else if(t==="cardapio")body=(window.PNLPUB&&PNLPUB.cardapio?PNLPUB.cardapio(p):"")+cardReal(p)+(p.dishes.length?`<div class="list card">${p.dishes.map((d,i)=>dishRow(p,d,i)).join("")}</div>`:(CARD[p.id]?"":`<div class="v3-empty">${ic("fork")}<h3>Cardápio ainda não disponível</h3><p>Quando o lugar publicar o cardápio, ele aparece aqui.</p></div>`));
  else if(t==="aval")body=avalHTML(p);
  else body=evs.length?`<div class="grid">${evs.map(e=>`<div>${eventCard(e)}</div>`).join("")}</div>`:`<div class="v3-empty">${ic("ticket")}<h3>Sem eventos marcados</h3><p>Quando este lugar anunciar algo, aparece aqui.</p></div>`;
  return`<div class="v3-place">${topo}<div class="v3-pbody${foto?"":" sem-foto"}"><div class="v3-ptitle"><h1>${nm(p)}</h1>${mNota(p)}<p class="v3-m">${meta(p)}</p>
<p class="v3-m2">${ic("pin")}<span>${kmTxt(p)} de ${V2L.lat!=null?"você":"Praça da Sé"}</span>${ab===true?DOT+`<span class="v3-ok">Aberto agora</span>`:ab===false?DOT+"<span>Fechado agora</span>":""}</p>
${vis?`<p class="v3-tag ok">${ic("check")} Você já registrou uma experiência aqui</p>`:""}</div>${acoes}
${segs("place",[["sobre","Visão geral"],["cardapio","Cardápio"],["aval","Avaliações"],["eventos","Eventos"]])}<div class="v3-tabbody">${body}</div></div>
<div class="v3-cta"><button class="v3-btn ghost" data-go="directions:${p.id}" aria-label="Como chegar">${ic("route")}Rota</button><button class="v3-btn" data-act="register:${p.id}">${ic("qr")}Registrar experiência</button></div></div>`}

/* ---------- troca das telas (com volta para a versão V2 se algo falhar) ---------- */
const seguro=(f,antes)=>()=>{try{return f()}catch(e){if(window.console)console.error("TURIZ V3:",e);return antes()}};
V.home=seguro(home,_home);V.explore=seguro(explore,_explore);V.place=seguro(place,_place);
document.documentElement.classList.add("v3");

/* ---------- ações da V3 (atributo próprio; as do app continuam com data-act/data-go) ---------- */
document.addEventListener("click",ev=>{const t=ev.target.closest&&ev.target.closest("[data-v3],[data-v3bad]");if(!t)return;
  if(t.hasAttribute("data-v3bad")){S.v3bad=t.getAttribute("data-v3bad");render();return}
  const a=t.getAttribute("data-v3");ev.preventDefault();
  if(a==="local"){sheet(localSheet());return}
  if(a==="mapa"){S.v3mapa=!S.v3mapa;render();return}
  if(a==="limpar"){S.filt.q="";render();const x=document.getElementById("xq");if(x)x.focus();return}
  if(a==="perto"){S.filt.q="";S.filt.types=new Set();S.filt.cuisines=new Set();S.filt.tematico=false;go("explore");return}});
/* escolher local dentro da folha: a ação do app muda o local; aqui só fecha a folha */
document.addEventListener("change",ev=>{if(ev.target.closest&&ev.target.closest("#sheet [data-v2sel]"))setTimeout(()=>{try{closeSheet()}catch(e){}},0)});
document.addEventListener("click",ev=>{const t=ev.target.closest&&ev.target.closest("#sheet [data-v2loc]");if(t)setTimeout(()=>{try{closeSheet()}catch(e){}},0)});
/* "Sobre estas informações" continua aberto quando a tela é redesenhada (os detalhes chegam depois) */
document.addEventListener("toggle",ev=>{const d=ev.target;if(d&&d.classList&&d.classList.contains("v3-about"))S.v3sobre=d.open},true);
/* espaço também abre cartões (o Enter o app já trata em [data-go][role=link]) */
document.addEventListener("keydown",ev=>{if(ev.key!==" ")return;const t=ev.target;if(!t.classList||!(t.classList.contains("v3-card")||t.classList.contains("v3-row")||t.classList.contains("v3-rot")||t.classList.contains("v3-rk")))return;ev.preventDefault();t.click()});
/* logo claro (branco sobre transparente) some no selo branco: mede a cor do logo quando carrega e escurece o fundo */
const CLARO=new Map();
function medirLogo(img){const src=img.getAttribute("src")||"";if(!src.startsWith("data:image/"))return;const b=img.closest(".lg-badge");if(!b)return;
  if(!CLARO.has(src)){let claro=false;try{const c=document.createElement("canvas"),w=c.width=Math.min(64,img.naturalWidth||64),h=c.height=Math.min(64,img.naturalHeight||64),x=c.getContext("2d");
    x.drawImage(img,0,0,w,h);const d=x.getImageData(0,0,w,h).data;let n=0,l=0;for(let i=0;i<d.length;i+=4)if(d[i+3]>40){n++;l+=.3*d[i]+.59*d[i+1]+.11*d[i+2]}claro=n>0&&l/n>222}catch(e){}CLARO.set(src,claro)}
  b.classList.toggle("claro",CLARO.get(src))}
document.addEventListener("load",ev=>{const t=ev.target;if(t&&t.tagName==="IMG"&&t.closest&&t.closest(".lg-badge"))medirLogo(t)},true);
new MutationObserver(()=>{document.querySelectorAll(".lg-badge img").forEach(i=>{if(i.complete&&i.naturalWidth)medirLogo(i)})}).observe(document.getElementById("root")||document.body,{childList:true,subtree:true});
window.TURIZ_V3={versao:"3.0",horas,aberto,icone};
})();
