import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone

from cobertura import execucao
from revisao.texto import dominio  # noqa: F401  (disponível para itens futuros)

ZONAS = ["Centro", "Norte", "Sul", "Leste", "Oeste"]
CHAVE_COMPLETUDE = ["rua", "telefone", "site", "horario", "imagem", "cardapio", "instagram", "culinaria", "coord_precisa"]   # base do "mapeamento da base"


class Item:
    def __init__(self, id, nome, pop, fn=None, coletado=True, nota="", contagem=None, chave=None):
        self.id, self.nome, self.pop, self.fn, self.coletado, self.nota, self.contagem, self.chave = id, nome, pop, fn, coletado, nota, contagem, chave or id


def _logos_contagem(status):
    import json
    try:
        d = (json.load(open("data/logos.json", encoding="utf-8")) or {}).get("logos", {})
    except (OSError, ValueError):
        d = {}
    return sum(1 for v in d.values() if v.get("status") == status), len(d) or None


def _tem(l, k):
    return bool(str(l.get(k) or "").strip())


def contexto(dados: str) -> dict:
    c = {"dados": dados}
    c["lugares"] = execucao.ler(dados, "lugares", []) or []
    por_chave = {(l["fonte"], l["fonte_id"]): l["id"] for l in c["lugares"]}
    c["por_chave"] = por_chave
    redes = defaultdict(set)
    for r in execucao.ler(dados, "redes_sociais", []) or []:
        i = por_chave.get((r.get("lugar_fonte"), r.get("lugar_fonte_id")))
        if i is not None:
            redes[i].add((r.get("rede") or "").lower())
    c["redes"] = redes
    c["imagens"] = execucao.ler(dados, "imagens", []) or []
    img = defaultdict(list)
    for x in c["imagens"]:
        i = por_chave.get((x.get("lugar_fonte"), x.get("lugar_fonte_id")))
        if i is not None and x.get("status") == "aprovada":
            img[i].append(x)
    c["img_por_lugar"] = img
    card = defaultdict(list)
    for x in execucao.ler(dados, "cardapios", []) or []:
        i = por_chave.get((x.get("lugar_fonte"), x.get("lugar_fonte_id")))
        if i is not None:
            card[i].append(x)
    c["card_por_lugar"] = card
    c["eventos"] = execucao.ler(dados, "eventos", []) or []
    rev = (execucao.ler(dados, "revisao", {}) or {}).get("lugares", [])
    c["rev"] = {r["id"]: r for r in rev}
    terr = (execucao.ler(dados, "coverage_places", {}) or {}).get("lugares", [])
    c["terr"] = {t["id"]: t for t in terr}
    bairros = (execucao.ler(dados, "coverage_neighborhoods", {}) or {}).get("distritos", [])
    c["zona_de_distrito"] = {b["id"]: b["zone"] for b in bairros}
    c["distritos"] = (execucao.ler(dados, "coverage_metrics", {}) or {}).get("metricas", [])
    hist = execucao.ler(dados, "coverage_history", {}) or {}
    c["buscas"] = hist.get("buscas", [])
    c["descobertas"] = (execucao.ler(dados, "descobertas", {}) or {}).get("descobertas", [])
    pares = (execucao.ler(dados, "duplicados", {}) or {}).get("pares", [])
    c["em_duplicidade"] = {x for p in pares if p["tipo"] in ("duplicado_confirmado", "possivel_duplicado") for x in (p["a"], p["b"])}
    atu = execucao.ler(dados, "app_atualizacoes", []) or []
    c["app"] = atu[0] if atu else None
    pe = os.path.join(dados, "estado", "resumo.json")        # demais municípios do estado (bot da Receita): só contagens
    try:
        c["estado"] = json.load(open(pe, encoding="utf-8")) if os.path.exists(pe) else None
    except ValueError:
        c["estado"] = None
    # OMNIDATA (arquivos em data/omnidata/; ausentes = ainda não rodou)
    from omnidata import arquivos as omni
    c["fusoes"] = (omni.ler(dados, "fusoes.json", {}) or {}).get("fusoes", {})
    c["qualidade"] = (omni.ler(dados, "qualidade.json.gz", {}) or {}).get("lugares", {})
    c["mencionados"] = {m["ref"] for m in omni.ler(dados, "mencoes.json.gz", []) or []}
    enr = (omni.ler(dados, "enriquecimento.json", {}) or {}).get("sites", {})
    c["site_oficial"] = {r for r, v in enr.items() if v.get("status") == "oficial"}
    c["site_com_dados"] = {r for r, v in enr.items() if v.get("campos")}
    desc = (omni.ler(dados, "sites_descobertos.json", {}) or {}).get("lugares", {})
    c["site_descoberto"] = {r for r, v in desc.items() if v.get("status") in ("oficial", "rede")}
    c["no_wikidata"] = set((omni.ler(dados, "wikidata.json", {}) or {}).get("casados", {}).values())
    c["contato_descoberto"] = {r for r, v in desc.items() if v.get("status") == "oficial" and (v.get("campos") or {}).get("telefone")}
    soc = omni.ler(dados, "social.json", {}) or {}
    c["com_perfil"] = {r["ref"] for r in soc.get("referencias", [])}
    c["em_video"] = {x["ref"] for v in soc.get("videos", []) if v.get("situacao", "ok") == "ok" for x in v.get("lugares", []) if x.get("status", "provavel") != "exibido"}
    c["videos"] = len(soc.get("videos", []))
    pend = set()
    for r in ((omni.ler(dados, "entidades.json.gz", {}) or {}).get("relacoes") or {}).values():
        if r["estado"] == "pendente":
            pend.update((r["a"], r["b"]))
    c["entidade_pendente"] = pend
    pasta = os.path.join(dados, "fotos")
    c["fotos_baixadas"] = {f.rsplit(".", 1)[0] for f in os.listdir(pasta)} if os.path.isdir(pasta) else set()
    ex = os.path.join(dados, "fotos_exemplo")
    c["temas_ilustrados"] = sorted({re.sub(r"-\d+$", "", f.rsplit(".", 1)[0]) for f in os.listdir(ex)}) if os.path.isdir(ex) else []
    c["filtros_geo"] = len((_cfg().get("geo_scanner") or {}).get("filtros") or {})
    return c


def _cfg():
    from cobertura.categorias import config
    return config("cobertura_config.yml")


def _coord_precisa(l, c):
    return isinstance(l.get("lat"), (int, float)) and not (l.get("extra") or {}).get("coordenada_aproximada")


def _ref(l):
    return f"{l['fonte']}:{l['fonte_id']}"


def _ent(l, c):
    r = _ref(l)
    return c["fusoes"].get(r, r)


def _categoria(c, cat):
    return sum(1 for l in c["lugares"] if (l.get("extra") or {}).get("categoria") == cat and (l.get("extra") or {}).get("ativo") is not False)


def _cep_valido(l, c):
    return len(re.sub(r"\D", "", l.get("cep") or "")) == 8


def itens_por_bot() -> dict:
    ROT_REDE = {"instagram": "Instagram", "facebook": "Facebook", "x": "X (Twitter)", "tiktok": "TikTok", "youtube": "YouTube"}
    rede = lambda nome, coletado: Item(nome, ROT_REDE[nome], "lugares", lambda l, c, n=nome: n in c["redes"].get(l["id"], ()), coletado=coletado, chave="instagram" if nome == "instagram" else nome,
                                       nota="" if coletado else "Este bot ainda não coleta esta rede")
    return {
        "osm": [Item("endereco", "Endereço", "osm", lambda l, c: _tem(l, "endereco")), Item("telefone", "Telefone", "osm", lambda l, c: _tem(l, "telefone")), Item("site", "Site", "osm", lambda l, c: _tem(l, "site")),
                Item("horario", "Horário", "osm", lambda l, c: _tem(l, "horario")), Item("culinaria", "Culinária", "osm", lambda l, c: _tem(l, "culinaria"))],
        "receita": [Item("endereco", "Endereço", "receita", lambda l, c: _tem(l, "endereco")), Item("cep", "CEP", "receita", _cep_valido), Item("bairro", "Bairro", "receita", lambda l, c: _tem(l, "bairro")),
                    Item("coord", "Coordenada precisa", "receita", _coord_precisa, nota="A Receita só traz coordenada aproximada (pelo CEP)"),
                    Item("mei_comercial", "MEI em endereço comercial (capital)", "custom", contagem=lambda c: (_categoria(c, "mei_endereco_comercial"), None),
                         nota="Só quando o IBGE registra um estabelecimento no endereço e nenhuma moradia"),
                    Item("sem_nome", "Empresa sem nome fantasia (capital)", "custom", contagem=lambda c: (_categoria(c, "empresa_sem_nome"), None),
                         nota="Nome tirado da descrição do IBGE no endereço ou \"sem nome comercial registrado\"; a razão social nunca é usada"),
                    Item("censo", "Vistos pelo Censo IBGE 2022 (capital)", "custom", contagem=lambda c: (sum(1 for l in c["lugares"] if l["fonte"] == "ibge"), None),
                         nota="Inclui comércio informal anotado pelo recenseador em 2022; confiança menor, fora do app"),
                    Item("estado", "Demais municípios do estado", "custom", contagem=lambda c: ((c["estado"] or {}).get("total", 0), None),
                         nota="Receita + Censo IBGE fora da capital (data/estado/); contados no painel, fora do banco do app")],
        "sites": [Item("site", "Com site publicado", "lugares", lambda l, c: _tem(l, "site"), chave="site")],
        "google": [Item("nota", "Com nota e avaliações do Google", "lugares", lambda l, c: False, coletado=False, nota="Aguardando a chave do Google Places")],
        "enderecos": [Item("rua", "Rua", "lugares", lambda l, c: _tem(l, "endereco"), chave="rua"), Item("numero", "Número da casa", "lugares", lambda l, c: bool(re.search(r"\d", l.get("endereco") or ""))),
                      Item("bairro", "Bairro", "lugares", lambda l, c: _tem(l, "bairro")), Item("cep", "CEP", "lugares", _cep_valido)],
        "imagens": [Item("imagem", "Com imagem", "lugares", lambda l, c: bool(c["img_por_lugar"].get(l["id"])), chave="imagem"),
                    Item("credito", "Imagem com licença e crédito", "lugares_com_imagem", lambda l, c: any(i.get("licenca") and (i.get("creditos_url") or i.get("autor")) for i in c["img_por_lugar"][l["id"]]))],
        "instagram": [rede("instagram", True), rede("facebook", False), rede("x", False), rede("tiktok", False), rede("youtube", False)],
        "cardapios": [Item("link", "Com cardápio (link ou PDF)", "lugares", lambda l, c: bool(c["card_por_lugar"].get(l["id"])), chave="cardapio"),
                      Item("confirmado", "Cardápio confirmado", "lugares", lambda l, c: any(x.get("status") == "confirmado" for x in c["card_por_lugar"].get(l["id"], ()))),
                      Item("itens", "Com pratos e preços", "lugares", lambda l, c: any(x.get("itens") for x in c["card_por_lugar"].get(l["id"], ())), nota="Hoje o bot acha o cardápio, mas ainda não lê pratos e preços")],
        "busca_imagens": [Item("achadas", "Fotos achadas pela pesquisa (Commons, Openverse)", "imagens",
                               lambda x, c: x.get("fonte") in ("busca_commons", "openverse"),
                               nota="Só as aprovadas; as do Openverse sem São Paulo ou o bairro no texto ficam pendentes para revisão")],
        "logos": [Item("aprovadas", "Logos aprovadas (Wikidata ou site oficial)", "custom", contagem=lambda c: _logos_contagem("aprovada"),
                       nota="Só estabelecimentos com site oficial ou item no Wikidata; logo sem prova de identidade fica pendente"),
                  Item("pendentes", "Logos pendentes de conferência", "custom", contagem=lambda c: _logos_contagem("pendente"))],
        "fotos": [Item("baixadas", "Fotos já guardadas no sistema", "imagens", lambda x, c: str(x.get("id")) in c["fotos_baixadas"])],
        "fotos_exemplo": [Item("temas", "Temas com foto ilustrativa", "custom", contagem=lambda c: (len(c["temas_ilustrados"]), None), nota="Fotos de licença livre para lugares sem foto própria")],
        "eventos": [Item("data", "Com data confirmada", "eventos", lambda e, c: not e.get("data_incerta")), Item("local", "Com local", "eventos", lambda e, c: bool(e.get("local_nome"))),
                    Item("preco", "Com preço ou gratuito", "eventos", lambda e, c: bool(e.get("preco_min") or e.get("gratuito"))), Item("imagem", "Com imagem", "eventos", lambda e, c: bool(e.get("imagem_url"))),
                    Item("lugar", "Ligado a um lugar da base", "eventos", lambda e, c: bool(e.get("lugar_fonte_id")))],
        "deduplicador": [Item("limpo", "Sem duplicidade suspeita", "lugares", lambda l, c: l["id"] not in c["em_duplicidade"])],
        "location_check": [Item("coord_valida", "Coordenada válida", "lugares", lambda l, c: isinstance(l.get("lat"), (int, float)) and not (l["lat"] == 0 and l["lon"] == 0)),
                           Item("coord_precisa", "Coordenada precisa", "lugares", _coord_precisa, chave="coord_precisa"), Item("cep", "CEP válido", "lugares", _cep_valido),
                           Item("distrito", "Distrito confirmado", "lugares", lambda l, c: (c["terr"].get(l["id"]) or {}).get("s") == "confirmed")],
        "revisor": [Item("confiavel", "Confiável (75 pontos ou mais)", "lugares", lambda l, c: (c["rev"].get(l["id"]) or {}).get("s", 0) >= 75), Item("publicavel", "Publicável", "lugares", lambda l, c: bool((c["rev"].get(l["id"]) or {}).get("p"))),
                    Item("completo", "Cadastro completo (70% ou mais)", "lugares", lambda l, c: (c["rev"].get(l["id"]) or {}).get("c", 0) >= 70)],
        "cobertura": [Item("avaliados", "Distritos avaliados", "distritos", lambda m, c: m["coverage_score"] is not None), Item("bons", "Distritos com cobertura boa ou melhor", "distritos", lambda m, c: m["status"] in ("boa", "muito_boa")),
                      Item("pesquisados", "Distritos já pesquisados", "distritos", lambda m, c: bool(m.get("last_search_at")))],
        "geo_scanner": [Item("distritos", "Distritos pesquisados", "distritos", lambda m, c: bool(m.get("last_search_at"))),
                        Item("categorias", "Categorias com busca feita", "custom", contagem=lambda c: (len({b["category"] for b in c["buscas"] if b.get("status") == "concluida"}), c["filtros_geo"])),
                        Item("validadas", "Descobertas validadas", "custom", contagem=lambda c: (sum(1 for d in c["descobertas"] if d.get("publicavel")), len(c["descobertas"])), nota="Descobertas aguardam validação do Revisor")],
        "omnidata": [Item("qualidade", "Qualidade 60 ou mais (0–100)", "lugares", lambda l, c: (c["qualidade"].get(_ent(l, c)) or [0])[0] >= 60),
                     Item("identidade", "Sem duplicidade pendente de decisão", "lugares", lambda l, c: _ref(l) not in c["entidade_pendente"]),
                     Item("fundidos", "Registros unidos a outro (fusão confirmada)", "lugares", lambda l, c: _ref(l) in c["fusoes"], nota="Fusões podem ser desfeitas no painel")],
        "editorial": [Item("mencionado", "Citado por guia ou jornal", "lugares", lambda l, c: _ent(l, c) in c["mencionados"], nota="Só feeds públicos verificados; nada de nota inventada")],
        "enriquecimento": [Item("oficial", "Site oficial verificado", "lugares_com_site", lambda l, c: _ref(l) in c["site_oficial"]),
                           Item("dados", "Com dados extraídos do site oficial", "lugares_com_site", lambda l, c: _ref(l) in c["site_com_dados"])],
        "descoberta_sites": [Item("achado", "Site oficial achado pela busca própria", "lugares", lambda l, c: _ref(l) in c["site_descoberto"],
                                  nota="Sem chave de API: domínio pelo nome + prova de local na página"),
                             Item("telefone", "Telefone tirado do site achado", "lugares", lambda l, c: _ref(l) in c["contato_descoberto"])],
        "wikidata": [Item("ligado", "Ligado a um item do Wikidata", "lugares", lambda l, c: _ref(l) in c["no_wikidata"], nota="Dados abertos CC0; costuma cobrir os lugares mais conhecidos")],
        "social": [Item("perfil", "Com perfil publicado pelo próprio lugar", "lugares", lambda l, c: _ent(l, c) in c["com_perfil"]),
                   Item("video", "Citado em vídeo do YouTube", "lugares", lambda l, c: _ent(l, c) in c["em_video"],
                        nota="Sem chave: vídeos publicados pelo site oficial ou por matéria de imprensa (oEmbed); a busca com chave é opcional")],
        "turiz_app": [Item("lugares", "Lugares enviados ao app", "custom", contagem=lambda c: ((c["app"] or {}).get("totais", {}).get("lugares", 0), len(c["lugares"]))),
                      Item("eventos", "Eventos enviados ao app", "custom", contagem=lambda c: ((c["app"] or {}).get("totais", {}).get("eventos", 0), len(c["eventos"])))],
    }


def _pop(item, c):
    if item.pop == "lugares":
        return c["lugares"]
    if item.pop in ("osm", "receita"):
        return [l for l in c["lugares"] if l["fonte"] == item.pop]
    if item.pop == "lugares_com_site":
        return [l for l in c["lugares"] if str(l.get("site") or "").strip()]
    if item.pop == "lugares_com_imagem":
        return [l for l in c["lugares"] if c["img_por_lugar"].get(l["id"])]
    if item.pop == "eventos":
        return c["eventos"]
    if item.pop == "imagens":
        return [i for i in c["imagens"] if i.get("status") == "aprovada"]
    if item.pop == "distritos":
        return c["distritos"]
    return []


def calcular_item(item: Item, c: dict) -> dict:
    out = {"id": item.id, "nome": item.nome, "coletado": item.coletado, "nota": item.nota, "chave": item.chave, "pop": item.pop}
    if item.contagem:
        n, total = item.contagem(c)
        out.update(n=n, total=total, pct=round(100 * n / total, 1) if total else None, zonas=None)
        return out
    pop = _pop(item, c)
    ok = [x for x in pop if item.fn(x, c)] if item.coletado or item.pop != "lugares" else []
    out.update(n=len(ok), total=len(pop), pct=round(100 * len(ok) / len(pop), 1) if pop else None)
    zonas = None
    if item.pop in ("lugares", "osm", "receita", "lugares_com_imagem"):
        tot, hit = Counter(), Counter()
        oks = {x["id"] for x in ok}
        for l in pop:
            z = c["zona_de_distrito"].get((c["terr"].get(l["id"]) or {}).get("d")) or "Sem zona"
            tot[z] += 1
            hit[z] += l["id"] in oks
        zonas = {z: {"n": hit[z], "total": tot[z], "pct": round(100 * hit[z] / tot[z], 1)} for z in ZONAS + ["Sem zona"] if tot[z]}
    out["zonas"] = zonas
    return out


def calcular(dados: str, agora=None) -> dict:
    c = contexto(dados)
    agora = agora or datetime.now(timezone.utc)
    bots = {}
    for bot, itens in itens_por_bot().items():
        res = [calcular_item(i, c) for i in itens]
        coletados = [r for r in res if r["coletado"] and r["pct"] is not None]
        bots[bot] = {"itens": res, "pct_medio": round(sum(r["pct"] for r in coletados) / len(coletados), 1) if coletados else None}
    chave, origem = {}, {}
    for bot, b in bots.items():
        for r in b["itens"]:
            if r["chave"] in CHAVE_COMPLETUDE and r["coletado"] and r["pct"] is not None:
                if r["chave"] not in chave or (r["pop"] == "lugares" and chave[r["chave"]]["pop"] != "lugares"):      # a base inteira (todos os lugares) tem preferência sobre uma fonte só
                    chave[r["chave"]], origem[r["chave"]] = r, bot
    pts = [chave[k]["pct"] for k in CHAVE_COMPLETUDE if k in chave]
    # lugares com telefone / horário vêm do OSM (a Receita não traz): usa a população total dos lugares
    total = len(c["lugares"])
    extra = {"telefone": sum(1 for l in c["lugares"] if _tem(l, "telefone")), "horario": sum(1 for l in c["lugares"] if _tem(l, "horario")), "culinaria": sum(1 for l in c["lugares"] if _tem(l, "culinaria") and l.get("culinaria") != "Lanchonete")}
    preds = {"telefone": lambda l: _tem(l, "telefone"), "horario": lambda l: _tem(l, "horario"), "culinaria": lambda l: _tem(l, "culinaria") and l.get("culinaria") != "Lanchonete"}
    def zonas_de(pred):
        tot, hit = Counter(), Counter()
        for l in c["lugares"]:
            z = c["zona_de_distrito"].get((c["terr"].get(l["id"]) or {}).get("d")) or "Sem zona"
            tot[z] += 1
            hit[z] += bool(pred(l))
        return {z: {"n": hit[z], "total": tot[z], "pct": round(100 * hit[z] / tot[z], 1)} for z in ZONAS + ["Sem zona"] if tot[z]}
    base_itens = []
    for k in CHAVE_COMPLETUDE:
        if k in extra:
            base_itens.append({"chave": k, "bot": "osm", "n": extra[k], "total": total, "pct": round(100 * extra[k] / total, 1) if total else None, "zonas": zonas_de(preds[k]) if total else None})
        elif k in chave:
            r = chave[k]
            base_itens.append({"chave": k, "bot": origem[k], "n": r["n"], "total": r["total"], "pct": r["pct"], "zonas": r.get("zonas")})
    nomes = {"rua": "Endereço com rua", "telefone": "Telefone", "site": "Site", "horario": "Horário", "imagem": "Imagem", "cardapio": "Cardápio", "instagram": "Instagram", "culinaria": "Culinária", "coord_precisa": "Coordenada precisa"}
    for b in base_itens:
        b["nome"] = nomes[b["chave"]]
    media = round(sum(b["pct"] for b in base_itens if b["pct"] is not None) / max(1, len([b for b in base_itens if b["pct"] is not None])), 1)
    return {"gerado_em": agora.isoformat(timespec="seconds"), "total_lugares": total, "total_eventos": len(c["eventos"]), "base": {"pct_medio": media, "itens": base_itens}, "bots": bots,
            "itens_total": sum(len(b["itens"]) for b in bots.values()), "itens_coletados": sum(1 for b in bots.values() for r in b["itens"] if r["coletado"])}
