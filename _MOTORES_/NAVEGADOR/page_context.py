"""Buffer limitado de mensagens de console por página."""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Mapping

from _NUCLEO_.APP.browser_context import MAX_CONSOLE, MAX_MENSAGENS_CONSOLE


class ConsoleMessageBuffer:
    def __init__(self) -> None:
        self._messages: deque[str] = deque()
        self._size = 0

    def append(self, message: str) -> None:
        texto = str(message).strip()
        if not texto:
            return
        if len(texto) > MAX_CONSOLE:
            texto = texto[-MAX_CONSOLE:]
        if self._messages:
            self._size += 1
        self._messages.append(texto)
        self._size += len(texto)
        while len(self._messages) > MAX_MENSAGENS_CONSOLE or self._size > MAX_CONSOLE:
            removida = self._messages.popleft()
            self._size -= len(removida)
            if self._messages:
                self._size -= 1

    def clear(self) -> None:
        self._messages.clear()
        self._size = 0

    def snapshot(self) -> str:
        return "\n".join(self._messages)


def decode_page_capture_result(
    value: object,
) -> tuple[dict[str, str] | None, str | None]:
    """Converte resultados JS/QJSValue em campos de texto seguros para o host."""
    resultado = value
    for _ in range(2):
        if isinstance(resultado, str):
            try:
                resultado = json.loads(resultado)
            except json.JSONDecodeError:
                return None, "resultado JavaScript não era JSON válido"
            continue
        if isinstance(resultado, Mapping):
            break
        converter = getattr(resultado, "toVariant", None)
        if not callable(converter):
            motivo = (
                "JavaScript retornou resultado vazio"
                if resultado is None
                else "resultado JavaScript não era objeto"
            )
            return None, motivo
        try:
            convertido = converter()
        except (RuntimeError, TypeError, ValueError):
            return None, "conversão do resultado JavaScript falhou"
        if convertido is resultado:
            return None, "resultado JavaScript não era objeto"
        resultado = convertido
    if not isinstance(resultado, Mapping):
        return None, "resultado JavaScript não era objeto"

    erro = resultado.get("erro")
    motivo = None
    if erro:
        tipos_esperados = {
            "Error",
            "TypeError",
            "ReferenceError",
            "SyntaxError",
            "RangeError",
        }
        tipo = str(erro)
        motivo = (
            f"script da página lançou {tipo}"
            if tipo in tipos_esperados
            else "script da página encontrou um erro"
        )

    campos: dict[str, str] = {}
    for nome in ("texto_visivel", "html_resumido"):
        conteudo = resultado.get(nome, "")
        if not isinstance(conteudo, str):
            return None, "campos capturados tinham tipo inválido"
        campos[nome] = conteudo
    return campos, motivo
