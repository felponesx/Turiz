"""Turiz Empreendedor: painel para donos de restaurantes, bares e outros estabelecimentos.

Rotas (todas por empresa, escopadas pelo caminho): api_empresa (cadastro, equipe, mídia, verificação), api_catalogo (pratos, publicações, cupons, campanhas),
api_analitico (eventos anônimos, visão geral, mercado, marketing), api_publico (o que o app do consumidor lê e resgate de cupom)."""


def routers():
    from . import api_analitico, api_catalogo, api_empresa, api_entrada, api_publico
    return [api_entrada.router, api_empresa.router, api_catalogo.router, api_analitico.router, api_analitico.router_evento, api_publico.router]
