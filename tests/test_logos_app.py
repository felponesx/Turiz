"""Selo de logo no app: build do mais/logos.json, patch idempotente e comportamento do JS (Node com a página simulada)."""
import base64
import json
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "frontend"))
import build_logos as bl  # noqa: E402
import patch_logos as pl  # noqa: E402

WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 "


def test_build_so_aprovadas_com_lugar_e_arquivo(tmp_path):
    (tmp_path / "a.webp").write_bytes(WEBP)
    logos = {"logos": {"osm:1": {"arquivo": "a.webp", "status": "aprovada", "nome": "Terraço Itália", "metodo": "wikidata"},
                       "osm:2": {"arquivo": "a.webp", "status": "pendente", "nome": "Pendente"},
                       "osm:3": {"arquivo": "sumiu.webp", "status": "aprovada", "nome": "Sem arquivo"},
                       "osm:9": {"arquivo": "a.webp", "status": "aprovada", "nome": "Sem lugar"}}}
    lugares = [{"fonte": "osm", "fonte_id": str(i), "nome": f"L{i}", "lat": -23.5, "lon": -46.6} for i in (1, 2, 3)]
    r = bl.montar(logos, str(tmp_path), lugares)
    assert [x["n"] for x in r] == ["Terraço Itália"] and r[0]["d"].startswith("data:image/webp;base64,")
    assert base64.b64decode(r[0]["d"].split(",", 1)[1]) == WEBP


def test_patch_idempotente():
    pag = f"<style>a{{}}</style>x {pl.ANCORA_JS} y"
    novo, st = pl.remendar(pag)
    assert st == "ok" and ".lg-badge" in novo and pl.remendar(novo)[1] == "ja" and pl.remendar("nada")[1].startswith("falta")


@pytest.mark.skipif(not shutil.which("node"), reason="sem node")
def test_selo_so_para_lugar_certo_e_data_uri_valida(tmp_path):
    ok = "data:image/webp;base64," + base64.b64encode(WEBP).decode()
    dados = {"logos": [{"n": "Terraço Itália", "lat": -23.5446, "lon": -46.6426, "d": ok},
                       {"n": "Casa Xis", "lat": -23.5, "lon": -46.6, "d": "javascript:alert(1)"}]}
    (tmp_path / "logos.json").write_text(json.dumps(dados), encoding="utf-8")
    js = r'''
const fs=require("fs");let rend=0;
const P=[{id:"api-1",name:"Terraço Itália",lat:-23.5447,lon:-46.6427},{id:"api-2",name:"Terraço Itália",lat:-23.9,lon:-46.1},{id:"api-3",name:"Casa Xis",lat:-23.5,lon:-46.6}];
const hav=(a,b,c,d)=>Math.hypot(a-c,b-d)*111;const esc=t=>String(t).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/"/g,"&quot;");
const render=()=>{rend++};const fetch=u=>Promise.resolve({ok:true,json:()=>Promise.resolve(JSON.parse(fs.readFileSync(process.argv[2],"utf8")))});
const setTimeout=f=>f();
''' + pl.BLOCO + r'''
(async()=>{await new Promise(r=>global.setImmediate(r));
 const o={a:logoBadge(P[0]).includes('<img src="data:image/webp'),b:logoBadge(P[1]),c:logoBadge(P[2]),rend};
 console.log(JSON.stringify(o))})();
'''
    (tmp_path / "t.js").write_text(js, encoding="utf-8")
    out = subprocess.run(["node", str(tmp_path / "t.js"), str(tmp_path / "logos.json")], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == {"a": True, "b": "", "c": "", "rend": 1}
