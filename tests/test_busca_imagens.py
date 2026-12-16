"""Robô de pesquisa de imagens (app/sources/busca_imagens.py) com HTTP simulado: nenhuma chamada sai para a internet."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest

from app.sources import busca_imagens as B

LUGAR = {"fonte": "osm", "fonte_id": "node/1", "nome": "Bar Brahma", "lat": -23.54, "lon": -46.64, "bairro": "República"}


def cliente(rotas):
    """rotas: função(request) -> httpx.Response."""
    return httpx.Client(transport=httpx.MockTransport(rotas))


def pagina_commons(titulo, descricao="", licenca="CC BY-SA 4.0", mime="image/jpeg", url="https://upload.wikimedia.org/a.jpg"):
    return {"title": titulo, "imageinfo": [{"url": url, "thumburl": url + "?w=1280", "width": 3000, "height": 2000, "mime": mime,
                                            "descriptionurl": "https://commons.wikimedia.org/wiki/" + titulo,
                                            "extmetadata": {"ImageDescription": {"value": descricao}, "LicenseShortName": {"value": licenca},
                                                            "Artist": {"value": "<a href='x'>Fulano</a>"}}}]}


def test_palavras_e_casa_nome():
    assert B.palavras("Bar do Zé") == []                       # só palavras genéricas/curtas: não dá para identificar
    assert B.palavras("Restaurante Família Mancini") == ["familia", "mancini"]
    assert B.casa_nome("Bar Brahma", "Fachada do bar Brahma, Sao Paulo")
    assert not B.casa_nome("Bar Brahma", "Bar Brahman")
    assert not B.casa_nome("Bar do Zé", "Bar do Zé em São Paulo")


def test_commons_aprova_foto_perto_com_o_nome_e_licenca_livre():
    pedidos = []

    def rotas(req):
        pedidos.append(req)
        return httpx.Response(200, json={"query": {"pages": {
            "1": pagina_commons("File:Bar Brahma fachada.jpg"),
            "2": pagina_commons("File:Esquina.jpg", descricao="Vista da esquina com o Bar Brahma", licenca="All rights reserved", url="https://u/b.jpg"),
            "3": pagina_commons("File:Predio vizinho.jpg", url="https://u/c.jpg"),
            "4": pagina_commons("File:Bar Brahma logo.svg", mime="image/svg+xml", url="https://u/d.svg")}}})

    regs = B.commons_perto(LUGAR, cliente(rotas))
    q = dict(pedidos[0].url.params)
    assert q["generator"] == "geosearch" and q["ggsradius"] == str(B.RAIO_M) and q["ggscoord"] == "-23.54|-46.64"
    st = {r["url"]: r["status"] for r in regs}
    assert st == {"https://upload.wikimedia.org/a.jpg": "aprovada", "https://u/b.jpg": "pendente"}
    assert all(r["fonte"] == "busca_commons" and r["autor"] == "Fulano" for r in regs)


def resultado_ov(titulo, tags=(), url="https://live.staticflickr.com/1.jpg", licenca="by", versao="2.0"):
    return {"url": url, "title": titulo, "tags": [{"name": t} for t in tags], "thumbnail": url + "?t", "width": 1600, "height": 1200,
            "license": licenca, "license_version": versao, "creator": "Beltrano", "foreign_landing_url": "https://flickr.com/p/1"}


def test_openverse_aprova_so_com_sao_paulo_ou_bairro_no_texto():
    pedidos = []

    def rotas(req):
        pedidos.append(req)
        return httpx.Response(200, json={"results": [
            resultado_ov("Bar Brahma - São Paulo"),
            resultado_ov("Bar Brahma", tags=["república", "centro"], url="https://x/2.jpg"),
            resultado_ov("Bar Brahma", url="https://x/3.jpg", licenca="cc0", versao="1.0"),
            resultado_ov("Outro bar em São Paulo", url="https://x/4.jpg"),
            resultado_ov("Bar Brahma São Paulo", url="http://x/5.jpg")]})

    regs = B.openverse(LUGAR, cliente(rotas))
    q = dict(pedidos[0].url.params)
    assert q["license_type"] == "commercial" and q["category"] == "photograph" and q["q"] == "Bar Brahma São Paulo"
    st = {r["url"]: (r["status"], r["licenca"]) for r in regs}
    assert st == {"https://live.staticflickr.com/1.jpg": ("aprovada", "CC BY 2.0"), "https://x/2.jpg": ("aprovada", "CC BY 2.0"),
                  "https://x/3.jpg": ("pendente", "CC0")}


def test_openverse_429_para_a_fonte_e_a_rodada_segue_com_o_commons():
    ov = cliente(lambda req: httpx.Response(429))
    wiki = cliente(lambda req: httpx.Response(200, json={"query": {"pages": {"1": pagina_commons("File:Bar Brahma.jpg")}}}))
    lugares = [LUGAR, {**LUGAR, "fonte_id": "node/2", "nome": "Bar Brahma Filial Norte"}]
    regs, st, feitos = B.pesquisar_lugares(lugares, limite=10, pausa=0, cliente_wiki=wiki, cliente_ov=ov)
    assert st["openverse_parou"] and st["pesquisados"] == 2 and st["com_foto_nova"] == 1
    assert feitos == [("osm", "node/1"), ("osm", "node/2")]
    assert [r["lugar_fonte_id"] for r in regs] == ["node/1"]


def test_falha_de_rede_conta_e_nao_derruba_a_rodada():
    def cai(req):
        raise httpx.ConnectError("sem rede", request=req)
    regs, st, feitos = B.pesquisar_lugares([LUGAR], limite=5, pausa=0, cliente_wiki=cliente(cai), cliente_ov=cliente(cai))
    assert regs == [] and st["falhas"] == 2 and feitos == [("osm", "node/1")]


def test_melhores_prefere_aprovada_e_maior_sem_repetir():
    c = [{"url": "a", "status": "pendente", "largura": 4000, "altura": 3000},
         {"url": "b", "status": "aprovada", "largura": 800, "altura": 600},
         {"url": "b", "status": "aprovada", "largura": 800, "altura": 600},
         {"url": "c", "status": "aprovada", "largura": 2000, "altura": 1500}]
    assert [x["url"] for x in B.melhores(c)] == ["c", "b", "a"]


def test_fila_pula_quem_ja_tem_foto_foi_pesquisado_ou_nao_se_identifica():
    base = {"lat": -23.5, "lon": -46.6}
    ls = [{"fonte": "receita", "fonte_id": "r1", "nome": "Cantina Mancini", "site": "x", "telefone": "1", **base},
          {"fonte": "osm", "fonte_id": "n1", "nome": "Padaria Bella Paulista", **base},
          {"fonte": "osm", "fonte_id": "n2", "nome": "Bar Veloso", "site": "x", **base},
          {"fonte": "osm", "fonte_id": "n3", "nome": "Bar do Zé", **base},
          {"fonte": "osm", "fonte_id": "n4", "nome": "Sem Coordenada", "lat": None, "lon": None},
          {"fonte": "osm", "fonte_id": "n5", "nome": "Já Tem Foto", **base},
          {"fonte": "osm", "fonte_id": "n6", "nome": "Pesquisado Ontem", **base},
          {"fonte": "osm", "fonte_id": "n7", "nome": "Fechado Definitivo", "extra": {"ativo": False}, **base}]
    f = B.fila(ls, com_foto={("osm", "n5")}, recentes={("osm", "n6")})
    assert [l["fonte_id"] for l in f] == ["n2", "n1", "r1"]          # OSM primeiro, os mais completos antes


def evento(**kw):
    agora = datetime.now(timezone.utc)
    return SimpleNamespace(**{"titulo": "Show", "imagem_url": "", "inicio": agora + timedelta(days=3), "status": "agendado",
                              "url_oficial": "https://evento.com.br/show", "url": "", "ingresso_url": "", "extra": {}, **kw})


def test_capa_de_eventos_usa_og_image_da_pagina_oficial(monkeypatch):
    monkeypatch.setattr(B, "_status_site", lambda: "aprovada")

    def rotas(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /privado\n")
        if req.url.path == "/show":
            return httpx.Response(200, text='<html><head><meta property="og:image" content="/capa.jpg"></head></html>')
        if req.url.path == "/http":
            return httpx.Response(200, text='<meta property="og:image" content="http://insegura.com/c.jpg">')
        return httpx.Response(404)

    e_ok = evento()
    e_passado = evento(inicio=datetime.now(timezone.utc) - timedelta(days=1))
    e_tem = evento(imagem_url="https://ja.tem/img.jpg")
    e_robots = evento(url_oficial="https://evento.com.br/privado/x")
    e_http = evento(url_oficial="https://evento.com.br/http")
    e_cancelado = evento(status="cancelado")
    st = B.capa_de_eventos([e_ok, e_passado, e_tem, e_robots, e_http, e_cancelado], client=cliente(rotas), pausa=0)
    assert e_ok.imagem_url == "https://evento.com.br/capa.jpg" and e_ok.extra["imagem_origem"]["fonte"] == "pagina_do_evento"
    assert e_passado.imagem_url == "" and e_robots.imagem_url == "" and e_http.imagem_url == "" and e_cancelado.imagem_url == ""
    assert e_tem.imagem_url == "https://ja.tem/img.jpg"
    assert st["sem_imagem"] == 3 and st["achadas"] == 1 and st["bloqueados_robots"] == 1


def test_capa_de_eventos_respeita_a_politica(monkeypatch):
    monkeypatch.setattr(B, "_status_site", lambda: "pendente")
    e = evento()
    st = B.capa_de_eventos([e], client=cliente(lambda r: pytest.fail("não devia acessar a rede")), pausa=0)
    assert st["politica"] == "pendente" and e.imagem_url == ""


def test_fila_do_cli_esquece_pesquisas_antigas(tmp_path, monkeypatch):
    import coletar_busca_imagens as C
    monkeypatch.setattr(C, "FILA", str(tmp_path / "busca.json"))
    hoje = date(2026, 12, 16)
    C.gravar_fila({"osm:node/1": {"em": "2026-12-10", "fotos": 0}, "osm:node/2": {"em": "2026-10-01", "fotos": 0}})
    assert list(C.ler_fila(hoje)) == ["osm:node/1"]
