#!/usr/bin/env python3
"""Categorias novas no protótipo: Padarias, Docerias, Cafeterias e Temáticos.

Lê as linhas de lugares com o código do tipo (campo 14) e a marca de temático (campo 15), gerados por build_api_all.py.
Mexe só em: decodificação dos lugares, filtro, contadores, atalhos da Início e da Explorar, ícones e nome do tipo no cartão.
Idempotente (marcador). Falha se algum trecho mudou, para não gravar um protótipo meio aplicado.
Uso: python3 patch_categorias.py turiz.html   (rode build_api_all.py antes, para as linhas novas)"""
import sys

MARCA = "/* ===== CATEGORIAS: padaria, doceria, cafeteria, temático ===== */"

TROCAS = [
    # decodificação: código do tipo e marca de temático (linhas antigas, com 13 campos, continuam válidas)
    ('const P=JSON.parse(document.getElementById("api-lugares").textContent).map(([id,t,nome,cui,lat,lon,end,bairro,hor,tel,site,src,aprox])=>{const bar=t===1;',
     '/* CATEGORIAS */ const TIPOS_NOME=["Restaurante","Bar","Padaria","Doceria","Cafeteria"];\n'
     'const P=JSON.parse(document.getElementById("api-lugares").textContent).map(([id,t,nome,cui,lat,lon,end,bairro,hor,tel,site,src,aprox,tc,tem])=>{const bar=t===1,cod=tc??(bar?1:0);'),
    ('type:bar?"Bar":"Restaurante",', 'type:TIPOS_NOME[cod],tematico:!!tem,'),
    # filtro de tipo (grupo "Tipo" da folha de filtros) e de temático
    ('const TYPES=["Restaurante","Bar"];', 'const TYPES=["Restaurante","Bar","Padaria","Doceria","Cafeteria"];'),
    ('&&(!f.cuisines.size||f.cuisines.has(p.cuisine)))}', '&&(!f.cuisines.size||f.cuisines.has(p.cuisine))&&(!f.tematico||p.tematico))}'),
    ('(S.filt.minRating>0);', '(S.filt.minRating>0)+(S.filt.tematico?1:0);'),
    # contadores: padarias e temáticos aparecem no resumo da Início
    ('KPI={all:P.length,rest:P.filter(p=>p.type==="Restaurante").length,bar:P.filter(p=>p.type==="Bar").length}',
     'KPI={all:P.length,rest:P.filter(p=>p.type==="Restaurante").length,bar:P.filter(p=>p.type==="Bar").length,pad:P.filter(p=>p.type==="Padaria").length,tem:P.filter(p=>p.tematico).length}'),
    ('${num(KPI.all)} lugares · ${num(KPI.rest)} restaurantes · ${num(KPI.bar)} bares',
     '${num(KPI.all)} lugares · ${num(KPI.rest)} restaurantes · ${num(KPI.bar)} bares · ${num(KPI.pad)}&nbsp;padarias'),
    # Início: atalhos das categorias novas (grade de 5 colunas quebra em 2 linhas)
    ('const cats=[["Restaurantes","fork","explore:Restaurante"],["Bares","glass","explore:Bar"],["Festas","star","go:parties"],["Eventos","ticket","go:parties:fds"],["Pizzarias","fork","explore:cuisine:Pizzaria"]];',
     'const cats=[["Restaurantes","fork","explore:Restaurante"],["Bares","glass","explore:Bar"],["Padarias","bread","explore:Padaria"],["Docerias","cake","explore:Doceria"],["Cafeterias","coffee","explore:Cafeteria"],["Temáticos","tag","explore:tematico"],["Festas","star","go:parties"],["Eventos","ticket","go:parties:fds"],["Pizzarias","fork","explore:cuisine:Pizzaria"]];'),
    ('case"cat":{if(a==="explore"){if(b==="cuisine")S.filt.cuisines=new Set([c]);else S.filt.types=new Set([b]);go("explore")}',
     'case"cat":{if(a==="explore"){if(b==="cuisine")S.filt.cuisines=new Set([c]);else if(b==="tematico"){S.filt.types=new Set();S.filt.tematico=true}else S.filt.types=new Set([b]);go("explore")}'),
    # Explorar: chips de tipo e de temático
    ('const chips=[["Restaurante","Restaurantes","qtype"],["Bar","Bares","qtype"],...CUISINES.slice(0,6).map(c=>[c,c,"qcui"])];',
     'const chips=[["Restaurante","Restaurantes","qtype"],["Bar","Bares","qtype"],["Padaria","Padarias","qtype"],["Doceria","Docerias","qtype"],["Cafeteria","Cafeterias","qtype"],["tematico","Temáticos","qtem"],...CUISINES.slice(0,6).map(c=>[c,c,"qcui"])];'),
    ('aria-pressed="${a==="qtype"?f.types.has(k):f.cuisines.has(k)}"', 'aria-pressed="${a==="qtype"?f.types.has(k):a==="qtem"?!!f.tematico:f.cuisines.has(k)}"'),
    ('aria-pressed="${!f.types.size&&!f.cuisines.size}"', 'aria-pressed="${!f.types.size&&!f.cuisines.size&&!f.tematico}"'),
    ('case"qall":{S.filt.types=new Set();S.filt.cuisines=new Set();render();break}',
     'case"qtem":{S.filt.tematico=!S.filt.tematico;render();break}\n    case"qall":{S.filt.types=new Set();S.filt.cuisines=new Set();S.filt.tematico=false;render();break}'),
    # cartão: tipo e, se for o caso, "Temático"
    ('<span class="m-tag">${esc(p.type||"Lugar")}</span>', '<span class="m-tag">${esc(p.type||"Lugar")}${p.tematico?" · Temático":""}</span>'),
    # ícones por tipo
    ('const typeIcon=t=>({Restaurante:"fork",Bar:"glass",Rooftop:"flag","Casa de show":"mic",Balada:"music"}[t]||"pin");',
     'const typeIcon=t=>({Restaurante:"fork",Bar:"glass",Rooftop:"flag","Casa de show":"mic",Balada:"music",Padaria:"bread",Doceria:"cake",Cafeteria:"coffee"}[t]||"pin");'),
]

SIMBOLOS = (
    '<symbol id="i-bread" viewBox="0 0 24 24"><path d="M5 9.5C5 7 8 5 12 5s7 2 7 4.5V19H5z"/><path d="M9 9v10M15 9v10"/></symbol>\n'
    '<symbol id="i-cake" viewBox="0 0 24 24"><path d="M4 20h16"/><path d="M5 20v-7h14v7"/><path d="M5 16c2 1 4-1 7 0s5 1 7 0"/><path d="M12 13V8"/><path d="M12 5.5v.01"/></symbol>\n'
    '<symbol id="i-coffee" viewBox="0 0 24 24"><path d="M5 9h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5z"/><path d="M16 10.5h1.5a2 2 0 0 1 0 4H16"/><path d="M8 3.5v2M11 3.5v2M14 3.5v2"/></symbol>\n'
    '<symbol id="i-tag" viewBox="0 0 24 24"><path d="M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9z"/><circle cx="8" cy="8" r="1.5"/></symbol>\n'
)


def aplicar(h: str) -> str:
    if MARCA in h or "TIPOS_NOME" in h:
        raise SystemExit("categorias já aplicadas")
    for antigo, novo in TROCAS:
        n = h.count(antigo)
        assert n == 1, f"trecho encontrado {n} vezes: {antigo[:80]}"
        h = h.replace(antigo, novo)
    assert h.count('<symbol id="i-home"') == 1, "sprite de ícones não encontrado"
    h = h.replace('<symbol id="i-home"', SIMBOLOS + '<symbol id="i-home"', 1)
    return h


if __name__ == "__main__":
    entrada = sys.argv[1]
    h = open(entrada, encoding="utf-8").read()
    open(entrada, "w", encoding="utf-8").write(aplicar(h))
    print("ok:", entrada)
