/* =====================================================================================================================
   TURIZ EMPREENDEDOR · lado de quem descobre lugares
   O que a empresa publica (descrição, fotos, cardápio, novidades, cupons) aparece na tela do lugar SÓ quando o cadastro foi aprovado, e o app mede,
   de forma anônima, o que as pessoas fazem (viu o perfil, abriu a localização, abriu a rota, demonstrou interesse). É isso que alimenta o painel.
   Regras: nada é inventado (sem empresa aprovada, a tela do lugar fica exatamente como era); sem GPS; sem identificar ninguém; respeita
   "Não rastrear" e Global Privacy Control; o servidor ainda deduplica por aparelho/dia.
   ===================================================================================================================== */
var PNLPUB=(()=>{
const U="/empreendedor",cache={},vistos=new Set();let rotaRef="";
const apiRef=id=>/^api-\d+$/.test(String(id||""))?String(id):null;                 // só lugares da base aberta podem ter empresa vinculada
const BRL=c=>(c/100).toLocaleString("pt-BR",{style:"currency",currency:"BRL"});
const dia=i=>{const d=new Date(i);return isNaN(d)?"":d.toLocaleDateString("pt-BR",{day:"2-digit",month:"short"}).replace(".","")};
const img=(m,cls="")=>m&&m.url?`<img ${cls?`class="${cls}" `:""}src="${esc(m.url)}" alt="${esc(m.alt||"")}" loading="lazy" decoding="async">`:"";
const medidor=(tipo,o)=>PNL.eventoApp(tipo,o);

function empresa(id){
  const ref=apiRef(id);if(!ref||PROTO)return null;
  const c=cache[ref];if(c&&(c.est==="carregando"||Date.now()-c.t<120000))return c;
  const novo=cache[ref]={est:"carregando",t:Date.now(),d:c&&c.d||null};
  api(U+"/publico/lugar/"+ref).then(r=>{
    novo.t=Date.now();
    if(r.ok&&r.j&&r.j.empresa){novo.est="ok";novo.d=r.j}else if(r.ok){novo.est="vazio";novo.d=null}else novo.est=novo.d?"ok":"erro";
    if(novo.est==="ok")contar(ref,novo.d);
    if(S.route.n==="place"&&S.route.id===id)render()});
  return novo}
function contar(ref,d){       // novidades e cupons que ficaram à vista: 1 vez por aparelho/sessão (o servidor ainda deduplica por dia)
  const e=d.empresa;
  d.publicacoes.slice(0,3).forEach(p=>{const k="pv"+p.id;if(!vistos.has(k)){vistos.add(k);medidor("publicacao_view",{empresa_id:e.id,ref_id:p.id})}});
  d.cupons.forEach(c=>{const k="cv"+c.id;if(!vistos.has(k)){vistos.add(k);medidor("cupom_view",{empresa_id:e.id,ref_id:c.id})}})}

function desconto(c){return c.tipo_desconto==="percentual"?`${c.valor_percentual}% de desconto`:c.valor_fixo_centavos?`${BRL(c.valor_fixo_centavos)} de desconto`:"Desconto"}

function secao(p){
  const E=empresa(p.id);if(!E||E.est!=="ok")return"";
  const d=E.d,e=d.empresa,fotos=[e.capa,...(e.galeria||[])].filter(Boolean).slice(0,6);
  const cupons=d.cupons.length?`<div class="sec"><header><h2>Cupons</h2>${S.user?`<button class="link" data-act="emp:meuscupons">Meus cupons</button>`:""}</header><div class="list card">${d.cupons.map(c=>
    `<div class="li" style="align-items:flex-start"><span class="ico">${ic("ticket")}</span><span class="grow"><b>${esc(c.nome)}</b><div class="sub">${esc(desconto(c))}${c.fim?` · até ${esc(dia(c.fim))}`:""}</div>${c.condicoes?`<div class="sub">${esc(c.condicoes)}</div>`:""}</span><button class="btn" style="padding:8px 14px;min-height:40px;white-space:nowrap" data-act="emp:resgatar:${c.id}">Resgatar</button></div>`).join("")}</div>
    <p class="note" style="margin-top:8px">O desconto só vale depois que o estabelecimento confirma o seu código no balcão.</p></div>`:"";
  const novidades=d.publicacoes.length?`<div class="sec"><header><h2>Novidades do local</h2></header><div class="list card">${d.publicacoes.slice(0,3).map(x=>
    `<div class="li" style="align-items:flex-start;flex-direction:column;gap:8px"><div class="row between" style="width:100%"><b>${esc(x.titulo||"Novidade")}</b><span class="sub">${esc(dia(x.publicada_em))}</span></div>${x.midias&&x.midias[0]?img(x.midias[0],"emp-pubimg"):""}${x.texto?`<div class="sub" style="white-space:pre-line">${esc(x.texto)}</div>`:""}${x.video_url&&/^https:\/\//.test(x.video_url)?`<a href="${esc(x.video_url)}" target="_blank" rel="noopener noreferrer" data-emp-pub="${x.id}">Ver vídeo</a>`:""}</div>`).join("")}</div></div>`:"";
  return`<div class="sec"><header><h2>Do estabelecimento</h2>${e.verificada?`<span class="chip" title="Cadastro conferido pela equipe do Turiz">${ic("check")} Verificada</span>`:""}</header>
  <div class="card pad">${e.descricao?`<p style="white-space:pre-line">${esc(e.descricao)}</p>`:""}${fotos.length?`<div class="hscroll" style="margin-top:12px">${fotos.map(m=>img(m,"emp-foto")).join("")}</div>`:""}
  <p class="note" style="margin-top:10px">Informações mantidas pelo próprio estabelecimento${e.verificada?", com cadastro conferido pelo Turiz":""}.</p></div></div>${cupons}${novidades}
  ${d.itens.length?`<div class="sec"><header><h2>Cardápio do estabelecimento</h2><button class="link" data-act="tab:place:cardapio">Ver tudo (${d.itens.length})</button></header></div>`:""}`}

function cardapio(p){
  const E=empresa(p.id);if(!E||E.est!=="ok"||!E.d.itens.length)return"";
  const d=E.d,cats=new Map(d.categorias.map(c=>[c.id,c.nome])),grupos=new Map();
  d.itens.forEach(i=>{const k=cats.get(i.categoria_id)||"Outros";(grupos.get(k)||grupos.set(k,[]).get(k)).push(i)});
  const linha=i=>`<button class="li" data-act="emp:pitem:${i.id}"><span class="grow"><b>${esc(i.nome)}</b>${i.descricao?`<div class="sub">${esc(i.descricao.slice(0,110))}${i.descricao.length>110?"…":""}</div>`:""}${i.disponivel_agora?"":`<div class="sub"><span class="exm">Indisponível agora</span></div>`}</span>
    <span style="text-align:right">${i.preco_promocional_centavos!=null?`<b>${BRL(i.preco_promocional_centavos)}</b><div class="sub"><s>${BRL(i.preco_centavos)}</s></div>`:i.preco_centavos!=null?`<b>${BRL(i.preco_centavos)}</b>`:""}</span></button>`;
  return`<div class="sec" style="margin-top:0"><header><h2>Cardápio do estabelecimento</h2></header>${[...grupos].map(([n,l])=>`<h3 class="sub" style="margin:12px 4px 6px">${esc(n)}</h3><div class="list card">${l.map(linha).join("")}</div>`).join("")}
  <p class="note" style="margin-top:8px">Preços, ingredientes e informações alimentares são informados pelo próprio estabelecimento e podem mudar. Em caso de alergia, confirme com o local.</p></div>`}

/* ---------- o que a pessoa faz → medição anônima ---------- */
function rota(n,id){      // chamado em go(): entrou numa tela
  const ref=apiRef(id);if(!ref||PROTO)return;
  if(n==="place"){medidor("perfil_view",{lugar_ref:ref});empresa(id)}
  else if(n==="directions")medidor("endereco_view",{lugar_ref:ref})}
document.addEventListener("click",e=>{
  if(PROTO)return;const t=e.target;if(!t.closest)return;
  const a=t.closest("[data-act]"),act=a?a.getAttribute("data-act"):"";
  if(act.startsWith("mapa:p:")){const ref=apiRef(act.slice(7));if(ref){rotaRef=ref;medidor("endereco_click",{lugar_ref:ref})}return}
  if(act.startsWith("fav:p:")){const ref=apiRef(act.slice(6));if(ref&&!S.fav.has(act.slice(4)))medidor("interesse",{lugar_ref:ref});return}      // só ao favoritar (não ao desfavoritar)
  const l=t.closest("a[href]");if(!l)return;const h=l.getAttribute("href")||"";
  if(/^(geo:|https:\/\/(www\.google\.com\/maps|waze\.com|maps\.apple\.com))/.test(h)){
    const ref=S.route.n==="directions"?apiRef(S.route.id):(l.closest("#panel")?rotaRef:"");
    if(ref)medidor("rota_aberta",{lugar_ref:ref})}},true);

/* ---------- ações ---------- */
const A=PNL.A,h=PNL.h;
A.pitem=a=>{const E=Object.values(cache).find(c=>c.d&&c.d.itens.some(i=>String(i.id)===a[0]));if(!E)return;const d=E.d,i=d.itens.find(x=>String(x.id)===a[0]);
  medidor("item_view",{empresa_id:d.empresa.id,ref_id:i.id});
  sheet(`<div class="grab"></div><div class="row between"><h2>${esc(i.nome)}</h2><button class="iconbtn" data-act="close" aria-label="Fechar">${ic("close")}</button></div>
  ${i.midias&&i.midias[0]?`<div style="margin:12px 0">${img(i.midias[0],"emp-pubimg")}</div>`:""}
  <p class="sub" style="margin:8px 0">${i.preco_promocional_centavos!=null?`<b>${BRL(i.preco_promocional_centavos)}</b> <s>${BRL(i.preco_centavos)}</s>`:i.preco_centavos!=null?`<b>${BRL(i.preco_centavos)}</b>`:""}${i.disponivel_agora?"":` · <span class="exm">Indisponível agora</span>`}</p>
  ${i.descricao?`<p style="white-space:pre-line">${esc(i.descricao)}</p>`:""}
  ${(i.ingredientes||[]).length?`<p class="sub" style="margin-top:10px"><b>Ingredientes:</b> ${i.ingredientes.map(esc).join(", ")}</p>`:""}
  ${(i.info_alimentar||[]).length?`<p class="sub" style="margin-top:6px"><b>Informações alimentares:</b> ${i.info_alimentar.map(esc).join(", ")}</p>`:""}
  ${(i.opcoes_adicionais||[]).length?`<p class="sub" style="margin-top:6px"><b>Adicionais:</b> ${i.opcoes_adicionais.map(o=>esc(o.nome)+" "+BRL(o.preco_centavos)).join(" · ")}</p>`:""}
  <p class="note" style="margin-top:12px">Informado pelo próprio estabelecimento. Em caso de alergia ou restrição, confirme com o local antes de pedir.</p>`)};
A.resgatar=async a=>{
  if(!S.user){toast("Entre na sua conta para resgatar cupons.");go("login");return}
  const r=await api(U+"/cupons/"+Number(a[0])+"/resgatar",{method:"POST"});
  if(!r.ok){if(r.status===409&&r.j&&/já resgatou/i.test(String(r.j.detail||"")))return A.meuscupons();return toast(h.msg(r,"Não foi possível resgatar o cupom."))}
  const x=r.j;
  sheet(`<div class="grab"></div><div class="row between"><h2>Cupom resgatado</h2><button class="iconbtn" data-act="close" aria-label="Fechar">${ic("close")}</button></div>
  <p class="sub" style="margin:8px 0 14px">${esc(x.cupom.nome)} · ${esc(x.empresa.nome_comercial)}</p>
  <div class="card pad" style="text-align:center"><div class="sub">Seu código</div><div style="font:700 2rem/1.2 ui-monospace,Menlo,Consolas,monospace;letter-spacing:.14em;margin:8px 0" aria-label="Código ${esc(x.codigo.split("").join(" "))}">${esc(x.codigo)}</div></div>
  <p class="note" style="margin-top:12px">Mostre este código no balcão. O desconto só vale depois que o estabelecimento confirmar o uso. Você encontra o código em Configurações → Meus cupons.</p>`)};
A.meuscupons=async()=>{
  if(!S.user){go("login");return}
  sheet(`<div class="grab"></div><div class="row between"><h2>Meus cupons</h2><button class="iconbtn" data-act="close" aria-label="Fechar">${ic("close")}</button></div><p class="sub" style="margin:12px 0" role="status">Carregando…</p>`);
  const r=await api(U+"/meus-resgates"),ST={resgatado:"Resgatado",utilizado:"Utilizado",cancelado:"Cancelado"};
  const corpo=!r.ok?`<p class="sub" role="alert">${esc(h.msg(r,"Não foi possível carregar seus cupons."))}</p>`:!r.j.length?`<div class="card state"><h3>Nenhum cupom ainda</h3><p class="sub">Cupons que você resgatar nos lugares aparecem aqui.</p></div>`
    :`<div class="list card">${r.j.map(x=>`<div class="li" style="align-items:flex-start"><span class="grow"><b>${esc(x.cupom.nome)}</b><div class="sub">${esc(x.empresa.nome_comercial)} · ${esc(ST[x.estado]||x.estado)}</div>${x.estado==="resgatado"?`<div style="font:700 1.2rem ui-monospace,Menlo,Consolas,monospace;letter-spacing:.12em;margin-top:4px">${esc(x.codigo)}</div>`:""}</span>${x.estado==="resgatado"?`<button class="btn" style="padding:8px 14px;min-height:40px;white-space:nowrap" data-act="emp:cancelcupom:${x.id}">Cancelar</button>`:""}</div>`).join("")}</div>`;
  sheet(`<div class="grab"></div><div class="row between"><h2>Meus cupons</h2><button class="iconbtn" data-act="close" aria-label="Fechar">${ic("close")}</button></div><div style="margin-top:12px">${corpo}</div>`)};
A.cancelcupom=async a=>{const r=await api(U+"/meus-resgates/"+Number(a[0])+"/cancelar",{method:"POST"});if(!r.ok)return toast(h.msg(r,"Não foi possível cancelar."));toast("Cupom cancelado");A.meuscupons()};

return{secao,cardapio,rota,empresa,_cache:cache}})();
