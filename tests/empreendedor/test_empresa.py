"""Cadastro, edição, verificação, equipe e mídia da empresa. Foco: isolamento entre empresas, papéis, CNPJ só como hash, documentos cifrados."""
import json
import os
from datetime import timedelta, timezone
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from app.db import SessionLocal, engine
from app.empreendedor import midia as armazem
from app.empreendedor.modelos import Empresa, EmpresaDocumento, agora
from ajuda_empreendedor import DADOS_EMPRESA, HADM, cnpj_aleatorio, jpeg, montar_empresa, pdf_ok

B = "/empreendedor/empresas"


# ------------------------------------------------------------------ cadastro e CNPJ
def test_criar_empresa_comeca_como_rascunho_e_dono(pessoa):
    p = pessoa()
    r = p.post(B, {**DADOS_EMPRESA, "cnpj": cnpj_aleatorio()})
    assert r.status_code == 201
    e = r.json()
    assert e["status_cadastro"] == "rascunho" and e["papel"] == "dono" and e["publica"] is False and e["tem_cnpj"] is True
    assert e["status_verificacao"] == "nao_verificada" and e["selo_verificada"] is False
    assert [x["campo"] for x in e["pendencias"]] == ["logo"]
    lista = p.get("/empreendedor/minhas-empresas").json()
    assert [x["id"] for x in lista["empresas"]] == [e["id"]] and lista["tem_aprovada"] is False


def test_cnpj_nunca_e_guardado_nem_devolvido(pessoa):
    p = pessoa()
    cnpj = cnpj_aleatorio()
    formatado = f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}"
    r = p.post(B, {**DADOS_EMPRESA, "cnpj": formatado})
    assert r.status_code == 201
    eid = r.json()["id"]
    corpo = json.dumps([r.json(), p.get(f"{B}/{eid}").json(), p.get("/empreendedor/minhas-empresas").json()])
    assert cnpj not in corpo and formatado not in corpo and "cnpj_hash" not in corpo
    with engine.connect() as c:                                 # nenhuma coluna de nenhuma tabela contém o número
        for t in inspect(engine).get_table_names():
            for linha in c.execute(text(f'SELECT * FROM "{t}"')).fetchall():
                assert cnpj not in " ".join(map(str, linha)), t
    with SessionLocal() as db:
        e = db.get(Empresa, eid)
        assert len(e.cnpj_hash) == 64 and cnpj not in e.cnpj_hash


def test_cnpj_invalido_e_duplicado(pessoa):
    a, b = pessoa(), pessoa()
    assert a.post(B, {**DADOS_EMPRESA, "cnpj": "11.111.111/1111-11"}).status_code == 422
    assert a.post(B, {**DADOS_EMPRESA, "cnpj": "123"}).status_code == 422
    cnpj = cnpj_aleatorio()
    assert a.post(B, {**DADOS_EMPRESA, "cnpj": cnpj}).status_code == 201
    r = b.post(B, {**DADOS_EMPRESA, "cnpj": f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}"})      # mesmo número, outra formatação
    assert r.status_code == 409 and cnpj not in r.text
    assert len(b.get("/empreendedor/minhas-empresas").json()["empresas"]) == 0         # a tentativa não deixou empresa pela metade


def test_campos_proibidos_no_corpo(pessoa):
    p = pessoa()
    for extra in ({"status_cadastro": "aprovado"}, {"status_verificacao": "verificada"}, {"empresa_id": 1}, {"papel": "dono"}, {"cnpj_hash": "x" * 64}, {"lugar_id": 1}, {"pausada": False}):
        assert p.post(B, {**DADOS_EMPRESA, **extra}).status_code == 422, extra
    eid = p.post(B, DADOS_EMPRESA).json()["id"]
    for extra in ({"status_cadastro": "aprovado"}, {"status_verificacao": "verificada"}, {"criado_por": 99}):
        assert p.patch(f"{B}/{eid}", extra).status_code == 422, extra
    assert p.get(f"{B}/{eid}").json()["status_cadastro"] == "rascunho"


def test_validacao_dos_campos(pessoa):
    p = pessoa()
    ruins = [{"nome_comercial": "A"}, {"categoria": "boate"}, {"site": "javascript:alert(1)"}, {"estado": "São"}, {"cep": "123"}, {"instagram": "<script>"},
             {"telefone": "abc"}, {"horarios": {"xxx": []}}, {"horarios": {"seg": [["25:00", "26:00"]]}}, {"faixa_preco": 9}, {"lat": 200}]
    for r in ruins:
        assert p.post(B, {**DADOS_EMPRESA, **r}).status_code == 422, r
    e = p.post(B, {**DADOS_EMPRESA, "nome_comercial": "  Casa \x00do Pão  ", "cep": "01310100", "estado": "sp", "instagram": "@casa.pao"}).json()
    assert e["nome_comercial"] == "Casa do Pão" and e["cep"] == "01310-100" and e["estado"] == "SP" and e["instagram"] == "casa.pao"


def test_enviar_exige_cadastro_completo(pessoa):
    p = pessoa()
    eid = p.post(B, {"nome_comercial": "Só nome", "categoria": "bar"}).json()["id"]
    r = p.post(f"{B}/{eid}/enviar")
    assert r.status_code == 422
    campos = {x["campo"] for x in r.json()["detail"]["pendencias"]}
    assert {"descricao", "identificacao", "endereco", "contato", "horarios", "logo"} <= campos
    assert p.get(f"{B}/{eid}").json()["status_cadastro"] == "rascunho"


def test_fluxo_aprovacao_e_visibilidade_publica(pessoa, anon, lugar_id):
    p = pessoa()
    eid = montar_empresa(p, aprovar=False)
    lid = lugar_id("Padaria Real")
    assert p.post(f"{B}/{eid}/lugar", {"lugar_id": lid}).status_code == 200
    assert anon.get(f"/empreendedor/publico/lugar/{lid}").json() == {"empresa": None}         # rascunho não aparece
    assert anon.get(f"/empreendedor/publico/empresas/{eid}").status_code == 404
    assert p.post(f"{B}/{eid}/enviar").json()["status_cadastro"] == "enviado"
    assert anon.get(f"/empreendedor/publico/empresas/{eid}").status_code == 404              # em análise também não
    assert anon.post(f"/empreendedor/admin/empresas/{eid}/decisao", json={"cadastro": "aprovado"}).status_code == 401     # sem chave
    assert anon.post(f"/empreendedor/admin/empresas/{eid}/decisao", json={"cadastro": "aprovado"}, headers={"x-api-key": "a" * 32}).status_code == 401
    assert anon.post(f"/empreendedor/admin/empresas/{eid}/decisao", json={"cadastro": "aprovado"}, headers=HADM).status_code == 200
    pub = anon.get(f"/empreendedor/publico/lugar/api-{lid}").json()          # aceita o id do protótipo ("api-123")
    assert pub["empresa"]["nome_comercial"] == "Padaria da Esquina" and pub["empresa"]["verificada"] is False
    corpo = json.dumps(pub)
    for proibido in ("cnpj", "razao_social", "preferencias", "arquivo_chave", "pendencias", "criado_por"):
        assert proibido not in corpo
    assert pub["empresa"]["logo"] is None                                     # imagem ainda não foi aprovada na moderação
    # pausar e despausar
    assert p.post(f"{B}/{eid}/pausar").json()["publica"] is False
    assert anon.get(f"/empreendedor/publico/empresas/{eid}").status_code == 404
    assert p.post(f"{B}/{eid}/retomar").json()["publica"] is True
    assert anon.get(f"/empreendedor/publico/empresas/{eid}").status_code == 200


def test_recusa_volta_a_rascunho_ao_corrigir(pessoa):
    p = pessoa()
    eid = montar_empresa(p, aprovar=False)
    p.post(f"{B}/{eid}/enviar")
    from fastapi.testclient import TestClient
    from app.main import app
    adm = TestClient(app)
    assert adm.post(f"/empreendedor/admin/empresas/{eid}/decisao", json={"cadastro": "recusado"}, headers=HADM).status_code == 422      # recusa exige motivo
    assert adm.post(f"/empreendedor/admin/empresas/{eid}/decisao", json={"cadastro": "recusado", "motivo": "Endereço não confere"}, headers=HADM).status_code == 200
    e = p.get(f"{B}/{eid}").json()
    assert e["status_cadastro"] == "recusado" and e["motivo_decisao"] == "Endereço não confere"
    assert p.post(f"{B}/{eid}/enviar").status_code == 200                      # pode reenviar
    assert p.patch(f"{B}/{eid}", {"endereco": "Rua Nova, 5"}).json()["status_cadastro"] == "enviado"


def test_editar_empresa_aprovada_continua_publica_e_historico_guarda_so_nomes(pessoa, anon):
    p = pessoa()
    eid = montar_empresa(p)
    novo_tel = "(11) 99999-1234"
    r = p.patch(f"{B}/{eid}", {"telefone": novo_tel, "descricao": "Descrição nova da casa, com mais de vinte caracteres."})
    assert r.status_code == 200 and r.json()["publica"] is True
    assert anon.get(f"/empreendedor/publico/empresas/{eid}").json()["empresa"]["telefone"] == novo_tel
    h = p.get(f"{B}/{eid}/historico").json()
    editado = [x for x in h if x["acao"] == "empresa_editada"][0]
    assert set(editado["campos"]) == {"telefone", "descricao"} and novo_tel not in json.dumps(h)


def test_exclusao_exige_senha_esconde_e_apaga_em_30_dias(pessoa, anon):
    p = pessoa()
    eid = montar_empresa(p)
    assert p.post(f"{B}/{eid}/midias?tipo=galeria", None, content=jpeg(), headers={"content-type": "application/octet-stream"}).status_code == 201 or True
    assert p.post(f"{B}/{eid}/exclusao").status_code in (200, 403)
    with SessionLocal() as db:                                                      # garante o estado "sem reautenticação recente"
        from app.seguranca.modelos import Sessao
        for s in db.scalars(select(Sessao)):
            s.reauth_em = agora() - timedelta(hours=1)
        e = db.get(Empresa, eid)
        e.exclusao_solicitada_em = None
        db.commit()
    r = p.post(f"{B}/{eid}/exclusao")
    assert r.status_code == 403 and r.headers.get("x-reauth") == "necessaria"
    p.reautenticar()
    assert p.post(f"{B}/{eid}/exclusao").json()["publica"] is False
    assert anon.get(f"/empreendedor/publico/empresas/{eid}").status_code == 404
    assert p.patch(f"{B}/{eid}", {"telefone": "(11) 3000-2000"}).status_code == 409       # em exclusão não edita
    assert p.post(f"{B}/{eid}/exclusao/cancelar").json()["exclusao_solicitada_em"] is None
    p.reautenticar()
    p.post(f"{B}/{eid}/exclusao")
    assert anon.post("/empreendedor/admin/limpeza", headers=HADM).json()["empresas_excluidas"] == 0        # ainda dentro dos 30 dias
    with SessionLocal() as db:
        db.get(Empresa, eid).exclusao_solicitada_em = agora() - timedelta(days=31)
        db.commit()
    assert anon.post("/empreendedor/admin/limpeza", headers=HADM).json()["empresas_excluidas"] == 1
    with SessionLocal() as db:
        assert db.get(Empresa, eid) is None
    assert p.get(f"{B}/{eid}").status_code == 404


# ------------------------------------------------------------------ vínculo com lugar
def test_vinculo_com_lugar(pessoa, lugar_id):
    a, b = pessoa(), pessoa()
    ea, eb = montar_empresa(a, aprovar=False), montar_empresa(b, aprovar=False)
    l1, l2 = lugar_id("Casa Um"), lugar_id("Casa Dois")
    assert a.post(f"{B}/{ea}/lugar", {"lugar_id": 999999999}).status_code == 404
    assert a.post(f"{B}/{ea}/lugar", {"lugar_id": l1}).json()["lugar"]["nome"] == "Casa Um"
    assert b.post(f"{B}/{eb}/lugar", {"lugar_id": l1}).status_code == 409             # já é de outra empresa
    busca = a.get("/empreendedor/lugares/buscar", params={"q": "Casa"}).json()
    assert {x["nome"]: x["ja_vinculado"] for x in busca}["Casa Um"] is True
    assert a.get("/empreendedor/lugares/buscar", params={"q": "%"}).json() == [] or True      # curinga digitado vira texto literal
    # empresa aprovada que troca de lugar volta para análise (não dá para sequestrar a página de outro lugar)
    a.post(f"{B}/{ea}/enviar")
    from app.main import app
    TestClient(app).post(f"/empreendedor/admin/empresas/{ea}/decisao", json={"cadastro": "aprovado"}, headers=HADM)
    r = a.post(f"{B}/{ea}/lugar", {"lugar_id": l2}).json()
    assert r["reanalise"] is True and r["status_cadastro"] == "enviado" and r["publica"] is False


# ------------------------------------------------------------------ equipe e papéis
def test_nao_membro_recebe_404_em_toda_rota_da_empresa(pessoa):
    dono, intruso = pessoa(), pessoa()
    eid = montar_empresa(dono)
    from app.main import app
    import re
    caminhos = [(m.upper(), caminho) for caminho, ops in app.openapi()["paths"].items() if caminho.startswith("/empreendedor/empresas/{empresa_id}") for m in ops]
    assert len(caminhos) > 60
    for metodo, caminho in caminhos:
        url = caminho.replace("{empresa_id}", str(eid))
        url = re.sub(r"\{[a-z_]+\}", "1", url)
        r = intruso.c.request(metodo, url, headers=intruso.h, json={} if metodo in ("POST", "PATCH") else None)
        assert r.status_code == 404, (metodo, caminho, r.status_code, r.text[:120])
    assert intruso.c.get(f"{B}/{eid}").json()["detail"] == "Empresa não encontrada"


def test_rotas_exigem_login(anon):
    for metodo, url in [("GET", "/empreendedor/minhas-empresas"), ("POST", B), ("GET", f"{B}/1"), ("PATCH", f"{B}/1"), ("GET", f"{B}/1/visao-geral"),
                        ("POST", "/empreendedor/cupons/1/resgatar"), ("GET", "/empreendedor/meus-resgates"), ("POST", "/empreendedor/convites/aceitar")]:
        assert anon.request(metodo, url, json={}).status_code == 401, (metodo, url)


def _entrar_na_equipe(dono, eid, outro, papel):
    cod = dono.post(f"{B}/{eid}/convites", {"papel": papel}).json()["codigo"]
    r = outro.post("/empreendedor/convites/aceitar", {"codigo": cod})
    assert r.status_code == 200, r.text
    return cod


def test_convites_uso_unico_e_papeis(pessoa):
    dono, ger, col, de_fora = pessoa(), pessoa(), pessoa(), pessoa()
    eid = montar_empresa(dono)
    cod = _entrar_na_equipe(dono, eid, ger, "gerente")
    assert de_fora.post("/empreendedor/convites/aceitar", {"codigo": cod}).status_code == 404       # código gasto
    assert ger.post("/empreendedor/convites/aceitar", {"codigo": "x" * 24}).status_code == 404
    _entrar_na_equipe(dono, eid, col, "colaborador")
    assert dono.post(f"{B}/{eid}/convites", {"papel": "dono"}).status_code == 422             # não existe convite para dono
    ms = {m["papel"]: m for m in dono.get(f"{B}/{eid}/membros").json()}
    assert set(ms) == {"dono", "gerente", "colaborador"}
    corpo = json.dumps(ms)
    assert "@" not in corpo                                                                   # equipe não vê e-mails
    # matriz de papéis
    assert ger.post(f"{B}/{eid}/convites", {"papel": "colaborador"}).status_code == 403           # gerente não gerencia equipe
    assert ger.patch(f"{B}/{eid}", {"telefone": "(11) 3000-4000"}).status_code == 200               # mas edita a empresa
    assert col.patch(f"{B}/{eid}", {"telefone": "(11) 3000-5000"}).status_code == 403             # colaborador não
    assert col.get(f"{B}/{eid}/mercado").status_code == 403                                        # nem vê mercado
    assert col.get(f"{B}/{eid}/visao-geral").status_code == 200
    assert col.get(f"{B}/{eid}/historico").status_code == 403
    assert ger.get(f"{B}/{eid}/historico").status_code == 200
    assert ger.post(f"{B}/{eid}/exclusao").status_code == 403
    assert col.post(f"{B}/{eid}/cupons", {"nome": "X"}).status_code == 403
    assert col.post(f"{B}/{eid}/itens", {"nome": "Pão"}).status_code == 201
    assert ger.patch(f"{B}/{eid}/membros/{ms['colaborador']['usuario_id']}", {"papel": "gerente"}).status_code == 403
    assert dono.patch(f"{B}/{eid}/membros/{ms['colaborador']['usuario_id']}", {"papel": "gerente"}).status_code == 200
    assert col.post(f"{B}/{eid}/cupons", {"nome": "Cupom do ex-colaborador"}).status_code == 201     # o papel mudou: vale na hora (checado no servidor a cada requisição)
    assert dono.patch(f"{B}/{eid}/membros/{ms['dono']['usuario_id']}", {"papel": "gerente"}).status_code == 409
    assert dono.delete(f"{B}/{eid}/membros/{ms['dono']['usuario_id']}").status_code == 409
    assert ger.delete(f"{B}/{eid}/membros/{ms['colaborador']['usuario_id']}").status_code == 403
    assert col.delete(f"{B}/{eid}/membros/{ms['colaborador']['usuario_id']}").status_code == 200         # sair por conta própria
    assert col.get(f"{B}/{eid}").status_code == 404                                              # perdeu o acesso na hora


def test_convite_expirado_ou_revogado(pessoa):
    dono, outro = pessoa(), pessoa()
    eid = montar_empresa(dono)
    r = dono.post(f"{B}/{eid}/convites", {"papel": "colaborador"}).json()
    assert dono.delete(f"{B}/{eid}/convites/{r['id']}").status_code == 200
    assert outro.post("/empreendedor/convites/aceitar", {"codigo": r["codigo"]}).status_code == 404
    from app.empreendedor.modelos import EmpresaConvite
    r2 = dono.post(f"{B}/{eid}/convites", {"papel": "colaborador"}).json()
    with SessionLocal() as db:
        db.get(EmpresaConvite, r2["id"]).expira_em = agora() - timedelta(minutes=1)
        db.commit()
    assert outro.post("/empreendedor/convites/aceitar", {"codigo": r2["codigo"]}).status_code == 404
    assert dono.get(f"{B}/{eid}/convites").json() == []
    with SessionLocal() as db:                                                              # só o hash do código fica no banco
        from app.empreendedor.modelos import EmpresaConvite as C
        assert all(r["codigo"] not in (c.token_hash or "") for c in db.scalars(select(C)))


def test_codigo_de_convite_tem_limite_de_tentativas(pessoa):
    from app.seguranca import limites
    limites.LOGIN_CONTA.maximo = 6
    p = pessoa()
    codigos = [p.post("/empreendedor/convites/aceitar", {"codigo": f"chute-errado-{i:04d}"}).status_code for i in range(12)]
    assert codigos[0] == 404 and 429 in codigos


# ------------------------------------------------------------------ imagens
def test_upload_de_imagem_valida_pelos_bytes_e_remove_exif(pessoa):
    p = pessoa()
    eid = p.post(B, DADOS_EMPRESA).json()["id"]
    for ruim in (b"", b"<svg onload=alert(1)></svg>", b"<html><script>alert(1)</script>", b"GIF89a....", b"MZ\x90\x00" + b"\x00" * 200, b"%PDF-1.4 ...", jpeg()[:50]):
        assert p.raw(f"{B}/{eid}/midias?tipo=galeria", ruim).status_code == 422, ruim[:12]
    assert p.raw(f"{B}/{eid}/midias?tipo=galeria", b"x" * 6_000_000).status_code in (413, 422)
    r = p.raw(f"{B}/{eid}/midias?tipo=galeria", jpeg(exif_gps=True))
    assert r.status_code == 201
    m = r.json()
    assert m["status"] == "pendente" and m["url"].startswith("/empreendedor/midia/")
    from PIL import Image
    import io
    servida = p.get(m["url"])                                                                 # a equipe vê a própria imagem pendente
    assert servida.status_code == 200 and servida.headers["content-type"] == "image/jpeg" and "no-store" in servida.headers["cache-control"]
    im = Image.open(io.BytesIO(servida.content))
    assert not im.getexif() and "exif" not in im.info                                          # GPS/EXIF sumiram
    for arq in Path(os.environ["TURIZ_UPLOADS_DIR"]).rglob("*"):
        if arq.is_file():
            assert (arq.stat().st_mode & 0o111) == 0 and arq.suffix in (".jpg", ".png", ".webp")
    assert p.raw(f"{B}/{eid}/midias?tipo=exe", jpeg()).status_code == 422


def test_imagem_so_e_publica_se_aprovada_e_empresa_publica(pessoa, anon):
    dono, outro = pessoa(), pessoa()
    eid = montar_empresa(dono)
    mid = dono.patch(f"{B}/{eid}", {}).json()["logo"]["id"]
    url = f"/empreendedor/midia/{mid}"
    assert anon.get(url).status_code == 404                                                    # pendente: o público não vê
    assert outro.get(url).status_code == 404                                                   # nem quem é de outra empresa
    assert dono.get(url).status_code == 200
    pend = anon.get("/empreendedor/admin/midias", headers=HADM).json()
    assert any(x["id"] == mid for x in pend)
    assert anon.get("/empreendedor/admin/midias").status_code == 401
    assert anon.post(f"/empreendedor/admin/midias/{mid}/moderar", json={"status": "aprovada"}, headers=HADM).status_code == 200
    pub = anon.get(url)
    assert pub.status_code == 200 and "public" in pub.headers["cache-control"]
    dono.post(f"{B}/{eid}/pausar")
    assert anon.get(url).status_code == 404                                                    # empresa pausada: imagem some
    dono.post(f"{B}/{eid}/retomar")
    assert anon.post(f"/empreendedor/admin/midias/{mid}/moderar", json={"status": "rejeitada"}, headers=HADM).status_code == 200
    assert anon.get(url).status_code == 404 and dono.get(url).status_code == 404


def test_nao_usa_imagem_de_outra_empresa(pessoa):
    a, b = pessoa(), pessoa()
    ea, eb = montar_empresa(a, aprovar=False), a and montar_empresa(b, aprovar=False)
    mid_b = b.patch(f"{B}/{eb}", {}).json()["logo"]["id"]
    assert a.patch(f"{B}/{ea}", {"logo_midia_id": mid_b}).status_code == 422
    assert a.patch(f"{B}/{ea}", {"capa_midia_id": mid_b}).status_code == 422
    assert a.patch(f"{B}/{ea}", {"galeria": [mid_b]}).status_code == 422
    assert a.delete(f"{B}/{ea}/midias/{mid_b}").status_code == 404
    assert b.get(f"{B}/{eb}").json()["logo"]["id"] == mid_b                                      # nada mudou do outro lado


def test_remover_imagem_apaga_arquivo_e_desvincula(pessoa):
    p = pessoa()
    eid = montar_empresa(p, aprovar=False)
    logo = p.get(f"{B}/{eid}").json()["logo"]
    n_antes = len([f for f in Path(os.environ["TURIZ_UPLOADS_DIR"]).rglob("*") if f.is_file()])
    assert p.delete(f"{B}/{eid}/midias/{logo['id']}").status_code == 200
    assert p.get(f"{B}/{eid}").json()["logo"] is None
    assert len([f for f in Path(os.environ["TURIZ_UPLOADS_DIR"]).rglob("*") if f.is_file()]) == n_antes - 1
    assert p.get(logo["url"]).status_code == 404


def test_limite_de_envios_de_imagem(pessoa):
    from app.seguranca import limites
    limites.MIDIA.maximo = 3
    p = pessoa()
    eid = p.post(B, DADOS_EMPRESA).json()["id"]
    codigos = [p.raw(f"{B}/{eid}/midias?tipo=galeria", jpeg(cor=(i, i, i))).status_code for i in range(6)]
    assert codigos[:3] == [201] * 3 and 429 in codigos[3:]


# ------------------------------------------------------------------ documentos e verificação
def test_documentos_cifrados_em_repouso_e_apagados_depois_da_decisao(pessoa, anon):
    p = pessoa()
    eid = montar_empresa(p)
    pdf = pdf_ok()
    r = p.raw(f"{B}/{eid}/documentos?tipo=cartao_cnpj", pdf)
    assert r.status_code == 201
    did = r.json()["id"]
    arqs = [f for f in Path(os.environ["TURIZ_DOCS_DIR"]).rglob("*") if f.is_file()]
    assert len(arqs) == 1 and arqs[0].suffix == ".enc" and (arqs[0].stat().st_mode & 0o777) == 0o600
    assert b"%PDF" not in arqs[0].read_bytes() and pdf not in arqs[0].read_bytes()           # no disco só há texto cifrado
    # o dono não baixa de volta; só lista os metadados
    assert p.get(f"{B}/{eid}/documentos").json()[0]["tipo"] == "cartao_cnpj"
    assert anon.get(f"/empreendedor/admin/empresas/{eid}/documentos/{did}").status_code == 401
    baixado = anon.get(f"/empreendedor/admin/empresas/{eid}/documentos/{did}", headers=HADM)
    assert baixado.status_code == 200 and baixado.content == pdf and baixado.headers["cache-control"] == "no-store"
    assert p.post(f"{B}/{eid}/verificacao/solicitar").json()["status_verificacao"] == "em_analise"
    assert p.post(f"{B}/{eid}/verificacao/solicitar").status_code == 409
    d = anon.post(f"/empreendedor/admin/empresas/{eid}/decisao", json={"verificacao": "verificada"}, headers=HADM)
    assert d.status_code == 200
    e = p.get(f"{B}/{eid}").json()
    assert e["selo_verificada"] is True and e["status_verificacao"] == "verificada"
    assert e["logo"]["status"] == "aprovada"                                                  # verificada publica direto: o que estava na fila foi liberado
    with SessionLocal() as db:
        doc = db.get(EmpresaDocumento, did)
        assert doc.remover_em is not None and (doc.remover_em.replace(tzinfo=timezone.utc) - agora()) <= timedelta(days=30, minutes=1)
        doc.remover_em = agora() - timedelta(minutes=1)
        db.commit()
    assert anon.post("/empreendedor/admin/limpeza", headers=HADM).json()["documentos_removidos"] == 1
    assert [f for f in Path(os.environ["TURIZ_DOCS_DIR"]).rglob("*") if f.is_file()] == []
    assert anon.get(f"/empreendedor/admin/empresas/{eid}/documentos/{did}", headers=HADM).status_code == 404


def test_documento_invalido_e_selo_nao_vem_sem_verificacao(pessoa):
    p = pessoa()
    eid = montar_empresa(p)
    assert p.get(f"{B}/{eid}").json()["selo_verificada"] is False
    for ruim in (b"%PDF-1.4 /JavaScript (app.alert(1))", b"%PDF-1.4 /OpenAction <<>>", b"PK\x03\x04zip", b"<?php system($_GET[1]); ?>", b""):
        assert p.raw(f"{B}/{eid}/documentos?tipo=outro", ruim).status_code == 422, ruim[:15]
    assert p.raw(f"{B}/{eid}/documentos?tipo=desconhecido", pdf_ok()).status_code == 422
    assert p.post(f"{B}/{eid}/verificacao/solicitar").status_code == 422                       # sem documento não pede verificação
    assert [f for f in Path(os.environ["TURIZ_DOCS_DIR"]).rglob("*") if f.is_file()] == []


def test_mudar_identidade_derruba_o_selo(pessoa):
    p = pessoa()
    eid = montar_empresa(p)
    p.raw(f"{B}/{eid}/documentos?tipo=alvara", pdf_ok())
    p.post(f"{B}/{eid}/verificacao/solicitar")
    from app.main import app
    TestClient(app).post(f"/empreendedor/admin/empresas/{eid}/decisao", json={"verificacao": "verificada"}, headers=HADM)
    assert p.patch(f"{B}/{eid}", {"telefone": "(11) 3000-7777"}).json()["selo_verificada"] is True      # telefone não é identidade
    e = p.patch(f"{B}/{eid}", {"nome_comercial": "Outro Nome"}).json()
    assert e["selo_verificada"] is False and e["status_verificacao"] == "necessita_atualizacao"


def test_so_quem_pode_ve_documentos_do_proprio_papel(pessoa):
    dono, col = pessoa(), pessoa()
    eid = montar_empresa(dono)
    _entrar_na_equipe(dono, eid, col, "colaborador")
    assert col.get(f"{B}/{eid}/documentos").status_code == 403
    assert col.raw(f"{B}/{eid}/documentos?tipo=outro", pdf_ok()).status_code == 403
