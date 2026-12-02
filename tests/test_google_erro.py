import httpx
import pytest

from app.sources import google_places


def _cliente(status, corpo):
    def handler(request):
        return httpx.Response(status, json=corpo)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_403_mostra_motivo_do_google_sem_ecoar_a_chave():
    chave = "AIzaSECRETKEY123"
    corpo = {"error": {"message": f"API key {chave} is not valid for Places API (New)"}}
    with pytest.raises(RuntimeError) as exc:
        google_places.coletar([(-23.55, -46.63)], chave=chave, client=_cliente(403, corpo))
    msg = str(exc.value)
    assert "HTTP 403" in msg and "not valid" in msg
    assert chave not in msg
