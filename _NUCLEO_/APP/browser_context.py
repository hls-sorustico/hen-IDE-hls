"""Validação e serialização do contexto web encaminhado à IA."""

from __future__ import annotations

import json
from collections.abc import Mapping

from _NUCLEO_.APP.browser_address import is_http_url
from _NUCLEO_.contratos import CapabilityUnavailable

MAX_TEXTO_VISIVEL = 12_000
MAX_HTML_RESUMIDO = 8_000
MAX_CONSOLE = 4_000
MAX_MENSAGENS_CONSOLE = 50
MAX_ENVELOPE = 24_000
MAX_URL = 2_048
MAX_TITULO = 1_000


def preparar_contexto_pagina(
    contexto: object,
) -> tuple[str, str] | CapabilityUnavailable:
    """Valida o resultado da captura e limita o JSON serializado agregado."""
    if not isinstance(contexto, Mapping):
        return CapabilityUnavailable(
            "anexar_contexto_pagina",
            "O navegador retornou um contexto inválido.",
        )

    url = contexto.get("url")
    titulo = contexto.get("titulo")
    texto = contexto.get("texto_visivel")
    html_resumido = contexto.get("html_resumido")
    console = contexto.get("console")
    campos = (url, titulo, texto, html_resumido, console)
    if any(not isinstance(campo, str) for campo in campos):
        return CapabilityUnavailable(
            "anexar_contexto_pagina",
            "O navegador retornou campos de contexto inválidos.",
        )

    url = url.strip()
    if len(url) > MAX_URL or not is_http_url(url):
        return CapabilityUnavailable(
            "anexar_contexto_pagina",
            "A URL da página não é HTTP(S) válida.",
        )

    envelope = {
        "url": url,
        "titulo": titulo.strip()[:MAX_TITULO],
        "texto_visivel": texto[:MAX_TEXTO_VISIVEL],
        "html_resumido": html_resumido[:MAX_HTML_RESUMIDO],
        "console": "\n".join(
            console.splitlines()[-MAX_MENSAGENS_CONSOLE:]
        )[-MAX_CONSOLE:],
    }

    def serializar() -> str:
        return json.dumps(
            envelope,
            ensure_ascii=False,
            separators=(",", ":"),
        )

    conteudo = serializar()
    for campo in ("console", "html_resumido", "texto_visivel"):
        if len(conteudo) <= MAX_ENVELOPE:
            break
        original = envelope[campo]
        menor, maior = 0, len(original)
        while menor < maior:
            meio = (menor + maior + 1) // 2
            envelope[campo] = original[-meio:] if campo == "console" and meio else (
                original[:meio] if meio else ""
            )
            if len(serializar()) <= MAX_ENVELOPE:
                menor = meio
            else:
                maior = meio - 1
        envelope[campo] = original[-menor:] if campo == "console" and menor else (
            original[:menor] if menor else ""
        )
        conteudo = serializar()

    if len(conteudo) > MAX_ENVELOPE:
        return CapabilityUnavailable(
            "anexar_contexto_pagina",
            "O contexto da página excede o limite permitido.",
        )
    if not any(envelope[campo] for campo in ("texto_visivel", "html_resumido", "console")):
        return CapabilityUnavailable(
            "anexar_contexto_pagina",
            "A página não contém conteúdo disponível para anexar.",
        )

    return envelope["titulo"] or url, conteudo
