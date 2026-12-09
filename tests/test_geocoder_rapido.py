"""Geocodificação local por CEP: tabela, espalhamento determinístico, passe local do bot de endereços."""
from types import SimpleNamespace

import pytest

from app.sources import enderecos, geocoder_rapido as gr

CSV = """cep,lat,lng,bairro
01310-100,-23.5640,-46.6540,Bela Vista
01310200,-23.5650,-46.6550,Bela Vista
01310900,-23.5660,-46.6560,Consolação
00000-000,-23.5,-46.6,Zero
99999999,10.0,10.0,Fora da região
02000-000,abc,-46.6,Linha quebrada
"""


@pytest.fixture
def geo(tmp_path):
    p = tmp_path / "ceps.csv"
    p.write_text(CSV, encoding="utf-8")
    return gr.GeocoderRapido(p)


def lugar(**kw):
    base = dict(cep="", lat=None, lon=None, bairro="", endereco="", extra={})
    base.update(kw)
    return SimpleNamespace(**base)


def test_sem_tabela_fica_inerte(tmp_path):
    g = gr.GeocoderRapido(tmp_path / "nao_existe.csv")
    assert not g.disponivel and g.resolver("01310100") is None and g.bairro_do_cep("01310100") == ""
    assert enderecos.passe_local([lugar(cep="01310100")], g) == {"coordenada": 0, "bairro": 0}


def test_le_a_tabela_e_descarta_linhas_ruins(geo):
    assert geo.disponivel and set(geo.indice_cep) == {"01310100", "01310200", "01310900"}      # CEP zero, fora da região e linha quebrada ficam de fora


def test_cep_com_formatos_diferentes_e_zero_perdido(geo):
    assert gr._limpar_cep("01310-100") == gr._limpar_cep(1310100) == gr._limpar_cep("1310100") == "01310100"
    assert gr._limpar_cep("1310") == "" and gr._limpar_cep("") == "" and gr._limpar_cep(None) == "" and gr._limpar_cep("123456789") == ""
    assert geo.resolver(1310100) is not None


def test_espalhamento_e_deterministico_e_pequeno(geo):
    a = geo.resolver_detalhado("01310100", "100")
    b = geo.resolver_detalhado("01310100", "100")
    c = geo.resolver_detalhado("01310100", "101")
    assert a == b and a["precisao"] == "cep" and a["bairro"] == "Bela Vista"
    assert (a["lat"], a["lng"]) != (c["lat"], c["lng"])                                         # número diferente = ponto diferente
    centro = geo.resolver_detalhado("01310100", "100", espalhar=False)
    assert (centro["lat"], centro["lng"]) == (-23.564, -46.654)
    for n in range(300):
        r = geo.resolver_detalhado("01310100", str(n))
        assert abs(r["lat"] + 23.564) <= gr.ESPALHAMENTO / 2 + 1e-5 and abs(r["lng"] + 46.654) <= gr.ESPALHAMENTO / 2 + 1e-5   # até ~12 m


def test_prefixo_e_media_do_setor_e_so_quando_permitido(geo):
    r = geo.resolver_detalhado("01310555", "1")                                                # CEP que não está na tabela, setor 01310
    assert r["precisao"] == "prefixo" and r["lat"] == pytest.approx(-23.565, abs=0.0002)      # média, não o primeiro CEP que apareceu
    assert geo.resolver_detalhado("01310555", "1", permitir_prefixo=False) is None
    assert geo.bairro_do_cep("01310555") == ""                                                  # bairro nunca vem do prefixo
    assert geo.resolver("77777777") is None


def test_passe_local_preenche_so_o_que_falta_e_marca_aproximada(geo):
    sem_coord = lugar(cep="01310-100", endereco="Av. Paulista, 1000")
    completo = lugar(cep="01310100", lat=-23.5, lon=-46.6, bairro="Já tinha", extra={"x": 1})
    sem_bairro = lugar(cep="01310900", lat=-23.5, lon=-46.6)
    sem_cep = lugar(lat=-23.5, lon=-46.6)
    prefixo = lugar(cep="01310555")
    r = enderecos.passe_local([sem_coord, completo, sem_bairro, sem_cep, prefixo], geo)
    assert r == {"coordenada": 1, "bairro": 2}
    assert sem_coord.lat is not None and sem_coord.bairro == "Bela Vista"
    assert sem_coord.extra == {"coordenada_aproximada": True, "geocodificacao": "cep_local"}   # nunca passa por posição exata
    assert (completo.lat, completo.lon, completo.bairro, completo.extra) == (-23.5, -46.6, "Já tinha", {"x": 1})   # nada sobrescrito
    assert sem_bairro.bairro == "Consolação" and sem_bairro.extra == {}                        # só o bairro: coordenada original intacta
    assert sem_cep.bairro == "" and prefixo.lat is None                                        # sem CEP ou só prefixo: nada inventado
