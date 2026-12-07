"""OMNIDATA: fontes, execuções, proveniência por campo, menções editoriais, notícias, referências sociais, relações de entidades,
histórico de mudanças, verificações, jobs de descoberta, execuções de bots, insights, indicações de usuários, pratos, qualidade e alertas.

Só ACRESCENTA tabelas e um índice (lugares.lat, lugares.lon para busca por proximidade); nenhum dado existente é alterado.

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _dt():
    return sa.DateTime(timezone=True)


def upgrade():
    op.create_table("alertas",
        sa.Column('id', sa.String(20), primary_key=True),
        sa.Column('tipo', sa.String(40), nullable=False),
        sa.Column('alvo', sa.String(80), nullable=False),
        sa.Column('nivel', sa.String(10), nullable=False),
        sa.Column('texto', sa.String(300), nullable=False),
        sa.Column('estado', sa.String(12), nullable=False),
        sa.Column('ocorrencias', sa.Integer, nullable=False, server_default='1'),
        sa.Column('primeiro_em', _dt(), nullable=True),
        sa.Column('ultimo_em', _dt(), nullable=True),
        sa.Column('resolvido_em', _dt(), nullable=True))
    op.create_index("ix_alertas_estado", "alertas", ['estado'])
    op.create_index("ix_alertas_tipo", "alertas", ['tipo'])
    op.create_table("execucoes_bots",
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('bot', sa.String(40), nullable=False),
        sa.Column('inicio', _dt(), nullable=False),
        sa.Column('fim', _dt(), nullable=True),
        sa.Column('estado', sa.String(30), nullable=False),
        sa.Column('contagem', sa.JSON, nullable=False),
        sa.Column('mensagem', sa.String(300), nullable=False, server_default=''),
        sa.UniqueConstraint('bot', 'inicio'))
    op.create_index("ix_execucoes_bots_bot", "execucoes_bots", ['bot'])
    op.create_index("ix_execucoes_bots_estado", "execucoes_bots", ['estado'])
    op.create_index("ix_execucoes_bots_inicio", "execucoes_bots", ['inicio'])
    op.create_table("fontes",
        sa.Column('id', sa.String(60), primary_key=True),
        sa.Column('nome', sa.String(120), nullable=False),
        sa.Column('categoria', sa.String(30), nullable=False),
        sa.Column('tipo', sa.String(30), nullable=False),
        sa.Column('url', sa.String(400), nullable=False, server_default=''),
        sa.Column('metodo', sa.String(300), nullable=False, server_default=''),
        sa.Column('frequencia_horas', sa.Float, nullable=True),
        sa.Column('autorizacao', sa.String(40), nullable=False, server_default=''),
        sa.Column('ativo', sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column('confiabilidade', sa.Float, nullable=False, server_default='0.5'),
        sa.Column('status', sa.String(30), nullable=False, server_default='nunca_executada'),
        sa.Column('motivo', sa.String(300), nullable=False, server_default=''),
        sa.Column('atualizado_em', _dt(), nullable=True))
    op.create_index("ix_fontes_categoria", "fontes", ['categoria'])
    op.create_index("ix_fontes_status", "fontes", ['status'])
    op.create_table("historico_mudancas",
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('quando', _dt(), nullable=False),
        sa.Column('lugar_ref', sa.String(220), nullable=False),
        sa.Column('tipo', sa.String(30), nullable=False),
        sa.Column('origem', sa.String(30), nullable=False, server_default='lugares'),
        sa.Column('campos', sa.JSON, nullable=False))
    op.create_index("ix_historico_mudancas_lugar_ref", "historico_mudancas", ['lugar_ref'])
    op.create_index("ix_historico_mudancas_quando", "historico_mudancas", ['quando'])
    op.create_index("ix_historico_mudancas_tipo", "historico_mudancas", ['tipo'])
    op.create_table("insights",
        sa.Column('id', sa.String(60), primary_key=True),
        sa.Column('tipo', sa.String(30), nullable=False),
        sa.Column('titulo', sa.String(200), nullable=False),
        sa.Column('texto', sa.String(None), nullable=False, server_default=''),
        sa.Column('evidencias', sa.JSON, nullable=False),
        sa.Column('prioridade', sa.String(20), nullable=False, server_default='normal'),
        sa.Column('gerado_em', _dt(), nullable=True))
    op.create_index("ix_insights_tipo", "insights", ['tipo'])
    op.create_table("jobs_descoberta",
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('tipo', sa.String(40), nullable=False),
        sa.Column('alvo', sa.JSON, nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='na_fila'),
        sa.Column('tentativas', sa.Integer, nullable=False, server_default='0'),
        sa.Column('erro', sa.String(300), nullable=False, server_default=''),
        sa.Column('resultado', sa.JSON, nullable=False),
        sa.Column('criado_em', _dt(), nullable=True),
        sa.Column('iniciado_em', _dt(), nullable=True),
        sa.Column('concluido_em', _dt(), nullable=True))
    op.create_index("ix_jobs_descoberta_status", "jobs_descoberta", ['status'])
    op.create_index("ix_jobs_descoberta_tipo", "jobs_descoberta", ['tipo'])
    op.create_table("mencoes_editoriais",
        sa.Column('id', sa.String(20), primary_key=True),
        sa.Column('lugar_ref', sa.String(220), nullable=False),
        sa.Column('veiculo', sa.String(120), nullable=False),
        sa.Column('titulo', sa.String(260), nullable=False),
        sa.Column('link', sa.String(600), nullable=False),
        sa.Column('data', _dt(), nullable=True),
        sa.Column('trecho', sa.String(220), nullable=False, server_default=''),
        sa.Column('tipo', sa.String(20), nullable=False, server_default='outro'),
        sa.Column('metodo', sa.String(60), nullable=False, server_default=''),
        sa.Column('coletado_em', _dt(), nullable=True))
    op.create_index("ix_mencoes_editoriais_data", "mencoes_editoriais", ['data'])
    op.create_index("ix_mencoes_editoriais_lugar_ref", "mencoes_editoriais", ['lugar_ref'])
    op.create_index("ix_mencoes_editoriais_veiculo", "mencoes_editoriais", ['veiculo'])
    op.create_table("noticias",
        sa.Column('id', sa.String(20), primary_key=True),
        sa.Column('veiculo', sa.String(120), nullable=False),
        sa.Column('titulo', sa.String(260), nullable=False),
        sa.Column('link', sa.String(600), nullable=False),
        sa.Column('data', _dt(), nullable=True),
        sa.Column('trecho', sa.String(220), nullable=False, server_default=''),
        sa.Column('tipo', sa.String(30), nullable=False),
        sa.Column('confianca', sa.Float, nullable=False, server_default='0.5'),
        sa.Column('classificado_por', sa.String(80), nullable=False, server_default=''),
        sa.Column('lugares', sa.JSON, nullable=False),
        sa.Column('coletado_em', _dt(), nullable=True))
    op.create_index("ix_noticias_data", "noticias", ['data'])
    op.create_index("ix_noticias_tipo", "noticias", ['tipo'])
    op.create_index("ix_noticias_veiculo", "noticias", ['veiculo'])
    op.create_table("observacoes",
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('lugar_ref', sa.String(220), nullable=False),
        sa.Column('campo', sa.String(40), nullable=False),
        sa.Column('valor_original', sa.JSON, nullable=True),
        sa.Column('valor_normalizado', sa.String(500), nullable=False, server_default=''),
        sa.Column('fonte', sa.String(60), nullable=False),
        sa.Column('url_fonte', sa.String(500), nullable=False, server_default=''),
        sa.Column('metodo', sa.String(60), nullable=False, server_default=''),
        sa.Column('confianca', sa.Float, nullable=False, server_default='0.5'),
        sa.Column('status', sa.String(20), nullable=False, server_default='observado'),
        sa.Column('coletado_em', _dt(), nullable=True),
        sa.Column('verificado_em', _dt(), nullable=True))
    op.create_index("ix_observacoes_campo", "observacoes", ['campo'])
    op.create_index("ix_observacoes_fonte", "observacoes", ['fonte'])
    op.create_index("ix_observacoes_ref_campo", "observacoes", ['lugar_ref', 'campo'])
    op.create_index("ix_observacoes_status", "observacoes", ['status'])
    op.create_table("pratos",
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('lugar_ref', sa.String(220), nullable=False),
        sa.Column('nome', sa.String(200), nullable=False),
        sa.Column('descricao', sa.String(500), nullable=False, server_default=''),
        sa.Column('secao', sa.String(120), nullable=False, server_default=''),
        sa.Column('preco', sa.Float, nullable=True),
        sa.Column('fonte', sa.String(60), nullable=False, server_default=''),
        sa.Column('url_fonte', sa.String(500), nullable=False, server_default=''),
        sa.Column('coletado_em', _dt(), nullable=True))
    op.create_index("ix_pratos_lugar_ref", "pratos", ['lugar_ref'])
    op.create_index("ix_pratos_nome", "pratos", ['nome'])
    op.create_table("qualidade_lugares",
        sa.Column('lugar_ref', sa.String(220), primary_key=True),
        sa.Column('score', sa.Integer, nullable=False),
        sa.Column('dimensoes', sa.JSON, nullable=False),
        sa.Column('calculado_em', _dt(), nullable=True))
    op.create_index("ix_qualidade_lugares_score", "qualidade_lugares", ['score'])
    op.create_table("referencias_sociais",
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('lugar_ref', sa.String(220), nullable=False),
        sa.Column('rede', sa.String(20), nullable=False),
        sa.Column('usuario', sa.String(80), nullable=False),
        sa.Column('url', sa.String(400), nullable=False),
        sa.Column('origem', sa.String(30), nullable=False, server_default=''),
        sa.Column('status', sa.String(20), nullable=False, server_default='provavel'),
        sa.Column('metricas', sa.JSON, nullable=False),
        sa.Column('verificado_em', _dt(), nullable=True),
        sa.UniqueConstraint('lugar_ref', 'rede', 'usuario'))
    op.create_index("ix_referencias_sociais_lugar_ref", "referencias_sociais", ['lugar_ref'])
    op.create_index("ix_referencias_sociais_rede", "referencias_sociais", ['rede'])
    op.create_table("registros_fonte",
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('fonte_id', sa.String(60), nullable=False),
        sa.Column('ref_externa', sa.String(220), nullable=False),
        sa.Column('lugar_ref', sa.String(220), nullable=False, server_default=''),
        sa.Column('url', sa.String(500), nullable=False, server_default=''),
        sa.Column('hash_conteudo', sa.String(40), nullable=False, server_default=''),
        sa.Column('dados', sa.JSON, nullable=False),
        sa.Column('coletado_em', _dt(), nullable=True),
        sa.UniqueConstraint('fonte_id', 'ref_externa'))
    op.create_index("ix_registros_fonte_fonte_id", "registros_fonte", ['fonte_id'])
    op.create_index("ix_registros_fonte_lugar_ref", "registros_fonte", ['lugar_ref'])
    op.create_table("relacoes_entidades",
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('ref_a', sa.String(220), nullable=False),
        sa.Column('ref_b', sa.String(220), nullable=False),
        sa.Column('nivel', sa.String(20), nullable=False),
        sa.Column('score', sa.Float, nullable=True),
        sa.Column('estado', sa.String(20), nullable=False),
        sa.Column('origem', sa.String(20), nullable=False, server_default='calculo'),
        sa.Column('canonico', sa.String(220), nullable=False, server_default=''),
        sa.Column('duplicado', sa.String(220), nullable=False, server_default=''),
        sa.Column('motivo', sa.String(200), nullable=False, server_default=''),
        sa.Column('sinais', sa.JSON, nullable=False),
        sa.Column('decisao', sa.JSON, nullable=True),
        sa.Column('atualizado_em', _dt(), nullable=True),
        sa.UniqueConstraint('ref_a', 'ref_b'))
    op.create_index("ix_relacoes_entidades_estado", "relacoes_entidades", ['estado'])
    op.create_index("ix_relacoes_entidades_nivel", "relacoes_entidades", ['nivel'])
    op.create_index("ix_relacoes_entidades_ref_a", "relacoes_entidades", ['ref_a'])
    op.create_index("ix_relacoes_entidades_ref_b", "relacoes_entidades", ['ref_b'])
    op.create_table("sugestoes_usuarios",
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('tipo', sa.String(20), nullable=False),
        sa.Column('nome', sa.String(160), nullable=False),
        sa.Column('endereco', sa.String(300), nullable=False, server_default=''),
        sa.Column('bairro', sa.String(120), nullable=False, server_default=''),
        sa.Column('link', sa.String(400), nullable=False, server_default=''),
        sa.Column('comentario', sa.String(500), nullable=False, server_default=''),
        sa.Column('ip_hash', sa.String(24), nullable=False, server_default=''),
        sa.Column('status', sa.String(20), nullable=False, server_default='pendente'),
        sa.Column('motivo', sa.String(200), nullable=False, server_default=''),
        sa.Column('lugar_ref', sa.String(220), nullable=False, server_default=''),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.Column('revisado_em', _dt(), nullable=True),
        sa.Column('revisado_por', sa.String(60), nullable=False, server_default=''))
    op.create_index("ix_sugestoes_usuarios_criado_em", "sugestoes_usuarios", ['criado_em'])
    op.create_index("ix_sugestoes_usuarios_ip_hash", "sugestoes_usuarios", ['ip_hash'])
    op.create_index("ix_sugestoes_usuarios_status", "sugestoes_usuarios", ['status'])
    op.create_index("ix_sugestoes_usuarios_tipo", "sugestoes_usuarios", ['tipo'])
    op.create_table("verificacoes",
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('lugar_ref', sa.String(220), nullable=False),
        sa.Column('tipo', sa.String(30), nullable=False),
        sa.Column('resultado', sa.String(30), nullable=False),
        sa.Column('evidencia', sa.String(300), nullable=False, server_default=''),
        sa.Column('url', sa.String(500), nullable=False, server_default=''),
        sa.Column('verificado_em', _dt(), nullable=True))
    op.create_index("ix_verificacoes_lugar_ref", "verificacoes", ['lugar_ref'])
    op.create_index("ix_verificacoes_tipo", "verificacoes", ['tipo'])
    op.create_table("fonte_execucoes",
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('fonte_id', sa.String(60), sa.ForeignKey("fontes.id", ondelete="CASCADE"), nullable=False),
        sa.Column('inicio', _dt(), nullable=False),
        sa.Column('fim', _dt(), nullable=True),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('encontrados', sa.Integer, nullable=False, server_default='0'),
        sa.Column('novos', sa.Integer, nullable=False, server_default='0'),
        sa.Column('atualizados', sa.Integer, nullable=False, server_default='0'),
        sa.Column('rejeitados', sa.Integer, nullable=False, server_default='0'),
        sa.Column('erros', sa.Integer, nullable=False, server_default='0'),
        sa.Column('mensagem', sa.String(200), nullable=False, server_default=''),
        sa.Column('origem', sa.String(60), nullable=False, server_default=''),
        sa.UniqueConstraint('fonte_id', 'inicio'))
    op.create_index("ix_fonte_execucoes_fonte_id", "fonte_execucoes", ['fonte_id'])
    op.create_index("ix_fonte_execucoes_inicio", "fonte_execucoes", ['inicio'])
    op.create_index("ix_fonte_execucoes_status", "fonte_execucoes", ['status'])
    op.create_index("ix_lugares_lat_lon", "lugares", ["lat", "lon"])


def downgrade():
    op.drop_index("ix_lugares_lat_lon", table_name="lugares")
    op.drop_table("fonte_execucoes")
    op.drop_table("verificacoes")
    op.drop_table("sugestoes_usuarios")
    op.drop_table("relacoes_entidades")
    op.drop_table("registros_fonte")
    op.drop_table("referencias_sociais")
    op.drop_table("qualidade_lugares")
    op.drop_table("pratos")
    op.drop_table("observacoes")
    op.drop_table("noticias")
    op.drop_table("mencoes_editoriais")
    op.drop_table("jobs_descoberta")
    op.drop_table("insights")
    op.drop_table("historico_mudancas")
    op.drop_table("fontes")
    op.drop_table("execucoes_bots")
    op.drop_table("alertas")
