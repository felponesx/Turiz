import json
from datetime import datetime, timedelta, timezone
import httpx
from fastapi.testclient import TestClient
from app.main import app
from app.db import SessionLocal
from app.models import Evento, Lugar
from app.integracoes import api
from app.conta import email
from app.eventos.conectores import seatgeek
from app.eventos.conectores.base import Contexto, Estatisticas, Requisitor, SemCredencial
import pytest

c = TestClient(app)
H = {"x-api-key": "k"}


@pytest.fixture(autouse=True, scope="module")
def _limpar_registros_de_teste():
    yield
    from sqlalchemy import delete
    with SessionLocal() as db:
        db.execute(delete(Lugar).where(Lugar.fonte == "teste_integ"))
        db.execute(delete(Evento).where(Evento.fonte == "teste_integ"))
        db.commit()


def _lugar(**kw):
    with SessionLocal() as db:
        l = Lugar(fonte="teste_integ", fonte_id=kw.pop("fid"), tipo="bar", nome=kw.pop("nome", "Bar Teste"), **kw)
        db.add(l)
        db.commit()
        return l.id


def test_status_exige_chave_e_nao_mostra_valores(rede, monkeypatch):
    monkeypatch.setenv("TOMTOM_API_KEY", "valor-secreto-tomtom")
    assert c.get("/admin/integracoes").status_code == 401
    r = c.get("/admin/integracoes", headers=H)
    assert r.status_code == 200 and "valor-secreto-tomtom" not in r.text
    ids = {p["id"]: p for p in r.json()["provedores"]}
    assert ids["tomtom"]["configurado"] and not ids["pexels"]["configurado"] and not ids["open_meteo"]["precisa_chave"]
    assert {"seatgeek", "sendgrid", "gemini", "onesignal", "sptrans"} <= set(ids)


def test_rota_sem_chave_vira_503(rede):
    r = c.get("/geo/rota", params={"de_lat": -23.5, "de_lon": -46.6, "para_lat": -23.6, "para_lon": -46.7})
    assert r.status_code == 503 and "aguardando credencial" in r.json()["detail"]


def test_cep_invalido_422(rede):
    assert c.get("/contexto/cep/12").status_code == 422


def test_proximos_ordena_por_distancia_sem_api_externa(rede):
    _lugar(fid="perto", nome="Perto", lat=-23.10001, lon=-46.10001)
    _lugar(fid="medio", nome="Médio", lat=-23.10300, lon=-46.10000)
    _lugar(fid="longe", nome="Longe", lat=-23.20000, lon=-46.10000)
    r = c.get("/geo/proximos", params={"lat": -23.1, "lon": -46.1, "raio_m": 1000}).json()
    assert [i["nome"] for i in r["itens"]] == ["Perto", "Médio"] and r["itens"][0]["distancia_m"] < 5
    assert rede.chamadas == []


def test_isocrona_conta_lugares_dentro(rede, monkeypatch):
    monkeypatch.setenv("ORS_API_KEY", "ors")
    _lugar(fid="iso-dentro", nome="Dentro", lat=-22.505, lon=-45.505)
    _lugar(fid="iso-fora", nome="Fora", lat=-22.6, lon=-45.6)
    poly = {"type": "Polygon", "coordinates": [[[-45.51, -22.51], [-45.50, -22.51], [-45.50, -22.50], [-45.51, -22.50], [-45.51, -22.51]]]}
    rede.respostas["api.openrouteservice.org"] = lambda r: (200, {"features": [{"geometry": poly}]})
    r = c.get("/geo/isocrona", params={"lat": -22.505, "lon": -45.505, "minutos": 10}).json()
    assert r["total_lugares"] == 1 and r["lugares"][0]["nome"] == "Dentro"
    assert json.loads(rede.chamadas[0].content)["range"] == [600]


def test_contexto_do_lugar_tolera_provedor_fora(rede):
    lid = _lugar(fid="ctx", lat=-23.5, lon=-46.6, extra={"wikidata": "Q1"})
    rede.respostas["brasilapi.com.br"] = lambda r: (200, [])
    rede.respostas["api.open-meteo.com"] = lambda r: (500, {})
    rede.respostas["api.sunrise-sunset.org"] = lambda r: (200, {"status": "OK", "results": {"sunset": "2026-12-14T21:55:00+00:00"}})
    rede.respostas["www.wikidata.org"] = lambda r: (200, {"entities": {"Q1": {"sitelinks": {}}}})
    r = c.get(f"/lugares/{lid}/contexto")
    assert r.status_code == 200
    d = r.json()
    assert "indisponivel" in d["clima"] and d["sol"]["por"] == "18:55" and "indisponivel" in d["wikipedia"]


def test_contexto_do_evento_com_feriado(rede):
    inicio = datetime(2031, 1, 25, 21, 0, tzinfo=timezone.utc)
    with SessionLocal() as db:
        e = Evento(fonte="teste_integ", fonte_id="ev-ctx", titulo="Show", inicio=inicio, lat=-23.5, lon=-46.6)
        db.add(e)
        db.commit()
        eid = e.id
    rede.respostas["brasilapi.com.br"] = lambda r: (200, [])
    rede.respostas["api.sunrise-sunset.org"] = lambda r: (200, {"status": "OK", "results": {"sunset": "2031-01-25T22:00:00+00:00"}})
    d = c.get(f"/eventos/{eid}/contexto").json()
    assert d["feriado"]["nome"] == "Aniversário da cidade de São Paulo"
    assert d["clima"] is None                                  # longe demais para previsão
    assert not any(h == "api.open-meteo.com" for h in rede.hosts())


def test_notificar_exige_admin(rede):
    assert c.post("/admin/notificar", json={"titulo": "Oi", "mensagem": "Teste"}).status_code == 401
    r = c.post("/admin/notificar", json={"titulo": "Oi", "mensagem": "Teste"}, headers=H)
    assert r.status_code == 503


def test_busca_eventos_usa_ia_so_quando_regras_nao_acham(rede, monkeypatch):
    r = c.get("/eventos/busca", params={"q": "zzzz qqqq"})
    assert r.status_code == 200 and rede.chamadas == []         # sem GEMINI_API_KEY nunca chama a IA
    monkeypatch.setenv("GEMINI_API_KEY", "gm")
    rede.respostas["generativelanguage.googleapis.com"] = lambda r: (200, {"candidates": [{"content": {"parts": [{"text": json.dumps({"texto": "zzzz"})}]}}]})
    r = c.get("/eventos/busca", params={"q": "zzzz qqqq"})
    assert r.status_code == 200 and rede.hosts() == ["generativelanguage.googleapis.com"]
    assert c.get("/eventos/busca", params={"q": "zzzz", "ia": "nao"}).status_code == 200
    assert len(rede.chamadas) == 1


def test_email_sendgrid(rede, monkeypatch):
    monkeypatch.setenv("TURIZ_EMAIL_BACKEND", "sendgrid")
    assert email.enviar("verificar_email", "a@b.c", "123") is False             # sem chave: não envia, não quebra
    monkeypatch.setenv("SENDGRID_API_KEY", "sg")
    monkeypatch.setenv("TURIZ_EMAIL_DE", "nao-responda@turiz.example")
    rede.respostas["api.sendgrid.com"] = lambda r: (202, {})
    assert email.enviar("verificar_email", "a@b.c", "123") is True
    corpo = json.loads(rede.chamadas[0].content)
    assert corpo["personalizations"][0]["to"][0]["email"] == "a@b.c" and "123" in corpo["content"][0]["value"]


def _ctx_seatgeek(handler, monkeypatch, com_chave=True):
    if com_chave:
        monkeypatch.setenv("SEATGEEK_CLIENT_ID", "sg-id-secreto")
    else:
        monkeypatch.delenv("SEATGEEK_CLIENT_ID", raising=False)
    st = Estatisticas()
    req = Requisitor(client=httpx.Client(transport=httpx.MockTransport(handler)), intervalo=0, espera_base=0, espera_max=0, stats=st)
    return Contexto(slug="seatgeek", config={}, requisitor=req, stats=st, agora=datetime(2026, 12, 1, tzinfo=timezone.utc))


def test_seatgeek_sem_chave(monkeypatch):
    def h(r):
        raise AssertionError("não deveria chamar a rede")
    with pytest.raises(SemCredencial):
        list(seatgeek.SeatGeek().coletar(_ctx_seatgeek(h, monkeypatch, False)))


def test_seatgeek_pagina_e_normaliza(monkeypatch):
    def ev(i):
        return {"id": i, "title": f"Show {i}", "datetime_utc": "2026-12-20T23:00:00", "type": "concert", "url": f"https://seatgeek.com/e/{i}",
                "venue": {"id": 9, "name": "Allianz Parque", "city": "São Paulo", "state": "SP", "country": "BR", "timezone": "America/Sao_Paulo",
                          "location": {"lat": -23.527, "lon": -46.678}},
                "performers": [{"id": 1, "name": "Banda", "image": "https://img/b.jpg", "genres": [{"name": "Rock"}]}],
                "stats": {"lowest_price": 50, "highest_price": 200}}
    paginas = {"1": [ev(1), ev(2)], "2": [ev(3)]}

    def h(r):
        assert r.url.params["client_id"] == "sg-id-secreto"
        return httpx.Response(200, json={"events": paginas[r.url.params["page"]], "meta": {"total": 3}})
    ctx = _ctx_seatgeek(h, monkeypatch)
    ctx.config = {"tamanho_pagina": 2}
    evs = list(seatgeek.SeatGeek().coletar(ctx))
    assert [e.fonte_id for e in evs] == ["1", "2", "3"]
    e = evs[0]
    assert e.local.nome == "Allianz Parque" and e.inicio.utcoffset() == timedelta(hours=-3) and "Rock" in e.categorias
    assert e.preco_min == 50 and e.artistas[0].nome == "Banda"


def test_log_de_acesso_sem_coordenadas():
    import logging
    from app.integracoes.api import SemCoordenadasNoLog
    r = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', ("1.2.3.4:1", "GET", "/geo/rota?de_lat=-23.5&de_lon=-46.6", "1.1", 200), None)
    SemCoordenadasNoLog().filter(r)
    assert "-23.5" not in r.getMessage() and "/geo/rota" in r.getMessage()
    r2 = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', ("1.2.3.4:1", "GET", "/eventos?q=rock", "1.1", 200), None)
    SemCoordenadasNoLog().filter(r2)
    assert "q=rock" in r2.getMessage()


def test_disponiveis_publico_so_booleanos(rede, monkeypatch):
    monkeypatch.setenv("ORS_API_KEY", "segredo-ors")
    r = c.get("/integracoes/disponiveis")
    assert r.status_code == 200 and "segredo-ors" not in r.text and "ORS_API_KEY" not in r.text
    d = r.json()
    assert d["rota_a_pe"] and d["isocrona"] and not d["onibus"] and not d["busca_ia"]
    assert all(isinstance(v, bool) for v in d.values())


def test_proximos_esconde_censo_e_nomes_genericos(rede):
    _lugar(fid="gen-ok", nome="Bar Real", lat=-21.30001, lon=-44.30001)
    _lugar(fid="gen-tipo", nome="Bar (sem nome comercial registrado)", lat=-21.30002, lon=-44.30002, extra={"sem_nome_comercial": True})
    _lugar(fid="gen-fechado", nome="Bar Fechado", lat=-21.30003, lon=-44.30003, extra={"ativo": False})
    with SessionLocal() as db:
        db.add(Lugar(fonte="ibge", fonte_id="gen-ibge-teste", tipo="bar", nome="Bar Censo", lat=-21.30004, lon=-44.30004))
        db.commit()
    p = {"lat": -21.3, "lon": -44.3, "raio_m": 200}
    assert [i["nome"] for i in c.get("/geo/proximos", params=p).json()["itens"]] == ["Bar Real"]
    assert c.get("/geo/proximos", params={**p, "todos": "true"}).json()["total"] == 4
    with SessionLocal() as db:
        from sqlalchemy import delete
        db.execute(delete(Lugar).where(Lugar.fonte == "ibge", Lugar.fonte_id == "gen-ibge-teste"))
        db.commit()


def test_contexto_nao_expoe_detalhe_do_erro(rede, monkeypatch):
    """Erro de um provedor vira aviso genérico na resposta; o detalhe fica só no log."""
    lid = _lugar(fid="ctx-erro", lat=-23.5, lon=-46.6, extra={})
    rede.respostas["brasilapi.com.br"] = lambda r: (200, [])

    def quebra(*a, **kw):
        raise ValueError("could not convert string to float: 'detalhe-interno-xyz'")

    monkeypatch.setattr(api.contexto, "clima", quebra)
    monkeypatch.setattr(api.contexto, "sol", lambda *a, **kw: (_ for _ in ()).throw(api.base.Indisponivel("Provedor X: detalhe-interno-xyz")))
    r = c.get(f"/lugares/{lid}/contexto")
    assert r.status_code == 200
    d = r.json()
    assert d["clima"] == {"indisponivel": "serviço indisponível agora"} and d["sol"] == {"indisponivel": "serviço indisponível agora"}
    assert "detalhe-interno-xyz" not in r.text
