/* ===== TURIZ EMPREENDEDOR · Minha empresa (cadastro, imagens, horários, verificação, vínculo, equipe) ===== */
(function(){
const {st,v,A,h,eic}=PNL;
/* espelho das permissões do servidor, só para esconder botões; quem decide é sempre a API */
const PERM={dono:["ver_empresa","ver_metricas","ver_mercado","editar_empresa","gerir_itens","gerir_publicacoes","gerir_cupons","confirmar_cupom","gerir_marketing","gerir_membros","gerir_config","verificacao","excluir_empresa"],
  gerente:["ver_empresa","ver_metricas","ver_mercado","editar_empresa","gerir_itens","gerir_publicacoes","gerir_cupons","confirmar_cupom","gerir_marketing","gerir_config","verificacao"],
  colaborador:["ver_empresa","ver_metricas","gerir_itens","gerir_publicacoes","confirmar_cupom"]};
h.pode=p=>!!st.e&&(PERM[st.e.papel]||[]).includes(p);
h.semAcesso=(t)=>h.vazio("lock","Sem permissão",t||"Seu papel nesta empresa não permite esta área. Fale com o proprietário.");
const DIAS=[["seg","Segunda"],["ter","Terça"],["qua","Quarta"],["qui","Quinta"],["sex","Sexta"],["sab","Sábado"],["dom","Domingo"]];
const CATS=[["restaurante","Restaurante"],["bar","Bar"],["padaria","Padaria"],["doceria","Doceria"],["cafeteria","Cafeteria"],["lanchonete","Lanchonete"],["pizzaria","Pizzaria"],["hamburgueria","Hamburgueria"],["japonesa","Japonesa"],["sorveteria","Sorveteria"],["hortifruti","Hortifrúti"],["loja","Loja"],["servico","Serviço"],["outro","Outro"]];
const UFS=["AC","AL","AP","AM","BA","CE","DF","ES","GO","MA","MT","MS","MG","PA","PB","PR","PE","PI","RJ","RN","RS","RO","RR","SC","SP","SE","TO"];
async function comReauth(fn){const r=await fn();if(r&&r.reauth){PNL.pedirSenha(()=>comReauth(fn));return null}return r}
h.comReauth=comReauth;

/* ---------- aba EMPRESA ---------- */
const ITENS_CHECK=[["nome_comercial","Nome comercial"],["categoria","Categoria"],["descricao","Descrição"],["identificacao","Identificação da empresa"],["endereco","Endereço completo"],["contato","Contato"],["horarios","Horários"],["logo","Logotipo"]];
v.empresa=()=>{
  const e=st.e,pend=new Set((e.pendencias||[]).map(p=>p.campo)),feitos=ITENS_CHECK.length-pend.size,pct=Math.round(feitos*100/ITENS_CHECK.length);
  const sc=h.statusEmp(e),sv=h.statusVer(e.status_verificacao),podeEd=h.pode("editar_empresa"),editavel=["rascunho","recusado"].includes(e.status_cadastro);
  const logo=e.logo?h.imgUrl(e.logo):"";
  const linha=(ic,t,sub,acao,chip)=>`<button class="emp-li" data-act="${acao}"><span class="emp-ico">${eic(ic)}</span><span class="grow"><b>${t}</b>${sub?`<small class="mut">${sub}</small>`:""}</span>${chip||""}${eic("next")}</button>`;
  return`<h2 class="emp-title">Minha empresa</h2><p class="emp-lead" style="margin-bottom:14px">Cadastro, fotos, horários e verificação.</p>
  <div class="emp-card"><div style="display:flex;gap:14px;align-items:center"><span class="emp-av" style="width:56px;height:56px;border-radius:14px;font-size:1.3rem">${logo?`<img src="${esc(logo)}" alt="">`:esc((e.nome_comercial||"?").slice(0,1).toUpperCase())}</span>
  <div style="min-width:0"><b style="font-family:var(--e-disp);font-size:1.1rem;display:block;overflow:hidden;text-overflow:ellipsis">${esc(e.nome_comercial)}</b><small class="mut">${esc(h.catNome(e.categoria))}${e.bairro?" · "+esc(e.bairro):""}</small><div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">${h.chip(sc[0],sc[1])}${h.chip(sv[0],sv[1])}${e.pausada?h.chip("Pausada","warn"):""}${e.publica?h.chip("Visível no app","acc"):""}</div></div></div></div>
  ${e.status_cadastro==="recusado"?`<div class="emp-banner bad" style="margin-top:12px" role="status">${eic("alert")}<div><b>Solicitação recusada</b>${esc(e.motivo_decisao||"Revise os dados e envie novamente.")}</div></div>`:""}
  ${e.status_cadastro==="enviado"?`<div class="emp-banner" style="margin-top:12px" role="status">${eic("clock")}<div><b>Em análise</b>Você recebe um aviso aqui assim que o cadastro for avaliado. Se precisar corrigir algo, edite abaixo: ele volta a ser análise quando você enviar de novo.</div></div>`:""}
  ${e.status_cadastro==="aprovado"&&e.status_verificacao==="necessita_atualizacao"?`<div class="emp-banner warn" style="margin-top:12px" role="status">${eic("alert")}<div><b>A verificação precisa ser refeita</b>Dados de identificação mudaram. Envie os documentos de novo para recuperar o selo.<br><button class="emp-btn sm" data-act="emp:sub:verif">Abrir verificação</button></div></div>`:""}
  ${editavel?`${h.cabH("Para enviar à análise")}<div class="emp-card"><div style="display:flex;justify-content:space-between;font-size:.86rem"><b>${feitos} de ${ITENS_CHECK.length} itens</b><span class="mut tnum">${pct}%</span></div><div class="emp-prog" role="progressbar" aria-label="Cadastro completo" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"><i style="width:${pct}%"></i></div>
  <ul class="emp-check">${ITENS_CHECK.map(([k,l])=>`<li class="${pend.has(k)?"":"done"}">${eic(pend.has(k)?"clock":"check")}<span>${l}</span></li>`).join("")}</ul>
  ${podeEd?`<div class="emp-acts"><button class="emp-btn" data-act="emp:sub:cad">${eic("edit")} Continuar cadastro</button><button class="emp-btn pri" data-act="emp:enviar" ${pend.size?"disabled":""}>${eic("send")} Enviar para análise</button></div>${pend.size?`<p class="emp-note">Complete todos os itens para liberar o envio.</p>`:""}`:`<p class="emp-note">Só o proprietário ou um gerente pode editar o cadastro.</p>`}</div>`:""}
  ${h.cabH("Cadastro")}<div class="emp-list">
   ${linha("empresa","Dados da empresa","Nome, categoria, descrição e identificação","emp:sub:cad:dados")}
   ${linha("image","Fotos","Logotipo, capa e galeria","emp:sub:cad:fotos")}
   ${linha("pin","Endereço","Onde fica a empresa","emp:sub:cad:endereco")}
   ${linha("user","Contato","Telefone, WhatsApp, Instagram e site","emp:sub:cad:contato")}
   ${linha("clock","Horários de funcionamento","","emp:sub:cad:horarios")}
   ${linha("tag","Detalhes e comodidades","Preço, pagamentos, acessibilidade…","emp:sub:cad:detalhes")}</div>
  ${h.cabH("Presença no Turiz")}<div class="emp-list">
   ${linha("dish","Cardápio e produtos","Pratos, produtos e serviços","emp:sub:itens")}
   ${linha("link","Vínculo com o mapa",e.lugar?esc(e.lugar.nome):"Ligue ao lugar já listado no Turiz","emp:sub:vinculo",e.lugar?h.chip("Vinculado","ok"):"")}
   ${linha("eye","Ver como aparece no app","Pré-visualização do perfil","emp:sub:previa")}
   ${linha("shield","Verificação","Selo de empresa verificada","emp:sub:verif",h.chip(sv[0],sv[1]))}</div>
  ${h.cabH("Gerenciar")}<div class="emp-list">
   ${podeEd&&e.status_cadastro==="aprovado"?(e.pausada?`<button class="emp-li" data-act="emp:retomar"><span class="emp-ico">${eic("play")}</span><span class="grow"><b>Reativar empresa</b><small class="mut">Volta a aparecer no app</small></span></button>`:`<button class="emp-li" data-act="emp:pausar"><span class="emp-ico">${eic("pause")}</span><span class="grow"><b>Pausar empresa</b><small class="mut">Esconde o perfil do público sem apagar nada</small></span></button>`):""}
   ${h.pode("excluir_empresa")?(e.exclusao_solicitada_em?`<button class="emp-li" data-act="emp:cancelexcl"><span class="emp-ico">${eic("history")}</span><span class="grow"><b>Cancelar exclusão</b><small class="mut">Pedida em ${esc(DTs(e.exclusao_solicitada_em))}</small></span></button>`:`<button class="emp-li" data-act="emp:pedirexcl"><span class="emp-ico" style="color:var(--e-bad)">${eic("trash")}</span><span class="grow"><b style="color:var(--e-bad)">Solicitar exclusão da empresa</b><small class="mut">Some do app agora; dados apagados em 30 dias</small></span></button>`):""}</div>`};
const DTs=i=>{const d=new Date(i);return isNaN(d)?"":d.toLocaleDateString("pt-BR")};
A.enviar=async()=>{const r=await PNL.call(PNL.P()+"/enviar",{method:"POST"});
  if(!r.ok){const d=r.j&&r.j.detail;return toast(h.msg(r,"Não foi possível enviar"))}
  st.e=r.j;st.tCache=Date.now();toast("Cadastro enviado para análise");PNL.limpaCache();PNL.redesenhar()};
A.pausar=async()=>{const r=await PNL.call(PNL.P()+"/pausar",{method:"POST"});if(!r.ok)return toast(h.msg(r));st.e=r.j;toast("Empresa pausada");PNL.redesenhar()};
A.pedirexcl=()=>sheet(`<div class="emp emp-sheet" style="background:transparent;min-height:0"><div class="grab"></div><h2>Excluir esta empresa?</h2>
  <p class="emp-lead" style="margin:8px 0 6px">A empresa <b>${esc(st.e.nome_comercial)}</b> some do app agora. Todos os dados (publicações, cardápio, cupons, imagens e equipe) são apagados de vez em 30 dias.</p><p class="emp-lead" style="margin:0 0 16px">Até lá você pode desistir, em Minha empresa → Cancelar exclusão.</p>
  <div class="emp-acts" style="margin-top:0"><button class="emp-btn dng" data-act="emp:excluir">Solicitar exclusão</button><button class="emp-btn" data-act="close">Manter empresa</button></div></div>`);
A.excluir=async()=>{closeSheet();const r=await comReauth(()=>PNL.call(PNL.P()+"/exclusao",{method:"POST"}));if(!r)return;if(!r.ok)return toast(h.msg(r));st.e=r.j;toast("Exclusão solicitada");PNL.limpaCache();PNL.redesenhar()};

/* ---------- cadastrar nova empresa ---------- */
v.sub_nova=()=>{
  const volta=st.e?"emp:volta":"emp:sair";
  return`${h.cab("Cadastrar empresa","",volta)}<main class="emp-main"><h2 class="emp-title">Vamos começar</h2><p class="emp-lead">Informe o básico. Você completa o resto depois, e a empresa só aparece no Turiz quando o cadastro for aprovado.</p>
  <form class="emp-f" data-emp-form="nova">${h.fld("nome_comercial","Nome comercial",{req:1,max:160,ac:"organization"})}
  ${h.fld("categoria","Categoria",{tipo:"select",opts:[["","Escolha…"],...CATS]})}
  ${h.fld("razao_social","Razão social (opcional agora)",{max:200})}
  ${h.fld("cnpj","CNPJ (opcional agora)",{max:24,im:"numeric",ac:"off",dica:"Usado só para evitar cadastros duplicados. O número não é guardado nem mostrado a ninguém."})}
  <div class="emp-err err" id="nova-err" role="alert" style="color:var(--e-bad);font-size:.86rem"></div>
  <button class="emp-btn pri blk" type="submit">Criar rascunho da empresa</button></form>
  <div class="emp-card" style="margin-top:18px"><b style="font-size:.9rem">Como funciona</b><ol class="mut" style="margin:8px 0 0;padding-left:18px;font-size:.86rem;line-height:1.7"><li>Você cria o cadastro e completa os dados.</li><li>Envia para análise da equipe do Turiz.</li><li>Depois da aprovação, o perfil aparece no app e o painel passa a mostrar os números.</li></ol></div>
  <div class="emp-acts" style="margin-top:14px"><button class="emp-btn txt" data-act="emp:convite">${eic("users")} Recebi um convite para uma empresa</button></div></main>`};
A.form_nova=async f=>{
  const er=document.getElementById("nova-err");er.textContent="";const F=st.F,nome=(F.nome_comercial||"").trim();
  if(nome.length<2){er.textContent="Informe o nome comercial.";return}
  if(!F.categoria){er.textContent="Escolha a categoria.";return}
  const b=f.querySelector("button[type=submit]");b.disabled=true;
  const body={nome_comercial:nome,categoria:F.categoria};if((F.razao_social||"").trim())body.razao_social=F.razao_social.trim();if((F.cnpj||"").trim())body.cnpj=F.cnpj.trim();
  const r=await PNL.call("/empresas",{method:"POST",body});b.disabled=false;
  if(!r.ok){if(r.status===401){st.fase="login";return render()}er.textContent=h.msg(r,"Não foi possível criar a empresa.");return}
  st.e=r.j;st.id=r.j.id;st.mini=null;st.miniEst="idle";st.tCache=Date.now();st.nao_lidas=0;PNL.limpaCache();st.tab="empresa";st.sub=null;st.pilha=[];st.F={};st.sujo=false;toast("Rascunho criado. Complete o cadastro.");render();scrollTop0()};
A.convite=()=>sheet(`<div class="emp emp-sheet" style="background:transparent;min-height:0"><div class="grab"></div><div style="display:flex;justify-content:space-between;align-items:center"><h2>Entrar com convite</h2><button class="emp-ib" data-act="close" aria-label="Fechar">${eic("close")}</button></div>
  <p class="emp-lead" style="margin:6px 0 12px">Cole o código que o proprietário da empresa enviou para você.</p><form class="emp-f" data-emp-form="convite"><div class="emp-fld"><label for="cv-c">Código do convite</label><input id="cv-c" autocomplete="off" autocapitalize="off" spellcheck="false" required><div class="err" id="cv-e" role="alert" style="color:var(--e-bad)"></div></div><button class="emp-btn pri blk" type="submit">Entrar na empresa</button></form></div>`);
A.form_convite=async f=>{const c=f.querySelector("input").value.trim(),er=f.querySelector(".err");er.textContent="";if(c.length<10){er.textContent="Código incompleto.";return}
  const b=f.querySelector("button[type=submit]");b.disabled=true;const r=await PNL.call("/convites/aceitar",{method:"POST",body:{codigo:c}});b.disabled=false;
  if(!r.ok){er.textContent=h.msg(r,"Convite inválido ou expirado.");return}
  closeSheet();toast("Você entrou na empresa");st.mini=null;st.miniEst="idle";st.fase="idle";st.e=null;st.id=r.j.id;PNL.iniciar()};

/* ---------- editor do cadastro ---------- */
function deEmpresa(e){
  const F={_init:1,nome_comercial:e.nome_comercial||"",razao_social:e.razao_social||"",cnpj:"",identificacao_alternativa:e.identificacao_alternativa||"",categoria:e.categoria||"",subcategoria:e.subcategoria||"",descricao:e.descricao||"",
    endereco:e.endereco||"",bairro:e.bairro||"",cidade:e.cidade||"",estado:e.estado||"",cep:e.cep||"",telefone:e.telefone||"",whatsapp:e.whatsapp||"",instagram:e.instagram||"",site:e.site||"",
    faixa_preco:e.faixa_preco||"",pagamentos:[...(e.pagamentos||[])],caracteristicas:[...(e.caracteristicas||[])],acessibilidade:[...(e.acessibilidade||[])],atendimento:[...(e.atendimento||[])],informacoes_adicionais:e.informacoes_adicionais||"",
    logo:e.logo||null,capa:e.capa||null,galeria:[...(e.galeria||[])],hor:{}};
  DIAS.forEach(([d])=>{const fx=(e.horarios||{})[d]||[];F.hor[d]={on:fx.length>0,f:fx.length?fx.map(x=>[...x]):[["11:00","22:00"]]}});
  return F}
const sec=(k,ic,t,sub,corpo)=>`<details class="emp-sec" data-sec="${k}" ${(st.F._abertas||[]).includes(k)?"open":""}><summary><span class="emp-ico">${eic(ic)}</span><span class="grow"><b>${t}</b><small class="mut">${sub}</small></span><span class="chev">${eic("next")}</span></summary><div class="bd"><div class="emp-f" style="padding-top:14px">${corpo}</div></div></details>`;
document.addEventListener("toggle",e=>{const d=e.target;if(!d||!d.dataset||!d.dataset.sec||!st.F||!d.closest||!d.closest(".emp"))return;
  const a=new Set(st.F._abertas||[]);d.open?a.add(d.dataset.sec):a.delete(d.dataset.sec);st.F._abertas=[...a]},true);
v.sub_cad=arg=>{
  const e=st.e;if(!st.F._init){st.F=deEmpresa(e);st.F._abertas=[typeof arg==="string"?arg:"dados"]}
  const F=st.F,podeEd=h.pode("editar_empresa");
  if(!podeEd)return`${h.cab("Cadastro")}<main class="emp-main">${h.semAcesso("Só o proprietário ou um gerente pode editar o cadastro.")}</main>`;
  const hor=DIAS.map(([d,l])=>{const x=F.hor[d];return`<div class="emp-hr"><label><input type="checkbox" ${x.on?"checked":""} data-act="emp:hon:${d}" aria-label="${l} aberto"> ${l.slice(0,3)}</label><div class="tm">${x.on?x.f.map((fx,i)=>`<input type="time" data-f="hor.${d}.f.${i}.0" value="${esc(fx[0])}" aria-label="${l}: abre"> <span class="mut">às</span> <input type="time" data-f="hor.${d}.f.${i}.1" value="${esc(fx[1])}" aria-label="${l}: fecha">${x.f.length>1?` <button type="button" class="emp-ib" style="width:38px;height:38px" data-act="emp:hdel:${d}:${i}" aria-label="Remover faixa">${eic("close")}</button>`:""}`).join("<br>"):`<span class="mut">Fechado</span>`}${x.on&&x.f.length<3?` <button type="button" class="emp-btn txt sm" data-act="emp:hadd:${d}">+ faixa</button>`:""}</div></div>`}).join("");
  return`${h.cab("Cadastro da empresa",`<button class="emp-btn pri sm" form="emp-cad" type="submit">Salvar</button>`)}<main class="emp-main" style="padding-bottom:90px">
  <form id="emp-cad" data-emp-form="cad" novalidate>${h.uploader()}
  ${sec("dados","empresa","Dados da empresa","Nome, categoria, descrição e identificação",
    h.fld("nome_comercial","Nome comercial",{req:1,max:160})+h.fld("categoria","Categoria",{tipo:"select",opts:[["","Escolha…"],...CATS]})+h.fld("subcategoria","Especialidade (opcional)",{max:60,ph:"Ex.: culinária italiana, café especial, cerveja artesanal"})+
    h.fld("descricao","Descrição",{tipo:"area",max:2000,rows:5,dica:"Conte o que torna o lugar especial (pelo menos 20 caracteres)."})+
    h.fld("razao_social","Razão social",{max:200})+
    `<div class="emp-fld"><label for="f-cnpj">CNPJ</label><input id="f-cnpj" data-f="cnpj" inputmode="numeric" autocomplete="off" maxlength="24" placeholder="${e.tem_cnpj?"CNPJ já informado (digite só para trocar)":"00.000.000/0000-00"}"><div class="hint">${e.tem_cnpj?"✓ Informado e validado. ":""}Usado só para evitar duplicidade; o número não é guardado nem exibido. Mudar a identificação refaz a verificação.</div></div>`+
    h.fld("identificacao_alternativa","Outra identificação (se não tiver CNPJ)",{max:200,dica:"Ex.: MEI, inscrição municipal, CPF do responsável não — use apenas um registro empresarial."}))}
  ${sec("fotos","image","Fotos","Logotipo, capa e galeria",
    `<div class="emp-fld"><span class="lb">Logotipo</span>${h.galeria("logo","logo",F.logo?[F.logo]:[],1)}<div class="hint">Quadrado, com fundo liso. Aparece no seu perfil e nos resultados.</div></div>
    <div class="emp-fld"><span class="lb">Foto de capa</span>${h.galeria("capa","capa",F.capa?[F.capa]:[],1)}<div class="hint">Horizontal, de preferência do ambiente ou do prato principal.</div></div>
    <div class="emp-fld"><span class="lb">Galeria (até 12)</span>${h.galeria("galeria","galeria",F.galeria,12)}<div class="hint">Antes de aparecer ao público, as imagens passam por uma conferência rápida. O Turiz remove dados de localização das fotos.</div></div>`)}
  ${sec("endereco","pin","Endereço","Onde fica a empresa",
    h.fld("cep","CEP",{im:"numeric",max:9,ac:"postal-code"})+h.fld("endereco","Rua e número",{max:300,ac:"street-address"})+`<div class="emp-2">${h.fld("bairro","Bairro",{max:120})}${h.fld("cidade","Cidade",{max:120,ac:"address-level2"})}</div>`+
    h.fld("estado","Estado",{tipo:"select",opts:[["","UF"],...UFS.map(u=>[u,u])]}))}
  ${sec("contato","user","Contato","Como as pessoas falam com você",
    h.fld("telefone","Telefone",{tipo:"tel",max:30,ac:"tel"})+h.fld("whatsapp","WhatsApp",{tipo:"tel",max:30})+h.fld("instagram","Instagram",{max:60,ph:"seuperfil",dica:"Só o nome de usuário, sem @."})+h.fld("site","Site",{tipo:"url",max:300,ph:"https://"}))}
  ${sec("horarios","clock","Horários de funcionamento","Dias e faixas de horário",`<div>${hor}</div><div class="emp-acts" style="margin-top:6px"><button type="button" class="emp-btn sm" data-act="emp:hcopy">Copiar horário de segunda para todos os dias abertos</button></div>`)}
  ${sec("detalhes","tag","Detalhes e comodidades","Faixa de preço, pagamentos, acessibilidade",
    h.fld("faixa_preco","Faixa de preço",{tipo:"select",opts:[["","Não informar"],["1","$ · econômico"],["2","$$ · moderado"],["3","$$$ · sofisticado"],["4","$$$$ · alto padrão"]]})+
    `<div class="emp-fld"><span class="lb">Formas de pagamento</span>${h.chipsSel("pagamentos",h.CAT.pagamentos,F.pagamentos)}</div><div class="emp-fld"><span class="lb">Comodidades</span>${h.chipsSel("caracteristicas",h.CAT.caracteristicas,F.caracteristicas)}</div>
    <div class="emp-fld"><span class="lb">Acessibilidade</span>${h.chipsSel("acessibilidade",h.CAT.acessibilidade,F.acessibilidade)}</div><div class="emp-fld"><span class="lb">Tipos de atendimento</span>${h.chipsSel("atendimento",h.CAT.atendimento,F.atendimento)}</div>`+
    h.fld("informacoes_adicionais","Informações adicionais",{tipo:"area",max:1500,rows:4}))}
  <div class="emp-err" id="cad-err" role="alert" style="color:var(--e-bad);font-size:.86rem;margin:6px 0"></div>
  <div class="emp-acts"><button class="emp-btn pri" type="submit">Salvar alterações</button></div>
  ${e.status_cadastro==="aprovado"?`<p class="emp-note">Seu cadastro está aprovado. Alterar nome, razão social, CNPJ ou identificação desfaz o selo de verificada até uma nova conferência.</p>`:""}</form></main>`};
A.hon=a=>{const x=st.F.hor[a[0]];x.on=!x.on;st.sujo=true;PNL.redesenhar()};
A.hadd=a=>{const x=st.F.hor[a[0]];if(x.f.length<3)x.f.push(["18:00","23:00"]);st.sujo=true;PNL.redesenhar()};
A.hdel=a=>{const x=st.F.hor[a[0]];x.f.splice(Number(a[1]),1);st.sujo=true;PNL.redesenhar()};
A.hcopy=()=>{const o=st.F.hor.seg;DIAS.forEach(([d])=>{if(d!=="seg"&&st.F.hor[d].on)st.F.hor[d].f=o.f.map(x=>[...x])});st.sujo=true;toast("Horário copiado");PNL.redesenhar()};
function payloadCad(){
  const F=st.F,o={},txt=["razao_social","identificacao_alternativa","subcategoria","descricao","endereco","bairro","cidade","estado","cep","telefone","whatsapp","instagram","site","informacoes_adicionais"];
  txt.forEach(k=>o[k]=String(F[k]||"").trim());o.nome_comercial=String(F.nome_comercial||"").trim();
  if(F.categoria)o.categoria=F.categoria;if(String(F.cnpj||"").trim())o.cnpj=String(F.cnpj).trim();
  o.faixa_preco=F.faixa_preco?Number(F.faixa_preco):null;
  ["pagamentos","caracteristicas","acessibilidade","atendimento"].forEach(k=>o[k]=F[k]||[]);
  const hr={};DIAS.forEach(([d])=>{const x=F.hor[d];hr[d]=x.on?x.f.filter(f=>f[0]&&f[1]):[]});o.horarios=hr;
  o.logo_midia_id=F.logo?F.logo.id:null;o.capa_midia_id=F.capa?F.capa.id:null;o.galeria=(F.galeria||[]).map(m=>m.id);
  return o}
A.form_cad=async f=>{
  const er=document.getElementById("cad-err");er.textContent="";const F=st.F;
  if(String(F.nome_comercial||"").trim().length<2){er.textContent="Informe o nome comercial.";(st.F._abertas=[...new Set([...(st.F._abertas||[]),"dados"])]);PNL.redesenhar();return}
  for(const d of DIAS){const x=F.hor[d[0]];if(x.on&&x.f.some(p=>p[0]&&p[1]&&p[0]===p[1])){er.textContent=`${d[1]}: o horário de abertura e o de fechamento não podem ser iguais.`;return}}
  document.querySelectorAll("#emp-cad button[type=submit],header.emp-bar button[type=submit]").forEach(b=>b.disabled=true);
  const antes=[st.e.logo,st.e.capa,...(st.e.galeria||[])].filter(Boolean).map(m=>m.id),r=await PNL.call(PNL.P(),{method:"PATCH",body:payloadCad()});
  document.querySelectorAll("#emp-cad button[type=submit],header.emp-bar button[type=submit]").forEach(b=>b.disabled=false);
  if(!r.ok){er.textContent=h.msg(r,"Não foi possível salvar.");return}
  const ficou=new Set([r.j.logo,r.j.capa,...(r.j.galeria||[])].filter(Boolean).map(m=>m.id));
  antes.filter(id=>!ficou.has(id)).forEach(id=>PNL.call(`${PNL.P()}/midias/${id}`,{method:"DELETE"}));       // apaga o arquivo das imagens que saíram
  st.e=r.j;st.tCache=Date.now();st.sujo=false;st.F=deEmpresa(r.j);st.F._abertas=[...(document.querySelectorAll(".emp-sec[open]")||[])].map(d=>d.dataset.sec);PNL.limpaCache();toast("Alterações salvas");PNL.redesenhar()};

/* ---------- vínculo com o lugar do mapa ---------- */
v.sub_vinculo=()=>{
  const e=st.e,r=st.busca,podeEd=h.pode("editar_empresa");
  return`${h.cab("Vínculo com o mapa")}<main class="emp-main"><h2 class="emp-title">Seu lugar no Turiz</h2><p class="emp-lead">O Turiz já lista milhares de restaurantes e bares. Ligue sua empresa ao lugar certo para o perfil completo aparecer na página dele.</p>
  ${e.lugar?`<div class="emp-card"><div style="display:flex;gap:12px;align-items:center"><span class="emp-ico">${eic("pin")}</span><div class="grow" style="min-width:0;flex:1"><b>${esc(e.lugar.nome)}</b><small class="mut" style="display:block">${esc([e.lugar.endereco,e.lugar.bairro].filter(Boolean).join(" · "))}</small></div>${h.chip("Vinculado","ok")}</div>${podeEd?`<div class="emp-acts"><button class="emp-btn dng sm" data-act="emp:desvincular">Desvincular</button></div>`:""}</div>`:""}
  ${podeEd?`<div class="emp-fld" style="margin-top:16px"><label for="busca-l">Buscar o lugar pelo nome</label><input id="busca-l" data-q="lugar" type="search" autocomplete="off" placeholder="Digite pelo menos 2 letras" value="${esc(st.buscaQ||"")}"></div>
  <div id="busca-res" aria-live="polite">${buscaHtml()}</div>
  <p class="emp-note">${e.status_cadastro==="aprovado"?"Atenção: trocar o lugar de uma empresa aprovada exige uma nova análise.":"O vínculo é conferido na análise do cadastro."} Se o seu lugar não aparece na busca, você pode seguir sem vínculo.</p>`:h.semAcesso()}</main>`};
function buscaHtml(){
  const b=st.busca;if(!b)return"";if(b==="...")return h.sk(1);if(b==="erro")return h.erroBox({status:st.buscaSt,msg:st.buscaMsg},"");
  if(!b.length)return h.vazio("search","Nenhum lugar encontrado","Tente outra grafia do nome.");
  return`<div class="emp-list">${b.map(l=>`<button class="emp-li" data-act="emp:vincular:${l.id}" ${l.ja_vinculado?"disabled":""}><span class="emp-ico">${eic("pin")}</span><span class="grow"><b>${esc(l.nome)}</b><small class="mut">${esc([l.endereco,l.bairro].filter(Boolean).join(" · "))}</small></span>${l.ja_vinculado?h.chip("Já vinculado"):h.chip("Vincular","acc")}</button>`).join("")}</div>`}
let tBusca=0;
document.addEventListener("input",e=>{const t=e.target;if(!t.dataset||t.dataset.q!=="lugar")return;st.buscaQ=t.value;clearTimeout(tBusca);
  if(t.value.trim().length<2){st.busca=null;const r=document.getElementById("busca-res");if(r)r.innerHTML="";return}
  tBusca=setTimeout(async()=>{st.busca="...";const r=document.getElementById("busca-res");if(r)r.innerHTML=buscaHtml();
    const x=await PNL.call("/lugares/buscar?q="+encodeURIComponent(t.value.trim()));
    if(st.buscaQ!==t.value)return;if(x.ok)st.busca=x.j;else{st.busca="erro";st.buscaSt=x.status;st.buscaMsg=h.msg(x)}
    const r2=document.getElementById("busca-res");if(r2)r2.innerHTML=buscaHtml()},350)});
A.vincular=async a=>{const r=await PNL.call(PNL.P()+"/lugar",{method:"POST",body:{lugar_id:Number(a[0])}});if(!r.ok)return toast(h.msg(r));
  st.e=r.j;st.busca=null;st.buscaQ="";PNL.limpaCache();toast(r.j.reanalise?"Vinculado. O cadastro volta para análise.":"Lugar vinculado");PNL.redesenhar()};
A.desvincular=async()=>{const r=await PNL.call(PNL.P()+"/lugar",{method:"DELETE"});if(!r.ok)return toast(h.msg(r));st.e=r.j;toast("Vínculo removido");PNL.redesenhar()};

/* ---------- pré-visualização do perfil público ---------- */
v.sub_previa=()=>{
  const e=st.e,capa=e.capa?h.imgUrl(e.capa):"",logo=e.logo?h.imgUrl(e.logo):"",hor=e.horarios||{};
  return`${h.cab("Como aparece no app")}<main class="emp-main"><div class="emp-banner ${e.publica?"ok":""}" role="status">${eic(e.publica?"eye":"info")}<div><b>${e.publica?"Perfil visível no app":"Pré-visualização"}</b>${e.publica?"É assim que as pessoas veem sua empresa.":"O perfil só aparece para o público depois que o cadastro for aprovado. Imagens novas também passam por conferência."}</div></div>
  <div class="emp-card" style="padding:0;overflow:hidden"><div style="aspect-ratio:16/8;background:var(--e-surf2)">${capa?`<img src="${esc(capa)}" alt="" style="width:100%;height:100%;object-fit:cover">`:""}</div>
  <div style="padding:16px"><div style="display:flex;gap:12px;align-items:center"><span class="emp-av" style="width:52px;height:52px;border-radius:14px">${logo?`<img src="${esc(logo)}" alt="">`:esc((e.nome_comercial||"?").slice(0,1))}</span><div><h2 style="font-size:1.2rem">${esc(e.nome_comercial)}</h2><small class="mut">${esc(h.catNome(e.categoria))}${e.subcategoria?" · "+esc(e.subcategoria):""}${e.faixa_preco?" · "+"$".repeat(e.faixa_preco):""}</small></div></div>
  ${e.status_verificacao==="verificada"?`<div style="margin-top:10px">${h.chip("Empresa verificada","ok")}</div>`:""}
  <p style="margin-top:12px;font-size:.92rem;line-height:1.55">${esc(e.descricao||"Sem descrição ainda.")}</p>
  <div class="emp-chips" style="margin-top:12px">${[...e.caracteristicas,...e.pagamentos,...e.acessibilidade].map(x=>h.chip(x)).join("")}</div>
  <div style="margin-top:14px;font-size:.88rem;line-height:1.7;color:var(--e-mut)">${[e.endereco,e.bairro,e.cidade].filter(Boolean).map(esc).join(", ")||"Endereço não informado"}<br>${[e.telefone,e.whatsapp&&"WhatsApp "+e.whatsapp,e.instagram&&"@"+e.instagram,e.site].filter(Boolean).map(esc).join(" · ")}</div>
  <div style="margin-top:12px;font-size:.84rem">${DIAS.map(([d,l])=>`<div style="display:flex;justify-content:space-between;padding:3px 0;border-bottom:1px solid var(--e-line)"><span>${l}</span><span class="tnum mut">${(hor[d]||[]).length?hor[d].map(x=>x.join(" – ")).join(" · "):"Fechado"}</span></div>`).join("")}</div></div></div>
  ${(e.galeria||[]).length?`<div class="emp-gal" style="margin-top:12px">${e.galeria.map(m=>`<div class="emp-ph"><img src="${esc(h.imgUrl(m))}" alt="${esc(m.alt||"")}" loading="lazy"></div>`).join("")}</div>`:""}</main>`};

/* ---------- verificação ---------- */
const DOCS=[["cartao_cnpj","Cartão do CNPJ"],["contrato_social","Contrato social ou requerimento de empresário"],["comprovante_endereco","Comprovante de endereço"],["documento_responsavel","Documento do responsável"],["alvara","Alvará de funcionamento"],["autorizacao","Autorização do proprietário"],["outro","Outro documento"]];
v.sub_verif=()=>{
  const e=st.e,sv=h.statusVer(e.status_verificacao),podeV=h.pode("verificacao"),d=PNL.dado("docs",PNL.P()+"/documentos",0);
  if(!podeV)return`${h.cab("Verificação")}<main class="emp-main">${h.semAcesso()}</main>`;
  const docs=d.d||[],pode=e.status_cadastro!=="rascunho"&&!["em_analise","verificada"].includes(e.status_verificacao)&&docs.length>0;
  return`${h.cab("Verificação")}<main class="emp-main">${h.uploader().replace('data-up="x"','data-up="doc"')}<h2 class="emp-title">Selo de empresa verificada</h2>
  <p class="emp-lead">O selo mostra às pessoas que a empresa é real e que o responsável foi conferido pela equipe do Turiz. Ele só aparece depois dessa conferência: nenhuma empresa recebe o selo automaticamente.</p>
  <div class="emp-card"><div style="display:flex;justify-content:space-between;align-items:center;gap:10px"><b>Situação</b>${h.chip(sv[0],sv[1])}</div>
  <p class="emp-note" style="margin-top:8px">${({nao_verificada:"Envie os documentos e solicite a verificação.",em_analise:"A equipe está conferindo os documentos. Você será avisado aqui.",verificada:"Sua empresa é verificada.",recusada:"A verificação foi recusada. Veja o motivo no histórico e envie documentos corretos.",necessita_atualizacao:"Dados de identificação mudaram. Envie os documentos novamente."})[e.status_verificacao]||""}</p>
  ${e.motivo_decisao&&["recusada","necessita_atualizacao"].includes(e.status_verificacao)?`<p class="emp-note" style="color:var(--e-bad)">${esc(e.motivo_decisao)}</p>`:""}</div>
  ${h.cabH("Documentos")}
  ${d.est==="carregando"&&!d.d?h.sk(1):d.est==="erro"&&!d.d?h.erroBox(d,"docs"):docs.length?`<div class="emp-list">${docs.map(x=>`<div class="emp-li"><span class="emp-ico">${eic("doc")}</span><span class="grow"><b>${esc((DOCS.find(t=>t[0]===x.tipo)||[0,x.tipo])[1])}</b><small class="mut">${(x.tamanho/1024).toFixed(0)} KB · enviado em ${esc(DTs(x.criado_em))}${x.sera_apagado_em?` · apagado até ${esc(DTs(x.sera_apagado_em))}`:""}</small></span>${["em_analise"].includes(e.status_verificacao)?"":`<button class="emp-ib" data-act="emp:rmdoc:${x.id}" aria-label="Apagar documento">${eic("trash")}</button>`}</div>`).join("")}</div>`:h.vazio("doc","Nenhum documento enviado","Envie ao menos um documento (PDF, JPG ou PNG, até 5 MB).")}
  ${["em_analise","verificada"].includes(e.status_verificacao)?"":`<div class="emp-card" style="margin-top:12px"><div class="emp-fld"><label for="doc-t">Tipo de documento</label><select id="doc-t" data-f="doctipo">${DOCS.map(([k,l])=>`<option value="${k}" ${(st.F.doctipo||"cartao_cnpj")===k?"selected":""}>${l}</option>`).join("")}</select></div>
  <div class="emp-acts"><button class="emp-btn" data-act="emp:pickdoc">${eic("upload")} Enviar documento</button></div></div>`}
  <div class="emp-acts" style="margin-top:16px"><button class="emp-btn pri" data-act="emp:pedirver" ${pode?"":"disabled"}>${eic("shield")} Solicitar verificação</button></div>
  ${e.status_cadastro==="rascunho"?`<p class="emp-note">Envie o cadastro para análise antes de pedir a verificação.</p>`:!docs.length?`<p class="emp-note">Envie ao menos um documento para liberar a solicitação.</p>`:""}
  <div class="emp-banner" style="margin-top:18px">${eic("lock")}<div><b>Como cuidamos dos documentos</b>Os arquivos são guardados cifrados, só a equipe de verificação os vê, e são apagados em até 30 dias depois da decisão. O número do CNPJ não é gravado no banco de dados do Turiz.</div></div></main>`};
A.pickdoc=()=>{const i=document.getElementById("emp-file");if(!i)return;i.accept="application/pdf,image/jpeg,image/png";i.value="";i.click()};
const antigoArquivo=A.arquivo;
A.arquivo=async(a,el)=>{
  if(a[0]!=="doc")return antigoArquivo(a,el);
  const f=el.files&&el.files[0];if(!f)return;if(f.size>5*1024*1024)return toast("O arquivo passa de 5 MB.");
  if(!/^(application\/pdf|image\/(jpeg|png))$/.test(f.type))return toast("Use PDF, JPG ou PNG.");
  toast("Enviando documento…");const tipo=st.F.doctipo||"cartao_cnpj",r=await PNL.enviarBytes(`${PNL.P()}/documentos?tipo=${tipo}`,f);
  if(!r.ok)return toast(h.msg(r,"Não foi possível enviar o documento."));PNL.limpaCache("docs");toast("Documento enviado");PNL.redesenhar()};
A.rmdoc=async a=>{const r=await PNL.call(`${PNL.P()}/documentos/${a[0]}`,{method:"DELETE"});if(!r.ok)return toast(h.msg(r));PNL.limpaCache("docs");toast("Documento apagado");PNL.redesenhar()};
A.pedirver=async()=>{const r=await PNL.call(PNL.P()+"/verificacao/solicitar",{method:"POST"});if(!r.ok)return toast(h.msg(r));st.e=r.j;PNL.limpaCache();toast("Verificação solicitada");PNL.redesenhar()};

/* ---------- equipe e permissões ---------- */
v.sub_equipe=()=>{
  const e=st.e,dono=h.pode("gerir_membros"),m=PNL.dado("membros",PNL.P()+"/membros",0),cv=dono?PNL.dado("convites",PNL.P()+"/convites",0):null;
  const lista=m.d||[];
  return`${h.cab("Equipe e permissões")}<main class="emp-main"><h2 class="emp-title">Equipe</h2><p class="emp-lead">Quem pode acessar o painel desta empresa e o que cada pessoa pode fazer.</p>
  ${m.est==="carregando"&&!m.d?h.sk(1):m.est==="erro"&&!m.d?h.erroBox(m,"membros"):`<div class="emp-list">${lista.map(x=>`<div class="emp-li"><span class="emp-av">${esc((x.nome||"?").slice(0,1).toUpperCase())}</span><span class="grow"><b>${esc(x.nome)}${x.voce?" (você)":""}</b><small class="mut">Desde ${esc(DTs(x.desde))}</small></span>
  ${dono&&x.papel!=="dono"?`<select class="emp-pill" style="padding:6px 8px" aria-label="Papel de ${esc(x.nome)}" data-pm="${x.usuario_id}"><option value="gerente" ${x.papel==="gerente"?"selected":""}>Gerente</option><option value="colaborador" ${x.papel==="colaborador"?"selected":""}>Colaborador</option></select><button class="emp-ib" data-act="emp:rmmembro:${x.usuario_id}" aria-label="Remover ${esc(x.nome)}">${eic("trash")}</button>`:h.chip(h.papelNome(x.papel),x.papel==="dono"?"acc":"")}
  ${!dono&&x.voce&&x.papel!=="dono"?`<button class="emp-btn sm" data-act="emp:sairequipe">Sair</button>`:""}</div>`).join("")}</div>`}
  ${dono?`${h.cabH("Convidar alguém")}<div class="emp-card"><form class="emp-f" data-emp-form="convidar"><div class="emp-2"><div class="emp-fld"><label for="cv-p">Papel</label><select id="cv-p" data-f="cvpapel"><option value="colaborador">Colaborador</option><option value="gerente">Gerente</option></select></div><div class="emp-fld"><label for="cv-d">Validade</label><select id="cv-d" data-f="cvdias"><option value="1">1 dia</option><option value="7" selected>7 dias</option><option value="30">30 dias</option></select></div></div><button class="emp-btn pri" type="submit">Gerar código de convite</button></form>
  ${st.convite?`<div style="margin-top:14px"><p class="emp-note" style="margin:0 0 6px">Copie e envie por um canal seguro. Este código aparece só agora e vale uma vez.</p><div class="emp-code">${esc(st.convite.codigo)}</div><div class="emp-acts"><button class="emp-btn sm" data-act="emp:copiar">${eic("copy")} Copiar código</button></div></div>`:""}</div>
  ${cv&&cv.d&&cv.d.length?`${h.cabH("Convites pendentes")}<div class="emp-list">${cv.d.map(c=>`<div class="emp-li"><span class="grow"><b>${esc(h.papelNome(c.papel))}</b><small class="mut">Vale até ${esc(DTs(c.expira_em))}</small></span><button class="emp-btn sm" data-act="emp:rvconv:${c.id}">Revogar</button></div>`).join("")}</div>`:""}`:""}
  ${h.cabH("O que cada papel pode fazer")}<div class="emp-card"><table class="emp-tb"><thead><tr><th scope="col">Ação</th><th scope="col">Proprietário</th><th scope="col">Gerente</th><th scope="col">Colaborador</th></tr></thead><tbody>
  ${[["Ver números",1,1,1],["Cardápio e publicações",1,1,1],["Confirmar cupons no balcão",1,1,1],["Editar cadastro",1,1,0],["Mercado e comparação",1,1,0],["Campanhas e cupons",1,1,0],["Equipe e convites",1,0,0],["Excluir a empresa",1,0,0]].map(r=>`<tr><td>${r[0]}</td>${r.slice(1).map(x=>`<td style="text-align:center">${x?"✓":"—"}</td>`).join("")}</tr>`).join("")}</tbody></table>
  <p class="emp-note">As permissões são conferidas pelo servidor em toda ação, não só nesta tela.</p></div></main>`};
document.addEventListener("change",async e=>{const t=e.target;if(!t.dataset||!t.dataset.pm)return;
  const r=await PNL.call(`${PNL.P()}/membros/${t.dataset.pm}`,{method:"PATCH",body:{papel:t.value}});if(!r.ok){toast(h.msg(r));}else toast("Papel atualizado");PNL.limpaCache("membros");PNL.redesenhar()});
A.form_convidar=async f=>{const b=f.querySelector("button[type=submit]");b.disabled=true;const r=await PNL.call(PNL.P()+"/convites",{method:"POST",body:{papel:st.F.cvpapel||"colaborador",dias:Number(st.F.cvdias||7)}});b.disabled=false;
  if(!r.ok)return toast(h.msg(r));st.convite=r.j;PNL.limpaCache("convites");PNL.redesenhar()};
A.copiar=async()=>{try{await navigator.clipboard.writeText(st.convite.codigo);toast("Código copiado")}catch(x){toast("Selecione o código e copie")}};
A.rvconv=async a=>{const r=await PNL.call(`${PNL.P()}/convites/${a[0]}`,{method:"DELETE"});if(!r.ok)return toast(h.msg(r));PNL.limpaCache("convites");toast("Convite revogado");PNL.redesenhar()};
A.rmmembro=async a=>{const r=await PNL.call(`${PNL.P()}/membros/${a[0]}`,{method:"DELETE"});if(!r.ok)return toast(h.msg(r));PNL.limpaCache("membros");toast("Pessoa removida da equipe");PNL.redesenhar()};
A.sairequipe=async()=>{const r=await PNL.call(`${PNL.P()}/membros/${((st.cache.membros&&st.cache.membros.d)||[]).find(x=>x.voce).usuario_id}`,{method:"DELETE"});if(!r.ok)return toast(h.msg(r));toast("Você saiu da empresa");st.mini=null;st.miniEst="idle";st.fase="idle";st.e=null;st.id=null;st.sub=null;PNL.iniciar()};
})();
