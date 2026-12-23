#!/usr/bin/env python3
"""Baixa as fotos APROVADAS (data/imagens.json) e guarda miniaturas locais em data/fotos/<id>.jpg (máx. 640 px, JPEG).
Motivo: a página do app não pode depender do site de cada estabelecimento (bloqueio de hotlink, https, CSP). Decisão do dono do projeto:
usar as fotos mesmo antes da autorização formal de uso de imagem (veja politicas.yml). Créditos continuam em imagens.json.

Só fica o que parece FOTO do lugar (app/sources/qualidade_imagem.py): logotipo, banner, ícone, arte com fundo liso, endereço de
logotipo, foto tirada do site de uma rede e a mesma imagem em lugares diferentes (foto da marca, não da unidade) não viram miniatura.
O motivo fica em data/fotos/descartadas.json (chave = URL), para o bot não baixar de novo; foto de lugar cuja imagem deixou de ser
aprovada também sai. A miniatura pertence à URL, não ao id da imagem (que muda quando o banco é recriado): realinhar() conserta isso.
Fotos de eventos (cartazes) não passam por esse filtro.
Sem dados pessoais. Uso: python coletar_fotos.py [--limite N] [--sem-rede  (só reavalia o que já está baixado)]
Revisão humana ou pedido de remoção: python coletar_fotos.py --descartar 36 104 --motivo "revisão visual: logotipo" (sem rede; tira a
miniatura e registra a URL em descartadas.json, para o bot não baixar de novo)."""
import argparse
import io
import json
import os
import sys
import time
from datetime import date
from urllib.parse import urlparse
import httpx
from PIL import Image, ImageOps
from app.sources.qualidade_imagem import (assinatura, chave_site, motivo_descarte, motivo_url, repetidas_entre_lugares, sites_de_rede,
                                          url_norm)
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


def abrir(dados: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(dados))
    im.load()
    return ImageOps.exif_transpose(im)


def miniatura_de(im: Image.Image) -> bytes:
    if im.mode in ("RGBA", "LA", "P"):
        fundo = Image.new("RGB", im.size, (255, 255, 255))
        im = im.convert("RGBA")
        fundo.paste(im, mask=im.split()[-1])
        im = fundo
    else:
        im = im.convert("RGB")
    im = im.copy()
    im.thumbnail((640, 640))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=72, optimize=True, progressive=True)
    return out.getvalue()


def miniatura(dados: bytes) -> bytes:
    return miniatura_de(abrir(dados))


def _url(u: str) -> str:
    return url_norm(u)


def _ler(caminho, padrao):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def _remover(indice: dict, chave: str, pasta: str = PASTA) -> None:
    v = indice.pop(chave, None)
    if v and not any(x.get("arquivo") == v["arquivo"] for x in indice.values()):
        try:
            os.remove(os.path.join(pasta, v["arquivo"]))
        except OSError:
            pass


def lugares_do_projeto(caminho="data/lugares.json") -> dict:
    """{(fonte, fonte_id): {nome, lat, lon}} — o necessário para saber se dois registros são o mesmo estabelecimento."""
    return {(str(l.get("fonte")), str(l.get("fonte_id"))): {"nome": l.get("nome") or "", "lat": l.get("lat"), "lon": l.get("lon")}
            for l in _ler(caminho, [])}


def carregar_descartadas(caminho: str) -> dict:
    """{url normalizada: {motivo, em}}. (Entradas por id, do formato antigo, são ignoradas: o id de uma imagem muda.)"""
    return {k: v for k, v in (_ler(caminho, {}) or {}).items() if k.startswith("https://") and isinstance(v, dict)}


def redes_das_imagens(imagens: list[dict], lugares: dict) -> dict[str, int]:
    """Sites que atendem lugares em endereços diferentes (rede): a foto tirada deles é da marca. -> {chave_site: unidades}."""
    site_por_lugar = {(str(i["lugar_fonte"]), str(i["lugar_fonte_id"])): i.get("creditos_url") or ""
                      for i in imagens if i.get("fonte") == "site" and i.get("status") != "rejeitada"}
    return sites_de_rede(site_por_lugar, lugares)


def motivo_previo(img: dict, redes: dict) -> str | None:
    """Recusa sem baixar: endereço de logotipo/ícone ou imagem tirada do site de uma rede."""
    m = motivo_url(img.get("url") or "")
    if m:
        return m
    n = redes.get(chave_site(img.get("creditos_url") or "")) if img.get("fonte") == "site" else None
    return f"site de rede ({n} unidades): foto da marca, não da unidade" if n else None


def realinhar(indice: dict, aprovadas: dict, pasta: str = PASTA) -> dict:
    """A miniatura pertence à URL de onde veio, não ao id: o id de uma imagem muda quando o banco é recriado no Actions, e
    data/fotos/<id>.jpg passava a mostrar a foto de OUTRO lugar. Aqui cada arquivo volta para o(s) id(s) que hoje têm a mesma URL;
    o que não tem mais imagem aprovada sai. Muda `indice` e os arquivos. -> contagens."""
    por_url: dict[str, list] = {}
    for iid, i in aprovadas.items():
        por_url.setdefault(url_norm(i["url"]), []).append(iid)
    validas, origem = {}, {}
    for chave, v in indice.items():
        caminho = os.path.join(pasta, v.get("arquivo", ""))
        if not chave.isdigit() or not os.path.exists(caminho):
            continue
        u = url_norm(v.get("url"))
        origem.setdefault(u, caminho)
        if chave in aprovadas and url_norm(aprovadas[chave]["url"]) == u:
            validas[chave] = {**v, "url": u}
    copiar = {}
    for u, ids in por_url.items():                       # lê tudo ANTES de escrever: um arquivo pode estar no nome de outro id
        faltam = [x for x in ids if x not in validas]
        if faltam and u in origem:
            with open(origem[u], "rb") as f:
                copiar[u] = (f.read(), faltam)
    antigos = {k: v for k, v in indice.items() if k.isdigit()}
    for k in antigos:
        indice.pop(k)
    indice.update(validas)
    cont = {"realinhadas": 0, "sem_aprovacao": 0}
    for u, (dados, ids) in copiar.items():
        for iid in ids:
            arq = f"{iid}.jpg"
            with open(os.path.join(pasta, arq), "wb") as f:
                f.write(dados)
            indice[iid] = {"arquivo": arq, "url": u, "bytes": len(dados)}
            cont["realinhadas"] += 1
    usados = {v["arquivo"] for v in indice.values()}
    for k, v in antigos.items():
        if url_norm(v.get("url")) not in por_url:
            cont["sem_aprovacao"] += 1                   # imagem rejeitada, rebaixada para pendente ou apagada: a miniatura sai
        if v.get("arquivo") not in usados:
            try:
                os.remove(os.path.join(pasta, v["arquivo"]))
            except OSError:
                pass
    return cont


def reavaliar(indice: dict, imagens: list[dict], descartadas: dict, lugares: dict, pasta: str = PASTA, hoje: str | None = None) -> dict:
    """Passa as regras nas fotos de LUGAR já baixadas (sem rede). Muda `indice`, `descartadas` e os arquivos. -> contagens."""
    hoje = hoje or date.today().isoformat()
    aprovadas = {str(i["id"]): i for i in imagens if i.get("status") == "aprovada"}
    cont = {**realinhar(indice, aprovadas, pasta), "endereco_ou_rede": 0, "arte_ou_logotipo": 0, "repetidas": 0}
    redes = redes_das_imagens(imagens, lugares)

    def descartar(chave, motivo, contador):
        descartadas[url_norm(aprovadas[chave]["url"])] = {"motivo": motivo, "em": hoje}
        _remover(indice, chave, pasta)
        cont[contador] += 1

    for chave, img in aprovadas.items():               # TODAS as aprovadas, baixadas ou não: senão o app linkaria a original
        u = url_norm(img["url"])
        if u not in descartadas and (m := motivo_previo(img, redes)):
            descartadas[u] = {"motivo": m, "em": hoje}
            cont["endereco_ou_rede"] += 1
        if u in descartadas and chave in indice:
            _remover(indice, chave, pasta)
    assinaturas = {}
    for chave in [k for k in indice if k.isdigit()]:
        try:
            with Image.open(os.path.join(pasta, indice[chave]["arquivo"])) as im:
                im.load()
                motivo = motivo_descarte(im)
                assinaturas[chave] = assinatura(im)
        except OSError:
            motivo = "arquivo ilegível"
        if motivo:
            descartar(chave, motivo, "arte_ou_logotipo")
    fotos = [(k, (str(aprovadas[k]["lugar_fonte"]), str(aprovadas[k]["lugar_fonte_id"])), assinaturas[k]) for k in indice if k.isdigit()]
    for chave, motivo in repetidas_entre_lugares(fotos, lugares).items():
        descartar(chave, motivo, "repetidas")
    return cont


def descartar_manual(chaves, motivo: str, pasta: str = PASTA, hoje: str | None = None) -> dict:
    """Revisão humana ou pedido de remoção (fila remocao_imagem): tira as miniaturas `chaves` do índice e do disco e registra a URL
    em descartadas.json com o motivo, no mesmo formato do bot. Sem rede. -> {chave: "descartada" | "não está no índice"}."""
    motivo = (motivo or "").strip()
    if not motivo:
        raise ValueError("diga o motivo do descarte")
    hoje = hoje or date.today().isoformat()
    indice_p, descartadas_p = os.path.join(pasta, "indice.json"), os.path.join(pasta, "descartadas.json")
    indice, descartadas = _ler(indice_p, {}), carregar_descartadas(descartadas_p)
    out = {}
    for chave in map(str, chaves):
        v = indice.get(chave)
        if not v:
            out[chave] = "não está no índice"
            continue
        descartadas[url_norm(v["url"])] = {"motivo": motivo, "em": hoje}
        _remover(indice, chave, pasta)
        out[chave] = "descartada"
    _gravar(indice_p, indice, descartadas_p, descartadas)
    return out


def _gravar(indice_p, indice, descartadas_p, descartadas):
    ordem = lambda kv: (0, int(kv[0])) if kv[0].isdigit() else (1, kv[0])   # noqa: E731
    with open(indice_p, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(indice.items(), key=ordem)), f, ensure_ascii=False, indent=1)
    with open(descartadas_p, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(descartadas.items())), f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limite", type=int)
    ap.add_argument("--sem-rede", action="store_true", help="não baixa nada: só reavalia as miniaturas que já existem")
    ap.add_argument("--descartar", nargs="+", metavar="ID", help="revisão humana: descarta estas miniaturas (ids do indice.json)")
    ap.add_argument("--motivo", default="", help="motivo do descarte manual (obrigatório com --descartar)")
    a = ap.parse_args()
    if a.descartar:
        if not a.motivo.strip():
            ap.error("--descartar exige --motivo")
        for chave, r in descartar_manual(a.descartar, "revisão humana: " + a.motivo.strip()).items():
            print(f"foto {chave}: {r}")
        return None
    with bot("fotos") as rep:
        return _executar(a, rep)


def _executar(a, rep):
    import gzip
    todas = _ler("data/imagens.json", [])
    imgs = [i for i in todas if i.get("status") == "aprovada"]
    snap = "data/eventos_v2.json.gz"
    evs = json.load(gzip.open(snap, "rt", encoding="utf-8"))["eventos"] if os.path.exists(snap) and not a.sem_rede else []
    if a.sem_rede:
        imgs = []
    alvo_total = len(imgs[: a.limite]) + len(evs)
    feitas = 0
    rep.definir(para_processar=alvo_total)
    os.makedirs(PASTA, exist_ok=True)
    indice_p = os.path.join(PASTA, "indice.json")
    descartadas_p = os.path.join(PASTA, "descartadas.json")
    indice = _ler(indice_p, {})
    descartadas = carregar_descartadas(descartadas_p)
    hoje = date.today().isoformat()
    lugares = lugares_do_projeto()
    redes = redes_das_imagens(todas, lugares)
    alinhamento = realinhar(indice, {str(i["id"]): i for i in todas if i.get("status") == "aprovada"})   # antes de baixar: não rebaixa o que só mudou de id
    ok = falhas = pulados = recusadas = 0
    motivos = {}
    with httpx.Client(timeout=25, follow_redirects=True, transport=httpx.HTTPTransport(local_address="0.0.0.0", retries=1)) as c:  # nosec B104 - é o endereço LOCAL de saída (força IPv4), não um servidor escutando
        for i in imgs[: a.limite]:
            feitas += 1
            rep.progresso(feitas, alvo_total, atual=f"Foto de lugar {i['id']}")
            arq = f"{i['id']}.jpg"
            url = _url(i["url"])
            if url in descartadas:
                pulados += 1                                          # já recusada (logotipo, banner...): não baixa de novo a mesma URL
                rep.contar(ja_recusadas=1)
                continue
            if m := motivo_previo(i, redes):                          # endereço de logotipo ou site de rede: nem baixa
                descartadas[url] = {"motivo": m, "em": hoje}
                _remover(indice, str(i["id"]))
                recusadas += 1
                rep.contar(recusadas=1)
                continue
            if indice.get(str(i["id"]), {}).get("url") == url and os.path.exists(os.path.join(PASTA, arq)):
                pulados += 1
                rep.contar(ja_existiam=1)
                continue
            ref = i.get("creditos_url") or ""
            ref = f"{urlparse(ref).scheme}://{urlparse(ref).netloc}/" if ref.startswith("http") else ""
            try:
                im = abrir(baixar(c, url, ref))
                motivo = motivo_descarte(im)
                dados = None if motivo else miniatura_de(im)
            except Exception as exc:
                falhas += 1
                k = type(exc).__name__ + (f" {exc.response.status_code}" if hasattr(exc, "response") and exc.response is not None else "")
                motivos[k] = motivos.get(k, 0) + 1
                rep.contar(falhas=1)
                continue
            if motivo:
                descartadas[url] = {"motivo": motivo, "em": hoje}
                _remover(indice, str(i["id"]))
                recusadas += 1
                rep.contar(recusadas=1)
                continue
            open(os.path.join(PASTA, arq), "wb").write(dados)
            indice[str(i["id"])] = {"arquivo": arq, "url": url, "bytes": len(dados)}
            ok += 1
            rep.contar(baixadas=1)
            rep.item(f"miniatura {arq} ({len(dados)//1024} KB)")
            time.sleep(0.3)
        # imagens dos eventos (snapshot v2): ev-<id>.jpg (cartazes: sem o filtro de logotipo)
        for e in evs:
            feitas += 1
            rep.progresso(feitas, alvo_total, atual=f"Foto do evento {(e.get('nome') or e['id'])}")
            url = _url(e.get("imagem_url") or "")
            if not url.startswith("https://"):
                continue
            chave, arq = f"ev-{e['id']}", f"ev-{e['id']}.jpg"
            if indice.get(chave, {}).get("url") == url and os.path.exists(os.path.join(PASTA, arq)):
                pulados += 1
                rep.contar(ja_existiam=1)
                continue
            ref = e.get("url") or ""
            ref = f"{urlparse(ref).scheme}://{urlparse(ref).netloc}/" if ref.startswith("http") else ""
            try:
                dados = miniatura(baixar(c, url, ref))
            except Exception as exc:
                falhas += 1
                k = "evento " + type(exc).__name__
                motivos[k] = motivos.get(k, 0) + 1
                rep.contar(falhas=1)
                continue
            open(os.path.join(PASTA, arq), "wb").write(dados)
            indice[chave] = {"arquivo": arq, "url": url, "bytes": len(dados)}
            ok += 1
            rep.contar(baixadas=1)
            rep.item(f"miniatura {arq} ({len(dados)//1024} KB)")
            time.sleep(0.3)
    filtro = reavaliar(indice, todas, descartadas, lugares, hoje=hoje)
    _gravar(indice_p, indice, descartadas_p, descartadas)
    print(f"fotos: baixadas={ok} já_existiam/recusadas_antes={pulados} recusadas_agora={recusadas} falhas={falhas} {motivos}")
    print(f"miniaturas que tinham mudado de id: {alinhamento}")
    print(f"filtro nas já baixadas: {filtro}")
    print(f"total no índice: {len(indice)} ({sum(v['bytes'] for v in indice.values())//1024} KB) | descartadas: {len(descartadas)}")
    rep.total_no_sistema(fotos=len(indice), tamanho_kb=sum(v["bytes"] for v in indice.values()) // 1024, descartadas=len(descartadas))


if __name__ == "__main__":
    sys.exit(main())
