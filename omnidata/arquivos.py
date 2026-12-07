"""Leitura e gravação dos arquivos do OMNIDATA (data/omnidata/*), no mesmo padrão do projeto: JSON compacto, gzip sem timestamp
(o mesmo conteúdo gera os mesmos bytes, então reexecutar não cria commit à toa) e gravação atômica."""
import gzip
import json
import os

from . import DADOS_PADRAO, PASTA


def pasta(dados: str = DADOS_PADRAO) -> str:
    p = os.path.join(dados, PASTA)
    os.makedirs(p, exist_ok=True)
    return p


def _sem_ext(nome: str) -> tuple[str, bool]:
    for suf in (".json.gz", ".json"):
        if nome.endswith(suf):
            return nome[: -len(suf)], suf == ".json.gz"
    return nome, False


def ler(dados: str, nome: str, padrao=None):
    base = os.path.join(dados, PASTA, _sem_ext(nome)[0])
    for arq, abrir in ((base + ".json", lambda p: open(p, encoding="utf-8")), (base + ".json.gz", lambda p: gzip.open(p, "rt", encoding="utf-8"))):
        if os.path.exists(arq):
            with abrir(arq) as f:
                return json.load(f)
    return padrao


def gravar(dados: str, nome: str, obj, gz: bool = False) -> str:
    nome, eh_gz = _sem_ext(nome)
    gz = gz or eh_gz
    caminho = os.path.join(pasta(dados), nome + (".json.gz" if gz else ".json"))
    txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=False, default=str)
    tmp = caminho + ".tmp"
    if gz:
        with open(tmp, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9, mtime=0) as f:
            f.write(txt.encode("utf-8"))
    else:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(txt)
    os.replace(tmp, caminho)
    return caminho


def ler_dados(dados: str, nome: str, padrao=None):
    """Arquivos dos bots existentes (data/<nome>.json ou .json.gz)."""
    from cobertura import execucao
    return execucao.ler(dados, nome, padrao)
