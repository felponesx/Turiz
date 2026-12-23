"""Regras compartilhadas do painel: períodos, serialização (o que cada público pode ver), histórico, notificações e visibilidade pública.

O que NUNCA sai daqui: cnpj_hash, pessoa_hash, visitante_hash, caminhos de arquivo, documentos de verificação."""
from datetime import date, datetime, time, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .modelos import (AnaliticoEvento, CupomResgate, Empresa, EmpresaCampanha, EmpresaCupom, EmpresaHistorico, EmpresaItem, EmpresaMidia,
                      EmpresaNotificacao, EmpresaPublicacao, agora)

BR = timezone(timedelta(hours=-3))          # Brasil não tem horário de verão desde 2019; dia de São Paulo é UTC-3 o ano todo
PERIODOS = ("hoje", "7d", "30d", "90d", "mes", "mes_anterior", "personalizado")


def utc(d: datetime | None) -> datetime | None:
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def iso(d: datetime | date | None) -> str | None:
    if d is None:
        return None
    return utc(d).isoformat() if isinstance(d, datetime) else d.isoformat()


def hoje_br() -> date:
    return datetime.now(BR).date()


class PeriodoInvalido(ValueError):
    pass


def periodo(nome: str, de: date | None = None, ate: date | None = None) -> tuple[date, date]:
    """(início, fim) inclusivos, em dias de São Paulo."""
    h = hoje_br()
    if nome == "hoje":
        return h, h
    if nome in ("7d", "30d", "90d"):
        n = int(nome[:-1])
        return h - timedelta(days=n - 1), h
    if nome == "mes":
        return h.replace(day=1), h
    if nome == "mes_anterior":
        fim = h.replace(day=1) - timedelta(days=1)
        return fim.replace(day=1), fim
    if nome == "personalizado":
        if de is None or ate is None or de > ate:
            raise PeriodoInvalido("Informe um período válido")
        if (ate - de).days > 365:
            raise PeriodoInvalido("O período máximo é de 1 ano")
        return de, min(ate, h)
    raise PeriodoInvalido("Período inválido")


def periodo_anterior(inicio: date, fim: date) -> tuple[date, date]:
    n = (fim - inicio).days + 1
    return inicio - timedelta(days=n), inicio - timedelta(days=1)


def variacao_pct(atual: float, anterior: float, minimo: float = 5) -> float | None:
    """None quando a base é pequena demais para a comparação significar alguma coisa (evita '+400%' sobre 1 visita)."""
    if anterior < minimo:
        return None
    return round((atual - anterior) * 100 / anterior, 1)


# ------------------------------------------------------------------ visibilidade e mídia
def empresa_publica(e: Empresa) -> bool:
    """O perfil só aparece para o público quando o cadastro foi aprovado, a empresa não está pausada e não pediu exclusão."""
    return e.status_cadastro == "aprovado" and not e.pausada and e.exclusao_solicitada_em is None


def midia_url(mid: int) -> str:
    return f"/empreendedor/midia/{mid}"


def midia_dict(m: EmpresaMidia) -> dict:
    return {"id": m.id, "url": midia_url(m.id), "tipo": m.tipo, "status": m.status, "largura": m.largura, "altura": m.altura, "alt": m.alt}


def _midias_por_id(db: Session, empresa_id: int, ids: list, so_aprovadas: bool) -> list[dict]:
    ids = [i for i in (ids or []) if isinstance(i, int)]
    if not ids:
        return []
    q = select(EmpresaMidia).where(EmpresaMidia.empresa_id == empresa_id, EmpresaMidia.id.in_(ids), EmpresaMidia.removido_em.is_(None))
    if so_aprovadas:
        q = q.where(EmpresaMidia.status == "aprovada")
    por_id = {m.id: m for m in db.scalars(q)}
    return [midia_dict(por_id[i]) for i in ids if i in por_id]


# ------------------------------------------------------------------ cadastro
def pendencias_cadastro(e: Empresa) -> list[dict]:
    """O que falta para enviar o cadastro para análise. Cada item aponta o campo, para a tela levar a pessoa até ele."""
    falta = []
    def pede(campo, ok, msg):
        if not ok:
            falta.append({"campo": campo, "mensagem": msg})
    pede("nome_comercial", len((e.nome_comercial or "").strip()) >= 2, "Informe o nome comercial")
    pede("categoria", bool(e.categoria), "Escolha a categoria")
    pede("descricao", len((e.descricao or "").strip()) >= 20, "Escreva uma descrição de pelo menos 20 caracteres")
    pede("identificacao", bool(e.cnpj_hash) or len((e.identificacao_alternativa or "").strip()) >= 5, "Informe o CNPJ ou outra identificação da empresa")
    pede("endereco", bool((e.endereco or "").strip()) and bool((e.bairro or "").strip()) and bool((e.cidade or "").strip()) and len(e.estado or "") == 2,
         "Preencha endereço, bairro, cidade e estado")
    pede("contato", any([e.telefone, e.whatsapp, e.instagram, e.site]), "Informe ao menos um contato (telefone, WhatsApp, Instagram ou site)")
    pede("horarios", any(e.horarios.values()) if isinstance(e.horarios, dict) else False, "Informe os horários de funcionamento")
    pede("logo", e.logo_midia_id is not None, "Envie o logotipo")
    return falta


def empresa_dict(db: Session, e: Empresa, papel: str) -> dict:
    """Visão do PROPRIETÁRIO (inclui rascunhos e mídia pendente). Nunca inclui cnpj_hash."""
    todas = [i for i in [e.logo_midia_id, e.capa_midia_id, *(e.galeria or [])] if isinstance(i, int)]
    midias = {m["id"]: m for m in _midias_por_id(db, e.id, todas, False)}
    lugar = None
    if e.lugar_id:
        from ..models import Lugar
        l = db.get(Lugar, e.lugar_id)
        if l:
            lugar = {"id": l.id, "nome": l.nome, "bairro": l.bairro, "endereco": l.endereco}
    return {
        "id": e.id, "papel": papel, "nome_comercial": e.nome_comercial, "razao_social": e.razao_social, "tem_cnpj": bool(e.cnpj_hash),
        "identificacao_alternativa": e.identificacao_alternativa, "categoria": e.categoria, "subcategoria": e.subcategoria, "descricao": e.descricao,
        "logo": midias.get(e.logo_midia_id), "capa": midias.get(e.capa_midia_id), "galeria": [midias[i] for i in (e.galeria or []) if i in midias],
        "endereco": e.endereco, "bairro": e.bairro, "cidade": e.cidade, "estado": e.estado, "cep": e.cep, "lat": e.lat, "lon": e.lon,
        "telefone": e.telefone, "whatsapp": e.whatsapp, "instagram": e.instagram, "site": e.site, "horarios": e.horarios or {},
        "faixa_preco": e.faixa_preco, "pagamentos": e.pagamentos or [], "caracteristicas": e.caracteristicas or [], "acessibilidade": e.acessibilidade or [],
        "atendimento": e.atendimento or [], "informacoes_adicionais": e.informacoes_adicionais, "lugar": lugar,
        "status_cadastro": e.status_cadastro, "motivo_decisao": e.motivo_decisao, "status_verificacao": e.status_verificacao,
        "selo_verificada": e.status_verificacao == "verificada", "pausada": e.pausada, "exclusao_solicitada_em": iso(e.exclusao_solicitada_em),
        "publica": empresa_publica(e), "pendencias": pendencias_cadastro(e), "preferencias": e.preferencias or {},
        "criado_em": iso(e.criado_em), "atualizado_em": iso(e.atualizado_em),
    }


def resumo_empresa(e: Empresa, papel: str) -> dict:
    """Linha da lista 'minhas empresas' (e do seletor de empresa)."""
    return {"id": e.id, "nome_comercial": e.nome_comercial, "categoria": e.categoria, "bairro": e.bairro, "papel": papel,
            "status_cadastro": e.status_cadastro, "status_verificacao": e.status_verificacao, "pausada": e.pausada,
            "exclusao_solicitada_em": iso(e.exclusao_solicitada_em), "publica": empresa_publica(e), "logo_id": e.logo_midia_id}


def perfil_publico(db: Session, e: Empresa) -> dict:
    """O que qualquer pessoa vê. Só mídia aprovada; sem razão social, CNPJ, documentos, preferências ou dados internos."""
    ids = [i for i in [e.logo_midia_id, e.capa_midia_id, *(e.galeria or [])] if isinstance(i, int)]
    midias = {m["id"]: m for m in _midias_por_id(db, e.id, ids, True)}
    return {
        "id": e.id, "lugar_ref": str(e.lugar_id) if e.lugar_id else None, "nome_comercial": e.nome_comercial, "categoria": e.categoria,
        "subcategoria": e.subcategoria, "descricao": e.descricao, "logo": midias.get(e.logo_midia_id), "capa": midias.get(e.capa_midia_id),
        "galeria": [midias[i] for i in (e.galeria or []) if i in midias], "endereco": e.endereco, "bairro": e.bairro, "cidade": e.cidade,
        "estado": e.estado, "cep": e.cep, "lat": e.lat, "lon": e.lon, "telefone": e.telefone, "whatsapp": e.whatsapp, "instagram": e.instagram,
        "site": e.site, "horarios": e.horarios or {}, "faixa_preco": e.faixa_preco, "pagamentos": e.pagamentos or [],
        "caracteristicas": e.caracteristicas or [], "acessibilidade": e.acessibilidade or [], "atendimento": e.atendimento or [],
        "informacoes_adicionais": e.informacoes_adicionais, "verificada": e.status_verificacao == "verificada",
    }


# ------------------------------------------------------------------ itens, publicações, cupons, campanhas
def item_dict(db: Session, i: EmpresaItem, publico: bool = False) -> dict:
    d = {"id": i.id, "tipo": i.tipo, "categoria_id": i.categoria_id, "nome": i.nome, "descricao": i.descricao,
         "categoria_gastronomica": i.categoria_gastronomica, "ingredientes": i.ingredientes or [], "preco_centavos": i.preco_centavos,
         "preco_promocional_centavos": i.preco_promocional_centavos, "disponivel": i.disponivel, "horario_disponibilidade": i.horario_disponibilidade or {},
         "caracteristicas": i.caracteristicas or [], "opcoes_adicionais": i.opcoes_adicionais or [], "info_alimentar": i.info_alimentar or [],
         "destaque": i.destaque, "status": i.status, "midias": _midias_por_id(db, i.empresa_id, i.midia_ids, publico),
         "info_alimentar_declarada_pelo_estabelecimento": True}
    if not publico:
        d.update(criado_em=iso(i.criado_em), atualizado_em=iso(i.atualizado_em))
    return d


def publicacao_dict(db: Session, p: EmpresaPublicacao, publico: bool = False) -> dict:
    d = {"id": p.id, "tipo": p.tipo, "titulo": p.titulo, "texto": p.texto, "midias": _midias_por_id(db, p.empresa_id, p.midia_ids, publico),
         "video_url": p.video_url, "item_id": p.item_id, "cupom_id": p.cupom_id, "status": p.status, "programada_para": iso(p.programada_para),
         "publicada_em": iso(p.publicada_em)}
    if not publico:
        d.update(criado_em=iso(p.criado_em), atualizado_em=iso(p.atualizado_em))
    return d


def materializar_programadas(db: Session, empresa_id: int | None = None) -> int:
    """Publicações programadas viram publicadas quando chega a hora. Avaliado na leitura (não há processo agendado no servidor)."""
    q = select(EmpresaPublicacao).where(EmpresaPublicacao.status == "programada", EmpresaPublicacao.programada_para <= agora(), EmpresaPublicacao.excluido_em.is_(None))
    if empresa_id:
        q = q.where(EmpresaPublicacao.empresa_id == empresa_id)
    n = 0
    for p in db.scalars(q):
        p.status, p.publicada_em = "publicada", p.programada_para
        n += 1
        notificar(db, p.empresa_id, "publicacoes", "publicacao_publicada", "Publicação no ar", f"“{p.titulo or p.tipo}” foi publicada.", f"pub:{p.id}", commit=False)
    if n:
        db.commit()
    return n


def total_resgates(db: Session, cupom_id: int) -> int:
    return db.scalar(select(func.count(CupomResgate.id)).where(CupomResgate.cupom_id == cupom_id, CupomResgate.estado != "cancelado")) or 0


def cupom_estado(db: Session, c: EmpresaCupom) -> str:
    """Estado efetivo (o salvo pode estar 'ativo' mas já vencido ou esgotado)."""
    if c.status != "ativo":
        return c.status
    n, t = agora(), None
    if c.fim and utc(c.fim) < n:
        return "expirado"
    if c.inicio and utc(c.inicio) > n:
        return "agendado"
    if c.quantidade_total is not None and total_resgates(db, c.id) >= c.quantidade_total:
        return "esgotado"
    return "ativo"


def cupom_dict(db: Session, c: EmpresaCupom, publico: bool = False) -> dict:
    d = {"id": c.id, "nome": c.nome, "codigo": c.codigo, "descricao": c.descricao, "tipo_desconto": c.tipo_desconto, "valor_percentual": c.valor_percentual,
         "valor_fixo_centavos": c.valor_fixo_centavos, "item_id": c.item_id, "inicio": iso(c.inicio), "fim": iso(c.fim), "condicoes": c.condicoes,
         "valor_minimo_centavos": c.valor_minimo_centavos, "estado": cupom_estado(db, c)}
    if not publico:
        d.update(status=c.status, quantidade_total=c.quantidade_total, limite_por_pessoa=c.limite_por_pessoa, criado_em=iso(c.criado_em))
    return d


def campanha_dict(db: Session, c: EmpresaCampanha) -> dict:
    return {"id": c.id, "nome": c.nome, "objetivo": c.objetivo, "item_id": c.item_id, "titulo": c.titulo, "texto": c.texto,
            "midias": _midias_por_id(db, c.empresa_id, c.midia_ids, False), "inicio": iso(c.inicio), "fim": iso(c.fim),
            "orcamento_centavos": c.orcamento_centavos, "status": c.status, "criado_em": iso(c.criado_em), "atualizado_em": iso(c.atualizado_em)}


# ------------------------------------------------------------------ histórico e notificações
def registrar_hist(db: Session, empresa_id: int, usuario_id: int | None, acao: str, entidade: str = "", entidade_id: int | None = None,
                   campos: list[str] | None = None, commit: bool = True) -> None:
    """Guarda quem fez o quê. Só os NOMES dos campos mudados: os valores podem ser sensíveis (CNPJ, telefone)."""
    db.add(EmpresaHistorico(empresa_id=empresa_id, usuario_id=usuario_id, acao=acao[:40], entidade=entidade[:30], entidade_id=entidade_id, campos=sorted(campos or [])[:40]))
    if commit:
        db.commit()


CATEGORIAS_NOTIF = {"cadastro": "Cadastro e verificação", "cupons": "Cupons", "desempenho": "Desempenho e picos de acesso", "publicacoes": "Publicações"}


def notificacao_ligada(e: Empresa, categoria: str) -> bool:
    return bool((e.preferencias or {}).get("notificacoes", {}).get(categoria, True))


def notificar(db: Session, empresa_id: int, categoria: str, tipo: str, titulo: str, corpo: str, chave: str, commit: bool = True) -> bool:
    """Cria uma notificação a partir de um fato real. `chave` impede repetir a mesma (ex.: 'cupom_fim:12')."""
    e = db.get(Empresa, empresa_id)
    if e is None or not notificacao_ligada(e, categoria):
        return False
    try:
        with db.begin_nested():
            db.add(EmpresaNotificacao(empresa_id=empresa_id, tipo=tipo[:30], titulo=titulo[:160], corpo=corpo[:400], chave_unica=chave[:120]))
        if commit:
            db.commit()
        return True
    except IntegrityError:
        return False


def gerar_notificacoes_de_estado(db: Session, e: Empresa) -> None:
    """Notificações que dependem do passar do tempo, calculadas na leitura a partir de dados reais."""
    materializar_programadas(db, e.id)
    limite = agora() + timedelta(hours=48)
    for c in db.scalars(select(EmpresaCupom).where(EmpresaCupom.empresa_id == e.id, EmpresaCupom.status == "ativo", EmpresaCupom.excluido_em.is_(None),
                                                    EmpresaCupom.fim.is_not(None), EmpresaCupom.fim > agora(), EmpresaCupom.fim <= limite)):
        notificar(db, e.id, "cupons", "cupom_expirando", "Cupom perto de acabar", f"“{c.nome}” termina em menos de 48 horas.", f"cupom_fim:{c.id}", commit=False)
    # pico de acesso: o dia de ontem teve pelo menos o dobro da média dos 7 dias anteriores (e ao menos 20 visualizações)
    ontem = hoje_br() - timedelta(days=1)
    def n_perfil(ini, fim):
        return db.scalar(select(func.count(AnaliticoEvento.id)).where(AnaliticoEvento.empresa_id == e.id, AnaliticoEvento.tipo == "perfil_view",
                                                                      AnaliticoEvento.dia >= ini, AnaliticoEvento.dia <= fim)) or 0
    v_ontem = n_perfil(ontem, ontem)
    media = n_perfil(ontem - timedelta(days=7), ontem - timedelta(days=1)) / 7
    if v_ontem >= 20 and media > 0 and v_ontem >= 2 * media:
        notificar(db, e.id, "desempenho", "pico_acesso", "Pico de visualizações do perfil", f"Ontem o perfil teve {v_ontem} visualizações, bem acima da média da semana.",
                  f"pico:{ontem.isoformat()}", commit=False)
    db.commit()


def purgar_empresa(db: Session, e: Empresa) -> None:
    """Exclusão definitiva (30 dias depois do pedido): apaga tudo da empresa, inclusive arquivos. Eventos analíticos já são anônimos e ficam só
    como agregado do mercado (sem empresa_id)."""
    from . import midia as _m
    from .modelos import EmpresaCategoriaItem, EmpresaConvite, EmpresaDocumento, EmpresaMembro, EmpresaVerificacao
    for m in db.scalars(select(EmpresaMidia).where(EmpresaMidia.empresa_id == e.id)):
        _m.apagar_arquivo(_m.base_midia(), m.arquivo_chave)
    for d in db.scalars(select(EmpresaDocumento).where(EmpresaDocumento.empresa_id == e.id)):
        _m.apagar_arquivo(_m.base_docs(), d.arquivo_chave)
    db.query(AnaliticoEvento).filter(AnaliticoEvento.empresa_id == e.id).update({AnaliticoEvento.empresa_id: None, AnaliticoEvento.ref_id: None})
    for modelo in (CupomResgate, EmpresaNotificacao, EmpresaHistorico, EmpresaPublicacao, EmpresaCampanha, EmpresaCupom, EmpresaItem, EmpresaCategoriaItem,
                   EmpresaMidia, EmpresaDocumento, EmpresaVerificacao, EmpresaConvite, EmpresaMembro):
        db.query(modelo).filter(modelo.empresa_id == e.id).delete(synchronize_session=False)
    db.delete(e)
    db.commit()
