"""Escala da coleta: lê os blocos `escala`, `municipios_ibge`, `cnaes_alvo` e `lotes` de `cobertura_config.yml`.

É o ÚNICO lugar que interpreta esses blocos: Receita, OSM, endereços, deduplicação e cobertura chamam `carregar()`.
Sem os blocos no arquivo, devolve o comportamento antigo (só a capital, CNAEs 5611xxx, raio de 60 m, sem lote), então
configurações de teste e instalações antigas continuam funcionando.

Valores inválidos NÃO são corrigidos em silêncio: levantam ValueError dizendo qual campo está errado.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
CAMINHO_PADRAO = RAIZ / "cobertura_config.yml"

# Nome oficial (IBGE) dos municípios usados pelo projeto. O nome serve para achar o código da Receita (que não é o do IBGE).
# Para incluir outro município, acrescente aqui ou escreva `- {codigo: "3509502", nome: "Campinas"}` no arquivo de configuração.
NOMES_IBGE = {
    "3550308": "São Paulo", "3518800": "Guarulhos", "3547809": "Santo André", "3548708": "São Bernardo do Campo",
    "3548807": "São Caetano do Sul", "3534401": "Osasco", "3505708": "Barueri", "3513801": "Diadema",
    "3529401": "Mauá", "3552809": "Taboão da Serra", "3510609": "Carapicuíba", "3513009": "Cotia",
}
CNAES_LEGADO = ("5611201", "5611202", "5611203", "5611204", "5611205")
LIMITES = {"passo_grid_graus": (0.005, 0.1), "raio_dedup_metros": (5, 200), "lote": (1, 1_000_000), "concorrencia_http": (1, 16)}


@dataclass(frozen=True)
class Municipio:
    ibge: str
    nome: str


@dataclass(frozen=True)
class Escala:
    municipios: tuple[Municipio, ...]
    cnaes: tuple[str, ...]
    raio_dedup_metros: int = 60                 # 60 = valor antigo do Deduplicador
    passo_grid_graus: float | None = None       # None = grade antiga 4x4 do OSM
    meta_minima: int | None = None
    meta_alvo: int | None = None
    receita_por_execucao: int | None = None     # None = processa tudo numa execução (comportamento antigo)
    enderecos_por_execucao: int | None = None
    concorrencia_http: int = 1
    configurada: bool = False                   # False: o arquivo não tem os blocos (valores antigos)

    @property
    def codigos_ibge(self) -> frozenset[str]:
        return frozenset(m.ibge for m in self.municipios)

    def nome_do(self, ibge: str) -> str:
        return next((m.nome for m in self.municipios if m.ibge == ibge), "")


def ibge_valido(codigo: str) -> bool:
    """7 dígitos, UF 35 (São Paulo) e dígito verificador do IBGE correto (pesos 1,2,1,2,1,2 nos 6 primeiros)."""
    if not re.fullmatch(r"35\d{5}", codigo):
        return False
    soma = sum(sum(divmod(int(d) * (1 if i % 2 == 0 else 2), 10)) for i, d in enumerate(codigo[:6]))
    return (10 - soma % 10) % 10 == int(codigo[6])


def _texto(v, tam: int) -> str:
    s = str(v).strip()
    # YAML sem aspas perde o zero à esquerda de um número (0111301 vira 111301): só nesse caso (um dígito a menos) completamos.
    # Um código curto digitado errado (56112) NÃO é completado: vira erro de validação, em vez de virar um código que nunca casa.
    return s.zfill(tam) if isinstance(v, int) and not isinstance(v, bool) and len(s) == tam - 1 else s


def _inteiro(cfg: dict, campo: str, minimo: int, maximo: int, padrao=None):
    v = cfg.get(campo, padrao)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or not minimo <= v <= maximo:
        raise ValueError(f"cobertura_config.yml: `{campo}` precisa ser um número inteiro entre {minimo} e {maximo} (veio {v!r})")
    return v


def _municipios(itens) -> tuple[Municipio, ...]:
    if not isinstance(itens, list) or not itens:
        raise ValueError("cobertura_config.yml: `municipios_ibge` precisa ser uma lista com ao menos um município")
    vistos, out = set(), []
    for it in itens:
        cod, nome = (_texto(it.get("codigo", ""), 7), str(it.get("nome", "")).strip()) if isinstance(it, dict) else (_texto(it, 7), "")
        if not ibge_valido(cod):
            raise ValueError(f"cobertura_config.yml: código de município inválido {cod!r} (esperado 7 dígitos do IBGE em São Paulo, 35xxxxx, com dígito verificador correto)")
        if cod in vistos:
            raise ValueError(f"cobertura_config.yml: município {cod} repetido em `municipios_ibge`")
        nome = nome or NOMES_IBGE.get(cod, "")
        if not nome:
            raise ValueError(f"cobertura_config.yml: município {cod} sem nome conhecido; escreva `- {{codigo: \"{cod}\", nome: \"...\"}}` ou acrescente em NOMES_IBGE")
        vistos.add(cod)
        out.append(Municipio(cod, nome))
    return tuple(out)


def _cnaes(itens) -> tuple[str, ...]:
    if not isinstance(itens, list) or not itens:
        raise ValueError("cobertura_config.yml: `cnaes_alvo` precisa ser uma lista com ao menos um CNAE")
    out = []
    for it in itens:
        c = _texto(it, 7)
        if not re.fullmatch(r"\d{7}", c):
            raise ValueError(f"cobertura_config.yml: CNAE inválido {c!r} (esperado 7 dígitos)")
        if c in out:
            raise ValueError(f"cobertura_config.yml: CNAE {c} repetido em `cnaes_alvo`")
        out.append(c)
    return tuple(out)


def interpretar(cfg: dict | None) -> Escala:
    cfg = cfg or {}
    legado = Escala(municipios=(Municipio("3550308", "São Paulo"),), cnaes=CNAES_LEGADO)
    if not any(k in cfg for k in ("escala", "municipios_ibge", "cnaes_alvo", "lotes")):
        return legado
    e, lotes = cfg.get("escala") or {}, cfg.get("lotes") or {}
    for nome, bloco in (("escala", e), ("lotes", lotes)):
        if not isinstance(bloco, dict):
            raise ValueError(f"cobertura_config.yml: `{nome}` precisa ser um bloco chave: valor")
    meta_min = _inteiro(e, "meta_minima", 1, 10_000_000)
    meta_alvo = _inteiro(e, "meta_alvo", 1, 10_000_000)
    if meta_min and meta_alvo and meta_min > meta_alvo:
        raise ValueError(f"cobertura_config.yml: `meta_minima` ({meta_min}) não pode passar de `meta_alvo` ({meta_alvo})")
    passo = e.get("passo_grid_graus")
    if passo is not None:
        lo, hi = LIMITES["passo_grid_graus"]
        if isinstance(passo, bool) or not isinstance(passo, (int, float)) or not lo <= passo <= hi:
            raise ValueError(f"cobertura_config.yml: `passo_grid_graus` precisa estar entre {lo} e {hi} graus (veio {passo!r})")
        passo = float(passo)
    lo, hi = LIMITES["raio_dedup_metros"]
    return Escala(
        municipios=_municipios(cfg["municipios_ibge"]) if "municipios_ibge" in cfg else legado.municipios,
        cnaes=_cnaes(cfg["cnaes_alvo"]) if "cnaes_alvo" in cfg else legado.cnaes,
        raio_dedup_metros=_inteiro(e, "raio_dedup_metros", lo, hi, 60),
        passo_grid_graus=passo, meta_minima=meta_min, meta_alvo=meta_alvo,
        receita_por_execucao=_inteiro(lotes, "receita_por_execucao", *LIMITES["lote"]),
        enderecos_por_execucao=_inteiro(lotes, "enderecos_por_execucao", *LIMITES["lote"]),
        concorrencia_http=_inteiro(lotes, "concorrencia_http", *LIMITES["concorrencia_http"], 1),
        configurada=True)


_CACHE: dict = {}


def caminho_config(caminho: str | os.PathLike | None = None) -> Path:
    return Path(caminho or os.environ.get("TURIZ_COBERTURA_CONFIG") or CAMINHO_PADRAO)


def carregar(caminho: str | os.PathLike | None = None) -> Escala:
    """Lê (e guarda em cache enquanto o arquivo não mudar) a escala. Sem o arquivo ou sem os blocos: comportamento antigo."""
    p = caminho_config(caminho)
    try:
        chave = (str(p.resolve()), p.stat().st_mtime_ns)
    except OSError:
        return interpretar(None)
    if chave not in _CACHE:
        with open(p, encoding="utf-8") as f:
            _CACHE.clear()
            _CACHE[chave] = interpretar(yaml.safe_load(f))
    return _CACHE[chave]


def limpar_cache() -> None:
    _CACHE.clear()
