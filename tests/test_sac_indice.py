import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication

from _MOTORES_.SAC.sac_diagnostico import GerenciadorDiagnostico
from _MOTORES_.SAC.sac_indice import (
    GerenciadorIndice,
    _TrabalhoIndice,
    construir_arestas_importacao,
    _varrer_arquivo,
)
from _MOTORES_.SAC.sac_conhecimento import GerenciadorConhecimento


class _ConfigFake:
    def __init__(self):
        self.valores = {
            ("indice", "pastas_ignorar"): ["excluir_config"],
            ("indice", "arquivos_ignorar"): ["skip_me.py"],
            ("indice", "extensoes_texto"): [".py", ".md", ".txt"],
            ("formatar", "pastas_ignorar"): [],
            ("formatar", "pastas_fixas_ignorar"): ["cache_local"],
            ("formatar", "arquivos_ignorar"): [],
        }

    def obter(self, secao, chave, padrao=None):
        return self.valores.get((secao, chave), padrao)


class SACIndexerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.temporario = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporario.cleanup)
        self.raiz = Path(self.temporario.name)
        self.patcher = patch(
            "_MOTORES_.SAC.configuracao.sac_config_global",
            return_value=_ConfigFake(),
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_index_scope_combines_config_gitignore_and_cache_exclusions(self):
        (self.raiz / ".gitignore").write_text(
            "ignored/\ntestes/\nVERSION\nCHANGELOG.md\niNTRO/\n",
            encoding="utf-8",
        )
        paths = (
            "src/main.py",
            "src/skip_me.py",
            "tests/test_sample.py",
            "testes/legacy.py",
            "ignored/hidden.py",
            "excluir_config/custom.py",
            "cache_local/cache.py",
            "SAC/sac_module.py",
            "_NUCLEO_/core_module.py",
            "iNTRO/guide.py",
            "custom_runtime/package.py",
            "custom_runtime/pyvenv.cfg",
        )
        for relativo in paths:
            caminho = self.raiz / relativo
            caminho.parent.mkdir(parents=True, exist_ok=True)
            caminho.write_text("value = 1\n", encoding="utf-8")

        indexador = GerenciadorIndice()
        indexador.definir_projeto(self.raiz)
        try:
            indexador._indexar_projeto_completo()
            incluidos = {
                caminho.relative_to(self.raiz).as_posix()
                for caminho in indexador._fila
            }
        finally:
            indexador.encerrar()

        self.assertEqual(
            incluidos,
            {
                "src/main.py",
                "tests/test_sample.py",
                "SAC/sac_module.py",
                "_NUCLEO_/core_module.py",
                "iNTRO/guide.py",
            },
        )

    def test_gitignore_exceptions_keep_useful_content_in_line_totals(self):
        (self.raiz / ".gitignore").write_text(
            "VERSION\nCHANGELOG.md\niNTRO/\nignored/\n",
            encoding="utf-8",
        )
        files = {
            "main.py": "one\n",
            "VERSION": "1\n",
            "CHANGELOG.md": "one\ntwo\n",
            "iNTRO/guide.txt": "one\n",
            "ignored/hidden.py": "one\n",
            "cache_local/cached.py": "one\n",
        }
        for relativo, conteudo in files.items():
            caminho = self.raiz / relativo
            caminho.parent.mkdir(parents=True, exist_ok=True)
            caminho.write_text(conteudo, encoding="utf-8")

        worker = _TrabalhoIndice(self.raiz, [], {})

        self.assertEqual(worker._contar_linhas_projeto(), 14)

    def test_import_graph_resolves_complete_package_paths_and_cycles(self):
        files = {
            "pkg/__init__.py": "",
            "pkg/a.py": "from pkg.b import helper\n",
            "pkg/b.py": "import pkg.a\n",
            "other/__init__.py": "",
            "other/a.py": "",
            "consumer.py": "from other.a import Thing\n",
        }
        indice = {}
        for relativo, codigo in files.items():
            caminho = self.raiz / relativo
            caminho.parent.mkdir(parents=True, exist_ok=True)
            caminho.write_text(codigo, encoding="utf-8")
            indice[relativo] = _varrer_arquivo(caminho)

        arestas = set(construir_arestas_importacao(indice))

        self.assertIn(("pkg/a.py", "pkg/b.py"), arestas)
        self.assertIn(("pkg/b.py", "pkg/a.py"), arestas)
        self.assertIn(("consumer.py", "other/a.py"), arestas)
        self.assertEqual(
            GerenciadorDiagnostico._detectar_dependencias_circulares(indice),
            [("pkg/a.py", "pkg/b.py")],
        )
        self.assertEqual(
            GerenciadorConhecimento()._detectar_circulares(indice),
            [("pkg/a.py", "pkg/b.py")],
        )

    def test_module_statistics_separate_test_python_files(self):
        worker = _TrabalhoIndice(
            self.raiz,
            [],
            {
                "src/app.py": {"funcoes": [], "classes": [], "linhas": 1},
                "tests/test_app.py": {"funcoes": [], "classes": [], "linhas": 1},
                "tests/helper_test.py": {"funcoes": [], "classes": [], "linhas": 1},
            },
        )

        modulos = worker._construir_modulos()

        self.assertEqual(modulos["src"]["arquivos"], 1)
        self.assertEqual(modulos["src"]["arquivos_testes"], 0)
        self.assertEqual(modulos["tests"]["arquivos"], 2)
        self.assertEqual(modulos["tests"]["arquivos_testes"], 2)


if __name__ == "__main__":
    unittest.main()
