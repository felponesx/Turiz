import os, sys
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
    ini = v.HOME.index("const v2Limpa")
    fim = v.HOME.index("const v2Sec=")
    corpo = v.HOME[ini:fim]
    js = ('const esc=t=>String(t),num=n=>String(n),plImg=p=>p.img,plMedia=p=>"<i></i>",heart=()=>"",favKey=()=>"",mPreco=()=>"",mNota=()=>"",mKm=()=>"";\n'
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
