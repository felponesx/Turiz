"""Leitura de pratos e preços do cardápio publicado no site oficial (HTML e PDF), sem rede."""
import io

from app.sources import cardapio_itens as ci


def test_valor_formatos_brasileiros_e_limites():
    assert ci.valor("42,50") == 42.5 and ci.valor("42.50") == 42.5 and ci.valor("42") == 42.0
    assert ci.valor("1.234,50") == 1234.5 and ci.valor("39,9") == 39.9
    assert ci.valor("0,10") is None and ci.valor("5000") is None and ci.valor("") is None


def test_linhas_com_preco_na_mesma_linha_e_secoes_em_caixa_alta():
    linhas = ["ENTRADAS", "Bruschetta de tomate ........ 32,00", "Pão de alho R$ 18", "com manteiga de ervas",
              "MASSAS", "Penne ao sugo  R$ 42,50", "Lasanha à bolonhesa ..... 58,90", "Telefone (11) 3333-4444",
              "Taxa de serviço 10%"]
    r = ci.itens_de_linhas(linhas)
    assert [(i["secao"], i["nome"], i["preco"]) for i in r] == [
        ("Entradas", "Bruschetta de tomate", 32.0), ("Entradas", "Pão de alho", 18.0),
        ("Massas", "Penne ao sugo", 42.5), ("Massas", "Lasanha à bolonhesa", 58.9)]
    assert r[1]["descricao"] == "com manteiga de ervas"


def test_preco_sozinho_na_linha_usa_nome_e_descricao_de_cima():
    linhas = ["§§Burgers", "Clássico", "Pão brioche, blend 160 g e queijo", "R$ 38,00", "Bacon", "R$ 42,00",
              "Duplo", "dois blends", "R$ 49,90", "Salada", "R$ 29,00"]
    r = ci.itens_de_linhas(linhas)
    assert [(i["nome"], i["descricao"], i["preco"]) for i in r] == [
        ("Clássico", "Pão brioche, blend 160 g e queijo", 38.0), ("Bacon", "", 42.0),
        ("Duplo", "dois blends", 49.9), ("Salada", "", 29.0)]
    assert {i["secao"] for i in r} == {"Burgers"}


def test_pagina_sem_cardapio_nao_vira_cardapio():
    assert ci.itens_de_linhas(["Sobre nós", "Fundado em 1998", "Reservas pelo telefone", "Café R$ 6"]) == []
    # número solto (página do PDF, quantidade) não é preço
    assert ci.itens_de_linhas(["Prato A", "2", "Prato B", "3", "Prato C", "4", "Prato D", "5"]) == []


def test_html_com_titulos_lista_e_ruido_de_loja():
    html = """<html><head><script>var x = 'R$ 10,00'</script></head><body>
      <nav><a href="/">Início</a> <a href="/cardapio">Cardápio</a></nav>
      <h2>Pizzas</h2>
      <ul><li><b>Margherita</b> <span>molho, muçarela e manjericão</span> <span>R$ 59,00</span></li>
          <li><b>Calabresa</b> <span>R$ 62,00</span></li>
          <li><b>Quatro queijos</b><br><small>muçarela, provolone, gorgonzola e parmesão</small><br><span>R$ 69,00</span></li></ul>
      <h3>Bebidas</h3>
      <table><tr><td>Refrigerante lata</td><td>R$ 8,00</td></tr><tr><td>Suco natural</td><td>R$ 12,00</td></tr></table>
      <button>Adicionar ao carrinho R$ 59,00</button>
      <footer>CNPJ 12.345.678/0001-00 (dígitos inválidos de propósito) · Rua X, 100</footer></body></html>"""
    r = ci.itens_html(html)
    assert [(i["secao"], i["nome"], i["preco"]) for i in r] == [
        ("Pizzas", "Margherita molho, muçarela e manjericão", 59.0), ("Pizzas", "Calabresa", 62.0),
        ("Pizzas", "Quatro queijos", 69.0), ("Bebidas", "Refrigerante lata", 8.0), ("Bebidas", "Suco natural", 12.0)]
    assert r[2]["descricao"] == "muçarela, provolone, gorgonzola e parmesão"
    assert all("CNPJ" not in i["nome"] and "carrinho" not in i["nome"] for i in r)


def test_pdf_com_texto_e_pdf_invalido():
    from pypdf import PdfWriter
    from pypdf.generic import NameObject, DecodedStreamObject, DictionaryObject
    w = PdfWriter()
    pg = w.add_blank_page(width=595, height=842)
    fonte = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                              NameObject("/BaseFont"): NameObject("/Helvetica")})
    pg[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): w._add_object(fonte)})})
    linhas = ["SUSHI", "Sashimi de salmao 10 pecas 49,90", "Uramaki filadelfia 8 pecas 36,00", "Temaki salmao 29,90", "Hot roll 8 pecas 32,00"]
    corpo = "BT /F1 12 Tf 14 TL 50 800 Td " + " ".join(f"({t}) Tj T*" for t in linhas) + " ET"
    s = DecodedStreamObject()
    s.set_data(corpo.encode("latin-1"))
    pg[NameObject("/Contents")] = w._add_object(s)
    buf = io.BytesIO()
    w.write(buf)
    r = ci.itens_pdf(buf.getvalue())
    assert [(i["secao"], i["nome"], i["preco"]) for i in r] == [
        ("Sushi", "Sashimi de salmao 10 pecas", 49.9), ("Sushi", "Uramaki filadelfia 8 pecas", 36.0),
        ("Sushi", "Temaki salmao", 29.9), ("Sushi", "Hot roll 8 pecas", 32.0)]
    assert ci.itens_pdf(b"<html>nao sou pdf</html>") == [] and ci.itens_pdf(b"%PDF-1.4 quebrado") == []
    assert ci.itens_pdf(b"%PDF" + b"0" * (ci.MAX_PDF_BYTES + 1)) == []


def test_nao_guarda_dados_pessoais_nem_cnpj():
    linhas = ["Combo 1 R$ 30,00", "Combo 2 R$ 35,00", "Combo 3 R$ 40,00", "Combo 4 R$ 45,00",
              "CNPJ 12.345.678/0001-00 R$ 0,00", "Fale com (11) 98888-7777 R$ 10,00", "contato@bar.com R$ 1,00"]
    nomes = [i["nome"] for i in ci.itens_de_linhas(linhas)]
    assert nomes == ["Combo 1", "Combo 2", "Combo 3", "Combo 4"]


MENU_HTML = """<html><body><h1>Cantina Nonna Lia</h1><h2>Massas</h2><ul>
  <li>Penne ao sugo R$ 42,00</li><li>Talharim à carbonara R$ 49,00</li><li>Nhoque de batata R$ 45,00</li>
  <li>Lasanha R$ 52,00</li></ul></body></html>"""


def _cliente(paginas: dict, robots: str = "User-agent: *\nAllow: /"):
    import httpx

    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        k = f"{req.url.host}{req.url.path}"
        if k not in paginas:
            return httpx.Response(404, text="nao achei")
        corpo, tipo = paginas[k]
        return httpx.Response(200, content=corpo if isinstance(corpo, bytes) else corpo.encode(), headers={"content-type": tipo})
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def test_robo_abre_pagina_do_cardapio_e_le_os_pratos():
    from app.sources import cardapios
    c = _cliente({"nonnalia.com.br/": ('<h1>Cantina Nonna Lia</h1><a href="/cardapio">Cardápio</a>', "text/html"),
                  "nonnalia.com.br/cardapio": (MENU_HTML, "text/html")})
    regs, st = cardapios.coletar([{"fonte": "osm", "fonte_id": "node/1", "site": "https://nonnalia.com.br/", "nome": "Cantina Nonna Lia"}],
                                 client=c, pausa=0)
    assert len(regs) == 1 and regs[0]["origem"] == "pagina_site" and regs[0]["status"] == "provavel"
    assert [(i["secao"], i["nome"], i["preco"]) for i in regs[0]["itens"]][:2] == [("Massas", "Penne ao sugo", 42.0), ("Massas", "Talharim à carbonara", 49.0)]
    assert st["com_itens"] == 1 and st["paginas_lidas"] == 1


def test_robo_nao_le_pratos_de_site_que_e_de_outro_lugar():
    from app.sources import cardapios
    c = _cliente({"outrolugar.com/": ('<h1>Comodoro Burguer</h1><a href="/cardapio">Cardápio</a>', "text/html"),
                  "outrolugar.com/cardapio": (MENU_HTML.replace("Cantina Nonna Lia", "Comodoro"), "text/html")})
    regs, st = cardapios.coletar([{"fonte": "osm", "fonte_id": "node/2", "site": "https://outrolugar.com/", "nome": "Lanchonete Berrini Tapioca"}],
                                 client=c, pausa=0)
    assert regs and regs[0]["itens"] == [] and regs[0]["origem"] == "link_site"   # o link continua, os pratos não entram
    assert st["nome_nao_confere"] == 1 and st["com_itens"] == 0


def test_robo_respeita_robots_da_pagina_do_cardapio_e_segue_pdf_citado():
    from app.sources import cardapios
    c = _cliente({"nonnalia.com.br/": ('<h1>Nonna Lia</h1><a href="/cardapio">Cardápio</a>', "text/html"),
                  "nonnalia.com.br/cardapio": ('<h1>Nonna Lia</h1><a href="/arquivos/cardapio.pdf">Baixe o cardápio</a>', "text/html")},
                 robots="User-agent: *\nDisallow: /arquivos/")
    regs, st = cardapios.coletar([{"fonte": "osm", "fonte_id": "node/3", "site": "https://nonnalia.com.br/", "nome": "Nonna Lia"}], client=c, pausa=0)
    assert regs[0]["itens"] == [] and st["paginas_bloqueadas_robots"] == 1


def test_nome_confere_ignora_palavras_genericas():
    from app.sources.cardapios import nome_confere
    assert nome_confere("Pecorino Bar & Trattoria", "https://www.pecorino.com.br/")
    assert not nome_confere("Lanchonete Berrini Tapioca", "https://comodoroburguer.com/", "Comodoro Burguer - o melhor burger")
    assert nome_confere("Restaurante Bar do Zé", "https://x.com/")      # só palavras genéricas/curtas: não dá para conferir
    assert nome_confere("Bar Astor", "https://x.com/", "Bem-vindo ao Astor")
    assert nome_confere("", "https://qualquer.com/")


def test_layout_lido_fora_de_ordem_fica_so_o_link():
    # nome do prato virou título e o "nome" virou a porção (página com colunas): melhor não mostrar do que mostrar errado
    linhas = []
    for prato, preco in [("Pão Preto", "24,10"), ("Couvert", "42,80"), ("Molho Tártaro", "25,20"), ("Strogonoff", "131,60"),
                         ("Bolinho de Batata", "70,40"), ("Salsicha", "79,60"), ("Eisbein", "150,00"), ("Kassler", "120,00")]:
        linhas += [f"§§{prato}", f"Individual R$ {preco}", f"Serve 2 pessoas R$ {preco}"]
    assert ci.itens_de_linhas(linhas) == []
    # duas colunas na mesma linha e horário no lugar do nome não entram
    sucos = ["Laranja", "Limão", "Abacaxi", "Uva", "Melancia", "Morango", "Acerola", "Caju"]
    r = ci.itens_de_linhas(["SUCOS"] + [f"{x} R$ 12,00" for x in sucos] + ["Abacate R$ 16,00 Coco R$ 16,00", "das 11h30 às 16h R$ 93,00"])
    assert [i["nome"] for i in r] == sucos


def test_codigo_interno_do_prato_sai_do_nome():
    r = ci.itens_de_linhas(["160 COSTELA BOVINA 45,00", "90 - Pão integral R$ 13,90", "Bauru ao Ponto Chic (76) R$ 48,00", "<u>Guioza</u> R$ 35,00"])
    assert [i["nome"] for i in r] == ["COSTELA BOVINA", "Pão integral", "Bauru ao Ponto Chic", "Guioza"]


def test_layout_nome_preco_descricao():
    r = ci.itens_de_linhas(["§§Coquetéis", "VERMUTE SECO & ALECRIM", "R$44", "Vermute seco, licor de laranja, limão e tônica",
                            "Cajú Querido", "R$44", "Primeiro Beijo, suco de cajú, limão siciliano e xarope de açúcar",
                            "Flor de Eli", "R$53", "Bem-me-quer amburana fernet, mel e alecrim", "Renovação", "R$50", "Rum, limão cravo e hortelã"])
    assert [(i["secao"], i["nome"], i["preco"]) for i in r] == [("Coquetéis", "VERMUTE SECO & ALECRIM", 44.0), ("Coquetéis", "Cajú Querido", 44.0),
                                                                ("Coquetéis", "Flor de Eli", 53.0), ("Coquetéis", "Renovação", 50.0)]
    assert r[0]["descricao"].startswith("Vermute seco") and r[3]["descricao"] == "Rum, limão cravo e hortelã"


def test_etiqueta_repetida_no_lugar_do_nome_recusa_e_titulo_sem_icone():
    linhas = ["§§Breakfast"]
    for n in range(10):
        linhas += ["Sem Glúten", f"{90 + n} - Combo {n}", f"R$ {20 + n},50"]
    assert ci.itens_de_linhas(linhas) == []
    r = ci.itens_de_linhas(["§§Œ •¥ PARA DESPERTAR", "Croissant R$ 18,00", "Pão de queijo R$ 9,00", "Croissant com Nutella $ 38,00",
                            "Bolo de cenoura R$ 22,00", "Torrada R$ 12,00"])
    assert {i["secao"] for i in r} == {"PARA DESPERTAR"} and "Croissant com Nutella" in [i["nome"] for i in r]


def test_pdf_em_duas_colunas_fica_so_o_link():
    linhas = ["CAFÉS"]
    for n in range(8):
        linhas.append(f"Café {n} R$ 1{n},00 Chá {n} R$ 2{n},00" if n % 2 else f"Bolo {n} R$ 1{n},00")
    assert ci.itens_de_linhas(linhas) == []


def test_titulo_com_letras_espacadas():
    assert ci._secao_limpa("C H I L E") == "CHILE"
    assert ci._secao_limpa("CHAMPAGN E S & ESPUMANT E S") == "CHAMPAGNES & ESPUMANTES"
    assert ci._secao_limpa("VINHO E CERVEJA") == "VINHO E CERVEJA"


# ---- formatos de página vistos em sites reais (texto de exemplo, sem dados de nenhum lugar) ----

def test_titulo_pequeno_e_o_nome_do_prato_com_preco_e_descricao_embaixo():
    # WordPress com h5: "##### Nome" / "R$48" / descrição. Sem isso, nome e descrição saíam trocados
    html = "<h3>Caipirinhas</h3>" + "".join(f"<h5>{n}</h5><p>R${p}</p><p>{d}</p>" for n, p, d in [
        ("Clássica", 30, "Limão e açúcar"), ("Da Casa", 34, "Caju, gengibre e rapadura"), ("Tropical", 34, "Maracujá e limão cravo"),
        ("Verde", 32, "Limão Taiti e capim santo"), ("Rosa", 32, "Morango e manjericão")])
    r = ci.itens_html(html)
    assert [(i["nome"], i["preco"], i["descricao"]) for i in r] == [
        ("Clássica", 30.0, "Limão e açúcar"), ("Da Casa", 34.0, "Caju, gengibre e rapadura"), ("Tropical", 34.0, "Maracujá e limão cravo"),
        ("Verde", 32.0, "Limão Taiti e capim santo"), ("Rosa", 32.0, "Morango e manjericão")]


def test_nomes_em_lista_e_precos_em_lista_so_pareiam_quando_a_quantidade_bate():
    linhas = ["§§Doses", "Uísque A ...", "Uísque B ...", "Uísque C ..", "R$ 30,00", "R$ 38,00", "R$ 35,00",
              "§§Cervejas", "Cerveja 1 330ml", "Cerveja 2 600ml", "R$ 13,00 R$ 21,00",
              "§§Outros", "Licor X", "Licor Y", "Licor Z", "R$ 17,00", "R$ 18,00",           # 3 nomes, 2 preços: não pareia
              "§§Porções", "Batata frita R$ 30,00", "Mandioca frita R$ 32,00"]
    r = ci.itens_de_linhas(linhas)
    assert [(i["nome"], i["preco"]) for i in r] == [("Uísque A", 30.0), ("Uísque B", 38.0), ("Uísque C", 35.0),
                                                    ("Cerveja 1 330ml", 13.0), ("Cerveja 2 600ml", 21.0),
                                                    ("Batata frita", 30.0), ("Mandioca frita", 32.0)]


def test_linha_quebrada_no_meio_do_prato_e_texto_de_apresentacao_da_secao():
    linhas = ["§§Quentes", "YAKISSOBA Legumes 56,00", "CURRY Arroz colorido com legumes 49,00", "e curry",
              "BIFUM Macarrão de arroz com legumes,", "cogumelos e curry 68,00", "ROLINHO primavera de 28,00", "legumes 3 unidades",
              "§§Doces", "Por unidade, no balcão. Pergunte pelos sabores do dia, que mudam toda semana conforme a estação.",
              "Cannoli R$ 10,00", "Mousse R$ 12,00"]
    r = {i["nome"]: i for i in ci.itens_de_linhas(linhas)}
    assert r["CURRY Arroz colorido com legumes e curry"]["preco"] == 49.0
    assert r["BIFUM Macarrão de arroz com legumes, cogumelos e curry"]["preco"] == 68.0
    assert r["ROLINHO primavera de legumes 3 unidades"]["preco"] == 28.0
    assert r["Cannoli"]["descricao"] == "" and r["ROLINHO primavera de legumes 3 unidades"]["descricao"] == ""   # apresentação não vira descrição


def test_descricao_de_varias_linhas_nao_empurra_o_nome_para_fora():
    linhas = ["§§Cervejas"]
    for n, p in [("Belga Dubbel 750ml", 160), ("Belga Tripel 750ml", 180), ("Pilsen 473ml", 25), ("Stout 473ml", 38)]:
        linhas += [n, "Cerveja de cor escura, com tendência ao rubi. É", "produzida com seis maltes, que dão aroma rico.",
                   "Notas de mel, amêndoas e chocolate.", f"R$ {p}"]
    linhas += ["§§Drinks", "GIN TÔNICA", "O sabor do gin com a água tônica neste drink simples e refrescante de sempre.", "R$ 35",
               "Negroni", "Gin, vermute e bitter, envelhecido em barril de carvalho por pelo menos um mês.", "R$ 38",
               "Água de coco", "R$ 18", "Política de privacidade · Utilizamos cookies para melhorar a navegação no site"]
    r = ci.itens_de_linhas(linhas)
    assert [(i["secao"], i["nome"], i["preco"]) for i in r] == [
        ("Cervejas", "Belga Dubbel 750ml", 160.0), ("Cervejas", "Belga Tripel 750ml", 180.0), ("Cervejas", "Pilsen 473ml", 25.0),
        ("Cervejas", "Stout 473ml", 38.0), ("Drinks", "Gin Tônica", 35.0), ("Drinks", "Negroni", 38.0), ("Drinks", "Água de coco", 18.0)]
    assert r[0]["descricao"].startswith("Cerveja de cor escura") and r[-1]["descricao"] == ""   # aviso de cookies não é descrição
