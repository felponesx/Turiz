"""Geocodificação local por CEP, sem rede (e portanto sem o limite de 1 consulta/s da Nominatim).

Lê `data/ceps_sp.csv` (colunas `cep`, `lat`, `lng` ou `lon`, `bairro`; um ponto por CEP, ex.: centro do CEP no CNEFE/IBGE). Se o arquivo
não existir, o geocodificador fica inerte (`disponivel` = False) e quem o usa segue para a Nominatim como antes.

HONESTIDADE DO DADO: a coordenada que sai daqui é o centro do CEP (mais o espalhamento abaixo), NUNCA a posição do prédio. Quem grava esse
resultado precisa marcar `extra.coordenada_aproximada = true` (veja `enderecos.completar_local`). O espalhamento determinístico por número
predial (até ~12 m) existe só para os pontos de um mesmo CEP não ficarem empilhados no mapa; ele não acrescenta precisão.
"""
from __future__ import annotations

import csv
import hashlib
import re
from pathlib import Path

BASE_CEPS = Path(__file__).resolve().parents[2] / "data" / "ceps_sp.csv"
REGIAO = (-24.20, -23.15, -47.20, -46.05)       # sul, norte, oeste, leste (Grande São Paulo); ponto fora disso é erro de planilha
ESPALHAMENTO = 0.00022                          # graus (~24 m de lado): o deslocamento vai de -metade a +metade


def _limpar_cep(cep) -> str:
    """CEP com 8 dígitos ou "" (inválido). Um CEP gravado como número perde o zero à esquerda (1310100 -> 01310100); só esse caso é completado."""
    d = re.sub(r"\D", "", str(cep or ""))
    if len(d) == 7:
        d = d.zfill(8)
    return d if len(d) == 8 and d != "00000000" else ""


def _jitter_predial(cep: str, numero: str) -> tuple[float, float]:
    """Deslocamento determinístico (mesmo CEP + mesmo número = mesmo ponto, sempre) de no máximo ±ESPALHAMENTO/2 graus."""
    digest = hashlib.md5(f"{cep}:{numero}".encode("utf-8"), usedforsecurity=False).digest()     # não é segurança: só espalha pontos
    return ((digest[0] / 255.0) - 0.5) * ESPALHAMENTO, ((digest[1] / 255.0) - 0.5) * ESPALHAMENTO


def numero_do_endereco(endereco: str) -> str:
    m = re.search(r"(?:,|\s)\s*(\d{1,5})\b", endereco or "")
    return m.group(1) if m else ""


class GeocoderRapido:
    def __init__(self, caminho_csv: Path | str = BASE_CEPS):
        self.indice_cep: dict[str, tuple[float, float, str]] = {}
        self.prefixo_cep: dict[str, tuple[float, float, str]] = {}
        caminho = Path(caminho_csv)
        if caminho.exists():
            self._carregar(caminho)

    @property
    def disponivel(self) -> bool:
        return bool(self.indice_cep)

    def _carregar(self, caminho_csv: Path) -> None:
        soma: dict[str, list] = {}
        with caminho_csv.open("r", encoding="utf-8", errors="ignore", newline="") as f:
            for row in csv.DictReader(f):
                cep = _limpar_cep(row.get("cep", ""))
                if not cep:
                    continue
                try:
                    lat = float(row["lat"])
                    lng = float(row.get("lng") or row["lon"])
                except (KeyError, ValueError, TypeError):
                    continue
                if not (REGIAO[0] <= lat <= REGIAO[1] and REGIAO[2] <= lng <= REGIAO[3]):
                    continue
                bairro = (row.get("bairro") or "").strip()
                self.indice_cep[cep] = (lat, lng, bairro)
                s = soma.setdefault(cep[:5], [0.0, 0.0, 0, {}])      # prefixo = média dos CEPs do setor (não o primeiro que apareceu)
                s[0] += lat
                s[1] += lng
                s[2] += 1
                if bairro:
                    s[3][bairro] = s[3].get(bairro, 0) + 1
        for pref, (sl, sg, n, bairros) in soma.items():
            self.prefixo_cep[pref] = (sl / n, sg / n, max(sorted(bairros), key=bairros.get) if bairros else "")

    def bairro_do_cep(self, cep: str) -> str:
        """Bairro do CEP exato (nunca do prefixo: o setor de 5 dígitos costuma cruzar bairros). "" se não souber."""
        base = self.indice_cep.get(_limpar_cep(cep))
        return base[2] if base else ""

    def resolver_detalhado(self, cep: str, numero: str = "", espalhar: bool = True, permitir_prefixo: bool = True) -> dict | None:
        """{"lat", "lng", "bairro", "precisao": "cep"|"prefixo"} ou None. `prefixo` = média do setor (erro de quilômetros): chamadores
        que gravam dado devem passar permitir_prefixo=False."""
        limpo = _limpar_cep(cep)
        if not limpo:
            return None
        base, precisao = self.indice_cep.get(limpo), "cep"
        if base is None and permitir_prefixo:
            base, precisao = self.prefixo_cep.get(limpo[:5]), "prefixo"
        if base is None:
            return None
        dlat, dlng = _jitter_predial(limpo, str(numero or "")) if espalhar else (0.0, 0.0)
        return {"lat": round(base[0] + dlat, 5), "lng": round(base[1] + dlng, 5), "bairro": base[2], "precisao": precisao}

    def resolver(self, cep: str, numero: str = "", espalhar: bool = True) -> tuple[float, float, str] | None:
        r = self.resolver_detalhado(cep, numero, espalhar)
        return (r["lat"], r["lng"], r["bairro"]) if r else None
