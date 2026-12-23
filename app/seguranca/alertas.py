"""Monitor de segurança: lê a trilha de auditoria recente, aplica regras simples e avisa os administradores (central de notificações e e-mail).

Rode periodicamente (a cada 10–15 min, no agendador do provedor):  python -m app.seguranca.alertas
Também disponível em GET /admin/seguranca/alertas (chave `admin`), que só mostra, sem notificar.

Regras pensadas para pouco ruído: limiares altos, uma notificação por regra/origem a cada hora (deduplicação), texto sem e-mail, IP ou dado pessoal
(só o identificador pseudonimizado). Nada aqui bloqueia ninguém: o bloqueio temporário é dos limitadores; aqui só se observa e avisa."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from .auditoria import linha_integra
from .modelos import Auditoria

JANELA = timedelta(minutes=15)
LIM_FALHAS_IP = 20              # falhas de login vindas do mesmo identificador de IP
LIM_CONTAS_IP = 8               # contas DIFERENTES com falha a partir do mesmo identificador de IP (indício de credential stuffing)
LIM_CHAVE_NEGADA = 10           # chaves de API recusadas
LIM_ACESSO_TERCEIROS = 5        # tentativas de abrir empresa de outra pessoa (mesmo usuário)
LIM_UPLOAD_RECUSADO = 10        # uploads recusados (mesmo usuário)
LIM_NOTA_DUPLICADA = 5          # notas fiscais repetidas (mesmo usuário)
LIM_DOCUMENTOS = 40             # documentos de verificação abertos pela mesma chave


@dataclass
class Alerta:
    regra: str
    origem: str
    titulo: str
    corpo: str
    severidade: str             # alta | media

    def chave(self, agora: datetime) -> str:
        return f"alerta:{self.regra}:{self.origem}:{agora:%Y%m%d%H}"


def avaliar(db: Session, agora: datetime | None = None, janela: timedelta = JANELA) -> list[Alerta]:
    agora = agora or datetime.now(timezone.utc)
    linhas = db.scalars(select(Auditoria).where(Auditoria.quando >= agora - janela).order_by(Auditoria.id)).all()
    alertas: list[Alerta] = []
    falhas_ip, contas_ip = Counter(), defaultdict(set)
    chave_negada, terceiros, uploads, duplicadas, docs = Counter(), Counter(), Counter(), Counter(), Counter()
    adulteradas = 0
    for l in linhas:
        d = l.detalhe or ""
        if l.assinatura and not linha_integra(l):
            adulteradas += 1
        if d.startswith("login ") and l.resultado == "falha":
            falhas_ip[l.ip_hash] += 1
            contas_ip[l.ip_hash].add(l.ator)
        elif l.resultado == "negado" and l.escopo in ("admin", "moderacao", "ingest"):
            chave_negada[l.ip_hash] += 1
        elif d.startswith("acesso_outra_empresa"):
            terceiros[l.ator] += 1
        elif d.startswith("upload_recusado"):
            uploads[l.ator] += 1
        elif d == "nota_duplicada":
            duplicadas[l.ator] += 1
        elif d.startswith("documento_visualizado"):
            docs[l.ator] += 1
    for ip, n in falhas_ip.items():
        if n >= LIM_FALHAS_IP:
            alertas.append(Alerta("login_falhas", ip or "?", "Muitas falhas de login", f"{n} falhas em {int(janela.total_seconds() // 60)} min a partir da mesma origem ({ip or 'sem IP'}).", "alta"))
    for ip, contas in contas_ip.items():
        if len(contas) >= LIM_CONTAS_IP:
            alertas.append(Alerta("credential_stuffing", ip or "?", "Possível teste de senhas vazadas", f"{len(contas)} contas diferentes com falha a partir da mesma origem ({ip or 'sem IP'}).", "alta"))
    for ip, n in chave_negada.items():
        if n >= LIM_CHAVE_NEGADA:
            alertas.append(Alerta("chave_negada", ip or "?", "Tentativas de acesso administrativo recusadas", f"{n} chaves de API inválidas a partir da mesma origem ({ip or 'sem IP'}).", "alta"))
    for ator, n in terceiros.items():
        if n >= LIM_ACESSO_TERCEIROS:
            alertas.append(Alerta("acesso_terceiros", ator, "Tentativas de acessar empresas de outras pessoas", f"{ator}: {n} tentativas recusadas.", "alta"))
    for ator, n in uploads.items():
        if n >= LIM_UPLOAD_RECUSADO:
            alertas.append(Alerta("upload_recusado", ator, "Muitos arquivos recusados", f"{ator}: {n} uploads recusados (formato, tamanho ou conteúdo).", "media"))
    for ator, n in duplicadas.items():
        if n >= LIM_NOTA_DUPLICADA:
            alertas.append(Alerta("nota_duplicada", ator, "Notas fiscais repetidas", f"{ator}: {n} notas já usadas enviadas de novo.", "media"))
    for ator, n in docs.items():
        if n >= LIM_DOCUMENTOS:
            alertas.append(Alerta("documentos_em_massa", ator, "Volume alto de documentos abertos", f"Chave {ator}: {n} documentos de verificação abertos.", "alta"))
    if adulteradas:
        alertas.append(Alerta("auditoria_adulterada", "trilha", "Registro de auditoria alterado", f"{adulteradas} linha(s) da trilha não conferem com a assinatura.", "alta"))
    return alertas


def executar(db: Session, agora: datetime | None = None) -> list[Alerta]:
    """Avalia e avisa os administradores (deduplicado por hora). Também escreve no log do servidor."""
    import logging
    from ..notificacoes.servico import notificar_admins
    agora = agora or datetime.now(timezone.utc)
    log = logging.getLogger("turiz.seguranca")
    alertas = avaliar(db, agora)
    for a in alertas:
        log.warning("ALERTA %s [%s] %s", a.regra, a.severidade, a.corpo)
        notificar_admins(db, a.titulo, a.corpo, a.chave(agora))
    return alertas


def verificar_integridade(db: Session, desde: datetime | None = None, limite: int = 50_000) -> list[int]:
    """Ids de linhas da trilha cuja assinatura não confere (linhas antigas, sem assinatura, são ignoradas)."""
    q = select(Auditoria).where(Auditoria.assinatura != "")
    if desde:
        q = q.where(Auditoria.quando >= desde)
    return [l.id for l in db.scalars(q.order_by(Auditoria.id.desc()).limit(limite)) if not linha_integra(l)]


if __name__ == "__main__":
    from ..db import SessionLocal
    from ..migrar import upgrade_head
    upgrade_head()
    with SessionLocal() as db:
        for a in executar(db):
            print(f"[{a.severidade}] {a.titulo}: {a.corpo}")
