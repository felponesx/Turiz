"""Receita em escala: vários municípios, novos CNAEs, ciclo mensal em lotes, downloads em paralelo e privacidade.
Tudo com arquivos sintéticos (nenhum acesso à rede). Os códigos de município da Receita usados aqui (9002...) são só de teste."""
import gzip
import json
import threading
import time
import zipfile
from types import SimpleNamespace

import pytest

import coletar_receita
from app import escala
from app.sources import receita, receita_lote


# ---------- arquivos sintéticos ----------
def _zip(caminho, conteudo, interno="DADOS.CSV", enc="latin-1"):
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(interno, conteudo.encode(enc))


def est(basico, fantasia, cnae="5611201", mun="7107", cep="01310100", num="1000", sit="02", uf="SP"):
    c = [basico, "0001", "91", "1", fantasia, sit, "20200101", "00", "", "", "20190315", cnae, "", "RUA", "AUGUSTA", num, "", "CENTRO", cep, uf, mun,
         "11", "991234567", "", "", "", "", "dono@exemplo.com", "", ""]
    return ";".join(f'"{x}"' for x in c)


FIXOS = {"SAO PAULO": "7107", "GUARULHOS": "9002", "SANTO ANDRE": "9003", "SAO BERNARDO DO CAMPO": "9004", "SAO CAETANO DO SUL": "9005", "OSASCO": "9006",
         "BARUERI": "9007", "DIADEMA": "9008", "MAUA": "9009", "TABOAO DA SERRA": "9010", "CARAPICUIBA": "9011", "COTIA": "9012"}
MUNICIPIOS = "\n".join(f'"{c}";"{n}"' for n, c in FIXOS.items()) + '\n"9101";"SANTO ANDRE"\n'     # 9101 = mesmo nome em outro estado

EST = {
    0: [est("10000001", "RESTAURANTE DO ZE"),
        est("10000002", "BAR DO JOAO", "5611204", "9002", "07010000", "50"),
        est("10000003", "PADARIA CENTRAL", "4721102", "9006", "06010000", "S/N"),
        est("10000004", "ARENA PAINTBALL", "9329899", "9003", "09010000", "7"),            # CNAE guarda-chuva sem cara de bar -> fora
        est("10000005", "BAR E LOUNGE ESTRELA", "9329899", "9003", "09010000", "8"),
        est("10000006", "CARRINHO DO PASTEL", "5612100", "7107", "01310100", "1002"),
        est("10000007", "BAR DO INDIVIDUAL", "5611204", "9002", "07010000", "50"),         # natureza 2135 -> fora
        est("10000008", "BAR MEI", "5611204", "9002", "07010000", "50"),                    # MEI no Simples -> fora
        est("10000009", "BAR EM OUTRO ESTADO", "5611204", "9101", "58000000", "1", uf="PB"),
        est("10000010", "LOJA DE ROUPAS", "4781400")],
    1: [est("20000001", "ADEGA DO ZE", "4723700", "9012", "06700000", "10"),
        est("20000002", "DISTRIBUIDORA XPTO", "4723700", "9012", "06700000", "11"),         # CNAE guarda-chuva sem cara de adega -> fora
        est("20000003", "RESTAURANTE SEM NATUREZA", "5611201", "9008", "09910000", "3")],
}
NATUREZA = {"10000001": "2062", "10000002": "2062", "10000003": "2062", "10000004": "2062", "10000005": "2062", "10000006": "2062",
            "10000007": "2135", "10000008": "2062", "20000001": "2062", "20000002": "2062"}          # 20000003 fica sem natureza de propósito
SIMPLES = '"10000008";"S";"20200101";"00000000";"S";"20200101";"00000000"\n'
CEP_IBGE = {"01310100": "3550308", "07010000": "3518800", "06010000": "3534401", "09010000": "3547809", "06700000": "3513009", "09910000": "3513801"}
CNEFE = ("COD_UNICO_ENDERECO;COD_UF;COD_MUNICIPIO;COD_DISTRITO;COD_SUBDISTRITO;COD_SETOR;NUM_QUADRA;NUM_FACE;CEP;DSC_LOCALIDADE;"
         "NOM_TIPO_SEGLOGR;NOM_TITULO_SEGLOGR;NOM_SEGLOGR;NUM_ENDERECO;LATITUDE;LONGITUDE\n"
         + "".join(f"{i};35;{ibge};1;1;1;1;1;{cep};X;RUA;;Y;{n};-23.{500 + i};-46.{600 + i}\n"
                   for i, (cep, ibge) in enumerate(CEP_IBGE.items()) for n in (1000, 50, 7, 8, 10, 3)))


class Rep:                                   # relator de progresso que aceita qualquer chamada
    def __getattr__(self, nome):
        return lambda *a, **k: None


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    """Pasta de trabalho com data/ e downloads falsos. Devolve (pasta, chamadas de download)."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    chamadas = []

    def falso(url, destino, auth=None, timeout=600, parar=None):
        nome = url.rsplit("/", 1)[-1]
        chamadas.append(nome)
        if nome.startswith("Estabelecimentos"):
            _zip(destino, "\n".join(EST.get(int(nome[16:-4]), [])) + "\n")
        elif nome.startswith("Empresas"):
            n = nome[8:-4]
            _zip(destino, "".join(f'"{b}";"EMPRESA {b} LTDA";"{nat}";"49";"1000,00";"01";""\n' for b, nat in NATUREZA.items() if b[-1] == n))
        elif nome == "Simples.zip":
            _zip(destino, SIMPLES)
        elif nome == "Municipios.zip":
            _zip(destino, MUNICIPIOS)
        else:
            _zip(destino, CNEFE, "35_SP.csv", "utf-8")
        return 1000
    monkeypatch.setattr(receita, "baixar", falso)
    monkeypatch.setattr(coletar_receita, "ultima_pasta", lambda *a, **k: "2026-11")
    return tmp_path, chamadas


def rodar(lote, **kw):
    a = SimpleNamespace(mes=None, arquivos="0,1,2,3,4,5,6,7,8,9", lote=lote, reiniciar=False, incluir_individuais=False)
    a.__dict__.update(kw)
    coletar_receita._executar(a, Rep())


def saida(pasta):
    with gzip.open(pasta / "data" / "lugares_receita.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


def nomes(regs):
    return sorted(r["nome"] for r in regs)


LEGADO = {"fonte": "receita", "fonte_id": "legado000000001", "tipo": "bar", "nome": "Bar Antigo", "culinaria": "", "lat": -23.5, "lon": -46.6, "endereco": "Rua A, 1",
          "bairro": "Centro", "cep": "01310-100", "telefone": "", "site": "", "horario": "", "extra": {"cnae": "5611204"}}


# ---------- ciclo em lotes ----------
def test_ciclo_em_dois_lotes_sem_encolher_e_sem_vazar_cnpj(mundo):
    pasta, chamadas = mundo
    receita_lote.gravar_saida(str(pasta / "data" / "lugares_receita.json.gz"), [LEGADO])   # base do mês anterior (formato antigo, sem mes_ref)

    rodar(lote=1)                                                    # 1º lote: lê só o Estabelecimentos0 e para
    r1 = saida(pasta)
    assert [c for c in chamadas if c.startswith("Estabelecimentos")][:1] == ["Estabelecimentos0.zip"]
    assert sorted(set(c for c in chamadas if c.startswith("Empresas"))) == sorted(f"Empresas{n}.zip" for n in range(10))   # Empresas SEMPRE inteiro
    assert nomes(r1) == ["Bar Antigo", "Bar do Joao", "Bar e Lounge Estrela", "Carrinho do Pastel", "Padaria Central", "Restaurante do Ze"]
    cur = json.loads((pasta / "data" / "receita_cursor.json").read_text())
    assert cur["concluidos"] == [0] and cur["completo"] is False and cur["mes"] == "2026-11"
    assert any(r["fonte_id"] == "legado000000001" for r in r1), "o registro antigo não pode sumir antes do ciclo fechar"

    rodar(lote=0)                                                    # 2º: sem limite, termina o ciclo
    r2 = saida(pasta)
    cur = json.loads((pasta / "data" / "receita_cursor.json").read_text())
    assert cur["concluidos"] == list(range(10)) and cur["completo"] is True
    assert nomes(r2) == ["Adega do Ze", "Bar do Joao", "Bar e Lounge Estrela", "Carrinho do Pastel", "Padaria Central", "Restaurante do Ze"]
    assert not any(r["fonte_id"] == "legado000000001" for r in r2), "ao fechar o ciclo, quem a Receita não mostrou mais sai"
    assert all(r["extra"]["mes_ref"] == "2026-11" for r in r2)

    antes = (pasta / "data" / "lugares_receita.json.gz").read_bytes()
    n_down = len(chamadas)
    rodar(lote=0)                                                    # 3º: ciclo completo = não faz nada
    assert len(chamadas) == n_down and (pasta / "data" / "lugares_receita.json.gz").read_bytes() == antes

    # nenhum número de CNPJ, razão social, e-mail ou telefone em NENHUMA saída (nem no cursor, nem no resumo)
    tudo = "".join((pasta / "data" / f).read_text(encoding="utf-8") for f in ("receita_cursor.json", "receita_resumo.md")) + json.dumps(r2)
    for proibido in ("10000001", "10000002", "20000001", "EMPRESA", "dono@exemplo.com", "991234567"):
        assert proibido not in tudo, proibido
    # e o verificador de privacidade do próprio projeto (o mesmo do CI) aprova tudo o que foi gravado em data/
    import importlib.util
    espec = importlib.util.spec_from_file_location("verificar_privacidade", str(escala.RAIZ / "scripts" / "verificar_privacidade.py"))
    vp = importlib.util.module_from_spec(espec)
    espec.loader.exec_module(vp)
    assert vp.main() == 0


def test_registros_novos_trazem_municipio_cnae_e_marcas(mundo):
    pasta, _ = mundo
    rodar(lote=0)
    por = {r["nome"]: r for r in saida(pasta)}
    assert por["Bar do Joao"]["extra"]["municipio"] == "Guarulhos" and por["Bar do Joao"]["extra"]["municipio_ibge"] == "3518800" and por["Bar do Joao"]["tipo"] == "bar"
    assert por["Padaria Central"]["tipo"] == "restaurante" and por["Padaria Central"]["extra"]["cnae"] == "4721102" and por["Padaria Central"]["extra"]["municipio"] == "Osasco"
    assert por["Carrinho do Pastel"]["extra"]["sem_ponto_fixo"] is True and "sem_ponto_fixo" not in por["Restaurante do Ze"]["extra"]
    assert por["Adega do Ze"]["tipo"] == "bar" and por["Adega do Ze"]["extra"]["municipio"] == "Cotia"
    assert all(r["tipo"] in ("restaurante", "bar") for r in por.values())          # a API só aceita estes dois tipos
    resumo = (pasta / "data" / "receita_resumo.md").read_text(encoding="utf-8")
    assert "CNAE guarda-chuva sem nome de bar/balada/adega (descartados): 2" in resumo
    assert "Sem natureza jurídica conhecida (descartados por segurança): 1" in resumo
    assert "Meta mínima 80.000" in resumo and "nunca completado à mão" in resumo


def test_mudar_criterios_ou_mes_recomeca_o_ciclo(mundo):
    pasta, _ = mundo
    rodar(lote=1)
    c = receita_lote.ler_cursor(str(pasta / "data" / "receita_cursor.json"))
    assert receita_lote.iniciar_ou_continuar(c, "2026-11", c["criterios"])["concluidos"] == [0]
    assert receita_lote.iniciar_ou_continuar(c, "2026-12", c["criterios"])["concluidos"] == []          # mês novo
    assert receita_lote.iniciar_ou_continuar(c, "2026-11", "outro")["concluidos"] == []                 # critérios mudaram
    assert receita_lote.iniciar_ou_continuar(c, "2026-11", c["criterios"], reiniciar=True)["concluidos"] == []


def test_arquivos_pedidos_limitam_o_que_roda_mas_nao_o_empresas(mundo):
    pasta, chamadas = mundo
    rodar(lote=0, arquivos="1")
    assert [c for c in chamadas if c.startswith("Estabelecimentos")] == ["Estabelecimentos1.zip"]
    assert len([c for c in chamadas if c.startswith("Empresas")]) == 10
    assert nomes(saida(pasta)) == ["Adega do Ze"]
    assert receita_lote.ler_cursor(str(pasta / "data" / "receita_cursor.json"))["completo"] is False


def test_individual_nunca_entra_mesmo_sem_natureza_conhecida(mundo):
    """Sem a natureza jurídica não dá para saber se é empresário individual (endereço = casa da pessoa): fica de fora."""
    pasta, _ = mundo
    rodar(lote=0)
    assert "Restaurante Sem Natureza" not in nomes(saida(pasta))
    regs, st = receita.montar_registros({("1", "1"): {"fantasia": "BAR X", "cnae": "5611204", "inicio": "2020", "tipo_log": "RUA", "logradouro": "A", "numero": "1", "bairro": "B",
                                                      "cep": "01310100", "mun": "7107", "mei": False}}, {("01310100", 1): (-23.5, -46.6)}, {}, exigir_natureza=True)
    assert regs == [] and st["sem_natureza"] == 1


# ---------- municípios e CNAEs ----------
def test_resolver_municipios_pelo_nome_e_homonimo_em_outro_estado():
    cfg = escala.carregar()
    achados = receita.resolver_municipios([l.replace('"', "").split(";") for l in MUNICIPIOS.splitlines() if l], cfg.municipios)
    assert achados["7107"] == ("3550308", "São Paulo") and achados["9003"][0] == achados["9101"][0] == "3547809"
    assert len({v[0] for v in achados.values()}) == 12


def test_municipio_ausente_na_tabela_da_receita_e_erro_claro():
    linhas = [l.replace('"', "").split(";") for l in MUNICIPIOS.splitlines() if l and "COTIA" not in l]
    with pytest.raises(RuntimeError, match="Cotia"):
        receita.resolver_municipios(linhas, escala.carregar().municipios)


def test_cnae_sem_classificacao_e_recusado(tmp_path):
    _zip(tmp_path / "e.zip", "")
    with pytest.raises(ValueError, match="1234567"):
        receita.filtrar_estabelecimentos(str(tmp_path / "e.zip"), None, ["1234567"])


def test_todos_os_cnaes_da_configuracao_tem_tipo_e_categoria():
    from cobertura.categorias import categorias_do_lugar, config
    defs = config(str(escala.CAMINHO_PADRAO))["categorias"]
    for cnae in escala.carregar().cnaes:
        assert cnae in receita.CNAE_TIPO, cnae
        tipo, cul = receita.CNAE_TIPO[cnae]
        assert tipo in ("restaurante", "bar")
        assert categorias_do_lugar({"nome": "Xyz", "tipo": tipo, "culinaria": cul, "extra": {"cnae": cnae}}, defs), f"CNAE {cnae} não cai em nenhuma categoria"
    padaria = categorias_do_lugar({"nome": "Xyz", "tipo": "restaurante", "extra": {"cnae": "4721102"}}, defs)
    assert "padaria" in padaria and "restaurante" not in padaria        # padaria não infla "Restaurantes"


# ---------- raio de fusão ----------
def test_mesclar_com_osm_usa_o_raio_da_configuracao():
    osm = [{"fonte": "osm", "fonte_id": "node/1", "nome": "Restaurante do Zé", "lat": -23.5530, "lon": -46.6500, "cep": ""}]
    perto = {"nome": "Restaurante do Ze", "lat": -23.5530 - 30 / 111320, "lon": -46.6500, "cep": ""}         # ~30 m
    longe = {"nome": "Restaurante do Ze", "lat": -23.5530 - 50 / 111320, "lon": -46.6500, "cep": ""}         # ~50 m
    assert receita.mesclar_com_osm([perto], osm)[1] == ["node/1"], "30 m está dentro do raio configurado (35 m)"
    assert receita.mesclar_com_osm([longe], osm)[1] == [], "50 m está fora do raio configurado (35 m)"
    assert receita.mesclar_com_osm([longe], osm, raio_m=60)[1] == ["node/1"]


# ---------- downloads em paralelo ----------
def test_baixar_em_janela_respeita_a_janela_a_ordem_e_apaga(tmp_path):
    ativos, pico, lock, tratados = 0, 0, threading.Lock(), []

    def baixar(n, parar):
        nonlocal ativos, pico
        with lock:
            ativos += 1
            pico = max(pico, ativos)
        time.sleep(0.05)
        p = tmp_path / f"f{n}"
        p.write_text("x")
        with lock:
            ativos -= 1
        return str(p)

    receita_lote.baixar_em_janela([(n, n) for n in range(8)], 3, baixar, lambda n, p: tratados.append(n))
    assert tratados == list(range(8)) and 1 < pico <= 3
    assert not list(tmp_path.glob("f*")), "cada arquivo é apagado depois de tratado"


def test_baixar_em_janela_para_quando_o_tratamento_pede_e_janela_1_e_sequencial(tmp_path):
    pedidos = []

    def baixar(n, parar):
        pedidos.append(n)
        p = tmp_path / f"g{n}"
        p.write_text("x")
        return str(p)
    tratados = []
    receita_lote.baixar_em_janela([(n, n) for n in range(6)], 1, baixar, lambda n, p: (tratados.append(n), n == 2)[1])
    assert tratados == [0, 1, 2] and pedidos == [0, 1, 2], "janela 1: não baixa nada além do que vai tratar"
    assert not list(tmp_path.glob("g*"))


def test_baixar_em_janela_propaga_erro_de_download(tmp_path):
    def baixar(n, parar):
        if n == 1:
            raise OSError("sem rede")
        return str(tmp_path / "ok")
    (tmp_path / "ok").write_text("x")
    with pytest.raises(OSError, match="sem rede"):
        receita_lote.baixar_em_janela([(n, n) for n in range(3)], 2, baixar, lambda n, p: None)


def test_lote_cheio_e_mesclar_saida():
    assert receita_lote.lote_cheio(20000, 20000) and not receita_lote.lote_cheio(19999, 20000) and not receita_lote.lote_cheio(10**9, None) and not receita_lote.lote_cheio(10**9, 0)
    a = {"fonte_id": "a", "extra": {"mes_ref": "2026-10"}}
    b = {"fonte_id": "b", "extra": {"mes_ref": "2026-10"}}
    a2 = {"fonte_id": "a", "extra": {"mes_ref": "2026-11"}}
    novos = {"fonte_id": "c", "extra": {"mes_ref": "2026-11"}}
    lista, st = receita_lote.mesclar_saida([a, b], [a2, novos], "2026-11", ciclo_completo=False)
    assert [r["fonte_id"] for r in lista] == ["a", "b", "c"] and st == {"novos": 1, "atualizados": 1, "removidos": 0}
    lista, st = receita_lote.mesclar_saida([a, b], [a2, novos], "2026-11", ciclo_completo=True)
    assert [r["fonte_id"] for r in lista] == ["a", "c"] and st["removidos"] == 1
