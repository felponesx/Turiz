from datetime import date, datetime, timedelta
import pytest
from app.integracoes import base, brasil, contexto, conteudo

OM = {"current": {"temperature_2m": 24.5, "weather_code": 61, "precipitation": 0.4},
      "daily": {"time": ["2026-12-14", "2026-12-15"], "weather_code": [61, 0], "temperature_2m_max": [27, 30], "temperature_2m_min": [18, 19],
                "precipitation_probability_max": [80, 5], "sunrise": ["2026-12-14T05:15", "2026-12-15T05:15"], "sunset": ["2026-12-14T18:55", "2026-12-15T18:56"]}}


def test_clima_open_meteo_normaliza_e_arredonda_coordenada(rede):
    rede.respostas["api.open-meteo.com"] = lambda r: (200, OM)
    c = contexto.clima(-23.561234, -46.656789, 2)
    assert c["fonte"] == "open_meteo"
    assert c["agora"]["descricao"] == "chuva fraca"
    assert c["dias"][0]["sugestao"].startswith("Chance alta de chuva")
    assert c["dias"][1]["por_sol"] == "18:56"
    q = rede.chamadas[0].url.params
    assert q["latitude"] == "-23.561" and q["timezone"] == "America/Sao_Paulo"


def test_clima_usa_cache(rede):
    rede.respostas["api.open-meteo.com"] = lambda r: (200, OM)
    contexto.clima(-23.5, -46.6, 2)
    contexto.clima(-23.5, -46.6, 2)
    assert len(rede.chamadas) == 1


def test_clima_cai_para_hg_brasil_quando_open_meteo_falha(rede, monkeypatch):
    monkeypatch.setenv("HGBRASIL_KEY", "hg-secreta")
    rede.respostas["api.open-meteo.com"] = lambda r: (500, {})
    rede.respostas["api.hgbrasil.com"] = lambda r: (200, {"results": {"temp": 22, "description": "Tempo nublado",
                                                                      "forecast": [{"date": "14/12", "max": 26, "min": 17, "rain_probability": 40, "description": "Chuvas esparsas"}]}})
    c = contexto.clima(-23.5, -46.6, 1)
    assert c["fonte"] == "hgbrasil" and c["dias"][0]["chuva_prob"] == 40


def test_clima_erro_nao_vaza_chave(rede, monkeypatch):
    monkeypatch.setenv("OPEN_METEO_API_KEY", "om-secreta")
    rede.respostas["customer-api.open-meteo.com"] = lambda r: (401, {})
    with pytest.raises(base.Indisponivel) as e:
        contexto.clima(-23.5, -46.6)
    assert "om-secreta" not in str(e.value)


def test_integracoes_desligadas(rede, monkeypatch):
    monkeypatch.setenv("TURIZ_INTEGRACOES", "0")
    with pytest.raises(base.Indisponivel):
        contexto.clima(-23.5, -46.6)
    assert rede.chamadas == []


def test_sol(rede):
    rede.respostas["api.sunrise-sunset.org"] = lambda r: (200, {"status": "OK", "results": {
        "sunrise": "2026-12-14T08:15:00+00:00", "sunset": "2026-12-14T21:55:00+00:00", "solar_noon": "2026-12-14T15:05:00+00:00",
        "civil_twilight_end": "2026-12-14T22:20:00+00:00", "day_length": 49200}})
    s = contexto.sol(-23.5, -46.6, date(2026, 12, 14))
    assert s["nascer"] == "05:15" and s["por"] == "18:55" and s["hora_dourada_inicio"] == "17:55"


def test_feriados_brasilapi_mais_locais_de_sp(rede):
    rede.respostas["brasilapi.com.br"] = lambda r: (200, [{"date": "2026-01-01", "name": "Confraternização mundial", "type": "national"},
                                                          {"date": "2026-11-20", "name": "Dia da Consciência Negra", "type": "national"}])
    f = contexto.feriados(2026, "SP")
    datas = {x["data"]: x for x in f["feriados"]}
    assert "2026-01-25" in datas and datas["2026-07-09"]["tipo"] == "estadual"
    assert f["fontes"] == ["brasilapi", "turiz_local"]


def test_feriados_reserva_nager_filtra_outros_estados(rede):
    rede.respostas["brasilapi.com.br"] = lambda r: (503, {})
    rede.respostas["date.nager.at"] = lambda r: (200, [{"date": "2026-04-21", "localName": "Tiradentes", "global": True, "counties": None},
                                                       {"date": "2026-03-19", "localName": "São José", "global": False, "counties": ["BR-CE"]}])
    f = contexto.feriados(2026, "RJ")
    assert [x["data"] for x in f["feriados"]] == ["2026-04-21"] and f["fontes"] == ["nager"]


def test_cep_viacep_completa_coordenada_pela_brasilapi(rede):
    rede.respostas["viacep.com.br"] = lambda r: (200, {"cep": "01310-100", "logradouro": "Avenida Paulista", "bairro": "Bela Vista",
                                                       "localidade": "São Paulo", "uf": "SP", "ibge": "3550308"})
    rede.respostas["brasilapi.com.br"] = lambda r: (200, {"cep": "01310100", "street": "Avenida Paulista",
                                                          "location": {"coordinates": {"latitude": "-23.56", "longitude": "-46.65"}}})
    c = brasil.cep("01310-100")
    assert c["fonte"] == "viacep" and c["rua"] == "Avenida Paulista" and c["lat"] == -23.56


def test_cep_invalido():
    with pytest.raises(ValueError):
        brasil.normalizar_cep("123")


def test_cep_inexistente_404(rede):
    rede.respostas["viacep.com.br"] = lambda r: (200, {"erro": True})
    rede.respostas["brasilapi.com.br"] = lambda r: (404, {})
    with pytest.raises(base.Indisponivel):
        brasil.cep("99999999")


def test_malha_ibge_ganha_nome_do_distrito(rede):
    def ibge(r):
        if "malhas" in r.url.path:
            return 200, {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"codarea": "355030801"}, "geometry": None}]}
        return 200, [{"id": 355030801, "nome": "Água Rasa"}]
    rede.respostas["servicodados.ibge.gov.br"] = ibge
    g = brasil.malha()
    assert g["features"][0]["properties"]["nome"] == "Água Rasa"


def test_wikipedia_via_wikidata(rede):
    rede.respostas["www.wikidata.org"] = lambda r: (200, {"entities": {"Q82425": {"sitelinks": {"ptwiki": {"title": "Bar Brahma"}}}}})
    rede.respostas["pt.wikipedia.org"] = lambda r: (200, {"title": "Bar Brahma", "extract": "Bar tradicional...",
                                                         "content_urls": {"desktop": {"page": "https://pt.wikipedia.org/wiki/Bar_Brahma"}}})
    w = conteudo.wikipedia_por_wikidata("Q82425")
    assert w["resumo"].startswith("Bar tradicional") and w["licenca"] == "CC BY-SA 4.0"
    assert "Bar_Brahma" in rede.chamadas[1].url.path


def test_wikipedia_sem_wikidata_nao_chama_rede(rede):
    with pytest.raises(base.NaoEncontrado):
        conteudo.wikipedia_por_wikidata("")
    assert rede.chamadas == []


def test_fotos_sem_chave_e_com_pexels(rede, monkeypatch):
    with pytest.raises(base.SemChave):
        conteudo.fotos("bar")
    monkeypatch.setenv("PEXELS_API_KEY", "px")
    rede.respostas["api.pexels.com"] = lambda r: (200, {"photos": [{"photographer": "Ana", "photographer_url": "https://p/ana", "url": "https://p/1",
                                                                     "src": {"large": "https://img/1.jpg", "medium": "https://img/1m.jpg"}, "alt": "bar"}]})
    f = conteudo.fotos("bar")
    assert f["fonte"] == "pexels" and f["itens"][0]["credito"] == "Foto de Ana no Pexels"
    assert rede.chamadas[-1].headers["authorization"] == "px"


def test_clima_no_dia_fora_da_janela_nao_chama(rede):
    assert contexto.clima_no_dia(-23.5, -46.6, datetime.now(contexto.FUSO) + timedelta(days=40)) is None
    assert rede.chamadas == []
