"""Central de notificações: listar (paginação por cursor), contar não lidas, marcar lida(s), apagar, preferências e push.
O dono é SEMPRE o usuário da sessão: notificação de outra pessoa responde 404, como se não existisse (sem IDOR)."""
import os
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from ..conta import sessoes
from ..conta.sessoes import Autenticado
from ..db import get_db
from ..seguranca import limites
from ..seguranca.auditoria import registrar
from ..seguranca.entrada import IdPositivo
from . import push, servico
from .modelos import Notificacao

router = APIRouter(prefix="/notificacoes")


def _visiveis(uid: int):
    return select(Notificacao).where(Notificacao.usuario_id == uid, Notificacao.apagada_em.is_(None))


def _minha(db: Session, uid: int, nid: int) -> Notificacao:
    n = db.get(Notificacao, nid)
    if n is None or n.usuario_id != uid or n.apagada_em is not None:
        raise HTTPException(404, "Não encontrada")
    return n


@router.get("")
def listar(antes_de: int | None = Query(None, ge=1), limite: int = Query(20, ge=1, le=50), categoria: str | None = Query(None, max_length=16),
           nao_lidas: bool = False, a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    q = _visiveis(a.usuario.id)
    if categoria:
        if categoria not in servico.CATEGORIAS:
            raise HTTPException(422, "Categoria inválida")
        q = q.where(Notificacao.categoria == categoria)
    if nao_lidas:
        q = q.where(Notificacao.lida_em.is_(None))
    if antes_de:
        q = q.where(Notificacao.id < antes_de)
    itens = db.scalars(q.order_by(Notificacao.id.desc()).limit(limite + 1)).all()
    mais = len(itens) > limite
    itens = itens[:limite]
    return {"itens": [servico.para_dict(n) for n in itens], "proximo": itens[-1].id if mais and itens else None,
            "categorias": {k: v[0] for k, v in servico.CATEGORIAS.items() if k != "admin" or a.usuario.papel == "admin"}}


@router.get("/contagem")
def contagem(a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    n = db.scalar(select(func.count(Notificacao.id)).where(Notificacao.usuario_id == a.usuario.id, Notificacao.apagada_em.is_(None), Notificacao.lida_em.is_(None)))
    return {"nao_lidas": n}


@router.post("/{nid}/lida")
def marcar_lida(nid: IdPositivo, a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    n = _minha(db, a.usuario.id, nid)
    if n.lida_em is None:
        n.lida_em = servico.agora()
        db.commit()
    return {"ok": True}


class Lidas(BaseModel):
    categoria: str | None = Field(default=None, max_length=16)


@router.post("/lidas")
def marcar_todas(b: Lidas, a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    q = update(Notificacao).where(Notificacao.usuario_id == a.usuario.id, Notificacao.lida_em.is_(None), Notificacao.apagada_em.is_(None))
    if b.categoria:
        q = q.where(Notificacao.categoria == b.categoria)
    n = db.execute(q.values(lida_em=servico.agora())).rowcount
    db.commit()
    return {"ok": True, "marcadas": n}


@router.delete("/{nid}")
def apagar(nid: IdPositivo, a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    n = _minha(db, a.usuario.id, nid)
    n.apagada_em = servico.agora()
    if n.lida_em is None:
        n.lida_em = n.apagada_em
    db.commit()
    return {"ok": True}


@router.get("/preferencias")
def ver_preferencias(a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    cats = {k: {"rotulo": v[0], "critica": v[2]} for k, v in servico.CATEGORIAS.items() if k != "admin" or a.usuario.papel == "admin"}
    prefs = servico.preferencias(db, a.usuario.id)
    return {"categorias": cats, "preferencias": {k: prefs[k] for k in cats}, "push_disponivel": push.disponivel(),
            "email_disponivel": os.getenv("TURIZ_EMAIL_BACKEND", "desligado") != "desligado"}


class Preferencias(BaseModel):
    preferencias: dict[str, dict[str, bool]] = Field(default_factory=dict)


@router.put("/preferencias")
def mudar_preferencias(b: Preferencias, request: Request, a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    if len(b.preferencias) > 20:
        raise HTTPException(422, "Preferências demais")
    prefs = servico.salvar_preferencias(db, a.usuario.id, b.preferencias)
    registrar(db, request, ator=f"usuario:{a.usuario.id}", escopo="conta", detalhe="preferencias_notificacao", rota=request.url.path)
    return {"preferencias": prefs}


@router.get("/push/chave")
def chave_push():
    """Chave pública VAPID (não é segredo). Vazia = push não configurado neste servidor."""
    return {"disponivel": push.disponivel(), "chave": push.chave_publica() if push.disponivel() else ""}


class Inscricao(BaseModel):
    endpoint: str = Field(max_length=800)
    p256dh: str = Field(max_length=200, pattern=r"^[A-Za-z0-9_\-=]+$")
    auth: str = Field(max_length=60, pattern=r"^[A-Za-z0-9_\-=]+$")


@router.post("/push/inscricao", status_code=201)
def inscrever_push(b: Inscricao, request: Request, a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    if not push.disponivel():
        raise HTTPException(503, "Notificações no aparelho não estão disponíveis neste servidor")
    permitido, esp = limites.LOGIN_CONTA.verificar(f"push:{a.usuario.id}")
    if not permitido:
        raise HTTPException(429, "Muitas tentativas", headers={"Retry-After": str(esp)})
    if not push.endpoint_permitido(b.endpoint):
        raise HTTPException(422, "Endereço de push não permitido")
    push.inscrever(db, a.usuario.id, b.endpoint, b.p256dh, b.auth)
    registrar(db, request, ator=f"usuario:{a.usuario.id}", escopo="conta", detalhe="push_inscrito", rota=request.url.path)
    return {"ok": True}


class Cancelar(BaseModel):
    endpoint: str = Field(max_length=800)


@router.post("/push/cancelar")
def cancelar_push(b: Cancelar, a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    push.cancelar(db, a.usuario.id, b.endpoint)
    return {"ok": True}
