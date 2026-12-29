import json

from app.sources import sites

URL = "https://www.sympla.com.br/evento/ceia-exemplo/1"


def _pagina(**extra):
    evento = {"name": "Ceia Exemplo", "published": True, "cancelled": False, "strippedDetail": "contato@exemplo.com",
              "startDateMultiFormat": {"ISO8601": "2027-03-01T20:00:00-03:00"},
              "eventsAddress": {"name": "Hotel Exemplo", "address": "Avenida Paulista", "addressNum": "10", "city": "São Paulo"},
              "images": {"logoLarge": "https://images.sympla.com.br/x-lg.png"}, **extra}
    dados = {"props": {"pageProps": {"hydrationData": {"eventHydration": {"event": evento}}}}}
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(dados)}</script>'


def test_le_evento_do_sympla_sem_texto_livre():
    _, [ev] = sites.extrair(_pagina(), URL, "evento")
    assert ev["titulo"] == "Ceia Exemplo" and ev["endereco"] == "Avenida Paulista 10, São Paulo"
    assert ev["descricao"] == "" and "@" not in json.dumps(ev, default=str)
    assert sites.da_cidade(ev, "São Paulo")


def test_ignora_cancelado_e_outros_sites():
    assert sites.extrair(_pagina(cancelled=True), URL, "evento")[1] == []
    assert sites.extrair(_pagina(), "https://exemplo.com/evento/1", "evento")[1] == []
