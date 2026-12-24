/* ===== TURIZ V2: inteligência do catálogo no app =====
   Roda depois do script principal e usa as mesmas peças dele (P, PM, S, V, render, go, ic, esc, mCard, hav, USER, MAIS...).
   Busca por intenção (mesma regra de inteligencia/busca.py), dados explicados na página do lugar, regiões, roteiros, descobertas e
   sugestões com motivo. Nada aqui inventa dado: tudo vem de mais/*.json e v2/*.json, gerados por coletar_inteligencia.py e
   frontend/build_v2.py. Sem esses arquivos, o app segue como antes. */
(function(){
"use strict";
const T2=window.TURIZ_V2={voc:null,det:{},detPend:{},rot:null,terr:null,todas:false,carregando:false,feitos:0,total:0,erro:null,docs:new Map(),cache:null};
const EST=["confirmado","verificado","observado","declarado","inferido","desatualizado","em_conflito","aguardando_revisao"];
const EST_TXT={confirmado:"Confirmado",verificado:"Verificado",observado:"Observado",declarado:"Declarado",inferido:"Inferido",desatualizado:"Desatualizado",
  em_conflito:"Em conflito",aguardando_revisao:"Aguardando revisão",nao_informado:"Não informado"};
const EST_AJUDA={confirmado:"confirmado pelo estabelecimento ou por revisão humana",verificado:"conferido no site oficial do lugar",observado:"publicado por fonte aberta",
  declarado:"registro oficial da empresa",inferido:"deduzido por regra (ex.: o nome); não confirmado",desatualizado:"informação antiga",em_conflito:"fontes discordam",
  aguardando_revisao:"ainda não revisado",nao_informado:"nenhuma fonte informou"};
const FONTE_TXT={osm:"OpenStreetMap (© colaboradores, ODbL)",receita:"Receita Federal (dados abertos)",ibge:"IBGE — Censo 2022",sites:"Site oficial",wikidata:"Wikidata"};
const CAMPO_TXT={nome:"Nome",endereco:"Endereço",bairro:"Bairro",cep:"CEP",telefone:"Telefone",site:"Site",horario:"Horário",culinaria:"Cozinha",coordenadas:"Localização no mapa"};
const PARTES=["fontes","nome","geo","endereco","visual","atualidade","duplicidade"],PARTES_TXT={fontes:"Fontes independentes",nome:"Nome comercial",geo:"Localização",endereco:"Endereço",visual:"Foto rastreável",atualidade:"Atualização",duplicidade:"Possível duplicado"};
const PARTES_MAX={fontes:40,nome:10,geo:20,endereco:15,visual:10,atualidade:5};
const FAIXAS=["alta","confiavel","necessita_revisao","baixa_confianca","nao_confirmado","aguardando_revisao"],FAIXA_TXT={alta:"Alta confiabilidade",confiavel:"Confiável",necessita_revisao:"Necessita revisão",baixa_confianca:"Baixa confiança",nao_confirmado:"Não confirmado",aguardando_revisao:"Ainda não revisado"};
const TERR_TXT={confirmed:"dentro do distrito (polígono oficial)",probable:"provável (perto do centro do distrito)",approximate:"aproximado (coordenada pelo CEP)",boundary_conflict:"perto da divisa entre distritos",unknown:"sem distrito"};
const PESO={nome_frase:60,nome_todas:40,nome_token:10,nome_fuzzy:6,
  prato:{confirmado:44,verificado:42,observado:40,declarado:34,inferido:28,desatualizado:20},prato_relacionado:8,
  culinaria:{confirmado:32,verificado:31,observado:30,declarado:25,inferido:18,desatualizado:12},
  experiencia:{confirmado:27,verificado:26,observado:25,declarado:20,inferido:14,desatualizado:8},tipo:10,tipo_inferido:6,foto:4};
const RAIO_PERTO_KM=3,CONF_MIN=50;
const F_FOTO=1,F_REDE=2,F_APROX=4,F_BORDA=64;

/* ---------- texto ---------- */
const norm=s=>String(s==null?"":s).normalize("NFKD").replace(/[\u0300-\u036f]/g,"").replace(/[^\x00-\x7f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g," ").replace(/\s+/g," ").trim();
T2.norm=norm;
function distancia(a,b,lim=2){if(a===b)return 0;if(Math.abs(a.length-b.length)>lim)return lim+1;
  let ant2=null,ant=Array.from({length:b.length+1},(_,i)=>i);
  for(let i=1;i<=a.length;i++){const cur=[i];let menor=i;
    for(let j=1;j<=b.length;j++){const c=a[i-1]===b[j-1]?0:1;cur[j]=Math.min(ant[j]+1,cur[j-1]+1,ant[j-1]+c);
      if(ant2&&i>1&&j>1&&a[i-1]===b[j-2]&&a[i-2]===b[j-1])cur[j]=Math.min(cur[j],ant2[j-2]+1);menor=Math.min(menor,cur[j])}
    if(menor>lim)return lim+1;ant2=ant;ant=cur}
  return ant[b.length]}
const tolerancia=p=>p.length<5?0:p.length<9?1:2;
T2.distancia=distancia;

/* ---------- vocabulário (mesma ordem de inteligencia/vocab.py) ---------- */
function montarVocab(voc){
  const frases=new Map(),add=(t,f,s)=>{const n=norm(t);if(!n)return;const l=frases.get(n)||[];if(!l.some(x=>x[0]===f&&x[1]===s))l.push([f,s]);frases.set(n,l)};
  for(const f of ["tipos","culinarias","pratos","experiencias"])for(const s of voc.facetas[f]){add(voc.rotulos[f][s],f,s);for(const t of voc.termos[f][s]||[])add(t,f,s)}
  for(const z in voc.zonas)for(const t of voc.zonas[z])add(t,"zonas",z);
  for(const i in voc.intencoes)for(const t of voc.intencoes[i])add(t,"intencoes",i);
  const dist={};for(const d of voc.distritos){add(d.nome,"distritos",d.codigo);dist[d.codigo]=d}
  let max=1;for(const k of frases.keys())max=Math.max(max,k.split(" ").length);
  return{frases,dist,max,unicas:[...frases.keys()].filter(k=>!k.includes(" ")),parada:new Set((voc.parada||[]).map(norm)),voc}}
function rotulo(v,f,s){if(f==="distritos")return(v.dist[s]||{}).nome||s;if(f==="zonas")return s==="Centro"?"Centro":"Zona "+s;return(v.voc.rotulos[f]||{})[s]||s}
function casar(v,texto,fuzzy=true){
  const w=norm(texto).split(" ").filter(Boolean),achados=[],sobras=[],correcoes=[];let i=0;
  while(i<w.length){let pegou=false;
    for(let n=Math.min(v.max,w.length-i);n>0;n--){const fr=w.slice(i,i+n).join(" ");if(v.frases.has(fr)){for(const[f,s]of v.frases.get(fr))achados.push({faceta:f,slug:s,termo:fr});i+=n;pegou=true;break}}
    if(pegou)continue;const p=w[i];
    if(v.parada.has(p)){i++;continue}
    const tol=tolerancia(p);
    if(fuzzy&&tol){let best=null;
      for(const c of v.unicas){if(Math.abs(c.length-p.length)>tol)continue;const d=distancia(p,c,tol);if(d<=tol&&(!best||d<best[0]||(d===best[0]&&c<best[1])))best=[d,c]}
      if(best){for(const[f,s]of v.frases.get(best[1]))achados.push({faceta:f,slug:s,termo:best[1],corrigido_de:p});correcoes.push({de:p,para:best[1]});i++;continue}}
    sobras.push(p);i++}
  return{achados,sobras,correcoes}}

/* ---------- consulta ---------- */
function interpretar(texto,v,bairros){
  const c={texto,frase:norm(texto),tipos:[],culinarias:[],pratos:[],experiencias:[],zonas:[],distritos:[],bairros:[],intencoes:[],livres:[],correcoes:[]};
  const r=casar(v,texto);c.correcoes=r.correcoes;
  for(const a of r.achados){const l=c[a.faceta];if(!l.includes(a.slug))l.push(a.slug)}
  const TP=v.voc.tipo_prato||{};for(const t of c.tipos)if(TP[t]&&!c.pratos.includes(TP[t]))c.pratos.push(TP[t]);
  if(c.experiencias.includes("vegetariano")&&c.culinarias.includes("vegetariana"))c.culinarias.splice(c.culinarias.indexOf("vegetariana"),1);
  if(c.experiencias.includes("vegano")&&c.culinarias.includes("vegetariana"))c.culinarias.splice(c.culinarias.indexOf("vegetariana"),1);
  let sobras=r.sobras;
  if(bairros&&bairros.size&&sobras.length){const resto=[];let i=0;
    while(i<sobras.length){let ok=false;for(let n=Math.min(4,sobras.length-i);n>0;n--){const fr=sobras.slice(i,i+n).join(" ");if(bairros.has(fr)&&(n>1||fr.length>=5)){c.bairros.push(fr);i+=n;ok=true;break}}
      if(!ok){resto.push(sobras[i]);i++}}sobras=resto}
  c.livres=sobras;return c}
const vazia=c=>!["tipos","culinarias","pratos","experiencias","zonas","distritos","bairros","intencoes","livres"].some(k=>c[k].length);
function resumo(c,v){const o=[];
  for(const[f,n]of[["tipos","tipo"],["culinarias","culinária"],["pratos","prato"],["experiencias","experiência"],["zonas","região"],["distritos","distrito"]])for(const s of c[f])o.push(`${n}: ${rotulo(v,f,s)}`);
  for(const b of c.bairros)o.push("bairro: "+b);for(const i of c.intencoes)o.push("intenção: "+i.replace(/_/g," "));if(c.livres.length)o.push("nome/endereço: "+c.livres.join(" "));return o}
const contem=(nome,fr)=>{if(!fr)return false;const a=` ${nome} `,u=fr.split(" ").pop();return a.includes(` ${fr} `)||(u.length>=3&&a.includes(` ${fr}`))};
function nomePontos(d,livres,toda){
  if(toda&&toda.length>=4&&contem(d.nome,toda))return[PESO.nome_frase+30+(d.nome.startsWith(toda)?10:0),"nome"];
  if(!livres.length)return[0,null];const fr=livres.join(" ");
  if(contem(d.nome,fr))return[PESO.nome_frase+(d.nome.startsWith(fr)?10:0),"nome"];
  let achou=0,fz=0;for(const t of livres){if(d.tokens.some(k=>k===t||(t.length>=3&&k.startsWith(t))))achou++;else if(tolerancia(t)&&d.tokens.some(k=>distancia(t,k,tolerancia(t))<=tolerancia(t)))fz++}
  if(achou===livres.length)return[PESO.nome_todas,"nome"];
  if(achou+fz===livres.length)return[PESO.nome_token*achou+PESO.nome_fuzzy*fz+10,"nome (aproximado)"];
  if(achou||fz)return[PESO.nome_token*achou+PESO.nome_fuzzy*fz,null];return[0,null]}
const noEnd=(d,l)=>{const f=l.join(" ");return!!f&&(d.end.includes(f)||d.bairro.includes(f))};
function km(a,b,c,d){const r=Math.PI/180,h=Math.sin((c-a)*r/2)**2+Math.cos(a*r)*Math.cos(c*r)*Math.sin((d-b)*r/2)**2;return 12742*Math.asin(Math.sqrt(h))}
const kmTxt=x=>x.toFixed(1).replace(".",",");

/* horário do OSM: mesmo subconjunto de app/sources/horarios.py (o que não entende fica de fora, sem adivinhar) */
const DIAS=["Mo","Tu","We","Th","Fr","Sa","Su"];
function ohParse(oh){oh=(oh||"").trim();if(!oh)return null;if(oh==="24/7")return{dias:DIAS.map(()=>[[0,1440]])};
  const dias={};let feriado=false;
  for(let regra of oh.split(/;|(?<=\d),\s*(?=(?:Mo|Tu|We|Th|Fr|Sa|Su|PH)\b)/)){regra=regra.trim();if(!regra)continue;
    const toks=regra.split(/\s+/),i=toks.findIndex(t=>/^\d/.test(t)||/^(off|closed)$/i.test(t));if(i<0)return null;
    let idx=[0,1,2,3,4,5,6];
    if(i>0){idx=[];for(const parte of toks.slice(0,i).join(" ").replace(/\s*([,-])\s*/g,"$1").split(",")){if(parte==="PH"){feriado=true;continue}
      const m=parte.match(/^(Mo|Tu|We|Th|Fr|Sa|Su)(?:-(Mo|Tu|We|Th|Fr|Sa|Su))?$/);if(!m)return null;let a=DIAS.indexOf(m[1]);const b=m[2]?DIAS.indexOf(m[2]):a;
      for(;;){idx.push(a);if(a===b)break;a=(a+1)%7}}}
    const ft=toks.slice(i).join(" ").trim();let fx=[];
    if(!/^(off|closed)$/i.test(ft))for(const p of ft.split(",")){const m=p.trim().match(/^([01]?\d|2[0-4]):([0-5]\d)\s*-\s*([01]?\d|2[0-4]):([0-5]\d)$/);if(!m)return null;fx.push([+m[1]*60+ +m[2],+m[3]*60+ +m[4]])}
    for(const d of idx)dias[d]=fx}
  if(!Object.keys(dias).length&&!feriado)return null;return{dias:DIAS.map((_,d)=>dias[d]||[])}}
function ohAberto(h,agora){if(!h)return null;const sp=new Date((agora||new Date()).toLocaleString("en-US",{timeZone:"America/Sao_Paulo"}));
  const hoje=(sp.getDay()+6)%7,ontem=(hoje+6)%7,m=sp.getHours()*60+sp.getMinutes();
  for(const[a,b]of h.dias[hoje])if((a<=m&&m<b)||(b<=a&&m>=a))return true;
  for(const[a,b]of h.dias[ontem])if(b<=a&&m<b)return true;return false}
T2.ohParse=ohParse;T2.ohAberto=ohAberto;

function avaliar(d,c,v,perto,agora){
  const mot=[];let pts=0;const VV=v.voc,TP=VV.tipo_prato||{};
  if(c.zonas.length||c.distritos.length||c.bairros.length){
    if(!((d.zona&&c.zonas.includes(d.zona))||(d.distrito&&c.distritos.includes(d.distrito))||(d.bairro&&c.bairros.some(b=>b===d.bairro||d.bairro.includes(b)))))return null;
    if(d.distrito&&c.distritos.includes(d.distrito))mot.push("no distrito "+rotulo(v,"distritos",d.distrito));
    else if(c.zonas.includes(d.zona))mot.push("na "+rotulo(v,"zonas",d.zona));else mot.push("no bairro informado no cadastro")}
  if(c.tipos.length){const hit=c.tipos.filter(t=>t in d.tipos||(TP[t]&&TP[t] in d.pratos));if(!hit.length)return null;
    const t=hit[0],e=d.tipos[t]||"observado",sg=(VV.singular||{})[t]||t;pts+=e!=="inferido"?PESO.tipo:PESO.tipo_inferido;mot.push(e!=="inferido"?sg:sg+" (pelo nome)")}
  const pedido=c.culinarias.length?c.culinarias:c.pratos.filter(p=>!c.tipos.some(t=>TP[t]===p));
  if(pedido.length){let melhor=0,m=null;
    for(const s of c.culinarias)if(s in d.esp){const e=d.esp[s],w=PESO.culinaria[e]||10;if(w>melhor){melhor=w;m=`culinária ${rotulo(v,"culinarias",s).toLowerCase()} (${e})`}}
    for(const s of c.pratos){if(s in d.pratos){const e=d.pratos[s],w=PESO.prato[e]||10;if(w>melhor){melhor=w;m=`${rotulo(v,"pratos",s).toLowerCase()} (${e})`}}
      else for(const cul of (VV.pratos_culinarias[s]||[]))if(cul in d.esp&&PESO.prato_relacionado>melhor){melhor=PESO.prato_relacionado;m=`culinária ${rotulo(v,"culinarias",cul).toLowerCase()} — não confirmado que sirva ${rotulo(v,"pratos",s).toLowerCase()}`}}
    if(!melhor)return null;pts+=melhor;mot.push(m)}
  const SU=VV.experiencias_suaves||["diferente"],EC=VV.exp_pela_culinaria||{};
  for(const s of c.experiencias){
    if(SU.includes(s)){if(s in d.exp){pts+=PESO.experiencia[d.exp[s]]||8;mot.push(`${rotulo(v,"experiencias",s).toLowerCase()} (${d.exp[s]})`)}continue}
    if(!(s in d.exp)&&EC[s]&&EC[s] in d.esp){const e=d.esp[EC[s]];pts+=PESO.experiencia[e]||8;mot.push(`culinária vegetariana (${e})`);continue}
    if(!(s in d.exp))return null;const e=d.exp[s];pts+=PESO.experiencia[e]||8;mot.push(`${rotulo(v,"experiencias",s).toLowerCase()} (${e})`)}
  const I=c.intencoes;
  if(I.includes("com_foto")&&!d.foto)return null;
  if(I.includes("novidade")){const ano=(agora||new Date()).getFullYear();if(!(/^\d+$/.test(d.inicio)&&+d.inicio>=ano-1))return null;mot.push(`empresa registrada em ${d.inicio} (Receita)`)}
  if(I.includes("pouco_conhecido")){if(d.rede)return null;pts+=4;mot.push("fora das grandes redes")}
  if(I.includes("aberto_agora")){if(ohAberto(d.horario?ohParse(d.horario):null,agora)!==true)return null;mot.push("aberto agora (pelo horário publicado)")}
  if(I.includes("interessante")||c.experiencias.includes("diferente")||I.includes("pouco_conhecido"))pts+=Math.min(d.riqueza,12)*2-(d.rede?15:0);
  const[np,onde]=nomePontos(d,c.livres,c.livres.length?c.frase:"");
  if(c.livres.length){const tf=["tipos","culinarias","pratos","experiencias","zonas","distritos","bairros"].some(k=>c[k].length);
    if(np===0&&!noEnd(d,c.livres)&&!tf)return null;
    if(onde)mot.unshift(onde.includes("aproximado")?"nome parecido":"nome");else if(noEnd(d,c.livres)){pts+=12;mot.push("endereço")}
    pts+=np}
  if(perto&&d.lat!=null){const x=km(perto[0],perto[1],d.lat,d.lon);if(I.includes("perto")&&x>RAIO_PERTO_KM)return null;
    pts-=Math.min(x,15)*(I.includes("perto")?4:1);if(I.includes("perto"))mot.push(`a ${kmTxt(x)} km`)}
  else if(I.includes("perto"))mot.push("sem sua localização: ordem por relevância");
  pts+=d.conf/20+(d.foto?PESO.foto:0);return[pts,mot]}
function buscar(texto,docs,v,perto,limite,agora,bairros){
  const c=interpretar(texto,v,bairros);if(vazia(c))return{consulta:resumo(c,v),correcoes:c.correcoes,total:0,itens:[],c};
  const res=[];for(const d of docs){const r=avaliar(d,c,v,perto,agora);if(r)res.push([r[0],d.conf,d.id,r[1]])}
  res.sort((a,b)=>b[0]-a[0]||b[1]-a[1]||(a[2]<b[2]?-1:a[2]>b[2]?1:0));
  return{consulta:resumo(c,v),correcoes:c.correcoes,total:res.length,itens:res.slice(0,limite||res.length).map(([p,,i,m])=>({id:i,pontos:Math.round(p*10)/10,motivos:m})),c}}
T2.interpretar=interpretar;T2.buscar=buscar;T2.montarVocab=montarVocab;

/* ---------- dados do lugar (colunas extras das linhas de mais/*.json) ---------- */
function decod(lst,f){const o={},F=T2.voc.facetas[f];for(const c of lst||[])o[F[c>>3]]=EST[c&7];return o}
function v2De(r){if(!Array.isArray(r)||r.length<23)return null;return{d:String(r[15]),fl:r[16]|0,cf:r[17]|0,ti:r[18],es:r[19],pr:r[20],ex:r[21],ini:r[22]?String(r[22]):""}}
function docDe(p){let d=T2.docs.get(p.id);if(d)return d;const x=p.v2;if(!x||!T2.voc)return null;
  const n=norm(p.name);d={id:p.id,nome:n,tokens:n.split(" ").filter(Boolean),end:norm(p.addr),bairro:norm(p.region),tipos:decod(x.ti,"tipos"),esp:decod(x.es,"culinarias"),
    pratos:decod(x.pr,"pratos"),exp:decod(x.ex,"experiencias"),distrito:x.d,zona:(T2.dist[x.d]||{}).zona||null,lat:p.lat,lon:p.lon,foto:!!(x.fl&F_FOTO)||!!plImg(p),rede:!!(x.fl&F_REDE),
    conf:x.cf,inicio:x.ini,horario:p.hours&&p.hours!=="Horário não informado"?p.hours:"",riqueza:0};
  d.riqueza=Object.keys(d.esp).length+Object.keys(d.pratos).length+2*Object.keys(d.exp).length+(d.foto?3:0);T2.docs.set(p.id,d);return d}
T2.docDe=docDe;
const descoberta=d=>!d.rede&&d.conf>=CONF_MIN&&(Object.keys(d.esp).length||Object.keys(d.pratos).length||Object.keys(d.exp).length||d.foto);
T2.descoberta=descoberta;

/* lugarMais/anexarMais do app: guarda as colunas do V2 no objeto do lugar */
const _lugarMais=lugarMais;
lugarMais=function(r){const p=_lugarMais(r);p.v2=v2De(r);if(p.v2){p.hood=(T2.dist[p.v2.d]||{}).nome||p.hood;p.region=p.region||""}return p};
function anexarEmbutidos(){try{const rows=JSON.parse(document.getElementById("api-lugares").textContent);
  for(const r of rows){const p=PM["api-"+r[0]];if(p&&!p.v2){p.v2=v2De(r);if(p.v2)p.hood=(T2.dist[p.v2.d]||{}).nome||p.hood}}}catch(e){}}

/* ---------- carregamento progressivo (mesmo mecanismo MAIS do app, agora por distrito) ---------- */
const PERTO_KM=6,MIN_TILES=6;
async function json(u){const r=await fetch(u);if(!r.ok)throw new Error(u+": "+r.status);return r.json()}
async function baixar(lista){for(const a of lista){if(a._ok)continue;a._ok=true;try{anexarMais(await json(MAIS.base+a.f));MAIS.feitos++;T2.feitos++}catch(e){T2.erro=String(e.message||e)}
  if(T2.feitos%4===0)atualizar();await new Promise(r=>setTimeout(r,0))}}
function atualizar(){T2.cache=null;try{const a=document.activeElement,dig=a&&(a.tagName==="INPUT"||a.tagName==="TEXTAREA"||a.tagName==="SELECT");if(!dig&&S&&S.route&&["home","explore","v2regiao","v2roteiro","foryou"].includes(S.route.n))render()}catch(x){}}
T2.lista=[];
carregarMais=async function(){
  try{if(!T2.voc)await iniciarVocab();
    const m=await json(MAIS.base+"manifest.json");
    T2.lista=(m.arquivos||[]).filter(a=>/^[A-Za-z0-9_.-]+\.json$/.test(a.f||"")).map(a=>({...a,_km:hav(USER[0],USER[1],a.lat,a.lon)})).sort((a,b)=>a._km-b._km);
    MAIS.arquivos=T2.total=T2.lista.length;T2.totalLugares=m.total||0;T2.contCidade=m.contagens||null;
    const perto=T2.lista.filter((a,i)=>a._km<=PERTO_KM||i<MIN_TILES);
    await baixar(perto);
  }catch(e){MAIS.erro=T2.erro=String(e&&e.message||e)}
  MAIS.fim=true;atualizar()};
T2.carregarTudo=async function(){if(T2.todas||T2.carregando)return;T2.carregando=true;atualizar();await baixar(T2.lista);T2.carregando=false;T2.todas=true;atualizar()};
/* só os distritos que a busca pede (ex.: "pizzaria na mooca" baixa só a Mooca) */
T2.carregarTiles=async function(lista){const f=lista.filter(a=>!a._ok);if(!f.length||T2.carregando)return;T2.carregando=true;T2.parcial=f.length;atualizar();await baixar(f);T2.carregando=false;T2.parcial=0;
  if(T2.lista.every(a=>a._ok))T2.todas=true;atualizar()};
const faltam=()=>T2.lista.filter(a=>!a._ok),mb=l=>Math.max(1,Math.round(l.reduce((n,a)=>n+(a.b||0),0)/1048576));
async function iniciarVocab(){if(T2.voc)return;try{T2.voc=await json("v2/vocab.json");T2.v=montarVocab(T2.voc);T2.dist=T2.v.dist;anexarEmbutidos();T2.cache=null}catch(e){T2.erro="vocabulário V2: "+(e.message||e)}}
T2.iniciar=iniciarVocab;
iniciarVocab().then(()=>{atualizar()});
const carregarJson=(k,u)=>T2[k]!==null&&T2[k]!==undefined?Promise.resolve(T2[k]):json(u).then(d=>(T2[k]=d)).catch(()=>(T2[k]=false));

/* ---------- busca por intenção no Explorar ---------- */
const _filtered=filtered;
filtered=function(){const q=(S.filt.q||"").trim();
  if(!q||!T2.v){T2.res=null;return _filtered()}
  const sig=[q,P.length,[...S.filt.types].join(),[...S.filt.cuisines].join(),S.filt.maxDist,S.filt.tematico].join("|");
  if(T2.cache&&T2.cache.sig===sig)return T2.cache.lista;
  const salvo=S.filt.q;S.filt.q="";let base;try{base=_filtered()}finally{S.filt.q=salvo}
  if(!T2.bairros||T2.bairrosN!==P.length){T2.bairros=new Set();for(const p of P){const b=norm(p.region);if(b)T2.bairros.add(b)}T2.bairrosN=P.length}
  const c0=interpretar(q,T2.v,T2.bairros),need=faltam().filter(a=>c0.distritos.includes(String(a.d))||c0.zonas.includes(a.z));
  if(need.length&&!T2.carregando)setTimeout(()=>T2.carregarTiles(need),0);
  const docs=[];for(const p of base){const d=docDe(p);if(d)docs.push(d)}
  const r=buscar(q,docs,T2.v,USER,null,null,T2.bairros);T2.res=r;T2.motivo=new Map(r.itens.map(i=>[i.id,i.motivos]));
  const lista=r.itens.map(i=>PM[i.id]).filter(Boolean);T2.cache={sig,lista};return lista};

const why=m=>m&&m.length?`<p class="v2-why">${ic("check")}<span>${esc(m.join(" · "))}</span></p>`:"";
function comMotivos(html){if(!T2.motivo)return html;
  return html.replace(/(<article class="m-tcard" data-go="place:(api-\d+)"[\s\S]*?<\/h4>)/g,(t,a,id)=>a+why(T2.motivo.get(id)))}
function blocoBusca(){const r=T2.res;if(!r)return"";
  const ent=r.consulta.length?`<div class="v2-entendi" role="status"><span class="note">Entendi:</span>${r.consulta.map(x=>`<span class="v2-tok">${esc(x)}</span>`).join("")}</div>`:"";
  const cor=r.correcoes.length?`<p class="note v2-cor">Mostrando resultados para ${r.correcoes.map(c=>`<b>${esc(c.para)}</b>`).join(", ")} (você digitou ${r.correcoes.map(c=>esc(c.de)).join(", ")})</p>`:"";
  const fl=faltam(),st=T2.todas||!fl.length?"":`<p class="note v2-cor">${T2.carregando?`Carregando distritos: ${T2.feitos} de ${T2.total}…`:`Resultados nos ${T2.total-fl.length} distritos já carregados (perto de você e os da busca). <button class="link" data-v2x="tudo">Buscar na cidade toda (cerca de ${mb(fl)} MB)</button>`}</p>`;
  const vz=!r.itens.length&&!r.consulta.length?`<p class="note">Tente um prato (ramen, feijoada), uma cozinha (coreana), uma experiência (música ao vivo) ou um bairro.</p>`:"";
  return`<div class="v2-busca">${ent}${cor}${st}${vz}</div>`}
const _explore=V.explore;
V.explore=()=>{let h=_explore();try{if((S.filt.q||"").trim()){h=h.replace('<div class="xsplit">',blocoBusca()+'<div class="xsplit">');h=comMotivos(h)}
  h=h.replace('placeholder="Buscar nesta área"','placeholder="Prato, cozinha, bairro ou experiência"')}catch(x){}return h};

/* ---------- Início: seções V2 ---------- */
const PRATOS_HOME=["ramen","sushi","pizza","hamburguer","feijoada","esfiha","churrasco","pastel","acai","cafe","brunch","cerveja_artesanal"];
const EXP_HOME=[["tematico","flag"],["musica_ao_vivo","music"],["ao_ar_livre","sun"],["vegetariano","v2leaf"],["acessivel","v2access"],["pet","heart"],["experiencia_gastronomica","star"],["rooftop","v2tower"]];
const EXEMPLOS=["restaurantes coreanos","lugares que servem ramen","bares com música ao vivo na zona oeste","cardápio vegetariano","cafeteria diferente perto de mim","lugares temáticos","pizzaria na mooca","comida nordestina zona leste"];
function contarFacetas(){if(T2._cont&&T2._contN===P.length)return T2._cont;const c={pratos:{},exp:{},zona:{}};
  for(const p of P){const d=docDe(p);if(!d)continue;for(const k in d.pratos)c.pratos[k]=(c.pratos[k]||0)+1;for(const k in d.exp)c.exp[k]=(c.exp[k]||0)+1;if(d.zona)c.zona[d.zona]=(c.zona[d.zona]||0)+1}
  T2._cont=c;T2._contN=P.length;return c}
const sec=(t,sub,corpo,extra="")=>`<section class="m-sec v2-sec"><div class="m-sh"><h3>${t}</h3>${extra}</div>${sub?`<p class="sub v2-sub">${sub}</p>`:""}${corpo}</section>`;
function cartao(p,m){return mCard(p,"4/4.6").replace("</h4>","</h4>"+why(m))}
function descobertas(){const out=[],cat=new Set();
  for(const p of mNear()){const d=docDe(p);if(!d||!descoberta(d))continue;const xs=Object.keys(d.exp).filter(x=>x!=="diferente"),k=Object.keys(d.pratos)[0]||Object.keys(d.esp)[0]||xs[0]||"x";if(k==="x"&&!d.foto)continue;if(cat.has(k))continue;cat.add(k);
    const m=[];const e1=Object.entries(d.pratos)[0]||Object.entries(d.esp)[0];if(e1)m.push(`${rotulo(T2.v,d.pratos[e1[0]]?"pratos":"culinarias",e1[0]).toLowerCase()} (${e1[1]})`);
    const x1=Object.entries(d.exp).find(([x])=>x!=="diferente");if(x1)m.push(`${rotulo(T2.v,"experiencias",x1[0]).toLowerCase()} (${x1[1]})`);m.push("fora das grandes redes");out.push([p,m]);if(out.length>=10)break}
  return out}
function sinais(){const cul=new Set(),pra=new Set(),exp=new Set(),dis=new Set();
  for(const k of S.fav){if(!k.startsWith("p:"))continue;const p=PM[k.slice(2)],d=p&&docDe(p);if(!d)continue;Object.keys(d.esp).forEach(x=>cul.add(x));Object.keys(d.pratos).forEach(x=>pra.add(x));Object.keys(d.exp).forEach(x=>exp.add(x));dis.add(d.distrito)}
  for(const c of S.prefs.cuisines||[]){const r=casar(T2.v,c,false);r.achados.forEach(a=>{if(a.faceta==="culinarias")cul.add(a.slug);if(a.faceta==="pratos")pra.add(a.slug)})}
  return{cul,pra,exp,dis,n:cul.size+pra.size+exp.size}}
function recomendar(lim=12){const s=sinais();if(!s.n)return null;const vistos=new Set([...S.fav].filter(k=>k.startsWith("p:")).map(k=>k.slice(2)));const cand=[];
  for(const p of P){if(vistos.has(p.id))continue;const d=docDe(p);if(!d||d.conf<CONF_MIN)continue;let pts=0;const m=[];
    if(Object.keys(d.esp).some(x=>s.cul.has(x))){pts+=20;m.push("culinária que você escolheu")}
    if(Object.keys(d.pratos).some(x=>s.pra.has(x))){pts+=24;m.push("prato que você procura")}
    if(Object.keys(d.exp).some(x=>s.exp.has(x))){pts+=16;m.push("experiência dos seus favoritos")}
    if(!pts)continue;if(s.dis.has(d.distrito)){pts+=8;m.push("na região dos seus favoritos")}
    const x=km(USER[0],USER[1],d.lat,d.lon);pts+=Math.max(0,10-x*2);if(descoberta(d)){pts+=7;m.push("fora das grandes redes")}
    pts+=d.conf/10+(d.foto?4:0)+Math.min(d.riqueza,8)/2;cand.push([pts,p,m,d])}
  cand.sort((a,b)=>b[0]-a[0]);const porCat={},porDis={},out=[],resto=[];
  for(const c of cand){const d=c[3],k=Object.keys(d.pratos)[0]||Object.keys(d.esp)[0]||"t",z=d.distrito;
    if((porCat[k]||0)>=2||(porDis[z]||0)>=3){resto.push(c);continue}porCat[k]=(porCat[k]||0)+1;porDis[z]=(porDis[z]||0)+1;out.push(c);if(out.length>=lim)break}
  for(const c of resto){if(out.length>=lim)break;out.push(c)}return out}
T2.recomendar=recomendar;
function secoesHome(){if(!T2.v)return"";const cc=T2.contCidade,c=cc?{pratos:cc.pratos,exp:cc.experiencias,zona:cc.zonas}:contarFacetas(),ZN=["Centro","Norte","Sul","Leste","Oeste"],un=cc?" lugares":" perto de você";
  const carga=T2.todas?"":`<p class="note v2-carga">${T2.carregando?`Carregando a cidade: ${T2.feitos} de ${T2.total} distritos…`:`${num(P.length)} lugares perto de você carregados.`} ${!T2.carregando&&faltam().length?`<button class="link" data-v2x="tudo">Carregar a cidade toda${T2.totalLugares?` (${num(T2.totalLugares)} lugares, cerca de ${mb(faltam())} MB)`:""}</button>`:""}</p>`;
  const ex=`<div class="hscroll m-chips">${EXEMPLOS.map(q=>`<button class="chip" data-v2x="q:${esc(q)}">${esc(q)}</button>`).join("")}</div>`;
  const pr=`<div class="hscroll m-chips">${PRATOS_HOME.filter(s=>T2.voc.facetas.pratos.includes(s)).map(s=>`<button class="chip" data-v2x="q:${esc(T2.voc.rotulos.pratos[s])}">${esc(T2.voc.rotulos.pratos[s])}${c.pratos[s]?`<span class="n">${num(c.pratos[s])}</span>`:""}</button>`).join("")}</div>`;
  const xp=`<div class="v2-grid">${EXP_HOME.map(([s,i])=>`<button class="v2-tile" data-v2x="q:${esc(T2.voc.rotulos.experiencias[s])}"><span class="c">${ic(i)}</span><b>${esc(T2.voc.rotulos.experiencias[s])}</b><span class="note">${c.exp[s]?num(c.exp[s])+un:"buscar"}</span></button>`).join("")}</div>`;
  const zs=`<div class="v2-zonas">${ZN.map(z=>`<button class="v2-zona" data-go="v2regiao:${z}"><b>${z==="Centro"?"Centro":"Zona "+z}</b><span class="note">${c.zona[z]?num(c.zona[z])+un:"ver distritos"}</span>${ic("next")}</button>`).join("")}</div>`;
  const ds=descobertas(),dh=ds.length?`<div class="hscroll v2-car">${ds.map(([p,m])=>cartao(p,m)).join("")}</div>`:`<p class="note">Carregando os lugares perto de você…</p>`;
  const rec=recomendar(10),rh=rec===null?`<div class="card pad row" style="gap:14px"><span class="ico">${ic("heart")}</span><div><b>Sugestões com motivo</b><div class="sub">Salve lugares nos favoritos ou escolha cozinhas nas preferências. As sugestões usam só o que você marcou neste aparelho.</div></div></div>`:
    rec.length?`<div class="hscroll v2-car">${rec.map(([,p,m])=>cartao(p,m)).join("")}</div>`:`<p class="note">Nenhuma sugestão nova com base nos seus favoritos ainda.</p>`;
  let ro="";if(T2.rot===null)carregarJson("rot","v2/roteiros.json").then(atualizar);
  else if(T2.rot&&T2.rot.length){const perto=[...T2.rot].map(r=>{const p0=PM["api-"+r.paradas[0]];return[r,p0?hav(USER[0],USER[1],p0.lat,p0.lon):99]}).sort((a,b)=>a[1]-b[1]).slice(0,8);
    ro=sec("Roteiros a pé","Três ou quatro paradas com propostas diferentes, perto umas das outras (distância em linha reta).",`<div class="hscroll v2-car">${perto.map(([r])=>rotCard(r)).join("")}</div>`)}
  return carga+sec("Busque do seu jeito","Escreva como você falaria. O TURIZ entende pratos, cozinhas, experiências, bairros e regiões.",ex)
    +sec("Descobertas fora das grandes redes","Perto de você, com alguma especialidade ou experiência identificada.",dh)
    +sec("Para você","Sugestões a partir dos seus favoritos e preferências, com o motivo de cada uma.",rh)
    +sec("Por prato",cc?"Número de lugares na cidade com o prato identificado (observado ou inferido).":"",pr)+sec("Experiências","",xp)+ro+sec("Explorar por região","Os 96 distritos oficiais da cidade, por zona.",zs)}
function rotCard(r){const n=r.paradas.map(i=>PM["api-"+i]).filter(Boolean),dn=(T2.dist[r.distrito]||{}).nome||"";
  return`<article class="m-tcard v2-rot" data-go="v2roteiro:${r.distrito}-${r.paradas[0]}" tabindex="0" role="link"><div class="v2-rot-top">${ic("route")}<span>${esc(dn)} · ${num(r.metros_em_linha_reta)} m</span></div><h4>${n.length} paradas a pé</h4><p class="m-meta">${n.map(p=>esc(p.name)).join(" → ")}</p></article>`}
const _home=V.home;
V.home=()=>{let h=_home();try{const s=secoesHome();if(s){const a='<section class="m-sec"><div class="m-sh"><h3>Explorar por cozinha</h3>';h=h.includes(a)?h.replace(a,s+a):h+s}}catch(x){}return h};

/* ---------- telas novas: região e roteiro ---------- */
V.v2regiao=()=>{const z=S.route.id||"Centro";if(T2.terr===null)carregarJson("terr","v2/territorio.json").then(atualizar);
  const ds=(T2.voc?T2.voc.distritos:[]).filter(d=>d.zona===z),terr=Object.fromEntries((T2.terr||[]).map(t=>[t.codigo,t]));
  return topbar(z==="Centro"?"Centro":"Zona "+z)+`<p class="sub" style="margin-bottom:14px">Distritos oficiais (GeoSampa). O número é o de lugares publicados no TURIZ V2; a cobertura mede quanto do distrito o TURIZ já conhece.</p>
  <div class="list card">${ds.sort((a,b)=>a.nome.localeCompare(b.nome)).map(d=>{const t=terr[d.codigo]||{};return`<button class="li" data-v2x="q:${esc(d.nome)}"><span class="ico">${ic("pin")}</span><span class="grow"><b>${esc(d.nome)}</b><div class="sub">${t.lugares_v2!=null?num(t.lugares_v2)+" lugares":""}${t.cobertura!=null?` · cobertura ${t.cobertura}/100`:""}${(t.destaques||[]).length?` · ${t.destaques.slice(0,3).map(k=>esc(k.startsWith("prato:")?(T2.voc.rotulos.pratos[k.slice(6)]||k):(T2.voc.rotulos.culinarias[k]||k))).join(", ")}`:""}</div></span>${ic("next")}</button>`}).join("")}</div>
  <p class="note" style="margin-top:12px">Subprefeitura e limites: Prefeitura de São Paulo (GeoSampa). Bairro é o informado em cada cadastro; não existe malha oficial de bairros.</p>`};
V.v2roteiro=()=>{const[dist,p0]=String(S.route.id||"").split("-"),r=(T2.rot||[]).find(x=>x.distrito===dist&&String(x.paradas[0])===p0);
  if(!r)return topbar("Roteiro")+`<div class="card state"><h3>Roteiro não encontrado</h3><p class="sub">Volte ao Início para ver os roteiros perto de você.</p></div>`;
  const ps=r.paradas.map(i=>PM["api-"+i]);let ant=null;
  if(ps.some(x=>!x)){const t=T2.lista.filter(a=>String(a.d)===String(r.distrito));if(t.length)setTimeout(()=>T2.carregarTiles(t),0);return topbar("Roteiro a pé")+`<p class="note">Carregando as paradas…</p>`}
  return topbar("Roteiro a pé")+`<p class="sub" style="margin-bottom:6px">${esc((T2.dist[r.distrito]||{}).nome||"")} · ${ps.length} paradas · ${num(r.metros_em_linha_reta)} m em linha reta</p><p class="note" style="margin-bottom:14px">Distâncias em linha reta; confira o caminho e o horário de cada lugar antes de sair.</p>
  <div class="list card">${ps.map((p,i)=>{if(!p)return"";const d=ant?Math.round(km(ant.lat,ant.lon,p.lat,p.lon)*1000):0;ant=p;const dd=docDe(p);
    const m=dd?[...Object.entries(dd.pratos).slice(0,1).map(([k,e])=>`${rotulo(T2.v,"pratos",k).toLowerCase()} (${e})`),...Object.entries(dd.esp).slice(0,1).map(([k,e])=>`culinária ${rotulo(T2.v,"culinarias",k).toLowerCase()} (${e})`),...Object.entries(dd.exp).slice(0,1).map(([k,e])=>`${rotulo(T2.v,"experiencias",k).toLowerCase()} (${e})`)]:[];
    return`<button class="li" data-go="place:${p.id}"><span class="ico v2-n">${i+1}</span><span class="grow"><b>${esc(p.name)}</b><div class="sub">${esc(m.join(" · "))}${i?` · ${num(d)} m da parada anterior`:""}</div></span>${ic("next")}</button>`}).join("")}</div>`};
const _tabOf=tabOf;try{tabOf=n=>n==="v2regiao"||n==="v2roteiro"?"explore":_tabOf(n)}catch(e){}

/* ---------- página do lugar: "Sobre os dados" ---------- */
function detalhe(p){const x=p.v2;if(!x)return null;const k=x.d;if(T2.det[k])return T2.det[k][p.id.slice(4)]||null;
  if(!T2.detPend[k]){T2.detPend[k]=json(`v2/detalhe/d-${k}.json`).then(m=>{T2.det[k]=m;for(const id in m){const q=PM["api-"+id];if(q){const dd=m[id];if(dd.tel&&!q.tel)q.tel=dd.tel;if(dd.site&&!q.site)q.site=dd.site}}
    if(S.route.n==="place")render()}).catch(e=>{T2.det[k]={};T2.erro=String(e.message||e)})}return null}
const pill=e=>`<span class="v2-est v2-${e}" title="${esc(EST_AJUDA[e]||"")}">${esc(EST_TXT[e]||e)}</span>`;
function origemTxt(o){const[t,...r]=String(o||"").split(":"),a=r.join(":");
  return t==="cad"?"tipo no cadastro da fonte":t==="osm"?"OpenStreetMap: "+a:t==="rf"?`Receita Federal: atividade "${a}"`:t==="nome"?`o nome contém "${a}" (indício)`:t==="card"?`cardápio publicado (${a})`:t==="prato"?`serve ${rotulo(T2.v,"pratos",a).toLowerCase()} (indício)`:t==="cls"?"classificador de categorias (regras)":o}
function facetaHTML(t,f,lst){if(!lst||!lst.length)return"";const F=T2.voc.facetas[f];
  const sg=s=>{const x=(T2.voc.singular||{})[s];return x?x[0].toUpperCase()+x.slice(1):rotulo(T2.v,f,s)};
  return`<div class="v2-fac"><b>${t}</b><ul>${lst.map(x=>{const s=F[x[0]>>3],e=EST[x[0]&7];return`<li>${esc(f==="tipos"?sg(s):rotulo(T2.v,f,s))} ${pill(e)}<span class="note">${esc(origemTxt(x[1]))}${x.length>2?` · também: ${esc(x.slice(2).map(origemTxt).join("; "))}`:""}</span></li>`}).join("")}</ul></div>`}
function explicaConf(cf){const[s,fi,pts,fam,al]=cf,fx=FAIXAS[fi],P2=Object.fromEntries(PARTES.map((k,i)=>[k,pts[i]]));
  const ex={fontes:`${fam.length} família(s) de evidência independentes: ${fam.join(", ")||"nenhuma"}`,nome:P2.nome>=10?"nome comercial distinto":"nome genérico ou curto",
    geo:al.includes("coordenada_aproximada")?"coordenada aproximada (centro do CEP)":"coordenada precisa",
    endereco:al.filter(a=>["endereco_incompleto","sem_bairro","sem_cep","cep_invalido","sem_numero"].includes(a)).map(a=>a.replace(/_/g," ")).join(", ")||"endereço completo",
    visual:P2.visual>=10?"foto aprovada com licença e crédito":P2.visual?"foto sem crédito rastreável":"sem foto aprovada",atualidade:P2.atualidade>=5?"atualizado nos últimos 90 dias":"atualização antiga ou desconhecida",
    duplicidade:"pode ser o mesmo lugar de outro registro (aguarda revisão)"};
  return{s,fx,linhas:PARTES.filter(k=>P2[k]!=null).map(k=>({k,t:PARTES_TXT[k],p:P2[k],m:PARTES_MAX[k]||0,e:ex[k]}))}}
T2.explicaConf=explicaConf;
function sobreDados(p){const x=p.v2;if(!x||!T2.v)return"";const d=detalhe(p);
  if(!d)return`<div class="sec v2-dados"><header><h2>Sobre os dados</h2></header><p class="note">${T2.det[x.d]?"Detalhes indisponíveis para este lugar.":"Carregando a origem de cada informação…"}</p></div>`;
  const dist=T2.dist[x.d]||{},tr=d.tr||[],f=d.f||{};
  const terr=`<div class="li"><span class="ico">${ic("map")}</span><span class="grow"><b>Distrito oficial: ${esc(dist.nome||"—")}</b><div class="sub">${esc(dist.zona?(dist.zona==="Centro"?"Centro":"Zona "+dist.zona):"")}${dist.subprefeitura?" · Subprefeitura "+esc(dist.subprefeitura):""} · ${esc(TERR_TXT[tr[0]]||"")}</div><div class="note">Bairro informado no cadastro: ${p.region?esc(p.region):"não informado"} (pode diferir do distrito oficial)</div></span></div>`;
  let conf="";if(d.cf){const c=explicaConf(d.cf);conf=`<div class="v2-conf"><div class="row between"><b>Confiabilidade do registro: ${c.s}/100</b><span class="pill">${esc(FAIXA_TXT[c.fx]||c.fx)}</span></div>
    <p class="note">Soma de fatores conferidos pelo Revisor do TURIZ. Mede a qualidade do registro, não a do restaurante.</p>
    <ul class="v2-fat">${c.linhas.map(l=>`<li><span class="grow"><b>${esc(l.t)}</b><span class="note">${esc(l.e)}</span></span><span class="v2-pts${l.p<0?" neg":""}">${l.p>0?"+":""}${l.p}${l.m?`/${l.m}`:""}</span>${l.m?`<i class="v2-bar" style="--v:${Math.max(0,l.p)/l.m}"></i>`:""}</li>`).join("")}</ul></div>`}
  else conf=`<p class="note">Ainda não revisado.</p>`;
  const pv=d.pv||[],nao=pv[2]||[],confl=pv[5]||{};
  const fonte=`<div class="li"><span class="ico">${ic("shield")}</span><span class="grow"><b>Fonte: ${esc(FONTE_TXT[pv[0]]||pv[0]||"—")}</b><div class="sub">Obtido em ${esc(pv[1]||"—")}${pv[3]?" · parte das informações está desatualizada":""}${pv[4]?" · localização aproximada pelo CEP":""}</div>
    ${nao.length?`<div class="note">Não informado: ${esc(nao.map(k=>CAMPO_TXT[k]||k).join(", "))}</div>`:""}
    ${Object.keys(confl).length?`<div class="note">Em conflito entre fontes: ${Object.entries(confl).map(([k,v])=>`${esc(CAMPO_TXT[k]||k)} (${v.map(z=>esc(z[0])+" — "+esc(z[1])).join("; ")})`).join(" · ")}</div>`:""}</span></div>`;
  const preco=d.preco?`<div class="li"><span class="ico">${ic("tag")}</span><span class="grow"><b>Faixa de preço: ${"$".repeat(d.preco.faixa)}</b><div class="sub">mediana de ${d.preco.n_precos} preços publicados no cardápio ${pill(d.preco.estado)}</div></span></div>`:
    `<div class="li"><span class="ico">${ic("tag")}</span><span class="grow"><b>Faixa de preço não informada</b><div class="sub">O TURIZ só mostra preço publicado pelo próprio lugar.</div></span></div>`;
  const ac=d.acc?`<div class="li"><span class="ico">${ic("v2access")}</span><span class="grow"><b>Cadeira de rodas: ${d.acc==="yes"?"acessível":d.acc==="limited"?"acesso limitado":"não acessível"}</b><div class="sub">OpenStreetMap ${pill("observado")}</div></span></div>`:"";
  const foto=d.foto?`<div class="li"><span class="ico">${ic("camera")}</span><span class="grow"><b>Foto: ${esc(d.foto[1]||"licença não informada")}</b><div class="sub">${d.foto[2]?esc(d.foto[2])+" · ":""}${d.foto[4]==="com_ressalva"?"do site oficial do lugar; autorização formal ainda não registrada":"licença e origem conferidas"}${d.foto[3]?` · <a href="${esc(d.foto[3])}" target="_blank" rel="noopener noreferrer">origem</a>`:""}</div></span></div>`:"";
  const api=typeof API_BASE==="string"&&API_BASE;
  const acoes=`<div class="row wrap v2-acoes"><button class="btn soft" data-v2x="corrigir:${esc(p.id)}"${api?"":" disabled aria-disabled=\"true\""}>${ic("info")} Sugerir correção</button>${d.foto?`<button class="btn soft" data-v2x="remover:${esc(p.id)}"${api?"":" disabled aria-disabled=\"true\""}>${ic("close")} Pedir remoção da foto</button>`:""}</div>${api?"":`<p class="note">Correções e pedidos de remoção são enviados à equipe pela API do TURIZ, que ainda não está hospedada nesta versão.</p>`}`;
  return`<div class="sec v2-dados"><header><h2>O que o TURIZ sabe</h2></header>${facetaHTML("Tipo","tipos",f.t)}${facetaHTML("Cozinha","culinarias",f.c)}${facetaHTML("Pratos","pratos",f.p)}${facetaHTML("Experiências","experiencias",f.x)}
    ${!f.c&&!f.p&&!f.x?`<p class="note">Nenhuma especialidade, prato ou experiência identificada ainda.</p>`:""}
    <p class="note v2-leg">${["observado","declarado","inferido"].map(e=>pill(e)+" "+esc(EST_AJUDA[e])).join(" · ")}</p></div>
    <div class="sec v2-dados"><header><h2>Sobre os dados</h2></header><div class="list card">${terr}${fonte}${preco}${ac}${foto}</div>${conf}${acoes}</div>`}
const _place=V.place;
V.place=()=>{let h=_place();try{const p=PM[S.route.id];if(p&&p.v2&&S.tab.place==="sobre"){const s=sobreDados(p),a='<p class="note" style="margin-top:12px">',i=h.lastIndexOf(a);h=i<0?h+s:h.slice(0,i)+s+h.slice(i)}}catch(x){}return h};

/* ---------- eventos: situação (confirmado, anunciado, cancelado, incompleto) ---------- */
const EV_TXT={confirmado:["Confirmado","publicado pela bilheteria ou organizador, com data, local e link"],anunciado:["Anunciado","data ou horário ainda a confirmar"],cancelado:["Cancelado","cancelado pela fonte"],incompleto:["Incompleto","falta data ou local"],encerrado:["Encerrado","já aconteceu"]};
function estadoEv(e){if(!e||!e.real)return null;if(e.status==="cancelado")return"cancelado";if(e.fim&&e.fim<Date.now()-36e5)return"encerrado";
  if(!e.loc||!e.loc.addr&&e.loc.name==="Local a confirmar")return"incompleto";if(e.time==="horário a confirmar"||e.status==="adiado"||e.status==="remarcado")return"anunciado";return e.url||e.ticket?"confirmado":"anunciado"}
T2.estadoEv=estadoEv;
const evPill=s=>s?`<span class="v2-ev v2-ev-${s}" title="${esc(EV_TXT[s][1])}">${esc(EV_TXT[s][0])}</span>`:"";
function comEstadoEv(h){return h.replace(/(<article class="m-(?:tcard|ev)" data-go="event:(r\d+)"[\s\S]*?<\/h4>)/g,(t,a,id)=>a+evPill(estadoEv(EM[id])))}
const _parties=V.parties;V.parties=()=>{let h=_parties();try{h=comEstadoEv(h)}catch(x){}return h};
const _event=V.event;V.event=()=>{let h=_event();try{const e=EM[S.route.id],s=estadoEv(e);if(s){const a='</h1>',i=h.indexOf(a);if(i>0)h=h.slice(0,i+a.length)+`<p class="v2-ev-linha">${evPill(s)} <span class="note">${esc(EV_TXT[s][1])}</span></p>`+h.slice(i+a.length)}}catch(x){}return h};

/* ---------- ações do V2 (atributo próprio, como os outros módulos do app) ---------- */
document.addEventListener("click",ev=>{const t=ev.target.closest&&ev.target.closest("[data-v2x]");if(!t)return;ev.preventDefault();ev.stopPropagation();
  const a=t.getAttribute("data-v2x");
  if(a==="tudo"){T2.carregarTudo();return}
  if(a.startsWith("q:")){S.filt.q=a.slice(2);go("explore");return}
  if(a.startsWith("corrigir:")||a.startsWith("remover:")){if(!(typeof API_BASE==="string"&&API_BASE))return;
    const id=a.split(":")[1],p=PM[id];if(!p)return;const rem=a.startsWith("remover:");
    fetch(API_BASE+"/sugestoes",{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify({tipo:rem?"remocao_imagem":"correcao",nome:p.name,lugar_ref:p.src+":"+id.slice(4),comentario:rem?"Pedido de remoção da foto":"Correção sugerida pelo app"})})
      .then(r=>toast(r.ok?"Recebido. A equipe vai revisar.":"Não foi possível enviar agora.")).catch(()=>toast("Não foi possível enviar agora."))}
},true);
/* usados pela camada visual V3 (frontend/v3), que apresenta os mesmos dados com outra estrutura de tela */
Object.assign(T2,{detalhe,sobreDados,descobertas,faltam,mb,carregarJson,atualizar,contarFacetas,origemTxt,km,rotulo:(f,s)=>rotulo(T2.v,f,s),
  txt:{EST_TXT,EST_AJUDA,FONTE_TXT,CAMPO_TXT,FAIXA_TXT,TERR_TXT,PARTES_TXT,EV_TXT}});
})();
