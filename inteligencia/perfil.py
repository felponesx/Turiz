"""Perfil de cada lugar: o que se sabe, de onde veio e com que grau de certeza.

Aqui rodam cinco bots do catálogo (bots/catalogo.yml), todos por regras e sem IA paga:
- Gastronomia (especialidades), Experiências, Ambiente/Acessibilidade, Pratos e Preços.
Cada achado carrega ESTADO + ORIGEM. Estados (do mais forte ao mais fraco):
  confirmado   decisão humana ou o próprio estabelecimento (painel do Empreendedor)
  verificado   conferido em fonte oficial do lugar (site oficial verificado)
  observado    publicado por uma fonte aberta (tag do OpenStreetMap, cardápio publicado)
  declarado    registro cadastral (Receita Federal: atividade econômica)
  inferido     deduzido por regra (palavra no nome); nunca é mostrado como fato
  desatualizado / em_conflito / aguardando_revisao
Nada aqui inventa nota, preço, horário ou popularidade."""
from __future__ import annotations

import re
import statistics
from datetime import datetime, timezone

from revisao.score import confiabilidade as _confiabilidade, FAIXA_ROTULO

from .vocab import Vocabulario, norm

ESTADOS = ("confirmado", "verificado", "observado", "declarado", "inferido", "desatualizado", "em_conflito", "aguardando_revisao")
FORCA = {e: i for i, e in enumerate(ESTADOS)}
FONTE_ROTULO = {"osm": "OpenStreetMap (© colaboradores, licença ODbL)", "receita": "Receita Federal (dados abertos)", "ibge": "IBGE — Censo 2022 (CNEFE)",
                "sites": "Site oficial do estabelecimento", "wikidata": "Wikidata", "commons": "Wikimedia Commons", "google": "Google Places"}
ESTADO_DA_FONTE = {"osm": "observado", "receita": "declarado", "ibge": "observado", "sites": "verificado", "wikidata": "observado", "google": "observado"}
TIPO_COD = {"restaurante": 0, "bar": 1, "padaria": 2, "doceria": 3, "cafeteria": 4}
DIAS_DESATUALIZADO = 365
PRECO_FAIXAS = ((35, 1), (70, 2), (140, 3))          # mediana do item principal (R$) -> $, $$, $$$; acima: $$$$
PARTES_ROTULO = {"fontes": "Fontes independentes", "nome": "Nome comercial", "geo": "Localização", "endereco": "Endereço", "visual": "Foto rastreável",
                 "atualidade": "Atualização", "duplicidade": "Possível duplicado"}
PARTES_MAX = {"fontes": 40, "nome": 10, "geo": 20, "endereco": 15, "visual": 10, "atualidade": 5}


def _dt(iso):
    try:
        t = datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _idade(iso, agora):
    t = _dt(iso)
    return None if t is None else (agora - t).days


def _add(lista: dict, slug: str, estado: str, origem: str):
    """Guarda a evidência mais forte por slug (as demais viram 'outras')."""
    atual = lista.get(slug)
    if atual is None or FORCA[estado] < FORCA[atual["estado"]]:
        lista[slug] = {"slug": slug, "estado": estado, "origem": origem, "outras": (atual["outras"] + [atual["origem"]]) if atual else []}
    elif origem not in atual["outras"] and origem != atual["origem"]:
        atual["outras"].append(origem)


ORDEM_PARTES = ("fontes", "nome", "geo", "endereco", "visual", "atualidade", "duplicidade")
ALERTAS_ENDERECO = ("endereco_incompleto", "sem_bairro", "sem_cep", "cep_invalido", "sem_numero")


def explicar_confianca(c: dict | None) -> dict:
    """Pontos por fator (revisao/score.py) -> fatores explicados. Mesma regra no app (JS) a partir do formato compacto."""
    if not c:
        return {"score": None, "faixa": "aguardando_revisao", "rotulo": "Ainda não revisado", "fatores": []}
    partes, fam, flags = c["partes"], c.get("fam") or [], c.get("alertas") or []
    explica = {
        "fontes": f"{len(fam)} família(s) de evidência independentes: {', '.join(fam) or 'nenhuma'}",
        "nome": "nome comercial distinto" if partes.get("nome", 0) >= 10 else "nome genérico ou curto",
        "geo": "coordenada aproximada (centro do CEP)" if "coordenada_aproximada" in flags else "coordenada precisa",
        "endereco": ", ".join(f.replace("_", " ") for f in flags if f in ALERTAS_ENDERECO) or "endereço completo",
        "visual": "foto aprovada com licença e crédito" if partes.get("visual", 0) >= 10 else "foto sem crédito rastreável" if partes.get("visual") else "sem foto aprovada",
        "atualidade": "atualizado nos últimos 90 dias" if partes.get("atualidade", 0) >= 5 else "atualização antiga ou desconhecida",
        "duplicidade": "pode ser o mesmo lugar de outro registro (aguarda revisão)",
    }
    fatores = [{"fator": k, "rotulo": PARTES_ROTULO[k], "pontos": partes[k], "maximo": PARTES_MAX.get(k, 0), "explicacao": explica[k]} for k in ORDEM_PARTES if k in partes]
    return {"score": c["score"], "faixa": c["faixa"], "rotulo": FAIXA_ROTULO.get(c["faixa"], c["faixa"]), "fatores": fatores, "partes": partes, "fam": fam,
            "score_revisor": c.get("score_revisor"), "completude": c.get("completude"), "alertas": flags, "publicavel": bool(c.get("publicavel"))}


def texto_origem(codigo: str, v: Vocabulario | None = None) -> str:
    """Código de origem -> frase para a pessoa (o app faz o mesmo em JS)."""
    tipo, _, arg = (codigo or "").partition(":")
    if tipo == "cad":
        return "tipo no cadastro da fonte"
    if tipo == "osm":
        return f"OpenStreetMap: {arg}"
    if tipo == "rf":
        return f"Receita Federal: atividade \"{arg}\""
    if tipo == "nome":
        return f"o nome contém \"{arg}\" (indício, não confirmado)"
    if tipo == "card":
        return f"cardápio publicado ({arg})"
    if tipo == "prato":
        return f"serve {(v.rotulo('pratos', arg) if v else arg).lower()} (indício)"
    if tipo == "cls":
        return "classificador de categorias (regras)"
    return codigo


def faixa_de_preco(itens: list[dict]):
    """Faixa só com preços publicados no cardápio. Sem preço: None (nunca estima)."""
    precos = [float(i["preco"]) for i in itens if isinstance(i.get("preco"), (int, float)) and 3 <= float(i["preco"]) <= 2000]
    if len(precos) < 3:
        return None
    med = statistics.median(precos)
    faixa = next((f for corte, f in PRECO_FAIXAS if med <= corte), 4)
    return {"faixa": faixa, "mediana": round(med, 2), "n_precos": len(precos)}


class Construtor:
    def __init__(self, vocab: Vocabulario, agora: datetime | None = None, categorias_defs: dict | None = None):
        self.v = vocab
        self.agora = agora or datetime.now(timezone.utc)
        self.osm_cul = {norm(k).replace(" ", "_"): v for k, v in vocab.osm_culinaria().items()}
        self.osm_exp = vocab.osm_experiencias()
        self.cat_defs = categorias_defs or {}

    # ---------------------------------------------------------------- bots de classificação
    def gastronomia_e_pratos(self, l: dict, cardapios: list[dict]):
        esp, pratos = {}, {}
        extra = l.get("extra") or {}
        if l.get("fonte") == "osm":
            for tag in re.split(r"[;,]", l.get("culinaria") or ""):
                tag = norm(tag).replace(" ", "_")
                for faceta, slug in self.osm_cul.get(tag, []):
                    alvo = esp if faceta == "culinarias" else pratos
                    _add(alvo, slug, "observado", f"osm:cuisine={tag}")
        elif l.get("culinaria"):
            achados, _, _ = self.v.casar(l["culinaria"], fuzzy=False)
            for a in achados:
                if a["faceta"] == "culinarias":
                    _add(esp, a["slug"], "declarado", f"rf:{l['culinaria']}")
        achados, _, _ = self.v.casar(l.get("nome", ""), fuzzy=False)
        for a in achados:
            if a["faceta"] == "culinarias":
                _add(esp, a["slug"], "inferido", f"nome:{a['termo']}")
            elif a["faceta"] == "pratos":
                _add(pratos, a["slug"], "inferido", f"nome:{a['termo']}")
        for c in cardapios:
            velho = (_idade(c.get("atualizado_em"), self.agora) or 0) > DIAS_DESATUALIZADO
            for item in c.get("itens") or []:
                texto = " ".join(str(item.get(k) or "") for k in ("nome", "descricao"))
                for a in self.v.casar(texto, fuzzy=False)[0]:
                    if a["faceta"] == "pratos":
                        _add(pratos, a["slug"], "desatualizado" if velho else "observado", f"card:{c.get('plataforma') or 'site'}")
        # prato encontrado puxa a culinária só como inferência
        for slug in list(pratos):
            for cul in self.v.d["pratos"].get(slug, {}).get("culinarias", []):
                if cul not in esp:
                    _add(esp, cul, "inferido", f"prato:{slug}")
        if extra.get("cnae") == "5611203" and not esp:
            pass                                             # lanchonete sem pista de culinária: fica sem especialidade (não inventa)
        return esp, pratos

    def experiencias_e_ambiente(self, l: dict):
        exp = {}
        extra = l.get("extra") or {}
        for k, val in extra.items():
            chave = f"{k}={str(val).strip().lower()}"
            if chave in self.osm_exp:
                _add(exp, self.osm_exp[chave], "observado", f"osm:{chave}")
        texto = " ".join([l.get("nome") or "", str(extra.get("description") or "")])
        for a in self.v.casar(texto, fuzzy=False)[0]:
            if a["faceta"] == "experiencias" and a["slug"] not in ("delivery", "para_levar", "wifi", "reserva", "acessivel"):
                _add(exp, a["slug"], "inferido", f"nome:{a['termo']}")
        if self.cat_defs:
            from cobertura.categorias import categorias_do_lugar
            for cat in categorias_do_lugar(l, self.cat_defs):
                if cat in ("tematico", "experiencia", "diferenciado"):
                    alvo = {"tematico": "tematico", "experiencia": "experiencia_gastronomica", "diferenciado": "diferente"}[cat]
                    _add(exp, alvo, "inferido", "cls")
        acess = str(extra.get("wheelchair") or "").lower() or None
        ambiente = {k: extra[k] for k in ("outdoor_seating", "smoking", "capacity", "internet_access", "reservation", "delivery", "takeaway") if extra.get(k)}
        return exp, {"cadeira_de_rodas": acess if acess in ("yes", "limited", "no") else None}, ambiente

    def tipos(self, l: dict, pratos: dict):
        """Tipo do cadastro (observado/declarado) + tipos que o nome, a atividade declarada ou o prato indicam."""
        base = l.get("tipo") or "restaurante"
        out = {base: {"slug": base, "estado": ESTADO_DA_FONTE.get(l.get("fonte"), "observado"), "origem": "cad", "outras": []}}
        if l.get("fonte") != "osm" and l.get("culinaria"):
            for a in self.v.casar(l["culinaria"], fuzzy=False)[0]:
                if a["faceta"] == "tipos":
                    _add(out, a["slug"], "declarado", f"rf:{l['culinaria']}")
        if l.get("fonte") == "osm":
            for tag in re.split(r"[;,]", l.get("culinaria") or ""):
                tag = norm(tag).replace(" ", "_")
                for slug, item in self.v.d["tipos"].items():
                    if tag and tag in item.get("osm", []):
                        _add(out, slug, "observado", f"osm:cuisine={tag}")
        for a in self.v.casar(l.get("nome") or "", fuzzy=False)[0]:
            if a["faceta"] == "tipos":
                _add(out, a["slug"], "inferido", f"nome:{a['termo']}")
        from .busca import TIPO_PRATO
        for t, prato in TIPO_PRATO.items():
            if prato in pratos and t not in out:
                _add(out, t, pratos[prato]["estado"] if pratos[prato]["estado"] != "declarado" else "declarado", f"prato:{prato}")
        return out

    # ---------------------------------------------------------------- confiabilidade explicada
    def confianca(self, l: dict, rev: dict | None, imagens: list[dict]):
        if not rev:
            return explicar_confianca(None)
        flags, fam = rev.get("f") or [], sorted(set(rev.get("fam") or []))
        c = _confiabilidade(l, set(fam), flags, imagens, possivel_duplicado=bool(rev.get("pd")))
        return explicar_confianca({"score": c["score"], "faixa": c["faixa"], "partes": c["partes"], "fam": fam, "alertas": flags,
                                   "score_revisor": rev.get("s"), "completude": rev.get("c"), "publicavel": bool(rev.get("p"))})

    # ---------------------------------------------------------------- proveniência por campo
    def proveniencia(self, l: dict, conflitos: list[dict]):
        fonte = l.get("fonte") or ""
        base = {"fonte": fonte, "rotulo": FONTE_ROTULO.get(fonte, fonte), "estado": ESTADO_DA_FONTE.get(fonte, "observado"),
                "obtido_em": (l.get("atualizado_em") or "")[:10], "metodo": "dados abertos" if fonte in ("receita", "ibge") else "consulta pública (Overpass)" if fonte == "osm" else "coleta"}
        idade = _idade(l.get("atualizado_em"), self.agora)
        out = {}
        for campo in ("nome", "endereco", "bairro", "cep", "telefone", "site", "horario", "culinaria"):
            if not str(l.get(campo) or "").strip():
                out[campo] = {"estado": "nao_informado"}
                continue
            p = dict(base)
            if idade is not None and idade > DIAS_DESATUALIZADO:
                p["estado"] = "desatualizado"
            out[campo] = p
        if (l.get("extra") or {}).get("coordenada_aproximada"):
            out["coordenadas"] = {**base, "estado": "inferido", "nota": "centro do CEP (IBGE CNEFE), não o ponto exato"}
        else:
            out["coordenadas"] = dict(base)
        for cf in conflitos:
            campo = cf.get("campo")
            if campo in out and out[campo]["estado"] != "nao_informado":
                out[campo] = {**out[campo], "estado": "em_conflito",
                              "valores": [{"valor": v.get("valor"), "fonte": v.get("fonte"), "estado": v.get("status")} for v in (cf.get("valores") or [])[:4]]}
        return out

    # ---------------------------------------------------------------- perfil completo
    def perfil(self, l: dict, ctx: dict) -> dict:
        key = f"{l.get('fonte')}:{l.get('fonte_id')}"
        cards = ctx.get("cardapios", {}).get(key, [])
        imgs = ctx.get("imagens", {}).get(key, [])
        esp, pratos = self.gastronomia_e_pratos(l, cards)
        tipos = self.tipos(l, pratos)
        exp, acess, ambiente = self.experiencias_e_ambiente(l)
        itens = [i for c in cards for i in (c.get("itens") or [])]
        preco = faixa_de_preco(itens)
        if preco:
            velho = all((_idade(c.get("atualizado_em"), self.agora) or 0) > DIAS_DESATUALIZADO for c in cards)
            preco.update({"estado": "desatualizado" if velho else "observado", "origem": "preços publicados no cardápio"})
        terr = ctx.get("territorio", {}).get(l.get("id")) or {}
        extra = l.get("extra") or {}
        return {
            "id": l.get("id"), "chave": key, "nome": l.get("nome"), "tipo": l.get("tipo"), "lat": l.get("lat"), "lon": l.get("lon"),
            "endereco": l.get("endereco") or "", "bairro_declarado": l.get("bairro") or "", "cep": l.get("cep") or "",
            "telefone": l.get("telefone") or "", "site": l.get("site") or "", "horario": l.get("horario") or "", "culinaria": l.get("culinaria") or "",
            "municipio": extra.get("municipio") or "São Paulo",
            "territorio": {"distrito": terr.get("d"), "status": terr.get("s"), "precisao": terr.get("p"), "origem": terr.get("o")},
            "tipos": sorted(tipos.values(), key=lambda x: FORCA[x["estado"]]),
            "especialidades": sorted(esp.values(), key=lambda x: FORCA[x["estado"]]),
            "pratos": sorted(pratos.values(), key=lambda x: FORCA[x["estado"]]),
            "experiencias": sorted(exp.values(), key=lambda x: FORCA[x["estado"]]),
            "acessibilidade": acess, "ambiente": ambiente,
            "preco": preco,
            "inicio_atividade": str(extra.get("inicio_atividade") or "") if l.get("fonte") == "receita" else "",
            "rede": bool(extra.get("brand")) or key in ctx.get("redes_de_franquia", set()),
            "foto": key in ctx.get("fotos", {}),
            "cardapios": [{"url": c.get("url"), "plataforma": c.get("plataforma"), "estado": "verificado" if c.get("status") == "confirmado" else "observado",
                           "itens": len(c.get("itens") or [])} for c in cards],
            "redes_sociais": [{"rede": r.get("rede"), "url": r.get("url"), "estado": "verificado" if r.get("status") == "confirmado" else "observado"}
                              for r in ctx.get("redes", {}).get(key, [])],
            "confianca": self.confianca(l, ctx.get("revisao", {}).get(l.get("id")), imgs),
            "proveniencia": self.proveniencia(l, ctx.get("conflitos", {}).get(key, [])),
            "atualizado_em": (l.get("atualizado_em") or "")[:10],
        }


def redes_de_franquia(lugares: list[dict], minimo: int = 6) -> set:
    """Chaves de lugares cujo nome (sem palavras genéricas) aparece em ≥ `minimo` endereços: provável rede (não é 'descoberta')."""
    from revisao.texto import nome_chave
    cont: dict[str, list[str]] = {}
    for l in lugares:
        cont.setdefault(nome_chave(l.get("nome") or ""), []).append(f"{l.get('fonte')}:{l.get('fonte_id')}")
    return {k for nome, ks in cont.items() if nome and len(ks) >= minimo for k in ks}


def normaliza_tipo(tipo: str) -> int:
    return TIPO_COD.get((tipo or "").lower(), 0)


__all__ = ["Construtor", "ESTADOS", "faixa_de_preco", "redes_de_franquia", "norm"]
