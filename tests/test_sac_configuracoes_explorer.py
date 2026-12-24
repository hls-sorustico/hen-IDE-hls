#ao; test_sac_configuracoes_explorer.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros
#: para Brasileiros!
#: ───────────────────────/─────────────────

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


_TEM_QT = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(_TEM_QT, "PySide6 não está instalado neste ambiente")
class SACConfigurationExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_save_and_external_reload_are_reflected_in_the_json_and_form(self):
        from _MOTORES_.SAC.configuracao import ConfiguracaoSAC
        import _MOTORES_.SAC.painel_configuracoes as painel_modulo

        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "sac.json"
            configuracao = ConfiguracaoSAC(caminho)
            with (
                patch.object(painel_modulo, "ARQUIVO_SAC_CONFIG", str(caminho)),
                patch.object(
                    painel_modulo, "sac_config_global", return_value=configuracao
                ),
            ):
                painel = painel_modulo.PainelConfiguracoesSAC()
                try:
                    salvos = []
                    painel.configuracao_salva.connect(salvos.append)

                    painel._min_arquivos.setValue(7)
                    painel._salvar_preferencias()

                    self.assertEqual(
                        json.loads(caminho.read_text(encoding="utf-8"))[
                            "documentador"
                        ]["min_arquivos_pasta"],
                        7,
                    )
                    self.assertEqual(salvos, [str(caminho)])

                    dados = json.loads(caminho.read_text(encoding="utf-8"))
                    dados["documentador"]["min_arquivos_pasta"] = 9
                    caminho.write_text(
                        json.dumps(dados), encoding="utf-8"
                    )
                    painel._recarregar_externo()

                    self.assertEqual(painel._min_arquivos.value(), 9)
                finally:
                    painel.close()
                    painel.deleteLater()
                    self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
