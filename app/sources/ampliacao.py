"""Ampliação da base: capital E estado de São Paulo, com três inclusões aprovadas pelo responsável em 07/12/2026.

Meta: chegar o mais perto possível das estatísticas públicas do setor (Abrasel: ~110 mil na capital, ~390 mil no estado), só com
dados abertos e sem chave. Regras de inclusão (cada registro guarda a sua em `extra.categoria`):

  empresa_com_nome        empresa (não MEI/individual) com nome fantasia: a regra de sempre;
  mei_endereco_comercial  MEI/empresário individual com nome fantasia, SÓ quando o IBGE (CNEFE 2022) registra um estabelecimento no
                          endereço e nenhuma moradia. MEI em endereço com moradia ou sem estabelecimento registrado nunca é listado (só contado);
  empresa_sem_nome        empresa (não MEI) sem nome fantasia, CNAE principal de alimentação. Nome: a descrição de comida que o IBGE
                          anotou no mesmo endereço (quando há uma só e ela não é genérica); senão "<tipo> (sem nome comercial registrado)".
                          A razão social nunca é usada. Endereço com moradia e sem comércio de comida descrito pelo IBGE fica de fora,
                          e também quem não tem a natureza jurídica no arquivo de Empresas (não dá para garantir que não é pessoa física);
  ibge_censo_2022         (fonte "ibge") bar/lanchonete/restaurante que o recenseador anotou em 2022, inclusive informal. Entra só se o
                          endereço não tem moradia e não tem estabelecimento de alimentação da Receita (senão já está representado).
                          Confiança menor: pode ter fechado desde 2022.

Privacidade (LGPD): CNPJ só em memória; nada de razão social, CPF, e-mail, telefone ou sócios; MEI sem nome não entra (o nome seria
a razão social, que traz o nome e às vezes o CPF da pessoa); toda saída passa por `receita.validar_privacidade`.
"""
import csv
import io
import re
import zipfile

from . import receita
from .receita import CNAE_EXTRA, CNAE_TIPO, _campos, _linhas_zip, _num, _sem_acento, cep_fmt, fid_de, individual, titulo

CAPITAL_RFB = receita.MUNICIPIO_SP_RFB
CAPITAL_IBGE = receita.MUNICIPIO_SP_IBGE
IBGE_MUNICIPIOS_SP = "https://servicodados.ibge.gov.br/api/v1/localidades/estados/35/municipios"

# descrição do IBGE que indica serviço de comida (bar, restaurante, lanchonete...) e palavras que indicam outro ramo
COMIDA = re.compile(r"\b(BAR|BARES|BOTECO|BOTEQUIM|RESTAURANTE|RESTAURANTES|LANCHONETE|LANCHES|LANCHE|PIZZARIA|CHURRASCARIA|PADARIA|PANIFICADORA|"
                    r"PASTELARIA|CAFE|CAFETERIA|HAMBURGUERIA|SORVETERIA|ESPETINHO|ESPETARIA|CANTINA|BISTRO|SUSHI|TEMAKERIA|ACAI|"
                    r"MARMITARIA|MARMITEX|CERVEJARIA|CHOPERIA|PETISCARIA|TAPIOCARIA|CREPERIA|DOCERIA|CONFEITARIA|"
                    r"FOOD ?TRUCK|SALGADERIA|ESFIHARIA)\b")
NAO_COMIDA = re.compile(r"\b(DISTRIBUIDORA|DEPOSITO|ATACADO|ATACADISTA|SUPERMERCADO|MERCADO|MINIMERCADO|MERCEARIA|ACOUGUE|HORTIFRUTI|SACOLAO|"
                        r"RACAO|PET|VETERINARI\w*|ESCOLA|IGREJA|FARMACIA|DROGARIA|OFICINA|POSTO|AUTOPECAS|AUTO PECAS|BARBEARIA|BARBEIRO|SALAO|"
                        r"MATERIAIS|MATERIAL|CONSTRUCAO|LOJA|VESTUARIO|ROUPAS|INDUSTRIA|FABRICA|CAFEICULTOR)\b")
GENERICAS = {"BAR", "BARES", "BOTECO", "BOTEQUIM", "RESTAURANTE", "RESTAURANTES", "LANCHONETE", "LANCHES", "LANCHE", "PIZZARIA", "CHURRASCARIA",
             "PADARIA", "PANIFICADORA", "PASTELARIA", "CAFE", "CAFETERIA", "HAMBURGUERIA", "SORVETERIA", "ESPETINHO", "CANTINA", "BISTRO",
             "ACAI", "MARMITARIA", "CERVEJARIA", "CHOPERIA", "QUIOSQUE", "DOCERIA", "CONFEITARIA", "E", "DE", "DO", "DA", "DOS", "DAS", "COM",
             "EM", "A", "O", "&", "-", "/", "COMERCIO", "COMERCIAL", "ESTABELECIMENTO", "PONTO", "SERVICOS", "ALIMENTOS"}
_BAR = re.compile(r"\b(BAR|BARES|BOTECO|BOTEQUIM|CERVEJARIA|CHOPERIA|PETISCARIA)\b")
_CULINARIA = [(r"\bLANCH", "Lanchonete"), (r"\bPIZZARIA\b", "Pizzaria"), (r"\bCHURRASCARIA\b", "Churrascaria"), (r"\b(PADARIA|PANIFICADORA)\b", "Padaria"),
              (r"\bPASTELARIA\b", "Pastelaria"), (r"\bSORVETERIA\b", "Sorveteria"), (r"\b(CAFE|CAFETERIA)\b", "Cafeteria"), (r"\bHAMBURGUERIA\b", "Hamburgueria"),
              (r"\bACAI\b", "Açaí"), (r"\b(SUSHI|TEMAKERIA)\b", "Japonesa"), (r"\bMARMIT", "Marmitaria"), (r"\bESFIHARIA\b", "Árabe"),
              (r"\b(DOCERIA|CONFEITARIA)\b", "Doceria")]
TODOS_CNAES = {**CNAE_TIPO, **CNAE_EXTRA}
# espécies do CNEFE 2022: 1 domicílio particular, 2 domicílio coletivo; 3 agropecuário, 4 ensino, 5 saúde, 6 outras finalidades e
# 8 religioso são estabelecimentos; 7 (edificação em construção) não prova nada
ESTABELECIMENTO = {"3", "4", "5", "6", "8"}


def comida(desc: str) -> str | None:
    """Descrição do IBGE normalizada (maiúsculas, sem acento) se for de serviço de comida; senão None."""
    d = re.sub(r"\s+", " ", _sem_acento(desc or "")).strip()
    if not d or not COMIDA.search(d) or NAO_COMIDA.search(d):
        return None
    return d


def _limpo(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def generica(d: str) -> bool:
    """'BAR', 'LANCHONETE E PASTELARIA': só diz o tipo, não é nome."""
    return all(p in GENERICAS for p in re.findall(r"[A-Z0-9&/-]+", d))


def tipo_da_descricao(d: str) -> tuple[str, str]:
    cul = next((c for rx, c in _CULINARIA if re.search(rx, d)), "")
    return ("bar" if _BAR.search(d) and not cul else "restaurante"), cul


def escopo(mun_rfb: str) -> str:
    return "capital" if mun_rfb == CAPITAL_RFB else "estado"


# ---------------- Receita: estado inteiro ----------------

def filtrar_estado(caminho_zip: str, cnaes: dict | None = None, secundarios: bool = True, cont: dict | None = None):
    """Estabelecimentos de alimentação do estado de SP. Devolve (com_nome, sem_nome, inativos): os dois primeiros {(basico, ordem): dados},
    só em memória; inativos {id público: {situacao, desde}} (suspensos, inaptos e baixados com nome fantasia).
    Sem nome: só CNAE principal (um supermercado com CNAE secundário de lanchonete não vira "lanchonete sem nome").
    `cont` recebe contagens do universo comparável às estatísticas públicas (ativos, CNAE principal 5611), por escopo."""
    cnaes = cnaes or TODOS_CNAES
    codigos = [c.encode() for c in cnaes]
    com_nome, sem_nome, inativos = {}, {}, {}
    for linha in _linhas_zip(caminho_zip):
        if b';"SP";"' not in linha or not any(c in linha for c in codigos):     # filtros baratos antes de interpretar o CSV
            continue
        c = _campos(linha)
        if len(c) < 21 or c[19] != "SP":
            continue
        principal = c[11] in cnaes
        cnae, origem = (c[11], "principal") if principal else (None, None)
        if cnae is None and secundarios:
            cnae = next((x.strip() for x in (c[12] or "").split(",") if x.strip() in cnaes), None)
            origem = "secundario" if cnae else None
        if cnae is None:
            continue
        fantasia = c[4].strip()
        sem = not fantasia or bool(re.search(r"\d{9,}", fantasia))
        esc = escopo(c[20])
        d = {"fantasia": "" if sem else fantasia, "cnae": cnae, "cnae_origem": origem, "inicio": c[10][:4], "tipo_log": c[13], "logradouro": c[14],
             "numero": c[15], "bairro": c[17], "cep": c[18], "mun": c[20]}
        if c[5] == "02":
            if cont is not None and principal:
                k = cont.setdefault(esc, {})
                grupo = "5611" if c[11] in CNAE_TIPO else "outros_cnaes"
                k[f"ativos_{grupo}"] = k.get(f"ativos_{grupo}", 0) + 1
                if sem:
                    k[f"ativos_{grupo}_sem_nome"] = k.get(f"ativos_{grupo}_sem_nome", 0) + 1
            if not sem:
                com_nome[(c[0], c[1])] = d
            elif principal:
                sem_nome[(c[0], c[1])] = d
        elif c[5] in ("03", "04", "08") and not sem:      # só o id público e a situação: o estado tem muitos encerrados, e só importam os já na base
            inativos[fid_de(c[18], c[15], fantasia)] = {"situacao": receita.SITUACAO[c[5]], "desde": f"{c[6][:4]}-{c[6][4:6]}" if len(c[6]) >= 6 else ""}
    return com_nome, sem_nome, inativos


# ---------------- IBGE CNEFE: duas passagens ----------------

def _linhas_cnefe(caminho_zip: str):
    z = zipfile.ZipFile(caminho_zip)
    with z.open(z.namelist()[0]) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8", errors="replace", newline=""), delimiter=";")


def _endereco_cnefe(r: dict) -> str:
    rua = " ".join(x for x in (r.get("NOM_TIPO_SEGLOGR"), r.get("NOM_TITULO_SEGLOGR"), r.get("NOM_SEGLOGR")) if x and x.strip())
    n = (r.get("NUM_ENDERECO") or "").strip()
    return titulo(f"{rua}, {n}" if n and n.upper() not in ("SN", "S/N", "0") else rua)


def comidas_do_cnefe(caminho_zip: str, cont: dict | None = None) -> dict:
    """1ª passagem: estabelecimentos (não domicílio) com descrição de comida. {(cep, numero): [linhas]}. Sem número: fica de fora
    (não dá para conferir se há moradia no endereço)."""
    out: dict = {}
    for r in _linhas_cnefe(caminho_zip):
        if (r.get("COD_ESPECIE") or "").strip() in ("1", "2"):
            continue
        d = comida(r.get("DSC_ESTABELECIMENTO") or "")
        if not d:
            continue
        if cont is not None:
            k = cont.setdefault("capital" if r.get("COD_MUNICIPIO") == CAPITAL_IBGE else "estado", {})
            k["ibge_comida_descrita"] = k.get("ibge_comida_descrita", 0) + 1
        n = _num(r.get("NUM_ENDERECO", ""))
        if n is None or n == 0:
            continue
        try:
            lat, lon = float(r["LATITUDE"]), float(r["LONGITUDE"])
        except (KeyError, TypeError, ValueError):
            continue
        out.setdefault((r.get("CEP", ""), n), []).append({"desc": d, "texto": _limpo(r.get("DSC_ESTABELECIMENTO")), "lat": lat, "lon": lon, "endereco": _endereco_cnefe(r), "bairro": titulo(r.get("DSC_LOCALIDADE") or ""),
                                                          "cep": r.get("CEP", ""), "mun_ibge": r.get("COD_MUNICIPIO", "")})
    return out


def perfil_do_cnefe(caminho_zip: str, chaves: set, ceps: set):
    """2ª passagem: coordenada exata para cada (cep, numero) pedido, centro de cada CEP pedido e perfil do endereço
    (há moradia? há estabelecimento? quais comércios de comida o IBGE descreveu ali?). Somas correntes, sem guardar listas grandes.
    Um CEP é de um só município: linhas com o mesmo CEP em outro município (erro de cadastro) são ignoradas."""
    exato, centro, perfil, linhas = {}, {}, {}, {}
    for r in _linhas_cnefe(caminho_zip):
        cep = r.get("CEP", "")
        if cep not in ceps:
            continue
        mun = r.get("COD_MUNICIPIO", "")
        linhas[(cep, mun)] = linhas.get((cep, mun), 0) + 1
        try:
            lat, lon = float(r["LATITUDE"]), float(r["LONGITUDE"])
        except (KeyError, TypeError, ValueError):
            lat = lon = None
        if lat is not None:
            s = centro.setdefault((cep, mun), [0.0, 0.0, 0])
            s[0] += lat; s[1] += lon; s[2] += 1
        n = _num(r.get("NUM_ENDERECO", ""))
        if n is None or (cep, n) not in chaves:
            continue
        k = (cep, n, mun)
        if lat is not None:
            s = exato.setdefault(k, [0.0, 0.0, 0])
            s[0] += lat; s[1] += lon; s[2] += 1
        pf = perfil.setdefault(k, {"domicilio": False, "estabelecimento": False, "comidas": []})
        esp = (r.get("COD_ESPECIE") or "").strip()
        if esp in ("1", "2"):
            pf["domicilio"] = True
        elif esp in ESTABELECIMENTO:
            pf["estabelecimento"] = True
        d = comida(r.get("DSC_ESTABELECIMENTO") or "")
        if d and d not in [x[0] for x in pf["comidas"]] and len(pf["comidas"]) < 5:
            pf["comidas"].append((d, _limpo(r.get("DSC_ESTABELECIMENTO"))))
    dono = {}
    for (cep, mun), q in linhas.items():           # município predominante de cada CEP
        if q > dono.get(cep, ("", -1))[1]:
            dono[cep] = (mun, q)
    media = lambda s: (s[0] / s[2], s[1] / s[2])
    return ({(c, n): media(v) for (c, n, m), v in exato.items() if dono[c][0] == m},
            {c: media(v) for (c, m), v in centro.items() if dono[c][0] == m},
            {(c, n): v for (c, n, m), v in perfil.items() if dono[c][0] == m})


# ---------------- municípios ----------------

def municipios_rfb(caminho_zip: str | None) -> dict:
    """Tabela de municípios da Receita (código de 4 dígitos -> nome em maiúsculas), só os pedidos ficam úteis."""
    if not caminho_zip:
        return {}
    out = {}
    for linha in _linhas_zip(caminho_zip):
        c = _campos(linha)
        if len(c) >= 2:
            out[c[0]] = c[1]
    return out


def nomes_municipios(rfb: dict, ibge: list[dict]) -> tuple[dict, dict]:
    """(código Receita -> {nome, cod_ibge}, código IBGE -> nome). O IBGE dá o nome com acento; o casamento é pelo nome sem acento."""
    por_nome = {_sem_acento(m["nome"]).replace("'", " ").replace("-", " "): (str(m["id"]), m["nome"]) for m in ibge or []}
    por_ibge = {str(m["id"]): m["nome"] for m in ibge or []}
    out = {}
    for cod, nome in rfb.items():
        chave = _sem_acento(nome).replace("'", " ").replace("-", " ")
        cod_ibge, bonito = por_nome.get(chave, ("", titulo(nome)))
        out[cod] = {"nome": bonito, "cod_ibge": cod_ibge}
    out.setdefault(CAPITAL_RFB, {"nome": "São Paulo", "cod_ibge": CAPITAL_IBGE})
    por_ibge.setdefault(CAPITAL_IBGE, "São Paulo")
    return out, por_ibge


# ---------------- montagem ----------------

def _rotulo(tipo: str, cul: str) -> str:
    return cul or ("Bar" if tipo == "bar" else "Restaurante")


def montar_receita(com_nome: dict, sem_nome: dict, exato: dict, centro: dict, perfil: dict, muns: dict):
    """Registros `Lugar` (fonte "receita") separados em capital e estado, e as contagens de cada decisão. Sem CNPJ."""
    saida = {"capital": [], "estado": []}
    st = {e: {"empresa_com_nome": 0, "mei_endereco_comercial": 0, "empresa_sem_nome": 0, "empresa_sem_nome_com_nome_do_ibge": 0,
              "mei_com_moradia_no_endereco": 0, "mei_endereco_nao_achado_no_ibge": 0, "mei_sem_nome": 0, "sem_nome_natureza_desconhecida": 0, "sem_nome_endereco_residencial": 0,
              "sem_coordenada": 0, "coord_exata": 0, "coord_aproximada": 0, "descartados_privacidade": 0, "repetidos": 0} for e in saida}
    vistos = set()

    def emitir(d, categoria, nome, extra_nome):
        e = escopo(d["mun"])
        cep, n = d["cep"], _num(d["numero"])
        ll, aprox = (exato.get((cep, n)), False) if n is not None else (None, False)
        if ll is None:
            ll, aprox = centro.get(cep), True
        if ll is None:
            st[e]["sem_coordenada"] += 1
            return
        fid = fid_de(cep, d["numero"], d["fantasia"] or f"sem nome {d['cnae']}")   # o mesmo id de sempre para quem já estava na base
        if fid in vistos:
            st[e]["repetidos"] += 1
            return
        vistos.add(fid)
        tipo, cul = TODOS_CNAES[d["cnae"]]
        rua = " ".join(x for x in (titulo(d["tipo_log"]), titulo(d["logradouro"])) if x)
        num = d["numero"].strip()
        mun = muns.get(d["mun"]) or {"nome": "", "cod_ibge": ""}
        reg = {"fonte": "receita", "fonte_id": fid, "tipo": tipo, "nome": nome or titulo(d["fantasia"]), "culinaria": cul, "lat": round(ll[0], 6), "lon": round(ll[1], 6),
               "endereco": f"{rua}, {num}" if num and num.upper() not in ("S/N", "SN") else rua, "bairro": titulo(d["bairro"]), "cep": cep_fmt(cep),
               "telefone": "", "site": "", "horario": "",
               "extra": {"cnae": d["cnae"], "inicio_atividade": d["inicio"], "coordenada_aproximada": aprox, "origem": "Receita Federal (dados abertos) + IBGE CNEFE",
                         "categoria": categoria, "municipio": mun["nome"], "cod_ibge": mun["cod_ibge"]} | extra_nome}
        if d.get("cnae_origem") == "secundario":
            reg["extra"]["cnae_origem"] = "secundario"
        if receita.tem_dado_pessoal(reg):
            st[e]["descartados_privacidade"] += 1
            return
        st[e][categoria] += 1
        st[e]["coord_aproximada" if aprox else "coord_exata"] += 1
        saida[e].append(reg)
        return True

    for d in com_nome.values():
        e = escopo(d["mun"])
        if individual(d):
            pf = perfil.get((d["cep"], _num(d["numero"])))
            if not pf or not pf["estabelecimento"]:       # o IBGE precisa ter registrado um estabelecimento ali (não basta faltar moradia)
                st[e]["mei_endereco_nao_achado_no_ibge"] += 1
                continue
            if pf["domicilio"]:
                st[e]["mei_com_moradia_no_endereco"] += 1
                continue
            emitir(d, "mei_endereco_comercial", "", {})
        else:
            emitir(d, "empresa_com_nome", "", {})
    for d in sem_nome.values():
        e = escopo(d["mun"])
        if individual(d):
            st[e]["mei_sem_nome"] += 1           # o nome seria a razão social (traz o nome e às vezes o CPF da pessoa): não entra
            continue
        if not d.get("natureza"):
            st[e]["sem_nome_natureza_desconhecida"] += 1   # sem a natureza jurídica não dá para garantir que não é pessoa física: não entra
            continue
        pf = perfil.get((d["cep"], _num(d["numero"]))) or {"domicilio": False, "estabelecimento": False, "comidas": []}
        if pf["domicilio"] and not pf["comidas"]:
            st[e]["sem_nome_endereco_residencial"] += 1
            continue
        tipo, cul = TODOS_CNAES[d["cnae"]]
        nomes = [orig for norm, orig in pf["comidas"] if not generica(norm)]
        if len(pf["comidas"]) == 1 and nomes:
            if emitir(d, "empresa_sem_nome", titulo(nomes[0]), {"nome_origem": "descricao_ibge_2022"}):   # conta só o que foi gravado
                st[e]["empresa_sem_nome_com_nome_do_ibge"] += 1
        else:
            emitir(d, "empresa_sem_nome", f"{_rotulo(tipo, cul)} (sem nome comercial registrado)", {"sem_nome_comercial": True})
    return saida, st


def montar_ibge(comidas: dict, perfil: dict, chaves_receita: set, nomes_ibge: dict, osm: list[dict] | None = None):
    """Registros fonte "ibge" (Censo 2022) que ainda não estão representados. Devolve (capital, estado, contagens)."""
    saida = {"capital": [], "estado": []}
    st = {e: {"ibge_listados": 0, "ibge_nome_generico": 0, "ibge_ja_na_receita": 0, "ibge_endereco_com_moradia": 0, "ibge_ja_no_osm": 0,
              "ibge_descartados_privacidade": 0} for e in saida}
    vistos = set()
    for k, linhas in comidas.items():
        for r in linhas:
            e = "capital" if r["mun_ibge"] == CAPITAL_IBGE else "estado"
            if k in chaves_receita:
                st[e]["ibge_ja_na_receita"] += 1
                continue
            if (perfil.get(k) or {}).get("domicilio"):
                st[e]["ibge_endereco_com_moradia"] += 1
                continue
            fid = fid_de(r["cep"], str(k[1]), r["desc"])
            if fid in vistos:
                continue
            vistos.add(fid)
            tipo, cul = tipo_da_descricao(r["desc"])
            gen = generica(r["desc"])
            reg = {"fonte": "ibge", "fonte_id": fid, "tipo": tipo, "nome": titulo(r["texto"] or r["desc"]), "culinaria": cul, "lat": round(r["lat"], 6), "lon": round(r["lon"], 6),
                   "endereco": r["endereco"], "bairro": r["bairro"], "cep": cep_fmt(r["cep"]), "telefone": "", "site": "", "horario": "",
                   "extra": {"origem": "IBGE CNEFE — Censo 2022 (estabelecimento anotado pelo recenseador)", "categoria": "ibge_censo_2022", "observado_em": "2022",
                             "municipio": nomes_ibge.get(r["mun_ibge"], ""), "cod_ibge": r["mun_ibge"]} | ({"nome_generico": True} if gen else {})}
            if receita.tem_dado_pessoal(reg):
                st[e]["ibge_descartados_privacidade"] += 1
                continue
            saida[e].append(reg)
    if osm:                                   # capital: o que o OSM já tem (nome parecido e perto) não entra de novo
        novos, _ = receita.mesclar_com_osm(saida["capital"], osm)
        st["capital"]["ibge_ja_no_osm"] = len(saida["capital"]) - len(novos)
        saida["capital"] = novos
    for e in saida:                           # contagens do que ficou (depois de tirar o que o OSM já tem)
        st[e]["ibge_listados"] = len(saida[e])
        st[e]["ibge_nome_generico"] = sum(1 for r in saida[e] if r["extra"].get("nome_generico"))
    return saida, st


def resumo_por_municipio(*listas: list[dict]) -> dict:
    """{municipio: {"total", "receita", "ibge", "sem_nome"}} só com contagens (para o painel)."""
    out: dict = {}
    for regs in listas:
        for r in regs:
            if (r.get("extra") or {}).get("ativo") is False:
                continue
            m = (r.get("extra") or {}).get("municipio") or "(sem nome)"
            x = out.setdefault(m, {"total": 0, "receita": 0, "ibge": 0, "sem_nome": 0})
            x["total"] += 1
            x[r["fonte"]] = x.get(r["fonte"], 0) + 1
            x["sem_nome"] += bool((r.get("extra") or {}).get("sem_nome_comercial"))
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["total"]))
