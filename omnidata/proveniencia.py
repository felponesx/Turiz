"""Proveniência por campo: para cada valor, de onde veio, quando, por qual método, com qual confiança e status.

Status (do mais forte ao mais fraco): confirmado (revisor), verificado (bate com a página oficial), observado (uma fonte disse).
Regra de conflito: um valor CONFIRMADO nunca é trocado por outro de menor nível; o desacordo vira "conflito" para revisão."""
import re
from collections import Counter, defaultdict

from revisao.texto import dominio, nome_chave, normalizar_nome, so_digitos

CAMPOS = ("nome", "endereco", "bairro", "cep", "telefone", "site", "horario", "tipo", "culinaria")
RANK = {"confirmado": 3, "verificado": 2, "observado": 1}
METODO = {"osm": "api_overpass", "receita": "dados_abertos_cnpj_cnefe", "ibge": "censo_2022_cnefe", "sites": "jsonld_site_oficial", "google": "api_google_places"}
FONTE_REGISTRO = {"osm": "osm_overpass", "receita": "receita_cnpj", "ibge": "ibge_censo_estabelecimentos", "sites": "sites_oficiais", "google": "google_places"}
URL_CNEFE = "https://www.ibge.gov.br/estatisticas/sociais/populacao/38734-cadastro-nacional-de-enderecos-para-fins-estatisticos.html"


def normalizar(campo, v) -> str:
    if v is None:
        return ""
    if campo == "telefone":
        d = so_digitos(v)
        return d[-10:] if len(d) >= 10 else d
    if campo == "cep":
        return so_digitos(v)[:8]
    if campo == "site":
        u = str(v).lower().strip()
        return (dominio(u) + re.sub(r"^https?://[^/]+", "", u).rstrip("/")) if dominio(u) else u
    if campo == "nome":
        return nome_chave(str(v))      # "Cineasta" e "Cineasta Bar" não são conflito
    return normalizar_nome(str(v))


def url_fonte(l: dict) -> str:
    """Link público para o registro de origem. Receita: só a página do conjunto de dados (o CNPJ não é guardado)."""
    if l["fonte"] == "osm":
        return f"https://www.openstreetmap.org/{l['fonte_id']}"
    if l["fonte"] == "receita":
        return "https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj"
    if l["fonte"] == "ibge":
        return URL_CNEFE
    return l.get("site") or ""


def observacoes_de_lugar(l: dict, conf_fontes: dict) -> list[dict]:
    ref = f"{l['fonte']}:{l['fonte_id']}"
    base = conf_fontes.get(FONTE_REGISTRO.get(l["fonte"], ""), 0.5)
    aprox = bool((l.get("extra") or {}).get("coordenada_aproximada"))
    out = []
    for c in CAMPOS:
        v = l.get(c)
        if v in (None, ""):
            continue
        conf = base
        if c in ("endereco", "bairro") and (l.get("extra") or {}).get("endereco_aproximado"):
            conf = round(base * 0.7, 2)
        out.append({"ref": ref, "campo": c, "valor_original": v, "valor_normalizado": normalizar(c, v), "fonte": l["fonte"], "url_fonte": url_fonte(l),
                    "coletado_em": l.get("atualizado_em"), "metodo": METODO.get(l["fonte"], l["fonte"]), "confianca": conf, "status": "observado"})
    if l.get("lat") is not None:
        out.append({"ref": ref, "campo": "coordenada", "valor_original": [l["lat"], l["lon"]], "valor_normalizado": f"{l['lat']:.4f},{l['lon']:.4f}", "fonte": l["fonte"],
                    "url_fonte": url_fonte(l), "coletado_em": l.get("atualizado_em"), "metodo": "centro_do_cep_ibge" if aprox else METODO.get(l["fonte"], l["fonte"]),
                    "confianca": round(base * (0.6 if aprox else 1), 2), "status": "observado"})
    return out


def compativeis(valores: set[str]) -> str | None:
    """Se todos os valores cabem no mais completo (as mesmas palavras, só faltando partes, como "Rua X" e "Rua X 178"),
    não há conflito: devolve o mais completo. Senão, None."""
    maior = max(valores, key=lambda v: (len(v.split()), len(v), v))
    palavras = set(maior.split())
    return maior if all(set(v.split()) <= palavras for v in valores) else None


def consolidar(obs: list[dict]) -> tuple[dict, dict | None]:
    """Escolhe o valor de um campo. Devolve (escolhido, conflito ou None).
    Ordem: confirmado pelo revisor > verificado > observado; depois confiança da fonte; depois o mais recente.
    Valores que só se completam (um contém as palavras do outro) não são conflito: fica o mais completo, desde que nada confirmado seja trocado."""
    ordenadas = sorted(obs, key=lambda o: (RANK.get(o["status"], 0), o["confianca"], o.get("coletado_em") or ""), reverse=True)
    esc = ordenadas[0]
    distintos = {o["valor_normalizado"] for o in obs if o["valor_normalizado"]}
    conflito = None
    if len(distintos) > 1 and esc["status"] != "confirmado" and esc["campo"] != "coordenada":
        maior = compativeis(distintos)
        if maior is not None:
            return next(o for o in ordenadas if o["valor_normalizado"] == maior), None
    if len(distintos) > 1 and esc["campo"] != "coordenada":
        motivo = ("valor confirmado mantido; outra fonte discorda" if esc["status"] == "confirmado"
                  else "fontes discordam; escolhido o de maior confiança")
        conflito = {"ref": esc["ref_entidade"] if "ref_entidade" in esc else esc["ref"], "campo": esc["campo"], "escolhido": esc["valor_original"], "motivo": motivo,
                    "valores": [{"valor": o["valor_original"], "fonte": o["fonte"], "confianca": o["confianca"], "status": o["status"], "url": o.get("url_fonte", "")} for o in ordenadas[:5]],
                    "precisa_revisao": esc["status"] != "confirmado"}
    return esc, conflito


def calcular(lugares, fusoes: dict, extras: list[dict], correcoes: list[dict], conf_fontes: dict, todos: dict | None = None) -> dict:
    """Observações derivadas dos lugares + observações extras (sites, editorial) + correções do revisor, agrupadas por ENTIDADE
    (registros fundidos contam juntos). Só grava o detalhe de entidades com mais de uma fonte ou com conflito.
    `todos` (opcional): recebe o valor escolhido de cada campo de TODAS as entidades (usado para montar a base consolidada)."""
    por_ent = defaultdict(list)
    cont_fonte, cont_campo = Counter(), Counter()
    for l in lugares:
        for o in observacoes_de_lugar(l, conf_fontes):
            o["ref_entidade"] = fusoes.get(o["ref"], o["ref"])
            por_ent[o["ref_entidade"]].append(o)
            cont_fonte[o["fonte"]] += 1
            cont_campo[o["campo"]] += 1
    for o in list(extras or []) + [dict(c, status="confirmado", fonte="revisor", metodo="correcao_manual", confianca=1.0) for c in correcoes or []]:
        if not o.get("ref") or o.get("campo") not in CAMPOS + ("coordenada",):
            continue
        o = dict(o, valor_normalizado=normalizar(o["campo"], o.get("valor_original", o.get("valor"))), valor_original=o.get("valor_original", o.get("valor")))
        o["ref_entidade"] = fusoes.get(o["ref"], o["ref"])
        por_ent[o["ref_entidade"]].append(o)
        cont_fonte[o["fonte"]] += 1
        cont_campo[o["campo"]] += 1
    conflitos, detalhe = [], {}
    for ent, obs in por_ent.items():
        por_campo = defaultdict(list)
        for o in obs:
            por_campo[o["campo"]].append(o)
        multi = len({o["ref"] for o in obs}) > 1 or any(o["status"] != "observado" for o in obs)
        escolhidos = {}
        for campo, lista in por_campo.items():
            esc, conf = consolidar(lista)
            escolhidos[campo] = {"valor": esc["valor_original"], "fonte": esc["fonte"], "status": esc["status"], "confianca": esc["confianca"], "url": esc.get("url_fonte", ""),
                                 "coletado_em": esc.get("coletado_em"), "metodo": esc.get("metodo"), "alternativas": len(lista) - 1}
            if conf:
                conf["ref"] = ent
                conflitos.append(conf)
        if multi:
            detalhe[ent] = escolhidos
        if todos is not None:
            todos[ent] = escolhidos
    resumo = {"observacoes": sum(cont_fonte.values()), "entidades": len(por_ent), "por_fonte": dict(cont_fonte), "por_campo": dict(cont_campo),
              "conflitos": len(conflitos), "conflitos_para_revisao": sum(1 for c in conflitos if c["precisa_revisao"]),
              "confirmados_manualmente": sum(1 for obs in por_ent.values() for o in obs if o["status"] == "confirmado"),
              "entidades_multifonte": len(detalhe)}
    conflitos.sort(key=lambda c: (not c["precisa_revisao"], c["campo"] not in ("telefone", "endereco", "site", "nome"), c["ref"]))
    return {"resumo": resumo, "conflitos": conflitos, "entidades": detalhe}
