#!/usr/bin/env python3
"""Junta fotos CANDIDATAS dos espaços de evento sem foto (espacos.json) para revisão humana. Nada entra no app sozinho.
Fontes: site oficial (lista abaixo ou campo website do OpenStreetMap) e Wikimedia Commons (com autor e licença).
Respeita robots.txt, espera entre pedidos e não contorna bloqueios. Saída: saida/*.jpg e saida/meta.json."""
import html, io, json, os, re, time, urllib.parse, urllib.request, urllib.robotparser
from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, "saida")
UA = "TurizFotosBot/1.0 (+https://github.com/felponesx/turiz)"
SITES = {
    "Distrito Anhembi": "https://distritoanhembi.com.br/", "Centro de Convenções Rebouças": "https://convencoesreboucas.com.br/",
    "Teatro UNICID": "https://teatrounicid.com.br/", "Carioca Club Pinheiros": "https://www.cariocaclub.com.br/",
    "Bourbon Street Music Club": "https://www.bourbonstreet.com.br/", "Casa Natura Musical": "https://casanaturamusical.com.br/",
    "Audio": "https://audiosp.com.br/", "Teatro Bradesco": "https://teatrobradesco.com.br/",
    "Tokio Marine Hall": "https://www.tokiomarinehall.com.br/",
}
rob = {}


def get(url, limite=12_000_000):
    url = urllib.parse.quote(url, safe=":/?&=%#+,;@!$'()*[]~-_.")
    for _ in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25).read(limite)
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            espera = e.headers.get("retry-after") or "30"
            time.sleep(min(int(espera) if espera.isdigit() else 30, 90))
    raise OSError("limite de requisições")


def pode(url):
    p = urllib.parse.urlsplit(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in rob:
        r = urllib.robotparser.RobotFileParser()
        try:
            r.parse(get(base + "/robots.txt").decode("utf-8", "ignore").splitlines())
        except urllib.error.HTTPError as e:
            r.allow_all, r.disallow_all = e.code not in (401, 403), e.code in (401, 403)
        except Exception:
            r.disallow_all = True
        rob[base] = r
    return rob[base].can_fetch(UA, url)


def api(url, params):
    time.sleep(2)
    return json.loads(get(url + "?" + urllib.parse.urlencode(params)))


def site_osm(nome):
    res = api("https://nominatim.openstreetmap.org/search",
              {"q": f"{nome}, São Paulo", "format": "jsonv2", "extratags": 1, "limit": 1, "countrycodes": "br"})
    tags = (res[0].get("extratags") or {}) if res else {}
    s = tags.get("website") or tags.get("contact:website")
    if s and not re.search(r"facebook|instagram|google", s):
        return s if s.startswith("http") else "https://" + s


def do_site(site):
    paginas, urls = [site], []
    for i, pg in enumerate(paginas):
        if i >= 3 or not pode(pg):
            continue
        time.sleep(1)
        try:
            t = get(pg, 3_000_000).decode("utf-8", "ignore")
        except Exception as e:
            print("  página", pg, str(e)[:80])
            continue
        if i == 0:
            for a in re.findall(r'href=["\']([^"\'#]+)["\']', t):
                a = urllib.parse.urljoin(pg, a)
                if (urllib.parse.urlsplit(a).netloc == urllib.parse.urlsplit(pg).netloc and a not in paginas and len(paginas) < 3
                        and re.search(r"sobre|a-casa|o-teatro|espaco|estrutura|galeria|quem-somos|salas", a, re.I)
                        and not re.search(r"\.(jpe?g|png|css|js|pdf)", a, re.I)):
                    paginas.append(a)
        achadas = re.findall(r'property=["\']og:image["\'][^>]*content=["\']([^"\']+)', t)
        achadas += re.findall(r'(?:src|data-src|data-lazy-src|href)=["\']([^"\']+?\.(?:jpe?g|webp|png)(?:\?[^"\']*)?)["\']', t, re.I)
        achadas += re.findall(r'url\(["\']?([^"\')]+?\.(?:jpe?g|webp))', t, re.I)
        for u in achadas:
            u = urllib.parse.urljoin(pg, html.unescape(u))
            if u.startswith("http") and not re.search(r"logo|icon|favicon|selo|sprite", u, re.I) and u not in [x[0] for x in urls]:
                urls.append((u, {"fonte": "site", "pagina": pg}))
    return urls[:40]


def do_commons(nome):
    r = api("https://commons.wikimedia.org/w/api.php", {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 4,
        "gsrsearch": f'"{nome}" filetype:bitmap', "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 960})
    saida = []
    for p in sorted((r.get("query") or {}).get("pages", {}).values(), key=lambda p: p["index"]):
        i = p["imageinfo"][0]
        m = i.get("extmetadata", {})
        g = lambda k: html.unescape(re.sub("<[^>]+>", "", m.get(k, {}).get("value", ""))).strip()
        saida.append((i["thumburl"], {"fonte": "commons", "pagina": i["descriptionurl"], "titulo": p["title"],
                                      "licenca": g("LicenseShortName"), "autor": g("Artist")}))
    return saida


def main():
    os.makedirs(SAIDA, exist_ok=True)
    espacos = json.load(open(os.path.join(AQUI, "espacos.json"), encoding="utf-8"))
    meta = {}
    for n, e in enumerate(espacos):
        nome = e["nome"]
        if nome == "Vários lugares da cidade":
            continue
        cand = []
        try:
            cand += do_commons(nome)
        except Exception as ex:
            print("  commons", str(ex)[:80])
        try:
            site = SITES.get(nome) or site_osm(nome)
            if site:
                cand += do_site(site)
        except Exception as ex:
            print("  site", str(ex)[:80])
        q = {"commons": 0, "site": 0}
        for url, info in cand:
            f = info["fonte"]
            if q[f] >= (3 if f == "commons" else 6):
                continue
            try:
                if f == "site" and not pode(url):
                    continue
                time.sleep(3 if f == "commons" else 0.5)
                im = Image.open(io.BytesIO(get(url)))
                w, h = im.size
                if w < 500 or h < 280 or not 0.9 < w / h < 2.6:
                    continue
                im = im.convert("RGB")
                im.thumbnail((800, 800))
                arq = f"{n:02d}_{f[0]}{q[f]}.jpg"
                im.save(os.path.join(SAIDA, arq), quality=72)
                meta[arq] = {"espaco": nome, "url": url, **info}
                q[f] += 1
            except Exception:
                pass
        print(n, nome, q, flush=True)
        json.dump(meta, open(os.path.join(SAIDA, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
