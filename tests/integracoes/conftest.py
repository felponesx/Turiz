"""Integrações com respostas SIMULADAS (httpx.MockTransport): provam o código, não as APIs reais."""
import json
import httpx
import pytest
from app.integracoes import base, transporte
from app.seguranca import limites

CHAVES = ("HGBRASIL_KEY", "CALENDARIFIC_API_KEY", "GEOAPIFY_API_KEY", "LOCATIONIQ_API_KEY", "OPENCAGE_API_KEY", "TOMTOM_API_KEY", "ORS_API_KEY",
          "SPTRANS_TOKEN", "PEXELS_API_KEY", "UNSPLASH_ACCESS_KEY", "ONESIGNAL_APP_ID", "ONESIGNAL_API_KEY", "GEMINI_API_KEY", "TURIZ_GEMINI",
          "GOOGLE_SAFE_BROWSING_KEY", "PAGESPEED_API_KEY", "OPEN_METEO_API_KEY", "SENDGRID_API_KEY", "SEATGEEK_CLIENT_ID")


class Rede:
    """Roteia requisições simuladas por host. `respostas[host]` = função(request) -> httpx.Response ou (status, json)."""

    def __init__(self):
        self.respostas, self.chamadas = {}, []

    def __call__(self, req: httpx.Request):
        self.chamadas.append(req)
        f = self.respostas.get(req.url.host)
        if f is None:
            raise AssertionError(f"chamada inesperada: {req.url.host}")
        r = f(req)
        if isinstance(r, httpx.Response):
            return r
        status, corpo = r
        return httpx.Response(status, content=json.dumps(corpo).encode(), headers={"content-type": "application/json"})

    def hosts(self):
        return [c.url.host for c in self.chamadas]


@pytest.fixture
def rede(monkeypatch):
    for k in CHAVES:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.delenv("TURIZ_INTEGRACOES", raising=False)
    r = Rede()
    monkeypatch.setattr(base, "TRANSPORTE", httpx.MockTransport(r))
    base.limpar_cache()
    transporte.reiniciar()
    limites.reiniciar_todos()          # falhas de autenticação de outros testes não podem bloquear estes
    yield r
    base.limpar_cache()
    transporte.reiniciar()
