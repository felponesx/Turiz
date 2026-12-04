"""Armazenamento de imagens do painel e de documentos de verificação.

Imagens: validadas pelos bytes e REENCODADAS (sem EXIF/GPS), nome gerado pelo servidor, caminho confinado, cota por empresa
(app/seguranca/uploads.py). Documentos: PDF ou imagem validados, CIFRADOS (Fernet) antes de ir para o disco e apagados depois da decisão.
Os dois ficam fora do banco e fora do repositório (TURIZ_UPLOADS_DIR e TURIZ_DOCS_DIR)."""
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..conta import cripto
from ..seguranca import uploads
from .modelos import Empresa, EmpresaDocumento, EmpresaMidia, agora

TIPOS_MIDIA = ("logo", "capa", "galeria", "item", "publicacao")
TIPOS_DOCUMENTO = ("cartao_cnpj", "contrato_social", "comprovante_endereco", "documento_responsavel", "alvara", "autorizacao", "outro")
RETENCAO_DOCUMENTO = timedelta(days=30)             # depois da decisão, o arquivo é apagado em até 30 dias
MAX_DOCUMENTOS_ATIVOS = 10


def base_midia() -> Path:
    return Path(os.getenv("TURIZ_UPLOADS_DIR", "uploads/empreendedor"))


def base_docs() -> Path:
    return Path(os.getenv("TURIZ_DOCS_DIR", "uploads/verificacao"))


def salvar_imagem(db: Session, empresa: Empresa, usuario_id: int, tipo: str, dados: bytes, alt: str = "") -> EmpresaMidia:
    if tipo not in TIPOS_MIDIA:
        raise uploads.UploadInvalido("Tipo de imagem inválido")
    arq = uploads.validar_imagem(dados)
    chave = uploads.guardar(base_midia(), empresa.id, arq)           # cota por empresa
    # empresa verificada publica direto; as demais passam pela moderação de imagens (mesma regra das imagens de lugares)
    status = "aprovada" if empresa.status_verificacao == "verificada" else "pendente"
    m = EmpresaMidia(empresa_id=empresa.id, tipo=tipo, arquivo_chave=chave, mime=arq.mime, largura=arq.largura, altura=arq.altura,
                     tamanho=len(arq.dados), alt=alt[:200], status=status, enviado_por=usuario_id)
    db.add(m)
    db.commit()
    return m


def ler_midia(m: EmpresaMidia) -> bytes | None:
    try:
        return uploads.caminho_confinado(base_midia(), m.arquivo_chave).read_bytes()
    except (uploads.UploadInvalido, OSError):
        return None


def apagar_arquivo(base: Path, chave: str) -> None:
    try:
        uploads.caminho_confinado(base, chave).unlink(missing_ok=True)
    except (uploads.UploadInvalido, OSError):
        pass


def salvar_documento(db: Session, empresa: Empresa, usuario_id: int, tipo: str, dados: bytes) -> EmpresaDocumento:
    if tipo not in TIPOS_DOCUMENTO:
        raise uploads.UploadInvalido("Tipo de documento inválido")
    ativos = db.scalars(select(EmpresaDocumento.id).where(EmpresaDocumento.empresa_id == empresa.id, EmpresaDocumento.removido_em.is_(None))).all()
    if len(ativos) >= MAX_DOCUMENTOS_ATIVOS:
        raise uploads.UploadInvalido("Limite de documentos atingido")
    if dados.startswith(b"%PDF-"):
        arq = uploads.validar_pdf(dados)
    else:
        arq = uploads.validar_imagem(dados)
    nome = secrets.token_hex(16) + ".enc"
    destino = uploads.caminho_confinado(base_docs(), str(empresa.id), nome)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(cripto.cifrar_bytes(arq.dados))
    d = EmpresaDocumento(empresa_id=empresa.id, tipo=tipo, arquivo_chave=f"{empresa.id}/{nome}", mime=arq.mime, tamanho=len(arq.dados), enviado_por=usuario_id)
    db.add(d)
    db.commit()
    return d


def ler_documento(d: EmpresaDocumento) -> bytes | None:
    if d.removido_em is not None:
        return None
    try:
        bruto = uploads.caminho_confinado(base_docs(), d.arquivo_chave).read_bytes()
    except (uploads.UploadInvalido, OSError):
        return None
    return cripto.decifrar_bytes(bruto)


def remover_documento(db: Session, d: EmpresaDocumento) -> None:
    apagar_arquivo(base_docs(), d.arquivo_chave)
    d.removido_em = agora()
    db.commit()


def agendar_remocao_documentos(db: Session, empresa_id: int, quando: datetime | None = None) -> None:
    """Depois da decisão (aprovada, recusada ou pedido de atualização), marca os documentos para apagar em até 30 dias."""
    limite = (quando or agora()) + RETENCAO_DOCUMENTO
    for d in db.scalars(select(EmpresaDocumento).where(EmpresaDocumento.empresa_id == empresa_id, EmpresaDocumento.removido_em.is_(None), EmpresaDocumento.remover_em.is_(None))):
        d.remover_em = limite
    db.commit()


def limpar_documentos_vencidos(db: Session, agora_: datetime | None = None) -> int:
    """Rodar periodicamente (junto de app/seguranca/retencao.py). Apaga o arquivo cifrado e marca como removido."""
    agora_ = agora_ or datetime.now(timezone.utc)
    n = 0
    for d in db.scalars(select(EmpresaDocumento).where(EmpresaDocumento.removido_em.is_(None), EmpresaDocumento.remover_em.is_not(None), EmpresaDocumento.remover_em < agora_)):
        remover_documento(db, d)
        n += 1
    return n
