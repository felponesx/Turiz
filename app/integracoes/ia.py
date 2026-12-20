"""Busca em linguagem natural com IA (Google Gemini): transforma a frase em filtros de evento.

A IA NUNCA inventa eventos: só devolve filtros, que são validados aqui e aplicados à consulta normal do banco.
Só o texto da busca é enviado ao Google (nunca dados de conta, localização ou histórico)."""
import json
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from ..eventos import taxonomia
from ..eventos.consulta import Filtros
from .base import Indisponivel, chave, provedor, requisitar

GEMINI = provedor(id="gemini", nome="Google Gemini", categoria="ia", faz="Entende buscas como \"show de rock barato sábado à noite\"",
                  variaveis=("GEMINI_API_KEY",), ativar_com="TURIZ_GEMINI", opcionais=("GEMINI_MODELO",), obter_em="https://aistudio.google.com/apikey",
                  observacao="DESATIVADO por decisão do dono (a captação por redes sociais passa pelo Muse); para religar: TURIZ_GEMINI=1. Modelo padrão em GEMINI_MODELO (padrão gemini-2.5-flash). Só o texto da busca é enviado.")
FUSO = ZoneInfo("America/Sao_Paulo")

INSTRUCAO = """Você converte uma busca de eventos em filtros JSON. Responda SÓ com um objeto JSON com estas chaves (use null quando não souber):
"categoria": uma destas slugs ou null: {slugs};
"data_de": data inicial AAAA-MM-DD ou null; "data_ate": data final AAAA-MM-DD (inclusiva) ou null;
"gratuito": true/false/null; "preco_max": número em reais ou null; "cidade": nome da cidade ou null;
"tipo_local": "bar", "restaurante" ou null; "texto": palavras importantes que sobram (artista, local, nome do evento) ou null.
Hoje é {hoje} ({dia_semana}), fuso de São Paulo. Não invente nada que a busca não diga.
Busca: {busca}"""
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def _data(v):
    try:
        return datetime.strptime(str(v), "%Y-%m-%d").replace(tzinfo=FUSO)
    except (TypeError, ValueError):
        return None


def validar(d: dict) -> tuple[Filtros, dict]:
    """Aceita só campos e valores conhecidos; o resto é descartado."""
    f, info = Filtros(), {}
    slugs = {c[0] for c in taxonomia.CATEGORIAS}
    if d.get("categoria") in slugs:
        f.categoria = info["categoria"] = d["categoria"]
    ini, fim = _data(d.get("data_de")), _data(d.get("data_ate"))
    if ini or fim:
        ini = ini or fim
        fim = (fim or ini) + timedelta(days=1)
        if fim > ini and (fim - ini).days <= 400:
            f.data_de, f.data_ate = ini.astimezone(timezone.utc), fim.astimezone(timezone.utc)
            info["quando"] = f"{ini.date().isoformat()} a {(fim - timedelta(days=1)).date().isoformat()}"
    if isinstance(d.get("gratuito"), bool) and d["gratuito"]:
        f.gratuito = info["gratuito"] = True
    if isinstance(d.get("preco_max"), (int, float)) and 0 < d["preco_max"] < 100000:
        f.preco_max = info["preco_max"] = float(d["preco_max"])
    if isinstance(d.get("cidade"), str) and 1 < len(d["cidade"]) <= 80:
        f.cidade = info["cidade"] = d["cidade"].strip()
    if d.get("tipo_local") in ("bar", "restaurante"):
        f.tipo_local = info["tipo_local"] = d["tipo_local"]
    if isinstance(d.get("texto"), str) and 1 < len(d["texto"].strip()) <= 120:
        f.q = info["texto_livre"] = d["texto"].strip()
    return f, info


def interpretar(texto: str, agora: datetime | None = None) -> tuple[Filtros, dict]:
    k = chave(GEMINI)
    modelo = os.getenv("GEMINI_MODELO", "gemini-2.5-flash")
    agora = (agora or datetime.now(timezone.utc)).astimezone(FUSO)
    prompt = INSTRUCAO.format(slugs=", ".join(c[0] for c in taxonomia.CATEGORIAS), hoje=agora.date().isoformat(),
                              dia_semana=DIAS[agora.weekday()], busca=texto[:200])
    r = requisitar(GEMINI, "POST", f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
                   headers={"x-goog-api-key": k, "Content-Type": "application/json"},
                   json_corpo={"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                               "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "maxOutputTokens": 300}},
                   ttl=3600, segredos=(k,), timeout=15)
    try:
        txt = r["candidates"][0]["content"]["parts"][0]["text"]
        dados = json.loads(txt)
    except (KeyError, IndexError, TypeError, ValueError):
        raise Indisponivel("Google Gemini: resposta fora do formato esperado")
    if not isinstance(dados, dict):
        raise Indisponivel("Google Gemini: resposta fora do formato esperado")
    f, info = validar(dados)
    info.update({"texto": texto, "interpretado_por": "gemini"})
    return f, info
