"""A migração 0004 só ACRESCENTA tabelas: subir não toca no que existe; descer remove só o painel; subir de novo funciona."""
from alembic import command
from sqlalchemy import create_engine, inspect, text
from app import migrar

NOVAS = {"empresas", "empresa_membros", "empresa_convites", "empresa_verificacoes", "empresa_documentos", "empresa_midias", "empresa_categorias_item", "empresa_itens",
         "empresa_publicacoes", "empresa_campanhas", "empresa_cupons", "cupom_resgates", "analitico_eventos", "empresa_notificacoes", "empresa_historico"}


def test_0004_acrescenta_e_reverte_sem_tocar_no_resto(monkeypatch, tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path}/m.db")
    import app.db as db
    monkeypatch.setattr(migrar, "engine", eng)
    monkeypatch.setattr(db, "engine", eng)                   # o env.py do Alembic lê o engine daqui
    command.upgrade(migrar.config(), "0003")
    with eng.begin() as c:
        c.execute(text("INSERT INTO lugares (fonte,fonte_id,tipo,nome,culinaria,endereco,bairro,cep,telefone,site,horario,extra) VALUES "
                       "('osm','node/9','bar','Bar Existente','','','','','','','','{}')"))
    antes = set(inspect(eng).get_table_names())
    assert not (NOVAS & antes)
    command.upgrade(migrar.config(), "0004")
    depois = set(inspect(eng).get_table_names())
    assert NOVAS <= depois and antes <= depois                                         # só acrescentou
    with eng.connect() as c:
        assert c.execute(text("SELECT nome FROM lugares")).scalar() == "Bar Existente"
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0004"
    cols = {c["name"] for c in inspect(eng).get_columns("empresas")}
    assert "cnpj_hash" in cols and "cnpj" not in cols                                    # o número do CNPJ não tem coluna
    command.downgrade(migrar.config(), "0003")
    assert not (NOVAS & set(inspect(eng).get_table_names()))
    with eng.connect() as c:
        assert c.execute(text("SELECT nome FROM lugares")).scalar() == "Bar Existente"   # dados antigos intactos
    command.upgrade(migrar.config(), "head")
    assert NOVAS <= set(inspect(eng).get_table_names())
