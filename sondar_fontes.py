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
    with cliente_http() as cli:
        for url, padrao in (("https://www.sympla.com.br/eventos/sao-paulo-sp/gastronomico", r"sympla\.com\.br/evento/"), ("https://www.clubedoingresso.com/", r"/evento/"),
                            ("https://bluenotesp.com/", r"/shows/.+"), ("https://catracalivre.com.br/agenda/", r"/agenda/.+")):
            r = sites.obter(cli, url)
            links = [u for u in dict.fromkeys(urljoin(str(r.url), h) for h in re.findall(r'href="([^"#]+)"', r.text)) if re.search(padrao, u)]
            print("#", url, len(links), links[:2])
            for u in links[:2]:
                if not sites.permitido(u, cli):
                    print("  robots não permite"); continue
                time.sleep(4)
                t = sites.obter(cli, u).text
                print("  bytes", len(t), "| ld:", re.findall(r'"@type"\s*:\s*"([A-Za-z]+)"', t)[:8], "| next:", "__NEXT_DATA__" in t)
                for k in ("startDate", "start_date", "startsAt", "datetime=", "og:title", "og:image"):
                    m = re.search(re.escape(k) + r".{0,110}", t)
                    if m:
                        print("   ", m.group(0)[:130])


if __name__ == "__main__":
    main()
