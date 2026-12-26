#!/usr/bin/env python3
"""Embute no turiz.html os dados REAIS do repo: lugares (OSM + Receita/IBGE, sem CNPJ), imagens (com licença/crédito), redes sociais e eventos.
Uso: python3 build_api_all.py <data_dir> <turiz.html>"""
import gzip, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_api_data as B
import build_api_eventos as EV
from embutir import data_uri

LIMITE = 15 * 1024 * 1024 - 256 * 1024          # o mesmo limite de scripts/atualizar_app_turiz.py, com folga
NOVAS = {"mei_endereco_comercial", "empresa_sem_nome"}
CNAE_5611 = {"5611201", "5611202", "5611203", "5611204", "5611205"}

def prioridade_nova(ex):
    """None = registro da base que o app já tinha (empresa com nome, CNAE principal 5611; ou sem categoria). Senão, a fila das
    inclusões de 07/12/2026, que entram até o limite de tamanho: 0 MEI comercial / sem nome com nome do IBGE (5611), 1 demais CNAEs
    de alimentação (padaria, sorveteria, comida de rua...), 2 CNAE só secundário (ex.: mercado com lanchonete)."""
    if ex.get("cnae_origem") == "secundario":
        return 2
    if ex.get("cnae") and ex["cnae"] not in CNAE_5611:
        return 1
    return 0 if ex.get("categoria") in NOVAS else None

def bloco(html, nome, ident, payload):
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    novo = f'<!--{nome}--><script type="application/json" id="{ident}">{blob}</script><!--/{nome}-->'
    if f"<!--{nome}-->" in html:
        return re.sub(rf"<!--{nome}-->.*?<!--/{nome}-->", lambda m: novo, html, flags=re.S), len(blob)
    assert html.count("<!--/API-DATA-->") == 1
    return html.replace("<!--/API-DATA-->", "<!--/API-DATA-->\n" + novo), len(blob)

def fontes_sem_foto():
    """politicas.yml -> publicacao.fontes_sem_foto: fontes de evento liberadas sem foto própria (ex.: órgão público)."""
    try:
        import yaml
        cfg = yaml.safe_load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "politicas.yml"), encoding="utf-8")) or {}
    except (OSError, ImportError):
        return set()
    return set((cfg.get("publicacao") or {}).get("fontes_sem_foto") or [])


def so_com_foto():
    """politicas.yml -> publicacao.so_com_foto_propria (decisão do dono do projeto em 2026-12-16): lugar ou evento sem foto
    própria aprovada não é publicado. Foto ilustrativa não conta. TURIZ_SO_COM_FOTO=0/1 tem prioridade (testes, rodadas locais)."""
    if os.getenv("TURIZ_SO_COM_FOTO") in ("0", "1"):
        return os.getenv("TURIZ_SO_COM_FOTO") == "1"
    try:
        import yaml
        cfg = yaml.safe_load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "politicas.yml"), encoding="utf-8")) or {}
    except (OSError, ImportError):
        return True
    return bool((cfg.get("publicacao") or {}).get("so_com_foto_propria", True))

def notas_fotos(pasta):
    """{url: nota 0-100} das análises de data/fotos/qualidade.json (veja app/sources/qualidade_foto.py)."""
    try:
        d = json.load(open(f"{pasta}/fotos/qualidade.json", encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {u: (v.get("nota") or 0) for u, v in (d.get("urls") or {}).items() if isinstance(v, dict)}

def suspeitos(pasta):
    """URLs marcadas pelo Google Safe Browsing (scripts/verificar_links.py): o app não mostra esses links."""
    p = f"{pasta}/links_suspeitos.json"
    try:
        return {s["url"] for s in json.load(open(p, encoding="utf-8")).get("suspeitas", [])} if os.path.exists(p) else set()
    except (ValueError, KeyError, TypeError):
        return set()

def contexto(pasta):
    """Pacote das integrações (scripts/gerar_pacote_app.py): clima, sol, feriados, Wikipedia. Sem o arquivo, o bloco sai vazio e o app
    simplesmente não mostra essas partes."""
    p = f"{pasta}/contexto_app.json"
    try:
        d = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    except ValueError:
        d = {}
    return {k: d[k] for k in ("versao", "gerado", "hoje", "dias", "feriados", "wikipedia", "links_suspeitos", "fontes") if k in d}

def main(pasta, dst):
    ruins = suspeitos(pasta)
    osm = json.load(open(f"{pasta}/lugares.json", encoding="utf-8"))
    rec = json.load(gzip.open(f"{pasta}/lugares_receita.json.gz", "rt", encoding="utf-8")) if os.path.exists(f"{pasta}/lugares_receita.json.gz") else []
    rows, chave, vistos = [], {}, set()
    # OMNIDATA: duplicados com fusão CONFIRMADA (ou aprovada pelo revisor) não aparecem duas vezes; fusão desfeita volta a mostrar os dois
    pf = f"{pasta}/omnidata/fusoes.json"
    fusoes = json.load(open(pf, encoding="utf-8")).get("fusoes", {}) if os.path.exists(pf) else {}
    fundidos = {}
    rows2 = []        # inclusões de 07/12/2026 (veja prioridade_nova): entram até o limite de tamanho, sem tirar nada do que o app já tinha
    def add(r, src):
        nome = (r.get("nome") or "").strip()
        ex = r.get("extra") or {}
        if not nome or "@" in nome or r.get("lat") is None: return
        if ex.get("ativo") is False: return      # encerrado/ausente da base ativa da Receita: guardado, mas não exibido
        # Censo IBGE 2022 e nomes que só dizem o tipo ("Bar (sem nome comercial registrado)") ficam no banco e no painel, não no app:
        # o app só identifica OSM e Receita, e um nome genérico não ajuda a achar o lugar
        if r["fonte"] == "ibge" or ex.get("sem_nome_comercial") or ex.get("nome_generico"): return
        k = (r["fonte"], r["fonte_id"])
        if k in vistos: return
        vistos.add(k)
        can = fusoes.get(f"{r['fonte']}:{r['fonte_id']}")
        if can:
            fundidos[k] = tuple(can.split(":", 1))
            return
        rid = ("r" + r["fonte_id"]) if r["fonte"] == "receita" else r["id"]
        rec_ = r["fonte"] == "receita"
        prio = prioridade_nova(ex) if rec_ else None
        linha = [rid, 1 if r["tipo"] == "bar" else 0, nome, (r.get("culinaria") or "") if rec_ else B.cuisine(r.get("culinaria")), round(r["lat"], 5), round(r["lon"], 5),
                     (r.get("endereco") or "").strip(), (r.get("bairro") or "").strip(), "" if rec_ else B.hours(r.get("horario")), "" if rec_ else B.tel(r.get("telefone")),
                     "" if rec_ or r.get("site") in ruins else B.site(r.get("site")), 1 if rec_ else 0, 1 if (rec_ and (r.get("extra") or {}).get("coordenada_aproximada")) else 0]
        if prio is None:
            rows.append(linha)
        else:
            rows2.append((prio, linha))
        chave[k] = rid
    for r in osm: add(r, 0)         # lugares.json já traz OSM + Receita (sem CNPJ)
    for r in rec: add(r, 1)         # arquivo gz: só o que ainda não estiver no JSON
    for k, can in fundidos.items():  # fotos/redes/cardápios do duplicado passam a valer para o canônico
        if can in chave: chave[k] = chave[can]
    rows2 = [x for _, x in sorted(rows2, key=lambda t: (t[0], t[1][12], t[1][2], t[1][0]))]   # se faltar espaço, sai o fim da fila
    html = open(dst, encoding="utf-8").read()
    idx = json.load(open(f"{pasta}/fotos/indice.json", encoding="utf-8")) if os.path.exists(f"{pasta}/fotos/indice.json") else {}
    nota = notas_fotos(pasta)
    imgs = {}
    for i in json.load(open(f"{pasta}/imagens.json", encoding="utf-8")):
        k = chave.get((i["lugar_fonte"], i["lugar_fonte_id"]))
        if k is None and i["lugar_fonte"] in ("receita", "ibge"):      # lugar dos arquivos extras (mais/): mesmo id do app
            k = {"receita": "r", "ibge": "c"}[i["lugar_fonte"]] + str(i["lugar_fonte_id"])
        i["url"] = re.sub(r"^http://", "https://", (i.get("url") or "").strip()).replace(" ", "%20")   # a página é https: imagem http seria bloqueada
        if k is None or i.get("status") == "rejeitada" or not re.match(r"^https://[^\s\"'<>]+$", i["url"]): continue
        th = idx.get(str(i["id"]))
        src = i["url"]
        if th and os.path.exists(f"{pasta}/fotos/{th['arquivo']}"):       # miniatura local embutida: não depende do site de origem nem de CSP
            src = data_uri(f"{pasta}/fotos/{th['arquivo']}")
        imgs.setdefault("api-%s" % k, []).append([src, i.get("licenca", ""), i.get("autor", ""), i.get("creditos_url", ""), i.get("status", "pendente"),
                                                  (i.get("status") == "aprovada", bool(th), nota.get(i["url"], 0))])
    for k, l in imgs.items():          # a melhor foto vai para a capa: aprovada, já adaptada ao bloco, maior nota
        l.sort(key=lambda x: x[5], reverse=True)
        for x in l:
            x.pop()
    sem_foto, publicados = 0, None
    if so_com_foto():
        com = {k for k, l in imgs.items() if any(x[4] == "aprovada" for x in l)}
        antes_n = len(rows) + len(rows2)
        rows = [r for r in rows if "api-%s" % r[0] in com]
        rows2 = [r for r in rows2 if "api-%s" % r[0] in com]
        sem_foto = antes_n - len(rows) - len(rows2)
        publicados = {"api-%s" % r[0] for r in rows + rows2}
        imgs = {k: v for k, v in imgs.items() if k in com}    # publicados + extras (mais/), que também só entram com foto aprovada
        print("so_com_foto_propria=1")
        print(f"lugares_sem_foto_fora_do_app={sem_foto}")
    html, n1 = bloco(html, "API-DATA", "api-lugares", rows + rows2)
    html, n2 = bloco(html, "API-IMAGENS", "api-imagens", imgs)
    redes = {}
    for r in json.load(open(f"{pasta}/redes_sociais.json", encoding="utf-8")):
        k = chave.get((r["lugar_fonte"], r["lugar_fonte_id"]))
        if k is None or r.get("status") == "rejeitado" or not re.match(r"^https://[^\s\"'<>]+$", r.get("url") or ""): continue
        if publicados is not None and "api-%s" % k not in publicados: continue
        redes.setdefault("api-%s" % k, []).append([r["rede"], r["url"], r.get("usuario", ""), r.get("status", "provavel")])
    html, n3 = bloco(html, "API-REDES", "api-redes", redes)
    card = {}
    pc = f"{pasta}/cardapios.json"
    if os.path.exists(pc):
        for c in json.load(open(pc, encoding="utf-8")):
            k = chave.get((c["lugar_fonte"], c["lugar_fonte_id"]))
            if k is None or c.get("status") == "rejeitado" or not re.match(r"^https?://[^\s\"'<>]+$", c.get("url") or ""): continue
            if publicados is not None and "api-%s" % k not in publicados: continue
            card.setdefault("api-%s" % k, []).append([c["url"], c.get("plataforma", ""), c.get("status", "provavel"), [[i.get("secao", ""), i.get("nome", ""), i.get("descricao", ""), i.get("preco")] for i in (c.get("itens") or [])]])
    html, n4 = bloco(html, "API-CARDAPIOS", "api-cardapios", card)
    fex = {}
    pf = f"{pasta}/fotos_exemplo/indice.json"
    desc = set(json.load(open(f"{pasta}/fotos_exemplo/descartar.json"))) if os.path.exists(f"{pasta}/fotos_exemplo/descartar.json") else set()
    if os.path.exists(pf):
        for tema, lista in json.load(open(pf, encoding="utf-8")).items():
            for f in lista:
                a = f"{pasta}/fotos_exemplo/{f['arquivo']}"
                if os.path.exists(a) and f["arquivo"] not in desc:
                    fex.setdefault(tema, []).append([data_uri(a, 400, 250, 58), f.get("autor", ""), f.get("licenca", ""), f.get("pagina", "")])
    html, n5 = bloco(html, "API-FOTOS-EX", "api-fotos-ex", fex)
    print(f"{sum(len(v) for v in fex.values())} fotos ilustrativas em {len(fex)} temas ({n5//1024} KB)")
    ctx = contexto(pasta)
    html, n6 = bloco(html, "API-CONTEXTO", "api-contexto", ctx)
    print(f"contexto: {len(ctx.get('dias', {}))} dias, {len(ctx.get('feriados', []))} feriados, {len(ctx.get('wikipedia', {}))} resumos da Wikipedia, "
          f"{len(ruins)} links suspeitos ocultos ({n6//1024} KB)")
    open(dst, "w", encoding="utf-8").write(html)
    print(f"{sum(len(v) for v in card.values())} cardápios em {len(card)} lugares;", f"{len(rows) + len(rows2)} lugares ({n1//1024} KB; {len(rec)} da Receita; {len(rows2)} das inclusões novas), {sum(len(v) for v in imgs.values())} imagens em {len(imgs)} lugares, {sum(len(v) for v in redes.values())} redes em {len(redes)} lugares")
    EV.main(pasta, dst)
    caber(dst, rows, rows2)

def caber(dst, rows, rows2, limite=LIMITE):
    """A página publicada tem limite de tamanho. Se passar, saem as inclusões novas do fim da fila (veja prioridade_nova) até caber;
    nada do que já estava no app sai. Quantos ficaram de fora é impresso (e aparece no relatório da atualização)."""
    html = open(dst, encoding="utf-8").read()
    excesso = len(html.encode("utf-8")) - limite
    if excesso <= 0 or not rows2:
        return 0
    n, corte = len(rows2), 0
    while n > 0 and corte < excesso:
        n -= 1
        corte += len(json.dumps(rows2[n], ensure_ascii=False, separators=(",", ":")).encode("utf-8")) + 1
    html, _ = bloco(html, "API-DATA", "api-lugares", rows + rows2[:n])
    open(dst, "w", encoding="utf-8").write(html)
    print(f"lugares_fora_do_app_por_tamanho={len(rows2) - n}")
    return len(rows2) - n

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
