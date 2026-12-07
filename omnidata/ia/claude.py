"""Adaptador Claude (API da Anthropic). Só é usado se ANTHROPIC_API_KEY estiver configurada; sem chave, o sistema usa `regras`.
O SDK é importado só aqui (requirements-ia.txt), para não pesar nos bots que não usam IA."""
import json
import os

from .base import INSTRUCOES, ErroIA, Provedor, ResultadoIA, delimitar, validar
from .esquemas import ESQUEMAS


def _esquema_estrito(modelo) -> dict:
    s = modelo.model_json_schema()

    def fechar(no):
        if isinstance(no, dict):
            if no.get("type") == "object":
                no["additionalProperties"] = False
                no["required"] = list((no.get("properties") or {}).keys())
            for k in ("maxLength", "maxItems", "minimum", "maximum"):   # validados depois pelo pydantic
                no.pop(k, None)
            for v in no.values():
                fechar(v)
        elif isinstance(no, list):
            for v in no:
                fechar(v)
    fechar(s)
    return s


class Claude(Provedor):
    nome = "claude"
    credenciais = ("ANTHROPIC_API_KEY",)

    def __init__(self, modelo="claude-opus-5-5", esforco="low", cliente=None):
        self.modelo, self.esforco, self._cliente = modelo, esforco, cliente

    def cliente(self):
        if self._cliente is None:
            try:
                import anthropic
            except ImportError as exc:
                raise ErroIA("SDK anthropic não instalado (pip install -r requirements-ia.txt)") from exc
            self._cliente = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], max_retries=2, timeout=60)
        return self._cliente

    def extrair(self, tarefa, texto, contexto=""):
        if tarefa not in ESQUEMAS:
            return ResultadoIA(tarefa, None, self.nome, self.modelo, False, "tarefa desconhecida")
        r = self.cliente().messages.create(
            model=self.modelo, max_tokens=4000, system=INSTRUCOES,
            messages=[{"role": "user", "content": f"Tarefa: {tarefa}. {contexto}\n\n{delimitar(texto)}"}],
            output_config={"effort": self.esforco, "format": {"type": "json_schema", "schema": _esquema_estrito(ESQUEMAS[tarefa])}})
        uso = {"entrada": getattr(r.usage, "input_tokens", 0), "saida": getattr(r.usage, "output_tokens", 0)}
        if r.stop_reason == "refusal":
            return ResultadoIA(tarefa, None, self.nome, self.modelo, False, "o modelo recusou", uso)
        if r.stop_reason == "max_tokens":
            return ResultadoIA(tarefa, None, self.nome, self.modelo, False, "resposta cortada (max_tokens)", uso)
        bruto = next((b.text for b in r.content if b.type == "text"), "")
        try:
            dados, aviso = validar(tarefa, json.loads(bruto))
        except ValueError:
            dados, aviso = None, "resposta não é JSON"
        return ResultadoIA(tarefa, dados, self.nome, self.modelo, dados is not None, aviso, uso)
