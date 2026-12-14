#!/usr/bin/env python3
"""Ensina a página do app Turiz a carregar, DEPOIS de abrir, os arquivos extras de lugares (veja build_api_extra.py).

  python frontend/patch_mais_lugares.py <pagina_atual.html> <pagina_nova.html>

Mexe só em dois pontos do código: insere o bloco "MAIS LUGARES" antes de `const REGIONS=` e acrescenta o aviso do Censo 2022
em `srcNoteP`. Se o fetch falhar (arquivo ausente, sem rede), o app continua exatamente como era, com os lugares embutidos.
Idempotente: rodar de novo não duplica. Códigos de saída: 0 = remendado, 3 = já estava remendado, 2 = trecho esperado não achado."""
import re
import sys

MARCA = "/* ===== MAIS LUGARES"
ANCORA = 'const REGIONS=["Centro","Zona Sul","Zona Oeste","Zona Norte","Zona Leste"];'
NOTA_ANTES = 'const srcNoteP=p=>p.src==="receita"?'
NOTA_DEPOIS = ('const srcNoteP=p=>p.src==="censo"?"Dados do local: Censo Demográfico 2022 (IBGE/CNEFE), sem nome fantasia confirmado em outra fonte. '
               'O local pode ter fechado ou mudado desde 2022; confirme antes de ir."+(p.aprox?" A posição é aproximada.":""):p.src==="receita"?')

BLOCO = r'''/* ===== MAIS LUGARES: o resto do estado, em arquivos publicados junto da página =====
   A página embute só parte dos lugares (limite de tamanho). Os demais ficam em mais/manifest.json e mais/*.json (mesmo formato de linha),
   baixados em segundo plano, do tile mais próximo de USER para o mais distante. Se algo falhar, o app segue com o que já tem. */
const MAIS={base:"mais/",arquivos:0,feitos:0,novos:0,erro:null,fim:false};
function lugarMais([id,t,nome,cui,lat,lon,end,bairro,hor,tel,site,src,aprox,tc,tem]){
  const bar=t===1,cod=tc??(bar?1:0);nome=sanT(nome);cui=sanT(cui);end=sanT(end);bairro=sanT(bairro);hor=sanT(hor);tel=sanT(tel);site=urlSeg(site);
  return{id:"api-"+id,name:nome,type:TIPOS_NOME[cod],tematico:!!tem,cuisine:cui||(bar?"Bar":""),price:null,rating:null,n:0,dist:hav(USER[0],USER[1],lat,lon),
  region:bairro,hood:bairro||"São Paulo",addr:end,hours:hor||"Horário não informado",lat,lon,x:0,y:0,scene:bar?"bar":"house",hue:10+hash("api-"+id)%35,
  spec:bar?"bares":"gastro",desc:"",dishes:[],tel,site,src:src===2?"censo":src?"receita":"osm",aprox:!!aprox}}
function anexarMais(rows){
  let n=0;
  for(const r of rows){
    if(!Array.isArray(r)||r.length<13||typeof r[4]!=="number"||typeof r[5]!=="number")continue;
    if(PM["api-"+r[0]])continue;
    const p=lugarMais(r);P.push(p);PM[p.id]=p;n++;
    if(p.cuisine)CUI_N[p.cuisine]=(CUI_N[p.cuisine]||0)+1;
    KPI.all++;if(p.type==="Restaurante")KPI.rest++;else if(p.type==="Bar")KPI.bar++;else if(p.type==="Padaria")KPI.pad++;if(p.tematico)KPI.tem++}
  if(n){P.sort((a,b)=>a.dist-b.dist);
    CUISINES.length=0;Object.entries(CUI_N).filter(x=>x[0]!=="Bar").sort((a,b)=>b[1]-a[1]).slice(0,10).forEach(x=>CUISINES.push(x[0]))}
  MAIS.novos+=n;return n}
function atualizarTelaMais(){
  try{const a=document.activeElement,digitando=a&&(a.tagName==="INPUT"||a.tagName==="TEXTAREA"||a.tagName==="SELECT");
    if(!digitando&&S&&S.route&&(S.route.n==="home"||S.route.n==="explore"))render()}catch(x){}}
async function carregarMais(){
  try{
    const m=await(await fetch(MAIS.base+"manifest.json")).json();
    const lista=(m.arquivos||[]).filter(a=>/^[A-Za-z0-9_.-]+\.json$/.test(a.f||"")).sort((a,b)=>(a.grupo==="censo")-(b.grupo==="censo")||hav(USER[0],USER[1],a.lat,a.lon)-hav(USER[0],USER[1],b.lat,b.lon));
    MAIS.arquivos=lista.length;
    for(const a of lista){
      const rows=await(await fetch(MAIS.base+a.f)).json();
      anexarMais(rows);MAIS.feitos++;
      if(MAIS.feitos%4===0||MAIS.feitos===lista.length)atualizarTelaMais();
      await new Promise(r=>setTimeout(r,0))}
  }catch(e){MAIS.erro=String(e&&e.message||e)}
  MAIS.fim=true;atualizarTelaMais()}
window.TURIZ_MAIS=MAIS;
if(document.readyState==="complete")setTimeout(carregarMais,1200);else addEventListener("load",()=>setTimeout(carregarMais,1200));
'''


def remendar(html):
    """-> (html_novo, estado) com estado "ok" | "ja" | "falta:<trecho>"."""
    if MARCA in html:
        return html, "ja"
    if html.count(ANCORA) != 1:
        return html, "falta:ancora(const REGIONS)"
    if html.count(NOTA_ANTES) != 1:
        return html, "falta:srcNoteP"
    html = html.replace(ANCORA, BLOCO + ANCORA, 1)
    html = html.replace(NOTA_ANTES, NOTA_DEPOIS, 1)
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
    print("já remendada" if estado == "ja" else "remendada: bloco MAIS LUGARES inserido")
    return 3 if estado == "ja" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
