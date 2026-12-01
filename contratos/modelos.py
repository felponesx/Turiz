import re
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CAMPOS_PROIBIDOS = {"cnpj", "cpf", "email", "e-mail", "contact:email", "razao_social", "socios", "rg"}     # privacidade: nunca trafegam entre bots
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")


class StatusTarefa(str, Enum):
    concluida = "concluida"
    parcial = "parcial"
    sem_resultado = "sem_resultado"
    falhou = "falhou"
    aguardando_credencial = "aguardando_credencial"
    bloqueada = "bloqueada"


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TarefaBot(_Base):
    """O que o Core entrega a um bot."""
    tarefa_id: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9:_\-.]+$")
    bot: str = Field(pattern=r"^[a-z_]{2,40}$")
    tipo: str = Field(pattern=r"^[a-z_]{2,40}$")
    alvo: dict[str, Any] = Field(description="estabelecimento (id) e/ou região (distrito, categoria)")
    procurar: list[str] = Field(min_length=1, max_length=30, description="informações a encontrar (nomes de campos)")
    fontes_autorizadas: list[str] = Field(min_length=1, max_length=20)
    resultado_esperado: str = Field(min_length=3, max_length=300)
    origem: Literal["lacuna", "agenda", "manual", "dependencia", "reprocessamento"] = "manual"
    prioridade: Literal["critica", "alta", "normal", "baixa"] = "normal"
    limites: dict[str, int] = Field(default_factory=dict)

    @field_validator("procurar")
    @classmethod
    def _sem_campos_proibidos(cls, v):
        ruim = [c for c in v if c.lower() in CAMPOS_PROIBIDOS]
        if ruim:
            raise ValueError(f"campo proibido por privacidade: {ruim}")
        return v

    @field_validator("alvo")
    @classmethod
    def _alvo_nao_vazio(cls, v):
        if not any(k in v for k in ("lugar_id", "distrito", "categoria", "evento_id")):
            raise ValueError("alvo precisa de lugar_id, distrito, categoria ou evento_id")
        return v


class Evidencia(_Base):
    tipo: Literal["url", "trecho", "coordenada", "arquivo", "registro"]
    referencia: str = Field(min_length=1, max_length=500)
    trecho: str | None = Field(default=None, max_length=300)


class Achado(_Base):
    campo: str = Field(pattern=r"^[a-z_:]{2,40}$")
    valor: Any
    fonte_original: str = Field(min_length=3, max_length=500, description="de onde o dado veio (URL, API, arquivo). Obrigatória")
    coletado_em: datetime
    evidencia: list[Evidencia] = Field(min_length=1)
    confianca: float = Field(ge=0.0, le=1.0)
    fonte_independente: bool = Field(default=True, description="False se a fonte copia outra já usada (não conta como confirmação)")

    @field_validator("campo")
    @classmethod
    def _campo_ok(cls, v):
        if v.lower() in CAMPOS_PROIBIDOS:
            raise ValueError(f"campo proibido por privacidade: {v}")
        return v

    @field_validator("valor")
    @classmethod
    def _valor_sem_dado_pessoal(cls, v):
        txt = v if isinstance(v, str) else str(v)
        if _EMAIL.search(txt) or _CNPJ.search(txt) or _CPF.search(txt):
            raise ValueError("valor contém e-mail, CNPJ ou CPF: não é permitido")
        return v


class ResultadoBot(_Base):
    """O que o bot devolve ao Core."""
    tarefa_id: str
    bot: str
    versao_bot: str = Field(min_length=1, max_length=40)
    status: StatusTarefa
    achados: list[Achado] = Field(default_factory=list)
    precisa_reverificar: bool = False
    reverificar_em_dias: int | None = Field(default=None, ge=1, le=365)
    contagens: dict[str, int] = Field(default_factory=dict)
    erro: str | None = Field(default=None, max_length=300)
    duracao_s: float | None = Field(default=None, ge=0)
    modelo: str | None = Field(default=None, description="método/modelo usado (regra, ML, LLM) e sua versão: base do motor de aprendizado")

    @model_validator(mode="after")
    def _coerente(self):
        if self.status == StatusTarefa.concluida and not self.achados and not self.contagens:
            raise ValueError("tarefa concluída sem achados nem contagens: use status sem_resultado")
        if self.status == StatusTarefa.falhou and not self.erro:
            raise ValueError("tarefa que falhou precisa de erro")
        if self.reverificar_em_dias and not self.precisa_reverificar:
            raise ValueError("reverificar_em_dias exige precisa_reverificar=True")
        return self

    def confianca_media(self) -> float | None:
        return round(sum(a.confianca for a in self.achados) / len(self.achados), 3) if self.achados else None


def agora() -> datetime:
    return datetime.now(timezone.utc)
