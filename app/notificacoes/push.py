"""Web Push (opcional). Só funciona se as DUAS coisas existirem: a biblioteca `pywebpush` instalada (requirements-push.txt) e as chaves VAPID
nas variáveis TURIZ_VAPID_PUBLICA / TURIZ_VAPID_PRIVADA / TURIZ_VAPID_CONTATO. Sem isso, o app não oferece push e nada é enviado.

Proteções: endereço e chaves da inscrição cifrados no banco (Fernet); só o hash do endereço fica em claro; o endereço precisa ser HTTPS de um
serviço de push conhecido (evita SSRF: o servidor nunca faz POST para um endereço arbitrário escolhido pelo cliente); inscrições que
o serviço declara inválidas (404/410) são apagadas; o conteúdo enviado é curto e sem dados pessoais além do título da notificação."""
import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from urllib.parse import urlparse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from ..conta import cripto
from .modelos import PushInscricao

log = logging.getLogger("turiz.push")
MAX_POR_USUARIO = 5
# serviços de push dos navegadores (Chrome/Edge/Opera: FCM; Firefox: Mozilla; Safari: Apple; Edge legado: WNS)
HOSTS_PUSH = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com", "notify.windows.com")


def chave_publica() -> str:
    return os.getenv("TURIZ_VAPID_PUBLICA", "").strip()


def disponivel() -> bool:
    if not (chave_publica() and os.getenv("TURIZ_VAPID_PRIVADA") and os.getenv("TURIZ_VAPID_CONTATO")):
        return False
    try:
        import pywebpush  # noqa: F401
        return True
    except ImportError:
        return False


def endpoint_permitido(endpoint: str) -> bool:
    try:
        u = urlparse(endpoint)
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return u.scheme == "https" and not u.username and not u.password and u.port in (None, 443) and \
        any(host == h or host.endswith("." + h) for h in HOSTS_PUSH) and len(endpoint) <= 800


def hash_endpoint(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode()).hexdigest()


def inscrever(db: Session, usuario_id: int, endpoint: str, p256dh: str, auth: str) -> PushInscricao:
    h = hash_endpoint(endpoint)
    db.execute(delete(PushInscricao).where(PushInscricao.endpoint_hash == h))          # o mesmo aparelho troca de conta: vale a última
    atuais = db.scalars(select(PushInscricao).where(PushInscricao.usuario_id == usuario_id).order_by(PushInscricao.criado_em)).all()
    for velha in atuais[: max(0, len(atuais) - MAX_POR_USUARIO + 1)]:
        db.delete(velha)
    p = PushInscricao(usuario_id=usuario_id, endpoint_hash=h, dados_cifrados=cripto.cifrar(json.dumps({"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}})))
    db.add(p)
    db.commit()
    return p


def cancelar(db: Session, usuario_id: int, endpoint: str) -> None:
    db.execute(delete(PushInscricao).where(PushInscricao.usuario_id == usuario_id, PushInscricao.endpoint_hash == hash_endpoint(endpoint)))
    db.commit()


def _enviar_um(info: dict, carga: dict) -> int:
    """Devolve o status HTTP do serviço de push (0 = erro de rede)."""
    from pywebpush import WebPushException, webpush
    try:
        r = webpush(info, json.dumps(carga, ensure_ascii=False), vapid_private_key=os.environ["TURIZ_VAPID_PRIVADA"],
                    vapid_claims={"sub": "mailto:" + os.environ["TURIZ_VAPID_CONTATO"]}, ttl=3600, timeout=10)
        return getattr(r, "status_code", 201)
    except WebPushException as exc:
        return getattr(exc.response, "status_code", 0) if exc.response is not None else 0
    except Exception as exc:
        log.error("push falhou: %s", type(exc).__name__)
        return 0


def enviar_para_usuario(db: Session, usuario_id: int, carga: dict, enviar=None) -> int:
    """Envia para os aparelhos inscritos. `enviar` permite trocar o transporte nos testes. Devolve quantos aceitaram."""
    if enviar is None:
        if not disponivel():
            return 0
        enviar = _enviar_um
    ok = 0
    carga = {k: (str(v)[:200] if isinstance(v, str) else v) for k, v in carga.items()}
    for p in db.scalars(select(PushInscricao).where(PushInscricao.usuario_id == usuario_id)).all():
        dados = cripto.decifrar(p.dados_cifrados)
        if not dados:
            db.delete(p)
            continue
        info = json.loads(dados)
        if not endpoint_permitido(info.get("endpoint", "")):
            db.delete(p)
            continue
        status = enviar(info, carga)
        if status in (404, 410):                                                       # inscrição morta: apaga
            db.delete(p)
        elif 200 <= status < 300:
            p.ultimo_envio_em, p.falhas = datetime.now(timezone.utc), 0
            ok += 1
        else:
            p.falhas += 1
            if p.falhas >= 10:
                db.delete(p)
    db.commit()
    return ok
