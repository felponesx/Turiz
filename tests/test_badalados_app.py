"""Seção "Os mais badalados" no app: patch idempotente e comportamento do JS (Node, com a página simulada)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "frontend"))
import patch_badalados as pb  # noqa: E402

PAGINA = f"x {pb.ANCORA_JS} y `{pb.ANCORA_HOME}resto`"


def test_patch_idempotente_e_ancoras():
    novo, st = pb.remendar(PAGINA)
    assert st == "ok" and "${badaladosHtml()}" in novo and pb.remendar(novo)[1] == "ja"
    assert pb.remendar("nada")[1].startswith("falta")


@pytest.mark.skipif(not shutil.which("node"), reason="sem node")
def test_secao_renderiza_filtra_e_so_liga_lugar_conhecido(tmp_path):
    dados = {"gerado_em": "x", "cidade": [{"n": "Casa Estrela", "b": "Pinheiros", "z": "Zona Oeste", "p": 20, "lat": -23.565, "lon": -46.683, "pv": ["Michelin star (Wikidata)"],
                                           "l": [{"v": "Veja", "u": "javascript:alert(1)", "t": ""}, {"v": "Folha", "u": "https://folha.uol.com.br/a", "t": ""}]},
                                          {"n": "Desconhecido", "b": "", "z": "", "p": 3, "lat": -23.0, "lon": -46.0, "pv": ["Citado por Veja"], "l": []}],
             "zonas": {"Zona Oeste": [{"n": "Casa Estrela", "b": "Pinheiros", "z": "Zona Oeste", "p": 20, "lat": -23.565, "lon": -46.683, "pv": [], "l": []}]},
             "bairros": {"Pinheiros": {"n": "Casa Estrela", "b": "Pinheiros", "z": "Zona Oeste", "p": 20, "lat": -23.565, "lon": -46.683, "pv": [], "l": []}}}
    (tmp_path / "badalados.json").write_text(json.dumps(dados), encoding="utf-8")
    js = r'''
const fs=require("fs");const window={};let cb=null,rend=0;
const P=[{id:"api-1",name:"Casa Estrela",lat:-23.5651,lon:-46.6831},{id:"api-2",name:"Casa Estrela",lat:-23.9,lon:-46.1}];
const hav=(a,b,c,d)=>Math.hypot(a-c,b-d)*111;const sanT=t=>String(t||"");const esc=t=>String(t).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/"/g,"&quot;");
const urlSeg=u=>/^https:\/\//.test(u||"")?u:"";const render=()=>{rend++};
const document={addEventListener:(n,f)=>{cb=f},getElementById:()=>null};
const fetch=u=>Promise.resolve({ok:true,json:()=>Promise.resolve(JSON.parse(fs.readFileSync(process.argv[2],"utf8")))});
const setTimeout=f=>f();
''' + pb.BLOCO + r'''
setTimeout2=0;
(async()=>{await new Promise(r=>global.setImmediate(r));
 let h=badaladosHtml();
 const ok=[h.includes("Casa Estrela"),h.includes('data-go="place:api-1"'),!h.includes("api-2"),!h.includes("javascript:"),h.includes("https://folha.uol.com.br/a"),
  !h.includes("Desconhecido"),true,h.includes('data-bad="Zona Oeste"'),h.includes('data-bad="Bairros"'),rend===1];
 BAD.sel="Bairros";h=badaladosHtml();ok.push(!h.includes("Desconhecido")&&h.includes("Casa Estrela"));
 console.log(JSON.stringify(ok));})();
'''
    f = tmp_path / "t.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run(["node", str(f), str(tmp_path / "badalados.json")], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.strip().splitlines()[-1]) == [True] * 11
