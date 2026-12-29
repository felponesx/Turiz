"""Sonda candidatos a fonte de eventos sem chave: respeita robots.txt e conta JSON-LD de evento (listagem + páginas)."""
import collections
import re
import time
from urllib.parse import urljoin, urlparse

from app.eventos.conectores.base import cliente_http
from app.sources import sites

CANDIDATOS = [
    "https://www.sympla.com.br/eventos/sao-paulo-sp",
    "https://www.sympla.com.br/eventos/sao-paulo-sp/gastronomico",
    "https://www.sympla.com.br/eventos/sao-paulo-sp/stand-up-comedy",
    "https://www.eventim.com.br/city/sao-paulo-1763/",
    "https://www.ingresse.com/",
    "https://shotgun.live/pt-br/cities/sao-paulo",
    "https://www.sescsp.org.br/programacao/",
    "https://guia.folha.uol.com.br/",
    "https://catracalivre.com.br/agenda/",
    "https://www.clubedoingresso.com/",
    "https://www.comedians.com.br/",
    "https://bluenotesp.com/",
    "https://casanaturamusical.com.br/programacao/",
    "https://vibrasaopaulo.com/programacao/",
    "https://www.ingressorapido.com.br/",
    "https://www.ticketsports.com.br/",
    "https://www.even3.com.br/eventos/",
    "https://www.ccsp.art.br/programacao/",
]


def main():
    import json
    def anda(o, caminho=""):
        if isinstance(o, dict):
            if "startDate" in o:
                print("  CAMINHO", caminho, "| chaves:", list(o)[:50])
                for k, v in o.items():
                    if k not in ("detail", "description"):
                        print("     ", k, "=", json.dumps(v, ensure_ascii=False)[:160])
                return True
            return any(anda(v, caminho + "/" + k) for k, v in o.items())
        if isinstance(o, list):
            return any(anda(v, caminho + "/" + str(i)) for i, v in enumerate(o[:40]))
        return False
    with cliente_http() as cli:
        for u in ("https://www.sympla.com.br/evento/ceia-de-ano-novo-hotel-melia-paulista/3554315", "https://bluenotesp.com/shows/dominic-miller/"):
            t = sites.obter(cli, u).text
            print("#", u)
            for tipo, corpo in re.findall(r"<script([^>]*)>(.*?)</script>", t, re.S):
                if "startDate" in corpo:
                    print("  script", tipo[:80])
                    try:
                        anda(json.loads(corpo))
                    except ValueError:
                        print("  não é JSON:", corpo[:600])
            time.sleep(4)


if __name__ == "__main__":
    main()
