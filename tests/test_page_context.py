import json
import unittest

from _MOTORES_.NAVEGADOR.page_context import (
    ConsoleMessageBuffer,
    decode_page_capture_result,
)


class ConsoleMessageBufferTests(unittest.TestCase):
    def test_retains_only_the_most_recent_fifty_messages(self):
        buffer = ConsoleMessageBuffer()
        for index in range(60):
            buffer.append(f"warning {index}")

        mensagens = buffer.snapshot().splitlines()
        self.assertEqual(len(mensagens), 50)
        self.assertEqual(mensagens[0], "warning 10")
        self.assertEqual(mensagens[-1], "warning 59")

    def test_console_storage_stays_below_four_thousand_characters(self):
        buffer = ConsoleMessageBuffer()
        for index in range(50):
            buffer.append(f"{index:02} " + "x" * 77)
        self.assertLessEqual(len(buffer.snapshot()), 4000)

        buffer.clear()
        buffer.append("x" * 5000)
        self.assertEqual(len(buffer.snapshot()), 4000)

        buffer.append("latest")
        self.assertEqual(buffer.snapshot(), "latest")

    def test_page_capture_decoder_accepts_json_and_qjsvalue_variants(self):
        conteudo = {
            "texto_visivel": "Page text",
            "html_resumido": "<main>Page text</main>",
        }

        self.assertEqual(
            decode_page_capture_result(json.dumps(conteudo)),
            (conteudo, None),
        )

        class JsResult:
            def toVariant(self):
                return conteudo

        self.assertEqual(
            decode_page_capture_result(JsResult()),
            (conteudo, None),
        )

    def test_page_capture_decoder_reports_safe_failure_reasons(self):
        self.assertEqual(
            decode_page_capture_result(None),
            (None, "JavaScript retornou resultado vazio"),
        )
        self.assertEqual(
            decode_page_capture_result(
                '{"texto_visivel":"","html_resumido":"","erro":"TypeError"}'
            ),
            (
                {"texto_visivel": "", "html_resumido": ""},
                "script da página lançou TypeError",
            ),
        )


if __name__ == "__main__":
    unittest.main()
