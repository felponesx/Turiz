"""Classificação de lugares: padaria, doceria, cafeteria e temático, com regras explícitas."""
from app.classificacao import aplicar, classificar


def test_padaria_por_cultura_do_osm_e_por_nome_inteiro():
    assert classificar("Mercado X", "bakery") == ("padaria", False)
    assert classificar("Padaria Fenix", "Lanchonete") == ("padaria", False)
    assert classificar("Panificadora Rainha do Trigo", "") == ("padaria", False)


def test_nome_parecido_nao_vira_padaria():
    # substring não conta: "Panini" e "Galpão" não são padaria
    assert classificar("Panini's Burger", "burger") == ("restaurante", False)
    assert classificar("Galpão Bar e Pizzaria", "pizza") == ("restaurante", False)


def test_doceria_confeitaria_e_cakes():
    assert classificar("Doceria Bruxelas", "Lanchonete") == ("doceria", False)
    assert classificar("Le Eclair Confeitaria", "") == ("doceria", False)
    assert classificar("Petauro Cakes", "Lanchonete") == ("doceria", False)
    assert classificar("Mfo9 - Patisserie", "") == ("doceria", False)


def test_restaurante_com_bolo_no_cardapio_continua_restaurante():
    # cake como tag de culinária ou "bolo de pote" no nome não bastam
    assert classificar("Pizzaria Nunes", "pizza;diner;cake") == ("restaurante", False)
    assert classificar("Comilanca Casa do Crepe, Tapioca e Bolo de Pote", "Lanchonete") == ("restaurante", False)


def test_cafeteria_so_com_culinaria_de_cafe_ou_nome_de_cafe():
    assert classificar("Starbucks", "coffee_shop") == ("cafeteria", False)
    assert classificar("Café Girondino", "") == ("cafeteria", False)
    # restaurante com café no meio de outras culinárias não vira cafeteria
    assert classificar("Restaurante Mercado", "regional;coffee_shop") == ("restaurante", False)


def test_bar_continua_bar_mesmo_com_palavra_de_padaria():
    assert classificar("Bar Padaria do Lucilio", "", tipo_base="bar") == ("bar", False)


def test_tipo_base_cafeteria_do_amenity_cafe_e_preservado():
    assert classificar("Lugar qualquer", "", tipo_base="cafeteria") == ("cafeteria", False)


def test_tematico_so_com_marca_explicita():
    assert classificar("Taverna Medieval", "") == ("restaurante", True)
    assert classificar("Mundo Animal Lanchonete Temática", "") == ("restaurante", True)
    assert classificar("Restaurante Tematico", "", descricao="Ambiente temático de cinema") == ("restaurante", True)
    # estilo visual não é tema
    assert classificar("Vintage Burger", "burger") == ("restaurante", False)


def test_aplicar_atualiza_tipo_e_marca_sem_perder_outros_campos():
    r = {"nome": "Doceria Bruxelas", "culinaria": "Lanchonete", "tipo": "restaurante", "extra": {"cnae": "1091", "tematico": True}}
    aplicar(r)
    assert r["tipo"] == "doceria"
    assert r["extra"] == {"cnae": "1091"}   # tematico saiu porque o nome não é temático
    r2 = aplicar({"nome": "Taverna Medieval", "culinaria": "", "tipo": "restaurante", "extra": None})
    assert r2["tipo"] == "restaurante" and r2["extra"] == {"tematico": True}


def test_api_aceita_os_novos_tipos_e_recusa_os_outros(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    for tipo in ("padaria", "doceria", "cafeteria", "bar", "restaurante"):
        assert c.get("/lugares", params={"tipo": tipo, "limite": 1}).status_code == 200, tipo
    assert c.get("/lugares", params={"tipo": "academia"}).status_code == 422
