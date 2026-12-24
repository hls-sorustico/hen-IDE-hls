import ast
import unittest
from pathlib import Path
from unittest.mock import Mock


ROOT = Path(__file__).parents[1]


def _carregar_metodo(caminho, classe, nome):
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    classe_ast = next(
        node for node in arvore.body
        if isinstance(node, ast.ClassDef) and node.name == classe
    )
    metodo = next(
        node for node in classe_ast.body
        if isinstance(node, ast.FunctionDef) and node.name == nome
    )
    modulo = ast.Module(body=[metodo], type_ignores=[])
    namespace = {}
    exec(
        compile(ast.fix_missing_locations(modulo), str(caminho), "exec"),
        namespace,
    )
    return namespace[nome]


class TerminalCopyAllTests(unittest.TestCase):
    def test_run_copy_always_selects_and_copies_all_output(self):
        copiar = _carregar_metodo(
            ROOT / "_MOTORES_/TERMINAIS/terminal_run.py",
            "RunOutputWidget",
            "_copiar_run",
        )
        texto = Mock()

        copiar(type("Terminal", (), {"ui": texto})())

        texto.selectAll.assert_called_once_with()
        texto.copy.assert_called_once_with()

    def test_powershell_copy_always_selects_and_copies_all_output(self):
        copiar = _carregar_metodo(
            ROOT / "_MOTORES_/TERMINAIS/powershell/widget.py",
            "PowerShellTerminalWidget",
            "_copiar_ps",
        )
        console = Mock()

        copiar(type("Terminal", (), {"console": console})())

        console.selectAll.assert_called_once_with()
        console.copy.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
