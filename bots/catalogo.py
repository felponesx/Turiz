"""Catálogo dos 32 bots da arquitetura (bots/catalogo.yml). Só leitura; o painel e os testes usam isto para saber o que existe e o que falta."""
import os
from collections import Counter

import yaml

_ARQ = os.path.join(os.path.dirname(__file__), "catalogo.yml")


def carregar(caminho=_ARQ) -> dict:
    with open(caminho, encoding="utf-8") as f:
        return yaml.safe_load(f)


def resumo(cat=None) -> dict:
    cat = cat or carregar()
    por_estado = Counter(b["estado"] for b in cat["bots"])
    por_camada = {k: sum(1 for b in cat["bots"] if b["camada"] == k) for k in cat["camadas"]}
    return {"bots": len(cat["bots"]), "estados": dict(por_estado), "camadas": por_camada, "motores": len(cat["motores"])}


def como_json() -> str:
    import json
    return json.dumps(carregar(), ensure_ascii=False, indent=1)


def como_js() -> str:
    return "window.CATALOGO_BOTS = " + como_json() + ";\n"


if __name__ == "__main__":
    import sys
    sys.stdout.write(como_js() if "--js" in sys.argv else como_json())
