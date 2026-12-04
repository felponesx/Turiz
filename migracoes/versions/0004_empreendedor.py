"""Turiz Empreendedor: empresas, membros, verificação, mídia, itens, publicações, campanhas, cupons, analítico, notificações e histórico

Só ACRESCENTA tabelas novas; nenhum dado existente é alterado. O CNPJ nunca é guardado (só HMAC); eventos analíticos não têm usuário nem IP.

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
    op.create_table('analitico_eventos',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('tipo', sa.String(30), nullable=False),
        sa.Column('lugar_ref', sa.String(60), nullable=False),
        sa.Column('empresa_id', sa.Integer, nullable=True),
        sa.Column('ref_id', sa.Integer, nullable=True),
        sa.Column('termo', sa.String(80), nullable=False),
        sa.Column('categoria', sa.String(60), nullable=False),
        sa.Column('bairro', sa.String(120), nullable=False),
        sa.Column('visitante_hash', sa.String(24), nullable=False),
        sa.Column('dia', sa.Date, nullable=False),
        sa.Column('hora', sa.Integer, nullable=False),
        sa.Column('criado_em', _dt(), nullable=False))
    op.create_index('ix_analitico_categoria_dia', 'analitico_eventos', ['categoria', 'dia'], unique=False)
    op.create_index('ix_analitico_empresa_dia_tipo', 'analitico_eventos', ['empresa_id', 'dia', 'tipo'], unique=False)
    op.create_index('ix_analitico_eventos_dia', 'analitico_eventos', ['dia'], unique=False)
    op.create_index('ix_analitico_eventos_empresa_id', 'analitico_eventos', ['empresa_id'], unique=False)
    op.create_index('ix_analitico_eventos_lugar_ref', 'analitico_eventos', ['lugar_ref'], unique=False)
    op.create_index('ix_analitico_eventos_tipo', 'analitico_eventos', ['tipo'], unique=False)
    op.create_table('empresas',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('nome_comercial', sa.String(160), nullable=False),
        sa.Column('razao_social', sa.String(200), nullable=False),
        sa.Column('cnpj_hash', sa.String(64), nullable=True),
        sa.Column('identificacao_alternativa', sa.String(200), nullable=False),
        sa.Column('categoria', sa.String(60), nullable=False),
        sa.Column('subcategoria', sa.String(60), nullable=False),
        sa.Column('descricao', sa.Text, nullable=False),
        sa.Column('logo_midia_id', sa.Integer, nullable=True),
        sa.Column('capa_midia_id', sa.Integer, nullable=True),
        sa.Column('galeria', sa.JSON, nullable=False),
        sa.Column('endereco', sa.String(300), nullable=False),
        sa.Column('bairro', sa.String(120), nullable=False),
        sa.Column('cidade', sa.String(120), nullable=False),
        sa.Column('estado', sa.String(2), nullable=False),
        sa.Column('cep', sa.String(9), nullable=False),
        sa.Column('lat', sa.Float, nullable=True),
        sa.Column('lon', sa.Float, nullable=True),
        sa.Column('telefone', sa.String(30), nullable=False),
        sa.Column('whatsapp', sa.String(30), nullable=False),
        sa.Column('instagram', sa.String(60), nullable=False),
        sa.Column('site', sa.String(300), nullable=False),
        sa.Column('horarios', sa.JSON, nullable=False),
        sa.Column('faixa_preco', sa.Integer, nullable=True),
        sa.Column('pagamentos', sa.JSON, nullable=False),
        sa.Column('caracteristicas', sa.JSON, nullable=False),
        sa.Column('acessibilidade', sa.JSON, nullable=False),
        sa.Column('atendimento', sa.JSON, nullable=False),
        sa.Column('informacoes_adicionais', sa.Text, nullable=False),
        sa.Column('lugar_id', sa.Integer, sa.ForeignKey('lugares.id'), nullable=True),
        sa.Column('status_cadastro', sa.String(12), nullable=False),
        sa.Column('motivo_decisao', sa.String(300), nullable=False),
        sa.Column('status_verificacao', sa.String(24), nullable=False),
        sa.Column('verificada_em', _dt(), nullable=True),
        sa.Column('pausada', sa.Boolean, nullable=False),
        sa.Column('exclusao_solicitada_em', _dt(), nullable=True),
        sa.Column('preferencias', sa.JSON, nullable=False),
        sa.Column('criado_por', sa.Integer, sa.ForeignKey('usuarios.id'), nullable=True),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.Column('atualizado_em', _dt(), nullable=False),
        sa.UniqueConstraint('cnpj_hash'),
        sa.UniqueConstraint('lugar_id'))
    op.create_index('ix_empresas_bairro', 'empresas', ['bairro'], unique=False)
    op.create_index('ix_empresas_categoria', 'empresas', ['categoria'], unique=False)
    op.create_index('ix_empresas_status_cadastro', 'empresas', ['status_cadastro'], unique=False)
    op.create_table('empresa_categorias_item',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('nome', sa.String(80), nullable=False),
        sa.Column('ordem', sa.Integer, nullable=False),
        sa.UniqueConstraint('empresa_id', 'nome'))
    op.create_index('ix_empresa_categorias_item_empresa_id', 'empresa_categorias_item', ['empresa_id'], unique=False)
    op.create_table('empresa_convites',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('papel', sa.String(12), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False),
        sa.Column('criado_por', sa.Integer, sa.ForeignKey('usuarios.id'), nullable=False),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.Column('expira_em', _dt(), nullable=False),
        sa.Column('usado_por', sa.Integer, sa.ForeignKey('usuarios.id'), nullable=True),
        sa.Column('usado_em', _dt(), nullable=True),
        sa.Column('revogado_em', _dt(), nullable=True))
    op.create_index('ix_empresa_convites_empresa_id', 'empresa_convites', ['empresa_id'], unique=False)
    op.create_index('ix_empresa_convites_token_hash', 'empresa_convites', ['token_hash'], unique=True)
    op.create_table('empresa_documentos',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('tipo', sa.String(30), nullable=False),
        sa.Column('arquivo_chave', sa.String(200), nullable=False),
        sa.Column('mime', sa.String(40), nullable=False),
        sa.Column('tamanho', sa.Integer, nullable=False),
        sa.Column('enviado_por', sa.Integer, sa.ForeignKey('usuarios.id'), nullable=False),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.Column('remover_em', _dt(), nullable=True),
        sa.Column('removido_em', _dt(), nullable=True))
    op.create_index('ix_empresa_documentos_empresa_id', 'empresa_documentos', ['empresa_id'], unique=False)
    op.create_table('empresa_historico',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('usuario_id', sa.Integer, sa.ForeignKey('usuarios.id'), nullable=True),
        sa.Column('acao', sa.String(40), nullable=False),
        sa.Column('entidade', sa.String(30), nullable=False),
        sa.Column('entidade_id', sa.Integer, nullable=True),
        sa.Column('campos', sa.JSON, nullable=False),
        sa.Column('criado_em', _dt(), nullable=False))
    op.create_index('ix_empresa_historico_criado_em', 'empresa_historico', ['criado_em'], unique=False)
    op.create_index('ix_empresa_historico_empresa_id', 'empresa_historico', ['empresa_id'], unique=False)
    op.create_table('empresa_membros',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('usuario_id', sa.Integer, sa.ForeignKey('usuarios.id'), nullable=False),
        sa.Column('papel', sa.String(12), nullable=False),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.UniqueConstraint('empresa_id', 'usuario_id'))
    op.create_index('ix_empresa_membros_empresa_id', 'empresa_membros', ['empresa_id'], unique=False)
    op.create_index('ix_empresa_membros_usuario_id', 'empresa_membros', ['usuario_id'], unique=False)
    op.create_table('empresa_midias',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('tipo', sa.String(12), nullable=False),
        sa.Column('arquivo_chave', sa.String(200), nullable=False),
        sa.Column('mime', sa.String(40), nullable=False),
        sa.Column('largura', sa.Integer, nullable=False),
        sa.Column('altura', sa.Integer, nullable=False),
        sa.Column('tamanho', sa.Integer, nullable=False),
        sa.Column('alt', sa.String(200), nullable=False),
        sa.Column('status', sa.String(12), nullable=False),
        sa.Column('enviado_por', sa.Integer, sa.ForeignKey('usuarios.id'), nullable=False),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.Column('removido_em', _dt(), nullable=True))
    op.create_index('ix_empresa_midias_empresa_id', 'empresa_midias', ['empresa_id'], unique=False)
    op.create_index('ix_empresa_midias_status', 'empresa_midias', ['status'], unique=False)
    op.create_table('empresa_notificacoes',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('tipo', sa.String(30), nullable=False),
        sa.Column('titulo', sa.String(160), nullable=False),
        sa.Column('corpo', sa.String(400), nullable=False),
        sa.Column('chave_unica', sa.String(120), nullable=False),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.Column('lida_em', _dt(), nullable=True),
        sa.UniqueConstraint('empresa_id', 'chave_unica'))
    op.create_index('ix_empresa_notificacoes_criado_em', 'empresa_notificacoes', ['criado_em'], unique=False)
    op.create_index('ix_empresa_notificacoes_empresa_id', 'empresa_notificacoes', ['empresa_id'], unique=False)
    op.create_table('empresa_verificacoes',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('status', sa.String(24), nullable=False),
        sa.Column('enviado_em', _dt(), nullable=False),
        sa.Column('decidido_em', _dt(), nullable=True),
        sa.Column('decidido_por', sa.String(60), nullable=False),
        sa.Column('motivo', sa.String(300), nullable=False))
    op.create_index('ix_empresa_verificacoes_empresa_id', 'empresa_verificacoes', ['empresa_id'], unique=False)
    op.create_table('empresa_itens',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('tipo', sa.String(10), nullable=False),
        sa.Column('categoria_id', sa.Integer, sa.ForeignKey('empresa_categorias_item.id'), nullable=True),
        sa.Column('nome', sa.String(160), nullable=False),
        sa.Column('descricao', sa.Text, nullable=False),
        sa.Column('categoria_gastronomica', sa.String(60), nullable=False),
        sa.Column('ingredientes', sa.JSON, nullable=False),
        sa.Column('preco_centavos', sa.Integer, nullable=True),
        sa.Column('preco_promocional_centavos', sa.Integer, nullable=True),
        sa.Column('disponivel', sa.Boolean, nullable=False),
        sa.Column('horario_disponibilidade', sa.JSON, nullable=False),
        sa.Column('caracteristicas', sa.JSON, nullable=False),
        sa.Column('opcoes_adicionais', sa.JSON, nullable=False),
        sa.Column('info_alimentar', sa.JSON, nullable=False),
        sa.Column('destaque', sa.Boolean, nullable=False),
        sa.Column('status', sa.String(10), nullable=False),
        sa.Column('midia_ids', sa.JSON, nullable=False),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.Column('atualizado_em', _dt(), nullable=False),
        sa.Column('excluido_em', _dt(), nullable=True))
    op.create_index('ix_empresa_itens_categoria_gastronomica', 'empresa_itens', ['categoria_gastronomica'], unique=False)
    op.create_index('ix_empresa_itens_empresa_id', 'empresa_itens', ['empresa_id'], unique=False)
    op.create_index('ix_empresa_itens_status', 'empresa_itens', ['status'], unique=False)
    op.create_table('empresa_campanhas',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('nome', sa.String(160), nullable=False),
        sa.Column('objetivo', sa.String(20), nullable=False),
        sa.Column('item_id', sa.Integer, sa.ForeignKey('empresa_itens.id'), nullable=True),
        sa.Column('titulo', sa.String(160), nullable=False),
        sa.Column('texto', sa.Text, nullable=False),
        sa.Column('midia_ids', sa.JSON, nullable=False),
        sa.Column('inicio', sa.Date, nullable=True),
        sa.Column('fim', sa.Date, nullable=True),
        sa.Column('orcamento_centavos', sa.Integer, nullable=True),
        sa.Column('status', sa.String(12), nullable=False),
        sa.Column('criado_por', sa.Integer, sa.ForeignKey('usuarios.id'), nullable=True),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.Column('atualizado_em', _dt(), nullable=False),
        sa.Column('excluido_em', _dt(), nullable=True))
    op.create_index('ix_empresa_campanhas_empresa_id', 'empresa_campanhas', ['empresa_id'], unique=False)
    op.create_index('ix_empresa_campanhas_status', 'empresa_campanhas', ['status'], unique=False)
    op.create_table('empresa_cupons',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('nome', sa.String(120), nullable=False),
        sa.Column('codigo', sa.String(30), nullable=False),
        sa.Column('descricao', sa.Text, nullable=False),
        sa.Column('tipo_desconto', sa.String(10), nullable=False),
        sa.Column('valor_percentual', sa.Integer, nullable=True),
        sa.Column('valor_fixo_centavos', sa.Integer, nullable=True),
        sa.Column('item_id', sa.Integer, sa.ForeignKey('empresa_itens.id'), nullable=True),
        sa.Column('inicio', _dt(), nullable=True),
        sa.Column('fim', _dt(), nullable=True),
        sa.Column('quantidade_total', sa.Integer, nullable=True),
        sa.Column('limite_por_pessoa', sa.Integer, nullable=False),
        sa.Column('condicoes', sa.Text, nullable=False),
        sa.Column('valor_minimo_centavos', sa.Integer, nullable=True),
        sa.Column('status', sa.String(10), nullable=False),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.Column('atualizado_em', _dt(), nullable=False),
        sa.Column('excluido_em', _dt(), nullable=True),
        sa.UniqueConstraint('empresa_id', 'codigo'))
    op.create_index('ix_empresa_cupons_empresa_id', 'empresa_cupons', ['empresa_id'], unique=False)
    op.create_index('ix_empresa_cupons_status', 'empresa_cupons', ['status'], unique=False)
    op.create_table('empresa_publicacoes',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('tipo', sa.String(14), nullable=False),
        sa.Column('titulo', sa.String(160), nullable=False),
        sa.Column('texto', sa.Text, nullable=False),
        sa.Column('midia_ids', sa.JSON, nullable=False),
        sa.Column('video_url', sa.String(400), nullable=False),
        sa.Column('item_id', sa.Integer, sa.ForeignKey('empresa_itens.id'), nullable=True),
        sa.Column('cupom_id', sa.Integer, nullable=True),
        sa.Column('status', sa.String(12), nullable=False),
        sa.Column('programada_para', _dt(), nullable=True),
        sa.Column('publicada_em', _dt(), nullable=True),
        sa.Column('criado_por', sa.Integer, sa.ForeignKey('usuarios.id'), nullable=True),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.Column('atualizado_em', _dt(), nullable=False),
        sa.Column('excluido_em', _dt(), nullable=True))
    op.create_index('ix_empresa_publicacoes_empresa_id', 'empresa_publicacoes', ['empresa_id'], unique=False)
    op.create_index('ix_empresa_publicacoes_status', 'empresa_publicacoes', ['status'], unique=False)
    op.create_table('cupom_resgates',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('cupom_id', sa.Integer, sa.ForeignKey('empresa_cupons.id'), nullable=False),
        sa.Column('empresa_id', sa.Integer, sa.ForeignKey('empresas.id'), nullable=False),
        sa.Column('pessoa_hash', sa.String(24), nullable=False),
        sa.Column('codigo', sa.String(12), nullable=False),
        sa.Column('estado', sa.String(12), nullable=False),
        sa.Column('criado_em', _dt(), nullable=False),
        sa.Column('utilizado_em', _dt(), nullable=True),
        sa.Column('confirmado_por', sa.Integer, sa.ForeignKey('usuarios.id'), nullable=True))
    op.create_index('ix_cupom_resgates_codigo', 'cupom_resgates', ['codigo'], unique=True)
    op.create_index('ix_cupom_resgates_cupom_id', 'cupom_resgates', ['cupom_id'], unique=False)
    op.create_index('ix_cupom_resgates_empresa_id', 'cupom_resgates', ['empresa_id'], unique=False)
    op.create_index('ix_cupom_resgates_estado', 'cupom_resgates', ['estado'], unique=False)
    op.create_index('ix_cupom_resgates_pessoa_hash', 'cupom_resgates', ['pessoa_hash'], unique=False)


def downgrade():
    op.drop_table('cupom_resgates')
    op.drop_table('empresa_publicacoes')
    op.drop_table('empresa_cupons')
    op.drop_table('empresa_campanhas')
    op.drop_table('empresa_itens')
    op.drop_table('empresa_verificacoes')
    op.drop_table('empresa_notificacoes')
    op.drop_table('empresa_midias')
    op.drop_table('empresa_membros')
    op.drop_table('empresa_historico')
    op.drop_table('empresa_documentos')
    op.drop_table('empresa_convites')
    op.drop_table('empresa_categorias_item')
    op.drop_table('empresas')
    op.drop_table('analitico_eventos')
