/* ===== TURIZ EMPREENDEDOR · núcleo =====
   Painel da empresa. Tudo que aparece aqui vem da API (/empreendedor/...). Sem servidor, as telas mostram um estado claro de "sem conexão":
   nenhum número é inventado. Os dados de exemplo da prévia (emp-demo.js) são opcionais, marcados na tela e removidos do build de produção. */
const PNL=(()=>{
"use strict";
const U="/empreendedor";
const st={fase:"idle",mini:null,miniEst:"idle",id:null,e:null,tab:"visao",sub:null,pilha:[],per:"30d",de:"",ate:"",cache:{},F:{},sujo:false,demo:false,
  nao_lidas:0,bootP:.12,erro:"",tCache:0,prev:{},nav:0};
const v={},A={},h={};
const TABS=[["visao","Visão geral","visao"],["empresa","Empresa","empresa"],["pub","Publicações","pub"],["mercado","Mercado","mercado"],["mkt","Marketing","mkt"],["mais","Mais","mais"]];

/* ---------- ícones próprios (traço fino, uma família só) ---------- */
const IC={
 visao:'<path d="M4 19V5M4 19h16M8 15l3-4 3 2 4-6"/>',
 empresa:'<path d="M4 9l1.5-5h13L20 9M4 9v10.5h16V9M4 9c0 1.5 1.2 2.5 2.7 2.5S9.3 10.5 9.3 9c0 1.5 1.2 2.5 2.7 2.5s2.7-1 2.7-2.5c0 1.5 1.2 2.5 2.7 2.5S20 10.5 20 9M10 19.5v-4h4v4"/>',
 pub:'<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M4 15l4-4 4 4 3-3 5 5M9 8.5h.01"/>',
 image:'<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M4 15l4-4 4 4 3-3 5 5M9 8.5h.01"/>',
 mercado:'<path d="M4 17l5-5 3 3 7-8M15 7h4v4"/>',
 mkt:'<path d="M4 10v4h3l8 4V6L7 10H4zM18 9c1 .8 1.5 1.8 1.5 3s-.5 2.2-1.5 3"/>',
 mais:'<circle cx="6" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="18" cy="12" r="1.2"/>',
 back:'<path d="M15 5l-7 7 7 7"/>',close:'<path d="M6 6l12 12M18 6L6 18"/>',next:'<path d="M9 5l7 7-7 7"/>',
 bell:'<path d="M6 16v-5a6 6 0 0112 0v5l1.5 2h-15zM10 20.5a2 2 0 004 0"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',check:'<path d="M5 12.5l4.5 4.5L19 7.5"/>',
 clock:'<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v5l3 1.5"/>',
 alert:'<path d="M12 4l9 16H3zM12 10v4M12 17h.01"/>',
 lock:'<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/>',
 edit:'<path d="M5 19l1-4L16.5 4.5a2 2 0 013 3L9 18zM14.5 6.5l3 3"/>',
 trash:'<path d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12M10 11v5M14 11v5"/>',
 copy:'<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 012-2h8"/>',
 eye:'<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
 upload:'<path d="M12 16V5M7.5 9.5L12 5l4.5 4.5M5 19h14"/>',
 ticket:'<path d="M3.5 9V7a1 1 0 011-1h15a1 1 0 011 1v2a2.5 2.5 0 000 5v2a1 1 0 01-1 1h-15a1 1 0 01-1-1v-2a2.5 2.5 0 000-5zM14 6v12"/>',
 user:'<circle cx="12" cy="8.5" r="3.5"/><path d="M5 19.5c1-3.5 4-5 7-5s6 1.5 7 5"/>',
 users:'<circle cx="9" cy="9" r="3"/><path d="M3.5 19c.8-3 3-4.5 5.5-4.5s4.7 1.5 5.5 4.5M16 6.5a3 3 0 010 5.5M17.5 14.7c1.7.5 3 1.9 3.5 4.3"/>',
 link:'<path d="M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1M14 10a4 4 0 00-5.7 0l-3 3A4 4 0 0011 18.7l1-1"/>',
 pause:'<path d="M9 6v12M15 6v12"/>',play:'<path d="M8 5.5v13l11-6.5z"/>',
 info:'<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8h.01"/>',
 search:'<circle cx="11" cy="11" r="6"/><path d="M16 16l4 4"/>',
 calendar:'<rect x="4" y="5.5" width="16" height="14" rx="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>',
 shield:'<path d="M12 3.5l7 2.5v5.5c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z"/><path d="M9 12l2.2 2.2L15.5 10"/>',
 pin:'<path d="M12 20.5s6-5.5 6-10.5a6 6 0 00-12 0c0 5 6 10.5 6 10.5z"/><circle cx="12" cy="10" r="2.2"/>',
 doc:'<path d="M7 3.5h7l4 4V20a.5.5 0 01-.5.5H7a.5.5 0 01-.5-.5V4a.5.5 0 01.5-.5zM14 3.5V8h4M9 13h6M9 16.5h6"/>',
 help:'<circle cx="12" cy="12" r="8.5"/><path d="M9.5 9.5a2.5 2.5 0 114 2c-.9.6-1.5 1.1-1.5 2.2M12 16.5h.01"/>',
 history:'<path d="M4 12a8 8 0 108-8 8 8 0 00-6 2.7M4 5v4h4M12 8v4.5l3 1.5"/>',
 swap:'<path d="M7 7h11l-3-3M17 17H6l3 3"/>',
 gear:'<circle cx="12" cy="12" r="3"/><path d="M12 3.5v2.2M12 18.3v2.2M3.5 12h2.2M18.3 12h2.2M6 6l1.6 1.6M16.4 16.4L18 18M18 6l-1.6 1.6M7.6 16.4L6 18"/>',
 dish:'<path d="M7 3.5v7M5 3.5v5a2 2 0 004 0v-5M7 10.5v10M16 20.5V3.5c-2.2 1-3.2 4-3.2 7H16"/>',
 tag:'<path d="M3.5 12.5v-8h8l9 9-8 8z"/><circle cx="8" cy="8.5" r="1"/>',
 exit:'<path d="M10 4.5H5.5v15H10M14 8l4 4-4 4M18 12H9"/>',
 off:'<path d="M3 9a14 14 0 0118 0M6 12.5a9.5 9.5 0 0112 0M9.2 16a5 5 0 015.6 0M12 19.5h.01M4 4l16 16"/>',
 chart:'<path d="M5 20v-7M10 20V6M15 20v-10M20 20v-4"/>',
 send:'<path d="M4 12l16-7-6 15-2.5-6.5z"/>',
 star:'<path d="M12 4l2.4 5 5.4.7-4 3.8 1 5.4-4.8-2.6-4.8 2.6 1-5.4-4-3.8 5.4-.7z"/>'
};
const SPRITE=`<svg width="0" height="0" style="position:absolute" aria-hidden="true" focusable="false">${Object.entries(IC).map(([k,d])=>`<symbol id="e-${k}" viewBox="0 0 24 24">${d}</symbol>`).join("")}</svg>`;
const eic=n=>`<svg class="i" aria-hidden="true" focusable="false"><use href="#e-${n}"/></svg>`;

/* ---------- utilidades ---------- */
const BR_CENT=c=>c==null?"—":"R$ "+(c/100).toLocaleString("pt-BR",{minimumFractionDigits:2,maximumFractionDigits:2});
const REAIS=c=>c==null||c===""?"":(c/100).toFixed(2).replace(".",",");
const PARSE_C=s=>{s=String(s==null?"":s).trim();if(!s)return null;s=s.replace(/[R$\s]/g,"");if(/,/.test(s))s=s.replace(/\./g,"").replace(",",".");const n=Number(s);return Number.isFinite(n)&&n>=0?Math.round(n*100):NaN};
const DT=i=>{if(!i)return"";const d=new Date(i);return isNaN(d)?"":d.toLocaleDateString("pt-BR",{day:"2-digit",month:"short",year:"numeric"}).replace(".","")};
const DTH=i=>{if(!i)return"";const d=new Date(i);return isNaN(d)?"":d.toLocaleString("pt-BR",{day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"}).replace(".","")};
const ISO_LOCAL=i=>{if(!i)return"";const d=new Date(i);if(isNaN(d))return"";const p=n=>String(n).padStart(2,"0");return`${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`};
const LISTA_TXT=a=>(a||[]).join(", ");
const TXT_LISTA=s=>String(s||"").split(/[,;\n]/).map(x=>x.trim()).filter(Boolean);
const reduz=()=>{try{return MO.reduced()}catch(e){return false}};
const dormir=ms=>new Promise(r=>setTimeout(r,reduz()?0:ms));
const get=(o,path)=>path.split(".").reduce((a,k)=>a==null?a:a[k],o);
const set=(o,path,val)=>{const ks=path.split(".");let a=o;ks.slice(0,-1).forEach((k,i)=>{if(a[k]==null||typeof a[k]!=="object")a[k]=/^\d+$/.test(ks[i+1])?[]:{};a=a[k]});a[ks[ks.length-1]]=val};
const CAMPOS_PT={nome_comercial:"Nome comercial",razao_social:"Razão social",cnpj:"CNPJ",categoria:"Categoria",descricao:"Descrição",telefone:"Telefone",whatsapp:"WhatsApp",instagram:"Instagram",site:"Site",
  cep:"CEP",estado:"Estado",endereco:"Endereço",bairro:"Bairro",cidade:"Cidade",horarios:"Horários",titulo:"Título",texto:"Texto",nome:"Nome",codigo:"Código",preco_centavos:"Preço",
  video_url:"Endereço do vídeo",valor_percentual:"Percentual",valor_fixo_centavos:"Valor do desconto",quantidade_total:"Quantidade",orcamento_centavos:"Orçamento",inicio:"Início",fim:"Fim"};
/* mensagem de erro em português para qualquer resposta da API */
h.msg=(r,pad)=>{
  if(!r)return pad||"Algo deu errado";
  if(r.status===0)return"Sem conexão com o servidor. Verifique a internet e tente de novo.";
  if(r.status===429)return`Muitas tentativas. Tente de novo em ${r.espera||60} segundos.`;
  if(r.status===401)return"Sua sessão acabou. Entre de novo para continuar.";
  const d=r.j&&r.j.detail;
  if(typeof d==="string")return d;
  if(d&&typeof d==="object"&&!Array.isArray(d)&&d.mensagem)return d.mensagem+(Array.isArray(d.pendencias)&&d.pendencias.length?": "+d.pendencias.map(p=>p.mensagem).join("; "):"");
  if(Array.isArray(d)&&d.length){return d.slice(0,2).map(e=>{const k=(e.loc||[]).filter(x=>typeof x==="string").pop(),rot=CAMPOS_PT[k]||"Campo",m=String(e.msg||"");
    const t=/too_short|string_too_short/.test(e.type||"")?"é curto demais":/too_long/.test(e.type||"")?"é longo demais":/missing/.test(e.type||"")?"é obrigatório":/^Value error, /.test(m)?m.replace(/^Value error, /,""):"está inválido";return`${rot}: ${t}`}).join(". ")}
  return pad||"Algo deu errado. Tente de novo."};

/* ---------- API ---------- */
async function call(path,opt={}){
  if(st.demo)return PNL._mock(path,opt);
  if(PROTO)return{ok:false,status:0,j:null,espera:0,off:true};
  return api(path.startsWith("/analitico")?path:U+path,opt)}
const P=()=>"/empresas/"+st.id;
async function enviarBytes(path,blob){
  if(st.demo)return PNL._mock(path,{method:"POST",bytes:blob});
  if(PROTO)return{ok:false,status:0,j:null,espera:0,off:true};
  const csrf=(document.cookie.match(/(?:^|;\s*)turiz_csrf=([^;]*)/)||[])[1],hd={"Content-Type":blob.type||"application/octet-stream"};
  if(csrf)hd["X-CSRF-Token"]=decodeURIComponent(csrf);
  try{const r=await fetch(API_BASE+U+path,{method:"POST",credentials:"include",headers:hd,body:blob});
    return{ok:r.ok,status:r.status,j:await jsonSeguro(r),espera:+r.headers.get("retry-after")||0}}catch(x){return{ok:false,status:0,j:null,espera:0}}}

/* redimensiona no aparelho antes de enviar (foto de celular tem 4–12 MB); o servidor ainda confere os bytes e remove EXIF/GPS */
function lerArquivo(f){return new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result);r.onerror=()=>no(r.error);r.readAsDataURL(f)})}
async function prepararImagem(f,max){
  if(!/^image\/(jpeg|png|webp)$/.test(f.type))throw new Error("Use uma imagem JPEG, PNG ou WebP.");
  const url=await lerArquivo(f),img=await new Promise((ok,no)=>{const i=new Image();i.onload=()=>ok(i);i.onerror=()=>no(new Error("Não consegui abrir essa imagem."));i.src=url});
  const k=Math.min(1,max/Math.max(img.naturalWidth,img.naturalHeight)),c=document.createElement("canvas");c.width=Math.max(1,Math.round(img.naturalWidth*k));c.height=Math.max(1,Math.round(img.naturalHeight*k));
  const x=c.getContext("2d"),png=f.type==="image/png";if(!png){x.fillStyle="#fff";x.fillRect(0,0,c.width,c.height)}x.drawImage(img,0,0,c.width,c.height);
  const blob=await new Promise(ok=>c.toBlob(ok,png?"image/png":"image/jpeg",.86));
  if(!blob)throw new Error("Não consegui preparar a imagem.");
  if(blob.size>4.8*1024*1024)throw new Error("A imagem ficou grande demais. Escolha outra.");
  return{blob,dataUrl:c.toDataURL(png?"image/png":"image/jpeg",.8)}}
async function enviarImagem(f,tipo,alt){
  const max=tipo==="logo"?800:1600;let p;
  try{p=await prepararImagem(f,max)}catch(x){return{ok:false,status:422,j:{detail:x.message}}}
  const r=await enviarBytes(`${P()}/midias?tipo=${encodeURIComponent(tipo)}&alt=${encodeURIComponent((alt||"").slice(0,200))}`,p.blob);
  if(r.ok&&r.j)st.prev[r.j.id]=p.dataUrl;return r}
h.imgUrl=m=>m?(st.prev[m.id]&&st.demo?st.prev[m.id]:m.url):"";

/* ---------- confirmação de senha (ações destrutivas) ---------- */
function pedirSenha(depois){
  sheet(`<div class="emp emp-sheet" style="background:transparent;min-height:0"><div class="grab"></div><div class="row between" style="display:flex;justify-content:space-between;align-items:center"><h2>Confirme sua senha</h2><button class="emp-ib" data-act="close" aria-label="Fechar">${eic("close")}</button></div>
  <p class="emp-lead" style="margin:6px 0 14px">Por segurança, pedimos a senha de novo antes desta ação.</p><form class="emp-f" data-emp-form="senha"><div class="emp-fld"><label for="emp-sn">Senha</label><input id="emp-sn" type="password" autocomplete="current-password" required><div class="err" role="alert" id="emp-sn-e"></div></div>
  <button class="emp-btn pri blk" type="submit">Confirmar</button></form></div>`);
  st._depoisSenha=depois}
async function confirmarSenha(form){
  const sn=form.querySelector("input").value,er=form.querySelector(".err");er.textContent="";
  if(!sn){er.textContent="Digite sua senha.";return}
  const b=form.querySelector("button[type=submit]");b.disabled=true;
  const r=st.demo?{ok:true}:await api("/conta/reautenticar",{method:"POST",body:{senha:sn}});b.disabled=false;
  if(!r.ok){er.textContent=r.status===401||r.status===403?"Senha incorreta.":h.msg(r);return}
  closeSheet();const f=st._depoisSenha;st._depoisSenha=null;if(f)f()}

/* ---------- carregamento com cache por aba ---------- */
const digitando=()=>{const a=document.activeElement;return!!(a&&/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)&&a.closest&&a.closest(".emp"))};
function dado(chave,path,ttl=45000){
  const c=st.cache[chave];
  if(c&&(c.est==="carregando"||(c.est==="ok"&&(ttl>0?Date.now()-c.t<ttl:c.nav===st.nav))))return c;      // ttl 0 = atualizar uma vez a cada navegação (nunca a cada desenho da tela)
  if(c&&c.est==="erro"&&Date.now()-c.t<4000)return c;
  const novo={est:"carregando",d:c&&c.d||null,t:Date.now(),msg:"",nav:st.nav};st.cache[chave]=novo;
  call(path).then(r=>{
    const cur=st.cache[chave];if(cur!==novo)return;
    if(r.ok){cur.est="ok";cur.d=r.j;cur.t=Date.now()}else{cur.est="erro";cur.msg=h.msg(r);cur.status=r.status;cur.t=Date.now()}
    if(st.fase==="painel"&&!digitando())redesenhar()});
  return novo}
const limpaCache=(...pre)=>{if(pre.includes("visao"))pre.push("fluxo");       // visão geral e fluxo de pessoas nascem dos mesmos eventos: invalidam juntos
  Object.keys(st.cache).forEach(k=>{if(!pre.length||pre.some(p=>k.startsWith(p)))delete st.cache[k]})};
function redesenhar(){if(S.route.n==="emp"){const y=scrollY;render();scrollTo({top:y,left:0,behavior:"instant"})}}
function periodoQS(){return st.per==="personalizado"?`periodo=personalizado&de=${st.de}&ate=${st.ate}`:`periodo=${st.per}`}

/* ---------- estados prontos (carregando, erro, vazio) ---------- */
h.sk=(n=3)=>`<div aria-busy="true" aria-label="Carregando" style="display:grid;gap:12px">${Array.from({length:n},(_,i)=>`<div class="emp-card"><div class="emp-sk" style="width:${40+((i*23)%40)}%"></div><div class="emp-sk" style="width:90%;margin-top:12px;height:34px"></div></div>`).join("")}</div>`;
h.erroBox=(c,tentar)=>{
  const off=c&&(c.status===0);
  return`<div class="emp-empty" role="alert">${eic(off?"off":"alert")}<b>${off?"Sem conexão com o servidor":"Não foi possível carregar"}</b>${esc(c&&c.msg||"Tente novamente em instantes.")}<div style="margin-top:14px"><button class="emp-btn sm" data-act="emp:retry:${tentar||""}">Tentar de novo</button></div></div>`};
h.vazio=(ic,tit,txt,btn)=>`<div class="emp-empty">${eic(ic)}<b>${esc(tit)}</b>${esc(txt||"")}${btn?`<div style="margin-top:14px">${btn}</div>`:""}</div>`;
h.chip=(txt,tipo="")=>`<span class="emp-chip ${tipo}">${esc(txt)}</span>`;
h.cabH=(t,dir="")=>`<div class="emp-h"><h3>${esc(t)}</h3>${dir}</div>`;
h.var=(pct,m)=>pct!=null?`<em class="${pct>0?"up":pct<0?"down":""}">${pct>0?"▲ ":pct<0?"▼ ":""}${Math.abs(pct).toLocaleString("pt-BR",{maximumFractionDigits:1})}% vs. anterior</em>`:(m&&(m.valor>0||m.anterior>0)?`<em>Sem base para comparar</em>`:`<em></em>`);
h.sw=(campo,rotulo,sub,on)=>`<div class="emp-sw"><div class="t">${esc(rotulo)}${sub?`<small class="mut">${esc(sub)}</small>`:""}</div><button type="button" class="emp-tg" role="switch" aria-checked="${!!on}" aria-label="${esc(rotulo)}" data-act="emp:tg:${campo}"></button></div>`;
h.fld=(campo,rotulo,o={})=>{
  const val=get(st.F,campo),vv=val==null?"":val,id="f-"+campo.replace(/\W/g,"_"),t=o.tipo||"text";
  const dica=o.dica?`<div class="hint" id="${id}-d">${esc(o.dica)}</div>`:"",att=`id="${id}" data-f="${campo}" ${o.dica?`aria-describedby="${id}-d"`:""} ${o.req?"required":""} ${o.max?`maxlength="${o.max}"`:""} ${o.ac?`autocomplete="${o.ac}"`:""} ${o.im?`inputmode="${o.im}"`:""} ${o.ph?`placeholder="${esc(o.ph)}"`:""}`;
  if(t==="area")return`<div class="emp-fld"><label for="${id}">${esc(rotulo)}</label><textarea ${att} ${o.rows?`rows="${o.rows}"`:""}>${esc(vv)}</textarea>${dica}</div>`;
  if(t==="select")return`<div class="emp-fld"><label for="${id}">${esc(rotulo)}</label><select ${att}>${o.opts.map(([k,l])=>`<option value="${esc(k)}" ${String(vv)===String(k)?"selected":""}>${esc(l)}</option>`).join("")}</select>${dica}</div>`;
  return`<div class="emp-fld"><label for="${id}">${esc(rotulo)}</label><input type="${t}" value="${esc(vv)}" ${att}>${dica}</div>`};
h.chipsSel=(campo,opts,sel)=>`<div class="emp-chips" role="group">${opts.map((o,i)=>`<button type="button" class="emp-pill" aria-pressed="${(sel||[]).includes(o)}" data-act="emp:multi:${campo}:${i}">${esc(o)}</button>`).join("")}</div>`;

/* ---------- eventos de formulário (um só ouvinte, sem handlers inline) ---------- */
const TRANSIENTES=/^(bc_|cv|catnome$|doctipo$)/;
document.addEventListener("input",e=>{const t=e.target;if(!t.closest||!t.closest(".emp")||!t.dataset||!t.dataset.f)return;
  set(st.F,t.dataset.f,t.type==="checkbox"?t.checked:t.value);if(!TRANSIENTES.test(t.dataset.f))st.sujo=true});       // código do balcão, convite, nova categoria: não são "cadastro em edição"
document.addEventListener("change",e=>{const t=e.target;if(!t.closest||!t.closest(".emp"))return;
  if(t.dataset&&t.dataset.f){set(st.F,t.dataset.f,t.type==="checkbox"?t.checked:t.value);if(!TRANSIENTES.test(t.dataset.f))st.sujo=true;if(t.dataset.rerender)redesenhar()}
  if(t.dataset&&t.dataset.up)A.arquivo([t.dataset.up],t)});
document.addEventListener("submit",e=>{const f=e.target;if(!f.closest||!f.dataset||!f.dataset.empForm)return;e.preventDefault();
  if(f.dataset.empForm==="senha")return confirmarSenha(f);
  const fn=A["form_"+f.dataset.empForm];if(fn)fn(f)});

/* ---------- navegação interna ---------- */
function sub(n,arg,opt={}){st.nav++;if(st.sub)st.pilha.push({sub:st.sub,F:st.F,sujo:st.sujo});st.sub={n,arg};if(!opt.mantem){st.F={};st.sujo=false}render();scrollTop0()}
function volta(){
  st.nav++;const p=st.pilha.pop();
  if(p){st.sub=p.sub;st.F=p.F;st.sujo=p.sujo}else{st.sub=null;st.F={};st.sujo=false}
  render();scrollTop0()}
function sairDoPainel(){st.sub=null;st.pilha=[];st.F={};st.sujo=false;st.fase="idle";back()}
function aba(t){st.nav++;st.tab=t;st.sub=null;st.pilha=[];st.F={};st.sujo=false;render();scrollTop0()}
function guardar(fn){ /* se há alteração não salva, pergunta antes de sair */
  if(!st.sujo)return fn();
  sheet(`<div class="emp emp-sheet" style="background:transparent;min-height:0"><div class="grab"></div><h2>Descartar alterações?</h2><p class="emp-lead" style="margin:6px 0 16px">Você alterou campos que ainda não foram salvos.</p>
  <div class="emp-acts" style="margin-top:0"><button class="emp-btn pri" data-act="emp:descartar">Descartar</button><button class="emp-btn" data-act="close">Continuar editando</button></div></div>`);
  st._saiDepois=fn}

/* ---------- entrada: animação do logo + carregamento real ---------- */
const prog=p=>{st.bootP=p;const el=document.querySelector(".emp-ringw");if(el)el.style.setProperty("--p",String(p))};
const statusEmp=e=>({rascunho:["Rascunho",""],enviado:["Em análise","warn"],aprovado:["Aprovado","ok"],recusado:["Solicitação recusada","bad"]})[e.status_cadastro]||["",""];
const statusVer=s=>({nao_verificada:["Não verificada",""],em_analise:["Verificação em análise","warn"],verificada:["Verificada","ok"],recusada:["Verificação recusada","bad"],necessita_atualizacao:["Precisa de atualização","warn"]})[s]||["",""];
async function iniciar(){
  if(st.fase==="painel"&&st.e&&Date.now()-st.tCache<90000){return}                  // dados recentes: entra direto, sem animação
  st.fase="boot";st.bootP=.12;st.erro="";const t0=performance.now();render();
  const r=await call("/minhas-empresas");
  if(!r.ok)return falha(r);
  st.mini=r.j;st.miniEst="ok";prog(.5);
  const L=r.j.empresas;
  if(!L.length){await fimBoot(t0);st.fase="painel";st.e=null;st.id=null;st.sub={n:"nova"};st.pilha=[];st.F={};return render()}
  let alvo=st.id&&L.find(x=>x.id===st.id)?st.id:(L.length===1?L[0].id:null);
  if(!alvo){await fimBoot(t0);st.fase="escolher";return render()}
  const ok=await abrirEmpresa(alvo,t0);if(!ok)return}
async function abrirEmpresa(id,t0){
  t0=t0||performance.now();
  if(st.fase!=="boot"){st.fase="boot";st.bootP=.4;render()}
  st.id=id;const r=await call(`/empresas/${id}`);
  if(!r.ok){falha(r);return false}
  st.e=r.j;st.per=(r.j.preferencias||{}).periodo_padrao||"30d";prog(.75);
  const n=await call(`/empresas/${id}/notificacoes`);if(n.ok)st.nao_lidas=n.j.nao_lidas||0;
  limpaCache();prog(1);
  await fimBoot(t0);
  st.fase="painel";st.tab=st.tab||"visao";st.sub=null;st.pilha=[];st.F={};st.tCache=Date.now();render();scrollTop0();return true}
async function fimBoot(t0){
  const gasto=performance.now()-t0;if(gasto<520)await dormir(520-gasto);
  const b=document.querySelector(".emp-boot");if(b&&!reduz()){b.classList.add("out");await dormir(300)}}
function falha(r){st.fase=r.status===401?"login":"erro";st.erro=h.msg(r);st.offline=r.status===0;st.semServidor=!!r.off;render()}
async function recarregarEmpresa(){
  const r=await call(`/empresas/${st.id}`);if(r.ok){st.e=r.j;st.tCache=Date.now()}return r}

/* ---------- telas de estado do painel ---------- */
function bootHtml(){return`<div class="emp"><div class="emp-boot" role="status" aria-live="polite"><div class="emp-boot-in"><div class="emp-ringw ${reduz()?"":"spin"}" style="--p:${st.bootP}"><svg viewBox="0 0 120 120" aria-hidden="true"><circle class="tr" cx="60" cy="60" r="52"/><circle class="pg" cx="60" cy="60" r="52"/></svg>${logo()}</div><div class="emp-boot-t">Abrindo o painel da empresa…</div></div></div></div>`}
function erroHtml(){
  const prev=st.semServidor;
  return`<div class="emp">${SPRITE}<div class="emp-boot"><div class="emp-boot-in" style="max-width:360px">${eic(prev?"info":"off")}<h2 class="emp-title" style="font-size:1.2rem">${prev?"Prévia sem servidor":"Não foi possível abrir o painel"}</h2>
  <p class="emp-lead" style="margin:0">${prev?"O painel da empresa trabalha com dados reais do servidor do Turiz. Esta prévia não está conectada a ele, então nenhuma informação é mostrada por aqui.":esc(st.erro)}</p>
  <div class="emp-acts" style="justify-content:center;margin-top:4px">${prev?`<button class="emp-btn pri" data-act="emp:demo">Ver com dados de exemplo</button>`:`<button class="emp-btn pri" data-act="emp:retry:boot">Tentar de novo</button>`}<button class="emp-btn" data-act="emp:sair">Voltar ao app</button></div>
  ${prev?`<p class="emp-note">Os dados de exemplo são inventados só para você ver como as telas ficam. Nada é salvo e nada vai para o servidor.</p>`:""}</div></div></div>`}
function loginHtml(){return`<div class="emp">${SPRITE}<div class="emp-boot"><div class="emp-boot-in" style="max-width:340px">${eic("lock")}<h2 class="emp-title" style="font-size:1.2rem">Entre para continuar</h2><p class="emp-lead" style="margin:0">O painel da empresa fica ligado à sua conta do Turiz. Faça login para acessar ou cadastrar sua empresa.</p>
  <div class="emp-acts" style="justify-content:center"><button class="emp-btn pri" data-act="emp:entrar">Entrar</button><button class="emp-btn" data-act="emp:sair">Voltar</button></div></div></div></div>`}
function escolherHtml(){
  const L=(st.mini&&st.mini.empresas)||[];
  return`<div class="emp emp-in">${SPRITE}<div class="emp-bar"><button class="emp-ib" data-act="emp:sair" aria-label="Voltar ao app">${eic("back")}</button><h1 style="font-size:1.05rem;flex:1">Escolha a empresa</h1></div>
  <div class="emp-main"><p class="emp-lead">Você participa de mais de uma empresa. Escolha qual painel abrir.</p><div class="emp-list">${L.map(x=>{const s=statusEmp(x);return`<button class="emp-li" data-act="emp:abrir:${x.id}"><span class="emp-av">${x.logo_id?`<img src="${U}/midia/${x.logo_id}" alt="">`:esc((x.nome_comercial||"?").slice(0,1).toUpperCase())}</span><span class="grow"><b>${esc(x.nome_comercial)}</b><small class="mut">${esc(papelNome(x.papel))} · ${esc(x.bairro||"São Paulo")}</small></span>${h.chip(s[0],s[1])}${eic("next")}</button>`}).join("")}</div>
  ${st.mini&&st.mini.pode_criar?`<div class="emp-acts"><button class="emp-btn" data-act="emp:nova">${eic("plus")} Cadastrar outra empresa</button></div>`:""}</div></div>`}
const papelNome=p=>({dono:"Proprietário",gerente:"Gerente",colaborador:"Colaborador"})[p]||p;
h.papelNome=papelNome;h.statusEmp=statusEmp;h.statusVer=statusVer;

/* ---------- casca do painel ---------- */
function topo(){
  const e=st.e,s=e?statusEmp(e):["",""],logoUrl=e&&e.logo?h.imgUrl(e.logo):"";
  return`<header class="emp-bar"><button class="emp-ib" data-act="emp:sair" aria-label="Voltar ao app">${eic("back")}</button>
  <button class="emp-co" data-act="emp:trocar" aria-label="Empresa atual: ${esc(e?e.nome_comercial:"")}. Trocar de empresa"><span class="emp-av">${logoUrl?`<img src="${esc(logoUrl)}" alt="">`:esc(((e&&e.nome_comercial)||"?").slice(0,1).toUpperCase())}</span><span style="min-width:0"><b>${esc(e?e.nome_comercial:"")}</b><small>${h.chip(s[0],s[1])}</small></span></button>
  <button class="emp-ib" data-act="emp:notif" aria-label="Notificações${st.nao_lidas?`, ${st.nao_lidas} novas`:""}">${eic("bell")}${st.nao_lidas?`<i class="emp-dot">${st.nao_lidas>9?"9+":st.nao_lidas}</i>`:""}</button></header>`}
function tabs(){return`<nav class="emp-tabs" aria-label="Painel da empresa">${TABS.map(t=>`<button data-act="emp:aba:${t[0]}" ${st.tab===t[0]?'aria-current="page"':""}>${eic(t[2])}<span>${t[1]}</span></button>`).join("")}</nav>`}
h.cab=(titulo,dir="",volta="emp:volta")=>`<header class="emp-bar"><button class="emp-ib" data-act="${volta}" aria-label="Voltar">${eic("back")}</button><h1 style="font-size:1.05rem;flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(titulo)}</h1>${dir}</header>`;
h.demoBanner=()=>st.demo?`<div class="emp-banner demo" role="note" style="padding:10px 14px;margin-bottom:12px;font-size:.84rem">${eic("info")}<div><b style="display:inline;margin-right:4px">Dados de exemplo.</b>Inventados para mostrar as telas; nada é salvo. <button class="emp-btn txt sm" style="padding:0;min-height:44px;display:inline;font-size:.84rem" data-act="emp:demooff">Sair</button></div></div>`:"";
function html(){
  switch(st.fase){
    case"boot":return bootHtml();
    case"erro":return erroHtml();
    case"login":return loginHtml();
    case"escolher":return escolherHtml();
    case"painel":{
      if(st.sub){const f=v["sub_"+st.sub.n];return`<div class="emp emp-in">${SPRITE}${f?f(st.sub.arg):""}</div>`}
      const f=v[st.tab];
      return`<div class="emp">${SPRITE}<div class="emp-app">${topo()}<main class="emp-main emp-in" id="emp-main" tabindex="-1">${h.demoBanner()}${f?f():""}</main>${tabs()}</div></div>`}
    default:return bootHtml()}}

/* ---------- ações (data-act="emp:acao:args") ---------- */
A.sair=()=>guardar(sairDoPainel);
A.volta=()=>guardar(volta);
A.descartar=()=>{closeSheet();st.sujo=false;const f=st._saiDepois;st._saiDepois=null;if(f)f()};
A.aba=a=>aba(a[0]);
A.sub=a=>sub(a[0],a[1]?Number(a[1])||a[1]:undefined);
A.retry=a=>{if(a[0]==="boot"){st.fase="idle";iniciar()}else{limpaCache(a[0]||"");redesenhar()}};
A.entrar=()=>{st.fase="idle";go("login")};
A.abrir=a=>{st.tab="visao";abrirEmpresa(Number(a[0]))};
A.trocar=()=>{const L=(st.mini&&st.mini.empresas)||[];
  sheet(`<div class="emp emp-sheet" style="background:transparent;min-height:0"><div class="grab"></div><div style="display:flex;justify-content:space-between;align-items:center"><h2>Suas empresas</h2><button class="emp-ib" data-act="close" aria-label="Fechar">${eic("close")}</button></div>
  <div class="emp-list" style="margin-top:12px">${L.map(x=>`<button class="emp-li" data-act="emp:trocarpara:${x.id}"><span class="emp-av">${esc((x.nome_comercial||"?").slice(0,1).toUpperCase())}</span><span class="grow"><b>${esc(x.nome_comercial)}</b><small class="mut">${esc(papelNome(x.papel))}</small></span>${x.id===st.id?eic("check"):""}</button>`).join("")}</div>
  ${st.mini&&st.mini.pode_criar?`<div class="emp-acts"><button class="emp-btn blk" data-act="emp:nova">${eic("plus")} Cadastrar outra empresa</button></div>`:""}</div>`)};
A.trocarpara=a=>{closeSheet();guardar(()=>{if(Number(a[0])!==st.id){st.tab="visao";abrirEmpresa(Number(a[0]))}})};
A.entrarpainel=()=>PNL.abrir();
A.novaentrada=()=>{if(st.fase!=="painel"||st.e){st.fase="painel";st.e=null;st.id=null;st.cache={}}st.sub={n:"nova"};st.pilha=[];st.F={};st.sujo=false;st.mini=st.mini||null;go("emp")};
A.nova=()=>{closeSheet();st.fase="painel";st.sub={n:"nova"};st.pilha=[];st.F={};st.sujo=false;render();scrollTop0()};
A.tg=a=>{set(st.F,a[0],!get(st.F,a[0]));st.sujo=true;redesenhar()};
A.multi=a=>{const lista=(CATALOGOS[a[0]]||[]),val=lista[Number(a[1])],cur=new Set(get(st.F,a[0])||[]);cur.has(val)?cur.delete(val):cur.add(val);set(st.F,a[0],[...cur]);st.sujo=true;redesenhar()};
const CATALOGOS={pagamentos:["Dinheiro","Pix","Cartão de débito","Cartão de crédito","Vale-refeição","Vale-alimentação"],
  caracteristicas:["Wi-Fi","Estacionamento","Ar-condicionado","Área externa","Música ao vivo","Aceita reservas","Pet friendly","Espaço kids","Delivery","Retirada no local","Aceita grupos","Aberto até tarde"],
  acessibilidade:["Entrada sem degraus","Banheiro adaptado","Vaga reservada","Cardápio em braille","Atendimento em Libras"],
  atendimento:["No local","Delivery","Retirada","Reserva","Eventos privativos"],
  info_alimentar:["Vegetariano","Vegano","Sem glúten","Sem lactose","Contém castanhas","Contém frutos do mar","Contém álcool","Picante"],
  item_caract:["Novidade","Mais pedido","Para compartilhar","Sazonal","Artesanal","Sem açúcar"]};
h.CAT=CATALOGOS;
/* ---------- upload (input file escondido) ---------- */
A.pick=a=>{const i=document.getElementById("emp-file");if(!i)return;i.dataset.alvo=a[0]||"";i.dataset.tipo=a[1]||"galeria";i.value="";i.click()};
A.arquivo=async(a,el)=>{
  const f=el.files&&el.files[0];if(!f)return;const alvo=el.dataset.alvo,tipo=el.dataset.tipo;
  if(f.size>25*1024*1024)return toast("Imagem muito grande. Escolha uma de até 25 MB.");
  toast("Enviando imagem…");const r=await enviarImagem(f,tipo,"");
  if(!r.ok)return toast(h.msg(r,"Não foi possível enviar a imagem."));
  const m=r.j;m._novo=true;
  if(alvo==="logo"||alvo==="capa"){set(st.F,alvo,m)}
  else{const l=get(st.F,alvo)||[];if(l.length>=(alvo==="galeria"?12:alvo==="midias_pub"?10:8))return toast("Limite de imagens atingido.");set(st.F,alvo,[...l,m])}
  st.sujo=true;toast(m.status==="pendente"?"Imagem enviada. Ela aparece ao público depois da aprovação.":"Imagem enviada");redesenhar()};
A.rmimg=async a=>{const [alvo,id]=[a[0],Number(a[1])];
  const atual=alvo==="logo"||alvo==="capa"?[get(st.F,alvo)]:(get(st.F,alvo)||[]),m=atual.find(x=>x&&x.id===id);
  if(m&&m._novo)call(`${P()}/midias/${id}`,{method:"DELETE"});                       // enviada nesta edição e já descartada: apaga o arquivo
  if(alvo==="logo"||alvo==="capa"){set(st.F,alvo,null)}else set(st.F,alvo,(get(st.F,alvo)||[]).filter(x=>x.id!==id));
  st.sujo=true;redesenhar()};
h.uploader=()=>`<input type="file" id="emp-file" accept="image/jpeg,image/png,image/webp" data-up="x" hidden aria-hidden="true" tabindex="-1">`;
h.galeria=(alvo,tipo,lista,max)=>`<div class="emp-gal">${(lista||[]).map(m=>`<div class="emp-ph"><img src="${esc(h.imgUrl(m))}" alt="${esc(m.alt||"Imagem enviada")}" loading="lazy">${m.status==="pendente"?h.chip("Em análise","warn"):m.status==="rejeitada"?h.chip("Recusada","bad"):""}<button type="button" data-act="emp:rmimg:${alvo}:${m.id}" aria-label="Remover imagem">${eic("close")}</button></div>`).join("")}${(lista||[]).length<max?`<button type="button" class="emp-add" data-act="emp:pick:${alvo}:${tipo}">${eic("plus")}<span>Adicionar</span></button>`:""}</div>`;

/* ---------- entrada pública do módulo ---------- */
function eventoApp(tipo,o){ /* mede o que as pessoas fazem no app: anônimo, só o necessário, nunca bloqueia a tela */
  if(PROTO||st.demo||!(window.PV&&PV.pode("analise")))return;
  if(navigator.globalPrivacyControl||navigator.doNotTrack==="1"||window.doNotTrack==="1")return;       // quem pediu para não ser medido não é medido
  try{const hoje=new Date().toLocaleDateString("sv-SE");       // o sorteio muda todo dia: nada no aparelho liga uma visita de hoje à de ontem
    let vis="";try{const g=JSON.parse(localStorage.getItem("turiz-vis")||"null");if(g&&g.d===hoje&&typeof g.v==="string")vis=g.v}catch(x){}
    if(!vis){vis=Array.from(crypto.getRandomValues(new Uint8Array(12)),b=>b.toString(16).padStart(2,"0")).join("");try{localStorage.setItem("turiz-vis",JSON.stringify({d:hoje,v:vis}))}catch(x){}}
    fetch(API_BASE+"/analitico/evento",{method:"POST",credentials:"include",keepalive:true,headers:{"Content-Type":"application/json"},body:JSON.stringify({tipo,visitante:vis,...o})}).catch(()=>{})}catch(x){}}

return{st,v,A,h,eic,SPRITE,iniciar,html,call,P,dado,limpaCache,redesenhar,periodoQS,sub,volta,aba,guardar,pedirSenha,recarregarEmpresa,abrirEmpresa,eventoApp,enviarImagem,enviarBytes,
  hold:{},_mock:null,
  act(p,el){const f=A[p[1]];if(f)f(p.slice(2),el)},
  reset(){Object.assign(st,{fase:"idle",mini:null,miniEst:"idle",id:null,e:null,tab:"visao",sub:null,pilha:[],cache:{},F:{},sujo:false,nao_lidas:0,tCache:0,prev:{},uid:null})},
  /* Configurações → EMPREENDEDOR */
  async carregarResumo(){if(st.miniEst==="carregando")return;st.miniEst="carregando";const r=await call("/minhas-empresas");st.miniEst=r.ok?"ok":(r.status===401?"anon":"erro");if(r.status===401)st.mini=null;if(r.ok){st.mini=r.j;if(st.e&&!r.j.empresas.some(x=>x.id===st.id))PNL.reset()}st.miniOff=!!r.off;if(S.route.n==="settings")render()},
  settingsHtml(){
    if(st.miniEst!=="carregando"&&(st.miniEst==="idle"||Date.now()-(st.tMini||0)>60000)){st.tMini=Date.now();queueMicrotask(()=>PNL.carregarResumo())}
    const L=st.mini&&st.mini.empresas||[],ap=L.filter(x=>x.status_cadastro==="aprovado");
    const row=(ic,t,sub,acao)=>`<button class="li" data-act="${acao}"><span class="ico">${eic(ic)}</span><span class="grow"><b>${t}</b><div class="sub">${sub}</div></span>${eic("next")}</button>`;
    let corpo;
    if(st.mini&&st.miniEst!=="anon"){
      corpo=!L.length?row("empresa","Cadastrar minha empresa","Restaurante, bar, padaria, café ou loja","emp:novaentrada")
        :ap.length?row("visao","Acessar painel da empresa",ap.length>1?`${ap.length} empresas aprovadas`:esc(ap[0].nome_comercial),"emp:entrarpainel")
        :row("doc","Acompanhar cadastro da empresa",esc(L[0].nome_comercial)+" · "+esc(statusEmp(L[0])[0]),"emp:entrarpainel")}
    else if(st.miniEst==="anon")corpo=row("empresa","Cadastrar minha empresa","Entre na sua conta para começar","emp:novaentrada");
    else if(st.miniEst==="erro")corpo=row("empresa","Área do empreendedor","Cadastre ou acesse o painel da sua empresa","emp:entrarpainel");
    else corpo=`<div class="li" aria-busy="true" aria-label="Carregando"><span class="grow"><div style="height:14px;width:60%;border-radius:7px;background:var(--line)"></div></span></div>`;
    const cup=!PROTO&&S.user?`<h2 style="font-size:1rem;margin:20px 0 8px">Cupons</h2><div class="list card">${row("ticket","Meus cupons","Códigos que você resgatou nos lugares","emp:meuscupons")}</div>`:"";
    return`${cup}<h2 style="font-size:1rem;margin:20px 0 8px">Empreendedor</h2><div class="list card">${corpo}</div>`},
  abrir(){const fresco=st.fase==="painel"&&st.e&&Date.now()-st.tCache<90000;if(!fresco)st.fase="idle";go("emp")}}
})();
V.emp=()=>{const q=PNL.st;if(q.fase==="idle"||(q.fase==="painel"&&!q.e&&!q.sub))queueMicrotask(()=>PNL.iniciar());return PNL.html()};
