"""Privacidade: registro do consentimento de cookies/armazenamento e canal de solicitações do titular (LGPD art. 18).

Consentimento: aceito SEM login (o banner aparece antes de qualquer conta). Guardamos só a prova da escolha — identificador aleatório do aparelho,
versão da política, categorias e data — sem IP nem navegador. Logado, a escolha também fica ligada à conta (aparece na exportação).
Solicitações: a pessoa abre pedidos que o app não resolve sozinho (correção que não está na tela, oposição, informação sobre compartilhamento…);
a equipe responde pela chave de API com escopo `moderacao`; prazo de 15 dias (LGPD art. 19, II)."""
import re
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..conta import sessoes
from ..conta.sessoes import Autenticado, agora, utc
from ..db import get_db
from ..notificacoes.servico import notificar
from ..seguranca import limites
from ..seguranca.auditoria import registrar
from ..seguranca.chaves import exigir_escopo
from ..seguranca.entrada import IdPositivo, texto_limpo
from ..seguranca.ip import cliente_ip
from ..seguranca.modelos import Sessao
from .modelos import Consentimento, SolicitacaoTitular

router = APIRouter(prefix="/privacidade")
VERSAO_POLITICA = "2026-12-06"                      # muda quando a Política de Cookies/Privacidade muda de forma relevante (o app pede de novo)
_REGISTRO = re.compile(r"^[A-Za-z0-9_-]{16,32}$")
TIPOS = {"acesso": "Confirmação e acesso aos dados", "correcao": "Correção de dados", "anonimizacao": "Anonimização, bloqueio ou eliminação de dados desnecessários",
         "portabilidade": "Portabilidade", "compartilhamento": "Informação sobre compartilhamento", "oposicao": "Oposição a um tratamento",
         "revisao": "Revisão de decisão automatizada", "outro": "Outro assunto de privacidade"}
PRAZO = timedelta(days=15)


def _usuario_opcional(request: Request, db: Session) -> int | None:
    """Consentimento não exige login; se houver sessão válida, liga a escolha à conta (sem exigir CSRF: a escolha não altera nada sensível)."""
    tok, _ = sessoes._token_da_requisicao(request)
    if not tok:
        return None
    s = db.scalar(select(Sessao).where(Sessao.token_hash == sessoes.hash_token(tok)))
    if s is None or s.revogada_em is not None or utc(s.expira_em) < agora():
        return None
    return s.usuario_id


class Escolha(BaseModel):
    registro: str = Field(max_length=32)
    versao: str = Field(max_length=16)
    preferencias: bool = False
    analise: bool = False
    marketing: bool = False
    origem: str = Field(default="banner", pattern="^(banner|preferencias|configuracoes|revogacao)$")


@router.get("/versao")
def versao():
    return {"versao": VERSAO_POLITICA}


@router.post("/consentimento", status_code=201)
def registrar_consentimento(b: Escolha, request: Request, db: Session = Depends(get_db)):
    permitido, esp = limites.ESCRITA.verificar("consent:" + cliente_ip(request))
    if not permitido:
        raise HTTPException(429, "Muitas tentativas", headers={"Retry-After": str(esp)})
    if not _REGISTRO.match(b.registro):
        raise HTTPException(422, "Registro inválido")
    if b.versao != VERSAO_POLITICA:
        raise HTTPException(409, "A política mudou; recarregue o app")
    uid = _usuario_opcional(request, db)
    if db.scalar(select(func.count(Consentimento.id)).where(Consentimento.registro == b.registro)) >= 50:
        raise HTTPException(429, "Muitas alterações neste aparelho")
    c = Consentimento(registro=b.registro, usuario_id=uid, versao=b.versao, preferencias=b.preferencias, analise=b.analise, marketing=False, origem=b.origem)
    db.add(c)                                                   # marketing é sempre falso: o TURIZ não usa marketing nem publicidade
    db.commit()
    return {"ok": True, "versao": VERSAO_POLITICA, "marketing": False}


@router.get("/consentimentos")
def meus_consentimentos(a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    linhas = db.scalars(select(Consentimento).where(Consentimento.usuario_id == a.usuario.id).order_by(Consentimento.id.desc()).limit(50)).all()
    return [{"quando": utc(c.criado_em), "versao": c.versao, "preferencias": c.preferencias, "analise": c.analise, "marketing": c.marketing, "origem": c.origem} for c in linhas]


class Pedido(BaseModel):
    tipo: str = Field(max_length=20)
    mensagem: str = Field(default="", max_length=1000)


def _pedido_dict(s: SolicitacaoTitular) -> dict:
    return {"id": s.id, "tipo": s.tipo, "rotulo": TIPOS.get(s.tipo, s.tipo), "mensagem": s.mensagem, "status": s.status, "resposta": s.resposta,
            "criado_em": utc(s.criado_em), "prazo_em": utc(s.prazo_em)}


@router.get("/solicitacoes")
def minhas_solicitacoes(a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    return {"tipos": TIPOS, "itens": [_pedido_dict(s) for s in db.scalars(select(SolicitacaoTitular).where(SolicitacaoTitular.usuario_id == a.usuario.id)
                                                                            .order_by(SolicitacaoTitular.id.desc()).limit(50))]}


@router.post("/solicitacoes", status_code=201)
def abrir_solicitacao(b: Pedido, request: Request, a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    if b.tipo not in TIPOS:
        raise HTTPException(422, "Tipo inválido")
    permitido, esp = limites.RECUPERACAO.verificar(f"lgpd:{a.usuario.id}")
    if not permitido:
        raise HTTPException(429, "Muitos pedidos. Tente de novo mais tarde.", headers={"Retry-After": str(esp)})
    abertas = db.scalar(select(func.count(SolicitacaoTitular.id)).where(SolicitacaoTitular.usuario_id == a.usuario.id, SolicitacaoTitular.status.in_(("aberta", "em_andamento"))))
    if abertas >= 5:
        raise HTTPException(409, "Você já tem 5 pedidos em aberto. Aguarde a resposta.")
    s = SolicitacaoTitular(usuario_id=a.usuario.id, tipo=b.tipo, mensagem=texto_limpo(b.mensagem, 1000), prazo_em=agora() + PRAZO)
    db.add(s)
    db.commit()
    registrar(db, request, ator=f"usuario:{a.usuario.id}", escopo="conta", detalhe=f"lgpd_pedido {b.tipo}", rota=request.url.path)
    notificar(db, a.usuario.id, "conta", "Recebemos seu pedido de privacidade", f"{TIPOS[b.tipo]}. Respondemos em até 15 dias.", chave=f"lgpd:{s.id}:aberta", link="privacy")
    return _pedido_dict(s)


# ----------------------------------------------------------------------------- equipe (chave com escopo moderacao)
@router.get("/admin/solicitacoes", dependencies=[Depends(exigir_escopo("moderacao"))])
def fila(status: str = Query("aberta", pattern="^(aberta|em_andamento|concluida|recusada)$"), db: Session = Depends(get_db)):
    """Sem e-mail nem nome: a equipe vê o número da conta e o pedido; dados pessoais só pela exportação, quando necessário."""
    return [{**_pedido_dict(s), "usuario_id": s.usuario_id} for s in db.scalars(select(SolicitacaoTitular).where(SolicitacaoTitular.status == status).order_by(SolicitacaoTitular.prazo_em).limit(200))]


class Resposta(BaseModel):
    status: str = Field(pattern="^(em_andamento|concluida|recusada)$")
    resposta: str = Field(default="", max_length=1000)


@router.patch("/admin/solicitacoes/{sid}")
def responder(sid: IdPositivo, b: Resposta, request: Request, chave=Depends(exigir_escopo("moderacao")), db: Session = Depends(get_db)):
    s = db.get(SolicitacaoTitular, sid)
    if s is None:
        raise HTTPException(404, "Não encontrada")
    if b.status == "recusada" and len(b.resposta.strip()) < 10:
        raise HTTPException(422, "Explique o motivo da recusa")
    s.status, s.resposta = b.status, texto_limpo(b.resposta, 1000)
    db.commit()
    registrar(db, request, ator=chave.nome, escopo="moderacao", detalhe=f"lgpd_resposta {sid} {b.status}", rota=request.url.path)
    notificar(db, s.usuario_id, "conta", "Seu pedido de privacidade foi atualizado", {"em_andamento": "Estamos cuidando do seu pedido.",
              "concluida": "Seu pedido foi concluído.", "recusada": "Seu pedido não pôde ser atendido. Veja o motivo."}[b.status],
              chave=f"lgpd:{s.id}:{b.status}", link="privacy")
    return _pedido_dict(s)
