"""Base das integrações com APIs externas (clima, feriados, CEP, mapas, rotas, transporte, fotos, push, IA...).

Regras comuns:
 - chave só em variável de ambiente; nunca no código, na resposta da API, no cache de disco ou nos logs (`redigir`);
 - sem chave, o provedor fica "aguardando credencial" e as rotas que dependem só dele respondem 503 com essa explicação;
 - cache em memória por provedor (TTL), para não gastar cota nem repetir a mesma pergunta;
 - intervalo mínimo entre chamadas quando a política do provedor exige (Nominatim: 1 por segundo);
 - `TURIZ_INTEGRACOES=0` desliga todas as chamadas externas;
 - nos testes, `TRANSPORTE` recebe um `httpx.MockTransport` (nenhum teste chama a rede de verdade).
"""
import hashlib
import json
import logging
import os
import re
import threading
import time
from dataclasses import dataclass
import httpx

log = logging.getLogger("turiz.integracoes")
TRANSPORTE: httpx.BaseTransport | None = None
USER_AGENT = "TurizApp/1.0 (+https://github.com/felponesx/Turiz)"


class Indisponivel(Exception):
    """O provedor não respondeu, recusou ou não está configurado. A mensagem é segura para o cliente (sem URL nem chave)."""
    codigo = 503


class SemChave(Indisponivel):
    pass


class NaoEncontrado(Indisponivel):
    codigo = 404


@dataclass(frozen=True)
class Provedor:
    id: str
    nome: str
    categoria: str
    faz: str
    variaveis: tuple = ()          # todas obrigatórias para o provedor funcionar; vazio = não precisa de chave
    opcionais: tuple = ()          # variáveis que só melhoram (ex.: plano comercial)
    obter_em: str = ""             # onde criar a chave
    observacao: str = ""
    ativar_com: str = ""           # se preenchido, o provedor fica DESATIVADO até esta variável valer "1" (decisão do dono, reversível)

    def ativo(self) -> bool:
        return not self.ativar_com or os.getenv(self.ativar_com) == "1"

    def configurado(self) -> bool:
        return self.ativo() and all(os.getenv(v) for v in self.variaveis)

    def status(self) -> dict:
        return {"id": self.id, "nome": self.nome, "categoria": self.categoria, "faz": self.faz,
                "precisa_chave": bool(self.variaveis), "variaveis": list(self.variaveis), "opcionais": list(self.opcionais),
                "configurado": self.configurado(), "desativado": not self.ativo(), "obter_em": self.obter_em, "observacao": self.observacao}


PROVEDORES: dict[str, Provedor] = {}


def provedor(**kw) -> Provedor:
    p = Provedor(**kw)
    PROVEDORES[p.id] = p
    return p


def desligadas() -> bool:
    return os.getenv("TURIZ_INTEGRACOES", "1") == "0"


def chave(prov: Provedor, var: str | None = None) -> str:
    v = os.getenv(var or prov.variaveis[0], "")
    if not v:
        raise SemChave(f"{prov.nome}: aguardando credencial ({var or prov.variaveis[0]})")
    return v


_SEGREDO_URL = re.compile(r"(?i)\b(api[_-]?key|apikey|key|token|client_id|access_token|secret)=([^&\s'\"]+)")


def redigir(texto, segredos=()) -> str:
    t = _SEGREDO_URL.sub(lambda m: f"{m.group(1)}=***", str(texto))
    for s in segredos:
        if s:
            t = t.replace(s, "***")
    return t


# ------------------------------------------------------------------ cache e ritmo
_cache: dict[str, tuple[float, object]] = {}
_cache_lock = threading.Lock()
CACHE_MAX = 5000
_ultima_chamada: dict[str, float] = {}
_ritmo_lock = threading.Lock()
INTERVALO_MIN = {"nominatim": 1.0, "sptrans": 0.2}


def limpar_cache():
    with _cache_lock:
        _cache.clear()
    with _ritmo_lock:
        _ultima_chamada.clear()


def _chave_cache(*partes) -> str:
    return hashlib.sha256(json.dumps(partes, sort_keys=True, default=str).encode()).hexdigest()


def _cache_get(k):
    with _cache_lock:
        item = _cache.get(k)
        if item and item[0] > time.monotonic():
            return True, item[1]
        _cache.pop(k, None)
        return False, None


def _cache_set(k, valor, ttl):
    with _cache_lock:
        if len(_cache) >= CACHE_MAX:
            agora = time.monotonic()
            for kk in [kk for kk, (exp, _) in _cache.items() if exp <= agora][:CACHE_MAX // 2] or list(_cache)[:CACHE_MAX // 4]:
                _cache.pop(kk, None)
        _cache[k] = (time.monotonic() + ttl, valor)


def _esperar_ritmo(pid: str):
    intervalo = INTERVALO_MIN.get(pid, 0)
    if not intervalo or TRANSPORTE is not None:          # nos testes não espera
        return
    with _ritmo_lock:
        falta = intervalo - (time.monotonic() - _ultima_chamada.get(pid, 0))
        if falta > 0:
            time.sleep(falta)
        _ultima_chamada[pid] = time.monotonic()


def novo_cliente(timeout: float = 8.0) -> httpx.Client:
    return httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                        transport=TRANSPORTE)


def requisitar(prov: Provedor, metodo: str, url: str, *, params=None, headers=None, json_corpo=None, ttl: int = 0,
               segredos=(), timeout: float = 8.0, cliente: httpx.Client | None = None, aceitar_404: bool = False):
    """Chama o provedor e devolve o JSON. Erros viram `Indisponivel` com mensagem limpa. `ttl` > 0 guarda em cache."""
    if desligadas():
        raise Indisponivel(f"{prov.nome}: integrações externas desligadas (TURIZ_INTEGRACOES=0)")
    k = _chave_cache(prov.id, metodo, url, params, json_corpo) if ttl else None
    if k:
        achou, valor = _cache_get(k)
        if achou:
            return valor
    _esperar_ritmo(prov.id)
    fechar = cliente is None
    cli = cliente or novo_cliente(timeout)
    try:
        r = cli.request(metodo, url, params=params, headers=headers, json=json_corpo)
    except httpx.HTTPError as exc:
        log.warning("%s: falha de rede %s", prov.id, redigir(type(exc).__name__, segredos))
        raise Indisponivel(f"{prov.nome}: sem resposta")
    finally:
        if fechar:
            cli.close()
    if r.status_code == 404 and aceitar_404:
        raise NaoEncontrado(f"{prov.nome}: não encontrado")
    if r.status_code in (401, 403):
        log.warning("%s: credencial recusada (HTTP %s)", prov.id, r.status_code)
        raise Indisponivel(f"{prov.nome}: credencial recusada ou sem permissão")
    if r.status_code == 429:
        raise Indisponivel(f"{prov.nome}: limite de requisições atingido")
    if r.status_code >= 400:
        log.warning("%s: HTTP %s", prov.id, r.status_code)
        raise Indisponivel(f"{prov.nome}: erro HTTP {r.status_code}")
    try:
        valor = r.json() if r.content else {}
    except ValueError:
        raise Indisponivel(f"{prov.nome}: resposta inválida")
    if k:
        _cache_set(k, valor, ttl)
    return valor


def em_cadeia(tentativas):
    """Tenta (nome, função) em ordem e devolve (nome, resultado) da primeira que funcionar. Junta os motivos se todas falharem."""
    motivos = []
    for nome, f in tentativas:
        try:
            return nome, f()
        except NaoEncontrado as exc:
            motivos.append(str(exc))
        except Indisponivel as exc:
            motivos.append(str(exc))
    raise Indisponivel("; ".join(motivos) or "nenhum provedor disponível")


def arred(x: float, casas: int = 3) -> float:
    """Arredonda coordenadas antes de mandar a terceiros quando a precisão não importa (clima, sol: ~100 m)."""
    return round(float(x), casas)
