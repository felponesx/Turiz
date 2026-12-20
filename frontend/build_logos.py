#!/usr/bin/env python3
"""Gera mais/logos.json para o app a partir de data/logos.json + data/logos/*.webp (só logos "aprovadas").

  python frontend/build_logos.py <data/logos.json> <data/logos/> <data/lugares.json> <saida/mais/logos.json>

Cada item: n (nome), lat, lon (para casar com o lugar do app pelo nome + 300 m), d (miniatura webp em base64), o (domínio de origem).
Sem logo aprovada, grava lista vazia. Nada é inventado: o arquivo só tem o que o robô achou e aprovou."""
import base64
import json
import os
import sys


def montar(logos: dict, pasta: str, lugares: list[dict]) -> list[dict]:
    idx = {f"{l.get('fonte')}:{l.get('fonte_id')}": l for l in lugares}
    saida = []
    for k, v in sorted((logos.get("logos") or {}).items()):
        l = idx.get(k)
        arq = os.path.join(pasta, v.get("arquivo", ""))
        if v.get("status") != "aprovada" or not l or l.get("lat") is None or not os.path.isfile(arq):
            continue
        with open(arq, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        saida.append({"n": v.get("nome") or l.get("nome"), "lat": l["lat"], "lon": l["lon"], "d": "data:image/webp;base64," + b64,
                      "m": v.get("metodo", "")})
    return saida


def main(a):
    if len(a) != 5:
        print(__doc__)
        return 2
    try:
        logos = json.load(open(a[1], encoding="utf-8"))
    except (OSError, ValueError):
        logos = {}
    lugares = json.load(open(a[3], encoding="utf-8"))
    itens = montar(logos, a[2], lugares)
    os.makedirs(os.path.dirname(a[4]) or ".", exist_ok=True)
    json.dump({"total": len(itens), "logos": itens}, open(a[4], "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("logos no app:", len(itens))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
