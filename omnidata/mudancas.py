"""Detecção de mudanças: compara o estado atual de cada estabelecimento com o último retrato salvo.
Registra novo, campo alterado e "não encontrado na fonte" (nada é apagado: some da fonte = sinal, não exclusão)."""
import hashlib
import json

CAMPOS = ("nome", "endereco", "bairro", "cep", "telefone", "site", "horario", "tipo", "culinaria")
LIMITE_HISTORICO = 5000


def retrato(lugares) -> dict:
    out = {}
    for l in lugares:
        ref = f"{l['fonte']}:{l['fonte_id']}"
        r = {c: l.get(c) for c in CAMPOS if l.get(c) not in (None, "")}
        if l.get("lat") is not None:
            r["coord"] = f"{l['lat']:.4f},{l['lon']:.4f}"
        out[ref] = r
    return out


def assinatura(r: dict) -> str:
    return hashlib.sha1(json.dumps(r, sort_keys=True, ensure_ascii=False).encode(), usedforsecurity=False).hexdigest()[:16]


def comparar(anterior: dict | None, atual: dict, quando: str, max_eventos=2000) -> tuple[list[dict], dict]:
    """Devolve (eventos, resumo). Sem retrato anterior = primeira execução: só registra a linha de base, sem inventar mudanças."""
    if not anterior:
        return [], {"linha_de_base": True, "registros": len(atual), "novos": 0, "alterados": 0, "nao_encontrados": 0, "campos": {}}
    ev, campos = [], {}
    novos = alterados = sumidos = 0
    for ref, r in atual.items():
        a = anterior.get(ref)
        if a is None:
            novos += 1
            if len(ev) < max_eventos:
                ev.append({"quando": quando, "ref": ref, "tipo": "novo", "nome": r.get("nome", "")})
            continue
        dif = [c for c in set(a) | set(r) if a.get(c) != r.get(c)]
        if dif:
            alterados += 1
            for c in dif:
                campos[c] = campos.get(c, 0) + 1
            if len(ev) < max_eventos:
                ev.append({"quando": quando, "ref": ref, "tipo": "alterado", "nome": r.get("nome", ""),
                           "campos": {c: {"antes": a.get(c), "depois": r.get(c)} for c in sorted(dif)}})
    for ref, a in anterior.items():
        if ref not in atual:
            sumidos += 1
            if len(ev) < max_eventos:
                ev.append({"quando": quando, "ref": ref, "tipo": "nao_encontrado", "nome": a.get("nome", "")})
    return ev, {"linha_de_base": False, "registros": len(atual), "novos": novos, "alterados": alterados, "nao_encontrados": sumidos, "campos": campos}


def acumular(historico: list, eventos: list) -> list:
    return (list(historico or []) + list(eventos))[-LIMITE_HISTORICO:]
