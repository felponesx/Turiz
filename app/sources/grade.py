"""Grade de quadrantes para varrer os municípios no Overpass sem estourar o tempo de resposta.

`escala.passo_grid_graus` (0,025° ≈ 2,7 km) define o tamanho do quadrante. Os quadrantes cobrem só os municípios da configuração e o
progresso fica num cursor (`data/osm_grade.json`): se uma execução não der conta de tudo, a seguinte continua de onde parou, e os
quadrantes que falharam são tentados primeiro.

Os limites (bbox) e o número da relação de cada município no OpenStreetMap são descobertos uma vez e guardados em
`data/geo/municipios_osm.json`. Para conferir a consulta de descoberta no overpass-turbo sem rodar nada: `python -m app.sources.grade`.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from math import floor

from .. import escala
from .receita import normalizar_municipio

CACHE_MUNICIPIOS = "data/geo/municipios_osm.json"
CURSOR = "data/osm_grade.json"
LAT0, LON0 = -25.0, -48.0          # origem do reticulado (fora da região): o mesmo quadrante tem sempre as mesmas coordenadas
ENVELOPE = (-24.40, -47.40, -23.00, -46.00)   # só limita a busca por nome dos municípios; não define a região coletada
REL_AREA = 3_600_000_000           # id de área do Overpass = 3600000000 + id da relação


def consulta_municipios(municipios) -> str:
    """Pergunta ao Overpass a relação (id e limites) de cada município: pelo código do IBGE (tag IBGE:GEOCODIGO) ou, se a tag faltar, pelo nome."""
    cods = "|".join(sorted(m.ibge for m in municipios))
    nomes = "|".join(sorted(m.nome for m in municipios))
    s, w, n, e = ENVELOPE
    base = 'rel["boundary"="administrative"]["admin_level"="8"]'
    return (f'[out:json][timeout:90];(\n  {base}["IBGE:GEOCODIGO"~"^({cods})$"];\n'
            f'  {base}["name"~"^({nomes})$"]({s},{w},{n},{e});\n);\nout bb tags;')


def interpretar_municipios(elementos, municipios) -> dict:
    """{ibge: {"rel": id, "bbox": [s, w, n, e]}}. Município sem resposta: erro (nunca se pula um em silêncio)."""
    por_ibge, por_nome = {}, {normalizar_municipio(m.nome): m.ibge for m in municipios}
    for el in elementos:
        b, t = el.get("bounds"), el.get("tags", {})
        if el.get("type") != "relation" or not b:
            continue
        ibge = t.get("IBGE:GEOCODIGO")
        peso = 0 if ibge in {m.ibge for m in municipios} else 1          # a tag do IBGE vale mais que o nome
        ibge = ibge if peso == 0 else por_nome.get(normalizar_municipio(t.get("name", "")))
        if not ibge:
            continue
        item = {"rel": el["id"], "bbox": [b["minlat"], b["minlon"], b["maxlat"], b["maxlon"]], "_peso": peso}
        if ibge not in por_ibge or peso < por_ibge[ibge]["_peso"]:
            por_ibge[ibge] = item
    faltam = [f"{m.nome} ({m.ibge})" for m in municipios if m.ibge not in por_ibge]
    if faltam:
        raise RuntimeError("município(s) não encontrados no OpenStreetMap: " + ", ".join(faltam) + ". Confira a consulta com `python -m app.sources.grade`.")
    return {k: {"rel": v["rel"], "bbox": v["bbox"]} for k, v in por_ibge.items()}


def municipios_osm(post, municipios, cache=CACHE_MUNICIPIOS) -> dict:
    """Relações e limites dos municípios, do cache (data/geo) ou do Overpass (e então guarda no cache)."""
    try:
        with open(cache, encoding="utf-8") as f:
            guardado = json.load(f)
    except (OSError, ValueError):
        guardado = {}
    if all(m.ibge in guardado for m in municipios):
        return {m.ibge: guardado[m.ibge] for m in municipios}
    achados = interpretar_municipios(post(consulta_municipios(municipios)).get("elements", []), municipios)
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    with open(cache + ".tmp", "w", encoding="utf-8") as f:
        json.dump({**guardado, **achados}, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(cache + ".tmp", cache)
    return achados


def area_ql(achados: dict) -> str:
    """Trecho de consulta que define o conjunto `.sp` (nome antigo, mantido) com a área dos municípios."""
    return "(" + "".join(f"area({REL_AREA + v['rel']});" for _, v in sorted(achados.items())) + ")->.sp;"


def quadrantes(bboxes, passo: float) -> list[tuple[float, float, float, float]]:
    """Quadrantes (s, w, n, e) do reticulado que tocam algum dos bbox, em ordem de linha e coluna. Sem repetição."""
    cel = set()
    for s, w, n, e in bboxes:
        i0, i1 = floor(round((s - LAT0) / passo, 9)), floor(round((n - LAT0) / passo, 9))
        j0, j1 = floor(round((w - LON0) / passo, 9)), floor(round((e - LON0) / passo, 9))
        cel |= {(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)}
    r = lambda x: round(x, 6)
    return [(r(LAT0 + i * passo), r(LON0 + j * passo), r(LAT0 + (i + 1) * passo), r(LON0 + (j + 1) * passo)) for i, j in sorted(cel)]


def id_plano(passo: float, achados: dict) -> str:
    """Muda quando muda o tamanho do quadrante ou o conjunto de municípios: o cursor antigo deixa de valer."""
    base = {"p": passo, "r": sorted(v["rel"] for v in achados.values())}
    return hashlib.sha1(json.dumps(base).encode(), usedforsecurity=False).hexdigest()[:12]


def ler_cursor(caminho=CURSOR) -> dict:
    try:
        with open(caminho, encoding="utf-8") as f:
            c = json.load(f)
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


def gravar_cursor(cursor: dict, caminho=CURSOR) -> None:
    os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        json.dump(cursor, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(caminho + ".tmp", caminho)


def planejar(cursor: dict, plano: str, total: int, max_celulas: int | None) -> list[int]:
    """Índices dos quadrantes desta execução: primeiro os que falharam/ficaram pendentes, depois os seguintes ao último visitado.
    Sem `max_celulas`: todos os quadrantes (pendentes primeiro)."""
    c = cursor if cursor.get("id") == plano else {}
    pend = [i for i in c.get("pendentes", []) if 0 <= i < total]
    if not max_celulas:
        ja = set(pend)
        return pend + [i for i in range(total) if i not in ja]
    pend = pend[:max_celulas]
    proxima = c.get("proxima", 0) if 0 <= c.get("proxima", 0) < total else 0
    ja = set(pend)
    return pend + [i for i in range(proxima, min(total, proxima + max_celulas - len(pend))) if i not in ja]


def registrar(cursor: dict, plano: str, total: int, planejados: list[int], concluidos: list[int]) -> dict:
    """Cursor depois da execução. O que foi planejado e não terminou (falha ou tempo esgotado) vira pendente e é o primeiro da próxima.
    Ao varrer até o último quadrante o ciclo fecha e a próxima execução recomeça do primeiro."""
    c = cursor if cursor.get("id") == plano else {"ciclos": 0}
    pend = sorted((set(c.get("pendentes", [])) | set(planejados)) - set(concluidos))
    proxima = max(c.get("proxima", 0), max(planejados) + 1) if planejados else c.get("proxima", 0)
    ciclos = c.get("ciclos", 0)
    if proxima >= total:
        proxima, ciclos = 0, ciclos + 1
    return {"id": plano, "total": total, "proxima": proxima, "pendentes": pend, "ciclos": ciclos, "atualizado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")}


if __name__ == "__main__":
    print(consulta_municipios(escala.carregar().municipios))
