"""Ampliação aprovada em 07/12/2026: capital e estado, empresa sem nome fantasia, MEI em endereço comercial e Censo IBGE 2022."""
import gzip
import json
import os
import zipfile

import coletar_receita
from app.sources import ampliacao, receita


def _zip(tmp_path, nome, conteudo, interno="DADOS.CSV", enc="latin-1"):
    p = tmp_path / nome
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(interno, conteudo.encode(enc))
    return str(p)


def est(basico, fantasia="", sit="02", cnae="5611201", num="1000", cep="01310100", mun="7107", logr="AUGUSTA", sec=""):
    c = [basico, "0001", "91", "1", fantasia, sit, "20200101", "00", "", "", "20190315", cnae, sec, "RUA", logr, num, "", "CONSOLACAO", cep, "SP", mun,
         "11", "991234567", "", "", "", "", "dono@exemplo.com", "", ""]
    return ";".join(f'"{x}"' for x in c)


EST = "\n".join([
    est("11111111", "RESTAURANTE DO ZE"),                                   # empresa com nome
    est("22222222", "BAR DA MARIA", cnae="5611204", num="1002"),            # MEI, mora no endereço -> fora
    est("23232323", "BAR DO JOAO", cnae="5611204", num="1004"),             # MEI, endereço só comercial -> entra
    est("24242424", "LANCHES DA ANA", cnae="5611203", num="2000"),          # MEI, IBGE não registra estabelecimento ali -> fora
    est("44444444", "", num="1006"),                                        # empresa sem nome, IBGE descreve "Cantina da Nona" -> entra com esse nome
    est("45454545", "", num="1008"),                                        # empresa sem nome, só moradia no endereço -> fora
    est("46464646", "", cnae="5611204", num="1010"),                        # empresa sem nome, endereço fora do IBGE -> entra com rótulo
    est("47474747", "", num="1012"),                                        # MEI sem nome -> fora (o nome seria a razão social)
    est("48484848", "", num="1014"),                                        # sem nome, natureza desconhecida -> fora
    est("49494949", "SUPERMERCADO BOM", cnae="4711302", sec="5611203", num="1016"),   # supermercado com lanchonete secundária: entra com nome
    est("50505050", "", cnae="4711302", sec="5611203", num="1018"),         # sem nome com CNAE só secundário -> fora
    est("55555555", "BAR FECHADO", sit="08", num="1020"),                   # baixado -> não listado, mas a situação é guardada
    est("66666666", "PIZZARIA DE CAMPINAS", num="50", cep="13010000", mun="6291", logr="BARAO DE JAGUARA"),   # estado
    est("67676767", "", cep="13010000", mun="6291", num="60"),              # estado, empresa sem nome
    est("77777777", "LOJA DE ROUPAS", cnae="4781400"),                      # outro ramo -> fora
    est("78787878", "PIZZARIA DO RIO", mun="6001").replace('"SP"', '"RJ"'),                     # outro estado -> fora
]) + "\n"
NATUREZA = {"11111111": "2062", "22222222": "2135", "23232323": "2135", "24242424": "2135", "44444444": "2062", "45454545": "2062",
            "46464646": "2062", "47474747": "2135", "49494949": "2062", "50505050": "2062", "55555555": "2062", "66666666": "2062", "67676767": "2062"}
EMP = "\n".join(f'"{b}";"EMPRESA {b} LTDA";"{n}";"49";"1,00";"01";""' for b, n in NATUREZA.items()) + "\n"
SIMPLES = '"23232323";"S";"20200101";"00000000";"S";"20200101";"00000000"\n'
CAB = ("COD_UNICO_ENDERECO;COD_UF;COD_MUNICIPIO;CEP;DSC_LOCALIDADE;NOM_TIPO_SEGLOGR;NOM_TITULO_SEGLOGR;NOM_SEGLOGR;NUM_ENDERECO;"
       "LATITUDE;LONGITUDE;COD_ESPECIE;DSC_ESTABELECIMENTO\n")


def cn(cep, n, esp, desc="", mun="3550308", lat="-23.553", lon="-46.650", rua="AUGUSTA"):
    return f"1;35;{mun};{cep};BELA VISTA;RUA;;{rua};{n};{lat};{lon};{esp};{desc}"


CNEFE = CAB + "\n".join([
    cn("01310100", 1000, 6, "Restaurante do Zé"),
    cn("01310100", 1002, 1), cn("01310100", 1002, 6, "Bar da Maria"),
    cn("01310100", 1004, 6, "Bar do João"),                                 # Receita já tem (MEI comercial): o IBGE não duplica
    cn("01310100", 1006, 6, "Cantina da Nona", lat="-23.5532"),
    cn("01310100", 1008, 1),
    cn("01310100", 1016, 6, "Supermercado Bom"),
    cn("01310200", 50, 6, "Bar do Chico", lat="-23.560", lon="-46.660"),    # Censo 2022: sem CNPJ no endereço -> entra (fonte ibge)
    cn("01310200", 52, 6, "BAR", lat="-23.561", lon="-46.661"),             # Censo: nome só genérico
    cn("01310200", 54, 6, "Lanchonete da Tia", lat="-23.562"), cn("01310200", 54, 1),   # Censo em endereço com moradia -> fora
    cn("01310200", 56, 6, "Distribuidora de Bebidas"),                      # não é comida
    cn("01310200", 58, 1, "Bar"),                                           # domicílio: descrição ignorada
    cn("01310200", 0, 6, "Bar sem número"),                                 # sem número: não dá para conferir moradia -> fora
    cn("01310100", 1000, 6, "Bar", mun="3509502", lat="-22.9", lon="-47.0"),   # CEP da capital com município errado: ignorado
    cn("13010000", 50, 6, "Pizzaria de Campinas", mun="3509502", lat="-22.905", lon="-47.060", rua="BARAO DE JAGUARA"),
    cn("13010000", 60, 6, "Doceria Vovó Lu", mun="3509502", lat="-22.906", lon="-47.061"),
    cn("13010000", 70, 6, "Pastelaria do Japa", mun="3509502", lat="-22.907", lon="-47.062"),
]) + "\n"
MUNICIPIOS = '"7107";"SAO PAULO"\n"6291";"CAMPINAS"\n'
IBGE_MUN = [{"id": 3550308, "nome": "São Paulo"}, {"id": 3509502, "nome": "Campinas"}]


def _rodar(tmp_path, osm=None):
    return coletar_receita.processar([_zip(tmp_path, "est.zip", EST)], [_zip(tmp_path, "emp.zip", EMP)], _zip(tmp_path, "simples.zip", SIMPLES),
                                     _zip(tmp_path, "cnefe.zip", CNEFE, "35_SP.csv", "utf-8"), _zip(tmp_path, "mun.zip", MUNICIPIOS), IBGE_MUN, osm)


def _por_nome(regs):
    return {r["nome"]: r for r in regs}


def test_regras_de_inclusao_na_capital(tmp_path):
    saida, st = _rodar(tmp_path)
    cap = _por_nome(saida["receita"]["capital"])
    assert set(cap) == {"Restaurante do Ze", "Bar do Joao", "Cantina da Nona", "Bar (sem nome comercial registrado)", "Supermercado Bom"}
    assert cap["Restaurante do Ze"]["extra"]["categoria"] == "empresa_com_nome"
    assert cap["Bar do Joao"]["extra"]["categoria"] == "mei_endereco_comercial"
    cantina = cap["Cantina da Nona"]["extra"]
    assert cantina["categoria"] == "empresa_sem_nome" and cantina["nome_origem"] == "descricao_ibge_2022"
    rot = cap["Bar (sem nome comercial registrado)"]
    assert rot["extra"]["sem_nome_comercial"] is True and rot["extra"]["coordenada_aproximada"] is True and rot["tipo"] == "bar"
    assert cap["Supermercado Bom"]["extra"]["cnae_origem"] == "secundario"
    s = st["capital"]
    assert (s["empresa_com_nome"], s["mei_endereco_comercial"], s["empresa_sem_nome"], s["empresa_sem_nome_com_nome_do_ibge"]) == (2, 1, 2, 1)
    gravados = saida["receita"]["capital"]
    assert s["empresa_sem_nome_com_nome_do_ibge"] == sum(1 for r in gravados if r["extra"].get("nome_origem") == "descricao_ibge_2022")
    assert (s["mei_com_moradia_no_endereco"], s["mei_endereco_nao_achado_no_ibge"], s["mei_sem_nome"]) == (1, 1, 1)
    assert (s["sem_nome_endereco_residencial"], s["sem_nome_natureza_desconhecida"]) == (1, 1)
    # universo comparável às estatísticas públicas: ativos com CNAE principal 5611 (o supermercado e a loja não contam)
    assert (s["ativos_5611"], s["ativos_5611_sem_nome"]) == (9, 5)


def test_coordenada_ignora_cep_com_municipio_errado(tmp_path):
    saida, _ = _rodar(tmp_path)
    r = _por_nome(saida["receita"]["capital"])["Restaurante do Ze"]
    assert (r["lat"], r["lon"]) == (-23.553, -46.65) and r["extra"]["coordenada_aproximada"] is False


def test_estado_fica_separado_com_nome_do_municipio(tmp_path):
    saida, st = _rodar(tmp_path)
    est_ = _por_nome(saida["receita"]["estado"])
    assert set(est_) == {"Pizzaria de Campinas", "Doceria Vovó Lu"}
    assert est_["Pizzaria de Campinas"]["extra"]["municipio"] == "Campinas" and est_["Pizzaria de Campinas"]["extra"]["cod_ibge"] == "3509502"
    assert est_["Doceria Vovó Lu"]["extra"]["nome_origem"] == "descricao_ibge_2022"          # o acento do IBGE é mantido
    assert {r["nome"] for r in saida["ibge"]["estado"]} == {"Pastelaria do Japa"}
    assert st["estado"]["empresa_com_nome"] == 1 and st["estado"]["ativos_5611"] == 2
    assert all("Rio" not in r["nome"] for e in ("capital", "estado") for r in saida["receita"][e])     # outro estado: fora


def test_censo_ibge_entra_sem_duplicar_e_com_confianca_menor(tmp_path):
    saida, st = _rodar(tmp_path)
    ib = _por_nome(saida["ibge"]["capital"])
    assert set(ib) == {"Bar do Chico", "Bar"}
    assert ib["Bar do Chico"]["fonte"] == "ibge" and ib["Bar do Chico"]["extra"]["observado_em"] == "2022"
    assert ib["Bar"]["extra"]["nome_generico"] is True and "nome_generico" not in ib["Bar do Chico"]["extra"]
    s = st["capital"]
    assert s["ibge_ja_na_receita"] >= 3 and s["ibge_endereco_com_moradia"] == 1 and s["ibge_listados"] == 2
    assert ib["Bar do Chico"]["endereco"] == "Rua Augusta, 50" and ib["Bar do Chico"]["cep"] == "01310-200"


def test_censo_ibge_nao_repete_o_que_o_osm_ja_tem(tmp_path):
    osm = [{"fonte": "osm", "fonte_id": "node/9", "nome": "Bar do Chico", "lat": -23.56001, "lon": -46.66001, "cep": ""}]
    saida, st = _rodar(tmp_path, osm)
    assert {r["nome"] for r in saida["ibge"]["capital"]} == {"Bar"} and st["capital"]["ibge_ja_no_osm"] == 1
    assert st["capital"]["ibge_nome_generico"] == 1 and st["capital"]["ibge_listados"] == 1      # contagens do que ficou


def test_nada_de_dado_pessoal_nas_saidas(tmp_path):
    saida, st = _rodar(tmp_path)
    blob = json.dumps(saida["receita"]) + json.dumps(saida["ibge"]) + json.dumps(st)
    for proibido in ("11111111", "23232323", "47474747", "EMPRESA 1", "EMPRESA 2", "LTDA", "dono@exemplo.com", "991234567", "Bar da Maria", "Lanches da Ana", "cnpj"):
        assert proibido.lower() not in blob.lower(), proibido
    for e in ("capital", "estado"):
        receita.validar_privacidade(saida["receita"][e] + saida["ibge"][e])


def test_gravar_saidas_incremental_resumo_e_encerrados(tmp_path, monkeypatch):
    saida, st = _rodar(tmp_path)
    raiz = tmp_path / "repo"
    (raiz / "data").mkdir(parents=True)
    fechado = receita.fid_de("01310100", "1020", "BAR FECHADO")
    antigo = {"fonte": "receita", "fonte_id": fechado, "nome": "Bar Fechado", "extra": {}}
    with gzip.open(raiz / "data" / "lugares_receita.json.gz", "wt", encoding="utf-8") as f:
        json.dump([antigo], f)
    monkeypatch.setenv("TURIZ_DADOS", str(raiz / "data"))
    coletar_receita.gravar_saidas(saida, st, "2026-11", str(raiz))
    for arq in coletar_receita.ARQ.values():
        assert os.path.exists(raiz / arq), arq
    with gzip.open(raiz / "data" / "lugares_receita.json.gz", "rt", encoding="utf-8") as f:
        cap = {r["fonte_id"]: r for r in json.load(f)}
    assert cap[fechado]["extra"]["ativo"] is False and cap[fechado]["extra"]["situacao_receita"] == "baixada"   # guardado, nunca apagado
    res = json.load(open(raiz / "data" / "estado" / "resumo.json", encoding="utf-8"))
    assert res["por_municipio"]["Campinas"] == {"total": 3, "receita": 2, "ibge": 1, "sem_nome": 0}
    assert res["por_municipio"]["São Paulo"]["total"] == 7 and res["por_municipio"]["São Paulo"]["sem_nome"] == 1
    funil = json.load(open(raiz / "data" / "receita_funil.json", encoding="utf-8"))
    assert funil["contagens"]["capital"]["mei_endereco_comercial"] == 1
    texto = open(raiz / "data" / "receita_resumo.md", encoding="utf-8").read()
    assert "Capital" in texto and "Demais municípios" in texto and "Bar do Chico" not in texto and "11111111" not in texto


def test_nomes_dos_municipios_sem_api_do_ibge_usa_os_da_receita():
    muns, por_ibge = ampliacao.nomes_municipios({"6291": "CAMPINAS", "7107": "SAO PAULO"}, [])
    assert muns["6291"] == {"nome": "Campinas", "cod_ibge": ""} and muns["7107"]["nome"] == "Sao Paulo"
    muns, _ = ampliacao.nomes_municipios({"6291": "CAMPINAS", "1234": "SANTA BARBARA D'OESTE"},
                                         [{"id": 3509502, "nome": "Campinas"}, {"id": 3545803, "nome": "Santa Bárbara d'Oeste"}])
    assert muns["1234"] == {"nome": "Santa Bárbara d'Oeste", "cod_ibge": "3545803"}


def test_descricoes_do_ibge():
    assert ampliacao.comida("Bar e Lanchonete do Zé") == "BAR E LANCHONETE DO ZE"
    assert ampliacao.comida("Distribuidora de bebidas") is None and ampliacao.comida("Barbearia") is None and ampliacao.comida("") is None
    assert ampliacao.generica("BAR E LANCHONETE") and not ampliacao.generica("BAR DO ZE")
    assert ampliacao.tipo_da_descricao("BAR DO ZE") == ("bar", "") and ampliacao.tipo_da_descricao("PIZZARIA BELLA") == ("restaurante", "Pizzaria")


def test_app_recebe_so_nomes_reais_e_respeita_o_limite_de_tamanho(tmp_path, monkeypatch):
    monkeypatch.setenv("TURIZ_SO_COM_FOTO", "0")     # aqui o assunto são as outras regras; a de foto tem teste próprio
    import re
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "frontend"))
    import build_api_all
    d = tmp_path / "data"
    (d / "omnidata").mkdir(parents=True)
    base = {"tipo": "bar", "lat": -23.5, "lon": -46.6}
    ls = [{"id": 1, "fonte": "osm", "fonte_id": "node/1", "nome": "Bar OSM", **base},
          {"id": 2, "fonte": "receita", "fonte_id": "a1", "nome": "Bar Antigo", **base, "extra": {"categoria": "empresa_com_nome"}},
          {"id": 3, "fonte": "receita", "fonte_id": "a2", "nome": "Bar do Joao", **base, "extra": {"categoria": "mei_endereco_comercial"}},
          {"id": 4, "fonte": "receita", "fonte_id": "a3", "nome": "Cantina da Nona", **base, "extra": {"categoria": "empresa_sem_nome", "coordenada_aproximada": True}},
          {"id": 5, "fonte": "receita", "fonte_id": "a4", "nome": "Bar (sem nome comercial registrado)", **base, "extra": {"categoria": "empresa_sem_nome", "sem_nome_comercial": True}},
          {"id": 6, "fonte": "ibge", "fonte_id": "i1", "nome": "Bar do Chico", **base, "extra": {"categoria": "ibge_censo_2022"}},
          {"id": 7, "fonte": "receita", "fonte_id": "a5", "nome": "Mercado Bom", **base, "extra": {"categoria": "empresa_com_nome", "cnae": "5611203", "cnae_origem": "secundario"}},
          {"id": 8, "fonte": "receita", "fonte_id": "a6", "nome": "Padaria Pao", **base, "extra": {"categoria": "empresa_com_nome", "cnae": "4721102"}}]
    (d / "lugares.json").write_text(json.dumps(ls))
    for n in ("imagens", "redes_sociais", "cardapios", "eventos"):
        (d / f"{n}.json").write_text("[]")
    with gzip.open(d / "eventos_v2.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"locais": [], "categorias": [], "fontes": [], "artistas": [], "eventos": []}, f)
    html = tmp_path / "t.html"
    html.write_text("<html><!--API-DATA--><!--/API-DATA--></html>")
    build_api_all.main(str(d), str(html))
    nomes = lambda: [r[2] for r in json.loads(re.search(r'id="api-lugares">(.*?)</script>', html.read_text(), re.S).group(1))]
    # o que o app já tinha primeiro; depois a fila das inclusões novas: 5611 (exata antes de aproximada), outros CNAEs, CNAE secundário
    assert nomes() == ["Bar OSM", "Bar Antigo", "Bar do Joao", "Cantina da Nona", "Padaria Pao", "Mercado Bom"]
    # página grande demais: saem só as inclusões novas, a de posição aproximada primeiro
    rows = [["x", 1, "Bar OSM"], ["r", 1, "Bar Antigo"]]
    rows2 = [["r2", 1, "Bar do Joao", "", 0, 0, "", "", "", "", "", 1, 0], ["r3", 1, "Cantina da Nona", "", 0, 0, "", "", "", "", "", 1, 1]]
    tam = len(html.read_text().encode("utf-8"))
    assert build_api_all.caber(str(html), rows, rows2, limite=tam - 10) == 1 and nomes() == ["Bar OSM", "Bar Antigo", "Bar do Joao"]
    assert build_api_all.caber(str(html), rows, rows2, limite=10 ** 9) == 0


def test_exportar_lugares_um_por_linha_e_json_valido(tmp_path, monkeypatch):
    import coletar
    from app.db import Base, SessionLocal, engine
    from app.models import Lugar
    Base.metadata.create_all(engine)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    with SessionLocal() as db:
        db.query(Lugar).filter(Lugar.fonte == "teste_export").delete()
        db.add_all([Lugar(fonte="teste_export", fonte_id=f"x{i}", tipo="bar", nome=f"Bar {i}", lat=-23.5, lon=-46.6, extra={"categoria": "ibge_censo_2022"}) for i in range(3)])
        db.commit()
        coletar.exportar(db)
        db.query(Lugar).filter(Lugar.fonte == "teste_export").delete()
        db.commit()
    txt = (tmp_path / "data" / "lugares.json").read_text(encoding="utf-8")
    regs = json.loads(txt)
    meus = [r for r in regs if r["fonte"] == "teste_export"]
    assert [r["nome"] for r in meus] == ["Bar 0", "Bar 1", "Bar 2"] and meus[0]["extra"] == {"categoria": "ibge_censo_2022"}
    assert txt.count("\n") == len(regs) + 2                     # "[", um registro por linha, "]"
