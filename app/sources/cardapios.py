"""Bot de cardápios: acha o cardápio OFICIAL de cada lugar a partir do site do próprio estabelecimento.

O que guardamos (nunca o arquivo):
  jsonld    - o site publica o cardápio em schema.org (Menu/MenuSection/MenuItem): itens e preços, status "confirmado".
  osm_tag   - tag `website:menu` / `menu:url` do OpenStreetMap, status "confirmado".
  link_site - link "Cardápio"/"Menu" na página inicial (próprio site, plataforma de cardápio, PDF ou imagem), status "provavel".

  pagina_site / pdf_site - o bot abriu a página de cardápio (ou o PDF) achada no próprio site e leu os pratos e preços
              (app/sources/cardapio_itens.py), para o app mostrar o cardápio sem mandar a pessoa para fora. Status "provavel".

Respeita robots.txt em CADA endereço visitado (página inicial, página do cardápio e PDF), no máximo MAX_PAGINAS por site,
e não segue Instagram/Facebook (bloqueiam bots e os termos proíbem raspagem). Plataformas de delivery (iFood etc.) entram
só como LINK; não lemos o conteúdo delas. Os pratos só são lidos quando o nome do lugar aparece no endereço ou na página
(o site cadastrado no OSM às vezes é de outro estabelecimento). TripAdvisor e agregadores não são fonte (termos e robots.txt).
"""
import re
import time
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup
from collections import Counter
import unicodedata
from . import cardapio_itens as ci
from .sites import cliente_http, itens_jsonld, robots_detalhe

MAX_PAGINAS = 3                       # por site, além da página inicial: página(s) do cardápio e um PDF
_GENERICAS = set("""restaurante restaurant bar pub cafe cafeteria coffee lanchonete lanches pizzaria pizza padaria
    confeitaria doceria sorveteria hamburgueria burger burguer churrascaria sushi temakeria cozinha casa grill espeto
    boteco botequim choperia cervejaria emporio mercearia bistro trattoria cantina the and dos das del della unidade
    loja sao paulo""".split())

PLATAFORMAS = {
    "goomer": ("goomer.app", "goomer.com.br"), "menudino": ("menudino.com",), "anotaai": ("anota.ai",),
    "cardapioweb": ("cardapioweb.com",), "ifood": ("ifood.com.br",),
    "outro": ("neemo.com.br", "deliverydireto.com.br", "saipos.com", "wabiz.delivery", "cardapio.menu", "qrmenu", "pedidosnow"),
}
REDES = ("instagram.com", "facebook.com", "fb.com", "tiktok.com", "twitter.com", "x.com", "wa.me", "whatsapp.com", "linktr.ee")
_PALAVRA = re.compile(r"card[aá]pio|\bmenu\b|carta\s+de\s+(vinhos|bebidas|drinks)", re.I)
_CAMINHO = re.compile(r"/(card[aá]pio|menu|carta|cardapios)(/|\.|$|-)", re.I)


def _host(url: str) -> str:
    return (urlparse(url).netloc or "").lower().removeprefix("www.")


def _plataforma(url: str) -> str | None:
    h = _host(url)
    for nome, dominios in PLATAFORMAS.items():
        if any(h == d or h.endswith("." + d) or d in h for d in dominios):
            return nome
    return None


def _preco(o):
    if isinstance(o, list):
        o = o[0] if o else {}
    if isinstance(o, dict) and o.get("price") not in (None, ""):
        try:
            return float(str(o["price"]).replace(",", "."))
        except ValueError:
            return None
    return None


def itens_do_jsonld(html: str):
    """-> (url_do_menu, [itens]) a partir de Menu/hasMenu em schema.org. ('', []) se não houver."""
    url, itens = "", []
    for x in itens_jsonld(html):
        tipos = x.get("@type")
        tipos = tipos if isinstance(tipos, list) else [tipos]
        menu = x if "Menu" in tipos else None
        hm = x.get("hasMenu")
        if isinstance(hm, str):
            url = url or hm
        elif isinstance(hm, dict):
            menu = menu or hm
        elif isinstance(hm, list):
            menu = menu or next((m for m in hm if isinstance(m, dict)), None)
            url = url or next((m for m in hm if isinstance(m, str)), "")
        if not isinstance(menu, dict):
            continue
        url = url or str(menu.get("url") or "")
        secoes = menu.get("hasMenuSection") or []
        for sec in secoes if isinstance(secoes, list) else [secoes]:
            if not isinstance(sec, dict):
                continue
            its = sec.get("hasMenuItem") or []
            for it in its if isinstance(its, list) else [its]:
                if isinstance(it, dict) and it.get("name"):
                    itens.append({"secao": str(sec.get("name", "")), "nome": str(it["name"]), "descricao": str(it.get("description", "")),
                                  "preco": _preco(it.get("offers"))})
    vistos, unicos = set(), []
    for i in itens:                                        # o mesmo prato publicado duas vezes na mesma seção entra uma vez
        k = (i["secao"].strip().lower(), i["nome"].strip().lower(), i["preco"])
        if k not in vistos:
            vistos.add(k)
            unicos.append(i)
    return url, unicos[:300]


def buscar(html: str, base_url: str, menu_osm: str = "") -> list[dict]:
    """Pura (sem rede): devolve até 3 cardápios candidatos de uma página inicial."""
    achados, vistos = [], set()

    def add(url, origem, status, itens=None):
        if not url or url in vistos or not url.startswith("http"):
            return
        vistos.add(url)
        u = urlparse(url).path.lower()
        plat = _plataforma(url) or ("pdf" if u.endswith(".pdf") else "imagem" if re.search(r"\.(jpe?g|png|webp)$", u) else
                                    "proprio" if _host(url) == _host(base_url) else "outro")
        achados.append({"url": url, "plataforma": plat, "origem": origem, "itens": itens or [], "status": status})

    if menu_osm:
        status = "confirmado"
        add(menu_osm, "osm_tag", status)
    url_ld, itens = itens_do_jsonld(html)
    if url_ld or itens:
        status = "confirmado"
        add(urljoin(base_url, url_ld) if url_ld else base_url, "jsonld", status, itens)
    status = "provavel"
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        url = urljoin(base_url, href)
        h = _host(url)
        if not h or any(h == r or h.endswith("." + r) for r in REDES):
            continue
        texto = a.get_text(" ", strip=True)
        plat = _plataforma(url)
        eh_arquivo = bool(re.search(r"\.(pdf|jpe?g|png|webp)(\?|$)", url, re.I))
        relevante = bool(_PALAVRA.search(texto) or _PALAVRA.search(urlparse(url).path))
        if plat or (eh_arquivo and relevante) or (_CAMINHO.search(urlparse(url).path) and h == _host(base_url)) or \
                (relevante and h != _host(base_url) and len(texto) < 40 and _PALAVRA.search(texto)):
            add(url, "link_site", status)
        if len(achados) >= 3:
            break
    return achados[:3]


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn")


def nome_confere(nome: str, url: str, texto: str = "") -> bool:
    """O site é deste lugar? Alguma palavra própria do nome (4+ letras, fora as genéricas) aparece no domínio ou no texto.
    Sem nome informado, não dá para conferir e o bot segue como antes."""
    if not (nome or "").strip():
        return True
    palavras = [w for w in re.findall(r"[a-z0-9]{4,}", _sem_acento(nome)) if w not in _GENERICAS]
    if not palavras:
        return True
    dom = re.sub(r"[^a-z0-9]", "", _host(url))
    alvo = _sem_acento(texto)
    return any(w in dom or re.search(r"\b" + re.escape(w) + r"\b", alvo) for w in palavras)


def _baixar(client, url: str):
    """-> (tipo, conteúdo) com tipo 'pdf' | 'html' | ''. Limita o tamanho e respeita robots.txt deste endereço."""
    rb, _ = robots_detalhe(url, client)
    if rb != "ok":
        return "robots", b""
    with client.stream("GET", url) as r:
        r.raise_for_status()
        ct = (r.headers.get("content-type") or "").lower()
        dados = b""
        for parte in r.iter_bytes():
            dados += parte
            if len(dados) > ci.MAX_PDF_BYTES:
                return "", b""
    if "pdf" in ct or dados[:5] == b"%PDF-":
        return "pdf", dados
    if "html" in ct or dados.lstrip()[:1] == b"<":
        return "html", dados
    return "", b""


def ler_itens(client, url: str, nome: str = "", visitadas: set | None = None, st: dict | None = None):
    """Abre a página do cardápio (ou o PDF) e lê os pratos. -> (itens, origem). Segue no máximo um PDF citado na página."""
    visitadas = visitadas if visitadas is not None else set()
    st = st if st is not None else Counter()
    if url in visitadas or len(visitadas) >= MAX_PAGINAS:
        return [], ""
    visitadas.add(url)
    tipo, dados = _baixar(client, url)
    if tipo == "robots":
        st["paginas_bloqueadas_robots"] += 1
        return [], ""
    if tipo == "pdf":
        st["pdfs_lidos"] += 1
        itens = ci.itens_pdf(dados)
        if not itens:
            st["pdfs_sem_texto_ou_sem_precos"] += 1
        return itens, "pdf_site" if itens else ""
    if tipo != "html":
        return [], ""
    st["paginas_lidas"] += 1
    html = dados.decode("utf-8", "replace")
    if not nome_confere(nome, url, BeautifulSoup(html, "html.parser").get_text(" ")):
        st["nome_nao_confere"] += 1
        return [], ""
    _, itens = itens_do_jsonld(html)
    if itens:
        return itens, "jsonld"
    itens = ci.itens_html(html)
    if itens:
        return itens, "pagina_site"
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):     # cardápio em PDF citado na página
        alvo = urljoin(url, a["href"].strip())
        if re.search(r"\.pdf(\?|$)", alvo, re.I) and (_PALAVRA.search(a.get_text(" ", strip=True)) or _PALAVRA.search(alvo)):
            return ler_itens(client, alvo, nome, visitadas, st)
    return [], ""


def coletar(lugares: list[dict], client=None, pausa=1.0, limite=None, progresso=None):
    """lugares: [{'fonte','fonte_id','site','menu_osm'}]. Retorna (registros, stats)."""
    client = client or cliente_http(20)
    saida, st = [], Counter({"visitados": 0, "bloqueados_robots": 0, "robots_sem_resposta": 0, "falhas": 0, "ignorados_rede_social": 0,
                             "com_cardapio": 0, "com_itens": 0})
    st["motivos_sem_resposta"] = Counter()
    alvo = lugares[:limite]
    for n, l in enumerate(alvo, 1):
        site = (l.get("site") or "").strip()
        osm_menu = (l.get("menu_osm") or "").strip()
        achados = []
        if site:
            url = site if site.startswith("http") else "https://" + site
            if any(_host(url) == r or _host(url).endswith("." + r) for r in REDES):
                st["ignorados_rede_social"] += 1
            else:
                try:
                    rb, motivo = robots_detalhe(url, client)
                    if rb != "ok":
                        st["bloqueados_robots" if rb == "proibido" else "robots_sem_resposta"] += 1
                        if rb == "erro":
                            st["motivos_sem_resposta"][motivo] += 1
                    else:
                        r = client.get(url)
                        r.raise_for_status()
                        st["visitados"] += 1
                        achados = buscar(r.text, str(r.url), osm_menu)
                        _ler_pratos(client, l, r.text, str(r.url), achados, st)
                except httpx.HTTPError:
                    st["falhas"] += 1
                time.sleep(pausa)
        elif osm_menu:
            achados = buscar("", osm_menu, osm_menu)
        if achados:
            st["com_cardapio"] += 1
        if any(a.get("itens") for a in achados):
            st["com_itens"] += 1
        if progresso:
            host = _host(site if site.startswith("http") else "https://" + site) if site else "OpenStreetMap"
            progresso(n, len(alvo), host, itens=[f"{host}: cardápio ({achados[0].get('plataforma', 'site')})"] if achados else (), captados=1 if achados else 0)
        for a in achados:
            saida.append({"lugar_fonte": l["fonte"], "lugar_fonte_id": l["fonte_id"], **a})
    return saida, st


def _ler_pratos(client, lugar: dict, html_inicio: str, url_inicio: str, achados: list[dict], st) -> None:
    """Completa os cardápios achados com os pratos e preços lidos do próprio site. Altera `achados`."""
    nome = lugar.get("nome") or ""
    if achados and any(a["itens"] for a in achados):
        return                                             # o site já publica o cardápio em schema.org
    if not nome_confere(nome, url_inicio, BeautifulSoup(html_inicio, "html.parser").get_text(" ")):
        st["nome_nao_confere"] += 1
        return
    visitadas = {url_inicio}
    for a in achados:
        if a["plataforma"] not in ("proprio", "pdf") or a["itens"]:
            continue
        try:
            itens, origem = ler_itens(client, a["url"], nome, visitadas, st)
        except httpx.HTTPError:
            st["falhas_cardapio"] += 1
            continue
        if itens:
            a["itens"], a["origem"] = itens, origem
            if origem == "jsonld":
                a["status"] = "confirmado"
            return
    itens = ci.itens_html(html_inicio)                     # cardápio na própria página inicial
    if itens and not achados:
        achados.append({"url": url_inicio, "plataforma": "proprio", "origem": "pagina_site", "itens": itens, "status": "provavel"})
