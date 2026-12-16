#!/usr/bin/env python3
"""Gera data/contexto_app.json: o pacote das integrações para o Turiz visual (veja app/integracoes/pacote.py).

  python scripts/gerar_pacote_app.py [--dados data] [--saida data/contexto_app.json]

Roda no GitHub Actions, onde estão as chaves (secrets), antes da atualização diária do app; frontend/build_api_all.py embute o
arquivo no bloco <!--API-CONTEXTO--> da página. Lê os lugares do snapshot data/lugares.json (não precisa de banco).
Códigos de saída: 0 = gravado; 1 = nada útil (sem clima e sem feriados), o arquivo anterior fica como estava."""
import argparse
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.integracoes import pacote  # noqa: E402
from app.integracoes.api import disponiveis  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", default="data")
    ap.add_argument("--saida", default=None)
    a = ap.parse_args(argv)
    saida = a.saida or os.path.join(a.dados, "contexto_app.json")
    lp = os.path.join(a.dados, "lugares.json")
    lugares = json.load(open(lp, encoding="utf-8")) if os.path.exists(lp) else []
    p = pacote.montar(pacote.wikidata_dos_lugares(lugares), pasta_dados=a.dados, recursos=disponiveis())
    com_clima = sum(1 for d in p["dias"].values() if d.get("clima"))
    print(f"dias={len(p['dias'])} dias_com_clima={com_clima} feriados={len(p['feriados'])} wikipedia={len(p['wikipedia'])} "
          f"links_suspeitos={len(p['links_suspeitos'])}")
    for av in p["avisos"]:
        print("aviso:", av)
    if not com_clima and not p["feriados"]:
        print("ERRO: nem clima nem feriados; mantendo o arquivo anterior")
        return 1
    with open(saida, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=1)
    print("gravado:", saida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
