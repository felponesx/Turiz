#!/usr/bin/env python3
"""Categoria "Franquias e redes" no app: tela com as redes (McDonald's, Burger King, Subway...) e as unidades mais perto de você.

  python frontend/patch_franquias.py <pagina_atual.html> <pagina_nova.html>

Dados em mais/franquias.json (omnidata/franquias.py), baixados DEPOIS de abrir a página; sem o arquivo a categoria some. Mostra a marca
(com a logo aprovada, se houver), quantas unidades existem na cidade, a mais próxima (distância e rua) e as próximas; abrir uma unidade
leva ao mapa do aparelho. Não cria página de lugar: é só a marca e o endereço público da unidade. Idempotente.
Saída: 0 remendada, 3 já estava, 2 trecho esperado não achado."""
import sys

MARCA = "/* ===== FRANQUIAS"
ANCORA_JS = 'const REGIONS=["Centro","Zona Sul","Zona Oeste","Zona Norte","Zona Leste"];'
ANCORA_TAB = 'favs:"favs"}[n]||"profile")'
ANCORA_GO = 'else if(a==="go"){if(c)S.tab.parties=c;go("parties")}'
ANCORA_PILL = '["Pizzarias","fork","explore:cuisine:Pizzaria"]];'
CSS = (".fr-card{display:flex;gap:14px;align-items:center;padding:14px;border:1px solid var(--line);border-radius:16px;background:var(--surface);margin-bottom:10px;width:100%;text-align:left}"
       ".fr-logo{width:52px;height:52px;border-radius:12px;background:#fff;display:flex;align-items:center;justify-content:center;flex:none;overflow:hidden;padding:5px;font-weight:700;color:#1A1D1C}"
       ".fr-logo img{max-width:100%;max-height:100%;object-fit:contain}.fr-card b{display:block}.fr-card .note{margin-top:2px}"
       ".fr-un{display:flex;justify-content:space-between;gap:10px;padding:10px 0;border-bottom:1px solid var(--line);font-size:.9rem}.fr-un:last-child{border-bottom:0}")

BLOCO = r'''/* ===== FRANQUIAS: redes com várias unidades (mais/franquias.json); só marca + endereço público, sem página de lugar ===== */
const FR={dados:null,sel:null,q:"",tipo:""};
const frNorm=t=>String(t||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]/g,"");
function frDist(r){let m=null;for(const u of r.u){const d=hav(USER[0],USER[1],u[0],u[1]);if(!m||d<m.d)m={d,u}}return m}
function frKm(d){return d<1?Math.round(d*1000)+" m":d.toFixed(1).replace(".",",")+" km"}
function frLogo(r){return r.d&&/^data:image\/webp;base64,[A-Za-z0-9+\/=]+$/.test(r.d)?`<img src="${r.d}" alt="Logo ${esc(r.n)}" loading="lazy">`:esc((r.n||"?").trim().slice(0,2).toUpperCase())}
function frLista(){const d=FR.dados;if(!d)return[];const q=frNorm(FR.q);
  return d.redes.filter(r=>(!q||frNorm(r.n).includes(q))&&(!FR.tipo||r.tipo===FR.tipo)).map(r=>({r,m:frDist(r)})).sort((a,b)=>a.m.d-b.m.d)}
function frMapa(u){return "https://www.google.com/maps/search/?api=1&query="+u[0]+","+u[1]}
const frView=()=>{const d=FR.dados;
  if(!d)return`<div class="top"><button class="iconbtn" data-act="back" aria-label="Voltar">${ic("back")}</button><h1>Franquias e redes</h1></div><p class="note">Carregando as redes…</p>`;
  if(FR.sel){const r=d.redes.find(x=>x.k===FR.sel);if(r){const ls=r.u.map(u=>({u,d:hav(USER[0],USER[1],u[0],u[1])})).sort((a,b)=>a.d-b.d).slice(0,25);
    return`<div class="top"><button class="iconbtn" data-act="fr:voltar" aria-label="Voltar">${ic("back")}</button><h1>${esc(r.n)}</h1></div>
<div class="fr-card"><span class="fr-logo">${frLogo(r)}</span><span><b>${num(r.t)} unidades na cidade</b><span class="note">As ${ls.length} mais próximas de você (posição de referência: Praça da Sé)</span></span></div>
<div class="card pad">${ls.map(x=>`<a class="fr-un" href="${frMapa(x.u)}" target="_blank" rel="noopener"><span>${esc(x.u[2]||"Endereço não informado")}</span><b>${frKm(x.d)}</b></a>`).join("")}</div>
<p class="note" style="margin-top:10px">A base não informa se a unidade é franquia ou loja própria da rede; por isso a categoria se chama franquias e redes.</p>`}}
  const tipos=[...new Set(d.redes.map(r=>r.tipo))].sort(),L=frLista().slice(0,60);
  return`<div class="top"><button class="iconbtn" data-act="back" aria-label="Voltar">${ic("back")}</button><h1>Franquias e redes</h1></div>
<form class="search v2-search" id="frq" role="search">${ic("search")}<input id="frqi" value="${esc(FR.q)}" placeholder="Buscar rede: McDonald's, Subway…" aria-label="Buscar rede"></form>
<div class="hscroll m-chips" style="margin-top:10px"><button class="chip" data-act="fr:tipo:" ${FR.tipo===""?'aria-pressed="true"':""}>Todas</button>${tipos.map(t=>`<button class="chip" data-act="fr:tipo:${esc(t)}" ${FR.tipo===t?'aria-pressed="true"':""}>${esc(t)}</button>`).join("")}</div>
<p class="note" style="margin:10px 0">Redes com 4 ou mais unidades, da mais próxima de você para a mais distante.</p>
${L.map(({r,m})=>`<button class="fr-card" data-act="fr:ver:${esc(r.k)}"><span class="fr-logo">${frLogo(r)}</span><span style="min-width:0"><b>${esc(r.n)}</b><span class="note">${num(r.t)} unidades · a mais próxima a ${frKm(m.d)}${m.u[2]?" · "+esc(m.u[2]):""}</span></span></button>`).join("")||'<p class="note">Nenhuma rede encontrada.</p>'}`};
/* V só existe mais adiante na página: instalar a tela depois, nunca no momento em que este bloco roda (senão a página inteira para) */
function instalarFranquias(){V.franquias=frView}
setTimeout(instalarFranquias,0);
document.addEventListener("click",e=>{const t=e.target.closest&&e.target.closest("[data-act^='fr:']");if(!t)return;
  const a=t.getAttribute("data-act").split(":");
  if(a[1]==="ver"){FR.sel=a.slice(2).join(":");render();scrollTop0()}
  else if(a[1]==="voltar"){FR.sel=null;render()}
  else if(a[1]==="tipo"){FR.tipo=a.slice(2).join(":");render()}});
document.addEventListener("submit",e=>{if(e.target&&e.target.id==="frq"){e.preventDefault();FR.q=(document.getElementById("frqi")||{}).value||"";render()}});
function carregarFranquias(){
  fetch("mais/franquias.json").then(r=>r.ok?r.json():null).then(d=>{
    if(!d||!Array.isArray(d.redes)||!d.redes.length)return;
    d.redes=d.redes.filter(r=>r&&typeof r.n==="string"&&Array.isArray(r.u)&&r.u.every(u=>Array.isArray(u)&&typeof u[0]==="number"&&typeof u[1]==="number"));
    FR.dados=d;window.FRANQUIAS_OK=true;if(S.route.n==="franquias"||S.route.n==="home")render()}).catch(()=>{})}
setTimeout(carregarFranquias,1100);
/* ===== fim FRANQUIAS ===== */
'''


def remendar(html):
    if MARCA in html:
        return html, "ja"
    for a in (ANCORA_JS, ANCORA_TAB, ANCORA_PILL, ANCORA_GO):
        if html.count(a) != 1:
            return html, "falta:" + a[:30]
    if "</style>" not in html:
        return html, "falta:style"
    html = html.replace(ANCORA_JS, BLOCO + ANCORA_JS, 1)
    html = html.replace(ANCORA_GO, 'else if(a==="go"){if(b==="franquias"){go("franquias");break}if(c)S.tab.parties=c;go("parties")}', 1)
    html = html.replace(ANCORA_TAB, 'favs:"favs",franquias:"explore"}[n]||"profile")', 1)
    html = html.replace(ANCORA_PILL, '["Pizzarias","fork","explore:cuisine:Pizzaria"],["Franquias","pin","go:franquias"]];', 1)
    i = html.rindex("</style>")
    return html[:i] + CSS + "\n" + html[i:], "ok"


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    novo, st = remendar(open(argv[1], encoding="utf-8").read())
    if st.startswith("falta"):
        print("ERRO: trecho esperado não encontrado na página:", st)
        return 2
    open(argv[2], "w", encoding="utf-8").write(novo)
    print("já remendada" if st == "ja" else "remendada: categoria Franquias e redes")
    return 3 if st == "ja" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
