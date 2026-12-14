"""Pacote do app (clima + sol + feriados + Wikipedia num JSON só) e sua chegada ao Turiz visual (bloco API-CONTEXTO)."""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from app.integracoes import api as integ_api, pacote
from app.integracoes.contexto import FUSO
from app.main import app

c = TestClient(app)
RAIZ = os.path.join(os.path.dirname(__file__), "..", "..")


def _om(req):
    n = int(req.url.params.get("forecast_days", 3))
    hoje = datetime.now(FUSO).date()
    dias = [(hoje + timedelta(days=i)).isoformat() for i in range(n)]
    return 200, {"current": {"temperature_2m": 24.6, "weather_code": 3, "precipitation": 0},
                 "daily": {"time": dias, "weather_code": [61] + [1] * (n - 1), "temperature_2m_max": [28] * n, "temperature_2m_min": [19] * n,
                           "precipitation_probability_max": [75] + [10] * (n - 1), "sunrise": [f"{d}T05:16" for d in dias],
                           "sunset": [f"{d}T18:58" for d in dias]}}


def _feriados(req):
    ano = req.url.path.rstrip("/").split("/")[-1]
    amanha = (datetime.now(FUSO).date() + timedelta(days=1)).isoformat()
    lista = [{"date": f"{ano}-12-25", "name": "Natal", "type": "national"}]
    if amanha.startswith(ano):
        lista.append({"date": amanha, "name": "Feriado de teste", "type": "national"})
    return 200, lista


def _wiki(rede):
    rede.respostas["www.wikidata.org"] = lambda r: (200, {"entities": {r.url.params["ids"]: {"sitelinks": {"ptwiki": {"title": "Bar Brahma"}}}}}
                                                   if r.url.params["ids"] == "Q1" else {"entities": {r.url.params["ids"]: {"sitelinks": {}}}})
    rede.respostas["pt.wikipedia.org"] = lambda r: (200, {"title": "Bar Brahma", "extract": "Bar tradicional " * 80,
                                                          "content_urls": {"desktop": {"page": "https://pt.wikipedia.org/wiki/Bar_Brahma"}}})


def test_pacote_junta_clima_sol_feriados_e_wikipedia(rede):
    rede.respostas["api.open-meteo.com"] = _om
    rede.respostas["brasilapi.com.br"] = _feriados
    _wiki(rede)
    lugares = [{"id": 5, "fonte": "osm", "lat": -23.5, "extra": {"wikidata": "Q1"}}, {"id": 6, "fonte": "osm", "lat": -23.5, "extra": '{"wikidata": "Q2"}'},
               {"id": 7, "fonte": "receita", "lat": -23.5, "extra": {"wikidata": "Q3"}}, {"id": 8, "fonte": "osm", "lat": -23.5, "extra": {"wikidata": "x"}}]
    p = pacote.montar(pacote.wikidata_dos_lugares(lugares), recursos={"rota_a_pe": False})
    hoje = datetime.now(FUSO).date()
    h, am = hoje.isoformat(), (hoje + timedelta(days=1)).isoformat()
    assert len(p["dias"]) == 16 and p["hoje"] == h and p["fontes"]["clima"] == "open_meteo"
    assert p["dias"][h]["clima"]["chuva_prob"] == 75 and "chuva" in p["dias"][h]["clima"]["sugestao"].lower()
    assert p["dias"][h]["sol"] == {"nascer": "05:16", "por": "18:58", "hora_dourada": "17:58"} and p["dias"][h]["agora"]["temperatura"] == 24.6
    assert p["dias"][am]["feriado"]["nome"] == "Feriado de teste" or not am.startswith(str(hoje.year))
    assert all(f["data"] >= h for f in p["feriados"]) and any(f["nome"] == "Natal" for f in p["feriados"])
    assert list(p["wikipedia"]) == ["api-5"]                       # Q2 sem artigo; receita e id inválido ficam de fora
    w = p["wikipedia"]["api-5"]
    assert w["url"].startswith("https://pt.wikipedia.org/") and len(w["resumo"]) <= pacote.MAX_RESUMO + 1 and w["resumo"].endswith("…")
    assert p["avisos"] == [] and p["recursos"] == {"rota_a_pe": False}


def test_pacote_sobrevive_a_falhas_e_nao_vaza_motivo(rede, monkeypatch):
    monkeypatch.setenv("HGBRASIL_KEY", "segredo-hg")
    rede.respostas["api.open-meteo.com"] = lambda r: (500, {})
    rede.respostas["api.hgbrasil.com"] = lambda r: (500, {})
    rede.respostas["api.sunrise-sunset.org"] = lambda r: (500, {})
    rede.respostas["brasilapi.com.br"] = _feriados
    p = pacote.montar([])
    assert p["feriados"] and not any(d.get("clima") for d in p["dias"].values())
    txt = json.dumps(p, ensure_ascii=False)
    assert "clima indisponível agora" in txt and "segredo-hg" not in txt and "HGBRASIL" not in txt and "500" not in txt


def test_links_suspeitos_lidos_do_relatorio(tmp_path):
    (tmp_path / "links_suspeitos.json").write_text(json.dumps({"suspeitas": [{"url": "https://golpe.example/x"}, {"url": "javascript:x"}, "lixo"]}))
    assert pacote.links_suspeitos(str(tmp_path)) == ["https://golpe.example/x"]
    assert pacote.links_suspeitos(str(tmp_path / "nada")) == []


def test_endpoint_publico_com_cache(rede):
    integ_api.limpar_cache_pacote()
    rede.respostas["api.open-meteo.com"] = _om
    rede.respostas["brasilapi.com.br"] = _feriados
    r = c.get("/integracoes/pacote")
    assert r.status_code == 200 and r.json()["versao"] == 1 and len(r.json()["dias"]) == 16
    assert set(r.json()["recursos"]) >= {"rota_a_pe", "onibus", "busca_ia"}
    n = len(rede.chamadas)
    assert c.get("/integracoes/pacote").status_code == 200 and len(rede.chamadas) == n      # segunda vez vem do cache
    integ_api.limpar_cache_pacote()


def test_script_grava_o_arquivo_e_o_construtor_embute(rede, tmp_path, monkeypatch):
    """Ponta a ponta sem rede: gera o pacote, embute no bloco API-CONTEXTO e confere que links suspeitos somem dos lugares."""
    sys.path.insert(0, os.path.join(RAIZ, "scripts"))
    sys.path.insert(0, os.path.join(RAIZ, "frontend"))
    import gerar_pacote_app
    import build_api_all
    rede.respostas["api.open-meteo.com"] = _om
    rede.respostas["brasilapi.com.br"] = _feriados
    (tmp_path / "lugares.json").write_text(json.dumps([{"id": 1, "fonte": "osm", "lat": -23.5, "extra": {}}]))
    assert gerar_pacote_app.main(["--dados", str(tmp_path)]) == 0
    ctx = build_api_all.contexto(str(tmp_path))
    assert ctx["versao"] == 1 and len(ctx["dias"]) == 16 and "recursos" not in ctx and "avisos" not in ctx
    html, _ = build_api_all.bloco('<!--API-DATA--><script type="application/json" id="api-lugares">[]</script><!--/API-DATA-->', "API-CONTEXTO", "api-contexto", ctx)
    assert '<!--API-CONTEXTO--><script type="application/json" id="api-contexto">' in html and "</script><!--/API-CONTEXTO-->" in html
    (tmp_path / "links_suspeitos.json").write_text(json.dumps({"suspeitas": [{"url": "https://golpe.example/"}]}))
    assert build_api_all.suspeitos(str(tmp_path)) == {"https://golpe.example/"}


def test_script_nao_sobrescreve_sem_dados(rede, tmp_path):
    sys.path.insert(0, os.path.join(RAIZ, "scripts"))
    import gerar_pacote_app
    rede.respostas["api.open-meteo.com"] = lambda r: (500, {})
    rede.respostas["api.sunrise-sunset.org"] = lambda r: (500, {})
    rede.respostas["brasilapi.com.br"] = lambda r: (500, {})
    rede.respostas["date.nager.at"] = lambda r: (500, {})
    (tmp_path / "contexto_app.json").write_text('{"versao": 1, "antigo": true}')
    assert gerar_pacote_app.main(["--dados", str(tmp_path)]) == 1
    assert json.loads((tmp_path / "contexto_app.json").read_text())["antigo"] is True


def test_remendo_do_visual_e_idempotente_e_recusa_pagina_diferente(tmp_path):
    sys.path.insert(0, os.path.join(RAIZ, "frontend"))
    import patch_contexto as pc
    base = ("<style>a{}</style><script>V.event=()=>{};" + "".join(pc.TRECHOS.values()) + pc.ANCORA + "render()</script>")
    novo, st = pc.remendar(base)
    assert st == "ok" and novo.count(pc.MARCA) == 1 and novo.index(pc.MARCA) < novo.index(pc.ANCORA) and ".ctx-hoje{" in novo
    assert pc.remendar(novo) == (novo, "ja")
    sem_ancora, st = pc.remendar(base.replace(pc.ANCORA, ""))
    assert st.startswith("falta") and sem_ancora == base.replace(pc.ANCORA, "")
    _, st = pc.remendar(base.replace(pc.TRECHOS["realEvent"], ""))
    assert st == "falta:realEvent"
    r = subprocess.run([sys.executable, os.path.join(RAIZ, "frontend", "patch_contexto.py"), str(tmp_path / "x.html"), str(tmp_path / "y.html")],
                       capture_output=True, text=True, input="") if (tmp_path / "x.html").write_text(base) else None
    assert r.returncode == 0 and (tmp_path / "y.html").exists()


def test_remendo_recusa_pagina_que_ja_usa_os_nomes():
    sys.path.insert(0, os.path.join(RAIZ, "frontend"))
    import patch_contexto as pc
    base = "<style>a{}</style><script>V.event=()=>{};let CTX=1;" + "".join(pc.TRECHOS.values()) + pc.ANCORA + "</script>"
    _, st = pc.remendar(base)
    assert st.startswith("falta:nomes livres")
