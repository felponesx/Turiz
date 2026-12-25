import gzip
import json

import exportar_front as E
from app.sources.geocoder_rapido import GeocoderRapido


def L(fonte, fid, nome, lat, lng, **kw):
    return {"id": 1, "fonte": fonte, "fonte_id": fid, "tipo": kw.pop("tipo", "restaurante"), "nome": nome, "lat": lat, "lon": lng, "extra": kw.pop("extra", {}), **kw}


def test_classifica_e_filtra_caixa_e_exclusoes():
    brutos = [L("osm", "a", "Bar do Zé", -23.55, -46.65, telefone="1", tipo="bar"),
              L("receita", "b", "Pizzaria Bella", -23.56, -46.66),
              L("receita", "c", "Longe", -22.0, -47.0),                                               # fora da Grande SP
              L("ibge", "d", "Bar do Chico", -23.57, -46.67),                                           # Censo: não entra
              L("receita", "e", "Bar (sem nome comercial registrado)", -23.58, -46.68, extra={"sem_nome_comercial": True}),
              L("receita", "f", "Fechado", -23.59, -46.69, extra={"ativo": False}),
              L("receita", "g", "Café Novo", -23.60, -46.70, extra={"cnae": "5611203"}, culinaria="Lanchonete")]
    regs, fotos = E.consolidar(brutos, {})
    assert sorted(r[2] for r in regs) == ["Bar do Zé", "Café Novo", "Pizzaria Bella"]
    por = {r[2]: r for r in regs}
    assert por["Pizzaria Bella"][3].endswith("|pizzaria") and por["Pizzaria Bella"][1] == 0
    assert por["Bar do Zé"][1] == 1 and len(por["Bar do Zé"]) == 13 and fotos == {}


def test_dedup_a_35m_mescla_campos_e_mantem_id_estavel():
    a = L("osm", "a", "Bar do Zé", -23.55000, -46.65000)
    b = L("receita", "b", "BAR DO ZE", -23.55010, -46.65000, endereco="Rua A, 1", site="https://x.com")   # ~11 m
    c = L("receita", "c", "Bar do Zé", -23.55100, -46.65000)                                                # ~111 m: outro lugar
    regs, _ = E.consolidar([a, b, c], {})
    assert len(regs) == 2
    fundido = next(r for r in regs if abs(r[4] + 23.55) < 0.0005)
    assert fundido[6] == "Rua A, 1" and fundido[10] == "https://x.com"
    assert E.consolidar([c, b, a], {})[0] == regs                                                          # ordem de entrada não muda a saída


def test_foto_real_so_de_imagem_aprovada_e_baixada(tmp_path):
    d = tmp_path / "data"
    (d / "fotos").mkdir(parents=True)
    (d / "imagens.json").write_text(json.dumps([{"id": 1, "lugar_fonte": "osm", "lugar_fonte_id": "a", "status": "aprovada"},
                                                {"id": 2, "lugar_fonte": "osm", "lugar_fonte_id": "b", "status": "pendente"},
                                                {"id": 3, "lugar_fonte": "osm", "lugar_fonte_id": "c", "status": "aprovada"}]))
    (d / "fotos" / "indice.json").write_text(json.dumps({"1": {"arquivo": "1.jpg"}, "2": {"arquivo": "2.jpg"}}))   # a 3 nunca foi baixada
    assert E.carregar_fotos_reais(d) == {("osm", "a"): "1.jpg"}


def test_foto_real_confere_a_url_quando_os_ids_das_imagens_mudam(tmp_path):
    # imagens.json foi exportado de novo e os ids mudaram: o id 1 agora é de outro lugar. A foto baixada segue a URL, não o id.
    d = tmp_path / "data"
    (d / "fotos").mkdir(parents=True)
    (d / "imagens.json").write_text(json.dumps([{"id": 1, "lugar_fonte": "osm", "lugar_fonte_id": "b", "status": "aprovada", "url": "http://b.com/f.jpg"},
                                                {"id": 7, "lugar_fonte": "osm", "lugar_fonte_id": "a", "status": "aprovada", "url": "https://a.com/x y.jpg"}]))
    (d / "fotos" / "indice.json").write_text(json.dumps({"1": {"arquivo": "a.jpg", "url": "https://a.com/x%20y.jpg"},
                                                         "9": {"arquivo": "b.jpg", "url": "https://b.com/f.jpg"}}))
    assert E.carregar_fotos_reais(d) == {("osm", "a"): "a.jpg", ("osm", "b"): "b.jpg"}


def test_exportar_gera_arquivos_deterministicos(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    (d / "lugares.json").write_text(json.dumps([L("osm", "a", "Bar do Zé", -23.55, -46.65), L("receita", "b", "Padaria Pão", -23.56, -46.66, culinaria="Padaria")]))
    m1 = E.exportar(d)
    gz1 = (d / "lugares_front.json.gz").read_bytes()
    m2 = E.exportar(d)
    assert m1 == m2 and gz1 == (d / "lugares_front.json.gz").read_bytes() and m1["total"] == 2 and len(m1["versao"]) == 12
    assert json.loads(gzip.decompress(gz1)) == json.loads((d / "lugares_front.json").read_text())


def test_geocoder_rapido_sem_csv_nao_inventa_e_com_csv_desloca_pouco(tmp_path):
    assert GeocoderRapido(tmp_path / "nao_existe.csv").resolver("01310-100", "10") is None
    csv = tmp_path / "ceps.csv"
    csv.write_text("cep,lat,lng,bairro\n01310100,-23.5600,-46.6500,Bela Vista\n")
    g = GeocoderRapido(csv)
    r1, r2 = g.resolver("01310100", "10"), g.resolver("01310-100", "12")
    assert r1[2] == "Bela Vista" and r1 != r2 and g.resolver("01310100", "10") == r1                       # determinístico, números diferentes não empilham
    assert abs(r1[0] + 23.56) <= 0.00012 and abs(r1[1] + 46.65) <= 0.00012
    assert g.resolver("01310999", "1") is not None and g.resolver("99999999", "1") is None                  # cai no prefixo de 5 dígitos


def test_site_com_14_digitos_no_caminho_nao_vai_para_o_front():
    a = L("osm", "a", "Bar do Zé", -23.55, -46.65, site="https://lojalocal.com/amstel/08691819000154")
    b = L("osm", "b", "Bar do Zé", -23.55001, -46.65, site="https://lojalocal.com/x/08691819000154")
    c = L("osm", "c", "Padaria Pão", -23.56, -46.66, site="https://padaria.com.br/menu")
    regs, _ = E.consolidar([a, b, c], {})
    assert [r[10] for r in sorted(regs, key=lambda r: r[2])] == ["", "https://padaria.com.br/menu"]


def test_escopo_estado_e_censo_marcado_com_score_zero():
    brutos = [L("osm", "a", "Bar do Zé", -23.55, -46.65),
              L("receita", "b", "Pizzaria Interior", -21.20, -47.80),                                        # Ribeirão Preto: só no escopo estado
              L("ibge", "c", "Cantina da Nona", -23.60, -46.70, extra={"categoria": "ibge_censo_2022"}),
              L("ibge", "d", "Bar", -23.61, -46.71, extra={"categoria": "ibge_censo_2022", "nome_generico": True}),
              L("ibge", "e", "Bar do Zé", -23.55001, -46.65, extra={"categoria": "ibge_censo_2022"})]          # mesmo lugar do OSM: funde
    assert [r[2] for r in E.consolidar(brutos, {})[0]] == ["Bar do Zé"]                                     # padrão: Grande SP, sem Censo
    regs, _ = E.consolidar(brutos, {}, caixa=E.CAIXAS["estado"], censo=True)
    por = {r[2]: r for r in regs}
    assert sorted(por) == ["Bar do Zé", "Cantina da Nona", "Pizzaria Interior"]
    assert len(por["Cantina da Nona"]) == 14 and por["Cantina da Nona"][13] == "censo2022" and por["Cantina da Nona"][12] == 0
    assert len(por["Bar do Zé"]) == 13 and len(por["Pizzaria Interior"]) == 13                              # o Censo não marca quem outra fonte confirma
