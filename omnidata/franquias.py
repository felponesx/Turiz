"""Franquias e redes: agrupa os lugares que repetem a mesma marca (McDonald's, Burger King, Subway, Habib's...) para o app listar
"franquias perto de você". Só usa o que já está na base (nome, marca do OpenStreetMap, coordenada, rua); nada é inventado.

Honestidade: a base não diz se a unidade é franquia ou loja própria da rede. A categoria é "Franquias e redes": marca com 4 ou mais
unidades na cidade. Nomes genéricos repetidos ("Bar do Zé", "Padaria") e razão social (Ltda, S.A.) não contam como rede."""
import base64
import json
import os
import re
import unicodedata
from collections import Counter, defaultdict

MIN_UNIDADES = 4
GENERICOS = {"bar", "restaurante", "lanchonete", "padaria", "pizzaria", "sorveteria", "doceria", "pastelaria", "hamburgueria", "boteco",
             "cafeteria", "cafe", "panificadora", "mercearia", "lanches", "churrascaria", "marmitaria", "adega", "empório", "emporio",
             "espetinho", "choperia", "cantina", "tapiocaria", "confeitaria", "casa", "comercio", "mercado", "quitanda", "salgados"}
LIGACAO = {"do", "da", "dos", "das", "de", "e", "a", "o", "no", "na"}
NAO_COMIDA = re.compile(r"estaciona|supermerc|mercantil|atacad|hortifruti|cinema|academia|perfumaria|shoes|suplemento|salao|fundos|garagem|studio|"
                        r"shopping|grupo|mercadinho|tok stok|soneda|nutrafit|loja|farmacia|drogaria|posto|banco|escola|igreja|hotel")
DISPLAY = {"mcdonalds": "McDonald's", "habibs": "Habib's", "bobs": "Bob's", "dominos": "Domino's", "frans cafe": "Fran's Café",
           "giraffas": "Giraffas", "kfc": "KFC", "burger king": "Burger King", "subway": "Subway", "starbucks": "Starbucks"}
RAZAO = re.compile(r"\b(ltda|eireli|s\s?/?\s?a|sociedade|epp|me|mei|cia|comercio de|sem nome|nome comercial|fechado|desativado)\b")


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower().replace("'", "")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def generico(chave: str) -> bool:
    ps = chave.split()
    if not ps or all(p in GENERICOS or p in LIGACAO for p in ps):
        return True
    # "Bar do Zé", "Restaurante Sabor": tipo de lugar + 1 palavra/artigo + nome comum: não identifica uma marca
    return ps[0] in GENERICOS and len(ps) <= 3


def gerar(lugares: list[dict]) -> list[dict]:
    """-> redes ordenadas por unidades: {n, k, t, tipo, u:[[lat,lon,rua], ...]}."""
    grupos = defaultdict(list)
    for l in lugares:
        ex = l.get("extra") or {}
        if ex.get("ativo") is False or ex.get("sem_nome_comercial") or ex.get("nome_generico") or l.get("lat") is None:
            continue
        nome = (ex.get("brand") or l.get("nome") or "").strip()
        k = norm(nome)
        if not k or RAZAO.search(k) or NAO_COMIDA.search(k) or generico(k) or not any(len(p) >= 4 for p in k.split()):
            continue
        grupos[k].append((nome, l))
    saida = []
    for k, itens in grupos.items():
        pos = {(round(l["lat"], 4), round(l["lon"], 4)) for _, l in itens}
        if len(pos) < MIN_UNIDADES:
            continue
        nomes = Counter(n for n, _ in itens)
        tipos = Counter(l.get("tipo") or "restaurante" for _, l in itens)
        vistos, unidades = set(), []
        for _, l in itens:
            p = (round(l["lat"], 4), round(l["lon"], 4))
            if p not in vistos:
                vistos.add(p)
                unidades.append([p[0], p[1], (l.get("endereco") or "")[:60]])
        saida.append({"n": DISPLAY.get(k) or nomes.most_common(1)[0][0], "k": k, "t": len(unidades), "tipo": tipos.most_common(1)[0][0], "u": unidades})
    return sorted(saida, key=lambda r: (-r["t"], r["n"]))


def gravar_para_app(lugares: list[dict], saida: str, logos: dict | None = None, pasta_logos: str = "data/logos", maximo: int = 250) -> int:
    """Grava mais/franquias.json. `logos` = data/logos.json: junta a logo aprovada da marca (logos["marcas"][k], miniatura em pasta_logos)."""
    redes = gerar(lugares)[:maximo]
    marcas = (logos or {}).get("marcas") or {}
    for r in redes:
        m = marcas.get(r["k"])
        arq = os.path.join(pasta_logos, m.get("arquivo", "")) if m else ""
        if m and m.get("status") == "aprovada" and os.path.isfile(arq):
            with open(arq, "rb") as f:
                r["d"] = "data:image/webp;base64," + base64.b64encode(f.read()).decode()
    os.makedirs(os.path.dirname(saida) or ".", exist_ok=True)
    with open(saida, "w", encoding="utf-8") as f:
        json.dump({"total": len(redes), "redes": redes}, f, ensure_ascii=False, separators=(",", ":"))
    return len(redes)
