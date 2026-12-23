"""O painel mostra as fontes pelos 8 estados da Central (TURIZ V2). O mapa do JS (EST_CENTRAL_DE) tem de ser igual ao
ESTADO_CENTRAL do Python, para que um fontes.json antigo (sem estado_central) caia no mesmo estado que a API mostraria."""
import json
import re
from pathlib import Path

from omnidata.fontes import ESTADO_CENTRAL, STATUS_ROTULO

APP = (Path(__file__).resolve().parents[2] / "painel" / "app.js").read_text(encoding="utf-8")
OITO = ["Funcionando", "Parcial", "Desativada", "Aguardando credencial", "Aguardando autorização", "Bloqueada", "Com falhas", "Substituída por fonte alternativa"]


def _objeto_js(nome):
    corpo = re.search(r"const " + nome + r" = (\{[^}]*\});", APP).group(1)
    return json.loads(re.sub(r"(\w+):", r'"\1":', corpo))


def test_mapa_do_painel_igual_ao_python():
    assert _objeto_js("EST_CENTRAL_DE") == ESTADO_CENTRAL


def test_todo_status_cai_em_um_dos_oito():
    assert set(STATUS_ROTULO) == set(ESTADO_CENTRAL)
    assert set(ESTADO_CENTRAL.values()) <= set(OITO)
    lista = json.loads(re.search(r"const ESTADOS_CENTRAL = (\[[^\]]*\]);", APP).group(1))
    assert lista == OITO
