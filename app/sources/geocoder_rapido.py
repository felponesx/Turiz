"""Coordenada aproximada a partir de CEP, sem rede: tabela local data/ceps_sp.csv (colunas cep, lat, lng, bairro), se existir.
O resultado é o CENTRO do CEP com um deslocamento determinístico de até ~12 m por número predial, só para os pins não ficarem empilhados.
É posição APROXIMADA: quem usar deve marcar `coordenada_aproximada`. Sem o CSV, `resolver` devolve None (nada é inventado).
Atenção: o `enderecos.py` faz o caminho inverso (coordenada -> endereço, via Nominatim), por isso este módulo não é chamado por ele."""
import csv
import hashlib
import re
from pathlib import Path

BASE_CEPS = Path(__file__).resolve().parents[2] / "data" / "ceps_sp.csv"


def _limpar_cep(cep: str) -> str:
    return re.sub(r"\D", "", str(cep or "")).zfill(8)


def _jitter_predial(cep: str, numero: str) -> tuple[float, float]:
    digest = hashlib.md5(f"{cep}:{numero}".encode("utf-8"), usedforsecurity=False).digest()
    return ((digest[0] / 255.0) - 0.5) * 0.00022, ((digest[1] / 255.0) - 0.5) * 0.00022


class GeocoderRapido:
    def __init__(self, caminho_csv: Path = BASE_CEPS):
        self.indice_cep: dict[str, tuple[float, float, str]] = {}
        self.prefixo_cep: dict[str, tuple[float, float, str]] = {}
        if Path(caminho_csv).exists():
            self._carregar(Path(caminho_csv))

    def _carregar(self, caminho_csv: Path) -> None:
        with caminho_csv.open("r", encoding="utf-8", errors="ignore") as f:
            for row in csv.DictReader(f):
                cep = _limpar_cep(row.get("cep", ""))
                if len(cep) != 8 or cep == "00000000":
                    continue
                try:
                    lat, lng = float(row["lat"]), float(row["lng"])
                except (KeyError, ValueError, TypeError):
                    continue
                bairro = (row.get("bairro") or "").strip()
                self.indice_cep[cep] = (lat, lng, bairro)
                self.prefixo_cep.setdefault(cep[:5], (lat, lng, bairro))

    def resolver(self, cep: str, numero: str = "") -> tuple[float, float, str] | None:
        cep_limpo = _limpar_cep(cep)
        base = self.indice_cep.get(cep_limpo) or self.prefixo_cep.get(cep_limpo[:5])
        if not base:
            return None
        dlat, dlng = _jitter_predial(cep_limpo, str(numero or ""))
        return round(base[0] + dlat, 5), round(base[1] + dlng, 5), base[2]
