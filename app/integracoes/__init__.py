"""Integrações com APIs externas. Importar o pacote registra todos os provedores em `base.PROVEDORES` (status em GET /admin/integracoes)."""
from . import base, brasil, contexto, conteudo, geo, ia, notificacoes, qualidade, transporte  # noqa: F401
from .base import provedor

# provedores usados fora deste pacote (aparecem no mesmo painel de status)
SEATGEEK = provedor(id="seatgeek", nome="SeatGeek", categoria="eventos", faz="Fonte de eventos (shows, esportes, teatro) com preço",
                    variaveis=("SEATGEEK_CLIENT_ID",), obter_em="https://seatgeek.com/account/develop",
                    observacao="Conector em app/eventos/conectores/seatgeek.py; o secret vai no GitHub Actions (workflow Coleta de eventos).")
TICKETMASTER = provedor(id="ticketmaster", nome="Ticketmaster", categoria="eventos", faz="Fonte de eventos (Discovery API v2)",
                        variaveis=("TICKETMASTER_API_KEY",), obter_em="https://developer-acct.ticketmaster.com/user/register",
                        observacao="Já integrado antes; listado aqui para o status ficar num lugar só.")
SENDGRID = provedor(id="sendgrid", nome="SendGrid", categoria="notificacoes", faz="E-mails de conta (recuperar senha, confirmar e-mail)",
                    variaveis=("SENDGRID_API_KEY", "TURIZ_EMAIL_DE"), obter_em="https://signup.sendgrid.com/",
                    observacao="Ative com TURIZ_EMAIL_BACKEND=sendgrid; TURIZ_EMAIL_DE precisa ser um remetente verificado no SendGrid.")
