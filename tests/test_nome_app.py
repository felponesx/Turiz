import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "frontend"))
import patch_nome as pn  # noqa: E402

PAG = '<title>TURIZ</title><h1 class="wordmark sp-word">TURIZ</h1><span class="wordmark">TURIZ</span> aria-label="Logo TURIZ" Bem-vindo(a) ao TURIZ <p>Marca do TURIZ</p>'


def test_troca_nome_visivel_e_preserva_texto_legal_e_idempotente():
    novo, st = pn.remendar(PAG)
    assert st == "ok" and novo.count("Turiz 3") == 5 and "<p>Marca do TURIZ</p>" in novo
    assert pn.remendar(novo)[1] == "ja"
