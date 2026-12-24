#ao; test_executable_actions.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

import ast
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXPLORER_PATH = ROOT / "_MOTORES_" / "DISTRIBUIR" / "release_explorer.py"
PANEL_PATH = ROOT / "_MOTORES_" / "TERMINAIS" / "painel_config_base.py"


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


def _button_labels(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    labels = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if not isinstance(node.func, ast.Name) or node.func.id != "QPushButton":
            continue
        if node.args and isinstance(node.args[0], ast.Constant):
            if isinstance(node.args[0].value, str):
                labels.append(node.args[0].value)
    return labels


class ExecutableActionsTests(unittest.TestCase):
    def test_update_button_exists_only_in_the_left_panel(self):
        panel_updates = [
            label for label in _button_labels(PANEL_PATH)
            if "Atualizar" in label
        ]
        explorer_updates = [
            label for label in _button_labels(EXPLORER_PATH)
            if "Atualizar" in label
        ]

        self.assertEqual(len(panel_updates), 1)
        self.assertEqual(explorer_updates, [])

    def test_auto_detection_is_visible_and_connected_for_both_modes(self):
        atualizar = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_atualizar_botao_principal",
            )
        )
        construir = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_construir_ui",
            )
        )
        detectar = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_auto_detectar",
            )
        )

        self.assertIn("self._btn_auto.setVisible(True)", atualizar)
        self.assertIn(
            "self._btn_auto.clicked.connect(self._sincronizar_projeto)",
            construir,
        )
        sincronizar = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_sincronizar_projeto",
            )
        )
        self.assertIn("self._auto_detectar()", sincronizar)
        self.assertIn("modo=self._modo", detectar)

    def test_public_explorers_lock_each_flow_to_its_own_mode(self):
        executable = ast.unparse(
            _class_method(
                ROOT / "_MOTORES_" / "DISTRIBUIR" / "executavel_explorer.py",
                "ExecutavelExplorer",
                "set_modo",
            )
        )
        release = ast.unparse(
            _class_method(
                ROOT / "_MOTORES_" / "DISTRIBUIR" / "release_explorer.py",
                "ReleaseExplorer",
                "set_modo",
            )
        )

        self.assertIn("modo != 'executavel'", executable)
        self.assertIn("modo != 'release'", release)

    def test_configuration_panels_have_separate_fixed_modes(self):
        local = ast.unparse(
            _class_method(
                ROOT / "_MOTORES_" / "TERMINAIS" / "painel_executavel.py",
                "PainelExecutavel",
                "__init__",
            )
        )
        release = ast.unparse(
            _class_method(
                ROOT / "_MOTORES_" / "TERMINAIS" / "painel_release.py",
                "PainelRelease",
                "__init__",
            )
        )

        self.assertIn("modo='executavel'", local)
        self.assertIn("modo='release'", release)

    def test_build_and_release_terminal_have_copy_output_button(self):
        construir = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_construir_ui",
            )
        )
        copiar = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_copiar_saida_build",
            )
        )

        self.assertIn("icone_tema('mdi.content-copy')", construir)
        self.assertIn(
            "self._btn_copiar_saida.clicked.connect(self._copiar_saida_build)",
            construir,
        )
        self.assertIn("self._terminal_output.toPlainText()", copiar)
        self.assertIn("QApplication.clipboard().setText(texto)", copiar)

    def test_milestone_progress_and_activity_timer_track_operations(self):
        construir = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_construir_ui",
            )
        )
        travar = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_travar_btn_build",
            )
        )
        atualizar = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_atualizar_status_progresso",
            )
        )
        iniciar = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_iniciar_progresso_build",
            )
        )

        self.assertIn("QProgressBar()", construir)
        self.assertIn("self._progress_build.setRange(0, 100)", construir)
        self.assertIn("self._progress_build.setTextVisible(True)", construir)
        self.assertIn("self._timer_progresso_build.start()", iniciar)
        self.assertIn("self._progresso_build.descricao()", atualizar)
        self.assertIn("self._progress_build.setValue", atualizar)
        self.assertIn("self._progress_build.setVisible(travado)", travar)

    def test_release_locks_and_displays_progress_before_preflight(self):
        iniciar = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_iniciar_release",
            )
        )

        self.assertIn("self._operacao_em_andamento = True", iniciar)
        self.assertIn("self._iniciar_progresso_build('release', 'validacao')", iniciar)
        self.assertIn("self._travar_btn_build(True)", iniciar)
        self.assertIn("QTimer.singleShot(0, self._executar_preparacao_release)", iniciar)

    def test_project_sync_shows_progress_and_blocks_duplicate_actions(self):
        construir = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_construir_ui",
            )
        )
        detectar = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_auto_detectar",
            )
        )
        estado = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_definir_estado_analise",
            )
        )

        self.assertIn("QProgressBar()", construir)
        self.assertIn("self._progress_analise.setVisible(True)", estado)
        self.assertIn("self._progress_analise.setVisible(False)", estado)
        self.assertIn("self._analise_em_andamento", detectar)
        self.assertIn("self._definir_estado_analise(True)", detectar)
        self.assertIn("controle.setEnabled(False)", estado)
        self.assertNotIn("_btn_copiar_local", estado)
        construir_arvore = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_popular_arvore",
            )
        )
        controles_arvore = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_construir_ui",
            )
        )
        campos = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_construir_campos",
            )
        )
        self.assertIn("filtrar_texto_arvore", construir_arvore)
        self.assertIn("setPlainText", construir_arvore)
        self.assertNotIn("QTreeWidget", controles_arvore)
        self.assertIn("_ListaItensProjeto(", campos)
        self.assertIn("_adicionar_item_projeto", campos)
        self.assertIn("_remover_item_projeto", campos)

    def test_project_tree_is_read_only_and_project_list_is_editable(self):
        source = EXPLORER_PATH.read_text(encoding="utf-8")
        popular = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_popular_arvore",
            )
        )
        construir = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_construir_ui",
            )
        )
        campos = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_construir_campos",
            )
        )

        self.assertNotIn("QTreeWidget", source)
        self.assertIn("self._txt_arvore.setReadOnly(True)", construir)
        self.assertIn("self._txt_arvore.setPlainText", popular)
        self.assertIn("self._lista_projeto.adicionar_pasta.connect", campos)
        self.assertIn("self._lista_projeto.adicionar_arquivo.connect", campos)

    def test_release_clear_is_not_in_header_and_sidebar_has_exclude_button(self):
        explorer = EXPLORER_PATH.read_text(encoding="utf-8")
        construir_topo = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_construir_ui",
            )
        )
        painel_path = ROOT / "_MOTORES_" / "TERMINAIS" / "painel_config_base.py"
        construir_painel = ast.unparse(
            _class_method(
                painel_path,
                "_PainelConfiguracaoBase",
                "_construir",
            )
        )
        excluir = ast.unparse(
            _class_method(
                painel_path,
                "_PainelConfiguracaoBase",
                "_excluir_configuracao",
            )
        )

        self.assertNotIn("Limpar Release", explorer)
        self.assertNotIn("btn_limpar_release", explorer)
        self.assertIn("QPushButton('Excluir')", construir_painel)
        self.assertIn("botoes.addWidget(self._btn_atualizar)", construir_painel)
        self.assertIn("botoes.addWidget(self._btn_excluir)", construir_painel)
        self.assertIn("self._btn_excluir.clicked.connect", construir_painel)
        self.assertIn("self.configuracao_excluida.emit(self._modo)", excluir)
        self.assertIn("credenciais do GitHub não serão alteradas", excluir)
        self.assertIn("self._carregar()", ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_ao_configuracao_excluida",
            )
        ))

    def test_delete_helper_removes_only_distribution_artifacts(self):
        from _MOTORES_.DISTRIBUIR.config import (
            excluir_configuracao_distribuicao,
        )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            local = root / ".hen" / "executavel"
            release = root / ".hen" / "release"
            workflow = root / ".github" / "workflows" / "release-executavel.yml"
            credential = root / ".hen" / "github-account.json"
            local.mkdir(parents=True)
            release.mkdir(parents=True)
            workflow.parent.mkdir(parents=True)
            (local / "executavel.json").write_text("{}", encoding="utf-8")
            (local / "app.spec").write_text("spec", encoding="utf-8")
            (release / "release.json").write_text("{}", encoding="utf-8")
            (release / "requirements.txt").write_text("", encoding="utf-8")
            workflow.write_text("workflow", encoding="utf-8")
            credential.write_text(
                json.dumps({"token": "sentinel"}),
                encoding="utf-8",
            )

            excluir_configuracao_distribuicao(str(root), "executavel")

            self.assertFalse(local.exists())
            self.assertTrue(release.is_dir())
            self.assertTrue(workflow.is_file())
            self.assertEqual(
                json.loads(credential.read_text(encoding="utf-8")),
                {"token": "sentinel"},
            )

            excluir_configuracao_distribuicao(str(root), "release")

            self.assertFalse(release.exists())
            self.assertFalse(workflow.exists())
            self.assertTrue(credential.is_file())
            self.assertTrue((root / ".hen").is_dir())

    def test_diagnostic_report_button_is_connected(self):
        construir = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_construir_ui",
            )
        )
        exportar = ast.unparse(
            _class_method(
                EXPLORER_PATH,
                "_ExecutableExplorerCore",
                "_exportar_relatorio",
            )
        )

        self.assertIn("QPushButton('Relatório TXT')", construir)
        self.assertIn(
            "self._btn_relatorio.clicked.connect(self._exportar_relatorio)",
            construir,
        )
        self.assertIn("_RelatorioThread", exportar)
        self.assertIn("self._terminal_output.toPlainText()", exportar)
        self.assertIn(
            "gerar_relatorio_diagnostico",
            EXPLORER_PATH.read_text(encoding="utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
