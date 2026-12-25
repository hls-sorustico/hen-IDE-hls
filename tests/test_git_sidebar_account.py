#ao; test_git_sidebar_account.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

import ast
import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GITS = ROOT / "_MOTORES_" / "GITS"
PROJECT_UI = GITS / "c__git_ui_projeto" / "_projeto.py"
GIT_UI = GITS / "git_ui.py"
ACCOUNT_FORMATTER_PATH = GITS / "conta_exibicao.py"


def _load_account_formatter():
    spec = importlib.util.spec_from_file_location(
        "git_account_display_test_module",
        ACCOUNT_FORMATTER_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _class_method(path: Path, class_name: str, method_name: str) -> ast.FunctionDef:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    cls = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == class_name
    )
    return next(
        node
        for node in cls.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == method_name
    )


def _method_text(path: Path, class_name: str, method_name: str) -> str:
    return ast.unparse(_class_method(path, class_name, method_name))


class GitSidebarAccountTests(unittest.TestCase):
    def test_login_and_disconnected_labels_are_formatted(self):
        formatter = _load_account_formatter()

        self.assertEqual(formatter.formatar_rotulo_conta(True, "hen-riqls"), "@hen-riqls")
        self.assertEqual(formatter.formatar_rotulo_conta(False, "hen-riqls"), "Desconectado")
        tooltip = formatter.formatar_tooltip_conta(
            True,
            "hen-riqls",
            ["repo", "workflow"],
            "hen-riqls/hen-IDE",
        )
        self.assertIn("Conta conectada: @hen-riqls", tooltip)
        self.assertIn("Escopos ativos: repo, workflow", tooltip)
        self.assertIn("Repositório: hen-riqls/hen-IDE", tooltip)

    def test_sidebar_label_is_visible_and_uses_theme_account_color(self):
        construir = _method_text(
            PROJECT_UI,
            "GitUIProjeto",
            "_construir_ui",
        )
        atualizar = _method_text(
            PROJECT_UI,
            "GitUIProjeto",
            "_atualizar_rotulo_conta_lateral",
        )

        self.assertIn(
            "QLabel('Desconectado')",
            construir,
        )
        self.assertIn("raiz.addWidget(self._lbl_conta_lateral)", construir)
        self.assertIn(
            "interface.botao_padrao_texto",
            atualizar,
        )
        self.assertIn(
            "lbl_conta.setText(formatar_rotulo_conta(logado, login))",
            atualizar,
        )

    def test_project_panel_has_no_account_management_controls(self):
        tree = ast.parse(PROJECT_UI.read_text(encoding="utf-8"))
        project_panel = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "GitUIProjeto"
        )
        method_names = {
            node.name
            for node in project_panel.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        panel_source = ast.unparse(project_panel)

        self.assertFalse(
            any(
                marker in method_name.casefold()
                for method_name in method_names
                for marker in ("trocar_conta", "excluir_conta", "apagar_conta", "sair_conta")
            )
        )
        self.assertNotIn("btn_trocar_conta", panel_source)
        self.assertNotIn("btn_excluir_conta", panel_source)
        self.assertNotIn("btn_sair_conta", panel_source)
        self.assertNotIn("mostrar_guia_token_github", panel_source)
        self.assertNotIn("Saia da conta e entre novamente", panel_source)

    def test_project_flow_excludes_account_screens_but_keeps_repo_creation(self):
        git_ui_source = GIT_UI.read_text(encoding="utf-8")
        project_menu = _method_text(
            PROJECT_UI,
            "GitUIProjeto",
            "_abrir_menu_projeto",
        )
        project_source = PROJECT_UI.read_text(encoding="utf-8")

        self.assertNotIn("GitUIEntrar", git_ui_source)
        self.assertNotIn("GitUIConta", git_ui_source)
        self.assertIn("Criar repositório no GitHub", project_menu)
        self.assertIn("criar.triggered.connect(self._acao_criar_repo)", project_menu)
        self.assertLess(
            project_menu.index("Criar repositório no GitHub"),
            project_menu.index("if self._url_origin()"),
        )
        self.assertIn("def _acao_criar_repo", project_source)


if __name__ == "__main__":
    unittest.main()
