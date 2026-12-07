"""Camada de IA independente de provedor. Todo provedor implementa `Provedor.extrair(tarefa, texto)` e devolve um ResultadoIA
validado pelo esquema da tarefa. O conteúdo das fontes é DADO NÃO CONFIÁVEL: vai delimitado, nunca como instrução."""
from .base import ErroIA, Provedor, ResultadoIA, TAREFAS, escolher, provedores  # noqa: F401
