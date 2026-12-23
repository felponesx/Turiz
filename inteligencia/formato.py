"""Formato compacto do detalhe de um lugar (arquivos detalhe/d-<distrito>.json do V2) e a volta para o perfil legível.

O app (frontend/v2/turiz_v2.js) faz a mesma expansão; tests/inteligencia/test_formato.py garante ida e volta sem perda.
Campos vazios não são gravados: ausência = "não informado"."""
from __future__ import annotations

from revisao.score import FAIXA_ROTULO

from .perfil import ESTADOS, ORDEM_PARTES, explicar_confianca

FAIXAS = list(FAIXA_ROTULO) + ["aguardando_revisao"]
FACETAS = (("t", "tipos", "tipos"), ("c", "especialidades", "culinarias"), ("p", "pratos", "pratos"), ("x", "experiencias", "experiencias"))
CAMPOS_PV = ("nome", "endereco", "bairro", "cep", "telefone", "site", "horario", "culinaria", "coordenadas")


def compactar(p: dict, cod: dict[str, dict[str, int]]) -> dict:
    est = {e: i for i, e in enumerate(ESTADOS)}
    d: dict = {}
    for k, campo in (("e", "endereco"), ("cep", "cep"), ("tel", "telefone"), ("site", "site"), ("hor", "horario"), ("cul", "culinaria"), ("ini", "inicio_atividade"), ("at", "atualizado_em")):
        if p.get(campo):
            d[k] = p[campo]
    if p.get("municipio") and p["municipio"] != "São Paulo":
        d["mun"] = p["municipio"]
    t = p.get("territorio") or {}
    d["tr"] = [t.get("status"), t.get("precisao"), t.get("origem")]
    f = {}
    for k, campo, faceta in FACETAS:
        lst = [[cod[faceta][e["slug"]] * 8 + est[e["estado"]], e["origem"], *e.get("outras", [])] for e in p.get(campo, []) if e["slug"] in cod[faceta]]
        if lst:
            f[k] = lst
    if f:
        d["f"] = f
    acc = (p.get("acessibilidade") or {}).get("cadeira_de_rodas")
    if acc:
        d["acc"] = acc
    if p.get("ambiente"):
        d["amb"] = p["ambiente"]
    if p.get("preco"):
        d["preco"] = p["preco"]
    if p.get("cardapios"):
        d["card"] = [[c["url"], c.get("plataforma") or "", c["estado"], c["itens"]] for c in p["cardapios"]]
    if p.get("redes_sociais"):
        d["redes"] = [[r["rede"], r["url"], r["estado"]] for r in p["redes_sociais"]]
    c = p.get("confianca") or {}
    if c.get("score") is not None:
        d["cf"] = [c["score"], FAIXAS.index(c["faixa"]), [c["partes"].get(k) for k in ORDEM_PARTES], c.get("fam") or [], c.get("alertas") or [],
                   c.get("completude"), 1 if c.get("publicavel") else 0]
    pv = p.get("proveniencia") or {}
    base = next((x for x in pv.values() if x.get("fonte")), {})
    nao = [k for k in CAMPOS_PV if (pv.get(k) or {}).get("estado") == "nao_informado"]
    desat = 1 if any((pv.get(k) or {}).get("estado") == "desatualizado" for k in CAMPOS_PV) else 0
    aprox = 1 if (pv.get("coordenadas") or {}).get("estado") == "inferido" else 0
    conf = {k: [[v.get("valor"), v.get("fonte"), v.get("estado")] for v in x.get("valores", [])] for k, x in pv.items() if x.get("estado") == "em_conflito"}
    d["pv"] = [base.get("fonte"), base.get("obtido_em"), nao, desat, aprox, conf]
    fi = p.get("foto_info")
    if fi:
        d["foto"] = [fi["arquivo"], fi["licenca"], fi["autor"], fi["credito"], fi["estado"], fi["fonte"]]
    return d


def expandir(d: dict, facetas: dict[str, list[str]]) -> dict:
    """Detalhe compacto -> mesmo conteúdo do perfil (o que o app e a API mostram)."""
    from .perfil import ESTADO_DA_FONTE, FONTE_ROTULO
    out = {"endereco": d.get("e", ""), "cep": d.get("cep", ""), "telefone": d.get("tel", ""), "site": d.get("site", ""), "horario": d.get("hor", ""),
           "culinaria": d.get("cul", ""), "inicio_atividade": d.get("ini", ""), "atualizado_em": d.get("at", ""), "municipio": d.get("mun", "São Paulo")}
    tr = d.get("tr") or [None, None, None]
    out["territorio_status"], out["territorio_precisao"], out["territorio_origem"] = tr
    for k, campo, faceta in FACETAS:
        out[campo] = [{"slug": facetas[faceta][x[0] // 8], "estado": ESTADOS[x[0] % 8], "origem": x[1], "outras": list(x[2:])} for x in (d.get("f") or {}).get(k, [])]
    out["acessibilidade"] = {"cadeira_de_rodas": d.get("acc")}
    out["ambiente"] = d.get("amb", {})
    out["preco"] = d.get("preco")
    out["cardapios"] = [{"url": u, "plataforma": pl, "estado": e, "itens": n} for u, pl, e, n in d.get("card", [])]
    out["redes_sociais"] = [{"rede": r, "url": u, "estado": e} for r, u, e in d.get("redes", [])]
    cf = d.get("cf")
    if cf:
        partes = {k: v for k, v in zip(ORDEM_PARTES, cf[2]) if v is not None}
        out["confianca"] = explicar_confianca({"score": cf[0], "faixa": FAIXAS[cf[1]], "partes": partes, "fam": cf[3], "alertas": cf[4], "completude": cf[5],
                                               "publicavel": bool(cf[6]), "score_revisor": None})
    else:
        out["confianca"] = explicar_confianca(None)
    fonte, obtido, nao, desat, aprox, conf = d.get("pv") or [None, None, [], 0, 0, {}]
    base = {"fonte": fonte, "rotulo": FONTE_ROTULO.get(fonte, fonte), "estado": "desatualizado" if desat else ESTADO_DA_FONTE.get(fonte, "observado"), "obtido_em": obtido}
    pv = {}
    for k in CAMPOS_PV:
        if k in nao:
            pv[k] = {"estado": "nao_informado"}
        elif k in conf:
            pv[k] = {**base, "estado": "em_conflito", "valores": [{"valor": a, "fonte": b, "estado": c} for a, b, c in conf[k]]}
        elif k == "coordenadas" and aprox:
            pv[k] = {**base, "estado": "inferido", "nota": "centro do CEP (IBGE CNEFE), não o ponto exato"}
        else:
            pv[k] = dict(base)
    out["proveniencia"] = pv
    if d.get("foto"):
        a, lic, autor, cred, est, fonte_f = d["foto"]
        out["foto_info"] = {"arquivo": a, "licenca": lic, "autor": autor, "credito": cred, "estado": est, "fonte": fonte_f}
    return out
