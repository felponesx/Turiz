"""Bot de fotos do ambiente (app/sources/galerias.py): offline, com site simulado."""
import httpx

from app.sources import galerias as G

INICIO = """<html><body><header><img src="/img/logo.png" alt="Logo"></header>
<h1>Cantina Nonna Lia</h1><a href="/galeria">Galeria</a> <a href="/sobre">Sobre nós</a> <a href="https://instagram.com/nonna">Insta</a>
<section style="background-image:url('/img/fachada.jpg')"></section>
<a href="https://wa.me/5511"><img src="/img/whatsapp.png"></a><img src="/img/icone-wifi.svg"></body></html>"""
GALERIA = """<html><body><h1>Nosso espaço</h1>
<img src="/up/salao-300x200.jpg" srcset="/up/salao-300x200.jpg 300w, /up/salao-1024x683.jpg 1024w" alt="Salão">
<img data-src="/up/varanda.jpg" width="1200" height="800" alt="Varanda">
<img src="/up/mini.jpg" width="120" height="90">
<img src="/up/banner-promo-texto.jpg"><img src="/up/selo-tripadvisor.png"></body></html>"""


def _cliente(paginas, robots="User-agent: *\nAllow: /"):
    def h(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        corpo = paginas.get(req.url.path)
        return httpx.Response(200, text=corpo, headers={"content-type": "text/html"}) if corpo else httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(h), follow_redirects=True)


def test_fotos_da_pagina_pega_a_maior_e_descarta_logo_icone_e_miniatura():
    f = G.fotos_da_pagina(GALERIA, "https://nonnalia.com.br/galeria")
    assert f == ["https://nonnalia.com.br/up/salao-1024x683.jpg", "https://nonnalia.com.br/up/varanda.jpg"]
    f2 = G.fotos_da_pagina(INICIO, "https://nonnalia.com.br/")
    assert f2 == ["https://nonnalia.com.br/img/fachada.jpg"]          # logo do cabeçalho, WhatsApp e ícone SVG ficam de fora


def test_links_galeria_so_do_mesmo_site_e_na_ordem_de_prioridade():
    assert G.links_galeria(INICIO, "https://nonnalia.com.br/") == ["https://nonnalia.com.br/galeria", "https://nonnalia.com.br/sobre"]


def test_coletar_visita_galeria_e_marca_rede():
    c = _cliente({"/": INICIO, "/galeria": GALERIA, "/sobre": "<p>Nonna Lia desde 1990</p>"})
    lugares = [{"fonte": "osm", "fonte_id": "node/1", "site": "https://nonnalia.com.br/", "nome": "Cantina Nonna Lia"}]
    regs, st = G.coletar(lugares, client=c, pausa=0)
    assert [r["url"] for r in regs] == ["https://nonnalia.com.br/up/salao-1024x683.jpg", "https://nonnalia.com.br/up/varanda.jpg",
                                        "https://nonnalia.com.br/img/fachada.jpg"]
    assert regs[0]["fonte"] == "galeria" and regs[0]["creditos_url"] == "https://nonnalia.com.br/galeria"
    assert "do lugar" in regs[0]["licenca"] and st["sites_com_fotos"] == 1
    # mesmo site em duas unidades: uma visita só, as duas recebem as fotos com a licença "da rede"
    c2 = _cliente({"/": INICIO, "/galeria": GALERIA, "/sobre": "<p>x</p>"})
    duas = lugares + [{"fonte": "osm", "fonte_id": "node/2", "site": "nonnalia.com.br", "nome": "Cantina Nonna Lia"}]
    regs2, st2 = G.coletar(duas, client=c2, pausa=0)
    assert st2["sites_visitados"] == 1 and {r["lugar_fonte_id"] for r in regs2} == {"node/1", "node/2"}
    assert all("da rede" in r["licenca"] for r in regs2)


def test_respeita_robots_e_nome_que_nao_confere():
    c = _cliente({"/": INICIO, "/galeria": GALERIA}, robots="User-agent: *\nDisallow: /galeria")
    regs, st = G.coletar([{"fonte": "osm", "fonte_id": "node/1", "site": "https://nonnalia.com.br/", "nome": "Cantina Nonna Lia"}],
                         client=c, pausa=0)
    assert [r["url"] for r in regs] == ["https://nonnalia.com.br/img/fachada.jpg"] and st["paginas_bloqueadas_robots"] == 1
    c2 = _cliente({"/": INICIO, "/galeria": GALERIA})
    regs2, st2 = G.coletar([{"fonte": "osm", "fonte_id": "node/9", "site": "https://nonnalia.com.br/", "nome": "Pastelaria Yoshimura"}],
                           client=c2, pausa=0)
    assert regs2 == [] and st2["nome_nao_confere"] == 1
    c3 = _cliente({"/": INICIO}, robots="User-agent: *\nDisallow: /")
    regs3, st3 = G.coletar([{"fonte": "osm", "fonte_id": "node/1", "site": "https://nonnalia.com.br/", "nome": "Cantina Nonna Lia"}],
                           client=c3, pausa=0)
    assert regs3 == [] and st3["robots"] == 1
