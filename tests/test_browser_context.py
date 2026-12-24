import json
import unittest

from _NUCLEO_.APP.browser_context import (
    MAX_CONSOLE,
    MAX_ENVELOPE,
    MAX_HTML_RESUMIDO,
    MAX_TEXTO_VISIVEL,
    preparar_contexto_pagina,
)
from _NUCLEO_.contratos import CapabilityUnavailable


class BrowserContextTests(unittest.TestCase):
    def test_context_accepts_local_http_pages(self):
        resultado = preparar_contexto_pagina({
            "url": "http://localhost:8000/",
            "titulo": "Local server",
            "texto_visivel": "Local content",
            "html_resumido": "<main>Local content</main>",
            "console": "",
        })

        self.assertNotIsInstance(resultado, CapabilityUnavailable)

    def test_context_fields_and_serialized_envelope_are_bounded(self):
        resultado = preparar_contexto_pagina({
            "url": "https://example.com/page",
            "titulo": "Example " * 200,
            "texto_visivel": "texto " * 3000,
            "html_resumido": "<main>" + "html " * 2000 + "</main>",
            "console": "erro " * 1000,
        })

        self.assertNotIsInstance(resultado, CapabilityUnavailable)
        titulo, serializado = resultado
        envelope = json.loads(serializado)
        self.assertLessEqual(len(titulo), 1000)
        self.assertLessEqual(len(envelope["texto_visivel"]), MAX_TEXTO_VISIVEL)
        self.assertLessEqual(len(envelope["html_resumido"]), MAX_HTML_RESUMIDO)
        self.assertLessEqual(len(envelope["console"]), MAX_CONSOLE)
        self.assertLessEqual(len(serializado), MAX_ENVELOPE)

    def test_rejects_non_http_urls_and_malformed_payloads(self):
        for contexto in (
            {
                "url": "file:///tmp/page.html",
                "titulo": "Page",
                "texto_visivel": "text",
                "html_resumido": "",
                "console": "",
            },
            {
                "url": "https://example.com",
                "titulo": "Page",
                "texto_visivel": 123,
                "html_resumido": "",
                "console": "",
            },
            None,
        ):
            with self.subTest(contexto=contexto):
                self.assertIsInstance(
                    preparar_contexto_pagina(contexto),
                    CapabilityUnavailable,
                )

    def test_large_unicode_and_escaped_content_stays_within_aggregate_limit(self):
        resultado = preparar_contexto_pagina({
            "url": "https://example.com",
            "titulo": "Página",
            "texto_visivel": ('"á\n' * 12_000),
            "html_resumido": ("<p>&" * 8_000),
            "console": ("erro\n" * 4_000),
        })

        self.assertNotIsInstance(resultado, CapabilityUnavailable)
        self.assertLessEqual(len(resultado[1]), MAX_ENVELOPE)


if __name__ == "__main__":
    unittest.main()
