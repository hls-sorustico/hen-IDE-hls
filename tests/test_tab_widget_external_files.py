import ast
import os
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]


def _carregar_classificador():
    caminho = ROOT / "_NUCLEO_/APP/tab_widget.py"
    arvore = ast.parse(caminho.read_text(encoding="utf-8"), filename=str(caminho))
    pastas_ambiente = next(
        node for node in arvore.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name)
            and target.id == "_PASTAS_AMBIENTE_PYTHON"
            for target in node.targets
        )
    )
    funcao = next(
        node for node in arvore.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_arquivo_fora_do_projeto"
    )
    modulo = ast.Module(body=[pastas_ambiente, funcao], type_ignores=[])
    namespace = {"os": os}
    exec(compile(ast.fix_missing_locations(modulo), str(caminho), "exec"), namespace)
    return namespace["_arquivo_fora_do_projeto"]


class ArquivosExternosDoProjetoTests(unittest.TestCase):
    def test_classifica_caminhos_dentro_fora_e_prefixo_similar(self):
        fora_do_projeto = _carregar_classificador()
        raiz = os.path.join("tmp", "meu-projeto")

        self.assertFalse(fora_do_projeto(None, raiz))
        self.assertFalse(fora_do_projeto(os.path.join(raiz, "src", "app.py"), raiz))
        self.assertFalse(fora_do_projeto(raiz, raiz))
        self.assertTrue(
            fora_do_projeto(
                os.path.join(
                    raiz, ".venv", "Lib", "site-packages",
                    "PySide6", "QtWidgets.pyi",
                ),
                raiz,
            )
        )
        self.assertTrue(fora_do_projeto(os.path.join("tmp", "meu-projeto-antigo", "app.py"), raiz))
        self.assertTrue(fora_do_projeto(os.path.join("tmp", "outro", "app.py"), raiz))

    def test_abas_sao_recoloridas_ao_trocar_projeto_e_salvar_arquivo(self):
        caminho = ROOT / "_NUCLEO_/APP/tab_widget.py"
        fonte = caminho.read_text(encoding="utf-8")
        self.assertIn(
            "self.tabBar().setTabTextColor(indice, cor)",
            fonte,
        )
        self.assertNotIn("self.setTabTextColor(indice, cor)", fonte)
        self.assertIn("editor.arquivo_salvo.connect(", fonte)
        self.assertIn(
            "lambda _caminho, e=editor: self._ao_salvar_editor_aba(e)",
            fonte,
        )
        self.assertIn("self.atualizar_cor_abas_externas()", fonte)

        mixin = (
            ROOT / "_NUCLEO_/APP/Main_window/mixin_projeto.py"
        ).read_text(encoding="utf-8")
        self.assertIn(
            "for painel_abas in getattr(self, \"_paineis_secundarios\", ()):",
            mixin,
        )

    def test_double_click_converte_preview_mesmo_sem_edicao(self):
        tab_widget = (
            ROOT / "_NUCLEO_/APP/tab_widget.py"
        ).read_text(encoding="utf-8")
        mixin = (
            ROOT / "_NUCLEO_/APP/Main_window/mixin_projeto.py"
        ).read_text(encoding="utf-8")

        self.assertIn("force: bool = False", tab_widget)
        self.assertIn("not force", tab_widget)
        self.assertIn(
            "_converter_preview_para_permanente(\n                        editor, force=True\n                    )",
            mixin,
        )

    def test_custom_tab_close_schedules_bar_rebuild(self):
        barra = (
            ROOT / "_NUCLEO_/APP/barra_aba_topo.py"
        ).read_text(encoding="utf-8")

        self.assertIn(
            "QTimer.singleShot(0, barra._reconstruir_abas)",
            barra,
        )


if __name__ == "__main__":
    unittest.main()
