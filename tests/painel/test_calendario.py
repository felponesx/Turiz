import json
import os
import shutil
import subprocess

import pytest

RAIZ = os.path.join(os.path.dirname(__file__), "..", "..")
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node não instalado")


def js(expr: str):
    prog = f"const C=require({json.dumps(os.path.join(RAIZ, 'painel', 'calendario.js'))}); console.log(JSON.stringify({expr}));"
    r = subprocess.run(["node", "-e", prog], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_pascoa_e_feriados_moveis_corretos():
    assert js("[2025,2026,2027,2028].map(a=>C.pascoa(a).toISOString().slice(0,10))") == ["2025-04-20", "2026-04-05", "2027-03-28", "2028-04-16"]
    f = js("C.feriados(2026)")
    assert f["2026-02-16"]["nome"].startswith("Carnaval") and f["2026-02-17"]["nome"].startswith("Carnaval")
    assert f["2026-04-03"]["nome"] == "Sexta-feira Santa" and f["2026-06-04"]["nome"] == "Corpus Christi"
    assert f["2026-05-10"]["nome"] == "Dia das Mães" and f["2026-08-09"]["nome"] == "Dia dos Pais"


def test_feriados_fixos_nacionais_estaduais_e_municipais():
    f = js("C.feriados(2026)")
    for k, nome in {"2026-01-01": "Confraternização Universal", "2026-04-21": "Tiradentes", "2026-05-01": "Dia do Trabalho", "2026-09-07": "Independência do Brasil", "2026-10-12": "Nossa Senhora Aparecida",
                    "2026-11-02": "Finados", "2026-11-15": "Proclamação da República", "2026-11-20": "Consciência Negra", "2026-12-25": "Natal"}.items():
        assert f[k]["nome"] == nome and f[k]["tipo"] == "feriado_nacional", k
    assert f["2026-07-09"]["tipo"] == "feriado_estadual" and f["2026-01-25"]["tipo"] == "feriado_municipal"
    assert "2023-11-20" not in js("C.feriados(2023)")          # Consciência Negra só virou feriado nacional em 2024


def test_eventos_por_dia_cancelados_e_varios_dias():
    ev = [{"inicio": "2026-12-05T20:00:00", "status": "agendado"}, {"inicio": "2026-12-05T00:00:00", "status": "cancelado"},
          {"inicio": "2026-12-05T00:00:00", "fim": "2026-12-07T00:00:00", "status": "agendado"}, {"inicio": "2026-12-01T00:00:00", "fim": "2027-03-01T00:00:00", "status": "agendado"}]
    m = js(f"(()=>{{const m=C.agruparEventos({json.dumps(ev)});return Object.fromEntries(Object.entries(m).map(([k,v])=>[k,v.length]))}})()")
    assert m["2026-12-05"] == 2 and m["2026-12-06"] == 1 and m["2026-12-07"] == 1       # cancelado não conta; evento de 3 dias conta nos 3
    assert m["2026-12-01"] == 1 and "2026-12-02" not in m                                # temporada longa conta só no dia de início


def test_movimento_regras_transparentes():
    m = js("C.movimento('2026-12-04', 0)")                      # sexta comum
    assert m["pts"] == 2 and m["nivel"] == "moderado"
    m = js("C.movimento('2026-12-05', 6)")                      # sábado com 6 eventos
    assert m["pts"] == 5 and m["nivel"] == "alto" and sum(r["pts"] for r in m["razoes"]) == m["pts"]
    m = js("C.movimento('2026-12-22', 0)")                      # terça comum
    assert m["nivel"] == "baixo" and m["pts"] == 0
    m = js("C.movimento('2026-12-31', 6)")                      # quinta, Réveillon, 6 eventos: 1 + 3 + 1
    assert m["pts"] == 5 and any(r["txt"] == "Réveillon" for r in m["razoes"]) and sum(r["pts"] for r in m["razoes"]) == m["pts"]
    assert js("C.movimento('2026-06-12', 8)")["nivel"] == "muito_alto"   # sexta, Dia dos Namorados, 8 eventos: 2 + 3 + 1
    v = js("C.movimento('2026-12-24', 3)")                      # véspera de Natal não conta em dobro
    assert [r["txt"] for r in v["razoes"]].count("Véspera de Natal") == 1


def test_vespera_e_emenda():
    assert any("Véspera" in r["txt"] for r in js("C.movimento('2026-11-19', 0)")["razoes"])      # quinta, véspera de 20/11 (sexta)
    assert any("Emenda" in r["txt"] for r in js("C.movimento('2026-04-20', 0)")["razoes"])       # segunda, Tiradentes na terça
    assert any("Emenda" in r["txt"] for r in js("C.movimento('2026-12-25', 0)")["razoes"]) is False   # no próprio feriado a razão é o nome do feriado
    assert any(r["txt"] == "Natal" for r in js("C.movimento('2026-12-25', 0)")["razoes"])


def test_grade_do_mes_tem_6_semanas_comecando_no_domingo():
    d = js("C.diasDoMes(2026,12)")
    assert len(d) == 42 and d[0]["chave"] == "2026-11-29" and sum(1 for x in d if x["doMes"]) == 31
    assert js("C.diaSemana(C.diasDoMes(2026,12)[0].chave)") == 0
