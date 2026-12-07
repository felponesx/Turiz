"""Score de qualidade 0–100 por estabelecimento, em 8 dimensões com pesos configuráveis (config.yml > qualidade.pesos).
Cada dimensão é calculada só com dados reais do registro; nada é estimado para "parecer" melhor."""
from collections import Counter
from datetime import datetime, timezone

CAMPOS_COMPLETUDE = ("nome", "endereco", "bairro", "cep", "telefone", "site", "horario", "culinaria")
FLAGS_INCONSISTENCIA = {"cep_invalido", "cep_fora_de_sp", "fora_da_area", "coordenadas_invalidas"}
FAIXAS = [(80, "excelente"), (60, "boa"), (40, "regular"), (0, "fraca")]


def _idade(iso, agora):
    try:
        t = datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return None
    t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    return (agora - t).days


def dimensoes(l: dict, rev: dict | None, ref_ent: str, relacoes_pendentes: set, conflitos_ent: Counter, familias_ent: set, cfg: dict, agora) -> dict:
    """Cada dimensão entre 0 e 1."""
    presentes = sum(1 for c in CAMPOS_COMPLETUDE if str(l.get(c) or "").strip())
    d = {"completude": presentes / len(CAMPOS_COMPLETUDE)}
    d["confiabilidade"] = (rev["s"] / 100) if rev and rev.get("s") is not None else 0.5
    idade = _idade(l.get("atualizado_em"), agora)
    a = cfg["atualidade_dias"]
    d["atualidade"] = 0.0 if idade is None else 1.0 if idade <= a["recente"] else 0.5 if idade <= a["aceitavel"] else 0.0
    flags = set((rev or {}).get("f") or [])
    d["consistencia"] = max(0.0, 1.0 - 0.5 * len(flags & FLAGS_INCONSISTENCIA) - 0.25 * min(conflitos_ent.get(ref_ent, 0), 2))
    aprox = bool((l.get("extra") or {}).get("coordenada_aproximada"))
    d["geografica"] = 0.0 if flags & {"coordenadas_invalidas", "fora_da_area"} else 0.5 if aprox else 1.0
    d["cadastral"] = 1.0 if "receita" in familias_ent else 0.0
    n = len(familias_ent)
    d["fonte"] = 1.0 if n >= 3 else 0.7 if n == 2 else 0.4 if n == 1 else 0.0
    d["identidade"] = 0.5 if ref_ent in relacoes_pendentes else 1.0
    return {k: round(v, 3) for k, v in d.items()}


def score(dims: dict, pesos: dict) -> int:
    tot = sum(pesos.values())
    return round(sum(pesos[k] * dims.get(k, 0) for k in pesos) * 100 / tot)


def faixa(s: int) -> str:
    return next(n for c, n in FAIXAS if s >= c)


def calcular(lugares, revisao_lugares: list, entidades: dict, proveniencia: dict, cfg: dict, agora=None) -> dict:
    agora = agora or datetime.now(timezone.utc)
    rev = {r["id"]: r for r in revisao_lugares or []}
    fusoes = entidades.get("fusoes", {})
    pend = set()
    for r in entidades.get("relacoes", {}).values():
        if r["estado"] == "pendente":
            pend.update((r["a"], r["b"]))
    conf = Counter(c["ref"] for c in proveniencia.get("conflitos", []))
    fam_ent = {}
    for l in lugares:
        ref = f"{l['fonte']}:{l['fonte_id']}"
        ent = fusoes.get(ref, ref)
        fam_ent.setdefault(ent, set()).update((rev.get(l["id"]) or {}).get("fam") or [l["fonte"]])
    pesos = cfg["pesos"]
    out, dist, soma_dims, faltando = {}, Counter(), Counter(), Counter()
    for l in lugares:
        ref = f"{l['fonte']}:{l['fonte_id']}"
        if ref in fusoes:
            continue        # duplicado fundido: a nota é a do canônico
        dims = dimensoes(l, rev.get(l["id"]), ref, pend, conf, fam_ent.get(ref, set()), cfg, agora)
        s = score(dims, pesos)
        out[ref] = [s] + [dims[k] for k in pesos]
        dist[faixa(s)] += 1
        soma_dims.update(dims)
        for c in CAMPOS_COMPLETUDE:
            if not str(l.get(c) or "").strip():
                faltando[c] += 1
    n = len(out) or 1
    return {"pesos": pesos, "dimensoes": list(pesos), "resumo": {"avaliados": len(out), "media": round(sum(v[0] for v in out.values()) / n, 1),
            "distribuicao": {f: dist.get(f, 0) for _, f in FAIXAS}, "media_por_dimensao": {k: round(100 * soma_dims[k] / n, 1) for k in pesos},
            "campos_faltando": dict(faltando.most_common())}, "lugares": out}
