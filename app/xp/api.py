"""XP por experiência com nota fiscal.

O aparelho lê o QR Code e envia SÓ o texto lido. Aqui: extraímos e conferimos a chave (dígito verificador), transformamos em HMACs
(a chave e o CNPJ do emitente nunca são gravados nem registrados em log), recusamos a MESMA nota para qualquer conta, avaliamos sinais
de fraude (sem banir ninguém sozinho) e o XP fica PENDENTE até a validação: a consulta à base oficial da SEFAZ ainda não está integrada,
então uma pessoa da equipe confirma (chave de API com escopo `moderacao`). Nenhuma imagem da nota sai do aparelho."""
import hmac
import re
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..conta import sessoes
from ..conta.sessoes import Autenticado, agora, utc
from ..db import get_db
from ..empreendedor.modelos import Empresa
from ..notificacoes.servico import notificar
from ..seguranca import fraude, limites, notas
from ..seguranca.auditoria import registrar
from ..seguranca.chaves import exigir_escopo
from ..seguranca.entrada import IdPositivo, texto_limpo
from ..seguranca.ip import cliente_ip, ip_hash
from .modelos import ExperienciaXP

router = APIRouter(prefix="/xp")
PONTOS_BASE, PONTOS_LUGAR_NOVO = 100, 80
_LUGAR = re.compile(r"^[A-Za-z0-9._:\-]{1,60}$")
JANELA_FRAUDE = timedelta(days=30)


def _dict(e: ExperienciaXP) -> dict:
    return {"id": e.id, "lugar": e.lugar_ref, "status": e.status, "pontos": e.pontos, "criado_em": utc(e.criado_em), "decidido_em": utc(e.decidido_em),
            "uf": e.uf}


class Nota(BaseModel):
    texto_qr: str = Field(max_length=1000)
    lugar: str = Field(max_length=60)


def _emitente_confere(db: Session, lugar: str, hash_nota_emitente: str) -> bool | None:
    """True/False só quando o lugar tem um restaurante VERIFICADO com CNPJ; None quando não há com o que comparar."""
    m = re.fullmatch(r"api-(\d{1,9})", lugar)
    if not m:
        return None
    esperado = db.scalar(select(Empresa.cnpj_emitente_hash).where(Empresa.lugar_id == int(m[1]), Empresa.status_verificacao == "verificada"))
    return None if not esperado else hmac.compare_digest(esperado, hash_nota_emitente)


@router.post("/notas", status_code=201)
def registrar_nota(b: Nota, request: Request, a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    uid = a.usuario.id
    permitido, esp = limites.XP.verificar(f"xp:{uid}")
    if not permitido:
        raise HTTPException(429, "Muitas notas em pouco tempo. Tente de novo mais tarde.", headers={"Retry-After": str(esp)})
    if not _LUGAR.match(b.lugar):
        raise HTTPException(422, "Lugar inválido")
    v = notas.validar(b.texto_qr)
    if v is None:
        registrar(db, request, ator=f"usuario:{uid}", escopo="xp", resultado="falha", detalhe="nota_invalida", rota=request.url.path)
        raise HTTPException(422, "Não encontramos uma chave de nota fiscal válida neste QR Code")
    if db.scalar(select(ExperienciaXP.id).where(ExperienciaXP.hash_nota == v.hash_nota)) is not None:
        registrar(db, request, ator=f"usuario:{uid}", escopo="xp", resultado="falha", detalhe="nota_duplicada", rota=request.url.path)
        raise HTTPException(409, "Esta nota fiscal já foi usada. Cada nota vale uma única vez.")
    desde = agora() - JANELA_FRAUDE
    iph = ip_hash(cliente_ip(request))
    hist = [fraude.Experiencia(e.usuario_id, utc(e.criado_em), e.lugar_ref) for e in
            db.scalars(select(ExperienciaXP).where(ExperienciaXP.usuario_id == uid, ExperienciaXP.criado_em >= desde))]
    outras = db.scalar(select(func.count(func.distinct(ExperienciaXP.usuario_id))).where(ExperienciaXP.ip_hash == iph, ExperienciaXP.usuario_id != uid,
                                                                                       ExperienciaXP.criado_em >= desde)) if iph else 0
    parecer = fraude.avaliar(fraude.Experiencia(uid, agora(), b.lugar), hist, outras_contas_no_dispositivo=outras or 0,
                             idade_conta=agora() - utc(a.usuario.criado_em))
    motivos = list(parecer.motivos)
    aamm = agora().strftime("%y%m")
    if v.ano_mes > aamm:
        motivos.append("data de emissão no futuro")
    elif (int(aamm[:2]) * 12 + int(aamm[2:])) - (int(v.ano_mes[:2]) * 12 + int(v.ano_mes[2:])) > 3:
        motivos.append("nota emitida há mais de 3 meses")
    confere = _emitente_confere(db, b.lugar, v.hash_emitente)
    if confere is False:
        motivos.append("o CNPJ da nota não é o do estabelecimento")
    lugar_novo = db.scalar(select(ExperienciaXP.id).where(ExperienciaXP.usuario_id == uid, ExperienciaXP.lugar_ref == b.lugar)) is None
    pontos = PONTOS_BASE + (PONTOS_LUGAR_NOVO if lugar_novo else 0)
    status = "revisao" if parecer.acao in (fraude.REVISAR, fraude.RETER_XP) or motivos != list(parecer.motivos) else "pendente"
    e = ExperienciaXP(usuario_id=uid, hash_nota=v.hash_nota, hash_emitente=v.hash_emitente, uf=v.uf, ano_mes=v.ano_mes, lugar_ref=b.lugar, ip_hash=iph,
                      status=status, pontos=pontos, motivos=motivos[:10])
    db.add(e)
    try:
        db.commit()
    except IntegrityError:                                          # duas requisições simultâneas com a mesma nota
        db.rollback()
        raise HTTPException(409, "Esta nota fiscal já foi usada. Cada nota vale uma única vez.")
    registrar(db, request, ator=f"usuario:{uid}", escopo="xp", resultado="alerta" if status == "revisao" else "ok", detalhe=f"nota_registrada {status}", rota=request.url.path)
    notificar(db, uid, "xp", "Experiência recebida", f"{pontos} XP ficam pendentes até a validação da nota.", chave=f"xp:{e.id}:recebida", link="history")
    aviso = {True: " A nota é do CNPJ deste estabelecimento.", False: " O CNPJ da nota não é o deste estabelecimento; a equipe vai conferir."}
    return {**_dict(e), "cnpj_confere": confere, "mensagem": "Nota recebida. O XP fica pendente até a validação." + aviso.get(confere, "")}


@router.get("")
def meu_xp(limite: int = Query(30, ge=1, le=100), a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    uid = a.usuario.id
    soma = lambda *st: db.scalar(select(func.coalesce(func.sum(ExperienciaXP.pontos), 0)).where(ExperienciaXP.usuario_id == uid, ExperienciaXP.status.in_(st)))
    itens = db.scalars(select(ExperienciaXP).where(ExperienciaXP.usuario_id == uid).order_by(ExperienciaXP.id.desc()).limit(limite)).all()
    return {"xp": soma("aceita"), "pendente": soma("pendente", "revisao"), "itens": [_dict(e) for e in itens]}


# ----------------------------------------------------------------------------- equipe (moderação)
@router.get("/admin/fila", dependencies=[Depends(exigir_escopo("moderacao"))])
def fila(status: str = Query("revisao", pattern="^(pendente|revisao)$"), db: Session = Depends(get_db)):
    """Sem e-mail, sem chave da nota: só o necessário para decidir."""
    return [{**_dict(e), "usuario_id": e.usuario_id, "motivos": e.motivos} for e in
            db.scalars(select(ExperienciaXP).where(ExperienciaXP.status == status).order_by(ExperienciaXP.id).limit(200))]


class Decisao(BaseModel):
    status: str = Field(pattern="^(aceita|recusada)$")
    motivo: str = Field(default="", max_length=300)


@router.post("/admin/{eid}/decisao")
def decidir(eid: IdPositivo, b: Decisao, request: Request, chave=Depends(exigir_escopo("moderacao")), db: Session = Depends(get_db)):
    e = db.get(ExperienciaXP, eid)
    if e is None:
        raise HTTPException(404, "Não encontrada")
    if e.status in ("aceita", "recusada"):
        raise HTTPException(409, "Esta experiência já foi decidida")
    e.status, e.decidido_em, e.decidido_por = b.status, agora(), chave.nome[:60]
    if b.motivo:
        e.motivos = [*(e.motivos or []), "decisão: " + texto_limpo(b.motivo, 300)][:12]
    db.commit()
    registrar(db, request, ator=chave.nome, escopo="moderacao", detalhe=f"xp_decisao {eid} {b.status}", rota=request.url.path)
    if b.status == "aceita":
        notificar(db, e.usuario_id, "xp", "Experiência validada", f"+{e.pontos} XP na sua conta.", chave=f"xp:{e.id}:aceita", link="history")
    else:
        notificar(db, e.usuario_id, "xp", "Experiência não validada", "Não conseguimos confirmar esta nota. O XP não foi creditado.", chave=f"xp:{e.id}:recusada", link="history")
    return _dict(e)
