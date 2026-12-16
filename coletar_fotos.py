#!/usr/bin/env python3
"""Baixa as fotos APROVADAS (data/imagens.json) e guarda miniaturas locais em data/fotos/<id>.jpg, já ADAPTADAS ao bloco do app
(4:3, 640x480; veja app/sources/qualidade_foto.py): tarjas cortadas, foto enquadrada no assunto, logotipo inteiro sobre fundo próprio.
Nenhuma foto é descartada por qualidade. A análise de cada uma (tipo, nota) vai para data/fotos/qualidade.json.
Motivo: a página do app não pode depender do site de cada estabelecimento (bloqueio de hotlink, https, CSP). Decisão do dono do projeto:
usar as fotos mesmo antes da autorização formal de uso de imagem (veja politicas.yml). Créditos continuam em imagens.json.
Sem dados pessoais. Uso: python coletar_fotos.py [--limite N]"""
import argparse
import json
import os
import re
import sys
import time
from urllib.parse import urlparse
import httpx
from app.sources import qualidade_foto as qf
from bots.status import bot

PASTA = "data/fotos"
UA = "Mozilla/5.0 (compatible; TurizFotosBot/1.0; +https://github.com/felponesx/Turiz)"


def baixar(client, url, referer):
    h = {"User-Agent": UA, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"}
    if referer:
        h["Referer"] = referer
    r = client.get(url, headers=h)
    r.raise_for_status()
    if len(r.content) > 12_000_000:
        raise ValueError("arquivo grande demais")
    return r.content


def miniatura(dados: bytes, url: str = "", registro=None) -> bytes:
    """Miniatura adaptada ao bloco. Lança ValueError se o arquivo não for imagem."""
    jpeg, info = qf.adaptar(dados, url)
    if registro is not None:
        registro.guardar(url, info)
    return jpeg


def em_dia(entrada: dict | None, url: str, arq: str) -> bool:
    """A miniatura já existe, é desta URL e foi feita pela adaptação atual (as antigas, sem adaptação, são refeitas uma vez)."""
    return bool(entrada) and entrada.get("url") == url and entrada.get("adaptacao") == qf.VERSAO and os.path.exists(os.path.join(PASTA, arq))


def refazer_local(arq: str, url: str, indice: dict, chave: str, registro) -> bool:
    """O site não respondeu: adapta a miniatura antiga (já no repositório) em vez de deixá-la fora do bloco."""
    caminho = os.path.join(PASTA, arq)
    if indice.get(chave, {}).get("url") != url or not os.path.exists(caminho):
        return False
    try:
        dados = miniatura(open(caminho, "rb").read(), url, registro)
    except ValueError:
        return False
    open(caminho, "wb").write(dados)
    indice[chave] = {"arquivo": arq, "url": url, "bytes": len(dados), "adaptacao": qf.VERSAO, "da_copia": True}
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limite", type=int)
    a = ap.parse_args()
    with bot("fotos") as rep:
        return _executar(a, rep)


def _executar(a, rep):
    import gzip
    imgs = [i for i in json.load(open("data/imagens.json", encoding="utf-8")) if i.get("status") == "aprovada"]
    snap = "data/eventos_v2.json.gz"
    evs = json.load(gzip.open(snap, "rt", encoding="utf-8"))["eventos"] if os.path.exists(snap) else []
    alvo_total = len(imgs[: a.limite]) + len(evs)
    feitas = 0
    rep.definir(para_processar=alvo_total)
    os.makedirs(PASTA, exist_ok=True)
    indice_p = os.path.join(PASTA, "indice.json")
    indice = json.load(open(indice_p, encoding="utf-8")) if os.path.exists(indice_p) else {}
    ok = falhas = pulados = 0
    motivos = {}
    reg = qf.Registro(os.path.join(PASTA, "qualidade.json"))
    with httpx.Client(timeout=25, follow_redirects=True, transport=httpx.HTTPTransport(local_address="0.0.0.0", retries=1)) as c:  # nosec B104 - é o endereço LOCAL de saída (força IPv4), não um servidor escutando
        for i in imgs[: a.limite]:
            feitas += 1
            rep.progresso(feitas, alvo_total, atual=f"Foto de lugar {i['id']}")
            arq = f"{i['id']}.jpg"
            url = re.sub(r"^http://", "https://", (i["url"] or "").strip()).replace(" ", "%20")
            if em_dia(indice.get(str(i["id"])), url, arq):
                pulados += 1
                rep.contar(ja_existiam=1)
                continue
            ref = i.get("creditos_url") or ""
            ref = f"{urlparse(ref).scheme}://{urlparse(ref).netloc}/" if ref.startswith("http") else ""
            try:
                dados = miniatura(baixar(c, url, ref), url, reg)
            except Exception as exc:
                if refazer_local(arq, url, indice, str(i["id"]), reg):
                    rep.contar(adaptadas_da_copia=1)
                    continue
                falhas += 1
                k = type(exc).__name__ + (f" {exc.response.status_code}" if hasattr(exc, "response") and exc.response is not None else "")
                motivos[k] = motivos.get(k, 0) + 1
                rep.contar(falhas=1)
                continue
            open(os.path.join(PASTA, arq), "wb").write(dados)
            indice[str(i["id"])] = {"arquivo": arq, "url": url, "bytes": len(dados), "adaptacao": qf.VERSAO}
            ok += 1
            rep.contar(baixadas=1)
            rep.item(f"miniatura {arq} ({len(dados)//1024} KB)")
            time.sleep(0.3)
        # imagens dos eventos (snapshot v2): ev-<id>.jpg
        for e in evs:
            feitas += 1
            rep.progresso(feitas, alvo_total, atual=f"Foto do evento {(e.get('nome') or e['id'])}")
            url = re.sub(r"^http://", "https://", (e.get("imagem_url") or "").strip()).replace(" ", "%20")
            if not url.startswith("https://"):
                continue
            chave, arq = f"ev-{e['id']}", f"ev-{e['id']}.jpg"
            if em_dia(indice.get(chave), url, arq):
                pulados += 1
                rep.contar(ja_existiam=1)
                continue
            ref = e.get("url") or ""
            ref = f"{urlparse(ref).scheme}://{urlparse(ref).netloc}/" if ref.startswith("http") else ""
            try:
                dados = miniatura(baixar(c, url, ref), url, reg)
            except Exception as exc:
                if refazer_local(arq, url, indice, chave, reg):
                    rep.contar(adaptadas_da_copia=1)
                    continue
                falhas += 1
                k = "evento " + type(exc).__name__
                motivos[k] = motivos.get(k, 0) + 1
                rep.contar(falhas=1)
                continue
            open(os.path.join(PASTA, arq), "wb").write(dados)
            indice[chave] = {"arquivo": arq, "url": url, "bytes": len(dados), "adaptacao": qf.VERSAO}
            ok += 1
            rep.contar(baixadas=1)
            rep.item(f"miniatura {arq} ({len(dados)//1024} KB)")
            time.sleep(0.3)
    json.dump(indice, open(indice_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    reg.salvar()
    print(f"fotos: baixadas={ok} já_existiam={pulados} falhas={falhas} {motivos}")
    print(f"total no índice: {len(indice)} ({sum(v['bytes'] for v in indice.values())//1024} KB)")
    rep.total_no_sistema(fotos=len(indice), tamanho_kb=sum(v["bytes"] for v in indice.values()) // 1024)


if __name__ == "__main__":
    sys.exit(main())
