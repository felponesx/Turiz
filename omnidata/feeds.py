"""Leitor de RSS 2.0 / Atom. XML externo é lido com defusedxml (sem entidades externas, sem bomba de expansão).
Só guarda título, link, data e um resumo curto SEM HTML — nunca o texto completo do artigo."""
import html
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from defusedxml import ElementTree as ET

ATOM = "{http://www.w3.org/2005/Atom}"
CONTEUDO = "{http://purl.org/rss/1.0/modules/content/}encoded"
MEDIA = "{http://search.yahoo.com/mrss/}"
TAG = re.compile(r"<[^>]+>")


def texto_limpo(s, limite=None) -> str:
    t = " ".join(html.unescape(TAG.sub(" ", s or "")).split())
    return t[:limite].rsplit(" ", 1)[0] + "…" if limite and len(t) > limite else t


def _data(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        t = parsedate_to_datetime(s)
    except (TypeError, ValueError, IndexError):
        try:
            t = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()


def _txt(e, tag):
    """Texto completo do elemento, inclusive de filhos (ex.: <title>Bar <b>Novo</b></title>)."""
    x = e.find(tag)
    return "".join(x.itertext()) if x is not None else ""


def _videos(e, *tags) -> list[str]:
    """IDs de vídeos do YouTube que o veículo embutiu/linkou no item (HTML bruto do resumo/conteúdo, enclosures e media:content).
    Só o ID é guardado; o texto do artigo continua fora."""
    from .enriquecimento import videos_na_pagina
    bruto = " ".join(_txt(e, t) for t in tags)
    for x in e.iter():
        for k in ("url", "href"):
            if x.get(k):
                bruto += " " + x.get(k)
    return videos_na_pagina(bruto, 5)


def ler(conteudo: bytes, limite_resumo=300) -> list[dict]:
    raiz = ET.fromstring(conteudo)
    itens = []
    if raiz.tag == f"{ATOM}feed":
        for e in raiz.findall(f"{ATOM}entry"):
            link = ""
            for lk in e.findall(f"{ATOM}link"):
                if lk.get("rel", "alternate") == "alternate" and lk.get("href"):
                    link = lk.get("href")
                    break
            itens.append({"titulo": texto_limpo(_txt(e, f"{ATOM}title")), "link": link.strip(),
                          "data": _data(e.findtext(f"{ATOM}published") or e.findtext(f"{ATOM}updated")),
                          "resumo": texto_limpo(_txt(e, f"{ATOM}summary") or _txt(e, f"{ATOM}content"), limite_resumo),
                          "videos": _videos(e, f"{ATOM}summary", f"{ATOM}content")})
    else:
        canal = raiz.find("channel")
        for e in (canal.findall("item") if canal is not None else raiz.findall(".//item")):
            itens.append({"titulo": texto_limpo(_txt(e, "title")), "link": (e.findtext("link") or "").strip(), "data": _data(e.findtext("pubDate")),
                          "resumo": texto_limpo(_txt(e, "description"), limite_resumo), "videos": _videos(e, "description", CONTEUDO, "link")})
    return [i for i in itens if i["titulo"] and re.match(r"^https?://", i["link"])]
