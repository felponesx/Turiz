"""Conector da Prefeitura. Páginas SIMULADAS no formato do site; não validam o site real."""
from datetime import datetime, timezone

import httpx

from app.eventos.bruto import EventoBruto
from app.eventos.conectores import REGISTRO
from app.eventos.conectores import prefeitura as P
from app.eventos.conectores.base import Contexto, Estatisticas, Requisitor

URL = P.BASE + "/web/cultura/w/programacao-cultural-da-biblioteca-simulada-janeiro"


def pag(corpo, titulo="Programação Simulada"):
    return f'<p>Segunda-feira, 21 de Dezembro de 2026 | Horário: 10:00</p><p class="psp-news-title">{titulo}</p><div class="psp-news-text">{corpo}</div>'


BIBLIOTECA = pag("<p><strong>Peça Simulada</strong> - com Grupo<br>Dia 08/01/2027<br>Teatro.</p>"
                 "<p><strong>Jogos Simulados</strong><br>16 de janeiro, das 11h às 17h (sábado)<br>Encontro gratuito.</p>"
                 "<p><strong>Passinho</strong><br>Segundas às 15h</p>"
                 "<p><strong>Serviço:</strong></p><p>Biblioteca Pública Municipal Simulada<br>Endereço: Rua Um, 1 - Centro<br>CEP - 01000-000</p>")
NOTICIA = pag("<p><b>Serviço – Festa Simulada<br>Quando:</b> 31 de dezembro de 2026<br><b>Local:</b> Avenida Paulista, altura do 100<br>"
              "<b>Entrada:</b> gratuita<br><b>Programação:</b></p><p>8h – Abertura<br>13h – Outra</p>")


def test_biblioteca_so_o_que_tem_data():
    a, b = P.extrair(URL, BIBLIOTECA)
    assert a.titulo == "Peça Simulada" and a.data_incerta and a.gratuito is None
    assert a.local.nome.endswith("Simulada") and a.local.endereco.startswith("Rua Um") and a.local.cep == "01000-000"
    assert b.titulo == "Jogos Simulados" and (b.inicio.hour, b.fim.hour) == (11, 17) and b.inicio.year == 2027 and b.gratuito


def test_noticia_com_ficha_de_servico():
    (e,) = P.extrair(P.BASE + "/web/cultura/w/festa", NOTICIA)
    assert e.titulo == "Festa Simulada" and e.inicio.hour == 8 and e.gratuito and e.local.nome == "Avenida Paulista"


def test_periodo_e_pagina_sem_ficha_sao_ignorados():
    assert P.extrair(URL, NOTICIA.replace("31 de dezembro de 2026", "24 e 25 de dezembro de 2026, 26 de dezembro de 2026")) == []
    assert P.extrair(URL, pag("<p>Só um texto de notícia sem ficha.</p>")) == []


def test_conector_segue_links_e_respeita_robots():
    def resposta(req):
        p = req.url.path
        if p == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /privado")
        if p == "/web/cultura":
            return httpx.Response(200, text=f'<a href="{URL}">ler</a><a href="/web/cultura/w/concursos">x</a>')
        return httpx.Response(200, text=BIBLIOTECA) if p.endswith("simulada-janeiro") else httpx.Response(404)
    st = Estatisticas()
    ctx = Contexto(slug="prefeitura-sp", config={"pausa": 0}, stats=st, agora=datetime(2026, 12, 26, tzinfo=timezone.utc),
                   requisitor=Requisitor(client=httpx.Client(transport=httpx.MockTransport(resposta)), intervalo=0, stats=st))
    assert [e.titulo for e in REGISTRO["prefeitura_sp"]().coletar(ctx)] == ["Peça Simulada", "Jogos Simulados"]


def test_coordenada_so_dentro_da_regiao():
    def resposta(req):
        lat = "-23.53" if "Jaricunas" in req.url.params["q"] else "-3.0"
        return httpx.Response(200, json=[{"lat": lat, "lon": "-46.70"}])
    st = Estatisticas()
    ctx = Contexto(slug="p", config={"pausa_geo": 0}, stats=st, requisitor=Requisitor(client=httpx.Client(transport=httpx.MockTransport(resposta)), intervalo=0, stats=st))
    dentro = P.LocalBruto(nome="B", endereco="Rua Jaricunas, 458 - Vila Romana")
    fora = P.LocalBruto(nome="Avenida Paulista", endereco="altura do número 2.355, perto do metrô")
    P.geocodificar(ctx, dentro, {})
    P.geocodificar(ctx, fora, {})
    assert (dentro.lat, dentro.lon) == (-23.53, -46.70) and fora.lat is None
    assert P.consulta_endereco(fora) == "Avenida Paulista 2355, São Paulo, Brasil"


def test_recusa_em_pagina_ligada_nao_perde_o_resto(monkeypatch):
    monkeypatch.setattr(P.sites, "permitido", lambda u, c: True)
    pedidos = []
    def resposta(req):
        caminho = req.url.path
        pedidos.append(caminho)
        if caminho == "/web/cultura":
            return httpx.Response(200, text='<a href="/web/cultura/w/show-gratuito-a">a</a><a href="/web/cultura/w/show-gratuito-b">b</a>')
        if caminho.endswith("-a"):
            return httpx.Response(403)
        if caminho.endswith("-b"):
            return httpx.Response(200, text="ok")
        return httpx.Response(404)
    monkeypatch.setattr(P, "extrair", lambda u, h: [EventoBruto(fonte="prefeitura-sp", fonte_id=u, titulo="x", url=u, inicio=datetime(2099, 1, 1, tzinfo=timezone.utc))] if u.endswith("-b") else [])
    st = Estatisticas()
    ctx = Contexto(slug="p", config={"pausa": 0, "meses": 1}, stats=st, requisitor=Requisitor(client=httpx.Client(transport=httpx.MockTransport(resposta)), intervalo=0, stats=st))
    assert [e.titulo for e in P.PrefeituraSP().coletar(ctx)] == ["x"]
    assert sum(c.endswith("-a") for c in pedidos) == 1
