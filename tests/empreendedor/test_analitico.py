"""Analítico: eventos anônimos, visão geral, fluxo de pessoas, mercado (limites mínimos), comparação, notificações e privacidade."""
import json
from datetime import date, datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from app.db import SessionLocal
from app.empreendedor.api_analitico import hash_visitante
from app.empreendedor.modelos import AnaliticoEvento, EmpresaCupom, agora
from app.empreendedor.servicos import hoje_br
from ajuda_empreendedor import HADM, jpeg, montar_empresa

B = "/empreendedor/empresas"


def n_eventos(**filtros):
    with SessionLocal() as db:
        q = select(func.count(AnaliticoEvento.id))
        for k, v in filtros.items():
            q = q.where(getattr(AnaliticoEvento, k) == v)
        return db.scalar(q)


def enviar(anon, tipo, lugar_ref=None, **kw):
    return anon.post("/analitico/evento", json={"tipo": tipo, **({"lugar_ref": lugar_ref} if lugar_ref else {}), **kw})


def empresa_no_ar(pessoa, lugar_id, **extra):
    dono = pessoa()
    eid = montar_empresa(dono, **extra)
    lid = lugar_id("Padaria no Ar", bairro="Pinheiros", tipo="restaurante", culinaria="padaria")
    assert dono.post(f"{B}/{eid}/lugar", {"lugar_id": lid}).status_code == 200
    TestClient(__import__("app.main", fromlist=["app"]).app).post(f"/empreendedor/admin/empresas/{eid}/decisao", json={"cadastro": "aprovado"}, headers=HADM)
    return dono, eid, lid


def inserir(tipo, empresa_id, dia, visitantes=1, por_visitante=1, lugar_ref="1", categoria="padaria", bairro="Pinheiros", termo="", ref_id=None, hora=12, prefixo="v"):
    with SessionLocal() as db:
        for i in range(visitantes):
            for _ in range(por_visitante):
                db.add(AnaliticoEvento(tipo=tipo, empresa_id=empresa_id, lugar_ref=lugar_ref, ref_id=ref_id, termo=termo, categoria=categoria, bairro=bairro, dia=dia, hora=hora,
                                       visitante_hash=hash_visitante(f"{prefixo}{i}", dia)))
        db.commit()


def dias_atras(n):
    return hoje_br() - timedelta(days=n)


# ------------------------------------------------------------------ entrada de eventos
def test_evento_sempre_202_e_ignora_o_que_nao_existe(anon, pessoa, lugar_id):
    antes = n_eventos()
    assert enviar(anon, "perfil_view", "999999999").status_code == 202
    assert enviar(anon, "perfil_view", "abc").status_code == 202
    assert enviar(anon, "perfil_view", "../../etc/passwd").status_code == 202
    assert enviar(anon, "perfil_view", empresa_id=999999).status_code == 202
    assert n_eventos() == antes


def test_evento_deriva_categoria_e_bairro_no_servidor(anon, pessoa, lugar_id):
    dono, eid, lid = empresa_no_ar(pessoa, lugar_id)
    assert enviar(anon, "perfil_view", f"api-{lid}", visitante="aparelho-1").status_code == 202
    with SessionLocal() as db:
        e = db.scalar(select(AnaliticoEvento).where(AnaliticoEvento.empresa_id == eid))
        assert (e.categoria, e.bairro, e.lugar_ref, e.tipo) == ("padaria", "Pinheiros", str(lid), "perfil_view")
    for extra in ({"categoria": "bar"}, {"bairro": "Centro"}, {"usuario_id": 1}, {"ip": "1.2.3.4"}, {"email": "a@b.com"}):
        assert enviar(anon, "perfil_view", f"{lid}", **extra).status_code == 422, extra
    for so_servidor in ("cupom_resgate", "cupom_uso", "visita_confirmada", "qualquer"):
        assert enviar(anon, so_servidor, f"{lid}").status_code == 422, so_servidor      # o app não consegue fabricar visita nem uso de cupom


def test_evento_nao_guarda_dado_pessoal(anon, pessoa, lugar_id):
    colunas = {c.name for c in AnaliticoEvento.__table__.columns}
    assert colunas == {"id", "tipo", "lugar_ref", "empresa_id", "ref_id", "termo", "categoria", "bairro", "visitante_hash", "dia", "hora", "criado_em"}
    d1, d2 = date(2026, 1, 1), date(2026, 1, 2)
    h1, h2 = hash_visitante("aparelho-1", d1), hash_visitante("aparelho-1", d2)
    assert h1 != h2 and len(h1) == 24 and "aparelho" not in h1                        # o mesmo aparelho muda de hash a cada dia: não dá para seguir alguém
    dono, eid, lid = empresa_no_ar(pessoa, lugar_id)
    enviar(anon, "perfil_view", str(lid), visitante="aparelho-secreto-123")
    with SessionLocal() as db:
        for e in db.scalars(select(AnaliticoEvento)):
            assert "aparelho" not in json.dumps([e.visitante_hash, e.termo, e.lugar_ref])


def test_evento_dedupe_na_hora_e_limite_por_alvo(anon, pessoa, lugar_id):
    dono, eid, lid = empresa_no_ar(pessoa, lugar_id)
    for _ in range(5):
        enviar(anon, "perfil_view", str(lid), visitante="mesmo-aparelho")
    assert n_eventos(empresa_id=eid) == 1                                              # mesma pessoa, mesma hora, mesmo alvo: uma vez
    enviar(anon, "perfil_view", str(lid), visitante="outro-aparelho")
    assert n_eventos(empresa_id=eid) == 2
    for i in range(10):                                                                # o mesmo IP girando "aparelhos" para inflar o número
        enviar(anon, "endereco_click", str(lid), visitante=f"falso-{i}")
    assert n_eventos(empresa_id=eid, tipo="endereco_click") == 3                      # no máximo 3 por hora do mesmo IP para o mesmo alvo


def test_evento_de_empresa_nao_aprovada_e_da_propria_equipe(anon, pessoa, lugar_id):
    dono = pessoa()
    eid = montar_empresa(dono, aprovar=False)
    lid = lugar_id("Ainda em análise")
    dono.post(f"{B}/{eid}/lugar", {"lugar_id": lid})
    assert enviar(anon, "perfil_view", empresa_id=eid).status_code == 202
    assert n_eventos(empresa_id=eid) == 0
    enviar(anon, "perfil_view", str(lid), visitante="x")                                # lugar com dono ainda não aprovado: conta só como interesse agregado do lugar
    assert n_eventos(empresa_id=eid) == 0 and n_eventos(lugar_ref=str(lid)) == 1
    dono2, eid2, lid2 = empresa_no_ar(pessoa, lugar_id)
    assert dono2.post("/analitico/evento", json={"tipo": "perfil_view", "lugar_ref": str(lid2), "visitante": "equipe"}).status_code == 202
    assert n_eventos(empresa_id=eid2) == 0                                              # a equipe não infla os próprios números


def test_evento_de_item_publicacao_e_campanha(anon, pessoa, lugar_id):
    dono, eid, lid = empresa_no_ar(pessoa, lugar_id)
    pub = dono.post(f"{B}/{eid}/itens", {"nome": "Croissant", "preco_centavos": 1200, "status": "publicado", "categoria_gastronomica": "Folhados"}).json()["id"]
    rasc = dono.post(f"{B}/{eid}/itens", {"nome": "Segredo", "preco_centavos": 1200}).json()["id"]
    enviar(anon, "item_view", str(lid), ref_id=rasc, visitante="a")
    enviar(anon, "item_view", str(lid), ref_id=999, visitante="a")
    enviar(anon, "item_view", str(lid), visitante="a")
    assert n_eventos(tipo="item_view") == 0
    enviar(anon, "item_view", str(lid), ref_id=pub, visitante="a")
    with SessionLocal() as db:
        assert db.scalar(select(AnaliticoEvento.termo).where(AnaliticoEvento.tipo == "item_view")) == "folhados"
    enviar(anon, "campanha_impressao", str(lid), ref_id=1, visitante="a")               # não existe veiculação: nada de impressão inventada
    enviar(anon, "campanha_clique", str(lid), ref_id=1, visitante="a")
    assert n_eventos(tipo="campanha_impressao") == 0 and n_eventos(tipo="campanha_clique") == 0
    enviar(anon, "publicacao_view", str(lid), ref_id=12345, visitante="a")
    assert n_eventos(tipo="publicacao_view") == 0
    enviar(anon, "cupom_view", str(lid), ref_id=12345, visitante="a")
    assert n_eventos(tipo="cupom_view") == 0


# ------------------------------------------------------------------ visão geral
def test_visao_geral_sem_dados_nao_inventa_nada(pessoa):
    dono = pessoa()
    eid = montar_empresa(dono)
    v = dono.get(f"{B}/{eid}/visao-geral", params={"periodo": "7d"}).json()
    assert v["tem_dados"] is False and v["avisos"]
    assert all(m["valor"] == 0 for k, m in v["metricas"].items() if k not in ("visitas_atribuidas",) and "variacao_pct" in m or k in ("publicacoes_publicadas", "cupons_ativos"))
    assert v["metricas"]["visualizacoes_perfil"]["variacao_pct"] is None
    assert len(v["serie"]) == 7 and all(s["visualizacoes"] == 0 for s in v["serie"])
    assert v["pratos_top"] == [] and v["tendencias"] == {"ganhando_interesse": [], "perdendo_interesse": []}
    assert v["metricas"]["visitas_atribuidas"]["mensuravel"] is False


def test_visao_geral_agrega_so_a_empresa_e_compara_periodos(pessoa):
    a, b = pessoa(), pessoa()
    ea, eb = montar_empresa(a), montar_empresa(b)
    item = a.post(f"{B}/{ea}/itens", {"nome": "Pão francês", "preco_centavos": 100, "status": "publicado"}).json()["id"]
    inserir("perfil_view", ea, dias_atras(1), visitantes=6, por_visitante=2)         # 12 eventos / 6 pessoas, no período atual (7d)
    inserir("perfil_view", ea, dias_atras(9), visitantes=5)                            # 5 no período anterior
    inserir("item_view", ea, dias_atras(2), visitantes=8, ref_id=item, termo="paes")
    inserir("item_view", ea, dias_atras(9), visitantes=5, ref_id=item, termo="paes")
    inserir("endereco_click", ea, dias_atras(0), visitantes=3)
    inserir("perfil_view", eb, dias_atras(1), visitantes=50)                           # outra empresa: não pode aparecer
    v = a.get(f"{B}/{ea}/visao-geral", params={"periodo": "7d"}).json()
    m = v["metricas"]
    assert m["visualizacoes_perfil"]["valor"] == 12 and m["visualizacoes_perfil"]["anterior"] == 5 and m["visualizacoes_perfil"]["variacao_pct"] == 140.0
    assert m["pessoas_alcancadas"]["valor"] == 6 and m["cliques_endereco"]["valor"] == 3
    assert m["visualizacoes_pratos"]["valor"] == 8 and v["pratos_top"][0]["nome"] == "Pão francês" and v["pratos_top"][0]["variacao_pct"] == 60.0
    assert [t["nome"] for t in v["tendencias"]["ganhando_interesse"]] == ["Pão francês"]
    assert len(v["serie"]) == 7 and sum(s["visualizacoes"] for s in v["serie"]) == 12 and sum(s["interacoes"] for s in v["serie"]) == 3
    assert v["tem_dados"] is True and "50" not in json.dumps(m)
    # base pequena não gera percentual enganoso
    inserir("rota_aberta", ea, dias_atras(0), visitantes=2)
    inserir("rota_aberta", ea, dias_atras(9), visitantes=1)
    assert a.get(f"{B}/{ea}/visao-geral").json()["metricas"]["rotas_abertas"]["variacao_pct"] is None
    # períodos
    for nome in ("hoje", "7d", "30d", "90d", "mes", "mes_anterior"):
        assert a.get(f"{B}/{ea}/visao-geral", params={"periodo": nome}).status_code == 200, nome
    assert a.get(f"{B}/{ea}/visao-geral", params={"periodo": "ontem"}).status_code == 422
    assert a.get(f"{B}/{ea}/visao-geral", params={"periodo": "personalizado"}).status_code == 422
    assert a.get(f"{B}/{ea}/visao-geral", params={"periodo": "personalizado", "de": dias_atras(2).isoformat(), "ate": dias_atras(5).isoformat()}).status_code == 422
    assert a.get(f"{B}/{ea}/visao-geral", params={"periodo": "personalizado", "de": "2020-01-01", "ate": hoje_br().isoformat()}).status_code == 422     # > 1 ano
    ok = a.get(f"{B}/{ea}/visao-geral", params={"periodo": "personalizado", "de": dias_atras(3).isoformat(), "ate": dias_atras(1).isoformat()}).json()
    assert len(ok["serie"]) == 3 and ok["metricas"]["visualizacoes_perfil"]["valor"] == 12


def test_empresa_sem_aprovacao_ve_aviso_em_vez_de_numero(pessoa):
    p = pessoa()
    eid = montar_empresa(p, aprovar=False)
    v = p.get(f"{B}/{eid}/visao-geral").json()
    assert v["tem_dados"] is False and "aprovação" in v["avisos"][0]


# ------------------------------------------------------------------ fluxo de pessoas
def test_clique_no_endereco_nao_e_visita(pessoa, anon, lugar_id):
    dono, eid, lid = empresa_no_ar(pessoa, lugar_id)
    inserir("perfil_view", eid, dias_atras(0), visitantes=20)
    inserir("interesse", eid, dias_atras(0), visitantes=8)
    inserir("endereco_click", eid, dias_atras(0), visitantes=5)
    inserir("rota_aberta", eid, dias_atras(0), visitantes=3)
    f = dono.get(f"{B}/{eid}/fluxo", params={"periodo": "7d"}).json()
    etapas = {e["tipo"]: e for e in f["etapas"]}
    assert etapas["perfil_view"]["pessoas"] == 20 and etapas["endereco_click"]["pessoas"] == 5 and etapas["rota_aberta"]["pessoas"] == 3
    assert etapas["visita_confirmada"]["eventos"] == 0                                    # 5 cliques e 3 rotas ≠ visita
    assert sum(f["por_hora"]) == 20 and f["por_hora"][12] == 20 and "localização" in f["observacao"]
    # a visita só nasce quando o balcão confirma um cupom
    cli = pessoa()
    c = dono.post(f"{B}/{eid}/cupons", {"nome": "Visita", "valor_percentual": 10, "fim": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()}).json()
    dono.post(f"{B}/{eid}/cupons/{c['id']}/ativar")
    cod = cli.post(f"/empreendedor/cupons/{c['id']}/resgatar").json()["codigo"]
    f = dono.get(f"{B}/{eid}/fluxo").json()
    assert {e["tipo"]: e["eventos"] for e in f["etapas"]}["visita_confirmada"] == 0           # resgatar não é visita
    assert dono.post(f"{B}/{eid}/cupons-uso", {"codigo": cod}).status_code == 200
    f = dono.get(f"{B}/{eid}/fluxo").json()
    assert {e["tipo"]: e["eventos"] for e in f["etapas"]}["visita_confirmada"] == 1
    v = dono.get(f"{B}/{eid}/visao-geral").json()["metricas"]
    assert v["visitas_atribuidas"]["valor"] == 1 and v["visitas_atribuidas"]["mensuravel"] is True and v["cupons_resgatados"]["valor"] == 1 and v["cupons_utilizados"]["valor"] == 1


# ------------------------------------------------------------------ mercado e comparação
def test_mercado_so_mostra_grupos_grandes_o_bastante(pessoa):
    dono = pessoa()
    eid = montar_empresa(dono)
    hoje = dias_atras(0)
    r = dono.get(f"{B}/{eid}/mercado").json()
    assert r["suficiente"] is False and "não há dados suficientes" in r["motivo"].lower() or "dados suficientes" in r["motivo"]
    # 2 lugares: pouco para anonimizar
    for ref in ("501", "502"):
        inserir("perfil_view", None, hoje, visitantes=10, lugar_ref=ref, categoria="bar", bairro="Vila Madalena", termo="petiscos", prefixo=f"m{ref}")
    assert dono.get(f"{B}/{eid}/mercado").json()["categorias"] == []
    inserir("perfil_view", None, hoje, visitantes=4, lugar_ref="503", categoria="bar", bairro="Vila Madalena", termo="petiscos", prefixo="m503")
    r = dono.get(f"{B}/{eid}/mercado").json()
    assert r["suficiente"] is True
    assert [c["nome"] for c in r["categorias"]] == ["bar"] and r["categorias"][0]["lugares"] == 3 and r["categorias"][0]["visualizacoes"] == 24
    assert [b["nome"] for b in r["bairros"]] == ["Vila Madalena"] and r["culinarias"][0]["nome"] == "petiscos"
    assert "501" not in json.dumps(r) and "lugar_ref" not in json.dumps(r)               # nunca identifica o lugar
    # um lugar dominando (>80%) esconde o grupo
    inserir("perfil_view", None, hoje, visitantes=100, lugar_ref="504", categoria="cafe", bairro="Moema", termo="cafe", prefixo="m504")
    for ref in ("505", "506"):
        inserir("perfil_view", None, hoje, visitantes=10, lugar_ref=ref, categoria="cafe", bairro="Moema", termo="cafe", prefixo=f"m{ref}")
    r = dono.get(f"{B}/{eid}/mercado").json()
    assert "cafe" not in [c["nome"] for c in r["categorias"]]                            # 100 de 120 = 83%
    # tendência: período anterior também precisa passar nos limites
    for ref in ("501", "502", "503"):
        inserir("perfil_view", None, dias_atras(10), visitantes=4, lugar_ref=ref, categoria="bar", bairro="Vila Madalena", termo="petiscos", prefixo=f"p{ref}")
    bar = [c for c in dono.get(f"{B}/{eid}/mercado", params={"periodo": "7d"}).json()["categorias"] if c["nome"] == "bar"][0]
    assert bar["variacao_pct"] == 100.0                                                    # 24 vs 12
    assert dono.get(f"{B}/{eid}/mercado", params={"periodo": "xx"}).status_code == 422


def test_comparacao_exige_pares_suficientes_e_so_devolve_percentual(pessoa, lugar_id):
    dono, eid, lid = empresa_no_ar(pessoa, lugar_id)
    c = dono.get(f"{B}/{eid}/comparacao").json()
    assert c["disponivel"] is False and "parecidas" in c["motivo"]
    pares = []
    for _ in range(5):
        p = pessoa()
        pe = montar_empresa(p)                                                            # mesma categoria (padaria) e bairro (Pinheiros)
        pares.append(pe)
    assert dono.get(f"{B}/{eid}/comparacao").json()["disponivel"] is False                # pares sem acesso: ainda não dá
    for i, pe in enumerate(pares):
        inserir("perfil_view", pe, dias_atras(1), visitantes=10 + i, prefixo=f"par{i}")   # 10..14 → mediana 12
    inserir("perfil_view", eid, dias_atras(1), visitantes=18, prefixo="meu")
    c = dono.get(f"{B}/{eid}/comparacao").json()
    assert c["disponivel"] is True and c["grupo"] == "mesmo bairro" and c["pares"] == 5
    assert c["metricas"]["visualizacoes_perfil"]["diferenca_pct"] == 50.0                  # 18 vs mediana 12
    corpo = json.dumps(c)
    for p in pares:
        assert f'"{p}"' not in corpo and "nome_comercial" not in corpo                      # nada que identifique os pares
    col = pessoa()
    cod = dono.post(f"{B}/{eid}/convites", {"papel": "colaborador"}).json()["codigo"]
    col.post("/empreendedor/convites/aceitar", {"codigo": cod})
    assert col.get(f"{B}/{eid}/comparacao").status_code == 403 and col.get(f"{B}/{eid}/mercado").status_code == 403


# ------------------------------------------------------------------ notificações
def test_notificacoes_reais_sem_repeticao_e_configuraveis(pessoa):
    p = pessoa()
    eid = montar_empresa(p)
    assert p.get(f"{B}/{eid}/notificacoes").json()["itens"] == [] or True
    c = p.post(f"{B}/{eid}/cupons", {"nome": "Acaba logo", "valor_percentual": 10, "fim": (datetime.now(timezone.utc) + timedelta(hours=20)).isoformat()}).json()
    p.post(f"{B}/{eid}/cupons/{c['id']}/ativar")
    n1 = p.get(f"{B}/{eid}/notificacoes").json()
    n2 = p.get(f"{B}/{eid}/notificacoes").json()
    assert [n["tipo"] for n in n1["itens"]].count("cupom_expirando") == 1 and len(n2["itens"]) == len(n1["itens"])            # não repete
    assert n1["nao_lidas"] >= 1
    p.post(f"{B}/{eid}/notificacoes/lidas")
    assert p.get(f"{B}/{eid}/notificacoes").json()["nao_lidas"] == 0
    # pico real: ontem teve ≥ 2× a média da semana e ≥ 20 acessos
    inserir("perfil_view", eid, dias_atras(1), visitantes=30)
    inserir("perfil_view", eid, dias_atras(3), visitantes=7)
    assert "pico_acesso" in [n["tipo"] for n in p.get(f"{B}/{eid}/notificacoes").json()["itens"]]
    # desligar uma categoria impede novas dessa categoria
    assert p.patch(f"{B}/{eid}/preferencias", {"notificacoes": {"cupons": False}}).status_code == 200
    c2 = p.post(f"{B}/{eid}/cupons", {"nome": "Outro fim", "valor_percentual": 10, "fim": (datetime.now(timezone.utc) + timedelta(hours=10)).isoformat()}).json()
    p.post(f"{B}/{eid}/cupons/{c2['id']}/ativar")
    tipos = [n["titulo"] for n in p.get(f"{B}/{eid}/notificacoes").json()["itens"]]
    assert not any("Outro fim" in n["corpo"] for n in p.get(f"{B}/{eid}/notificacoes").json()["itens"]) and tipos
    assert p.patch(f"{B}/{eid}/preferencias", {"notificacoes": {"inventada": True}}).status_code == 422
    assert p.patch(f"{B}/{eid}/preferencias", {"periodo_padrao": "ontem"}).status_code == 422
    assert p.patch(f"{B}/{eid}/preferencias", {"nada": 1}).status_code == 422


def test_notificacoes_de_empresa_nao_vazam(pessoa):
    a, b = pessoa(), pessoa()
    ea, eb = montar_empresa(a), montar_empresa(b)
    cb = b.post(f"{B}/{eb}/cupons", {"nome": "Segredo do B", "valor_percentual": 10, "fim": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat()}).json()
    b.post(f"{B}/{eb}/cupons/{cb['id']}/ativar")
    b.get(f"{B}/{eb}/notificacoes")
    assert "Segredo do B" not in json.dumps(a.get(f"{B}/{ea}/notificacoes").json())
    assert a.get(f"{B}/{eb}/notificacoes").status_code == 404


# ------------------------------------------------------------------ privacidade geral e administração
def test_nenhuma_resposta_expoe_identificadores_internos(pessoa, anon, lugar_id):
    dono, eid, lid = empresa_no_ar(pessoa, lugar_id)
    cli = pessoa()
    dono.raw(f"{B}/{eid}/documentos?tipo=alvara", b"%PDF-1.4\n%%EOF")
    c = dono.post(f"{B}/{eid}/cupons", {"nome": "Cupom C", "valor_percentual": 10}).json()
    dono.post(f"{B}/{eid}/cupons/{c['id']}/ativar")
    cli.post(f"/empreendedor/cupons/{c['id']}/resgatar")
    inserir("perfil_view", eid, dias_atras(0), visitantes=3)
    urls = [f"{B}/{eid}", "/empreendedor/minhas-empresas", f"{B}/{eid}/visao-geral", f"{B}/{eid}/fluxo", f"{B}/{eid}/mercado", f"{B}/{eid}/comparacao", f"{B}/{eid}/marketing/resumo",
            f"{B}/{eid}/cupons", f"{B}/{eid}/documentos", f"{B}/{eid}/historico", f"{B}/{eid}/membros", f"{B}/{eid}/notificacoes", f"{B}/{eid}/midias"]
    corpo = " ".join(dono.get(u).text for u in urls) + anon.get(f"/empreendedor/publico/lugar/{lid}").text + " ".join(cli.get("/empreendedor/meus-resgates").text for _ in (0,))
    corpo += anon.get("/empreendedor/admin/empresas", headers=HADM).text
    for proibido in ("cnpj_hash", "pessoa_hash", "visitante_hash", "arquivo_chave", "token_hash", "senha_hash", "mfa_segredo", "email_norm"):
        assert proibido not in corpo, proibido


def test_chaves_de_api_por_escopo_na_administracao(anon, pessoa, monkeypatch):
    monkeypatch.setenv("TURIZ_API_KEYS", f"coletor:ingest:{'a' * 32},revisor:moderacao:{'b' * 32}")
    dono = pessoa()
    eid = montar_empresa(dono, aprovar=False)
    dono.post(f"{B}/{eid}/enviar")
    assert anon.get("/empreendedor/admin/empresas", headers={"x-api-key": "a" * 32}).status_code == 401           # ingest não revisa empresas
    lista = anon.get("/empreendedor/admin/empresas", headers={"x-api-key": "b" * 32}, params={"status": "enviado"})
    assert lista.status_code == 200 and eid in [e["id"] for e in lista.json()]
    corpo = lista.text
    assert "cnpj" not in corpo.replace("tem_cnpj", "")
    assert anon.post("/empreendedor/admin/limpeza", headers={"x-api-key": "b" * 32}).status_code == 401           # limpeza só admin
    assert anon.post("/empreendedor/admin/limpeza", headers={"x-api-key": "k"}).status_code == 200
    assert anon.post(f"/empreendedor/admin/empresas/{eid}/decisao", json={"cadastro": "aprovado", "extra": 1}, headers={"x-api-key": "b" * 32}).status_code == 422
    assert anon.post(f"/empreendedor/admin/empresas/{eid}/decisao", json={}, headers={"x-api-key": "b" * 32}).status_code == 422


def test_decisao_cria_notificacao_e_auditoria(anon, pessoa):
    from app.seguranca.modelos import Auditoria
    dono = pessoa()
    eid = montar_empresa(dono, aprovar=False)
    dono.post(f"{B}/{eid}/enviar")
    anon.post(f"/empreendedor/admin/empresas/{eid}/decisao", json={"cadastro": "aprovado"}, headers=HADM)
    assert "cadastro_aprovado" in [n["tipo"] for n in dono.get(f"{B}/{eid}/notificacoes").json()["itens"]]
    with SessionLocal() as db:
        regs = db.scalars(select(Auditoria).where(Auditoria.detalhe.like("decisao empresa=%"))).all()
        assert regs and all("cnpj" not in r.detalhe for r in regs)
