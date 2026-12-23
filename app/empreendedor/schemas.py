"""Entradas validadas. Todos os modelos recusam campos desconhecidos (extra="forbid"): ninguém consegue mandar status_cadastro,
empresa_id, papel etc. no corpo (mass assignment). Textos perdem caracteres de controle; limites de tamanho são rejeitados (não cortados)."""
import re
from datetime import date, datetime
from typing import Annotated, Literal
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _limpa(v):
    return _CTRL.sub("", v).strip() if isinstance(v, str) else v


def T(n: int):
    return Annotated[str, BeforeValidator(_limpa), Field(max_length=n)]


def Lista(itens: int, chars: int = 60):
    return Annotated[list[T(chars)], Field(max_length=itens)]


CATEGORIAS = ("restaurante", "bar", "padaria", "doceria", "cafeteria", "lanchonete", "pizzaria", "hamburgueria", "japonesa", "sorveteria",
              "hortifruti", "loja", "servico", "outro")
DIAS = ("seg", "ter", "qua", "qui", "sex", "sab", "dom")
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
DINHEIRO = Field(None, ge=0, le=100_000_000)       # centavos (opcional)
DINHEIRO_OBRIGATORIO = Field(ge=0, le=100_000_000)


class Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _url(v):
    if v in (None, ""):
        return v
    if not re.match(r"^https?://[^\s<>\"']{3,380}$", v):
        raise ValueError("Endereço da internet inválido (use http:// ou https://)")
    return v


def _horarios(v):
    if v is None:
        return v
    if not isinstance(v, dict) or any(k not in DIAS for k in v):
        raise ValueError("Horários inválidos")
    for dia, faixas in v.items():
        if not isinstance(faixas, list) or len(faixas) > 4:
            raise ValueError("Horários inválidos")
        for f in faixas:
            if not (isinstance(f, list) and len(f) == 2 and all(isinstance(x, str) and HHMM.match(x) for x in f)):
                raise ValueError("Use o formato HH:MM")
    return v


class EmpresaEntrada(Base):
    nome_comercial: T(160) | None = None
    razao_social: T(200) | None = None
    cnpj: T(24) | None = None                  # só validado e transformado em hash; nunca devolvido
    identificacao_alternativa: T(200) | None = None
    categoria: Literal[*CATEGORIAS] | None = None
    subcategoria: T(60) | None = None
    descricao: T(2000) | None = None
    logo_midia_id: int | None = Field(None, ge=1)
    capa_midia_id: int | None = Field(None, ge=1)
    galeria: Annotated[list[int], Field(max_length=12)] | None = None
    endereco: T(300) | None = None
    bairro: T(120) | None = None
    cidade: T(120) | None = None
    estado: T(2) | None = None
    cep: T(9) | None = None
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    telefone: T(30) | None = None
    whatsapp: T(30) | None = None
    instagram: T(60) | None = None
    site: T(300) | None = None
    horarios: dict | None = None
    faixa_preco: int | None = Field(None, ge=1, le=4)
    pagamentos: Lista(12, 40) | None = None
    caracteristicas: Lista(20, 40) | None = None
    acessibilidade: Lista(12, 40) | None = None
    atendimento: Lista(8, 40) | None = None
    informacoes_adicionais: T(1500) | None = None

    _v_site = field_validator("site")(_url)
    _v_hor = field_validator("horarios")(_horarios)

    @field_validator("estado")
    @classmethod
    def _uf(cls, v):
        if v in (None, ""):
            return v
        if not re.match(r"^[A-Za-z]{2}$", v):
            raise ValueError("Use a sigla do estado (ex.: SP)")
        return v.upper()

    @field_validator("cep")
    @classmethod
    def _cep(cls, v):
        if v in (None, ""):
            return v
        d = re.sub(r"\D", "", v)
        if len(d) != 8:
            raise ValueError("CEP inválido")
        return f"{d[:5]}-{d[5:]}"

    @field_validator("instagram")
    @classmethod
    def _ig(cls, v):
        if v in (None, ""):
            return v
        v = v.lstrip("@")
        if not re.match(r"^[A-Za-z0-9._]{1,30}$", v):
            raise ValueError("Usuário do Instagram inválido")
        return v

    @field_validator("telefone", "whatsapp")
    @classmethod
    def _fone(cls, v):
        if v in (None, ""):
            return v
        if not re.match(r"^[0-9 ()+\-]{8,30}$", v):
            raise ValueError("Telefone inválido")
        return v


class EmpresaCriar(EmpresaEntrada):
    nome_comercial: T(160) = Field(min_length=2)
    categoria: Literal[*CATEGORIAS]


class VincularLugar(Base):
    lugar_id: int = Field(ge=1, le=2_147_483_647)


class ConviteEntrada(Base):
    papel: Literal["gerente", "colaborador"]
    dias: int = Field(7, ge=1, le=30)


class AceitarConvite(Base):
    codigo: T(80) = Field(min_length=10)


class PapelEntrada(Base):
    papel: Literal["gerente", "colaborador"]


class Decisao(Base):
    cadastro: Literal["aprovado", "recusado"] | None = None
    verificacao: Literal["verificada", "recusada", "necessita_atualizacao"] | None = None
    motivo: T(300) = ""

    @model_validator(mode="after")
    def _algo(self):
        if not self.cadastro and not self.verificacao:
            raise ValueError("Informe cadastro e/ou verificacao")
        if (self.cadastro == "recusado" or self.verificacao in ("recusada", "necessita_atualizacao")) and not self.motivo:
            raise ValueError("Explique o motivo para o proprietário")
        return self


class ModerarMidia(Base):
    status: Literal["aprovada", "rejeitada"]


class CategoriaItemEntrada(Base):
    nome: T(80) = Field(min_length=1)
    ordem: int = Field(0, ge=0, le=1000)


class Adicional(Base):
    nome: T(80) = Field(min_length=1)
    preco_centavos: int = DINHEIRO_OBRIGATORIO


class ItemEntrada(Base):
    tipo: Literal["prato", "produto", "servico"] | None = None
    categoria_id: int | None = Field(None, ge=1)
    nome: T(160) | None = None
    descricao: T(1500) | None = None
    categoria_gastronomica: T(60) | None = None
    ingredientes: Lista(40, 60) | None = None
    preco_centavos: int | None = DINHEIRO
    preco_promocional_centavos: int | None = DINHEIRO
    disponivel: bool | None = None
    horario_disponibilidade: dict | None = None
    caracteristicas: Lista(20, 40) | None = None
    opcoes_adicionais: Annotated[list[Adicional], Field(max_length=20)] | None = None
    info_alimentar: Lista(12, 40) | None = None
    destaque: bool | None = None
    status: Literal["rascunho", "publicado", "inativo"] | None = None
    midia_ids: Annotated[list[int], Field(max_length=8)] | None = None

    @field_validator("horario_disponibilidade")
    @classmethod
    def _hd(cls, v):
        if v is None:
            return v
        if set(v) - {"de", "ate", "dias"}:
            raise ValueError("Horário de disponibilidade inválido")
        for k in ("de", "ate"):
            if k in v and not (isinstance(v[k], str) and HHMM.match(v[k])):
                raise ValueError("Use o formato HH:MM")
        if "dias" in v and not (isinstance(v["dias"], list) and all(d in DIAS for d in v["dias"])):
            raise ValueError("Dias inválidos")
        return v


TIPOS_PUBLICACAO = ("foto", "video", "novo_prato", "novo_produto", "promocao", "evento", "novidade", "bastidores", "experiencia", "oferta", "comunicado")


class PublicacaoEntrada(Base):
    tipo: Literal[*TIPOS_PUBLICACAO] | None = None
    titulo: T(160) | None = None
    texto: T(3000) | None = None
    midia_ids: Annotated[list[int], Field(max_length=10)] | None = None
    video_url: T(400) | None = None
    item_id: int | None = Field(None, ge=1)
    cupom_id: int | None = Field(None, ge=1)
    programada_para: datetime | None = None

    _v_video = field_validator("video_url")(_url)


class AgendarPublicacao(Base):
    programada_para: datetime


class CampanhaEntrada(Base):
    nome: T(160) | None = None
    objetivo: Literal["visibilidade", "visualizar_prato", "visitas", "cupom"] | None = None
    item_id: int | None = Field(None, ge=1)
    titulo: T(160) | None = None
    texto: T(1000) | None = None
    midia_ids: Annotated[list[int], Field(max_length=6)] | None = None
    inicio: date | None = None
    fim: date | None = None
    orcamento_centavos: int | None = DINHEIRO


class CupomEntrada(Base):
    nome: T(120) | None = None
    codigo: T(30) | None = None
    descricao: T(600) | None = None
    tipo_desconto: Literal["percentual", "fixo"] | None = None
    valor_percentual: int | None = Field(None, ge=1, le=100)
    valor_fixo_centavos: int | None = Field(None, ge=1, le=100_000_000)
    item_id: int | None = Field(None, ge=1)
    inicio: datetime | None = None
    fim: datetime | None = None
    quantidade_total: int | None = Field(None, ge=1, le=1_000_000)
    limite_por_pessoa: int | None = Field(None, ge=1, le=100)
    condicoes: T(600) | None = None
    valor_minimo_centavos: int | None = Field(None, ge=0, le=100_000_000)

    @field_validator("codigo")
    @classmethod
    def _cod(cls, v):
        if v in (None, ""):
            return v
        v = v.upper().replace(" ", "")
        if not re.match(r"^[A-Z0-9_-]{3,30}$", v):
            raise ValueError("Use de 3 a 30 letras, números, _ ou -")
        return v


class UsoCupom(Base):
    codigo: T(12) = Field(min_length=4)
    valor_compra_centavos: int | None = DINHEIRO


class EventoEntrada(Base):
    """Evento anônimo vindo do app (visualização, clique...). Sem usuário. `visitante` é um sorteio local do aparelho; vira hash diário."""
    tipo: Literal["perfil_view", "item_view", "endereco_view", "endereco_click", "rota_aberta", "interesse", "publicacao_view", "publicacao_click",
                  "publicacao_salvar", "publicacao_compartilhar", "cupom_view", "campanha_impressao", "campanha_clique"]
    lugar_ref: T(60) | None = None
    empresa_id: int | None = Field(None, ge=1, le=2_147_483_647)
    ref_id: int | None = Field(None, ge=1, le=2_147_483_647)
    visitante: T(64) | None = None

    @model_validator(mode="after")
    def _alvo(self):
        if not self.lugar_ref and not self.empresa_id:
            raise ValueError("Informe lugar_ref ou empresa_id")
        return self


class Preferencias(Base):
    notificacoes: dict[str, bool] | None = None
    periodo_padrao: Literal["hoje", "7d", "30d", "90d", "mes", "mes_anterior"] | None = None
