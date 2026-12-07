"""OMNIDATA integrado ao sistema: motor ponta a ponta, Receita (CNAE secundário, encerrados, incremental), app (fusões e inativos),
Core (comandos do painel), API de indicações (antispam, LGPD, revisão), banco (carga das tabelas novas), painel e workflow."""
import gzip
import json
import os
import re
import zipfile
from datetime import datetime, timezone

import pytest
import yaml

import coletar_receita
from app.sources import receita
from core import comandos as C, despachante as D
from core.store import ArquivoStore
from omnidata import arquivos
from omnidata.motor import Motor

AGORA = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
RAIZ = os.path.join(os.path.dirname(__file__), "..", "..")


def _lugares():
    base = {"tipo": "restaurante", "atualizado_em": "2026-12-01T00:00:00+00:00"}
    return [base | {"id": 1, "fonte": "osm", "fonte_id": "node/1", "nome": "Bar do Zé", "lat": -23.56, "lon": -46.65, "endereco": "Rua A, 10", "telefone": "11 3333-4444"},
            base | {"id": 2, "fonte": "receita", "fonte_id": "aaa", "nome": "Bar do Zé", "lat": -23.56001, "lon": -46.65001, "endereco": "Rua A, 10", "cep": "01310-100"},
            base | {"id": 3, "fonte": "osm", "fonte_id": "node/3", "nome": "Cantina Mario", "lat": -23.57, "lon": -46.66, "endereco": "Rua C, 5"},
            base | {"id": 4, "fonte": "osm", "fonte_id": "node/4", "nome": "Cantina Mário Bistrô", "lat": -23.5701, "lon": -46.6601, "endereco": "Rua C"}]


def _pasta(tmp_path, lugares=None):
    d = tmp_path / "data"
    d.mkdir()
    (d / "lugares.json").write_text(json.dumps(lugares or _lugares()), encoding="utf-8")
    (d / "duplicados.json").write_text(json.dumps({"pares": [{"a": 1, "b": 2, "tipo": "duplicado_confirmado", "motivo": "mesmo nome no mesmo ponto", "canonico": 1},
                                                             {"a": 3, "b": 4, "tipo": "possivel_duplicado", "motivo": "nome parecido"}]}), encoding="utf-8")
    (d / "eventos.json").write_text(json.dumps([{"fonte": "site", "status": "agendado"}, {"fonte": "site", "status": "encerrado"}]), encoding="utf-8")
    return str(d)


# ---------- motor ----------
def test_motor_ponta_a_ponta_com_dados_reais_do_arquivo_e_reexecucao(tmp_path):
    d = _pasta(tmp_path)
    r = Motor(d, rede=False, agora=AGORA, status_bots={}, overrides={}, decisoes=[], env={}).rodar()
    assert r["falhas"] == [] and r["lugares_registros"] == 4 and r["estabelecimentos"] == 3
    assert r["entidades"]["fusoes_ativas"] == 1 and r["entidades"]["pendentes_revisao"] == 1
    assert r["mudancas"]["linha_de_base"] and r["eventos"]["total"] == 2 and r["config"]["qualidade"]["pesos"]
    assert set(os.listdir(os.path.join(d, "omnidata"))) >= {"resumo.json", "fontes.json", "entidades.json.gz", "fusoes.json", "revisao_entidades.json", "proveniencia.json.gz",
                                                              "qualidade.json.gz", "mudancas.json.gz", "alertas.json", "insights.json", "log.jsonl"}
    assert arquivos.ler(d, "fusoes.json")["fusoes"] == {"receita:aaa": "osm:node/1"}
    rv = arquivos.ler(d, "revisao_entidades.json")["pendentes"]
    assert rv[0]["nome_a"] and {rv[0]["a"], rv[0]["b"]} == {"osm:node/3", "osm:node/4"}
    # decisões do revisor: desfazer a fusão automática e aprovar a pendente
    dec = [{"acao": "desfazer_fusao", "a": "osm:node/1", "b": "receita:aaa", "quando": "2026-12-07T13:00:00+00:00"},
           {"acao": "aprovar_fusao", "a": "osm:node/3", "b": "osm:node/4", "quando": "2026-12-07T13:00:00+00:00"},
           {"acao": "corrigir_campo", "ref": "osm:node/3", "campo": "telefone", "valor": "11 2222-3333", "quando": "2026-12-07T13:00:00+00:00"}]
    lug = _lugares()
    lug[0]["telefone"] = "11 9999-8888"
    (tmp_path / "data" / "lugares.json").write_text(json.dumps(lug), encoding="utf-8")
    r2 = Motor(d, rede=False, agora=AGORA, status_bots={}, overrides={}, decisoes=dec, env={}).rodar()
    assert arquivos.ler(d, "fusoes.json")["fusoes"] == {"osm:node/4": "osm:node/3"}
    assert r2["entidades"]["desfeitas"] == 1 and r2["entidades"]["aprovadas_revisor"] == 1 and r2["proveniencia"]["confirmados_manualmente"] == 1
    assert r2["mudancas"]["alterados"] == 1 and not r2["mudancas"]["linha_de_base"]


def test_etapa_com_erro_nao_derruba_as_outras(tmp_path, monkeypatch):
    d = _pasta(tmp_path)
    from omnidata import qualidade
    monkeypatch.setattr(qualidade, "calcular", lambda *a, **k: 1 / 0)
    r = Motor(d, rede=False, agora=AGORA, status_bots={}, overrides={}, decisoes=[], env={}).rodar()
    assert r["falhas"] == ["qualidade"] and r["etapas"]["insights"]["ok"] and "ZeroDivisionError" in r["etapas"]["qualidade"]["erro"]


# ---------- Receita ----------
def _est(basico, fantasia, sit="02", cnae="5611201", sec="", num="1000", data_sit="20250301"):
    c = [basico, "0001", "91", "1", fantasia, sit, data_sit, "00", "", "", "20190315", cnae, sec, "RUA", "AUGUSTA", num, "", "CONSOLACAO", "01310100", "SP", "7107",
         "11", "991234567", "", "", "", "", "x@y.com", "", ""]
    return ";".join(f'"{x}"' for x in c)


def test_receita_cnae_secundario_e_encerrados(tmp_path):
    linhas = [_est("1", "RESTAURANTE A"), _est("2", "PADARIA COM CAFE", cnae="4711302", sec="4711301,5611203"), _est("3", "MERCADO", cnae="4711302", sec="4711301"),
              _est("4", "BAR FECHOU", sit="08", data_sit="20251101"), _est("5", "PADARIA PURA", cnae="4721102")]
    p = tmp_path / "e.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("E.CSV", ("\n".join(linhas) + "\n").encode("latin-1"))
    at, ina = receita.filtrar_completo(str(p), {**receita.CNAE_TIPO, **receita.CNAE_EXTRA})
    nomes = {v["fantasia"]: v for v in at.values()}
    assert set(nomes) == {"RESTAURANTE A", "PADARIA COM CAFE", "PADARIA PURA"} and nomes["PADARIA COM CAFE"]["cnae_origem"] == "secundario"
    assert [v["situacao"] for v in ina.values()] == ["baixada"] and list(ina.values())[0]["desde"] == "2025-11"
    at2, _ = receita.filtrar_completo(str(p), receita.CNAE_TIPO, secundarios=False)
    assert {v["fantasia"] for v in at2.values()} == {"RESTAURANTE A"}
    fid = receita.fid_de("01310100", "1000", "BAR FECHOU")
    assert receita.situacoes_de_encerrados(ina, {fid}) == {fid: {"situacao": "baixada", "desde": "2025-11"}}
    assert "1" not in fid and len(fid) == 16                            # id derivado do endereço, nunca do CNPJ


def test_receita_incremental_nunca_apaga(tmp_path):
    ant = [{"fonte": "receita", "fonte_id": "a", "nome": "A", "extra": {}}, {"fonte": "receita", "fonte_id": "b", "nome": "B", "extra": {}},
           {"fonte": "receita", "fonte_id": "c", "nome": "C", "extra": {}}]
    p = tmp_path / "ant.json.gz"
    with gzip.open(p, "wt", encoding="utf-8") as f:
        json.dump(ant, f)
    novos = [{"fonte": "receita", "fonte_id": "a", "nome": "A2", "extra": {}}, {"fonte": "receita", "fonte_id": "d", "nome": "D", "extra": {}}]
    out, inc = coletar_receita.incremental(novos, str(p), {"b": {"situacao": "baixada", "desde": "2025-11"}}, "2026-12")
    por = {r["fonte_id"]: r for r in out}
    assert set(por) == {"a", "b", "c", "d"}
    assert por["b"]["extra"] == {"ativo": False, "situacao_receita": "baixada", "situacao_desde": "2025-11", "inativo_desde_coleta": "2026-12"}
    assert por["c"]["extra"]["situacao_receita"] == "nao_encontrado_na_base_ativa"
    assert (inc["resumo"]["novos"], inc["resumo"]["atualizados"], inc["resumo"]["ausentes"], inc["resumo"]["encerrados"]) == (1, 1, 2, 1)


# ---------- app: inativos e fusões não aparecem em dobro ----------
def test_app_esconde_inativos_e_duplicados_fundidos(tmp_path):
    import sys
    sys.path.insert(0, os.path.join(RAIZ, "frontend"))
    import build_api_all
    d = tmp_path / "data"
    (d / "omnidata").mkdir(parents=True)
    ls = [{"id": 1, "fonte": "osm", "fonte_id": "node/1", "tipo": "bar", "nome": "Bar A", "lat": -23.5, "lon": -46.6},
          {"id": 2, "fonte": "receita", "fonte_id": "aaa", "tipo": "bar", "nome": "Bar A", "lat": -23.5, "lon": -46.6},
          {"id": 3, "fonte": "receita", "fonte_id": "bbb", "tipo": "bar", "nome": "Bar Fechado", "lat": -23.5, "lon": -46.6, "extra": {"ativo": False}}]
    (d / "lugares.json").write_text(json.dumps(ls))
    (d / "omnidata" / "fusoes.json").write_text(json.dumps({"fusoes": {"receita:aaa": "osm:node/1"}}))
    (d / "imagens.json").write_text(json.dumps([{"id": 9, "lugar_fonte": "receita", "lugar_fonte_id": "aaa", "url": "https://img.com/a.jpg", "status": "aprovada"}]))
    for n in ("redes_sociais", "cardapios", "eventos"):
        (d / f"{n}.json").write_text("[]")
    with gzip.open(d / "eventos_v2.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"locais": [], "categorias": [], "fontes": [], "artistas": [], "eventos": []}, f)
    html = tmp_path / "t.html"
    html.write_text("<html><!--API-DATA--><!--/API-DATA--></html>")
    build_api_all.main(str(d), str(html))
    t = html.read_text()
    rows = json.loads(re.search(r'id="api-lugares">(.*?)</script>', t, re.S).group(1))
    assert [r[2] for r in rows] == ["Bar A"]
    assert "img.com/a.jpg" in t                                          # a foto do duplicado passa para o canônico


# ---------- Core: comandos do painel ----------
REG = [{"id": "omnidata", "nome": "O", "grupo": "Inteligência", "workflow": "omnidata.yml", "agenda": "x", "descricao": "", "requer": []}]


@pytest.fixture
def st(tmp_path):
    return ArquivoStore(str(tmp_path))


def test_core_liga_desliga_fonte_e_preserva_na_mesclagem(st):
    C.aplicar(st, {"acao": "config_fonte", "fonte": "editorial", "campos": {"ativo": False}}, REG, AGORA)
    cfg = D.mesclar_config(st.ler(C.CFG)[0], REG)
    assert cfg["fontes"]["editorial"]["ativo"] is False
    for ruim in ({"acao": "config_fonte", "fonte": "nao_existe", "campos": {"ativo": False}}, {"acao": "config_fonte", "fonte": "editorial", "campos": {"ativo": "nao"}},
                 {"acao": "config_fonte", "fonte": "editorial", "campos": {"ativo": True, "url": "http://x"}}):
        with pytest.raises(Exception):
            C.aplicar(st, ruim, REG, AGORA)


def test_core_registra_decisoes_validadas(st):
    C.aplicar(st, {"acao": "decisao_revisao", "tipo": "aprovar_fusao", "a": "osm:node/1", "b": "receita:abc"}, REG, AGORA)
    C.aplicar(st, {"acao": "decisao_revisao", "tipo": "corrigir_campo", "ref": "osm:node/1", "campo": "telefone", "valor": "11 3333-4444", "nota": "liguei"}, REG, AGORA)
    dec = st.ler(C.DECISOES)[0]["decisoes"]
    assert [d["acao"] for d in dec] == ["aprovar_fusao", "corrigir_campo"] and dec[1]["valor"] == "11 3333-4444"
    for ruim in ({"acao": "decisao_revisao", "tipo": "apagar_tudo", "a": "osm:node/1", "b": "osm:node/2"},
                 {"acao": "decisao_revisao", "tipo": "aprovar_fusao", "a": "osm:node/1", "b": "osm:node/1"},
                 {"acao": "decisao_revisao", "tipo": "aprovar_fusao", "a": "../../etc", "b": "osm:node/1"},
                 {"acao": "decisao_revisao", "tipo": "corrigir_campo", "ref": "osm:node/1", "campo": "cnpj", "valor": "x"},
                 {"acao": "decisao_revisao", "tipo": "corrigir_campo", "ref": "osm:node/1", "campo": "site", "valor": "contato@bar.com"},
                 {"acao": "decisao_revisao", "tipo": "corrigir_campo", "ref": "osm:node/1", "campo": "nome", "valor": "x" * 400}):
        with pytest.raises(Exception):
            C.aplicar(st, ruim, REG, AGORA)
    assert len(st.ler(C.DECISOES)[0]["decisoes"]) == 2


# ---------- API de indicações ----------
@pytest.fixture
def api():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.seguranca import limites
    limites.reiniciar_todos()
    from omnidata import api as omni_api
    omni_api.SUGESTOES_IP.reiniciar()
    omni_api.SUGESTOES_GLOBAL.reiniciar()
    return TestClient(app)


def test_indicacao_publica_fica_pendente_e_e_idempotente(api):
    r = api.post("/sugestoes", json={"tipo": "restaurante", "nome": "Cantina Nova do Bixiga", "bairro": "Bela Vista", "link": "https://cantinanova.com.br"})
    assert r.status_code == 201 and r.json()["status"] == "pendente"
    r2 = api.post("/sugestoes", json={"tipo": "restaurante", "nome": "Cantina Nova do Bixiga"})
    assert r2.json()["id"] == r.json()["id"]                               # repetida não duplica
    lst = api.get("/admin/sugestoes")
    assert lst.status_code == 401
    lst = api.get("/admin/sugestoes", headers={"x-api-key": "k"}).json()["itens"]
    assert any(x["nome"] == "Cantina Nova do Bixiga" and x["status"] == "pendente" for x in lst)
    sid = r.json()["id"]
    assert api.post(f"/admin/sugestoes/{sid}/decisao", json={"status": "aprovada"}).status_code == 401
    assert api.post(f"/admin/sugestoes/{sid}/decisao", json={"status": "aprovada"}, headers={"x-api-key": "k"}).json()["status"] == "aprovada"


@pytest.mark.parametrize("corpo", [{"tipo": "bar", "nome": "Bar X", "comentario": "me liga 11 99876-5432"}, {"tipo": "bar", "nome": "Bar X", "comentario": "dono@bar.com"},
                                   {"tipo": "bar", "nome": "Bar X", "comentario": "cpf 123.456.789-09"}, {"tipo": "bar", "nome": "Bar X", "link": "http://inseguro.com"},
                                   {"tipo": "bar", "nome": "Bar X", "link": "javascript:alert(1)"}, {"tipo": "admin", "nome": "Bar X"}, {"tipo": "bar", "nome": "x"}])
def test_indicacao_recusa_dado_pessoal_e_entrada_invalida(api, corpo):
    assert api.post("/sugestoes", json=corpo).status_code == 422


def test_indicacao_honeypot_e_limite_por_ip(api):
    r = api.post("/sugestoes", json={"tipo": "bar", "nome": "Bar Robô", "website": "http://spam"})
    assert r.status_code == 201 and "id" not in r.json()                    # robô recebe resposta igual, nada é gravado
    cods = [api.post("/sugestoes", json={"tipo": "bar", "nome": f"Bar Teste {i}"}).status_code for i in range(7)]
    assert cods[:5] == [201] * 5 and cods[5] == 429


def test_painel_omnidata_na_api_exige_moderacao(api, tmp_path, monkeypatch):
    d = _pasta(tmp_path)
    Motor(d, rede=False, agora=AGORA, status_bots={}, overrides={}, decisoes=[], env={}).rodar()
    monkeypatch.setenv("TURIZ_DADOS", d)
    assert api.get("/omnidata/resumo").status_code == 401
    r = api.get("/omnidata/resumo", headers={"x-api-key": "k"})
    assert r.status_code == 200 and r.json()["estabelecimentos"] == 3
    assert api.get("/omnidata/..%2F..%2Fetc", headers={"x-api-key": "k"}).status_code == 404


# ---------- banco ----------
def test_banco_carrega_tabelas_novas_sem_tocar_nas_indicacoes(tmp_path):
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import Session
    from app.db import Base
    from omnidata import banco
    from omnidata.modelos import Fonte, RelacaoEntidade, SugestaoUsuario, QualidadeLugar
    d = _pasta(tmp_path)
    Motor(d, rede=False, agora=AGORA, status_bots={}, overrides={}, decisoes=[], env={}).rodar()
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    with Session(eng) as db:
        db.add(SugestaoUsuario(tipo="bar", nome="Bar Indicado", status="pendente"))
        db.commit()
        n = banco.carregar(db, d)
        db.commit()
        n2 = banco.carregar(db, d)                                          # recarregar é idempotente
        db.commit()
        assert n == n2 and db.scalar(select(func.count()).select_from(Fonte)) >= 20
        assert db.scalar(select(func.count()).select_from(RelacaoEntidade)) == 2 and db.scalar(select(func.count()).select_from(QualidadeLugar)) == 3
        assert db.scalar(select(func.count()).select_from(SugestaoUsuario)) == 1


# ---------- painel, workflow e configuração ----------
def test_painel_tem_as_13_secoes_e_nao_usa_innerhtml_com_dados():
    js = open(os.path.join(RAIZ, "painel", "app.js"), encoding="utf-8").read()
    bloco = js[js.index("const SUB_OMNI"):js.index("/* ---------- Sistema ---------- */")]
    secoes = re.findall(r'\["(\w+)", "([^"]+)"\]', bloco[:bloco.index("];")])
    assert [s[1] for s in secoes] == ["Visão geral", "Central de fontes", "Central de bots", "Descoberta de restaurantes", "Descoberta de eventos", "Inteligência editorial",
                                      "Inteligência social", "Qualidade de dados", "Cobertura geográfica", "Insights", "Histórico", "Logs", "Configurações"]
    assert "innerHTML" not in bloco
    for acao in ('acao: "decisao_revisao", tipo: "aprovar_fusao"', 'tipo: "marcar_distintos"', 'tipo: "desfazer_fusao"', 'tipo: "corrigir_campo"', 'acao: "config_fonte"',
                 'acao: "enfileirar"', 'acao: "config_bot"'):
        assert acao in bloco, acao


def test_workflow_omnidata_seguro():
    wf = yaml.safe_load(open(os.path.join(RAIZ, ".github", "workflows", "omnidata.yml"), encoding="utf-8"))
    assert wf["concurrency"]["group"] == "dados"
    txt = open(os.path.join(RAIZ, ".github", "workflows", "omnidata.yml"), encoding="utf-8").read()
    assert "${{ secrets." in txt and not re.search(r"(sk-ant-|AIza[0-9A-Za-z_-]{20}|EAA[A-Za-z0-9]{20})", txt)
    assert "requirements-ia.txt" in txt and "env.ANTHROPIC_API_KEY != ''" in txt       # SDK só com chave: sem custo inesperado


def test_teto_de_custo_de_ia_e_cota_do_youtube_configurados():
    cfg = yaml.safe_load(open(os.path.join(RAIZ, "omnidata", "config.yml"), encoding="utf-8"))
    assert cfg["ia"]["provedor_padrao"] == "regras" and 0 < cfg["ia"]["max_chamadas_por_execucao"] <= 100
    assert cfg["social"]["max_buscas_youtube"] * 100 <= 10_000
