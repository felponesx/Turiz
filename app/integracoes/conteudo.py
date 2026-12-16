"""Conteúdo: resumo da Wikipedia (via Wikidata do OSM, sem adivinhar pelo nome) e fotos ilustrativas (Pexels, Unsplash)."""
import os
from urllib.parse import quote
from .base import Indisponivel, NaoEncontrado, SemChave, chave, em_cadeia, provedor, requisitar

WIKIPEDIA = provedor(id="wikipedia", nome="Wikipedia + Wikidata", categoria="conteudo",
                     faz="Resumo do lugar na Wikipedia em português (só quando o OSM liga o lugar a um item do Wikidata)",
                     obter_em="https://api.wikimedia.org/", observacao="Texto CC BY-SA: mostrar crédito e link para o artigo.")
PEXELS = provedor(id="pexels", nome="Pexels", categoria="conteudo", faz="Fotos livres por categoria (quando o lugar não tem foto)",
                  variaveis=("PEXELS_API_KEY",), obter_em="https://www.pexels.com/api/new/",
                  observacao="Mostrar crédito do fotógrafo e link para o Pexels.")
UNSPLASH = provedor(id="unsplash", nome="Unsplash", categoria="conteudo", faz="Fotos livres por categoria (reserva do Pexels)",
                    variaveis=("UNSPLASH_ACCESS_KEY",), obter_em="https://unsplash.com/oauth/applications",
                    observacao="Regras: usar a URL original (hotlink), crédito ao autor com link e avisar o download (download_location).")

# termos de busca de fotos por categoria do Turiz (em inglês, onde os bancos têm mais acervo)
TERMOS_FOTO = {"restaurante": "restaurant table food", "bar": "bar drinks night", "cafe": "coffee shop", "pizzaria": "pizza restaurant",
               "japonesa": "sushi restaurant", "hamburgueria": "burger restaurant", "padaria": "bakery", "sorveteria": "ice cream shop",
               "musica": "live music concert", "festa": "party night club", "teatro": "theater stage", "gastronomia": "food festival",
               "cultura": "art museum", "comedia": "stand up comedy", "rooftop": "rooftop bar city", "evento": "event crowd"}


def wikipedia_por_wikidata(qid: str) -> dict:
    qid = (qid or "").strip()
    if not qid.startswith("Q") or not qid[1:].isdigit():
        raise NaoEncontrado("Wikipedia: lugar sem item do Wikidata")
    d = requisitar(WIKIPEDIA, "GET", "https://www.wikidata.org/w/api.php",
                   params={"action": "wbgetentities", "ids": qid, "props": "sitelinks", "sitefilter": "ptwiki|enwiki", "format": "json"}, ttl=86400 * 7)
    links = ((d.get("entities") or {}).get(qid) or {}).get("sitelinks") or {}
    for site, lang in (("ptwiki", "pt"), ("enwiki", "en")):
        titulo = (links.get(site) or {}).get("title")
        if titulo:
            s = requisitar(WIKIPEDIA, "GET", f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote(titulo.replace(' ', '_'), safe='')}",
                           ttl=86400 * 7, aceitar_404=True)
            return {"titulo": s.get("title", titulo), "resumo": s.get("extract", ""), "idioma": lang,
                    "url": ((s.get("content_urls") or {}).get("desktop") or {}).get("page", f"https://{lang}.wikipedia.org/wiki/{quote(titulo)}"),
                    "imagem": (s.get("thumbnail") or {}).get("source", ""), "wikidata": qid,
                    "licenca": "CC BY-SA 4.0", "credito": f"Wikipedia ({lang})"}
    raise NaoEncontrado("Wikipedia: item do Wikidata sem artigo em português ou inglês")


def _pexels(termo, n):
    k = chave(PEXELS)
    d = requisitar(PEXELS, "GET", "https://api.pexels.com/v1/search", params={"query": termo, "per_page": n, "orientation": "landscape"},
                   headers={"Authorization": k}, ttl=86400, segredos=(k,))
    return [{"url": (p.get("src") or {}).get("large", ""), "miniatura": (p.get("src") or {}).get("medium", ""), "descricao": p.get("alt", ""),
             "autor": p.get("photographer", ""), "autor_url": p.get("photographer_url", ""), "pagina": p.get("url", ""),
             "credito": f"Foto de {p.get('photographer', '')} no Pexels", "licenca": "Licença Pexels"} for p in d.get("photos") or []]


def _unsplash(termo, n):
    k = chave(UNSPLASH)
    d = requisitar(UNSPLASH, "GET", "https://api.unsplash.com/search/photos", params={"query": termo, "per_page": n, "orientation": "landscape"},
                   headers={"Authorization": f"Client-ID {k}", "Accept-Version": "v1"}, ttl=86400, segredos=(k,))
    utm = "?utm_source=turiz&utm_medium=referral"
    out = []
    for p in d.get("results") or []:
        u = p.get("user") or {}
        out.append({"url": (p.get("urls") or {}).get("regular", ""), "miniatura": (p.get("urls") or {}).get("small", ""),
                    "descricao": p.get("alt_description") or "", "autor": u.get("name", ""), "autor_url": ((u.get("links") or {}).get("html", "")) + utm,
                    "pagina": ((p.get("links") or {}).get("html", "")) + utm, "credito": f"Foto de {u.get('name', '')} no Unsplash",
                    "licenca": "Licença Unsplash", "download_location": (p.get("links") or {}).get("download_location", "")})
    return out


def fotos(categoria: str, n: int = 6) -> dict:
    termo = TERMOS_FOTO.get(categoria, TERMOS_FOTO["evento"])
    tent = [(nome, (lambda f=f: f(termo, n))) for nome, prov, f in (("pexels", PEXELS, _pexels), ("unsplash", UNSPLASH, _unsplash)) if prov.configurado()]
    if not tent:
        raise SemChave("Pexels/Unsplash: aguardando credencial (PEXELS_API_KEY ou UNSPLASH_ACCESS_KEY)")
    fonte, itens = em_cadeia(tent)
    return {"fonte": fonte, "categoria": categoria, "aviso": "Foto ilustrativa: não é do estabelecimento.", "itens": itens}


def registrar_download_unsplash(download_location: str) -> bool:
    """Exigido pelas regras do Unsplash quando a foto é efetivamente usada."""
    if not download_location.startswith("https://api.unsplash.com/"):
        return False
    k = os.getenv("UNSPLASH_ACCESS_KEY", "")
    if not k:
        return False
    try:
        requisitar(UNSPLASH, "GET", download_location, headers={"Authorization": f"Client-ID {k}"}, segredos=(k,))
        return True
    except Indisponivel:
        return False
