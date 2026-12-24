import ast
import importlib.util
import os
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUTOCOMPLETE_PATH = (
    ROOT / "_MOTORES_" / "EDITORES" / "Autocomplete" / "autocomplete.py"
)
WORKER_PATH = (
    ROOT / "_MOTORES_" / "EDITORES" / "Autocomplete" / "autocomplete_worker.py"
)


def _carregar_predicado_contexto():
    arvore = ast.parse(
        AUTOCOMPLETE_PATH.read_text(encoding="utf-8"),
        filename=str(AUTOCOMPLETE_PATH),
    )
    funcao = next(
        node for node in arvore.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_contexto_import_sem_prefixo"
    )
    namespace = {"re": re}
    exec(
        compile(ast.Module(body=[funcao], type_ignores=[]), str(AUTOCOMPLETE_PATH), "exec"),
        namespace,
    )
    return namespace[funcao.name]


def _carregar_worker():
    spec = importlib.util.spec_from_file_location(
        "autocomplete_worker_import_test",
        WORKER_PATH,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Não foi possível carregar o worker de autocomplete.")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class AutocompleteImportContextTests(unittest.TestCase):
    def test_detects_import_context_waiting_for_names(self):
        contexto = _carregar_predicado_contexto()

        self.assertTrue(contexto("import "))
        self.assertTrue(contexto("from pacote import "))
        self.assertTrue(contexto("from pacote import Classe, "))
        self.assertFalse(contexto("valor = "))

    def test_jedi_completes_exports_from_project_venv_after_import_space(self):
        if importlib.util.find_spec("jedi") is None:
            self.skipTest("Jedi não está instalado neste ambiente.")
        worker = _carregar_worker()

        import tempfile

        with tempfile.TemporaryDirectory() as projeto:
            ambiente = Path(projeto) / ".venv"
            if os.name == "nt":
                site_packages = ambiente / "Lib" / "site-packages"
            else:
                site_packages = ambiente / "lib" / "python-test" / "site-packages"
            pacote = site_packages / "pacote_teste"
            pacote.mkdir(parents=True)
            (pacote / "__init__.py").write_text(
                "class ClasseExportada: pass\n"
                "def funcao_exportada(): pass\n",
                encoding="utf-8",
            )
            (pacote / "submodulo.py").write_text(
                "def funcao_do_submodulo(): pass\n",
                encoding="utf-8",
            )
            arquivo = Path(projeto) / "main.py"
            codigo = "from pacote_teste import "
            resposta = worker._handle(
                {
                    "action": "complete",
                    "line": 1,
                    "col": len(codigo),
                    "path": str(arquivo),
                    "project_path": projeto,
                    "code": codigo,
                },
                {},
            )
            nomes = {
                item["name"]
                for item in resposta.get("completions", [])
            }

            self.assertIn("ClasseExportada", nomes)
            self.assertIn("funcao_exportada", nomes)

            codigo = "import pacote_teste."
            resposta = worker._handle(
                {
                    "action": "complete",
                    "line": 1,
                    "col": len(codigo),
                    "path": str(arquivo),
                    "project_path": projeto,
                    "code": codigo,
                },
                {},
            )
            self.assertIn(
                "submodulo",
                {item["name"] for item in resposta.get("completions", [])},
            )


if __name__ == "__main__":
    unittest.main()
