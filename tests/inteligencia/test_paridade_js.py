"""A busca do app (JavaScript, frontend/v2/turiz_v2.js) e a da API (inteligencia/busca.py) dão o mesmo resultado: mesmas frases do vocabulário,
mesma interpretação, mesmos lugares na mesma ordem, mesmos motivos e mesma pontuação. Precisa do Node; sem ele, o teste é pulado."""
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.v2_api import documento_de_linha
from inteligencia import busca, exportar
from inteligencia.vocab import Vocabulario, norm
from tests.inteligencia.ajuda import montar

NODE = shutil.which("node")
RUNNER = Path(__file__).with_name("paridade_runner.js")
AGORA = datetime(2026, 12, 23, 21, 30, tzinfo=timezone.utc)     # 18h30 em São Paulo, quarta-feira
PERTO = (-23.5614, -46.6559)


def doc(i, nome, tipos=None, esp=None, pratos=None, exp=None, distrito="7", zona="Centro", lat=-23.56, lon=-46.65, conf=66, rede=False, foto=False,
        horario="", inicio="", bairro="", end=""):
    n = norm(nome)
    return {"id": i, "nome": n, "tokens": n.split(), "end": norm(end), "bairro": norm(bairro), "tipos": tipos or {"restaurante": "observado"}, "esp": esp or {},
            "pratos": pratos or {}, "exp": exp or {}, "distrito": distrito, "zona": zona, "lat": lat, "lon": lon, "foto": foto, "rede": rede, "conf": conf,
            "inicio": inicio, "horario": horario, "riqueza": len(esp or {}) + len(pratos or {}) + 2 * len(exp or {}) + (3 if foto else 0)}


EXTRAS = [
    doc(101, "Lamen Kazu", esp={"japonesa": "observado"}, pratos={"ramen": "observado"}, foto=True, conf=80),
    doc(102, "Sushi da Esquina", esp={"japonesa": "declarado"}, conf=58),
    doc(103, "Jazz nos Fundos", tipos={"bar": "observado"}, exp={"musica_ao_vivo": "observado"}, distrito="62", zona="Oeste", lat=-23.567, lon=-46.69),
    doc(104, "Bar do Zero", tipos={"bar": "observado"}), doc(105, "Bar do Zé Gordo", tipos={"bar": "observado"}),
    doc(106, "Pizzaria Bella Mooca", tipos={"pizzaria": "inferido", "restaurante": "observado"}, pratos={"pizza": "inferido"}, distrito="53", zona="Leste", lat=-23.55, lon=-46.6),
    doc(107, "Café Novo", tipos={"cafeteria": "observado"}, inicio="2026", horario="Mo-Su 08:00-20:00", lat=-23.5616, lon=-46.6561),
    doc(108, "Starbucks", tipos={"cafeteria": "observado"}, rede=True, horario="24/7", lat=-23.5620, lon=-46.6565),
    doc(109, "Horta Viva", esp={"vegetariana": "observado"}, exp={"vegetariano": "observado", "ao_ar_livre": "observado"}, bairro="Vila Madalena", distrito="62", zona="Oeste"),
    doc(110, "Casa Temática do Rock", tipos={"bar": "observado"}, exp={"tematico": "inferido", "musica_ao_vivo": "inferido"}, end="Rua Augusta 100"),
    doc(111, "Feijoada da Tia", esp={"brasileira": "declarado"}, pratos={"feijoada": "inferido"}, horario="Sa 12:00-16:00"),
    doc(112, "Coreia Grill", esp={"coreana": "observado"}, conf=40),
]
CONSULTAS = ["lugares que servem ramen", "rammen", "restaurantes coreanos", "bares com música ao vivo na zona oeste", "pizzaria na mooca", "pizaria mooca",
             "cardápio vegetariano", "cafeteria perto de mim", "cafeteria aberta agora", "novidades", "lugares pouco conhecidos", "lugares temáticos",
             "bar do ze", "bar do zé", "rua augusta", "sushi pinheiros", "feijoada", "lugares interessantes na zona oeste", "com foto", "vila madalena",
             "comida japonesa no centro", "xyzzy", ""]


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("par")
    saida = tmp / "build"
    exportar.construir(montar(tmp), saida, agora=AGORA)
    voc = json.loads((saida / "vocab.json").read_text(encoding="utf-8"))
    zona_de = {d["codigo"]: d["zona"] for d in voc["distritos"]}
    docs = []
    for f in sorted((saida / "indice").glob("z-*.json")):
        docs += [documento_de_linha(r, voc["facetas"], voc["estados"], zona_de) for r in json.loads(f.read_text(encoding="utf-8"))]
    return voc, docs + EXTRAS


def _python(voc, docs):
    v = Vocabulario(distritos=voc["distritos"])
    bairros = {d["bairro"] for d in docs if d["bairro"]}
    res = []
    for q in CONSULTAS:
        perto = PERTO if "perto" in q or q == "cafeteria aberta agora" else None
        r = busca.buscar(q, docs, v, perto=perto, limite=50, agora=AGORA, bairros=bairros)
        res.append({"q": q, "consulta": r["consulta"], "correcoes": r["correcoes"], "total": r["total"], "itens": r["itens"]})
    return v, bairros, res


@pytest.mark.skipif(not NODE, reason="node não instalado")
def test_busca_do_app_igual_a_da_api(base):
    voc, docs = base
    v, bairros, py = _python(voc, docs)
    ent = {"vocab": voc, "docs": docs, "bairros": sorted(bairros),
           "consultas": [{"q": q, "perto": list(PERTO) if ("perto" in q or q == "cafeteria aberta agora") else None, "agora": AGORA.isoformat()} for q in CONSULTAS]}
    p = subprocess.run([NODE, str(RUNNER)], input=json.dumps(ent), capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    js = json.loads(p.stdout)
    assert js["frases"] == sorted(v.frases), "o vocabulário do app difere do da API"
    for a, b in zip(py, js["resultados"]):
        assert a["consulta"] == b["consulta"], a["q"]
        assert a["correcoes"] == b["correcoes"], a["q"]
        assert a["total"] == b["total"], a["q"]
        assert [i["id"] for i in a["itens"]] == [i["id"] for i in b["itens"]], a["q"]
        assert [i["motivos"] for i in a["itens"]] == [i["motivos"] for i in b["itens"]], a["q"]
        assert [i["pontos"] for i in a["itens"]] == pytest.approx([i["pontos"] for i in b["itens"]], abs=0.11), a["q"]
    # a consulta de teste cobre de verdade os casos (não passa por estar tudo vazio)
    achou = {r["q"]: r["total"] for r in py}
    assert achou["lugares que servem ramen"] >= 1 and achou["bar do ze"] >= 1 and achou["cafeteria aberta agora"] >= 1 and achou["xyzzy"] == 0
