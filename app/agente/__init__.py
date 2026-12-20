"""Agente próprio do TURIZ: substitui o Gemini sem chave de API, sem custo e sem enviar dado a terceiros.

O que faz (tudo local, determinístico e testável):
  busca.py - entende buscas de eventos em linguagem natural: corrige erros de digitação, expande sinônimos e gírias ("rolê", "barato",
             "de graça"), mostra o que corrigiu e o que assumiu, e entrega filtros validados (nunca inventa evento).
  foto.py  - julga a foto (fotografia x logotipo/arte) e acha a caixa do assunto principal por análise de imagem, para o recorte 4:3.
  muse.py  - monta os pedidos para o Muse (omnidata/muse.py) e confere o que volta.

Limite honesto: é um agente de REGRAS e análise de imagem, não um modelo de linguagem. Ele não "entende" frases livres como um LLM; em troca
é previsível, grátis e auditável. Quando uma frase fugir do que ele reconhece, a busca cai em texto livre e a interpretação mostra isso."""
