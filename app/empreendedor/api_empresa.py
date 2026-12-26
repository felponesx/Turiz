"""API da empresa: cadastro, edição, verificação, equipe, mídia e documentos, histórico, preferências e notificações.

Toda rota por empresa passa por `com_permissao`: a empresa vem do caminho, é conferida contra a sessão e o papel (backend, não só tela).
Quem não é membro recebe 404. O corpo nunca escolhe empresa, papel ou status (modelos com extra="forbid")."""
import hashlib
import secrets
from datetime import timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..conta.sessoes import REAUTH_VALIDA, Autenticado, agora as agora_sessao, sessao_atual, utc as utc_sessao
from ..db import get_db
from ..models import Lugar
from ..seguranca import limites, uploads
from ..seguranca.auditoria import registrar
from ..seguranca.chaves import exigir_escopo
from ..seguranca.entrada import IdPositivo, like, LIKE_ESCAPE
from ..seguranca.modelos import Usuario
from ..seguranca.notas import hash_emitente
from . import midia as armazem
from . import schemas as S
from .modelos import (Empresa, EmpresaConvite, EmpresaDocumento, EmpresaHistorico, EmpresaItem, EmpresaMembro, EmpresaMidia, EmpresaNotificacao,
                      EmpresaPublicacao, EmpresaCampanha, EmpresaVerificacao, agora)
from .permissoes import MAX_EMPRESAS_POR_USUARIO, MAX_EQUIPE, PERMISSOES, Ctx, cnpj_valido, com_permissao, hash_cnpj
from .servicos import (CATEGORIAS_NOTIF, empresa_dict, empresa_publica, gerar_notificacoes_de_estado, iso, notificar, pendencias_cadastro, purgar_empresa,
                       registrar_hist, resumo_empresa, utc)

router = APIRouter(prefix="/empreendedor")

IDENTIDADE = {"nome_comercial", "razao_social", "cnpj", "identificacao_alternativa"}          # mudar isto derruba o selo de verificada
NULAVEIS = {"logo_midia_id", "capa_midia_id", "lat", "lon", "faixa_preco"}
LISTAS = {"galeria", "pagamentos", "caracteristicas", "acessibilidade", "atendimento"}


async def corpo_bruto(request: Request) -> bytes:
    return await request.body()


def exigir(ctx: Ctx, permissao: str) -> None:
    if permissao not in PERMISSOES.get(ctx.papel, set()):
        raise HTTPException(403, "Seu papel nesta empresa não permite esta ação")


def exigir_reauth_ctx(a: Autenticado) -> None:
    """Ações destrutivas pedem a senha de novo (últimos 5 minutos), igual às outras operações sensíveis da conta."""
    if a.sessao.reauth_em is None or agora_sessao() - utc_sessao(a.sessao.reauth_em) > REAUTH_VALIDA:
        raise HTTPException(403, "Confirme sua senha para continuar", headers={"X-Reauth": "necessaria"})


def usuario_opcional(request: Request, db: Session) -> Autenticado | None:
    try:
        return sessao_atual(request, db)
    except HTTPException:
        return None


def auditar(db: Session, request: Request, ctx_ou_uid, acao: str, empresa_id: int | None = None):
    uid = ctx_ou_uid.usuario_id if isinstance(ctx_ou_uid, Ctx) else ctx_ou_uid
    registrar(db, request, ator=f"usuario:{uid}", escopo="empreendedor", detalhe=f"{acao} empresa={empresa_id}" if empresa_id else acao)


# ============================================================ minhas empresas e cadastro
@router.get("/minhas-empresas")
def minhas_empresas(a: Autenticado = Depends(sessao_atual), db: Session = Depends(get_db)):
    linhas = db.execute(select(Empresa, EmpresaMembro.papel).join(EmpresaMembro, EmpresaMembro.empresa_id == Empresa.id)
                        .where(EmpresaMembro.usuario_id == a.usuario.id).order_by(Empresa.id)).all()
    empresas = [resumo_empresa(e, p) for e, p in linhas]
    return {"empresas": empresas, "pode_criar": len([1 for _, p in linhas if p == "dono"]) < MAX_EMPRESAS_POR_USUARIO,
            "tem_aprovada": any(x["status_cadastro"] == "aprovado" for x in empresas)}


def _checar_midia_da_empresa(db: Session, empresa_id: int, ids: list[int], tipos: tuple[str, ...]):
    if not ids:
        return
    achadas = db.scalars(select(EmpresaMidia.id).where(EmpresaMidia.empresa_id == empresa_id, EmpresaMidia.id.in_(ids), EmpresaMidia.removido_em.is_(None),
                                                       EmpresaMidia.tipo.in_(tipos))).all()
    if set(achadas) != set(ids):
        raise HTTPException(422, "Imagem inválida para esta empresa")


def _aplicar(db: Session, e: Empresa, dados: dict) -> list[str]:
    """Aplica campos validados; devolve os NOMES dos que realmente mudaram. Trata CNPJ (só hash), imagens (têm de ser da própria empresa) e nulos."""
    mudou = []
    dados = dict(dados)
    if "cnpj" in dados:
        bruto = dados.pop("cnpj")
        if not bruto:
            novo = emitente = None
        else:
            d = cnpj_valido(bruto)
            if d is None:
                raise HTTPException(422, "CNPJ inválido")
            novo, emitente = hash_cnpj(d), hash_emitente(d)
            if db.scalar(select(Empresa.id).where(Empresa.cnpj_hash == novo, Empresa.id != e.id)):
                raise HTTPException(409, "Este CNPJ já está cadastrado no Turiz. Se você é o responsável, fale com o suporte.")
        e.cnpj_emitente_hash = emitente
        if novo != e.cnpj_hash:
            e.cnpj_hash = novo
            mudou.append("cnpj")
    for k in ("logo_midia_id", "capa_midia_id"):
        if k in dados and dados[k] is not None:
            _checar_midia_da_empresa(db, e.id, [dados[k]], ("logo",) if k == "logo_midia_id" else ("capa",))
    if dados.get("galeria"):
        if len(set(dados["galeria"])) != len(dados["galeria"]):
            raise HTTPException(422, "Imagens repetidas na galeria")
        _checar_midia_da_empresa(db, e.id, dados["galeria"], ("galeria",))
    for k, v in dados.items():
        if v is None and k not in NULAVEIS:
            v = [] if k in LISTAS else ({} if k == "horarios" else "")
        if getattr(e, k) != v:
            setattr(e, k, v)
            mudou.append(k)
    return mudou


@router.post("/empresas", status_code=201)
def criar_empresa(b: S.EmpresaCriar, request: Request, a: Autenticado = Depends(sessao_atual), db: Session = Depends(get_db)):
    donas = db.scalar(select(func.count(EmpresaMembro.id)).where(EmpresaMembro.usuario_id == a.usuario.id, EmpresaMembro.papel == "dono")) or 0
    if donas >= MAX_EMPRESAS_POR_USUARIO:
        raise HTTPException(409, f"Você já cadastrou {MAX_EMPRESAS_POR_USUARIO} empresas")
    e = Empresa(criado_por=a.usuario.id)
    db.add(e)
    db.flush()
    try:
        campos = _aplicar(db, e, b.model_dump(exclude_unset=True))
    except HTTPException:
        db.rollback()
        raise
    db.add(EmpresaMembro(empresa_id=e.id, usuario_id=a.usuario.id, papel="dono"))
    db.commit()
    registrar_hist(db, e.id, a.usuario.id, "empresa_criada", "empresa", e.id, campos)
    auditar(db, request, a.usuario.id, "empresa_criada", e.id)
    return empresa_dict(db, e, "dono")


@router.get("/empresas/{empresa_id}")
def ver_empresa(ctx: Ctx = Depends(com_permissao("ver_empresa"))):
    return empresa_dict(ctx.db, ctx.empresa, ctx.papel)


@router.patch("/empresas/{empresa_id}")
def editar_empresa(b: S.EmpresaEntrada, request: Request, ctx: Ctx = Depends(com_permissao("editar_empresa"))):
    e, db = ctx.empresa, ctx.db
    if e.exclusao_solicitada_em is not None:
        raise HTTPException(409, "Esta empresa está com a exclusão solicitada. Cancele a exclusão para editar.")
    dados = b.model_dump(exclude_unset=True)
    if not dados:
        return empresa_dict(db, e, ctx.papel)
    try:
        campos = _aplicar(db, e, dados)
    except HTTPException:
        db.rollback()
        raise
    if campos:
        if e.status_cadastro == "recusado":
            e.status_cadastro, e.motivo_decisao = "rascunho", ""                # corrigiu: volta a ser rascunho para reenviar
        if e.status_verificacao == "verificada" and IDENTIDADE & set(campos):
            e.status_verificacao, e.verificada_em = "necessita_atualizacao", None  # mudou a identidade: o selo cai até nova verificação
            notificar(db, e.id, "cadastro", "verificacao_atualizar", "Verificação precisa ser refeita",
                      "Você alterou dados de identificação da empresa. Envie os documentos novamente para recuperar o selo.", f"ver_atualizar:{agora().isoformat()}", commit=False)
        db.commit()
        registrar_hist(db, e.id, ctx.usuario_id, "empresa_editada", "empresa", e.id, campos)
    return empresa_dict(db, e, ctx.papel)


@router.post("/empresas/{empresa_id}/enviar")
def enviar_para_analise(request: Request, ctx: Ctx = Depends(com_permissao("editar_empresa"))):
    e, db = ctx.empresa, ctx.db
    if e.status_cadastro not in ("rascunho", "recusado"):
        raise HTTPException(409, "O cadastro já foi enviado")
    falta = pendencias_cadastro(e)
    if falta:
        raise HTTPException(422, {"mensagem": "Complete o cadastro antes de enviar", "pendencias": falta})
    e.status_cadastro, e.motivo_decisao = "enviado", ""
    db.commit()
    registrar_hist(db, e.id, ctx.usuario_id, "cadastro_enviado", "empresa", e.id)
    auditar(db, request, ctx, "cadastro_enviado", e.id)
    return empresa_dict(db, e, ctx.papel)


@router.post("/empresas/{empresa_id}/pausar")
def pausar(ctx: Ctx = Depends(com_permissao("editar_empresa"))):
    ctx.empresa.pausada = True
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "empresa_pausada", "empresa", ctx.empresa.id)
    return empresa_dict(ctx.db, ctx.empresa, ctx.papel)


@router.post("/empresas/{empresa_id}/retomar")
def retomar(ctx: Ctx = Depends(com_permissao("editar_empresa"))):
    ctx.empresa.pausada = False
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "empresa_retomada", "empresa", ctx.empresa.id)
    return empresa_dict(ctx.db, ctx.empresa, ctx.papel)


@router.post("/empresas/{empresa_id}/exclusao")
def solicitar_exclusao(request: Request, ctx: Ctx = Depends(com_permissao("excluir_empresa"))):
    """Some do público na hora; os dados são apagados de vez em 30 dias (dá tempo de desistir)."""
    exigir_reauth_ctx(ctx.a)
    if ctx.empresa.exclusao_solicitada_em is None:
        ctx.empresa.exclusao_solicitada_em = agora()
        ctx.db.commit()
        registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "exclusao_solicitada", "empresa", ctx.empresa.id)
        auditar(ctx.db, request, ctx, "exclusao_solicitada", ctx.empresa.id)
    return empresa_dict(ctx.db, ctx.empresa, ctx.papel)


@router.post("/empresas/{empresa_id}/exclusao/cancelar")
def cancelar_exclusao(ctx: Ctx = Depends(com_permissao("excluir_empresa"))):
    if ctx.empresa.exclusao_solicitada_em is not None:
        ctx.empresa.exclusao_solicitada_em = None
        ctx.db.commit()
        registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "exclusao_cancelada", "empresa", ctx.empresa.id)
    return empresa_dict(ctx.db, ctx.empresa, ctx.papel)


# ============================================================ vínculo com o lugar que já existe no Turiz
@router.get("/lugares/buscar")
def buscar_lugares(q: str = Query(min_length=2, max_length=80), a: Autenticado = Depends(sessao_atual), db: Session = Depends(get_db)):
    """Para a pessoa achar o lugar dela na base do Turiz e vincular. Só dados que já são públicos no app."""
    linhas = db.scalars(select(Lugar).where(Lugar.nome.ilike(like(q, 80), escape=LIKE_ESCAPE)).order_by(Lugar.nome).limit(10)).all()
    ocupados = set(db.scalars(select(Empresa.lugar_id).where(Empresa.lugar_id.in_([l.id for l in linhas]))).all()) if linhas else set()
    return [{"id": l.id, "nome": l.nome, "bairro": l.bairro, "endereco": l.endereco, "ja_vinculado": l.id in ocupados} for l in linhas]


@router.post("/empresas/{empresa_id}/lugar")
def vincular_lugar(b: S.VincularLugar, request: Request, ctx: Ctx = Depends(com_permissao("editar_empresa"))):
    e, db = ctx.empresa, ctx.db
    l = db.get(Lugar, b.lugar_id)
    if l is None:
        raise HTTPException(404, "Lugar não encontrado")
    outra = db.scalar(select(Empresa.id).where(Empresa.lugar_id == l.id, Empresa.id != e.id))
    if outra:
        raise HTTPException(409, "Este lugar já está vinculado a outra empresa")
    reanalise = False
    if e.lugar_id != l.id:
        e.lugar_id = l.id
        if e.status_cadastro == "aprovado":
            e.status_cadastro, reanalise = "enviado", True      # trocar o lugar de uma empresa aprovada exige nova análise (evita sequestrar a página de outro lugar)
        db.commit()
        registrar_hist(db, e.id, ctx.usuario_id, "lugar_vinculado", "empresa", e.id, ["lugar_id"])
        auditar(db, request, ctx, f"lugar_vinculado lugar={l.id}", e.id)
    return {**empresa_dict(db, e, ctx.papel), "reanalise": reanalise}


@router.delete("/empresas/{empresa_id}/lugar")
def desvincular_lugar(ctx: Ctx = Depends(com_permissao("editar_empresa"))):
    if ctx.empresa.lugar_id is not None:
        ctx.empresa.lugar_id = None
        ctx.db.commit()
        registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "lugar_desvinculado", "empresa", ctx.empresa.id, ["lugar_id"])
    return empresa_dict(ctx.db, ctx.empresa, ctx.papel)


# ============================================================ equipe e convites
def _token() -> tuple[str, str]:
    t = secrets.token_urlsafe(24)
    return t, hashlib.sha256(t.encode()).hexdigest()


@router.get("/empresas/{empresa_id}/membros")
def listar_membros(ctx: Ctx = Depends(com_permissao("ver_empresa"))):
    linhas = ctx.db.execute(select(EmpresaMembro, Usuario.nome).join(Usuario, Usuario.id == EmpresaMembro.usuario_id)
                            .where(EmpresaMembro.empresa_id == ctx.empresa.id).order_by(EmpresaMembro.id)).all()
    return [{"usuario_id": m.usuario_id, "nome": nome or f"Usuário {m.usuario_id}", "papel": m.papel, "voce": m.usuario_id == ctx.usuario_id, "desde": iso(m.criado_em)}
            for m, nome in linhas]


@router.patch("/empresas/{empresa_id}/membros/{usuario_id}")
def mudar_papel(usuario_id: IdPositivo, b: S.PapelEntrada, request: Request, ctx: Ctx = Depends(com_permissao("gerir_membros"))):
    m = ctx.db.scalar(select(EmpresaMembro).where(EmpresaMembro.empresa_id == ctx.empresa.id, EmpresaMembro.usuario_id == usuario_id))
    if m is None:
        raise HTTPException(404, "Membro não encontrado")
    if m.papel == "dono":
        raise HTTPException(409, "O papel do proprietário não pode ser alterado")
    m.papel = b.papel
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "papel_alterado", "membro", usuario_id, ["papel"])
    auditar(ctx.db, request, ctx, f"papel_alterado alvo={usuario_id} papel={b.papel}", ctx.empresa.id)
    return {"ok": True}


@router.delete("/empresas/{empresa_id}/membros/{usuario_id}")
def remover_membro(usuario_id: IdPositivo, request: Request, ctx: Ctx = Depends(com_permissao("ver_empresa"))):
    """O proprietário remove qualquer um (menos ele mesmo); cada pessoa pode sair por conta própria."""
    m = ctx.db.scalar(select(EmpresaMembro).where(EmpresaMembro.empresa_id == ctx.empresa.id, EmpresaMembro.usuario_id == usuario_id))
    if m is None:
        raise HTTPException(404, "Membro não encontrado")
    if m.papel == "dono":
        raise HTTPException(409, "O proprietário não pode ser removido")
    if usuario_id != ctx.usuario_id:
        exigir(ctx, "gerir_membros")
    ctx.db.delete(m)
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "membro_removido", "membro", usuario_id)
    auditar(ctx.db, request, ctx, f"membro_removido alvo={usuario_id}", ctx.empresa.id)
    return {"ok": True}


def _tamanho_equipe(db: Session, empresa_id: int) -> int:
    return db.scalar(select(func.count(EmpresaMembro.id)).where(EmpresaMembro.empresa_id == empresa_id)) or 0


@router.post("/empresas/{empresa_id}/convites", status_code=201)
def criar_convite(b: S.ConviteEntrada, request: Request, ctx: Ctx = Depends(com_permissao("gerir_membros"))):
    """Convite por código de uso único, para a pessoa já ter conta no Turiz. O código aparece UMA vez (só o hash é guardado)."""
    db = ctx.db
    if _tamanho_equipe(db, ctx.empresa.id) >= MAX_EQUIPE:
        raise HTTPException(409, f"A equipe já tem {MAX_EQUIPE} pessoas. Remova alguém antes de convidar.")
    abertos = db.scalar(select(func.count(EmpresaConvite.id)).where(EmpresaConvite.empresa_id == ctx.empresa.id, EmpresaConvite.usado_em.is_(None),
                                                                    EmpresaConvite.revogado_em.is_(None), EmpresaConvite.expira_em > agora())) or 0
    if abertos >= 20:
        raise HTTPException(409, "Há convites demais em aberto; revogue alguns")
    t, h = _token()
    c = EmpresaConvite(empresa_id=ctx.empresa.id, papel=b.papel, token_hash=h, criado_por=ctx.usuario_id, expira_em=agora() + timedelta(days=b.dias))
    db.add(c)
    db.commit()
    registrar_hist(db, ctx.empresa.id, ctx.usuario_id, "convite_criado", "convite", c.id, ["papel"])
    auditar(db, request, ctx, f"convite_criado papel={b.papel}", ctx.empresa.id)
    return {"id": c.id, "codigo": t, "papel": c.papel, "expira_em": iso(c.expira_em)}


@router.get("/empresas/{empresa_id}/convites")
def listar_convites(ctx: Ctx = Depends(com_permissao("gerir_membros"))):
    linhas = ctx.db.scalars(select(EmpresaConvite).where(EmpresaConvite.empresa_id == ctx.empresa.id, EmpresaConvite.usado_em.is_(None),
                                                         EmpresaConvite.revogado_em.is_(None), EmpresaConvite.expira_em > agora()).order_by(EmpresaConvite.id.desc())).all()
    return [{"id": c.id, "papel": c.papel, "expira_em": iso(c.expira_em), "criado_em": iso(c.criado_em)} for c in linhas]


@router.delete("/empresas/{empresa_id}/convites/{convite_id}")
def revogar_convite(convite_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_membros"))):
    c = ctx.db.scalar(select(EmpresaConvite).where(EmpresaConvite.id == convite_id, EmpresaConvite.empresa_id == ctx.empresa.id))
    if c is None:
        raise HTTPException(404, "Convite não encontrado")
    if c.revogado_em is None and c.usado_em is None:
        c.revogado_em = agora()
        ctx.db.commit()
    return {"ok": True}


@router.post("/convites/aceitar")
def aceitar_convite(b: S.AceitarConvite, request: Request, a: Autenticado = Depends(sessao_atual), db: Session = Depends(get_db)):
    ok, espera = limites.LOGIN_CONTA.verificar(f"convite:{a.usuario.id}")           # impede adivinhar códigos
    if not ok:
        raise HTTPException(429, "Muitas tentativas. Tente novamente mais tarde.", headers={"Retry-After": str(max(1, espera))})
    c = db.scalar(select(EmpresaConvite).where(EmpresaConvite.token_hash == hashlib.sha256(b.codigo.encode()).hexdigest()))
    if c is None or c.usado_em is not None or c.revogado_em is not None or utc(c.expira_em) < agora():
        raise HTTPException(404, "Convite inválido ou expirado")
    e = db.get(Empresa, c.empresa_id)
    if e is None or e.exclusao_solicitada_em is not None:
        raise HTTPException(404, "Convite inválido ou expirado")
    if db.scalar(select(EmpresaMembro.id).where(EmpresaMembro.empresa_id == e.id, EmpresaMembro.usuario_id == a.usuario.id)):
        raise HTTPException(409, "Você já faz parte desta empresa")
    if _tamanho_equipe(db, e.id) >= MAX_EQUIPE:
        raise HTTPException(409, f"A equipe desta empresa já tem {MAX_EQUIPE} pessoas")
    db.add(EmpresaMembro(empresa_id=e.id, usuario_id=a.usuario.id, papel=c.papel))
    c.usado_por, c.usado_em = a.usuario.id, agora()
    db.commit()
    limites.LOGIN_CONTA.registrar_sucesso(f"convite:{a.usuario.id}")
    registrar_hist(db, e.id, a.usuario.id, "convite_aceito", "membro", a.usuario.id, ["papel"])
    auditar(db, request, a.usuario.id, "convite_aceito", e.id)
    return resumo_empresa(e, c.papel)


# ============================================================ imagens
TIPO_PERMISSAO = {"logo": "editar_empresa", "capa": "editar_empresa", "galeria": "editar_empresa", "item": "gerir_itens", "publicacao": "gerir_publicacoes"}


def _limite(limitador, chave: str):
    ok, espera = limitador.verificar(chave)
    if not ok:
        raise HTTPException(429, "Muitos envios. Tente novamente mais tarde.", headers={"Retry-After": str(max(1, espera))})


@router.post("/empresas/{empresa_id}/midias", status_code=201)
def enviar_imagem(request: Request, tipo: Literal["logo", "capa", "galeria", "item", "publicacao"] = Query(...), alt: str = Query("", max_length=200),
                  dados: bytes = Depends(corpo_bruto), ctx: Ctx = Depends(com_permissao("ver_empresa"))):
    """Corpo = bytes da imagem (JPEG, PNG ou WebP). O formato é conferido pelos bytes e a imagem é reencodada (sem EXIF/GPS)."""
    exigir(ctx, TIPO_PERMISSAO[tipo])
    _limite(limites.MIDIA, f"u{ctx.usuario_id}")
    if ctx.empresa.exclusao_solicitada_em is not None:
        raise HTTPException(409, "Esta empresa está com a exclusão solicitada")
    try:
        m = armazem.salvar_imagem(ctx.db, ctx.empresa, ctx.usuario_id, tipo, dados, alt)
    except uploads.UploadInvalido as exc:
        registrar(ctx.db, request, ator=f"usuario:{ctx.usuario_id}", escopo="empreendedor", resultado="falha", detalhe=f"upload_recusado imagem empresa={ctx.empresa.id}")
        raise HTTPException(422, str(exc))
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "imagem_enviada", "midia", m.id, [tipo])
    from .servicos import midia_dict
    return midia_dict(m)


@router.get("/empresas/{empresa_id}/midias")
def listar_imagens(tipo: Literal["logo", "capa", "galeria", "item", "publicacao"] | None = None, ctx: Ctx = Depends(com_permissao("ver_empresa"))):
    from .servicos import midia_dict
    q = select(EmpresaMidia).where(EmpresaMidia.empresa_id == ctx.empresa.id, EmpresaMidia.removido_em.is_(None)).order_by(EmpresaMidia.id.desc()).limit(200)
    if tipo:
        q = q.where(EmpresaMidia.tipo == tipo)
    return [midia_dict(m) for m in ctx.db.scalars(q)]


def _desvincular_midia(db: Session, e: Empresa, mid: int) -> None:
    if e.logo_midia_id == mid:
        e.logo_midia_id = None
    if e.capa_midia_id == mid:
        e.capa_midia_id = None
    if mid in (e.galeria or []):
        e.galeria = [i for i in e.galeria if i != mid]
    for modelo in (EmpresaItem, EmpresaPublicacao, EmpresaCampanha):
        for obj in db.scalars(select(modelo).where(modelo.empresa_id == e.id)):
            if mid in (obj.midia_ids or []):
                obj.midia_ids = [i for i in obj.midia_ids if i != mid]


@router.delete("/empresas/{empresa_id}/midias/{midia_id}")
def remover_imagem(midia_id: IdPositivo, ctx: Ctx = Depends(com_permissao("ver_empresa"))):
    m = ctx.db.scalar(select(EmpresaMidia).where(EmpresaMidia.id == midia_id, EmpresaMidia.empresa_id == ctx.empresa.id, EmpresaMidia.removido_em.is_(None)))
    if m is None:
        raise HTTPException(404, "Imagem não encontrada")
    exigir(ctx, TIPO_PERMISSAO.get(m.tipo, "editar_empresa"))
    _desvincular_midia(ctx.db, ctx.empresa, m.id)
    m.removido_em = agora()
    armazem.apagar_arquivo(armazem.base_midia(), m.arquivo_chave)
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "imagem_removida", "midia", m.id)
    return {"ok": True}


@router.get("/midia/{midia_id}")
def servir_imagem(midia_id: IdPositivo, request: Request, db: Session = Depends(get_db)):
    """Imagem aprovada de empresa pública: qualquer pessoa. Qualquer outra (pendente, de empresa em análise, rejeitada): só os membros da empresa."""
    m = db.get(EmpresaMidia, midia_id)
    e = db.get(Empresa, m.empresa_id) if m else None
    if m is None or e is None or m.removido_em is not None:
        raise HTTPException(404, "Imagem não encontrada")
    publica = m.status == "aprovada" and empresa_publica(e)
    if not publica:
        a = usuario_opcional(request, db)
        if a is None or not db.scalar(select(EmpresaMembro.id).where(EmpresaMembro.empresa_id == e.id, EmpresaMembro.usuario_id == a.usuario.id)):
            raise HTTPException(404, "Imagem não encontrada")
        if m.status == "rejeitada":
            raise HTTPException(404, "Imagem não encontrada")
    dados = armazem.ler_midia(m)
    if dados is None:
        raise HTTPException(404, "Imagem não encontrada")
    cache = "public, max-age=300" if publica else "private, no-store"
    return Response(dados, media_type=m.mime, headers={"Cache-Control": cache, "Content-Disposition": "inline"})


# ============================================================ documentos e verificação
@router.post("/empresas/{empresa_id}/documentos", status_code=201)
def enviar_documento(request: Request, tipo: Literal["cartao_cnpj", "contrato_social", "comprovante_endereco", "documento_responsavel", "alvara", "autorizacao", "outro"] = Query(...),
                     dados: bytes = Depends(corpo_bruto), ctx: Ctx = Depends(com_permissao("verificacao"))):
    """Documento de verificação (PDF ou imagem). Fica CIFRADO fora do banco, só a equipe de análise o abre e é apagado depois da decisão."""
    _limite(limites.DOCUMENTO, f"u{ctx.usuario_id}")
    try:
        d = armazem.salvar_documento(ctx.db, ctx.empresa, ctx.usuario_id, tipo, dados)
    except uploads.UploadInvalido as exc:
        registrar(ctx.db, request, ator=f"usuario:{ctx.usuario_id}", escopo="empreendedor", resultado="falha", detalhe=f"upload_recusado documento empresa={ctx.empresa.id}")
        raise HTTPException(422, str(exc))
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "documento_enviado", "documento", d.id, [tipo])
    auditar(ctx.db, request, ctx, "documento_enviado", ctx.empresa.id)
    return {"id": d.id, "tipo": d.tipo, "tamanho": d.tamanho, "criado_em": iso(d.criado_em)}


@router.get("/empresas/{empresa_id}/documentos")
def listar_documentos(ctx: Ctx = Depends(com_permissao("verificacao"))):
    linhas = ctx.db.scalars(select(EmpresaDocumento).where(EmpresaDocumento.empresa_id == ctx.empresa.id, EmpresaDocumento.removido_em.is_(None)).order_by(EmpresaDocumento.id)).all()
    return [{"id": d.id, "tipo": d.tipo, "tamanho": d.tamanho, "criado_em": iso(d.criado_em), "sera_apagado_em": iso(d.remover_em)} for d in linhas]


@router.delete("/empresas/{empresa_id}/documentos/{documento_id}")
def apagar_documento(documento_id: IdPositivo, ctx: Ctx = Depends(com_permissao("verificacao"))):
    d = ctx.db.scalar(select(EmpresaDocumento).where(EmpresaDocumento.id == documento_id, EmpresaDocumento.empresa_id == ctx.empresa.id, EmpresaDocumento.removido_em.is_(None)))
    if d is None:
        raise HTTPException(404, "Documento não encontrado")
    armazem.remover_documento(ctx.db, d)
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "documento_removido", "documento", d.id)
    return {"ok": True}


@router.post("/empresas/{empresa_id}/verificacao/solicitar")
def solicitar_verificacao(request: Request, ctx: Ctx = Depends(com_permissao("verificacao"))):
    e, db = ctx.empresa, ctx.db
    if e.status_cadastro == "rascunho":
        raise HTTPException(409, "Envie o cadastro para análise antes de pedir a verificação")
    if e.status_verificacao in ("em_analise", "verificada"):
        raise HTTPException(409, "A verificação já está em andamento ou concluída")
    n = db.scalar(select(func.count(EmpresaDocumento.id)).where(EmpresaDocumento.empresa_id == e.id, EmpresaDocumento.removido_em.is_(None), EmpresaDocumento.remover_em.is_(None))) or 0
    if n == 0:
        raise HTTPException(422, "Envie ao menos um documento para a verificação")
    db.add(EmpresaVerificacao(empresa_id=e.id, status="em_analise"))
    e.status_verificacao = "em_analise"
    db.commit()
    registrar_hist(db, e.id, ctx.usuario_id, "verificacao_solicitada", "empresa", e.id)
    auditar(db, request, ctx, "verificacao_solicitada", e.id)
    return empresa_dict(db, e, ctx.papel)


# ============================================================ histórico, preferências e notificações
@router.get("/empresas/{empresa_id}/historico")
def historico(limite: int = Query(50, ge=1, le=200), ctx: Ctx = Depends(com_permissao("gerir_config"))):
    linhas = ctx.db.execute(select(EmpresaHistorico, Usuario.nome).outerjoin(Usuario, Usuario.id == EmpresaHistorico.usuario_id)
                            .where(EmpresaHistorico.empresa_id == ctx.empresa.id).order_by(EmpresaHistorico.id.desc()).limit(limite)).all()
    return [{"id": h.id, "quando": iso(h.criado_em), "quem": (nome or (f"Usuário {h.usuario_id}" if h.usuario_id else "Sistema")), "acao": h.acao,
             "entidade": h.entidade, "campos": h.campos or []} for h, nome in linhas]


@router.patch("/empresas/{empresa_id}/preferencias")
def salvar_preferencias(b: S.Preferencias, ctx: Ctx = Depends(com_permissao("gerir_config"))):
    p = dict(ctx.empresa.preferencias or {})
    d = b.model_dump(exclude_unset=True)
    if "notificacoes" in d and d["notificacoes"] is not None:
        invalidas = set(d["notificacoes"]) - set(CATEGORIAS_NOTIF)
        if invalidas:
            raise HTTPException(422, "Categoria de notificação desconhecida")
        p["notificacoes"] = {**p.get("notificacoes", {}), **d["notificacoes"]}
    if "periodo_padrao" in d and d["periodo_padrao"]:
        p["periodo_padrao"] = d["periodo_padrao"]
    ctx.empresa.preferencias = p
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "preferencias_alteradas", "empresa", ctx.empresa.id, list(d))
    return {"preferencias": p, "categorias_notificacao": CATEGORIAS_NOTIF}


@router.get("/empresas/{empresa_id}/notificacoes")
def listar_notificacoes(ctx: Ctx = Depends(com_permissao("ver_empresa"))):
    gerar_notificacoes_de_estado(ctx.db, ctx.empresa)
    linhas = ctx.db.scalars(select(EmpresaNotificacao).where(EmpresaNotificacao.empresa_id == ctx.empresa.id).order_by(EmpresaNotificacao.id.desc()).limit(50)).all()
    return {"nao_lidas": sum(1 for n in linhas if n.lida_em is None), "categorias": CATEGORIAS_NOTIF, "preferencias": (ctx.empresa.preferencias or {}).get("notificacoes", {}),
            "itens": [{"id": n.id, "tipo": n.tipo, "titulo": n.titulo, "corpo": n.corpo, "quando": iso(n.criado_em), "lida": n.lida_em is not None} for n in linhas]}


@router.post("/empresas/{empresa_id}/notificacoes/lidas")
def marcar_lidas(ctx: Ctx = Depends(com_permissao("ver_empresa"))):
    for n in ctx.db.scalars(select(EmpresaNotificacao).where(EmpresaNotificacao.empresa_id == ctx.empresa.id, EmpresaNotificacao.lida_em.is_(None))):
        n.lida_em = agora()
    ctx.db.commit()
    return {"ok": True}


# ============================================================ análise pela equipe do Turiz (chave de API com escopo "moderacao")
@router.get("/admin/empresas")
def admin_listar(status: Literal["rascunho", "enviado", "aprovado", "recusado"] | None = None,
                 verificacao: Literal["nao_verificada", "em_analise", "verificada", "recusada", "necessita_atualizacao"] | None = None,
                 limite: int = Query(50, ge=1, le=200), chave=Depends(exigir_escopo("moderacao")), db: Session = Depends(get_db)):
    q = select(Empresa).order_by(Empresa.id.desc()).limit(limite)
    if status:
        q = q.where(Empresa.status_cadastro == status)
    if verificacao:
        q = q.where(Empresa.status_verificacao == verificacao)
    saida = []
    for e in db.scalars(q):
        docs = db.scalars(select(EmpresaDocumento).where(EmpresaDocumento.empresa_id == e.id, EmpresaDocumento.removido_em.is_(None))).all()
        lugar = db.get(Lugar, e.lugar_id) if e.lugar_id else None
        saida.append({"id": e.id, "nome_comercial": e.nome_comercial, "razao_social": e.razao_social, "categoria": e.categoria, "bairro": e.bairro, "cidade": e.cidade,
                      "tem_cnpj": bool(e.cnpj_hash), "status_cadastro": e.status_cadastro, "status_verificacao": e.status_verificacao,
                      "lugar": {"id": lugar.id, "nome": lugar.nome, "endereco": lugar.endereco} if lugar else None,
                      "documentos": [{"id": d.id, "tipo": d.tipo, "tamanho": d.tamanho} for d in docs], "pendencias": pendencias_cadastro(e), "criado_em": iso(e.criado_em)})
    return saida


@router.get("/admin/empresas/{empresa_id}/documentos/{documento_id}")
def admin_documento(empresa_id: IdPositivo, documento_id: IdPositivo, request: Request, chave=Depends(exigir_escopo("moderacao")), db: Session = Depends(get_db)):
    d = db.scalar(select(EmpresaDocumento).where(EmpresaDocumento.id == documento_id, EmpresaDocumento.empresa_id == empresa_id))
    dados = armazem.ler_documento(d) if d else None
    if dados is None:
        raise HTTPException(404, "Documento não encontrado")
    registrar(db, request, ator=chave.nome, escopo="moderacao", detalhe=f"documento_visualizado empresa={empresa_id} doc={documento_id}")
    return Response(dados, media_type=d.mime, headers={"Cache-Control": "no-store", "Content-Disposition": "attachment"})


@router.post("/admin/empresas/{empresa_id}/decisao")
def admin_decidir(empresa_id: IdPositivo, b: S.Decisao, request: Request, chave=Depends(exigir_escopo("moderacao")), db: Session = Depends(get_db)):
    e = db.get(Empresa, empresa_id)
    if e is None:
        raise HTTPException(404, "Empresa não encontrada")
    if b.cadastro:
        if e.status_cadastro not in ("enviado", "aprovado", "recusado"):
            raise HTTPException(409, "O cadastro ainda é rascunho")
        e.status_cadastro, e.motivo_decisao = b.cadastro, (b.motivo if b.cadastro == "recusado" else "")
        if b.cadastro == "aprovado":
            notificar(db, e.id, "cadastro", "cadastro_aprovado", "Cadastro aprovado", "Seu perfil já está visível no Turiz.", f"cad_ok:{agora().isoformat()}", commit=False)
        else:
            notificar(db, e.id, "cadastro", "cadastro_recusado", "Cadastro recusado", b.motivo, f"cad_no:{agora().isoformat()}", commit=False)
    if b.verificacao:
        e.status_verificacao = b.verificacao
        e.verificada_em = agora() if b.verificacao == "verificada" else None
        ver = db.scalar(select(EmpresaVerificacao).where(EmpresaVerificacao.empresa_id == e.id, EmpresaVerificacao.decidido_em.is_(None)).order_by(EmpresaVerificacao.id.desc()))
        if ver is not None:
            ver.status, ver.decidido_em, ver.decidido_por, ver.motivo = b.verificacao, agora(), chave.nome[:60], b.motivo
        if b.verificacao == "verificada":
            for m in db.scalars(select(EmpresaMidia).where(EmpresaMidia.empresa_id == e.id, EmpresaMidia.status == "pendente", EmpresaMidia.removido_em.is_(None))):
                m.status = "aprovada"           # empresa verificada publica direto; o que estava na fila é liberado
            notificar(db, e.id, "cadastro", "verificada", "Empresa verificada", "Seu selo de verificada já aparece no perfil.", f"ver_ok:{agora().isoformat()}", commit=False)
        else:
            notificar(db, e.id, "cadastro", "verificacao_" + b.verificacao, "Verificação não concluída", b.motivo, f"ver_no:{agora().isoformat()}", commit=False)
        armazem.agendar_remocao_documentos(db, e.id)         # documentos saem em até 30 dias depois da decisão
    db.commit()
    registrar_hist(db, e.id, None, "decisao_" + (b.cadastro or b.verificacao), "empresa", e.id)
    registrar(db, request, ator=chave.nome, escopo="moderacao", detalhe=f"decisao empresa={e.id} cadastro={b.cadastro} verificacao={b.verificacao}")
    from ..notificacoes.servico import notificar as notificar_pessoa       # avisa a equipe da empresa na central do app (dono e gerentes)
    textos = {"aprovado": ("Cadastro da empresa aprovado", "Seu perfil já está visível no Turiz."), "recusado": ("Cadastro da empresa recusado", "Veja o motivo no painel."),
              "verificada": ("Empresa verificada", "O selo de verificada já aparece no perfil."), "recusada": ("Verificação não concluída", "Veja o motivo no painel."),
              "necessita_atualizacao": ("Verificação precisa de atualização", "Envie os documentos pedidos no painel.")}
    for chave_estado in (b.cadastro, b.verificacao):
        if chave_estado in textos:
            for (uid,) in db.execute(select(EmpresaMembro.usuario_id).where(EmpresaMembro.empresa_id == e.id, EmpresaMembro.papel.in_(("dono", "gerente")))):
                notificar_pessoa(db, uid, "empreendedor", f"{textos[chave_estado][0]}: {e.nome_comercial[:50]}", textos[chave_estado][1],
                                 chave=f"emp:{e.id}:{chave_estado}:{agora():%Y%m%d%H%M}", link="emp")
    return {"ok": True, "status_cadastro": e.status_cadastro, "status_verificacao": e.status_verificacao}


@router.get("/admin/midias")
def admin_midias(status: Literal["pendente", "aprovada", "rejeitada"] = "pendente", limite: int = Query(50, ge=1, le=200),
                 chave=Depends(exigir_escopo("moderacao")), db: Session = Depends(get_db)):
    ms = db.scalars(select(EmpresaMidia).where(EmpresaMidia.status == status, EmpresaMidia.removido_em.is_(None)).order_by(EmpresaMidia.id).limit(limite)).all()
    return [{"id": m.id, "empresa_id": m.empresa_id, "tipo": m.tipo, "largura": m.largura, "altura": m.altura, "alt": m.alt, "arquivo": f"/empreendedor/admin/midias/{m.id}/arquivo"} for m in ms]


@router.get("/admin/midias/{midia_id}/arquivo")
def admin_midia_arquivo(midia_id: IdPositivo, chave=Depends(exigir_escopo("moderacao")), db: Session = Depends(get_db)):
    m = db.get(EmpresaMidia, midia_id)
    dados = armazem.ler_midia(m) if m and m.removido_em is None else None
    if dados is None:
        raise HTTPException(404, "Imagem não encontrada")
    return Response(dados, media_type=m.mime, headers={"Cache-Control": "no-store"})


@router.post("/admin/midias/{midia_id}/moderar")
def admin_moderar(midia_id: IdPositivo, b: S.ModerarMidia, request: Request, chave=Depends(exigir_escopo("moderacao")), db: Session = Depends(get_db)):
    m = db.get(EmpresaMidia, midia_id)
    if m is None or m.removido_em is not None:
        raise HTTPException(404, "Imagem não encontrada")
    m.status = b.status
    db.commit()
    registrar(db, request, ator=chave.nome, escopo="moderacao", detalhe=f"midia {m.id} {b.status}")
    return {"ok": True}


@router.post("/admin/limpeza")
def admin_limpeza(request: Request, chave=Depends(exigir_escopo("admin")), db: Session = Depends(get_db)):
    """Rotina de retenção (rodar uma vez por dia): apaga documentos vencidos e empresas cuja exclusão foi pedida há mais de 30 dias."""
    docs = armazem.limpar_documentos_vencidos(db)
    limite = agora() - timedelta(days=30)
    n = 0
    for e in db.scalars(select(Empresa).where(Empresa.exclusao_solicitada_em.is_not(None), Empresa.exclusao_solicitada_em < limite)).all():
        purgar_empresa(db, e)
        n += 1
    registrar(db, request, ator=chave.nome, escopo="admin", detalhe=f"limpeza docs={docs} empresas={n}")
    return {"documentos_removidos": docs, "empresas_excluidas": n}
