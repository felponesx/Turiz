"""Camada territorial do catálogo: Recomendação, Roteiros e Ranking (de conhecimento).

Regras do projeto respeitadas aqui:
- Recomendação explica o motivo de cada item e mistura culinárias e distritos (não repete os mesmos lugares populares).
  Não existe "popularidade" no TURIZ: o que sobe um lugar é afinidade com o que a pessoa salvou/escolheu, proximidade (se ela deixou),
  a qualidade do REGISTRO (confiabilidade) e ser uma descoberta (fora de grandes redes, com algo que o distingue).
- Roteiros juntam lugares próximos (a pé, distância em linha reta) com propostas diferentes.
- Ranking NÃO é de qualidade gastronômica: é "os lugares que o TURIZ conhece melhor" em cada distrito (registro mais completo e confiável)."""
from __future__ import annotations

from .busca import km

CONF_MIN = 50


def _cat(doc) -> str:
    if doc["pratos"]:
        return "p:" + sorted(doc["pratos"])[0]
    if doc["esp"]:
        return "c:" + sorted(doc["esp"])[0]
    return "t:" + sorted(doc["tipos"])[0]


def descoberta(doc) -> bool:
    """Fora de rede e com algum traço próprio (especialidade, prato, experiência ou foto) e registro minimamente confiável."""
    return not doc["rede"] and doc["conf"] >= CONF_MIN and (bool(doc["esp"]) or bool(doc["pratos"]) or bool(doc["exp"]) or doc["foto"])


def recomendar(docs: list[dict], sinais: dict, limite: int = 20, perto=None) -> list[dict]:
    """sinais: {culinarias:[], pratos:[], experiencias:[], tipos:[], distritos:[], vistos:[ids], salvos:[ids]}.
    Pontuação aditiva e explicada + diversidade (no máximo 2 por categoria principal e 3 por distrito na primeira página)."""
    cul, pra, exp = set(sinais.get("culinarias", [])), set(sinais.get("pratos", [])), set(sinais.get("experiencias", []))
    tip, dis = set(sinais.get("tipos", [])), set(map(str, sinais.get("distritos", [])))
    vistos, salvos = set(sinais.get("vistos", [])), set(sinais.get("salvos", []))
    cand = []
    for d in docs:
        if d["id"] in vistos or d["id"] in salvos or d["conf"] < CONF_MIN:
            continue
        pts, mot = 0.0, []
        a = cul & set(d["esp"])
        if a:
            pts += 20
            mot.append("culinária que você escolheu")
        b = pra & set(d["pratos"])
        if b:
            pts += 24
            mot.append("prato que você procura")
        c = exp & set(d["exp"])
        if c:
            pts += 16
            mot.append("experiência que você marcou")
        if tip & set(d["tipos"]):
            pts += 6
        if d["distrito"] in dis:
            pts += 8
            mot.append("na região que você frequenta")
        if perto and d["lat"] is not None:
            dist = km(perto[0], perto[1], d["lat"], d["lon"])
            pts += max(0, 10 - dist * 2)
            if dist <= 2:
                mot.append(f"a {dist:.1f} km".replace(".", ","))
        if descoberta(d):
            pts += 7
            mot.append("descoberta fora das grandes redes")
        pts += d["conf"] / 10 + (4 if d["foto"] else 0) + min(d["riqueza"], 8) / 2
        if not mot:
            mot.append("registro completo e confiável")
        cand.append((pts, d, mot))
    cand.sort(key=lambda x: (-x[0], x[1]["id"]))
    por_cat, por_dis, out, resto = {}, {}, [], []
    for pts, d, mot in cand:
        k, z = _cat(d), d["distrito"] or "?"
        if por_cat.get(k, 0) >= 2 or por_dis.get(z, 0) >= 3:
            resto.append((pts, d, mot))
            continue
        por_cat[k] = por_cat.get(k, 0) + 1
        por_dis[z] = por_dis.get(z, 0) + 1
        out.append({"id": d["id"], "pontos": round(pts, 1), "motivos": mot})
        if len(out) >= limite:
            return out
    for pts, d, mot in resto[: limite - len(out)]:
        out.append({"id": d["id"], "pontos": round(pts, 1), "motivos": mot})
    return out


def roteiros(docs: list[dict], max_passo_m: float = 700, paradas: int = 4, por_distrito: int = 2) -> list[dict]:
    """Roteiros a pé: parte do lugar mais bem documentado e segue para o vizinho mais próximo com outra proposta."""
    cand = [d for d in docs if d["distrito"] and descoberta(d) and d["lat"] is not None]
    por_dist: dict[str, list] = {}
    for d in cand:
        por_dist.setdefault(d["distrito"], []).append(d)
    out = []
    for dist, lista in sorted(por_dist.items()):
        lista.sort(key=lambda d: (-(d["riqueza"] * 2 + d["conf"] / 10 + (5 if d["foto"] else 0)), d["id"]))
        usados = set()
        feitos = 0
        for inicio in lista:
            if feitos >= por_distrito:
                break
            if inicio["id"] in usados:
                continue
            rota, cats, total = [inicio], {_cat(inicio)}, 0.0
            while len(rota) < paradas:
                atual = rota[-1]
                prox = None
                for d in lista:
                    if d["id"] in usados or d in rota or _cat(d) in cats:
                        continue
                    m = km(atual["lat"], atual["lon"], d["lat"], d["lon"]) * 1000
                    if m <= max_passo_m and (prox is None or m < prox[0]):
                        prox = (m, d)
                if not prox:
                    break
                total += prox[0]
                rota.append(prox[1])
                cats.add(_cat(prox[1]))
            if len(rota) >= 3:
                usados.update(d["id"] for d in rota)
                feitos += 1
                out.append({"distrito": dist, "zona": inicio["zona"], "paradas": [d["id"] for d in rota], "metros_em_linha_reta": round(total),
                            "categorias": [_cat(d) for d in rota]})
    return out


def ranking_conhecimento(docs: list[dict], perfis_por_id: dict, por_distrito: int = 10) -> dict:
    """Por distrito: os registros mais completos e confiáveis. Rótulo obrigatório no app: 'mais bem documentados', não 'melhores'."""
    out: dict[str, list] = {}
    for d in docs:
        if not d["distrito"] or d["conf"] < CONF_MIN:
            continue
        p = perfis_por_id.get(d["id"]) or {}
        comp = (p.get("confianca") or {}).get("completude") or 0
        out.setdefault(d["distrito"], []).append((d["conf"] + comp / 2 + d["riqueza"], d["id"]))
    return {k: [i for _, i in sorted(v, key=lambda x: (-x[0], x[1]))[:por_distrito]] for k, v in out.items()}
