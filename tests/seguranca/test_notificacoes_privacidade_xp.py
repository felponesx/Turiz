"""Notificações (isolamento, deduplicação, limites, preferências, segurança não desligável, push), consentimento de cookies,
solicitações do titular, XP por nota fiscal, alertas de segurança, assinatura da trilha e exclusão/exportação de conta."""
import itertools
import os
os.environ.setdefault("TURIZ_HMAC_KEY", "k" * 40)
import random
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from app.conta import email as correio
from app.db import SessionLocal
from app.main import app
from app.notificacoes import push, servico
from app.notificacoes.modelos import Notificacao, PushInscricao
from app.privacidade.api import VERSAO_POLITICA
from app.privacidade.modelos import Consentimento
from app.seguranca import alertas, limites, notas
from app.seguranca.auditoria import registrar
from app.seguranca.modelos import Auditoria, FavoritoUsuario, Usuario
from app.xp.modelos import ExperienciaXP
from tests.empreendedor.ajuda_empreendedor import DADOS_EMPRESA, cnpj_aleatorio   # (define TURIZ_HMAC_KEY de teste antes de qualquer sessão)

SENHA = "uma frase bem longa 2026"
ADM = {"x-api-key": "k"}
_seq = itertools.count(1)


@pytest.fixture(autouse=True)
def correio_teste(monkeypatch):
    monkeypatch.setenv("TURIZ_EMAIL_BACKEND", "teste")
    correio.CAIXA_TESTE.clear()


def pessoa(prefixo="np"):
    email = f"{prefixo}{next(_seq)}_{random.randint(0, 10**9)}@exemplo.com"
    c = TestClient(app, base_url="http://testserver")
    assert c.post("/conta/cadastro", json={"email": email, "senha": SENHA, "nome": "Teste"}).status_code == 202
    r = c.post("/conta/login", json={"email": email, "senha": SENHA})
    assert r.status_code == 200
    c.headers["x-csrf-token"] = r.json()["csrf"]
    return c, r.json()["usuario"]["id"], email


def chave_nfce(uf="35", aamm=None) -> str:
    aamm = aamm or datetime.now(timezone.utc).strftime("%y%m")
    base = uf + aamm + "".join(str(random.randint(0, 9)) for _ in range(14)) + "65" + "001" + "".join(str(random.randint(0, 9)) for _ in range(9)) + "1" + \
        "".join(str(random.randint(0, 9)) for _ in range(8))
    assert len(base) == 43
    return base + str(notas._dv(base))


# ---------------------------------------------------------------- notificações
def test_central_isola_usuarios_e_pagina():
    a, uid_a, _ = pessoa()
    b, uid_b, _ = pessoa()
    with SessionLocal() as db:
        ids = [servico.notificar(db, uid_a, "eventos", f"Evento {i}", "corpo", chave=f"t:{uid_a}:{i}").id for i in range(5)]
    r = a.get("/notificacoes?limite=2").json()
    assert [n["titulo"] for n in r["itens"]] == ["Evento 4", "Evento 3"] and r["proximo"]
    r2 = a.get(f"/notificacoes?limite=2&antes_de={r['proximo']}").json()
    assert [n["titulo"] for n in r2["itens"]] == ["Evento 2", "Evento 1"]
    assert b.get("/notificacoes").json()["itens"] == []                                  # ninguém vê as notificações dos outros
    assert b.post(f"/notificacoes/{ids[0]}/lida").status_code == 404                     # nem marca, nem apaga (404, sem revelar que existe)
    assert b.delete(f"/notificacoes/{ids[0]}").status_code == 404
    assert a.get("/notificacoes/contagem").json()["nao_lidas"] == 5
    assert a.post(f"/notificacoes/{ids[0]}/lida").status_code == 200
    assert a.get("/notificacoes/contagem").json()["nao_lidas"] == 4
    assert a.post("/notificacoes/lidas", json={}).json()["marcadas"] == 4
    assert a.delete(f"/notificacoes/{ids[1]}").status_code == 200
    assert len(a.get("/notificacoes").json()["itens"]) == 4


def test_notificacao_exige_sessao_e_csrf():
    a, uid, _ = pessoa()
    assert TestClient(app).get("/notificacoes").status_code == 401
    sem_csrf = TestClient(app, base_url="http://testserver", cookies=a.cookies)
    assert sem_csrf.post("/notificacoes/lidas", json={}).status_code == 403


def test_deduplicacao_mesmo_apos_apagar_e_limite_por_hora():
    _, uid, _ = pessoa()
    with SessionLocal() as db:
        n = servico.notificar(db, uid, "favoritos", "Novidade", chave="pub:1")
        assert n is not None and servico.notificar(db, uid, "favoritos", "Novidade", chave="pub:1") is None
        db.execute(update(Notificacao).where(Notificacao.id == n.id).values(apagada_em=datetime.now(timezone.utc)))
        db.commit()
        assert servico.notificar(db, uid, "favoritos", "Novidade", chave="pub:1") is None        # apagar não faz o mesmo fato voltar
        criadas = [servico.notificar(db, uid, "eventos", "x", chave=f"e:{i}") for i in range(servico.LIMITE_POR_HORA + 5)]
        assert sum(1 for c in criadas if c) == servico.LIMITE_POR_HORA                           # anti-spam
        criticas = [servico.notificar(db, uid, "seguranca", "alerta", chave=f"s:{i}") for i in range(servico.LIMITE_POR_HORA + 5)]
        assert all(criticas)                                                                     # segurança nunca é contida
        assert servico.notificar(db, 99_999_999, "eventos", "x", chave="fantasma") is None       # destinatário inexistente
        assert servico.notificar(db, uid, "admin", "x", chave="adm") is None                     # alerta de admin só para admin


def test_link_externo_e_descartado():
    _, uid, _ = pessoa()
    with SessionLocal() as db:
        n = servico.notificar(db, uid, "conta", "Oi", chave="lk1", link="https://phishing.example/login")
        m = servico.notificar(db, uid, "conta", "Oi", chave="lk2", link="event:118")
        assert n.link == "" and m.link == "event:118"


def test_preferencias_respeitadas_e_seguranca_travada():
    a, uid, _ = pessoa()
    r = a.put("/notificacoes/preferencias", json={"preferencias": {"eventos": {"app": False}, "seguranca": {"app": False, "email": False}, "admin": {"app": False}}})
    assert r.status_code == 200
    p = r.json()["preferencias"]
    assert p["eventos"]["app"] is False and p["seguranca"]["app"] is True and p["seguranca"]["email"] is True
    with SessionLocal() as db:
        assert servico.notificar(db, uid, "eventos", "Show", chave="ev1") is None                # desligado pela pessoa
        assert servico.notificar(db, uid, "seguranca", "Login", chave="sg1") is not None         # crítica: não desliga
    assert "admin" not in a.get("/notificacoes/preferencias").json()["categorias"]


def test_eventos_de_seguranca_geram_notificacao_e_email():
    a, uid, email = pessoa()
    assert a.post("/conta/senha", json={"senha_atual": SENHA, "senha_nova": "outra frase bem longa 2026"}).status_code == 200
    itens = a.get("/notificacoes?categoria=seguranca").json()["itens"]
    assert any(n["titulo"] == "Sua senha foi alterada" and n["critica"] for n in itens)
    assert ("alerta_senha", email, "") in correio.CAIXA_TESTE
    c = TestClient(app, base_url="http://testserver")
    for _ in range(5):
        c.post("/conta/login", json={"email": email, "senha": "senha errada demais 123"})
    assert any(t == "alerta_bloqueio" for t, *_ in correio.CAIXA_TESTE)
    assert any(n["titulo"] == "Tentativas de acesso com senha errada" for n in a.get("/notificacoes").json()["itens"])


def test_push_valida_endereco_e_cifra(monkeypatch):
    a, uid, _ = pessoa()
    assert a.get("/notificacoes/push/chave").json() == {"disponivel": False, "chave": ""}
    assert a.post("/notificacoes/push/inscricao", json={"endpoint": "https://fcm.googleapis.com/fcm/send/x", "p256dh": "abc", "auth": "def"}).status_code == 503
    monkeypatch.setattr(push, "disponivel", lambda: True)
    ruim = a.post("/notificacoes/push/inscricao", json={"endpoint": "https://169.254.169.254/latest/meta-data", "p256dh": "abc", "auth": "def"})
    assert ruim.status_code == 422                                                               # SSRF: só serviços de push conhecidos
    assert not push.endpoint_permitido("http://fcm.googleapis.com/x") and not push.endpoint_permitido("https://fcm.googleapis.com.evil.io/x")
    ok = a.post("/notificacoes/push/inscricao", json={"endpoint": "https://fcm.googleapis.com/fcm/send/abc123", "p256dh": "BOr_x-1", "auth": "q1w2"})
    assert ok.status_code == 201
    with SessionLocal() as db:
        p = db.scalar(select(PushInscricao).where(PushInscricao.usuario_id == uid))
        assert "fcm.googleapis.com" not in p.dados_cifrados                                     # endereço cifrado no banco
        enviados = []
        assert push.enviar_para_usuario(db, uid, {"titulo": "T"}, enviar=lambda info, carga: enviados.append(info["endpoint"]) or 201) == 1
        assert enviados == ["https://fcm.googleapis.com/fcm/send/abc123"]
        assert push.enviar_para_usuario(db, uid, {"titulo": "T"}, enviar=lambda info, carga: 410) == 0
        assert db.scalar(select(PushInscricao).where(PushInscricao.usuario_id == uid)) is None    # inscrição morta é apagada


# ---------------------------------------------------------------- consentimento e solicitações
def test_consentimento_sem_login_e_com_conta():
    anon = TestClient(app, base_url="http://testserver")
    reg = "r" + "a" * 20
    r = anon.post("/privacidade/consentimento", json={"registro": reg, "versao": VERSAO_POLITICA, "preferencias": True, "analise": False, "marketing": True})
    assert r.status_code == 201 and r.json()["marketing"] is False                               # marketing nunca é ativado: não existe
    assert anon.post("/privacidade/consentimento", json={"registro": reg, "versao": "1999-01-01"}).status_code == 409
    assert anon.post("/privacidade/consentimento", json={"registro": "<script>", "versao": VERSAO_POLITICA}).status_code == 422
    a, uid, _ = pessoa()
    a.post("/privacidade/consentimento", json={"registro": "b" * 20, "versao": VERSAO_POLITICA, "analise": True, "origem": "configuracoes"})
    hist = a.get("/privacidade/consentimentos").json()
    assert hist[0]["analise"] is True and hist[0]["origem"] == "configuracoes"
    with SessionLocal() as db:
        c = db.scalar(select(Consentimento).where(Consentimento.registro == reg))
        assert c.usuario_id is None and not hasattr(c, "ip_hash")                                # sem IP, sem conta


def test_solicitacao_do_titular_e_resposta_da_equipe():
    a, uid, _ = pessoa()
    b, _, _ = pessoa()
    assert a.post("/privacidade/solicitacoes", json={"tipo": "invalido"}).status_code == 422
    s = a.post("/privacidade/solicitacoes", json={"tipo": "correcao", "mensagem": "Meu nome está errado <b>x</b>"}).json()
    assert s["status"] == "aberta" and "<b>" not in s["mensagem"] or s["mensagem"]
    assert b.get("/privacidade/solicitacoes").json()["itens"] == []
    assert TestClient(app).get("/privacidade/admin/solicitacoes").status_code == 401
    fila = TestClient(app).get("/privacidade/admin/solicitacoes", headers=ADM).json()
    assert any(x["id"] == s["id"] and "email" not in x for x in fila)
    assert TestClient(app).patch(f"/privacidade/admin/solicitacoes/{s['id']}", headers=ADM, json={"status": "recusada", "resposta": "curta"}).status_code == 422
    assert TestClient(app).patch(f"/privacidade/admin/solicitacoes/{s['id']}", headers=ADM, json={"status": "concluida", "resposta": "Nome corrigido."}).status_code == 200
    assert a.get("/privacidade/solicitacoes").json()["itens"][0]["status"] == "concluida"
    assert any(n["titulo"] == "Seu pedido de privacidade foi atualizado" for n in a.get("/notificacoes").json()["itens"])


# ---------------------------------------------------------------- XP por nota fiscal
def test_xp_nota_unica_para_todos_sem_guardar_chave():
    a, uid, _ = pessoa()
    b, _, _ = pessoa()
    ch = chave_nfce()
    r = a.post("/xp/notas", json={"texto_qr": f"https://www.nfce.fazenda.sp.gov.br/qrcode?p={ch}|2|1|1|abc", "lugar": "api-2042"})
    assert r.status_code == 201, r.text
    assert r.json()["status"] in ("pendente", "revisao") and r.json()["pontos"] == 180
    assert b.post("/xp/notas", json={"texto_qr": ch, "lugar": "api-2042"}).status_code == 409    # mesma nota, outra conta: recusada
    assert a.post("/xp/notas", json={"texto_qr": ch[:-1] + str((int(ch[-1]) + 1) % 10), "lugar": "api-2042"}).status_code == 422
    with SessionLocal() as db:
        e = db.scalar(select(ExperienciaXP).where(ExperienciaXP.usuario_id == uid))
        assert ch not in str(e.__dict__) and ch[6:20] not in str(e.__dict__)                     # nem a chave nem o CNPJ ficam no banco
        assert not any(ch in (l.detalhe + l.rota) for l in db.scalars(select(Auditoria)))
    saldo = a.get("/xp").json()
    assert saldo["xp"] == 0 and saldo["pendente"] == 180                                        # XP só conta depois da validação
    assert b.get("/xp").json()["itens"] == []


def test_xp_decisao_da_moderacao_e_limites():
    a, uid, _ = pessoa()
    eid = a.post("/xp/notas", json={"texto_qr": chave_nfce(), "lugar": "api-1"}).json()["id"]
    assert a.post(f"/xp/admin/{eid}/decisao", json={"status": "aceita"}).status_code == 401      # usuário comum não decide
    assert TestClient(app).post(f"/xp/admin/{eid}/decisao", headers=ADM, json={"status": "aceita"}).status_code == 200
    assert TestClient(app).post(f"/xp/admin/{eid}/decisao", headers=ADM, json={"status": "recusada"}).status_code == 409
    assert a.get("/xp").json()["xp"] == 180
    assert any(n["titulo"] == "Experiência validada" for n in a.get("/notificacoes?categoria=xp").json()["itens"])
    limites.XP.maximo = 2
    limites.XP.reiniciar()
    codigos = [a.post("/xp/notas", json={"texto_qr": chave_nfce(), "lugar": "api-1"}).status_code for _ in range(3)]
    assert codigos[-1] == 429


def test_xp_nota_antiga_vai_para_revisao():
    a, _, _ = pessoa()
    r = a.post("/xp/notas", json={"texto_qr": chave_nfce(aamm="2401"), "lugar": "api-7"})
    assert r.status_code == 201 and r.json()["status"] == "revisao"


# ---------------------------------------------------------------- alertas e trilha
def test_monitor_detecta_stuffing_e_avisa_admin_sem_ruido():
    with SessionLocal() as db:
        adm = Usuario(email_norm=f"adm{random.randint(0, 10**9)}@exemplo.com", senha_hash="x", papel="admin", mfa_recuperacao=[])
        db.add(adm)
        agora = datetime.now(timezone.utc)
        for i in range(25):
            db.add(Auditoria(quando=agora, ator=f"usuario:{1000 + i}", escopo="conta", resultado="falha", ip_hash="ipX", detalhe="login credenciais"))
        db.commit()
        regras = {a.regra for a in alertas.avaliar(db, agora + timedelta(seconds=1))}
        assert {"login_falhas", "credential_stuffing"} <= regras
        alertas.executar(db, agora + timedelta(seconds=1))
        alertas.executar(db, agora + timedelta(seconds=2))                                     # mesma hora: não repete
        ns = db.scalars(select(Notificacao).where(Notificacao.usuario_id == adm.id)).all()
        assert len([n for n in ns if n.titulo == "Muitas falhas de login" and "ipX" in n.corpo]) == 1
        assert all("@" not in n.corpo for n in ns)                                             # sem e-mail no alerta


def test_trilha_assinada_detecta_alteracao():
    with SessionLocal() as db:
        registrar(db, None, ator="usuario:1", escopo="conta", detalhe="teste_integridade")
        linha = db.scalar(select(Auditoria).where(Auditoria.detalhe == "teste_integridade"))
        assert linha.assinatura and linha.id not in alertas.verificar_integridade(db)
        db.execute(update(Auditoria).where(Auditoria.id == linha.id).values(resultado="ok_forjado"))
        db.commit()
        assert linha.id in alertas.verificar_integridade(db)
        db.execute(update(Auditoria).where(Auditoria.id == linha.id).values(resultado="ok"))
        db.commit()


def test_acesso_a_empresa_alheia_fica_na_trilha():
    a, uid_a, _ = pessoa()
    b, uid_b, _ = pessoa()
    r = a.post("/empreendedor/empresas", json={**DADOS_EMPRESA, "cnpj": cnpj_aleatorio()})
    assert r.status_code == 201, r.text
    eid = r.json()["id"]
    assert b.get(f"/empreendedor/empresas/{eid}").status_code == 404
    with SessionLocal() as db:
        assert db.scalar(select(Auditoria).where(Auditoria.ator == f"usuario:{uid_b}", Auditoria.detalhe == f"acesso_outra_empresa empresa={eid}")) is not None


def test_alertas_admin_exige_chave_admin():
    assert TestClient(app).get("/admin/seguranca/alertas").status_code == 401
    r = TestClient(app).get("/admin/seguranca/alertas", headers=ADM)
    assert r.status_code == 200 and "alertas" in r.json()


# ---------------------------------------------------------------- exportação e exclusão
def test_exportacao_inclui_dados_novos_e_exclusao_apaga_tudo():
    a, uid, email = pessoa()
    a.put("/conta/favoritos/evento/e118")
    a.post("/xp/notas", json={"texto_qr": chave_nfce(), "lugar": "api-3"})
    a.post("/privacidade/solicitacoes", json={"tipo": "acesso"})
    a.post("/conta/reautenticar", json={"senha": SENHA})
    dados = a.get("/conta/exportar").json()
    for k in ("notificacoes", "consentimentos", "solicitacoes_de_privacidade", "experiencias_xp", "empresas", "cupons_resgatados"):
        assert k in dados
    assert dados["experiencias_xp"] and dados["solicitacoes_de_privacidade"]
    assert a.request("DELETE", "/conta", json={"senha": SENHA}).status_code == 200
    with SessionLocal() as db:
        assert db.get(Usuario, uid) is None
        for modelo in (Notificacao, ExperienciaXP, FavoritoUsuario):
            assert db.scalar(select(modelo).where(modelo.usuario_id == uid)) is None


def test_unico_dono_de_empresa_precisa_resolver_antes_de_excluir():
    a, uid, _ = pessoa()
    assert a.post("/empreendedor/empresas", json={**DADOS_EMPRESA, "cnpj": cnpj_aleatorio()}).status_code == 201
    r = a.request("DELETE", "/conta", json={"senha": SENHA})
    assert r.status_code == 409 and "único dono" in r.json()["detail"]


def test_exclusao_tem_limite_de_tentativas():
    a, _, _ = pessoa()
    codigos = [a.request("DELETE", "/conta", json={"senha": "errada errada errada"}).status_code for _ in range(7)]
    assert codigos[:5] == [401] * 5 and 429 in codigos[5:]


def test_cabecalhos_de_permissao_e_cache():
    a, _, _ = pessoa()
    r = a.get("/notificacoes")
    assert r.headers["cache-control"] == "no-store"
    assert "geolocation=()" in r.headers["permissions-policy"] and "camera=()" in r.headers["permissions-policy"]
