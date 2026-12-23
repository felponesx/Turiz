"""O que o app do consumidor lê e faz: perfil público da empresa (só aprovada, não pausada, só mídia aprovada), feed de publicações e resgate de cupom."""
import secrets
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..conta.sessoes import Autenticado, sessao_atual
from ..db import get_db
from ..seguranca import limites
from ..seguranca.entrada import IdPositivo
from .api_analitico import registrar_evento_servidor
from .api_catalogo import ALFABETO
from .api_empresa import _limite
from .modelos import CupomResgate, Empresa, EmpresaCategoriaItem, EmpresaCupom, EmpresaItem, EmpresaMembro, EmpresaPublicacao, agora
from .permissoes import pessoa_hash
from .servicos import BR, cupom_dict, cupom_estado, empresa_publica, item_dict, iso, materializar_programadas, notificar, perfil_publico, publicacao_dict, utc

router = APIRouter(prefix="/empreendedor")
CACHE = {"Cache-Control": "public, max-age=60"}
DIAS = ("seg", "ter", "qua", "qui", "sex", "sab", "dom")


def disponivel_agora(i: EmpresaItem) -> bool:
    """O item está marcado como disponível E dentro do horário/dia de disponibilidade informado (se houver)."""
    if not i.disponivel:
        return False
    h = i.horario_disponibilidade or {}
    n = datetime.now(BR)
    if h.get("dias") and DIAS[n.weekday()] not in h["dias"]:
        return False
    if h.get("de") and h.get("ate"):
        hm = n.strftime("%H:%M")
        de, ate = h["de"], h["ate"]
        return (de <= hm <= ate) if de <= ate else (hm >= de or hm <= ate)          # faixa que atravessa a meia-noite
    return True


def pacote_publico(db: Session, e: Empresa) -> dict:
    materializar_programadas(db, e.id)
    cats = db.scalars(select(EmpresaCategoriaItem).where(EmpresaCategoriaItem.empresa_id == e.id).order_by(EmpresaCategoriaItem.ordem, EmpresaCategoriaItem.id)).all()
    itens = db.scalars(select(EmpresaItem).where(EmpresaItem.empresa_id == e.id, EmpresaItem.status == "publicado", EmpresaItem.excluido_em.is_(None))
                       .order_by(EmpresaItem.destaque.desc(), EmpresaItem.id)).all()
    pubs = db.scalars(select(EmpresaPublicacao).where(EmpresaPublicacao.empresa_id == e.id, EmpresaPublicacao.status == "publicada", EmpresaPublicacao.excluido_em.is_(None))
                      .order_by(EmpresaPublicacao.publicada_em.desc()).limit(20)).all()
    cupons = [c for c in db.scalars(select(EmpresaCupom).where(EmpresaCupom.empresa_id == e.id, EmpresaCupom.status == "ativo", EmpresaCupom.excluido_em.is_(None))) if cupom_estado(db, c) == "ativo"]
    return {"empresa": perfil_publico(db, e), "categorias": [{"id": c.id, "nome": c.nome} for c in cats],
            "itens": [{**item_dict(db, i, publico=True), "disponivel_agora": disponivel_agora(i)} for i in itens],
            "publicacoes": [publicacao_dict(db, p, publico=True) for p in pubs], "cupons": [cupom_dict(db, c, publico=True) for c in cupons]}


@router.get("/publico/lugar/{lugar_ref}")
def perfil_por_lugar(lugar_ref: str, response: Response, db: Session = Depends(get_db)):
    """Perfil mantido pela própria empresa para um lugar que já existe no Turiz. Sem empresa aprovada, devolve {"empresa": null} (o app segue com os dados abertos)."""
    ref = lugar_ref[4:] if lugar_ref.startswith("api-") else lugar_ref
    e = db.scalar(select(Empresa).where(Empresa.lugar_id == int(ref))) if ref.isdigit() and len(ref) <= 9 else None
    response.headers.update(CACHE)
    if e is None or not empresa_publica(e):
        return {"empresa": None}
    return pacote_publico(db, e)


@router.get("/publico/empresas/{empresa_id}")
def perfil_publico_empresa(empresa_id: IdPositivo, response: Response, db: Session = Depends(get_db)):
    e = db.get(Empresa, empresa_id)
    if e is None or not empresa_publica(e):
        raise HTTPException(404, "Empresa não encontrada")
    response.headers.update(CACHE)
    return pacote_publico(db, e)


@router.get("/publico/publicacoes")
def feed(response: Response, db: Session = Depends(get_db)):
    """Últimas publicações de empresas aprovadas (para o feed do app)."""
    linhas = db.execute(select(EmpresaPublicacao, Empresa).join(Empresa, Empresa.id == EmpresaPublicacao.empresa_id)
                        .where(EmpresaPublicacao.status == "publicada", EmpresaPublicacao.excluido_em.is_(None), Empresa.status_cadastro == "aprovado", Empresa.pausada.is_(False),
                               Empresa.exclusao_solicitada_em.is_(None)).order_by(EmpresaPublicacao.publicada_em.desc()).limit(30)).all()
    response.headers.update(CACHE)
    return [{**publicacao_dict(db, p, publico=True), "empresa": {"id": e.id, "nome_comercial": e.nome_comercial, "lugar_ref": str(e.lugar_id) if e.lugar_id else None}} for p, e in linhas]


# ============================================================ cupons: o consumidor resgata
@router.post("/cupons/{cupom_id}/resgatar", status_code=201)
def resgatar(cupom_id: IdPositivo, request: Request, a: Autenticado = Depends(sessao_atual), db: Session = Depends(get_db)):
    """Resgatar = pegar o cupom (gera um código). Só vira 'utilizado' quando o estabelecimento confirma no balcão."""
    _limite(limites.RESGATE, f"u{a.usuario.id}")
    c = db.scalar(select(EmpresaCupom).where(EmpresaCupom.id == cupom_id, EmpresaCupom.excluido_em.is_(None)).with_for_update())
    e = db.get(Empresa, c.empresa_id) if c else None
    if c is None or e is None or not empresa_publica(e) or c.status == "rascunho":
        raise HTTPException(404, "Cupom não encontrado")                      # rascunho não existe para o público
    estado = cupom_estado(db, c)
    if estado != "ativo":
        raise HTTPException(409, {"agendado": "Este cupom ainda não começou", "expirado": "Este cupom expirou", "esgotado": "Este cupom esgotou"}.get(estado, "Este cupom não está disponível"))
    if db.scalar(select(EmpresaMembro.id).where(EmpresaMembro.empresa_id == e.id, EmpresaMembro.usuario_id == a.usuario.id)):
        raise HTTPException(403, "A equipe da empresa não pode resgatar os cupons da própria empresa")
    ph = pessoa_hash(a.usuario.id)
    ja = db.scalar(select(func.count(CupomResgate.id)).where(CupomResgate.cupom_id == c.id, CupomResgate.pessoa_hash == ph, CupomResgate.estado != "cancelado")) or 0
    if ja >= (c.limite_por_pessoa or 1):
        raise HTTPException(409, "Você já resgatou este cupom")
    for _ in range(5):
        r = CupomResgate(cupom_id=c.id, empresa_id=e.id, pessoa_hash=ph, codigo="".join(secrets.choice(ALFABETO) for _ in range(8)))
        db.add(r)
        try:
            db.commit()
            break
        except IntegrityError:                          # código repetido (raríssimo): sorteia outro
            db.rollback()
    else:
        raise HTTPException(503, "Não foi possível gerar o código agora. Tente novamente.")
    registrar_evento_servidor(db, "cupom_resgate", e, ref_id=c.id, visitante=f"pessoa:{ph}")
    db.commit()
    notificar(db, e.id, "cupons", "cupom_resgatado", "Cupom resgatado", f"“{c.nome}” foi resgatado por alguém.", f"resg:{r.id}")
    return {"id": r.id, "codigo": r.codigo, "estado": r.estado, "cupom": cupom_dict(db, c, publico=True), "empresa": {"id": e.id, "nome_comercial": e.nome_comercial}}


@router.get("/meus-resgates")
def meus_resgates(a: Autenticado = Depends(sessao_atual), db: Session = Depends(get_db)):
    linhas = db.execute(select(CupomResgate, EmpresaCupom, Empresa).join(EmpresaCupom, EmpresaCupom.id == CupomResgate.cupom_id).join(Empresa, Empresa.id == CupomResgate.empresa_id)
                        .where(CupomResgate.pessoa_hash == pessoa_hash(a.usuario.id)).order_by(CupomResgate.id.desc()).limit(50)).all()
    return [{"id": r.id, "codigo": r.codigo, "estado": r.estado, "resgatado_em": iso(r.criado_em), "utilizado_em": iso(r.utilizado_em),
             "cupom": {"nome": c.nome, "descricao": c.descricao, "tipo_desconto": c.tipo_desconto, "valor_percentual": c.valor_percentual, "valor_fixo_centavos": c.valor_fixo_centavos,
                       "condicoes": c.condicoes, "fim": iso(c.fim)}, "empresa": {"id": e.id, "nome_comercial": e.nome_comercial}} for r, c, e in linhas]


@router.post("/meus-resgates/{resgate_id}/cancelar")
def cancelar_resgate(resgate_id: IdPositivo, a: Autenticado = Depends(sessao_atual), db: Session = Depends(get_db)):
    r = db.scalar(select(CupomResgate).where(CupomResgate.id == resgate_id, CupomResgate.pessoa_hash == pessoa_hash(a.usuario.id)))
    if r is None:
        raise HTTPException(404, "Resgate não encontrado")
    if r.estado == "utilizado":
        raise HTTPException(409, "Este cupom já foi utilizado")
    r.estado = "cancelado"
    db.commit()
    return {"ok": True}
