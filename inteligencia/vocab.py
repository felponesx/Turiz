"""Vocabulário compartilhado (data/inteligencia/vocabulario.json) e casamento de frases.

A mesma normalização roda no app (JS) e aqui: minúsculas, sem acento, só [a-z0-9] e espaço. O casamento é por frase mais longa primeiro
("fermentacao natural" ganha de "natural") e tolera um erro de digitação em palavras de 5+ letras (dois em 9+)."""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO = RAIZ / "data" / "inteligencia" / "vocabulario.json"
FACETAS = ("tipos", "culinarias", "pratos", "experiencias")


def norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def distancia(a: str, b: str, limite: int = 2) -> int:
    """Damerau-Levenshtein (transposição de vizinhas conta 1), com corte: devolve limite+1 quando passa do limite."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > limite:
        return limite + 1
    ant2, ant = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        menor = cur[0]
        for j, cb in enumerate(b, 1):
            custo = 0 if ca == cb else 1
            cur[j] = min(ant[j] + 1, cur[j - 1] + 1, ant[j - 1] + custo)
            if ant2 is not None and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], ant2[j - 2] + 1)
            menor = min(menor, cur[j])
        if menor > limite:
            return limite + 1
        ant2, ant = ant, cur
    return ant[-1]


def tolerancia(palavra: str) -> int:
    return 0 if len(palavra) < 5 else 1 if len(palavra) < 9 else 2


@lru_cache(maxsize=4)
def carregar(caminho: str | None = None) -> dict:
    return json.loads(Path(caminho or ARQUIVO).read_text(encoding="utf-8"))


class Vocabulario:
    """Índice de frases -> (faceta, slug). Também guarda zonas, intenções e palavras de parada."""

    def __init__(self, dados: dict | None = None, distritos: list[dict] | None = None):
        self.d = dados or carregar()
        self.frases: dict[str, list[tuple[str, str]]] = {}
        for faceta in FACETAS:
            for slug, item in self.d.get(faceta, {}).items():
                for t in [item.get("rotulo", "")] + list(item.get("termos", [])):
                    self._add(t, faceta, slug)
        for zona, termos in self.d.get("zonas", {}).items():
            for t in termos:
                self._add(t, "zonas", zona)
        for intencao, termos in self.d.get("intencoes", {}).items():
            for t in termos:
                self._add(t, "intencoes", intencao)
        self.distritos = {}
        for dist in distritos or []:
            self._add(dist["nome"], "distritos", str(dist["codigo"]))
            self.distritos[str(dist["codigo"])] = dist
        self.parada = {norm(p) for p in self.d.get("parada", [])}
        self.max_palavras = max((len(f.split()) for f in self.frases), default=1)
        self.palavras_unicas = {f for f in self.frases if " " not in f}

    def _add(self, termo, faceta, slug):
        n = norm(termo)
        if n and (faceta, slug) not in self.frases.setdefault(n, []):
            self.frases[n].append((faceta, slug))

    def rotulo(self, faceta: str, slug: str) -> str:
        if faceta == "distritos":
            return (self.distritos.get(slug) or {}).get("nome", slug)
        if faceta == "zonas":
            return "Centro" if slug == "Centro" else f"Zona {slug}"
        return (self.d.get(faceta, {}).get(slug) or {}).get("rotulo", slug)

    def osm_culinaria(self) -> dict[str, list[tuple[str, str]]]:
        """tag cuisine do OSM -> [(faceta, slug)] (culinária ou prato)."""
        out: dict[str, list[tuple[str, str]]] = {}
        for faceta in ("culinarias", "pratos"):
            for slug, item in self.d.get(faceta, {}).items():
                for tag in item.get("osm", []):
                    out.setdefault(tag, []).append((faceta, slug))
        return out

    def osm_experiencias(self) -> dict[str, str]:
        """'chave=valor' do OSM -> slug de experiência."""
        return {t: slug for slug, item in self.d.get("experiencias", {}).items() for t in item.get("osm_tags", [])}

    def casar(self, texto: str, fuzzy: bool = True) -> tuple[list[dict], list[str], list[dict]]:
        """Divide o texto em frases do vocabulário (a mais longa primeiro). Devolve (achados, palavras_que_sobraram, correcoes)."""
        palavras = norm(texto).split()
        achados, sobras, correcoes = [], [], []
        i = 0
        while i < len(palavras):
            pegou = False
            for n in range(min(self.max_palavras, len(palavras) - i), 0, -1):
                frase = " ".join(palavras[i:i + n])
                if frase in self.frases:
                    for faceta, slug in self.frases[frase]:
                        achados.append({"faceta": faceta, "slug": slug, "termo": frase})
                    i += n
                    pegou = True
                    break
            if pegou:
                continue
            p = palavras[i]
            if p in self.parada:
                i += 1
                continue
            if fuzzy and tolerancia(p):
                melhor = min(((distancia(p, c, tolerancia(p)), c) for c in self.palavras_unicas if abs(len(c) - len(p)) <= tolerancia(p)),
                             default=(99, ""))
                if melhor[0] <= tolerancia(p):
                    for faceta, slug in self.frases[melhor[1]]:
                        achados.append({"faceta": faceta, "slug": slug, "termo": melhor[1], "corrigido_de": p})
                    correcoes.append({"de": p, "para": melhor[1]})
                    i += 1
                    continue
            sobras.append(p)
            i += 1
        return achados, sobras, correcoes
