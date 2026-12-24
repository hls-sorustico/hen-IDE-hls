import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "_NUCLEO_/FILE_TREE/_modelo.py"


class GuiasHierarquicasFileTreeTests(unittest.TestCase):
    def test_root_is_marked_and_uses_compact_indentation(self):
        source = MODEL_PATH.read_text(encoding="utf-8")
        painel = (ROOT / "_NUCLEO_/FILE_TREE/painel.py").read_text(
            encoding="utf-8"
        )
        auxiliares = (ROOT / "_NUCLEO_/FILE_TREE/_auxiliares.py").read_text(
            encoding="utf-8"
        )

        self.assertIn("Raiz do projeto · {nome_limpo}", painel)
        self.assertIn("self._tree.setIndentation(8)", painel)
        self.assertIn("if nivel == 0 and not eh_pasta:", source)
        self.assertIn("deslocamento_ponto in (-1.5, 0.0, 1.5)", source)
        self.assertIn("x_raiz = x_nivel(0) - passo / 2 + 1", source)
        self.assertIn("setTextFormat(Qt.TextFormat.RichText)", auxiliares)
        self.assertIn("setToolTip(caminho)", auxiliares)
        self.assertIn(
            'self._barra_esquerda.set_projeto("— projeto —", caminho="")',
            painel,
        )

    def test_toggle_gates_all_connector_lines_but_keeps_folder_arrows(self):
        arvore = ast.parse(MODEL_PATH.read_text(encoding="utf-8"))
        classe = next(
            node for node in arvore.body
            if isinstance(node, ast.ClassDef)
            and node.name == "_ArvoreArquivos"
        )
        metodo = next(
            node for node in classe.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "drawBranches"
        )
        guia = next(
            node for node in metodo.body
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Attribute)
            and node.test.attr == "_trilhas_visiveis"
        )
        seta = next(
            node for node in metodo.body
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Name)
            and node.test.id == "eh_pasta"
        )
        chamadas_guia = [
            node for node in ast.walk(guia)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "painter"
        ]
        chamadas_seta = [
            node for node in ast.walk(seta)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "painter"
        ]

        self.assertTrue(any(call.func.attr == "drawLine" for call in chamadas_guia))
        self.assertTrue(any(call.func.attr == "drawPath" for call in chamadas_guia))
        self.assertTrue(any(call.func.attr == "drawEllipse" for call in chamadas_guia))
        self.assertTrue(any(call.func.attr == "drawPath" for call in chamadas_seta))
        self.assertLess(metodo.body.index(guia), metodo.body.index(seta))

    def test_preference_is_loaded_and_saved_with_existing_qsettings_key(self):
        source = (ROOT / "_NUCLEO_/FILE_TREE/painel.py").read_text(
            encoding="utf-8"
        )

        self.assertIn(
            '_CHAVE_GUIAS_ARVORE = "filetree/indicacao_arquivos_raiz"',
            source,
        )
        self.assertIn(
            "configuracoes.value(_CHAVE_GUIAS_ARVORE, True, type=bool)",
            source,
        )
        self.assertIn(
            "configuracoes.setValue(\n            _CHAVE_GUIAS_ARVORE,",
            source,
        )
        self.assertIn("self._tree.set_trilhas_visiveis(", source)


if __name__ == "__main__":
    unittest.main()
