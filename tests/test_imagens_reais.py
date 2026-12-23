"""Imagens reais dos lugares: filtro de logotipo/banner/marca, realinhamento das miniaturas, novas fontes (sites do OMNIDATA,
Wikidata P18, Commons por proximidade) e CNPJ fora dos dados. Tudo offline (httpx.MockTransport e imagens geradas no teste)."""
import io
import json
import random

import httpx
from PIL import Image, ImageDraw

import coletar_fotos as CF
import exportar_front as E
from app.cnpj import cnpj_valido, contem_cnpj
from app.sources import imagens
from app.sources import qualidade_imagem as Q


# ---------- imagens sintéticas ----------
def _foto(w=640, h=480, semente=1) -> Image.Image:
    """'Foto': gradiente + ruído (muitas cores, nenhuma dominante)."""
    rnd = random.Random(semente)
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = ((x * 255 // w + rnd.randint(0, 60)) % 256, (y * 255 // h + rnd.randint(0, 60)) % 256, rnd.randint(0, 255))
    d = ImageDraw.Draw(im)
    for _ in range(14):                     # formas grandes e diferentes por semente: cada "foto" tem sua própria estrutura
        x, y = rnd.randrange(w), rnd.randrange(h)
        d.ellipse((x, y, x + rnd.randint(w // 8, w // 3), y + rnd.randint(h // 8, h // 3)), fill=(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)))
    return im


def _logo(w=640, h=480) -> Image.Image:
    """'Logotipo': fundo branco liso e um círculo de uma cor."""
    im = Image.new("RGB", (w, h), "white")
    ImageDraw.Draw(im).ellipse((w // 3, h // 4, 2 * w // 3, 3 * h // 4), fill=(0, 112, 74))
    return im


def _jpg(im: Image.Image, q=80) -> bytes:
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return b.getvalue()


# ---------- qualidade da imagem ----------
def test_foto_passa_e_arte_cai():
    assert Q.motivo_descarte(_foto()) is None
    assert "fundo liso" in Q.motivo_descarte(_logo()) or "poucas cores" in Q.motivo_descarte(_logo())
    assert Q.motivo_descarte(_foto(150, 150)).startswith("pequena demais")
    assert Q.motivo_descarte(_foto(640, 150)).startswith("pequena demais")
    assert Q.motivo_descarte(_foto(1200, 300)).startswith("faixa/banner")
    png = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    ImageDraw.Draw(png).rectangle((150, 150, 250, 250), fill=(200, 0, 0, 255))
    assert Q.motivo_descarte(png).startswith("logotipo (fundo transparente)")


def test_endereco_com_cara_de_logotipo():
    for u in ("https://x.com/wp-content/uploads/cropped-site.png", "https://x.com/img/logo_bar.jpg", "https://x.com/LOGO-BAR.png",
              "https://x.com/img/LogoTit85.png", "https://x.com/favicon.ico", "https://x.com/a/icon-192.png", "https://x.com/a.svg",
              "https://static.cdninstagram.com/rsrc.php/v4/yD/r/x.png"):
        assert Q.motivo_url(u), u
    assert Q.motivo_url("https://pps.whatsapp.net/v/t61/123.jpg").startswith("foto de perfil")
    for u in ("https://x.com/fotos/salao.jpg", "https://catalogo.com/catalogo-2024.jpg", "https://x.com/iconic-burger.jpg", "https://x.com/og-image.jpg"):
        assert Q.motivo_url(u) is None, u


def test_assinatura_resiste_a_reencode_e_tamanho():
    a = _foto(semente=3)
    b = Image.open(io.BytesIO(_jpg(a.resize((320, 240)), q=40)))
    assert Q.assinatura(a) == Q.assinatura(b)
    assert Q.assinatura(a) != Q.assinatura(_foto(semente=4).transpose(Image.Transpose.FLIP_LEFT_RIGHT))


LUG = {("osm", "1"): {"nome": "Bar do Zé", "lat": -23.5500, "lon": -46.6300},
       ("receita", "1"): {"nome": "Bar do Zé Ltda", "lat": -23.5501, "lon": -46.6301},      # o mesmo bar, outro registro (~15 m)
       ("osm", "2"): {"nome": "Subway", "lat": -23.5600, "lon": -46.6500},
       ("osm", "3"): {"nome": "Subway", "lat": -23.5900, "lon": -46.6800},                  # outra unidade (~4 km)
       ("osm", "4"): {"nome": "Cantina Roma", "lat": -23.5500, "lon": -46.6300}}


def test_mesma_imagem_em_lugares_diferentes_cai_mas_registro_duplicado_fica():
    s = "abc"
    assert Q.repetidas_entre_lugares([("1", ("osm", "1"), s), ("2", ("receita", "1"), s)], LUG) == {}
    r = Q.repetidas_entre_lugares([("3", ("osm", "2"), s), ("4", ("osm", "3"), s)], LUG)
    assert set(r) == {"3", "4"} and "2 lugares" in r["3"]
    r = Q.repetidas_entre_lugares([("5", ("osm", "1"), s), ("6", ("osm", "4"), s)], LUG)     # mesmo ponto, nomes diferentes
    assert set(r) == {"5", "6"}
    assert Q.repetidas_entre_lugares([("7", ("osm", "1"), s), ("8", ("osm", "1"), s)], LUG) == {}   # duas fotos iguais do mesmo lugar


def test_site_de_rede():
    sites = {("osm", "2"): "https://www.subway.com/pt-BR", ("osm", "3"): "http://subway.com/", ("osm", "1"): "https://bardoze.com.br",
             ("receita", "1"): "https://bardoze.com.br/contato"}
    assert Q.sites_de_rede(sites, LUG) == {"subway.com": 2}
    assert Q.chave_site("https://sites.google.com/view/bardoze/home") == "sites.google.com/view/bardoze"
    assert Q.chave_site("https://www.instagram.com/bar_a/") == "instagram.com/bar_a"
    assert Q.sites_de_rede({("osm", "2"): "https://linktr.ee/a", ("osm", "3"): "https://linktr.ee/b"}, LUG) == {}


# ---------- CNPJ nunca gravado ----------
def test_cnpj_em_url():
    assert cnpj_valido("11222333000181") and not cnpj_valido("11222333000182") and not cnpj_valido("00000000000000")
    assert contem_cnpj("https://loja.exemplo/marca/11222333000181")
    assert contem_cnpj("CNPJ 11.222.333/0001-81")
    assert not contem_cnpj("https://img.exemplo/eventos/33174-20260710150054.webp")    # carimbo de data/hora, não CNPJ
    assert not contem_cnpj("https://x.com/loja/12345678901234")                         # id qualquer: dígitos não fecham
    assert not contem_cnpj(None)


def test_upsert_nao_grava_cnpj_e_rejeicao_da_moderacao_vale():
    from sqlalchemy import select
    from app.db import Base, SessionLocal, engine
    from app.ingest import upsert
    from app.models import Imagem, Lugar
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        upsert(db, Lugar, [{"fonte": "osm", "fonte_id": "node/cnpj1", "tipo": "bar", "nome": "Bar", "site": "https://loja.exemplo/m/11222333000181"}])
        assert db.scalar(select(Lugar.site).where(Lugar.fonte_id == "node/cnpj1")) == ""
        base = {"lugar_fonte": "osm", "lugar_fonte_id": "node/cnpj1", "fonte": "site"}
        r = upsert(db, Imagem, [{**base, "url": "https://loja.exemplo/11222333000181.jpg", "status": "aprovada"},
                                {**base, "url": "https://bar.exemplo/salao.jpg", "creditos_url": "https://loja.exemplo/m/11222333000181", "status": "aprovada"}])
        assert r["novos"] == 1
        img = db.scalar(select(Imagem).where(Imagem.lugar_fonte_id == "node/cnpj1"))
        assert img.url == "https://bar.exemplo/salao.jpg" and img.creditos_url == ""
        img.status = "rejeitada"                        # moderação (PATCH /imagens/{id})
        db.commit()
        upsert(db, Imagem, [{**base, "url": "https://bar.exemplo/salao.jpg", "status": "aprovada"}])   # o bot coleta de novo
        assert db.scalar(select(Imagem.status).where(Imagem.lugar_fonte_id == "node/cnpj1")) == "rejeitada"


def test_varredura_de_privacidade_acha_cnpj_em_url(tmp_path):
    import scripts.verificar_privacidade as V
    achados = []
    V.varrer([{"site": "https://loja.exemplo/m/11222333000181", "url": "https://img.exemplo/20260710150054.jpg"}], "", achados, "x.json")
    assert achados == [("x.json", "[].site", "CNPJ em URL")]


# ---------- bot de fotos: realinhar e reavaliar (sem rede) ----------
def test_miniatura_volta_para_o_id_da_sua_url_e_arte_sai(tmp_path):
    pasta = tmp_path / "fotos"
    pasta.mkdir()
    foto_a, foto_b, logo = _jpg(_foto(semente=10)), _jpg(_foto(semente=11)), _jpg(_logo())
    # banco recriado: a imagem que era id 1 virou id 2 e vice-versa; a 3 deixou de ser aprovada; a 4 é logotipo
    (pasta / "1.jpg").write_bytes(foto_a)
    (pasta / "2.jpg").write_bytes(foto_b)
    (pasta / "3.jpg").write_bytes(foto_a)
    (pasta / "4.jpg").write_bytes(logo)
    indice = {"1": {"arquivo": "1.jpg", "url": "http://a.com/a.jpg", "bytes": 1}, "2": {"arquivo": "2.jpg", "url": "https://b.com/b.jpg", "bytes": 1},
              "3": {"arquivo": "3.jpg", "url": "https://c.com/c.jpg", "bytes": 1}, "4": {"arquivo": "4.jpg", "url": "https://d.com/d.jpg", "bytes": 1},
              "ev-1": {"arquivo": "ev-1.jpg", "url": "https://e.com/e.jpg", "bytes": 1}}
    imgs = [{"id": 1, "lugar_fonte": "osm", "lugar_fonte_id": "1", "fonte": "site", "url": "https://b.com/b.jpg", "creditos_url": "https://b.com", "status": "aprovada"},
            {"id": 2, "lugar_fonte": "osm", "lugar_fonte_id": "4", "fonte": "site", "url": "https://a.com/a.jpg", "creditos_url": "https://a.com", "status": "aprovada"},
            {"id": 3, "lugar_fonte": "osm", "lugar_fonte_id": "2", "fonte": "site", "url": "https://c.com/c.jpg", "status": "rejeitada"},
            {"id": 4, "lugar_fonte": "osm", "lugar_fonte_id": "3", "fonte": "commons", "url": "https://d.com/d.jpg", "status": "aprovada"}]
    descartadas = {}
    cont = CF.reavaliar(indice, imgs, descartadas, LUG, pasta=str(pasta), hoje="2026-12-09")
    assert indice["1"]["url"] == "https://b.com/b.jpg" and (pasta / "1.jpg").read_bytes() == foto_b
    assert indice["2"]["url"] == "https://a.com/a.jpg" and (pasta / "2.jpg").read_bytes() == foto_a
    assert "3" not in indice and not (pasta / "3.jpg").exists()
    assert "4" not in indice and not (pasta / "4.jpg").exists() and "https://d.com/d.jpg" in descartadas
    assert "ev-1" in indice                                     # cartaz de evento não passa pelo filtro
    assert cont["realinhadas"] == 2 and cont["sem_aprovacao"] == 1 and cont["arte_ou_logotipo"] == 1
    assert CF.reavaliar(indice, imgs, descartadas, LUG, pasta=str(pasta))["realinhadas"] == 0     # idempotente


def test_reavaliar_tira_foto_de_rede_e_endereco_de_logo(tmp_path):
    pasta = tmp_path / "fotos"
    pasta.mkdir()
    for i in "123":
        (pasta / f"{i}.jpg").write_bytes(_jpg(_foto(semente=20 + int(i))))
    indice = {i: {"arquivo": f"{i}.jpg", "url": f"https://x{i}.com/{'logo' if i == '3' else 'foto'}.jpg", "bytes": 1} for i in "123"}
    imgs = [{"id": 1, "lugar_fonte": "osm", "lugar_fonte_id": "2", "fonte": "site", "url": "https://x1.com/foto.jpg", "creditos_url": "https://subway.com/a", "status": "aprovada"},
            {"id": 2, "lugar_fonte": "osm", "lugar_fonte_id": "3", "fonte": "site", "url": "https://x2.com/foto.jpg", "creditos_url": "https://www.subway.com/b", "status": "aprovada"},
            {"id": 3, "lugar_fonte": "osm", "lugar_fonte_id": "4", "fonte": "site", "url": "https://x3.com/logo.jpg", "creditos_url": "https://roma.com", "status": "aprovada"}]
    descartadas = {}
    cont = CF.reavaliar(indice, imgs, descartadas, LUG, pasta=str(pasta), hoje="2026-12-09")
    assert indice == {} and cont["endereco_ou_rede"] == 3
    assert descartadas["https://x1.com/foto.jpg"]["motivo"].startswith("site de rede (2 unidades)")
    assert descartadas["https://x3.com/logo.jpg"]["motivo"] == "endereço de logotipo/ícone"


def test_exportador_ignora_miniatura_de_outra_url_e_descartada(tmp_path):
    d = tmp_path / "data"
    (d / "fotos").mkdir(parents=True)
    (d / "imagens.json").write_text(json.dumps([
        {"id": 1, "lugar_fonte": "osm", "lugar_fonte_id": "a", "url": "https://a.com/1.jpg", "status": "aprovada"},
        {"id": 2, "lugar_fonte": "osm", "lugar_fonte_id": "b", "url": "https://b.com/2.jpg", "status": "aprovada"},
        {"id": 3, "lugar_fonte": "osm", "lugar_fonte_id": "c", "url": "http://c.com/3.jpg", "status": "aprovada"}]))
    (d / "fotos" / "indice.json").write_text(json.dumps({"1": {"arquivo": "1.jpg", "url": "https://outra.com/x.jpg"},
                                                         "2": {"arquivo": "2.jpg", "url": "https://b.com/2.jpg"},
                                                         "3": {"arquivo": "3.jpg", "url": "https://c.com/3.jpg"}}))
    (d / "fotos" / "descartadas.json").write_text(json.dumps({"https://b.com/2.jpg": {"motivo": "logotipo", "em": "2026-12-09"}}))
    assert E.carregar_fotos_reais(d) == {("osm", "c"): "3.jpg"}


# ---------- fontes novas (offline) ----------
PAGINA = """<html><head><title>Cantina Roma | Massas desde 1970</title>
<meta property="og:image" content="/wp-content/uploads/cropped-logo.png">
<meta property="og:image" content="//cdn.roma.com/fotos/salao.jpg">
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"Organization","image":"https://roma.com/org.jpg"},
{"@type":"Restaurant","name":"Cantina Roma","image":["https://roma.com/fotos/fachada.jpg",{"url":"https://roma.com/fotos/prato.jpg"}]}]}</script>
<meta name="twitter:image" content="https://roma.com/fotos/salao2.jpg"></head>
<body><img src="/img/galeria-ambiente.jpg" alt="nosso ambiente"><img src="/img/icon-whats.png"></body></html>"""
IPTV = "<html><head><title>Teste IPTV grátis por 6 horas</title><meta property='og:image' content='https://roma.com/iptv.jpg'></head></html>"


def test_candidatas_e_nome_da_pagina():
    c = imagens.candidatas(PAGINA, "https://roma.com/", maximo=10)
    assert c == ["https://cdn.roma.com/fotos/salao.jpg", "https://roma.com/fotos/fachada.jpg", "https://roma.com/fotos/prato.jpg",
                 "https://roma.com/fotos/salao2.jpg", "https://roma.com/img/galeria-ambiente.jpg"]
    assert len(imagens.candidatas(PAGINA, "https://roma.com/")) == 3
    assert imagens.nome_confere(PAGINA, "Cantina Roma") and imagens.nome_confere(PAGINA, "Roma")
    assert not imagens.nome_confere(IPTV, "Cantina Roma")          # site sequestrado mantém o domínio, mas não o nome
    assert imagens.nome_confere(IPTV, "")                           # sem nome cadastrado não há o que conferir
    assert imagens.og_image('<meta property="og:image" content="/img/capa.jpg">', "https://site.com/x") == "https://site.com/img/capa.jpg"


def _cliente(rotas):
    def h(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        for teste, resp in rotas:
            if teste(req):
                return resp(req) if callable(resp) else resp
        return httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(h), follow_redirects=True)


def test_coletar_sites_aprova_so_quando_o_nome_confere(monkeypatch):
    monkeypatch.setattr(imagens.time, "sleep", lambda s: None)
    monkeypatch.setattr(imagens, "_status_site", lambda: "aprovada")
    cli = _cliente([(lambda r: r.url.host == "roma.com", httpx.Response(200, text=PAGINA)),
                    (lambda r: r.url.host == "sequestrado.com", httpx.Response(200, text=IPTV))])
    regs, st = imagens.coletar_sites([{"fonte": "osm", "fonte_id": "4", "nome": "Cantina Roma", "site": "roma.com"},
                                      {"fonte": "osm", "fonte_id": "9", "nome": "Bar Lua", "site": "https://sequestrado.com"}], client=cli)
    por = {}
    for r in regs:
        por.setdefault(r["lugar_fonte_id"], []).append(r)
    assert [r["status"] for r in por["4"]] == ["aprovada"] * 3 and por["4"][0]["url"] == "https://cdn.roma.com/fotos/salao.jpg"
    assert [r["status"] for r in por["9"]] == ["pendente"] and st["nome_nao_confere"] == 1


def test_alvos_sites_junta_omnidata_e_tira_rede_e_agregador(tmp_path):
    om = tmp_path / "omnidata"
    om.mkdir()
    (om / "sites_descobertos.json").write_text(json.dumps({"lugares": {
        "osm:4": {"url": "https://roma.com", "status": "oficial"},
        "osm:5": {"url": "https://lua.com", "status": "provavel"},
        "osm:6": {"url": "https://mcdonalds.com.br", "status": "rede"},
        "osm:7": {"url": "https://mcdonalds.com.br", "status": "provavel"},
        "osm:8": {"url": "https://x.com", "status": "nao_encontrado"}}}))
    (om / "enriquecimento.json").write_text(json.dumps({"sites": {
        "osm:1": {"url": "https://guia.com/bar-do-ze", "status": "agregador"},
        "osm:9": {"url": "https://sol.com", "status": "oficial"}}}))
    lug = [{"fonte": "osm", "fonte_id": str(i), "nome": f"Lugar {i}", "lat": -23.5 - i / 100, "lon": -46.6, "site": s}
           for i, s in ((1, "https://guia.com/bar-do-ze"), (2, "https://subway.com"), (3, "https://subway.com/b"), (4, ""), (5, ""), (6, ""),
                        (7, ""), (8, ""), (9, ""), (10, "https://dez.com"))]
    alvos, cont = imagens.alvos_sites(lug, omnidata=str(om), com_imagem={("osm", "10")})
    assert [(a["fonte_id"], a["origem"]) for a in alvos] == [("4", "omnidata_oficial"), ("5", "omnidata_provavel"), ("9", "omnidata_oficial"),
                                                             ("10", "cadastro")]
    assert cont["descartados_omnidata"] == 1 and cont["rede"] == 3


def _commons_info(req):
    tits = req.url.params.get("titles", "").split("|")
    pages = {str(n): {"title": t, "imageinfo": [{"url": f"https://upload.wikimedia.org/{n}.jpg", "thumburl": "", "width": 800, "height": 600,
                                                    "descriptionurl": f"https://commons.wikimedia.org/wiki/{t}",
                                                    "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"}, "Artist": {"value": "Ana"}}}]}
             for n, t in enumerate(tits)}
    return httpx.Response(200, json={"query": {"pages": pages}})


def test_coletar_wikidata_dos_itens_casados(tmp_path, monkeypatch):
    monkeypatch.setattr(imagens.time, "sleep", lambda s: None)
    w = tmp_path / "wikidata.json"
    w.write_text(json.dumps({"casados": {"Q1": "osm:node/1", "Q2": "receita:abc"}}))
    cli = _cliente([(lambda r: "wikidata.org" in r.url.host, httpx.Response(200, json={"entities": {
                        "Q1": {"claims": {"P18": [{"mainsnak": {"datavalue": {"value": "Bar A.jpg"}}}]}}, "Q2": {"claims": {}}}})),
                    (lambda r: "commons" in r.url.host, _commons_info)])
    r = imagens.coletar_wikidata(client=cli, caminho=str(w))
    assert len(r) == 1 and r[0]["lugar_fonte"] == "osm" and r[0]["lugar_fonte_id"] == "node/1" and r[0]["status"] == "aprovada"


def test_commons_por_proximidade_exige_nome_e_distancia(monkeypatch):
    monkeypatch.setattr(imagens.time, "sleep", lambda s: None)
    lug = [{"fonte": "osm", "fonte_id": "1", "nome": "Bar Brahma", "lat": -23.54420, "lon": -46.64270},
           {"fonte": "osm", "fonte_id": "2", "nome": "Padaria Bella Paulista", "lat": -23.55800, "lon": -46.66000},
           {"fonte": "osm", "fonte_id": "3", "nome": "Cantina Roma", "lat": -23.55000, "lon": -46.63000}]
    geo = {"query": {"geosearch": [
        {"title": "File:Bar Brahma - São Paulo 2015.jpg", "lat": -23.54425, "lon": -46.64275},        # nome inteiro, ~8 m: forte
        {"title": "File:Fachada Bella 2019.jpg", "lat": -23.55810, "lon": -46.66010},                 # 1 palavra, ~15 m: fraco
        {"title": "File:Cantina Roma.jpg", "lat": -23.56000, "lon": -46.63000},                       # nome certo, ~1,1 km: fora
        {"title": "File:Avenida Paulista.jpg", "lat": -23.55800, "lon": -46.66000}]}}                 # palavra genérica: nada
    cli = _cliente([(lambda r: r.url.params.get("list") == "geosearch", httpx.Response(200, json=geo)),
                    (lambda r: r.url.params.get("prop") == "imageinfo", _commons_info)])
    r = imagens.coletar_commons_geo(lug, client=cli)
    por = {x["lugar_fonte_id"]: x for x in r}
    assert set(por) == {"1", "2"}
    assert por["1"]["status"] == "aprovada" and por["2"]["status"] == "pendente"


def test_script_de_privacidade_faz_a_mesma_conta_que_app_cnpj():
    import scripts.verificar_privacidade as V
    rnd = random.Random(7)                              # números gerados na hora: nenhum CNPJ de verdade no repositório
    amostra = ["".join(str(rnd.randrange(10)) for _ in range(14)) for _ in range(5000)] + ["20260710150054", "11111111111111"]
    assert all(V.contem_cnpj(x) == contem_cnpj(x) for x in amostra)
    assert any(contem_cnpj(x) for x in amostra)        # a amostra tem números que fecham os dígitos verificadores


def test_faixas_de_progresso_somam_100():
    import coletar_imagens as CI
    fx = CI.faixas(CI.FONTES)
    assert fx["commons"][0] == 0 and fx["commons_geo"][1] == 100
    assert CI.faixas(["site"]) == {"site": (0, 100)}


def test_descarte_manual_tira_a_miniatura_e_registra_a_url(tmp_path):
    """Revisão humana / pedido de remoção: a miniatura sai do índice e do disco e a URL entra em descartadas.json (o bot não rebaixa)."""
    (tmp_path / "7.jpg").write_bytes(b"x")
    (tmp_path / "8.jpg").write_bytes(b"y")
    indice = {"7": {"arquivo": "7.jpg", "url": "https://exemplo.test/a.jpg", "bytes": 1},
              "8": {"arquivo": "8.jpg", "url": "https://exemplo.test/b.jpg", "bytes": 1}}
    (tmp_path / "indice.json").write_text(json.dumps(indice), encoding="utf-8")
    r = CF.descartar_manual(["7", "99"], "revisão humana: logotipo", pasta=str(tmp_path), hoje="2026-12-23")
    assert r == {"7": "descartada", "99": "não está no índice"}
    assert not (tmp_path / "7.jpg").exists() and (tmp_path / "8.jpg").exists()
    assert list(json.loads((tmp_path / "indice.json").read_text(encoding="utf-8"))) == ["8"]
    desc = json.loads((tmp_path / "descartadas.json").read_text(encoding="utf-8"))
    assert desc == {CF.url_norm("https://exemplo.test/a.jpg"): {"motivo": "revisão humana: logotipo", "em": "2026-12-23"}}
    try:
        CF.descartar_manual(["8"], "  ", pasta=str(tmp_path))
        raise AssertionError("aceitou descarte sem motivo")
    except ValueError:
        pass
