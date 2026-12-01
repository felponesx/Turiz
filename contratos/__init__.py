"""Contrato único de comunicação dos bots (TURIZ AI). Todo bot recebe uma TarefaBot e devolve um ResultadoBot.
Trocar o modelo/método de um bot não exige mexer no resto, desde que ele respeite este contrato."""
from .modelos import Achado, Evidencia, ResultadoBot, StatusTarefa, TarefaBot  # noqa: F401
