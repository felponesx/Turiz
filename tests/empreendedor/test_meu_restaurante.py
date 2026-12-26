"""Entrada com CNPJ + senha, equipe de 5 e nota conferida com o CNPJ. CNPJs sorteados em tempo de execução."""
from ajuda_empreendedor import SENHA, Pessoa, cnpj_aleatorio
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.empreendedor.modelos import Empresa
from app.main import app
from app.models import Lugar
from app.seguranca import notas


def _restaurante(dono, cnpj):
    r = dono.post("/empreendedor/empresas", json={"nome_comercial": "Casa Simulada", "categoria": "restaurante", "cnpj": cnpj})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _convidar(dono, eid, pessoa):
    r = dono.post(f"/empreendedor/empresas/{eid}/convites", json={"papel": "colaborador"})
    assert r.status_code == 201, r.text
    return pessoa.post("/empreendedor/convites/aceitar", json={"codigo": r.json()["codigo"]})


def _entrar(cnpj, senha):
    return TestClient(app, base_url="http://testserver").post("/empreendedor/entrar", json={"cnpj": cnpj, "senha": senha})


def test_entra_com_cnpj_e_senha_e_nao_revela_cadastro():
    cnpj, dono = cnpj_aleatorio(), Pessoa("dono-cnpj@exemplo.com")
    eid = _restaurante(dono, cnpj)
    r = _entrar(cnpj, SENHA)
    assert r.status_code == 200, r.text
    assert r.json()["empresa"] == {"id": eid, "nome": "Casa Simulada", "papel": "dono"}
    assert cnpj not in r.text
    errada, sem_cadastro = _entrar(cnpj, "outra senha qualquer"), _entrar(cnpj_aleatorio(), SENHA)
    assert errada.status_code == sem_cadastro.status_code == 401
    assert errada.json() == sem_cadastro.json()


def test_equipe_para_em_cinco_pessoas():
    cnpj, dono = cnpj_aleatorio(), Pessoa("dono5@exemplo.com")
    eid = _restaurante(dono, cnpj)
    for i in range(4):
        assert _convidar(dono, eid, Pessoa(f"equipe{i}@exemplo.com")).status_code == 200
    assert dono.post(f"/empreendedor/empresas/{eid}/convites", json={"papel": "colaborador"}).status_code == 409


def test_nota_confere_com_o_cnpj():
    cnpj = cnpj_aleatorio()
    chave43 = "3526" + "12" + cnpj + "65" + "001" + "000000001" + "1" + "00000001"
    nota = notas.validar(chave43 + str(notas._dv(chave43)))
    assert nota.hash_emitente == notas.hash_emitente(cnpj)
    assert nota.hash_emitente != notas.hash_emitente(cnpj_aleatorio())


def _nota(cnpj, numero):
    chave = "3526" + "12" + cnpj + "65" + "001" + f"{numero:09d}" + "1" + "00000001"
    return chave + str(notas._dv(chave))


def test_registro_da_nota_avisa_se_o_cnpj_confere():
    cnpj, dono = cnpj_aleatorio(), Pessoa("dono-nota@exemplo.com")
    eid = _restaurante(dono, cnpj)
    with SessionLocal() as db:                      # vínculo e selo são dados pela equipe do Turiz
        lugar = Lugar(nome="Casa Simulada", tipo="restaurante", lat=-23.5, lon=-46.6, fonte="teste", fonte_id="nota-1")
        db.add(lugar)
        db.flush()
        e = db.get(Empresa, eid)
        e.lugar_id, e.status_verificacao, lid = lugar.id, "verificada", lugar.id
        db.commit()
    cliente = Pessoa("cliente-nota@exemplo.com")
    certa = cliente.post("/xp/notas", json={"texto_qr": _nota(cnpj, 1), "lugar": f"api-{lid}"})
    outra = cliente.post("/xp/notas", json={"texto_qr": _nota(cnpj_aleatorio(), 2), "lugar": f"api-{lid}"})
    assert certa.status_code == outra.status_code == 201, certa.text + outra.text
    assert certa.json()["cnpj_confere"] is True
    assert outra.json()["cnpj_confere"] is False and outra.json()["status"] == "revisao"
