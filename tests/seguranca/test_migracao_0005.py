"""A migração 0005 só ACRESCENTA (tabelas novas e a coluna auditoria.assinatura); descer e subir de novo não perde dados antigos."""
from alembic import command
from sqlalchemy import create_engine, inspect, text
from app import migrar

NOVAS = {"notificacoes", "notificacao_preferencias", "push_inscricoes", "consentimentos", "solicitacoes_titular", "xp_experiencias"}


def test_0005_acrescenta_e_reverte(monkeypatch, tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path}/m5.db")
    import app.db as db
    monkeypatch.setattr(migrar, "engine", eng)
    monkeypatch.setattr(db, "engine", eng)
    command.upgrade(migrar.config(), "0004")
    with eng.begin() as c:
        c.execute(text("INSERT INTO auditoria (quando, ator, escopo, metodo, rota, resultado, ip_hash, request_id, detalhe) "
                       "VALUES ('2026-01-01 00:00:00', 'usuario:1', 'conta', 'POST', '/conta/login', 'ok', '', '', 'login')"))
    antes = set(inspect(eng).get_table_names())
    command.upgrade(migrar.config(), "0005")
    depois = set(inspect(eng).get_table_names())
    assert NOVAS <= depois and antes <= depois
    assert "assinatura" in {c["name"] for c in inspect(eng).get_columns("auditoria")}
    with eng.connect() as c:
        assert c.execute(text("SELECT detalhe, assinatura FROM auditoria")).one() == ("login", "")     # linha antiga intacta, sem assinatura
    xp_cols = {c["name"] for c in inspect(eng).get_columns("xp_experiencias")}
    assert "hash_nota" in xp_cols and not ({"chave", "chave_acesso", "cnpj", "imagem", "valor"} & xp_cols)   # nada da nota em claro
    command.downgrade(migrar.config(), "0004")
    assert not (NOVAS & set(inspect(eng).get_table_names()))
    with eng.connect() as c:
        assert c.execute(text("SELECT detalhe FROM auditoria")).scalar() == "login"
    command.upgrade(migrar.config(), "head")
    assert NOVAS <= set(inspect(eng).get_table_names())
