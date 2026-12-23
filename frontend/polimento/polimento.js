/* ===== TURIZ POLIMENTO (JS) =====
   Pequenos ajustes de interface que dependem do DOM já desenhado. Não muda dados, rotas nem ações.
   1. Toda barra de abas ganha o destaque deslizante (antes só algumas tinham) e, se não couber, rola com a aba escolhida à vista.
   2. Os ícones da seção "Empreendedor" em Configurações apareciam como molduras vazias: o desenho deles só existia dentro do painel.
   3. O menu do painel da empresa ganha um destaque que desliza até a aba escolhida.
   4. Ao escolher um chip ou ligar um interruptor, a tela é redesenhada e a transição se perdia: a animação é refeita no elemento novo,
      e a faixa de chips não volta para o começo.
   5. Miniaturas com foto ilustrativa usam o mesmo selo das listas de eventos.
   Tudo respeita "Reduzir animações" (MO.reduced()). */
const POL=(()=>{
  const ROLAM=".tabs,.m-chips,.emp-seg";
  /* 1. abas */
  function abas(){
    const R=document.getElementById("root");if(!R)return;let novas=0;
    R.querySelectorAll(".tabs[role=tablist]:not(.seg)").forEach((el,i)=>{
      el.classList.add("seg");el.dataset.seg="pl-"+((S.route&&S.route.n)||"x")+"-"+(el.getAttribute("aria-label")||i);
      const ind=document.createElement("span");ind.className="ind";ind.setAttribute("aria-hidden","true");el.prepend(ind);novas++});
    if(novas)placeSegs(true)}
  /* faixas que rolam: esmaece a borda com conteúdo escondido e mantém a escolha à vista */
  function bordas(el){const max=el.scrollWidth-el.clientWidth;el.classList.toggle("pl-fl",max>2&&el.scrollLeft>2);el.classList.toggle("pl-fr",max>2&&el.scrollLeft<max-2)}
  function prep(el){if(el._pl)return false;el._pl=1;el.addEventListener("scroll",()=>bordas(el),{passive:true});return true}
  function faixas(){
    document.querySelectorAll(ROLAM).forEach(el=>{
      if(!el.offsetWidth)return;
      if(prep(el)){
        if(el.scrollWidth>el.clientWidth+2){const cur=el.querySelector('[aria-selected="true"]')||(el.matches(".tabs")?null:el.querySelector('[aria-pressed="true"]'));
          if(cur&&(cur.offsetLeft<el.scrollLeft||cur.offsetLeft+cur.offsetWidth>el.scrollLeft+el.clientWidth)){
            const b=el.style.scrollBehavior;el.style.scrollBehavior="auto";el.scrollLeft=Math.max(0,cur.offsetLeft-(el.clientWidth-cur.offsetWidth)/2);el.style.scrollBehavior=b}}}
      bordas(el)})}
  /* 2. sprite do painel em Configurações */
  if(typeof PNL!=="undefined"&&PNL.settingsHtml&&PNL.SPRITE){const s0=PNL.settingsHtml;
    /* Configurações e o painel nunca estão na tela ao mesmo tempo (o painel é tela cheia), então os ids do desenho não se repetem */
    PNL.settingsHtml=function(){const h=s0.apply(this,arguments);return h.indexOf('href="#e-')>=0?PNL.SPRITE+h:h}}
  /* 3. destaque do menu do painel */
  let EIND=null,semAnim=false;
  function menuPainel(){
    const nav=document.querySelector(".emp-tabs");if(!nav){EIND=null;return}
    const cur=nav.querySelector('[aria-current="page"]');if(!cur||!cur.offsetWidth)return;
    let ind=nav.querySelector(".pl-eind");if(!ind){ind=document.createElement("span");ind.className="pl-eind";ind.setAttribute("aria-hidden","true");nav.prepend(ind)}
    const x=cur.offsetLeft,y=cur.offsetTop,w=cur.offsetWidth,h=cur.offsetHeight,k=x+","+y+","+w+","+h;
    if(ind._k===k)return;ind._k=k;
    ind.style.cssText=`left:${x}px;top:${y}px;width:${w}px;height:${h}px`;nav.classList.add("pl-ind-on");
    if(!semAnim&&EIND&&(EIND.x!==x||EIND.y!==y))MO.play(ind,[{transform:`translate(${EIND.x-x}px,${EIND.y-y}px)`},{transform:"none"}],{...MOTION.spring.snappy,fill:"none"});
    EIND={x,y}}
  /* 4. animação no elemento redesenhado */
  let ULT=null;
  document.addEventListener("click",e=>{const t=e.target&&e.target.closest?e.target.closest("[data-act]"):null;if(!t){return}
    const box=t.closest(ROLAM);
    ULT={act:t.getAttribute("data-act"),el:t,t:performance.now(),sw:t.classList.contains("switch")?t.getAttribute("aria-checked"):null,
      pr:t.getAttribute("aria-pressed"),sl:box?box.scrollLeft:null}},true);
  function depois(){
    if(!ULT)return;if(performance.now()-ULT.t>1500){ULT=null;return}
    if(ULT.el.isConnected)return;
    let n=null;try{n=document.querySelector(`[data-act="${CSS.escape(ULT.act)}"]`)}catch(e){}
    if(!n)return;const u=ULT;ULT=null;
    const box=n.closest(ROLAM);if(box)prep(box);
    if(box&&u.sl!=null&&box.scrollWidth>box.clientWidth+2){const b=box.style.scrollBehavior;box.style.scrollBehavior="auto";box.scrollLeft=u.sl;
      if(n.offsetLeft<box.scrollLeft||n.offsetLeft+n.offsetWidth>box.scrollLeft+box.clientWidth)box.scrollLeft=Math.max(0,n.offsetLeft-(box.clientWidth-n.offsetWidth)/2);
      box.style.scrollBehavior=b;bordas(box)}
    if(MO.reduced())return;
    if(n.classList.contains("switch")&&u.sw!=null){const on=n.getAttribute("aria-checked");if(on!==u.sw)n.classList.add(on==="true"?"pl-sw-on":"pl-sw-off")}
    else if(n.matches(".chip,.emp-pill")&&n.getAttribute("aria-pressed")==="true"&&u.pr!=="true")n.classList.add("pl-pop");
    else if(n.matches(".tabs>button")){const c=document.querySelector("#main .legal");if(c)c.classList.add("pl-troca")}}
  /* 5. selo de foto ilustrativa nas miniaturas */
  function selos(){
    document.querySelectorAll("#root :is(.hrow,.m-thumb) .ilus").forEach(s=>{const n=document.createElement("span");n.className="ilus-ic";n.setAttribute("role","img");
      n.setAttribute("aria-label","Foto ilustrativa");n.title="Foto ilustrativa";n.innerHTML=ic("info");s.replaceWith(n)})}
  /* um passe por mudança no DOM, no mesmo quadro (antes de pintar): sem salto visível */
  let ocupado=false;
  function passe(){if(ocupado)return;ocupado=true;try{abas();selos();depois();menuPainel();faixas()}catch(e){}finally{ocupado=false}}
  if(window.MutationObserver)new MutationObserver(ms=>{for(const m of ms)if(m.addedNodes.length){passe();return}}).observe(document.body,{childList:true,subtree:true});
  let rz;addEventListener("resize",()=>{cancelAnimationFrame(rz);rz=requestAnimationFrame(()=>{semAnim=true;const nav=document.querySelector(".emp-tabs .pl-eind");if(nav)nav._k="";menuPainel();semAnim=false;
    document.querySelectorAll(ROLAM).forEach(bordas)})});
  if(document.fonts&&document.fonts.ready)document.fonts.ready.then(()=>{semAnim=true;const i=document.querySelector(".emp-tabs .pl-eind");if(i)i._k="";menuPainel();semAnim=false;placeSegs(false)});
  queueMicrotask(passe);
  return{passe}})();
