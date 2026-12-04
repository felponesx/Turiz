"""Fixtures do painel empresarial: pastas temporárias de upload, usuários logados, cliente anônimo e lugares de teste."""
import itertools
import random
import pytest
from fastapi.testclient import TestClient
from ajuda_empreendedor import Pessoa

_n = itertools.count(1)


@pytest.fixture(autouse=True)
def limpo():
    """Cada teste começa sem bloqueios; cadastro e login não limitam a criação de vários usuários de teste (os testes de limite ajustam o que querem provar)."""
    from app.seguranca import limites
    guardados = [(l, l.maximo) for l in limites.TODOS]
    limites.reiniciar_todos()
    limites.CADASTRO.maximo = limites.LOGIN_CONTA.maximo = 100000
    yield
    for l, m in guardados:
        l.maximo = m
    limites.reiniciar_todos()


def _apagar_dados_do_painel():
    import app.main  # noqa: F401  (a migração cria as tabelas na primeira importação)
    from app.db import Base, SessionLocal
    from app.empreendedor import modelos as m
    from app.models import Lugar
    nomes = {c.__tablename__ for c in vars(m).values() if hasattr(c, "__tablename__")}
    with SessionLocal() as db:
        for t in reversed(Base.metadata.sorted_tables):
            if t.name in nomes:
                db.execute(t.delete())
        db.execute(Lugar.__table__.delete().where(Lugar.fonte == "teste"))
        db.commit()


@pytest.fixture(autouse=True)
def dados_limpos():
    """Mercado e comparação dependem de quantas empresas existem: cada teste parte do zero (e não deixa lixo para as outras suítes)."""
    _apagar_dados_do_painel()
    yield
    _apagar_dados_do_painel()


@pytest.fixture(autouse=True)
def pastas(tmp_path, monkeypatch):
    monkeypatch.setenv("TURIZ_UPLOADS_DIR", str(tmp_path / "midia"))
    monkeypatch.setenv("TURIZ_DOCS_DIR", str(tmp_path / "docs"))
    monkeypatch.setenv("TURIZ_EMAIL_BACKEND", "teste")
    from app.empreendedor import api_analitico
    api_analitico._POR_ALVO.reiniciar()


@pytest.fixture
def pessoa():
    def _nova(prefixo="p"):
        return Pessoa(f"{prefixo}{next(_n)}-{random.randint(1000, 9999)}@exemplo.com")
    return _nova


@pytest.fixture
def anon():
    from app.main import app
    return TestClient(app, base_url="http://testserver")


@pytest.fixture
def lugar_id():
    """Um lugar do Turiz de verdade (linha na tabela lugares) para testar o vínculo e o analítico agregado."""
    from app.db import SessionLocal
    from app.models import Lugar
    def _novo(nome="Lugar de Teste", bairro="Pinheiros", tipo="restaurante", culinaria="italiana"):
        with SessionLocal() as db:
            l = Lugar(fonte="teste", fonte_id=f"t{next(_n)}-{random.randint(0, 10**9)}", tipo=tipo, nome=nome, bairro=bairro, culinaria=culinaria, endereco="Rua X, 1")
            db.add(l)
            db.commit()
            return l.id
    return _novo
