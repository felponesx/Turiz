import csv
import json

import pytest

from scripts import cruzar_overture as C

CAB = ["id", "lon", "lat", "name_primary", "basic_category", "confidence", "has_phone", "has_website", "cd_mun"]


def _csv(tmp_path, linhas):
    p = tmp_path / "ov.csv"
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(CAB)
        w.writerows(linhas)
    return p


def _base(tmp_path, regs):
    p = tmp_path / "base.json"
    p.write_text(json.dumps(regs), encoding="utf-8")
    return p


def reg(nome, lat, lng, tel="", site="", censo=False):
    r = [1, 0, nome, "Brasileira|brasileira", lat, lng, "", "", "", tel, site, 0, 0]
    return r + ["censo2022"] if censo else r


def test_classes_de_cruzamento_e_enriquecimento(tmp_path):
    ov = _csv(tmp_path, [
        ["a", -46.6500, -23.5500, "Restaurante Sabor da Vila", "restaurant", "0.9", "true", "true", "3550308"],   # mesmo nome
        ["b", -46.6600, -23.5600, "Pizzaria Napoli", "restaurant", "0.6", "true", "false", "3550308"],             # só coordenada
        ["c", -46.6700, -23.5700, "Bar do Zé", "bar", "0.4", "false", "false", "3509502"],                          # base sem nome
        ["d", -46.7000, -23.6000, "Café Novo", "cafe", "0.3", "true", "true", "3509502"],                           # sem par
        ["e", -46.6500, -23.5500, "Sabor da Vila", "bakery", "0.9", "false", "false", "3550308"],                  # não entra em ampla
    ])
    base = _base(tmp_path, [
        reg("Sabor da Vila", -23.5500, -46.6500, censo=True),
        reg("Cantina Roma", -23.5600, -46.6600),
        reg("Bar (sem nome comercial registrado)", -23.5700, -46.6700),
        reg("Lugar distante", -23.9000, -46.9000),
    ])
    r = C.cruzar(C.ler_overture(ov), C.ler_base(base))
    ampla = r["ampla"]["por_recorte_e_classe"]
    assert ampla["total"] == {"nome": 1, "geo_nome_diferente": 1, "geo_base_sem_nome": 1, "sem_par": 1}
    assert ampla["capital"]["nome"] == 1 and ampla["estado_sem_capital"]["sem_par"] == 1
    assert r["ampla"]["lugares_overture"] == 4 and r["todos"]["lugares_overture"] == 5
    assert r["ampla"]["sem_par_por_confianca"]["total"] == {"<0,5": 1}
    assert r["ampla"]["sem_par_com_contato"]["total"] == {"com_telefone": 1, "com_site": 1}
    assert r["ampla"]["base_com_par_no_overture"] == 3 and r["ampla"]["base_sem_par_no_overture"] == 1
    assert r["ampla"]["base_ganharia_telefone_mesmo_so_por_coordenada"] == 2 and r["ampla"]["base_ganharia_site_mesmo_so_por_coordenada"] == 1
    assert r["ampla"]["base_ganharia_telefone_se_nome_confere"] == 1 and r["ampla"]["base_ganharia_site_se_nome_confere"] == 1
    assert r["ampla"]["censo_confirmado_pelo_overture_por_nome"] == 1
    assert r["nucleo"]["lugares_overture"] == 3          # sem cafe e sem bakery


def test_fora_do_raio_nao_casa_e_nome_generico_nao_basta(tmp_path):
    ov = _csv(tmp_path, [["a", -46.6500, -23.5500, "Restaurante", "restaurant", "0.9", "false", "false", "3550308"],
                         ["b", -46.6510, -23.5500, "Sabor da Vila", "restaurant", "0.9", "false", "false", "3550308"]])
    base = _base(tmp_path, [reg("Sabor da Vila", -23.5500, -46.6500), reg("Bar", -23.5500, -46.6500)])
    r = C.cruzar(C.ler_overture(ov), C.ler_base(base), raio=50.0)["todos"]["por_recorte_e_classe"]["total"]
    # "Restaurante" é palavra vazia (sem token), logo só coordenada; o ponto a ~100 m não casa
    assert r == {"geo_nome_diferente": 1, "sem_par": 1}


def test_saida_so_tem_contagens_e_exige_colunas(tmp_path, monkeypatch):
    ov = _csv(tmp_path, [["a", -46.6, -23.5, "Segredo Gastronômico", "restaurant", "0.9", "true", "true", "3550308"]])
    base = _base(tmp_path, [reg("Segredo Gastronômico", -23.5, -46.6)])
    saida = tmp_path / "out.json"
    monkeypatch.setattr("sys.argv", ["x", "--overture", str(ov), "--base", str(base), "--saida", str(saida), "--release", "2026-11-18.0"])
    C.main()
    texto = saida.read_text(encoding="utf-8")
    assert "Segredo" not in texto and json.loads(texto)["release_overture"] == "2026-11-18.0"
    ruim = tmp_path / "ruim.csv"
    ruim.write_text("id,lat\n1,2\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        C.ler_overture(ruim)


def test_amostra_estratificada_deterministica_so_sem_par(tmp_path):
    linhas = [[f"id{i}", -46.0 - i * 0.01, -23.0, f"Lugar {i}", "restaurant", "0.9" if i % 2 else "0.3", "false", "false",
               "3550308" if i % 3 else "3509502"] for i in range(60)]
    linhas.append(["padaria", -46.0, -23.0, "Padaria", "bakery", "0.9", "false", "false", "3550308"])    # fora da ampla
    ov = C.ler_overture(_csv(tmp_path, linhas))
    base = C.ler_base(_base(tmp_path, [reg("Lugar 0", -23.0, -46.0)]))                                       # id0 tem par
    a = C.amostra_sem_par(ov, base, n=12)
    assert len(a) == 12 and len({x["id_overture"] for x in a}) == 12
    assert "id0" not in {x["id_overture"] for x in a} and "padaria" not in {x["id_overture"] for x in a}
    assert {x["recorte"] for x in a} == {"capital", "estado_sem_capital"}
    assert a == C.amostra_sem_par(ov, base, n=12)
