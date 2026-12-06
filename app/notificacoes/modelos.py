"""Tabelas de notificações. O dono vem sempre da sessão; nada aqui é lido por id sem conferir o usuário."""
from datetime import datetime, timezone
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from ..db import Base


def agora() -> datetime:
    return datetime.now(timezone.utc)


class Notificacao(Base):
    __tablename__ = "notificacoes"
    __table_args__ = (UniqueConstraint("usuario_id", "chave", name="uq_notificacao_usuario_chave"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    categoria: Mapped[str] = mapped_column(String(16), index=True)
    titulo: Mapped[str] = mapped_column(String(120))
    corpo: Mapped[str] = mapped_column(String(400), default="")
    link: Mapped[str] = mapped_column(String(80), default="")              # rota interna do app (nunca URL externa)
    critica: Mapped[bool] = mapped_column(Boolean, default=False)          # segurança: não pode ser desligada
    chave: Mapped[str] = mapped_column(String(120))                        # deduplicação (mesmo fato = uma notificação)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, index=True)
    lida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    apagada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)   # apagar esconde; a chave fica para não recriar


class NotificacaoPreferencia(Base):
    __tablename__ = "notificacao_preferencias"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True)
    prefs: Mapped[dict] = mapped_column(JSON, default=dict)                # {categoria: {app, email, push}}
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, onupdate=agora)


class PushInscricao(Base):
    """Inscrição Web Push. O endereço e as chaves ficam cifrados (Fernet); só o hash do endereço fica em claro, para deduplicar."""
    __tablename__ = "push_inscricoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    endpoint_hash: Mapped[str] = mapped_column(String(64), unique=True)
    dados_cifrados: Mapped[str] = mapped_column(Text)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    ultimo_envio_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    falhas: Mapped[int] = mapped_column(Integer, default=0)
