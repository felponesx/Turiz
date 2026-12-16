import gzip
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "frontend"))
import build_api_extra as X          # noqa: E402
import patch_mais_lugares as PM      # noqa: E402


def reg(fonte, fid, nome, lat, lon, **kw):
    return {"fonte": fonte, "fonte_id": fid, "tipo": kw.pop("tipo", "restaurante"), "nome": nome, "culinaria": kw.pop("culinaria", ""),
            "lat": lat, "lon": lon, "endereco": kw.pop("endereco", "Rua A 1"), "bairro": kw.pop("bairro", "Centro"), "extra": kw.pop("extra", {}), **kw}


def _gz(caminho, obj):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(caminho, "wt", encoding="utf-8") as f:
        json.dump(obj, f)


def _dados(tmp_path):
    d = tmp_path / "data"
    (d / "estado").mkdir(parents=True)
    (d / "lugares.json").write_text(json.dumps([reg("osm", "n1", "Bar do Zé", -23.55, -46.63, tipo="bar"),
                                                 reg("ibge", "x1", "Padaria Antiga", -23.56, -46.64, extra={"ibge": 1})]), encoding="utf-8")
    _gz(d / "lugares_receita.json.gz", [reg("receita", "capital1", "Cantina Roma", -23.57, -46.65)])
    _gz(d / "lugares_ibge.json.gz", [reg("ibge", "x1", "Padaria Antiga", -23.56, -46.64), reg("ibge", "x2", "Bar", -23.58, -46.66, extra={"nome_generico": True})])
    _gz(d / "estado" / "lugares_receita.json.gz", [
        reg("receita", "capital1", "Cantina Roma", -23.57, -46.65),                                                       # já embutida na página
        reg("receita", "e1", "Pizzaria Campinas", -22.90, -47.06, culinaria="Pizzaria"),
        reg("receita", "e2", "Fechado", -22.91, -47.07, extra={"ativo": False}),
        reg("receita", "e3", "Bar (sem nome comercial registrado)", -22.92, -47.08, extra={"sem_nome_comercial": True}),
        reg("receita", "e4", "contato@dono.com", -22.93, -47.09),
        reg("receita", "e5", "Boteco Santos", -23.96, -46.33, tipo="bar", extra={"coordenada_aproximada": True}),
        reg("receita", "e1", "Pizzaria Campinas", -22.90, -47.06),                                                         # repetido
    ])
    _gz(d / "estado" / "lugares_ibge.json.gz", [reg("ibge", "x3", "Lanchonete do Chico", -22.95, -47.00)])
    return d


def test_extras_seguem_as_regras_do_app_e_nao_repetem(tmp_path, monkeypatch):
    monkeypatch.setenv("TURIZ_SO_COM_FOTO", "0")     # aqui o assunto são as outras regras; a de foto tem teste próprio
    receita, censo = X.coletar(str(_dados(tmp_path)), censo=True)
    assert sorted(l[0] for l in receita) == ["re1", "re5"]
    assert sorted(l[0] for l in censo) == ["cx1", "cx3"]          # Censo da capital (x1) entra: a página nunca embute o Censo; x2 é genérico
    por = {l[0]: l for l in receita + censo}
    assert por["re5"][1] == 1 and por["re5"][11] == 1 and por["re5"][12] == 1 and por["re1"][3] == "Pizzaria"
    assert por["cx1"][11] == 2 and len(por["re1"]) == 13
    sem, _ = X.coletar(str(_dados(tmp_path / "b")), censo=False)
    assert [l[0] for l in sem].count("cx1") == 0
    assert X.coletar(str(_dados(tmp_path / "c")), censo=False)[1] == []


def test_gravar_divide_por_tile_e_tamanho_e_so_tem_json_seguro(tmp_path):
    ls = [["r%d" % i, 0, "Lugar %d" % i, "", -23.5 - (i % 3) * 0.001, -46.6, "Rua", "Centro", "", "", "", 1, 0] for i in range(40)]
    ls += [["r99", 0, "Longe", "", -22.1, -47.9, "Rua", "", "", "", "", 1, 0]]
    m = X.gravar({"receita": ls}, str(tmp_path / "mais"), max_bytes=1200)
    assert m["total"] == 41 and len(m["arquivos"]) > 2
    nomes = {a["f"] for a in m["arquivos"]}
    assert all(re.fullmatch(r"[A-Za-z0-9_.-]+\.json", n) for n in nomes)
    assert all((tmp_path / "mais" / n).stat().st_size <= 1300 for n in nomes)
    lidas = [r for n in nomes for r in json.loads((tmp_path / "mais" / n).read_text(encoding="utf-8"))]
    assert len(lidas) == 41 and (tmp_path / "mais" / "manifest.json").exists()


def test_extras_sem_cnpj_cpf_ou_email(tmp_path):
    receita, censo = X.coletar(str(_dados(tmp_path)), censo=True)
    texto = json.dumps(receita + censo, ensure_ascii=False)
    assert not re.search(r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\d{3}\.\d{3}\.\d{3}-\d{2}|[\w.+-]+@[\w-]+\.\w+", texto)


def test_remendo_idempotente_e_exige_as_ancoras():
    base = f'<script>{PM.ANCORA}\nconst srcNoteP=p=>p.src==="receita"?"x":"";\n</script>'
    novo, estado = PM.remendar(base)
    assert estado == "ok" and PM.MARCA in novo and "Censo Demográfico 2022" in novo and novo.count(PM.ANCORA) == 1
    assert PM.remendar(novo) == (novo, "ja")
    assert PM.remendar("<script></script>")[1].startswith("falta")


@pytest.mark.skipif(shutil.which("node") is None, reason="node não instalado")
def test_comportamento_do_bloco_no_node(tmp_path, monkeypatch):
    monkeypatch.setenv("TURIZ_SO_COM_FOTO", "0")     # aqui o assunto são as outras regras; a de foto tem teste próprio
    receita, censo = X.coletar(str(_dados(tmp_path)), censo=True)
    mais = tmp_path / "mais"
    X.gravar({"receita": receita, "censo": censo}, str(mais), max_bytes=100000)
    (mais / "r_ruim.json").write_text(json.dumps([["rbad", 0, "Sem coord", "", None, None, "", "", "", "", "", 1, 0], "lixo"]), encoding="utf-8")
    man = json.loads((mais / "manifest.json").read_text(encoding="utf-8"))
    man["arquivos"].append({"f": "r_ruim.json", "n": 2, "grupo": "receita", "lat": -23.5, "lon": -46.6})
    man["arquivos"].append({"f": "../segredo.json", "n": 1, "grupo": "receita", "lat": 0, "lon": 0})        # nome inválido: deve ser ignorado
    (mais / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    js = tmp_path / "teste.js"
    js.write_text(r'''
const fs=require("fs"),pasta=%s;
let renders=0;
const USER=[-23.5505,-46.6333],TIPOS_NOME=["Restaurante","Bar","Padaria","Doceria","Cafeteria"];
const hav=(a,b,c,d)=>{const R=6371,r=Math.PI/180,x=(c-a)*r,y=(d-b)*r,h=Math.sin(x/2)**2+Math.cos(a*r)*Math.cos(c*r)*Math.sin(y/2)**2;return 2*R*Math.asin(Math.sqrt(h))};
const hash=s=>[...s].reduce((h,c)=>(h*31+c.charCodeAt(0))>>>0,7),sanT=s=>s,urlSeg=u=>u||"";
const P=[{id:"api-1",name:"Embutido",type:"Bar",cuisine:"Bar",dist:1,tematico:false}],PM={"api-1":P[0]},CUISINES=[],CUI_N={Bar:1},KPI={all:1,rest:0,bar:1,pad:0,tem:0};
const window={},S={route:{n:"home"}},render=()=>{renders++},document={readyState:"loading",activeElement:null},addEventListener=()=>{};
global.fetch=async u=>({json:async()=>{const f=String(u).replace(/^mais\//,"");return JSON.parse(fs.readFileSync(pasta+"/"+f,"utf8"))}});
%s
(async()=>{
  await carregarMais();
  const ids=P.map(p=>p.id).sort();
  const dist=P.map(p=>p.dist);
  console.log(JSON.stringify({n:P.length,kpi:KPI,fim:MAIS.fim,erro:MAIS.erro,feitos:MAIS.feitos,ids,ordenado:dist.every((d,i)=>i===0||dist[i-1]<=d),
    cuis:CUISINES,censo:PM["api-cx1"]&&PM["api-cx1"].src,bar:PM["api-re5"]&&PM["api-re5"].type,aprox:PM["api-re5"]&&PM["api-re5"].aprox,renders}));
})();
''' % (json.dumps(str(mais)), PM.BLOCO.replace("addEventListener(\"load\"", "void(\"load\"") ), encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout.strip().splitlines()[-1])
    assert o["n"] == 5 and o["fim"] is True and o["ids"] == ["api-1", "api-cx1", "api-cx3", "api-re1", "api-re5"] and o["ordenado"]
    assert o["kpi"] == {"all": 5, "rest": 3, "bar": 2, "pad": 0, "tem": 0}      # embutido (bar) + re1/cx1/cx3 restaurantes + re5 bar
    assert o["censo"] == "censo" and o["bar"] == "Bar" and o["aprox"] is True and o["cuis"] == ["Pizzaria"] and o["renders"] >= 1


def test_atualizar_app_aceita_flag_mais():
    import re
    src = open("scripts/atualizar_app_turiz.py", encoding="utf-8").read()
    assert '"--mais"' in src and "patch_mais_lugares.py" in src and "build_api_extra.py" in src
