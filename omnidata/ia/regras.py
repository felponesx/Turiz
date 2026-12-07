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
PALAVRAS_GASTRO = re.compile(r"\b(restaurante|bar|boteco|cozinha|chef|cardapio|prato|gastronom|comida|bistro|pizzaria|cafe|padaria|hamburguer|hamburgueria|sushi|drinque|coquetel|"
                             r"cantina|lanchonete|churrascaria|confeitaria|doceria|cervejaria|sorveteria|massa|culinaria|menu)", re.I)


class Regras(Provedor):
    nome = "regras"
    modelo = "palavras-chave-v1"

    def disponivel(self, env=None):
        return True, ""

    def classificar(self, texto: str) -> tuple[str, float]:
        t = sem_acento(texto or "").lower()
        for tipo, rx in REGRAS_NOTICIA:
            if re.search(rx, t):
                return tipo, 0.6
        return "outro", 0.3

    def extrair(self, tarefa, texto, contexto=""):
        if tarefa == "classificar_noticia":
            tipo, conf = self.classificar(texto)
            bruto = {"tipo": tipo, "estabelecimentos": [], "bairro": None, "confianca": conf}
        elif tarefa == "extrair_mencao":
            t = sem_acento(texto or "").lower()
            tipo = "premiacao" if re.search(r"premi|michelin", t) else "lista" if re.search(r"\b(melhores|os \d+|as \d+|lista)\b", t) else "recomendacao" if PALAVRAS_GASTRO.search(t) else "outro"
            bruto = {"tipo": tipo, "estabelecimentos": [], "pratos": [], "confianca": 0.4}
        else:
            return ResultadoIA(tarefa, None, self.nome, self.modelo, False, "tarefa não suportada por regras")
        dados, aviso = validar(tarefa, bruto)
        return ResultadoIA(tarefa, dados, self.nome, self.modelo, dados is not None, aviso)
