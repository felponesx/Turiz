"""Base própria consolidada: UM registro por estabelecimento (entidade), com o melhor valor de cada campo e de onde ele veio.

Tudo sai de coletas reais sem chave de API (cadastros abertos, OSM, sites oficiais verificados ou achados pela busca própria, Wikidata,
imprensa por RSS, vídeos publicados pelos próprios lugares/imprensa). Fontes com chave, quando configuradas, só complementam.
Nada é preenchido por estimativa: campo sem observação real fica de fora.

Formato compacto (data/omnidata/base.json.gz):
  {"campos": [...], "resumo": {...}, "entidades": {ref: {"nome": [valor, fonte, status, confiança], ..., "redes": [[rede, url, status, origem]],
   "wikidata": "Q..", "premios": [...], "videos": n, "mencoes": n, "qualidade": 0-100}}}"""
from collections import Counter

FONTES_COM_CHAVE = {"google", "google_places", "ticketmaster", "youtube_data", "instagram_graph"}


def montar(escolhidos: dict, social: dict, wikidata: dict, mencoes: list, qualidade: dict, fusoes: dict, iso: str) -> dict:
    ent: dict[str, dict] = {}
    for ref, campos in escolhidos.items():
        ent[ref] = {c: [v["valor"], v["fonte"], v["status"], v["confianca"]] for c, v in sorted(campos.items()) if v.get("valor") not in (None, "")}

    def alvo(ref):
        r = fusoes.get(ref, ref)
        return ent.get(r)

    for r in (social or {}).get("referencias") or []:
        e = alvo(r["ref"])
        if e is not None:
            e.setdefault("redes", []).append([r["rede"], r["url"], r.get("status", ""), r.get("origem", "")])
    for v in (social or {}).get("videos") or []:
        if v.get("situacao", "ok") != "ok":
            continue
        for x in v.get("lugares") or []:
            if x.get("status") == "exibido":            # só exibido no site, não é sobre o lugar
                continue
            e = alvo(x["ref"])
            if e is not None:
                e["videos"] = e.get("videos", 0) + 1
    itens = {i["qid"]: i for i in (wikidata or {}).get("itens") or []}
    for qid, ref in ((wikidata or {}).get("casados") or {}).items():
        e = alvo(ref)
        if e is not None:
            e["wikidata"] = qid
            if (itens.get(qid) or {}).get("premios"):
                e["premios"] = itens[qid]["premios"][:10]
    for m in mencoes or []:
        e = alvo(m.get("ref", ""))
        if e is not None:
            e["mencoes"] = e.get("mencoes", 0) + 1
    for ref, q in ((qualidade or {}).get("lugares") or {}).items():
        e = alvo(ref)
        if e is not None and isinstance(q, list) and q:
            e["qualidade"] = q[0]

    campos = ("nome", "endereco", "bairro", "cep", "telefone", "site", "horario", "tipo", "culinaria", "coordenada")
    cobertura = {c: sum(1 for e in ent.values() if c in e) for c in campos}
    por_fonte = {c: dict(Counter(e[c][1] for e in ent.values() if c in e).most_common()) for c in ("site", "telefone", "horario", "endereco")}
    sem_chave = {c: sum(1 for e in ent.values() if c in e and e[c][1] not in FONTES_COM_CHAVE) for c in ("site", "telefone", "horario")}
    resumo = {"entidades": len(ent), "cobertura": cobertura, "por_fonte": por_fonte, "sem_chave": sem_chave,
              "com_redes": sum(1 for e in ent.values() if e.get("redes")), "com_video": sum(1 for e in ent.values() if e.get("videos")),
              "no_wikidata": sum(1 for e in ent.values() if e.get("wikidata")), "com_mencao": sum(1 for e in ent.values() if e.get("mencoes"))}
    return {"gerado_em": iso, "formato": "campo: [valor, fonte, status, confiança]", "campos": list(campos), "resumo": resumo,
            "entidades": dict(sorted(ent.items()))}
