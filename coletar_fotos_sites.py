"""Foto e logo de cada lugar tiradas do site cadastrado dele, para a prévia do app com tudo preenchido.

Regras de "local certo": o nome do lugar precisa aparecer no título, no nome do site ou no H1 da página, e um domínio usado
por mais de um lugar (rede, shopping) só fornece a logo, nunca a foto, porque a foto pode ser de outra unidade.
Licença não é filtro (decisão do dono do projeto, veja coletar_fotos.py); a página de origem fica registrada em creditos.json.
Respeita robots.txt. Grava data/site_fotos/<id>.jpg (640x480), <id>-logo.webp e creditos.json. Pode ser retomado."""
import collections
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from app.sources import logos, qualidade_foto as qf
from app.sources.busca_imagens import casa_nome
from app.sources.sites import cliente_http, permitido

PASTA = Path("data/site_fotos")
SOCIAIS = ("instagram.com", "facebook.com", "wa.me", "linktr.ee", "whatsapp.com", "ifood.com", "google.", "youtube.com", "tripadvisor")


def candidatas(soup: BeautifulSoup, base: str) -> list[str]:
    refs = [m.get("content") for m in soup.find_all("meta") if (m.get("property") or m.get("name")) in ("og:image", "og:image:secure_url", "twitter:image")]
    for img in soup.find_all("img", limit=80):
        ref = img.get("data-src") or img.get("src") or ""
        if "logo" not in (ref + " " + (img.get("alt") or "") + " " + " ".join(img.get("class") or [])).lower():
            refs.append(ref)
    vistas = dict.fromkeys(urljoin(base, r) for r in refs if r and not r.startswith("data:"))
    return [u for u in vistas if u.startswith("http") and not u.split("?")[0].lower().endswith((".svg", ".gif", ".ico"))][:8]


def um(lugar: dict, so_logo: bool) -> dict:
    url = lugar["site"].strip()
    url = url if url.startswith("http") else "https://" + url
    ident = str(lugar["id"])
    res = {"nome": lugar["nome"], "pagina": url, "foto": False, "logo": False}
    try:
        with cliente_http(20) as cli:
            if not permitido(url, cli):
                return {**res, "motivo": "robots"}
            r = cli.get(url, follow_redirects=True)
            r.raise_for_status()
            base = str(r.url)
            soup = BeautifulSoup(r.text[:800_000], "html.parser")
            titulos = [soup.title.get_text(" ") if soup.title else "", *(h.get_text(" ") for h in soup.find_all("h1", limit=3)),
                       *(m.get("content") or "" for m in soup.find_all("meta") if m.get("property") in ("og:site_name", "og:title"))]
            if not casa_nome(lugar["nome"], " ".join(titulos)):
                return {**res, "motivo": "nome não confere"}
            res["pagina"] = base
            logo = logos.logo_do_site(lugar, cli)
            if logo:
                (PASTA / f"{ident}-logo.webp").write_bytes(logo["_webp"])
                res["logo"] = True
            if so_logo:
                return {**res, "motivo": "site de várias unidades"}
            for u in candidatas(soup, base):
                dados = logos.baixar(cli, u)
                if not dados:
                    continue
                info = qf.analisar(dados, u)
                if not info["valida"] or info["modo"] != "foto" or info["largura"] < 600 or info["altura"] < 400:
                    continue
                (PASTA / f"{ident}.jpg").write_bytes(qf.adaptar(dados, u, usar_ia=False)[0])
                return {**res, "foto": True, "imagem": u}
            return {**res, "motivo": "sem foto grande no site"}
    except (httpx.HTTPError, OSError, ValueError) as e:
        return {**res, "motivo": type(e).__name__}


def main() -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    lugares = json.load(open("data/lugares.json", encoding="utf-8"))
    com_site = [l for l in lugares if (l.get("site") or "").strip() and l.get("nome") and not any(s in l["site"].lower() for s in SOCIAIS)]
    usos = collections.Counter(logos.dominio(l["site"] if l["site"].startswith("http") else "https://" + l["site"]) for l in com_site)
    registro = PASTA / "creditos.json"
    feitos = json.loads(registro.read_text(encoding="utf-8")) if registro.exists() else {}
    fila = [l for l in com_site if str(l["id"]) not in feitos]
    print("com site próprio:", len(com_site), "| na fila:", len(fila), flush=True)
    fim = time.monotonic() + 45 * 60
    with ThreadPoolExecutor(8) as ex:
        tarefas = {ex.submit(um, l, usos[logos.dominio(l["site"] if l["site"].startswith("http") else "https://" + l["site"])] > 1): l for l in fila}
        for n, t in enumerate(as_completed(tarefas)):
            try:
                feitos[str(tarefas[t]["id"])] = t.result()
            except Exception as e:  # um site com HTML estranho não derruba a coleta
                feitos[str(tarefas[t]["id"])] = {"motivo": type(e).__name__, "foto": False, "logo": False}
            if n % 25 == 0:
                registro.write_text(json.dumps(feitos, ensure_ascii=False), encoding="utf-8")
                print(n, sum(bool(v.get("foto")) for v in feitos.values()), "fotos", sum(bool(v.get("logo")) for v in feitos.values()), "logos", flush=True)
            if time.monotonic() > fim:
                ex.shutdown(cancel_futures=True)
                break
    registro.write_text(json.dumps(feitos, ensure_ascii=False), encoding="utf-8")
    print("fim", len(feitos), "fotos", sum(bool(v.get("foto")) for v in feitos.values()), "logos", sum(bool(v.get("logo")) for v in feitos.values()))
    print(collections.Counter(v.get("motivo", "ok") for v in feitos.values()).most_common())


if __name__ == "__main__":
    main()
