#ao; test_lazy_lower_panels.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

import importlib.util
import os
import unittest


_TEM_QT = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(_TEM_QT, "PySide6 não está instalado neste ambiente")
class LazyLowerPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_panel_factory_runs_only_when_requested(self):
        from PySide6.QtWidgets import QLabel, QWidget
        from _NUCLEO_.APP.painel_abas_inferiores import PainelAbasInferiores

        carregamentos = []
        placeholder = QLabel("Carregamento adiado")
        painel = PainelAbasInferiores([
            ("Executável", "mdi.package-variant-closed", placeholder),
        ])
        real = QWidget()
        painel.registrar_fabrica_lazy(
            "Executável",
            lambda: (carregamentos.append("Executável"), real)[1],
        )

        self.assertEqual(carregamentos, [])
        self.assertIsNone(painel.executavel)

        self.assertIsNone(painel.mostrar_executavel())
        self.app.processEvents()

        self.assertEqual(carregamentos, ["Executável"])
        self.assertIs(painel.executavel, real)
        self.assertIs(painel._pilha.currentWidget(), real)
        painel.deleteLater()
        self.app.processEvents()

    def test_release_panel_has_its_own_lazy_tab(self):
        from PySide6.QtWidgets import QLabel, QWidget
        from _NUCLEO_.APP.painel_abas_inferiores import PainelAbasInferiores

        carregamentos = []
        painel = PainelAbasInferiores([
            ("Executável", "mdi.package-variant-closed", QLabel("Local")),
            ("Release", "mdi.github", QLabel("Release")),
        ])
        release = QWidget()
        painel.registrar_fabrica_lazy(
            "Release",
            lambda: (carregamentos.append("Release"), release)[1],
        )

        self.assertIsNone(painel.release)
        self.assertIsNone(painel.mostrar_release())
        self.app.processEvents()

        self.assertEqual(carregamentos, ["Release"])
        self.assertIs(painel.release, release)
        self.assertIs(painel._pilha.currentWidget(), release)
        painel.deleteLater()
        self.app.processEvents()

    def test_dist_groups_executable_release_and_apk_panels(self):
        from PySide6.QtWidgets import QLabel
        from _MOTORES_.TERMINAIS.painel_dist import PainelDist
        from _NUCLEO_.APP.painel_abas_inferiores import PainelAbasInferiores

        executavel = QLabel("Build local")
        release = QLabel("Publicar Release")
        apk = QLabel("APK futuro")
        dist = PainelDist(executavel, release, apk)
        painel = PainelAbasInferiores([
            ("Dist", "mdi.package-variant-closed", QLabel("Carregamento adiado")),
        ])
        painel.registrar_fabrica_lazy("Dist", lambda: dist)

        self.assertIsNone(painel.executavel)
        self.assertIsNone(painel.mostrar_release())
        self.assertIs(painel.dist, dist)
        self.assertIs(painel.executavel, executavel)
        self.assertIs(painel.release, release)
        self.assertIs(painel.apk, apk)
        self.assertIs(painel._pilha.currentWidget(), dist)
        self.assertIs(dist._abas.currentWidget(), release)

        self.assertIsNone(painel.mostrar_apk())
        self.assertIs(dist._abas.currentWidget(), apk)
        self.assertIsNone(painel.mostrar_executavel())
        self.assertIs(dist._abas.currentWidget(), executavel)
        self.assertEqual(
            [dist._abas.tabText(i) for i in range(dist._abas.count())],
            ["Executável", "Release", "APK"],
        )

        painel.deleteLater()
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
