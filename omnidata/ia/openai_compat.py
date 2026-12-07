"""Adaptador para qualquer servidor compatível com a API de chat da OpenAI (OpenAI, ou modelos abertos servidos por vLLM/Ollama/etc.).
Precisa de TURIZ_IA_OPENAI_URL (base, ex.: https://api.openai.com/v1), TURIZ_IA_OPENAI_KEY e TURIZ_IA_MODELO_OPENAI. Sem eles fica desligado."""
import json
import os

import httpx

from .base import INSTRUCOES, Provedor, ResultadoIA, delimitar, validar
from .esquemas import ESQUEMAS


class OpenAICompat(Provedor):
    nome = "openai"
    credenciais = ("TURIZ_IA_OPENAI_URL", "TURIZ_IA_OPENAI_KEY", "TURIZ_IA_MODELO_OPENAI")

    def __init__(self, modelo="", cliente=None):
        self.modelo, self._cliente = modelo, cliente

    def extrair(self, tarefa, texto, contexto=""):
        if tarefa not in ESQUEMAS:
            return ResultadoIA(tarefa, None, self.nome, self.modelo, False, "tarefa desconhecida")
        url = os.environ["TURIZ_IA_OPENAI_URL"].rstrip("/") + "/chat/completions"
        if not url.startswith("https://") and not url.startswith("http://localhost"):
            return ResultadoIA(tarefa, None, self.nome, self.modelo, False, "URL do provedor precisa ser https")
        esquema = ESQUEMAS[tarefa].model_json_schema()
        corpo = {"model": self.modelo, "messages": [
            {"role": "system", "content": INSTRUCOES + " Responda só com um JSON que siga este esquema: " + json.dumps(esquema, ensure_ascii=False)},
            {"role": "user", "content": f"Tarefa: {tarefa}. {contexto}\n\n{delimitar(texto)}"}], "response_format": {"type": "json_object"}}
        cli = self._cliente or httpx.Client(timeout=60)
        r = cli.post(url, json=corpo, headers={"Authorization": f"Bearer {os.environ['TURIZ_IA_OPENAI_KEY']}"})
        if r.status_code != 200:
            return ResultadoIA(tarefa, None, self.nome, self.modelo, False, f"HTTP {r.status_code}")
        try:
            d = r.json()
            dados, aviso = validar(tarefa, json.loads(d["choices"][0]["message"]["content"]))
            uso = {"entrada": d.get("usage", {}).get("prompt_tokens", 0), "saida": d.get("usage", {}).get("completion_tokens", 0)}
        except (ValueError, KeyError, IndexError, TypeError):
            return ResultadoIA(tarefa, None, self.nome, self.modelo, False, "resposta em formato inesperado")
        return ResultadoIA(tarefa, dados, self.nome, self.modelo, dados is not None, aviso, uso)
