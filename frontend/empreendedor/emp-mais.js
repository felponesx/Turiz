/* ===== TURIZ EMPREENDEDOR · Mais (equipe, notificações, histórico, configurações, ajuda, suporte, termos e privacidade) ===== */
(function(){
const {st,v,A,h,eic}=PNL;
/* canal de atendimento para empresas: precisa ser definido pelo Turiz. Vazio = a tela diz com clareza que ainda não existe. */
const SUPORTE_EMAIL="";
const DTH=i=>h.DTH(i),DTs=i=>{const d=new Date(i);return isNaN(d)?"":d.toLocaleDateString("pt-BR")};
v.mais=()=>{
  const e=st.e,linha=(ic,t,sub,acao,extra)=>`<button class="emp-li" data-act="${acao}"><span class="emp-ico">${eic(ic)}</span><span class="grow"><b>${t}</b>${sub?`<small class="mut">${sub}</small>`:""}</span>${extra||""}${eic("next")}</button>`;
  return`<h2 class="emp-title">Mais</h2><p class="emp-lead" style="margin-bottom:14px">${esc(e.nome_comercial)} · ${esc(h.papelNome(e.papel))}</p>
  ${h.cabH("Empresa")}<div class="emp-list">
   ${linha("users","Equipe e permissões","Quem acessa o painel e o que cada pessoa pode fazer","emp:sub:equipe")}
   ${linha("ticket","Balcão de cupons","Confirmar o uso de um cupom","emp:sub:balcao")}
   ${h.pode("gerir_config")?linha("gear","Configurações da empresa","Notificações e preferências do painel","emp:sub:config"):""}
   ${h.pode("gerir_config")?linha("history","Histórico de alterações","Quem mudou o quê e quando","emp:sub:hist"):""}</div>
  ${h.cabH("Avisos")}<div class="emp-list">${linha("bell","Notificações","Cadastro, cupons, publicações e desempenho","emp:notif",st.nao_lidas?h.chip(st.nao_lidas+" nova"+(st.nao_lidas>1?"s":""),"acc"):"")}</div>
  ${h.cabH("Ajuda")}<div class="emp-list">
   ${linha("help","Central de ajuda","Perguntas frequentes","emp:sub:ajuda")}
   ${linha("send","Suporte","Falar com o Turiz","emp:sub:suporte")}
   ${linha("doc","Termos de uso do painel","","emp:sub:termos")}
   ${linha("shield","Privacidade e dados","Como tratamos os dados da empresa e dos clientes","emp:sub:priv")}</div>
  ${h.cabH("Conta")}<div class="emp-list">
   ${linha("swap","Trocar de empresa","","emp:trocar")}
   ${linha("plus","Cadastrar outra empresa","","emp:nova")}
   ${linha("users","Entrar com um convite","","emp:convite")}
   ${linha("exit","Sair do painel","Voltar ao app","emp:sair")}</div>`};

/* ---------- notificações ---------- */
A.notif=()=>{st.cache.notif=undefined;PNL.sub("notif")};
v.sub_notif=()=>{
  const d=PNL.dado("notif",PNL.P()+"/notificacoes",0);
  if(d.est==="ok"&&d.d&&d.d.nao_lidas!==st.nao_lidas)st.nao_lidas=d.d.nao_lidas;
  const L=d.d&&d.d.itens||[];
  return`${h.cab("Notificações",L.some(n=>!n.lida)?`<button class="emp-btn txt sm" data-act="emp:lidas">Marcar como lidas</button>`:"")}<main class="emp-main"><h2 class="emp-title">Avisos da empresa</h2><p class="emp-lead">Só mostramos avisos gerados por fatos reais: análise do cadastro, cupons, publicações e picos de acesso.</p>
  ${d.est==="carregando"&&!d.d?h.sk(2):d.est==="erro"&&!d.d?h.erroBox(d,"notif"):!L.length?h.vazio("bell","Nada por aqui","Quando algo importante acontecer, avisamos você aqui.")
  :`<div class="emp-list">${L.map(n=>`<div class="emp-li" style="align-items:flex-start;${n.lida?"":"background:var(--e-acc-soft)"}"><span class="emp-ico">${eic(({cupom_expirando:"clock",cupom_usado:"ticket",pico_acesso:"chart",publicacao_publicada:"pub",cadastro_aprovado:"check",cadastro_recusado:"alert",verificacao_atualizar:"shield"})[n.tipo]||"bell")}</span><span class="grow"><b>${esc(n.titulo)}</b><small class="mut" style="white-space:normal;line-height:1.45">${esc(n.corpo)}</small><small class="mut">${esc(DTH(n.quando))}</small></span></div>`).join("")}</div>`}
  <div class="emp-acts"><button class="emp-btn" data-act="emp:sub:config">${eic("gear")} Escolher quais avisos receber</button></div></main>`};
A.lidas=async()=>{const r=await PNL.call(PNL.P()+"/notificacoes/lidas",{method:"POST"});if(!r.ok)return toast(h.msg(r));st.nao_lidas=0;PNL.limpaCache("notif");PNL.redesenhar()};

/* ---------- configurações ---------- */
v.sub_config=()=>{
  const d=PNL.dado("notif",PNL.P()+"/notificacoes",0),e=st.e;
  if(!h.pode("gerir_config"))return`${h.cab("Configurações")}<main class="emp-main">${h.semAcesso()}</main>`;
  const cats=d.d&&d.d.categorias||{},pref=d.d&&d.d.preferencias||{};
  return`${h.cab("Configurações da empresa")}<main class="emp-main"><h2 class="emp-title">Configurações</h2>
  ${h.cabH("Notificações comerciais")}${d.est==="carregando"&&!d.d?h.sk(1):d.est==="erro"&&!d.d?h.erroBox(d,"notif"):`<div class="emp-card">${Object.entries(cats).map(([k,l])=>h.sw("npref:"+k,l,"",pref[k]!==false)).join("").replace(/data-act="emp:tg:npref:([a-z_]+)"/g,'data-act="emp:npref:$1"')}<p class="emp-note">Avisos de segurança e de decisão sobre o cadastro continuam chegando sempre.</p></div>`}
  ${h.cabH("Preferências do painel")}<div class="emp-card"><div class="emp-fld"><label for="pp">Período inicial dos números</label><select id="pp" data-pp="x"><option value="">Padrão (30 dias)</option>${[["hoje","Hoje"],["7d","7 dias"],["30d","30 dias"],["90d","90 dias"],["mes","Este mês"],["mes_anterior","Mês anterior"]].map(([k,l])=>`<option value="${k}" ${(e.preferencias||{}).periodo_padrao===k?"selected":""}>${l}</option>`).join("")}</select></div></div>
  ${h.cabH("Sobre a empresa")}<div class="emp-list"><div class="emp-li"><span class="grow"><b>Seu papel</b></span>${h.chip(h.papelNome(e.papel),"acc")}</div><div class="emp-li"><span class="grow"><b>Cadastro</b></span>${h.chip(h.statusEmp(e)[0],h.statusEmp(e)[1])}</div><div class="emp-li"><span class="grow"><b>Verificação</b></span>${h.chip(h.statusVer(e.status_verificacao)[0],h.statusVer(e.status_verificacao)[1])}</div></div></main>`};
A.npref=async a=>{const d=st.cache.notif&&st.cache.notif.d;if(!d)return;const novo={...d.preferencias,[a[0]]:d.preferencias[a[0]]===false};
  const r=await PNL.call(PNL.P()+"/preferencias",{method:"PATCH",body:{notificacoes:novo}});if(!r.ok)return toast(h.msg(r));d.preferencias=novo;toast("Preferência salva");PNL.redesenhar()};
document.addEventListener("change",async e=>{const t=e.target;if(!t.dataset||t.dataset.pp!=="x")return;
  const r=await PNL.call(PNL.P()+"/preferencias",{method:"PATCH",body:{periodo_padrao:t.value||null}});if(!r.ok)return toast(h.msg(r));
  st.e.preferencias={...(st.e.preferencias||{}),periodo_padrao:t.value||undefined};if(t.value){st.per=t.value}toast("Preferência salva")});

/* ---------- histórico ---------- */
const ACAO={empresa_criada:"Cadastro criado",empresa_editada:"Dados da empresa editados",cadastro_enviado:"Cadastro enviado para análise",cadastro_aprovado:"Cadastro aprovado",cadastro_recusado:"Cadastro recusado",empresa_pausada:"Empresa pausada",empresa_retomada:"Empresa reativada",exclusao_solicitada:"Exclusão solicitada",exclusao_cancelada:"Exclusão cancelada",
  lugar_vinculado:"Lugar do mapa vinculado",lugar_desvinculado:"Lugar do mapa desvinculado",convite_aceito:"Convite aceito",convite_criado:"Convite criado",membro_removido:"Pessoa removida da equipe",papel_alterado:"Papel alterado",imagem_enviada:"Imagem enviada",verificacao_solicitada:"Verificação solicitada",
  item_criado:"Item do cardápio criado",item_editado:"Item do cardápio editado",item_excluido:"Item do cardápio excluído",publicacao_criada:"Publicação criada",publicacao_editada:"Publicação editada",publicacao_publicada:"Publicação publicada",publicacao_agendada:"Publicação agendada",publicacao_despublicada:"Publicação tirada do ar",publicacao_excluida:"Publicação excluída",
  cupom_criado:"Cupom criado",cupom_editado:"Cupom editado",cupom_ativo:"Cupom ativado",cupom_pausado:"Cupom pausado",cupom_encerrado:"Cupom encerrado",cupom_excluido:"Cupom excluído",cupom_uso_confirmado:"Uso de cupom confirmado",campanha_criada:"Campanha criada",campanha_editada:"Campanha editada",campanha_planejada:"Campanha planejada",campanha_pausada:"Campanha pausada",campanha_encerrada:"Campanha encerrada",campanha_excluida:"Campanha excluída"};
v.sub_hist=()=>{
  if(!h.pode("gerir_config"))return`${h.cab("Histórico")}<main class="emp-main">${h.semAcesso()}</main>`;
  const d=PNL.dado("hist",PNL.P()+"/historico?limite=100",0),L=d.d||[];
  return`${h.cab("Histórico de alterações")}<main class="emp-main"><h2 class="emp-title">Histórico</h2><p class="emp-lead">Quem fez o quê, e quando. Guardamos só os nomes dos campos alterados, nunca os valores.</p>
  ${d.est==="carregando"&&!d.d?h.sk(2):d.est==="erro"&&!d.d?h.erroBox(d,"hist"):!L.length?h.vazio("history","Sem alterações registradas",""):`<div class="emp-list">${L.map(x=>`<div class="emp-li" style="align-items:flex-start"><span class="grow"><b>${esc(ACAO[x.acao]||x.acao.replace(/_/g," "))}</b><small class="mut" style="white-space:normal">${esc(x.quem)} · ${esc(DTH(x.quando))}${(x.campos||[]).length?" · "+esc(x.campos.join(", ")):""}</small></span></div>`).join("")}</div>`}</main>`};

/* ---------- central de ajuda, suporte, termos e privacidade ---------- */
const FAQ=[
 ["Como cadastro minha empresa?","Em Configurações → Empreendedor → Cadastrar minha empresa. Informe nome e categoria, complete os dados (endereço, contato, horários e logotipo) e envie para análise. Depois da aprovação, o perfil aparece no app."],
 ["Por que meu cadastro está “em análise”?","A equipe do Turiz confere as informações antes de publicar uma empresa. Você recebe um aviso aqui quando houver decisão. Se for recusado, o motivo aparece em Minha empresa e você pode corrigir e reenviar."],
 ["Como funciona o selo de empresa verificada?","O selo só aparece depois que a equipe confere os documentos que você enviar em Minha empresa → Verificação. Ele não é automático. Se você mudar nome, razão social ou identificação, o selo cai até uma nova conferência."],
 ["Por que meus números estão zerados?","Os números só começam quando o perfil está visível no app, ou seja, depois da aprovação do cadastro. Também podem estar baixos se o período escolhido for curto. Nada é estimado ou inventado: o painel mostra apenas o que foi medido."],
 ["O que é “pessoas alcançadas”?","São aparelhos distintos por dia, somados no período. Por privacidade, o app não reconhece quem volta em outro dia, então a mesma pessoa pode contar mais de uma vez."],
 ["Cupom resgatado e cupom utilizado: qual a diferença?","Resgatado é quando a pessoa pega o cupom no app. Utilizado é quando você confirma o código no balcão (Mais → Balcão de cupons). Só o uso confirmado conta como visita confirmada."],
 ["O Turiz mede se as pessoas realmente foram ao local?","Não por localização: o Turiz não rastreia o GPS de ninguém. Clique em endereço e abertura de rota são sinais de interesse, não prova de visita. A visita é confirmada apenas quando um cupom é validado no balcão."],
 ["Posso pagar para aparecer mais?","Ainda não. Você pode planejar campanhas, mas a veiculação paga não está disponível: nenhum anúncio é exibido e nada é cobrado. Quando existir, as campanhas planejadas poderão ser ativadas."],
 ["Como convido alguém da equipe?","Mais → Equipe e permissões → Gerar código de convite. Envie o código por um canal seguro; quem recebe usa em “Entrar com um convite”. Você escolhe se a pessoa é gerente ou colaborador e pode remover o acesso quando quiser."],
 ["Como o Turiz protege os dados do meu negócio?","Você vê só os dados da sua empresa, mais indicadores de mercado agregados (nunca de um estabelecimento isolado). Documentos ficam cifrados e são apagados em até 30 dias após a decisão. O número do CNPJ não é gravado."],
 ["Como excluir minha empresa?","Em Minha empresa → Solicitar exclusão (só o proprietário, com confirmação de senha). O perfil some do app na hora e os dados são apagados em 30 dias. Até lá você pode cancelar."]];
v.sub_ajuda=()=>`${h.cab("Central de ajuda")}<main class="emp-main"><h2 class="emp-title">Perguntas frequentes</h2>${FAQ.map(([q,a])=>`<details class="emp-sec"><summary><span class="grow"><b>${esc(q)}</b></span><span class="chev">${eic("next")}</span></summary><div class="bd"><p style="padding-top:12px;font-size:.92rem;line-height:1.6">${esc(a)}</p></div></details>`).join("")}
  <div class="emp-acts"><button class="emp-btn" data-act="emp:sub:suporte">${eic("send")} Não achei minha dúvida</button></div></main>`;
const diag=()=>`Empresa #${st.id||"-"} · ${new Date().toISOString()} · ${navigator.userAgent.slice(0,120)}`;
v.sub_suporte=()=>`${h.cab("Suporte")}<main class="emp-main"><h2 class="emp-title">Falar com o Turiz</h2>
  ${SUPORTE_EMAIL?`<p class="emp-lead">Escreva para o nosso time. Inclua o que você tentou fazer e o que apareceu na tela.</p><div class="emp-acts"><a class="emp-btn pri" href="mailto:${esc(SUPORTE_EMAIL)}?subject=${encodeURIComponent("Suporte · painel da empresa")}">${eic("send")} Enviar e-mail</a></div>`
   :`<div class="emp-banner" role="status">${eic("info")}<div><b>Canal de atendimento ainda não configurado</b>O endereço de suporte para empresas ainda não foi definido nesta versão do Turiz. Enquanto isso, consulte a Central de ajuda.</div></div><div class="emp-acts"><button class="emp-btn" data-act="emp:sub:ajuda">${eic("help")} Abrir a Central de ajuda</button></div>`}
  ${h.cabH("Dados úteis para o atendimento")}<div class="emp-card"><p class="emp-note" style="margin:0 0 8px">Identificam a empresa e o aparelho, sem nenhum dado pessoal ou documento.</p><div class="emp-code" style="font-size:.78rem;text-align:left;letter-spacing:0">${esc(diag())}</div><div class="emp-acts"><button class="emp-btn sm" data-act="emp:copiardiag">${eic("copy")} Copiar</button></div></div></main>`;
A.copiardiag=async()=>{try{await navigator.clipboard.writeText(diag());toast("Copiado")}catch(x){toast("Selecione o texto e copie")}};
v.sub_termos=()=>`${h.cab("Termos de uso do painel")}<main class="emp-main"><h2 class="emp-title">Termos de uso do painel da empresa</h2><p class="emp-lead">Versão 1</p>${[
 ["Quem pode usar","O painel é para proprietários e representantes autorizados de estabelecimentos. Você declara que tem poderes para cadastrar e administrar a empresa."],
 ["Veracidade das informações","Os dados da empresa, preços, horários e informações alimentares são de responsabilidade do estabelecimento. O Turiz não verifica alergênicos nem composição de pratos."],
 ["Imagens e conteúdo","Envie apenas imagens e textos que você tem direito de usar. O Turiz pode recusar ou remover conteúdo que viole direitos, seja enganoso ou impróprio."],
 ["Cupons e ofertas","A empresa é responsável por honrar os cupons que publica. O uso é confirmado por você no balcão."],
 ["Selo de verificada","É concedido após conferência de documentos pela equipe do Turiz e pode ser retirado se os dados deixarem de ser válidos."],
 ["Análise, pausa e suspensão","Cadastros passam por análise. O Turiz pode recusar, pausar ou suspender perfis que descumpram estes termos."],
 ["Exclusão","Você pode solicitar a exclusão da empresa. O perfil some do app na hora e os dados são apagados em 30 dias."],
 ["Sem garantia de resultados","Os indicadores mostram o que foi medido no Turiz. Não há garantia de visitas, vendas ou posição de destaque."]].map(([t,x])=>`<div class="emp-card"><b style="font-size:.92rem">${t}</b><p style="margin-top:6px;font-size:.9rem;line-height:1.6;color:var(--e-mut)">${x}</p></div>`).join("")}</main>`;
v.sub_priv=()=>`${h.cab("Privacidade e dados")}<main class="emp-main"><h2 class="emp-title">Privacidade no painel da empresa</h2>${[
 ["O que a empresa vê","Apenas os números da própria empresa e indicadores de mercado agregados. Um grupo só é mostrado quando reúne estabelecimentos e pessoas suficientes para que ninguém seja identificado."],
 ["O que medimos","Visualizações, interesse, cliques em endereço e rota, uso de cupons. Cada evento é anônimo: não registramos quem é a pessoa nem a localização dela."],
 ["Pessoas e visitas","“Pessoas” são aparelhos distintos por dia. A visita só é confirmada quando você valida um cupom no balcão."],
 ["Documentos e CNPJ","Os documentos de verificação ficam cifrados, fora do banco de dados, e são apagados em até 30 dias depois da decisão. O número do CNPJ é só conferido e nunca é gravado ou exibido."],
 ["Equipe","Cada pessoa da equipe tem permissões por papel, conferidas pelo servidor. Todas as alterações importantes ficam no histórico."],
 ["Seus direitos","Você pode corrigir os dados da empresa a qualquer momento e solicitar a exclusão em Minha empresa."]].map(([t,x])=>`<div class="emp-card"><b style="font-size:.92rem">${t}</b><p style="margin-top:6px;font-size:.9rem;line-height:1.6;color:var(--e-mut)">${x}</p></div>`).join("")}
  <div class="emp-acts"><button class="emp-btn" data-act="emp:legalpriv">${eic("shield")} Política de privacidade completa do Turiz</button></div></main>`;
A.legalpriv=()=>{S.tab.legal="priv";go("legal")};
})();
