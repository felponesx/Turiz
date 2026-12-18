"""Esquemas de saída por tarefa (pydantic). Uma resposta que não passa no esquema é descartada, nunca "consertada"."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

TIPOS_NOTICIA = ("inauguracao", "fechamento", "mudanca_endereco", "novo_chef", "novo_prato", "evento", "premiacao", "expansao", "mudanca_cardapio", "tendencia", "turne", "festival", "ingressos", "outro")
TIPOS_MENCAO = ("recomendacao", "critica", "lista", "premiacao", "noticia", "outro")


class Noticia(BaseModel):
    tipo: Literal[TIPOS_NOTICIA]
    estabelecimentos: list[str] = Field(default_factory=list, max_length=10, description="nomes de bares/restaurantes citados, exatamente como no texto")
    bairro: Optional[str] = Field(default=None, max_length=60)
    confianca: float = Field(ge=0, le=1)


class Mencao(BaseModel):
    tipo: Literal[TIPOS_MENCAO]
    estabelecimentos: list[str] = Field(default_factory=list, max_length=20)
    pratos: list[str] = Field(default_factory=list, max_length=20)
    confianca: float = Field(ge=0, le=1)


class Evento(BaseModel):
    titulo: str = Field(max_length=200)
    data_inicio: Optional[str] = Field(default=None, description="AAAA-MM-DD ou AAAA-MM-DDTHH:MM, só se estiver escrito no texto")
    local: Optional[str] = Field(default=None, max_length=200)
    link_oficial: Optional[str] = Field(default=None, max_length=500)
    confianca: float = Field(ge=0, le=1)


ESQUEMAS = {"classificar_noticia": Noticia, "extrair_mencao": Mencao, "extrair_evento": Evento}
