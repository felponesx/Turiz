"""Fotos do AMBIENTE e da FACHADA publicadas no site oficial do estabelecimento (galeria, "o espaço", "a casa", "sobre").

O og:image da página inicial (imagens.coletar_sites) costuma ser logotipo ou banner com texto; aqui o bot abre também as
páginas de galeria/ambiente do PRÓPRIO site e guarda as fotos grandes que aparecem nelas.

Cuidados:
  - respeita robots.txt em CADA página visitada; no máximo MAX_PAGINAS além da inicial; não segue redes sociais;
  - só guarda referência (URL da foto + página de origem); o bot de fotos baixa, mede a qualidade (qualidade_foto: logotipo,
    arte com texto, tamanho mínimo) e adapta depois. Nada é gerado ou "melhorado" por IA;
  - o site só vale para o lugar se o nome do lugar aparecer no domínio ou na página (o site do cadastro às vezes é de outro);
  - o mesmo domínio em vários lugares = site da REDE: a licença diz isso, e o app avisa que a foto pode não ser desta unidade.
"""
import re
import time
from collections import Counter, defaultdict
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .cardapios import nome_confere
from .imagens import _status_site
from .qualidade_foto import arte_pelo_nome
from .sites import cliente_http, robots_detalhe

MAX_PAGINAS = 2            # páginas de galeria/ambiente por site, além da inicial
MAX_FOTOS = 6              # por lugar
LADO_MIN = 500             # quando a página informa o tamanho (width/height ou srcset), menor lado aceito
LIC_LUGAR = "direitos do estabelecimento (site oficial do lugar)"
LIC_REDE = "direitos do estabelecimento (site oficial da rede, pode não ser desta unidade)"

# páginas que costumam ter fotos do lugar; a ordem é a prioridade
_PAGINAS = [r"galeria|gallery|fotos|photos", r"ambiente|espa[cç]o|estrutura|a-casa|nossa-casa|o-restaurante|o-bar|tour",
            r"sobre|about|quem-somos|conhe[cç]a|historia|unidade"]
_REDE_SOCIAL = re.compile(r"instagram|facebook|tiktok|twitter|x\.com|youtube|wa\.me|whatsapp|ifood|rappi|ubereats|tripadvisor|google", re.I)
# arquivos que não são foto do lugar: logotipo, ícone, selo, botão de loja de apps, imagem de carregamento, cardápio...
_NAO_FOTO = re.compile(r"logo|icon|favicon|sprite|avatar|emoji|badge|selo|seal|flag|bandeira|whats|insta|facebook|ifood|rappi|uber|"
                       r"google|apple|app-?store|play-?store|tripadvisor|placeholder|loading|lazy|blank|pixel|spacer|arrow|seta|"
                       r"cardapio|card%c3%a1pio|qr-?code|mapa|map-|banner|promo|flyer|cupom|oferta|story|stories|\.svg|\.gif|\.ico", re.I)
_TAM_WP = re.compile(r"-(\d{2,4})x(\d{2,4})(?=\.[a-z]{3,4}$)", re.I)


def _abs(base: str, u: str) -> str:
    u = (u or "").strip()
    if not u or u.startswith("data:"):
        return ""
    u = urljoin(base, u)
    if u.startswith("http://"):
        u = "https://" + u[7:]
    return u if u.startswith("https://") else ""


def _maior_do_srcset(srcset: str) -> tuple[str, int]:
    melhor, w = "", 0
    for parte in (srcset or "").split(","):
        p = parte.strip().split()
        if not p:
            continue
        m = re.match(r"(\d+)w$", p[1]) if len(p) > 1 else None
        lw = int(m.group(1)) if m else 0
        if lw >= w:
            melhor, w = p[0], lw
    return melhor, w


def _lado_informado(tag, w_srcset: int, url: str) -> int | None:
    """Menor lado que a página informa (atributos width/height, srcset ou o sufixo -800x600 do WordPress). None se não informa."""
    try:
        w, h = int(str(tag.get("width", "")).strip() or 0), int(str(tag.get("height", "")).strip() or 0)
    except ValueError:
        w = h = 0
    if w and h:
        return min(w, h)
    m = _TAM_WP.search(url.split("?")[0])
    if m:
        return min(int(m.group(1)), int(m.group(2)))
    return w_srcset or None


def fotos_da_pagina(html: str, base_url: str) -> list[str]:
    """URLs de fotos grandes da página, na ordem em que aparecem, sem logotipos, ícones e artes com texto."""
    soup = BeautifulSoup(html or "", "html.parser")
    for t in soup(["header", "footer", "nav", "script", "style", "noscript", "form"]):
        t.decompose()
    vistos, out = set(), []

    def add(u: str, lado: int | None):
        u = _abs(base_url, u)
        if not u or _NAO_FOTO.search(u) or arte_pelo_nome(u) or (lado is not None and lado < LADO_MIN):
            return
        chave = _TAM_WP.sub("", u.split("?")[0]).lower()
        if chave not in vistos:
            vistos.add(chave)
            out.append(u)

    for tag in soup.find_all(["img", "source"]):
        if tag.find_parent("a", href=_REDE_SOCIAL):
            continue
        alt = (tag.get("alt") or "").lower()
        if re.search(r"logo|ícone|icone|icon", alt):
            continue
        cand, w = _maior_do_srcset(tag.get("srcset") or tag.get("data-srcset") or "")
        if not cand:
            cand = tag.get("data-src") or tag.get("data-lazy-src") or tag.get("data-original") or tag.get("src") or ""
        add(cand, _lado_informado(tag, w, cand))
    for tag in soup.find_all(style=re.compile(r"background(-image)?\s*:[^;]*url\(", re.I)):   # fotos de fundo das seções
        m = re.search(r"url\((['\"]?)([^'\")]+)\1\)", tag["style"])
        if m:
            add(m.group(2), None)
    return out


def links_galeria(html: str, base_url: str) -> list[str]:
    """Páginas do MESMO site que costumam ter fotos do ambiente, da mais provável para a menos."""
    soup = BeautifulSoup(html or "", "html.parser")
    host = urlparse(base_url).netloc.lower().removeprefix("www.")
    achados = []
    for a in soup.find_all("a", href=True):
        u = urljoin(base_url, a["href"].strip()).split("#")[0]
        p = urlparse(u)
        if p.scheme not in ("http", "https") or p.netloc.lower().removeprefix("www.") != host or re.search(r"\.(pdf|jpe?g|png|webp)$", p.path, re.I):
            continue
        alvo = (p.path + " " + a.get_text(" ", strip=True)).lower()
        for prio, pad in enumerate(_PAGINAS):
            if re.search(pad, alvo):
                achados.append((prio, u))
                break
    vistos, out = set(), []
    for _, u in sorted(achados, key=lambda x: x[0]):
        if u.rstrip("/") not in vistos and u.rstrip("/") != base_url.split("#")[0].rstrip("/"):
            vistos.add(u.rstrip("/"))
            out.append(u)
    return out[:MAX_PAGINAS]


def _host(url: str) -> str:
    return urlparse(url if "//" in url else "https://" + url).netloc.lower().removeprefix("www.")


def fotos_do_site(client, site: str, nome: str, st: Counter) -> tuple[list[tuple[str, str]], str]:
    """-> ([(url da foto, página onde apareceu)], motivo se não deu). Galeria primeiro, página inicial por último."""
    url = site if site.startswith("http") else "https://" + site
    rb, _ = robots_detalhe(url, client)
    if rb != "ok":
        return [], "robots"
    r = client.get(url)
    r.raise_for_status()
    inicio = str(r.url)
    st["paginas_lidas"] += 1
    if not nome_confere(nome, inicio, BeautifulSoup(r.text, "html.parser").get_text(" ")):
        return [], "nome_nao_confere"
    fotos: list[tuple[str, str]] = []
    for pg in links_galeria(r.text, inicio):
        if robots_detalhe(pg, client)[0] != "ok":
            st["paginas_bloqueadas_robots"] += 1
            continue
        try:
            rp = client.get(pg)
            rp.raise_for_status()
        except httpx.HTTPError:
            st["falhas_pagina"] += 1
            continue
        st["paginas_lidas"] += 1
        fotos += [(f, str(rp.url)) for f in fotos_da_pagina(rp.text, str(rp.url))]
    fotos += [(f, inicio) for f in fotos_da_pagina(r.text, inicio)]
    vistos, out = set(), []
    for f, pg in fotos:
        k = _TAM_WP.sub("", f.split("?")[0]).lower()
        if k not in vistos:
            vistos.add(k)
            out.append((f, pg))
    return out[:MAX_FOTOS], ""


def coletar(lugares: list[dict], client=None, pausa=1.0, limite=None, progresso=None):
    """lugares: [{'fonte','fonte_id','site','nome'}]. Cada site é visitado UMA vez, mesmo que seja de vários lugares (rede).
    -> (registros para Imagem, estatísticas)."""
    client = client or cliente_http(20)
    por_host = defaultdict(list)
    for l in lugares:
        if l.get("site"):
            por_host[_host(l["site"])].append(l)
    hosts = list(por_host)[:limite]
    saida, st = [], Counter()
    for n, host in enumerate(hosts, 1):
        ls = por_host[host]
        rede = len(ls) > 1
        try:
            nome = Counter(l.get("nome", "") for l in ls).most_common(1)[0][0]
            fotos, motivo = fotos_do_site(client, ls[0]["site"], nome, st)
        except httpx.HTTPError:
            st["falhas"] += 1
            if progresso:
                progresso(n, len(hosts), host, falhas=1)
            continue
        if motivo:
            st[motivo] += 1
        if fotos:
            st["sites_com_fotos"] += 1
            for l in ls:
                for f, pg in fotos:
                    saida.append({"lugar_fonte": l["fonte"], "lugar_fonte_id": l["fonte_id"], "fonte": "galeria", "url": f[:600],
                                  "thumb_url": "", "licenca": LIC_REDE if rede else LIC_LUGAR, "autor": "", "creditos_url": pg[:600],
                                  "status": _status_site()})
        if progresso:
            progresso(n, len(hosts), host, itens=[f"{host}: {len(fotos)} foto(s) do ambiente"] if fotos else (), captados=len(fotos))
        time.sleep(pausa)
    st["sites_visitados"] = len(hosts)
    return saida, dict(st)
