"""Classificação de lugares: padaria, doceria, cafeteria e temático.

Regras explícitas e conservadoras (sem palpite): primeiro a tag de culinária do OpenStreetMap (ex.: cuisine=bakery),
depois o nome por palavra inteira. Um lugar só vira padaria, doceria ou cafeteria por motivo verificável.
Bar continua bar, mesmo que o nome tenha outra palavra. Temático vem de uma marca explícita no nome, na culinária
ou na descrição ("temático", "temática", "themed", "medieval"). Estilo visual (vintage, retrô) não conta.
"""
import re

TIPOS = ("restaurante", "bar", "padaria", "doceria", "cafeteria")

CUISINE_PADARIA = {"bakery"}
CUISINE_DOCERIA = {"confectionery", "pastry", "chocolate"}
# tags que não definem o tipo sozinhas: um restaurante com café ou bolo no cardápio continua restaurante
CUISINE_NEUTRA = {"coffee_shop", "coffee", "cafe", "cake", "ice_cream", "sandwich", "tea", "juice", "local", "dessert", "breakfast", "brunch", "bakery"}
CUISINE_CAFE = {"coffee_shop", "coffee", "cafe"}

RE_PADARIA = re.compile(r"\b(padarias?|panificadoras?)\b", re.IGNORECASE)
RE_DOCERIA = re.compile(r"\b(docerias?|confeitarias?|brigadeiros?|cupcakes?|cakes?|pâtisseries?|patisseries?)\b", re.IGNORECASE)
RE_CAFE_NOME = re.compile(r"^(cafés?|cafeterias?|coffee)\b", re.IGNORECASE)
RE_TEMATICO = re.compile(r"\b(tem[aá]tic[oa]s?|themed|medieval)\b", re.IGNORECASE)


def _cuisines(culinaria: str | None) -> set[str]:
    return {c.strip().lower() for c in re.split(r"[;,]", culinaria or "") if c.strip()}


def classificar(nome: str | None, culinaria: str | None, tipo_base: str = "restaurante", descricao: str | None = None) -> tuple[str, bool]:
    """Devolve (tipo, tematico). `tipo_base` é o que a fonte já informou (restaurante, bar ou cafeteria)."""
    nome = nome or ""
    cuis = _cuisines(culinaria)
    tematico = bool(RE_TEMATICO.search(f"{nome} {culinaria or ''} {descricao or ''}"))
    if tipo_base == "bar":
        return "bar", tematico
    if cuis & CUISINE_PADARIA or RE_PADARIA.search(nome):
        return "padaria", tematico
    if cuis & CUISINE_DOCERIA or RE_DOCERIA.search(nome):
        return "doceria", tematico
    cafe_pela_culinaria = bool(cuis & CUISINE_CAFE) and cuis <= CUISINE_NEUTRA
    if tipo_base == "cafeteria" or cafe_pela_culinaria or RE_CAFE_NOME.search(nome):
        return "cafeteria", tematico
    return "restaurante", tematico


def aplicar(registro: dict) -> dict:
    """Atualiza tipo e marca de temático de um registro (lugar do snapshot ou da coleta). Muta e devolve o dicionário."""
    extra = registro.get("extra") or {}
    tipo, tematico = classificar(registro.get("nome"), registro.get("culinaria"), registro.get("tipo") or "restaurante", extra.get("description"))
    registro["tipo"] = tipo
    if tematico:
        extra["tematico"] = True
    else:
        extra.pop("tematico", None)
    registro["extra"] = extra
    return registro
