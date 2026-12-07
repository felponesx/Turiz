"""OMNIDATA — fontes próprias sem chave de API: descoberta de sites oficiais, Wikidata, vídeos por RSS e IA local.
Nenhuma rede real: DNS e páginas são simulados."""
import json
from datetime import datetime, timezone

import httpx

from omnidata import arquivos, descoberta_sites as ds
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
    assert b["status"] == "provavel" and "campos" not in b and cli2.pedidos[-1].endswith("/contato")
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
    assert r["oficiais"] == 1 and r["provaveis"] == 1 and r["dominios_existentes"] == 2
    est = arquivos.ler(d, "sites_descobertos.json")["lugares"]
    assert est["receita:r1"]["status"] == "oficial" and est["receita:r1"]["url"].startswith("https://feijaodecorda.com.br")
    assert est["receita:r2"]["status"] == "provavel"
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
    rede = "<html><head><title>Sukiya | Gyudon</title></head><body><h1>Sukiya</h1>Encontre a loja mais perto</body></html>"
    cli = Cli({"https://sukiya.com.br": rede})
    r = ds.executar(d, agora=AGORA, fabrica_cliente=lambda: cli, resolver=resolver_de({"sukiya.com.br"}))
    est = arquivos.ler(d, "sites_descobertos.json")["lugares"]
    assert r["redes"] == 5 and {v["status"] for v in est.values()} == {"rede"}
    obs = [o for o in arquivos.ler(d, "observacoes.json.gz") if o["campo"] == "site"]
    assert len(obs) == 5 and all(o["confianca"] == 0.7 and o["metodo"] == "descoberta_rede" for o in obs)
    assert not any(o["campo"] == "telefone" for o in arquivos.ler(d, "observacoes.json.gz"))   # telefone da rede não é o da unidade


def test_fonte_desligada_nao_visita_nada(tmp_path):
    d = _dados(tmp_path, [L_CORDA])
    assert ds.executar(d, agora=AGORA, desligadas={"descoberta_sites"}, fabrica_cliente=lambda: (_ for _ in ()).throw(AssertionError()))["pausada"]


def test_telefone_so_de_formatos_brasileiros_validos():
    assert ds.telefone_br("+55 (11) 3333-4444") == "(11) 3333-4444" and ds.telefone_br("011 98765-4321") == "(11) 98765-4321"
    assert ds.telefone_br("123") == "" and ds.telefone_br("+1 415 555 0100") == ""
    assert ds.telefones_publicados('<a href="https://wa.me/5511987654321">WhatsApp</a>') == ["(11) 98765-4321"]
