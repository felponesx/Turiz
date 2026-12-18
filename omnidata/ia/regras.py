"""Provedor sem modelo: regras de palavras-chave, determinístico e sem custo. É o padrão enquanto nenhuma IA está configurada."""
import re

from revisao.texto import sem_acento
from .base import Provedor, ResultadoIA, validar

# ordem importa: a primeira regra que casar vence
REGRAS_NOTICIA = [
    ("fechamento", r"\b(fecha(ra|m|ou)? as portas|encerra(ra|m|ou)? as atividades|fechou|fechara|fechamento|despede|ultimo dia de funcionamento|encerramento)\b"),
    ("mudanca_endereco", r"\b(muda(ra|m|ou)? de endereco|novo endereco|muda(ra|m|ou)? para a rua|troca de endereco|se muda)\b"),
    ("novo_chef", r"\b(novo chef|nova chef|assume a cozinha|assume o comando da cozinha|chef assume)\b"),
    ("premiacao", r"\b(premi(o|ado|ada|acao)|estrela michelin|estrelas michelin|michelin|melhores do ano|eleito|eleita|ganha(dor|dora)?)\b"),
    ("expansao", r"\b(nova unidade|segunda unidade|terceira unidade|expande|expansao|abre filial|mais uma unidade)\b"),
    ("inauguracao", r"\b(inaugura(cao|do|da|m|ra)?|abre (as portas|hoje|amanha|nesta|neste|na|no|em)|recem[- ]aberto|novo restaurante|nova casa|abriu|chega a sao paulo|estreia)\b"),
    ("mudanca_cardapio", r"\b(novo cardapio|cardapio novo|muda o cardapio|renova o cardapio|menu de (verao|inverno|outono|primavera))\b"),
    ("novo_prato", r"\b(novo prato|prato novo|lanca(m)? (o )?prato|novidade no cardapio|sobremesa nova)\b"),
    ("evento", r"\b(festival|feira|evento|show|degustacao|jantar especial|harmonizacao|festa)\b"),
    ("tendencia", r"\b(tendencia|moda|febre|onda de|virou hit|cada vez mais)\b"),
]
PALAVRAS_GASTRO = re.compile(r"\b(restaurantes?|bares|bar|botecos?|botequins?|cozinhas?|chefs?|cardapios?|pratos?|gastronomi\w*|comidas?|bistros?|pizzarias?|cafes?|"
                             r"cafeterias?|padarias?|hamburguer\w*|sushis?|drinques?|drinks?|coqueteis|coquetel|cantinas?|lanchonetes?|churrascarias?|"
                             r"confeitarias?|docerias?|cervejarias?|sorveterias?|massas|culinari\w*|menus?|lanchonetes?|food ?trucks?|feijoadas?|pizzas?)\b", re.I)
# ---- notícias de FESTIVAIS e shows (categoria "festivais"): anúncios de turnê, line-up, venda de ingressos ----
PALAVRAS_SHOW = re.compile(r"\b(turne|turnes|tour|show|shows|festival|festivais|line ?up|ingressos?|pre ?venda|apresentacao|apresentacoes|"
                           r"concerto|rock in rio|lollapalooza|the town|primavera sound|tomorrowland|carnaval|reveillon|sao joao)\b", re.I)
REGRAS_FESTIVAL = [
    ("ingressos", r"\b(ingressos?|pre ?venda|venda geral|vendas? (de )?ingressos|ja (estao )?a venda)\b"),
    ("turne", r"\b(turne|turnes|tour|volta ao brasil|vem ao brasil|shows? no brasil|shows? em sao paulo|anuncia shows?|datas? no brasil)\b"),
    ("festival", r"\b(festival|festivais|line ?up|atracoes|rock in rio|lollapalooza|the town|primavera sound|tomorrowland|carnaval|reveillon)\b"),
]
# prêmios gastronômicos recorrentes: a notícia que os cita ganha a etiqueta `premio` (só etiqueta, sem inventar resultado)
PREMIOS = [
    ("Guia Michelin", r"\b(guia )?michelin\b|\bbib gourmand\b"),
    ("Comida di Buteco", r"\bcomida di buteco\b"),
    ("50 Best", r"\b(world'?s|latin america'?s) 50 best\b|\b50 best\b"),
    ("Veja Comer & Beber", r"\b(premio|guia) veja (sao paulo )?comer (e|&) beber\b|\bveja comer (e|&) beber\b"),
    ("Prêmio Bar", r"\bpremio (bares?|melhores bares)\b"),
]


def classificar_festival(texto: str) -> tuple[str, float]:
    titulo = (texto or "").partition("\n")[0]
    for alvo, conf in ((titulo, 0.6), (texto or "", 0.45)):
        t = sem_acento(alvo).lower()
        for tipo, rx in REGRAS_FESTIVAL:
            if re.search(rx, t):
                return tipo, conf
    return "outro", 0.3


def premio_citado(texto: str):
    t = sem_acento(texto or "").lower().replace("’", "'")
    for nome, rx in PREMIOS:
        if re.search(rx, t):
            return nome
    return None


DIA_DA_SEMANA = re.compile(r"\b(segunda|terca|quarta|quinta|sexta)[- ]feiras?\b")    # "sexta-feira" não é feira


class Regras(Provedor):
    nome = "regras"
    modelo = "palavras-chave-v3"

    def disponivel(self, env=None):
        return True, ""

    def classificar(self, texto: str) -> tuple[str, float]:
        """A 1ª linha (título) decide; o resto do texto só entra se o título não disser nada (e com confiança menor)."""
        titulo = (texto or "").partition("\n")[0]
        for alvo, conf in ((titulo, 0.6), (texto or "", 0.45)):
            t = DIA_DA_SEMANA.sub(" ", sem_acento(alvo).lower())
            for tipo, rx in REGRAS_NOTICIA:
                if re.search(rx, t):
                    return tipo, conf
        return "outro", 0.3

    def extrair(self, tarefa, texto, contexto=""):
        if tarefa == "classificar_noticia":
            tipo, conf = self.classificar(texto)
            bruto = {"tipo": tipo, "estabelecimentos": [], "bairro": None, "confianca": conf}
        elif tarefa == "extrair_mencao":
            t = DIA_DA_SEMANA.sub(" ", sem_acento(texto or "").lower())
            tipo = "premiacao" if re.search(r"premi|michelin", t) else "lista" if re.search(r"\b(melhores|os \d+|as \d+|lista)\b", t) else "recomendacao" if PALAVRAS_GASTRO.search(t) else "outro"
            bruto = {"tipo": tipo, "estabelecimentos": [], "pratos": [], "confianca": 0.4}
        else:
            return ResultadoIA(tarefa, None, self.nome, self.modelo, False, "tarefa não suportada por regras")
        dados, aviso = validar(tarefa, bruto)
        return ResultadoIA(tarefa, dados, self.nome, self.modelo, dados is not None, aviso)
