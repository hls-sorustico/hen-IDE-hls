"""Extração incremental de URLs locais sem alterar a saída do terminal."""

from __future__ import annotations

import re

from _NUCLEO_.APP.browser_address import normalizar_url_servidor_local

_URL_LOCAL_RE = re.compile(
    r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0):\d{1,5}"
    r"[^\s\x1b<>\"']*",
    re.IGNORECASE,
)
_PONTUACAO_FINAL = ".,;:!?)]}"
_MAX_BUFFER = 8192


class TerminalLocalUrlScanner:
    """Acumula fragmentos até fim de linha e emite URLs locais completas."""

    def __init__(self) -> None:
        self._buffer = ""

    def feed(self, text: str) -> list[str]:
        if not text:
            return []
        self._buffer += text
        linhas = re.split(r"[\r\n]", self._buffer)
        self._buffer = linhas.pop()
        if len(self._buffer) > _MAX_BUFFER:
            self._buffer = self._buffer[-_MAX_BUFFER:]
        return self._extrair(linhas)

    def flush(self) -> list[str]:
        linha = self._buffer
        self._buffer = ""
        return self._extrair([linha] if linha else [])

    @staticmethod
    def _extrair(linhas: list[str]) -> list[str]:
        urls = []
        for linha in linhas:
            for match in _URL_LOCAL_RE.finditer(linha):
                url = match.group().rstrip(_PONTUACAO_FINAL)
                if normalizar_url_servidor_local(url) is not None:
                    urls.append(url)
        return urls
