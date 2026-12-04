/* ===== TURIZ EMPREENDEDOR · Visão geral e Inteligência de mercado ===== */
(function(){
const {st,v,A,h,eic}=PNL;
const CAT_NOME={restaurante:"Restaurante",bar:"Bar",padaria:"Padaria",doceria:"Doceria",cafeteria:"Cafeteria",lanchonete:"Lanchonete",pizzaria:"Pizzaria",hamburgueria:"Hamburgueria",japonesa:"Japonesa",sorveteria:"Sorveteria",hortifruti:"Hortifrúti",loja:"Loja",servico:"Serviço",outro:"Outro"};
h.catNome=c=>CAT_NOME[c]||(c?String(c).charAt(0).toUpperCase()+String(c).slice(1):"");
const PERIODOS=[["hoje","Hoje"],["7d","7 dias"],["30d","30 dias"],["90d","90 dias"],["mes","Este mês"],["mes_anterior","Mês anterior"],["personalizado","Personalizado"]];
const N=x=>x==null?"—":Number(x).toLocaleString("pt-BR");
const DIA=iso=>{const [y,m,d]=String(iso).split("-");return`${d}/${m}`};
const SEM=["Seg","Ter","Qua","Qui","Sex","Sáb","Dom"];

/* ---------- seletor de período (vale para Visão geral, Mercado e Marketing) ---------- */
h.periodo=()=>`<div class="emp-seg" role="group" aria-label="Período">${PERIODOS.map(([k,l])=>`<button type="button" class="emp-pill" aria-pressed="${st.per===k}" data-act="emp:per:${k}">${l}</button>`).join("")}</div>${st.per==="personalizado"&&st.de&&st.ate?`<p class="emp-note" style="margin:0 0 12px">De ${DT(st.de)} até ${DT(st.ate)}</p>`:""}`;
const DT=iso=>{const [y,m,d]=String(iso).split("-");return`${d}/${m}/${y}`};
A.per=a=>{
  if(a[0]==="personalizado"){
    const hoje=new Date(Date.now()-3*3600e3).toISOString().slice(0,10),ini=st.de||new Date(Date.now()-3*3600e3-29*864e5).toISOString().slice(0,10);
    sheet(`<div class="emp emp-sheet" style="background:transparent;min-height:0"><div class="grab"></div><div style="display:flex;justify-content:space-between;align-items:center"><h2>Período personalizado</h2><button class="emp-ib" data-act="close" aria-label="Fechar">${eic("close")}</button></div>
    <form class="emp-f" style="margin-top:12px" data-emp-form="periodo"><div class="emp-2"><div class="emp-fld"><label for="pd-de">De</label><input id="pd-de" type="date" value="${st.de||ini}" max="${hoje}" required></div><div class="emp-fld"><label for="pd-ate">Até</label><input id="pd-ate" type="date" value="${st.ate||hoje}" max="${hoje}" required></div></div>
    <div class="err" id="pd-err" role="alert" style="color:var(--e-bad);font-size:.84rem"></div><p class="emp-note" style="margin:0">O período pode ter no máximo 1 ano.</p><button class="emp-btn pri blk" type="submit">Aplicar</button></form></div>`);return}
  st.per=a[0];PNL.redesenhar()};
A.form_periodo=f=>{const de=f.querySelector("#pd-de").value,ate=f.querySelector("#pd-ate").value,er=f.querySelector("#pd-err");
  if(!de||!ate||de>ate){er.textContent="Escolha uma data inicial anterior ou igual à final.";return}
  if((new Date(ate)-new Date(de))/864e5>365){er.textContent="O período máximo é de 1 ano.";return}
  st.per="personalizado";st.de=de;st.ate=ate;closeSheet();PNL.redesenhar()};

/* ---------- gráficos discretos (SVG puro; tabela equivalente logo abaixo para leitor de tela) ---------- */
const CH={};let chN=0;
function linha(serie,chave,rotulo){
  const id="c"+(++chN),W=320,H=150,L=34,R=8,T=10,B=22,pts=serie.map(p=>+p[chave]||0),max=Math.max(1,...pts),nice=max<=4?max:Math.ceil(max/4)*4;
  const x=i=>L+(pts.length<2?(W-L-R)/2:i*(W-L-R)/(pts.length-1)),y=n=>T+(H-T-B)*(1-n/nice);
  const d=pts.map((n,i)=>`${i?"L":"M"}${x(i).toFixed(1)} ${y(n).toFixed(1)}`).join(""),area=pts.length>1?`${d}L${x(pts.length-1).toFixed(1)} ${y(0)}L${x(0).toFixed(1)} ${y(0)}Z`:"";
  const total=pts.reduce((a,b)=>a+b,0),idx=[0,Math.floor((pts.length-1)/2),pts.length-1].filter((n,i,a)=>a.indexOf(n)===i);
  CH[id]={serie,pts,x,L,R,W,rotulo,y};
  return`<svg class="emp-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(rotulo)} por dia, de ${DT(serie[0].dia)} a ${DT(serie[serie.length-1].dia)}. Total ${N(total)}." data-chart="${id}">
  ${[0,.5,1].map(f=>`<line class="grid" x1="${L}" x2="${W-R}" y1="${y(nice*f).toFixed(1)}" y2="${y(nice*f).toFixed(1)}"/><text x="${L-6}" y="${(y(nice*f)+3).toFixed(1)}" text-anchor="end">${N(Math.round(nice*f))}</text>`).join("")}
  ${area?`<path class="ar" d="${area}"/>`:""}<path class="ln" d="${d}"/>
  ${pts.length===1?`<circle class="dot" cx="${x(0)}" cy="${y(pts[0])}" r="4"/>`:""}
  <line class="cur" id="${id}-l" x1="0" x2="0" y1="${T}" y2="${H-B}" style="display:none"/><circle class="dot" id="${id}-d" r="4" style="display:none"/>
  ${idx.map(i=>`<text x="${x(i).toFixed(1)}" y="${H-6}" text-anchor="${i===0?"start":i===pts.length-1?"end":"middle"}">${DIA(serie[i].dia)}</text>`).join("")}</svg>
  <div class="emp-tip" id="${id}-t" aria-hidden="true">Toque no gráfico para ver o valor de cada dia</div>
  <details><summary>Ver em tabela</summary><table class="emp-tb"><thead><tr><th scope="col">Dia</th><th scope="col">${esc(rotulo)}</th></tr></thead><tbody>${serie.map((p,i)=>`<tr><td>${DT(p.dia)}</td><td class="tnum">${N(pts[i])}</td></tr>`).join("")}</tbody></table></details>`}
function mover(e){
  const s=e.target.closest&&e.target.closest("svg[data-chart]");if(!s)return;const c=CH[s.dataset.chart];if(!c)return;
  const r=s.getBoundingClientRect(),px=(e.clientX-r.left)*c.W/r.width;let i=Math.round((px-c.L)/((c.W-c.L-c.R)/Math.max(1,c.pts.length-1)));i=Math.max(0,Math.min(c.pts.length-1,i));
  const id=s.dataset.chart,l=document.getElementById(id+"-l"),d=document.getElementById(id+"-d"),t=document.getElementById(id+"-t");
  if(l){l.setAttribute("x1",c.x(i));l.setAttribute("x2",c.x(i));l.style.display=""}if(d){d.setAttribute("cx",c.x(i));d.setAttribute("cy",c.y(c.pts[i]));d.style.display=""}
  if(t)t.textContent=`${DT(c.serie[i].dia)} · ${N(c.pts[i])} ${c.rotulo.toLowerCase()}`}
document.addEventListener("pointermove",mover);document.addEventListener("pointerdown",mover);
function barras(lista,{rot="nome",val,fmt=N,vr="variacao_pct",max}){
  const m=max||Math.max(1,...lista.map(x=>x[val]));
  return`<div class="emp-bars">${lista.map(x=>`<div class="emp-bl"><span>${esc(x._r||x[rot])}</span><span class="tnum">${fmt(x[val])}${vr&&x[vr]!=null?` <small class="${x[vr]>0?"":"mut"}" style="color:${x[vr]>0?"var(--e-ok)":"var(--e-bad)"}">${x[vr]>0?"▲":"▼"} ${Math.abs(x[vr]).toLocaleString("pt-BR",{maximumFractionDigits:0})}%</small>`:""}</span><div class="t" role="presentation"><i style="width:${Math.max(2,x[val]*100/m)}%"></i></div></div>`).join("")}</div>`}
h.linha=linha;h.barras=barras;

/* ---------- avisos de situação do cadastro ---------- */
function avisoStatus(){
  const e=st.e,pend=(e.pendencias||[]).length;
  if(e.exclusao_solicitada_em)return`<div class="emp-banner bad" role="status">${eic("trash")}<div><b>Exclusão solicitada</b>Esta empresa foi escondida do público e os dados serão apagados em até 30 dias (pedido em ${DT(e.exclusao_solicitada_em.slice(0,10))}).${e.papel==="dono"?`<br><button class="emp-btn sm" data-act="emp:cancelexcl">Cancelar exclusão</button>`:""}</div></div>`;
  if(e.status_cadastro==="rascunho")return`<div class="emp-banner warn" role="status">${eic("edit")}<div><b>Seu cadastro ainda é um rascunho</b>${pend?`Faltam ${pend} ${pend>1?"itens":"item"} para enviar à análise. `:"Está tudo preenchido: envie para análise. "}Enquanto isso, a empresa não aparece no Turiz.<br><button class="emp-btn sm pri" data-act="emp:aba:empresa">Continuar cadastro</button></div></div>`;
  if(e.status_cadastro==="enviado")return`<div class="emp-banner" role="status">${eic("clock")}<div><b>Cadastro em análise</b>Estamos conferindo as informações. Você será avisado aqui assim que houver uma resposta. Enquanto isso, o painel mostra os números zerados porque a empresa ainda não está visível.</div></div>`;
  if(e.status_cadastro==="recusado")return`<div class="emp-banner bad" role="status">${eic("alert")}<div><b>Solicitação recusada</b>${esc(e.motivo_decisao||"Revise os dados e envie novamente.")}<br><button class="emp-btn sm" data-act="emp:aba:empresa">Corrigir e reenviar</button></div></div>`;
  if(e.pausada)return`<div class="emp-banner warn" role="status">${eic("pause")}<div><b>Empresa pausada</b>O perfil está escondido do público. Os dados continuam salvos.<br><button class="emp-btn sm" data-act="emp:retomar">Reativar</button></div></div>`;
  return""}
A.retomar=async()=>{const r=await PNL.call(PNL.P()+"/retomar",{method:"POST"});if(!r.ok)return toast(h.msg(r));st.e=r.j;toast("Empresa reativada");PNL.limpaCache();PNL.redesenhar()};
A.cancelexcl=async()=>{const r=await PNL.call(PNL.P()+"/exclusao/cancelar",{method:"POST"});if(!r.ok)return toast(h.msg(r));st.e=r.j;toast("Exclusão cancelada");PNL.redesenhar()};

/* ---------- VISÃO GERAL ---------- */
const KPI=[["visualizacoes_perfil","Visualizações do perfil"],["pessoas_alcancadas","Pessoas alcançadas"],["visualizacoes_pratos","Visualizações de pratos"],["cliques_endereco","Cliques no endereço"],
  ["rotas_abertas","Rotas abertas no mapa"],["interesse_em_visitar","Interesse em visitar"],["cupons_resgatados","Cupons resgatados"],["cupons_utilizados","Cupons utilizados"],["visitas_atribuidas","Visitas confirmadas"]];
v.visao=()=>{
  const q=PNL.periodoQS(),c=PNL.dado("visao:"+q,PNL.P()+"/visao-geral?"+q),f=PNL.dado("fluxo:"+q,PNL.P()+"/fluxo?"+q);
  let corpo;
  if(st.per==="personalizado"&&!(st.de&&st.ate))corpo=h.vazio("calendar","Escolha o período","Defina as datas inicial e final para ver os números.",`<button class="emp-btn sm pri" data-act="emp:per:personalizado">Escolher datas</button>`);
  else if(c.est==="carregando"&&!c.d)corpo=h.sk(3);
  else if(c.est==="erro"&&!c.d)corpo=h.erroBox(c,"visao");
  else corpo=visaoDados(c.d,f);
  return`<h2 class="emp-title">Visão geral</h2><p class="emp-lead" style="margin-bottom:12px">Como as pessoas encontram e interagem com ${esc(st.e.nome_comercial)}.</p>${avisoStatus()}${h.periodo()}${corpo}`};
function visaoDados(d,f){
  const m=d.metricas,pa=d.periodo,serieKey=st._serie||"visualizacoes";
  const kpis=KPI.map(([k,l])=>{const x=m[k];if(!x)return"";
    if(k==="visitas_atribuidas"&&!x.mensuravel)return`<div class="emp-kpi"><small>${l}</small><b>—</b><em>Aparece quando você valida cupons no balcão</em></div>`;
    return`<div class="emp-kpi"><small>${l}</small><b class="tnum">${N(x.valor)}</b>${h.var(x.variacao_pct,x)}</div>`}).join("");
  const sec=[];
  (d.avisos||[]).forEach(a=>sec.push(`<div class="emp-banner" role="status">${eic("info")}<div>${esc(a)}</div></div>`));
  sec.push(`<div class="emp-kpis">${kpis}</div>`);
  sec.push(`<div class="emp-note">${esc(d.pessoas_observacao||"")}</div>`);
  /* série diária */
  const ser=d.serie||[];
  sec.push(h.cabH("Evolução no período",`<div class="emp-seg" style="padding:0;margin:0" role="group" aria-label="Métrica do gráfico">${[["visualizacoes","Visualizações"],["pessoas","Pessoas"],["interacoes","Interações"]].map(([k,l])=>`<button type="button" class="emp-pill" style="min-height:32px;padding:5px 11px;font-size:.78rem" aria-pressed="${serieKey===k}" data-act="emp:serie:${k}">${l}</button>`).join("")}</div>`));
  sec.push(`<div class="emp-card">${d.tem_dados&&ser.length?linha(ser,serieKey,{visualizacoes:"Visualizações",pessoas:"Pessoas",interacoes:"Interações"}[serieKey]):h.vazio("chart","Ainda não há dados neste período","Os números aparecem quando as pessoas começarem a ver e interagir com o perfil.")}</div>`);
  /* fluxo */
  sec.push(h.cabH("Fluxo de pessoas"));
  if(f.est==="ok"&&f.d){const fl=f.d,base=Math.max(1,...fl.etapas.map(e=>e.eventos));
    sec.push(`<div class="emp-card">${fl.tem_dados?`<div class="emp-bars">${fl.etapas.map(e=>`<div class="emp-bl"><span>${esc(e.rotulo)}</span><span class="tnum">${N(e.eventos)}<small class="mut"> · ${N(e.pessoas)} ${e.pessoas===1?"pessoa":"pessoas"}</small></span><div class="t"><i style="width:${e.eventos?Math.max(2,e.eventos*100/base):0}%"></i></div></div>`).join("")}</div>`:h.vazio("users","Sem movimento neste período","")}
    <p class="emp-note">${esc(fl.observacao)}</p></div>`);
    if(fl.tem_dados){
      const mh=Math.max(1,...fl.por_hora),ms=Math.max(1,...fl.por_dia_semana);
      sec.push(h.cabH("Quando as pessoas visitam o perfil"));
      sec.push(`<div class="emp-card"><b style="font-size:.86rem">Por horário do dia</b><div class="emp-cols" style="margin-top:10px" role="img" aria-label="Visualizações por hora do dia. Pico às ${fl.por_hora.indexOf(mh)}h.">${fl.por_hora.map(n=>`<i style="height:${Math.max(3,n*100/mh)}%" title="${n}"></i>`).join("")}</div><div class="emp-cols-l"><span>0h</span><span>6h</span><span>12h</span><span>18h</span><span>23h</span></div>
      <b style="font-size:.86rem;display:block;margin-top:18px">Por dia da semana</b><div class="emp-cols" style="margin-top:10px" role="img" aria-label="Visualizações por dia da semana. Maior movimento: ${SEM[fl.por_dia_semana.indexOf(ms)]}.">${fl.por_dia_semana.map(n=>`<i style="height:${Math.max(3,n*100/ms)}%" title="${n}"></i>`).join("")}</div><div class="emp-cols-l">${SEM.map(s=>`<span>${s}</span>`).join("")}</div></div>`)}}
  else if(f.est==="carregando")sec.push(h.sk(1));else sec.push(h.erroBox(f,"fluxo:"));
  /* pratos */
  if((d.pratos_top||[]).length){sec.push(h.cabH("Pratos e produtos mais vistos"));sec.push(`<div class="emp-card">${barras(d.pratos_top,{val:"visualizacoes"})}</div>`)}
  const t=d.tendencias||{};
  if((t.ganhando_interesse||[]).length||(t.perdendo_interesse||[]).length){
    sec.push(h.cabH("Tendências do seu cardápio"));
    sec.push(`<div class="emp-card">${(t.ganhando_interesse||[]).length?`<b style="font-size:.86rem">Ganhando interesse</b>${barras(t.ganhando_interesse,{val:"atual"})}`:""}${(t.perdendo_interesse||[]).length?`<b style="font-size:.86rem;display:block;margin-top:16px">Perdendo interesse</b>${barras(t.perdendo_interesse,{val:"atual"})}`:""}<p class="emp-note">Comparado ao período anterior. Só aparecem itens com visualizações suficientes para a comparação fazer sentido.</p></div>`)}
  if((d.publicacoes_top||[]).length){sec.push(h.cabH("Publicações com mais resultado"));
    sec.push(`<div class="emp-list">${d.publicacoes_top.map(p=>`<div class="emp-li"><span class="grow"><b>${esc(p.titulo||"Sem título")}</b><small class="mut tnum">${N(p.visualizacoes)} visualizações · ${N(p.interacoes)} interações</small></span></div>`).join("")}</div>`)}
  sec.push(h.cabH("Atalhos"));
  sec.push(`<div class="emp-list"><button class="emp-li" data-act="emp:sub:pub_ed"><span class="emp-ico">${eic("pub")}</span><span class="grow"><b>Nova publicação</b><small class="mut">Foto, promoção, novidade, evento…</small></span>${eic("next")}</button>
  <button class="emp-li" data-act="emp:sub:item_ed"><span class="emp-ico">${eic("dish")}</span><span class="grow"><b>Novo prato ou produto</b><small class="mut">Adicione ao seu cardápio</small></span>${eic("next")}</button>
  <button class="emp-li" data-act="emp:sub:cupom_ed"><span class="emp-ico">${eic("ticket")}</span><span class="grow"><b>Novo cupom</b><small class="mut">Atraia pessoas com uma oferta</small></span>${eic("next")}</button></div>`);
  sec.push(`<p class="emp-note">Período: ${DT(pa.inicio)} a ${DT(pa.fim)}. Comparado com ${DT(pa.anterior_inicio)} a ${DT(pa.anterior_fim)}.</p>`);
  return sec.join("")}
A.serie=a=>{st._serie=a[0];PNL.redesenhar()};

/* ---------- INTELIGÊNCIA DE MERCADO ---------- */
v.mercado=()=>{
  const q=PNL.periodoQS(),m=PNL.dado("mercado:"+q,PNL.P()+"/mercado?"+q),c=PNL.dado("comp:"+q,PNL.P()+"/comparacao?"+q);
  let corpo;
  const e=st.e;
  if(e.papel==="colaborador")corpo=h.vazio("lock","Sem acesso a esta área","A inteligência de mercado é liberada para proprietários e gerentes.");
  else if(st.per==="personalizado"&&!(st.de&&st.ate))corpo=h.vazio("calendar","Escolha o período","",`<button class="emp-btn sm pri" data-act="emp:per:personalizado">Escolher datas</button>`);
  else if(m.est==="carregando"&&!m.d)corpo=h.sk(3);
  else if(m.est==="erro"&&!m.d)corpo=h.erroBox(m,"mercado");
  else corpo=mercadoDados(m.d,c);
  return`<h2 class="emp-title">Inteligência de mercado</h2><p class="emp-lead" style="margin-bottom:12px">O que as pessoas estão procurando no Turiz. Os números são agregados: nenhuma empresa ou pessoa pode ser identificada.</p>${h.periodo()}${corpo}`};
function mercadoDados(d,c){
  const s=[];
  if(!d.suficiente)s.push(`<div class="emp-banner" role="status">${eic("info")}<div><b>Ainda não há dados suficientes</b>${esc(d.motivo||"")}<br><span class="mut">Conforme mais pessoas usarem o Turiz, as tendências aparecem aqui automaticamente.</span></div></div>`);
  const rank=(tit,lista,conv)=>lista&&lista.length?(s.push(h.cabH(tit)),s.push(`<div class="emp-card">${barras(lista.map(x=>({...x,_r:(conv?conv(x.nome):x.nome)+(conv===h.catNome&&x.nome===d.sua_categoria||tit==="Bairros mais procurados"&&x.nome===d.seu_bairro?" · o seu":"")})),{val:"visualizacoes"})}<p class="emp-note">Visualizações no período. A seta compara com o período anterior.</p></div>`)):0;
  rank("Categorias mais vistas",d.categorias,h.catNome);rank("Culinárias e estilos",d.culinarias);rank("Pratos mais procurados",d.pratos);rank("Bairros mais procurados",d.bairros);
  if((d.crescimento||[]).length){s.push(h.cabH("Crescendo mais rápido"));
    s.push(`<div class="emp-list">${d.crescimento.map(x=>`<div class="emp-li"><span class="emp-ico">${eic("mercado")}</span><span class="grow"><b>${esc(x.dimensao==="categoria"?h.catNome(x.nome):x.nome)}</b><small class="mut">${({categoria:"Categoria",culinaria:"Culinária",prato:"Prato",bairro:"Bairro"})[x.dimensao]}</small></span><span class="emp-chip ok">▲ ${Math.round(x.variacao_pct)}%</span></div>`).join("")}</div>`)}
  /* comparação com empresas parecidas */
  s.push(h.cabH("Comparação com empresas parecidas"));
  if(c.est==="ok"&&c.d){const k=c.d;
    if(k.disponivel){const NOMES={visualizacoes_perfil:"Visualizações do perfil",cliques_endereco:"Cliques no endereço",visualizacoes_pratos:"Visualizações de pratos"};
      s.push(`<div class="emp-card"><p style="font-size:.9rem;line-height:1.5;margin-bottom:10px">Comparado à mediana de ${k.pares} empresas da mesma categoria no ${esc(k.grupo)}:</p><div class="emp-bars">${Object.entries(k.metricas).map(([m,x])=>`<div class="emp-bl"><span>${NOMES[m]}</span><span class="tnum" style="color:${x.diferenca_pct==null?"var(--e-mut)":x.diferenca_pct>=0?"var(--e-ok)":"var(--e-bad)"}">${x.diferenca_pct==null?"sem base":(x.diferenca_pct>=0?"+":"−")+Math.abs(x.diferenca_pct).toLocaleString("pt-BR",{maximumFractionDigits:0})+"%"}</span></div>`).join("")}</div>
      <p class="emp-note">Mostramos só a diferença em porcentagem. Os números das outras empresas nunca são exibidos.</p></div>`)}
    else s.push(`<div class="emp-empty">${eic("users")}<b>Comparação indisponível por enquanto</b>${esc(k.motivo||"")}<p class="emp-note" style="margin-top:8px">Para proteger a privacidade de todos, só comparamos quando há pelo menos ${k.regras.min_empresas} empresas parecidas e ${k.regras.min_pessoas} pessoas no grupo.</p></div>`)}
  else if(c.est==="carregando")s.push(h.sk(1));else s.push(h.erroBox(c,"comp:"));
  s.push(`<div class="emp-banner" style="margin-top:16px">${eic("shield")}<div><b>Como protegemos os dados</b>Só mostramos um grupo quando ele reúne pelo menos ${(d.regras||{}).min_lugares||3} estabelecimentos e ${(d.regras||{}).min_pessoas||10} pessoas, e nenhum estabelecimento sozinho responde por mais de 80% dos acessos.</div></div>`);
  return s.join("")}
})();
