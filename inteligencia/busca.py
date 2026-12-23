"""Busca por intenção (pt-BR), sem serviço externo.

"restaurantes coreanos", "lugares que servem ramen", "bares com música ao vivo na zona oeste", "cafeteria diferente perto de mim",
"cardapio vegetariano", "lugares interessantes na zona norte", "ramem" (erro de digitação) ...

1. `interpretar` separa a frase em facetas (tipo, culinária, prato, experiência, zona, distrito, bairro declarado, intenções) usando o
   vocabulário compartilhado; o que sobra vira texto livre (nome/endereço), com tolerância a erro de digitação.
2. `buscar` filtra e ordena os documentos e diz POR QUE cada resultado apareceu. Prato pedido e só culinária relacionada encontrada
   aparece por último e marcado "não confirmado que sirva".
A mesma lógica roda no app (frontend/v2/turiz_v2.js); os testes conferem as duas."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .vocab import Vocabulario, distancia, norm, tolerancia

PESO = {"nome_frase": 60, "nome_todas": 40, "nome_token": 10, "nome_fuzzy": 6,
        "prato": {"confirmado": 44, "verificado": 42, "observado": 40, "declarado": 34, "inferido": 28, "desatualizado": 20},
        "prato_relacionado": 8,
        "culinaria": {"confirmado": 32, "verificado": 31, "observado": 30, "declarado": 25, "inferido": 18, "desatualizado": 12},
        "experiencia": {"confirmado": 27, "verificado": 26, "observado": 25, "declarado": 20, "inferido": 14, "desatualizado": 8},
        "tipo": 10, "tipo_inferido": 6, "foto": 4}
# tipos que no cadastro são só "restaurante": vêm do nome, da atividade declarada ou do prato
TIPO_PRATO = {"pizzaria": "pizza", "hamburgueria": "hamburguer", "sorveteria": "sorvete", "cafeteria": "cafe", "doceria": "doces"}
RAIO_PERTO_KM = 3.0
EXPERIENCIAS_SUAVES = {"diferente"}                     # só reordenam ("cafeterias diferentes"), não excluem
EXP_PELA_CULINARIA = {"vegetariano": "vegetariana", "vegano": "vegetariana"}


@dataclass
class Consulta:
    texto: str
    frase: str = ""
    tipos: list = field(default_factory=list)
    culinarias: list = field(default_factory=list)
    pratos: list = field(default_factory=list)
    experiencias: list = field(default_factory=list)
    zonas: list = field(default_factory=list)
    distritos: list = field(default_factory=list)
    bairros: list = field(default_factory=list)
    intencoes: list = field(default_factory=list)
    livres: list = field(default_factory=list)
    correcoes: list = field(default_factory=list)

    def vazia(self) -> bool:
        return not any((self.tipos, self.culinarias, self.pratos, self.experiencias, self.zonas, self.distritos, self.bairros, self.intencoes, self.livres))

    def resumo(self, v: Vocabulario) -> list[str]:
        out = []
        for faceta, nome in (("tipos", "tipo"), ("culinarias", "culinária"), ("pratos", "prato"), ("experiencias", "experiência"),
                             ("zonas", "região"), ("distritos", "distrito")):
            for s in getattr(self, faceta):
                out.append(f"{nome}: {v.rotulo(faceta, s)}")
        out += [f"bairro: {b}" for b in self.bairros]
        out += [f"intenção: {i.replace('_', ' ')}" for i in self.intencoes]
        if self.livres:
            out.append("nome/endereço: " + " ".join(self.livres))
        return out


def documento(p: dict, v: Vocabulario, zonas_por_distrito: dict) -> dict:
    """Perfil -> documento enxuto para busca (o mesmo formato que o app monta a partir das colunas exportadas)."""
    nome = norm(p.get("nome"))
    tipos = {e["slug"]: e["estado"] for e in p.get("tipos", [])} or {p.get("tipo") or "restaurante": "observado"}
    dist = (p.get("territorio") or {}).get("distrito")
    return {"id": p["id"], "nome": nome, "tokens": nome.split(), "end": norm(p.get("endereco")), "bairro": norm(p.get("bairro_declarado")),
            "tipos": tipos, "esp": {e["slug"]: e["estado"] for e in p.get("especialidades", [])},
            "pratos": {e["slug"]: e["estado"] for e in p.get("pratos", [])}, "exp": {e["slug"]: e["estado"] for e in p.get("experiencias", [])},
            "distrito": str(dist) if dist else None, "zona": zonas_por_distrito.get(str(dist)) if dist else None,
            "lat": p.get("lat"), "lon": p.get("lon"), "foto": bool(p.get("foto")), "rede": bool(p.get("rede")),
            "conf": (p.get("confianca") or {}).get("score") or 0, "horario": p.get("horario") or "", "inicio": p.get("inicio_atividade") or "",
            "riqueza": len(p.get("especialidades", [])) + len(p.get("pratos", [])) + 2 * len(p.get("experiencias", [])) + (3 if p.get("foto") else 0)}


def interpretar(texto: str, v: Vocabulario, bairros_conhecidos: set | None = None) -> Consulta:
    c = Consulta(texto=texto, frase=norm(texto))
    achados, sobras, correcoes = v.casar(texto)
    c.correcoes = correcoes
    for a in achados:
        lista = getattr(c, a["faceta"])
        if a["slug"] not in lista:
            lista.append(a["slug"])
    # "pizzaria" = tipo + prato (o cadastro chama tudo de restaurante)
    for t in c.tipos:
        if t in TIPO_PRATO and TIPO_PRATO[t] not in c.pratos:
            c.pratos.append(TIPO_PRATO[t])
    # prato que é também nome de experiência (ex.: "vegetariano") já veio como experiência; culinária "vegetariana" duplicada: fica a experiência
    if "vegetariano" in c.experiencias and "vegetariana" in c.culinarias:
        c.culinarias.remove("vegetariana")
    if "vegano" in c.experiencias and "vegetariana" in c.culinarias:
        c.culinarias.remove("vegetariana")
    # sobras que formam um bairro declarado conhecido viram filtro de bairro
    if bairros_conhecidos and sobras:
        i = 0
        resto = []
        while i < len(sobras):
            for n in range(min(4, len(sobras) - i), 0, -1):
                frase = " ".join(sobras[i:i + n])
                if frase in bairros_conhecidos and (n > 1 or len(frase) >= 5):
                    c.bairros.append(frase)
                    i += n
                    break
            else:
                resto.append(sobras[i])
                i += 1
        sobras = resto
    c.livres = sobras
    return c


def _contem_palavras(nome: str, frase: str) -> bool:
    """frase aparece no nome começando numa palavra (e, se for curta, como palavra inteira)."""
    if not frase:
        return False
    alvo = f" {nome} "
    # prefixo só vale se a última palavra digitada tiver 3+ letras ("bar do ze" não casa com "bar do zero")
    return f" {frase} " in alvo or (len(frase.split()[-1]) >= 3 and f" {frase}" in alvo)


def _nome_pontos(doc, livres, frase_toda="") -> tuple[int, str | None]:
    if frase_toda and len(frase_toda) >= 4 and _contem_palavras(doc["nome"], frase_toda):
        return PESO["nome_frase"] + 30 + (10 if doc["nome"].startswith(frase_toda) else 0), "nome"
    if not livres:
        return 0, None
    frase = " ".join(livres)
    if _contem_palavras(doc["nome"], frase):
        return PESO["nome_frase"] + (10 if doc["nome"].startswith(frase) else 0), "nome"
    pts, achou, fuzzy = 0, 0, 0
    for t in livres:
        if any(tok == t or (len(t) >= 3 and tok.startswith(t)) for tok in doc["tokens"]):
            achou += 1
        elif tolerancia(t) and any(distancia(t, tok, tolerancia(t)) <= tolerancia(t) for tok in doc["tokens"]):
            fuzzy += 1
    if achou == len(livres):
        return PESO["nome_todas"], "nome"
    if achou + fuzzy == len(livres):
        return PESO["nome_token"] * achou + PESO["nome_fuzzy"] * fuzzy + 10, "nome (aproximado)"
    if achou or fuzzy:
        return PESO["nome_token"] * achou + PESO["nome_fuzzy"] * fuzzy, None
    return 0, None


def _texto_livre_no_endereco(doc, livres) -> bool:
    frase = " ".join(livres)
    return bool(frase) and (frase in doc["end"] or frase in doc["bairro"])


def km(a_lat, a_lon, b_lat, b_lon) -> float:
    r = math.pi / 180
    h = math.sin((b_lat - a_lat) * r / 2) ** 2 + math.cos(a_lat * r) * math.cos(b_lat * r) * math.sin((b_lon - a_lon) * r / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def avaliar(doc: dict, c: Consulta, v: Vocabulario, perto=None, agora=None):
    """-> (pontos, motivos) ou None se o documento não atende à consulta."""
    motivos, pts = [], 0
    # ---- filtros de região (OU entre zona, distrito e bairro declarado)
    if c.zonas or c.distritos or c.bairros:
        if not ((doc["zona"] and doc["zona"] in c.zonas) or (doc["distrito"] and doc["distrito"] in c.distritos)
                or (doc["bairro"] and any(b == doc["bairro"] or b in doc["bairro"] for b in c.bairros))):
            return None
        if doc["distrito"] and doc["distrito"] in c.distritos:
            motivos.append(f"no distrito {v.rotulo('distritos', doc['distrito'])}")
        elif doc["zona"] in c.zonas:
            motivos.append(f"na {v.rotulo('zonas', doc['zona'])}")
        else:
            motivos.append("no bairro informado no cadastro")
    # ---- tipo
    if c.tipos:
        hit = [t for t in c.tipos if t in doc["tipos"] or (t in TIPO_PRATO and TIPO_PRATO[t] in doc["pratos"])]
        if not hit:
            return None
        t = hit[0]
        estado = doc["tipos"].get(t, "observado")
        pts += PESO["tipo"] if estado != "inferido" else PESO["tipo_inferido"]
        sing = v.d["tipos"].get(t, {}).get("singular", t)
        motivos.append(sing if estado != "inferido" else f"{sing} (pelo nome)")
    # ---- culinária e prato: basta um deles atender
    pedido_gastro = c.culinarias or [p for p in c.pratos if not any(TIPO_PRATO.get(t) == p for t in c.tipos)]
    if pedido_gastro:
        melhor, motivo = 0, None
        for s in c.culinarias:
            if s in doc["esp"]:
                e = doc["esp"][s]
                if PESO["culinaria"].get(e, 10) > melhor:
                    melhor, motivo = PESO["culinaria"].get(e, 10), f"culinária {v.rotulo('culinarias', s).lower()} ({e})"
        for s in c.pratos:
            if s in doc["pratos"]:
                e = doc["pratos"][s]
                if PESO["prato"].get(e, 10) > melhor:
                    melhor, motivo = PESO["prato"].get(e, 10), f"{v.rotulo('pratos', s).lower()} ({e})"
            else:
                for cul in v.d["pratos"].get(s, {}).get("culinarias", []):
                    if cul in doc["esp"] and PESO["prato_relacionado"] > melhor:
                        melhor, motivo = PESO["prato_relacionado"], f"culinária {v.rotulo('culinarias', cul).lower()} — não confirmado que sirva {v.rotulo('pratos', s).lower()}"
        if not melhor:
            return None
        pts += melhor
        motivos.append(motivo)
    # ---- experiências (todas as pedidas)
    for s in c.experiencias:
        if s in EXPERIENCIAS_SUAVES:
            if s in doc["exp"]:
                pts += PESO["experiencia"].get(doc["exp"][s], 8)
                motivos.append(f"{v.rotulo('experiencias', s).lower()} ({doc['exp'][s]})")
            continue
        if s not in doc["exp"] and EXP_PELA_CULINARIA.get(s) in doc["esp"]:
            e = doc["esp"][EXP_PELA_CULINARIA[s]]
            pts += PESO["experiencia"].get(e, 8)
            motivos.append(f"culinária vegetariana ({e})")
            continue
        if s not in doc["exp"]:
            return None
        e = doc["exp"][s]
        pts += PESO["experiencia"].get(e, 8)
        motivos.append(f"{v.rotulo('experiencias', s).lower()} ({e})")
    # ---- intenções
    if "com_foto" in c.intencoes:
        if not doc["foto"]:
            return None
    if "novidade" in c.intencoes:
        ano = (agora.year if agora else 2026)
        if not (doc["inicio"].isdigit() and int(doc["inicio"]) >= ano - 1):
            return None
        motivos.append(f"empresa registrada em {doc['inicio']} (Receita)")
    if "pouco_conhecido" in c.intencoes:
        if doc["rede"]:
            return None
        pts += 4
        motivos.append("fora das grandes redes")
    if "aberto_agora" in c.intencoes:
        from app.sources.horarios import aberto_agora, parse
        h = parse(doc["horario"]) if doc["horario"] else None
        estado = aberto_agora(h, agora) if h else None
        if estado is not True:
            return None
        motivos.append("aberto agora (pelo horário publicado)")
    if "interessante" in c.intencoes or "diferente" in c.experiencias or "pouco_conhecido" in c.intencoes:
        pts += min(doc["riqueza"], 12) * 2 - (15 if doc["rede"] else 0)
    # ---- texto livre (nome/endereço)
    np_, onde = _nome_pontos(doc, c.livres, c.frase if c.livres else "")
    if c.livres:
        tem_faceta = any((c.tipos, c.culinarias, c.pratos, c.experiencias, c.zonas, c.distritos, c.bairros))
        if np_ == 0 and not _texto_livre_no_endereco(doc, c.livres) and not tem_faceta:
            return None
        if onde:
            motivos.insert(0, "nome parecido" if "aproximado" in onde else "nome")
        elif _texto_livre_no_endereco(doc, c.livres):
            pts += 12
            motivos.append("endereço")
        pts += np_
    # ---- proximidade
    if perto and doc["lat"] is not None:
        d = km(perto[0], perto[1], doc["lat"], doc["lon"])
        if "perto" in c.intencoes and d > RAIO_PERTO_KM:
            return None
        pts -= min(d, 15) * (4 if "perto" in c.intencoes else 1)
        if "perto" in c.intencoes:
            motivos.append(f"a {d:.1f} km".replace(".", ","))
    elif "perto" in c.intencoes:
        motivos.append("sem sua localização: ordem por relevância")
    pts += doc["conf"] / 20 + (PESO["foto"] if doc["foto"] else 0)
    return pts, motivos


def buscar(texto: str, docs: list[dict], v: Vocabulario, perto=None, limite: int = 50, agora=None, bairros: set | None = None) -> dict:
    c = interpretar(texto, v, bairros)
    if c.vazia():
        return {"consulta": c.resumo(v), "correcoes": c.correcoes, "total": 0, "itens": []}
    res = []
    for d in docs:
        r = avaliar(d, c, v, perto, agora)
        if r:
            res.append((r[0], d["conf"], d["id"], r[1]))
    res.sort(key=lambda x: (-x[0], -x[1], x[2]))
    return {"consulta": c.resumo(v), "correcoes": c.correcoes, "total": len(res),
            "itens": [{"id": i, "pontos": round(p, 1), "motivos": m} for p, _, i, m in res[:limite]]}
