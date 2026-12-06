"""Criação de notificações com as regras de proteção num só lugar:

- destinatário validado (o usuário precisa existir);
- deduplicação: o mesmo fato (mesma `chave`) gera uma notificação só, mesmo que a pessoa apague a anterior;
- limite de frequência por pessoa e categoria (anti-spam), exceto segurança;
- preferências por categoria e canal; segurança é crítica e sempre chega no app e por e-mail;
- links só para rotas internas do app (nunca URL externa: evita phishing por notificação);
- nunca levanta exceção para quem chamou: notificar não pode derrubar login, troca de senha etc.
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..seguranca.modelos import Usuario
from .modelos import Notificacao, NotificacaoPreferencia

log = logging.getLogger("turiz.notificacoes")

# categoria -> (rótulo, padrão por canal, crítica)
CATEGORIAS: dict[str, tuple[str, dict, bool]] = {
    "seguranca": ("Segurança da conta", {"app": True, "email": True, "push": True}, True),
    "conta": ("Conta e privacidade", {"app": True, "email": False, "push": False}, False),
    "eventos": ("Eventos e festas", {"app": True, "email": False, "push": False}, False),
    "restaurantes": ("Restaurantes e bares", {"app": True, "email": False, "push": False}, False),
    "favoritos": ("Seus favoritos", {"app": True, "email": False, "push": False}, False),
    "xp": ("XP e experiências", {"app": True, "email": False, "push": False}, False),
    "empreendedor": ("Empreendedor", {"app": True, "email": False, "push": False}, False),
    "admin": ("Alertas de administração", {"app": True, "email": True, "push": False}, True),
}
CANAIS = ("app", "email", "push")
LIMITE_POR_HORA = 12                  # por pessoa e categoria (segurança e admin não têm teto: nunca se perde um alerta real)
_LINK = re.compile(r"^[a-z]{2,20}(:[A-Za-z0-9._\-]{1,60})?$")


def agora() -> datetime:
    return datetime.now(timezone.utc)


def preferencias(db: Session, usuario_id: int) -> dict:
    """Preferências efetivas (padrões + escolhas), com as categorias críticas travadas como ligadas no app e no e-mail."""
    salvo = db.get(NotificacaoPreferencia, usuario_id)
    escolhas = (salvo.prefs if salvo else {}) or {}
    efetivas = {}
    for cat, (_, padrao, critica) in CATEGORIAS.items():
        e = {c: bool((escolhas.get(cat) or {}).get(c, padrao[c])) for c in CANAIS}
        if critica:
            e["app"] = e["email"] = True
        efetivas[cat] = e
    return efetivas


def salvar_preferencias(db: Session, usuario_id: int, novas: dict) -> dict:
    limpo = {}
    for cat, canais in (novas or {}).items():
        if cat not in CATEGORIAS or not isinstance(canais, dict) or cat == "admin":
            continue
        limpo[cat] = {c: bool(v) for c, v in canais.items() if c in CANAIS}
    p = db.get(NotificacaoPreferencia, usuario_id)
    if p is None:
        p = NotificacaoPreferencia(usuario_id=usuario_id, prefs={})
        db.add(p)
    p.prefs = {**(p.prefs or {}), **limpo}
    db.commit()
    return preferencias(db, usuario_id)


def notificar(db: Session, usuario_id: int, categoria: str, titulo: str, corpo: str = "", chave: str = "", link: str = "",
              email_tipo: str = "", email_destino: str = "") -> Notificacao | None:
    """Cria (se for o caso) a notificação no app e dispara os canais externos permitidos. Devolve a notificação ou None."""
    try:
        if categoria not in CATEGORIAS:
            return None
        u = db.get(Usuario, usuario_id)
        if u is None:
            return None
        rotulo, _, critica = CATEGORIAS[categoria]
        if categoria == "admin" and u.papel != "admin":
            return None
        chave = (chave or f"{categoria}:{titulo}:{agora():%Y%m%d%H%M}")[:120]
        if db.scalar(select(Notificacao.id).where(Notificacao.usuario_id == usuario_id, Notificacao.chave == chave)) is not None:
            return None                                                         # mesmo fato: não repete
        if not critica:
            uma_hora = agora() - timedelta(hours=1)
            n_hora = db.scalar(select(func.count(Notificacao.id)).where(Notificacao.usuario_id == usuario_id, Notificacao.categoria == categoria,
                                                                       Notificacao.criado_em >= uma_hora))
            if n_hora >= LIMITE_POR_HORA:
                log.info("notificação contida pelo limite: categoria=%s", categoria)
                return None
        pref = preferencias(db, usuario_id)[categoria]
        n = None
        if pref["app"]:
            n = Notificacao(usuario_id=usuario_id, categoria=categoria, titulo=titulo[:120], corpo=corpo[:400],
                            link=link if _LINK.match(link or "") else "", critica=critica, chave=chave)
            db.add(n)
            try:
                db.commit()
            except IntegrityError:                                              # corrida: outro processo criou a mesma chave
                db.rollback()
                return None
        if pref["email"] and email_tipo:
            from ..conta import email as correio
            correio.enviar(email_tipo, email_destino or u.email_norm)
        if pref["push"] and n is not None:
            from . import push
            push.enviar_para_usuario(db, usuario_id, {"titulo": n.titulo, "corpo": n.corpo, "link": n.link, "id": n.id})
        return n
    except Exception as exc:                                                    # notificar nunca derruba a operação principal
        db.rollback()
        log.error("falha ao notificar: %s", type(exc).__name__)
        return None


def notificar_admins(db: Session, titulo: str, corpo: str, chave: str) -> int:
    """Alerta para TODOS os administradores (só app/e-mail; sem dados pessoais no texto)."""
    total = 0
    for (uid,) in db.execute(select(Usuario.id).where(Usuario.papel == "admin")):
        if notificar(db, uid, "admin", titulo, corpo, chave=chave, link="security", email_tipo="alerta_admin"):
            total += 1
    return total


def para_dict(n: Notificacao) -> dict:
    def utc(d):
        return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)
    return {"id": n.id, "categoria": n.categoria, "titulo": n.titulo, "corpo": n.corpo, "link": n.link, "critica": n.critica,
            "criado_em": utc(n.criado_em), "lida": n.lida_em is not None}

