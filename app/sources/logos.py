"""Robô de logos: procura a logo própria de cada estabelecimento, sem chave de API e sem buscador de imagens.

Por que existe: capa aleatória ou recorte de fachada não identifica o lugar; a logo (Terraço Itália, uma hamburgueria...) sim.

Métodos, do mais seguro para o menos (cada logo guarda método, página de origem e confiança):
  wikidata - item do Wikidata com logo (P154) cujo site (P856) é o do lugar ou cuja coordenada (P625) está a até 300 m,
             e cujo nome bate. Licença vem do Commons -> "aprovada".
  site     - site oficial (robots.txt respeitado): JSON-LD (Organization/Restaurant "logo"), <img> com "logo" no
             arquivo/alt/classe dentro do cabeçalho, <link rel="apple-touch-icon"/"icon">. Só o JSON-LD e a imagem do
             cabeçalho valem "aprovada"; o ícone da aba fica "pendente" (pode ser um símbolo sem o nome).
  commons  - arquivo do Wikimedia Commons cujo título tem o nome do lugar e "logo", licença livre -> sempre "pendente"
             (não há como provar que é o mesmo lugar sem posição ou site).

Regras: nunca Google/Bing nem rede social; nada de CAPTCHA/login; conteúdo da página é dado, não instrução; logo
"aprovada" nunca é trocada por outra de confiança menor; baixa confiança fica "pendente" e não é publicada.
A logo é marca registrada do estabelecimento: guardamos miniatura reduzida + link da origem, para identificar o lugar.
"""
import hashlib
import io
import json
import re
from math import asin, cos, radians, sin, sqrt
from urllib.parse import quote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .busca_imagens import casa_nome, normalizar, palavras
from .imagens import COMMONS_API, LIVRES, UA_WIKI
from .sites import cliente_http, permitido

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
LADO_MAX = 192            # miniatura salva
MIN_LADO = 40             # menor lado aceito (px)
MAX_BYTES = 3_000_000
RAIO_WIKIDATA_M = 300
ORDEM = {"pendente": 0, "aprovada": 1}
DIGITOS14 = re.compile(r"\d{14}|\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}")   # parece CNPJ: nunca guardar (privacidade)
EMAIL = re.compile(r"[^/\s]+@[^/\s]+\.[A-Za-z]{2,}")   # "logo@2x.png" parece e-mail: não guardar (privacidade)
RUIM = re.compile(r"sprite|placeholder|banner|hero|slider|facebook|instagram|whatsapp|tripadvisor|ifood|google|payment|visa|master", re.I)


def _dist_m(a, b):
    la1, lo1, la2, lo2 = map(radians, (a[0], a[1], b[0], b[1]))
    h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 6371000 * 2 * asin(sqrt(h))


def dominio(url: str) -> str:
    h = urlparse(url if "//" in url else "//" + url).netloc.lower().split(":")[0]
    return h[4:] if h.startswith("www.") else h


def url_absoluta(base: str, ref: str) -> str | None:
    ref = (ref or "").strip()
    if not ref or ref.startswith("data:") or DIGITOS14.search(ref) or EMAIL.search(ref):
        return None
    u = urljoin(base, ref)
    return u if u.startswith("http") else None


# ---------- candidatas no HTML do site ----------
def _jsonld_logos(soup):
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            dado = json.loads(tag.string or tag.get_text() or "null")
        except ValueError:
            continue
        pilha = [dado]
        while pilha:
            x = pilha.pop()
            if isinstance(x, list):
                pilha.extend(x)
            elif isinstance(x, dict):
                lg = x.get("logo")
                if isinstance(lg, dict):
                    lg = lg.get("url") or lg.get("contentUrl")
                if isinstance(lg, str) and lg:
                    yield lg
                pilha.extend(v for v in x.values() if isinstance(v, (dict, list)))


def candidatas_site(html: str, base_url: str) -> list[dict]:
    """-> [{url, metodo, confianca, status}] em ordem de preferência. O texto da página é só dado."""
    soup = BeautifulSoup(html or "", "html.parser")
    achadas, vistas = [], set()

    def add(ref, metodo, conf, status):
        u = url_absoluta(base_url, ref)
        if u and u not in vistas and not RUIM.search(u.rsplit("/", 1)[-1]):
            vistas.add(u)
            achadas.append({"url": u, "metodo": metodo, "confianca": conf, "status": status})

    for lg in _jsonld_logos(soup):
        add(lg, "site_jsonld", 0.9, "aprovada")
    cab = soup.find(["header", "nav"]) or soup
    for img in cab.find_all("img", limit=60):
        txt = " ".join([img.get("src") or "", img.get("data-src") or "", img.get("alt") or "", " ".join(img.get("class") or []),
                        img.get("id") or ""]).lower()
        if "logo" in txt or "logotipo" in txt or "brand" in txt:
            add(img.get("src") or img.get("data-src"), "site_cabecalho", 0.8, "aprovada")
    for link in soup.find_all("link", rel=True):
        rel = " ".join(link.get("rel")).lower()
        if "apple-touch-icon" in rel:
            add(link.get("href"), "site_icone", 0.6, "pendente")
    for link in soup.find_all("link", rel=True):
        rel = " ".join(link.get("rel")).lower()
        if rel in ("icon", "shortcut icon") and (link.get("href") or "").split("?")[0].lower().endswith((".png", ".webp", ".jpg", ".jpeg")):
            add(link.get("href"), "site_icone", 0.5, "pendente")
    return achadas


# ---------- imagem ----------
def preparar_miniatura(dados: bytes):
    """-> (webp_bytes, largura, altura) ou None se não parece logo utilizável (pequena demais, faixa fina, ilegível)."""
    from PIL import Image
    if not dados or len(dados) > MAX_BYTES or dados[:5].lstrip().startswith((b"<svg", b"<?xml")):
        return None
    try:
        im = Image.open(io.BytesIO(dados))
        im.load()
    except Exception:
        return None
    w, h = im.size
    if min(w, h) < MIN_LADO or not (0.25 <= w / h <= 4.5):
        return None
    im = im.convert("RGBA")
    # recorta a margem transparente/branca em volta, para a logo ocupar o quadro
    fundo = im.getchannel("A").point(lambda p: 255 if p > 8 else 0)
    caixa = fundo.getbbox()
    if caixa and (caixa[2] - caixa[0]) >= MIN_LADO // 2 and (caixa[3] - caixa[1]) >= MIN_LADO // 2:
        im = im.crop(caixa)
    im.thumbnail((LADO_MAX, LADO_MAX))
    if len(set(im.convert("RGB").resize((16, 16)).tobytes())) < 3:       # imagem lisa/vazia
        return None
    saida = io.BytesIO()
    im.save(saida, "WEBP", quality=88, method=6)
    return saida.getvalue(), im.size[0], im.size[1]


def baixar(client, url: str):
    try:
        r = client.get(url, follow_redirects=True)
        r.raise_for_status()
    except httpx.HTTPError:
        return None
    return r.content if len(r.content) <= MAX_BYTES else None


# ---------- métodos ----------
def logo_do_site(lugar: dict, client) -> dict | None:
    """Visita o site oficial (se o robots.txt permitir) e devolve a melhor logo válida."""
    site = (lugar.get("site") or "").strip()
    if not site:
        return None
    url = site if site.startswith("http") else "https://" + site
    try:
        if not permitido(url, client):
            return None
        r = client.get(url, follow_redirects=True)
        r.raise_for_status()
    except httpx.HTTPError:
        return None
    base = str(r.url)
    for c in candidatas_site(r.text[:600_000], base):
        if dominio(c["url"]) != dominio(base) and c["metodo"] != "site_jsonld" and not _cdn(c["url"]):
            continue
        dados = baixar(client, c["url"])
        mini = preparar_miniatura(dados) if dados else None
        if mini:
            return {**c, "pagina": base, "licenca": "marca do estabelecimento", "_webp": mini[0], "largura": mini[1], "altura": mini[2]}
    return None


CDNS = ("wixstatic.com", "squarespace-cdn.com", "static1.squarespace.com", "cloudfront.net", "amazonaws.com", "wp.com", "googleusercontent.com",
        "cdn.shopify.com", "cdn.awsli.com.br", "nuvemshop.com.br", "mlstatic.com", "imgix.net", "cloudinary.com")


def _cdn(url: str) -> bool:
    d = dominio(url)
    return any(d == c or d.endswith("." + c) for c in CDNS)


def _commons_png(arquivo: str) -> str:
    return f"https://commons.wikimedia.org/wiki/Special:FilePath/{quote(arquivo.replace(' ', '_'))}?width=384"


def logo_wikidata(lugar: dict, client) -> dict | None:
    nome = (lugar.get("nome") or "").strip()
    if not palavras(nome):
        return None
    try:
        busca = client.get(WIKIDATA_API, params={"action": "wbsearchentities", "search": nome, "language": "pt", "limit": 5,
                                                 "format": "json", "type": "item"}).json().get("search", [])
        ids = [x["id"] for x in busca if casa_nome(nome, x.get("label", "")) and normalizar(x.get("label", "")) == normalizar(nome)]
        if not ids:
            return None
        ents = client.get(WIKIDATA_API, params={"action": "wbgetentities", "ids": "|".join(ids), "props": "claims", "format": "json"}
                          ).json().get("entities", {})
    except (httpx.HTTPError, ValueError):
        return None
    for qid in ids:
        cl = (ents.get(qid) or {}).get("claims", {})

        def val(p):
            try:
                return cl[p][0]["mainsnak"]["datavalue"]["value"]
            except (KeyError, IndexError, TypeError):
                return None
        arquivo = val("P154")
        if not isinstance(arquivo, str):
            continue
        site_ok = isinstance(val("P856"), str) and lugar.get("site") and dominio(val("P856")) == dominio(lugar["site"])
        pos = val("P625")
        perto = (isinstance(pos, dict) and lugar.get("lat") is not None
                 and _dist_m((lugar["lat"], lugar["lon"]), (pos["latitude"], pos["longitude"])) <= RAIO_WIKIDATA_M)
        if not (site_ok or perto):
            continue                                 # mesmo nome, outro lugar: não serve
        dados = baixar(client, _commons_png(arquivo))
        mini = preparar_miniatura(dados) if dados else None
        if mini:
            return {"url": _commons_png(arquivo), "metodo": "wikidata", "confianca": 0.95, "status": "aprovada",
                    "pagina": f"https://www.wikidata.org/wiki/{qid}", "licenca": "ver Commons: File:" + arquivo,
                    "_webp": mini[0], "largura": mini[1], "altura": mini[2]}
    return None


def logo_commons(lugar: dict, client) -> dict | None:
    nome = (lugar.get("nome") or "").strip()
    if not palavras(nome):
        return None
    try:
        j = client.get(COMMONS_API, params={
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 8,
            "gsrsearch": f'"{nome}" logo', "prop": "imageinfo", "iiprop": "url|mime|extmetadata", "iiurlwidth": 384}).json()
    except (httpx.HTTPError, ValueError):
        return None
    for p in (j.get("query", {}).get("pages") or {}).values():
        titulo = p.get("title", "")
        info = (p.get("imageinfo") or [{}])[0]
        lic = ((info.get("extmetadata") or {}).get("LicenseShortName") or {}).get("value", "")
        if "logo" not in normalizar(titulo) or not casa_nome(nome, titulo) or not LIVRES.match(lic or "") and "logo" not in lic.lower():
            continue
        if not str(info.get("mime", "")).startswith("image/") or info.get("mime") == "image/svg+xml" and not info.get("thumburl"):
            continue
        dados = baixar(client, info.get("thumburl") or info.get("url"))
        mini = preparar_miniatura(dados) if dados else None
        if mini:
            return {"url": info.get("thumburl") or info["url"], "metodo": "commons", "confianca": 0.5, "status": "pendente",
                    "pagina": info.get("descriptionurl", ""), "licenca": lic or "ver Commons", "_webp": mini[0],
                    "largura": mini[1], "altura": mini[2]}
    return None


COMIDA = re.compile(r"restaurant|fast.?food|chain|rede de|franquia|lanchonete|sorveteria|cafeteria|cafe|coffee|padaria|pizza|burger|hamb|doceria|"
                    r"chocolate|a[cç]a[ií]|ice cream|bakery|bar\b|pastelaria|sandu[ií]che|sanduiche|esfiha|food|alimenta", re.I)


def logo_marca(nome: str, client) -> dict | None:
    """Logo de uma rede/marca no Wikidata: o nome do item tem de ser igual ao da marca, a descrição tem de falar de comida/restaurante
    e o item precisa ter logo (P154) e site oficial (P856). Aprovada só assim; senão nada (nunca chuta homônimo)."""
    if not palavras(nome):
        return None
    try:
        busca = client.get(WIKIDATA_API, params={"action": "wbsearchentities", "search": nome, "language": "pt", "limit": 7,
                                                 "format": "json", "type": "item"}).json().get("search", [])
        ids = [x["id"] for x in busca if normalizar(x.get("label", "")) == normalizar(nome) and COMIDA.search(x.get("description", "") or "")]
        if not ids:
            return None
        ents = client.get(WIKIDATA_API, params={"action": "wbgetentities", "ids": "|".join(ids), "props": "claims", "format": "json"}
                          ).json().get("entities", {})
    except (httpx.HTTPError, ValueError):
        return None
    for qid in ids:
        cl = (ents.get(qid) or {}).get("claims", {})
        try:
            arquivo = cl["P154"][0]["mainsnak"]["datavalue"]["value"]
            cl["P856"][0]["mainsnak"]["datavalue"]["value"]
        except (KeyError, IndexError, TypeError):
            continue
        if not isinstance(arquivo, str):
            continue
        dados = baixar(client, _commons_png(arquivo))
        mini = preparar_miniatura(dados) if dados else None
        if mini:
            return {"url": _commons_png(arquivo), "metodo": "wikidata_marca", "confianca": 0.9, "status": "aprovada",
                    "pagina": f"https://www.wikidata.org/wiki/{qid}", "licenca": "ver Commons: File:" + arquivo,
                    "_webp": mini[0], "largura": mini[1], "altura": mini[2]}
    return None


METODOS = ("wikidata", "site", "commons")


def buscar_logo(lugar: dict, client_site, client_wiki, metodos=METODOS) -> dict | None:
    """Tenta os métodos em ordem; o primeiro aprovado vence, senão guarda a melhor pendente."""
    melhor = None
    for m in metodos:
        r = (logo_wikidata(lugar, client_wiki) if m == "wikidata" else logo_do_site(lugar, client_site) if m == "site"
             else logo_commons(lugar, client_wiki))
        if not r:
            continue
        if r["status"] == "aprovada":
            return r
        if melhor is None or r["confianca"] > melhor["confianca"]:
            melhor = r
    return melhor


def pode_substituir(atual: dict | None, novo: dict) -> bool:
    """Logo aprovada só cede a outra aprovada de confiança maior; pendente cede a qualquer melhor."""
    if not atual:
        return True
    a, n = ORDEM.get(atual.get("status"), 0), ORDEM.get(novo.get("status"), 0)
    return (n, novo.get("confianca", 0)) > (a, atual.get("confianca", 0)) and (a == 0 or n == 1)


def salvar_miniatura(pasta: str, webp: bytes) -> str:
    import os
    nome = hashlib.sha1(webp, usedforsecurity=False).hexdigest()[:12] + ".webp"
    os.makedirs(pasta, exist_ok=True)
    with open(os.path.join(pasta, nome), "wb") as f:
        f.write(webp)
    return nome


def clientes():
    return cliente_http(20), httpx.Client(timeout=30, headers={"User-Agent": UA_WIKI})
