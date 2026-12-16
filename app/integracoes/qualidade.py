"""Qualidade e segurança: links suspeitos (Google Safe Browsing) e desempenho do site (PageSpeed Insights)."""
import os
from .base import chave, provedor, requisitar

SAFE_BROWSING = provedor(id="safe_browsing", nome="Google Safe Browsing", categoria="seguranca",
                         faz="Confere se sites de lugares e links de ingresso são golpe, malware ou phishing",
                         variaveis=("GOOGLE_SAFE_BROWSING_KEY",), obter_em="https://console.cloud.google.com/apis/library/safebrowsing.googleapis.com",
                         observacao="A Lookup API v4 é para uso não comercial; em uso comercial o Google indica a Web Risk API.")
PAGESPEED = provedor(id="pagespeed", nome="Google PageSpeed Insights", categoria="seguranca", faz="Nota de desempenho e acessibilidade do front",
                     opcionais=("PAGESPEED_API_KEY",), obter_em="https://developers.google.com/speed/docs/insights/v5/get-started",
                     observacao="Funciona sem chave com limite baixo; a chave só aumenta a cota.")
AMEACAS = ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE", "POTENTIALLY_HARMFUL_APPLICATION"]


def verificar_links(urls: list[str]) -> dict[str, str]:
    """-> {url: tipo_de_ameaça} só das URLs marcadas. Lotes de 500 (limite da API)."""
    k = chave(SAFE_BROWSING)
    urls = sorted({u for u in urls if u and u.startswith(("http://", "https://"))})
    achados = {}
    for i in range(0, len(urls), 500):
        lote = urls[i:i + 500]
        r = requisitar(SAFE_BROWSING, "POST", "https://safebrowsing.googleapis.com/v4/threatMatches:find", params={"key": k},
                       json_corpo={"client": {"clientId": "turiz", "clientVersion": "1.0"},
                                   "threatInfo": {"threatTypes": AMEACAS, "platformTypes": ["ANY_PLATFORM"], "threatEntryTypes": ["URL"],
                                                  "threatEntries": [{"url": u} for u in lote]}}, segredos=(k,), timeout=20)
        for m in r.get("matches") or []:
            achados[(m.get("threat") or {}).get("url", "")] = m.get("threatType", "")
    return achados


def pagespeed(url: str, estrategia: str = "mobile") -> dict:
    params = [("url", url), ("strategy", estrategia)] + [("category", c) for c in ("performance", "accessibility", "best-practices", "seo")]
    k = os.getenv("PAGESPEED_API_KEY", "")
    if k:
        params.append(("key", k))
    r = requisitar(PAGESPEED, "GET", "https://www.googleapis.com/pagespeedonline/v5/runPagespeed", params=params, segredos=(k,), timeout=120)
    cats = (r.get("lighthouseResult") or {}).get("categories") or {}
    return {c: round((v.get("score") or 0) * 100) for c, v in cats.items()}
