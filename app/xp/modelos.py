"""Experiências com nota fiscal. Nunca guarda a chave da nota, o CNPJ, a imagem ou o valor: só HMACs, UF e mês de emissão."""
from datetime import datetime, timezone
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from ..db import Base


def agora() -> datetime:
    return datetime.now(timezone.utc)


class ExperienciaXP(Base):
    __tablename__ = "xp_experiencias"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    hash_nota: Mapped[str] = mapped_column(String(64), unique=True)        # a MESMA nota nunca vale duas vezes, para ninguém
    hash_emitente: Mapped[str] = mapped_column(String(64), index=True)
    uf: Mapped[str] = mapped_column(String(2), default="")
    ano_mes: Mapped[str] = mapped_column(String(4), default="")
    lugar_ref: Mapped[str] = mapped_column(String(60), default="", index=True)
    ip_hash: Mapped[str] = mapped_column(String(24), default="", index=True)
    status: Mapped[str] = mapped_column(String(10), default="pendente", index=True)     # pendente | revisao | aceita | recusada
    pontos: Mapped[int] = mapped_column(Integer, default=0)
    motivos: Mapped[list] = mapped_column(JSON, default=list)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora, index=True)
    decidido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decidido_por: Mapped[str] = mapped_column(String(60), default="")
