#!/usr/bin/env python3
"""Mostra a logo de cada estabelecimento nos cartões do visual v2 (selo no canto da foto) quando o robô de logos achou e aprovou uma.

  python frontend/patch_logos.py <pagina_atual.html> <pagina_nova.html>

Dados em mais/logos.json (frontend/build_logos.py), baixado DEPOIS de abrir a página; sem o arquivo nada muda. Só mostra logo de lugar
que já está no app (mesmo nome normalizado a até 300 m). Idempotente. Saída: 0 remendada, 3 já estava, 2 trecho esperado não achado."""
import sys

MARCA = "/* ===== LOGOS"
ANCORA_JS = 'const REGIONS=["Centro","Zona Sul","Zona Oeste","Zona Norte","Zona Leste"];'
CSS = ".lg-badge{position:absolute;left:10px;bottom:10px;width:44px;height:44px;border-radius:12px;background:#fff;padding:4px;box-shadow:0 2px 8px rgba(0,0,0,.28);display:flex;align-items:center;justify-content:center;overflow:hidden}.lg-badge img{max-width:100%;max-height:100%;object-fit:contain;display:block}"

BLOCO = r'''/* ===== LOGOS: selo com a logo do estabelecimento (robô de logos; só aprovadas, de mais/logos.json) ===== */
const LOGO={dados:null,idx:null,n:-1};
const normL=t=>String(t||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]/g,"");
function logoDe(p){const d=LOGO.dados;if(!d)return null;
  if(LOGO.n!==P.length){LOGO.idx=new Map();for(const it of d){const k=normL(it.n);(LOGO.idx.get(k)||LOGO.idx.set(k,[]).get(k)).push(it)}LOGO.n=P.length}
  const c=LOGO.idx.get(normL(p.name));if(!c)return null;
  return c.find(it=>typeof it.lat==="number"&&typeof it.lon==="number"&&typeof p.lat==="number"&&hav(it.lat,it.lon,p.lat,p.lon)<0.3)||null}
function logoBadge(p){const l=logoDe(p);return l&&/^data:image\/webp;base64,[A-Za-z0-9+\/=]+$/.test(l.d)?`<span class="lg-badge" title="Logo de ${esc(p.name)}"><img src="${l.d}" alt="Logo de ${esc(p.name)}" loading="lazy"></span>`:""}
function carregarLogos(){
  fetch("mais/logos.json").then(r=>r.ok?r.json():null).then(d=>{
    if(!d||!Array.isArray(d.logos)||!d.logos.length)return;
    LOGO.dados=d.logos;LOGO.n=-1;if(typeof atualizarTelaMais==="function")atualizarTelaMais();else render()}).catch(()=>{})}
setTimeout(carregarLogos,900);
/* ===== fim LOGOS ===== */
'''


def remendar(html):
    if MARCA in html:
        return html, "ja"
    if html.count(ANCORA_JS) != 1 or html.count("</style>") < 1:
        return html, "falta:ancora"
    html = html.replace(ANCORA_JS, BLOCO + ANCORA_JS, 1)
    i = html.rindex("</style>")
    return html[:i] + CSS + "\n" + html[i:], "ok"


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    novo, estado = remendar(open(argv[1], encoding="utf-8").read())
    if estado.startswith("falta"):
        print("ERRO: trecho esperado não encontrado na página:", estado)
        return 2
    open(argv[2], "w", encoding="utf-8").write(novo)
    print("já remendada" if estado == "ja" else "remendada: selo de logo")
    return 3 if estado == "ja" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
