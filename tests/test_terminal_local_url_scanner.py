import unittest

from _NUCLEO_.APP.terminal_local_url_scanner import TerminalLocalUrlScanner


class TerminalLocalUrlScannerTests(unittest.TestCase):
    def test_scans_local_url_split_across_output_chunks(self):
        scanner = TerminalLocalUrlScanner()

        self.assertEqual(scanner.feed("Server at http://local"), [])
        self.assertEqual(
            scanner.feed("host:5000/api\n"),
            ["http://localhost:5000/api"],
        )

    def test_scans_all_local_aliases_and_both_schemes(self):
        scanner = TerminalLocalUrlScanner()

        self.assertEqual(
            scanner.feed(
                "http://127.0.0.1:8000/; "
                "https://0.0.0.0:8443/path.\r\n"
            ),
            [
                "http://127.0.0.1:8000/",
                "https://0.0.0.0:8443/path",
            ],
        )

    def test_ignores_non_local_and_invalid_urls_and_flushes_partial_line(self):
        scanner = TerminalLocalUrlScanner()

        self.assertEqual(
            scanner.feed(
                "http://192.168.1.2:8000/ http://localhost:70000/\n"
            ),
            [],
        )
        self.assertEqual(scanner.feed("http://localhost:3000"), [])
        self.assertEqual(scanner.flush(), ["http://localhost:3000"])


if __name__ == "__main__":
    unittest.main()
