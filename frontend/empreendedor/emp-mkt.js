/* ===== TURIZ EMPREENDEDOR · Marketing (campanhas e indicadores), Cupons e Balcão ===== */
(function(){
const {st,v,A,h,eic}=PNL;
const N=x=>x==null?"—":Number(x).toLocaleString("pt-BR");
const ST_CAMP={rascunho:["Rascunho",""],planejada:["Planejada","acc"],ativa:["Ativa","ok"],pausada:["Pausada","warn"],encerrada:["Encerrada",""]};
const ST_CUPOM={rascunho:["Rascunho",""],agendado:["Agendado","acc"],ativo:["Ativo","ok"],pausado:["Pausado","warn"],encerrado:["Encerrado",""],expirado:["Expirado","bad"],esgotado:["Esgotado","bad"]};
const OBJ={visibilidade:"Mais visibilidade",visualizar_prato:"Mais visualizações de um prato",visitas:"Mais visitas",cupom:"Divulgar um cupom"};
const DTs=i=>{const d=new Date(i);return isNaN(d)?"":d.toLocaleDateString("pt-BR")};
const DTH=i=>h.DTH(i);

/* ---------- aba MARKETING ---------- */
v.mkt=()=>{
  if(!h.pode("gerir_marketing"))return`<h2 class="emp-title">Marketing</h2>${h.semAcesso("Campanhas, cupons e investimento são liberados para proprietários e gerentes. Você ainda pode confirmar cupons no balcão.")}<div class="emp-list" style="margin-top:12px"><button class="emp-li" data-act="emp:sub:balcao"><span class="emp-ico">${eic("ticket")}</span><span class="grow"><b>Balcão de cupons</b><small class="mut">Confirmar o uso de um cupom</small></span>${eic("next")}</button></div>`;
  const q=PNL.periodoQS(),r=PNL.dado("mkt:"+q,PNL.P()+"/marketing/resumo?"+q),C=PNL.dado("campanhas",PNL.P()+"/campanhas",15000),U=PNL.dado("cupons",PNL.P()+"/cupons",15000);
  let resumo;
  if(st.per==="personalizado"&&!(st.de&&st.ate))resumo=h.vazio("calendar","Escolha o período","",`<button class="emp-btn sm pri" data-act="emp:per:personalizado">Escolher datas</button>`);
  else if(r.est==="carregando"&&!r.d)resumo=h.sk(2);else if(r.est==="erro"&&!r.d)resumo=h.erroBox(r,"mkt");
  else{const x=r.d,i=x.indicadores;
    resumo=`${x.aviso?`<div class="emp-banner" role="status">${eic("info")}<div><b>Veiculação paga ainda não disponível</b>${esc(x.aviso)}</div></div>`:""}
    <div class="emp-kpis"><div class="emp-kpi"><small>Valor investido</small><b class="tnum">${h.BRL(i.valor_investido_centavos)}</b><em>${x.veiculacao_disponivel?"No período":"Nada é cobrado hoje"}</em></div>
    <div class="emp-kpi"><small>Campanhas ativas</small><b class="tnum">${N(i.campanhas_ativas)}</b></div>
    <div class="emp-kpi"><small>Impressões de anúncios</small><b class="tnum">${N(i.impressoes)}</b></div>
    <div class="emp-kpi"><small>Visualizações do perfil</small><b class="tnum">${N(i.visualizacoes)}</b></div>
    <div class="emp-kpi"><small>Cliques em anúncios</small><b class="tnum">${N(i.cliques)}</b></div>
    <div class="emp-kpi"><small>Interações</small><b class="tnum">${N(i.interacoes)}</b></div>
    <div class="emp-kpi"><small>Custo por clique</small><b class="tnum">${h.BRL(i.custo_por_clique_centavos)}</b><em>${i.custo_por_clique_centavos==null?"Sem cliques pagos":""}</em></div>
    <div class="emp-kpi"><small>Retorno estimado</small><b>—</b><em>Indisponível</em></div></div><p class="emp-note">${esc(x.retorno_observacao||"")}</p>`}
  const camps=C.d&&C.d.itens||[],cups=U.d||[];
  return`<h2 class="emp-title">Marketing</h2><p class="emp-lead" style="margin-bottom:12px">Cupons para trazer gente ao seu estabelecimento e campanhas para ganhar visibilidade.</p>${h.periodo()}${resumo}
  ${h.cabH("Cupons",`<button class="emp-btn txt sm" data-act="emp:sub:cupom_ed">${eic("plus")} Novo</button>`)}
  ${U.est==="carregando"&&!U.d?h.sk(1):U.est==="erro"&&!U.d?h.erroBox(U,"cupons"):!cups.length?h.vazio("ticket","Nenhum cupom ainda","Crie um cupom para estimular as pessoas a visitar. O uso é confirmado no balcão, o que mede visitas de verdade.",`<button class="emp-btn pri sm" data-act="emp:sub:cupom_ed">${eic("plus")} Criar cupom</button>`)
   :`<div class="emp-list">${cups.map(c=>{const s=ST_CUPOM[c.estado]||["",""],e=c.estatisticas||{};return`<button class="emp-li" data-act="emp:sub:cupom_ed:${c.id}"><span class="emp-ico">${eic("ticket")}</span><span class="grow"><b>${esc(c.nome)}</b><small class="mut tnum">${esc(c.codigo)} · ${c.tipo_desconto==="percentual"?(c.valor_percentual||"?")+"% off":h.BRL(c.valor_fixo_centavos)+" off"} · ${N(e.resgatados)} resgatados · ${N(e.utilizados)} usados</small></span>${h.chip(s[0],s[1])}</button>`}).join("")}</div>`}
  <div class="emp-acts"><button class="emp-btn" data-act="emp:sub:balcao">${eic("check")} Balcão: confirmar cupom</button></div>
  ${h.cabH("Campanhas",`<button class="emp-btn txt sm" data-act="emp:sub:camp_ed">${eic("plus")} Nova</button>`)}
  ${C.est==="carregando"&&!C.d?h.sk(1):C.est==="erro"&&!C.d?h.erroBox(C,"campanhas"):!camps.length?h.vazio("mkt","Nenhuma campanha","Planeje uma campanha agora. Ela só começa a rodar quando a veiculação paga do Turiz for liberada, e nada é cobrado até lá.",`<button class="emp-btn pri sm" data-act="emp:sub:camp_ed">${eic("plus")} Planejar campanha</button>`)
   :`<div class="emp-list">${camps.map(c=>{const s=ST_CAMP[c.status]||["",""];return`<button class="emp-li" data-act="emp:sub:camp_ed:${c.id}"><span class="emp-ico">${eic("mkt")}</span><span class="grow"><b>${esc(c.nome)}</b><small class="mut">${esc(OBJ[c.objetivo]||"")}${c.inicio?` · ${esc(DTs(c.inicio))} a ${esc(DTs(c.fim||c.inicio))}`:""}${c.orcamento_centavos?" · "+h.BRL(c.orcamento_centavos):""}</small></span>${h.chip(s[0],s[1])}</button>`}).join("")}</div>`}
  <p class="emp-note">Prontos para o futuro: quando a veiculação paga existir, as campanhas planejadas poderão ser ativadas aqui. Nenhum valor é cobrado e nenhum anúncio é exibido hoje.</p>`};

/* ---------- campanha ---------- */
function deCamp(c){return{_init:1,id:c.id,status:c.status,nome:c.nome||"",objetivo:c.objetivo||"visibilidade",item_id:c.item_id||"",titulo:c.titulo||"",texto:c.texto||"",midias:[...(c.midias||[])],inicio:c.inicio||"",fim:c.fim||"",orc:h.REAIS(c.orcamento_centavos)}}
v.sub_camp_ed=id=>{
  if(!st.F._init){
    if(id){const c=((st.cache.campanhas||{}).d||{}).itens;const x=c&&c.find(k=>k.id===id);if(x)st.F=deCamp(x);else{st.F={_load:id};PNL.call(`${PNL.P()}/campanhas/${id}`).then(r=>{st.F=r.ok?deCamp(r.j):{_init:1,_erro:h.msg(r)};PNL.redesenhar()})}}
    else st.F={_init:1,nome:"",objetivo:"visibilidade",item_id:"",titulo:"",texto:"",midias:[],inicio:"",fim:"",orc:"",status:"rascunho"}}
  if(st.F._load&&!st.F._init)return`${h.cab("Campanha")}<main class="emp-main">${h.sk(2)}</main>`;
  if(st.F._erro)return`${h.cab("Campanha")}<main class="emp-main">${h.erroBox({status:0,msg:st.F._erro},"")}</main>`;
  const F=st.F,it=h.pode("gerir_itens")?PNL.dado("itens:sel",PNL.P()+"/itens",60000):{d:[]},enc=F.status==="encerrada",disp=((st.cache.campanhas||{}).d||{}).veiculacao_disponivel;
  return`${h.cab(F.id?"Editar campanha":"Nova campanha")}<main class="emp-main" style="padding-bottom:90px">${h.uploader()}
  <div class="emp-banner" role="note">${eic("info")}<div>${disp?"A campanha roda quando você ativar.":"Hoje você pode planejar a campanha. Ela só começa a rodar quando a veiculação paga do Turiz for liberada, e nada é cobrado até lá."}</div></div>
  <form class="emp-f" data-emp-form="camp" novalidate>${h.fld("nome","Nome da campanha",{req:1,max:160})}
  ${h.fld("objetivo","Objetivo",{tipo:"select",opts:Object.entries(OBJ),dica:"",})}
  ${F.objetivo==="visualizar_prato"?h.fld("item_id","Prato ou produto",{tipo:"select",opts:[["","Escolha…"],...(it.d||[]).filter(i=>i.status==="publicado").map(i=>[i.id,i.nome])],dica:"Só itens publicados."}):""}
  ${h.fld("titulo","Título do anúncio",{max:160})}${h.fld("texto","Texto do anúncio",{tipo:"area",max:1000,rows:4})}
  <div class="emp-fld"><span class="lb">Imagens (até 6)</span>${h.galeria("midias","publicacao",F.midias,6)}</div>
  <div class="emp-2">${h.fld("inicio","Início",{tipo:"date"})}${h.fld("fim","Fim",{tipo:"date"})}</div>
  ${h.fld("orc","Orçamento total (R$)",{im:"decimal",ph:"0,00",dica:"Limite planejado. Nada é cobrado enquanto a veiculação não existir."})}
  <div class="err" id="camp-err" role="alert" style="color:var(--e-bad);font-size:.86rem"></div>
  ${enc?`<p class="emp-note">Campanha encerrada: não pode mais ser editada.</p>`:`<div class="emp-acts" style="margin-top:0"><button class="emp-btn pri" type="submit" data-modo="salvar">Salvar</button>${["rascunho"].includes(F.status)&&F.id?`<button class="emp-btn" type="submit" data-modo="planejar">Marcar como planejada</button>`:""}</div>`}
  ${F.id?`<div class="emp-acts" style="margin-top:0">${F.status==="planejada"&&disp?`<button type="button" class="emp-btn" data-act="emp:campacao:ativar">${eic("play")} Ativar</button>`:""}${F.status==="ativa"?`<button type="button" class="emp-btn" data-act="emp:campacao:pausar">${eic("pause")} Pausar</button>`:""}${F.status==="pausada"&&disp?`<button type="button" class="emp-btn" data-act="emp:campacao:ativar">${eic("play")} Retomar</button>`:""}${enc?"":`<button type="button" class="emp-btn" data-act="emp:campacao:encerrar">Encerrar</button>`}<button type="button" class="emp-btn dng" data-act="emp:campacao:excluir">${eic("trash")} Excluir</button></div>`:""}</form></main>`};
document.addEventListener("click",e=>{const b=e.target.closest&&e.target.closest("form[data-emp-form=camp] button[type=submit]");if(b)st._modoCamp=b.dataset.modo});
A.form_camp=async f=>{
  const F=st.F,er=document.getElementById("camp-err"),modo=st._modoCamp||"salvar";er.textContent="";
  if(String(F.nome||"").trim().length<2){er.textContent="Informe o nome da campanha.";return}
  const orc=h.PARSE_C(F.orc);if(Number.isNaN(orc)){er.textContent="Orçamento inválido.";return}
  if(F.inicio&&F.fim&&F.fim<F.inicio){er.textContent="A data final precisa ser depois da inicial.";return}
  const body={nome:String(F.nome).trim(),objetivo:F.objetivo,item_id:F.objetivo==="visualizar_prato"&&F.item_id?Number(F.item_id):null,titulo:String(F.titulo||"").trim(),texto:String(F.texto||"").trim(),midia_ids:F.midias.map(m=>m.id),inicio:F.inicio?String(F.inicio).slice(0,10):null,fim:F.fim?String(F.fim).slice(0,10):null,orcamento_centavos:orc};
  f.querySelectorAll("button[type=submit]").forEach(b=>b.disabled=true);
  let r=F.id?await PNL.call(`${PNL.P()}/campanhas/${F.id}`,{method:"PATCH",body}):await PNL.call(PNL.P()+"/campanhas",{method:"POST",body});
  if(r.ok&&modo==="planejar")r=await PNL.call(`${PNL.P()}/campanhas/${r.j.id}/planejar`,{method:"POST"});
  f.querySelectorAll("button[type=submit]").forEach(b=>b.disabled=false);
  if(!r.ok){er.textContent=h.msg(r,"Não foi possível salvar a campanha.");return}
  PNL.limpaCache("campanhas");PNL.limpaCache("mkt");st.sujo=false;toast(modo==="planejar"?"Campanha planejada":"Campanha salva");st.F={};const p=st.pilha.pop();if(p){st.sub=p.sub;st.F=p.F}else st.sub=null;PNL.redesenhar();scrollTop0()};
A.campacao=async a=>{
  const id=st.F.id,ac=a[0];
  if(ac==="excluir"){const r=await PNL.call(`${PNL.P()}/campanhas/${id}`,{method:"DELETE"});if(!r.ok)return toast(h.msg(r));PNL.limpaCache("campanhas");PNL.limpaCache("mkt");toast("Campanha excluída");st.sujo=false;return PNL.volta()}
  const r=await PNL.call(`${PNL.P()}/campanhas/${id}/${ac}`,{method:"POST"});if(!r.ok)return toast(h.msg(r));
  PNL.limpaCache("campanhas");PNL.limpaCache("mkt");st.F=deCamp(r.j);toast(ac==="encerrar"?"Campanha encerrada":ac==="pausar"?"Campanha pausada":"Campanha ativada");PNL.redesenhar()};

/* ---------- cupom ---------- */
const dtl=h.ISO_LOCAL;
function deCupom(c){return{_init:1,id:c.id,estado:c.estado,status:c.status,est:c.estatisticas||null,nome:c.nome||"",codigo:c.codigo||"",descricao:c.descricao||"",tipo_desconto:c.tipo_desconto||"percentual",valor_percentual:c.valor_percentual||"",valor_fixo:h.REAIS(c.valor_fixo_centavos),
  item_id:c.item_id||"",inicio:dtl(c.inicio),fim:dtl(c.fim),quantidade_total:c.quantidade_total||"",limite_por_pessoa:c.limite_por_pessoa||1,condicoes:c.condicoes||"",valor_minimo:h.REAIS(c.valor_minimo_centavos)}}
function corpoCupom(F){
  const fx=h.PARSE_C(F.valor_fixo),mn=h.PARSE_C(F.valor_minimo);
  return{nome:String(F.nome||"").trim(),codigo:String(F.codigo||"").trim().toUpperCase().replace(/\s/g,"")||undefined,descricao:String(F.descricao||"").trim(),tipo_desconto:F.tipo_desconto,
    valor_percentual:F.tipo_desconto==="percentual"&&F.valor_percentual?Number(F.valor_percentual):null,valor_fixo_centavos:F.tipo_desconto==="fixo"?fx:null,item_id:F.item_id?Number(F.item_id):null,
    inicio:F.inicio?new Date(F.inicio).toISOString():null,fim:F.fim?new Date(F.fim).toISOString():null,quantidade_total:F.quantidade_total?Number(F.quantidade_total):null,limite_por_pessoa:Number(F.limite_por_pessoa||1),
    condicoes:String(F.condicoes||"").trim(),valor_minimo_centavos:mn}}
v.sub_cupom_ed=id=>{
  if(!h.pode("gerir_cupons"))return`${h.cab("Cupom")}<main class="emp-main">${h.semAcesso()}</main>`;
  if(!st.F._init){
    if(id){st.F={_load:id};PNL.call(`${PNL.P()}/cupons/${id}`).then(r=>{if(r.ok){st.F=deCupom(r.j);st.F._orig=JSON.stringify(corpoCupom(st.F))}else st.F={_init:1,_erro:h.msg(r)};PNL.redesenhar()})}
    else st.F={_init:1,nome:"",codigo:"",descricao:"",tipo_desconto:"percentual",valor_percentual:"10",valor_fixo:"",item_id:"",inicio:"",fim:"",quantidade_total:"",limite_por_pessoa:1,condicoes:"",valor_minimo:"",estado:"rascunho",status:"rascunho"}}
  if(st.F._load&&!st.F._init)return`${h.cab("Cupom")}<main class="emp-main">${h.sk(2)}</main>`;
  if(st.F._erro)return`${h.cab("Cupom")}<main class="emp-main">${h.erroBox({status:0,msg:st.F._erro},"")}</main>`;
  const F=st.F,it=PNL.dado("itens:sel",PNL.P()+"/itens",60000),e=F.est,s=ST_CUPOM[F.estado]||["",""],enc=F.status==="encerrado",resgatado=e&&e.resgatados>0;
  return`${h.cab(F.id?"Editar cupom":"Novo cupom")}<main class="emp-main" style="padding-bottom:90px">
  ${F.id?`<div class="emp-card" style="margin-bottom:14px"><div style="display:flex;justify-content:space-between;align-items:center"><b>Situação</b>${h.chip(s[0],s[1])}</div>
   ${e?`<div class="emp-kpis" style="margin-top:12px"><div class="emp-kpi"><small>Visualizações</small><b class="tnum">${N(e.visualizados)}</b></div><div class="emp-kpi"><small>Resgatados</small><b class="tnum">${N(e.resgatados)}</b><em>${e.taxa_resgate==null?"":e.taxa_resgate.toLocaleString("pt-BR")+"% de quem viu"}</em></div><div class="emp-kpi"><small>Utilizados</small><b class="tnum">${N(e.utilizados)}</b><em>${e.taxa_uso==null?"":e.taxa_uso.toLocaleString("pt-BR")+"% dos resgatados"}</em></div></div>${e.restantes!=null?`<p class="emp-note">Restam ${N(e.restantes)} de ${N(F.quantidade_total)}.</p>`:""}<p class="emp-note"><b>Resgatado</b> = a pessoa pegou o cupom no app. <b>Utilizado</b> = você confirmou o código no balcão.</p>`:""}</div>`:""}
  ${resgatado?`<div class="emp-banner" role="note">${eic("lock")}<div>Este cupom já foi resgatado, então desconto, item, valor mínimo e código não podem mais mudar. Para mudar isso, encerre-o e crie outro.</div></div>`:""}
  <form class="emp-f" data-emp-form="cupom" novalidate>${h.fld("nome","Nome do cupom",{req:1,max:120,ph:"Ex.: 10% de desconto no jantar"})}
  ${h.fld("descricao","Descrição",{tipo:"area",max:600,rows:3})}
  <div class="emp-fld"><span class="lb">Tipo de desconto</span><div class="emp-seg" role="group">${[["percentual","Percentual (%)"],["fixo","Valor fixo (R$)"]].map(([k,l])=>`<button type="button" class="emp-pill" aria-pressed="${F.tipo_desconto===k}" ${resgatado?"disabled":""} data-act="emp:tdesc:${k}">${l}</button>`).join("")}</div></div>
  ${F.tipo_desconto==="percentual"?h.fld("valor_percentual","Percentual de desconto",{tipo:"number",im:"numeric",ph:"10",dica:"De 1 a 100."}):h.fld("valor_fixo","Valor do desconto (R$)",{im:"decimal",ph:"0,00"})}
  ${h.fld("codigo","Código (opcional)",{max:30,ac:"off",dica:"De 3 a 30 letras, números, _ ou -. Em branco, o Turiz gera um."})}
  ${h.fld("item_id","Vale para um item específico? (opcional)",{tipo:"select",opts:[["","Todo o cardápio"],...(it.d||[]).filter(i=>i.status==="publicado").map(i=>[i.id,i.nome])]})}
  <div class="emp-2">${h.fld("inicio","Começa em",{tipo:"datetime-local"})}${h.fld("fim","Termina em",{tipo:"datetime-local"})}</div>
  <div class="emp-2">${h.fld("quantidade_total","Quantidade total",{tipo:"number",im:"numeric",ph:"Sem limite"})}${h.fld("limite_por_pessoa","Limite por pessoa",{tipo:"number",im:"numeric"})}</div>
  ${h.fld("valor_minimo","Valor mínimo da compra (R$, opcional)",{im:"decimal",ph:"0,00"})}
  ${h.fld("condicoes","Condições de uso",{tipo:"area",max:600,rows:3,ph:"Ex.: válido de segunda a quinta, não cumulativo."})}
  <div class="err" id="cupom-err" role="alert" style="color:var(--e-bad);font-size:.86rem"></div>
  ${enc?`<p class="emp-note">Cupom encerrado: não pode mais ser editado.</p>`:`<div class="emp-acts" style="margin-top:0"><button class="emp-btn pri" type="submit" data-modo="salvar">Salvar</button>${!F.id||F.status==="rascunho"?`<button class="emp-btn" type="submit" data-modo="ativar">Salvar e ativar</button>`:""}</div>`}
  ${F.id?`<div class="emp-acts" style="margin-top:0">${F.status==="pausado"?`<button type="button" class="emp-btn" data-act="emp:cupacao:ativar">${eic("play")} Reativar</button>`:""}${F.status==="ativo"?`<button type="button" class="emp-btn" data-act="emp:cupacao:pausar">${eic("pause")} Pausar</button>`:""}${enc?"":`<button type="button" class="emp-btn" data-act="emp:cupacao:encerrar">Encerrar</button>`}<button type="button" class="emp-btn dng" data-act="emp:cupacao:excluir">${eic("trash")} Excluir</button></div>`:""}
  ${!st.e.publica?`<p class="emp-note">O cupom só pode ser ativado quando o perfil da empresa estiver aprovado e visível.</p>`:""}</form></main>`};
A.tdesc=a=>{st.F.tipo_desconto=a[0];st.sujo=true;PNL.redesenhar()};
document.addEventListener("click",e=>{const b=e.target.closest&&e.target.closest("form[data-emp-form=cupom] button[type=submit]");if(b)st._modoCupom=b.dataset.modo});
A.form_cupom=async f=>{
  const F=st.F,er=document.getElementById("cupom-err"),modo=st._modoCupom||"salvar";er.textContent="";
  if(String(F.nome||"").trim().length<2){er.textContent="Informe o nome do cupom.";return}
  if(F.tipo_desconto==="percentual"&&(!F.valor_percentual||Number(F.valor_percentual)<1||Number(F.valor_percentual)>100)){er.textContent="Informe um percentual entre 1 e 100.";return}
  if(F.tipo_desconto==="fixo"){const x=h.PARSE_C(F.valor_fixo);if(!x||Number.isNaN(x)){er.textContent="Informe o valor do desconto.";return}}
  if(Number.isNaN(h.PARSE_C(F.valor_minimo))){er.textContent="Valor mínimo inválido.";return}
  if(F.inicio&&F.fim&&new Date(F.fim)<=new Date(F.inicio)){er.textContent="A data final precisa ser depois da inicial.";return}
  let body=corpoCupom(F);
  if(F.id&&F._orig){const o=JSON.parse(F._orig),n=JSON.parse(JSON.stringify(body));body={};Object.keys(n).forEach(k=>{if(JSON.stringify(n[k])!==JSON.stringify(o[k]))body[k]=n[k]===undefined?null:n[k]})}   // só o que mudou (o servidor trava termos já resgatados)
  else if(!F.id){Object.keys(body).forEach(k=>{if(body[k]===undefined)delete body[k]})}
  f.querySelectorAll("button[type=submit]").forEach(b=>b.disabled=true);
  let r=F.id?(Object.keys(body).length?await PNL.call(`${PNL.P()}/cupons/${F.id}`,{method:"PATCH",body}):{ok:true,j:{id:F.id}}):await PNL.call(PNL.P()+"/cupons",{method:"POST",body});
  if(r.ok&&modo==="ativar")r=await PNL.call(`${PNL.P()}/cupons/${r.j.id}/ativar`,{method:"POST"});
  f.querySelectorAll("button[type=submit]").forEach(b=>b.disabled=false);
  if(!r.ok){er.textContent=h.msg(r,"Não foi possível salvar o cupom.");return}
  PNL.limpaCache("cupons");PNL.limpaCache("mkt");PNL.limpaCache("visao");st.sujo=false;toast(modo==="ativar"?"Cupom ativado":"Cupom salvo");st.F={};const p=st.pilha.pop();if(p){st.sub=p.sub;st.F=p.F}else st.sub=null;PNL.redesenhar();scrollTop0()};
A.cupacao=async a=>{
  const id=st.F.id,ac=a[0];
  if(ac==="excluir"){const r=await PNL.call(`${PNL.P()}/cupons/${id}`,{method:"DELETE"});if(!r.ok)return toast(h.msg(r));PNL.limpaCache("cupons");PNL.limpaCache("mkt");toast("Cupom excluído");st.sujo=false;return PNL.volta()}
  const r=await PNL.call(`${PNL.P()}/cupons/${id}/${ac}`,{method:"POST"});if(!r.ok)return toast(h.msg(r));
  PNL.limpaCache("cupons");PNL.limpaCache("mkt");const full=await PNL.call(`${PNL.P()}/cupons/${id}`);st.F=full.ok?deCupom(full.j):st.F;if(full.ok)st.F._orig=JSON.stringify(corpoCupom(st.F));
  toast(ac==="encerrar"?"Cupom encerrado":ac==="pausar"?"Cupom pausado":"Cupom ativado");PNL.redesenhar()};

/* ---------- balcão: confirmar o uso de um cupom ---------- */
v.sub_balcao=()=>{
  if(!h.pode("confirmar_cupom"))return`${h.cab("Balcão de cupons")}<main class="emp-main">${h.semAcesso()}</main>`;
  const r=st.balcao;
  return`${h.cab("Balcão de cupons")}<main class="emp-main"><h2 class="emp-title">Confirmar cupom</h2><p class="emp-lead">Quando alguém mostrar o código de um cupom, digite-o aqui depois de dar o desconto. Só assim o cupom conta como <b>utilizado</b> e a visita é <b>confirmada</b>.</p>
  <form class="emp-f" data-emp-form="balcao"><div class="emp-fld"><label for="bc-c">Código do cliente</label><input id="bc-c" data-f="bc_codigo" value="${esc(st.F.bc_codigo||"")}" maxlength="12" autocomplete="off" autocapitalize="characters" spellcheck="false" style="font-family:ui-monospace,Menlo,monospace;letter-spacing:.08em;font-size:1.1rem;text-transform:uppercase" required></div>
  ${h.fld("bc_valor","Valor da compra (R$, se o cupom tiver mínimo)",{im:"decimal",ph:"0,00"})}
  <button class="emp-btn pri blk" type="submit">Confirmar uso</button></form>
  <div aria-live="polite" style="margin-top:14px">${r?(r.ok?`<div class="emp-banner ok" role="status">${eic("check")}<div><b>Cupom confirmado</b>${esc(r.nome)}${r.descricao?" — "+esc(r.descricao):""}. Lembre-se de aplicar o desconto.</div></div>`:`<div class="emp-banner bad" role="alert">${eic("alert")}<div>${esc(r.msg)}</div></div>`):""}</div>
  <div class="emp-banner" style="margin-top:18px">${eic("shield")}<div><b>Privacidade</b>Você vê só o cupom e a confirmação. O Turiz não mostra quem é o cliente nem guarda a localização dele.</div></div></main>`};
A.form_balcao=async f=>{
  const F=st.F,cod=String(F.bc_codigo||"").toUpperCase().replace(/\s/g,"");
  if(cod.length<4){st.balcao={ok:false,msg:"Digite o código completo."};return PNL.redesenhar()}
  const valor=h.PARSE_C(F.bc_valor);if(Number.isNaN(valor)){st.balcao={ok:false,msg:"Valor da compra inválido."};return PNL.redesenhar()}
  const body={codigo:cod};if(valor!=null)body.valor_compra_centavos=valor;
  f.querySelector("button[type=submit]").disabled=true;const r=await PNL.call(PNL.P()+"/cupons-uso",{method:"POST",body});
  if(r.ok){st.balcao={ok:true,nome:r.j.cupom.nome,descricao:r.j.cupom.descricao};st.F={};st.sujo=false;PNL.limpaCache("cupons");PNL.limpaCache("visao");PNL.limpaCache("mkt")}else st.balcao={ok:false,msg:h.msg(r,"Não foi possível confirmar.")};
  PNL.redesenhar()};
})();
