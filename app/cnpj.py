"""Reconhece CNPJ dentro de um texto qualquer (inclusive URL), para que ele nunca seja gravado (regra do projeto).

Em URL, 14 dígitos seguidos podem ser só um id ou uma data (20260809180837); por isso, sem pontuação, só conta como CNPJ quando
os dois dígitos verificadores batem (um número qualquer passa nessa conta em ~1% dos casos: na dúvida, o dado sai).
"""
from __future__ import annotations

import re

_PONTUADO = re.compile(r"(?<!\d)\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}(?!\d)")
_CRU = re.compile(r"(?<!\d)\d{14}(?!\d)")


def cnpj_valido(digitos: str) -> bool:
    if len(digitos) != 14 or not digitos.isdigit() or len(set(digitos)) == 1:
        return False
    n = [int(c) for c in digitos]

    def dv(k: int) -> int:
        pesos = list(range(k - 7, 1, -1)) + list(range(9, 1, -1))
        r = sum(a * b for a, b in zip(n[:k], pesos)) % 11
        return 0 if r < 2 else 11 - r
    return dv(12) == n[12] and dv(13) == n[13]


def _parece_data_hora(d: str) -> bool:
    """AAAAMMDDhhmmss (nome de arquivo com carimbo de hora). Filial 0000-0099 (00h00-00h59) continua contando como CNPJ."""
    a, me, di, h, mi, se = int(d[:4]), int(d[4:6]), int(d[6:8]), int(d[8:10]), int(d[10:12]), int(d[12:])
    return 1990 <= a <= 2099 and 1 <= me <= 12 and 1 <= di <= 31 and h < 24 and mi < 60 and se < 60 and int(d[8:12]) > 99


def contem_cnpj(texto: str | None) -> bool:
    t = texto or ""
    return bool(_PONTUADO.search(t)) or any(cnpj_valido(m) and not _parece_data_hora(m) for m in _CRU.findall(t))
