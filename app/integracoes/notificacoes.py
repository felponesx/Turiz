"""Notificações push (OneSignal) e alertas de eventos novos.

O app (PWA/Android) inscreve o aparelho no OneSignal e marca tags como `categoria_musica=1` ou `bairro=Pinheiros`;
aqui só enviamos. Nenhum dado pessoal sai do Turiz: o OneSignal recebe só o texto do aviso e o filtro por tag."""
import os
import re
from .base import Indisponivel, chave, provedor, requisitar

ONESIGNAL = provedor(id="onesignal", nome="OneSignal", categoria="notificacoes", faz="Push no app/PWA (alertas de eventos novos)",
                     variaveis=("ONESIGNAL_APP_ID", "ONESIGNAL_API_KEY"), obter_em="https://dashboard.onesignal.com/signup",
                     observacao="ONESIGNAL_API_KEY = REST API Key do app (Settings → Keys & IDs). O front também precisa do SDK com o App ID.")
_TAG = re.compile(r"^[a-z0-9_]{1,40}$")


def enviar(titulo: str, mensagem: str, url: str = "", tags: dict | None = None, segmento: str = "Total Subscriptions") -> dict:
    app_id, k = chave(ONESIGNAL, "ONESIGNAL_APP_ID"), chave(ONESIGNAL, "ONESIGNAL_API_KEY")
    corpo = {"app_id": app_id, "headings": {"en": titulo[:60], "pt": titulo[:60]}, "contents": {"en": mensagem[:180], "pt": mensagem[:180]}}
    if url:
        if not url.startswith("https://"):
            raise ValueError("url precisa ser https")
        corpo["url"] = url
    if tags:
        filtros = []
        for i, (kk, v) in enumerate(tags.items()):
            if not _TAG.match(kk):
                raise ValueError("nome de tag inválido")
            if i:
                filtros.append({"operator": "AND"})
            filtros.append({"field": "tag", "key": kk, "relation": "=", "value": str(v)[:60]})
        corpo["filters"] = filtros
    else:
        corpo["included_segments"] = [segmento]
    r = requisitar(ONESIGNAL, "POST", "https://api.onesignal.com/notifications",
                   headers={"Authorization": f"Key {k}", "Content-Type": "application/json"}, json_corpo=corpo, segredos=(k, app_id))
    if r.get("errors") and not r.get("id"):
        raise Indisponivel("OneSignal: envio recusado")
    return {"id": r.get("id", ""), "enviado": bool(r.get("id"))}


def alertar_eventos_novos(eventos: list[dict], base_url: str = "") -> list[dict]:
    """Um aviso por categoria com eventos novos, só para quem segue a categoria (tag categoria_<slug>=1)."""
    por_cat: dict[str, list] = {}
    for e in eventos:
        for c in e.get("categorias") or [e.get("categoria") or ""]:
            slug = c.get("slug") if isinstance(c, dict) else c
            if slug:
                por_cat.setdefault(slug, []).append(e)
    enviados = []
    for slug, evs in sorted(por_cat.items()):
        tag = f"categoria_{re.sub(r'[^a-z0-9_]', '_', slug.lower())}"[:40]
        n = len(evs)
        titulo = "Novidade no Turiz" if n == 1 else f"{n} eventos novos no Turiz"
        msg = evs[0].get("titulo", "") if n == 1 else f"{evs[0].get('titulo', '')} e mais {n - 1}"
        url = f"{base_url.rstrip('/')}/#evento-{evs[0].get('id')}" if base_url.startswith("https://") and n == 1 else (base_url if base_url.startswith("https://") else "")
        enviados.append({"categoria": slug, "eventos": n, **enviar(titulo, msg, url, {tag: "1"})})
    return enviados


def configurado() -> bool:
    return bool(os.getenv("ONESIGNAL_APP_ID") and os.getenv("ONESIGNAL_API_KEY"))
