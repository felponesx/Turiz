#!/usr/bin/env python3
"""Ranking de "badalados" a partir de EVIDÊNCIA publicada, nunca de nota inventada.

Pontos (cada um com a prova junto, para o app mostrar "por quê"):
  prêmio no Wikidata (ex.: estrela Michelin)  +10 por prêmio distinto (máx. 2)
  notícia/menção de PREMIAÇÃO nos feeds       +3 cada (máx. 3)
  menções recomendação/lista                  +1 cada (máx. 3)
  veículos distintos que citaram nos 180 dias +2 por veículo (máx. 4)
Só entra quem tem ao menos 1 prova. Saída: data/badalados.json com `cidade` (top N) e `regioes` (top N por bairro).

  python -m omnidata.badalados"""
import argparse
import sys
from collections import defaultdict
from datetime import datetime, timezone

import math
import re

from . import arquivos

SE = (-23.5505, -46.6333)   # Praça da Sé: centro de referência


def zona_aprox(coord):
    """Zona APROXIMADA pela posição em relação à Sé (Centro até 3 km; depois setores de 90°). Não é o limite oficial da prefeitura."""
    if not coord or len(coord) < 2:
        return ""
    dy = (coord[0] - SE[0]) * 111.0
    dx = (coord[1] - SE[1]) * 111.0 * math.cos(math.radians(SE[0]))
    if math.hypot(dx, dy) <= 3.0:
        return "Centro"
    ang = math.degrees(math.atan2(dy, dx)) % 360          # 0 = leste, 90 = norte
    return "Zona Leste" if ang >= 315 or ang < 45 else "Zona Norte" if ang < 135 else "Zona Oeste" if ang < 225 else "Zona Sul"

# equipamentos culturais/comerciais que a imprensa cita mas que não são "o melhor restaurante": ficam fora do ranking
NAO_COMIDA = re.compile(r"\b(sesc|shopping|livraria|cine|cinema|teatro|museu|japan house|sky|centro cultural)\b", re.I)
TIPOS_COMIDA = {"restaurante", "bar", "cafe", "padaria", "cervejaria", "casa_noturna"}


def _v(e, campo):
    x = e.get(campo)
    return x[0] if isinstance(x, list) and x else x


def calcular(base: dict, indicadores: dict, top_cidade=30, top_regiao=5) -> dict:
    ranking = []
    for ref, e in (base.get("entidades") or {}).items():
        ind = indicadores.get(ref) or {}
        premios = list(dict.fromkeys(e.get("premios") or []))
        provas, pontos = [], 0
        if premios:
            pontos += 10 * min(len(premios), 2)
            provas.append({"tipo": "premio", "texto": " / ".join(premios[:2]), "fonte": "Wikidata (CC0)"})
        if ind.get("premiacoes"):
            pontos += 3 * min(ind["premiacoes"], 3)
            provas.append({"tipo": "premiacao_na_imprensa", "n": ind["premiacoes"]})
        if ind.get("recomendacoes"):
            pontos += min(ind["recomendacoes"], 3)
            provas.append({"tipo": "recomendacao_ou_lista", "n": ind["recomendacoes"]})
        vs = ind.get("veiculos") or []
        if vs and ind.get("recentes"):
            pontos += 2 * min(len(vs), 4)
            provas.append({"tipo": "citado_por_veiculos", "veiculos": vs[:6], "n_mencoes": ind.get("mencoes", 0)})
        if not provas:
            continue
        nome = _v(e, "nome") or ind.get("nome")
        if not nome or NAO_COMIDA.search(nome):
            continue
        ranking.append({"ref": ref, "nome": nome, "bairro": _v(e, "bairro") or "", "zona": zona_aprox(_v(e, "coordenada")), "pontos": pontos, "provas": provas,
                        "links": (ind.get("links") or [])[:3]})
    ranking.sort(key=lambda r: (-r["pontos"], r["nome"]))
    por_bairro = defaultdict(list)
    for r in ranking:
        if r["bairro"]:
            por_bairro[r["bairro"]].append(r)
    regioes = {b: v[:top_regiao] for b, v in sorted(por_bairro.items())}
    por_zona = defaultdict(list)
    for r in ranking:
        if r["zona"]:
            por_zona[r["zona"]].append(r)
    return {"melhor_da_cidade": ranking[:1], "cidade": ranking[:top_cidade], "zonas": {z: v[:top_regiao] for z, v in sorted(por_zona.items())},
            "melhor_por_zona": {z: v[0] for z, v in sorted(por_zona.items())}, "regioes": regioes,
            "melhor_por_bairro": {b: v[0] for b, v in regioes.items()}, "total_com_evidencia": len(ranking)}


def gerar(dados="data", agora=None) -> dict:
    agora = agora or datetime.now(timezone.utc)
    base = arquivos.ler(dados, "base.json.gz", {}) or {}
    ind = (arquivos.ler(dados, "editorial.json", {}) or {}).get("indicadores") or {}
    out = calcular(base, ind) | {"gerado_em": agora.isoformat(timespec="seconds"),
                                 "metodo": "pontos por evidência publicada (prêmio, imprensa, veículos); sem nota inventada"}
    arquivos.gravar(dados, "badalados.json", out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", default="data")
    a = ap.parse_args(argv)
    o = gerar(a.dados)
    print(f"badalados: {o['total_com_evidencia']} com evidência; {len(o['regioes'])} bairros")
    return 0


if __name__ == "__main__":
    sys.exit(main())
