#ao; test_browser_address.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

import unittest

from _NUCLEO_.APP.browser_address import (
    navegador_endereco_confirmado,
    normalizar_url_servidor_local,
    resolve_browser_address,
)


class BrowserAddressTests(unittest.TestCase):
    def test_http_urls_and_domains_are_normalized(self):
        self.assertEqual(
            resolve_browser_address("https://example.com/path"),
            "https://example.com/path",
        )
        self.assertEqual(
            resolve_browser_address("example.com/path"),
            "https://example.com/path",
        )
        self.assertEqual(
            resolve_browser_address("localhost:8000"),
            "http://localhost:8000",
        )

    def test_double_slash_forces_browser_routing(self):
        self.assertEqual(
            navegador_endereco_confirmado("//example.com"),
            "https://example.com",
        )
        self.assertEqual(
            navegador_endereco_confirmado("//github.com/user/repo"),
            "https://github.com/user/repo",
        )
        self.assertEqual(
            navegador_endereco_confirmado("//localhost:8000"),
            "http://localhost:8000",
        )
        self.assertEqual(
            navegador_endereco_confirmado("//google"),
            "https://www.google.com/search?q=google",
        )
        self.assertEqual(
            resolve_browser_address(
                "//python pyqt6", "DuckDuckGo"
            ),
            "https://duckduckgo.com/?q=python+pyqt6",
        )

    def test_free_text_search_uses_each_supported_provider(self):
        for provider, expected in (
            ("Google", "https://www.google.com/search?q=hen+ide"),
            ("DuckDuckGo", "https://duckduckgo.com/?q=hen+ide"),
            ("Brave", "https://search.brave.com/search?q=hen+ide"),
            ("Bing", "https://www.bing.com/search?q=hen+ide"),
        ):
            with self.subTest(provider=provider):
                self.assertEqual(
                    resolve_browser_address(
                        "hen ide", provider, search_if_invalid=True
                    ),
                    expected,
                )

    def test_barra_central_recognizes_http_urls_and_local_addresses(self):
        for value, expected in (
            ("http://localhost:8000/docs", "http://localhost:8000/docs"),
            ("https://example.com/docs", "https://example.com/docs"),
            ("example.com/docs", "https://example.com/docs"),
            ("localhost:3000", "http://localhost:3000"),
        ):
            with self.subTest(value=value):
                self.assertEqual(
                    navegador_endereco_confirmado(value),
                    expected,
                )

    def test_editor_prefixes_and_plain_text_are_not_browser_addresses(self):
        for value in (
            "@universal", "*arquivo", ":42", "#marcação", ">cmd", "texto",
            "main.py",
        ):
            with self.subTest(value=value):
                self.assertIsNone(navegador_endereco_confirmado(value))

    def test_unsafe_schemes_credentials_and_bad_ports_are_rejected(self):
        for value in (
            "javascript://alert(1)",
            "file:///etc/passwd",
            "https://user:pass@example.com",
            "example.com:70000",
            "palavras de busca",
        ):
            with self.subTest(value=value):
                self.assertIsNone(resolve_browser_address(value))

    def test_local_server_urls_normalize_host_and_keep_scheme_in_origin(self):
        self.assertEqual(
            normalizar_url_servidor_local(
                "http://0.0.0.0:8000/docs?q=1"
            ),
            (
                "http://127.0.0.1:8000/docs?q=1",
                "http://127.0.0.1:8000",
            ),
        )
        self.assertEqual(
            normalizar_url_servidor_local("https://localhost:8443/path"),
            (
                "https://127.0.0.1:8443/path",
                "https://127.0.0.1:8443",
            ),
        )
        self.assertNotEqual(
            normalizar_url_servidor_local("http://localhost:8000"),
            normalizar_url_servidor_local("https://localhost:8000"),
        )

    def test_localhost_aliases_share_the_same_normalized_origin(self):
        normalizados = [
            normalizar_url_servidor_local(url)
            for url in (
                "http://localhost:8000/",
                "http://127.0.0.1:8000/",
                "http://0.0.0.0:8000/",
            )
        ]

        self.assertEqual(
            normalizados,
            [
                (
                    "http://127.0.0.1:8000/",
                    "http://127.0.0.1:8000",
                )
            ] * 3,
        )

    def test_local_server_urls_reject_non_local_hosts_and_invalid_ports(self):
        for value in (
            "http://192.168.1.2:8000",
            "http://localhost",
            "http://localhost:70000",
            "ftp://localhost:8000",
        ):
            with self.subTest(value=value):
                self.assertIsNone(normalizar_url_servidor_local(value))


if __name__ == "__main__":
    unittest.main()

