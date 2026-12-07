# Resumo da coleta Receita + IBGE

Gerado em 2026-12-07 17:51 (UTC), pasta da Receita **2026-11**. Escopo: capital e estado de São Paulo. Regras de inclusão: `app/sources/ampliacao.py` (aprovadas em 07/12/2026).

**Registros gravados: 205770** (capital 75262; demais municípios 130508; só os ativos: inativos ficam guardados e marcados)

## Capital (São Paulo)

**Listados: 75262** (Receita ativos: 56399; IBGE Censo 2022: 18863; arquivos com 75262 registros, inativos incluídos)

- Universo da Receita (ativos, CNAE principal): 5611 restaurantes/lanchonetes/bares 80010 (sem nome fantasia: 55315); outros CNAEs de alimentação 83923 (sem nome: 75735)
- Entraram: empresa com nome 39882; MEI em endereço comercial 2755; empresa sem nome fantasia 13762 (com nome descrito pelo IBGE: 3185)
- Ficaram de fora (só contados): MEI sem nome fantasia 111196; MEI com moradia no endereço 1537; MEI cujo endereço o IBGE não registra como estabelecimento 4252; sem nome em endereço residencial 2636; sem nome e sem natureza jurídica conhecida 0; sem coordenada 3692; trava de privacidade 12; repetidos no mesmo endereço 2644
- Coordenada exata (CEP + número): 39678; aproximada (centro do CEP): 16721
- IBGE Censo 2022: comércio de comida descrito 68724; listados 18863 (nome só genérico, como "Bar": 9191); já representados pela Receita no mesmo endereço 19702; endereço com moradia 25709; já no OSM 486
- Incremental da Receita: 37233 novos, 107 atualizados, 0 ausentes da base ativa (mantidos e marcados, nunca apagados)

## Demais municípios do estado

**Listados: 130508** (Receita ativos: 89224; IBGE Censo 2022: 41284; arquivos com 130508 registros, inativos incluídos)

- Universo da Receita (ativos, CNAE principal): 5611 restaurantes/lanchonetes/bares 207236 (sem nome fantasia: 159830); outros CNAEs de alimentação 192532 (sem nome: 176925)
- Entraram: empresa com nome 62676; MEI em endereço comercial 7547; empresa sem nome fantasia 19001 (com nome descrito pelo IBGE: 4442)
- Ficaram de fora (só contados): MEI sem nome fantasia 308791; MEI com moradia no endereço 6488; MEI cujo endereço o IBGE não registra como estabelecimento 13659; sem nome em endereço residencial 3673; sem nome e sem natureza jurídica conhecida 0; sem coordenada 10377; trava de privacidade 18; repetidos no mesmo endereço 2992
- Coordenada exata (CEP + número): 59942; aproximada (centro do CEP): 29282
- IBGE Censo 2022: comércio de comida descrito 173527; listados 41284 (nome só genérico, como "Bar": 15103); já representados pela Receita no mesmo endereço 49161; endereço com moradia 60205; já no OSM 0
- Incremental da Receita: 89224 novos, 0 atualizados, 0 ausentes da base ativa (mantidos e marcados, nunca apagados)

Não são gravados: CNPJ, razão social, telefone, e-mail, sócios. MEI sem nome fantasia e MEI com moradia no endereço nunca são listados. A trava de privacidade passou.
