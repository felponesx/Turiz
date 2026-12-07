"""Logs estruturados (JSON por linha) sem segredos nem dados pessoais. Cada linha: quando, nível, módulo, evento, dados.
A redação reaproveita bots.status.redigir (chaves de API, tokens, e-mails, CPF/CNPJ)."""
import json
import os
from collections import deque
from datetime import datetime, timezone

from bots.status import redigir

MAX_LINHAS = 600
_buffer: deque = deque(maxlen=MAX_LINHAS)
NIVEIS = ("debug", "info", "aviso", "erro")


def registrar(modulo: str, evento: str, nivel: str = "info", **dados):
    if nivel not in NIVEIS:
        nivel = "info"
    limpos = {k: (redigir(v) if isinstance(v, str) else v) for k, v in dados.items() if k not in ("token", "chave", "senha", "api_key")}
    linha = {"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "nivel": nivel, "modulo": modulo, "evento": redigir(evento), **limpos}
    _buffer.append(linha)
    if nivel in ("aviso", "erro"):
        print(f"[{nivel}] {modulo}: {linha['evento']}")
    return linha


def linhas() -> list[dict]:
    return list(_buffer)


def limpar():
    _buffer.clear()


def gravar(dados: str):
    """Acrescenta as linhas desta execução ao arquivo (mantém as últimas MAX_LINHAS)."""
    from . import arquivos
    caminho = os.path.join(arquivos.pasta(dados), "log.jsonl")
    antigas = []
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as f:
            antigas = [x for x in f.read().splitlines() if x.strip()]
    novas = [json.dumps(x, ensure_ascii=False, default=str) for x in _buffer]
    todas = (antigas + novas)[-MAX_LINHAS:]
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        f.write("\n".join(todas) + ("\n" if todas else ""))
    os.replace(caminho + ".tmp", caminho)
