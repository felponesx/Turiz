/* ===== TURIZ PRIVACIDADE · consentimento de cookies e armazenamento ===== */
/* Inventário REAL (conferido no código do app e do servidor; mantenha igual a docs/privacidade/cookies.md).
   Nada de categoria não essencial é gravado antes da escolha: enquanto a pessoa não decide, preferências ficam só na memória da aba. */
var PV=(()=>{
"use strict";
const VERSAO="2026-12-06";                 /* igual a VERSAO_POLITICA em app/privacidade/api.py: mudou a política, o app pede de novo */
const CK="turiz-consent",VALIDADE=365*864e5;
const CATS=[
  ["essenciais","Essenciais","Mantêm você conectado, protegem a conta contra ataques e guardam esta escolha. Sem eles o app não funciona.",true],
  ["preferencias","Preferências","Lembram o tema (claro ou escuro) e a redução de animações neste aparelho.",false],
  ["analise","Análise e estatísticas","Contagem anônima de visitas aos perfis dos lugares, para os estabelecimentos verem números agregados. Usa um código aleatório que muda todo dia e não identifica você.",false],
  ["marketing","Marketing e publicidade","O TURIZ não usa cookies de publicidade nem rastreadores de terceiros. Se isso mudar, pediremos sua permissão antes.",null]];
const INV=[
  ["turiz_sessao","Cookie (HttpOnly, Secure, SameSite=Lax)","essenciais","Mantém você conectado com segurança. O app não consegue ler este cookie.","Até 30 dias, ou ao sair"],
  ["turiz_csrf","Cookie (Secure, SameSite=Lax)","essenciais","Protege contra pedidos forjados por outros sites.","Até 30 dias, ou ao sair"],
  ["turiz-consent","Armazenamento local","essenciais","Sua escolha sobre cookies, a versão da política e a data.","12 meses"],
  ["turiz-session","Armazenamento local","essenciais","Lembra que você já entrou, para abrir direto no Início. Não contém senha nem código de acesso.","Até sair da conta"],
  ["turiz-theme","Armazenamento local","preferencias","Tema claro ou escuro.","Até você mudar ou apagar"],
  ["turiz-motion","Armazenamento local","preferencias","Reduzir animações.","Até você mudar ou apagar"],
  ["turiz-vis","Armazenamento local","analise","Código aleatório diário para contar visitas únicas sem identificar você.","Trocado todo dia"]];
const INV_PROTO=[["turiz-demo","Armazenamento local","preferencias","Só na prévia: mostrar dados de exemplo.","Até você mudar"],["turiz-imgpend","Armazenamento local","preferencias","Só na prévia: mostrar fotos aguardando revisão.","Até você mudar"]];
const CHAVES={preferencias:["turiz-theme","turiz-motion","turiz-demo","turiz-imgpend"],analise:["turiz-vis"]};
const MEM={};
const ls={get(k){try{return localStorage.getItem(k)}catch(e){return null}},set(k,v){try{localStorage.setItem(k,v);return true}catch(e){return false}},del(k){try{localStorage.removeItem(k)}catch(e){}}};
let C=null;
function ler(){try{const c=JSON.parse(ls.get(CK)||"null");if(c&&c.v===VERSAO&&c.c&&Date.now()-Date.parse(c.d)<VALIDADE)return c}catch(e){}return null}
C=ler();
const categoria=k=>{for(const [cat,ks] of Object.entries(CHAVES))if(ks.includes(k))return cat;return "essenciais"};
function pode(cat){return cat==="essenciais"||!!(C&&C.c[cat])}
function decidido(){return !!C}
/* gravação respeitando o consentimento: sem permissão, fica só na memória desta aba */
function guardar(k,v){if(pode(categoria(k))){if(v===null)ls.del(k);else ls.set(k,v);delete MEM[k]}else{if(v===null)delete MEM[k];else MEM[k]=String(v)}}
function obter(k){return pode(categoria(k))?(ls.get(k)??MEM[k]??null):(MEM[k]??null)}
function idRegistro(){const a=new Uint8Array(16);crypto.getRandomValues(a);return Array.from(a,b=>b.toString(16).padStart(2,"0")).join("").slice(0,24)}
function aplicar(origem){
  for(const [cat,ks] of Object.entries(CHAVES)){
    if(pode(cat)){ks.forEach(k=>{if(k in MEM){ls.set(k,MEM[k]);delete MEM[k]}})}
    else ks.forEach(k=>{const v=ls.get(k);if(v!==null&&!(k in MEM))MEM[k]=v;ls.del(k)})}      /* revogou: apaga do aparelho (o valor segue só nesta aba) */
  if(!pode("analise")){delete MEM["turiz-vis"]}
  if(!PROTO)fetch(API_BASE+"/privacidade/consentimento",{method:"POST",credentials:"include",keepalive:true,headers:{"Content-Type":"application/json"},
    body:JSON.stringify({registro:C.id,versao:VERSAO,preferencias:!!C.c.preferencias,analise:!!C.c.analise,marketing:false,origem})}).catch(()=>{});
}
function escolher(c,origem){
  C={v:VERSAO,d:new Date().toISOString(),id:(C&&C.id)||idRegistro(),c:{preferencias:!!c.preferencias,analise:!!c.analise,marketing:false}};
  ls.set(CK,JSON.stringify(C));aplicar(origem||"banner");fecharBanner();
  if(S.route&&["settings","privacy"].includes(S.route.n))render();
}
/* ---------------- banner (sem bloquear o app, sem botão escondido: aceitar e rejeitar têm o mesmo peso) */
function banner(){
  if(C||!document.body)return;
  const ja=document.getElementById("pv-banner");if(ja){if(!$("#sheet").classList.contains("open"))ja.hidden=false;return}
  const d=document.createElement("section");d.id="pv-banner";d.className="pv-banner";d.setAttribute("role","dialog");d.setAttribute("aria-modal","false");d.setAttribute("aria-labelledby","pv-bt");
  d.innerHTML=`<h2 id="pv-bt">${ic("shield")}Sua privacidade</h2><p>Usamos o essencial para o app funcionar e proteger sua conta. Com a sua permissão, também lembramos suas preferências e contamos visitas de forma anônima. Não usamos publicidade nem rastreadores de terceiros.</p>
  <div class="pv-links"><button class="link" data-act="pv:doc:cookies">Política de cookies</button><button class="link" data-act="pv:doc:priv">Política de privacidade</button></div>
  <div class="pv-acoes"><button class="btn pv-btn2" data-act="pv:rejeitar">Rejeitar não essenciais</button><button class="btn pv-btn2" data-act="pv:aceitar">Aceitar todos</button><button class="btn soft pv-full" data-act="pv:prefs">Personalizar</button></div>`;
  document.body.appendChild(d);
}
function fecharBanner(){const b=document.getElementById("pv-banner");if(b)b.remove()}
function prefsSheet(){
  const bn=document.getElementById("pv-banner");if(bn)bn.hidden=true;          /* o aviso não cobre a folha; volta se ela fechar sem escolha */
  const v=k=>C?!!C.c[k]:false;
  sheet(`<div class="grab"></div><div class="row between"><h2>Preferências de cookies</h2><button class="iconbtn" data-act="close" aria-label="Fechar">${ic("close")}</button></div>
  <p class="sub" style="margin:6px 0 6px">Escolha o que o TURIZ pode guardar neste aparelho. Você pode mudar quando quiser em Configurações.</p>
  ${CATS.map(([k,t,d,fixo])=>`<div class="pv-cat"><div class="grow"><b>${t}</b><p>${d}</p></div>${fixo===true?`<span class="pv-fixo">Sempre ativos</span>`:fixo===null?`<span class="pv-fixo">Não usamos</span>`:
    `<button class="switch" role="switch" id="pv-sw-${k}" aria-checked="${v(k)}" aria-label="${t}" data-act="pv:sw:${k}"></button>`}</div>`).join("")}
  <p class="note" style="margin:4px 0 12px">Versão da política: ${VERSAO}${C?` · sua escolha de ${new Date(C.d).toLocaleDateString("pt-BR")}`:""} · <button class="link" data-act="pv:doc:cookies">ver a lista completa</button></p>
  <div class="pv-acoes"><button class="btn pv-btn2" data-act="pv:rejeitar">Rejeitar não essenciais</button><button class="btn pv-btn2" data-act="pv:aceitar">Aceitar todos</button><button class="btn pv-full" data-act="pv:salvar">Salvar minhas escolhas</button></div>`);
}
/* ---------------- textos legais que dependem do inventário */
function tabelaInv(){const linhas=[...INV,...(PROTO?INV_PROTO:[])];
  return`<div class="pv-wrap" tabindex="0" role="region" aria-label="Tabela de cookies e armazenamento"><table class="pv-tab"><thead><tr><th>Nome</th><th>Tipo</th><th>Categoria</th><th>Para quê</th><th>Duração</th></tr></thead><tbody>${linhas.map(([n,t,c,f,d])=>`<tr><td><code>${n}</code></td><td>${t}</td><td>${(CATS.find(x=>x[0]===c)||[0,c])[1]}</td><td>${f}</td><td>${d}</td></tr>`).join("")}</tbody></table></div>`}
const DATA="06/12/2026";
function cookiesHtml(){return`<p class="sub">Última atualização: ${DATA} · versão ${VERSAO}</p>
 <h2>O que guardamos no seu aparelho</h2><p>Esta lista é o inventário completo, conferido no código do TURIZ. Todos são do próprio TURIZ: <b>não há cookies de terceiros, publicidade, pixels de redes sociais nem ferramentas de análise de outras empresas</b>.</p>
 ${tabelaInv()}
 <h2>Categorias</h2><ul>${CATS.map(([k,t,d,f])=>`<li><b>${t}${f===true?" (sempre ativos)":f===null?" (não usados)":" (só com sua permissão)"}:</b> ${d}</li>`).join("")}</ul>
 <h2>Sua escolha</h2><p>Na primeira visita perguntamos o que você permite. Aceitar e rejeitar têm o mesmo peso e nada não essencial é gravado antes da sua resposta. A escolha vale por 12 meses ou até esta política mudar; depois perguntamos de novo. Para mudar agora: <button class="link" data-act="pv:prefs">abrir preferências de cookies</button>.</p>
 <p>Guardamos uma prova da escolha (código aleatório do aparelho, versão desta política, categorias e data; sem IP e sem dados do navegador). Se você estiver conectado, ela também fica ligada à sua conta e aparece na exportação dos seus dados.</p>
 <h2>Conteúdo de outros sites</h2><p>Algumas fotos de lugares e eventos são carregadas dos sites de origem (com crédito). Ao exibir uma dessas fotos, o seu navegador se conecta a esse site, que recebe dados técnicos como o endereço IP, como em qualquer página da internet. O TURIZ não coloca cookies nesses sites. Os botões de mapa (Google Maps, Waze, Apple Maps) só abrem o outro app quando você toca neles.</p>
 <h2>Como apagar</h2><p>Você pode apagar tudo nas configurações do navegador (“limpar dados do site”). Isso desconecta você e apaga suas escolhas; na próxima visita perguntamos de novo.</p>`}
function privHtml(){return`<p class="sub">Última atualização: ${DATA}</p>
 <h2>Quem somos</h2><p>O controlador dos seus dados pessoais é ${EMP("razao")}. Encarregado de dados (LGPD): ${EMP("encarregado")}.</p>
 <h2>Quais dados tratamos e para quê</h2>
 <ul><li><b>Conta:</b> e-mail, nome e senha (guardada só como hash Argon2id, nunca em texto). Para criar e proteger sua conta. Base legal: execução do contrato.</li>
 <li><b>Favoritos:</b> lugares, eventos e pratos que você salva, para mostrar nos seus favoritos em qualquer aparelho e, se você quiser, avisar de novidades. Base legal: execução do contrato.</li>
 <li><b>Notificações:</b> os avisos da sua central (segurança, eventos salvos, novidades de favoritos, XP) e suas preferências de aviso. Se você ativar avisos no aparelho, guardamos o endereço de envio do navegador cifrado. Avisos de segurança não podem ser desligados.</li>
 <li><b>Segurança:</b> sessões (aparelho/navegador usado), um identificador de IP irreversível (não guardamos o IP), tentativas de acesso e alterações na conta, por até 12 meses. Para detectar acessos suspeitos e evitar fraudes. Base legal: legítimo interesse e prevenção a fraudes.</li>
 <li><b>Nota fiscal e XP:</b> o QR Code é lido no seu aparelho; enviamos ao servidor só o texto lido. Guardamos apenas uma impressão digital (HMAC) da nota, para impedir uso duplicado, a UF e o mês de emissão. <b>Não guardamos a imagem da nota, o valor, a chave de acesso nem o CNPJ</b> do estabelecimento. O XP fica pendente até a validação por uma pessoa da equipe.</li>
 <li><b>Medição anônima (só com sua permissão):</b> contamos visualizações de perfis de lugares, cliques em localização e rota e favoritos, com um código aleatório que muda todo dia. Não é ligado à sua conta nem ao seu IP e respeita “Não rastrear” e Global Privacy Control.</li>
 <li><b>Pedidos de privacidade:</b> o que você escreve ao abrir um pedido, para responder dentro do prazo legal.</li>
 <li><b>Localização:</b> o TURIZ <b>não pede nem usa</b> a localização do seu aparelho.</li></ul>
 <h2>O que não fazemos</h2><p>Não vendemos dados, não usamos publicidade, não usamos rastreadores de terceiros e não criamos perfil de comportamento.</p>
 <h2>Com quem compartilhamos</h2><p>Apenas com prestadores necessários ao funcionamento (hospedagem, envio de e-mail e, se você ativar, o serviço de avisos do seu navegador), sob contrato, e com autoridades quando a lei exigir.</p>
 <h2>Por quanto tempo</h2><p>Enquanto sua conta existir. Trilha de segurança: 12 meses. Sessões encerradas: 90 dias. Notificações lidas: 180 dias. Prova de escolha de cookies sem conta: 24 meses. Ao excluir a conta, apagamos seus dados na hora; a trilha de segurança fica só com um número, sem e-mail, até completar 12 meses.</p>
 <h2>Seus direitos (LGPD, art. 18)</h2><p>Confirmar o tratamento, acessar, corrigir, exportar, anonimizar, pedir a eliminação, saber com quem compartilhamos, revogar consentimentos e se opor a um tratamento. Na <button class="link" data-go="privacy">Central de privacidade</button> você exporta e exclui a conta na hora e abre os demais pedidos, que respondemos em até 15 dias.</p>
 <h2>Segurança</h2><p>Conexão criptografada (HTTPS), senhas com Argon2id, sessões que expiram, verificação em duas etapas (obrigatória para administradores), limites contra ataques automatizados, alertas de acesso e registros de auditoria assinados. Nenhum sistema é 100% seguro; se houver incidente que possa afetar você, avisaremos conforme a lei.</p>
 <h2>Menores de idade</h2><p>O TURIZ trata de bares, festas e eventos e é destinado a maiores de 18 anos.</p>
 <h2>Mudanças</h2><p>Se esta política mudar de forma relevante, avisamos no app e pedimos sua escolha de cookies de novo.</p>`}
const origem=()=>$("#sheet").classList.contains("open")?"preferencias":"banner";
function act(p,el){const [,a,b]=p;
  switch(a){
    case"aceitar":escolher({preferencias:true,analise:true},origem());closeSheet();toast("Preferências salvas");break;
    case"rejeitar":escolher({preferencias:false,analise:false},origem());closeSheet();toast("Só o essencial fica ativo");break;
    case"prefs":prefsSheet();break;
    case"sw":{const on=el.getAttribute("aria-checked")!=="true";el.setAttribute("aria-checked",on);break}
    case"salvar":{const g=k=>{const s=document.getElementById("pv-sw-"+k);return !!s&&s.getAttribute("aria-checked")==="true"};escolher({preferencias:g("preferencias"),analise:g("analise")},"configuracoes");closeSheet();toast("Preferências salvas");break}
    case"doc":closeSheet();S.tab.legal=b;go("legal");break;
  }
}
return{VERSAO,CATS,INV,pode,decidido,guardar,obter,banner,fecharBanner,prefsSheet,act,cookiesHtml,privHtml,escolha:()=>C,
  _reset(){C=null;ls.del(CK);for(const k in MEM)delete MEM[k]}};
})();
