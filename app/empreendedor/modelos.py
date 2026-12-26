"""Tabelas do Turiz Empreendedor (migração 0004). Só ACRESCENTA tabelas; nada existente muda.

Privacidade por construção: o CNPJ NUNCA é guardado (só um HMAC com segredo, para impedir cadastro duplicado); eventos analíticos não têm
usuário, IP nem identificador estável (o visitante vira um hash que muda todo dia); documentos de verificação ficam cifrados em disco,
fora do banco; o resgate de cupom guarda só um pseudônimo (HMAC) de quem resgatou."""
from datetime import date, datetime, timezone
from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from ..db import Base


def agora():
    return datetime.now(timezone.utc)


class Empresa(Base):
    __tablename__ = "empresas"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome_comercial: Mapped[str] = mapped_column(String(160), default="")
    razao_social: Mapped[str] = mapped_column(String(200), default="")
    cnpj_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)      # HMAC; o número nunca é guardado
    cnpj_emitente_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)           # para conferir o emitente da nota
    identificacao_alternativa: Mapped[str] = mapped_column(String(200), default="")             # quando não há CNPJ (ex.: MEI em formalização)
    categoria: Mapped[str] = mapped_column(String(60), default="", index=True)
    subcategoria: Mapped[str] = mapped_column(String(60), default="")
    descricao: Mapped[str] = mapped_column(Text, default="")
    logo_midia_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    capa_midia_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    galeria: Mapped[list] = mapped_column(JSON, default=list)                                   # ids de empresa_midias
    endereco: Mapped[str] = mapped_column(String(300), default="")
    bairro: Mapped[str] = mapped_column(String(120), default="", index=True)
    cidade: Mapped[str] = mapped_column(String(120), default="")
    estado: Mapped[str] = mapped_column(String(2), default="")
    cep: Mapped[str] = mapped_column(String(9), default="")
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    telefone: Mapped[str] = mapped_column(String(30), default="")
    whatsapp: Mapped[str] = mapped_column(String(30), default="")
    instagram: Mapped[str] = mapped_column(String(60), default="")
    site: Mapped[str] = mapped_column(String(300), default="")
    horarios: Mapped[dict] = mapped_column(JSON, default=dict)                                  # {"seg": [["11:00","15:00"],["18:00","23:00"]], ...}
    faixa_preco: Mapped[int | None] = mapped_column(Integer, nullable=True)                     # 1..4
    pagamentos: Mapped[list] = mapped_column(JSON, default=list)
    caracteristicas: Mapped[list] = mapped_column(JSON, default=list)
    acessibilidade: Mapped[list] = mapped_column(JSON, default=list)
    atendimento: Mapped[list] = mapped_column(JSON, default=list)
    informacoes_adicionais: Mapped[str] = mapped_column(Text, default="")
    lugar_id: Mapped[int | None] = mapped_column(ForeignKey("lugares.id"), nullable=True, unique=True)   # vínculo com o lugar já existente no Turiz
    status_cadastro: Mapped[str] = mapped_column(String(12), default="rascunho", index=True)   # rascunho | enviado | aprovado | recusado
    motivo_decisao: Mapped[str] = mapped_column(String(300), default="")
    status_verificacao: Mapped[str] = mapped_column(String(24), default="nao_verificada")      # nao_verificada | em_analise | verificada | recusada | necessita_atualizacao
    verificada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pausada: Mapped[bool] = mapped_column(Boolean, default=False)
    exclusao_solicitada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    preferencias: Mapped[dict] = mapped_column(JSON, default=dict)                              # notificações e opções do painel
    criado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, onupdate=agora)


class EmpresaMembro(Base):
    __tablename__ = "empresa_membros"
    __table_args__ = (UniqueConstraint("empresa_id", "usuario_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    papel: Mapped[str] = mapped_column(String(12), default="colaborador")                       # dono | gerente | colaborador
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class EmpresaConvite(Base):
    """Convite por código de uso único (sem e-mail: não revela quem tem conta). Só o hash do código fica guardado."""
    __tablename__ = "empresa_convites"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    papel: Mapped[str] = mapped_column(String(12), default="colaborador")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    criado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    usado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revogado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmpresaVerificacao(Base):
    """Cada envio para verificação. O estado atual também fica em empresas.status_verificacao."""
    __tablename__ = "empresa_verificacoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    status: Mapped[str] = mapped_column(String(24), default="em_analise")
    enviado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    decidido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decidido_por: Mapped[str] = mapped_column(String(60), default="")
    motivo: Mapped[str] = mapped_column(String(300), default="")


class EmpresaDocumento(Base):
    """Documento de verificação. O arquivo fica CIFRADO em disco (TURIZ_DOCS_DIR); aqui só a referência. Removido após a decisão (LGPD)."""
    __tablename__ = "empresa_documentos"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(30))
    arquivo_chave: Mapped[str] = mapped_column(String(200))
    mime: Mapped[str] = mapped_column(String(40))
    tamanho: Mapped[int] = mapped_column(Integer, default=0)
    enviado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    remover_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmpresaMidia(Base):
    __tablename__ = "empresa_midias"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(12))                                               # logo | capa | galeria | item | publicacao
    arquivo_chave: Mapped[str] = mapped_column(String(200))
    mime: Mapped[str] = mapped_column(String(40))
    largura: Mapped[int] = mapped_column(Integer, default=0)
    altura: Mapped[int] = mapped_column(Integer, default=0)
    tamanho: Mapped[int] = mapped_column(Integer, default=0)
    alt: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(12), default="pendente", index=True)             # pendente | aprovada | rejeitada
    enviado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    removido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmpresaCategoriaItem(Base):
    __tablename__ = "empresa_categorias_item"
    __table_args__ = (UniqueConstraint("empresa_id", "nome"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    nome: Mapped[str] = mapped_column(String(80))
    ordem: Mapped[int] = mapped_column(Integer, default=0)


class EmpresaItem(Base):
    """Prato, produto ou serviço. Preços em centavos (inteiros)."""
    __tablename__ = "empresa_itens"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(10), default="prato")                              # prato | produto | servico
    categoria_id: Mapped[int | None] = mapped_column(ForeignKey("empresa_categorias_item.id"), nullable=True)
    nome: Mapped[str] = mapped_column(String(160), default="")
    descricao: Mapped[str] = mapped_column(Text, default="")
    categoria_gastronomica: Mapped[str] = mapped_column(String(60), default="", index=True)
    ingredientes: Mapped[list] = mapped_column(JSON, default=list)
    preco_centavos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preco_promocional_centavos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    disponivel: Mapped[bool] = mapped_column(Boolean, default=True)
    horario_disponibilidade: Mapped[dict] = mapped_column(JSON, default=dict)                   # {"de": "11:00", "ate": "15:00", "dias": ["seg", ...]}
    caracteristicas: Mapped[list] = mapped_column(JSON, default=list)
    opcoes_adicionais: Mapped[list] = mapped_column(JSON, default=list)                         # [{"nome": "...", "preco_centavos": 500}]
    info_alimentar: Mapped[list] = mapped_column(JSON, default=list)                            # declaradas pelo estabelecimento
    destaque: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(10), default="rascunho", index=True)             # rascunho | publicado | inativo
    midia_ids: Mapped[list] = mapped_column(JSON, default=list)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, onupdate=agora)
    excluido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmpresaPublicacao(Base):
    __tablename__ = "empresa_publicacoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(14), default="novidade")
    titulo: Mapped[str] = mapped_column(String(160), default="")
    texto: Mapped[str] = mapped_column(Text, default="")
    midia_ids: Mapped[list] = mapped_column(JSON, default=list)
    video_url: Mapped[str] = mapped_column(String(400), default="")                             # vídeo só por link (o Turiz ainda não hospeda vídeo)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("empresa_itens.id"), nullable=True)
    cupom_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="rascunho", index=True)             # rascunho | programada | publicada | arquivada
    programada_para: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    publicada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    criado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, onupdate=agora)
    excluido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmpresaCampanha(Base):
    """Planejamento de campanha. O Turiz AINDA NÃO tem veiculação paga: nada é cobrado e nenhuma impressão é fabricada."""
    __tablename__ = "empresa_campanhas"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    nome: Mapped[str] = mapped_column(String(160), default="")
    objetivo: Mapped[str] = mapped_column(String(20), default="visibilidade")
    item_id: Mapped[int | None] = mapped_column(ForeignKey("empresa_itens.id"), nullable=True)
    titulo: Mapped[str] = mapped_column(String(160), default="")
    texto: Mapped[str] = mapped_column(Text, default="")
    midia_ids: Mapped[list] = mapped_column(JSON, default=list)
    inicio: Mapped[date | None] = mapped_column(Date, nullable=True)
    fim: Mapped[date | None] = mapped_column(Date, nullable=True)
    orcamento_centavos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="rascunho", index=True)             # rascunho | ativa | pausada | encerrada
    criado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, onupdate=agora)
    excluido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmpresaCupom(Base):
    __tablename__ = "empresa_cupons"
    __table_args__ = (UniqueConstraint("empresa_id", "codigo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    nome: Mapped[str] = mapped_column(String(120), default="")
    codigo: Mapped[str] = mapped_column(String(30))
    descricao: Mapped[str] = mapped_column(Text, default="")
    tipo_desconto: Mapped[str] = mapped_column(String(10), default="percentual")                # percentual | fixo
    valor_percentual: Mapped[int | None] = mapped_column(Integer, nullable=True)
    valor_fixo_centavos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("empresa_itens.id"), nullable=True)
    inicio: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    quantidade_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    limite_por_pessoa: Mapped[int] = mapped_column(Integer, default=1)
    condicoes: Mapped[str] = mapped_column(Text, default="")
    valor_minimo_centavos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="rascunho", index=True)             # rascunho | ativo | pausado | encerrado
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, onupdate=agora)
    excluido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CupomResgate(Base):
    """Resgate (a pessoa pegou o cupom) é diferente de uso (o estabelecimento confirmou o desconto). Quem resgatou é só um pseudônimo."""
    __tablename__ = "cupom_resgates"

    id: Mapped[int] = mapped_column(primary_key=True)
    cupom_id: Mapped[int] = mapped_column(ForeignKey("empresa_cupons.id"), index=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    pessoa_hash: Mapped[str] = mapped_column(String(24), index=True)                            # HMAC do usuário: só serve para o limite por pessoa
    codigo: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    estado: Mapped[str] = mapped_column(String(12), default="resgatado", index=True)            # resgatado | utilizado | cancelado
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    utilizado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)


class AnaliticoEvento(Base):
    """Evento anônimo. Sem usuário, sem IP, sem identificador estável: `visitante_hash` muda todo dia (HMAC com o dia),
    então a mesma pessoa em dias diferentes não é ligável. Categoria e bairro vêm do SERVIDOR (nunca do cliente)."""
    __tablename__ = "analitico_eventos"
    __table_args__ = (Index("ix_analitico_empresa_dia_tipo", "empresa_id", "dia", "tipo"), Index("ix_analitico_categoria_dia", "categoria", "dia"))

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(30), index=True)
    lugar_ref: Mapped[str] = mapped_column(String(60), default="", index=True)
    empresa_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    ref_id: Mapped[int | None] = mapped_column(Integer, nullable=True)                          # item, publicação, cupom ou campanha
    termo: Mapped[str] = mapped_column(String(80), default="")                                  # categoria gastronômica do item (tendências de pratos)
    categoria: Mapped[str] = mapped_column(String(60), default="")
    bairro: Mapped[str] = mapped_column(String(120), default="")
    visitante_hash: Mapped[str] = mapped_column(String(24), default="")
    dia: Mapped[date] = mapped_column(Date, index=True)
    hora: Mapped[int] = mapped_column(Integer, default=0)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class EmpresaNotificacao(Base):
    __tablename__ = "empresa_notificacoes"
    __table_args__ = (UniqueConstraint("empresa_id", "chave_unica"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(30))
    titulo: Mapped[str] = mapped_column(String(160), default="")
    corpo: Mapped[str] = mapped_column(String(400), default="")
    chave_unica: Mapped[str] = mapped_column(String(120))                                       # impede repetir a mesma notificação
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, index=True)
    lida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmpresaHistorico(Base):
    """Quem mudou o quê e quando. Guarda só os NOMES dos campos alterados, nunca os valores (podem ser sensíveis)."""
    __tablename__ = "empresa_historico"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id"), index=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    acao: Mapped[str] = mapped_column(String(40))
    entidade: Mapped[str] = mapped_column(String(30), default="")
    entidade_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    campos: Mapped[list] = mapped_column(JSON, default=list)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, index=True)
