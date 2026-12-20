import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "frontend"))
import patch_visual_v2 as v


def test_visual_v2_idempotente_e_ancoras():
    pagina = "<style>a{}</style>V.home=()=>{const feat=1};\nV.foryou=()=>{x};<title>T</title>"
    novo, st = v.aplicar(pagina)
    assert st == "ok" and "Buscar em São Paulo" in novo and "const feat=1" not in novo and "visual v2" in novo
    assert v.aplicar(novo)[1] == "ja" and v.aplicar("nada")[1].startswith("falta")


def test_design_v3_so_acrescenta_css():
    import patch_design_v3 as d
    pagina = "<style>a{}</style><script>x</script>"
    novo, st = d.aplicar(pagina)
    assert st == "ok" and novo.endswith("</style><script>x</script>") and "#0E0F10" in novo and d.aplicar(novo)[1] == "ja"
