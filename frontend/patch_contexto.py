#!/usr/bin/env python3
"""Ensina o Turiz visual a mostrar o pacote das integrações da API (bloco <!--API-CONTEXTO-->, veja app/integracoes/pacote.py).

  python frontend/patch_contexto.py <pagina_atual.html> <pagina_nova.html>

O que aparece (só quando o pacote traz o dado; sem ele, a tela fica exatamente como era):
  Início   faixa "Hoje em São Paulo": temperatura, mínima e máxima, chance de chuva, sugestão, pôr do sol, feriado de hoje ou o próximo
  Festas   previsão do dia escolhido (Hoje, Amanhã, Fim de semana) acima da lista
  Evento   "No dia do evento": previsão (até 16 dias antes), pôr do sol e hora dourada, feriado naquele dia
  Lugar    "Na Wikipedia": resumo com crédito e licença, para os lugares que têm artigo
Servido pela própria API (PROTO=false), o app busca o pacote atualizado em /integracoes/pacote; publicado como artefato, usa o embutido.

Mexe num ponto só: insere o bloco "CONTEXTO DA CIDADE" antes de `/* ---------- shell + render ---------- */` (quando V.home,
V.place, V.parties e V.event já existem e são embrulhados). O bloco roda dentro de uma função (não cria nomes globais) e aplica o
próprio CSS. Todo texto vindo do pacote passa por esc(). Idempotente. Códigos de saída: 0 = remendado, 3 = já estava remendado, 2 = trecho esperado não achado."""
import json
import sys

MARCA = "/* ===== CONTEXTO DA CIDADE"
ANCORA = "/* ---------- shell + render ---------- */"
# trechos das telas onde as seções entram (o bloco confere de novo em tempo de execução e, se não achar, não mexe na tela)
TRECHOS = {
    "V.home": '<p class="kpi-line"',
    "V.parties": '<p class="m-count" style="margin:16px 0 8px">',
    "realEvent": '<h2 style="font-size:1.05rem;margin:16px 0 8px">Fonte dos dados</h2>',
    "V.place": '<p class="note" style="margin-top:12px">${srcNoteP(p)',
    "V.event": "V.event=()=>{",
}

CSS = """.ctx-hoje{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 14px;margin-top:12px;padding:12px 14px;border-radius:var(--r);background:var(--surface);box-shadow:var(--shadow-sm);color:var(--ink-2);font-size:.88rem}
.ctx-hoje .ctx-t{flex-basis:100%;font-weight:600;color:var(--ink);font-size:.8rem;letter-spacing:.02em}
.ctx-hoje b{color:var(--ink);font-variant-numeric:tabular-nums}.ctx-hoje .ctx-g{font-size:1.35rem;line-height:1}
.ctx-hoje .ctx-s,.ctx-dia .ctx-s{flex-basis:100%;margin-top:2px;font-size:.82rem}
.ctx-fer{color:var(--warn);background:var(--warn-soft);border-radius:999px;padding:1px 9px;font-size:.8rem}
.ctx-dia{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:baseline;margin:12px 0 4px;color:var(--ink-2);font-size:.86rem}
.ctx-dia b{color:var(--ink);font-variant-numeric:tabular-nums}
.ctx-evt .kv b{font-variant-numeric:tabular-nums}
"""

BLOCO = r'''/* ===== CONTEXTO DA CIDADE: clima, sol, feriados e Wikipedia montados pela API (app/integracoes/pacote.py) =====
   O pacote vem embutido no bloco api-contexto; servido pela API (PROTO=false), o app busca a versão do momento em /integracoes/pacote.
   Sem pacote ou sem um dado, a tela fica como era: nada é estimado nem inventado aqui.
   Tudo fica dentro desta função: nenhum nome novo no escopo global da página (só V.home/V.parties/V.event/V.place são embrulhados). */
(()=>{
try{const st=document.createElement("style");st.id="ctx-css";st.textContent=__CSS__;document.head.appendChild(st)}catch(x){}
let CTX=(()=>{try{const d=JSON.parse(document.getElementById("api-contexto").textContent);return d&&typeof d==="object"?d:{}}catch(x){return{}}})();
const ctxYmd=d=>new Intl.DateTimeFormat("en-CA",{timeZone:"America/Sao_Paulo"}).format(d);
const ctxHoje=()=>ctxYmd(new Date());
const ctxSoma=(ymd,n)=>ctxYmd(new Date(new Date(ymd+"T12:00:00-03:00").getTime()+n*864e5));
const ctxDia=ymd=>(CTX.dias&&CTX.dias[ymd])||null;
const ctxDM=ymd=>ymd.slice(8,10)+"/"+ymd.slice(5,7);
const ctxN=v=>v==null||v===""||!isFinite(+v)?null:Math.round(+v);
const ctxHM=v=>/^\d{2}:\d{2}$/.test(String(v||""))?String(v):"";
const ctxUrl=u=>/^https:\/\/[^\s"'<>]+$/.test(String(u||""))?String(u):"";
const ctxFonteClima=()=>({open_meteo:"Open-Meteo",hgbrasil:"HG Brasil"}[CTX.fontes&&CTX.fontes.clima]||"");
function ctxFeriado(ymd){const d=ctxDia(ymd);if(d&&d.feriado)return d.feriado;return(CTX.feriados||[]).find(f=>f&&f.data===ymd)||null}
function ctxProxFeriado(){const h=ctxHoje();return(CTX.feriados||[]).find(f=>f&&typeof f.data==="string"&&f.data>h)||null}
function ctxClimaTxt(c){if(!c)return"";const mi=ctxN(c.min),ma=ctxN(c.max),ch=ctxN(c.chuva_prob);
  return[c.descricao?esc(c.descricao):"",mi!=null&&ma!=null?`<b>${mi}°</b> a <b>${ma}°</b>`:"",ch!=null?`chuva <b>${ch}%</b>`:""].filter(Boolean).join(" · ")}
function ctxSecHome(){
  const h=ctxHoje(),d=ctxDia(h),fer=ctxFeriado(h),prox=fer?null:ctxProxFeriado();if(!d&&!fer&&!prox)return"";
  const c=d&&d.clima,ag=d&&d.agora,t=ag?ctxN(ag.temperatura):null,por=d&&d.sol?ctxHM(d.sol.por):"";
  const partes=[t!=null?`<span><b class="ctx-g">${t}°</b> agora</span>`:"",c?`<span>${ctxClimaTxt(c)}</span>`:"",por?`<span>Pôr do sol <b>${por}</b></span>`:"",
    fer?`<span class="ctx-fer">Hoje é feriado: ${esc(fer.nome)}</span>`:prox?`<span>Próximo feriado <b>${ctxDM(prox.data)}</b> ${esc(prox.nome)}</span>`:""].filter(Boolean);
  if(!partes.length)return"";
  return`<div class="ctx-hoje" role="group" aria-label="Hoje em São Paulo"><span class="ctx-t">Hoje em São Paulo</span>${partes.join("")}${c&&c.sugestao?`<span class="ctx-s">${esc(c.sugestao)}${ctxFonteClima()?` · previsão ${esc(ctxFonteClima())}`:""}</span>`:""}</div>`}
function ctxSecParties(){
  const t=S.tab&&S.tab.parties,h=ctxHoje();if(S.pf&&S.pf.q&&S.pf.q.trim())return"";
  let dias=[];if(t==="hoje")dias=[h];else if(t==="amanha")dias=[ctxSoma(h,1)];
  else if(t==="fds"){const w=new Date(h+"T12:00:00-03:00").getUTCDay(),sab=w===0?ctxSoma(h,-1):ctxSoma(h,(6-w+7)%7);dias=[sab,ctxSoma(sab,1)].filter(x=>x>=h)}
  const it=dias.map(y=>{const d=ctxDia(y),c=d&&d.clima,f=ctxFeriado(y);if(!c&&!f)return"";
    return`<span>${dias.length>1?`<b>${["dom","seg","ter","qua","qui","sex","sáb"][new Date(y+"T12:00:00-03:00").getUTCDay()]}</b> `:""}${c?ctxClimaTxt(c):""}${f?` <span class="ctx-fer">${esc(f.nome)}</span>`:""}</span>`}).filter(Boolean);
  if(!it.length)return"";const c0=(ctxDia(dias[0])||{}).clima;
  return`<div class="ctx-dia" role="note" aria-label="Previsão">${it.join("")}${c0&&c0.sugestao?`<span class="ctx-s">${esc(c0.sugestao)}</span>`:""}</div>`}
function ctxSecEvento(e){
  if(!e||!e.ini)return"";const ini=new Date(e.ini);if(isNaN(ini))return"";
  const y=ctxYmd(ini),h=ctxHoje();if(y<h)return"";
  const d=ctxDia(y),c=d&&d.clima,s=d&&d.sol,f=ctxFeriado(y),temDias=CTX.dias&&Object.keys(CTX.dias).length;
  const linhas=[];
  if(c)linhas.push(`<div class="kv"><span>Previsão</span><b>${ctxClimaTxt(c)}</b></div>`);
  else if(temDias&&y>ctxSoma(h,15))linhas.push(`<div class="kv"><span>Previsão</span><b style="font-weight:500">aparece até 16 dias antes</b></div>`);
  if(s&&ctxHM(s.por))linhas.push(`<div class="kv"><span>Pôr do sol</span><b>${ctxHM(s.por)}${ctxHM(s.hora_dourada)?` · hora dourada a partir de ${ctxHM(s.hora_dourada)}`:""}</b></div>`);
  if(f)linhas.push(`<div class="kv"><span>Feriado</span><b>${esc(f.nome)}</b></div>`);
  if(!linhas.length)return"";
  return`<h2 style="font-size:1.05rem;margin:16px 0 8px">No dia do evento</h2><div class="card pad ctx-evt">${linhas.join("")}${c&&c.sugestao?`<p class="note" style="margin-top:8px">${esc(c.sugestao)}${ctxFonteClima()?` Previsão: ${esc(ctxFonteClima())}.`:""}</p>`:""}${f?`<p class="note" style="margin-top:8px">Em feriado, horários e trânsito podem mudar. Confirme com o organizador.</p>`:""}</div>`}
function ctxSecLugar(p){
  const w=p&&CTX.wikipedia&&CTX.wikipedia[p.id];if(!w||!w.resumo)return"";const u=ctxUrl(w.url);
  return`<div class="sec"><header><h2>Na Wikipedia</h2></header><div class="card pad"><p>${esc(w.resumo)}</p><p class="note" style="margin-top:8px">Texto da ${u?`<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(w.credito||"Wikipedia")}</a>`:esc(w.credito||"Wikipedia")} · ${esc(w.licenca||"CC BY-SA 4.0")}</p></div></div>`}
const ctxAntes=(html,trecho,sec,ultimo)=>{if(!sec)return html;const i=ultimo?html.lastIndexOf(trecho):html.indexOf(trecho);return i<0?html:html.slice(0,i)+sec+html.slice(i)};
const _ctxHome=V.home,_ctxParties=V.parties,_ctxEvent=V.event,_ctxPlace=V.place;
V.home=()=>{const h=_ctxHome();try{return ctxAntes(h,'<p class="kpi-line"',ctxSecHome())}catch(x){return h}};
V.parties=()=>{const h=_ctxParties();try{return ctxAntes(h,'<p class="m-count" style="margin:16px 0 8px">',ctxSecParties())}catch(x){return h}};
V.event=()=>{const h=_ctxEvent();try{const e=EM[S.route.id];return e&&e.real?ctxAntes(h,'<h2 style="font-size:1.05rem;margin:16px 0 8px">Fonte dos dados</h2>',ctxSecEvento(e)):h}catch(x){return h}};
V.place=()=>{const h=_ctxPlace();try{const p=PM[S.route.id];return S.tab.place==="sobre"?ctxAntes(h,'<p class="note" style="margin-top:12px">',ctxSecLugar(p),true):h}catch(x){return h}};
window.TURIZ_CTX=()=>CTX;
/* PROTO pode ser declarado depois deste trecho: o try impede que isso pare o resto da página */
try{if(!PROTO&&/^https?:$/.test(location.protocol)){
  fetch("/integracoes/pacote",{headers:{Accept:"application/json"},credentials:"same-origin"}).then(r=>r.ok?r.json():null).then(j=>{
    if(!j||j.versao!==1||typeof j.dias!=="object")return;CTX=j;
    const a=document.activeElement,digitando=a&&(a.tagName==="INPUT"||a.tagName==="TEXTAREA"||a.tagName==="SELECT");
    if(!digitando&&S&&S.route&&["home","parties","event","place"].includes(S.route.n))render()}).catch(()=>{})}}catch(x){}
})();
'''


def remendar(html):
    """-> (html_novo, estado) com estado "ok" | "ja" | "falta:<trecho>"."""
    if MARCA in html:
        return html, "ja"
    if html.count(ANCORA) != 1:
        return html, "falta:ancora(shell + render)"
    for nome, trecho in TRECHOS.items():
        if trecho not in html:
            return html, f"falta:{nome}"
    if html.index(TRECHOS["V.event"]) > html.index(ANCORA):
        return html, "falta:V.event antes da âncora"
    return html.replace(ANCORA, bloco() + ANCORA, 1), "ok"


def bloco():
    """O código a inserir (o CSS vai junto, aplicado pelo próprio script: uma única inserção na página)."""
    return BLOCO.replace("__CSS__", json.dumps(CSS))


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    html = open(argv[1], encoding="utf-8").read()
    novo, estado = remendar(html)
    if estado.startswith("falta"):
        print("ERRO: trecho esperado não encontrado na página:", estado)
        return 2
    open(argv[2], "w", encoding="utf-8").write(novo)
    print("já remendada" if estado == "ja" else "remendada: bloco CONTEXTO DA CIDADE inserido")
    return 3 if estado == "ja" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
