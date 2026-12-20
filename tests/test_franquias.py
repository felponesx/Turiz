"""Franquias e redes: agrupamento (omnidata/franquias.py) e a tela no app (patch_franquias.py) com Node."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from omnidata import franquias as F

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "frontend"))
import patch_franquias as pf  # noqa: E402


def lugar(nome, i, extra=None, tipo="restaurante"):
    return {"nome": nome, "lat": -23.5 - i * 0.001, "lon": -46.6, "tipo": tipo, "endereco": f"Rua {i}", "extra": extra or {}}


def test_agrupa_redes_e_ignora_genericos_razao_social_e_poucas_unidades():
    ls = [lugar("McDonalds", i) for i in range(5)] + [lugar("Bar do Zé", i) for i in range(9)] + [lugar("Padaria Central", i) for i in range(6)]
    ls += [lugar("Dia Brasil Sociedade Limitada", i) for i in range(6)] + [lugar("Sabor Real", i) for i in range(3)]
    ls += [lugar("Estacionamento Padaria", i) for i in range(6)] + [lugar("X", i, {"sem_nome_comercial": True}) for i in range(6)]
    r = F.gerar(ls)
    assert [x["n"] for x in r] == ["McDonald's"] and r[0]["t"] == 5


def test_marca_do_osm_agrupa_nomes_diferentes_e_unidade_repetida_conta_uma_vez():
    ls = [lugar(f"Burger King {i}", i, {"brand": "Burger King"}) for i in range(4)] + [lugar("Burger King", 0)]
    r = F.gerar(ls)
    assert r[0]["n"] == "Burger King" and r[0]["t"] == 4


def test_gravar_junta_logo_aprovada(tmp_path):
    (tmp_path / "a.webp").write_bytes(b"RIFFxxxxWEBP")
    ls = [lugar("Subway", i) for i in range(4)]
    saida = tmp_path / "mais" / "franquias.json"
    assert F.gravar_para_app(ls, str(saida), {"marcas": {"subway": {"status": "aprovada", "arquivo": "a.webp"}}}, str(tmp_path)) == 1
    d = json.load(open(saida))
    assert d["redes"][0]["d"].startswith("data:image/webp;base64,")
    assert F.gravar_para_app(ls, str(saida), {"marcas": {"subway": {"status": "pendente", "arquivo": "a.webp"}}}, str(tmp_path)) == 1
    assert "d" not in json.load(open(saida))["redes"][0]


def test_patch_idempotente():
    pag = f"<style></style>{pf.ANCORA_JS} {pf.ANCORA_TAB} {pf.ANCORA_PILL} {pf.ANCORA_GO}"
    novo, st = pf.remendar(pag)
    assert st == "ok" and "franquias" in novo and pf.remendar(novo)[1] == "ja" and pf.remendar("x")[1].startswith("falta")


@pytest.mark.skipif(not shutil.which("node"), reason="sem node")
def test_tela_ordena_por_distancia_filtra_e_ignora_dado_invalido(tmp_path):
    dados = {"redes": [{"n": "Longe", "k": "longe", "t": 4, "tipo": "bar", "u": [[-23.9, -46.1, "Rua Longe"]]},
                       {"n": "Perto <b>", "k": "perto", "t": 5, "tipo": "restaurante", "u": [[-23.5506, -46.6334, "Rua Perto"]]},
                       {"n": "Ruim", "k": "ruim", "t": 4, "tipo": "bar", "u": [["x", 1]]}]}
    (tmp_path / "f.json").write_text(json.dumps(dados), encoding="utf-8")
    js = r'''
const fs=require("fs");let V;const S={route:{n:"franquias"}};let rend=0;const USER=[-23.5505,-46.6333];
const hav=(a,b,c,d)=>Math.hypot(a-c,b-d)*111;const esc=t=>String(t).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
const num=n=>String(n);const ic=()=>"";const render=()=>{rend++};const scrollTop0=()=>{};const window={};
const document={addEventListener:()=>{},getElementById:()=>null};
const fetch=u=>Promise.resolve({ok:true,json:()=>Promise.resolve(JSON.parse(fs.readFileSync(process.argv[2],"utf8")))});
const __t=[];const setTimeout=f=>{__t.push(f)};
''' + pf.BLOCO + r'''
V={};__t.forEach(f=>f());
(async()=>{await new Promise(r=>global.setImmediate(r));
 const h=V.franquias();FR.tipo="bar";const h2=V.franquias();FR.tipo="";FR.sel="perto";const h3=V.franquias();
 console.log(JSON.stringify({ordem:h.indexOf("Perto &lt;b&gt;")<h.indexOf("Longe")&&h.indexOf("Perto")>=0,ruim:h.includes("Ruim"),so_bar:!h2.includes("Perto")&&h2.includes("Longe"),det:h3.includes("Rua Perto")&&h3.includes("5 unidades")}))})();
'''
    (tmp_path / "t.js").write_text(js, encoding="utf-8")
    out = subprocess.run(["node", str(tmp_path / "t.js"), str(tmp_path / "f.json")], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == {"ordem": True, "ruim": False, "so_bar": True, "det": True}


def test_bloco_nao_toca_em_V_nem_S_no_topo_da_pagina():
    """Regressão: `V.franquias=...` no topo rodava ANTES de `const V={}` e a página inteira ficava em branco (TDZ)."""
    import re
    topo = re.sub(r"function \w+\([^)]*\)\{.*?\n\}\n", "", pf.BLOCO, flags=re.S)
    linhas = [l for l in pf.BLOCO.splitlines() if re.match(r"^(V\.|S\.|P\.)", l)]
    assert linhas == [], linhas
    assert "function instalarFranquias(){V.franquias=frView}" in pf.BLOCO
