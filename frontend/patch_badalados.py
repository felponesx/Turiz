#!/usr/bin/env python3
"""Acrescenta à tela Início do app Turiz a seção "Os mais badalados" (melhor da cidade, de cada zona e de cada bairro).

  python frontend/patch_badalados.py <pagina_atual.html> <pagina_nova.html>

Os dados vêm de mais/badalados.json (gerado por omnidata/badalados.py, só com evidência publicada) e são buscados DEPOIS de abrir a página;
sem o arquivo, a seção simplesmente não aparece. Idempotente. Saída: 0 = remendada, 3 = já estava, 2 = trecho esperado não achado."""
import sys

MARCA = "/* ===== BADALADOS"
ANCORA_JS = 'const REGIONS=["Centro","Zona Sul","Zona Oeste","Zona Norte","Zona Leste"];'
ANCORA_HOME = '<section class="m-sec"><div class="m-sh"><h3>Explorar por cozinha</h3>'

BLOCO = r'''/* ===== BADALADOS: o melhor da cidade, da zona e do bairro (só evidência publicada: prêmio, imprensa) =====
   Dados em mais/badalados.json, baixado depois de abrir. Se faltar, a seção não aparece. */
const BAD={dados:null,sel:"Cidade",idx:null,n:-1};
const normB=t=>String(t||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]/g,"");
function badTodos(){const d=BAD.dados;return d?[...d.cidade,...Object.values(d.zonas).flat(),...Object.values(d.bairros)]:[]}
function badAcha(it){
  if(BAD.n!==P.length){const quer=new Set(badTodos().map(x=>normB(x.n)));BAD.idx=new Map();
    for(const p of P){const k=normB(p.name);if(quer.has(k)){(BAD.idx.get(k)||BAD.idx.set(k,[]).get(k)).push(p)}}BAD.n=P.length}
  const c=BAD.idx.get(normB(it.n))||[];
  return typeof it.lat==="number"&&typeof it.lon==="number"?c.find(p=>hav(it.lat,it.lon,p.lat,p.lon)<0.3):null}
/* política do projeto (politicas.yml → publicacao.so_com_foto_propria): só aparece quem JÁ está no app, isto é, tem foto própria aprovada */
function badBruto(sel){const d=BAD.dados;if(!d)return[];
  if(sel==="Cidade")return d.cidade;
  if(sel==="Bairros")return Object.values(d.bairros).sort((a,b)=>b.p-a.p||a.n.localeCompare(b.n));
  return d.zonas[sel]||[]}
function badItens(sel){return badBruto(sel||BAD.sel).filter(badAcha)}
function badCard(it,i){
  const p=badAcha(it),loc=[it.b,it.z].filter(Boolean).map(sanT).join(" • "),
  pv=(it.pv||[]).map(x=>`<p class="note" style="margin:2px 0 0">${esc(sanT(x))}</p>`).join(""),
  lk=(it.l||[]).map(l=>{const u=urlSeg(l.u);return u?`<a href="${esc(u)}" target="_blank" rel="noopener noreferrer" class="note">${esc(sanT(l.v||"Matéria"))}</a>`:""}).join(" · "),
  corpo=`<div style="display:flex;gap:12px;align-items:flex-start"><b style="font-size:1.1rem;min-width:1.6em">${i+1}</b><div><b>${esc(sanT(it.n))}</b>${loc?`<div class="sub">${esc(loc)}</div>`:""}${pv}${lk?`<div style="margin-top:4px">${lk}</div>`:""}</div></div>`;
  return p?`<article class="card pad" data-go="place:${p.id}" tabindex="0" role="link" style="margin-bottom:8px">${corpo}</article>`:`<article class="card pad" style="margin-bottom:8px">${corpo}</article>`}
function badaladosHtml(){
  const d=BAD.dados;if(!d||!Array.isArray(d.cidade)||!d.cidade.length)return"";
  const abas=["Cidade",...Object.keys(d.zonas||{}),"Bairros"].filter(a=>badItens(a).length);
  if(!abas.length)return"";
  if(!abas.includes(BAD.sel))BAD.sel=abas[0];
  const nota=BAD.sel==="Cidade"?"Os mais citados e premiados da cidade":BAD.sel==="Bairros"?"O melhor de cada bairro":(BAD.sel==="Centro"?"O melhor do Centro":"O melhor da "+BAD.sel.toLowerCase())+" (zona aproximada)";
  return`<section class="m-sec" id="bad-sec"><div class="m-sh"><div><h3>Os mais badalados</h3><p>${nota}. Só entra quem tem prêmio ou citação publicada.</p></div></div>
<div class="hscroll m-chips">${abas.map(a=>`<button class="chip" data-bad="${esc(a)}"${a===BAD.sel?' style="background:var(--ink);color:var(--bg)"':""}>${esc(a)}</button>`).join("")}</div>
<div style="margin-top:10px">${badItens().map(badCard).join("")}</div></section>`}
document.addEventListener("click",e=>{const t=e.target.closest&&e.target.closest("[data-bad]");if(!t)return;
  BAD.sel=t.getAttribute("data-bad");const el=document.getElementById("bad-sec");if(el)el.outerHTML=badaladosHtml()});
function carregarBad(){
  fetch("mais/badalados.json").then(r=>r.ok?r.json():null).then(d=>{
    if(!d||!Array.isArray(d.cidade)||typeof d.zonas!=="object"||typeof d.bairros!=="object")return;
    BAD.dados=d;BAD.n=-1;if(typeof atualizarTelaMais==="function")atualizarTelaMais();else render()}).catch(()=>{})}
setTimeout(carregarBad,700);
/* ===== fim BADALADOS ===== */
'''


CORRECAO = '(BAD.sel==="Centro"?"O melhor do Centro":"O melhor da "+BAD.sel.toLowerCase())+" (zona aproximada)"'


def remendar(html):
    if MARCA in html:      # páginas remendadas por versão anterior: só corrige o texto "O melhor da centro"
        return html.replace('"O melhor da "+BAD.sel.toLowerCase()+" (zona aproximada)"', CORRECAO), "ja"
    if html.count(ANCORA_JS) != 1:
        return html, "falta:ancora(const REGIONS)"
    if html.count(ANCORA_HOME) != 1:
        return html, "falta:secao(Explorar por cozinha)"
    html = html.replace(ANCORA_JS, BLOCO + ANCORA_JS, 1)
    html = html.replace(ANCORA_HOME, "${badaladosHtml()}\n" + ANCORA_HOME, 1)
    return html, "ok"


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
    print("já remendada" if estado == "ja" else "remendada: seção Badalados inserida")
    return 3 if estado == "ja" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
