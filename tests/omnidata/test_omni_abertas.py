"""OMNIDATA — fontes próprias sem chave de API: descoberta de sites oficiais, Wikidata, vídeos por RSS e IA local.
Nenhuma rede real: DNS e páginas são simulados."""
import json
from datetime import datetime, timezone

import httpx

from omnidata import arquivos
from omnidata import descoberta_sites as ds
from omnidata.rede import Bloqueado

AGORA = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def _dados(tmp_path, lugares, **extras):
    d = tmp_path / "data"
    d.mkdir()
    (d / "lugares.json").write_text(json.dumps(lugares), encoding="utf-8")
    for nome, obj in extras.items():
        (d / nome).parent.mkdir(parents=True, exist_ok=True)
        (d / nome).write_text(json.dumps(obj), encoding="utf-8")
    return str(d)


class Resp:
    def __init__(self, html, url, status=200):
        self.status_code, self.text = status, html
        self.headers = {"content-type": "text/html; charset=utf-8"}
        self.request = httpx.Request("GET", url)


class Cli:
    def __init__(self, paginas):
        self.paginas, self.pedidos = paginas, []

    def get(self, url, dominios=None):
        self.pedidos.append(url)
        p = self.paginas.get(url.rstrip("/"))
        if p is None:
            raise Bloqueado("não resolveu o host: gaierror")
        if isinstance(p, tuple):                    # (html, url final depois de redirecionar)
            return Resp(p[0], p[1])
        return Resp(p, url)

    def fechar(self):
        pass


def resolver_de(existem):
    def r(host, porta, proto=0):
        if host in existem:
            return [(2, 1, 6, "", ("200.147.1.1", porta))]
        raise OSError("gaierror")
    return r


L_CORDA = {"id": 1, "fonte": "receita", "fonte_id": "r1", "nome": "Restaurante Feijão de Corda", "tipo": "restaurante", "endereco": "Rua Augusta, 1500",
           "cep": "01304-001", "bairro": "Consolacao", "telefone": "", "site": "", "lat": -23.555, "lon": -46.66}
L_OUTRO = {"id": 2, "fonte": "receita", "fonte_id": "r2", "nome": "Senzala Restaurante", "tipo": "restaurante", "endereco": "Rua Tabapua, 300", "cep": "04533-000",
           "bairro": "Itaim Bibi", "telefone": "", "site": "", "lat": -23.58, "lon": -46.67}
L_COM_SITE = {"id": 3, "fonte": "osm", "fonte_id": "n/3", "nome": "Cantina Bella Napoli", "tipo": "restaurante", "endereco": "", "cep": "", "site": "https://bellanapoli.com.br",
              "lat": -23.5, "lon": -46.6}
L_GENERICO = {"id": 4, "fonte": "receita", "fonte_id": "r4", "nome": "Bar do Zé", "tipo": "bar", "endereco": "Rua X, 10", "cep": "01000-000", "site": "", "lat": -23.5, "lon": -46.6}

OFICIAL = """<html><head><title>Feijão de Corda | Comida nordestina</title>
<script type="application/ld+json">{"@type":"Restaurant","name":"Feijão de Corda","servesCuisine":"Nordestina",
"openingHoursSpecification":[{"dayOfWeek":["Tuesday","Wednesday"],"opens":"12:00","closes":"23:00"}]}</script></head>
<body><h1>Feijão de Corda</h1><p>Rua Augusta, 1500 - Consolação - CEP 01304-001</p>
<a href="tel:+551133334444">Ligue</a> <a href="https://www.instagram.com/feijaodecordasp/">Instagram</a>
<a href="https://www.facebook.com/sharer/sharer.php?u=x">compartilhar</a></body></html>"""
HOMONIMO = """<html><head><title>Senzala Restaurante - Rio de Janeiro</title></head><body><h1>Senzala Restaurante</h1>
<p>Av. Atlântica, 300 - Copacabana - CEP 22010-000</p><a href="/contato">Contato</a></body></html>"""
CONTATO_RJ = "<html><body>Fale conosco: Av. Atlântica, 300, Rio de Janeiro, (21) 2222-1111</body></html>"
OUTRO_NEGOCIO = "<html><head><title>Corda Esportes</title></head><body>Cordas para escalada</body></html>"


def test_candidatos_vem_do_nome_e_ignoram_nomes_genericos():
    c = ds.candidatos("Restaurante Feijão de Corda", "restaurante")
    assert "feijaodecorda.com.br" in c and "feijaodecordasp.com.br" in c and len(c) <= 24
    assert "tuttipizza.com.br" in ds.candidatos("Tutti Pizza Bom Retiro", "restaurante", {"bom retiro"})   # sufixo de bairro sai
    assert "oliviobar.com.br" in ds.candidatos("Olivio", "bar")
    assert ds.candidatos("Bar do Zé", "bar") == [] and ds.candidatos("Restaurante", "restaurante") == []   # domínio adivinhado seria de outro


def test_site_so_e_oficial_com_nome_e_prova_de_local():
    cli = Cli({"https://feijaodecorda.com.br": OFICIAL})
    a = ds.avaliar(L_CORDA, "https://feijaodecorda.com.br/", cli)
    assert a["status"] == "oficial" and a["prova_local"] == "cep" and a["prova_nome"] == "forte"
    assert a["campos"]["telefone"] == "(11) 3333-4444" and a["campos"]["culinaria"] == "Nordestina" and "12:00-23:00" in a["campos"]["horario"]
    assert [r["usuario"] for r in a["redes"]] == ["feijaodecordasp"]            # botão "compartilhar" não é perfil
    # homônimo em outra cidade: nome confere, local não (nem na página de contato) -> não vira site do lugar
    cli2 = Cli({"https://senzalarestaurante.com.br": HOMONIMO, "https://senzalarestaurante.com.br/contato": CONTATO_RJ})
    b = ds.avaliar(L_OUTRO, "https://senzalarestaurante.com.br/", cli2)
    assert b["status"] == "nao_e" and "outra região" in b["evidencia"] and cli2.pedidos[-1].endswith("/contato")   # só CEP do Rio na página
    c = ds.avaliar(L_CORDA, "https://corda.com.br/", Cli({"https://corda.com.br": OUTRO_NEGOCIO}))
    assert c["status"] == "nao_e"


def test_prova_de_local_por_endereco_telefone_e_coordenada():
    end = "<html><title>Feijão de Corda</title><body>Estamos na R. Augusta n° 1500, São Paulo</body></html>"
    assert ds.prova_local(L_CORDA, end, []) == "endereco"
    assert ds.prova_local(L_CORDA, end.replace("1500", "15"), []) == ""          # outro número da mesma rua não prova nada
    assert ds.prova_local(dict(L_CORDA, telefone="(11) 3333-4444"), "<p>Reservas: 11 3333 4444</p>", []) == "telefone"
    assert ds.prova_local(L_CORDA, "<p>x</p>", [{"lat": -23.5551, "lon": -46.6601}]) == "coordenada"
    assert ds.prova_local(L_CORDA, "<p>x</p>", [{"lat": -23.60, "lon": -46.70}]) == ""


def test_descoberta_grava_site_e_campos_com_proveniencia(tmp_path):
    d = _dados(tmp_path, [L_CORDA, L_OUTRO, L_COM_SITE, L_GENERICO])
    cli = Cli({"https://feijaodecorda.com.br": OFICIAL, "https://senzalarestaurante.com.br": HOMONIMO, "https://senzalarestaurante.com.br/contato": CONTATO_RJ})
    r = ds.executar(d, agora=AGORA, fabrica_cliente=lambda: cli, resolver=resolver_de({"feijaodecorda.com.br", "senzalarestaurante.com.br"}))
    assert r["alvos"] == 2                                       # o que já tem site e o de nome genérico ficam de fora
    assert r["oficiais"] == 1 and r["provaveis"] == 0 and r["dominios_existentes"] == 2
    est = arquivos.ler(d, "sites_descobertos.json")["lugares"]
    assert est["receita:r1"]["status"] == "oficial" and est["receita:r1"]["url"].startswith("https://feijaodecorda.com.br")
    assert est["receita:r2"]["status"] == "nao_encontrado"                   # homônimo do Rio recusado
    obs = {(o["ref"], o["campo"]): o for o in arquivos.ler(d, "observacoes.json.gz")}
    assert obs[("receita:r1", "site")]["metodo"] == "descoberta_oficial" and obs[("receita:r1", "telefone")]["valor_original"] == "(11) 3333-4444"
    assert not any(ref == "receita:r2" for ref, _ in obs)        # provável não vira dado
    assert arquivos.ler(d, "fontes_estado.json")["descoberta_sites"]["execucoes"]
    # segunda execução no mesmo dia: nada a refazer (o oficial só é reverificado depois de 30 dias; os outros, de 120)
    r2 = ds.executar(d, agora=AGORA, fabrica_cliente=lambda: cli, resolver=resolver_de(set()))
    assert r2["alvos"] == 0


def test_site_da_rede_vale_para_as_unidades(tmp_path):
    unidades = [{"id": i, "fonte": "receita", "fonte_id": f"u{i}", "nome": "Sukiya Tatuape" if i == 9 else "Sukiya", "tipo": "restaurante", "endereco": f"Rua Y, {i}",
                 "cep": "", "site": "", "lat": -23.5 + i / 1000, "lon": -46.6} for i in range(1, 6)]
    d = _dados(tmp_path, unidades)
    rede = "<html><head><title>Sukiya | Gyudon</title></head><body><h1>Sukiya</h1>Encontre a loja mais perto: lojas em São Paulo e no Brasil</body></html>"
    cli = Cli({"https://sukiya.com.br": rede})
    r = ds.executar(d, agora=AGORA, fabrica_cliente=lambda: cli, resolver=resolver_de({"sukiya.com.br"}))
    est = arquivos.ler(d, "sites_descobertos.json")["lugares"]
    assert r["redes"] == 5 and {v["status"] for v in est.values()} == {"rede"}
    obs = [o for o in arquivos.ler(d, "observacoes.json.gz") if o["campo"] == "site"]
    assert len(obs) == 5 and all(o["confianca"] == 0.7 and o["metodo"] == "descoberta_rede" and o["status"] == "observado" for o in obs)   # não conferido unidade a unidade
    assert not any(o["campo"] == "telefone" for o in arquivos.ler(d, "observacoes.json.gz"))   # telefone da rede não é o da unidade


def test_fonte_desligada_nao_visita_nada(tmp_path):
    d = _dados(tmp_path, [L_CORDA])
    assert ds.executar(d, agora=AGORA, desligadas={"descoberta_sites"}, fabrica_cliente=lambda: (_ for _ in ()).throw(AssertionError()))["pausada"]


def test_telefone_so_de_formatos_brasileiros_validos():
    assert ds.telefone_br("+55 (11) 3333-4444") == "(11) 3333-4444" and ds.telefone_br("011 98765-4321") == "(11) 98765-4321"
    assert ds.telefone_br("123") == "" and ds.telefone_br("+1 415 555 0100") == ""
    assert ds.telefones_publicados('<a href="https://wa.me/5511987654321">WhatsApp</a>') == ["(11) 98765-4321"]


# ---------- Wikidata ----------
from omnidata import wikidata as wd


def _b(**kw):
    return {k: {"value": v} for k, v in kw.items()}


SPARQL = {"results": {"bindings": [
    _b(item="http://www.wikidata.org/entity/Q1", nome="Feijão de Corda", coord="Point(-46.6601 -23.5551)", site="https://feijaodecorda.com.br/",
       tel="+55 11 3333-4444", insta="feijaodecordasp", classe="http://www.wikidata.org/entity/Q11707", premios="Bib Gourmand"),
    _b(item="http://www.wikidata.org/entity/Q1", nome="Feijao de Corda", classe="http://www.wikidata.org/entity/Q11707"),
    _b(item="http://www.wikidata.org/entity/Q2", nome="Feijão de Corda", coord="Point(-46.70 -23.60)", classe="http://www.wikidata.org/entity/Q11707"),   # longe: não casa
    _b(item="http://www.wikidata.org/entity/Q3", nome="Bar Inexistente Na Base", coord="Point(-46.65 -23.55)", classe="http://www.wikidata.org/entity/Q187456",
       fim="2019-05-01T00:00:00Z")]}}


class CliApi:
    def __init__(self, resposta, status=200):
        self.resposta, self.status, self.pedidos = resposta, status, []

    def get_api(self, url, params=None, dominios=None):
        self.pedidos.append((url, dominios))
        r = httpx.Response(self.status, json=self.resposta, request=httpx.Request("GET", url))
        return r


def test_wikidata_junta_linhas_e_so_liga_com_nome_e_distancia(tmp_path):
    itens = wd.itens_da_resposta(SPARQL)
    q1 = next(i for i in itens if i["qid"] == "Q1")
    assert q1["nomes"] == ["Feijão de Corda", "Feijao de Corda"] and q1["redes"]["instagram"]["usuario"] == "feijaodecordasp" and q1["premios"] == ["Bib Gourmand"]
    d = _dados(tmp_path, [L_CORDA, L_OUTRO])
    cli = CliApi(SPARQL)
    r = wd.executar(d, cliente=cli, agora=AGORA)
    assert all(dom == ["query.wikidata.org"] for _, dom in cli.pedidos) and len(cli.pedidos) == 2     # duas consultas simples
    assert r["itens"] == 3 and r["casados"] == 1 and r["candidatos"] == 2 and r["fechados"] == 1
    w = arquivos.ler(d, "wikidata.json")
    assert w["casados"] == {"Q1": "receita:r1"} and w["licenca"].startswith("CC0")
    obs = {(o["ref"], o["campo"]): o for o in arquivos.ler(d, "observacoes.json.gz") if o["fonte"] == "wikidata"}
    assert obs[("receita:r1", "site")]["url_fonte"] == "https://www.wikidata.org/wiki/Q1" and obs[("receita:r1", "telefone")]["status"] == "observado"


def test_wikidata_fora_do_ar_registra_falha_sem_apagar_nada(tmp_path):
    d = _dados(tmp_path, [L_CORDA])
    arquivos.gravar(d, "wikidata.json", {"casados": {"Q9": "receita:r1"}})
    cli = CliApi({}, status=503)
    r = wd.executar(d, cliente=cli, agora=AGORA, espera=0)
    assert len(cli.pedidos) == 4                                    # 503: uma nova tentativa por consulta, não mais
    assert "HTTP 503" in r["erro"] and arquivos.ler(d, "wikidata.json")["casados"] == {"Q9": "receita:r1"}
    assert arquivos.ler(d, "fontes_estado.json")["wikidata"]["execucoes"][-1]["status"] == "falha"


def test_perfis_de_sites_achados_e_do_wikidata_entram_com_origem_e_status(tmp_path):
    from omnidata import social
    d = _dados(tmp_path, [L_CORDA, L_OUTRO])
    arquivos.gravar(d, "sites_descobertos.json", {"lugares": {
        "receita:r1": {"status": "oficial", "redes": [{"rede": "instagram", "usuario": "feijaodecordasp", "url": "https://www.instagram.com/feijaodecordasp/"}]},
        "receita:r2": {"status": "provavel", "redes": [{"rede": "instagram", "usuario": "senzala_rj", "url": "https://www.instagram.com/senzala_rj/"}]}}})
    arquivos.gravar(d, "wikidata.json", {"casados": {"Q1": "receita:r1"}, "itens": [{"qid": "Q1", "redes": {
        "instagram": {"usuario": "FeijaoDeCordaSP", "url": "https://www.instagram.com/FeijaoDeCordaSP/"},
        "facebook": {"usuario": "feijaodecorda", "url": "https://www.facebook.com/feijaodecorda"}}}]})
    refs = social.links_publicados(d, [L_CORDA, L_OUTRO], {})
    assert [(r["rede"], r["origem"], r["status"]) for r in refs] == [("facebook", "wikidata", "provavel"), ("instagram", "site_descoberto", "confirmado")]
    assert not any(r["usuario"] == "senzala_rj" for r in refs)     # site só "provável" não dá perfil a ninguém


def test_cabecalho_com_acento_nao_derruba_cliente():
    """Execução real de 07/12 caiu: um site mandou cabeçalho HTTP em latin-1 ('Última-...'), e o httpx não aceitava reconstruir a resposta."""
    import httpx

    from omnidata.rede import ClienteSeguro

    def app(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, headers=[(b"content-type", b"text/html"), (b"x-local", "Ú ltimo".encode("latin-1"))], content=b"<html><title>Bar</title></html>")

    cli = ClienteSeguro("TurizBot/1.0", 5, 100_000, 3, 0, resolver=lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])
    cli.http = httpx.Client(transport=httpx.MockTransport(app))
    r = cli.get("https://exemplo-bar.com.br/")
    assert r.status_code == 200 and "Bar" in r.text


def test_orcamento_de_tempo_adia_sem_gravar_e_pagina_quebrada_nao_derruba(tmp_path):
    d = _dados(tmp_path, [L_CORDA, L_OUTRO])
    horas = iter([0.0] + [10_000.0] * 50)                           # o relógio estoura o prazo logo depois do DNS
    r = ds.executar(d, agora=AGORA, fabrica_cliente=lambda: Cli({}), resolver=resolver_de({"feijaodecorda.com.br"}), relogio=lambda: next(horas))
    assert r["adiados"] == 1 and r["oficiais"] == 0
    assert "receita:r1" not in arquivos.ler(d, "sites_descobertos.json")["lugares"]     # adiado = tenta de novo na próxima, sem marcar "não achado"

    class Quebra(Cli):
        def get(self, url, dominios=None):
            raise RuntimeError("parser explodiu")
    r = ds.executar(d, agora=AGORA, fabrica_cliente=lambda: Quebra({}), resolver=resolver_de({"feijaodecorda.com.br"}))
    assert arquivos.ler(d, "sites_descobertos.json")["lugares"]["receita:r1"]["tentativas"][0]["status"] == "erro"


# ---------------- YouTube sem chave (vídeos publicados + oEmbed) ----------------

class CliOembed:
    def __init__(self, respostas):
        self.respostas, self.pedidos = respostas, []

    def get(self, url, dominios=None):
        self.pedidos.append((url, dominios))
        vid = url.rsplit("v=", 1)[-1]
        st, js = self.respostas.get(vid, (404, {}))
        if st == "rede":
            raise httpx.ConnectError("caiu")
        return httpx.Response(st, json=js, request=httpx.Request("GET", url))


def test_videos_do_site_oficial_e_da_imprensa_completados_pelo_oembed(tmp_path):
    from omnidata import feeds, social
    from omnidata.enriquecimento import videos_na_pagina
    assert videos_na_pagina('<iframe src="https://www.youtube-nocookie.com/embed/AAAAAAAAAA1?rel=0"></iframe> youtu.be/BBBBBBBBBB2 '
                            'https://www.youtube.com/watch?feature=share&amp;v=CCCCCCCCCC3 https://www.youtube.com/shorts/DDDDDDDDDDDD4') == ["AAAAAAAAAA1", "BBBBBBBBBB2", "CCCCCCCCCC3"]
    rss = b"""<rss><channel><item><title>Feijao de Corda abre segunda casa</title><link>https://guia.exemplo.com.br/a</link>
<description>&lt;p&gt;Veja&lt;/p&gt;&lt;iframe src="https://www.youtube.com/embed/PPPPPPPPPP5"&gt;&lt;/iframe&gt;</description></item></channel></rss>"""
    assert feeds.ler(rss)[0]["videos"] == ["PPPPPPPPPP5"] and "iframe" not in feeds.ler(rss)[0]["resumo"]

    d = _dados(tmp_path, [L_CORDA, L_OUTRO])
    arquivos.gravar(d, "sites_descobertos.json", {"lugares": {"receita:r1": {"status": "oficial", "url": "https://feijaodecorda.com.br/", "videos": ["OOOOOOOOOO1"]},
                                                              "receita:r2": {"status": "provavel", "url": "https://x.com.br/", "videos": ["NNNNNNNNNN9"]}}})
    arquivos.gravar(d, "mencoes.json.gz", [
        {"ref": "receita:r1", "link": "https://guia.exemplo.com.br/a", "fonte": "Guia", "data": "2026-11-01T10:00:00+00:00", "videos": ["PPPPPPPPPP5"]},
        {"ref": "receita:r1", "link": "https://guia.exemplo.com.br/lista", "fonte": "Guia", "videos": ["LLLLLLLLLL7"]},
        {"ref": "receita:r2", "link": "https://guia.exemplo.com.br/lista", "fonte": "Guia", "videos": ["LLLLLLLLLL7"]}], gz=True)
    cli = CliOembed({"OOOOOOOOOO1": (200, {"title": "Nosso baião de dois", "author_name": "Feijão de Corda", "author_url": "https://www.youtube.com/@feijaodecorda",
                                           "thumbnail_url": "https://i.ytimg.com/vi/OOOOOOOOOO1/hqdefault.jpg"}),
                     "PPPPPPPPPP5": (200, {"title": "Visitamos o novo endereço", "author_name": "Guia", "author_url": "javascript:alert(1)"}),
                     "LLLLLLLLLL7": (200, {"title": "10 lugares: Senzala Restaurante e outros", "author_name": "Guia"}),
                     "NNNNNNNNNN9": (200, {"title": "não deve ser consultado"})})
    videos, c = social.youtube_sem_chave(cli, d, [], [L_CORDA, L_OUTRO], {}, AGORA)
    assert all(dom == ["youtube.com"] for _, dom in cli.pedidos) and not any("NNNNNNNNNN9" in u for u, _ in cli.pedidos)   # site só "provável" não conta
    v = {x["id"]: x for x in videos}
    assert c["novos"] == 3 and set(v) == {"OOOOOOOOOO1", "PPPPPPPPPP5", "LLLLLLLLLL7"}
    assert v["OOOOOOOOOO1"]["lugares"][0] | {} == {"ref": "receita:r1", "origem": "site_descoberto", "status": "confirmado", "fonte_url": "https://feijaodecorda.com.br/",
                                                  "nome": "Restaurante Feijão de Corda"}
    assert v["OOOOOOOOOO1"]["miniatura"].startswith("https://i.ytimg.com/")
    assert v["PPPPPPPPPP5"]["lugares"][0]["status"] == "provavel" and v["PPPPPPPPPP5"]["canal_url"] == "" and v["PPPPPPPPPP5"]["data"] == "2026-11-01"
    # matéria com 2 lugares: o vídeo não vai para nenhum pela matéria, mas o título cita o Senzala
    assert [(x["ref"], x["origem"]) for x in v["LLLLLLLLLL7"]["lugares"]] == [("receita:r2", "titulo_do_video")]

    # segunda rodada: nada a reconsultar; depois de 90 dias, vídeo removido fica marcado (não apagado)
    cli2 = CliOembed({})
    videos2, c2 = social.youtube_sem_chave(cli2, d, videos, [L_CORDA, L_OUTRO], {}, AGORA)
    assert c2["consultados"] == 0
    from datetime import timedelta
    videos3, c3 = social.youtube_sem_chave(CliOembed({"OOOOOOOOOO1": ("rede", None)}), d, videos2, [L_CORDA, L_OUTRO], {}, AGORA + timedelta(days=91))
    v3 = {x["id"]: x for x in videos3}
    assert c3["erros"] == 1 and v3["OOOOOOOOOO1"]["situacao"] == "ok"                  # erro de rede não muda nada
    assert v3["PPPPPPPPPP5"]["situacao"] == "indisponivel" and len(videos3) == 3


def test_social_sem_chave_grava_videos_e_registra_fonte(tmp_path, monkeypatch):
    from omnidata import social
    d = _dados(tmp_path, [L_CORDA])
    arquivos.gravar(d, "sites_descobertos.json", {"lugares": {"receita:r1": {"status": "oficial", "url": "https://feijaodecorda.com.br/", "videos": ["OOOOOOOOOO1"]}}})
    cli = CliOembed({"OOOOOOOOOO1": (200, {"title": "Nosso baião", "author_name": "Feijão de Corda"})})
    r = social.executar(d, cliente=cli, agora=AGORA, env={})
    s = arquivos.ler(d, "social.json")
    assert r["youtube_sem_chave_novos"] == 1 and s["resumo"]["videos"] == 1 and s["resumo"]["videos_com_lugar"] == 1
    assert arquivos.ler(d, "fontes_estado.json")["youtube_oembed"]["execucoes"][-1]["status"] == "ok"
    assert social.executar(d, cliente=cli, agora=AGORA, env={}, desligadas={"youtube_oembed"})["youtube_sem_chave"] == "desligada no painel"


# ---------------- eventos dos sites oficiais -> coletor de eventos (sem Ticketmaster) ----------------

def test_eventos_dos_sites_oficiais_viram_feed_do_coletor(tmp_path):
    import yaml

    from app.eventos.conectores import REGISTRO
    from app.eventos.conectores.base import Contexto, Estatisticas, Requisitor
    d = _dados(tmp_path, [L_CORDA, L_OUTRO])
    estado = {"receita:r1": {"status": "oficial", "url": "https://feijaodecorda.com.br/", "eventos": [
                  {"fonte_id": "e1", "titulo": "Forró de quinta", "inicio": "2026-12-10T21:00:00-03:00", "local_nome": "", "endereco": "", "lat": None,
                   "url": "https://feijaodecorda.com.br/agenda", "preco_min": 0.0, "gratuito": True},
                  {"fonte_id": "e0", "titulo": "Evento passado", "inicio": "2026-11-01T21:00:00-03:00"},
                  {"fonte_id": "e2", "titulo": "Sem data"}]},
              "receita:r2": {"status": "provavel", "eventos": [{"fonte_id": "e9", "titulo": "Não confirmado", "inicio": "2026-12-20T20:00:00-03:00"}]}}
    r = ds.exportar_eventos(d, estado, [L_CORDA, L_OUTRO], AGORA)
    assert r == {"eventos_exportados": 1}
    ev = arquivos.ler(d, "eventos_sites.json")["eventos"][0]
    assert ev["local_nome"] == "Restaurante Feijão de Corda" and ev["endereco"] == "Rua Augusta, 1500" and ev["organizador"] == "Restaurante Feijão de Corda"

    fonte = next(f for f in yaml.safe_load(open("fontes_eventos.yml", encoding="utf-8"))["fontes"] if f["slug"] == "sites-oficiais")
    cfg = dict(fonte["config"], arquivo=str(tmp_path / "data" / "omnidata" / "eventos_sites.json"))
    st = Estatisticas()
    c = Contexto(slug="sites-oficiais", config=cfg, requisitor=Requisitor(client=httpx.Client(transport=httpx.MockTransport(lambda q: httpx.Response(404))), intervalo=0, stats=st), stats=st)
    out = list(REGISTRO["feed_json"]().coletar(c))
    assert len(out) == 1 and out[0].titulo == "Forró de quinta" and out[0].local.nome == "Restaurante Feijão de Corda" and out[0].local.cidade == "São Paulo"
    assert out[0].inicio.day == 10 and out[0].gratuito is True and out[0].organizador.nome == "Restaurante Feijão de Corda"



def test_rede_exige_sinal_de_sao_paulo_e_rejeita_homonimo_de_outra_regiao(tmp_path):
    """Casos reais da execução de 07/12: 'Dona Maria' ligado a um site de Fortaleza (DDD 85); 'California Lanchonete' a california.com;
    um domínio expirado à venda; e um domínio próprio que aponta para a página de cardápio numa plataforma."""
    def unidades(nome, n=2):
        return [{"id": i, "fonte": "receita", "fonte_id": f"{nome[:3]}{i}", "nome": nome, "tipo": "restaurante", "endereco": f"Rua Y, {i}", "cep": "", "site": "",
                 "lat": -23.5, "lon": -46.6} for i in range(n)]
    lug = unidades("Dona Maria") + unidades("California Lanchonete") + unidades("Madreperola")
    lug.append({"id": 99, "fonte": "osm", "fonte_id": "n/99", "nome": "Lenharetto", "tipo": "restaurante", "endereco": "", "cep": "01310-100", "site": "", "lat": -23.5, "lon": -46.6})
    d = _dados(tmp_path, lug)
    cli = Cli({"https://donamaria.com.br": "<html><title>Dona Maria</title><body>Fortaleza - CE. Ligue (85) 3266-6247, CEP 60150-160</body></html>",
               "https://californialanchonete.com.br": ("<html><title>California Lanchonete</title><body>Best burgers in LA</body></html>", "https://www.california.com/"),
               "https://madreperola.com.br": ("<html><title>madreperola.com.br</title><body>Buy this domain</body></html>", "https://expireddomains.com/domain/madreperola"),
               "https://lenharetto.com.br": ("<html><title>Lenharetto</title><body>Pizzaria Lenharetto - CEP 01310-100</body></html>",
                                             "https://deliverydireto.com.br/lenharetto/lenharetto?dd=menu")})
    ds.executar(d, agora=AGORA, fabrica_cliente=lambda: cli,
                resolver=resolver_de({"donamaria.com.br", "californialanchonete.com.br", "madreperola.com.br", "lenharetto.com.br"}))
    est = arquivos.ler(d, "sites_descobertos.json")["lugares"]
    st = {v["nome"]: v["status"] for v in est.values()}
    assert st["Dona Maria"] == "nao_encontrado" and st["Madreperola"] == "nao_encontrado"
    assert st["California Lanchonete"] == "provavel"
    lenh = est["osm:n/99"]
    assert lenh["status"] == "oficial" and lenh["url"] == "https://lenharetto.com.br/" and lenh["destino"].startswith("https://deliverydireto.com.br/")
    obs = {(o["ref"], o["campo"]): o for o in arquivos.ler(d, "observacoes.json.gz")}
    assert obs[("osm:n/99", "site")]["valor_original"] == "https://lenharetto.com.br/"
    assert not any(ref.startswith("receita:Don") or ref.startswith("receita:Cal") for ref, _ in obs)


def test_dns_que_nao_respondeu_a_tempo_vira_adiado_e_nao_sem_dominio(tmp_path):
    d = _dados(tmp_path, [L_CORDA])
    import threading
    trava = threading.Event()

    def resolver_lento(host, porta, proto=0):
        trava.wait(5)                                   # DNS "travado": não responde dentro do prazo
        raise OSError("gaierror")
    from omnidata import config
    cfg = config.carregar()
    cfg["descoberta_sites"]["max_minutos_dns"] = 0.0001
    import unittest.mock as um
    with um.patch.object(config, "carregar", return_value=cfg):
        r = ds.executar(d, agora=AGORA, fabrica_cliente=lambda: Cli({}), resolver=resolver_lento)
    trava.set()
    assert r["dns_sem_resposta"] > 0 and r["adiados"] == 1
    assert "receita:r1" not in arquivos.ler(d, "sites_descobertos.json")["lugares"]
    # "sem domínio" antigo, sem a marca de DNS completo, volta para a fila mesmo dentro dos 120 dias
    lugares, est = [L_CORDA], {"receita:r1": {"status": "sem_dominio", "verificado_em": AGORA.isoformat()}}
    assert len(ds.escolher_alvos(lugares, est, {}, AGORA, 120, 30, 10)) == 1
    est["receita:r1"]["dns_completo"] = True
    assert ds.escolher_alvos(lugares, est, {}, AGORA, 120, 30, 10) == []


def test_regra_nova_refaz_decisao_antiga_e_retira_o_que_deixou_de_valer(tmp_path):
    lug = [{"id": i, "fonte": "receita", "fonte_id": f"dm{i}", "nome": "Dona Maria", "tipo": "restaurante", "endereco": "Rua Y, 1", "cep": "", "site": "",
            "lat": -23.5, "lon": -46.6} for i in range(2)]
    d = _dados(tmp_path, lug)
    antigo = {"status": "rede", "url": "https://donamaria.com.br/", "verificado_em": AGORA.isoformat(), "nome": "Dona Maria"}      # sem "regras": versão 1
    arquivos.gravar(d, "sites_descobertos.json", {"lugares": {"receita:dm0": antigo, "receita:dm1": dict(antigo)}})
    arquivos.gravar(d, "observacoes.json.gz", [{"ref": f"receita:dm{i}", "campo": "site", "valor_original": "https://donamaria.com.br/", "fonte": "sites",
                                                "metodo": "descoberta_rede", "confianca": 0.7, "status": "verificado", "coletado_em": "2026-12-07"} for i in range(2)]
                   + [{"ref": "receita:dm0", "campo": "telefone", "valor_original": "(11) 3333-0000", "fonte": "sites", "metodo": "jsonld_site_oficial",
                       "confianca": 0.85, "status": "verificado", "coletado_em": "2026-12-01"}], gz=True)
    cli = Cli({"https://donamaria.com.br": "<html><title>Dona Maria</title><body>Fortaleza - CE. Ligue (85) 3266-6247</body></html>"})
    r = ds.executar(d, agora=AGORA, fabrica_cliente=lambda: cli, resolver=resolver_de({"donamaria.com.br"}))
    assert r["alvos"] == 2 and r["observacoes_retiradas"] == 2
    obs = arquivos.ler(d, "observacoes.json.gz")
    assert [(o["ref"], o["campo"], o["metodo"]) for o in obs] == [("receita:dm0", "telefone", "jsonld_site_oficial")]    # o que não é da descoberta fica
    assert {v["status"] for v in arquivos.ler(d, "sites_descobertos.json")["lugares"].values()} == {"nao_encontrado"}


def test_fonte_com_chave_vira_opcional_quando_ha_substituta_propria():
    from omnidata import fontes
    reg = {f["id"]: f for f in fontes.carregar_registro()}
    g = fontes.status(reg["google_places"], {}, env={})
    assert g["status"] == "opcional" and "descoberta_sites" in g["motivo"] and g["credenciais_faltando"] == ["GOOGLE_PLACES_API_KEY"]
    assert fontes.status(reg["google_places"], {}, env={"GOOGLE_PLACES_API_KEY": "x"})["status"] == "nunca_executada"     # com chave, roda normalmente
    assert fontes.status(reg["tiktok_research"], {}, env={})["status"] == "opcional"
    for fid in ("google_places", "ticketmaster", "youtube_data", "instagram_graph", "ia_claude", "ia_openai"):
        assert all(s in reg for s in reg[fid]["substituida_por"]), fid        # a substituta existe de verdade no registro


def test_consultas_sparql_sem_o_erro_de_sintaxe_da_execucao_real():
    """07/12: a consulta por raio voltou HTTP 400 — depois de ';' o sujeito bd:serviceParam era repetido (SPARQL inválido)."""
    import re
    for q in wd.CONSULTAS.values():
        assert not re.search(r";\s*bd:serviceParam", q)
        assert q.count("{") == q.count("}") and "%s" not in q and "?item wdt:P31" in q
    # a consulta por município estourou o tempo com o otimizador livre: ordem fixa, classe antes da localização
    m = wd.CONSULTAS["municipio"]
    assert 'hint:optimizer "None"' in m and m.index("?item wdt:P31 ?classe") < m.index("wdt:P131")


def test_base_consolidada_um_registro_por_estabelecimento_com_origem():
    from omnidata import base
    esc = {"receita:r1": {"nome": {"valor": "Feijão de Corda", "fonte": "receita", "status": "observado", "confianca": 0.9},
                          "site": {"valor": "https://feijaodecorda.com.br/", "fonte": "sites", "status": "verificado", "confianca": 0.85},
                          "telefone": {"valor": "", "fonte": "osm", "status": "observado", "confianca": 0.7}},
           "osm:n/2": {"nome": {"valor": "Bar X", "fonte": "osm", "status": "observado", "confianca": 0.75}}}
    social = {"referencias": [{"ref": "receita:r9", "rede": "instagram", "url": "https://www.instagram.com/feijao/", "status": "confirmado", "origem": "site_descoberto"}],
              "videos": [{"id": "v", "situacao": "ok", "lugares": [{"ref": "receita:r1"}]}, {"id": "w", "situacao": "indisponivel", "lugares": [{"ref": "receita:r1"}]}]}
    wdj = {"casados": {"Q1": "receita:r1"}, "itens": [{"qid": "Q1", "premios": ["Bib Gourmand"]}]}
    b = base.montar(esc, social, wdj, [{"ref": "osm:n/2"}], {"lugares": {"receita:r1": [80, 1]}}, {"receita:r9": "receita:r1"}, "2026-12-07T12:00:00+00:00")
    e = b["entidades"]["receita:r1"]
    assert e["site"] == ["https://feijaodecorda.com.br/", "sites", "verificado", 0.85] and "telefone" not in e      # campo vazio não entra
    assert e["redes"][0][0] == "instagram" and e["videos"] == 1 and e["wikidata"] == "Q1" and e["premios"] == ["Bib Gourmand"] and e["qualidade"] == 80
    assert b["entidades"]["osm:n/2"]["mencoes"] == 1
    assert b["resumo"]["cobertura"]["site"] == 1 and b["resumo"]["sem_chave"]["site"] == 1 and b["resumo"]["por_fonte"]["site"] == {"sites": 1}



def test_video_que_o_site_so_exibe_nao_conta_como_sobre_o_lugar(tmp_path):
    """07/12: o site do Spazio Laboratorio embutia 'Company Directors - Good Board Meetings' (canal de terceiros) e o vídeo foi ligado ao lugar."""
    from omnidata import social
    lug = {"id": 1, "fonte": "osm", "fonte_id": "n/1", "nome": "Spazio Laboratorio", "tipo": "restaurante", "lat": -23.5, "lon": -46.6}
    d = _dados(tmp_path, [lug])
    arquivos.gravar(d, "sites_descobertos.json", {"lugares": {"osm:n/1": {"status": "oficial", "url": "https://spaziolaboratorio.com.br/", "videos": ["AAAAAAAAAA1", "BBBBBBBBBB2"]}}})
    cli = CliOembed({"AAAAAAAAAA1": (200, {"title": "Company Directors - Good Board Meetings", "author_name": "WhosWhoBusinessTV"}),
                     "BBBBBBBBBB2": (200, {"title": "Um dia na cozinha", "author_name": "Spazio Laboratorio"})})
    videos, c = social.youtube_sem_chave(cli, d, [], [lug], {}, AGORA)
    v = {x["id"]: x["lugares"][0]["status"] for x in videos}
    assert v == {"AAAAAAAAAA1": "exibido", "BBBBBBBBBB2": "confirmado"} and c["so_exibidos"] == 1



def test_site_de_rede_gravado_como_verificado_e_rebaixado(tmp_path):
    """07/12: os 38 sites de rede da 1ª/2ª rodada real ficaram 'verificado' na base; site da rede não é conferido unidade a unidade."""
    d = _dados(tmp_path, [L_CORDA])
    arquivos.gravar(d, "observacoes.json.gz", [
        {"ref": "osm:n/9", "campo": "site", "valor_original": "https://rede.com.br/", "fonte": "sites", "metodo": "descoberta_rede", "status": "verificado", "confianca": 0.85},
        {"ref": "osm:n/8", "campo": "site", "valor_original": "https://oficial.com.br/", "fonte": "sites", "metodo": "descoberta_oficial", "status": "verificado", "confianca": 0.85}], gz=True)
    r = ds.executar(d, agora=AGORA, fabrica_cliente=lambda: Cli({}), resolver=resolver_de(set()), maximo=0)
    st = {o["ref"]: (o["status"], o["confianca"]) for o in arquivos.ler(d, "observacoes.json.gz")}
    assert st == {"osm:n/9": ("observado", 0.7), "osm:n/8": ("verificado", 0.85)} and r["observacoes_rebaixadas"] == 1
