import ast
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_MODULO_PATH = (
    Path(__file__).resolve().parents[1]
    / "_MOTORES_"
    / "EDITORES"
    / "Mult_Linguas"
    / "Python"
    / "imports_nao_usados.py"
)
_SPEC = importlib.util.spec_from_file_location(
    "_imports_nao_usados_test", _MODULO_PATH
)
_MODULO = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULO)
intervalos_imports_nao_usados = _MODULO.intervalos_imports_nao_usados
simbolo_disponibilizado_por_import_star = (
    _MODULO.simbolo_disponibilizado_por_import_star
)
analisar_diagnosticos_pyflakes = _MODULO.analisar_diagnosticos_pyflakes

try:
    from pyflakes.checker import Checker
    from pyflakes import messages as _mensagens_pyflakes
except ImportError:
    Checker = None
    _mensagens_pyflakes = None


class ImportsNaoUsadosTests(unittest.TestCase):
    def test_isola_alias_nao_usado_em_import_com_varios_nomes(self):
        codigo = "from typing import Optional, Literal\n"
        arvore = ast.parse(codigo)

        intervalos = intervalos_imports_nao_usados(
            codigo, arvore, {1: {"typing.Literal"}}
        )

        bloco, inicio, tamanho = intervalos[0]
        self.assertEqual(bloco, 0)
        self.assertEqual(codigo.splitlines()[bloco][inicio:inicio + tamanho],
                         "Literal")

    def test_isola_cada_alias_nao_usado_em_importacoes_mistas(self):
        codigo = (
            "from typing import Optional, Literal, Union\n"
            "import json, os, sys\n"
        )
        arvore = ast.parse(codigo)

        intervalos = intervalos_imports_nao_usados(
            codigo,
            arvore,
            {
                1: {"typing.Literal", "typing.Union"},
                2: {"json", "sys"},
            },
        )

        trechos = [
            codigo.splitlines()[bloco][inicio:inicio + tamanho]
            for bloco, inicio, tamanho in intervalos
        ]
        self.assertEqual(trechos, ["Literal", "Union", "json", "sys"])

    def test_usa_o_alias_e_a_raiz_de_import_dotted(self):
        codigo = "import numpy as np\nimport package.submodule\n"
        arvore = ast.parse(codigo)

        intervalos = intervalos_imports_nao_usados(
            codigo,
            arvore,
            {1: {"numpy as np"}, 2: {"package.submodule"}},
        )

        trechos = [
            codigo.splitlines()[bloco][inicio:inicio + tamanho]
            for bloco, inicio, tamanho in intervalos
        ]
        self.assertEqual(trechos, ["np", "package"])

    def test_converte_coluna_ast_utf8_para_coluna_de_texto(self):
        codigo = "from typing import café\n"
        arvore = ast.parse(codigo)

        intervalos = intervalos_imports_nao_usados(
            codigo, arvore, {1: {"typing.café"}}
        )

        bloco, inicio, tamanho = intervalos[0]
        self.assertEqual(codigo.splitlines()[bloco][inicio:inicio + tamanho],
                         "café")

    def test_import_star_nao_usado_esmaece_a_instrucao_inteira(self):
        codigo = "from APP import *"
        arvore = ast.parse(codigo)

        intervalos = intervalos_imports_nao_usados(
            codigo, arvore, {1: {"APP.*"}}
        )

        self.assertEqual(intervalos, [(0, 0, len(codigo))])

    def test_resolve_export_de_star_import_respeitando_all_e_reexport(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            pacote = raiz / "APP"
            pacote.mkdir()
            (pacote / "__init__.py").write_text(
                "from .widgets import *\n"
                "__all__ = ['QApplication', '_Interno']\n",
                encoding="utf-8",
            )
            (pacote / "widgets.pyi").write_text(
                "class QApplication: pass\n"
                "class _Interno: pass\n"
                "__all__ = ['QApplication', '_Interno']\n",
                encoding="utf-8",
            )
            arquivo = raiz / "main.py"
            codigo = "from APP import *\napp = QApplication()\n"
            arvore = ast.parse(codigo)

            disponivel = simbolo_disponibilizado_por_import_star(
                arvore, "QApplication", "APP", 2, str(arquivo), str(raiz)
            )
            nao_exportado = simbolo_disponibilizado_por_import_star(
                arvore, "_Oculto", "APP", 2, str(arquivo), str(raiz)
            )
            exportado_privado = simbolo_disponibilizado_por_import_star(
                arvore, "_Interno", "APP", 2, str(arquivo), str(raiz)
            )

        self.assertIs(disponivel, True)
        self.assertIs(exportado_privado, True)
        self.assertIs(nao_exportado, False)

    def test_import_star_sem_all_expoe_so_nomes_publicos(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "APP.py").write_text(
                "QApplication = object()\n_Interno = object()\n",
                encoding="utf-8",
            )
            arvore = ast.parse("from APP import *\n")

            publico = simbolo_disponibilizado_por_import_star(
                arvore, "QApplication", "APP", 1, None, str(raiz)
            )
            privado = simbolo_disponibilizado_por_import_star(
                arvore, "_Interno", "APP", 1, None, str(raiz)
            )

        self.assertIs(publico, True)
        self.assertIs(privado, False)

    def test_all_dinamico_permanece_indeterminado(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "APP.py").write_text(
                "__all__ = discover_exports()\n"
                "QApplication = object()\n",
                encoding="utf-8",
            )
            arquivo = raiz / "main.py"
            arvore = ast.parse("from APP import *\n")

            resultado = simbolo_disponibilizado_por_import_star(
                arvore, "QApplication", "APP", 1, str(arquivo), str(raiz)
            )

        self.assertIsNone(resultado)

    def test_all_mutavel_permanece_indeterminado(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "APP.py").write_text(
                "__all__ = ['Other']\n"
                "__all__.append('QApplication')\n"
                "QApplication = object()\n",
                encoding="utf-8",
            )
            arquivo = raiz / "main.py"
            arvore = ast.parse("from APP import *\n")

            resultado = simbolo_disponibilizado_por_import_star(
                arvore, "QApplication", "APP", 1, str(arquivo), str(raiz)
            )

        self.assertIsNone(resultado)

    def test_star_import_respeita_venv_do_projeto(self):
        with tempfile.TemporaryDirectory() as temporario:
            base = Path(temporario)
            raiz = base / "project"
            raiz.mkdir()
            versao_python = (
                f"python{_MODULO.sys.version_info.major}."
                f"{_MODULO.sys.version_info.minor}"
            )
            venv_site = raiz / ".venv" / "lib" / versao_python / "site-packages"
            global_site = base / "global-site-packages"
            venv_site.mkdir(parents=True)
            global_site.mkdir()
            (venv_site / "APP.py").write_text(
                "OutroNome = object()\n",
                encoding="utf-8",
            )
            (global_site / "APP.py").write_text(
                "QApplication = object()\n",
                encoding="utf-8",
            )
            arquivo = raiz / "main.py"
            arvore = ast.parse("from APP import *\n")

            with patch.object(_MODULO.sys, "path", [str(global_site)]):
                resultado = simbolo_disponibilizado_por_import_star(
                    arvore, "QApplication", "APP", 1, str(arquivo), str(raiz)
                )

        self.assertIs(resultado, False)

    def test_export_condicional_nao_suprime_aviso_semantico(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "APP.py").write_text(
                "if TYPE_CHECKING:\n"
                "    QApplication = object()\n",
                encoding="utf-8",
            )
            arvore = ast.parse("from APP import *\n")

            resultado = simbolo_disponibilizado_por_import_star(
                arvore, "QApplication", "APP", 1, None, str(raiz)
            )

        self.assertIsNone(resultado)

    @unittest.skipIf(Checker is None, "Pyflakes não está instalado")
    def test_pyflakes_usa_star_resolvido_e_esmaece_star_ocioso(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "APP.py").write_text(
                "QApplication = object()\n",
                encoding="utf-8",
            )
            arquivo = str(raiz / "main.py")

            codigo_individual = (
                "from typing import Optional, Literal\n"
                "valor: Optional[int] = None\n"
            )
            arvore_individual = ast.parse(codigo_individual)
            resultado_individual = analisar_diagnosticos_pyflakes(
                codigo_individual,
                arvore_individual,
                Checker(arvore_individual, "<editor>").messages,
                _mensagens_pyflakes,
                arquivo,
                str(raiz),
            )

            codigo_multiplos = (
                "from PySide6.QtWidgets import "
                "QVBoxLayout, QWidget, QFileDialog\n"
                "layout = QVBoxLayout()\nwidget = QWidget()\n"
            )
            arvore_multiplos = ast.parse(codigo_multiplos)
            resultado_multiplos = analisar_diagnosticos_pyflakes(
                codigo_multiplos,
                arvore_multiplos,
                Checker(arvore_multiplos, "<editor>").messages,
                _mensagens_pyflakes,
                arquivo,
                str(raiz),
            )

            codigo_usado = (
                "from APP import *\napp = QApplication()\n"
            )
            arvore_usado = ast.parse(codigo_usado)
            resultado_usado = analisar_diagnosticos_pyflakes(
                codigo_usado,
                arvore_usado,
                Checker(arvore_usado, "<editor>").messages,
                _mensagens_pyflakes,
                arquivo,
                str(raiz),
            )

            codigo_indefinido = (
                "from APP import *\napp = SimboloAusente()\n"
            )
            arvore_indefinido = ast.parse(codigo_indefinido)
            resultado_indefinido = analisar_diagnosticos_pyflakes(
                codigo_indefinido,
                arvore_indefinido,
                Checker(arvore_indefinido, "<editor>").messages,
                _mensagens_pyflakes,
                arquivo,
                str(raiz),
            )

            codigo_ocioso = "from APP import *\n"
            arvore_ocioso = ast.parse(codigo_ocioso)
            resultado_ocioso = analisar_diagnosticos_pyflakes(
                codigo_ocioso,
                arvore_ocioso,
                Checker(arvore_ocioso, "<editor>").messages,
                _mensagens_pyflakes,
                arquivo,
                str(raiz),
            )

        trecho_individual = [
            codigo_individual.splitlines()[bloco][inicio:inicio + tamanho]
            for bloco, inicio, tamanho in resultado_individual[2]
        ]
        trecho_multiplos = [
            codigo_multiplos.splitlines()[bloco][inicio:inicio + tamanho]
            for bloco, inicio, tamanho in resultado_multiplos[2]
        ]
        self.assertEqual(trecho_individual, ["Literal"])
        self.assertEqual(trecho_multiplos, ["QFileDialog"])
        self.assertEqual(resultado_usado[0], {})
        self.assertNotIn(2, resultado_usado[1])
        self.assertEqual(resultado_indefinido[0], {2: "warning"})
        self.assertIn("SimboloAusente", resultado_indefinido[1][2])
        self.assertEqual(resultado_ocioso[0], {})
        self.assertEqual(resultado_ocioso[1], {})
        self.assertEqual(
            resultado_ocioso[2],
            [(0, 0, len("from APP import *"))],
        )


if __name__ == "__main__":
    unittest.main()
