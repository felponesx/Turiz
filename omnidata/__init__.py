"""TURIZ OMNIDATA: motor de descoberta, captação, proveniência, verificação e inteligência gastronômica de São Paulo.

Camada nova e independente: lê `data/*` (o que os bots existentes já captam), escreve só em `data/omnidata/` e no banco (tabelas da
migração 0004). Não altera `data/lugares.json`, não apaga registros e não troca módulos que já funcionam (Receita, OSM, Geo Scanner,
eventos v2, Revisor, Cobertura, Mapeamento continuam iguais).

Módulos: fontes (Source Registry), rede (HTTP seguro), feeds (RSS/Atom), editorial e noticias, enriquecimento (sites oficiais),
social (adaptadores oficiais), ia (adaptadores de IA), entidades (resolução), proveniencia, qualidade, mudancas, insights,
recomendacoes, sugestoes (indicações), monitoramento e motor (orquestração)."""
DADOS_PADRAO = "data"
PASTA = "omnidata"
