#!/usr/bin/env python3
"""Varredura de privacidade dos dados versionados: nenhum CNPJ, CPF ou e-mail pode estar no repositório (regra do projeto).
Procura em data/ e subpastas (.json, .json.gz e .jsonl), em todos os campos, exceto identificadores técnicos ('fonte_id'/'id'/'url',
que são hashes/links) e ids internos no formato prefixo:hash (ex.: receita:78799541084576e9, um hash hexadecimal que pode conter
14 dígitos seguidos sem ser CNPJ).
Sai com código 1 se achar algo, e NUNCA imprime o valor encontrado (só arquivo, campo e tipo), para não vazar o dado no log do CI."""
import glob
import gzip
import json
import re
import sys

CNPJ = re.compile(r"(?<!\d)\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}(?!\d)")
CNPJ_CRU = re.compile(r"(?<![\d.])\d{14}(?![\d])")
CPF = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
ID_HASH = re.compile(r"\b[a-z_]+:[0-9a-f]{16}\b")      # id interno = prefixo da fonte + hash hexadecimal de 16 caracteres
IGNORAR = {"fonte_id", "id", "lugar_fonte_id", "url", "thumb_url", "creditos_url", "ingresso_url", "imagem_url", "hash_nota", "hash_emitente", "pagina", "arquivo"}


SO_PONTUADO = {"site"}      # URLs podem ter ids numéricos longos (ex.: loja 12345678901234): nelas, 14 dígitos só contam se forem CNPJ válido
URLS = {"site", "url", "thumb_url", "creditos_url", "ingresso_url", "imagem_url", "pagina"}


def _cnpj_valido(d: str) -> bool:
    """Mesma conta de app/cnpj.py (este script roda sozinho, sem o pacote app). Carimbo AAAAMMDDhhmmss não conta."""
    if len(set(d)) == 1:
        return False
    n = [int(c) for c in d]

    def dv(k):
        r = sum(a * b for a, b in zip(n[:k], list(range(k - 7, 1, -1)) + list(range(9, 1, -1)))) % 11
        return 0 if r < 2 else 11 - r
    a, me, di, h, mi, se = int(d[:4]), int(d[4:6]), int(d[6:8]), int(d[8:10]), int(d[10:12]), int(d[12:])
    data_hora = 1990 <= a <= 2099 and 1 <= me <= 12 and 1 <= di <= 31 and h < 24 and mi < 60 and se < 60 and int(d[8:12]) > 99
    return dv(12) == n[12] and dv(13) == n[13] and not data_hora


def contem_cnpj(texto: str) -> bool:
    return bool(CNPJ.search(texto)) or any(_cnpj_valido(m) for m in re.findall(r"(?<!\d)\d{14}(?!\d)", texto))


def varrer(obj, caminho, achados, arq, campo=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in URLS and isinstance(v, str):
                if contem_cnpj(v):
                    achados.append((arq, f"{caminho}.{k}" if caminho else k, "CNPJ em URL"))
                if k in IGNORAR:
                    continue
            if k in IGNORAR:
                continue
            varrer(v, f"{caminho}.{k}" if caminho else k, achados, arq, k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            varrer(v, f"{caminho}[]", achados, arq, campo)
    elif isinstance(obj, str):
        obj = ID_HASH.sub(" ", obj)
        for tipo, rx in (("CNPJ", CNPJ), ("CNPJ(14 dígitos)", CNPJ_CRU), ("CPF", CPF), ("e-mail", EMAIL)):
            if tipo == "CNPJ(14 dígitos)" and campo in SO_PONTUADO:
                continue
            if rx.search(obj):
                achados.append((arq, caminho, tipo))


def _ler(arq):
    abrir = gzip.open if arq.endswith(".gz") else open
    with abrir(arq, "rt", encoding="utf-8") as f:
        if arq.endswith(".jsonl"):
            return [json.loads(linha) for linha in f if linha.strip()]
        return json.load(f)


def main(padroes=("data/**/*.json", "data/**/*.json.gz", "data/**/*.jsonl")):
    achados, arquivos = [], 0
    for padrao in padroes:
        for arq in sorted(glob.glob(padrao, recursive=True)):
            arquivos += 1
            try:
                dados = _ler(arq)
            except Exception as exc:                          # arquivo ilegível também é problema
                achados.append((arq, "-", f"ilegível: {type(exc).__name__}"))
                continue
            varrer(dados, "", achados, arq)
    resumo = {}
    for arq, campo, tipo in achados:
        resumo[(arq, campo, tipo)] = resumo.get((arq, campo, tipo), 0) + 1
    for (arq, campo, tipo), n in resumo.items():
        print(f"ACHADO {tipo} em {arq} campo={campo} ocorrências={n}")
    print(f"varredura de privacidade: {arquivos} arquivos, {len(achados)} ocorrências")
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
