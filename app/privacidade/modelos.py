"""Consentimento (prova da escolha: versão da política, categorias, quando e onde foi feita) e solicitações do titular (LGPD art. 18)."""
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from ..db import Base


def agora() -> datetime:
    return datetime.now(timezone.utc)


class Consentimento(Base):
    """Cada escolha vira uma linha (histórico; nunca sobrescreve). Sem IP, sem navegador: só o necessário para provar a escolha."""
    __tablename__ = "consentimentos"

    id: Mapped[int] = mapped_column(primary_key=True)
    registro: Mapped[str] = mapped_column(String(32), index=True)          # identificador aleatório gerado no aparelho (não identifica a pessoa)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=True, index=True)
    versao: Mapped[str] = mapped_column(String(16))
    preferencias: Mapped[bool] = mapped_column(Boolean, default=False)
    analise: Mapped[bool] = mapped_column(Boolean, default=False)
    marketing: Mapped[bool] = mapped_column(Boolean, default=False)
    origem: Mapped[str] = mapped_column(String(16), default="banner")      # banner | preferencias | configuracoes | revogacao
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, index=True)


class SolicitacaoTitular(Base):
    __tablename__ = "solicitacoes_titular"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))
    mensagem: Mapped[str] = mapped_column(String(1000), default="")
    status: Mapped[str] = mapped_column(String(14), default="aberta", index=True)      # aberta | em_andamento | concluida | recusada
    resposta: Mapped[str] = mapped_column(String(1000), default="")
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    prazo_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, onupdate=agora)
