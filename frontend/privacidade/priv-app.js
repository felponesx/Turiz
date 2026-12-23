/* ===== TURIZ PRIVACIDADE · central de notificações, segurança da conta, central de privacidade, XP e favoritos na conta ===== */
/* Tudo com dados REAIS da API. Na prévia sem servidor (PROTO), as telas mostram o estado vazio e explicam o que acontece com a conta:
   nenhuma notificação, sessão, atividade ou pedido é inventado. */
var PVN=(()=>{
"use strict";
const NT={itens:[],proximo:null,cat:"todas",carregado:false,carregando:false,erro:false,n:0,cats:{}};
const ICONE={seguranca:"shield",conta:"user",eventos:"calendar",restaurantes:"fork",favoritos:"heart",xp:"medal",empreendedor:"flag",admin:"lock"};
const ROTA=/^[a-z]{2,20}(:[A-Za-z0-9._-]{1,60})?$/;
const ROTAS_OK=["notifs","security","privacy","history","emp","settings","notifprefs","profile","favs"];
let iniciado=false,timer=null;
const quando=iso=>{const d=new Date(iso),s=(Date.now()-d)/1e3;if(isNaN(d))return"";if(s<60)return"agora";if(s<3600)return`há ${Math.floor(s/60)} min`;if(s<86400)return`há ${Math.floor(s/3600)} h`;
  if(s<172800)return"ontem";return d.toLocaleDateString("pt-BR",{day:"2-digit",month:"short"})};
const vazio=(icone,t,m,botao="")=>`<div class="nt-vazio"><span class="ico">${ic(icone)}</span><h3>${t}</h3><p>${m}</p>${botao}</div>`;
const semConta=t=>topbar(t)+`<div class="card">${PROTO?vazio("info","Prévia sem servidor","Esta prévia não tem servidor, então não há dados reais aqui e nada é simulado. Com a sua conta, esta tela mostra informações reais."):
  vazio("user","Entre na sua conta","Esta área usa dados da sua conta.",`<button class="btn" data-act="pvn:entrar">Entrar</button>`)}</div>`;
function abrirRota(link){if(!ROTA.test(link||""))return;const[n,id]=link.split(":");
  if(n==="event"&&id&&window.EM&&EM[id])return go("event",id);if(n==="place"&&id&&PM[id])return go("place",id);if(ROTAS_OK.includes(n))return go(n)}
/* ---------------- contagem e selo no sino */
async function contar(){if(PROTO||!S.user)return;const r=await api("/notificacoes/contagem");if(r.ok){NT.n=r.j.nao_lidas||0;selo()}}
function selo(){document.querySelectorAll('[data-go="notifs"]').forEach(b=>{let d=b.querySelector(".nt-dot");const n=NT.n;
  if(n>0){if(!d){d=document.createElement("span");d.className="nt-dot";d.setAttribute("aria-hidden","true");b.appendChild(d)}d.textContent=n>99?"99+":String(n);b.setAttribute("aria-label",`Notificações: ${n} não ${n===1?"lida":"lidas"}`)}
  else if(d){d.remove();b.setAttribute("aria-label","Notificações")}})}
/* ---------------- central */
async function carregar(mais){if(PROTO||!S.user||NT.carregando)return;NT.carregando=true;NT.erro=false;
  const q=new URLSearchParams({limite:"20"});if(NT.cat==="naolidas")q.set("nao_lidas","true");else if(NT.cat!=="todas")q.set("categoria",NT.cat);if(mais&&NT.proximo)q.set("antes_de",NT.proximo);
  const r=await api("/notificacoes?"+q);NT.carregando=false;NT.carregado=true;
  if(!r.ok){NT.erro=true}else{NT.cats=r.j.categorias||{};NT.itens=mais?[...NT.itens,...r.j.itens]:r.j.itens;NT.proximo=r.j.proximo}
  if(S.route.n==="notifs")render()}
function item(n){return`<div class="nt-item${n.lida?"":" novo"}">${n.lida?"":`<span class="nt-novo" aria-hidden="true"></span>`}<span class="ico">${ic(ICONE[n.categoria]||"bell")}</span>
  <button class="grow nt-abrir" data-act="pvn:abrir:${n.id}"><b>${esc(n.titulo)}${n.lida?"":`<span class="sr"> (não lida)</span>`}</b>${n.corpo?`<p>${esc(n.corpo)}</p>`:""}
  <time datetime="${esc(n.criado_em)}">${n.critica?`<span class="nt-crit">Segurança · </span>`:""}${quando(n.criado_em)}</time></button>
  <span class="nt-acoes">${n.lida?"":`<button class="iconbtn" data-act="pvn:lida:${n.id}" aria-label="Marcar como lida">${ic("check")}</button>`}<button class="iconbtn" data-act="pvn:apagar:${n.id}" aria-label="Apagar notificação">${ic("close")}</button></span></div>`}
function telaNotificacoes(){
  if(PROTO||!S.user)return semConta("Notificações");
  if(!NT.carregado&&!NT.carregando)carregar();
  const filtros=[["todas","Todas"],["naolidas","Não lidas"],...Object.entries(NT.cats)];
  const corpo=NT.carregando&&!NT.itens.length?`<div aria-busy="true"><div class="nt-skel"></div><div class="nt-skel"></div><div class="nt-skel"></div></div>`:
    NT.erro?vazio("info","Não foi possível carregar","Verifique sua conexão e tente de novo.",`<button class="btn soft" data-act="pvn:recarregar">Tentar de novo</button>`):
    NT.itens.length?`<div class="card" style="padding:0;overflow:hidden">${NT.itens.map(item).join("")}</div>${NT.proximo?`<button class="btn ghost block" style="margin-top:12px" data-act="pvn:mais" ${NT.carregando?"disabled":""}>Carregar mais</button>`:""}`:
    `<div class="card">${vazio("bell",NT.cat==="naolidas"?"Tudo em dia":"Nenhuma notificação",NT.cat==="todas"?"Quando algo importante acontecer na sua conta, nos seus favoritos ou no seu XP, aparece aqui.":"Nada nesta categoria por enquanto.")}</div>`;
  return topbar("Notificações",`<button class="iconbtn" data-go="notifprefs" aria-label="Preferências de aviso">${ic("sliders")}</button>`)+
  `<div class="m-chips" role="toolbar" aria-label="Filtrar notificações">${filtros.map(([k,l])=>`<button class="chip" aria-pressed="${NT.cat===k}" data-act="pvn:filtro:${k}">${esc(l)}</button>`).join("")}</div>
  <div class="nt-topo"><span class="sub">${NT.n?`${NT.n} não ${NT.n===1?"lida":"lidas"}`:"Nenhuma não lida"}</span>${NT.n?`<button class="link" data-act="pvn:todas">Marcar todas como lidas</button>`:""}</div>${corpo}`}
/* ---------------- preferências de aviso */
let PF=null;
async function carregarPrefs(){const r=await api("/notificacoes/preferencias");PF=r.ok?r.j:{erro:true};if(S.route.n==="notifprefs")render()}
function telaPrefs(){
  if(PROTO||!S.user)return semConta("Preferências de aviso");
  if(!PF){carregarPrefs();return topbar("Preferências de aviso")+`<div class="nt-skel"></div><div class="nt-skel"></div>`}
  if(PF.erro)return topbar("Preferências de aviso")+`<div class="card">${vazio("info","Não foi possível carregar","Tente de novo em instantes.",`<button class="btn soft" data-act="pvn:prefsrec">Tentar de novo</button>`)}</div>`;
  const C=[["app","No app"],["email","E-mail"],["push","Aparelho"]];
  const linha=(k,c)=>{const pr=PF.preferencias[k],trav=c.critica&&(k!=="push");
    return`<div class="nt-pref"><span><b>${esc(c.rotulo)}</b>${c.critica?`<small>Avisos de segurança não podem ser desligados</small>`:""}</span>${C.map(([canal,l])=>{
      const indisp=(canal==="email"&&!PF.email_disponivel)||(canal==="push"&&!PF.push_disponivel),trava=c.critica&&canal!=="push";
      return`<button class="switch" role="switch" aria-checked="${!!pr[canal]&&!indisp}" aria-label="${esc(c.rotulo)}: ${l}" ${trava||indisp?"disabled":""} data-act="pvn:psw:${k}:${canal}"></button>`}).join("")}</div>`};
  return topbar("Preferências de aviso")+`<p class="sub" style="margin-bottom:12px">Escolha o que receber e por onde. Avisos de segurança chegam sempre, no app e por e-mail.</p>
  <div class="card pad"><div class="nt-pref h"><span></span>${C.map(([,l])=>`<span>${l}</span>`).join("")}</div>${Object.entries(PF.categorias).map(([k,c])=>linha(k,c)).join("")}</div>
  ${!PF.email_disponivel?`<p class="note" style="margin-top:10px">E-mail: o envio ainda não está configurado neste servidor.</p>`:""}
  ${PF.push_disponivel?`<p class="note" style="margin-top:6px">Aparelho: ao ligar, o navegador pede sua permissão. Você pode desligar aqui ou nas configurações do navegador.</p>`:`<p class="note" style="margin-top:6px">Aparelho: avisos fora do app ainda não estão disponíveis neste servidor.</p>`}`}
async function inscreverPush(){
  if(!("serviceWorker" in navigator)||!("PushManager" in window)||!("Notification" in window)){toast("Este navegador não recebe avisos fora do app.");return false}
  const k=await api("/notificacoes/push/chave");if(!k.ok||!k.j.disponivel){toast("Avisos no aparelho indisponíveis.");return false}
  const perm=await Notification.requestPermission();if(perm!=="granted"){toast("Permissão negada no navegador. Nada foi ativado.");return false}
  try{const reg=await navigator.serviceWorker.register("/sw-turiz.js?app="+encodeURIComponent(location.pathname),{scope:"/"});await navigator.serviceWorker.ready;
    const b64=k.j.chave.replace(/-/g,"+").replace(/_/g,"/"),raw=atob(b64+"=".repeat((4-b64.length%4)%4)),chave=Uint8Array.from(raw,c=>c.charCodeAt(0));
    const sub=(await reg.pushManager.getSubscription())||await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:chave});
    const j=sub.toJSON(),r=await api("/notificacoes/push/inscricao",{method:"POST",body:{endpoint:j.endpoint,p256dh:j.keys.p256dh,auth:j.keys.auth}});
    if(!r.ok){toast(msgApi(r,"Não foi possível ativar."));return false}return true}catch(e){toast("Não foi possível ativar os avisos no aparelho.");return false}}
/* ---------------- segurança da conta */
const SG={sess:null,ativ:null};
const ACOES={"login":"Entrada na conta","login novo_dispositivo":"Entrada em dispositivo novo","login credenciais":"Senha incorreta","login mfa":"Código de verificação incorreto","login bloqueada":"Tentativa com acesso pausado",
  "trocar_senha":"Senha alterada","recuperar_senha_pedido":"Pedido de redefinição de senha","recuperar_senha_concluida":"Senha redefinida","trocar_email_pedido":"Pedido de troca de e-mail","trocar_email":"E-mail alterado",
  "verificar_email":"E-mail confirmado","mfa_ativado":"Verificação em duas etapas ativada","mfa_desativado":"Verificação em duas etapas desativada","mfa_desativar":"Tentativa de desativar a verificação","logout_todos":"Saída de todos os dispositivos",
  "sessao_encerrada":"Sessão encerrada","reautenticar":"Confirmação de senha","excluir_conta":"Tentativa de excluir a conta","cadastro":"Conta criada","preferencias_notificacao":"Preferências de aviso alteradas",
  "push_inscrito":"Avisos no aparelho ativados"};
const rotuloAcao=a=>{a=String(a||"").trim();if(ACOES[a])return ACOES[a];const b=a.split(" ")[0];if(b.startsWith("lgpd_pedido"))return"Pedido de privacidade aberto";if(b.startsWith("nota_"))return"Nota fiscal enviada";return ACOES[b]||"Atividade na conta"};
async function carregarSeg(){const [s,a]=await Promise.all([api("/conta/sessoes"),api("/conta/atividade")]);SG.sess=s.ok?s.j:[];SG.ativ=a.ok?a.j:[];if(S.route.n==="security")render()}
function telaSeguranca(){
  if(PROTO||!S.user)return semConta("Segurança da conta");
  if(SG.sess===null){SG.sess=undefined;carregarSeg()}
  const mfa=S.user.mfa_ativo,ss=SG.sess||[],at=SG.ativ||[];
  return topbar("Segurança da conta")+`<div class="card sg-resumo ${mfa?"sg-ok":"sg-atencao"}"><span class="ico">${ic(mfa?"shield":"lock")}</span><div><b>${mfa?"Proteção reforçada":"Reforce a proteção da sua conta"}</b>
  <div class="sub">${mfa?"Sua conta pede senha e um código do app autenticador.":"Ative a verificação em duas etapas: mesmo com a senha, ninguém entra sem o código do seu celular."}</div></div></div>
  <h2 class="sg-h">Acesso</h2><div class="list card">${li("lock","Trocar senha","Os outros dispositivos saem da conta","act:senhanova")}
  ${li("shield","Verificação em duas etapas",mfa?"Ativa · app autenticador":"Desativada",mfa?"act:pvn:mfaoff":"act:pvn:mfa")}
  ${li("bell","Alertas de segurança","Novo acesso, senha, e-mail e verificação: sempre no app e por e-mail","notifprefs")}</div>
  <h2 class="sg-h">Dispositivos conectados</h2><div class="list card">${SG.sess===undefined?`<div class="li"><span class="grow sub">Carregando…</span></div>`:ss.length?ss.map(x=>`<div class="li"><span class="ico">${ic("phone")}</span><span class="grow"><b>${esc(nomeDisp(x.dispositivo))}</b><div class="sub">Último uso: ${esc(new Date(x.ultimo_uso_em).toLocaleString("pt-BR"))}</div></span>${x.atual?`<span class="pill ok">Este</span>`:`<button class="btn soft" data-act="pvn:sair:${x.id}">Encerrar</button>`}</div>`).join(""):`<div class="li"><span class="grow sub">Nenhuma outra sessão.</span></div>`}</div>
  <button class="btn ghost block" style="margin-top:10px" data-act="sairtodos">Sair de todos os dispositivos</button>
  <h2 class="sg-h">Atividade recente</h2><div class="card" style="padding:0">${at.length?at.slice(0,15).map(x=>`<div class="sg-ativ"><span class="${x.resultado==="falha"?"falha":x.resultado==="alerta"?"alerta":""}">${esc(rotuloAcao(x.acao))}</span><small>${esc(new Date(x.quando).toLocaleString("pt-BR",{day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"}))}</small></div>`).join(""):`<div class="sg-ativ"><span class="sub">${SG.ativ===null?"Carregando…":"Sem atividade registrada."}</span></div>`}</div>
  <p class="note" style="margin-top:8px">Não reconhece algo? Troque a senha e saia de todos os dispositivos.</p>`}
function nomeDisp(ua){ua=String(ua||"");const so=/iPhone|iPad/.test(ua)?"iPhone/iPad":/Android/.test(ua)?"Android":/Windows/.test(ua)?"Windows":/Mac OS/.test(ua)?"Mac":/Linux/.test(ua)?"Linux":"Dispositivo";
  const nav=/Edg\//.test(ua)?"Edge":/Firefox\//.test(ua)?"Firefox":/Chrome\//.test(ua)?"Chrome":/Safari\//.test(ua)?"Safari":"";return nav?`${nav} · ${so}`:so}
const cab=t=>`<div class="grab"></div><div class="row between"><h2>${t}</h2><button class="iconbtn" data-act="close" aria-label="Fechar">${ic("close")}</button></div>`;
const campo=(id,l,tipo="text",auto="off",extra="")=>`<div class="field"><label for="${id}">${l}</label><input id="${id}" type="${tipo}" autocomplete="${auto}" ${extra}></div>`;
function pedirSenha(depois,texto){sheet(cab("Confirme sua senha")+`<p class="sub" style="margin:6px 0 12px">${texto||"Por segurança, pedimos a senha de novo antes desta ação."}</p>
  <form data-pv-form="senha">${campo("pv-senha","Senha","password","current-password","required")}<p class="err" role="alert" id="pv-senha-e"></p><button class="btn block" type="submit">Confirmar</button></form>`);PVN._depois=depois}
async function mfaIniciar(){const r=await api("/conta/mfa/iniciar",{method:"POST"});
  if(r.reauth)return pedirSenha(mfaIniciar,"Para ativar a verificação em duas etapas, confirme sua senha.");
  if(!r.ok){toast(msgApi(r,"Não foi possível iniciar."));return}
  const {segredo,otpauth_uri}=r.j,grupos=segredo.match(/.{1,4}/g).join(" ");
  sheet(cab("Verificação em duas etapas")+`<ol class="sg-passos"><li>Abra um app autenticador (Google Authenticator, Microsoft Authenticator, 1Password, Authy…).</li><li>Toque em “Abrir no app autenticador” ou adicione a chave abaixo manualmente.</li><li>Digite o código de 6 dígitos que aparecer.</li></ol>
  <a class="btn soft block" href="${esc(otpauth_uri)}" rel="noopener">Abrir no app autenticador</a><p class="sub" style="margin:12px 0 6px">Chave para digitar no app</p><div class="sg-codigo" id="pv-chave">${esc(grupos)}</div>
  <button class="link" style="margin:8px 0 14px" data-act="pvn:copiar:pv-chave">Copiar chave</button>
  <form data-pv-form="mfa">${campo("pv-cod","Código de 6 dígitos","text","one-time-code",'inputmode="numeric" pattern="[0-9 ]{6,7}" maxlength="7" required')}<p class="err" role="alert" id="pv-cod-e"></p><button class="btn block" type="submit">Ativar</button></form>`)}
function mfaOffSheet(){if(S.user&&S.user.papel==="admin"){toast("Administradores precisam manter a verificação em duas etapas.");return}
  sheet(cab("Desativar verificação em duas etapas")+`<p class="sub" style="margin:6px 0 12px">Sua conta ficará protegida só pela senha. Confirme com a senha e um código do app (ou um código de recuperação).</p>
  <form data-pv-form="mfaoff">${campo("pv-ms","Senha","password","current-password","required")}${campo("pv-mc","Código","text","one-time-code","required")}<p class="err" role="alert" id="pv-mo-e"></p>
  <button class="btn block" type="submit" style="background:var(--bad);color:#fff">Desativar</button></form>`)}
function codigosSheet(cods){const txt=cods.join("\n");
  sheet(cab("Guarde seus códigos de recuperação")+`<p class="sub" style="margin:6px 0 8px">Cada código entra uma única vez, se você perder o celular. <b>Eles não serão mostrados de novo.</b></p>
  <div class="sg-codigos" id="pv-cods">${cods.map(c=>`<code>${esc(c)}</code>`).join("")}</div>
  <div class="row" style="gap:8px"><button class="btn soft grow" data-act="pvn:copiar:pv-cods">Copiar</button><button class="btn soft grow" data-act="pvn:baixarcods">Baixar</button></div>
  <button class="btn block" style="margin-top:12px" data-act="close">Já guardei</button>`);PVN._cods=txt}
function baixar(nome,texto,tipo){const b=new Blob([texto],{type:tipo}),u=URL.createObjectURL(b),a=document.createElement("a");a.href=u;a.download=nome;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),2000)}
/* ---------------- central de privacidade */
const PR={pedidos:null,consents:null};
async function carregarPriv(){const [p,c]=await Promise.all([api("/privacidade/solicitacoes"),api("/privacidade/consentimentos")]);PR.pedidos=p.ok?p.j:{tipos:{},itens:[]};PR.consents=c.ok?c.j:[];if(S.route.n==="privacy")render()}
const STATUS={aberta:["Aberto","gold"],em_andamento:["Em andamento","gold"],concluida:["Concluído","ok"],recusada:["Não atendido","mute"]};
function telaPrivacidade(){
  const c=PV.escolha(),resumo=c?["preferencias","analise"].filter(k=>c.c[k]).map(k=>PV.CATS.find(x=>x[0]===k)[1]):null;
  const cookies=`<h2 class="sg-h">Cookies e armazenamento</h2><div class="list card">${li("gear","Preferências de cookies",c?`Essenciais${resumo.length?" + "+resumo.join(" + "):" apenas"} · desde ${new Date(c.d).toLocaleDateString("pt-BR")}`:"Ainda não escolhido","act:pv:prefs")}${li("list","Política de cookies","O que guardamos e por quê","act:legal:cookies")}</div>`;
  const docs=`<h2 class="sg-h">Documentos</h2><div class="list card">${li("shield","Política de privacidade","","act:legal:priv")}${li("list","Termos de uso","","act:legal:termos")}${li("people","Dados da empresa e encarregado","","act:legal:emp")}</div>`;
  if(PROTO||!S.user)return topbar("Central de privacidade")+`<div class="card pad"><b>Seus dados, suas escolhas</b><p class="sub" style="margin-top:4px">${PROTO?"Prévia sem servidor: exportar, corrigir, excluir e pedidos funcionam com a sua conta no app publicado.":"Entre na sua conta para exportar, corrigir ou excluir seus dados."}</p></div>`+cookies+docs;
  if(PR.pedidos===null){PR.pedidos=undefined;carregarPriv()}
  const ped=PR.pedidos&&PR.pedidos.itens||[];
  return topbar("Central de privacidade")+`<div class="card pad"><b>Seus dados, suas escolhas</b><p class="sub" style="margin-top:4px">Guardamos o mínimo: conta, favoritos, notificações, experiências de XP (sem a nota) e registros de segurança. Veja tudo na exportação.</p></div>
  <h2 class="sg-h">Seus dados</h2><div class="list card">${li("upload","Exportar meus dados","Arquivo JSON com tudo o que guardamos sobre você","act:pvn:exportar")}${li("user","Corrigir nome",esc(S.user.nome||"Sem nome"),"act:pvn:nome")}
  ${li("info","Trocar e-mail",esc(S.user.email||""),"act:pvn:email")}${li("close","Excluir minha conta","Apaga seus dados na hora","act:pvn:excluir")}</div>
  ${cookies}
  <h2 class="sg-h">Pedidos ao encarregado de dados</h2><p class="sub" style="margin:-4px 0 10px">Para o que não dá para fazer aqui: oposição, informação sobre compartilhamento, revisão de decisão e outros. Respondemos em até 15 dias.</p>
  <div class="card" style="padding:0">${PR.pedidos===undefined?`<div class="pv-pedido sub">Carregando…</div>`:ped.length?ped.map(x=>`<div class="pv-pedido"><div class="row between"><b>${esc(x.rotulo)}</b><span class="pill ${STATUS[x.status][1]}">${STATUS[x.status][0]}</span></div>
    <div class="sub" style="margin-top:4px">Aberto em ${new Date(x.criado_em).toLocaleDateString("pt-BR")} · prazo ${new Date(x.prazo_em).toLocaleDateString("pt-BR")}</div>${x.resposta?`<p style="margin-top:6px;font-size:.82rem">${esc(x.resposta)}</p>`:""}</div>`).join(""):`<div class="pv-pedido sub">Nenhum pedido aberto.</div>`}</div>
  <button class="btn soft block" style="margin-top:10px" data-act="pvn:pedido">Abrir um pedido</button>${docs}`}
function pedidoSheet(){const tipos=(PR.pedidos&&PR.pedidos.tipos)||{};
  sheet(cab("Novo pedido de privacidade")+`<form data-pv-form="pedido"><div class="sg-campo"><label class="sub" for="pv-tipo">Assunto</label><select id="pv-tipo" required>${Object.entries(tipos).map(([k,l])=>`<option value="${esc(k)}">${esc(l)}</option>`).join("")}</select></div>
  <div class="sg-campo"><label class="sub" for="pv-msg">Detalhes (opcional)</label><textarea id="pv-msg" maxlength="1000" placeholder="Conte o que você precisa. Não envie senhas nem documentos."></textarea></div>
  <p class="err" role="alert" id="pv-ped-e"></p><button class="btn block" type="submit">Enviar pedido</button></form>`)}
async function exportar(){const r=await api("/conta/exportar");if(r.reauth)return pedirSenha(exportar,"Para baixar seus dados, confirme sua senha.");
  if(!r.ok){toast(msgApi(r,"Não foi possível exportar."));return}baixar(`turiz-meus-dados-${new Date().toISOString().slice(0,10)}.json`,JSON.stringify(r.j,null,2),"application/json");toast("Arquivo baixado")}
/* ---------------- XP real (produção) */
const XP={itens:null};
async function carregarXP(){if(PROTO||!S.user)return;const r=await api("/xp");if(!r.ok){if(XP.itens===undefined){XP.itens=[];if(S.route.n==="history")render()}return}XP.itens=r.j.itens;S.xp=r.j.xp;S.pending=r.j.pendente;
  const nome=ref=>PM[ref]?PM[ref].name:"Lugar";
  S.hist=r.j.itens.map(e=>({id:"x"+e.id,placeId:PM[e.lugar]?e.lugar:null,label:nome(e.lugar),date:new Date(e.criado_em).toLocaleDateString("pt-BR"),value:null,status:e.status==="aceita"?"validated":"pending",xp:e.pontos,rated:false,sv:e.status}));
  S.ledger=r.j.itens.filter(e=>e.status!=="recusada").map(e=>({t:(e.status==="aceita"?"Experiência validada em ":"Em análise: ")+nome(e.lugar),a:e.pontos,s:e.status==="aceita"?"ok":"pend",d:new Date(e.criado_em).toLocaleDateString("pt-BR").slice(0,5)}));
  if(["profile","history"].includes(S.route.n))render()}
const STX={pendente:["Aguardando validação","gold"],revisao:["Em revisão","gold"],aceita:["Validada","ok"],recusada:["Não validada","mute"]};
function telaHistorico(){if(!S.user)return semConta("Histórico");if(XP.itens===null){XP.itens=undefined;carregarXP()}
  const it=XP.itens||[];return topbar("Histórico")+`<p class="sub" style="margin-bottom:12px">Experiências registradas com nota fiscal. O XP entra no seu total quando a nota é validada.</p>${it.length?`<div class="list card">${it.map(e=>`<div class="li"><span class="ico">${ic("medal")}</span><span class="grow"><b>${esc(PM[e.lugar]?PM[e.lugar].name:"Lugar")}</b><div class="sub">${new Date(e.criado_em).toLocaleDateString("pt-BR")} · ${e.pontos} XP</div></span><span class="pill ${STX[e.status][1]}">${STX[e.status][0]}</span></div>`).join("")}</div>`:
  `<div class="card">${vazio("medal",XP.itens===undefined?"Carregando…":"Nenhuma experiência ainda","Peça a nota fiscal com QR Code e registre pela página do lugar.")}</div>`}`}
async function enviarNota(){const f=S.flow,p=PM[f.placeId];f.stage="proc";render();
  const r=await api("/xp/notas",{method:"POST",body:{texto_qr:String((f.doc&&f.doc.chave)||f.qr||"").slice(0,1000),lugar:String(p.id).slice(0,60)}});
  if(r.status===401){S.flow=null;toast("Entre na sua conta para registrar experiências.");go("login",null,true);return}
  if(!r.ok){if(f.doc&&f.doc.chave&&r.status!==409)S.docs.delete(f.doc.chave);f.stage="err";f.err={t:r.status===409?"Esta nota já foi usada":r.status===429?"Muitas notas em pouco tempo":"Não foi possível registrar",m:msgApi(r,"Tente novamente em instantes."),icon:"shield"};render();return}
  const x=r.j;f.res={status:"pending",xp:x.pontos,parts:[["Experiência registrada",100],...(x.pontos>100?[["Lugar novo para você",x.pontos-100]]:[])],value:null,
    reason:x.status==="revisao"?"Esta experiência passou por uma checagem extra e será revisada por uma pessoa da equipe.":"A chave da nota é válida. A confirmação é feita pela equipe, já que a consulta à base oficial da SEFAZ ainda não está integrada.",spec:""};
  f.stage="done";S.stack=[];render();scrollTop0();carregarXP();contar()}
/* ---------------- favoritos na conta (produção): salvos no servidor, aparecem em qualquer aparelho */
const TIPO={p:"lugar",e:"evento",d:"prato"},PREF={lugar:"p",evento:"e",prato:"d"};
async function carregarFavs(){const r=await api("/conta/favoritos");if(!r.ok)return;r.j.forEach(f=>{if(PREF[f.tipo])S.fav.add(PREF[f.tipo]+":"+f.ref)});if(TABROUTES.includes(S.route.n)||S.route.n==="favs")render()}
function syncFav(key){if(PROTO||!S.user)return;const i=key.indexOf(":"),t=TIPO[key.slice(0,i)],ref=key.slice(i+1);if(!t||!/^[A-Za-z0-9._:/@+\-]{1,100}$/.test(ref))return;
  api(`/conta/favoritos/${t}/${encodeURIComponent(ref)}`,{method:S.fav.has(key)?"PUT":"DELETE"})}
/* ---------------- entrada na conta, ciclo e formulários */
function aoEntrar(){if(iniciado||PROTO||!S.user)return;iniciado=true;contar();carregarFavs();carregarXP();clearInterval(timer);
  timer=setInterval(()=>{if(document.visibilityState==="visible"&&S.user)contar()},90000)}
function entrou(n){if(n==="notifs"){NT.carregado=false;NT.proximo=null}else if(n==="notifprefs")PF=null;else if(n==="security"){SG.sess=null;SG.ativ=null}else if(n==="privacy")PR.pedidos=null;else if(n==="history")XP.itens=null}
function aoSair(){iniciado=false;clearInterval(timer);NT.itens=[];NT.carregado=false;NT.n=0;PF=null;SG.sess=null;SG.ativ=null;PR.pedidos=null;XP.itens=null}
async function enviarForm(form){const tipo=form.dataset.pvForm,b=form.querySelector("button[type=submit]"),err=form.querySelector(".err"),v=id=>(document.getElementById(id)||{}).value||"";
  if(err)err.textContent="";b.disabled=true;let r;
  try{
  if(tipo==="senha"){r=await api("/conta/reautenticar",{method:"POST",body:{senha:v("pv-senha")}});if(r.ok){closeSheet();const d=PVN._depois;PVN._depois=null;if(d)setTimeout(d,250)}else err.textContent=r.status===401?"Senha incorreta.":msgApi(r,"Não foi possível confirmar.")}
  else if(tipo==="mfa"){r=await api("/conta/mfa/confirmar",{method:"POST",body:{codigo:v("pv-cod").replace(/\s/g,"")}});if(r.ok){S.user.mfa_ativo=true;codigosSheet(r.j.codigos_de_recuperacao);SG.ativ=null;SG.sess=null}else err.textContent=r.status===401?"Código incorreto. Confira o horário do celular e tente de novo.":msgApi(r,"Não foi possível ativar.")}
  else if(tipo==="mfaoff"){r=await api("/conta/mfa/desativar",{method:"POST",body:{senha:v("pv-ms"),codigo:v("pv-mc").replace(/\s/g,"")}});if(r.ok){S.user.mfa_ativo=false;closeSheet();toast("Verificação em duas etapas desativada");render()}else err.textContent=r.status===401?"Senha ou código incorretos.":msgApi(r,"Não foi possível desativar.")}
  else if(tipo==="pedido"){r=await api("/privacidade/solicitacoes",{method:"POST",body:{tipo:v("pv-tipo"),mensagem:v("pv-msg").slice(0,1000)}});if(r.ok){closeSheet();toast("Pedido enviado. Respondemos em até 15 dias.");PR.pedidos=null;render()}else err.textContent=msgApi(r,"Não foi possível enviar.")}
  else if(tipo==="nome"){r=await api("/conta/eu",{method:"PATCH",body:{nome:v("pv-nome").trim().slice(0,80)}});if(r.ok){S.user=r.j;closeSheet();toast("Nome atualizado");render()}else err.textContent=msgApi(r,"Não foi possível salvar.")}
  else if(tipo==="email"){r=await api("/conta/email",{method:"POST",body:{senha:v("pv-es"),novo_email:v("pv-en").trim()}});
    if(r.ok){sheet(cab("Confirme o novo e-mail")+`<p class="sub" style="margin:6px 0 12px">Se o endereço puder ser usado, enviamos um código para ele. A troca só vale depois da confirmação.</p><form data-pv-form="emailcod">${campo("pv-ec","Código recebido","text","one-time-code","required")}<p class="err" role="alert"></p><button class="btn block" type="submit">Confirmar</button></form>`)}
    else err.textContent=r.status===401?"Senha incorreta.":msgApi(r,"Não foi possível pedir a troca.")}
  else if(tipo==="emailcod"){r=await api("/conta/email/confirmar",{method:"POST",body:{token:v("pv-ec").trim()}});if(r.ok){const e=await api("/conta/eu");if(e.ok)S.user=e.j;closeSheet();toast("E-mail atualizado");render()}else err.textContent=msgApi(r,"Código inválido ou expirado.")}
  }finally{b.disabled=false}}
document.addEventListener("submit",e=>{const f=e.target.closest&&e.target.closest("form[data-pv-form]");if(!f)return;e.preventDefault();enviarForm(f)});
async function act(p,el){const[,a,b,c]=p;
  switch(a){
    case"entrar":go("login",null,true);break;
    case"filtro":NT.cat=b;NT.itens=[];NT.proximo=null;NT.carregado=false;render();break;
    case"recarregar":NT.carregado=false;render();break;
    case"mais":carregar(true);break;
    case"abrir":{const n=NT.itens.find(x=>String(x.id)===b);if(!n)break;if(!n.lida){n.lida=true;NT.n=Math.max(0,NT.n-1);api(`/notificacoes/${n.id}/lida`,{method:"POST"})}if(n.link)abrirRota(n.link);else render();break}
    case"lida":{const n=NT.itens.find(x=>String(x.id)===b);if(n&&!n.lida){n.lida=true;NT.n=Math.max(0,NT.n-1);render();api(`/notificacoes/${b}/lida`,{method:"POST"})}break}
    case"apagar":{const n=NT.itens.find(x=>String(x.id)===b);NT.itens=NT.itens.filter(x=>String(x.id)!==b);if(n&&!n.lida)NT.n=Math.max(0,NT.n-1);render();const r=await api(`/notificacoes/${b}`,{method:"DELETE"});if(!r.ok)toast("Não foi possível apagar.");break}
    case"todas":{const r=await api("/notificacoes/lidas",{method:"POST",body:{}});if(r.ok){NT.itens.forEach(n=>n.lida=true);NT.n=0;render();toast("Tudo marcado como lido")}break}
    case"prefsrec":PF=null;render();break;
    case"psw":{if(!PF||el.disabled)break;const on=el.getAttribute("aria-checked")!=="true";if(c==="push"&&on&&!(await inscreverPush()))break;
      el.setAttribute("aria-checked",on);const r=await api("/notificacoes/preferencias",{method:"PUT",body:{preferencias:{[b]:{[c]:on}}}});
      if(r.ok){PF.preferencias=r.j.preferencias}else{el.setAttribute("aria-checked",!on);toast(msgApi(r,"Não foi possível salvar."))}break}
    case"mfa":mfaIniciar();break;
    case"mfaoff":mfaOffSheet();break;
    case"sair":{const r=await api("/conta/sessoes/"+b,{method:"DELETE"});if(r.ok){SG.sess=null;render();toast("Sessão encerrada")}break}
    case"copiar":{const t=(document.getElementById(b)||{}).innerText||"";try{await navigator.clipboard.writeText(t.trim());toast("Copiado")}catch(e){toast("Selecione e copie manualmente.")}break}
    case"baixarcods":baixar("turiz-codigos-de-recuperacao.txt","Códigos de recuperação do TURIZ (cada um vale uma vez)\n\n"+(PVN._cods||""),"text/plain");break;
    case"exportar":exportar();break;
    case"excluir":sheet(excluirSheet());break;
    case"pedido":pedidoSheet();break;
    case"nome":sheet(cab("Corrigir nome")+`<form data-pv-form="nome">${campo("pv-nome","Nome","text","name",`maxlength="80" value="${esc(S.user.nome||"")}"`)}<p class="err" role="alert"></p><button class="btn block" type="submit">Salvar</button></form>`);break;
    case"email":sheet(cab("Trocar e-mail")+`<p class="sub" style="margin:6px 0 12px">Enviaremos um código para o novo endereço e um aviso para o atual.</p><form data-pv-form="email">${campo("pv-en","Novo e-mail","email","email","required")}${campo("pv-es","Senha atual","password","current-password","required")}<p class="err" role="alert"></p><button class="btn block" type="submit">Enviar código</button></form>`);break;
  }}
return{act,entrou,telaNotificacoes,telaPrefs,telaSeguranca,telaPrivacidade,telaHistorico,enviarNota,syncFav,aoEntrar,aoSair,contar,selo,abrirRota,carregarXP,vazio,iniciado:()=>iniciado,xpItens:()=>XP.itens||[],NT,_depois:null,_cods:""};
})();

/* ===== ligação com as telas do app (substitui telas simuladas por dados reais ou por estados vazios honestos) ===== */
(()=>{
"use strict";
const sec=t=>`<h2 class="sg-h">${t}</h2>`;
/* experiências que contam: na produção, as do servidor; na prévia, o histórico local (o de exemplo aparece marcado como exemplo) */
const feitas=()=>PROTO?S.hist.map(h=>({lugar:h.placeId,ok:h.status==="validated"})):PVN.xpItens().map(e=>({lugar:e.lugar,ok:e.status==="aceita"}));
const SPEC_DE=p=>p?[p.spec,p.spec==="japa"?"gastro":null].filter(Boolean):[];
function especializacoes(){const c={};SPECS.forEach(([k])=>c[k]=0);feitas().filter(x=>x.ok).forEach(x=>SPEC_DE(PM[x.lugar]).forEach(k=>{if(k in c)c[k]=Math.min(SPEC_MAX,c[k]+1)}));return c}
function conquistas(){const ok=feitas().filter(x=>x.ok),lug=new Set(ok.map(x=>x.lugar)),tipo=t=>ok.filter(x=>PM[x.lugar]&&t(PM[x.lugar])).length;
  return[["Explorador","compass","1 experiência validada",ok.length>=1],["Gastronômico","fork","3 experiências em restaurantes",tipo(p=>p.type==="Restaurante")>=3],
    ["Noturno","music","1 experiência em bar, balada ou show",tipo(p=>["shows","bares","baladas"].includes(p.spec))>=1],["Colecionador","medal","10 lugares diferentes",lug.size>=10],
    ["Mestre TURIZ","trophy","Nível máximo",!lvl(S.xp).next]].map(([n,i,c,feito])=>({n,i,c,ok:feito}))}
PVN.conquistas=conquistas;
V.notifs=PVN.telaNotificacoes;V.notifprefs=PVN.telaPrefs;V.security=PVN.telaSeguranca;V.privacy=PVN.telaPrivacidade;
if(!PROTO){V.history=PVN.telaHistorico;S.rewards=[];S.sessions=[]}
V.specs=()=>{const c=especializacoes();return topbar("Especializações")+`<p class="sub" style="margin-bottom:14px">Progresso por categoria. Só experiências validadas contam.</p><div class="list card">${SPECS.map(([k,n])=>`<div class="li"><span class="ico">${ic(k==="shows"?"mic":k==="rooftop"?"flag":k==="bares"?"glass":k==="baladas"?"music":k==="japa"?"fork":"trophy")}</span><span class="grow"><b>${n}</b><div class="bar" style="margin-top:7px"><i style="width:${c[k]/SPEC_MAX*100}%"></i></div></span><b style="font-variant-numeric:tabular-nums">${c[k]}/${SPEC_MAX}</b></div>`).join("")}</div>`};
V.badges=()=>{const B=conquistas();return topbar("Conquistas")+`<p class="sub" style="margin-bottom:14px">Conquistadas: ${B.filter(b=>b.ok).length} de ${B.length}. Só experiências validadas contam.</p><div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(120px,1fr))">${B.map(b=>`<div class="card pad medal ${b.ok?"":"lock"}">${medalSVG(b.i,!b.ok)}<span>${b.n}</span><span class="note">${b.ok?"Conquistada":b.c}</span></div>`).join("")}</div>`};
V.missions=()=>{const ok=feitas().filter(x=>x.ok),lug=new Set(ok.map(x=>x.lugar)).size,M=[["Registre sua primeira experiência validada",ok.length,1],["Conheça 3 lugares diferentes",lug,3],["Conheça 10 lugares diferentes",lug,10],["Registre 25 experiências validadas",ok.length,25]].map(m=>[m[0],Math.min(m[1],m[2]),m[2]]);
  const t=S.tab.miss,l=M.filter(m=>t==="ativas"?m[1]<m[2]:m[1]>=m[2]);
  return topbar("Metas")+segs("miss",[["ativas","Em andamento"],["feitas","Concluídas"]])+`<p class="sub" style="margin:12px 0">Metas de exploração. Elas mostram seu progresso; o XP vem de cada experiência validada.</p>`+(l.length?`<div class="list card">${l.map(m=>`<div class="li"><span class="ico">${ic("flame")}</span><span class="grow"><b>${m[0]}</b><div class="bar" style="margin-top:7px"><i style="width:${m[1]/m[2]*100}%"></i></div><div class="note" style="margin-top:4px">${m[1]}/${m[2]}</div></span></div>`).join("")}</div>`:`<div class="card">${PVN.vazio("flame",t==="ativas"?"Tudo concluído":"Nenhuma meta concluída ainda","Registre experiências com nota fiscal para avançar.")}</div>`)};
V.ranking=()=>topbar("Ranking")+`<div class="card">${PVN.vazio("people","Ranking ainda não disponível","Ainda não mostramos posições de outras pessoas. Quando o ranking existir, você vai escolher se aparece nele, e só nome e XP serão exibidos.")}</div>`;
V.rewards=()=>topbar("Recompensas")+`<div class="card pad"><b>Cupons dos estabelecimentos</b><p class="sub" style="margin-top:4px">Os cupons ficam na página de cada lugar parceiro. Os que você pegou aparecem em Meus cupons, com o código para mostrar no balcão.</p>
  <div class="row wrap" style="margin-top:12px;gap:8px"><button class="btn" data-act="emp:meuscupons">Meus cupons</button><button class="btn ghost" data-go="explore">Explorar lugares</button></div></div>`;
/* registro com nota fiscal: na produção não há amigos simulados, nota de exemplo nem avaliação local; o servidor decide */
const reg0=V.register;
V.register=()=>{let h=reg0();if(!PROTO&&S.flow&&S.flow.stage==="scan")h=h.replace(/<button class="btn soft block" data-act="sample">[\s\S]*?<\/button>/,"")
  .replace(/<p class="note">A câmera ao vivo[\s\S]*?<\/p>/,`<p class="note">Envie uma foto em que o QR Code da nota apareça inteiro. A leitura acontece neste aparelho: a imagem não é enviada, só o texto do QR Code. Guardamos apenas um código que impede o reuso da nota, nunca a nota em si.</p>`);
  if(!PROTO&&S.flow&&S.flow.stage==="done")h=h.replace(/O XP fica pendente e é liberado quando a validação terminar\./,"O XP fica pendente até a validação.");return h};
const hq0=handleQR;handleQR=function(t){if(S.flow)S.flow.qr=String(t||"").slice(0,1000);return hq0(t)};
const ad0=afterDoc;afterDoc=function(){if(!PROTO)return PVN.enviarNota();return ad0()};
/* configurações: só o que funciona de verdade */
V.settings=()=>{const th=currentTheme(),osRed=matchMedia("(prefers-reduced-motion:reduce)").matches,lembra=PV.pode("preferencias"),c=PV.escolha();
  const resumo=c?["preferencias","analise"].filter(k=>c.c[k]).map(k=>PV.CATS.find(x=>x[0]===k)[1]):null;
  const perm=[["camera","Câmera","Não pedimos. Para registrar uma experiência, você escolhe uma foto da nota; o QR Code é lido neste aparelho."],["pin","Localização","Não usamos. As distâncias são calculadas a partir da Praça da Sé, no centro de São Paulo, sem GPS."],["bell","Notificações do navegador","Só pedimos se você ligar “Aparelho” em Preferências de aviso."]];
  return topbar("Configurações")+sec("Aparência")+`<div class="card pad"><div class="tabs" role="tablist" aria-label="Tema do aplicativo"><button role="tab" aria-selected="${th==="light"}" data-act="theme:light">${ic("sun")}Claro</button><button role="tab" aria-selected="${th==="dark"}" data-act="theme:dark">${ic("moon")}Escuro</button></div>
  <p class="sub" style="margin-top:10px">${lembra?"A escolha fica salva neste aparelho.":`Para lembrar a escolha neste aparelho, permita cookies de preferências. <button class="link" data-act="pv:prefs">Ajustar</button>`}</p>
  <div class="li" style="padding:14px 0 0;border:0;margin-top:6px"><span class="grow"><b>Reduzir animações</b><div class="sub">${osRed?"Ativado pela configuração do seu aparelho.":"Menos movimento nas transições e nos efeitos."}</div></span><button class="switch" role="switch" aria-checked="${MO.reduced()}" aria-label="Reduzir animações" ${osRed?"disabled":""} data-act="motion"></button></div></div>
  ${PROTO?sec("Fotos dos locais")+`<div class="card pad"><div class="li" style="padding:0;border:0"><span class="grow"><b>Mostrar fotos aguardando autorização</b><div class="sub">Fotos coletadas dos sites dos próprios estabelecimentos, usadas por decisão do dono do projeto enquanto a autorização de uso de imagem é providenciada. Aparecem com o crédito e marcadas como “aguardando revisão”.</div></span><button class="switch" role="switch" aria-checked="${IMGP.on}" aria-label="Mostrar fotos aguardando autorização" data-act="imgpend"></button></div></div>`+
  sec("Dados de exemplo")+`<div class="card pad"><div class="li" style="padding:0;border:0"><span class="grow"><b>Mostrar dados de exemplo</b><div class="sub">Notas, avaliações, preços, cardápio, descrições, horários que faltam, eventos e histórico gerados para visualizar as telas. Aparecem marcados como exemplo.</div></span><button class="switch" role="switch" aria-checked="${DEMO.on}" aria-label="Mostrar dados de exemplo" data-act="demo"></button></div></div>`:""}
  ${PNL.settingsHtml()}
  ${sec("Notificações")}<div class="list card">${li("bell","Central de notificações","","notifs")}${li("sliders","Preferências de aviso","O que receber e por onde","notifprefs")}</div>
  ${sec("Conta")}<div class="list card">${li("shield","Segurança da conta","Senha, verificação em duas etapas e dispositivos","security")}${li("user","Central de privacidade","Exportar, corrigir ou excluir seus dados","privacy")}</div>
  ${sec("Cookies e armazenamento")}<div class="list card">${li("gear","Preferências de cookies",c?`Essenciais${resumo.length?" + "+resumo.join(" + "):" apenas"}`:"Ainda não escolhido","act:pv:prefs")}</div>
  ${sec("Permissões do aparelho")}<div class="list card">${perm.map(x=>`<div class="li"><span class="ico">${ic(x[0])}</span><span class="grow"><b>${x[1]}</b><div class="sub">${x[2]}</div></span></div>`).join("")}</div>
  ${sec("Documentos")}<div class="list card">${li("shield","Política de privacidade","Como tratamos seus dados","act:legal:priv")}${li("gear","Política de cookies","O que guardamos neste aparelho","act:legal:cookies")}${li("list","Termos de uso","","act:legal:termos")}${li("ticket","Ingressos e reembolso","","act:legal:reemb")}${li("camera","Imagens e remoção","","act:legal:img")}${li("people","Dados da empresa","","act:legal:emp")}</div>`};
if(!PROTO)exportarDados=()=>PVN.act(["pvn","exportar"]);
/* documentos: políticas que descrevem o funcionamento real */
LEGAL.priv=PV.privHtml;LEGAL.cookies=PV.cookiesHtml;LEGAL.local=PV.cookiesHtml;
{const i=LEGAL_ABAS.findIndex(a=>a[0]==="local");if(i>=0)LEGAL_ABAS[i]=["cookies","Cookies"]}
/* ações: login antes de registrar, favoritos na conta, limpeza ao sair */
const act0=act;
act=function(p,el){const k=p[0];
  if(k==="register"&&!PROTO){if(!S.user){toast("Entre na sua conta para registrar experiências.");go("login");return}startRegister(p[1]);return}
  if(k==="legal"&&p[1]==="local")p=["legal","cookies"];
  act0(p,el);
  if(k==="fav")PVN.syncFav(p.slice(1).join(":"));
};
/* depois de cada tela: selo do sino, sessão iniciada e aviso de cookies (depois da abertura) */
const render0=render;
let rotaAnt="";
render=function(){if(S.route.n!==rotaAnt){rotaAnt=S.route.n;if(!PROTO&&S.user)PVN.entrou(rotaAnt)}render0();
  if(!PROTO){if(S.user&&!PVN.iniciado())PVN.aoEntrar();else if(!S.user&&PVN.iniciado())PVN.aoSair()}
  PVN.selo();
  if(S.route.n!=="splash"&&!PV.decidido())PV.banner()};
/* folha de preferências fechada sem escolha: o aviso volta */
const sf0=sheetFechada;sheetFechada=function(sh){sf0(sh);if(!PV.decidido())PV.banner()};
/* aviso aberto fora do app (notificação no aparelho) */
if("serviceWorker" in navigator)navigator.serviceWorker.addEventListener("message",e=>{const r=e.data&&e.data.turizRota;if(typeof r==="string")PVN.abrirRota(r)});
try{const n=new URLSearchParams(location.search).get("n");if(n){history.replaceState(null,"",location.pathname);const t=setInterval(()=>{if(S.route.n!=="splash"&&S.route.n!=="login"&&(S.user||PROTO)){clearInterval(t);PVN.abrirRota(n)}},400);setTimeout(()=>clearInterval(t),15000)}}catch(e){}
})();
