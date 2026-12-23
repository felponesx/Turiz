"""Exportação V2 numa base fictícia (exclusões contadas, arquivos, eventos, fotos verificadas) e a API /v2 lendo os mesmos arquivos."""
import json
import re
from datetime import datetime, timezone

import pytest

from inteligencia import exportar, territorial
from tests.inteligencia.ajuda import montar

AGORA = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def v2(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("v2")
    dados = montar(tmp)
    saida = tmp / "build"
    r = exportar.construir(dados, saida, agora=AGORA)
    return r, saida


def test_exclusoes_contadas_e_base(v2):
    r, _ = v2
    assert r["publicados"] == 8
    assert r["excluidos"] == {"IBGE Censo 2022 (anotação do recenseador, sem nome comercial confiável)": 1, "sem nome comercial": 1, "duplicado de outro registro": 1}
    assert r["com_preco"] == 1                                  # só a cantina, que publica 3 preços


def test_arquivos_e_privacidade(v2):
    _, saida = v2
    man = json.loads((saida / "manifest.json").read_text())
    for nome in man["arquivos"]:
        assert (saida / nome).exists(), nome
    tudo = "".join(p.read_text(encoding="utf-8") for p in saida.rglob("*.json"))
    assert not re.search(r"(?<!\d)\d{14}(?!\d)", tudo) and not re.search(r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}", tudo)   # nenhum número de CNPJ
    assert '"cnpj"' not in tudo.lower() and '"razao_social"' not in tudo.lower()                                       # nem campo com ele
    assert "OpenStreetMap" in " ".join(man["creditos"]) and "ODbL" in " ".join(man["creditos"])


def test_eventos_com_estado(v2):
    _, saida = v2
    est = {e["titulo"]: e["estado"] for e in json.loads((saida / "eventos.json").read_text())}
    assert est == {"Show futuro": "confirmado", "Show passado": "encerrado", "Sem local": "incompleto", "Cancelado": "cancelado", "Data a confirmar": "anunciado"}


def test_fotos_so_verificadas(v2):
    _, saida = v2
    ver = {x["id"]: x for x in json.loads((saida / "imagens.json").read_text())["verificacoes"]}
    assert ver[1]["estado"] == "verificada"
    assert ver[2]["estado"] == "rejeitada" and any("logo" in m or "arte" in m for m in ver[2]["motivos"])
    assert [p.name for p in (saida / "fotos").iterdir()] == ["1.jpg"]


def test_recomendacao_explica_e_diversifica():
    def d(i, cat, dist="7"):
        return {"id": i, "nome": f"l{i}", "esp": {cat: "observado"}, "pratos": {}, "exp": {}, "tipos": {"restaurante": "observado"}, "distrito": dist, "zona": "Centro",
                "lat": -23.56, "lon": -46.65, "foto": False, "rede": False, "conf": 66, "riqueza": 1}
    docs = [d(i, "japonesa") for i in range(1, 6)] + [d(i, "italiana") for i in range(6, 9)]
    recs = territorial.recomendar(docs, {"culinarias": ["japonesa"], "vistos": [1]}, limite=4)
    ids = [r["id"] for r in recs]
    assert 1 not in ids and all(r["motivos"] for r in recs)
    assert sum(1 for i in ids[:3] if i <= 5) <= 2                # no máximo 2 da mesma categoria antes de variar


def test_api_v2(v2, monkeypatch):
    from fastapi.testclient import TestClient
    from app import v2_api
    from app.main import app
    _, saida = v2
    c = TestClient(app)
    monkeypatch.setenv("TURIZ_V2_DIR", str(saida.parent / "nao-existe"))
    v2_api._ESTADO.clear()
    assert c.get("/v2/busca", params={"q": "ramen"}).status_code == 503
    monkeypatch.setenv("TURIZ_V2_DIR", str(saida))
    r = c.get("/v2/busca", params={"q": "lugares que servem ramen"}).json()
    assert r["itens"][0]["nome"] == "Casa do Lamen" and r["itens"][0]["motivos"] == ["ramen (observado)"]
    det = c.get(f"/v2/lugares/{r['itens'][0]['id']}").json()
    assert det["distrito"] == "Bela Vista" and det["proveniencia"]["telefone"] == {"estado": "nao_informado"} and det["confianca"]["fatores"]
    assert c.get("/v2/lugares/8").status_code == 404                       # IBGE fica fora do V2
    assert c.get("/v2/busca", params={"q": "ramen", "lat": 10, "lon": 10}).status_code == 422
    assert c.get("/v2/eventos", params={"estado": "confirmado"}).json()[0]["titulo"] == "Show futuro"
    assert c.get("/admin/fontes").status_code == 401
    fontes = c.get("/admin/fontes", headers={"x-api-key": "k"}).json()
    assert fontes and all("estado_central" in f for f in fontes) and not any("valor" in json.dumps(f).lower() and "key=" in json.dumps(f) for f in fontes)
    rec = c.get("/v2/recomendacoes", params={"pratos": "ramen,<script>"}).json()
    assert rec["itens"] and all(i["motivos"] for i in rec["itens"])
