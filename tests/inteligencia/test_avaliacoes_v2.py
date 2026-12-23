"""Avaliação verificada: só quem tem experiência XP ACEITA no lugar; uma por experiência; comentário vai para moderação; sem dado pessoal."""
import os
os.environ.setdefault("TURIZ_HMAC_KEY", "k" * 40)
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Lugar
from tests.seguranca.test_notificacoes_privacidade_xp import ADM, chave_nfce, pessoa


def _lugar():
    with SessionLocal() as db:
        l = Lugar(fonte="osm", fonte_id=f"node/v2-{os.urandom(4).hex()}", tipo="restaurante", nome="Casa Fictícia", lat=-23.56, lon=-46.65)
        db.add(l)
        db.commit()
        return l.id


def test_avaliacao_exige_experiencia_aceita():
    a, uid, _ = pessoa("av")
    lid = _lugar()
    corpo = {"lugar_id": lid, "nota_comida": 5, "nota_ambiente": 4, "nota_atendimento": 4}
    assert TestClient(app).post("/v2/avaliacoes", json=corpo).status_code in (401, 403)           # sem sessão
    assert a.post("/v2/avaliacoes", json=corpo).status_code == 403                                  # sem experiência
    eid = a.post("/xp/notas", json={"texto_qr": chave_nfce(), "lugar": f"api-{lid}"}).json()["id"]
    assert a.post("/v2/avaliacoes", json=corpo).status_code == 403                                  # experiência ainda pendente
    assert TestClient(app).post(f"/xp/admin/{eid}/decisao", headers=ADM, json={"status": "aceita"}).status_code == 200
    r = a.post("/v2/avaliacoes", json=corpo)
    assert r.status_code == 201 and r.json()["status"] == "publicada" and r.json()["verificada"] is True
    assert a.post("/v2/avaliacoes", json=corpo).status_code == 409                                  # uma avaliação por experiência
    eid2 = a.post("/xp/notas", json={"texto_qr": chave_nfce(), "lugar": f"api-{lid}"}).json()["id"]
    TestClient(app).post(f"/xp/admin/{eid2}/decisao", headers=ADM, json={"status": "aceita"})
    assert a.post("/v2/avaliacoes", json={**corpo, "comentario": "me liga 11 98888-7777"}).status_code == 422   # dado pessoal recusado
    r = a.post("/v2/avaliacoes", json={**corpo, "comentario": "Massa fresca muito boa"})
    assert r.status_code == 201 and r.json()["status"] == "pendente"                               # comentário passa por moderação
