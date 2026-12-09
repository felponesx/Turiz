"""Diz se uma imagem serve como FOTO de um lugar ou se é arte (logotipo, banner, ícone, propaganda da marca), só com Pillow e sem rede.

Calibrado nas 184 fotos de lugares do repositório (2026-12): as que caíam aqui eram logotipos, faixas, ícones, propagandas com
fundo liso, anúncios de IPTV de sites sequestrados e a mesma foto da marca em várias unidades de uma rede. Fotos de verdade (salão,
fachada, prato) têm muitas cores e nenhuma cor dominante. A regra é conservadora: na dúvida a foto fica.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from difflib import SequenceMatcher
from itertools import combinations
from urllib.parse import urlparse

from PIL import Image

MIN_LADO = 200                 # px: menor que isso não sustenta o destaque do app
PROPORCAO_MAX = 3.0            # largura/altura (ou o inverso) acima disso é faixa/banner
POUCAS_CORES = 130             # cores distintas (5 bits por canal, numa amostra de 64x64) abaixo disso = arte chapada
FUNDO_LISO = 0.27              # fração da cor mais comum a partir da qual o fundo é liso...
CORES_FUNDO_LISO = 650         # ...desde que a imagem também tenha poucas cores (foto de produto em fundo branco passa)
TRANSPARENTE = 0.15            # fração de pixels transparentes: PNG recortado = logotipo
MESMO_LUGAR_M = 150            # dois registros a menos disso, com nomes parecidos, são o mesmo estabelecimento

# Endereço de imagem com cara de arte do site (não de foto): logotipo, ícone, recorte do WordPress ("cropped-" = ícone/logo do
# tema), selo, sprite, foto de perfil do WhatsApp Business, ícones da interface do Instagram e formatos que não são foto.
_ARTE_URL = re.compile(
    r"(?<![a-z])(logo|logos|logotipo|logomarca|favicon|apple-touch-icon|icon|icons|icone|sprite|placeholder|avatar|badge|selo)(?!(?-i:[a-z]))"
    r"|cropped-|/rsrc\.php|\.(svg|ico|gif)(\?|#|$)", re.I)
_HOSTS_ARTE = ("pps.whatsapp.net",)
# Plataformas onde vários estabelecimentos dividem o mesmo domínio: a "casa" de cada um é o começo do caminho.
_PLATAFORMAS = ("sites.google.com", "linktr.ee", "instagram.com", "facebook.com", "m.facebook.com", "goomer.app", "ifood.com.br",
                "anota.ai", "menudino.com", "cardapioweb.com", "linkme.bio", "bio.link", "beacons.ai", "wa.me", "api.whatsapp.com")
_GENERICAS = {"restaurante", "restaurant", "lanchonete", "pizzaria", "padaria", "cafe", "cafeteria", "hamburgueria", "burger",
              "burguer", "grill", "churrascaria", "sorveteria", "doceria", "confeitaria", "bistro", "boteco", "emporio", "casa",
              "bar", "lanches", "sushi", "pizza", "paulo", "paulista", "unidade", "loja", "the"}


def _pixels(im: Image.Image):
    return im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata()


def metricas(im: Image.Image) -> dict:
    rgb = im.convert("RGB").resize((64, 64))
    cont = Counter((r >> 3, g >> 3, b >> 3) for r, g, b in _pixels(rgb))
    transp = 0.0
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        alfa = im.convert("RGBA").getchannel("A").resize((64, 64))
        transp = sum(1 for v in _pixels(alfa) if v < 32) / 4096
    return {"largura": im.size[0], "altura": im.size[1], "cores": len(cont), "dominante": cont.most_common(1)[0][1] / 4096, "transparente": transp}


def motivo_descarte(im: Image.Image) -> str | None:
    """None = parece foto. Senão, o motivo (texto curto, vai para data/fotos/descartadas.json)."""
    m = metricas(im)
    w, h = m["largura"], m["altura"]
    if min(w, h) < MIN_LADO:
        return f"pequena demais ({w}x{h})"
    if max(w / h, h / w) > PROPORCAO_MAX:
        return f"faixa/banner ({w}x{h})"
    if m["transparente"] > TRANSPARENTE:
        return "logotipo (fundo transparente)"
    if m["cores"] < POUCAS_CORES:
        return "arte chapada (poucas cores: logotipo ou texto)"
    if m["dominante"] >= FUNDO_LISO and m["cores"] < CORES_FUNDO_LISO:
        return "logotipo ou arte em fundo liso"
    return None


def url_norm(u: str) -> str:
    """A mesma imagem com http/https ou espaço no caminho é a mesma URL."""
    return re.sub(r"^http://", "https://", (u or "").strip()).replace(" ", "%20")


def motivo_url(url: str) -> str | None:
    """Endereço que denuncia arte do site (logotipo, ícone...) em vez de foto. None = nada contra."""
    p = urlparse(url_norm(url))
    if (p.netloc or "").lower() in _HOSTS_ARTE:
        return "foto de perfil do WhatsApp (logotipo)"
    if _ARTE_URL.search(p.path or ""):
        return "endereço de logotipo/ícone"
    return None


def assinatura(im: Image.Image) -> str:
    """Hash perceptivo (dHash 8x8): a mesma imagem reencodada ou redimensionada dá o mesmo valor; bytes diferentes não enganam."""
    g = list(_pixels(im.convert("L").resize((9, 8))))
    bits = "".join("1" if g[r * 9 + c] > g[r * 9 + c + 1] else "0" for r in range(8) for c in range(8))
    return f"{int(bits, 2):016x}"


def _nome_norm(nome: str) -> str:
    t = unicodedata.normalize("NFKD", (nome or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _tokens(nome_norm: str) -> set[str]:
    return {t for t in nome_norm.split() if len(t) >= 4 and t not in _GENERICAS}


_SUFIXOS = re.compile(r"\b(ltda|me|eireli|epp|s ?a|cia|comercio de alimentos|comercio)\b")


def nomes_parecidos(a: str, b: str) -> bool:
    na, nb = (re.sub(r"\s+", " ", _SUFIXOS.sub(" ", _nome_norm(x))).strip() for x in (a, b))
    if na and na == nb:
        return True
    curto, longo = sorted((na, nb), key=len)
    if len(curto) >= 5 and f" {curto} " in f" {longo} ":       # "Bar do Zé" x "Bar do Zé Vila Madalena"
        return True
    return any(x == y or SequenceMatcher(None, x, y).ratio() >= 0.85 for x in _tokens(na) for y in _tokens(nb))


def distancia_m(p, q) -> float:
    if None in (p[0], p[1], q[0], q[1]):
        return math.inf
    la1, lo1, la2, lo2 = map(math.radians, (float(p[0]), float(p[1]), float(q[0]), float(q[1])))
    a = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(min(1.0, a)))


def mesmo_estabelecimento(lugares: list[dict]) -> bool:
    """Registros diferentes do MESMO lugar (OSM + Receita, por exemplo): nomes parecidos e todos a menos de MESMO_LUGAR_M.
    Sem nome ou coordenada de algum deles não dá para provar que são lugares diferentes: com até 2 registros, fica a dúvida a favor."""
    if any(not (l.get("nome") and l.get("lat") is not None and l.get("lon") is not None) for l in lugares):
        return len(lugares) <= 2
    for a, b in combinations(lugares, 2):
        if not nomes_parecidos(a.get("nome", ""), b.get("nome", "")):
            return False
        if distancia_m((a.get("lat"), a.get("lon")), (b.get("lat"), b.get("lon"))) > MESMO_LUGAR_M:
            return False
    return True


def chave_site(url: str) -> str:
    """'casa' de um site: o domínio sem www; em plataformas compartilhadas, domínio + começo do caminho."""
    p = urlparse(url_norm(url))
    host = (p.netloc or "").lower().split(":")[0]
    host = host[4:] if host.startswith("www.") else host
    if not host:
        return ""
    if host in _PLATAFORMAS:
        partes = [x for x in (p.path or "").split("/") if x][:2]
        return "/".join([host] + partes).lower()
    return host


def sites_de_rede(site_por_lugar: dict, lugares: dict) -> dict[str, int]:
    """site_por_lugar: {(fonte, fonte_id): url do site}; lugares: {(fonte, fonte_id): {nome, lat, lon}}.

    Um site que atende lugares em ENDEREÇOS DIFERENTES é de uma rede: a foto dele é da marca, não da unidade. -> {chave_site: unidades}."""
    por_site: dict[str, list] = {}
    for lugar, site in site_por_lugar.items():
        k = chave_site(site)
        if k:
            por_site.setdefault(k, []).append(lugares.get(lugar) or {})
    return {k: len(v) for k, v in por_site.items() if len(v) >= 2 and not mesmo_estabelecimento(v)}


def repetidas_entre_lugares(fotos: list[tuple[str, tuple[str, str], str]], lugares: dict) -> dict[str, str]:
    """fotos: [(id, (fonte, fonte_id), assinatura(imagem))]; lugares: {(fonte, fonte_id): {nome, lat, lon}}.

    A mesma imagem em lugares DIFERENTES é a foto da marca/rede, não a da unidade: todas saem. Exceção: registros do mesmo
    estabelecimento (nomes parecidos, a menos de MESMO_LUGAR_M), que a deduplicação junta depois. -> {id: motivo}."""
    grupos: dict[str, list] = {}
    for iid, chave, sig in fotos:
        grupos.setdefault(sig, []).append((iid, chave))
    saida = {}
    for itens in grupos.values():
        chaves = sorted({c for _, c in itens})
        if len(chaves) < 2 or mesmo_estabelecimento([lugares.get(c) or {} for c in chaves]):
            continue
        for iid, _ in itens:
            saida[iid] = f"mesma imagem em {len(chaves)} lugares (foto da marca, não da unidade)"
    return saida
