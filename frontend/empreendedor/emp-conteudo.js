/* ===== TURIZ EMPREENDEDOR · Pratos e produtos, categorias e Publicações ===== */
(function(){
const {st,v,A,h,eic}=PNL;
const N=x=>x==null?"—":Number(x).toLocaleString("pt-BR");
const ISO_LOCAL=i=>{if(!i)return"";const d=new Date(i);if(isNaN(d))return"";const p=n=>String(n).padStart(2,"0");return`${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`};
const DTH=i=>{const d=new Date(i);return isNaN(d)?"":d.toLocaleString("pt-BR",{day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"}).replace(".","")};
const REAIS=c=>c==null||c===""?"":(c/100).toFixed(2).replace(".",",");
const PARSE_C=s=>{s=String(s==null?"":s).trim();if(!s)return null;s=s.replace(/[R$\s]/g,"");if(/,/.test(s))s=s.replace(/\./g,"").replace(",",".");const n=Number(s);return Number.isFinite(n)&&n>=0?Math.round(n*100):NaN};
const BRL=c=>c==null?"—":"R$ "+(c/100).toLocaleString("pt-BR",{minimumFractionDigits:2,maximumFractionDigits:2});
const TXT_LISTA=s=>String(s||"").split(/[,;\n]/).map(x=>x.trim()).filter(Boolean);
h.BRL=BRL;h.REAIS=REAIS;h.PARSE_C=PARSE_C;h.ISO_LOCAL=ISO_LOCAL;h.DTH=DTH;h.N=N;

/* =====================================================================  PRATOS E PRODUTOS */
const STATUS_ITEM={rascunho:["Rascunho",""],publicado:["Publicado","ok"],inativo:["Inativo","warn"]};
const TIPO_ITEM={prato:"Prato",produto:"Produto",servico:"Serviço"};
v.sub_itens=()=>{
  if(!h.pode("gerir_itens"))return`${h.cab("Cardápio e produtos")}<main class="emp-main">${h.semAcesso()}</main>`;
  const fl=st.fItens||{},qs=[fl.tipo&&"tipo="+fl.tipo,fl.status&&"status="+fl.status,fl.q&&"q="+encodeURIComponent(fl.q)].filter(Boolean).join("&");
  const L=PNL.dado("itens:"+qs,PNL.P()+"/itens"+(qs?"?"+qs:""),0),C=PNL.dado("catsitens",PNL.P()+"/categorias-itens",0),cats=C.d||[],nome=id=>(cats.find(c=>c.id===id)||{}).nome||"";
  const filtros=`<div class="emp-seg" role="group" aria-label="Filtrar por tipo">${[["","Tudo"],["prato","Pratos"],["produto","Produtos"],["servico","Serviços"]].map(([k,l])=>`<button type="button" class="emp-pill" aria-pressed="${(fl.tipo||"")===k}" data-act="emp:fitem:tipo:${k}">${l}</button>`).join("")}</div>
  <div class="emp-seg" role="group" aria-label="Filtrar por situação">${[["","Todos"],["publicado","Publicados"],["rascunho","Rascunhos"],["inativo","Inativos"]].map(([k,l])=>`<button type="button" class="emp-pill" aria-pressed="${(fl.status||"")===k}" data-act="emp:fitem:status:${k}">${l}</button>`).join("")}</div>`;
  let corpo;
  if(L.est==="carregando"&&!L.d)corpo=h.sk(3);else if(L.est==="erro"&&!L.d)corpo=h.erroBox(L,"itens");
  else{const itens=L.d||[];
    if(!itens.length)corpo=h.vazio("dish",fl.q||fl.tipo||fl.status?"Nada encontrado com esses filtros":"Seu cardápio está vazio","Adicione pratos, produtos ou serviços para as pessoas conhecerem o que você oferece.",`<button class="emp-btn pri sm" data-act="emp:sub:item_ed">${eic("plus")} Adicionar item</button>`);
    else{const grupos=new Map();itens.forEach(i=>{const k=nome(i.categoria_id)||"Sem categoria";if(!grupos.has(k))grupos.set(k,[]);grupos.get(k).push(i)});
      corpo=[...grupos].map(([g,ls])=>`${h.cabH(g)}<div class="emp-list">${ls.map(i=>{const s=STATUS_ITEM[i.status]||["",""],img=i.midias&&i.midias[0]?h.imgUrl(i.midias[0]):"";
        return`<button class="emp-li" data-act="emp:sub:item_ed:${i.id}"><span class="emp-av" style="border-radius:10px;width:46px;height:46px">${img?`<img src="${esc(img)}" alt="" loading="lazy">`:eic("dish")}</span><span class="grow"><b>${esc(i.nome||"Sem nome")}</b><small class="mut tnum">${i.preco_promocional_centavos!=null?`<s>${BRL(i.preco_centavos)}</s> ${BRL(i.preco_promocional_centavos)}`:BRL(i.preco_centavos)} · ${TIPO_ITEM[i.tipo]}${i.disponivel?"":" · indisponível"}</small></span>${i.destaque?h.chip("Destaque","acc"):""}${h.chip(s[0],s[1])}</button>`}).join("")}</div>`).join("")}}
  return`${h.cab("Cardápio e produtos",`<button class="emp-ib" data-act="emp:sub:cats" aria-label="Gerenciar categorias">${eic("tag")}</button>`)}<main class="emp-main"><h2 class="emp-title">Pratos, produtos e serviços</h2>
  <div class="emp-fld" style="margin-bottom:10px"><input data-q="item" type="search" aria-label="Buscar item" placeholder="Buscar pelo nome" value="${esc(fl.q||"")}"></div>${filtros}${corpo}
  <button class="emp-btn pri emp-fab" data-act="emp:sub:item_ed">${eic("plus")} Novo item</button></main>`};
A.fitem=a=>{st.fItens={...(st.fItens||{}),[a[0]]:a[1]};PNL.redesenhar()};
let tq=0;document.addEventListener("input",e=>{const t=e.target;if(!t.dataset||t.dataset.q!=="item")return;clearTimeout(tq);tq=setTimeout(()=>{st.fItens={...(st.fItens||{}),q:t.value.trim()};PNL.redesenhar();const i=document.querySelector('[data-q="item"]');if(i){i.focus();i.setSelectionRange(i.value.length,i.value.length)}},400)});
const ITEM_NOVO={tipo:"prato",nome:"",descricao:"",categoria_id:"",categoria_gastronomica:"",ingredientes:"",preco:"",promo:"",disponivel:true,destaque:false,status:"rascunho",caracteristicas:[],info_alimentar:[],adicionais:[],midias:[],hd_de:"",hd_ate:"",hd_dias:[]};
function deItem(i){return{_init:1,id:i.id,tipo:i.tipo,nome:i.nome||"",descricao:i.descricao||"",categoria_id:i.categoria_id||"",categoria_gastronomica:i.categoria_gastronomica||"",ingredientes:(i.ingredientes||[]).join(", "),preco:REAIS(i.preco_centavos),promo:REAIS(i.preco_promocional_centavos),
  disponivel:!!i.disponivel,destaque:!!i.destaque,status:i.status,caracteristicas:[...(i.caracteristicas||[])],info_alimentar:[...(i.info_alimentar||[])],adicionais:(i.opcoes_adicionais||[]).map(a=>({nome:a.nome,preco:REAIS(a.preco_centavos)})),midias:[...(i.midias||[])],
  hd_de:(i.horario_disponibilidade||{}).de||"",hd_ate:(i.horario_disponibilidade||{}).ate||"",hd_dias:[...((i.horario_disponibilidade||{}).dias||[])]}}
const DIAS_ABR=[["seg","Seg"],["ter","Ter"],["qua","Qua"],["qui","Qui"],["sex","Sex"],["sab","Sáb"],["dom","Dom"]];
v.sub_item_ed=id=>{
  if(!st.F._init){
    if(id){const L=Object.values(st.cache).filter(c=>c.d&&Array.isArray(c.d)).flatMap(c=>c.d).find(x=>x&&x.id===id&&"preco_centavos" in x);if(L)st.F=deItem(L);else{st.F={_init:0,_load:id};PNL.call(`${PNL.P()}/itens/${id}`).then(r=>{if(r.ok){st.F=deItem(r.j)}else st.F={_init:1,_erro:h.msg(r)};PNL.redesenhar()})}}
    else st.F={...JSON.parse(JSON.stringify(ITEM_NOVO)),_init:1}}
  if(st.F._load&&!st.F._init)return`${h.cab("Item")}<main class="emp-main">${h.sk(2)}</main>`;
  const F=st.F,C=PNL.dado("catsitens",PNL.P()+"/categorias-itens",0),cats=C.d||[];
  if(F._erro)return`${h.cab("Item")}<main class="emp-main">${h.erroBox({status:0,msg:F._erro},"")}</main>`;
  return`${h.cab(F.id?"Editar item":"Novo item")}<main class="emp-main" style="padding-bottom:90px">${h.uploader()}<form class="emp-f" data-emp-form="item" novalidate>
  <div class="emp-fld"><span class="lb">Tipo</span><div class="emp-seg" role="group">${Object.entries(TIPO_ITEM).map(([k,l])=>`<button type="button" class="emp-pill" aria-pressed="${F.tipo===k}" data-act="emp:settipo:${k}">${l}</button>`).join("")}</div></div>
  ${h.fld("nome","Nome",{req:1,max:160})}${h.fld("descricao","Descrição",{tipo:"area",max:1500,rows:4})}
  ${h.fld("categoria_id","Categoria do cardápio",{tipo:"select",opts:[["","Sem categoria"],...cats.map(c=>[c.id,c.nome])],dica:cats.length?"":"Crie categorias (Entradas, Pratos principais, Sobremesas…) no ícone de etiqueta, no alto da lista."})}
  ${F.tipo==="prato"?h.fld("categoria_gastronomica","Estilo ou culinária",{max:60,ph:"Ex.: italiana, hambúrguer, sobremesa",dica:"Ajuda a mostrar seu prato nas tendências de mercado."}):""}
  <div class="emp-2">${h.fld("preco","Preço (R$)",{im:"decimal",ph:"0,00"})}${h.fld("promo","Preço promocional (R$)",{im:"decimal",ph:"opcional"})}</div>
  ${F.tipo!=="servico"?h.fld("ingredientes","Ingredientes",{tipo:"area",rows:2,dica:"Separe por vírgula."}):""}
  <div class="emp-fld"><span class="lb">Informações alimentares</span>${h.chipsSel("info_alimentar",h.CAT.info_alimentar,F.info_alimentar)}<div class="hint">Informadas por você, o estabelecimento. O Turiz não verifica alergênicos: confirme sempre com a equipe.</div></div>
  <div class="emp-fld"><span class="lb">Características</span>${h.chipsSel("caracteristicas",h.CAT.item_caract,F.caracteristicas)}</div>
  <div class="emp-fld"><span class="lb">Fotos (até 8)</span>${h.galeria("midias","item",F.midias,8)}</div>
  <div class="emp-fld"><span class="lb">Opções adicionais</span>${F.adicionais.map((a,i)=>`<div class="emp-2" style="grid-template-columns:1fr 110px 38px;align-items:end"><div class="emp-fld"><input data-f="adicionais.${i}.nome" value="${esc(a.nome)}" placeholder="Ex.: Queijo extra" aria-label="Nome do adicional ${i+1}" maxlength="80"></div><div class="emp-fld"><input data-f="adicionais.${i}.preco" value="${esc(a.preco)}" inputmode="decimal" placeholder="R$" aria-label="Preço do adicional ${i+1}"></div><button type="button" class="emp-ib" data-act="emp:addel:${i}" aria-label="Remover adicional">${eic("close")}</button></div>`).join("")}${F.adicionais.length<20?`<button type="button" class="emp-btn txt sm" style="justify-content:flex-start" data-act="emp:addad">+ Adicionar opção</button>`:""}</div>
  <details class="emp-sec" data-sec="hd" ${(F._abertas||[]).includes("hd")?"open":""}><summary><span class="grow"><b>Horário de disponibilidade</b><small class="mut">Ex.: só no almoço ou só no fim de semana</small></span><span class="chev">${eic("next")}</span></summary><div class="bd"><div class="emp-f" style="padding-top:14px"><div class="emp-2"><div class="emp-fld"><label for="hd-de">Disponível a partir de</label><input id="hd-de" type="time" data-f="hd_de" value="${esc(F.hd_de)}"></div><div class="emp-fld"><label for="hd-ate">Até</label><input id="hd-ate" type="time" data-f="hd_ate" value="${esc(F.hd_ate)}"></div></div>
   <div class="emp-fld"><span class="lb">Dias</span><div class="emp-chips">${DIAS_ABR.map(([k,l])=>`<button type="button" class="emp-pill" aria-pressed="${F.hd_dias.includes(k)}" data-act="emp:hddia:${k}">${l}</button>`).join("")}</div><div class="hint">Sem escolher nada, o item vale todos os dias e o dia todo.</div></div></div></div></details>
  ${h.sw("disponivel","Disponível agora","Desligue para mostrar como indisponível sem apagar",F.disponivel)}${h.sw("destaque","Destacar no perfil","Aparece primeiro na lista",F.destaque)}
  <div class="emp-fld"><span class="lb">Situação</span><div class="emp-seg" role="group">${[["rascunho","Rascunho"],["publicado","Publicado"],["inativo","Inativo"]].map(([k,l])=>`<button type="button" class="emp-pill" aria-pressed="${F.status===k}" data-act="emp:setstatus:${k}">${l}</button>`).join("")}</div><div class="hint">Só itens publicados aparecem para o público${st.e.publica?"":", e só depois que o cadastro da empresa for aprovado"}.</div></div>
  <div class="err" id="item-err" role="alert" style="color:var(--e-bad);font-size:.86rem"></div>
  <div class="emp-acts" style="margin-top:0"><button class="emp-btn pri" type="submit">${F.id?"Salvar alterações":"Salvar item"}</button>
  ${F.id?`<button type="button" class="emp-btn" data-act="emp:dupitem">${eic("copy")} Duplicar</button><button type="button" class="emp-btn dng" data-act="emp:delitem">${eic("trash")} Excluir</button>`:""}</div></form></main>`};
A.settipo=a=>{st.F.tipo=a[0];st.sujo=true;PNL.redesenhar()};A.setstatus=a=>{st.F.status=a[0];st.sujo=true;PNL.redesenhar()};
A.addad=()=>{st.F.adicionais.push({nome:"",preco:""});st.sujo=true;PNL.redesenhar()};A.addel=a=>{st.F.adicionais.splice(Number(a[0]),1);st.sujo=true;PNL.redesenhar()};
A.hddia=a=>{const s=new Set(st.F.hd_dias);s.has(a[0])?s.delete(a[0]):s.add(a[0]);st.F.hd_dias=[...s];st.sujo=true;PNL.redesenhar()};
A.form_item=async f=>{
  const F=st.F,er=document.getElementById("item-err");er.textContent="";
  const preco=PARSE_C(F.preco),promo=PARSE_C(F.promo);
  if(String(F.nome||"").trim().length<2){er.textContent="Informe o nome do item.";return}
  if(Number.isNaN(preco)||Number.isNaN(promo)){er.textContent="Preço inválido. Use números, por exemplo 24,90.";return}
  if(promo!=null&&preco!=null&&promo>=preco){er.textContent="O preço promocional precisa ser menor que o preço normal.";return}
  if(F.status==="publicado"&&F.tipo!=="servico"&&preco==null){er.textContent="Informe o preço para publicar.";return}
  const ads=[];for(const a of F.adicionais){if(!String(a.nome).trim()&&!String(a.preco).trim())continue;const pr=PARSE_C(a.preco);if(!String(a.nome).trim()||pr==null||Number.isNaN(pr)){er.textContent="Cada opção adicional precisa de nome e preço válidos.";return}ads.push({nome:String(a.nome).trim(),preco_centavos:pr})}
  const hd={};if(F.hd_de)hd.de=F.hd_de;if(F.hd_ate)hd.ate=F.hd_ate;if(F.hd_dias.length)hd.dias=F.hd_dias;
  const body={tipo:F.tipo,nome:String(F.nome).trim(),descricao:String(F.descricao||"").trim(),categoria_id:F.categoria_id?Number(F.categoria_id):null,categoria_gastronomica:String(F.categoria_gastronomica||"").trim(),ingredientes:TXT_LISTA(F.ingredientes),
    preco_centavos:preco,preco_promocional_centavos:promo,disponivel:!!F.disponivel,destaque:!!F.destaque,status:F.status,caracteristicas:F.caracteristicas,info_alimentar:F.info_alimentar,opcoes_adicionais:ads,horario_disponibilidade:hd,midia_ids:F.midias.map(m=>m.id)};
  f.querySelector("button[type=submit]").disabled=true;
  const r=F.id?await PNL.call(`${PNL.P()}/itens/${F.id}`,{method:"PATCH",body}):await PNL.call(PNL.P()+"/itens",{method:"POST",body});
  f.querySelector("button[type=submit]").disabled=false;
  if(!r.ok){er.textContent=h.msg(r,"Não foi possível salvar o item.");return}
  st.sujo=false;PNL.limpaCache("itens");PNL.limpaCache("visao");toast(F.id?"Item atualizado":"Item criado");
  st.F={};st.sujo=false;const p=st.pilha.pop();if(p){st.sub=p.sub;st.F=p.F}else st.sub={n:"itens"};PNL.redesenhar();scrollTop0()};
A.dupitem=async()=>{const r=await PNL.call(`${PNL.P()}/itens/${st.F.id}/duplicar`,{method:"POST"});if(!r.ok)return toast(h.msg(r));PNL.limpaCache("itens");toast("Item duplicado como rascunho");st.F=deItem(r.j);st.sujo=false;PNL.redesenhar()};
A.delitem=()=>sheet(`<div class="emp emp-sheet" style="background:transparent;min-height:0"><div class="grab"></div><h2>Excluir este item?</h2><p class="emp-lead" style="margin:8px 0 16px">“${esc(st.F.nome)}” sai do cardápio. Para só tirar do ar por um tempo, marque como inativo.</p><div class="emp-acts" style="margin-top:0"><button class="emp-btn dng" data-act="emp:delitemok">Excluir</button><button class="emp-btn" data-act="close">Cancelar</button></div></div>`);
A.delitemok=async()=>{closeSheet();const r=await PNL.call(`${PNL.P()}/itens/${st.F.id}`,{method:"DELETE"});if(!r.ok)return toast(h.msg(r));PNL.limpaCache("itens");toast("Item excluído");st.sujo=false;PNL.volta()};

/* ---------- categorias do cardápio ---------- */
v.sub_cats=()=>{
  const C=PNL.dado("catsitens",PNL.P()+"/categorias-itens",0),L=C.d||[];
  return`${h.cab("Categorias do cardápio")}<main class="emp-main"><p class="emp-lead">Organize o cardápio em seções, como Entradas, Pratos principais, Bebidas e Sobremesas.</p>
  <form class="emp-f" data-emp-form="cat" style="grid-template-columns:1fr auto;align-items:end;display:grid;gap:10px"><div class="emp-fld"><label for="cat-n">Nova categoria</label><input id="cat-n" data-f="catnome" maxlength="80" value="${esc(st.F.catnome||"")}" required></div><button class="emp-btn pri" type="submit">Adicionar</button></form>
  <div class="err" id="cat-err" role="alert" style="color:var(--e-bad);font-size:.84rem;margin:6px 0"></div>
  ${C.est==="carregando"&&!C.d?h.sk(1):C.est==="erro"&&!C.d?h.erroBox(C,"catsitens"):L.length?`<div class="emp-list" style="margin-top:12px">${L.map(c=>`<div class="emp-li"><span class="grow"><b>${esc(c.nome)}</b></span><button class="emp-ib" data-act="emp:rencat:${c.id}" aria-label="Renomear ${esc(c.nome)}">${eic("edit")}</button><button class="emp-ib" data-act="emp:delcat:${c.id}" aria-label="Excluir ${esc(c.nome)}">${eic("trash")}</button></div>`).join("")}</div>`:h.vazio("tag","Nenhuma categoria ainda","Sem categorias, os itens ficam todos juntos.")}</main>`};
A.form_cat=async f=>{const n=String(st.F.catnome||"").trim(),er=document.getElementById("cat-err");er.textContent="";if(!n)return;
  const r=await PNL.call(PNL.P()+"/categorias-itens",{method:"POST",body:{nome:n,ordem:((PNL.st.cache.catsitens&&PNL.st.cache.catsitens.d)||[]).length}});if(!r.ok){er.textContent=h.msg(r);return}st.F.catnome="";st.sujo=false;PNL.limpaCache("catsitens");PNL.redesenhar()};
A.rencat=a=>{const c=((st.cache.catsitens||{}).d||[]).find(x=>x.id===Number(a[0]));if(!c)return;
  sheet(`<div class="emp emp-sheet" style="background:transparent;min-height:0"><div class="grab"></div><h2>Renomear categoria</h2><form class="emp-f" style="margin-top:12px" data-emp-form="rencat"><div class="emp-fld"><label for="rc-n">Nome</label><input id="rc-n" maxlength="80" value="${esc(c.nome)}" data-id="${c.id}" required></div><div class="err" id="rc-e" role="alert" style="color:var(--e-bad)"></div><button class="emp-btn pri blk" type="submit">Salvar</button></form></div>`)};
A.form_rencat=async f=>{const i=f.querySelector("input"),n=i.value.trim();if(!n)return;const r=await PNL.call(`${PNL.P()}/categorias-itens/${i.dataset.id}`,{method:"PATCH",body:{nome:n}});if(!r.ok){f.querySelector(".err").textContent=h.msg(r);return}closeSheet();PNL.limpaCache("catsitens");PNL.limpaCache("itens");PNL.redesenhar()};
A.delcat=async a=>{const r=await PNL.call(`${PNL.P()}/categorias-itens/${a[0]}`,{method:"DELETE"});if(!r.ok)return toast(h.msg(r));PNL.limpaCache("catsitens");PNL.limpaCache("itens");toast("Categoria excluída. Os itens dela ficaram sem categoria.");PNL.redesenhar()};

/* =====================================================================  PUBLICAÇÕES */
const TIPOS_PUB=[["foto","Foto","image"],["video","Vídeo","play"],["novo_prato","Novo prato","dish"],["novo_produto","Novo produto","tag"],["promocao","Promoção","ticket"],["evento","Evento","calendar"],["novidade","Novidade","star"],["bastidores","Bastidores","eye"],["experiencia","Experiência","users"],["oferta","Oferta","tag"],["comunicado","Comunicado","info"]];
const ST_PUB={rascunho:["Rascunho",""],programada:["Programada","warn"],publicada:["Publicada","ok"]};
const tipoNome=t=>(TIPOS_PUB.find(x=>x[0]===t)||[0,t])[1];
v.pub=()=>{
  if(!h.pode("gerir_publicacoes"))return`<h2 class="emp-title">Publicações</h2>${h.semAcesso()}`;
  const f=st.fPub||"",L=PNL.dado("pubs:"+f,PNL.P()+"/publicacoes"+(f?"?status="+f:""),20000);
  let corpo;
  if(L.est==="carregando"&&!L.d)corpo=h.sk(3);else if(L.est==="erro"&&!L.d)corpo=h.erroBox(L,"pubs");
  else{const ps=L.d||[];
    corpo=!ps.length?h.vazio("pub",f?"Nenhuma publicação aqui":"Você ainda não publicou nada","Compartilhe fotos, novidades, promoções e eventos para as pessoas descobrirem sua empresa no Turiz.",`<button class="emp-btn pri sm" data-act="emp:sub:pub_ed">${eic("plus")} Criar publicação</button>`)
      :`<div class="emp-list">${ps.map(p=>{const s=ST_PUB[p.status]||["",""],img=p.midias&&p.midias[0]?h.imgUrl(p.midias[0]):"";
        return`<button class="emp-li" data-act="emp:sub:pub_ed:${p.id}"><span class="emp-av" style="border-radius:10px;width:50px;height:50px">${img?`<img src="${esc(img)}" alt="" loading="lazy">`:eic("pub")}</span><span class="grow"><b>${esc(p.titulo||tipoNome(p.tipo))}</b><small class="mut">${esc(tipoNome(p.tipo))} · ${p.status==="programada"?"sai em "+esc(DTH(p.programada_para)):p.publicada_em?esc(DTH(p.publicada_em)):"editada "+esc(DTH(p.atualizado_em))}</small></span>${h.chip(s[0],s[1])}</button>`}).join("")}</div>`}
  return`<h2 class="emp-title">Publicações</h2><p class="emp-lead" style="margin-bottom:12px">O que você compartilha com as pessoas que seguem o Turiz.</p>
  ${!st.e.publica?`<div class="emp-banner" role="status">${eic("info")}<div>As publicações ficam salvas, mas só aparecem para o público quando o cadastro da empresa for aprovado.</div></div>`:""}
  <div class="emp-seg" role="group" aria-label="Filtrar publicações">${[["","Todas"],["rascunho","Rascunhos"],["programada","Programadas"],["publicada","Publicadas"]].map(([k,l])=>`<button type="button" class="emp-pill" aria-pressed="${f===k}" data-act="emp:fpub:${k}">${l}</button>`).join("")}</div>${corpo}
  <button class="emp-btn pri emp-fab" data-act="emp:sub:pub_ed">${eic("plus")} Nova publicação</button>`};
A.fpub=a=>{st.fPub=a[0];PNL.redesenhar()};
function dePub(p){return{_init:1,id:p.id,status:p.status,tipo:p.tipo,titulo:p.titulo||"",texto:p.texto||"",video_url:p.video_url||"",item_id:p.item_id||"",cupom_id:p.cupom_id||"",midias:[...(p.midias||[])],quando:p.programada_para?ISO_LOCAL(p.programada_para):""}}
v.sub_pub_ed=id=>{
  if(!st.F._init){
    if(id){st.F={_init:0,_load:id};PNL.call(`${PNL.P()}/publicacoes/${id}`).then(r=>{st.F=r.ok?dePub(r.j):{_init:1,_erro:h.msg(r)};PNL.redesenhar()})}
    else st.F={_init:1,tipo:"novidade",titulo:"",texto:"",video_url:"",item_id:"",cupom_id:"",midias:[],quando:""}}
  if(st.F._load&&!st.F._init)return`${h.cab("Publicação")}<main class="emp-main">${h.sk(2)}</main>`;
  if(st.F._erro)return`${h.cab("Publicação")}<main class="emp-main">${h.erroBox({status:0,msg:st.F._erro},"")}</main>`;
  const F=st.F,itens=PNL.dado("itens:sel",PNL.P()+"/itens",60000),cups=h.pode("gerir_cupons")?PNL.dado("cupons:sel",PNL.P()+"/cupons",60000):{d:[]},publicada=F.status==="publicada";
  const il=itens.d||[],cl=(cups.d||[]).filter(c=>["ativo","agendado","rascunho"].includes(c.estado));
  return`${h.cab(F.id?"Editar publicação":"Nova publicação")}<main class="emp-main" style="padding-bottom:90px">${h.uploader()}<form class="emp-f" data-emp-form="pub" novalidate>
  <div class="emp-fld"><span class="lb">Tipo de publicação</span><div class="emp-chips">${TIPOS_PUB.map(([k,l,i])=>`<button type="button" class="emp-pill" aria-pressed="${F.tipo===k}" data-act="emp:settpub:${k}">${l}</button>`).join("")}</div></div>
  ${h.fld("titulo","Título",{max:160,ph:"Ex.: Chegou o nosso menu de inverno"})}${h.fld("texto","Texto",{tipo:"area",max:3000,rows:5})}
  ${F.tipo==="video"?h.fld("video_url","Endereço do vídeo",{tipo:"url",max:400,ph:"https://",dica:"Link de um vídeo já publicado (YouTube, Instagram…). O Turiz não hospeda vídeos."}):""}
  <div class="emp-fld"><span class="lb">Fotos (até 10)</span>${h.galeria("midias","publicacao",F.midias,10)}</div>
  ${["novo_prato","novo_produto","promocao","oferta"].includes(F.tipo)||il.length?h.fld("item_id","Ligar a um prato ou produto (opcional)",{tipo:"select",opts:[["","Nenhum"],...il.filter(i=>i.status!=="inativo").map(i=>[i.id,i.nome])]}):""}
  ${cl.length?h.fld("cupom_id","Ligar a um cupom (opcional)",{tipo:"select",opts:[["","Nenhum"],...cl.map(c=>[c.id,c.nome])]}):""}
  <div class="emp-fld"><label for="f-quando">Agendar para (opcional)</label><input id="f-quando" type="datetime-local" data-f="quando" value="${esc(F.quando)}"><div class="hint">Deixe em branco para publicar agora ou salvar como rascunho. Horário de Brasília.</div></div>
  <div class="err" id="pub-err" role="alert" style="color:var(--e-bad);font-size:.86rem"></div>
  <div class="emp-acts" style="margin-top:0">
   ${publicada?`<button type="submit" class="emp-btn pri" data-modo="salvar">Salvar alterações</button><button type="button" class="emp-btn" data-act="emp:despub">Tirar do ar</button>`
   :`<button type="submit" class="emp-btn pri" data-modo="publicar">Publicar agora</button><button type="submit" class="emp-btn" data-modo="agendar">Agendar</button><button type="submit" class="emp-btn" data-modo="rascunho">Salvar rascunho</button>`}
   ${F.id?`<button type="button" class="emp-btn dng" data-act="emp:delpub">${eic("trash")} Excluir</button>`:""}</div></form>
  ${F.id&&publicada?`<div id="desemp" style="margin-top:20px">${desempenhoHtml(F.id)}</div>`:""}</main>`};
function desempenhoHtml(id){
  const d=PNL.dado("desemp:"+id,`${PNL.P()}/publicacoes/${id}/desempenho`,20000);
  if(d.est==="carregando"&&!d.d)return h.cabH("Desempenho")+h.sk(1);if(d.est==="erro"&&!d.d)return h.cabH("Desempenho")+h.erroBox(d,"desemp:");
  const x=d.d;return`${h.cabH("Desempenho")}${!x.tem_dados?h.vazio("chart","Sem dados ainda","Os números aparecem quando as pessoas virem e interagirem com a publicação."):`<div class="emp-kpis"><div class="emp-kpi"><small>Visualizações</small><b class="tnum">${N(x.visualizacoes)}</b></div><div class="emp-kpi"><small>Alcance estimado</small><b class="tnum">${N(x.alcance_estimado)}</b></div><div class="emp-kpi"><small>Interações</small><b class="tnum">${N(x.interacoes)}</b><em>${N(x.cliques)} cliques · ${N(x.salvamentos)} salvos · ${N(x.compartilhamentos)} compart.</em></div></div><p class="emp-note">Alcance estimado = aparelhos distintos por dia somados; quem volta em outro dia conta de novo.</p>`}`}
A.settpub=a=>{st.F.tipo=a[0];st.sujo=true;PNL.redesenhar()};
document.addEventListener("click",e=>{const b=e.target.closest&&e.target.closest("form[data-emp-form=pub] button[type=submit]");if(b)st._modoPub=b.dataset.modo});
A.form_pub=async f=>{
  const F=st.F,er=document.getElementById("pub-err"),modo=st._modoPub||(F.status==="publicada"?"salvar":"rascunho");er.textContent="";
  if(!String(F.titulo||"").trim()&&!String(F.texto||"").trim()&&!(F.midias||[]).length){er.textContent="Escreva um título ou texto, ou adicione uma foto.";return}
  if(modo==="agendar"){if(!F.quando){er.textContent="Escolha a data e a hora para agendar.";return}if(new Date(F.quando)<=new Date()){er.textContent="Escolha um horário no futuro.";return}}
  const body={tipo:F.tipo,titulo:String(F.titulo||"").trim(),texto:String(F.texto||"").trim(),midia_ids:F.midias.map(m=>m.id),video_url:F.tipo==="video"?String(F.video_url||"").trim():"",item_id:F.item_id?Number(F.item_id):null,cupom_id:F.cupom_id?Number(F.cupom_id):null};
  f.querySelectorAll("button[type=submit]").forEach(b=>b.disabled=true);
  let r=F.id?await PNL.call(`${PNL.P()}/publicacoes/${F.id}`,{method:"PATCH",body}):await PNL.call(PNL.P()+"/publicacoes",{method:"POST",body});
  if(r.ok&&modo==="publicar")r=await PNL.call(`${PNL.P()}/publicacoes/${r.j.id}/publicar`,{method:"POST"});
  else if(r.ok&&modo==="rascunho"&&F.id&&F.status==="programada")r=await PNL.call(`${PNL.P()}/publicacoes/${F.id}/despublicar`,{method:"POST"});   // programada + "salvar rascunho" = sai da fila
  else if(r.ok&&modo==="agendar")r=await PNL.call(`${PNL.P()}/publicacoes/${r.j.id}/agendar`,{method:"POST",body:{programada_para:new Date(F.quando).toISOString()}});
  f.querySelectorAll("button[type=submit]").forEach(b=>b.disabled=false);
  if(!r.ok){er.textContent=h.msg(r,"Não foi possível salvar a publicação.");return}
  PNL.limpaCache("pubs");PNL.limpaCache("visao");st.sujo=false;
  toast(modo==="publicar"?(st.e.publica?"Publicado":"Publicação salva. Ela aparece ao público depois da aprovação do cadastro."):modo==="agendar"?"Publicação agendada":"Publicação salva");
  st.F={};const p=st.pilha.pop();if(p){st.sub=p.sub;st.F=p.F}else st.sub=null;PNL.redesenhar();scrollTop0()};
A.despub=async()=>{const r=await PNL.call(`${PNL.P()}/publicacoes/${st.F.id}/despublicar`,{method:"POST"});if(!r.ok)return toast(h.msg(r));PNL.limpaCache("pubs");toast("Publicação tirada do ar");st.F=dePub(r.j);PNL.redesenhar()};
A.delpub=()=>sheet(`<div class="emp emp-sheet" style="background:transparent;min-height:0"><div class="grab"></div><h2>Excluir esta publicação?</h2><p class="emp-lead" style="margin:8px 0 16px">Ela sai do app e não poderá ser recuperada.</p><div class="emp-acts" style="margin-top:0"><button class="emp-btn dng" data-act="emp:delpubok">Excluir</button><button class="emp-btn" data-act="close">Cancelar</button></div></div>`);
A.delpubok=async()=>{closeSheet();const r=await PNL.call(`${PNL.P()}/publicacoes/${st.F.id}`,{method:"DELETE"});if(!r.ok)return toast(h.msg(r));PNL.limpaCache("pubs");toast("Publicação excluída");st.sujo=false;PNL.volta()};
})();
