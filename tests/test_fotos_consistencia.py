"""Organização das fotos reais em data/fotos: o índice, os arquivos e data/imagens.json precisam contar a mesma história.

Só foto REAL existe no projeto (não há banco de imagens nem foto "ilustrativa"). Estes testes leem os dados versionados, sem rede."""
import json
import os
import re
from pathlib import Path

import pytest

import exportar_front as ef

DATA = Path(ef.DATA_DIR)
FOTOS = DATA / "fotos"

pytestmark = pytest.mark.skipif(not (FOTOS / "indice.json").exists(), reason="sem data/fotos/indice.json")


@pytest.fixture(scope="module")
def indice():
    return json.loads((FOTOS / "indice.json").read_text(encoding="utf-8"))


def test_toda_entrada_do_indice_tem_o_arquivo_com_o_mesmo_tamanho(indice):
    for chave, v in indice.items():
        assert re.fullmatch(r"\d+|ev-[\w-]+", chave), f"chave estranha: {chave}"
        assert v["arquivo"] == f"{chave}.jpg", chave
        arq = FOTOS / v["arquivo"]
        assert arq.exists(), f"{chave}: arquivo sumiu"
        assert arq.stat().st_size == v["bytes"], f"{chave}: o tamanho do arquivo não bate com o índice"
        assert v["url"].startswith("https://"), chave


def test_nao_ha_arquivo_solto_fora_do_indice(indice):
    arquivos = {f for f in os.listdir(FOTOS) if f not in ("indice.json", "descartadas.json")}
    assert arquivos == {v["arquivo"] for v in indice.values()}


def test_so_ha_jpeg_de_verdade_e_pequeno(indice):
    for v in indice.values():
        cab = (FOTOS / v["arquivo"]).read_bytes()[:3]
        assert cab == b"\xff\xd8\xff", f"{v['arquivo']} não é JPEG"
        assert v["bytes"] <= 400_000, f"{v['arquivo']} passa de 400 KB (o bot limita a 640 px)"


def test_foto_de_lugar_so_existe_para_imagem_aprovada(indice):
    p = DATA / "imagens.json"
    if not p.exists():
        pytest.skip("sem data/imagens.json")
    aprovadas = {str(i["id"]) for i in json.loads(p.read_text(encoding="utf-8")) if i.get("status") == "aprovada"}
    numericas = {k for k in indice if k.isdigit()}
    assert numericas <= aprovadas, f"foto de imagem não aprovada: {sorted(numericas - aprovadas)[:5]}"


def test_o_numero_do_arquivo_nao_e_o_id_do_lugar_e_a_exportacao_liga_pelo_lugar_certo():
    """Regressão do erro do contrato v1: usar o id do lugar como nome do arquivo mostrava a foto de outro estabelecimento."""
    imagens, lugares = DATA / "imagens.json", DATA / "lugares.json"
    if not imagens.exists() or not lugares.exists():
        pytest.skip("sem imagens/lugares")
    por_chave = {(str(l["fonte"]), str(l["fonte_id"])): l for l in json.loads(lugares.read_text(encoding="utf-8"))}
    fotos = ef.carregar_fotos_reais(DATA)
    assert fotos, "nenhuma foto ligada a lugar"
    todas = json.loads(imagens.read_text(encoding="utf-8"))
    for chave, arquivo in fotos.items():
        n = int(arquivo.split(".")[0])
        img = next(i for i in todas if i["id"] == n)
        assert (str(img["lugar_fonte"]), str(img["lugar_fonte_id"])) == chave
        assert chave in por_chave, f"a foto {n} é de um lugar que não existe mais no cadastro: {chave}"
