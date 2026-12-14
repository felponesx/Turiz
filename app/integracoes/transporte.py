"""Transporte público de São Paulo: SPTrans Olho Vivo (paradas, linhas e previsão de chegada dos ônibus).

A API autentica por sessão: POST /Login/Autenticar?token=... devolve um cookie, usado nas chamadas seguintes.
O token fica em SPTRANS_TOKEN (crie em https://www.sptrans.com.br/desenvolvedores/)."""
import threading
from .base import Indisponivel, chave, novo_cliente, provedor, requisitar

SPTRANS = provedor(id="sptrans", nome="SPTrans Olho Vivo", categoria="transporte", faz="Paradas de ônibus e previsão de chegada em São Paulo",
                   variaveis=("SPTRANS_TOKEN",), obter_em="https://www.sptrans.com.br/desenvolvedores/",
                   observacao="Cadastro gratuito; o token sai na área do desenvolvedor depois de criar um aplicativo.")
RAIZ = "https://api.olhovivo.sptrans.com.br/v2.1"
_cli = None
_lock = threading.Lock()


def _sessao(renovar=False):
    global _cli
    with _lock:
        if _cli is not None and not renovar:
            return _cli
        tok = chave(SPTRANS)
        if _cli is not None:
            _cli.close()
        cli = novo_cliente(10)
        ok = requisitar(SPTRANS, "POST", f"{RAIZ}/Login/Autenticar", params={"token": tok}, segredos=(tok,), cliente=cli)
        if ok is not True:
            cli.close()
            raise Indisponivel("SPTrans Olho Vivo: token recusado")
        _cli = cli
        return _cli


def reiniciar():
    global _cli
    with _lock:
        if _cli is not None:
            _cli.close()
        _cli = None


def _get(caminho, params, ttl):
    try:
        return requisitar(SPTRANS, "GET", f"{RAIZ}{caminho}", params=params, ttl=ttl, cliente=_sessao())
    except Indisponivel as exc:
        if "credencial" not in str(exc):
            raise
        return requisitar(SPTRANS, "GET", f"{RAIZ}{caminho}", params=params, ttl=ttl, cliente=_sessao(renovar=True))


def paradas(termo: str) -> list[dict]:
    d = _get("/Parada/Buscar", {"termosBusca": termo}, 3600)
    return [{"codigo": p.get("cp"), "nome": p.get("np", ""), "endereco": p.get("ed", ""), "lat": p.get("py"), "lon": p.get("px")} for p in d or []]


def previsao(codigo_parada: int) -> dict:
    d = _get("/Previsao/Parada", {"codigoParada": int(codigo_parada)}, 30)
    p = (d or {}).get("p") or {}
    linhas = []
    for l in p.get("l") or []:
        destino = l.get("lt1") if l.get("sl") == 1 else l.get("lt0")
        linhas.append({"linha": l.get("c", ""), "destino": destino or "", "chegadas": [v.get("t", "") for v in l.get("vs") or []][:5],
                       "acessivel": any(v.get("a") for v in l.get("vs") or [])})
    return {"hora_consulta": (d or {}).get("hr", ""), "parada": {"codigo": p.get("cp"), "nome": p.get("np", ""), "lat": p.get("py"), "lon": p.get("px")},
            "linhas": linhas}
