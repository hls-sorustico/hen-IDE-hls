#ao; test_venv_projeto.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

import unittest
import tempfile
from unittest.mock import call, patch
from pathlib import Path

from _MOTORES_.DISTRIBUIR import venv_projeto


class ResolverPythonPyInstallerTests(unittest.TestCase):
    def test_discovers_venv_by_marker_without_assuming_folder_name(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            ambiente = raiz / "tools" / "runtime-python"
            (ambiente / "pyvenv.cfg").parent.mkdir(parents=True)
            (ambiente / "pyvenv.cfg").write_text("", encoding="utf-8")
            python = ambiente / "bin" / "python"
            python.parent.mkdir()
            python.write_text("", encoding="utf-8")

            self.assertEqual(
                venv_projeto.achar_python_projeto(str(raiz)),
                str(python),
            )

    @patch.object(venv_projeto, "python_tem_pyinstaller")
    def test_prefere_venv_do_projeto(self, verificar):
        verificar.return_value = True

        escolhido, precisa_instalar = venv_projeto.resolver_python_pyinstaller(
            "python-projeto", "python-compartilhado"
        )

        self.assertEqual(escolhido, "python-projeto")
        self.assertFalse(precisa_instalar)
        comando = venv_projeto.comando_execucao_pyinstaller(
            escolhido, "app.spec", "dist", "work"
        )
        self.assertEqual(comando[0], "python-projeto")
        verificar.assert_called_once_with("python-projeto")

    @patch.object(venv_projeto, "python_tem_pyinstaller")
    def test_tenta_venv_compartilhada_se_faltar_no_projeto(self, verificar):
        verificar.side_effect = [False, True]

        escolhido, precisa_instalar = venv_projeto.resolver_python_pyinstaller(
            "python-projeto", "python-compartilhado"
        )

        self.assertEqual(escolhido, "python-compartilhado")
        self.assertFalse(precisa_instalar)
        comando = venv_projeto.comando_execucao_pyinstaller(
            escolhido, "app.spec", "dist", "work"
        )
        self.assertEqual(comando[0], "python-compartilhado")
        self.assertEqual(
            verificar.call_args_list,
            [call("python-projeto"), call("python-compartilhado")],
        )

    @patch.object(venv_projeto, "python_tem_pyinstaller", return_value=False)
    def test_instala_e_executa_na_venv_projeto_se_faltar_nas_duas(self, verificar):
        escolhido, precisa_instalar = venv_projeto.resolver_python_pyinstaller(
            "python-projeto", "python-compartilhado"
        )

        self.assertEqual(escolhido, "python-projeto")
        self.assertTrue(precisa_instalar)
        comando_pip = venv_projeto.comando_instalacao_pyinstaller(escolhido)
        comando_build = venv_projeto.comando_execucao_pyinstaller(
            escolhido, "app.spec", "dist", "work"
        )
        self.assertEqual(comando_pip[0], "python-projeto")
        self.assertEqual(comando_build[0], "python-projeto")
        self.assertEqual(verificar.call_count, 2)
