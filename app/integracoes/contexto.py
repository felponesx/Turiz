"""Contexto de tempo: clima (Open-Meteo, HG Brasil), sol (Sunrise-Sunset) e feriados (BrasilAPI, Nager.Date, Calendarific)."""
import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from .base import NaoEncontrado, Indisponivel, arred, chave, em_cadeia, provedor, requisitar

FUSO = ZoneInfo("America/Sao_Paulo")

OPEN_METEO = provedor(id="open_meteo", nome="Open-Meteo", categoria="clima", faz="Previsão do tempo (16 dias), nascer e pôr do sol",
                      opcionais=("OPEN_METEO_API_KEY",), obter_em="https://open-meteo.com/en/pricing",
                      observacao="Grátis só para uso não comercial. Em produção comercial, assine e defina OPEN_METEO_API_KEY.")
HG = provedor(id="hgbrasil", nome="HG Brasil Weather", categoria="clima", faz="Clima de cidades do Brasil (reserva do Open-Meteo)",
              variaveis=("HGBRASIL_KEY",), obter_em="https://console.hgbrasil.com/")
SOL = provedor(id="sunrise_sunset", nome="Sunrise-Sunset", categoria="clima", faz="Nascer/pôr do sol e crepúsculo em qualquer data",
               obter_em="https://sunrise-sunset.org/api", observacao="Exige crédito com link para sunrise-sunset.org.")
BRASILAPI_FERIADOS = provedor(id="brasilapi_feriados", nome="BrasilAPI (feriados)", categoria="calendario", faz="Feriados nacionais",
                              obter_em="https://brasilapi.com.br/docs")
NAGER = provedor(id="nager", nome="Nager.Date", categoria="calendario", faz="Feriados nacionais (reserva da BrasilAPI)",
                 obter_em="https://date.nager.at/API")
CALENDARIFIC = provedor(id="calendarific", nome="Calendarific", categoria="calendario", faz="Feriados estaduais e municipais",
                        variaveis=("CALENDARIFIC_API_KEY",), obter_em="https://calendarific.com/signup")

# códigos WMO usados pelo Open-Meteo
WMO = {0: "céu limpo", 1: "predomínio de sol", 2: "parcialmente nublado", 3: "nublado", 45: "neblina", 48: "neblina com geada",
       51: "garoa fraca", 53: "garoa", 55: "garoa forte", 56: "garoa congelante", 57: "garoa congelante forte",
       61: "chuva fraca", 63: "chuva", 65: "chuva forte", 66: "chuva congelante", 67: "chuva congelante forte",
       71: "neve fraca", 73: "neve", 75: "neve forte", 77: "grãos de neve", 80: "pancadas fracas", 81: "pancadas de chuva",
       82: "pancadas fortes", 85: "pancadas de neve", 86: "pancadas fortes de neve", 95: "trovoadas", 96: "trovoadas com granizo",
       99: "trovoadas fortes com granizo"}
CHUVOSOS = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}


def _sugestao(prob_chuva, codigo) -> str:
    if codigo in CHUVOSOS or (prob_chuva or 0) >= 60:
        return "Chance alta de chuva: prefira lugares fechados ou com cobertura."
    if (prob_chuva or 0) >= 30:
        return "Pode chover: vale levar guarda-chuva."
    return "Tempo firme: bom para áreas externas e rooftops."


def _open_meteo(lat, lon, dias):
    k = os.getenv("OPEN_METEO_API_KEY", "")
    base = "https://customer-api.open-meteo.com/v1/forecast" if k else "https://api.open-meteo.com/v1/forecast"
    params = {"latitude": arred(lat), "longitude": arred(lon), "timezone": "America/Sao_Paulo", "forecast_days": dias,
              "current": "temperature_2m,weather_code,precipitation",
              "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset"}
    if k:
        params["apikey"] = k
    d = requisitar(OPEN_METEO, "GET", base, params=params, ttl=1800, segredos=(k,))
    dd, atual = d.get("daily") or {}, d.get("current") or {}
    dias_out = []
    for i, dia in enumerate(dd.get("time") or []):
        cod = (dd.get("weather_code") or [None])[i]
        prob = (dd.get("precipitation_probability_max") or [None])[i]
        dias_out.append({"data": dia, "codigo": cod, "descricao": WMO.get(cod, ""), "min": (dd.get("temperature_2m_min") or [None])[i],
                         "max": (dd.get("temperature_2m_max") or [None])[i], "chuva_prob": prob,
                         "nascer_sol": ((dd.get("sunrise") or [""])[i] or "")[11:16], "por_sol": ((dd.get("sunset") or [""])[i] or "")[11:16],
                         "sugestao": _sugestao(prob, cod)})
    cod = atual.get("weather_code")
    return {"agora": {"temperatura": atual.get("temperature_2m"), "codigo": cod, "descricao": WMO.get(cod, ""),
                      "precipitacao_mm": atual.get("precipitation")} if atual else None, "dias": dias_out}


def _hg(lat, lon, dias):
    k = chave(HG)
    d = requisitar(HG, "GET", "https://api.hgbrasil.com/weather", params={"key": k, "lat": arred(lat, 2), "lon": arred(lon, 2), "user_ip": "remote"},
                   ttl=1800, segredos=(k,))
    r = d.get("results") or {}
    if not r:
        raise Indisponivel("HG Brasil Weather: resposta vazia")
    hoje = datetime.now(FUSO).date()
    out = []
    for f in (r.get("forecast") or [])[:dias]:
        try:
            dia, mes = (int(x) for x in str(f.get("date", "")).split("/")[:2])
            ano = hoje.year + (1 if mes < hoje.month else 0)
            iso = date(ano, mes, dia).isoformat()
        except ValueError:
            iso = ""
        prob = f.get("rain_probability")
        out.append({"data": iso, "codigo": None, "descricao": f.get("description", ""), "min": f.get("min"), "max": f.get("max"),
                    "chuva_prob": prob, "nascer_sol": "", "por_sol": "", "sugestao": _sugestao(prob, None)})
    return {"agora": {"temperatura": r.get("temp"), "codigo": None, "descricao": r.get("description", ""), "precipitacao_mm": None}, "dias": out}


def clima(lat: float, lon: float, dias: int = 3) -> dict:
    dias = max(1, min(16, int(dias)))
    tentativas = [("open_meteo", lambda: _open_meteo(lat, lon, dias))]
    if HG.configurado():
        tentativas.append(("hgbrasil", lambda: _hg(lat, lon, dias)))
    fonte, dados = em_cadeia(tentativas)
    return {"fonte": fonte, **dados}


def clima_no_dia(lat: float, lon: float, quando: datetime) -> dict | None:
    """Previsão do dia de um evento (só até 16 dias à frente; depois disso não há previsão confiável)."""
    dia = quando.astimezone(FUSO).date() if quando.tzinfo else quando.date()
    faltam = (dia - datetime.now(FUSO).date()).days
    if faltam < 0 or faltam > 15:
        return None
    c = clima(lat, lon, faltam + 1)
    for d in c["dias"]:
        if d["data"] == dia.isoformat():
            return {"fonte": c["fonte"], **d}
    return None


def sol(lat: float, lon: float, dia: date | None = None) -> dict:
    dia = dia or datetime.now(FUSO).date()
    d = requisitar(SOL, "GET", "https://api.sunrise-sunset.org/json",
                   params={"lat": arred(lat), "lng": arred(lon), "date": dia.isoformat(), "formatted": 0, "tzid": "America/Sao_Paulo"}, ttl=86400)
    r = d.get("results") or {}
    if d.get("status") != "OK" or not r:
        raise Indisponivel("Sunrise-Sunset: resposta inválida")

    def hm(v):
        try:
            return datetime.fromisoformat(v).astimezone(FUSO)
        except (TypeError, ValueError):
            return None
    por = hm(r.get("sunset"))
    fmt = lambda x: x.strftime("%H:%M") if x else ""  # noqa: E731
    return {"data": dia.isoformat(), "nascer": fmt(hm(r.get("sunrise"))), "por": fmt(por), "meio_dia_solar": fmt(hm(r.get("solar_noon"))),
            "crepusculo_fim": fmt(hm(r.get("civil_twilight_end"))), "hora_dourada_inicio": fmt(por - timedelta(hours=1)) if por else "",
            "duracao_dia_s": r.get("day_length"), "credito": "Dados de https://sunrise-sunset.org/"}


# ------------------------------------------------------------------ feriados
# Feriados locais de São Paulo que as APIs nacionais não trazem (sem chave do Calendarific).
LOCAIS_SP = {"01-25": ("Aniversário da cidade de São Paulo", "municipal", "SP-capital"),
             "07-09": ("Revolução Constitucionalista", "estadual", "SP")}


def _brasilapi(ano):
    d = requisitar(BRASILAPI_FERIADOS, "GET", f"https://brasilapi.com.br/api/feriados/v1/{ano}", ttl=86400 * 7)
    return [{"data": f["date"], "nome": f.get("name", ""), "tipo": "nacional", "abrangencia": "BR"} for f in d if f.get("date")]


def _nager(ano):
    d = requisitar(NAGER, "GET", f"https://date.nager.at/api/v3/PublicHolidays/{ano}/BR", ttl=86400 * 7)
    out = []
    for f in d:
        regioes = f.get("counties") or []
        if regioes and "BR-SP" not in regioes:
            continue
        out.append({"data": f["date"], "nome": f.get("localName") or f.get("name", ""), "tipo": "nacional" if f.get("global", True) else "estadual",
                    "abrangencia": "BR" if f.get("global", True) else "SP"})
    return out


def _calendarific(ano, local):
    k = chave(CALENDARIFIC)
    d = requisitar(CALENDARIFIC, "GET", "https://calendarific.com/api/v2/holidays",
                   params={"api_key": k, "country": "BR", "year": ano, "location": local}, ttl=86400 * 7, segredos=(k,))
    out = []
    for f in ((d.get("response") or {}).get("holidays") or []):
        iso = ((f.get("date") or {}).get("iso") or "")[:10]
        tipos = " ".join(f.get("type") or []).lower()
        if not iso or "observance" in tipos or "season" in tipos:
            continue
        out.append({"data": iso, "nome": f.get("name", ""), "tipo": "nacional" if "national" in tipos else ("local" if "local" in tipos else "estadual"),
                    "abrangencia": "BR" if "national" in tipos else "SP"})
    return out


def feriados(ano: int, uf: str = "SP") -> dict:
    fonte, lista = em_cadeia([("brasilapi", lambda: _brasilapi(ano)), ("nager", lambda: _nager(ano))])
    fontes = [fonte]
    if CALENDARIFIC.configurado():
        try:
            lista += _calendarific(ano, f"br-{uf.lower()}")
            fontes.append("calendarific")
        except Indisponivel:
            pass
    if uf.upper() == "SP":
        for md, (nome, tipo, abr) in LOCAIS_SP.items():
            lista.append({"data": f"{ano}-{md}", "nome": nome, "tipo": tipo, "abrangencia": abr})
        fontes.append("turiz_local")
    por_data = {}
    for f in sorted(lista, key=lambda x: (x["data"], x["tipo"] != "nacional")):
        por_data.setdefault(f["data"], f)                 # mesma data em duas fontes: fica uma
    return {"ano": ano, "uf": uf.upper(), "fontes": fontes, "feriados": list(por_data.values())}


def feriado_em(dia: date, uf: str = "SP") -> dict | None:
    try:
        lista = feriados(dia.year, uf)["feriados"]
    except Indisponivel:
        return None
    return next((f for f in lista if f["data"] == dia.isoformat()), None)


__all__ = ["clima", "clima_no_dia", "sol", "feriados", "feriado_em", "NaoEncontrado"]
