#!/usr/bin/env python3
"""Robô de logos (veja app/sources/logos.py).

  python coletar_logos.py [--limite 600] [--pausa 1.0] [--metodos wikidata site commons]

Fila: lugares com site oficial primeiro; depois os com foto aprovada (os que o app publica). Grava referências em
data/logos.json e miniaturas em data/logos/. Logo aprovada não é trocada por outra de confiança menor; quem foi
pesquisado sem sucesso só volta depois de DIAS_ESPERA dias."""
import argparse
import json
import os
import time
from datetime import date, datetime, timedelta, timezone

from app.sources import logos as L
from bots.status import bot

SAIDA = "data/logos.json"
PASTA = "data/logos"
DIAS_ESPERA = 30


def ler(caminho=SAIDA) -> dict:
    try:
        d = json.load(open(caminho, encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    return d if isinstance(d, dict) else {}


def gravar(d: dict, caminho=SAIDA):
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=0, sort_keys=True)
    os.replace(caminho + ".tmp", caminho)


def montar_fila(lugares: list[dict], imagens: list[dict], estado: dict, hoje: date, limite: int, sites_extra: dict | None = None) -> list[dict]:
    corte = (hoje - timedelta(days=DIAS_ESPERA)).isoformat()
    aprovadas = {(i.get("lugar_fonte"), str(i.get("lugar_fonte_id"))) for i in imagens if i.get("status") == "aprovada"}
    fila = []
    for l in lugares:
        k = f"{l.get('fonte')}:{l.get('fonte_id')}"
        reg = (estado.get("logos") or {}).get(k)
        if reg and reg.get("status") == "aprovada":
            continue
        if (estado.get("tentados") or {}).get(k, "") >= corte:
            continue
        if not L.palavras(l.get("nome") or ""):
            continue
        if not l.get("site") and (sites_extra or {}).get(k):
            l = {**l, "site": sites_extra[k]}                 # site achado pelo Muse e conferido por nós
        prio = 0 if l.get("site") else 1 if (l.get("fonte"), str(l.get("fonte_id"))) in aprovadas else 2
        if prio == 2:
            continue                      # sem site e sem foto aprovada: ainda não vale a pesquisa
        fila.append((prio, l.get("nome") or "", l))
    return [x[-1] for x in sorted(fila, key=lambda t: t[:2])][:limite]


def processar(fila, estado, client_site, client_wiki, metodos, pausa=1.0, hoje=None, progresso=None, pasta=PASTA):
    hoje = (hoje or date.today()).isoformat()
    est = {"achadas": 0, "aprovadas": 0, "pendentes": 0, "sem_logo": 0}
    logos = estado.setdefault("logos", {})
    tent = estado.setdefault("tentados", {})
    for n, l in enumerate(fila, 1):
        k = f"{l['fonte']}:{l['fonte_id']}"
        tent[k] = hoje
        r = L.buscar_logo(l, client_site, client_wiki, metodos)
        if r and L.pode_substituir(logos.get(k), r):
            arq = L.salvar_miniatura(pasta, r.pop("_webp"))
            logos[k] = {"arquivo": arq, "nome": l.get("nome"), "url_origem": r["url"], "pagina": r["pagina"], "metodo": r["metodo"],
                        "confianca": r["confianca"], "status": r["status"], "licenca": r["licenca"], "largura": r["largura"],
                        "altura": r["altura"], "em": hoje}
            est["achadas"] += 1
            est["aprovadas" if r["status"] == "aprovada" else "pendentes"] += 1
        elif not r:
            est["sem_logo"] += 1
        if progresso:
            progresso(n, len(fila), l.get("nome"))
        time.sleep(pausa)
    return est


def processar_marcas(redes, estado, client_wiki, pausa=1.0, hoje=None, pasta=PASTA, limite=150):
    """Logo de cada rede (franquias): Wikidata com descrição de comida + logo + site. Só aprovada vai para o app."""
    hoje = (hoje or date.today()).isoformat()
    corte = (date.fromisoformat(hoje) - timedelta(days=DIAS_ESPERA)).isoformat()
    marcas = estado.setdefault("marcas", {})
    tent = estado.setdefault("marcas_tentadas", {})
    est = {"marcas_aprovadas": 0, "marcas_sem_logo": 0}
    feitas = 0
    for r in redes:
        k = r["k"]
        if (marcas.get(k) or {}).get("status") == "aprovada" or tent.get(k, "") >= corte:
            continue
        if feitas >= limite:
            break
        feitas += 1
        tent[k] = hoje
        achou = L.logo_marca(r["n"], client_wiki)
        if achou:
            arq = L.salvar_miniatura(pasta, achou.pop("_webp"))
            marcas[k] = {"arquivo": arq, "nome": r["n"], "url_origem": achou["url"], "pagina": achou["pagina"], "metodo": achou["metodo"],
                         "confianca": achou["confianca"], "status": "aprovada", "licenca": achou["licenca"], "em": hoje}
            est["marcas_aprovadas"] += 1
        else:
            est["marcas_sem_logo"] += 1
        time.sleep(pausa)
    return est


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limite", type=int, default=600)
    ap.add_argument("--pausa", type=float, default=1.0)
    ap.add_argument("--metodos", nargs="*", default=list(L.METODOS), choices=list(L.METODOS))
    a = ap.parse_args(argv)
    with bot("logos") as rep:
        lugares = json.load(open("data/lugares.json", encoding="utf-8"))
        try:
            imagens = json.load(open("data/imagens.json", encoding="utf-8"))
        except (OSError, ValueError):
            imagens = []
        estado = ler()
        from omnidata import muse
        fila = montar_fila(lugares, imagens, estado, date.today(), a.limite, muse.sites_provaveis())
        rep.definir(na_fila=len(fila))
        cs, cw = L.clientes()
        from omnidata import franquias as FR
        est_m = processar_marcas(FR.gerar(lugares)[:250], estado, cw, a.pausa)
        print("marcas:", est_m)
        est = processar(fila, estado, cs, cw, a.metodos, a.pausa, progresso=rep.progresso)
        estado["gerado_em"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        gravar(estado)
        print("logos:", est, "| total no arquivo:", len(estado.get("logos", {})))
        rep.contar(**est, **est_m)


if __name__ == "__main__":
    main()
