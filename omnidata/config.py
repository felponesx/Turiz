import os

import yaml

_RAIZ = os.path.dirname(__file__)
_CACHE = {}


def carregar(caminho: str | None = None) -> dict:
    caminho = caminho or os.path.join(_RAIZ, "config.yml")
    if caminho not in _CACHE:
        with open(caminho, encoding="utf-8") as f:
            _CACHE[caminho] = yaml.safe_load(f)
    return _CACHE[caminho]
