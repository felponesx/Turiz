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
        for url in CANDIDATOS:
            try:
                if not sites.permitido(url, cli):
                    print(url, "| robots.txt não permite", flush=True)
                    continue
                r = sites.obter(cli, url)
                if r.status_code != 200:
                    print(url, "| HTTP", r.status_code, flush=True)
                    continue
                _, evs = sites.extrair(r.text, url, "evento")
                base = urlparse(str(r.url)).netloc
                links = [urljoin(str(r.url), h) for h in re.findall(r'href="([^"#]+)"', r.text)]
                links = [u for u in dict.fromkeys(links) if urlparse(u).netloc.endswith(base.removeprefix("www.")) and len(urlparse(u).path) > 15
                         and re.search(r"event|programacao|show|agenda|artist", u, re.I)]
                prefixos = collections.Counter("/" + urlparse(u).path.split("/")[1] + "/" for u in links).most_common(4)
                achados = 0
                for u in links[:4]:
                    if sites.permitido(u, cli):
                        time.sleep(4)
                        rd = sites.obter(cli, u)
                        if rd.status_code == 200:
                            achados += bool(sites.extrair(rd.text, u, "evento")[1])
                exemplo = {k: str(v)[:60] for k, v in evs[0].items() if v} if evs else ""
                print(url, "| na listagem:", len(evs), "| páginas com evento:", achados, "de", len(links[:4]), "|", prefixos, "|", exemplo, flush=True)
            except Exception as e:  # sonda: registra e segue
                print(url, "|", type(e).__name__, str(e)[:100], flush=True)
            time.sleep(3)


if __name__ == "__main__":
    main()
