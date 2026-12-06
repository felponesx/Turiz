"""Envio de e-mails transacionais (recuperação de senha, verificação, troca de e-mail, alertas).
Backends: `desligado` (padrão: nada é enviado), `teste` (só testes; guarda na memória, proibido em produção), `smtp` (TLS obrigatório).
O token NUNCA vai para log. Sem backend configurado, os fluxos que dependem de e-mail respondem normalmente, mas o e-mail não chega."""
import logging
import os
import smtplib
from email.message import EmailMessage
from ..seguranca import config

log = logging.getLogger("turiz.conta")
CAIXA_TESTE: list[tuple[str, str, str]] = []

ASSUNTOS = {"recuperar_senha": "Redefinir sua senha no TURIZ", "verificar_email": "Confirme seu e-mail no TURIZ", "trocar_email": "Confirme seu novo e-mail no TURIZ",
            "alerta_login": "Novo acesso à sua conta TURIZ", "alerta_senha": "Sua senha do TURIZ foi alterada",
            "alerta_email": "Pedido de troca do e-mail da sua conta TURIZ", "alerta_mfa": "Verificação em duas etapas alterada no TURIZ",
            "alerta_bloqueio": "Tentativas de acesso à sua conta TURIZ", "alerta_sessoes": "Sessões encerradas na sua conta TURIZ",
            "alerta_admin": "Alerta de segurança do TURIZ (administração)"}
CORPOS = {"recuperar_senha": "Recebemos um pedido para redefinir sua senha. Se foi você, use o código abaixo em até 1 hora. Se não foi, ignore este e-mail.",
          "verificar_email": "Use o código abaixo para confirmar seu e-mail.", "trocar_email": "Use o código abaixo para confirmar este novo e-mail.",
          "alerta_login": "Detectamos um acesso à sua conta de um dispositivo novo. Se não foi você, troque sua senha e encerre as sessões.",
          "alerta_senha": "A senha da sua conta foi alterada. Se não foi você, use \"Esqueci minha senha\" agora e fale com a gente.",
          "alerta_email": "Pediram para trocar o e-mail da sua conta para outro endereço. Se não foi você, troque sua senha agora: a troca só vale depois da confirmação no novo e-mail.",
          "alerta_mfa": "A verificação em duas etapas da sua conta foi ativada ou desativada. Se não foi você, troque sua senha agora.",
          "alerta_bloqueio": "Houve várias tentativas de entrar na sua conta com a senha errada. O acesso foi pausado por alguns minutos. Se não foi você, considere trocar a senha.",
          "alerta_sessoes": "Todas as sessões da sua conta foram encerradas. Se não foi você, troque sua senha agora.",
          "alerta_admin": "Há um alerta de segurança novo no painel do TURIZ. Entre com verificação em duas etapas para ver os detalhes."}


def enviar(tipo: str, destino: str, token: str = "") -> bool:
    backend = os.getenv("TURIZ_EMAIL_BACKEND", "desligado")
    if backend == "teste":
        if config.producao():
            raise RuntimeError("backend de e-mail 'teste' é proibido em produção")
        CAIXA_TESTE.append((tipo, destino, token))
        return True
    if backend == "smtp":
        try:
            msg = EmailMessage()
            msg["Subject"], msg["From"], msg["To"] = ASSUNTOS.get(tipo, "TURIZ"), os.environ["TURIZ_SMTP_DE"], destino
            msg.set_content(f"{CORPOS.get(tipo, '')}\n\n{token}\n\nTURIZ" if token else f"{CORPOS.get(tipo, '')}\n\nTURIZ")
            with smtplib.SMTP(os.environ["TURIZ_SMTP_HOST"], int(os.getenv("TURIZ_SMTP_PORTA", "587")), timeout=15) as s:
                s.starttls()
                s.login(os.environ["TURIZ_SMTP_USUARIO"], os.environ["TURIZ_SMTP_SENHA"])
                s.send_message(msg)
            return True
        except Exception as exc:                   # falha de envio não pode derrubar nem revelar nada ao cliente
            log.error("falha ao enviar e-mail tipo=%s: %s", tipo, type(exc).__name__)
            return False
    log.info("e-mail tipo=%s não enviado: backend desligado", tipo)
    return False
