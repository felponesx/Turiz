#!/usr/bin/env python3
"""Variante visual "v2" da tela Início do app Turiz (proposta de refinamento no estilo de guias como o Airbnb). NÃO altera os dados.

  python frontend/patch_visual_v2.py <pagina_atual.html> <pagina_nova.html>

Mudanças: busca em cápsula no topo (cidade e total dentro do texto); categorias em fileira horizontal; sem cartão gigante de abertura;
carrosséis de 2 cartões com 3 linhas curtas (nome + nota / categoria · bairro / preço · horário); "Mais perto de você" em carrossel com
nomes limpos (sem Ltda/ME/EPP/S.A., sem 'Estacionamento'); botão circular com seta nos cabeçalhos; coração e etiqueta translúcidos;
barra inferior com rótulos de 10 px e vidro. Saída: 0 = aplicada, 3 = já aplicada, 2 = trecho esperado não achado."""
import re
import sys

MARCA = "/* ===== VISUAL V2"
INI = "V.home=()=>{const feat"
FIM = "V.foryou=()=>{"

HOME = r'''/* ===== VISUAL V2: Início enxuto ===== */
const v2Limpa=n=>String(n||"").replace(/[,\s]+(ltda|me|epp|eireli|ss|s\/?a)\.?(?=\s|$)/gi,"").replace(/\s{2,}/g," ").trim();
const V2_RUIDO=/\b(estacionamento|garagem|posto de (combustivel|combustível|gasolina))\b/i;
const v2Ok=p=>!V2_RUIDO.test(p.name||"");
const v2Aberto=p=>p.hours&&p.hours!=="Horário não informado"?p.hours:"";
const v2Card=(p)=>{const nome=v2Limpa(p.name),l2=[p.cuisine&&p.cuisine!==p.type?p.cuisine:"",p.hood||p.region].filter(Boolean).map(esc).join(" · "),
  l3=[mPreco(p),v2Aberto(p)||mKm(p)].filter(Boolean).map(esc).join(" · ");
  return`<article class="m-tcard v2-card" data-go="place:${p.id}" tabindex="0" role="link"><div class="ph m-ph" style="aspect-ratio:4/4.4">${plMedia(p)}<span class="m-tag">${esc(p.type||"Lugar")}${p.tematico?" · Temático":""}</span>${heart(favKey("p",p.id))}</div>
<div class="v2-l1"><b>${esc(nome)}</b>${mNota(p)}</div><p class="v2-l2">${l2||"&nbsp;"}</p><p class="v2-l3">${l3||"&nbsp;"}</p></article>`};
/* guias montados só com o que o app já tem (lugares com foto): por cozinha, por tipo e por bairro; nada inventado */
const v2Guias=()=>{const com=P.filter(p=>plImg(p)&&v2Ok(p)),agr=(f)=>{const m={};com.forEach(p=>{const k=f(p);if(k&&k!=="São Paulo")(m[k]=m[k]||[]).push(p)});return Object.entries(m).filter(([,l])=>l.length>=3).sort((a,b)=>b[1].length-a[1].length||a[0].localeCompare(b[0]))};
  const cui=agr(p=>p.cuisine&&p.cuisine!==p.type?p.cuisine:""),tipo=agr(p=>p.type),bai=agr(p=>p.hood||p.region);
  const tiles=[...tipo.slice(0,4).map(([t,l])=>({t:(t.endsWith("s")?t:t+"s"),n:l.length,p:l[0],act:"cat:explore:"+t})),...cui.slice(0,5).map(([c,l])=>({t:c,n:l.length,p:l[0],act:"cat:explore:cuisine:"+c}))];
  const tilesHtml=tiles.length?`<section class="m-sec"><div class="m-sh"><div><h3>Guias para explorar</h3><p>Por tipo de lugar e por cozinha</p></div></div><div class="hscroll v2-gtiles">${tiles.map(g=>`<button class="v2-gt" data-act="${esc(g.act)}"><div class="ph">${plMedia(g.p)}</div><span class="v2-gt-b"><b>${esc(g.t)}</b><small>${num(g.n)} lugares</small></span></button>`).join("")}</div></section>`:"";
  const car=[...cui.slice(0,3).map(([c,l])=>["Guia de "+c,l.length+" lugares com foto",l,"cat:explore:cuisine:"+c]),...bai.slice(0,3).map(([b,l])=>["Guia do bairro: "+b,l.length+" lugares com foto",l,""])];
  return{tilesHtml,carHtml:car.map(([t,sub,l,act])=>`<section class="m-sec"><div class="m-sh"><div><h3>${esc(t)}</h3><p>${esc(sub)}</p></div>${act?`<button class="v2-arrow" data-act="${esc(act)}" aria-label="Ver todos: ${esc(t)}">→</button>`:""}</div><div class="hscroll v2-car">${l.slice(0,8).map(v2Card).join("")}</div></section>`).join("")}};
const v2Sec=(t,sub,go,corpo)=>`<section class="m-sec"><div class="m-sh"><div><h3>${t}</h3>${sub?`<p>${sub}</p>`:""}</div>${go?`<button class="v2-arrow" data-go="${go}" aria-label="Ver tudo: ${esc(t)}">→</button>`:""}</div>${corpo}</section>`;
V.home=()=>{const vis=visited(),com=P.filter(p=>plImg(p)&&v2Ok(p)),
  disc=[...com.filter(p=>p.dist<60),...com.filter(p=>p.dist>=60)].slice(0,10),
  usados=new Set(disc.map(p=>p.id)),perto=mNear().filter(p=>v2Ok(p)&&!usados.has(p.id)).slice(0,8),today=E.filter(e=>e.day==="hoje");
const G=v2Guias(),cats=[["Restaurantes","fork","explore:Restaurante"],["Bares","glass","explore:Bar"],["Padarias","bread","explore:Padaria"],["Docerias","cake","explore:Doceria"],["Cafeterias","coffee","explore:Cafeteria"],["Temáticos","tag","explore:tematico"],["Festas","star","go:parties"],["Eventos","ticket","go:parties:fds"],["Pizzarias","fork","explore:cuisine:Pizzaria"]];
return`<div class="v2-top"><form class="search v2-search" id="homeq" role="search">${ic("search")}<input id="hq" placeholder="Buscar em São Paulo, SP" aria-label="Buscar"></form>
<button class="m-ib" data-go="favs" aria-label="Favoritos: ${S.fav.size}">${ic("heart")}</button></div>
<div class="hscroll v2-cats">${cats.map(([l,i,g])=>`<button class="v2-cat" data-act="cat:${g}"><span class="c">${ic(i)}</span>${l}</button>`).join("")}</div>
${typeof badaladosHtml==="function"?badaladosHtml():""}
${v2Sec("Descubra algo novo","","foryou",`<div class="hscroll v2-car">${disc.map(v2Card).join("")}</div>`)}
${G.tilesHtml}
${v2Sec("O que está acontecendo hoje","","parties",today.length?`<div class="hscroll v2-car">${today.map(mEvCard).join("")}</div>`:`<div class="card pad row" style="gap:14px"><span class="ico">${ic("star")}</span><div><b>Nenhum evento para hoje</b><div class="sub">Veja os próximos na aba Festas</div></div></div>`)}
<section class="m-sec"><div class="m-sh"><h3>Explorar por cozinha</h3></div><div class="hscroll m-chips">${CUISINES.map(c=>`<button class="chip" data-act="cat:explore:cuisine:${esc(c)}">${esc(c)}<span class="n">${num(CUI_N[c])}</span></button>`).join("")}</div></section>
${G.carHtml}
${perto.length?v2Sec("Mais perto de você","A poucos passos da Praça da Sé (posição simulada)","",`<div class="hscroll v2-car">${perto.map(v2Card).join("")}</div>`):""}`};

'''

CSS = r'''
/* ===== VISUAL V2: estilos ===== */
.v2-top{display:flex;align-items:center;gap:10px;margin-bottom:14px}
.v2-search{flex:1;min-width:0;border-radius:999px!important;min-height:52px;padding:0 20px;background:var(--surface);border:1px solid var(--line);box-shadow:0 4px 16px rgba(0,0,0,.10)!important}
.v2-search input{text-overflow:ellipsis}
.v2-cats{margin:0 -16px 6px;padding:2px 16px 8px;gap:8px;scroll-padding-inline:16px}
.v2-cat{display:inline-flex;align-items:center;gap:8px;border:1px solid var(--line);background:var(--surface);color:var(--ink);border-radius:999px;padding:8px 14px 8px 8px;font-size:.82rem;font-weight:600;white-space:nowrap}
.v2-cat .c{width:30px;height:30px;border-radius:50%;background:var(--brand-soft);color:var(--brand);display:grid;place-items:center}
.v2-cat .i{width:17px;height:17px}
.v2-car{gap:12px}
.v2-car>.m-tcard{width:calc(46% - 6px);min-width:150px;max-width:260px}
.v2-card .ph{border-radius:14px}
.v2-l1{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin-top:8px}
.v2-l1 b{font-weight:600;font-size:.92rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.v2-l1 .m-nota{flex:none;font-size:.8rem}
.v2-l2,.v2-l3{margin:1px 0 0;font-size:.8rem;color:var(--ink-2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.v2-l3{font-size:.78rem;opacity:.85}
.v2-gtiles{gap:12px}
.v2-gt{position:relative;flex:none;width:150px;height:190px;border:0;padding:0;border-radius:16px;overflow:hidden;background:var(--surface-2);text-align:left;color:#fff}
.v2-gt .ph{position:absolute;inset:0;border-radius:0;margin:0;aspect-ratio:auto}
.v2-gt .ph img,.v2-gt .ph svg{width:100%;height:100%;object-fit:cover}
.v2-gt::after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,0) 35%,rgba(0,0,0,.72) 100%)}
.v2-gt-b{position:absolute;left:12px;right:12px;bottom:12px;z-index:1;display:grid;gap:2px}
.v2-gt-b b{font-size:1rem;font-weight:700;letter-spacing:-.01em;line-height:1.2}
.v2-gt-b small{font-size:.74rem;opacity:.85}
.v2-arrow{width:34px;height:34px;border-radius:50%;border:0;background:var(--brand-soft);color:var(--brand);display:grid;place-items:center;flex:none;font-size:1rem}
.v2-arrow .i{width:16px;height:16px}
.m-sh{align-items:center}
/* coração e etiqueta discretos sobre a foto */
.v2-card .heart,.m-tcard .heart{background:rgba(0,0,0,.28)!important;color:#fff!important;border:0!important;-webkit-backdrop-filter:blur(4px);backdrop-filter:blur(4px)}
.v2-card .heart[aria-pressed="true"],.m-tcard .heart[aria-pressed="true"]{background:var(--brand)!important;color:var(--brand-ink)!important}
.v2-card .m-tag,.m-tcard .m-tag{background:rgba(250,248,245,.92)!important;color:#1A1D1C!important;border:0!important;font-weight:600}
/* barra inferior: rótulos menores e vidro */
.tabbar button{font-size:10px!important}
.tabbar{background:color-mix(in srgb,var(--surface) 80%,transparent)!important;-webkit-backdrop-filter:blur(12px)!important;backdrop-filter:blur(12px)!important}
'''


def aplicar(html):
    if MARCA in html:
        return html, "ja"
    i, j = html.find(INI), html.find(FIM)
    if i < 0 or j < i or html.count(INI) != 1:
        return html, "falta:V.home"
    if "</style>" not in html:
        return html, "falta:style"
    html = html[:i] + HOME + html[j:]
    k = html.rfind("</style>")
    html = html[:k] + CSS + html[k:]
    html = re.sub(r"<title>[^<]*</title>", "<title>TURIZ — visual v2</title>", html, count=1)
    return html, "ok"


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    novo, st = aplicar(open(argv[1], encoding="utf-8").read())
    if st.startswith("falta"):
        print("ERRO: trecho esperado não encontrado:", st)
        return 2
    open(argv[2], "w", encoding="utf-8").write(novo)
    print("já aplicada" if st == "ja" else "visual v2 aplicado")
    return 3 if st == "ja" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
