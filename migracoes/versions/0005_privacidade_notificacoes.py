"""Notificações, preferências, push, consentimento de cookies, solicitações do titular (LGPD), XP por nota fiscal e assinatura da trilha de auditoria

Só ACRESCENTA: tabelas novas e uma coluna nova (`auditoria.assinatura`, vazia nas linhas antigas). Nenhum dado existente é alterado.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    dt = lambda: sa.DateTime(timezone=True)
    fk = lambda: sa.ForeignKey("usuarios.id", ondelete="CASCADE")
    op.create_table("notificacoes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("usuario_id", sa.Integer, fk(), nullable=False),
        sa.Column("categoria", sa.String(16), nullable=False),
        sa.Column("titulo", sa.String(120), nullable=False),
        sa.Column("corpo", sa.String(400), nullable=False, server_default=""),
        sa.Column("link", sa.String(80), nullable=False, server_default=""),
        sa.Column("critica", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("chave", sa.String(120), nullable=False),
        sa.Column("criado_em", dt(), nullable=False),
        sa.Column("lida_em", dt(), nullable=True),
        sa.Column("apagada_em", dt(), nullable=True),
        sa.UniqueConstraint("usuario_id", "chave", name="uq_notificacao_usuario_chave"))
    op.create_index("ix_notificacoes_usuario_id", "notificacoes", ["usuario_id"])
    op.create_index("ix_notificacoes_categoria", "notificacoes", ["categoria"])
    op.create_index("ix_notificacoes_criado_em", "notificacoes", ["criado_em"])
    op.create_table("notificacao_preferencias",
        sa.Column("usuario_id", sa.Integer, fk(), primary_key=True),
        sa.Column("prefs", sa.JSON, nullable=False),
        sa.Column("atualizado_em", dt(), nullable=False))
    op.create_table("push_inscricoes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("usuario_id", sa.Integer, fk(), nullable=False),
        sa.Column("endpoint_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("dados_cifrados", sa.Text, nullable=False),
        sa.Column("criado_em", dt(), nullable=False),
        sa.Column("ultimo_envio_em", dt(), nullable=True),
        sa.Column("falhas", sa.Integer, nullable=False, server_default="0"))
    op.create_index("ix_push_inscricoes_usuario_id", "push_inscricoes", ["usuario_id"])
    op.create_table("consentimentos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("registro", sa.String(32), nullable=False),
        sa.Column("usuario_id", sa.Integer, fk(), nullable=True),
        sa.Column("versao", sa.String(16), nullable=False),
        sa.Column("preferencias", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("analise", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("marketing", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("origem", sa.String(16), nullable=False, server_default="banner"),
        sa.Column("criado_em", dt(), nullable=False))
    op.create_index("ix_consentimentos_registro", "consentimentos", ["registro"])
    op.create_index("ix_consentimentos_usuario_id", "consentimentos", ["usuario_id"])
    op.create_index("ix_consentimentos_criado_em", "consentimentos", ["criado_em"])
    op.create_table("solicitacoes_titular",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("usuario_id", sa.Integer, fk(), nullable=False),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("mensagem", sa.String(1000), nullable=False, server_default=""),
        sa.Column("status", sa.String(14), nullable=False, server_default="aberta"),
        sa.Column("resposta", sa.String(1000), nullable=False, server_default=""),
        sa.Column("criado_em", dt(), nullable=False),
        sa.Column("prazo_em", dt(), nullable=False),
        sa.Column("atualizado_em", dt(), nullable=False))
    op.create_index("ix_solicitacoes_titular_usuario_id", "solicitacoes_titular", ["usuario_id"])
    op.create_index("ix_solicitacoes_titular_status", "solicitacoes_titular", ["status"])
    op.create_table("xp_experiencias",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("usuario_id", sa.Integer, fk(), nullable=False),
        sa.Column("hash_nota", sa.String(64), nullable=False, unique=True),
        sa.Column("hash_emitente", sa.String(64), nullable=False),
        sa.Column("uf", sa.String(2), nullable=False, server_default=""),
        sa.Column("ano_mes", sa.String(4), nullable=False, server_default=""),
        sa.Column("lugar_ref", sa.String(60), nullable=False, server_default=""),
        sa.Column("ip_hash", sa.String(24), nullable=False, server_default=""),
        sa.Column("status", sa.String(10), nullable=False, server_default="pendente"),
        sa.Column("pontos", sa.Integer, nullable=False, server_default="0"),
        sa.Column("motivos", sa.JSON, nullable=False),
        sa.Column("criado_em", dt(), nullable=False),
        sa.Column("decidido_em", dt(), nullable=True),
        sa.Column("decidido_por", sa.String(60), nullable=False, server_default=""))
    for col in ("usuario_id", "hash_emitente", "lugar_ref", "ip_hash", "status", "criado_em"):
        op.create_index(f"ix_xp_experiencias_{col}", "xp_experiencias", [col])
    with op.batch_alter_table("auditoria") as b:
        b.add_column(sa.Column("assinatura", sa.String(64), nullable=False, server_default=""))


def downgrade():
    with op.batch_alter_table("auditoria") as b:
        b.drop_column("assinatura")
    for t in ("xp_experiencias", "solicitacoes_titular", "consentimentos", "push_inscricoes", "notificacao_preferencias", "notificacoes"):
        op.drop_table(t)
