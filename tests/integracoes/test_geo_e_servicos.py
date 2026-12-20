import json
import pytest
from app.integracoes import base, geo, ia, notificacoes, qualidade, transporte


def test_geocodificacao_sem_chaves_usa_nominatim(rede):
    rede.respostas["nominatim.openstreetmap.org"] = lambda r: (200, [{"lat": "-23.56", "lon": "-46.65", "display_name": "Av. Paulista",
                                                                       "address": {"suburb": "Bela Vista", "city": "São Paulo", "postcode": "01310-100"}}])
    r = geo.buscar("Avenida Paulista 1000")
    assert r["fonte"] == "nominatim" and r["itens"][0]["bairro"] == "Bela Vista"
    assert rede.chamadas[0].url.params["countrycodes"] == "br"


def test_geocodificacao_prefere_pago_e_cai_para_o_proximo(rede, monkeypatch):
    monkeypatch.setenv("GEOAPIFY_API_KEY", "ga")
    monkeypatch.setenv("OPENCAGE_API_KEY", "oc")
    rede.respostas["api.geoapify.com"] = lambda r: (429, {})
    rede.respostas["api.opencagedata.com"] = lambda r: (200, {"results": [{"geometry": {"lat": -23.5, "lng": -46.6}, "formatted": "X", "components": {}}]})
    r = geo.buscar("rua x")
    assert r["fonte"] == "opencage" and rede.hosts() == ["api.geoapify.com", "api.opencagedata.com"]


def test_autocompletar_exige_geoapify(rede):
    with pytest.raises(base.SemChave):
        geo.autocompletar("rua aug")
    assert rede.chamadas == []                  # nunca usa Nominatim para autocompletar (política do OSM)


def test_rota_a_pe_ors_e_carro_tomtom(rede, monkeypatch):
    monkeypatch.setenv("ORS_API_KEY", "ors")
    monkeypatch.setenv("TOMTOM_API_KEY", "tt")
    rede.respostas["api.openrouteservice.org"] = lambda r: (200, {"features": [{"properties": {"summary": {"distance": 850.0, "duration": 640.0}},
                                                                                  "geometry": {"coordinates": [[-46.65, -23.56], [-46.64, -23.55]]}}]})
    rede.respostas["api.tomtom.com"] = lambda r: (200, {"routes": [{"summary": {"lengthInMeters": 2100, "travelTimeInSeconds": 420, "trafficDelayInSeconds": 60},
                                                                     "legs": [{"points": [{"latitude": -23.56, "longitude": -46.65}]}]}]})
    a = geo.rota((-23.56, -46.65), (-23.55, -46.64), "a_pe")
    assert a["fonte"] == "openrouteservice" and a["pontos"][0] == [-23.56, -46.65] and "waze" in a["abrir_em"]
    c = geo.rota((-23.56, -46.65), (-23.55, -46.64), "carro")
    assert c["fonte"] == "tomtom" and c["atraso_transito_s"] == 60
    assert rede.chamadas[-1].url.params["traffic"] == "true"


def test_rota_sem_chave_explica(rede):
    with pytest.raises(base.Indisponivel) as e:
        geo.rota((0, 0), (1, 1), "a_pe")
    assert "aguardando credencial" in str(e.value)


def test_ponto_no_poligono_com_buraco():
    quadrado = {"type": "Polygon", "coordinates": [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]]}
    assert geo.ponto_no_poligono(2, 2, quadrado)
    assert not geo.ponto_no_poligono(5, 5, quadrado)
    assert not geo.ponto_no_poligono(20, 2, quadrado)


def test_sptrans_login_e_previsao(rede, monkeypatch):
    monkeypatch.setenv("SPTRANS_TOKEN", "tok-sp")

    def sp(r):
        if r.url.path.endswith("/Login/Autenticar"):
            return __import__("httpx").Response(200, json=True, headers={"set-cookie": "apiCredentials=abc; Path=/"})
        assert r.headers.get("cookie") == "apiCredentials=abc"
        if "Previsao" in r.url.path:
            return 200, {"hr": "20:01", "p": {"cp": 4200953, "np": "PARADA X", "py": -23.5, "px": -46.6,
                                               "l": [{"c": "875A-10", "sl": 1, "lt0": "Centro", "lt1": "Perdizes", "vs": [{"t": "20:09", "a": True}]}]}}
        return 200, [{"cp": 4200953, "np": "PARADA X", "ed": "Rua Y", "py": -23.5, "px": -46.6}]
    rede.respostas["api.olhovivo.sptrans.com.br"] = sp
    assert transporte.paradas("Paulista")[0]["codigo"] == 4200953
    p = transporte.previsao(4200953)
    assert p["linhas"][0] == {"linha": "875A-10", "destino": "Perdizes", "chegadas": ["20:09"], "acessivel": True}
    assert sum(1 for c in rede.chamadas if c.url.path.endswith("Autenticar")) == 1


def test_onesignal_filtra_por_tag_e_nao_vaza_chave(rede, monkeypatch):
    monkeypatch.setenv("ONESIGNAL_APP_ID", "app-1")
    monkeypatch.setenv("ONESIGNAL_API_KEY", "os-secreta")
    rede.respostas["api.onesignal.com"] = lambda r: (200, {"id": "n1"})
    assert notificacoes.enviar("Oi", "Show novo", "https://turiz.app", {"categoria_musica": "1"})["enviado"]
    corpo = json.loads(rede.chamadas[0].content)
    assert corpo["filters"][0] == {"field": "tag", "key": "categoria_musica", "relation": "=", "value": "1"}
    assert rede.chamadas[0].headers["authorization"] == "Key os-secreta"
    with pytest.raises(ValueError):
        notificacoes.enviar("Oi", "x", "javascript:alert(1)")
    with pytest.raises(ValueError):
        notificacoes.enviar("Oi", "x", tags={"Tag Inválida": "1"})


def test_gemini_filtros_validados(rede, monkeypatch):
    monkeypatch.setenv("TURIZ_GEMINI", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "gm")
    resposta = {"categoria": "inexistente", "data_de": "2026-12-19", "data_ate": "2026-12-20", "gratuito": True, "preco_max": -5,
                "cidade": "São Paulo", "tipo_local": "boate", "texto": "samba"}
    rede.respostas["generativelanguage.googleapis.com"] = lambda r: (200, {"candidates": [{"content": {"parts": [{"text": json.dumps(resposta)}]}}]})
    f, info = ia.interpretar("samba de graça no fim de semana")
    assert f.categoria is None and f.preco_max is None and f.tipo_local is None      # valores fora do permitido são descartados
    assert f.gratuito and f.cidade == "São Paulo" and f.q == "samba"
    assert (f.data_ate - f.data_de).days == 2 and info["interpretado_por"] == "gemini"
    assert rede.chamadas[0].headers["x-goog-api-key"] == "gm"


def test_gemini_resposta_quebrada(rede, monkeypatch):
    monkeypatch.setenv("TURIZ_GEMINI", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "gm")
    rede.respostas["generativelanguage.googleapis.com"] = lambda r: (200, {"candidates": [{"content": {"parts": [{"text": "não é json"}]}}]})
    with pytest.raises(base.Indisponivel):
        ia.interpretar("qualquer")


def test_safe_browsing(rede, monkeypatch):
    monkeypatch.setenv("GOOGLE_SAFE_BROWSING_KEY", "sb")
    rede.respostas["safebrowsing.googleapis.com"] = lambda r: (200, {"matches": [{"threatType": "SOCIAL_ENGINEERING", "threat": {"url": "http://golpe.example/"}}]})
    r = qualidade.verificar_links(["http://golpe.example/", "https://ok.example/", "javascript:x"])
    assert r == {"http://golpe.example/": "SOCIAL_ENGINEERING"}
    enviados = [e["url"] for e in json.loads(rede.chamadas[0].content)["threatInfo"]["threatEntries"]]
    assert "javascript:x" not in enviados


def test_pagespeed_sem_chave(rede):
    rede.respostas["www.googleapis.com"] = lambda r: (200, {"lighthouseResult": {"categories": {"performance": {"score": 0.82}, "accessibility": {"score": 1}}}})
    assert qualidade.pagespeed("https://turiz.example/") == {"performance": 82, "accessibility": 100}
    assert "key" not in rede.chamadas[0].url.params


def test_gemini_desativado_por_padrao_mesmo_com_chave(rede, monkeypatch):
    from app.integracoes import ia
    monkeypatch.setenv("GEMINI_API_KEY", "gm")
    assert not ia.GEMINI.configurado() and ia.GEMINI.status()["desativado"] is True
    monkeypatch.setenv("TURIZ_GEMINI", "1")
    assert ia.GEMINI.configurado() and ia.GEMINI.status()["desativado"] is False
