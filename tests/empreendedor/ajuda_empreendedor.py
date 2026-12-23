"""Fixtures do painel empresarial: usuários reais (cadastro + login), CNPJ gerado em tempo de execução (nenhum CNPJ fica escrito no repositório),
imagens e PDFs gerados na hora e diretórios de upload temporários."""
import io
import itertools
import os
import random
from fastapi.testclient import TestClient
from PIL import Image

os.environ.setdefault("TURIZ_HMAC_KEY", "k" * 40)
SENHA = "uma frase bem longa 2026"
HADM = {"x-api-key": "k"}
_n = itertools.count(1)


def cnpj_aleatorio() -> str:
    """CNPJ com dígitos verificadores corretos, sorteado agora (nunca escrito em arquivo)."""
    base = [random.randint(0, 9) for _ in range(8)] + [0, 0, 0, 1]
    def dv(nums):
        pesos = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] if len(nums) == 12 else [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        r = sum(a * b for a, b in zip(nums, pesos)) % 11
        return 0 if r < 2 else 11 - r
    base.append(dv(base))
    base.append(dv(base))
    s = "".join(map(str, base))
    return s if len(set(s)) > 1 else cnpj_aleatorio()


def jpeg(cor=(200, 120, 40), tam=(320, 240), exif_gps=False) -> bytes:
    im = Image.new("RGB", tam, cor)
    buf = io.BytesIO()
    if exif_gps:
        exif = Image.Exif()
        exif[0x010F] = "CameraMarca"                      # Make
        exif[0x8825] = {1: "S", 2: (23.0, 33.0, 0.0)}     # GPSInfo
        im.save(buf, "JPEG", exif=exif)
    else:
        im.save(buf, "JPEG")
    return buf.getvalue()


def pdf_ok() -> bytes:
    return b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"


class Pessoa:
    """Usuário logado: guarda o cliente HTTP e o cabeçalho CSRF."""
    def __init__(self, email):
        self.email = email
        self.c = TestClient(__import__("app.main", fromlist=["app"]).app, base_url="http://testserver")
        assert self.c.post("/conta/cadastro", json={"email": email, "senha": SENHA, "nome": email.split("@")[0]}).status_code == 202
        r = self.c.post("/conta/login", json={"email": email, "senha": SENHA})
        assert r.status_code == 200, r.text
        self.h = {"x-csrf-token": r.json()["csrf"]}

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, json=None, **kw):
        return self.c.post(url, json=json, headers={**self.h, **kw.pop("headers", {})}, **kw)

    def patch(self, url, json=None, **kw):
        return self.c.patch(url, json=json, headers=self.h, **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers=self.h, **kw)

    def raw(self, url, dados: bytes, **kw):
        return self.c.post(url, content=dados, headers={**self.h, "content-type": "application/octet-stream"}, **kw)

    def reautenticar(self):
        r = self.post("/conta/reautenticar", {"senha": SENHA})
        assert r.status_code == 200, r.text



DADOS_EMPRESA = {
    "nome_comercial": "Padaria da Esquina", "categoria": "padaria", "descricao": "Pães artesanais, café e doces feitos todos os dias na casa.",
    "endereco": "Rua das Flores, 100", "bairro": "Pinheiros", "cidade": "São Paulo", "estado": "SP", "cep": "05422-000",
    "telefone": "(11) 3000-1000", "instagram": "padariadaesquina", "horarios": {"seg": [["07:00", "19:00"]], "sab": [["08:00", "14:00"]]}, "faixa_preco": 2,
}


def montar_empresa(dono, aprovar=True, **extra):
    """Cria empresa completa (com logo), envia e (opcionalmente) aprova pela equipe do Turiz. Devolve o id."""
    r = dono.post("/empreendedor/empresas", {**DADOS_EMPRESA, "cnpj": cnpj_aleatorio(), **extra})
    assert r.status_code == 201, r.text
    eid = r.json()["id"]
    m = dono.raw(f"/empreendedor/empresas/{eid}/midias?tipo=logo", jpeg())
    assert m.status_code == 201, m.text
    assert dono.patch(f"/empreendedor/empresas/{eid}", {"logo_midia_id": m.json()["id"]}).status_code == 200
    if aprovar:
        assert dono.post(f"/empreendedor/empresas/{eid}/enviar").status_code == 200
        from app.main import app
        adm = TestClient(app)
        d = adm.post(f"/empreendedor/admin/empresas/{eid}/decisao", json={"cadastro": "aprovado"}, headers=HADM)
        assert d.status_code == 200, d.text
    return eid


