"""Zona de São Paulo (Centro, Norte, Sul, Leste, Oeste) pelo nome do bairro, no uso popular (o Itaim Bibi é "Zona Sul", por exemplo).

Não é o limite oficial da prefeitura. Bairro fora da tabela cai na regra geométrica (direção a partir da Praça da Sé). A mesma tabela vai para o app
(frontend/patch_visual_v2.py), para o guia de bairro/zona e o ranking dos badalados concordarem."""
import math
import unicodedata

SE = (-23.5505, -46.6333)
BAIRROS = {
    "Centro": ["se", "republica", "consolacao", "bela vista", "liberdade", "santa cecilia", "bom retiro", "luz", "higienopolis", "vila buarque",
               "campos eliseos", "cambuci", "aclimacao", "centro", "centro historico", "paraiso"],
    "Zona Sul": ["itaim bibi", "vila olimpia", "moema", "brooklin", "campo belo", "vila nova conceicao", "indianopolis", "santo amaro", "jabaquara", "saude",
                 "vila mariana", "ipiranga", "cerqueira cesar", "jardim paulista", "jardim america", "cidade moncoes", "chacara santo antonio", "interlagos",
                 "cursino", "planalto paulista", "vila clementino", "ibirapuera", "jardim europa", "morumbi", "vila andrade", "campo limpo", "capao redondo",
                 "socorro", "cidade jardim", "chacara flora", "pedreira", "jardim luzitania", "bosque da saude", "mirandopolis", "vila gumercindo"],
    "Zona Oeste": ["pinheiros", "vila madalena", "perdizes", "lapa", "butanta", "alto de pinheiros", "pompeia", "barra funda", "jaguare", "vila leopoldina",
                   "sumare", "agua branca", "vila romana", "sumarezinho", "jardim paulistano", "vila beatriz", "city lapa", "rio pequeno", "raposo tavares",
                   "vila hamburguesa", "ipiranga"],
    "Zona Norte": ["santana", "tucuruvi", "vila guilherme", "casa verde", "freguesia do o", "brasilandia", "mandaqui", "tremembe", "jacana", "vila maria",
                   "vila medeiros", "parada inglesa", "cachoeirinha", "limao", "imirim", "pirituba", "jaragua", "vila nova cachoeirinha"],
    "Zona Leste": ["tatuape", "mooca", "penha", "itaquera", "vila prudente", "belem", "bras", "pari", "analia franco", "vila formosa", "carrao", "sao mateus",
                   "sapopemba", "ermelino matarazzo", "guaianases", "vila carrao", "agua rasa", "belenzinho", "quarta parada", "vila matilde", "artur alvim",
                   "cidade tiradentes", "sao miguel paulista", "vila esperanca", "jardim anália franco", "vila regente feijo"],
}
_IDX = {}
for _z, _l in BAIRROS.items():
    for _b in _l:
        _IDX.setdefault(_b, _z)
_IDX["ipiranga"] = "Zona Sul"


def norm(t) -> str:
    t = unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return " ".join("".join(c if c.isalnum() else " " for c in t).split())


def geometrica(coord) -> str:
    if not coord or len(coord) < 2 or coord[0] is None:
        return ""
    dy = (coord[0] - SE[0]) * 111.0
    dx = (coord[1] - SE[1]) * 111.0 * math.cos(math.radians(SE[0]))
    if math.hypot(dx, dy) <= 3.0:
        return "Centro"
    ang = math.degrees(math.atan2(dy, dx)) % 360
    return "Zona Leste" if ang >= 345 or ang < 45 else "Zona Norte" if ang < 135 else "Zona Oeste" if ang < 200 else "Zona Sul"


def zona_de(bairro, coord=None) -> str:
    return _IDX.get(norm(bairro)) or geometrica(coord)
