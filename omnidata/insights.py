"""Insights com evidência. Cada insight cita os números e o arquivo de onde saíram; se não há dado suficiente, ele simplesmente não é gerado.
Estimativas (ex.: quantos bares "deveria" haver num distrito) são sempre rotuladas como ESTIMATIVA, nunca como contagem."""
from collections import Counter
from datetime import datetime, timedelta, timezone


def _ins(i, tipo, titulo, texto, evid, prioridade="normal"):
    return {"id": i, "tipo": tipo, "titulo": titulo, "texto": texto, "evidencias": evid, "prioridade": prioridade}


def _parse(iso):
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def gerar(d: dict, agora: datetime | None = None) -> list[dict]:
    """d: dados já carregados (chaves opcionais): metricas, distritos, categorias, qualidade, entidades, noticias, mencoes, eventos, fontes, mudancas, receita."""
    agora = agora or datetime.now(timezone.utc)
    out = []
    nomes = {x["id"]: x.get("name") or x.get("district") for x in d.get("distritos") or []}
    met = [m for m in d.get("metricas") or [] if m.get("coverage_score") is not None]
    if len(met) >= 10:
        piores = sorted(met, key=lambda m: m["coverage_score"])[:5]
        out.append(_ins("cobertura_menor", "cobertura", "Distritos com menor cobertura",
                        "Os 5 distritos com menor score de cobertura: " + ", ".join(f"{nomes.get(m['neighborhood_id'], m['neighborhood_id'])} ({m['coverage_score']})" for m in piores) + ".",
                        [{"rotulo": nomes.get(m["neighborhood_id"], m["neighborhood_id"]), "valor": f"score {m['coverage_score']}, {m['total_places']} lugares cadastrados",
                          "arquivo": "data/coverage_metrics.json.gz"} for m in piores], "alta"))
    cats = [c for c in d.get("categorias") or [] if c.get("expected_count") is not None]
    if cats:
        gaps = sorted(cats, key=lambda c: c["place_count"] - c["expected_count"])[:5]
        gaps = [c for c in gaps if c["expected_count"] - c["place_count"] >= 10]
        if gaps:
            out.append(_ins("lacunas_categoria", "cobertura", "Maiores lacunas por categoria (estimativa)",
                            "Onde o cadastro está mais abaixo da ESTIMATIVA de densidade (não é contagem real; serve para priorizar buscas).",
                            [{"rotulo": f"{c['category']} em {nomes.get(c['neighborhood_id'], c['neighborhood_id'])}",
                              "valor": f"{c['place_count']} cadastrados; estimativa {c['expected_count']:.0f}", "arquivo": "data/coverage_categories.json.gz"} for c in gaps]))
    q = (d.get("qualidade") or {}).get("resumo")
    if q and q.get("avaliados"):
        falt = list((q.get("campos_faltando") or {}).items())[:4]
        out.append(_ins("qualidade_campos", "qualidade", "Campos que mais faltam",
                        f"Qualidade média {q['media']} de 100 em {q['avaliados']} estabelecimentos. Campos mais ausentes: " + ", ".join(f"{c} ({n})" for c, n in falt) + ".",
                        [{"rotulo": c, "valor": f"{n} sem este campo ({100 * n / q['avaliados']:.0f}%)", "arquivo": "data/omnidata/qualidade.json.gz"} for c, n in falt]))
    e = (d.get("entidades") or {}).get("resumo")
    if e and e.get("pendentes_revisao"):
        out.append(_ins("duplicados_pendentes", "entidades", "Possíveis duplicados aguardando decisão",
                        f"{e['pendentes_revisao']} pares precisam de revisão humana ({e.get('provavel', 0)} prováveis, {e.get('incerta', 0)} incertos). "
                        f"{e.get('fusoes_ativas', 0)} fusões confirmadas estão ativas e podem ser desfeitas no painel.",
                        [{"rotulo": "pendentes", "valor": str(e["pendentes_revisao"]), "arquivo": "data/omnidata/entidades.json.gz"}], "alta"))
    noticias = [n for n in d.get("noticias") or [] if _parse(n.get("data")) and agora - _parse(n["data"]) <= timedelta(days=30)]
    if noticias:
        c = Counter(n["tipo"] for n in noticias)
        out.append(_ins("noticias_30d", "noticias", "Notícias dos últimos 30 dias", ", ".join(f"{n} {t}" for t, n in c.most_common()) + ".",
                        [{"rotulo": n["tipo"], "valor": n["titulo"][:120], "url": n["link"], "arquivo": "data/omnidata/noticias.json"} for n in noticias if n["tipo"] in ("fechamento", "inauguracao", "premiacao")][:8]))
    men = d.get("mencoes") or []
    por_lugar = {}
    for m in men:
        if m.get("ref") and _parse(m.get("data")) and agora - _parse(m["data"]) <= timedelta(days=180):
            por_lugar.setdefault(m["ref"], {"nome": m.get("nome_lugar", ""), "fontes": set(), "links": []})
            por_lugar[m["ref"]]["fontes"].add(m["fonte"])
            por_lugar[m["ref"]]["links"].append(m["link"])
    citados = sorted([(r, v) for r, v in por_lugar.items() if len(v["fontes"]) >= 2], key=lambda x: -len(x[1]["fontes"]))[:8]
    if citados:
        out.append(_ins("mais_citados", "editorial", "Citados por mais de um veículo (180 dias)", "Estabelecimentos mencionados por 2 ou mais veículos diferentes.",
                        [{"rotulo": v["nome"], "valor": f"{len(v['fontes'])} veículos", "url": v["links"][0], "arquivo": "data/omnidata/mencoes.json.gz"} for _, v in citados]))
    evs = [x for x in d.get("eventos") or [] if _parse(x.get("inicio")) and timedelta(0) <= _parse(x["inicio"]) - agora <= timedelta(days=30)]
    if evs:
        dias = Counter(_parse(x["inicio"]).date().isoformat() for x in evs)
        out.append(_ins("eventos_30d", "eventos", "Dias com mais eventos (próximos 30 dias)", f"{len(evs)} eventos cadastrados nos próximos 30 dias.",
                        [{"rotulo": dia, "valor": f"{n} eventos", "arquivo": "data/eventos.json"} for dia, n in dias.most_common(5)]))
    fe = d.get("receita_encerrados")
    if fe:
        out.append(_ins("encerramentos_receita", "cadastral", "Encerramentos na Receita", f"{fe} estabelecimentos que estavam na base aparecem como baixados/inaptos/suspensos na Receita.",
                        [{"rotulo": "encerrados", "valor": str(fe), "arquivo": "data/omnidata/receita_situacao.json.gz"}], "alta"))
    paradas = [f for f in d.get("fontes") or [] if f["status"] in ("com_falha", "atrasada", "sem_resultados")]
    if paradas:
        out.append(_ins("fontes_problema", "operacao", "Fontes com problema", ", ".join(f"{f['nome']} ({f['status_rotulo'].lower()})" for f in paradas) + ".",
                        [{"rotulo": f["nome"], "valor": f["motivo"], "arquivo": "data/omnidata/fontes.json"} for f in paradas], "alta"))
    mud = d.get("mudancas")
    if mud and not mud.get("linha_de_base") and (mud.get("novos") or mud.get("alterados") or mud.get("nao_encontrados")):
        out.append(_ins("mudancas", "mudancas", "Mudanças desde a última análise",
                        f"{mud['novos']} novos, {mud['alterados']} alterados, {mud['nao_encontrados']} não encontrados na fonte.",
                        [{"rotulo": c, "valor": f"{n} alterações", "arquivo": "data/omnidata/mudancas.json.gz"} for c, n in sorted((mud.get("campos") or {}).items(), key=lambda x: -x[1])[:5]]))
    for i in out:
        i["gerado_em"] = agora.isoformat()
    return out
