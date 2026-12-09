"""exportar_front.py: contrato de 13 colunas, id estável, dedup, privacidade e saída determinística."""
import gzip
import json
import re
import sqlite3

import pytest

import exportar_front as ef


def L(i, nome="Padaria Sol", lat=-23.55, lon=-46.65, **kw):
    base = {"id": i, "fonte": "osm", "fonte_id": f"n/{i}", "tipo": "restaurante", "nome": nome, "culinaria": "", "lat": lat, "lon": lon, "endereco": "", "bairro": "", "cep": "",
            "telefone": "", "site": "", "horario": "", "nota": None, "extra": {}}
    base.update(kw)
    return base


@pytest.fixture
def pasta(tmp_path):
    (tmp_path / "fotos_exemplo").mkdir()
    for s in ("bar", "brasileira", "padaria", "pizzaria", "japonesa", "churrasco", "cafeteria", "festa", "lanchonete", "hamburguer"):
        (tmp_path / "fotos_exemplo" / f"{s}-1.jpg").write_bytes(b"x")
    return tmp_path


def gravar(pasta, regs, **extras):
    (pasta / "lugares.json").write_text(json.dumps(regs), encoding="utf-8")
    for nome, conteudo in extras.items():
        (pasta / nome).write_bytes(gzip.compress(json.dumps(conteudo).encode()) if nome.endswith(".gz") else json.dumps(conteudo).encode())


def saida(pasta):
    return json.loads((pasta / "lugares_front.json").read_text(encoding="utf-8")), json.loads((pasta / "front_manifest.json").read_text(encoding="utf-8"))


def metros_em_lon(m):
    return m / 101800.0


def test_contrato_de_13_colunas_e_arquivos(pasta):
    gravar(pasta, [L(7, "Bar do Zé", tipo="bar", endereco="Rua A, 10", bairro="Centro", horario="Mo-Su 10:00-22:00", telefone="1199999", site="https://x.com")])
    m = ef.exportar(pasta)
    linhas, man = saida(pasta)
    assert len(linhas) == 1 and len(linhas[0]) == 13
    assert linhas[0] == [7, 1, "Bar do Zé", "Bar|bar", -23.55, -46.65, "Rua A, 10", "Centro", "Mo-Su 10:00-22:00", "1199999", "https://x.com", 0, 4]
    assert man["total"] == 1 and man["bares"] == 1 and man["restaurantes"] == 0 and man["schema"] == "posicional-13" and len(man["colunas"]) == 13
    assert json.loads(gzip.decompress((pasta / "lugares_front.json.gz").read_bytes())) == linhas
    assert man["versao"] == m["versao"] and re.fullmatch(r"[0-9a-f]{12}", man["versao"])


def test_id_e_o_do_banco_e_nao_muda_com_a_ordem_nem_com_a_ordenacao(pasta):
    regs = [L(101, "Sem foto A", lat=-23.50), L(205, "Com foto B", lat=-23.51), L(333, "Sem foto C", lat=-23.52)]
    (pasta / "fotos").mkdir()
    (pasta / "fotos" / "205.jpg").write_bytes(b"x")
    (pasta / "fotos" / "indice.json").write_text(json.dumps({"205": {"arquivo": "205.jpg"}, "999": {"arquivo": "999.jpg"}}), encoding="utf-8")   # 999 não tem arquivo
    gravar(pasta, regs)
    ef.exportar(pasta)
    a, _ = saida(pasta)
    gravar(pasta, list(reversed(regs)))
    ef.exportar(pasta)
    b, _ = saida(pasta)
    assert a == b and [r[0] for r in a] == [205, 101, 333]                    # com foto primeiro; ids originais, não 1,2,3
    assert [r[11] for r in a] == [1, 0, 0]


def test_filtros_regiao_nome_e_revisor(pasta):
    regs = [L(1, "Ok"), L(2, "Longe", lat=-22.0), L(3, "", lat=-23.56), L(4, "Duplicado confirmado", lat=-23.57), L(5, "Sem coordenada", lat=None), L(6, "Coord ruim", lat="x")]
    gravar(pasta, regs, **{"revisao.json.gz": {"lugares": [{"id": 4, "p": False}, {"id": 1, "p": True}]}})
    m = ef.exportar(pasta)
    linhas, _ = saida(pasta)
    assert [r[0] for r in linhas] == [1]
    assert m["ocultos_pela_revisao"] == 1 and m["descartados_sem_nome_ou_fora_da_regiao"] == 4


def test_dedup_mescla_dentro_do_raio_e_completa_so_o_que_falta(pasta):
    a = L(1, "Padaria Sol", fonte="receita", endereco="Rua A, 10", lon=-46.65)
    b = L(2, "padaria sol", fonte="osm", telefone="11 5555", site="https://s.com", horario="Mo-Su 07:00-20:00", lon=-46.65 + metros_em_lon(20))
    longe = L(3, "Padaria Sol", lon=-46.65 + metros_em_lon(60), endereco="Rua B, 5")
    gravar(pasta, [a, b, longe])
    m = ef.exportar(pasta)
    linhas, _ = saida(pasta)
    assert m["duplicados_mesclados"] == 1 and sorted(r[0] for r in linhas) == [1, 3] or sorted(r[0] for r in linhas) == [2, 3]
    ficou = next(r for r in linhas if r[0] in (1, 2))
    assert ficou[9] == "11 5555" and ficou[10] == "https://s.com" and ficou[8] and ficou[6] == "Rua A, 10"          # um completou o outro
    assert ficou[0] == 2                                                                                           # OSM vence a Receita (fonte preferida)


def test_dedup_nunca_une_unidades_nem_pontos_aproximados_sem_endereco_em_comum(pasta):
    unidades = [L(1, "Padaria Sol", endereco="Rua A, 10"), L(2, "Padaria Sol", endereco="Rua A, 500", lon=-46.65 + metros_em_lon(10))]
    aprox = [L(3, "Cantina Bella", lat=-23.60, extra={"coordenada_aproximada": True}, cep="01310100"),
             L(4, "Cantina Bella", lat=-23.60, extra={"coordenada_aproximada": True}, cep="01310200")]               # mesmo ponto, CEPs diferentes
    gravar(pasta, unidades + aprox)
    m = ef.exportar(pasta)
    assert m.get("duplicados_mesclados", 0) == 0 and m["total"] == 4 and m["coordenadas_aproximadas"] == 2


def test_dedup_mantem_o_registro_que_tem_a_foto(pasta):
    (pasta / "fotos").mkdir()
    (pasta / "fotos" / "9.jpg").write_bytes(b"x")
    (pasta / "fotos" / "indice.json").write_text(json.dumps({"9": {"arquivo": "9.jpg"}}), encoding="utf-8")
    gravar(pasta, [L(1, "Cafe Lua", fonte="google"), L(9, "Cafe Lua", fonte="receita", lon=-46.65 + metros_em_lon(5))])
    ef.exportar(pasta)
    linhas, _ = saida(pasta)
    assert [(r[0], r[11]) for r in linhas] == [(9, 1)]                        # a foto é por id: o id da foto não pode sumir


def test_raio_vem_da_configuracao(pasta, monkeypatch):
    gravar(pasta, [L(1, "Bar X", tipo="bar"), L(2, "Bar X", tipo="bar", lon=-46.65 + metros_em_lon(45))])
    assert ef.raio_dedup() == 35.0 and ef.exportar(pasta)["total"] == 2        # 45 m > 35 m
    monkeypatch.setattr(ef, "raio_dedup", lambda: 60.0)
    assert ef.exportar(pasta)["total"] == 1


@pytest.mark.parametrize("nome, cul, tipo, esperado", [
    ("Sem pista", "", "restaurante", ("Restaurante", "brasileira")),                        # sem culinária conhecida: não afirma "Brasileira"
    ("Sem pista", "", "bar", ("Bar", "bar")),
    ("Capão Redondo Lanches", "", "restaurante", ("Lanchonete", "lanchonete")),             # "pao" no meio de "capao" não vira padaria
    ("Public House", "", "restaurante", ("Restaurante", "brasileira")),                      # "pub" não casa com "public"
    ("Boteco da Barra", "", "bar", ("Bar", "bar")),
    ("Pão Quente", "", "restaurante", ("Padaria", "padaria")),
    ("Casa do Sushi", "japanese", "restaurante", ("Japonesa", "japonesa")),
    ("X Burger", "burger", "restaurante", ("Hambúrguer", "hamburguer")),
    ("Algum Lugar", "peruvian", "restaurante", ("Peruana", "brasileira")),
    ("Pipe | Bar", "", "bar", ("Bar", "bar")),
])
def test_classificacao_honesta(pasta, nome, cul, tipo, esperado):
    _, rotulo, slug = ef.classificar_local(nome, cul, "", tipo, ef.slugs_de_foto(pasta))
    assert (rotulo, slug) == esperado and "|" not in rotulo


def test_slug_sem_foto_ilustrativa_cai_no_generico(pasta):
    (pasta / "fotos_exemplo" / "pizzaria-1.jpg").unlink()
    assert ef.classificar_local("Pizzaria Z", "", "", "restaurante", ef.slugs_de_foto(pasta))[2] == "brasileira"


def test_tipo_do_cadastro_manda_e_cnae_so_vale_sem_tipo(pasta):
    assert ef.classificar_local("Nada", "", "5611204", "restaurante")[0] == 0
    assert ef.classificar_local("Nada", "", "5611204", "")[0] == 1
    assert ef.classificar_local("Boate Z", "", "", "bar")[0] == 1


def test_saida_deterministica_e_so_muda_quando_os_dados_mudam(pasta):
    gravar(pasta, [L(1, "A"), L(2, "B", lat=-23.6)])
    v1 = ef.exportar(pasta)["versao"]
    bytes1 = [(pasta / n).read_bytes() for n in ef.NOMES_SAIDA]
    assert ef.exportar(pasta)["versao"] == v1 and bytes1 == [(pasta / n).read_bytes() for n in ef.NOMES_SAIDA]      # nenhum byte muda (gzip mtime=0)
    gravar(pasta, [L(1, "A"), L(2, "B", lat=-23.6), L(3, "C", lat=-23.7)])
    assert ef.exportar(pasta)["versao"] != v1


def test_so_le_a_tabela_lugares_e_nenhuma_outra(pasta, tmp_path):
    db = tmp_path / "x.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE lugares (id INTEGER, fonte TEXT, fonte_id TEXT, tipo TEXT, nome TEXT, culinaria TEXT, lat REAL, lon REAL, endereco TEXT, bairro TEXT, cep TEXT, telefone TEXT, site TEXT, horario TEXT, extra TEXT)")
    con.execute("INSERT INTO lugares VALUES (1,'osm','n/1','bar','Bar Real','',-23.5,-46.6,'','','','','','','{}')")
    con.execute("CREATE TABLE empresas (id INTEGER, nome TEXT, lat REAL, lon REAL, cnpj TEXT)")
    con.execute("INSERT INTO empresas VALUES (1,'SEGREDO LTDA',-23.5,-46.61,'12345678000195')")
    con.commit()
    con.close()
    ef.exportar(pasta, str(db))
    bruto = (pasta / "lugares_front.json").read_text(encoding="utf-8")
    assert "Bar Real" in bruto and "SEGREDO" not in bruto and "12345678000195" not in bruto


def test_campo_com_cara_de_cnpj_e_descartado_mesmo_dentro_de_url(pasta):
    gravar(pasta, [L(1, "Loja A", site="https://www.lojalocal.com/amstel/08691819000154", telefone="11 5555-0000"),
                   L(2, "Loja B", site="https://b.com/12.345.678/0001-95", horario="Mo-Su 10:00-18:00"),
                   L(3, "Loja C", site="https://c.com/pedido/1234567890")])           # 10 dígitos: id comum de URL, fica
    m = ef.exportar(pasta)
    linhas, _ = saida(pasta)
    por_id = {r[0]: r for r in linhas}
    assert por_id[1][10] == "" and por_id[1][9] == "11 5555-0000" and por_id[2][10] == "" and por_id[2][8] and por_id[3][10] == "https://c.com/pedido/1234567890"
    assert m["campos_com_cara_de_cnpj_removidos"] == 2


def test_saida_nao_tem_cnpj_nem_campos_alem_do_contrato(pasta):
    gravar(pasta, [L(1, "Restaurante A", endereco="Rua A, 1", extra={"cnpj_basico": "12345678", "cnae": "5611201"}), L(2, "Bar B", tipo="bar")])
    ef.exportar(pasta)
    bruto = (pasta / "lugares_front.json").read_text(encoding="utf-8")
    assert not re.search(r"\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}", bruto) and "cnpj" not in bruto.lower() and "12345678" not in bruto


def test_manifest_informa_receita_ainda_fora_do_snapshot(pasta):
    gravar(pasta, [L(1, "Na base", fonte="receita", fonte_id="r1")], **{"lugares_receita.json.gz": [{"fonte_id": "r1"}, {"fonte_id": "r2"}, {"fonte_id": "r3"}]})
    assert ef.exportar(pasta)["receita_aguardando_consolidacao"] == 2


def test_com_os_dados_reais_do_repositorio_o_contrato_fecha(tmp_path):
    """Roda sobre uma cópia dos dados reais: ids únicos, 13 colunas, slugs com foto ilustrativa e sem CNPJ."""
    import shutil
    from pathlib import Path
    real = Path(ef.DATA_DIR)
    if not (real / "lugares.json").exists():
        pytest.skip("sem data/lugares.json")
    for n in ("lugares.json", "revisao.json.gz"):
        if (real / n).exists():
            shutil.copy(real / n, tmp_path / n)
    shutil.copytree(real / "fotos_exemplo", tmp_path / "fotos_exemplo")
    m = ef.exportar(tmp_path)
    linhas, _ = saida(tmp_path)
    assert m["total"] == len(linhas) > 1000 and len({r[0] for r in linhas}) == len(linhas) and all(len(r) == 13 for r in linhas)
    ok = ef.slugs_de_foto(tmp_path)
    assert all(r[3].split("|")[1] in ok for r in linhas)
    assert not re.search(r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\b\d{14}\b", (tmp_path / "lugares_front.json").read_text(encoding="utf-8"))
