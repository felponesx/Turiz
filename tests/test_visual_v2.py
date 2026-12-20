import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "frontend"))
import patch_visual_v2 as v


def test_visual_v2_idempotente_e_ancoras():
    pagina = "<style>a{}</style>V.home=()=>{const feat=1};\nV.foryou=()=>{x};<title>T</title>"
    novo, st = v.aplicar(pagina)
    assert st == "ok" and "Buscar em São Paulo" in novo and "const feat=1" not in novo and "visual v2" in novo
    assert v.aplicar(novo)[1] == "ja" and v.aplicar("nada")[1].startswith("falta")


def test_design_v3_so_acrescenta_css():
    import patch_design_v3 as d
    pagina = "<style>a{}</style><script>x</script>"
    novo, st = d.aplicar(pagina)
    assert st == "ok" and novo.endswith("</style><script>x</script>") and "#0E0F10" in novo and d.aplicar(novo)[1] == "ja"


def test_guias_do_inicio_so_com_dados_reais():
    import json, shutil, subprocess
    import pytest
    if not shutil.which("node"):
        pytest.skip("sem node")
    home = v.HOME.replace("%LOC%", v.LOC.replace("%ZONAS%", json.dumps(v._zonas._IDX)))
    corpo = home[home.index("const v2Limpa"):home.index("const v2Sec=")]
    js = ('const esc=t=>String(t),num=n=>String(n),ic=()=>"",USER=[-23.5505,-46.6333],hav=(a,b,c,d)=>Math.hypot(a-c,b-d)*111,render=()=>{},document={addEventListener(){}},navigator={},localStorage={getItem:()=>null},plImg=p=>p.img,plMedia=p=>"<i></i>",heart=()=>"",favKey=()=>"",mPreco=()=>"",mNota=()=>"",mKm=()=>"";\n'
          'const P=[];for(let i=0;i<4;i++)P.push({id:"a"+i,name:"Pizza "+i,type:"Restaurante",cuisine:"Pizzaria",hood:"Pinheiros",img:1});\n'
          'P.push({id:"x",name:"Sem foto",type:"Restaurante",cuisine:"Pizzaria",hood:"Pinheiros"});P.push({id:"y",name:"Estacionamento Zé",type:"Restaurante",cuisine:"Pizzaria",img:1});\n'
          'P.push({id:"s",name:"Só dois",type:"Bar",cuisine:"Cervejaria",img:1},{id:"s2",name:"Só dois b",type:"Bar",cuisine:"Cervejaria",img:1});\n'
          + corpo + '\nconst G=v2Guias();console.log(JSON.stringify([G.tilesHtml.includes("Pizzaria"),!G.tilesHtml.includes("Cervejaria"),G.carHtml.includes("Guia de Pizzaria"),G.carHtml.includes("Guia do bairro: Pinheiros"),!G.carHtml.includes("Estacionamento"),!G.carHtml.includes("Sem foto")]))')
    import tempfile, os
    f = os.path.join(tempfile.mkdtemp(), "t.js")
    open(f, "w", encoding="utf-8").write(js)
    r = subprocess.run(["node", f], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.strip().splitlines()[-1]) == [True] * 6


def test_guia_do_bairro_e_da_zona_pela_localizacao():
    import shutil, subprocess, tempfile, os
    import pytest
    if not shutil.which("node"):
        pytest.skip("sem node")
    home = v.HOME.replace("%LOC%", v.LOC.replace("%ZONAS%", json.dumps(v._zonas._IDX)))
    corpo = home[home.index("const v2Limpa"):home.index("const v2Sec=")]
    js = ('const esc=t=>String(t),num=n=>String(n),ic=()=>"",hav=(a,b,c,d)=>Math.hypot(a-c,b-d)*111,render=()=>{},document={addEventListener(){}},navigator={},localStorage={getItem:()=>null,setItem(){},removeItem(){}};\n'
          'const USER=[-23.5850,-46.6750];const plImg=p=>1,plMedia=()=>"",heart=()=>"",favKey=()=>"",mPreco=()=>"",mNota=()=>"",mKm=()=>"";\n'
          'const mk=(id,h,la,lo)=>({id,name:"L"+id,type:"Restaurante",hood:h,lat:la,lon:lo});\n'
          'const P=[mk(1,"Itaim Bibi",-23.585,-46.675),mk(2,"Itaim Bibi",-23.586,-46.676),mk(3,"Moema",-23.60,-46.66),mk(4,"Brooklin",-23.62,-46.69),mk(5,"Pinheiros",-23.565,-46.683),mk(6,"Tatuapé",-23.54,-46.57)];\n'
          + corpo + '\nconst L=v2Local(),h=v2LocalHtml();console.log(JSON.stringify([L.bairro==="Itaim Bibi",L.zona==="Zona Sul",L.noBairro.map(p=>p.id).join()==="1,2",L.daZona.map(p=>p.id).sort().join()==="3,4",!h.includes("L5"),!h.includes("L6"),h.includes("Guia do bairro: Itaim Bibi"),h.includes("Guia da Zona Sul")]))')
    f = os.path.join(tempfile.mkdtemp(), "t.js")
    open(f, "w", encoding="utf-8").write(js)
    r = subprocess.run(["node", f], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.strip().splitlines()[-1]) == [True] * 8
