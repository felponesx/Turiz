"""Limpeza de URLs antes de gravar nos arquivos versionados (repositório público).

Algumas imagens vêm com credenciais na query (ex.: token= do Firebase Storage de um estabelecimento).
Essas credenciais não podem ir para o Git. O download continua usando a URL original; só o que é
gravado em data/*.json passa por limpar_url.
"""
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

PARAMETROS_SENSIVEIS = {
    "token", "access_token", "key", "api_key", "apikey", "sig", "signature", "authorization",
    "x-goog-signature", "x-goog-credential", "x-amz-signature", "x-amz-credential", "x-amz-security-token",
}


def limpar_url(url: str) -> str:
    """Remove da query string os parâmetros que carregam credenciais. Mantém o resto."""
    if not url:
        return url
    p = urlsplit(url)
    if not p.query:
        return url
    mantidos = [
        (k, v)
        for k, v in parse_qsl(p.query, keep_blank_values=True)
        if k.lower() not in PARAMETROS_SENSIVEIS and not k.lower().startswith("x-amz-")
    ]
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(mantidos), p.fragment))
