#!/usr/bin/env python3
"""Mapeamento de itens: calcula, para cada bot, quanto de cada item já está mapeado na base do TURIZ. Grava só data/mapeamento.json.
Ex.: python coletar_mapeamento.py"""
import json
import os

from bots.status import bot
from mapeamento import itens

DADOS = os.environ.get("TURIZ_DADOS", "data")


def main():
    with bot("mapeamento") as rep:
        rep.progresso(0, 0, atual="Lendo a base e contando os itens")
        res = itens.calcular(DADOS)
        tmp = f"{DADOS}/mapeamento.json.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, f"{DADOS}/mapeamento.json")
        rep.progresso(1, 1)
        rep.definir(bots=len(res["bots"]), itens=res["itens_total"], mapeamento_medio=res["base"]["pct_medio"])
        for b, v in res["bots"].items():
            for r in v["itens"][:1]:
                rep.item(f"{b}: {r['nome']} {r['pct']}%" if r["pct"] is not None else f"{b}: {r['nome']}")
        print(f"mapeamento médio da base: {res['base']['pct_medio']}%; {res['itens_total']} itens em {len(res['bots'])} bots")


if __name__ == "__main__":
    main()
