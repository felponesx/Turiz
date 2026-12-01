import json
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from bots import catalogo, registry
from contratos import Achado, Evidencia, ResultadoBot, StatusTarefa, TarefaBot
from contratos.adaptadores import de_descobertas
from contratos.lacunas import lacunas_para_tarefas

AGORA = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
EV = [Evidencia(tipo="url", referencia="https://exemplo.com/p")]


def tarefa(**kw):
    base = dict(tarefa_id="t:1", bot="geo_scanner", tipo="buscar_por_area", alvo={"distrito": "35", "categoria": "padaria"}, procurar=["nome", "endereco"],
                fontes_autorizadas=["openstreetmap_overpass"], resultado_esperado="descobrir padarias")
    return TarefaBot(**{**base, **kw})


def achado(**kw):
    base = dict(campo="telefone", valor="1130000000", fonte_original="https://exemplo.com/p", coletado_em=AGORA, evidencia=EV, confianca=0.7)
    return Achado(**{**base, **kw})


# ---------- catálogo ----------
def test_catalogo_tem_37_bots_6_camadas_e_5_motores():
    cat = catalogo.carregar()
    r = catalogo.resumo(cat)
    assert r["bots"] == 37 and len(cat["camadas"]) == 6 and r["motores"] == 5 and r["camadas"] == {"captacao": 10, "inteligencia": 6, "qualidade": 6, "enriquecimento": 6, "territorial": 5, "distribuicao": 4}
    assert len({b["id"] for b in cat["bots"]}) == 37
    assert all(b["camada"] in cat["camadas"] for b in cat["bots"])


def test_catalogo_e_registro_nao_se_contradizem():
    cat = catalogo.carregar()
    ids = {b["id"] for b in registry.BOTS}
    usados = set()
    for b in cat["bots"]:
        for a in b["bot_atual"]:
            assert a in ids, f"{b['id']} aponta para bot inexistente {a}"
            usados.add(a)
        assert (b["estado"] in ("existente", "parcial")) == bool(b["bot_atual"]) or b["estado"] == "bloqueado" and not b["bot_atual"], b["id"]
    assert ids - usados == set(), f"bots do registro fora do catálogo: {ids - usados}"
    nomes = {b["id"] for b in cat["bots"]}
    assert all(d in nomes for b in cat["bots"] for d in b["depende"]), "dependência para bot que não existe"


def test_dependencias_nao_formam_ciclo():
    deps = {b["id"]: b["depende"] for b in catalogo.carregar()["bots"]}
    def ciclo(n, vis=()):
        return n in vis or any(ciclo(d, vis + (n,)) for d in deps[n])
    assert not any(ciclo(n) for n in deps)


def test_cnpj_e_mei_respeitam_a_privacidade():
    bots = {b["id"]: b for b in catalogo.carregar()["bots"]}
    assert bots["mei"]["estado"] == "bloqueado" and "privacidade" in bots["mei"]["restricao"].lower()
    assert "nunca é gravado" in bots["cnpj"]["restricao"]


# ---------- contrato ----------
def test_tarefa_valida_e_rejeita_campos_proibidos_e_extras():
    assert tarefa().origem == "manual"
    for campo in ("cnpj", "email", "cpf"):
        with pytest.raises(ValidationError):
            tarefa(procurar=["nome", campo])
    with pytest.raises(ValidationError):
        tarefa(alvo={"qualquer": 1})
    with pytest.raises(ValidationError):
        tarefa(bot="Geo Scanner; rm")
    with pytest.raises(ValidationError):
        TarefaBot(**{**tarefa().model_dump(), "extra": 1})


def test_achado_exige_fonte_evidencia_e_confianca_valida():
    assert achado().confianca == 0.7
    with pytest.raises(ValidationError):
        achado(confianca=1.5)
    with pytest.raises(ValidationError):
        achado(evidencia=[])
    with pytest.raises(ValidationError):
        achado(fonte_original="")
    for ruim in ("contato fulano@exemplo.com", "12.345.678/0001-90", "123.456.789-09"):
        with pytest.raises(ValidationError):
            achado(valor=ruim)
    with pytest.raises(ValidationError):
        achado(campo="cnpj")


def test_resultado_coerencia_de_status():
    assert ResultadoBot(tarefa_id="t:1", bot="x", versao_bot="1", status=StatusTarefa.concluida, achados=[achado()]).confianca_media() == 0.7
    with pytest.raises(ValidationError):
        ResultadoBot(tarefa_id="t:1", bot="x", versao_bot="1", status=StatusTarefa.concluida)                    # concluída sem nada
    with pytest.raises(ValidationError):
        ResultadoBot(tarefa_id="t:1", bot="x", versao_bot="1", status=StatusTarefa.falhou)                       # falha sem erro
    with pytest.raises(ValidationError):
        ResultadoBot(tarefa_id="t:1", bot="x", versao_bot="1", status=StatusTarefa.sem_resultado, reverificar_em_dias=7)
    ok = ResultadoBot(tarefa_id="t:1", bot="x", versao_bot="1", status=StatusTarefa.sem_resultado, precisa_reverificar=True, reverificar_em_dias=14, modelo="regra v2")
    assert json.loads(ok.model_dump_json())["status"] == "sem_resultado"


# ---------- integração com o que já existe ----------
def test_saida_do_geo_scanner_cabe_no_contrato():
    desc = [{"id": "osm:node/1", "fonte_id": "node/1", "nome": "Padaria Alfa", "endereco": "Rua A, 10", "telefone": "", "site": "https://alfa.com.br", "lat": -23.5, "lon": -46.6, "descoberto_em": "2026-11-24T03:00:00+00:00"}]
    r = de_descobertas("t:geo:1", desc)
    assert r.status == StatusTarefa.concluida and {a.campo for a in r.achados} == {"nome", "endereco", "site", "coordenadas"}
    assert all(a.fonte_original.startswith("openstreetmap:") and a.evidencia for a in r.achados)
    vazio = de_descobertas("t:geo:2", [], {"status": "concluida"})
    assert vazio.status == StatusTarefa.sem_resultado and vazio.precisa_reverificar and vazio.reverificar_em_dias == 14
    falha = de_descobertas("t:geo:3", [], {"status": "falhou", "error": "Overpass 504"})
    assert falha.status == StatusTarefa.falhou and falha.erro == "Overpass 504"


def test_lacunas_viram_tarefas_so_para_scanners_que_existem():
    prios = [{"id": "35:padaria", "neighborhood_id": "35", "category": "padaria", "priority_score": 85, "objective": "descoberta", "recommended_scanners": [{"id": "geo", "disponivel": True}, {"id": "web", "disponivel": False}]},
             {"id": "9:*", "neighborhood_id": "9", "category": None, "priority_score": 60, "objective": "atualizar", "recommended_scanners": [{"id": "instagram", "disponivel": False}]}]
    ts = lacunas_para_tarefas(prios, catalogo.carregar())
    assert len(ts) == 1 and ts[0].bot == "geo_scanner" and ts[0].alvo == {"distrito": "35", "categoria": "padaria"} and ts[0].origem == "lacuna" and ts[0].prioridade == "alta"
    assert len(lacunas_para_tarefas(prios, catalogo.carregar(), disponiveis_apenas=False)) == 2


def test_lacunas_reais_geram_tarefas_validas():
    import gzip, os
    p = "data/coverage_priorities.json.gz"
    if not os.path.exists(p):
        pytest.skip("sem fila de prioridades")
    prios = json.load(gzip.open(p, "rt", encoding="utf-8"))["prioridades"]
    ts = lacunas_para_tarefas(prios, catalogo.carregar(), limite=15)
    assert ts and len({t.tarefa_id for t in ts}) == len(ts)


def test_catalogo_do_painel_esta_em_dia():
    import os
    base = os.path.join(os.path.dirname(__file__), "..", "..", "painel")
    assert json.load(open(os.path.join(base, "catalogo.json"), encoding="utf-8")) == json.loads(catalogo.como_json()), "rode: python -m bots.catalogo > painel/catalogo.json"
    assert open(os.path.join(base, "catalogo.js"), encoding="utf-8").read() == catalogo.como_js(), "rode: python -m bots.catalogo --js > painel/catalogo.js"
