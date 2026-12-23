"""Coerência entre o front de privacidade, o servidor e a documentação.

- a versão da política no app (priv-core.js) é a mesma do servidor: mudou a política, o app pede o consentimento de novo;
- o inventário de cookies/armazenamento mostrado às pessoas é o mesmo da documentação (nada inventado, nada escondido);
- toda chave que o app grava fora do inventário essencial passa por uma categoria de consentimento;
- o service worker de avisos existe, não guarda cache e só abre rotas internas;
- o build de produção permite o worker da mesma origem (e só ele)."""
import pathlib
import re

from fastapi.testclient import TestClient

from app.main import app
from app.privacidade.api import VERSAO_POLITICA

RAIZ = pathlib.Path(__file__).resolve().parents[2]
CORE = (RAIZ / "frontend/privacidade/priv-core.js").read_text(encoding="utf-8")
APP = (RAIZ / "frontend/privacidade/priv-app.js").read_text(encoding="utf-8")


def _inventario() -> set[str]:
    bloco = CORE[CORE.index("const INV=["):CORE.index("const CHAVES=")]
    return set(re.findall(r'\["(turiz[-_][a-z-]+)"', bloco))


def test_versao_da_politica_igual_no_app_e_no_servidor():
    assert re.search(r'const VERSAO="([^"]+)"', CORE).group(1) == VERSAO_POLITICA


def test_inventario_igual_ao_documentado():
    doc = (RAIZ / "docs/privacidade/cookies.md").read_text(encoding="utf-8")
    documentados = set(re.findall(r"^\|\s*`(turiz[-_][a-z-]+)`", doc, flags=re.M))
    assert _inventario() == documentados


def test_chaves_nao_essenciais_tem_categoria():
    chaves = re.search(r"const CHAVES=\{(.*?)\};", CORE).group(1)
    nao_essenciais = set(re.findall(r'"(turiz-[a-z-]+)"', chaves))
    assert {"turiz-theme", "turiz-motion", "turiz-vis"} <= nao_essenciais
    assert not nao_essenciais & {"turiz-consent", "turiz-session"}          # essenciais nunca dependem de permissão
    assert '"marketing",' in CORE and "null]" in CORE                         # marketing: sem chave nenhuma ("Não usamos")


def test_app_nao_guarda_token_nem_dado_pessoal_no_navegador():
    for js in (CORE, APP):
        assert not re.search(r"localStorage\.setItem\([^)]*(token|senha|email|codigo)", js, flags=re.I)
        assert "sessionStorage" not in js


def test_service_worker_de_avisos():
    r = TestClient(app).get("/sw-turiz.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    sw = r.text
    assert "ROTA.test" in sw and "(?!\\/)" in sw                                              # rota interna e caminho sem '//' (outro host)
    # o worker também guarda o catálogo PÚBLICO (/data/): só por lista fechada, só GET, só mesma origem. O comportamento
    # (o que ele intercepta e o que nunca toca) é testado de verdade em tests/seguranca/test_sw_catalogo.py
    assert "PERMITIDO" in sw and 'r.method!=="GET"' in sw and "u.origin!==self.location.origin" in sw
    assert "localStorage" not in sw and "indexedDB" not in sw and "document." not in sw        # o worker não guarda nada do usuário


def test_csp_de_producao_permite_so_worker_da_mesma_origem():
    build = (RAIZ / "frontend/build_producao.py").read_text(encoding="utf-8")
    assert "worker-src 'self'" in build and "worker-src *" not in build
