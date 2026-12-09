"""Bot de imagens: reúne REFERÊNCIAS (url, autor, licença) de fotos de restaurantes e bares.

Fontes, da mais segura para a menos:
  commons  - Wikimedia Commons, via tags `wikimedia_commons` / `wikidata` (P18) do OSM.
             Licença e autor vêm da própria API -> status "aprovada" se a licença for livre.
  osm_image- tag `image` do OSM apontando para outro site: licença desconhecida -> "pendente".
  wikidata - P18 (imagem) dos itens da Wikidata que o OMNIDATA casou com um lugar (data/omnidata/wikidata.json).
  commons_geo - arquivos do Commons fotografados a poucos metros do lugar E com o nome dele no título.
  site     - imagem de capa do site do estabelecimento (og:image, JSON-LD do negócio, twitter:image, foto da galeria),
             respeitando robots.txt. Alvos: site do cadastro + sites "oficial"/"provavel" descobertos pelo OMNIDATA.
             Só é aprovada (politicas.yml) se a PÁGINA tiver o nome do lugar; senão fica "pendente" (site sequestrado,
             domínio vencido, página de outro negócio). Site de rede (o mesmo site para endereços diferentes) não é usado:
             a foto seria da marca, não da unidade. Endereço com cara de logotipo/ícone também não.

Não republicamos os arquivos aqui; só guardamos a referência e os créditos (o bot de fotos faz as miniaturas).
"""
import json
import math
import os
import re
import yaml
import time
from urllib.parse import unquote, urljoin, urlparse
import httpx
from bs4 import BeautifulSoup
from . import osm
from .qualidade_imagem import _nome_norm, _tokens, chave_site, distancia_m, motivo_url, nomes_parecidos, sites_de_rede
from .sites import permitido, cliente_http, itens_jsonld

# A Wikimedia exige User-Agent descritivo com contato (aqui, o repositório).
UA_WIKI = "TurizImagensBot/1.0 (https://github.com/felponesx/Turiz; image reference bot)"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
# Licenças consideradas livres para uso com atribuição (confira a lista antes de publicar).
LIVRES = re.compile(r"^(CC0|Public domain|PD|CC BY(-SA)?( [\d.]+)?|CC BY(-SA)? [\d.]+ [A-Za-z]+|GFDL)", re.I)
TIPOS = "restaurant|fast_food|cafe|bar|pub|food_court|biergarten"


def query_tags():
    s, w, n, e = osm.BBOX_SP
    filtros = "".join(f'nwr(area.sp)({s},{w},{n},{e})["amenity"~"^({TIPOS})$"]["name"]{f};\n' for f in ('["wikimedia_commons"]', '["wikidata"]', '["image"]'))
    return ('[out:json][timeout:180];\narea["name"="São Paulo"]["boundary"="administrative"]["admin_level"="8"]->.sp;\n(\n' + filtros + ');\nout tags;')


def _titulo_commons(valor: str) -> str | None:
    v = unquote(valor.strip())
    m = re.search(r"commons\.wikimedia\.org/wiki/(File:.+)$", v) or re.search(r"^(File:.+)$", v, re.I)
    return m.group(1).replace("_", " ") if m else None


def _limpa(html: str) -> str:
    return BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)


def info_commons(titulos: list[str], client) -> dict[str, dict]:
    """Resolve até 50 títulos 'File:...' em {titulo: info} (url, thumb, licença, autor)."""
    saida = {}
    for i in range(0, len(titulos), 50):
        lote = titulos[i:i + 50]
        try:
            r = client.get(COMMONS_API, params={"action": "query", "format": "json", "titles": "|".join(lote), "prop": "imageinfo",
                                                "iiprop": "url|size|extmetadata", "iiurlwidth": 800})
            r.raise_for_status()
        except httpx.HTTPError as exc:
            print(f"  aviso: lote do Commons falhou: {exc}")
            continue
        for pg in r.json().get("query", {}).get("pages", {}).values():
            ii = (pg.get("imageinfo") or [None])[0]
            if not ii:
                continue
            md = ii.get("extmetadata", {})
            lic = md.get("LicenseShortName", {}).get("value", "")
            saida[pg["title"]] = {
                "url": ii["url"], "thumb_url": ii.get("thumburl", ""), "largura": ii.get("width"), "altura": ii.get("height"),
                "licenca": lic, "autor": _limpa(md.get("Artist", {}).get("value", "")), "creditos_url": ii.get("descriptionurl", ""),
                "status": "aprovada" if LIVRES.match(lic) else "pendente",
            }
        time.sleep(1)
    return saida


def p18_wikidata(qids: list[str], client) -> dict[str, str]:
    """{Qid: 'File:nome.jpg'} usando a propriedade P18 (imagem)."""
    saida = {}
    for i in range(0, len(qids), 50):
        try:
            r = client.get(WIKIDATA_API, params={"action": "wbgetentities", "format": "json", "props": "claims", "ids": "|".join(qids[i:i + 50])})
            r.raise_for_status()
        except httpx.HTTPError as exc:
            print(f"  aviso: lote da Wikidata falhou: {exc}")
            continue
        for q, ent in r.json().get("entities", {}).items():
            for c in ent.get("claims", {}).get("P18", [])[:1]:
                v = c.get("mainsnak", {}).get("datavalue", {}).get("value")
                if v:
                    saida[q] = "File:" + v
        time.sleep(1)
    return saida


def coletar_commons(post=None, client=None):
    """Retorna lista de imagens normalizadas ligadas aos lugares do OSM."""
    post = post or osm._post
    client = client or httpx.Client(timeout=60, headers={"User-Agent": UA_WIKI})
    elementos = post(query_tags()).get("elements", [])
    pedidos = []  # (lugar_fonte_id, titulo_ou_qid, origem)
    qids = {}
    for el in elementos:
        t = el.get("tags", {})
        fid = f'{el["type"]}/{el["id"]}'
        if t.get("wikimedia_commons"):
            tit = _titulo_commons(t["wikimedia_commons"])
            if tit:
                pedidos.append((fid, tit))
        if t.get("wikidata", "").startswith("Q"):
            qids[fid] = t["wikidata"]
        if t.get("image") and _titulo_commons(t["image"]):
            pedidos.append((fid, _titulo_commons(t["image"])))
    p18 = p18_wikidata(sorted(set(qids.values())), client) if qids else {}
    for fid, q in qids.items():
        if q in p18:
            pedidos.append((fid, p18[q]))
    infos = info_commons(sorted({t for _, t in pedidos}), client)
    print(f"  commons: {len(elementos)} lugares com tag de imagem | {len(qids)} com wikidata | "
          f"{len(p18)} com P18 | {len(pedidos)} arquivos pedidos | {len(infos)} resolvidos")
    saida, vistos = [], set()
    for fid, tit in pedidos:
        i = infos.get(tit)
        if i and (fid, i["url"]) not in vistos:
            vistos.add((fid, i["url"]))
            saida.append({"lugar_fonte": "osm", "lugar_fonte_id": fid, "fonte": "commons", **i})
    # tag image com URL que não é do Commons: referência sem licença conhecida
    for el in elementos:
        u = el.get("tags", {}).get("image", "")
        if u.startswith("http") and not _titulo_commons(u):
            saida.append({"lugar_fonte": "osm", "lugar_fonte_id": f'{el["type"]}/{el["id"]}', "fonte": "osm_image", "url": u,
                          "thumb_url": "", "licenca": "", "autor": "", "creditos_url": "", "status": _status_site()})
    return saida


def _status_site() -> str:
    """Política do dono do projeto (politicas.yml): aprova as fotos do próprio site do estabelecimento."""
    try:
        cfg = yaml.safe_load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "politicas.yml"), encoding="utf-8")) or {}
        return "aprovada" if (cfg.get("imagens") or {}).get("aprovar_direitos_estabelecimento") else "pendente"
    except OSError:
        return "pendente"


def og_image(html: str, base_url: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    for attrs in ({"property": "og:image"}, {"name": "twitter:image"}, {"property": "og:image:url"}):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            c = _absoluta(tag["content"], base_url)
            return c or None
    return None


def _absoluta(u, base_url: str) -> str:
    u = (u or "").strip() if isinstance(u, str) else ""
    if not u or u.startswith("data:"):
        return ""
    c = urljoin(base_url, "https:" + u if u.startswith("//") else u)
    return c if c.startswith("http") else ""


_TIPOS_NEGOCIO = re.compile(r"Restaurant|FoodEstablishment|LocalBusiness|BarOrPub|CafeOrCoffeeShop|Bakery|Brewery|Winery|IceCreamShop|"
                            r"NightClub|Hotel|TouristAttraction|Museum|Store", re.I)
_FOTO_NO_CORPO = re.compile(r"ambiente|sal[aã]o|fachada|interior|espa[cç]o|galeria|gallery|restaurante|prato|hero|capa|cover", re.I)
_EXT_FOTO = re.compile(r"\.(jpe?g|webp|png|avif)(\?|#|$)", re.I)


def _imagens_jsonld(v) -> list[str]:
    if isinstance(v, str):
        return [v]
    if isinstance(v, dict):
        return [x for x in (v.get("url") or v.get("contentUrl"),) if isinstance(x, str)]
    if isinstance(v, list):
        return [u for x in v for u in _imagens_jsonld(x)]
    return []


def candidatas(html: str, base_url: str, maximo: int = 3) -> list[str]:
    """Imagens de capa de uma página, da mais provável para a menos: og:image, imagem do negócio no JSON-LD, twitter:image,
    link image_src e fotos da galeria (alt/endereço com ambiente, salão, fachada...). Sem endereços de logotipo/ícone."""
    soup = BeautifulSoup(html or "", "html.parser")
    urls = []
    for attrs in ({"property": "og:image"}, {"property": "og:image:url"}, {"property": "og:image:secure_url"}):
        urls += [t.get("content") for t in soup.find_all("meta", attrs=attrs)]
    for it in itens_jsonld(html or ""):
        tipo = it.get("@type")
        if _TIPOS_NEGOCIO.search(" ".join(tipo) if isinstance(tipo, list) else str(tipo or "")):
            urls += _imagens_jsonld(it.get("image")) + _imagens_jsonld(it.get("photo"))
    urls += [t.get("content") for t in soup.find_all("meta", attrs={"name": "twitter:image"})]
    urls += [t.get("href") for t in soup.find_all("link", rel="image_src")]
    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src") or ""
        if _EXT_FOTO.search(src) and _FOTO_NO_CORPO.search(f"{src} {img.get('alt') or ''}"):
            urls.append(src)
    saida = []
    for u in urls:
        a = _absoluta(u, base_url)
        if a and a not in saida and not motivo_url(a):
            saida.append(a)
    return saida[:maximo]


def nome_confere(html: str, nome: str) -> bool:
    """O nome do lugar aparece na PÁGINA (título, og:site_name/og:title, nome no JSON-LD, h1, descrição)? Domínio sozinho não basta:
    site sequestrado (anúncio de IPTV no domínio do restaurante) ou vencido mantém o domínio. Sem nome cadastrado: não há o que conferir."""
    nn = _nome_norm(nome)
    if not nn:
        return True
    soup = BeautifulSoup(html or "", "html.parser")
    textos = [soup.title.get_text(" ") if soup.title else ""]
    for attrs in ({"property": "og:site_name"}, {"property": "og:title"}, {"name": "application-name"}, {"name": "description"},
                  {"property": "og:description"}):
        textos += [t.get("content") or "" for t in soup.find_all("meta", attrs=attrs)]
    textos += [str(it.get("name") or "") for it in itens_jsonld(html or "")]
    textos += [h.get_text(" ") for h in soup.find_all("h1")[:3]]
    tudo = _nome_norm(" ".join(textos))
    if len(nn.replace(" ", "")) >= 5 and nn.replace(" ", "") in tudo.replace(" ", ""):
        return True
    return any(re.search(rf"\b{re.escape(t)}\b", tudo) for t in _tokens(nn)) or any(nomes_parecidos(t, nome) for t in textos if t)


def _ler_json(caminho, padrao):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def alvos_sites(lugares: list[dict], omnidata: str = "data/omnidata", com_imagem=frozenset()) -> tuple[list[dict], dict]:
    """lugares: [{fonte, fonte_id, nome, lat, lon, site}] do banco. -> (alvos [{fonte, fonte_id, nome, site, origem}], contagens).

    Junta o site do cadastro com os que o OMNIDATA descobriu ("oficial"/"provavel") e confirmou (enriquecimento "oficial"); tira os
    que o OMNIDATA marcou como agregador/inexistente e os sites de rede. Lugares ainda sem foto vêm primeiro."""
    por_chave = {(str(l["fonte"]), str(l["fonte_id"])): l for l in lugares}
    alvos, cont = {}, {"cadastro": 0, "omnidata": 0, "descartados_omnidata": 0, "rede": 0}
    for k, l in por_chave.items():
        if (l.get("site") or "").strip():
            alvos[k] = {"site": l["site"].strip(), "origem": "cadastro"}
            cont["cadastro"] += 1
    redes_omni = set()
    for chave, v in ((_ler_json(f"{omnidata}/sites_descobertos.json", {}) or {}).get("lugares") or {}).items():
        k = tuple(chave.split(":", 1))
        if v.get("status") == "rede" and v.get("url"):
            redes_omni.add(chave_site(v["url"]))
        elif v.get("status") in ("oficial", "provavel") and v.get("url") and k in por_chave and k not in alvos:
            alvos[k] = {"site": v["url"], "origem": f"omnidata_{v['status']}"}
            cont["omnidata"] += 1
    for chave, v in ((_ler_json(f"{omnidata}/enriquecimento.json", {}) or {}).get("sites") or {}).items():
        k = tuple(chave.split(":", 1))
        if k not in por_chave:
            continue
        if v.get("status") in ("agregador", "dominio_inexistente") and k in alvos and chave_site(alvos[k]["site"]) == chave_site(v.get("url") or ""):
            alvos.pop(k)
            cont["descartados_omnidata"] += 1
        elif v.get("status") == "oficial" and v.get("url") and k not in alvos:
            alvos[k] = {"site": v["url"], "origem": "omnidata_oficial"}
            cont["omnidata"] += 1
    redes = set(sites_de_rede({k: a["site"] for k, a in alvos.items()}, por_chave)) | redes_omni
    saida = []
    for k, a in alvos.items():
        if chave_site(a["site"]) in redes:
            cont["rede"] += 1
            continue
        saida.append({"fonte": k[0], "fonte_id": k[1], "nome": por_chave[k].get("nome") or "", "site": a["site"], "origem": a["origem"]})
    saida.sort(key=lambda a: ((a["fonte"], a["fonte_id"]) in com_imagem, a["origem"] != "cadastro", a["fonte"], a["fonte_id"]))
    return saida, cont


def coletar_sites(lugares: list[dict], client=None, pausa=1.0, limite=None, progresso=None):
    """lugares: [{'fonte','fonte_id','site', 'nome'?}]. Pega até 3 imagens de capa de cada site (veja candidatas()).
    Aprovada só se a página tiver o nome do lugar (e a política permitir); senão pendente."""
    client = client or cliente_http(20)
    saida, bloqueados, falhas, sem_nome = [], 0, 0, 0
    alvo = lugares[:limite]
    for n, l in enumerate(alvo, 1):
        url = l["site"] if l["site"].startswith("http") else "https://" + l["site"]
        host = url.split("//", 1)[-1].split("/", 1)[0]
        try:
            if not permitido(url, client):
                bloqueados += 1
                if progresso:
                    progresso(n, len(alvo), host, bloqueados=1)
                continue
            r = client.get(url)
            r.raise_for_status()
            imgs = candidatas(r.text, str(r.url))
            confere = nome_confere(r.text, l.get("nome") or "")
        except httpx.HTTPError:
            falhas += 1
            if progresso:
                progresso(n, len(alvo), host, falhas=1)
            continue
        sem_nome += 0 if confere else 1
        if progresso:
            progresso(n, len(alvo), host, itens=[f"{host}: {len(imgs)} imagem(ns)" + ("" if confere else " (nome não confere: pendente)")] if imgs else (),
                      captados=1 if imgs else 0)
        status = _status_site() if confere else "pendente"
        for img in imgs:
            saida.append({"lugar_fonte": l["fonte"], "lugar_fonte_id": l["fonte_id"], "fonte": "site", "url": img, "thumb_url": "",
                          "licenca": "direitos do estabelecimento", "autor": "", "creditos_url": url, "status": status})
        time.sleep(pausa)
    return saida, {"bloqueados_robots": bloqueados, "falhas": falhas, "nome_nao_confere": sem_nome}


def coletar_wikidata(client=None, caminho: str = "data/omnidata/wikidata.json") -> list[dict]:
    """Foto (P18) dos itens da Wikidata que o OMNIDATA casou com um lugar. Licença vem do Commons."""
    casados = (_ler_json(caminho, {}) or {}).get("casados") or {}
    if not casados:
        return []
    client = client or httpx.Client(timeout=60, headers={"User-Agent": UA_WIKI})
    p18 = p18_wikidata(sorted(casados), client)
    infos = info_commons(sorted(set(p18.values())), client) if p18 else {}
    saida = []
    for q, tit in p18.items():
        fonte, _, fid = casados[q].partition(":")
        if tit in infos and fid:
            saida.append({"lugar_fonte": fonte, "lugar_fonte_id": fid, "fonte": "commons", **infos[tit]})
    print(f"  wikidata: {len(casados)} itens casados | {len(p18)} com P18 | {len(saida)} imagens")
    return saida


_VAZIAS_ARQUIVO = {"brasil", "brazil", "file", "avenida", "rua", "praca", "centro", "vila", "jardim", "bairro", "fachada", "interior",
                   "street", "photo", "foto", "jpeg", "view", "night", "noite", "entrada", "predio", "edificio", "building"}


def _tokens_arquivo(titulo: str) -> tuple[str, set[str]]:
    t = re.sub(r"^file:", "", titulo.strip(), flags=re.I)
    t = re.sub(r"\.(jpe?g|png|webp|tiff?|gif|svg)$", "", t, flags=re.I)
    n = _nome_norm(re.sub(r"\d+", " ", t))
    return n, {x for x in _tokens(n) if x not in _VAZIAS_ARQUIVO}


def casar_arquivo(titulo: str, lat, lon, lugar: dict) -> str | None:
    """'forte' (nome no título e até 150 m), 'fraco' (1 palavra distintiva e até 80 m) ou None."""
    d = distancia_m((lat, lon), (lugar.get("lat"), lugar.get("lon")))
    if d > 150:
        return None
    n_arq, t_arq = _tokens_arquivo(titulo)
    n_lugar = _nome_norm(lugar.get("nome") or "")
    t_lugar = {x for x in _tokens(n_lugar) if x not in _VAZIAS_ARQUIVO}
    comuns = t_lugar & t_arq
    if (len(n_lugar.replace(" ", "")) >= 6 and f" {n_lugar} " in f" {n_arq} " and t_lugar) or len(comuns) >= 2:
        return "forte"
    if d <= 80 and any(len(x) >= 5 for x in comuns):
        return "fraco"
    return None


def coletar_commons_geo(lugares: list[dict], client=None, passo=0.02, raio=1600, max_celulas=None, por_lugar=3, progresso=None, pausa=1.0):
    """lugares: [{fonte, fonte_id, nome, lat, lon}] (os que ainda não têm foto). Busca arquivos do Commons por proximidade
    (list=geosearch, por célula da grade) e fica só com os que têm o NOME do lugar no título. Forte + licença livre = aprovada."""
    client = client or httpx.Client(timeout=60, headers={"User-Agent": UA_WIKI})
    celulas: dict[tuple[int, int], list] = {}
    for l in lugares:
        if l.get("lat") is None or l.get("lon") is None or not _tokens(_nome_norm(l.get("nome") or "")):
            continue
        celulas.setdefault((math.floor(float(l["lat"]) / passo), math.floor(float(l["lon"]) / passo)), []).append(l)
    ordem = sorted(celulas, key=lambda c: -len(celulas[c]))[:max_celulas]
    achados: dict[tuple[str, str], list] = {}
    for n, c in enumerate(ordem, 1):
        centro = ((c[0] + 0.5) * passo, (c[1] + 0.5) * passo)
        try:
            r = client.get(COMMONS_API, params={"action": "query", "format": "json", "list": "geosearch", "gsnamespace": 6, "gslimit": 500,
                                                "gscoord": f"{centro[0]:.5f}|{centro[1]:.5f}", "gsradius": raio})
            r.raise_for_status()
            arquivos = r.json().get("query", {}).get("geosearch", [])
        except (httpx.HTTPError, ValueError):
            if progresso:
                progresso(n, len(ordem), f"célula {n}", falhas=1)
            continue
        indice: dict[str, list] = {}
        for l in celulas[c]:
            for t in _tokens(_nome_norm(l["nome"])):
                indice.setdefault(t, []).append(l)
        casados = 0
        for a in arquivos:
            _, t_arq = _tokens_arquivo(a.get("title", ""))
            vistos = set()
            for t in t_arq:
                for l in indice.get(t, []):
                    k = (str(l["fonte"]), str(l["fonte_id"]))
                    if k in vistos:
                        continue
                    vistos.add(k)
                    forca = casar_arquivo(a["title"], a.get("lat"), a.get("lon"), l)
                    if forca:
                        achados.setdefault(k, []).append((forca != "forte", distancia_m((a["lat"], a["lon"]), (l["lat"], l["lon"])), a["title"], forca))
                        casados += 1
        if progresso:
            progresso(n, len(ordem), f"célula {n}/{len(ordem)}", itens=[f"{casados} arquivo(s) com o nome do lugar"] if casados else (), captados=casados)
        time.sleep(pausa)
    escolhidos = {k: sorted(v)[:por_lugar] for k, v in achados.items()}
    infos = info_commons(sorted({t for v in escolhidos.values() for _, _, t, _ in v}), client) if escolhidos else {}
    saida = []
    for (fonte, fid), v in escolhidos.items():
        for _, _, tit, forca in v:
            i = infos.get(tit)
            if i:
                saida.append({"lugar_fonte": fonte, "lugar_fonte_id": fid, "fonte": "commons", **i,
                              "status": i["status"] if forca == "forte" else "pendente"})
    print(f"  commons_geo: {len(ordem)} células | {len(achados)} lugares com arquivo próximo e de mesmo nome | {len(saida)} imagens")
    return saida
