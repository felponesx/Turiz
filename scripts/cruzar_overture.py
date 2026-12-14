#!/usr/bin/env python3
"""Cruza o recorte do Overture Maps Places (SP) com a base do front do Turiz — só medição.

Não altera a base, não grava registro por registro e não lê telefone/e-mail: o resultado são
contagens em JSON. Serve para decidir, com número, se o Overture entra como fonte própria
(camada separada, confiança própria) ou não. O Overture nunca é somado direto à base:
"sem par" é candidato (pode ser informal, fechado, duplicado ou erro de categoria).

Entrada do Overture: CSV sem contato, uma linha por lugar já dentro dos polígonos municipais do
IBGE, com as colunas: id, lon, lat, name_primary, basic_category, confidence, has_phone,
has_website, cd_mun.  A base é data/lugares_front.json (esquema posicional do front).

    python scripts/cruzar_overture.py --overture overture_sp_municipal_sem_contato.csv
"""
import argparse
import csv
import hashlib
import json
import math
import re
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAPITAL = "3550308"
RAIO_PADRAO_M = 50.0

# Agrupamentos PROPOSTOS (pendentes de aprovação do dono): não são definição oficial do Turiz.
NUCLEO = {"restaurant", "bar", "fast_food_restaurant"}
AMPLA = NUCLEO | {"casual_eatery", "cafe", "coffee_shop", "smoothie_juice_bar", "lounge",
                  "alcoholic_beverage_venue", "non_alcoholic_beverage_venue", "food_truck_stand", "food_court"}
GRUPOS = {"todos": None, "ampla": AMPLA, "nucleo": NUCLEO}

SEM_NOME = "sem nome comercial registrado"
PALAVRAS_VAZIAS = {"de", "da", "do", "das", "dos", "e", "a", "o", "restaurante", "bar", "lanchonete", "cafe",
                   "cafeteria", "padaria", "pizzaria", "churrascaria", "boteco", "ltda", "me", "eireli", "epp"}
LIMIAR_NOME = 0.5

# posições do esquema do front
P_NOME, P_LAT, P_LNG, P_TEL, P_SITE, P_CENSO = 2, 4, 5, 9, 10, 13


def _sem_acento(texto) -> str:
    s = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def tokens(nome) -> frozenset:
    return frozenset(t for t in re.findall(r"[a-z0-9]+", _sem_acento(nome)) if t not in PALAVRAS_VAZIAS)


def similaridade(a: frozenset, b: frozenset) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def distancia_m(lat1, lng1, lat2, lng2) -> float:
    return math.hypot((lat2 - lat1) * 111320.0, (lng2 - lng1) * 101800.0)


def _bool(v) -> bool:
    return str(v).strip().lower() in ("1", "true", "t", "sim")


def faixa_confianca(c) -> str:
    try:
        c = float(c)
    except (TypeError, ValueError):
        return "sem_confianca"
    return "<0,5" if c < 0.5 else ("0,5-0,8" if c < 0.8 else ">=0,8")


def ler_overture(caminho: Path) -> list[dict]:
    exigidas = {"id", "lon", "lat", "name_primary", "basic_category", "confidence", "has_phone", "has_website", "cd_mun"}
    with caminho.open(encoding="utf-8", newline="") as f:
        leitor = csv.DictReader(f)
        faltam = exigidas - set(leitor.fieldnames or [])
        if faltam:
            raise SystemExit(f"CSV do Overture sem as colunas: {sorted(faltam)}")
        linhas = []
        for r in leitor:
            try:
                lat, lng = float(r["lat"]), float(r["lon"])
            except ValueError:
                continue
            linhas.append({"id": r["id"], "nome_txt": r["name_primary"], "cd_mun": str(r["cd_mun"]),
                           "lat": lat, "lng": lng, "nome": tokens(r["name_primary"]), "cat": r["basic_category"],
                           "conf": r["confidence"], "tel": _bool(r["has_phone"]), "site": _bool(r["has_website"]),
                           "recorte": "capital" if str(r["cd_mun"]) == CAPITAL else "estado_sem_capital"})
    return linhas


def ler_base(caminho: Path) -> list[dict]:
    brutos = json.loads(caminho.read_text(encoding="utf-8"))
    base = []
    for r in brutos:
        nome = str(r[P_NOME] or "")
        base.append({"lat": float(r[P_LAT]), "lng": float(r[P_LNG]), "nome": tokens(nome),
                     "sem_nome": SEM_NOME in _sem_acento(nome), "tel": bool(r[P_TEL]), "site": bool(r[P_SITE]),
                     "censo": len(r) > P_CENSO and r[P_CENSO] == "censo2022"})
    return base


def indexar(base: list[dict], celula: float) -> dict:
    grade = defaultdict(list)
    for i, b in enumerate(base):
        grade[(round(b["lat"] / celula), round(b["lng"] / celula))].append(i)
    return grade


def melhor_par(o: dict, base: list[dict], grade: dict, celula: float, raio: float):
    """-> (classe, índice na base | None). Classes: nome, geo_nome_diferente, geo_base_sem_nome, sem_par."""
    ci, cj = round(o["lat"] / celula), round(o["lng"] / celula)
    melhor = None            # (ordem, similaridade, -distância, índice)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            for i in grade.get((ci + di, cj + dj), ()):
                b = base[i]
                d = distancia_m(o["lat"], o["lng"], b["lat"], b["lng"])
                if d > raio:
                    continue
                s = 0.0 if b["sem_nome"] else similaridade(o["nome"], b["nome"])
                ordem = 2 if s >= LIMIAR_NOME else (1 if b["sem_nome"] else 0)
                cand = (ordem, s, -d, i)
                if melhor is None or cand > melhor:
                    melhor = cand
    if melhor is None:
        return "sem_par", None
    return {2: "nome", 1: "geo_base_sem_nome", 0: "geo_nome_diferente"}[melhor[0]], melhor[3]


def cruzar(overture: list[dict], base: list[dict], raio: float = RAIO_PADRAO_M) -> dict:
    celula = raio / 100000.0
    grade = indexar(base, celula)
    saida = {}
    for grupo, cats in GRUPOS.items():
        itens = [o for o in overture if cats is None or o["cat"] in cats]
        classes = defaultdict(lambda: defaultdict(int))        # recorte -> classe -> n
        sem_par_faixa = defaultdict(lambda: defaultdict(int))   # recorte -> faixa -> n
        sem_par_contato = defaultdict(lambda: defaultdict(int))
        base_casada, ganho_tel, ganho_site, censo_confirmado = set(), set(), set(), set()
        ganho_tel_nome, ganho_site_nome = set(), set()      # só onde o nome também confere (o seguro)
        for o in itens:
            classe, i = melhor_par(o, base, grade, celula, raio)
            classes[o["recorte"]][classe] += 1
            classes["total"][classe] += 1
            if classe == "sem_par":
                for rec in (o["recorte"], "total"):
                    sem_par_faixa[rec][faixa_confianca(o["conf"])] += 1
                    sem_par_contato[rec]["com_telefone"] += int(o["tel"])
                    sem_par_contato[rec]["com_site"] += int(o["site"])
                continue
            base_casada.add(i)
            b = base[i]
            if o["tel"] and not b["tel"]:
                ganho_tel.add(i)
            if o["site"] and not b["site"]:
                ganho_site.add(i)
            if classe == "nome":
                if o["tel"] and not b["tel"]:
                    ganho_tel_nome.add(i)
                if o["site"] and not b["site"]:
                    ganho_site_nome.add(i)
            if b["censo"] and classe == "nome":
                censo_confirmado.add(i)
        total = classes["total"]
        saida[grupo] = {
            "lugares_overture": len(itens),
            "por_recorte_e_classe": {r: dict(c) for r, c in classes.items()},
            "sem_par_por_confianca": {r: dict(c) for r, c in sem_par_faixa.items()},
            "sem_par_com_contato": {r: dict(c) for r, c in sem_par_contato.items()},
            "base_com_par_no_overture": len(base_casada),
            "base_sem_par_no_overture": len(base) - len(base_casada),
            "base_ganharia_telefone_se_nome_confere": len(ganho_tel_nome),
            "base_ganharia_site_se_nome_confere": len(ganho_site_nome),
            "base_ganharia_telefone_mesmo_so_por_coordenada": len(ganho_tel),
            "base_ganharia_site_mesmo_so_por_coordenada": len(ganho_site),
            "censo_confirmado_pelo_overture_por_nome": len(censo_confirmado),
            "sem_par_pct_do_overture": round(100.0 * total.get("sem_par", 0) / len(itens), 1) if itens else 0.0,
        }
    return saida


def amostra_sem_par(overture: list[dict], base: list[dict], n: int = 200, raio: float = RAIO_PADRAO_M) -> list[dict]:
    """Amostra estratificada e determinística (hash do id) dos lugares do Overture sem par na base,
    no agrupamento amplo: recorte (capital / resto do estado) x faixa de confiança. Para conferência manual."""
    celula = raio / 100000.0
    grade = indexar(base, celula)
    celulas = defaultdict(list)
    for o in overture:
        if o["cat"] not in AMPLA:
            continue
        if melhor_par(o, base, grade, celula, raio)[0] == "sem_par":
            celulas[(o["recorte"], faixa_confianca(o["conf"]))].append(o)
    chaves = sorted(celulas)
    escolhidos = []
    for k, chave in enumerate(chaves):
        cota = n // len(chaves) + (1 if k < n % len(chaves) else 0)
        ordenados = sorted(celulas[chave], key=lambda o: hashlib.sha1(o["id"].encode(), usedforsecurity=False).hexdigest())
        for o in ordenados[:cota]:
            escolhidos.append({"recorte": chave[0], "faixa_confianca": chave[1], "id_overture": o["id"], "nome": o["nome_txt"],
                               "categoria": o["cat"], "confianca": round(float(o["conf"]), 2), "cd_mun": o["cd_mun"],
                               "tem_telefone": o["tel"], "tem_site": o["site"],
                               "mapa_osm": f"https://www.openstreetmap.org/?mlat={o['lat']:.6f}&mlon={o['lng']:.6f}#map=19/{o['lat']:.6f}/{o['lng']:.6f}",
                               "tamanho_do_estrato": len(celulas[chave])})
    return escolhidos


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--overture", required=True, type=Path, help="CSV do Overture em SP, sem contato")
    ap.add_argument("--base", type=Path, default=ROOT / "data" / "lugares_front.json")
    ap.add_argument("--raio", type=float, default=RAIO_PADRAO_M, help="metros para considerar o mesmo ponto")
    ap.add_argument("--release", default="", help="release do Overture, só para registrar")
    ap.add_argument("--saida", type=Path, default=ROOT / "data" / "overture_cruzamento.json")
    ap.add_argument("--amostra", type=Path, help="grava aqui o CSV de amostra de conferência manual (lugares sem par)")
    ap.add_argument("--tamanho-amostra", type=int, default=200)
    args = ap.parse_args()

    overture, base = ler_overture(args.overture), ler_base(args.base)
    if args.amostra:
        linhas = amostra_sem_par(overture, base, args.tamanho_amostra, args.raio)
        campos = list(linhas[0]) + ["existe (sim/nao/fechado/duplicado/nao_sei)", "evidencia_ou_observacao"]
        with args.amostra.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=campos)
            w.writeheader()
            w.writerows(linhas)
        print(f"amostra de {len(linhas)} gravada em {args.amostra}")
        return
    resultado = {"gerado_em": date.today().isoformat(), "release_overture": args.release, "raio_metros": args.raio,
                 "linhas_overture": len(overture), "linhas_base": len(base),
                 "limiar_nome": LIMIAR_NOME, "aviso": "contagens; 'sem_par' é candidato e não entra no total sem validação",
                 "cruzamento": cruzar(overture, base, args.raio)}
    args.saida.write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for grupo, r in resultado["cruzamento"].items():
        t = r["por_recorte_e_classe"].get("total", {})
        print(f"{grupo:7} overture={r['lugares_overture']:>7}  mesmo_nome={t.get('nome', 0):>7}  "
              f"so_coord={t.get('geo_nome_diferente', 0) + t.get('geo_base_sem_nome', 0):>7}  sem_par={t.get('sem_par', 0):>7} "
              f"({r['sem_par_pct_do_overture']}%)  base_sem_par={r['base_sem_par_no_overture']:>7}")
    print(f"gravado {args.saida}")


if __name__ == "__main__":
    main()
