"""Autorização por empresa e por papel. Regra central: a empresa NUNCA vem do corpo da requisição; ela vem do caminho e é conferida contra a
sessão. Quem não é membro recebe 404 (igual a "não existe"), nunca 403, para não revelar quais empresas existem.

Papéis: dono (tudo) · gerente (opera a empresa, não gerencia equipe nem exclui) · colaborador (cardápio, publicações e balcão de cupons)."""
import hashlib
import hmac
import re
from dataclasses import dataclass
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..conta.sessoes import Autenticado, sessao_atual
from ..db import get_db
from ..seguranca import config
from ..seguranca.auditoria import registrar
from ..seguranca.entrada import IdPositivo
from .modelos import Empresa, EmpresaMembro

PAPEIS = ("dono", "gerente", "colaborador")
PERMISSOES = {
    "dono": {"ver_empresa", "ver_metricas", "ver_mercado", "editar_empresa", "gerir_itens", "gerir_publicacoes", "gerir_cupons", "confirmar_cupom",
             "gerir_marketing", "gerir_membros", "gerir_config", "verificacao", "excluir_empresa"},
    "gerente": {"ver_empresa", "ver_metricas", "ver_mercado", "editar_empresa", "gerir_itens", "gerir_publicacoes", "gerir_cupons", "confirmar_cupom",
                "gerir_marketing", "gerir_config", "verificacao"},
    "colaborador": {"ver_empresa", "ver_metricas", "gerir_itens", "gerir_publicacoes", "confirmar_cupom"},
}
MAX_EMPRESAS_POR_USUARIO = 10
MAX_EQUIPE = 5                       # quem cadastrou + 4 pessoas


@dataclass
class Ctx:
    a: Autenticado
    empresa: Empresa
    papel: str
    db: Session

    @property
    def usuario_id(self) -> int:
        return self.a.usuario.id


def com_permissao(permissao: str):
    """Dependência: exige sessão, associação à empresa do caminho e a permissão pedida."""
    def dep(request: Request, empresa_id: IdPositivo, a: Autenticado = Depends(sessao_atual), db: Session = Depends(get_db)) -> Ctx:
        e = db.get(Empresa, empresa_id)
        m = db.scalar(select(EmpresaMembro).where(EmpresaMembro.empresa_id == empresa_id, EmpresaMembro.usuario_id == a.usuario.id)) if e else None
        if e is None or m is None:
            if e is not None:                       # empresa existe e a pessoa não é da equipe: tentativa de acesso a dados de terceiros (fica na trilha)
                registrar(db, request, ator=f"usuario:{a.usuario.id}", escopo="empreendedor", resultado="negado", detalhe=f"acesso_outra_empresa empresa={empresa_id}")
            raise HTTPException(404, "Empresa não encontrada")
        if permissao not in PERMISSOES.get(m.papel, set()):
            raise HTTPException(403, "Seu papel nesta empresa não permite esta ação")
        return Ctx(a, e, m.papel, db)
    return dep


# ---------------------------------------------------------------- CNPJ: validar e guardar só o hash
def so_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto or "")


def cnpj_valido(texto: str) -> str | None:
    """Devolve os 14 dígitos se os dígitos verificadores conferem; None caso contrário."""
    d = so_digitos(texto)
    if len(d) != 14 or d == d[0] * 14:
        return None
    def dv(base: str) -> int:
        pesos = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] if len(base) == 12 else [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        r = sum(int(x) * p for x, p in zip(base, pesos)) % 11
        return 0 if r < 2 else 11 - r
    if dv(d[:12]) != int(d[12]) or dv(d[:13]) != int(d[13]):
        return None
    return d


def hash_cnpj(digitos14: str) -> str:
    """HMAC com segredo do servidor: serve só para saber se o mesmo CNPJ já foi cadastrado. Não é reversível e o número não é guardado."""
    return hmac.new(config.segredo_hmac(), b"cnpj-empresa:" + digitos14.encode(), hashlib.sha256).hexdigest()


def pessoa_hash(usuario_id: int) -> str:
    """Pseudônimo de quem resgatou um cupom (limite por pessoa). A empresa nunca vê isso."""
    return hmac.new(config.segredo_hmac(), f"pessoa:{usuario_id}".encode(), hashlib.sha256).hexdigest()[:24]
