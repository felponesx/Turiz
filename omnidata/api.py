"""API do OMNIDATA.

Pública (sem chave): POST /sugestoes — indicação de restaurante, bar ou evento. Antispam: campo-isca (honeypot), limite por IP
pseudonimizado, repetição idêntica é idempotente, texto com dado pessoal (e-mail, telefone, CPF) é recusado (LGPD).
NADA é publicado automaticamente: toda indicação entra "pendente" e só um revisor muda o status.
Revisão (escopo 'moderacao'): GET /admin/sugestoes, POST /admin/sugestoes/{id}/decisao, e leitura dos painéis do OMNIDATA."""
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Lugar
from app.seguranca import limites
from app.seguranca.chaves import exigir_escopo
from app.seguranca.entrada import IdPositivo, texto_limpo
from app.seguranca.ip import cliente_ip, ip_hash
from revisao.texto import nome_chave

from . import arquivos
from .modelos import SugestaoUsuario

router = APIRouter(tags=["omnidata"])
SUGESTOES_IP = limites.Limitador(int(os.getenv("TURIZ_LIM_SUGESTOES", "5")), 3600, 300, 7200)
SUGESTOES_GLOBAL = limites.Limitador(int(os.getenv("TURIZ_LIM_SUGESTOES_GLOBAL", "300")), 3600, 60, 600)
DADO_PESSOAL = [re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)"),
                re.compile(r"(?<!\d)(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}[-\s]?\d{4}(?!\d)")]
URL = re.compile(r"^https://[A-Za-z0-9.-]{3,253}(?::443)?(?:/[^\s<>\"']*)?$")


class NovaSugestao(BaseModel):
    tipo: Literal["restaurante", "bar", "evento", "correcao", "remocao_imagem"]
    nome: str = Field(min_length=2, max_length=160)
    endereco: str = Field(default="", max_length=300)
    bairro: str = Field(default="", max_length=120)
    link: str = Field(default="", max_length=400, description="site oficial ou página do evento (https)")
    comentario: str = Field(default="", max_length=500)
    website: str = Field(default="", max_length=200, description="não preencher (campo-isca contra robôs)")
    lugar_ref: str = Field(default="", max_length=60, pattern=r"^([a-z]{2,12}:[A-Za-z0-9/._-]{1,46})?$",
                           description="lugar a que a correção ou o pedido de remoção de foto se refere (fonte:id)")

    @field_validator("nome", "endereco", "bairro", "comentario")
    @classmethod
    def _limpo(cls, v):
        v = texto_limpo(v, 500)
        if any(p.search(v) for p in DADO_PESSOAL):
            raise ValueError("não envie dados pessoais (e-mail, telefone ou CPF)")
        return v

    @field_validator("link")
    @classmethod
    def _link(cls, v):
        v = v.strip()
        if v and not URL.match(v):
            raise ValueError("o link precisa começar com https://")
        return v


@router.post("/sugestoes", status_code=201)
def criar_sugestao(s: NovaSugestao, request: Request, db: Session = Depends(get_db)):
    h = ip_hash(cliente_ip(request))
    if s.website:                                   # robô preencheu o campo invisível: responde igual, mas descarta
        return {"status": "recebida", "mensagem": "Obrigado! Sua indicação será analisada."}
    for lim, chave in ((SUGESTOES_IP, h), (SUGESTOES_GLOBAL, "*")):
        ok, espera = lim.verificar(chave)
        if not ok:
            raise HTTPException(429, "Muitas indicações em pouco tempo. Tente mais tarde.", headers={"Retry-After": str(espera)})
    desde = datetime.now(timezone.utc) - timedelta(hours=24)
    igual = db.scalar(select(SugestaoUsuario).where(SugestaoUsuario.ip_hash == h, SugestaoUsuario.nome == s.nome, SugestaoUsuario.criado_em >= desde))
    if igual:
        return {"id": igual.id, "status": igual.status, "mensagem": "Já recebemos esta indicação."}
    motivo = ""
    k = nome_chave(s.nome)
    if k and s.tipo in ("restaurante", "bar"):
        n = db.scalar(select(func.count()).select_from(Lugar).where(func.lower(Lugar.nome) == s.nome.lower()))
        if n:
            motivo = f"já existe(m) {n} lugar(es) com este nome na base; conferir se é o mesmo"
    if s.tipo in ("correcao", "remocao_imagem") and not s.lugar_ref:
        raise HTTPException(422, "Informe o lugar (lugar_ref) da correção ou do pedido de remoção.")
    if s.tipo == "remocao_imagem":
        motivo = "pedido de remoção de foto: se procedente, marcar a imagem como rejeitada (ela deixa de aparecer)"
    sug = SugestaoUsuario(tipo=s.tipo, nome=s.nome, endereco=s.endereco, bairro=s.bairro, link=s.link, comentario=s.comentario, ip_hash=h, status="pendente", motivo=motivo,
                          lugar_ref=s.lugar_ref)
    db.add(sug)
    db.commit()
    return {"id": sug.id, "status": "pendente", "mensagem": "Obrigado! Sua indicação será analisada antes de aparecer no Turiz."}


@router.get("/admin/sugestoes")
def listar_sugestoes(status: str = Query("pendente", pattern="^(pendente|aprovada|rejeitada|duplicada|spam|todas)$"), limit: int = Query(50, ge=1, le=200),
                     offset: int = Query(0, ge=0, le=100_000), db: Session = Depends(get_db), _=Depends(exigir_escopo("moderacao"))):
    q = select(SugestaoUsuario).order_by(SugestaoUsuario.criado_em.desc())
    if status != "todas":
        q = q.where(SugestaoUsuario.status == status)
    itens = db.scalars(q.offset(offset).limit(limit)).all()
    return {"itens": [{"id": x.id, "tipo": x.tipo, "nome": x.nome, "endereco": x.endereco, "bairro": x.bairro, "link": x.link, "comentario": x.comentario,
                       "status": x.status, "motivo": x.motivo, "lugar_ref": x.lugar_ref, "criado_em": x.criado_em.isoformat() if x.criado_em else None} for x in itens]}


class Decisao(BaseModel):
    status: Literal["aprovada", "rejeitada", "duplicada", "spam"]
    motivo: str = Field(default="", max_length=200)
    lugar_ref: str = Field(default="", max_length=220, pattern=r"^[a-z]{2,20}:[A-Za-z0-9/_.\-]{1,190}$|^$")


@router.post("/admin/sugestoes/{sugestao_id}/decisao")
def decidir_sugestao(sugestao_id: IdPositivo, d: Decisao, db: Session = Depends(get_db), chave=Depends(exigir_escopo("moderacao"))):
    s = db.get(SugestaoUsuario, sugestao_id)
    if not s:
        raise HTTPException(404, "Indicação não encontrada")
    s.status, s.motivo, s.lugar_ref = d.status, texto_limpo(d.motivo, 200), d.lugar_ref
    s.revisado_em, s.revisado_por = datetime.now(timezone.utc), chave.nome[:60]
    db.commit()
    return {"id": s.id, "status": s.status}


def _dados():
    return os.environ.get("TURIZ_DADOS", "data")


@router.get("/omnidata/{painel}")
def painel_omnidata(painel: str, _=Depends(exigir_escopo("moderacao"))):
    """Leitura dos arquivos do OMNIDATA (dados internos de operação)."""
    permitidos = {"resumo": "resumo.json", "fontes": "fontes.json", "alertas": "alertas.json", "insights": "insights.json", "revisao": "revisao_entidades.json",
                  "editorial": "editorial.json", "noticias": "noticias.json"}
    if painel not in permitidos:
        raise HTTPException(404, "painel desconhecido")
    obj = arquivos.ler(_dados(), permitidos[painel])
    if obj is None:
        raise HTTPException(404, "ainda não gerado")
    return obj
