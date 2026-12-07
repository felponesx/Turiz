"""Resolução de entidades: decide se dois registros são o MESMO estabelecimento, com nível de certeza e explicação.

Níveis: confirmada (une automaticamente), provavel e incerta (vão para revisão humana — NUNCA unem sozinhas), distinta.
Toda fusão é reversível: o registro original não é alterado, a fusão é só um mapa duplicado -> canônico, com histórico.
Decisões do painel (aprovar, rejeitar, desfazer) têm prioridade sobre o cálculo e não são refeitas pelo robô."""
import hashlib
import re
from difflib import SequenceMatcher

from revisao.dedup import CONFIRMADO, POSSIVEL, UNIDADE, franquias
from revisao.texto import distancia_m, dominio, nome_chave, normalizar_nome, numero_do_endereco, rua_do_endereco, so_digitos

NIVEIS = ("confirmada", "provavel", "incerta", "distinta")
ACOES = {"aprovar_fusao": "fundida", "rejeitar_fusao": "rejeitada", "desfazer_fusao": "desfeita", "marcar_distintos": "rejeitada"}
LIMITE_HISTORICO = 3000


def chave_par(a, b) -> str:
    x, y = sorted((str(a), str(b)))
    return f"{x}|{y}"


UNIDADE_NO_NOME = re.compile(r"(?:\b(?:loja|unidade|filial)\s+([ivxlc]{1,6}|\d{1,3})|\b([ivx]{2,6}|\d{1,3}))$")


def unidade_no_nome(nome) -> str | None:
    """Numeração de unidade no fim do nome ("Loja VI", "Unidade 2", "Bistrô II"). None quando não há."""
    m = UNIDADE_NO_NOME.search(normalizar_nome(nome or ""))
    return (m.group(1) or m.group(2)) if m else None


def sinais(a: dict, b: dict, rede: bool, max_dist=250) -> dict:
    """Sinais independentes, cada um entre 0 e 1 (ou None quando não dá para comparar). Explicáveis no painel."""
    na, nb = nome_chave(a.get("nome")), nome_chave(b.get("nome"))
    s = {"nome": 1.0 if na == nb else round(SequenceMatcher(None, na, nb).ratio(), 3) if na and nb else 0.0}
    if None not in (a.get("lat"), a.get("lon"), b.get("lat"), b.get("lon")):
        d = distancia_m(a["lat"], a["lon"], b["lat"], b["lon"])
        s["distancia_m"] = round(d)
        s["proximidade"] = round(max(0.0, 1 - d / max_dist), 3)
    else:
        s["distancia_m"], s["proximidade"] = None, None
    ta, tb = so_digitos(a.get("telefone")), so_digitos(b.get("telefone"))
    s["telefone"] = (1.0 if ta[-8:] == tb[-8:] else 0.0) if len(ta) >= 8 and len(tb) >= 8 else None
    da, db = dominio(a.get("site")), dominio(b.get("site"))
    s["site"] = (1.0 if da == db else 0.0) if da and db else None
    ra, rb = rua_do_endereco(a.get("endereco")), rua_do_endereco(b.get("endereco"))
    xa, xb = numero_do_endereco(a.get("endereco")), numero_do_endereco(b.get("endereco"))
    if ra and rb and ra == rb and xa and xb:
        s["endereco"] = 1.0 if xa == xb else 0.0
    elif ra and rb:
        s["endereco"] = 0.6 if ra == rb else 0.2
    else:
        s["endereco"] = None
    s["cep"] = (1.0 if a.get("cep") == b.get("cep") else 0.0) if a.get("cep") and b.get("cep") else None
    ua, ub = unidade_no_nome(a.get("nome")), unidade_no_nome(b.get("nome"))
    s["unidade_diferente"] = bool(ua and ub and ua != ub)
    s["rede"] = rede
    s["coordenada_aproximada"] = bool((a.get("extra") or {}).get("coordenada_aproximada") or (b.get("extra") or {}).get("coordenada_aproximada"))
    return s


PESOS = {"nome": 0.40, "proximidade": 0.20, "telefone": 0.15, "site": 0.10, "endereco": 0.10, "cep": 0.05}


def pontuar(s: dict) -> float:
    """Média ponderada só dos sinais disponíveis. Rede/franquia sem endereço igual e números diferentes na mesma rua derrubam o score."""
    tot = sum(PESOS[k] for k in PESOS if s.get(k) is not None)
    if not tot:
        return 0.0
    v = sum(PESOS[k] * s[k] for k in PESOS if s.get(k) is not None) / tot
    if s.get("endereco") == 0.0 or s.get("unidade_diferente"):   # números diferentes na mesma rua, ou "Loja VI" x "Loja VII"
        v = min(v, 0.3)
    if s.get("rede") and s.get("endereco") != 1.0 and s.get("telefone") != 1.0:
        v = min(v, 0.6)                     # rede com várias unidades: só o endereço ou o telefone confirmam
    if s.get("coordenada_aproximada") and s.get("endereco") is None and s.get("cep") is None:
        v = min(v, 0.85)                    # posição aproximada sozinha não confirma
    return round(v, 3)


def nivel(score: float, cfg: dict) -> str:
    if score >= cfg["confirmada"]:
        return "confirmada"
    if score >= cfg["provavel"]:
        return "provavel"
    if score >= cfg["incerta"]:
        return "incerta"
    return "distinta"


def _ref(l):
    return f"{l['fonte']}:{l['fonte_id']}"


def resolver(lugares: list[dict], pares_dedup: list[dict], decisoes: list[dict], anteriores: dict | None, cfg: dict, agora: str) -> tuple[dict, list[dict]]:
    """Devolve (resultado, eventos_de_historico). `anteriores` = relações do ciclo passado (para registrar só o que mudou)."""
    por_id = {l["id"]: l for l in lugares}
    rede = franquias(lugares)
    dec = {}
    for d in sorted(decisoes or [], key=lambda x: x.get("quando", "")):
        if d.get("acao") in ACOES and d.get("a") and d.get("b"):
            dec[chave_par(d["a"], d["b"])] = d
    relacoes, eventos = {}, []
    for p in pares_dedup:
        a, b = por_id.get(p["a"]), por_id.get(p["b"])
        if not a or not b:
            continue
        ra, rb = _ref(a), _ref(b)
        s = sinais(a, b, nome_chave(a["nome"]) in rede or nome_chave(b["nome"]) in rede, cfg.get("max_distancia_m", 250))
        sc = pontuar(s)
        nv = nivel(sc, cfg)
        if p["tipo"] == UNIDADE:
            nv = "distinta"
        elif nv == "confirmada" and p["tipo"] != CONFIRMADO:
            nv = "provavel"                 # as duas regras precisam concordar para unir sozinho
        elif p["tipo"] == CONFIRMADO and nv in ("incerta", "distinta"):
            nv = "incerta"                  # discordância entre métodos: humano decide
        estado = {"confirmada": "fundida", "provavel": "pendente", "incerta": "pendente", "distinta": "distinta"}[nv]
        origem = "automatica" if estado == "fundida" else "calculo"
        k = chave_par(ra, rb)
        d = dec.get(k)
        if d:
            estado, origem = ACOES[d["acao"]], "revisor"
        can, dup = (ra, rb)
        if p.get("canonico") is not None:
            can = _ref(por_id[p["canonico"]]) if p["canonico"] in por_id else ra
            dup = rb if can == ra else ra
        relacoes[k] = {"a": ra, "b": rb, "ida": p["a"], "idb": p["b"], "nivel": nv, "score": sc, "estado": estado, "origem": origem, "canonico": can, "duplicado": dup,
                       "motivo": "numeração de unidade diferente no nome" if s.get("unidade_diferente") else p.get("motivo", ""), "sinais": s, "decisao": ({"acao": d["acao"], "quando": d.get("quando"), "por": d.get("por", "revisor"), "nota": d.get("nota", "")[:200]} if d else None)}
        ant = (anteriores or {}).get(k)
        if not ant or ant.get("estado") != estado:
            eventos.append({"quando": agora, "par": k, "de": ant.get("estado") if ant else None, "para": estado, "nivel": nv, "score": sc, "origem": origem})
    # decisões sobre pares que o dedup não listou (ex.: revisor uniu dois registros distantes): respeitar também
    for k, d in dec.items():
        if k not in relacoes:
            ra, rb = k.split("|")
            relacoes[k] = {"a": ra, "b": rb, "ida": None, "idb": None, "nivel": "manual", "score": None, "estado": ACOES[d["acao"]], "origem": "revisor", "canonico": ra, "duplicado": rb,
                           "motivo": "decisão manual", "sinais": {}, "decisao": {"acao": d["acao"], "quando": d.get("quando"), "por": d.get("por", "revisor"), "nota": d.get("nota", "")[:200]}}
    fusoes = _fusoes(relacoes)
    resumo = {n: sum(1 for r in relacoes.values() if r["nivel"] == n) for n in NIVEIS}
    resumo.update({"fusoes_ativas": len(fusoes), "fundidas_automaticamente": sum(1 for r in relacoes.values() if r["estado"] == "fundida" and r["origem"] == "automatica"),
                   "aprovadas_revisor": sum(1 for r in relacoes.values() if r["estado"] == "fundida" and r["origem"] == "revisor"),
                   "rejeitadas": sum(1 for r in relacoes.values() if r["estado"] == "rejeitada"), "desfeitas": sum(1 for r in relacoes.values() if r["estado"] == "desfeita"),
                   "pendentes_revisao": sum(1 for r in relacoes.values() if r["estado"] == "pendente")})
    return {"gerado_em": agora, "resumo": resumo, "relacoes": relacoes, "fusoes": fusoes}, eventos


def _fusoes(relacoes: dict) -> dict:
    """Mapa duplicado -> canônico final, só com relações 'fundida'. Cadeias resolvidas, ciclos impossíveis."""
    pai = {}
    for r in sorted(relacoes.values(), key=lambda r: (r["duplicado"], r["canonico"])):
        if r["estado"] == "fundida" and r["duplicado"] != r["canonico"] and r["duplicado"] not in pai:
            pai[r["duplicado"]] = r["canonico"]

    def raiz(x):
        vistos = set()
        while x in pai and x not in vistos:
            vistos.add(x)
            x = pai[x]
        return x
    return {d: raiz(d) for d in pai if raiz(d) != d}


def fila_revisao(resultado: dict, limite=300) -> list[dict]:
    """Pares que precisam de humano, mais prováveis primeiro."""
    pend = [r for r in resultado["relacoes"].values() if r["estado"] == "pendente"]
    return sorted(pend, key=lambda r: (-(r["score"] or 0), r["a"]))[:limite]


def id_decisao(acao, a, b, quando) -> str:
    return hashlib.sha1(f"{acao}|{chave_par(a, b)}|{quando}".encode(), usedforsecurity=False).hexdigest()[:12]
