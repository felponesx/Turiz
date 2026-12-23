/*EMP-DEMO-INI*/
/* ===== PRÉVIA COM DADOS DE EXEMPLO (só no protótipo; removido do build de produção) =====
   Um "servidor de mentira" em memória, para o dono do projeto ver como o painel fica preenchido. Tudo é inventado, aparece marcado na tela
   ("Dados de exemplo") e nada sai do aparelho. Em produção o painel conversa só com a API real. */
(function(){
const {st,A,h}=PNL;
let seq=1000;const nid=()=>++seq;
const hoje=new Date(),isoD=d=>{const x=new Date(d);return x.toISOString().slice(0,10)},addD=(d,n)=>{const x=new Date(d);x.setDate(x.getDate()+n);return x};
const agoraIso=(dias=0,h_=0)=>new Date(Date.now()-dias*864e5-h_*36e5).toISOString();
let D=null;
function inicio(){
  D={
    emp:{id:1,papel:"dono",nome_comercial:"Casa Exemplo",razao_social:"",tem_cnpj:true,identificacao_alternativa:"",categoria:"restaurante",subcategoria:"culinária italiana",descricao:"Restaurante de exemplo para demonstração das telas do painel. Massas frescas, vinhos e um terraço aconchegante.",
      logo:null,capa:null,galeria:[],endereco:"Rua das Flores, 123",bairro:"Pinheiros",cidade:"São Paulo",estado:"SP",cep:"05422-000",lat:null,lon:null,telefone:"(11) 4000-0000",whatsapp:"(11) 90000-0000",instagram:"casaexemplo",site:"https://exemplo.com.br",
      horarios:{seg:[],ter:[["11:30","15:00"],["18:30","23:00"]],qua:[["11:30","15:00"],["18:30","23:00"]],qui:[["11:30","15:00"],["18:30","23:00"]],sex:[["11:30","15:00"],["18:30","00:00"]],sab:[["12:00","00:00"]],dom:[["12:00","17:00"]]},
      faixa_preco:3,pagamentos:["Pix","Cartão de crédito","Cartão de débito"],caracteristicas:["Wi-Fi","Área externa","Aceita reservas"],acessibilidade:["Entrada sem degraus"],atendimento:["No local","Reserva"],informacoes_adicionais:"",
      lugar:null,status_cadastro:"aprovado",motivo_decisao:"",status_verificacao:"nao_verificada",selo_verificada:false,pausada:false,exclusao_solicitada_em:null,publica:true,pendencias:[],preferencias:{},criado_em:agoraIso(40),atualizado_em:agoraIso(1)},
    itens:[["Risoto de cogumelos","prato",6800,"Italiana",true,"publicado",1],["Tagliatelle ao ragù","prato",5400,"Italiana",false,"publicado",1],["Burrata com tomate","prato",4200,"Entrada",false,"publicado",2],["Tiramisù da casa","prato",2800,"Sobremesa",true,"publicado",3],["Vinho tinto da casa (taça)","produto",3200,"",false,"publicado",4],["Menu degustação","prato",14900,"Italiana",false,"rascunho",1]]
      .map(([nome,tipo,p,cg,dest,status,cat],i)=>({id:i+1,tipo,categoria_id:cat,nome,descricao:"",categoria_gastronomica:cg,ingredientes:[],preco_centavos:p,preco_promocional_centavos:null,disponivel:true,horario_disponibilidade:{},caracteristicas:[],opcoes_adicionais:[],info_alimentar:[],destaque:dest,status,midias:[],info_alimentar_declarada_pelo_estabelecimento:true})),
    cats:[{id:1,nome:"Pratos principais",ordem:0},{id:2,nome:"Entradas",ordem:1},{id:3,nome:"Sobremesas",ordem:2},{id:4,nome:"Bebidas",ordem:3}],
    pubs:[{id:1,tipo:"novo_prato",titulo:"Chegou o risoto de cogumelos",texto:"Cogumelos frescos, parmesão e trufa.",midias:[],video_url:"",item_id:1,cupom_id:null,status:"publicada",programada_para:null,publicada_em:agoraIso(6),criado_em:agoraIso(7),atualizado_em:agoraIso(6)},
          {id:2,tipo:"evento",titulo:"Noite de jazz no terraço",texto:"Sexta, a partir das 20h.",midias:[],video_url:"",item_id:null,cupom_id:null,status:"programada",programada_para:new Date(Date.now()+3*864e5).toISOString(),publicada_em:null,criado_em:agoraIso(2),atualizado_em:agoraIso(2)},
          {id:3,tipo:"novidade",titulo:"Novo cardápio de inverno",texto:"",midias:[],video_url:"",item_id:null,cupom_id:null,status:"rascunho",programada_para:null,publicada_em:null,criado_em:agoraIso(1),atualizado_em:agoraIso(1)}],
    cupons:[{id:1,nome:"10% no jantar",codigo:"JANTAR10",descricao:"Válido de terça a quinta.",tipo_desconto:"percentual",valor_percentual:10,valor_fixo_centavos:null,item_id:null,inicio:agoraIso(10),fim:new Date(Date.now()+20*864e5).toISOString(),condicoes:"",valor_minimo_centavos:null,estado:"ativo",status:"ativo",quantidade_total:100,limite_por_pessoa:1,estatisticas:{visualizados:84,resgatados:12,utilizados:5,taxa_resgate:14.3,taxa_uso:41.7,restantes:88}}],
    camps:[{id:1,nome:"Divulgar o menu de inverno",objetivo:"visibilidade",item_id:null,titulo:"Inverno na Casa Exemplo",texto:"Menu novo, vinhos e terraço aquecido.",midias:[],inicio:isoD(addD(hoje,5)),fim:isoD(addD(hoje,35)),orcamento_centavos:50000,status:"planejada",criado_em:agoraIso(3),atualizado_em:agoraIso(3)}],
    membros:[{usuario_id:1,nome:"Você",papel:"dono",voce:true,desde:agoraIso(40)},{usuario_id:2,nome:"Ana (exemplo)",papel:"gerente",voce:false,desde:agoraIso(20)},{usuario_id:3,nome:"Bruno (exemplo)",papel:"colaborador",voce:false,desde:agoraIso(9)}],
    convites:[],docs:[],
    notifs:[{id:1,tipo:"cadastro_aprovado",titulo:"Cadastro aprovado",corpo:"A Casa Exemplo já aparece no Turiz.",quando:agoraIso(38),lida:true},{id:2,tipo:"cupom_expirando",titulo:"Cupom perto de acabar",corpo:"“10% no jantar” termina em menos de 48 horas.",quando:agoraIso(0,3),lida:false},{id:3,tipo:"pico_acesso",titulo:"Pico de visualizações do perfil",corpo:"Ontem o perfil teve 64 visualizações, bem acima da média da semana.",quando:agoraIso(1),lida:false}],
    hist:[["Você","empresa_editada",["descricao"],3],["Ana (exemplo)","item_criado",[],5],["Você","publicacao_publicada",[],6],["Você","cupom_criado",[],10],["Você","cadastro_enviado",[],40]].map(([quem,acao,campos,dias],i)=>({id:i+1,quando:agoraIso(dias),quem,acao,entidade:"",campos}))};
}
const rnd=n=>{const x=Math.sin(n*12.9898+78.233)*43758.5453;return x-Math.floor(x)};
function dias(q){
  const p=q.get("periodo")||"30d";let ini,fim=new Date(hoje);
  if(p==="hoje")ini=fim;else if(p==="7d")ini=addD(fim,-6);else if(p==="30d")ini=addD(fim,-29);else if(p==="90d")ini=addD(fim,-89);else if(p==="mes")ini=new Date(fim.getFullYear(),fim.getMonth(),1);
  else if(p==="mes_anterior"){ini=new Date(fim.getFullYear(),fim.getMonth()-1,1);fim=new Date(fim.getFullYear(),fim.getMonth(),0)}else{ini=new Date((q.get("de")||isoD(addD(fim,-29)))+"T12:00:00");fim=new Date((q.get("ate")||isoD(fim))+"T12:00:00")}
  const L=[];for(let d=new Date(ini);d<=fim;d=addD(d,1))L.push(new Date(d));return{L,ini,fim,p}}
function visao(q){
  const {L,ini,fim,p}=dias(q),serie=L.map((d,i)=>{const v=Math.round(22+18*Math.sin(i/2.5)+rnd(i+d.getDate())*20+(d.getDay()===5||d.getDay()===6?18:0));return{dia:isoD(d),visualizacoes:v,pessoas:Math.round(v*.72),interacoes:Math.round(v*.24)}});
  const S=k=>serie.reduce((a,x)=>a+x[k],0),vis=S("visualizacoes"),pes=S("pessoas"),inte=S("interacoes"),pini=addD(ini,-L.length),pfim=addD(ini,-1);
  const m=(valor,v)=>({valor,anterior:Math.round(valor/(1+v/100)),variacao_pct:v});
  return{periodo:{nome:p,inicio:isoD(ini),fim:isoD(fim),anterior_inicio:isoD(pini),anterior_fim:isoD(pfim)},tem_dados:true,
    metricas:{visualizacoes_perfil:m(vis,12.4),pessoas_alcancadas:m(pes,9.1),visualizacoes_pratos:m(Math.round(vis*.55),18.6),cliques_endereco:m(Math.round(vis*.11),-3.2),aberturas_localizacao:m(Math.round(vis*.15),4.5),rotas_abertas:m(Math.round(vis*.06),7.8),interesse_em_visitar:m(Math.round(vis*.09),15.2),
      cupons_resgatados:m(12,40),cupons_utilizados:m(5,25),visitas_atribuidas:{valor:5,anterior:4,variacao_pct:null,mensuravel:true},publicacoes_publicadas:{valor:1},cupons_ativos:{valor:1}},
    pessoas_observacao:"Pessoas = aparelhos distintos por dia, somados no período. A mesma pessoa em dias diferentes conta mais de uma vez (por privacidade, o app não reconhece quem volta).",
    serie,pratos_top:[["Risoto de cogumelos",.2],["Tagliatelle ao ragù",.14],["Tiramisù da casa",.1],["Burrata com tomate",.07]].map(([n,f],i)=>({id:i+1,nome:n,visualizacoes:Math.round(vis*f),anterior:0,variacao_pct:[22,8,-12,null][i]})),
    tendencias:{ganhando_interesse:[{id:1,nome:"Risoto de cogumelos",atual:Math.round(vis*.2),anterior:Math.round(vis*.15),variacao_pct:33}],perdendo_interesse:[{id:4,nome:"Tiramisù da casa",atual:Math.round(vis*.1),anterior:Math.round(vis*.13),variacao_pct:-23}]},
    publicacoes_top:[{id:1,titulo:"Chegou o risoto de cogumelos",visualizacoes:Math.round(vis*.3),interacoes:Math.round(vis*.06)}],avisos:[]}}
function fluxo(q){const v=visao(q),vis=v.metricas.visualizacoes_perfil.valor,pes=v.metricas.pessoas_alcancadas.valor;
  const etapas=[["perfil_view","Viu o perfil",vis,pes],["interesse","Demonstrou interesse em visitar",Math.round(vis*.09),Math.round(pes*.09)],["endereco_click","Clicou no endereço",Math.round(vis*.11),Math.round(pes*.1)],["rota_aberta","Abriu a rota no mapa",Math.round(vis*.06),Math.round(pes*.06)],["visita_confirmada","Visita confirmada pelo estabelecimento",5,5]];
  return{periodo:v.periodo,tem_dados:true,etapas:etapas.map(([tipo,rotulo,eventos,pessoas])=>({tipo,rotulo,eventos,pessoas})),por_hora:Array.from({length:24},(_,h_)=>Math.round(Math.max(0,Math.sin((h_-8)/24*Math.PI*2.2)+1.2)*vis/40)),por_dia_semana:[.6,.7,.8,.9,1.2,1.5,1].map(f=>Math.round(f*vis/7)),
    observacao:"A visita só é confirmada quando o estabelecimento valida um cupom no balcão. O Turiz não rastreia a localização das pessoas."}}
const mercado=q=>({periodo:visao(q).periodo,suficiente:true,motivo:null,regras:{min_lugares:3,min_pessoas:10},categorias:[["restaurante",1840,6.2],["bar",1310,11.4],["cafeteria",760,18.9],["padaria",540,-2.1]].map(([nome,visualizacoes,variacao_pct])=>({nome,visualizacoes,pessoas:Math.round(visualizacoes*.6),lugares:12,variacao_pct})),
  culinarias:[["italiana",620,9.5],["japonesa",540,14.2],["hambúrguer",480,21.7],["brasileira",410,-4.3]].map(([nome,visualizacoes,variacao_pct])=>({nome,visualizacoes,pessoas:Math.round(visualizacoes*.6),lugares:7,variacao_pct})),
  pratos:[["risoto",210,30.1],["feijoada",190,-8.2],["sushi",180,12.8],["hambúrguer artesanal",170,25.4]].map(([nome,visualizacoes,variacao_pct])=>({nome,visualizacoes,pessoas:Math.round(visualizacoes*.6),lugares:5,variacao_pct})),
  bairros:[["Pinheiros",980,7.7],["Vila Madalena",860,12.3],["Itaim Bibi",700,3.4],["Centro",520,-6.1]].map(([nome,visualizacoes,variacao_pct])=>({nome,visualizacoes,pessoas:Math.round(visualizacoes*.6),lugares:9,variacao_pct})),
  crescimento:[{dimensao:"culinaria",nome:"hambúrguer",variacao_pct:21.7},{dimensao:"categoria",nome:"cafeteria",variacao_pct:18.9},{dimensao:"prato",nome:"risoto",variacao_pct:30.1}],sua_categoria:"restaurante",seu_bairro:"Pinheiros"});
const comparacao=q=>({disponivel:true,grupo:"mesmo bairro",motivo:null,pares:7,periodo:visao(q).periodo,regras:{min_empresas:5,min_pessoas:30},metricas:{visualizacoes_perfil:{diferenca_pct:14.2},cliques_endereco:{diferenca_pct:-6.5},visualizacoes_pratos:{diferenca_pct:22.8}}});
const mkt=q=>({periodo:visao(q).periodo,veiculacao_disponivel:false,aviso:"A veiculação paga ainda não está disponível no Turiz. Você já pode planejar campanhas; elas só começam a rodar quando o recurso for liberado, e nada é cobrado até lá.",
  campanhas:{total:D.camps.length,rascunho:0,planejada:D.camps.filter(c=>c.status==="planejada").length,ativa:0,pausada:0,encerrada:0},
  indicadores:{valor_investido_centavos:0,campanhas_ativas:0,impressoes:0,visualizacoes:visao(q).metricas.visualizacoes_perfil.valor,cliques:0,interacoes:visao(q).metricas.visualizacoes_perfil.valor*.2|0,custo_por_clique_centavos:null,custo_por_resultado_centavos:null,retorno_estimado_centavos:null},
  retorno_observacao:"O retorno estimado só será calculado quando houver investimento real e dados confiáveis de vendas ligados às campanhas."});
const R=(j,status=200)=>({ok:status<400,status,j,espera:0,mfa:false,reauth:false});
const E=(msg,status=422)=>R({detail:msg},status);
const merge=(o,b)=>{Object.keys(b).forEach(k=>{if(["logo_midia_id","capa_midia_id","galeria","cnpj"].includes(k))return;o[k]=b[k]})};
function resumoE(){const e=D.emp;return{id:e.id,nome_comercial:e.nome_comercial,categoria:e.categoria,bairro:e.bairro,papel:e.papel,status_cadastro:e.status_cadastro,status_verificacao:e.status_verificacao,pausada:e.pausada,exclusao_solicitada_em:e.exclusao_solicitada_em,publica:e.publica,logo_id:null}}
PNL._mock=async(path,opt={})=>{
  if(!D)inicio();
  await new Promise(r=>setTimeout(r,140));
  const mt=(opt.method||"GET").toUpperCase(),b=opt.body||{},[p,qs]=path.split("?"),q=new URLSearchParams(qs||"");let m;
  if(opt.bytes){const url=await new Promise(ok=>{const f=new FileReader();f.onload=()=>ok(f.result);f.readAsDataURL(opt.bytes)});
    if(/\/documentos$/.test(p)){const d={id:nid(),tipo:q.get("tipo"),tamanho:opt.bytes.size||0,criado_em:agoraIso(),sera_apagado_em:null};D.docs.push(d);return R(d,201)}
    return R({id:nid(),url,tipo:q.get("tipo"),status:"pendente",largura:0,altura:0,alt:""},201)}
  if(p==="/minhas-empresas")return R({empresas:[resumoE()],pode_criar:false,tem_aprovada:true});
  if(p==="/empresas"&&mt==="POST")return E("Na demonstração não dá para cadastrar outra empresa.",409);
  if(p==="/convites/aceitar")return E("Convite inválido ou expirado",404);
  if(p==="/lugares/buscar")return R([{id:11,nome:"Casa Exemplo Pinheiros",bairro:"Pinheiros",endereco:"Rua das Flores, 123",ja_vinculado:false},{id:12,nome:"Exemplo Bar e Cozinha",bairro:"Vila Madalena",endereco:"Rua Aspicuelta, 45",ja_vinculado:true}]);
  if(!(m=p.match(/^\/empresas\/1(\/.*)?$/)))return E("Não encontrado",404);
  const r=m[1]||"",e=D.emp;
  if(r===""){if(mt==="GET")return R(e);if(mt==="PATCH"){merge(e,b);e.atualizado_em=agoraIso();if(b.cnpj)e.tem_cnpj=true;return R(e)}}
  if(r==="/enviar")return E("O cadastro já foi enviado",409);
  if(r==="/pausar"){e.pausada=true;e.publica=false;return R(e)}if(r==="/retomar"){e.pausada=false;e.publica=true;return R(e)}
  if(r==="/exclusao"){e.exclusao_solicitada_em=agoraIso();e.publica=false;return R(e)}if(r==="/exclusao/cancelar"){e.exclusao_solicitada_em=null;e.publica=!e.pausada;return R(e)}
  if(r==="/lugar"){if(mt==="POST"){e.lugar={id:b.lugar_id,nome:"Casa Exemplo Pinheiros",bairro:"Pinheiros",endereco:"Rua das Flores, 123"};return R({...e,reanalise:false})}e.lugar=null;return R(e)}
  if(r==="/membros"&&mt==="GET")return R(D.membros);
  if((m=r.match(/^\/membros\/(\d+)$/))){const id=+m[1];if(mt==="PATCH"){const x=D.membros.find(k=>k.usuario_id===id);if(x)x.papel=b.papel;return R({ok:true})}D.membros=D.membros.filter(k=>k.usuario_id!==id);return R({ok:true})}
  if(r==="/convites"){if(mt==="POST"){const c={id:nid(),codigo:"DEMO-"+Math.random().toString(36).slice(2,12).toUpperCase(),papel:b.papel,expira_em:new Date(Date.now()+(b.dias||7)*864e5).toISOString(),criado_em:agoraIso()};D.convites.push({...c,codigo:undefined});return R(c,201)}return R(D.convites)}
  if((m=r.match(/^\/convites\/(\d+)$/))){D.convites=D.convites.filter(c=>c.id!==+m[1]);return R({ok:true})}
  if(r==="/documentos")return R(D.docs);
  if((m=r.match(/^\/documentos\/(\d+)$/))){D.docs=D.docs.filter(x=>x.id!==+m[1]);return R({ok:true})}
  if(/^\/midias\/\d+$/.test(r))return R({ok:true});
  if(r==="/verificacao/solicitar"){if(!D.docs.length)return E("Envie ao menos um documento para a verificação");e.status_verificacao="em_analise";return R(e)}
  if(r.startsWith("/historico"))return R(D.hist);
  if(r==="/preferencias"){e.preferencias={...e.preferencias,...(b.notificacoes?{notificacoes:b.notificacoes}:{}),...("periodo_padrao" in b?{periodo_padrao:b.periodo_padrao}:{})};return R({preferencias:e.preferencias})}
  if(r==="/notificacoes"){return R({nao_lidas:D.notifs.filter(n=>!n.lida).length,categorias:{cadastro:"Cadastro e verificação",cupons:"Cupons",desempenho:"Desempenho e picos de acesso",publicacoes:"Publicações"},preferencias:(e.preferencias||{}).notificacoes||{},itens:D.notifs})}
  if(r==="/notificacoes/lidas"){D.notifs.forEach(n=>n.lida=true);return R({ok:true})}
  if(r==="/visao-geral")return R(visao(q));if(r==="/fluxo")return R(fluxo(q));if(r==="/mercado")return R(mercado(q));if(r==="/comparacao")return R(comparacao(q));if(r==="/marketing/resumo")return R(mkt(q));
  /* categorias */
  if(r==="/categorias-itens"){if(mt==="POST"){const c={id:nid(),nome:b.nome,ordem:b.ordem||0};D.cats.push(c);return R(c,201)}return R(D.cats)}
  if((m=r.match(/^\/categorias-itens\/(\d+)$/))){const id=+m[1];if(mt==="PATCH"){const c=D.cats.find(x=>x.id===id);if(c)c.nome=b.nome;return R(c)}D.cats=D.cats.filter(x=>x.id!==id);D.itens.forEach(i=>{if(i.categoria_id===id)i.categoria_id=null});return R({ok:true})}
  /* coleções genéricas: itens, publicações, cupons, campanhas */
  const col=(nome,arr,novo,upd)=>{
    if(r===nome){if(mt==="POST"){const x=novo(b);arr.unshift(x);return R(x,201)}let L=[...arr];if(q.get("status"))L=L.filter(x=>x.status===q.get("status"));if(q.get("tipo"))L=L.filter(x=>x.tipo===q.get("tipo"));if(q.get("q"))L=L.filter(x=>(x.nome||"").toLowerCase().includes(q.get("q").toLowerCase()));return R(L)}
    const mm=r.match(new RegExp("^"+nome+"/(\\d+)(/.*)?$"));if(!mm)return null;const id=+mm[1],x=arr.find(k=>k.id===id),ac=mm[2]||"";if(!x)return E("Não encontrado",404);
    if(!ac){if(mt==="GET")return R(x);if(mt==="PATCH"){upd(x,b);return R(x)}arr.splice(arr.indexOf(x),1);return R({ok:true})}
    return{x,ac}};
  let g=col("/itens",D.itens,b2=>({id:nid(),tipo:b2.tipo||"prato",categoria_id:b2.categoria_id||null,nome:b2.nome,descricao:b2.descricao||"",categoria_gastronomica:b2.categoria_gastronomica||"",ingredientes:b2.ingredientes||[],preco_centavos:b2.preco_centavos,preco_promocional_centavos:b2.preco_promocional_centavos,disponivel:b2.disponivel!==false,horario_disponibilidade:b2.horario_disponibilidade||{},caracteristicas:b2.caracteristicas||[],opcoes_adicionais:b2.opcoes_adicionais||[],info_alimentar:b2.info_alimentar||[],destaque:!!b2.destaque,status:b2.status||"rascunho",midias:[]}),(x,b2)=>{const {midia_ids,...o}=b2;Object.assign(x,o)});
  if(g){if(g.x&&g.ac==="/duplicar"){const c={...g.x,id:nid(),nome:g.x.nome+" (cópia)",status:"rascunho"};D.itens.unshift(c);return R(c,201)}if(g.x&&g.ac==="/alternar"){g.x.disponivel=!g.x.disponivel;return R(g.x)}return g}
  g=col("/publicacoes",D.pubs,b2=>({id:nid(),tipo:b2.tipo||"novidade",titulo:b2.titulo||"",texto:b2.texto||"",midias:[],video_url:b2.video_url||"",item_id:b2.item_id||null,cupom_id:b2.cupom_id||null,status:"rascunho",programada_para:null,publicada_em:null,criado_em:agoraIso(),atualizado_em:agoraIso()}),(x,b2)=>{const {midia_ids,...o}=b2;Object.assign(x,o,{atualizado_em:agoraIso()})});
  if(g){if(g.x){const x=g.x;if(g.ac==="/publicar"){x.status="publicada";x.publicada_em=agoraIso();x.programada_para=null;return R({...x,visivel_publicamente:e.publica})}
      if(g.ac==="/agendar"){x.status="programada";x.programada_para=b.programada_para;return R(x)}if(g.ac==="/despublicar"){x.status="rascunho";x.publicada_em=null;return R(x)}
      if(g.ac==="/desempenho"){const n=Math.round(40+x.id*7);return R({publicacao_id:x.id,status:x.status,visualizacoes:n,alcance_estimado:Math.round(n*.7),cliques:Math.round(n*.1),salvamentos:Math.round(n*.05),compartilhamentos:Math.round(n*.02),interacoes:Math.round(n*.17),tem_dados:true})}}return g}
  if(r==="/cupons/resumo")return R({por_estado:{},resgatados:12,utilizados:5});
  g=col("/cupons",D.cupons,b2=>({id:nid(),nome:b2.nome,codigo:b2.codigo||"DEMO"+Math.floor(Math.random()*900+100),descricao:b2.descricao||"",tipo_desconto:b2.tipo_desconto||"percentual",valor_percentual:b2.valor_percentual||null,valor_fixo_centavos:b2.valor_fixo_centavos||null,item_id:b2.item_id||null,inicio:b2.inicio||null,fim:b2.fim||null,condicoes:b2.condicoes||"",valor_minimo_centavos:b2.valor_minimo_centavos||null,estado:"rascunho",status:"rascunho",quantidade_total:b2.quantidade_total||null,limite_por_pessoa:b2.limite_por_pessoa||1,estatisticas:{visualizados:0,resgatados:0,utilizados:0,taxa_resgate:null,taxa_uso:null,restantes:b2.quantidade_total||null}}),(x,b2)=>Object.assign(x,b2));
  if(g){if(g.x){const x=g.x,set=s=>{x.status=s;x.estado=s;return R(x)};if(g.ac==="/ativar")return set("ativo");if(g.ac==="/pausar")return set("pausado");if(g.ac==="/encerrar")return set("encerrado")}return g}
  if(r==="/cupons-uso"){const c=(b.codigo||"").toUpperCase();if(c==="DEMO1234"){return R({ok:true,cupom:{nome:D.cupons[0].nome,descricao:D.cupons[0].descricao}})}return E("Código não encontrado. Na demonstração, use DEMO1234.",404)}
  if(r==="/campanhas"&&mt==="GET")return R({veiculacao_disponivel:false,itens:D.camps});
  g=col("/campanhas",D.camps,b2=>({id:nid(),nome:b2.nome,objetivo:b2.objetivo||"visibilidade",item_id:b2.item_id||null,titulo:b2.titulo||"",texto:b2.texto||"",midias:[],inicio:b2.inicio||null,fim:b2.fim||null,orcamento_centavos:b2.orcamento_centavos||null,status:"rascunho",criado_em:agoraIso(),atualizado_em:agoraIso()}),(x,b2)=>{const {midia_ids,...o}=b2;Object.assign(x,o)});
  if(g){if(g.x){const x=g.x;if(g.ac==="/planejar"){if(!(x.titulo||x.texto)||!x.inicio||!x.fim||!x.orcamento_centavos)return E("Complete: texto da campanha, período, orçamento");x.status="planejada";return R(x)}
      if(g.ac==="/ativar")return E("A veiculação paga ainda não está disponível no Turiz. A campanha fica planejada e nada é cobrado.",409);if(g.ac==="/pausar"){x.status="pausada";return R(x)}if(g.ac==="/encerrar"){x.status="encerrada";return R(x)}}return g}
  return E("Não encontrado",404)};
A.demo=()=>{st.demo=true;D=null;PNL.reset();st.demo=true;PNL.iniciar()};
A.demooff=()=>{st.demo=false;D=null;PNL.reset();st.fase="idle";PNL.iniciar()};
})();
/*EMP-DEMO-FIM*/
