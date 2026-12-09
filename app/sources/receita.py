"""Amplia a base de bares e restaurantes de São Paulo com os dados abertos da Receita Federal (CNPJ) + endereços do IBGE (CNEFE).

PRIVACIDADE (regra central deste módulo):
  * o CNPJ é usado só na MEMÓRIA, para ligar os arquivos da Receita entre si, e nunca é gravado: os registros de saída
    não têm campo de CNPJ, e `validar_privacidade` aborta se qualquer padrão de CNPJ/CPF/e-mail aparecer;
  * não usamos razão social (em MEI costuma conter o CPF da pessoa), e-mail, telefone (pode ser pessoal) nem sócios;
  * por padrão ficam de fora empresários individuais e MEIs: muitos funcionam na casa da própria pessoa, e o endereço
    seria o endereço residencial dela (`incluir_individuais=True` só para testes).
Guardamos apenas: nome fantasia, tipo, endereço comercial, bairro, CEP e a coordenada (IBGE CNEFE).

Fluxo: Estabelecimentos (filtro SP + CNAE 5611xxx + ativo) -> Empresas (natureza jurídica) -> Simples (MEI)
       -> CNEFE (CEP + número -> latitude/longitude) -> registros `Lugar` com fonte "receita".
"""
import csv
import hashlib
import io
import re
import unicodedata
import zipfile
from math import ceil, cos, radians
import httpx
from .. import escala

RECEITA = "https://arquivos.receitafederal.gov.br/public.php/webdav"
TOKEN = "YggdBLfdninEJX9"   # token do compartilhamento público oficial da Receita (não é segredo)
CNEFE_SP = ("https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/"
            "Arquivos_CNEFE/CSV/UF/35_SP.zip")
MUNICIPIO_SP_RFB = "7107"          # código da Receita para São Paulo (padrão quando nenhum município é informado)
MUNICIPIO_SP_IBGE = "3550308"      # código do IBGE para São Paulo
# CNAE -> (tipo, culinária). O `tipo` só pode ser "restaurante" ou "bar" (a API valida isso); o ramo detalhado vai em extra.cnae e
# vira categoria em cobertura_config.yml. Os CNAEs que entram na coleta são os de `cnaes_alvo` (app/escala.py); aqui só se classifica.
CNAE_TIPO = {"5611201": ("restaurante", ""), "5611203": ("restaurante", "Lanchonete"),
             "5611202": ("bar", ""), "5611204": ("bar", ""), "5611205": ("bar", ""),
             "5612100": ("restaurante", ""), "5620104": ("restaurante", ""),
             "4721102": ("restaurante", ""), "4721103": ("restaurante", ""), "4721104": ("restaurante", ""),
             "4723700": ("bar", ""), "9329801": ("bar", ""), "9329899": ("bar", "")}
# Sem endereço de atendimento ao público: o endereço da Receita é o cadastro, não um ponto onde o cliente vai (ambulantes, consumo domiciliar).
SEM_PONTO_FIXO = {"5612100", "5620104"}
# CNAEs "guarda-chuva" (recreação e lazer em geral; comércio de bebidas em geral): só entram se o NOME indicar bar, balada ou adega.
# Sem isso, uma arena de paintball ou uma distribuidora virariam "bar" no mapa. Os descartados são contados no resumo.
EXIGE_NOME = {
    "9329899": r"\b(bar|pub|lounge|boate|balada|club|clube|casa de shows?|choperia|cervejaria|karaoke|danceteria|baile|samba|sertanejo|forro|pagode|rooftop)\b",
    "4723700": r"\b(adega|conveniencia|emporio|choperia|cervejaria|cerveja|chopp?|vinhos?|wine|boteco|bar|pub)\b",
}
INDIVIDUAIS = {"2135"}             # natureza jurídica: Empresário (Individual)
_MINUSCULAS = {"de", "da", "do", "das", "dos", "e", "em", "a", "o", "na", "no", "para"}


def sem_acento(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()


def nome_confere(cnae: str, nome: str) -> bool:
    """False se o CNAE é guarda-chuva e o nome não indica bar/balada/adega."""
    rx = EXIGE_NOME.get(cnae)
    return not rx or bool(re.search(rx, re.sub(r"[^a-z0-9 ]", " ", sem_acento(nome))))


def normalizar_municipio(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", sem_acento(s).upper())).strip()


def resolver_municipios(linhas_receita, municipios) -> dict:
    """Acha o código da Receita (≠ IBGE) de cada município pelo NOME, na tabela Municipios.zip da Receita (linhas `"7107";"SAO PAULO"`).
    Nome igual em outros estados gera mais de um código: tudo bem, a UF = SP é conferida linha a linha. Nome que não aparece: erro (nunca
    se pula um município em silêncio). Retorna {codigo_receita: (ibge, nome)}."""
    por_nome = {}
    for c in linhas_receita:
        if len(c) >= 2:
            por_nome.setdefault(normalizar_municipio(c[1]), []).append(c[0].strip())
    achados, faltam = {}, []
    for m in municipios:
        codigos = por_nome.get(normalizar_municipio(m.nome), [])
        if not codigos:
            faltam.append(f"{m.nome} ({m.ibge})")
        for cod in codigos:
            achados[cod] = (m.ibge, m.nome)
    if faltam:
        raise RuntimeError("município(s) sem código na tabela da Receita: " + ", ".join(faltam) + ". Confira o nome em app/escala.py (NOMES_IBGE).")
    return achados


def titulo(s: str) -> str:
    """'RUA AUGUSTA DO CENTRO' -> 'Rua Augusta do Centro'."""
    palavras = re.sub(r"\s+", " ", (s or "").strip()).lower().split(" ")
    return " ".join(p if (i and p in _MINUSCULAS) else p[:1].upper() + p[1:] for i, p in enumerate(palavras)).strip()


def cep_fmt(c: str) -> str:
    c = re.sub(r"\D", "", c or "")
    return f"{c[:5]}-{c[5:]}" if len(c) == 8 else ""


def _linhas_zip(caminho: str):
    """Linhas (bytes) do 1º arquivo de um .zip, em streaming (sem descompactar para o disco)."""
    z = zipfile.ZipFile(caminho)
    with z.open(z.namelist()[0]) as f:
        yield from f


def _campos(linha: bytes) -> list[str]:
    return next(csv.reader([linha.decode("latin-1")], delimiter=";", quotechar='"'))


def ler_tabela_zip(caminho_zip: str) -> list[list[str]]:
    """Tabela de referência pequena e pública (ex.: Municipios.zip, linhas `"7107";"SAO PAULO"`) -> lista de linhas de campos."""
    return [_campos(l) for l in _linhas_zip(caminho_zip) if l.strip()]


_SP = b';"SP";"'
_RX_MUN = re.compile(rb';"SP";"(\d{4})";')


def filtrar_estabelecimentos(caminho_zip: str, municipios_rfb=None, cnaes=None) -> dict:
    """Estabelecimentos ativos dos CNAEs pedidos, nos municípios pedidos (códigos DA RECEITA), com nome fantasia.
    Sem argumentos: só São Paulo e os CNAEs 5611xxx (comportamento antigo). Devolve {(basico, ordem): dados}.
    O CNPJ fica só como chave em memória."""
    codigos = {str(c) for c in (municipios_rfb or (MUNICIPIO_SP_RFB,))}
    alvo_cnaes = set(cnaes or escala.CNAES_LEGADO)
    desconhecidos = alvo_cnaes - set(CNAE_TIPO)
    if desconhecidos:
        raise ValueError(f"CNAE sem classificação em receita.CNAE_TIPO: {sorted(desconhecidos)}")
    achados = {}
    for linha in _linhas_zip(caminho_zip):
        if _SP not in linha:                        # filtro barato antes de interpretar o CSV
            continue
        m = _RX_MUN.search(linha)
        if not m or m.group(1).decode() not in codigos:
            continue
        c = _campos(linha)
        if len(c) < 21 or c[19] != "SP" or c[20] not in codigos or c[5] != "02" or c[11] not in alvo_cnaes:
            continue
        fantasia = c[4].strip()
        if not fantasia or re.search(r"\d{9,}", fantasia):   # sem nome comercial (ou nome com número de documento): descarta
            continue
        achados[(c[0], c[1])] = {"fantasia": fantasia, "cnae": c[11], "inicio": c[10][:4], "tipo_log": c[13], "logradouro": c[14],
                                 "numero": c[15], "bairro": c[17], "cep": c[18], "mun": c[20]}
    return achados


def anexar_natureza(caminho_zip: str, cands: dict) -> None:
    """Empresas: só a natureza jurídica. Razão social, capital etc. NÃO são lidos."""
    basicos = {k[0] for k in cands}
    nat = {}
    for linha in _linhas_zip(caminho_zip):
        b = linha[1:9].decode("latin-1")
        if b in basicos:
            c = _campos(linha)
            nat[b] = c[2]
    for (b, _), d in cands.items():
        if b in nat:
            d["natureza"] = nat[b]


def anexar_mei(caminho_zip: str, cands: dict) -> None:
    """Simples: marca MEI vigente (opção 'S' sem data de exclusão)."""
    basicos = {k[0] for k in cands}
    mei = set()
    for linha in _linhas_zip(caminho_zip):
        b = linha[1:9].decode("latin-1")
        if b in basicos:
            c = _campos(linha)
            if len(c) >= 7 and c[4] == "S" and c[6] in ("", "0", "00000000"):
                mei.add(b)
    for (b, _), d in cands.items():
        d["mei"] = b in mei


def _num(s: str):
    m = re.match(r"\s*(\d+)", s or "")
    return int(m.group(1)) if m else None


def indexar_cnefe(caminho_zip: str, ceps: set[str], municipios_ibge=None):
    """CNEFE: para os CEPs pedidos (nos municípios do IBGE pedidos; padrão: São Paulo), {(cep, numero): (lat, lon)} e {cep: (lat, lon)} (centro do CEP)."""
    cods = {str(c) for c in (municipios_ibge or (MUNICIPIO_SP_IBGE,))}
    z = zipfile.ZipFile(caminho_zip)
    pontos, por_cep = {}, {}
    with z.open(z.namelist()[0]) as f:
        txt = io.TextIOWrapper(f, encoding="utf-8", errors="replace", newline="")
        for r in csv.DictReader(txt, delimiter=";"):
            cep = r.get("CEP", "")
            if cep not in ceps or r.get("COD_MUNICIPIO") not in cods:
                continue
            try:
                ll = (float(r["LATITUDE"]), float(r["LONGITUDE"]))
            except (KeyError, ValueError):
                continue
            n = _num(r.get("NUM_ENDERECO", ""))
            if n is not None:
                pontos.setdefault((cep, n), []).append(ll)
            por_cep.setdefault(cep, []).append(ll)
    media = lambda ps: (sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps))
    return {k: media(v) for k, v in pontos.items()}, {k: media(v) for k, v in por_cep.items()}


def montar_registros(cands: dict, exato: dict, centro: dict, incluir_individuais: bool = False, municipios: dict | None = None, exigir_natureza: bool = False):
    """Candidatos -> registros `Lugar`. Sem CNPJ, sem razão social, sem telefone, sem e-mail. Retorna (registros, estatisticas).
    `municipios` = {codigo_receita: (ibge, nome)}: grava o município em extra. `exigir_natureza`: descarta quem ficou sem natureza jurídica
    (rodada que não leu TODOS os arquivos de Empresas não pode saber se é empresário individual, e o endereço dele pode ser a casa dele)."""
    st = {"candidatos": len(cands), "individuais_excluidos": 0, "sem_coordenada": 0, "coord_exata": 0, "coord_aproximada": 0, "descartados_privacidade": 0,
          "sem_natureza": 0, "cnae_generico_descartado": 0, "por_municipio": {}}
    out, vistos = [], set()
    for d in cands.values():
        if not incluir_individuais and (d.get("natureza") in INDIVIDUAIS or d.get("mei")):
            st["individuais_excluidos"] += 1
            continue
        if exigir_natureza and not incluir_individuais and d.get("natureza") is None:
            st["sem_natureza"] += 1
            continue
        if not nome_confere(d["cnae"], d["fantasia"]):
            st["cnae_generico_descartado"] += 1
            continue
        cep, n = d["cep"], _num(d["numero"])
        ll, aprox = (exato.get((cep, n)), False) if n is not None else (None, False)
        if ll is None:
            ll, aprox = centro.get(cep), True
        if ll is None:
            st["sem_coordenada"] += 1
            continue
        st["coord_aproximada" if aprox else "coord_exata"] += 1
        nome = titulo(d["fantasia"])
        rua = " ".join(x for x in (titulo(d["tipo_log"]), titulo(d["logradouro"])) if x)
        endereco = f"{rua}, {d['numero'].strip()}" if d["numero"].strip() and d["numero"].strip().upper() not in ("S/N", "SN") else rua
        fid = hashlib.sha1(f"{cep}|{n}|{nome.lower()}".encode(), usedforsecurity=False).hexdigest()[:16]   # derivado de dados públicos do endereço, NÃO do CNPJ
        if fid in vistos:
            continue
        vistos.add(fid)
        tipo, cul = CNAE_TIPO[d["cnae"]]
        reg = {"fonte": "receita", "fonte_id": fid, "tipo": tipo, "nome": nome, "culinaria": cul, "lat": round(ll[0], 6), "lon": round(ll[1], 6),
               "endereco": endereco, "bairro": titulo(d["bairro"]), "cep": cep_fmt(cep), "telefone": "", "site": "", "horario": "",
               "extra": {"cnae": d["cnae"], "inicio_atividade": d["inicio"], "coordenada_aproximada": aprox,
                         "origem": "Receita Federal (dados abertos) + IBGE CNEFE"}}
        if d["cnae"] in SEM_PONTO_FIXO:
            reg["extra"]["sem_ponto_fixo"] = True
        if municipios and d.get("mun") in municipios:
            ibge, mun_nome = municipios[d["mun"]]
            reg["extra"]["municipio_ibge"], reg["extra"]["municipio"] = ibge, mun_nome
        if tem_dado_pessoal(reg):   # nome/endereço com '@', documento etc.: descarta o registro (e conta) em vez de derrubar a coleta
            st["descartados_privacidade"] += 1
            continue
        if "municipio_ibge" in reg["extra"]:
            st["por_municipio"][reg["extra"]["municipio_ibge"]] = st["por_municipio"].get(reg["extra"]["municipio_ibge"], 0) + 1
        out.append(reg)
    return out, st


_PADROES = [("CNPJ", re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")),
            ("CPF", re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")),
            ("e-mail", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
            ("arroba (e-mail ou perfil)", re.compile(r"@")),
            ("número longo", re.compile(r"\d{9,}"))]


def validar_privacidade(registros: list[dict]) -> None:
    """Trava final: aborta (ValueError) se algum registro tiver CNPJ, CPF, e-mail ou número longo em QUALQUER campo."""
    chaves_proibidas = {"cnpj", "cnpj_basico", "razao_social", "email", "socios", "cpf"}
    for r in registros:
        achou = chaves_proibidas & {k.lower() for k in r} | chaves_proibidas & {k.lower() for k in (r.get("extra") or {})}
        if achou:
            raise ValueError(f"campo proibido no registro {r.get('fonte_id')}: {sorted(achou)}")
        # `fonte_id` é um hash hexadecimal do endereço (pode conter 10 dígitos seguidos por acaso): não entra na busca por números
        texto = " ".join(str(v) for k, v in r.items() if k not in ("fonte_id", "fonte") and not isinstance(v, (dict, float, int))) \
            + " " + " ".join(str(v) for v in (r.get("extra") or {}).values())
        for nome, rx in _PADROES:
            if nome == "número longo":
                texto_sem_cep = re.sub(r"\d{5}-\d{3}", "", texto)
                if rx.search(texto_sem_cep):
                    raise ValueError(f"número longo suspeito em {r.get('fonte_id')}")
            elif rx.search(texto):
                raise ValueError(f"possível {nome} no registro {r.get('fonte_id')}")


def tem_dado_pessoal(registro: dict) -> bool:
    try:
        validar_privacidade([registro])
        return False
    except ValueError:
        return True


def mesclar_com_osm(registros: list[dict], osm: list[dict], raio_m: float | None = None):
    """Remove da lista os que já existem no OSM (mesmo lugar: nome parecido e a menos de `raio_m`, ou mesmo CEP e nome quase igual).
    `raio_m` padrão: `escala.raio_dedup_metros` do cobertura_config.yml (35 m). Devolve (novos, confirmados_do_osm: [fonte_id do OSM])."""
    from difflib import SequenceMatcher
    from .vincular import dist_m, norm
    raio_m = escala.carregar().raio_dedup_metros if raio_m is None else raio_m
    passos = max(1, ceil(raio_m / 100))            # a grade tem células de ~111 m: raios maiores olham mais células vizinhas
    grade = {}
    for l in osm:
        if l.get("lat") is not None:
            grade.setdefault((round(l["lat"], 3), round(l["lon"], 3)), []).append({**l, "_n": norm(l["nome"])})
    novos, confirmados = [], set()
    for r in registros:
        n = norm(r["nome"])
        casou = None
        for i in range(-passos, passos + 1):
            for j in range(-passos, passos + 1):
                for l in grade.get((round(r["lat"] + i * 0.001, 3), round(r["lon"] + j * 0.001, 3)), []):
                    sim = SequenceMatcher(None, n, l["_n"]).ratio()
                    d = dist_m(r["lat"], r["lon"], l["lat"], l["lon"])
                    if (d <= raio_m and sim >= 0.6) or (r["cep"] and l.get("cep") == r["cep"] and sim >= 0.85):
                        casou = l
                        break
                if casou:
                    break
            if casou:
                break
        if casou:
            confirmados.add(casou["fonte_id"])
        else:
            novos.append(r)
    return novos, sorted(confirmados)


def baixar(url: str, destino: str, auth=None, timeout=600, parar=None) -> int:
    """Baixa em streaming para o disco (IPv4). Retorna o tamanho em bytes. `parar` (threading.Event): se for acionado, interrompe o download."""
    total = 0
    cli = httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": "TurizBot/1.0 (+https://github.com/felponesx/Turiz)"},
                       transport=httpx.HTTPTransport(local_address="0.0.0.0", retries=2))  # nosec B104 - é o endereço LOCAL de saída (força IPv4), não um servidor escutando
    with cli.stream("GET", url, auth=auth) as r:
        r.raise_for_status()
        with open(destino, "wb") as f:
            for pedaco in r.iter_bytes(1 << 20):
                if parar is not None and parar.is_set():
                    raise InterruptedError("download cancelado")
                f.write(pedaco)
                total += len(pedaco)
    return total
