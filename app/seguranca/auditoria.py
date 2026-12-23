"""Trilha de auditoria: quem (nome da chave ou usuário), o quê (método + rota sem query), quando e de onde (IP pseudonimizado).
NUNCA grava valores de chaves, senhas, tokens, corpo da requisição nem IP puro."""
import hashlib
import hmac
import logging
import re
import secrets
from datetime import datetime, timezone
from fastapi import Request
from sqlalchemy.orm import Session
from . import config
from .ip import cliente_ip, ip_hash
from .modelos import Auditoria

log = logging.getLogger("turiz.seguranca")
_SEGREDO = re.compile(r"(?i)(api[_-]?key|token|senha|password|secret|authorization)=[^&\s]+")


def limpar(texto: str, n: int = 300) -> str:
    return _SEGREDO.sub(r"\1=***", str(texto))[:n]


def request_id(request: Request) -> str:
    rid = getattr(request.state, "request_id", None)
    if not rid:
        rid = secrets.token_hex(8)
        request.state.request_id = rid
    return rid


def _campos(a: Auditoria) -> bytes:
    q = a.quando if a.quando.tzinfo else a.quando.replace(tzinfo=timezone.utc)
    return "\x1f".join([q.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), a.ator, a.escopo, a.metodo, a.rota, a.resultado, a.ip_hash, a.request_id, a.detalhe]).encode()


def assinar(a: Auditoria) -> str:
    """HMAC (TURIZ_HMAC_KEY) dos campos da linha. Quem altera uma linha direto no banco sem a chave não consegue refazer a assinatura."""
    return hmac.new(config.segredo_hmac(), b"auditoria:" + _campos(a), hashlib.sha256).hexdigest()


def linha_integra(a: Auditoria) -> bool:
    return bool(a.assinatura) and hmac.compare_digest(a.assinatura, assinar(a))


def registrar(db: Session, request: Request | None, ator: str, escopo: str = "", resultado: str = "ok", detalhe: str = "", rota: str | None = None) -> None:
    """Escreve na trilha sem nunca derrubar a requisição por falha de auditoria."""
    try:
        a = Auditoria(quando=datetime.now(timezone.utc).replace(microsecond=0), ator=ator[:60], escopo=escopo[:30], metodo=(request.method if request else "")[:8],
                      rota=limpar(rota if rota is not None else (request.url.path if request else ""), 200),
                      resultado=resultado[:16], ip_hash=ip_hash(cliente_ip(request)) if request else "",
                      request_id=request_id(request) if request else "", detalhe=limpar(detalhe))
        a.assinatura = assinar(a)
        db.add(a)
        db.commit()
    except Exception as exc:                      # auditoria falhar não pode abrir brecha nem derrubar o serviço, mas fica no log
        db.rollback()
        log.error("falha ao gravar auditoria: %s", type(exc).__name__)
