"""Cliente HTTP seguro para todas as coletas do OMNIDATA.

Proteções: só http/https nas portas 80/443; o host precisa resolver para IP público (bloqueia SSRF para rede interna, loopback,
link-local, metadados de nuvem); redirecionamentos seguidos à mão e revalidados; limite de bytes por resposta; timeout; intervalo
mínimo por host; robots.txt respeitado (RFC 9309: 4xx = liberado, 5xx/sem resposta = não visitar); lista opcional de domínios
permitidos por fonte. Nada aqui executa conteúdo baixado: o conteúdo é sempre tratado como dado."""
import ipaddress
import socket
import time
import urllib.robotparser
from urllib.parse import urljoin, urlparse

import httpx


class Bloqueado(Exception):
    """A URL não pode ser visitada (esquema, porta, IP interno, robots.txt, domínio fora da lista, tamanho)."""


def _ip_publico(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (a.is_private or a.is_loopback or a.is_link_local or a.is_multicast or a.is_reserved or a.is_unspecified
                or (a.version == 6 and a.ipv4_mapped is not None and not _ip_publico(str(a.ipv4_mapped))))


def validar_url(url: str, dominios: list[str] | None = None, resolver=socket.getaddrinfo) -> str:
    """Levanta Bloqueado se a URL não for segura. Devolve a URL normalizada."""
    p = urlparse((url or "").strip())
    if p.scheme not in ("http", "https") or not p.hostname:
        raise Bloqueado("só http/https com host")
    if p.username or p.password:
        raise Bloqueado("URL com credenciais embutidas")
    porta = p.port or (443 if p.scheme == "https" else 80)
    if porta not in (80, 443):
        raise Bloqueado(f"porta {porta} não permitida")
    host = p.hostname.lower().rstrip(".")
    if dominios and not any(host == d or host.endswith("." + d) for d in dominios):
        raise Bloqueado(f"domínio fora da lista da fonte: {host}")
    try:
        ipaddress.ip_address(host)
        ips = [host]
    except ValueError:
        try:
            ips = sorted({x[4][0] for x in resolver(host, porta, proto=socket.IPPROTO_TCP)})
        except OSError as exc:
            raise Bloqueado(f"não resolveu o host: {type(exc).__name__}") from None
    if not ips or not all(_ip_publico(ip) for ip in ips):
        raise Bloqueado("o host aponta para um endereço interno/privado")
    return p.geturl()


class ClienteSeguro:
    def __init__(self, user_agent="TurizBot/1.0", timeout=20, max_bytes=3_000_000, max_redir=3, intervalo_host=1.5,
                 transporte=None, resolver=socket.getaddrinfo, respeitar_robots=True, dormir=time.sleep, relogio=time.monotonic):
        self.ua, self.max_bytes, self.max_redir, self.intervalo = user_agent, max_bytes, max_redir, intervalo_host
        self.resolver, self.robots_on, self.dormir, self.relogio = resolver, respeitar_robots, dormir, relogio
        kw = {"transport": transporte} if transporte else {"transport": httpx.HTTPTransport(local_address="0.0.0.0", retries=1)}  # nosec B104 - endereço LOCAL de saída (força IPv4)
        self.http = httpx.Client(timeout=timeout, headers={"User-Agent": user_agent, "Accept-Language": "pt-BR,pt;q=0.9"}, follow_redirects=False, **kw)
        self._ultimo: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def _espera_host(self, host):
        agora = self.relogio()
        falta = self.intervalo - (agora - self._ultimo.get(host, -1e9))
        if falta > 0:
            self.dormir(falta)
        self._ultimo[host] = self.relogio()

    def permitido_robots(self, url: str) -> bool:
        if not self.robots_on:
            return True
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self._bruto(base + "/robots.txt", checar_robots=False, limite=500_000)
                if r.status_code >= 500:
                    self._robots[base] = None                     # servidor com erro: não visitar (RFC 9309)
                else:
                    rp.parse(r.text.splitlines() if r.status_code == 200 else [])
                    self._robots[base] = rp
            except (httpx.HTTPError, Bloqueado):
                self._robots[base] = None
        rp = self._robots[base]
        return rp is not None and rp.can_fetch(self.ua.split("/")[0], url) and rp.can_fetch("*", url)

    def _bruto(self, url, checar_robots=True, limite=None, dominios=None):
        limite = limite or self.max_bytes
        atual = url
        for _ in range(self.max_redir + 1):
            validar_url(atual, dominios, self.resolver)
            if checar_robots and not self.permitido_robots(atual):
                raise Bloqueado("proibido pelo robots.txt")
            self._espera_host(urlparse(atual).hostname)
            with self.http.stream("GET", atual) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    atual = urljoin(atual, r.headers["location"])
                    continue
                corpo = b""
                for pedaco in r.iter_bytes():
                    corpo += pedaco
                    if len(corpo) > limite:
                        raise Bloqueado(f"resposta maior que {limite} bytes")
                # iter_bytes() já entrega o corpo DEScomprimido: sem tirar Content-Encoding, o httpx tentaria descomprimir de novo
                # cabeçalhos em bytes crus: servidor que manda acento num cabeçalho (latin-1) não derruba a coleta
                cab = [(k, v) for k, v in r.headers.raw if k.lower() not in (b"content-encoding", b"content-length", b"transfer-encoding")]
                return httpx.Response(r.status_code, headers=cab, content=corpo, request=r.request)
        raise Bloqueado("redirecionamentos demais")

    def get(self, url: str, dominios: list[str] | None = None) -> httpx.Response:
        return self._bruto(url, checar_robots=True, dominios=dominios)

    def get_api(self, url: str, params: dict | None = None, dominios: list[str] | None = None) -> httpx.Response:
        """APIs oficiais (sem robots.txt, que não se aplica a endpoints de API autenticados); mesmas proteções de rede."""
        validar_url(url, dominios, self.resolver)
        self._espera_host(urlparse(url).hostname)
        r = self.http.get(url, params=params)
        if len(r.content) > self.max_bytes:
            raise Bloqueado("resposta grande demais")
        return r

    def fechar(self):
        self.http.close()


def cliente_padrao(cfg: dict | None = None) -> ClienteSeguro:
    from .config import carregar
    c = (cfg or carregar())["rede"]
    return ClienteSeguro(c["user_agent"], c["timeout_s"], c["max_bytes"], c["max_redirecionamentos"], c["intervalo_por_host_s"])
