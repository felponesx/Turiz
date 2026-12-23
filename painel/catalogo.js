window.CATALOGO_BOTS = {
 "camadas": {
  "captacao": "Captação",
  "inteligencia": "Inteligência",
  "qualidade": "Qualidade",
  "enriquecimento": "Enriquecimento",
  "territorial": "Inteligência territorial e recomendações",
  "distribuicao": "Banco e distribuição"
 },
 "bots": [
  {
   "id": "prospeccao",
   "nome": "Prospecção",
   "camada": "captacao",
   "funcao": "Busca estabelecimentos em várias fontes",
   "estado": "parcial",
   "bot_atual": [
    "sites",
    "google"
   ],
   "tarefa": "descobrir_estabelecimento",
   "depende": [
    "oportunidades"
   ],
   "saida": "descoberta"
  },
  {
   "id": "cnpj",
   "nome": "CNPJ",
   "camada": "captacao",
   "funcao": "Identifica empresas ativas (CNAE 5611, extras de alimentação e CNAE secundário) e encerramentos, por dados abertos",
   "estado": "parcial",
   "bot_atual": [
    "receita"
   ],
   "tarefa": "identificar_empresa",
   "depende": [],
   "saida": "descoberta",
   "restricao": "O CNPJ nunca é gravado nem devolvido (regra de privacidade do projeto)"
  },
  {
   "id": "mei",
   "nome": "MEI",
   "camada": "captacao",
   "funcao": "Identificar microempreendedores",
   "estado": "bloqueado",
   "bot_atual": [],
   "tarefa": "identificar_empresa",
   "depende": [],
   "saida": "descoberta",
   "restricao": "MEI costuma ser pessoa física (CPF na razão social). Excluído por privacidade/LGPD; só entra com decisão explícita do dono e base legal"
  },
  {
   "id": "geolocalizacao",
   "nome": "Geolocalização",
   "camada": "captacao",
   "funcao": "Busca por coordenadas, áreas e regiões (OpenStreetMap)",
   "estado": "existente",
   "bot_atual": [
    "osm",
    "geo_scanner"
   ],
   "tarefa": "buscar_por_area",
   "depende": [
    "oportunidades"
   ],
   "saida": "descoberta"
  },
  {
   "id": "busca_territorial",
   "nome": "Busca territorial",
   "camada": "captacao",
   "funcao": "Varre distritos, bairros e ruas",
   "estado": "parcial",
   "bot_atual": [
    "geo_scanner"
   ],
   "tarefa": "buscar_por_area",
   "depende": [
    "oportunidades"
   ],
   "saida": "descoberta",
   "restricao": "Hoje a unidade é o distrito; não existe malha oficial de bairros ou ruas"
  },
  {
   "id": "descoberta",
   "nome": "Descoberta",
   "camada": "captacao",
   "funcao": "Encontra locais ainda não cadastrados",
   "estado": "parcial",
   "bot_atual": [
    "geo_scanner"
   ],
   "tarefa": "descobrir_estabelecimento",
   "depende": [
    "oportunidades"
   ],
   "saida": "descoberta"
  },
  {
   "id": "eventos",
   "nome": "Eventos",
   "camada": "captacao",
   "funcao": "Capta eventos e festivais",
   "estado": "existente",
   "bot_atual": [
    "eventos"
   ],
   "tarefa": "buscar_eventos",
   "depende": [],
   "saida": "evento"
  },
  {
   "id": "imagens",
   "nome": "Imagens",
   "camada": "captacao",
   "funcao": "Encontra fotografias com origem e licença",
   "estado": "existente",
   "bot_atual": [
    "imagens",
    "fotos"
   ],
   "tarefa": "buscar_imagens",
   "depende": [],
   "saida": "imagem"
  },
  {
   "id": "cardapios",
   "nome": "Cardápios",
   "camada": "captacao",
   "funcao": "Identifica menus e pratos",
   "estado": "parcial",
   "bot_atual": [
    "cardapios"
   ],
   "tarefa": "buscar_cardapio",
   "depende": [
    "sites"
   ],
   "saida": "cardapio",
   "restricao": "Hoje acha o link/PDF do cardápio; itens e preços só quando o site publica"
  },
  {
   "id": "sites",
   "nome": "Sites",
   "camada": "captacao",
   "funcao": "Pesquisa sites oficiais",
   "estado": "parcial",
   "bot_atual": [
    "sites",
    "descoberta_sites"
   ],
   "tarefa": "encontrar_site",
   "depende": [],
   "saida": "site"
  },
  {
   "id": "classificador",
   "nome": "Classificador",
   "camada": "inteligencia",
   "funcao": "Identifica categorias",
   "estado": "parcial",
   "bot_atual": [
    "cobertura"
   ],
   "tarefa": "classificar",
   "depende": [],
   "saida": "classificacao",
   "treino": "rótulos de culinária do OSM + decisões de revisão"
  },
  {
   "id": "gastronomia",
   "nome": "Gastronomia",
   "camada": "inteligencia",
   "funcao": "Reconhece especialidades culinárias",
   "estado": "existente",
   "bot_atual": [
    "inteligencia"
   ],
   "tarefa": "classificar",
   "depende": [
    "classificador",
    "cardapios"
   ],
   "saida": "classificacao",
   "restricao": "Regras (tag cuisine do OSM = observado; atividade da Receita = declarado; nome = inferido). Itens de cardápio entram quando o bot de cardápios extrair itens"
  },
  {
   "id": "experiencias",
   "nome": "Experiências",
   "camada": "inteligencia",
   "funcao": "Identifica experiências diferenciadas",
   "estado": "parcial",
   "bot_atual": [
    "inteligencia"
   ],
   "tarefa": "classificar",
   "depende": [
    "classificador"
   ],
   "saida": "classificacao",
   "restricao": "Tags do OSM (música ao vivo, área externa, dieta, acessibilidade...) e palavras do nome; sem leitura de avaliações ou redes"
  },
  {
   "id": "oportunidades",
   "nome": "Oportunidades",
   "camada": "inteligencia",
   "funcao": "Identifica regiões pouco exploradas",
   "estado": "existente",
   "bot_atual": [
    "cobertura"
   ],
   "tarefa": "medir_cobertura",
   "depende": [
    "confiabilidade"
   ],
   "saida": "pontuacao"
  },
  {
   "id": "tendencias",
   "nome": "Tendências",
   "camada": "inteligencia",
   "funcao": "Detecta novidades e tendências",
   "estado": "parcial",
   "bot_atual": [
    "editorial"
   ],
   "tarefa": "detectar_tendencia",
   "depende": [
    "historico"
   ],
   "saida": "sinal",
   "restricao": "Só sinais de notícias classificadas (inauguração, fechamento, tendência...); sem modelo estatístico de tendência"
  },
  {
   "id": "relevancia",
   "nome": "Relevância",
   "camada": "inteligencia",
   "funcao": "Calcula a importância para o TURIZ",
   "estado": "parcial",
   "bot_atual": [
    "editorial"
   ],
   "tarefa": "pontuar_relevancia",
   "depende": [
    "confiabilidade",
    "classificador"
   ],
   "saida": "pontuacao",
   "restricao": "Hoje são contagens editoriais (menções, veículos, prêmios), não uma nota"
  },
  {
   "id": "deduplicador",
   "nome": "Deduplicador",
   "camada": "qualidade",
   "funcao": "Evita estabelecimentos repetidos",
   "estado": "existente",
   "bot_atual": [
    "deduplicador",
    "omnidata"
   ],
   "tarefa": "identificar_duplicidade",
   "depende": [],
   "saida": "relacao"
  },
  {
   "id": "auditor",
   "nome": "Auditor",
   "camada": "qualidade",
   "funcao": "Confere informações e fontes",
   "estado": "existente",
   "bot_atual": [
    "revisor",
    "omnidata"
   ],
   "tarefa": "validar_registro",
   "depende": [],
   "saida": "verificacao"
  },
  {
   "id": "verificador",
   "nome": "Verificador",
   "camada": "qualidade",
   "funcao": "Confirma dados (endereço, coordenadas, existência)",
   "estado": "parcial",
   "bot_atual": [
    "location_check",
    "enriquecimento"
   ],
   "tarefa": "validar_registro",
   "depende": [],
   "saida": "verificacao"
  },
  {
   "id": "verificacao_imagens",
   "nome": "Verificação de imagens",
   "camada": "qualidade",
   "funcao": "Confere se a foto corresponde ao lugar",
   "estado": "existente",
   "bot_atual": [
    "inteligencia",
    "fotos"
   ],
   "tarefa": "validar_imagem",
   "depende": [
    "imagens"
   ],
   "saida": "verificacao",
   "restricao": "Confere licença, crédito, arquivo, filtro de qualidade e se a foto vem do site do próprio lugar; não reconhece o conteúdo da imagem"
  },
  {
   "id": "monitor",
   "nome": "Monitor",
   "camada": "qualidade",
   "funcao": "Detecta alterações em registros já conhecidos",
   "estado": "existente",
   "bot_atual": [
    "omnidata",
    "enriquecimento"
   ],
   "tarefa": "monitorar_mudancas",
   "depende": [
    "historico"
   ],
   "saida": "sinal"
  },
  {
   "id": "confiabilidade",
   "nome": "Confiabilidade",
   "camada": "qualidade",
   "funcao": "Calcula a confiança dos registros (0–100)",
   "estado": "existente",
   "bot_atual": [
    "revisor",
    "omnidata"
   ],
   "tarefa": "pontuar_confiabilidade",
   "depende": [
    "deduplicador"
   ],
   "saida": "pontuacao"
  },
  {
   "id": "contatos",
   "nome": "Contatos",
   "camada": "enriquecimento",
   "funcao": "Telefone e site comerciais públicos",
   "estado": "parcial",
   "bot_atual": [
    "osm",
    "sites",
    "instagram",
    "enriquecimento",
    "descoberta_sites",
    "wikidata",
    "social"
   ],
   "tarefa": "enriquecer",
   "depende": [
    "sites"
   ],
   "saida": "campo",
   "restricao": "Só contato comercial publicado; nada de dado pessoal"
  },
  {
   "id": "precos",
   "nome": "Preços",
   "camada": "enriquecimento",
   "funcao": "Faixas de preço",
   "estado": "parcial",
   "bot_atual": [
    "inteligencia"
   ],
   "tarefa": "enriquecer",
   "depende": [
    "cardapios"
   ],
   "saida": "campo",
   "restricao": "Nunca inventar preço: faixa só com 3+ preços publicados no cardápio. Hoje 0 cardápios têm itens com preço, então nenhum lugar tem faixa"
  },
  {
   "id": "horarios",
   "nome": "Horários",
   "camada": "enriquecimento",
   "funcao": "Funcionamento",
   "estado": "parcial",
   "bot_atual": [
    "osm",
    "enriquecimento",
    "descoberta_sites"
   ],
   "tarefa": "enriquecer",
   "depende": [],
   "saida": "campo"
  },
  {
   "id": "pratos",
   "nome": "Pratos",
   "camada": "enriquecimento",
   "funcao": "Identifica pratos especiais",
   "estado": "parcial",
   "bot_atual": [
    "inteligencia"
   ],
   "tarefa": "enriquecer",
   "depende": [
    "cardapios"
   ],
   "saida": "campo",
   "restricao": "Tag cuisine do OSM e nome; cardápios ainda sem itens extraídos"
  },
  {
   "id": "ambiente",
   "nome": "Ambiente",
   "camada": "enriquecimento",
   "funcao": "Características do local",
   "estado": "parcial",
   "bot_atual": [
    "inteligencia"
   ],
   "tarefa": "enriquecer",
   "depende": [
    "imagens"
   ],
   "saida": "campo",
   "restricao": "Só tags publicadas no OSM (área externa, fumantes, capacidade, Wi-Fi, reserva); não analisa fotos"
  },
  {
   "id": "acessibilidade",
   "nome": "Acessibilidade",
   "camada": "enriquecimento",
   "funcao": "Informações de acessibilidade",
   "estado": "parcial",
   "bot_atual": [
    "osm"
   ],
   "tarefa": "enriquecer",
   "depende": [],
   "saida": "campo"
  },
  {
   "id": "mapa",
   "nome": "Mapa",
   "camada": "territorial",
   "funcao": "Organiza estabelecimentos no território (distrito, coordenadas)",
   "estado": "parcial",
   "bot_atual": [
    "cobertura"
   ],
   "tarefa": "padronizar",
   "depende": [],
   "saida": "campo",
   "restricao": "A unidade é o distrito; não há malha oficial de bairros"
  },
  {
   "id": "cobertura",
   "nome": "Cobertura",
   "camada": "territorial",
   "funcao": "Mede regiões descobertas",
   "estado": "existente",
   "bot_atual": [
    "cobertura"
   ],
   "tarefa": "medir_cobertura",
   "depende": [
    "confiabilidade"
   ],
   "saida": "pontuacao"
  },
  {
   "id": "roteiros",
   "nome": "Roteiros",
   "camada": "territorial",
   "funcao": "Agrupa experiências próximas",
   "estado": "existente",
   "bot_atual": [
    "inteligencia"
   ],
   "tarefa": "agrupar",
   "depende": [
    "relevancia"
   ],
   "saida": "agrupamento",
   "restricao": "Distância em linha reta (até 700 m por trecho), propostas diferentes em cada parada; não calcula rota a pé real"
  },
  {
   "id": "ranking",
   "nome": "Ranking",
   "camada": "territorial",
   "funcao": "Classifica relevância",
   "estado": "parcial",
   "bot_atual": [
    "inteligencia"
   ],
   "tarefa": "pontuar_relevancia",
   "depende": [
    "relevancia"
   ],
   "saida": "pontuacao",
   "restricao": "Ranking de registros mais bem documentados (confiabilidade + completude), não de qualidade gastronômica: o TURIZ ainda não tem avaliações suficientes"
  },
  {
   "id": "recomendacao",
   "nome": "Recomendação",
   "camada": "territorial",
   "funcao": "Alimenta as sugestões do aplicativo",
   "estado": "existente",
   "bot_atual": [
    "inteligencia"
   ],
   "tarefa": "recomendar",
   "depende": [
    "ranking",
    "roteiros"
   ],
   "saida": "recomendacao",
   "treino": "só com dados de qualidade acumulados pelo TURIZ",
   "restricao": "Regras explicadas (afinidade, proximidade, confiabilidade, descoberta) com diversidade; sinais ficam no aparelho"
  },
  {
   "id": "organizador",
   "nome": "Organizador",
   "camada": "distribuicao",
   "funcao": "Padroniza registros",
   "estado": "parcial",
   "bot_atual": [
    "enderecos",
    "mapeamento"
   ],
   "tarefa": "padronizar",
   "depende": [],
   "saida": "campo"
  },
  {
   "id": "atualizador",
   "nome": "Atualizador",
   "camada": "distribuicao",
   "funcao": "Atualiza informações",
   "estado": "parcial",
   "bot_atual": [
    "osm",
    "receita"
   ],
   "tarefa": "padronizar",
   "depende": [
    "organizador"
   ],
   "saida": "campo"
  },
  {
   "id": "historico",
   "nome": "Histórico",
   "camada": "distribuicao",
   "funcao": "Registra as mudanças (campo, valor antigo e novo, fonte)",
   "estado": "existente",
   "bot_atual": [
    "omnidata"
   ],
   "tarefa": "registrar_mudanca",
   "depende": [],
   "saida": "mudanca"
  },
  {
   "id": "publicador",
   "nome": "Publicador",
   "camada": "distribuicao",
   "funcao": "Integra os dados ao aplicativo",
   "estado": "parcial",
   "bot_atual": [
    "turiz_app"
   ],
   "tarefa": "publicar",
   "depende": [
    "confiabilidade"
   ],
   "saida": "publicacao",
   "restricao": "O V2 publica só o que o Revisor marca como publicável, sem duplicados e dentro dos 96 distritos; o app original (Turiz 3) ainda não filtra pela nota"
  }
 ],
 "motores": [
  {
   "id": "reconhecimento",
   "nome": "Motor de reconhecimento",
   "funcao": "Identifica estabelecimentos, imagens, pratos e categorias",
   "estado": "parcial",
   "base_atual": "cobertura/categorias.py (regras) + revisao/dedup.py + omnidata/entidades.py"
  },
  {
   "id": "extracao",
   "nome": "Motor de extração",
   "funcao": "Transforma páginas, PDFs e cardápios em dados estruturados",
   "estado": "parcial",
   "base_atual": "app/sources/sites.py, cardapios.py (JSON-LD, links, PDF) + omnidata/ia (regras, Claude, compatível OpenAI, validados por esquema)"
  },
  {
   "id": "geolocalizacao",
   "nome": "Motor de geolocalização",
   "funcao": "Associa endereço, bairro, distrito e coordenadas",
   "estado": "existente",
   "base_atual": "cobertura/geo.py (GeoSampa) + revisao/localizacao.py"
  },
  {
   "id": "validacao",
   "nome": "Motor de validação",
   "funcao": "Compara informações e calcula confiabilidade",
   "estado": "existente",
   "base_atual": "revisao/score.py"
  },
  {
   "id": "aprendizado",
   "nome": "Motor de aprendizado",
   "funcao": "Registra resultados, erros e correções para treinar modelos",
   "estado": "parcial",
   "base_atual": "contratos/ (resultados padronizados) + decisões humanas de revisão gravadas (control/decisoes.json)"
  }
 ]
};
