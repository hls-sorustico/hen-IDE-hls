"""Opt-in integration tests against the production terminal widgets/processes.

Run on Windows with PowerShell, PySide6, and pywinpty:
    $env:HEN_TERMINAL_LIVE_TESTS = "1"
    python -m unittest tests.test_terminal_live_integration

The PowerShell tests skip rather than fall back to QProcess or a fake backend.
"""

import importlib.util
import os
import sys
import time
import unittest

_HAS_QT = importlib.util.find_spec("PySide6") is not None
_LIVE_TESTS = os.environ.get("HEN_TERMINAL_LIVE_TESTS") == "1"
_PS_TESTS = _HAS_QT and _LIVE_TESTS and os.name == "nt"
_RUN_TESTS = _HAS_QT and _LIVE_TESTS


@unittest.skipUnless(
    _PS_TESTS,
    "requer Windows, PySide6 e HEN_TERMINAL_LIVE_TESTS=1",
)
class PowerShellLiveIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from _MOTORES_.TERMINAIS.powershell.widget import PowerShellTerminalWidget

        cls.app = QApplication.instance() or QApplication([])
        cls.QTest = QTest
        cls.widget_type = PowerShellTerminalWidget

    def setUp(self):
        self.widget = self.widget_type()
        self.widget.show()
        self.widget.console.setFocus()
        self.assertTrue(
            self._wait(lambda: self.widget._setup_concluido, timeout=8),
            "PowerShell não concluiu o setup",
        )
        if self.widget._pty_backend.mode != "winpty":
            self.widget.close()
            self.skipTest(
                "WinPTY real indisponível; não testar fallback como PowerShell interativo"
            )

    def tearDown(self):
        if getattr(self, "widget", None) is not None:
            self.widget.close()
            self.app.processEvents()

    def _wait(self, predicate, timeout=5):
        limite = time.monotonic() + timeout
        while time.monotonic() < limite:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(0.02)
        return bool(predicate())

    def _digitar_e_executar(self, texto, esperado, edicoes=()):
        self.widget.console.setFocus()
        self.QTest.keyClicks(self.widget.console, texto)
        for tecla, repeticoes in edicoes:
            for _ in range(repeticoes):
                self.QTest.keyClick(self.widget.console, tecla)

        self.assertTrue(
            self._wait(
                lambda: esperado in self.widget.console.toPlainText(),
                timeout=3,
            ),
            f"linha digitada não apareceu como esperado: {esperado!r}",
        )
        self.assertEqual(self.widget.console.toPlainText().count(esperado), 1)
        linha = self.widget._pty_input_buffer
        self.assertEqual(linha, esperado)
        self.QTest.keyClick(self.widget.console, self._return_key())
        self.assertTrue(
            self._wait(
                lambda: esperado.split("'")[1] in self.widget.console.toPlainText(),
                timeout=8,
            ),
            f"saída esperada não apareceu: {esperado!r}",
        )

    @staticmethod
    def _return_key():
        from PySide6.QtCore import Qt

        return Qt.Key_Return

    def test_normal_typing_and_unicode(self):
        self._digitar_e_executar(
            "Write-Output 'HEN_ação_123_OK'",
            "Write-Output 'HEN_ação_123_OK'",
        )

    def test_midline_insertion(self):
        from PySide6.QtCore import Qt

        self._digitar_e_executar(
            "Write-Output 'HEN_ABD_OK'",
            "Write-Output 'HEN_ABCD_OK'",
            ((Qt.Key_Left, 5),),
        )

    def test_backspace_and_delete(self):
        from PySide6.QtCore import Qt

        self._digitar_e_executar(
            "Write-Output 'HEN_BACKSPACEX_OK'",
            "Write-Output 'HEN_BACKSPACE_OK'",
            ((Qt.Key_Left, 4), (Qt.Key_Backspace, 1)),
        )
        self._digitar_e_executar(
            "Write-Output 'HEN_DELEXTE_OK'",
            "Write-Output 'HEN_DELETE_OK'",
            ((Qt.Key_Left, 7), (Qt.Key_Delete, 1)),
        )


@unittest.skipUnless(
    _RUN_TESTS,
    "requer PySide6 e HEN_TERMINAL_LIVE_TESTS=1",
)
class RunLiveIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from _MOTORES_.TERMINAIS.terminal_run import RunOutputWidget

        cls.app = QApplication.instance() or QApplication([])
        cls.QTest = QTest
        cls.widget_type = RunOutputWidget
        cls.probe = os.path.join(
            os.path.dirname(__file__),
            "fixtures",
            "terminal_interactive_probe.py",
        )

    def test_stdin_survives_asynchronous_output_and_multiple_answers(self):
        widget = self.widget_type()
        widget.show()
        self.addCleanup(widget.close)

        self.assertTrue(widget.executar_python(self.probe, sys.executable))
        for numero, resposta in enumerate(
            ("Ada Lovelace", "32 anos", "São Paulo #1"),
            start=1,
        ):
            esperado = f"[probe] pronto para a resposta {numero}"
            self.assertTrue(
                self._wait(lambda: esperado in widget.ui.toPlainText(), 8),
                f"probe não iniciou a resposta {numero}",
            )
            widget.ui.setFocus()
            self.QTest.keyClicks(widget.ui, resposta)
            self.assertTrue(
                self._wait(
                    lambda: widget.ui.toPlainText().endswith(resposta),
                    3,
                ),
                f"entrada pendente perdida na resposta {numero}",
            )
            self.QTest.keyClick(widget.ui, self._return_key())
            recebido = f"[probe] recebido: {resposta!r}"
            self.assertTrue(
                self._wait(lambda: recebido in widget.ui.toPlainText(), 8),
                f"stdin não chegou intacto ao processo: {resposta!r}",
            )

    def _wait(self, predicate, timeout):
        limite = time.monotonic() + timeout
        while time.monotonic() < limite:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(0.02)
        return bool(predicate())

    @staticmethod
    def _return_key():
        from PySide6.QtCore import Qt

        return Qt.Key_Return


if __name__ == "__main__":
    unittest.main()
