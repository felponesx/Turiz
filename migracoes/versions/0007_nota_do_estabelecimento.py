"""Coluna para conferir se a nota fiscal é do estabelecimento (só um código com segredo, nunca o CNPJ).

Empresas cadastradas antes desta versão ficam sem o código até informarem o CNPJ de novo: o número não foi guardado."""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    if "cnpj_emitente_hash" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("empresas")}:
        op.add_column("empresas", sa.Column("cnpj_emitente_hash", sa.String(64), nullable=True))


def downgrade():
    op.drop_column("empresas", "cnpj_emitente_hash")
