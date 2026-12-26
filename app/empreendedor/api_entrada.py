"""Entrada no "Meu restaurante" com CNPJ + senha.

O CNPJ diz QUAL restaurante; a senha (a pessoal de cada conta) diz QUEM é. Cada pessoa da equipe tem a própria senha: não existe senha
compartilhada, então remover alguém da equipe tira o acesso só dessa pessoa. O CNPJ não é guardado nem registrado em log."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..conta import api as conta
from ..conta import senhas
from ..conta.sessoes import agora, utc
from ..db import get_db
from ..seguranca import limites
from ..seguranca.auditoria import registrar
from ..seguranca.ip import cliente_ip
from ..seguranca.modelos import Usuario
from .modelos import Empresa, EmpresaMembro
from .permissoes import MAX_EQUIPE, PAPEIS, cnpj_valido, hash_cnpj

router = APIRouter(prefix="/empreendedor")


class Entrada(BaseModel):
    cnpj: str = Field(max_length=20)
    senha: str = Field(min_length=1, max_length=256)
    codigo: str = Field("", max_length=32)
    retornar_token: bool = False


@router.post("/entrar")
def entrar(b: Entrada, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = cliente_ip(request)
    d = cnpj_valido(b.cnpj)
    h = hash_cnpj(d) if d else ""
    espera = limites.AUTH_FALHA.bloqueado(ip) or (limites.CNPJ_ENTRADA.bloqueado(h) if h else 0)
    if espera:
        raise HTTPException(429, "Muitas tentativas. Tente novamente mais tarde.", headers={"Retry-After": str(espera)})
    e = db.scalar(select(Empresa).where(Empresa.cnpj_hash == h, Empresa.exclusao_solicitada_em.is_(None))) if h else None
    equipe = db.execute(select(Usuario, EmpresaMembro.papel).join(EmpresaMembro, EmpresaMembro.usuario_id == Usuario.id)
                        .where(EmpresaMembro.empresa_id == e.id)).all() if e else []
    equipe.sort(key=lambda x: -PAPEIS.index(x[1]))          # senhas iguais por acaso: entra a de MENOR poder
    achado = None
    for i in range(max(MAX_EQUIPE, len(equipe))):           # sempre o mesmo custo: não revela se o CNPJ está cadastrado
        u, papel = equipe[i] if i < len(equipe) else (None, None)
        ok = senhas.verificar(b.senha, u.senha_hash if u else None)
        if ok and u and achado is None and not (u.bloqueado_ate and utc(u.bloqueado_ate) > agora()):
            achado = (u, papel)
    erro = HTTPException(401, "CNPJ ou senha incorretos")

    def falhou(motivo):
        permitido, esp = limites.AUTH_FALHA.verificar(ip)
        if h:
            limites.CNPJ_ENTRADA.verificar(h)
        registrar(db, request, ator="anon", escopo="empreendedor", resultado="falha", detalhe=f"entrada_cnpj {motivo}")
        if not permitido:
            raise HTTPException(429, "Muitas tentativas. Tente novamente mais tarde.", headers={"Retry-After": str(esp)})
        raise erro

    if achado is None:
        falhou("credenciais")
    u, papel = achado
    mfa_ok = False
    if u.mfa_ativo:
        if not b.codigo:
            raise HTTPException(401, "Código de verificação necessário", headers={"X-MFA": "necessario"})
        if not conta._validar_codigo_mfa(db, u, b.codigo):
            falhou("mfa")
        mfa_ok = True
    corpo = conta.concluir_login(db, u, b.senha, request, response, mfa_ok, b.retornar_token)
    return {**corpo, "empresa": {"id": e.id, "nome": e.nome_comercial, "papel": papel}}
