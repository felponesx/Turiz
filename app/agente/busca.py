"""Agente de busca: corrige e expande a frase e usa o interpretador de regras (app/eventos/busca.py)."""
import re
from difflib import get_close_matches

from ..eventos import busca as regras
from ..eventos.normalizar import norm_texto

# gíria/sinônimo -> palavra que o interpretador de regras já conhece
SINONIMOS = {"role": "evento", "roles": "eventos", "rolezinho": "evento", "balada": "baladas", "night": "baladas", "show": "shows", "gig": "shows",
             "stand-up": "stand up", "standup": "stand up", "pagodinho": "pagode", "sambinha": "samba", "boteco": "bar", "botecos": "bares",
             "restô": "restaurante", "resto": "restaurante", "gastro": "gastronomia", "tour": "degustacao", "happy hour": "bares",
             "free": "gratis", "grátis": "gratis", "fds": "fim de semana", "finde": "fim de semana", "sabadao": "sabado", "domingao": "domingo",
             "amanhã": "amanha", "hj": "hoje", "amnh": "amanha"}
BARATO = 60.0                       # "barato" sem número: premissa explícita (mostrada na interpretação), em reais
FIXAS = set(regras.CAT_PALAVRAS) | set(regras.MESES) | set(regras.DIAS_SEMANA) | set(regras.PARADA) | {
    "hoje", "amanha", "semana", "mes", "fim", "gratis", "gratuito", "restaurante", "restaurantes", "bar", "bares", "brasil", "ate", "dia", "proximo",
    "proxima", "este", "esta", "esse", "essa", "neste", "nesta"}


def corrigir(texto: str, vocab_extra=()) -> tuple[str, list[tuple[str, str]]]:
    """Troca palavras com erro de digitação pela mais parecida do vocabulário (cutoff alto, só palavras de 5+ letras). -> (texto, correções)."""
    vocab = sorted(FIXAS | {norm_texto(v) for v in vocab_extra if v})
    saida, trocas = [], []
    for w in re.findall(r"[\w$/.,-]+|\S", texto):
        n = norm_texto(w)
        if n in SINONIMOS or w.lower() in SINONIMOS:
            novo = SINONIMOS.get(w.lower()) or SINONIMOS[n]
            trocas.append((w, novo))
            saida.append(novo)
        elif len(n) >= 5 and n.isalpha() and n not in vocab:
            m = get_close_matches(n, vocab, n=1, cutoff=0.82)
            if m and m[0] != n:
                trocas.append((w, m[0]))
                saida.append(m[0])
            else:
                saida.append(w)
        else:
            saida.append(w)
    return " ".join(saida), trocas


def interpretar(db, texto: str, agora=None):
    """-> (Filtros, info) no mesmo formato do interpretador de regras, com `interpretado_por`, `correcoes` e `premissas`."""
    from sqlalchemy import select
    from ..eventos.modelos import EventoLocal
    cidades = [c for c in db.scalars(select(EventoLocal.cidade).distinct()) if c]
    novo, trocas = corrigir(texto[:200], cidades)
    premissas = []
    barato = re.search(r"\b(barat[oa]s?|em conta|economic[oa]s?)\b", norm_texto(novo))
    if barato:
        novo = re.sub(r"(?i)\b(barat[oa]s?|em conta|econ[oô]mic[oa]s?)\b", f"ate {int(BARATO)}", novo, count=1)
        premissas.append(f"\"barato\" = até R$ {int(BARATO)}")
    f, info = regras.interpretar(db, novo, agora)
    info["texto"] = texto
    info["interpretado_por"] = "agente_turiz"
    if trocas:
        info["correcoes"] = [{"de": a, "para": b} for a, b in trocas]
    if premissas:
        info["premissas"] = premissas
    return f, info
