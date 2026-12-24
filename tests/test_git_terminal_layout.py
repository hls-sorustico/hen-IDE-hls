import importlib.util
import os
import unittest


_TEM_QT = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(_TEM_QT, "PySide6 não está instalado neste ambiente")
class GitTerminalLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_terminal_sends_only_its_last_80_lines_to_ia(self):
        from _MOTORES_.GITS.git_terminal import GitTerminal

        terminal = GitTerminal()
        enviados = []
        terminal.contexto_terminal_solicitado.connect(
            lambda conteudo, origem: enviados.append((conteudo, origem))
        )
        terminal.setPlainText("\n".join(f"linha {i}" for i in range(100)))

        terminal._btn_ia.click()

        self.assertEqual(len(enviados), 1)
        linhas, origem = enviados[0][0].splitlines(), enviados[0][1]
        self.assertEqual(len(linhas), 80)
        self.assertEqual(linhas[0], "linha 20")
        self.assertEqual(linhas[-1], "linha 99")
        self.assertEqual(origem, "Git (últimas 80 linhas)")
        terminal.deleteLater()
        self.app.processEvents()

    def test_progress_label_has_reserved_line_above_log_viewport(self):
        from _MOTORES_.GITS.git_terminal import GitTerminal

        terminal = GitTerminal()
        terminal.resize(320, 180)
        terminal.show()
        terminal.iniciar_progresso("Push")
        self.app.processEvents()

        self.assertGreaterEqual(
            terminal.viewport().geometry().top(),
            terminal._rotulo_progresso.geometry().bottom() + 1,
        )
        terminal.deleteLater()
        self.app.processEvents()

    def test_release_configuration_is_scrollable(self):
        from types import SimpleNamespace
        from PySide6.QtWidgets import QScrollArea
        from _MOTORES_.TERMINAIS.painel_release import PainelRelease

        painel = PainelRelease(host=SimpleNamespace(project_path=None))

        scroll = painel.findChild(QScrollArea)
        self.assertIsNotNone(scroll)
        self.assertTrue(scroll.widgetResizable())
        self.assertIsNotNone(scroll.widget())
        painel.deleteLater()
        self.app.processEvents()

    def test_sac_project_actions_are_inside_scroll_area(self):
        from PySide6.QtWidgets import QScrollArea
        from _MOTORES_.SAC.painel_projeto import PainelProjeto

        painel = PainelProjeto()

        scroll = painel.findChild(QScrollArea)
        self.assertIsNotNone(scroll)
        self.assertTrue(scroll.widgetResizable())
        self.assertIs(scroll.widget(), painel._aba_status)
        painel.deleteLater()
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
