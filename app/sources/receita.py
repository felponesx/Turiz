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
import zipfile
from math import cos, radians
import httpx

RECEITA = "https://arquivos.receitafederal.gov.br/public.php/webdav"
TOKEN = "YggdBLfdninEJX9"   # token do compartilhamento público oficial da Receita (não é segredo)
CNEFE_SP = ("https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/"
            "Arquivos_CNEFE/CSV/UF/35_SP.zip")
MUNICIPIO_SP_RFB = "7107"          # código da Receita para São Paulo
MUNICIPIO_SP_IBGE = "3550308"      # código do IBGE para São Paulo
CNAE_TIPO = {"5611201": ("restaurante", ""), "5611203": ("restaurante", "Lanchonete"),
             "5611202": ("bar", ""), "5611204": ("bar", ""), "5611205": ("bar", "")}
# CNAEs adicionais de alimentação fora do lar (OMNIDATA). Entram com o CNAE gravado em `extra`, para o painel separar.
CNAE_EXTRA = {"5612100": ("restaurante", "Comida de rua"), "4721102": ("restaurante", "Padaria"), "1091102": ("restaurante", "Padaria"),
              "1053800": ("restaurante", "Sorveteria"), "5620104": ("restaurante", "Marmitaria")}
SITUACAO = {"01": "nula", "02": "ativa", "03": "suspensa", "04": "inapta", "08": "baixada"}
INDIVIDUAIS = {"2135"}             # natureza jurídica: Empresário (Individual)
_MINUSCULAS = {"de", "da", "do", "das", "dos", "e", "em", "a", "o", "na", "no", "para"}
# descrição do estabelecimento no CNEFE (IBGE) que indica comércio de comida: só para CONTAR (o texto não é gravado)
COMIDA_IBGE = re.compile(r"\b(BAR|BARES|BOTECO|BOTEQUIM|RESTAURANTE|LANCHONETE|LANCHES?|PIZZARIA|CHURRASCARIA|PADARIA|PASTELARIA|CAFE|CAFETERIA|"
                         r"HAMBURGUERIA|SORVETERIA|ESPETINHO|CANTINA|BISTRO|SUSHI|ACAI|MARMITARIA|ADEGA|CERVEJARIA|CHOPERIA|COMIDA)\b")


def _sem_acento(s: str) -> str:
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(ch)).upper()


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


def filtrar_estabelecimentos(caminho_zip: str) -> dict:
    """Estabelecimentos ativos de bares/restaurantes em São Paulo, com nome fantasia.
    Devolve {(basico, ordem): dados}. O CNPJ fica só como chave em memória."""
    achados = {}
    alvo = f';"SP";"{MUNICIPIO_SP_RFB}";'.encode()
    for linha in _linhas_zip(caminho_zip):
        if alvo not in linha:                       # filtro barato antes de interpretar o CSV
            continue
        c = _campos(linha)
        if len(c) < 20 or c[19] != "SP" or c[20] != MUNICIPIO_SP_RFB or c[5] != "02" or c[11] not in CNAE_TIPO:
            continue
        fantasia = c[4].strip()
        if not fantasia or re.search(r"\d{9,}", fantasia):   # sem nome comercial (ou nome com número de documento): descarta
            continue
        achados[(c[0], c[1])] = {"fantasia": fantasia, "cnae": c[11], "inicio": c[10][:4], "tipo_log": c[13], "logradouro": c[14],
                                 "numero": c[15], "bairro": c[17], "cep": c[18]}
    return achados


def filtrar_completo(caminho_zip: str, cnaes: dict | None = None, secundarios: bool = True, funil: dict | None = None,
                     sem_nome: dict | None = None) -> tuple[dict, dict]:
    """Versão ampliada: CNAE principal OU secundário (se `secundarios`) dentro de `cnaes`, e também os INATIVOS
    (suspensa, inapta, baixada) para marcar encerramentos. Devolve (ativos, inativos), ambos {(basico, ordem): dados} só em memória.

    `funil` (opcional) recebe CONTAGENS do universo comparável às estatísticas públicas (ativos com CNAE principal 5611);
    `sem_nome` (opcional) recebe, só em memória, CNAE/CEP/número dos ativos 5611 sem nome fantasia, para medir o funil.
    Nenhum dos dois vira registro."""
    cnaes = cnaes or CNAE_TIPO
    ativos, inativos = {}, {}
    alvo = f';"SP";"{MUNICIPIO_SP_RFB}";'.encode()
    for linha in _linhas_zip(caminho_zip):
        if alvo not in linha:
            continue
        c = _campos(linha)
        if len(c) < 20 or c[19] != "SP" or c[20] != MUNICIPIO_SP_RFB:
            continue
        sem = not c[4].strip() or re.search(r"\d{9,}", c[4])
        if funil is not None and c[5] == "02" and c[11] in CNAE_TIPO:
            funil["universo_5611"] = funil.get("universo_5611", 0) + 1
            if sem:
                funil["universo_5611_sem_nome"] = funil.get("universo_5611_sem_nome", 0) + 1
                if sem_nome is not None:
                    sem_nome[(c[0], c[1])] = {"cnae": c[11], "cep": c[18], "numero": c[15]}
        cnae, origem = (c[11], "principal") if c[11] in cnaes else (None, None)
        if cnae is None and secundarios:
            cnae = next((x for x in (c[12] or "").split(",") if x.strip() in cnaes), None)
            cnae, origem = (cnae.strip(), "secundario") if cnae else (None, None)
        if cnae is None:
            continue
        fantasia = c[4].strip()
        if not fantasia or re.search(r"\d{9,}", fantasia):
            continue
        base = {"fantasia": fantasia, "cnae": cnae, "cnae_origem": origem, "inicio": c[10][:4], "tipo_log": c[13], "logradouro": c[14],
                "numero": c[15], "bairro": c[17], "cep": c[18]}
        if c[5] == "02":
            ativos[(c[0], c[1])] = base
        elif c[5] in ("03", "04", "08"):
            inativos[(c[0], c[1])] = base | {"situacao": SITUACAO[c[5]], "desde": f"{c[6][:4]}-{c[6][4:6]}" if len(c[6]) >= 6 else ""}
    return ativos, inativos


def fid_de(cep: str, numero: str, fantasia: str) -> str:
    """Identificador público do registro: derivado de CEP + número + nome (dados de endereço), NUNCA do CNPJ."""
    return hashlib.sha1(f"{cep}|{_num(numero)}|{titulo(fantasia).lower()}".encode(), usedforsecurity=False).hexdigest()[:16]


def situacoes_de_encerrados(inativos: dict, fids_conhecidos: set) -> dict:
    """Para cada registro JÁ NA BASE que aparece como suspenso/inapto/baixado: {fid: {situacao, desde}}. Nada é apagado."""
    out = {}
    for d in inativos.values():
        f = fid_de(d["cep"], d["numero"], d["fantasia"])
        if f in fids_conhecidos:
            out[f] = {"situacao": d["situacao"], "desde": d["desde"]}
    return out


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


def indexar_cnefe(caminho_zip: str, ceps: set[str], perfil_de: set | None = None, perfil: dict | None = None):
    """CNEFE: para os CEPs pedidos, {(cep, numero): (lat, lon)} e {cep: (lat, lon)} (centro do CEP).
    Com `perfil_de`/`perfil`: para cada (cep, numero) pedido, marca se há DOMICÍLIO no endereço (espécie 1 ou 2) e se o IBGE descreve
    ali um comércio de comida. Só booleanos: a descrição do IBGE não é guardada."""
    z = zipfile.ZipFile(caminho_zip)
    pontos, por_cep = {}, {}
    with z.open(z.namelist()[0]) as f:
        txt = io.TextIOWrapper(f, encoding="utf-8", errors="replace", newline="")
        for r in csv.DictReader(txt, delimiter=";"):
            cep = r.get("CEP", "")
            if cep not in ceps or r.get("COD_MUNICIPIO") != MUNICIPIO_SP_IBGE:
                continue
            if perfil is not None and perfil_de and (cep, _num(r.get("NUM_ENDERECO", ""))) in perfil_de:
                pf = perfil.setdefault((cep, _num(r.get("NUM_ENDERECO", ""))), {"domicilio": False, "comida": False})
                pf["domicilio"] |= (r.get("COD_ESPECIE") or "").strip() in ("1", "2")      # 1 domicílio particular, 2 domicílio coletivo
                pf["comida"] |= bool(COMIDA_IBGE.search(_sem_acento(r.get("DSC_ESTABELECIMENTO") or "")))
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


def individual(d: dict) -> bool:
    return d.get("natureza") in INDIVIDUAIS or bool(d.get("mei"))


def calcular_funil(cands: dict, sem_nome: dict, perfil: dict, contagem: dict) -> dict:
    """Onde está o universo oficial (ativos, CNAE principal 5611) e por que cada parte fica fora da base. Só contagens.
    Os itens "potencial_*" medem o que uma regra mais aberta traria; nada disso é gravado sem decisão do responsável."""
    pf = lambda d: perfil.get((d["cep"], _num(d["numero"])))
    com_nome = [d for d in cands.values() if d.get("cnae_origem", "principal") == "principal" and d["cnae"] in CNAE_TIPO]
    nome_ind = [d for d in com_nome if individual(d)]
    sem_emp = [d for d in sem_nome.values() if not individual(d)]
    return {"universo_5611": contagem.get("universo_5611", 0),
            "sem_nome": len(sem_nome), "sem_nome_mei_ou_individual": len(sem_nome) - len(sem_emp), "sem_nome_empresa": len(sem_emp),
            "potencial_sem_nome_empresa_com_comida_no_ibge": sum(1 for d in sem_emp if (pf(d) or {}).get("comida")),
            "com_nome": len(com_nome), "com_nome_mei_ou_individual": len(nome_ind),
            "potencial_mei_endereco_so_comercial": sum(1 for d in nome_ind if pf(d) and not pf(d)["domicilio"]),
            "mei_com_domicilio_no_endereco": sum(1 for d in nome_ind if pf(d) and pf(d)["domicilio"]),
            "mei_sem_endereco_no_ibge": sum(1 for d in nome_ind if not pf(d))}


def montar_registros(cands: dict, exato: dict, centro: dict, incluir_individuais: bool = False):
    """Candidatos -> registros `Lugar`. Sem CNPJ, sem razão social, sem telefone, sem e-mail. Retorna (registros, estatisticas)."""
    st = {"candidatos": len(cands), "individuais_excluidos": 0, "sem_coordenada": 0, "coord_exata": 0, "coord_aproximada": 0, "descartados_privacidade": 0}
    out, vistos = [], set()
    for d in cands.values():
        if not incluir_individuais and individual(d):
            st["individuais_excluidos"] += 1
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
        fid = fid_de(cep, d["numero"], d["fantasia"])   # derivado de dados públicos do endereço, NÃO do CNPJ
        if fid in vistos:
            continue
        vistos.add(fid)
        tipo, cul = CNAE_TIPO.get(d["cnae"]) or CNAE_EXTRA[d["cnae"]]
        reg = {"fonte": "receita", "fonte_id": fid, "tipo": tipo, "nome": nome, "culinaria": cul, "lat": round(ll[0], 6), "lon": round(ll[1], 6),
               "endereco": endereco, "bairro": titulo(d["bairro"]), "cep": cep_fmt(cep), "telefone": "", "site": "", "horario": "",
               "extra": {"cnae": d["cnae"], "inicio_atividade": d["inicio"], "coordenada_aproximada": aprox,
                         "origem": "Receita Federal (dados abertos) + IBGE CNEFE"}}
        if d.get("cnae_origem") == "secundario":
            reg["extra"]["cnae_origem"] = "secundario"
        if tem_dado_pessoal(reg):   # nome/endereço com '@', documento etc.: descarta o registro (e conta) em vez de derrubar a coleta
            st["descartados_privacidade"] += 1
            continue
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


def mesclar_com_osm(registros: list[dict], osm: list[dict]):
    """Remove da lista os que já existem no OSM (mesmo lugar: nome parecido e a menos de 60 m, ou mesmo CEP e nome quase igual).
    Devolve (novos, confirmados_do_osm: [fonte_id do OSM])."""
    from difflib import SequenceMatcher
    from .vincular import dist_m, norm
    grade = {}
    for l in osm:
        if l.get("lat") is not None:
            grade.setdefault((round(l["lat"], 3), round(l["lon"], 3)), []).append({**l, "_n": norm(l["nome"])})
    novos, confirmados = [], set()
    for r in registros:
        n = norm(r["nome"])
        casou = None
        for dx in (-0.001, 0, 0.001):
            for dy in (-0.001, 0, 0.001):
                for l in grade.get((round(r["lat"] + dx, 3), round(r["lon"] + dy, 3)), []):
                    sim = SequenceMatcher(None, n, l["_n"]).ratio()
                    d = dist_m(r["lat"], r["lon"], l["lat"], l["lon"])
                    if (d <= 60 and sim >= 0.6) or (r["cep"] and l.get("cep") == r["cep"] and sim >= 0.85):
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


def baixar(url: str, destino: str, auth=None, timeout=600) -> int:
    """Baixa em streaming para o disco (IPv4). Retorna o tamanho em bytes."""
    total = 0
    cli = httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": "TurizBot/1.0 (+https://github.com/felponesx/Turiz)"},
                       transport=httpx.HTTPTransport(local_address="0.0.0.0", retries=2))  # nosec B104 - é o endereço LOCAL de saída (força IPv4), não um servidor escutando
    with cli.stream("GET", url, auth=auth) as r:
        r.raise_for_status()
        with open(destino, "wb") as f:
            for pedaco in r.iter_bytes(1 << 20):
                f.write(pedaco)
                total += len(pedaco)
    return total
