"""Tabelas do OMNIDATA (migração 0004). Os dados vivem em data/omnidata/*.json(.gz) no git e são carregados no banco
por omnidata.banco.carregar() — o mesmo modelo do resto do projeto (banco efêmero reconstruído a partir dos arquivos).
`lugar_ref` = "fonte:fonte_id" do registro em `lugares` (estável entre execuções; nunca contém CNPJ)."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models import agora

REF = 220


def _dt(nullable=True, **kw):
    return mapped_column(DateTime(timezone=True), nullable=nullable, **kw)


class Fonte(Base):
    __tablename__ = "fontes"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    categoria: Mapped[str] = mapped_column(String(30), index=True)
    tipo: Mapped[str] = mapped_column(String(30))
    url: Mapped[str] = mapped_column(String(400), default="")
    metodo: Mapped[str] = mapped_column(String(300), default="")
    frequencia_horas: Mapped[float | None] = mapped_column(Float, nullable=True)
    autorizacao: Mapped[str] = mapped_column(String(40), default="")
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    confiabilidade: Mapped[float] = mapped_column(Float, default=0.5)
    status: Mapped[str] = mapped_column(String(30), index=True, default="nunca_executada")
    motivo: Mapped[str] = mapped_column(String(300), default="")
    atualizado_em: Mapped[datetime | None] = _dt(default=agora)


class FonteExecucao(Base):
    __tablename__ = "fonte_execucoes"
    __table_args__ = (UniqueConstraint("fonte_id", "inicio"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    fonte_id: Mapped[str] = mapped_column(String(60), ForeignKey("fontes.id", ondelete="CASCADE"), index=True)
    inicio: Mapped[datetime] = _dt(False, index=True)
    fim: Mapped[datetime | None] = _dt()
    status: Mapped[str] = mapped_column(String(20), index=True)
    encontrados: Mapped[int] = mapped_column(Integer, default=0)
    novos: Mapped[int] = mapped_column(Integer, default=0)
    atualizados: Mapped[int] = mapped_column(Integer, default=0)
    rejeitados: Mapped[int] = mapped_column(Integer, default=0)
    erros: Mapped[int] = mapped_column(Integer, default=0)
    mensagem: Mapped[str] = mapped_column(String(200), default="")
    origem: Mapped[str] = mapped_column(String(60), default="")


class RegistroFonte(Base):
    """Registro bruto por fonte (o que cada fonte disse sobre um lugar), antes da consolidação."""
    __tablename__ = "registros_fonte"
    __table_args__ = (UniqueConstraint("fonte_id", "ref_externa"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    fonte_id: Mapped[str] = mapped_column(String(60), index=True)
    ref_externa: Mapped[str] = mapped_column(String(REF))
    lugar_ref: Mapped[str] = mapped_column(String(REF), index=True, default="")
    url: Mapped[str] = mapped_column(String(500), default="")
    hash_conteudo: Mapped[str] = mapped_column(String(40), default="")
    dados: Mapped[dict] = mapped_column(JSON, default=dict)
    coletado_em: Mapped[datetime | None] = _dt()


class Observacao(Base):
    """Proveniência por campo."""
    __tablename__ = "observacoes"
    __table_args__ = (Index("ix_observacoes_ref_campo", "lugar_ref", "campo"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    lugar_ref: Mapped[str] = mapped_column(String(REF))
    campo: Mapped[str] = mapped_column(String(40), index=True)
    valor_original: Mapped[dict | list | str | None] = mapped_column(JSON, nullable=True)
    valor_normalizado: Mapped[str] = mapped_column(String(500), default="")
    fonte: Mapped[str] = mapped_column(String(60), index=True)
    url_fonte: Mapped[str] = mapped_column(String(500), default="")
    metodo: Mapped[str] = mapped_column(String(60), default="")
    confianca: Mapped[float] = mapped_column(Float, default=0.5)
    status: Mapped[str] = mapped_column(String(20), index=True, default="observado")   # observado | verificado | confirmado
    coletado_em: Mapped[datetime | None] = _dt()
    verificado_em: Mapped[datetime | None] = _dt()


class MencaoEditorial(Base):
    __tablename__ = "mencoes_editoriais"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    lugar_ref: Mapped[str] = mapped_column(String(REF), index=True)
    veiculo: Mapped[str] = mapped_column(String(120), index=True)
    titulo: Mapped[str] = mapped_column(String(260))
    link: Mapped[str] = mapped_column(String(600))
    data: Mapped[datetime | None] = _dt(index=True)
    trecho: Mapped[str] = mapped_column(String(220), default="")
    tipo: Mapped[str] = mapped_column(String(20), default="outro")
    metodo: Mapped[str] = mapped_column(String(60), default="")
    coletado_em: Mapped[datetime | None] = _dt()


class Noticia(Base):
    __tablename__ = "noticias"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    veiculo: Mapped[str] = mapped_column(String(120), index=True)
    titulo: Mapped[str] = mapped_column(String(260))
    link: Mapped[str] = mapped_column(String(600))
    data: Mapped[datetime | None] = _dt(index=True)
    trecho: Mapped[str] = mapped_column(String(220), default="")
    tipo: Mapped[str] = mapped_column(String(30), index=True)
    confianca: Mapped[float] = mapped_column(Float, default=0.5)
    classificado_por: Mapped[str] = mapped_column(String(80), default="")
    lugares: Mapped[list] = mapped_column(JSON, default=list)
    coletado_em: Mapped[datetime | None] = _dt()


class ReferenciaSocial(Base):
    __tablename__ = "referencias_sociais"
    __table_args__ = (UniqueConstraint("lugar_ref", "rede", "usuario"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    lugar_ref: Mapped[str] = mapped_column(String(REF), index=True)
    rede: Mapped[str] = mapped_column(String(20), index=True)
    usuario: Mapped[str] = mapped_column(String(80))
    url: Mapped[str] = mapped_column(String(400))
    origem: Mapped[str] = mapped_column(String(30), default="")
    status: Mapped[str] = mapped_column(String(20), default="provavel")
    metricas: Mapped[dict] = mapped_column(JSON, default=dict)
    verificado_em: Mapped[datetime | None] = _dt()


class RelacaoEntidade(Base):
    __tablename__ = "relacoes_entidades"
    __table_args__ = (UniqueConstraint("ref_a", "ref_b"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    ref_a: Mapped[str] = mapped_column(String(REF), index=True)
    ref_b: Mapped[str] = mapped_column(String(REF), index=True)
    nivel: Mapped[str] = mapped_column(String(20), index=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    estado: Mapped[str] = mapped_column(String(20), index=True)       # fundida | pendente | rejeitada | desfeita | distinta
    origem: Mapped[str] = mapped_column(String(20), default="calculo")
    canonico: Mapped[str] = mapped_column(String(REF), default="")
    duplicado: Mapped[str] = mapped_column(String(REF), default="")
    motivo: Mapped[str] = mapped_column(String(200), default="")
    sinais: Mapped[dict] = mapped_column(JSON, default=dict)
    decisao: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    atualizado_em: Mapped[datetime | None] = _dt()


class HistoricoMudanca(Base):
    __tablename__ = "historico_mudancas"
    id: Mapped[int] = mapped_column(primary_key=True)
    quando: Mapped[datetime] = _dt(False, index=True)
    lugar_ref: Mapped[str] = mapped_column(String(REF), index=True)
    tipo: Mapped[str] = mapped_column(String(30), index=True)        # novo | alterado | nao_encontrado | site_alterado | entidade
    origem: Mapped[str] = mapped_column(String(30), default="lugares")
    campos: Mapped[dict] = mapped_column(JSON, default=dict)


class Verificacao(Base):
    __tablename__ = "verificacoes"
    id: Mapped[int] = mapped_column(primary_key=True)
    lugar_ref: Mapped[str] = mapped_column(String(REF), index=True)
    tipo: Mapped[str] = mapped_column(String(30), index=True)         # site_oficial | localizacao | cadastral
    resultado: Mapped[str] = mapped_column(String(30))
    evidencia: Mapped[str] = mapped_column(String(300), default="")
    url: Mapped[str] = mapped_column(String(500), default="")
    verificado_em: Mapped[datetime | None] = _dt()


class JobDescoberta(Base):
    __tablename__ = "jobs_descoberta"
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(40), index=True)
    alvo: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), index=True, default="na_fila")
    tentativas: Mapped[int] = mapped_column(Integer, default=0)
    erro: Mapped[str] = mapped_column(String(300), default="")
    resultado: Mapped[dict] = mapped_column(JSON, default=dict)
    criado_em: Mapped[datetime | None] = _dt(default=agora)
    iniciado_em: Mapped[datetime | None] = _dt()
    concluido_em: Mapped[datetime | None] = _dt()


class ExecucaoBot(Base):
    __tablename__ = "execucoes_bots"
    __table_args__ = (UniqueConstraint("bot", "inicio"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    bot: Mapped[str] = mapped_column(String(40), index=True)
    inicio: Mapped[datetime] = _dt(False, index=True)
    fim: Mapped[datetime | None] = _dt()
    estado: Mapped[str] = mapped_column(String(30), index=True)
    contagem: Mapped[dict] = mapped_column(JSON, default=dict)
    mensagem: Mapped[str] = mapped_column(String(300), default="")


class Insight(Base):
    __tablename__ = "insights"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(30), index=True)
    titulo: Mapped[str] = mapped_column(String(200))
    texto: Mapped[str] = mapped_column(Text, default="")
    evidencias: Mapped[list] = mapped_column(JSON, default=list)
    prioridade: Mapped[str] = mapped_column(String(20), default="normal")
    gerado_em: Mapped[datetime | None] = _dt()


class SugestaoUsuario(Base):
    """Indicação enviada por usuário. Nunca é publicada sozinha: entra 'pendente' e passa por validação e revisão.
    LGPD: não guardamos IP (só um hash com segredo, para antispam), nem nome/e-mail/telefone de quem indicou."""
    __tablename__ = "sugestoes_usuarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20), index=True)         # restaurante | bar | evento | correcao
    nome: Mapped[str] = mapped_column(String(160))
    endereco: Mapped[str] = mapped_column(String(300), default="")
    bairro: Mapped[str] = mapped_column(String(120), default="")
    link: Mapped[str] = mapped_column(String(400), default="")
    comentario: Mapped[str] = mapped_column(String(500), default="")
    ip_hash: Mapped[str] = mapped_column(String(24), index=True, default="")
    status: Mapped[str] = mapped_column(String(20), index=True, default="pendente")   # pendente | aprovada | rejeitada | duplicada | spam
    motivo: Mapped[str] = mapped_column(String(200), default="")
    lugar_ref: Mapped[str] = mapped_column(String(REF), default="")
    criado_em: Mapped[datetime] = _dt(False, default=agora, index=True)
    revisado_em: Mapped[datetime | None] = _dt()
    revisado_por: Mapped[str] = mapped_column(String(60), default="")


class Prato(Base):
    __tablename__ = "pratos"
    id: Mapped[int] = mapped_column(primary_key=True)
    lugar_ref: Mapped[str] = mapped_column(String(REF), index=True)
    nome: Mapped[str] = mapped_column(String(200), index=True)
    descricao: Mapped[str] = mapped_column(String(500), default="")
    secao: Mapped[str] = mapped_column(String(120), default="")
    preco: Mapped[float | None] = mapped_column(Float, nullable=True)
    fonte: Mapped[str] = mapped_column(String(60), default="")
    url_fonte: Mapped[str] = mapped_column(String(500), default="")
    coletado_em: Mapped[datetime | None] = _dt()


class QualidadeLugar(Base):
    __tablename__ = "qualidade_lugares"
    lugar_ref: Mapped[str] = mapped_column(String(REF), primary_key=True)
    score: Mapped[int] = mapped_column(Integer, index=True)
    dimensoes: Mapped[dict] = mapped_column(JSON, default=dict)
    calculado_em: Mapped[datetime | None] = _dt()


class Alerta(Base):
    __tablename__ = "alertas"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(40), index=True)
    alvo: Mapped[str] = mapped_column(String(80))
    nivel: Mapped[str] = mapped_column(String(10))
    texto: Mapped[str] = mapped_column(String(300))
    estado: Mapped[str] = mapped_column(String(12), index=True)
    ocorrencias: Mapped[int] = mapped_column(Integer, default=1)
    primeiro_em: Mapped[datetime | None] = _dt()
    ultimo_em: Mapped[datetime | None] = _dt()
    resolvido_em: Mapped[datetime | None] = _dt()
