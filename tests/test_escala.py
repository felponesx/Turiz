"""Escala (cobertura_config.yml > escala/municipios_ibge/cnaes_alvo/lotes): carregador, grade do OSM e coleta retomável."""
import json
import re

import pytest

from app import escala
from app.sources import grade, osm

CAPITAL, GUARULHOS = "3550308", "3518800"


def cfg_ok(**mudar):
    c = {
        "escala": {"meta_minima": 80000, "meta_alvo": 150000, "passo_grid_graus": 0.025, "raio_dedup_metros": 35},
        "municipios_ibge": [CAPITAL, GUARULHOS],
        "cnaes_alvo": ["5611201", "5611205", "5612100"],
        "lotes": {"receita_por_execucao": 20000, "enderecos_por_execucao": 25000, "concorrencia_http": 6},
    }
    c.update(mudar)
    return c


# ---------------------------------------------------------------- carregador
def test_sem_blocos_mantem_o_comportamento_antigo():
    e = escala.interpretar({"categorias": {}})
    assert not e.configurada
    assert e.raio_dedup_metros == 60 and e.passo_grid_graus is None
    assert e.receita_por_execucao is None and e.concorrencia_http == 1
    assert e.cnaes == escala.CNAES_LEGADO


def test_arquivo_do_repositorio_carrega_com_os_valores_pedidos():
    escala.limpar_cache()
    e = escala.carregar()
    assert e.configurada
    assert (e.meta_minima, e.meta_alvo, e.passo_grid_graus, e.raio_dedup_metros) == (80000, 150000, 0.025, 35)
    assert (e.receita_por_execucao, e.enderecos_por_execucao, e.concorrencia_http) == (20000, 25000, 6)
    assert len(e.municipios) == 12 and len(e.cnaes) == 13
    assert e.nome_do("3550308") == "São Paulo"


def test_yaml_sem_aspas_perde_o_zero_a_esquerda_e_so_esse_caso_e_completado():
    assert escala.interpretar(cfg_ok(cnaes_alvo=[111301, "5611201"])).cnaes == ("0111301", "5611201")


def test_valores_validos_e_municipios_com_nome():
    e = escala.interpretar(cfg_ok())
    assert e.codigos_ibge == {CAPITAL, GUARULHOS}
    assert e.nome_do(GUARULHOS) == "Guarulhos"


@pytest.mark.parametrize("quebra, trecho", [
    ({"municipios_ibge": ["3550309"]}, "inválido"),                       # dígito verificador errado
    ({"municipios_ibge": ["1100015"]}, "inválido"),                       # fora de SP
    ({"municipios_ibge": [CAPITAL, CAPITAL]}, "repetido"),
    ({"municipios_ibge": []}, "ao menos um"),
    ({"cnaes_alvo": ["56112"]}, "inválido"),                              # código curto digitado errado não é "completado"
    ({"cnaes_alvo": [56112]}, "inválido"),
    ({"cnaes_alvo": ["5611201", "5611201"]}, "repetido"),
    ({"escala": {"meta_minima": 200, "meta_alvo": 100, "passo_grid_graus": 0.025}}, "não pode passar"),
    ({"escala": {"passo_grid_graus": 0.0001}}, "entre"),
    ({"escala": {"passo_grid_graus": 5}}, "entre"),
    ({"escala": {"raio_dedup_metros": 1000}}, "inteiro entre"),
    ({"lotes": {"concorrencia_http": 99}}, "inteiro entre"),
    ({"lotes": {"receita_por_execucao": -1}}, "inteiro entre"),
    ({"lotes": "muitos"}, "bloco"),
])
def test_configuracao_invalida_para_com_mensagem_clara(quebra, trecho):
    with pytest.raises(ValueError, match=trecho):
        escala.interpretar(cfg_ok(**quebra))


# ---------------------------------------------------------------- grade
def test_quadrantes_cobrem_o_bbox_sem_repetir_e_sao_estaveis():
    bb = [(-23.60, -46.70, -23.50, -46.60)]
    a = grade.quadrantes(bb, 0.025)
    assert a == grade.quadrantes(bb, 0.025) and len(a) == len(set(a))
    assert min(q[0] for q in a) <= -23.60 and max(q[2] for q in a) >= -23.50
    assert min(q[1] for q in a) <= -46.70 and max(q[3] for q in a) >= -46.60
    for s, w, n, e in a:
        assert round(n - s, 6) == 0.025 and round(e - w, 6) == 0.025
    # dois municípios vizinhos que se tocam não duplicam quadrante
    juntos = grade.quadrantes(bb + [(-23.50, -46.60, -23.45, -46.55)], 0.025)
    assert len(juntos) == len(set(juntos)) and set(a) <= set(juntos)


def test_quadrante_tem_as_mesmas_coordenadas_quando_o_bbox_muda():
    pequeno = set(grade.quadrantes([(-23.55, -46.65, -23.54, -46.64)], 0.025))
    grande = set(grade.quadrantes([(-23.60, -46.70, -23.50, -46.60)], 0.025))
    assert pequeno <= grande            # o reticulado tem origem fixa: o cursor continua valendo se um município entrar


def _fatiar(cursor, plano, total, max_celulas, falham=(), queda_de_tempo_em=None):
    idx = grade.planejar(cursor, plano, total, max_celulas)
    feitos = [i for n, i in enumerate(idx) if i not in falham and (queda_de_tempo_em is None or n < queda_de_tempo_em)]
    return idx, grade.registrar(cursor, plano, total, idx, feitos)


def test_cursor_retoma_tenta_os_que_falharam_primeiro_e_fecha_o_ciclo():
    cur, total, plano = {}, 10, "p1"
    idx, cur = _fatiar(cur, plano, total, 4, falham={1})
    assert idx == [0, 1, 2, 3] and cur["proxima"] == 4 and cur["pendentes"] == [1]
    idx, cur = _fatiar(cur, plano, total, 4)
    assert idx == [1, 4, 5, 6] and cur["proxima"] == 7 and cur["pendentes"] == []
    idx, cur = _fatiar(cur, plano, total, 4)
    assert idx == [7, 8, 9] and cur["proxima"] == 0 and cur["ciclos"] == 1


def test_tempo_esgotado_deixa_os_que_sobraram_pendentes():
    idx, cur = _fatiar({}, "p", 6, None, queda_de_tempo_em=2)
    assert idx == [0, 1, 2, 3, 4, 5] and cur["pendentes"] == [2, 3, 4, 5] and cur["ciclos"] == 1
    assert grade.planejar(cur, "p", 6, 2) == [2, 3]


def test_plano_diferente_ignora_o_cursor_antigo():
    _, cur = _fatiar({}, "antigo", 10, 4)
    assert grade.planejar(cur, "novo", 10, 4) == [0, 1, 2, 3]
    assert grade.id_plano(0.025, {"a": {"rel": 1}}) != grade.id_plano(0.03, {"a": {"rel": 1}})
    assert grade.id_plano(0.025, {"a": {"rel": 1}}) != grade.id_plano(0.025, {"a": {"rel": 1}, "b": {"rel": 2}})


def _el(rel, ibge=None, nome="", bb=(-23.7, -46.8, -23.4, -46.4)):
    tags = {"name": nome, **({"IBGE:GEOCODIGO": ibge} if ibge else {})}
    return {"type": "relation", "id": rel, "tags": tags, "bounds": dict(zip(("minlat", "minlon", "maxlat", "maxlon"), bb))}


def test_municipios_do_overpass_por_codigo_e_por_nome_e_erro_explicito_quando_falta():
    cfg = escala.interpretar(cfg_ok())
    achados = grade.interpretar_municipios([_el(298285, CAPITAL, "São Paulo"), _el(298289, None, "Guarulhos")], cfg.municipios)
    assert achados[CAPITAL]["rel"] == 298285 and achados[GUARULHOS]["rel"] == 298289
    with pytest.raises(RuntimeError, match="Guarulhos"):
        grade.interpretar_municipios([_el(298285, CAPITAL, "São Paulo")], cfg.municipios)
    # em ordem do código do IBGE (Guarulhos 3518800 vem antes de São Paulo 3550308): a consulta é sempre a mesma
    assert grade.area_ql(achados) == f"(area({3_600_000_000 + 298289});area({3_600_000_000 + 298285});)->.sp;"
    assert "IBGE:GEOCODIGO" in grade.consulta_municipios(cfg.municipios)


def test_cache_de_municipios_evita_nova_consulta(tmp_path):
    cfg = escala.interpretar(cfg_ok())
    chamadas = []
    post = lambda q: chamadas.append(q) or {"elements": [_el(1, CAPITAL, "São Paulo"), _el(2, GUARULHOS, "Guarulhos")]}
    cache = str(tmp_path / "geo" / "m.json")
    a = grade.municipios_osm(post, cfg.municipios, cache=cache)
    b = grade.municipios_osm(post, cfg.municipios, cache=cache)
    assert a == b and len(chamadas) == 1


# ---------------------------------------------------------------- osm.query / osm.coletar
def test_query_antiga_continua_igual_e_aceita_area():
    q = osm.query((1, 2, 3, 4), ("bar", "pub"))
    assert 'area["name"="São Paulo"]' in q and "(area.sp)(1,2,3,4)" in q
    q2 = osm.query((1, 2, 3, 4), ("bar",), area="(area(3600000001);)->.sp;")
    assert "(area(3600000001);)->.sp;" in q2 and 'area["name"' not in q2


def _elemento(i):
    return {"type": "node", "id": i, "lat": -23.5, "lon": -46.6, "tags": {"name": f"Bar {i}", "amenity": "bar"}}


def test_coletar_com_celulas_informa_as_concluidas_e_as_que_falharam(monkeypatch):
    monkeypatch.setattr(osm.time, "sleep", lambda s: None)
    celulas = [(-23.6, -46.7, -23.575, -46.675), (-23.575, -46.7, -23.55, -46.675), (-23.55, -46.7, -23.525, -46.675)]

    def post(q):
        if "-23.575,-46.7,-23.55" in q:
            raise RuntimeError("Overpass fora do ar")
        return {"elements": [_elemento(int(abs(float(re.search(r"\((-?[\d.]+),", q).group(1))) * 1000))]}
    feitas, ruins = [], []
    regs = osm.coletar(celulas=celulas, area="(area(3600000001);)->.sp;", post=post, concluidas=feitas, falhas=ruins)
    assert sorted(feitas) == [1, 3] and ruins == [2] and len(regs) == 2


def test_coletar_para_de_abrir_quadrante_novo_quando_o_tempo_acaba(monkeypatch):
    monkeypatch.setattr(osm.time, "sleep", lambda s: None)
    hora = iter(range(0, 1000, 100))                           # cada leitura do relógio avança 100 s
    feitas, ruins, vistos = [], [], []
    post = lambda q: vistos.append(q) or {"elements": []}
    osm.coletar(celulas=[(0, 0, 1, 1)] * 5, post=post, concluidas=feitas, falhas=ruins, max_segundos=250, relogio=lambda: next(hora))
    assert feitas == [1, 2] and not ruins and len(vistos) == 2        # 3, 4 e 5 ficam pendentes: nem feitas nem falhas


def test_coletar_sem_argumentos_novos_segue_a_grade_antiga(monkeypatch):
    monkeypatch.setattr(osm.time, "sleep", lambda s: None)
    qs = []
    osm.coletar(linhas=2, colunas=2, post=lambda q: qs.append(q) or {"elements": []})
    assert len(qs) == 4 and all('area["name"="São Paulo"]' in q for q in qs)


# ---------------------------------------------------------------- coletar.coletar_osm (orquestração com cursor)
def test_coletar_osm_legado_sem_blocos(monkeypatch):
    import coletar
    monkeypatch.setattr(osm.time, "sleep", lambda s: None)
    qs = []
    regs, ruins, resumo = coletar.coletar_osm(None, cfg=escala.interpretar({}), post=lambda q: qs.append(q) or {"elements": []})
    assert resumo is None and ruins == [] and len(qs) == 16


def test_coletar_osm_em_grade_em_duas_execucoes(monkeypatch, tmp_path):
    import coletar
    monkeypatch.setattr(osm.time, "sleep", lambda s: None)
    cfg = escala.interpretar(cfg_ok(municipios_ibge=[CAPITAL]))
    consultas = []

    def post(q):
        consultas.append(q)
        if "IBGE:GEOCODIGO" in q:
            return {"elements": [_el(298285, CAPITAL, "São Paulo", bb=(-23.60, -46.70, -23.55, -46.65))]}
        return {"elements": [_elemento(len(consultas))]}
    kw = dict(cfg=cfg, post=post, cache=str(tmp_path / "geo.json"), cursor_arq=str(tmp_path / "cursor.json"))
    regs1, ruins1, r1 = coletar.coletar_osm(None, max_celulas=5, **kw)
    assert r1["quadrantes_feitos"] == 5 and r1["quadrantes_total"] >= 9 and r1["proximo"] == 5 and r1["pendentes"] == 0
    por_quadrante = [q for q in consultas if "amenity" in q]
    assert len(por_quadrante) == 5 and all("area(3600298285)" in q for q in por_quadrante)     # área = 3600000000 + relação do OSM
    regs2, ruins2, r2 = coletar.coletar_osm(None, max_celulas=5, **kw)
    assert r2["proximo"] == 10 % r2["quadrantes_total"] or r2["ciclos"] == 1
    gravado = json.load(open(tmp_path / "cursor.json"))
    assert "pendentes" in gravado and gravado["total"] == r1["quadrantes_total"]


# ---------------------------------------------------------------- deduplicação: raio da configuração
def _par(metros):
    L = lambda i, lon: {"id": i, "nome": "Padaria Sol", "lat": -23.55, "lon": lon, "fonte": "osm", "endereco": "", "cep": ""}
    return L(1, -46.6), L(2, -46.6 + metros / 102300)          # 1° de longitude ≈ 102,3 km a -23,5°


def test_dedup_confirma_so_dentro_do_raio_da_configuracao():
    from revisao import dedup
    assert dedup.raio_confirmado() == 35                         # cobertura_config.yml do repositório
    assert dedup.comparar(*_par(30), False)[0] == dedup.CONFIRMADO
    assert dedup.comparar(*_par(45), False)[0] == dedup.POSSIVEL  # entre 35 e 60 m: antes era confirmado, agora vai para revisão


def test_dedup_sem_bloco_escala_mantem_60_m(monkeypatch):
    from revisao import dedup
    monkeypatch.setattr(escala, "carregar", lambda *a, **k: escala.interpretar({}))
    assert dedup.raio_confirmado() == 60
    assert dedup.comparar(*_par(45), False)[0] == dedup.CONFIRMADO


def test_dedup_raio_explicito_tem_prioridade_e_nunca_passa_do_limite_de_comparacao():
    from revisao import dedup
    assert dedup.comparar(*_par(45), False, raio=50)[0] == dedup.CONFIRMADO
    assert dedup.comparar(*_par(190), False, raio=200)[0] == dedup.CONFIRMADO   # raio configurável até 200 m: o corte de 150 m acompanha
    assert dedup.comparar(*_par(300), False, raio=200) is None


# ---------------------------------------------------------------- geo-scanner: blocos por distrito
def test_geoscanner_so_divide_distrito_grande_e_so_com_a_escala_configurada():
    from geoscanner import scanner
    pequeno, grande = (-23.55, -46.65, -23.50, -46.60), (-23.90, -46.90, -23.65, -46.45)
    assert scanner.blocos(pequeno, 0.025) == [pequeno]            # 0,05° cabe num bloco de 0,1°
    assert scanner.blocos(grande, None) == [grande]               # sem passo configurado: consulta única (antigo)
    bl = scanner.blocos(grande, 0.025)
    assert len(bl) == 3 * 5 and all(round(n - s, 6) <= 0.1 and round(e - w, 6) <= 0.1 for s, w, n, e in bl)
    assert min(b[0] for b in bl) == grande[0] and max(b[2] for b in bl) == pytest.approx(grande[2])   # cobre tudo, sem sobra


def test_geoscanner_junta_blocos_sem_repetir_elementos():
    from geoscanner import scanner
    grande = (-23.90, -46.90, -23.65, -46.45)
    pausas, qs = [], []

    def post(q):
        qs.append(q)
        return {"elements": [{"type": "node", "id": 1, "tags": {}}, {"type": "node", "id": len(qs) + 100, "tags": {}}]}
    r = scanner.consultar_blocos(post, grande, ['["amenity"="bar"]'], 0.025, 2, pausas.append)
    assert len(qs) == 15 and len(r["elements"]) == 1 + 15 and len(pausas) == 14


# ---------------------------------------------------------------- endereços (Nominatim) e meta de escala na cobertura
def test_lote_de_enderecos_respeita_o_teto_e_avisa_quando_o_tempo_nao_da():
    import coletar_enderecos as ce
    pend = list(range(30000))
    alvo, nota = ce.planejar_lote(pend, 25000, 150)                  # 150 min a 1,1 s = 8181 consultas
    assert len(alvo) == 25000 and "8181" in nota and "1,1" not in nota and "limite da Nominatim" in nota
    alvo, nota = ce.planejar_lote(pend, 5000, 150)
    assert len(alvo) == 5000 and nota is None
    alvo, nota = ce.planejar_lote(pend, None, 150)                   # sem teto: tudo que está pendente (comportamento antigo), com o aviso
    assert len(alvo) == 30000 and nota


def test_enderecos_nunca_passa_de_330_minutos():
    import coletar_enderecos as ce
    assert ce.MAX_MINUTOS == 330


def test_progresso_da_meta_de_escala_conta_so_o_que_existe():
    from cobertura import execucao
    e = escala.carregar()
    p = execucao.progresso_escala(e, 19166, 15000)
    assert p["faltam_para_minima"] == 80000 - 19166 and not p["atingiu_minima"] and not p["atingiu_alvo"]
    assert p["percentual_da_minima"] == 24.0 and p["lugares_publicaveis"] == 15000
    assert execucao.progresso_escala(e, 90000)["atingiu_minima"] and not execucao.progresso_escala(e, 90000)["atingiu_alvo"]
    assert execucao.progresso_escala(e, 150000)["atingiu_alvo"] and execucao.progresso_escala(e, 150000)["faltam_para_alvo"] == 0
    assert execucao.progresso_escala(escala.interpretar({}), 5) is None


def test_workflows_continuam_validos_e_o_cursor_da_receita_e_commitado():
    import yaml
    from pathlib import Path
    base = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    rec = (base / "receita.yml").read_text(encoding="utf-8")
    assert "data/receita_cursor.json" in rec and yaml.safe_load(rec)
    passo = next(s for s in yaml.safe_load(rec)["jobs"]["receita"]["steps"] if s.get("name", "").startswith("Coletar"))
    assert "${{" not in passo["run"] and passo["env"]["LOTE"] == "${{ inputs.lote }}"          # entradas do usuário só por variável de ambiente
    col = yaml.safe_load((base / "coleta.yml").read_text(encoding="utf-8"))
    assert len((col.get("on") or col.get(True))["schedule"]) == 2                  # a segunda-feira completa continua, mais o OSM em grade
    assert yaml.safe_load((base / "enderecos.yml").read_text(encoding="utf-8"))
