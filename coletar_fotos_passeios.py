"""Fotos livres (Wikimedia Commons) para os passeios e locais da aba "O que fazer" que ainda não têm foto própria.

Lê data/tour_fotos/alvo.json ([id, nome, lat, lon]), procura com o robô de imagens (foto a até 150 m com o nome do
lugar), baixa a melhor de licença livre em 640x427 e grava data/tour_fotos/<id>.jpg e data/tour_fotos/creditos.json.
Pode ser interrompido e rodado de novo: quem já foi pesquisado não é pesquisado outra vez.
"""
import io
import json
import time
from pathlib import Path

import httpx
from PIL import Image, ImageOps

from app.sources import busca_imagens as busca

PASTA = Path("data/tour_fotos")
SAIDA = (640, 427)


def pedir(funcao):
    for tentativa in range(5):
        try:
            return funcao()
        except httpx.HTTPStatusError as e:
            if e.response.status_code != 429:
                raise
            time.sleep(int(e.response.headers.get("retry-after", "30")) + 5 * tentativa)
    raise SystemExit("o Commons pediu para parar (429 repetido)")


def baixar(cliente: httpx.Client, url: str) -> bytes:
    r = cliente.get(url)
    r.raise_for_status()
    return r.content


def main(minutos: int = 50) -> None:
    alvo = json.loads((PASTA / "alvo.json").read_text(encoding="utf-8"))
    registro = PASTA / "creditos.json"
    feitos = json.loads(registro.read_text(encoding="utf-8")) if registro.exists() else {}
    fim = time.monotonic() + minutos * 60
    with httpx.Client(headers={"User-Agent": busca.UA_WIKI}, timeout=60, follow_redirects=True) as cliente:
        for n, (ident, nome, lat, lon) in enumerate(alvo):
            if ident in feitos:
                continue
            if time.monotonic() > fim:
                break
            try:
                achadas = pedir(lambda: busca.commons_perto({"nome": nome, "lat": lat, "lon": lon}, cliente))
                boas = [c for c in busca.melhores(achadas, 6) if c["status"] == "aprovada" and (c.get("largura") or 0) >= 800 and c.get("thumb_url")]
                feitos[ident] = None
                if boas:
                    c = boas[0]
                    imagem = Image.open(io.BytesIO(pedir(lambda: baixar(cliente, c["thumb_url"])))).convert("RGB")
                    ImageOps.fit(imagem, SAIDA, Image.LANCZOS).save(PASTA / f"{ident}.jpg", "JPEG", quality=68, optimize=True)
                    if ident.startswith("inc-"):  # destaques: guarda até 6 opções para escolher a melhor
                        for k, outra in enumerate(boas[1:], 1):
                            foto = Image.open(io.BytesIO(pedir(lambda: baixar(cliente, outra["thumb_url"])))).convert("RGB")
                            ImageOps.fit(foto, SAIDA, Image.LANCZOS).save(PASTA / f"{ident}-{k}.jpg", "JPEG", quality=68, optimize=True)
                    feitos[ident] = {"outras": [{"autor": o["autor"], "licenca": o["licenca"], "pagina": o["creditos_url"]} for o in boas[1:]] if ident.startswith("inc-") else [], "autor": c["autor"], "licenca": c["licenca"], "pagina": c["creditos_url"], "nome": nome}
            except (httpx.HTTPError, OSError) as e:
                print("falhou", ident, type(e).__name__, flush=True)
            if n % 25 == 0:
                registro.write_text(json.dumps(feitos, ensure_ascii=False), encoding="utf-8")
                print(n, "pesquisados", len(feitos), "com foto", sum(bool(v) for v in feitos.values()), flush=True)
            time.sleep(1)
    registro.write_text(json.dumps(feitos, ensure_ascii=False), encoding="utf-8")
    print("fim:", len(feitos), "de", len(alvo), "com foto", sum(bool(v) for v in feitos.values()))


if __name__ == "__main__":
    main()
