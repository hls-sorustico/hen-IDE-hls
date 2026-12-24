#ao; test_auto_deteccao.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from _MOTORES_.DISTRIBUIR import config, requirements
from _MOTORES_.DISTRIBUIR.arvore import filtrar_texto_arvore
from _MOTORES_.DISTRIBUIR.exec_local import analise
from _MOTORES_.DISTRIBUIR.exec_local.gerador_spec import gerar_spec
from _MOTORES_.DISTRIBUIR.gitignore import GitIgnore
from _MOTORES_.DISTRIBUIR.release.gerador_workflow import gerar_workflow_release
from _MOTORES_.DISTRIBUIR.selecao_dados import (
    construir_modelo_arvore,
    detectar_itens_projeto,
    resolver_datas_projeto,
)


class AutoDeteccaoTests(unittest.TestCase):
    def test_sync_detects_only_visible_first_level_directories(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            for pasta in (
                "assets",
                "src",
                "tests",
                "test",
                "docs",
                "documentos",
                "dist",
                "build",
                "__pycache__",
                ".agents",
                ".github",
                "ignored",
                "custom-env",
            ):
                (raiz / pasta).mkdir()
            (raiz / "assets" / "logo.png").write_bytes(b"logo")
            (raiz / "src" / "main.py").write_text("import json\n", encoding="utf-8")
            (raiz / "tests" / "test_app.py").write_text("pass\n", encoding="utf-8")
            (raiz / "__pycache__" / "cache.pyc").write_bytes(b"cache")
            (raiz / "custom-env" / "pyvenv.cfg").write_text("", encoding="utf-8")
            (raiz / "root-data.json").write_text("{}", encoding="utf-8")
            (raiz / "README.md").write_text("# notes\n", encoding="utf-8")
            (raiz / "diagnostico_distribuir_executavel_1.txt").write_text(
                "report\n",
                encoding="utf-8",
            )
            (raiz / "ignored" / "secret.db").write_bytes(b"secret")
            (raiz / ".gitignore").write_text("ignored/\n", encoding="utf-8")

            campos = analise.analisar_projeto(
                str(raiz),
                padroes_ignorar=GitIgnore.from_project(raiz),
            )
            itens_detectados = detectar_itens_projeto(raiz)

        self.assertEqual(campos["add_data"], [])
        self.assertEqual(campos["itens_projeto"], ["assets", "src"])
        self.assertEqual(itens_detectados, ["assets", "src"])

    def test_gitignore_and_root_files_are_ignored_automatically_but_manual_override_works(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "assets").mkdir()
            (raiz / "assets" / "logo.dat").write_bytes(b"logo")
            (raiz / "assets" / "ignored.dat").write_bytes(b"ignored")
            (raiz / "docs").mkdir()
            (raiz / "docs" / "notes.md").write_text("notes", encoding="utf-8")
            (raiz / "__pycache__").mkdir()
            (raiz / "__pycache__" / "cached.dat").write_bytes(b"cache")
            (raiz / "root.dat").write_bytes(b"root")
            (raiz / ".gitignore").write_text(
                "assets/ignored.dat\nroot.dat\n",
                encoding="utf-8",
            )
            config_base = {
                "itens_projeto": ["assets"],
                "datas_incluir": [],
                "datas_excluir": [],
                "datas_confirmadas": [],
            }

            automatico = resolver_datas_projeto(
                raiz,
                config_base,
                modo="executavel",
            )
            manual_config = {
                **config_base,
                "datas_incluir": [
                    "assets/ignored.dat",
                    "docs",
                    "root.dat",
                    "__pycache__/cached.dat",
                ],
                "datas_confirmadas": [
                    "assets/ignored.dat",
                    "root.dat",
                    "__pycache__/cached.dat",
                ],
            }
            manual_local = resolver_datas_projeto(
                raiz,
                manual_config,
                modo="executavel",
            )
            manual_release = resolver_datas_projeto(
                raiz,
                manual_config,
                modo="release",
            )

        auto_origens = {origem for origem, _ in automatico}
        self.assertEqual(auto_origens, {"assets/logo.dat"})
        for resultados in (manual_local, manual_release):
            origens = {origem for origem, _ in resultados}
            self.assertIn("assets/ignored.dat", origens)
            self.assertIn("docs/notes.md", origens)
            self.assertIn("root.dat", origens)
            self.assertIn("__pycache__/cached.dat", origens)

    def test_explicit_child_inclusion_survives_excluded_parent(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "assets").mkdir()
            (raiz / "assets" / "keep.bin").write_bytes(b"keep")
            (raiz / "assets" / "drop.bin").write_bytes(b"drop")

            dados = resolver_datas_projeto(
                raiz,
                {
                    "datas_incluir": ["assets/keep.bin"],
                    "datas_excluir": ["assets"],
                    "datas_confirmadas": [],
                },
            )

        self.assertEqual(
            {origem for origem, _destino in dados},
            {"assets/keep.bin"},
        )

    def test_local_spec_passes_removed_modules_as_pyinstaller_excludes(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "main.py").write_text("pass\n", encoding="utf-8")
            (raiz / "tests").mkdir()
            (raiz / "tests" / "test_app.py").write_text(
                "pass\n",
                encoding="utf-8",
            )

            spec_path = gerar_spec(
                "python",
                str(raiz),
                {
                    "nome": "demo",
                    "ponto_entrada": "main.py",
                    "modulos_excluir": ["tests", "invalid-name"],
                },
            )
            spec = Path(spec_path).read_text(encoding="utf-8")

        self.assertIn("excludes = ['tests']", spec)
        self.assertIn("excludes=excludes", spec)

    def test_release_sync_preserves_data_selection_overrides(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "assets").mkdir()
            config.salvar_config_release(
                str(raiz),
                {
                    "nome": "app",
                    "datas_incluir": ["assets"],
                    "datas_excluir": ["assets/skip.bin"],
                    "datas_confirmadas": ["assets"],
                },
            )
            release = config.copiar_config_local_para_release(str(raiz))
            self.assertEqual(release["datas_incluir"], ["assets"])
            self.assertEqual(release["datas_excluir"], ["assets/skip.bin"])
            self.assertEqual(release["datas_confirmadas"], ["assets"])

    def test_hierarchical_data_selection_includes_excludes_and_protects(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "assets").mkdir()
            (raiz / "assets" / "logo.png").write_text("logo", encoding="utf-8")
            (raiz / "assets" / "skip.bin").write_text("skip", encoding="utf-8")
            (raiz / ".git").mkdir()
            (raiz / ".git" / "HEAD").write_text("head", encoding="utf-8")
            (raiz / ".venv").mkdir()
            (raiz / ".venv" / "pyvenv.cfg").write_text("", encoding="utf-8")
            (raiz / ".gitignore").write_text("assets/skip.bin\n", encoding="utf-8")

            modelo = construir_modelo_arvore(
                raiz,
                datas_incluir=["assets"],
                datas_excluir=["assets/skip.bin"],
                datas_confirmadas=["assets"],
            )
            caminhos = {nodo["caminho"]: nodo for nodo in modelo}

            self.assertIn("assets/logo.png", caminhos)
            self.assertIn("assets/skip.bin", caminhos)
            self.assertNotIn(".git", caminhos)
            self.assertNotIn(".venv", caminhos)
            self.assertEqual(
                caminhos["assets/skip.bin"]["estado"],
                "excluido",
            )

            config_local = {
                "itens_projeto": ["assets"],
                "datas_incluir": [],
                "datas_excluir": ["assets/skip.bin"],
                "datas_confirmadas": [],
                "arquivos_extra": [],
            }
            dados_local = resolver_datas_projeto(
                raiz,
                config_local,
                modo="executavel",
            )
            rels = {origem for origem, _destino in dados_local}
            self.assertIn("assets/logo.png", rels)
            self.assertNotIn("assets/skip.bin", rels)

            dados_release = resolver_datas_projeto(
                raiz,
                config_local,
                modo="release",
            )
            rels_release = {origem for origem, _destino in dados_release}
            self.assertIn("assets/logo.png", rels_release)
            self.assertNotIn("assets/skip.bin", rels_release)

    def test_project_tree_text_filters_control_and_virtualenv_directories(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / ".git").mkdir()
            (raiz / ".git" / "HEAD").write_text("ref: main\n", encoding="utf-8")
            (raiz / ".hen").mkdir()
            (raiz / ".hen" / "state.json").write_text("{}", encoding="utf-8")
            (raiz / ".venv").mkdir()
            (raiz / ".venv" / "pyvenv.cfg").write_text("", encoding="utf-8")
            (raiz / "ignored").mkdir()
            (raiz / "ignored" / "secret.txt").write_text(
                "ignored\n",
                encoding="utf-8",
            )
            (raiz / "ignored.txt").write_text("ignored\n", encoding="utf-8")
            (raiz / ".gitignore").write_text(
                "ignored/\nignored.txt\n",
                encoding="utf-8",
            )
            (raiz / "src").mkdir()
            (raiz / "src" / "app.py").write_text("pass\n", encoding="utf-8")

            texto = (
                ".git/\n"
                "  HEAD\n"
                ".hen/\n"
                "  state.json\n"
                ".venv/\n"
                "  pyvenv.cfg\n"
                "ignored/\n"
                "  secret.txt\n"
                "ignored.txt\n"
                "src/\n"
                "  app.py\n"
            )
            filtrado = filtrar_texto_arvore(raiz, texto)

            self.assertNotIn(".git", filtrado)
            self.assertNotIn(".hen", filtrado)
            self.assertNotIn(".venv", filtrado)
            self.assertNotIn("ignored", filtrado)
            self.assertIn("src/", filtrado)
            self.assertIn("app.py", filtrado)

    def test_collect_submodules_keeps_external_and_removes_local_packages(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            for pasta in ("CONFIGURA_", "LOG_", "_MOTORES_", "_NUCLEO_", "MIDIAS_", "COMPARTILHADO_"):
                (raiz / pasta).mkdir()
            (raiz / "src").mkdir()
            (raiz / "src" / "local_plugin").mkdir()

            normalizados = config.normalizar_collect_submodules(
                str(raiz),
                [
                    "CONFIGURA_.gerenciador",
                    "LOG_.log",
                    "_MOTORES_.EDITORES.Editor_hen.Indexador",
                    "_NUCLEO_.APP",
                    "MIDIAS_",
                    "COMPARTILHADO_.UTILITARIOS",
                    "PIL",
                    "external_package.submodule",
                ],
            )

            self.assertEqual(normalizados, ["PIL", "external_package.submodule"])

            executavel = raiz / ".hen" / "executavel"
            executavel.mkdir(parents=True)
            (executavel / "executavel.json").write_text(
                json.dumps({
                    "collect_submodules": [
                        "_MOTORES_.EDITORES",
                        "PIL",
                    ],
                }),
                encoding="utf-8",
            )
            lido = config.ler_config_executavel_se_existir(str(raiz))
            self.assertEqual(lido["collect_submodules"], ["PIL"])

    def test_detection_pipeline_refreshes_requirements_and_analysis_once(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            campos = {
                "dependencias": ["requests==2.0"],
                "add_data": [],
                "hidden_imports": [],
            }
            etapas = []
            with (
                patch.object(analise, "gerar_requirements") as gerar_reqs,
                patch.object(
                    analise, "analisar_projeto", return_value=campos
                ) as analisar,
                patch.object(analise, "salvar_campos_auto") as salvar,
                patch.object(analise, "gerar_arvore") as gerar_arvore,
            ):
                resultado = analise.executar_auto_deteccao(
                    str(raiz),
                    ["plugin_dinamico"],
                    "/fake/project/.venv/python",
                    progresso=etapas.append,
                )

            self.assertEqual(resultado, campos)
            gerar_reqs.assert_called_once_with(
                "/fake/project/.venv/python", str(raiz.resolve())
            )
            analisar.assert_called_once()
            salvar.assert_called_once_with(str(raiz.resolve()), campos)
            gerar_arvore.assert_not_called()
            self.assertEqual(len(etapas), 3)

    def test_detection_reports_missing_project_virtualenv(self):
        with tempfile.TemporaryDirectory() as temporario:
            with patch.object(analise, "achar_python_projeto", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "uma .venv"):
                    analise.executar_auto_deteccao(temporario)

    def test_release_build_does_not_rescan_or_import_local_build_options(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "assets").mkdir()
            (raiz / "assets" / "app.dat").write_text("", encoding="utf-8")
            (raiz / "project_state.json").write_text("{}", encoding="utf-8")
            (raiz / "ignored").mkdir()
            (raiz / "ignored" / "app.dat").write_text("", encoding="utf-8")
            (raiz / ".gitignore").write_text("ignored/\n", encoding="utf-8")
            (raiz / ".git").mkdir()
            (raiz / ".git" / "config").write_text("", encoding="utf-8")
            (raiz / ".hen" / "sensitive").mkdir(parents=True)
            (raiz / ".hen" / "sensitive" / "state.dat").write_text(
                "", encoding="utf-8"
            )
            ambiente = raiz / "custom-python"
            (ambiente / "pyvenv.cfg").parent.mkdir(parents=True)
            (ambiente / "pyvenv.cfg").write_text("", encoding="utf-8")
            (ambiente / "Lib" / "site-packages").mkdir(parents=True)
            config.salvar_config_release(
                str(raiz),
                {
                    "nome": "app",
                    "hidden_imports": ["manual_package.plugin"],
                    "collect_submodules": ["existing_package"],
                    "add_data": [
                        {"origem": "assets", "destino": "assets"},
                        {
                            "origem": "custom-python/Lib/site-packages",
                            "destino": "packages",
                        },
                        {
                            "origem": ".git",
                            "destino": "git",
                        },
                        {"origem": ".hen/sensitive", "destino": "state"},
                        {"origem": "ignored", "destino": "ignored"},
                        {"origem": "project_state.json", "destino": "."},
                    ],
                },
            )
            with patch.object(
                analise, "analisar_projeto"
            ) as analisar:
                release = config.garantir_config_build_release(str(raiz))

            analisar.assert_not_called()
            self.assertEqual(release["hidden_imports"], ["manual_package.plugin"])
            self.assertEqual(
                release["add_data"],
                [
                    {"origem": "assets", "destino": "assets"},
                    {"origem": "project_state.json", "destino": "."},
                ],
            )
            self.assertEqual(
                release["collect_submodules"],
                ["existing_package"],
            )

    def test_generated_requirements_exclude_build_tools(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            resultado_pip = SimpleNamespace(
                returncode=0,
                stdout=(
                    "pip==25.0\n"
                    "PyInstaller==6.11.0\n"
                    "pyinstaller-versionfile==2.1.1\n"
                    "setuptools==75.0.0\n"
                    "wheel==0.45.0\n"
                    "requests==2.32.0\n"
                ),
                stderr="",
            )
            with patch.object(
                requirements.subprocess,
                "run",
                return_value=resultado_pip,
            ):
                arquivo = requirements.gerar_requirements(
                    "/fake/project/.venv/python",
                    str(raiz),
                )

            linhas = Path(arquivo).read_text(encoding="utf-8").splitlines()
            self.assertEqual(linhas, ["requests==2.32.0"])

    def test_release_detection_updates_only_release_and_adds_frozen_packages(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "main.py").write_text(
                "from PySide6 import QtWidgets\n",
                encoding="utf-8",
            )
            assets = raiz / "assets"
            assets.mkdir()
            (assets / "style.qss").write_text("QWidget {}", encoding="utf-8")
            (raiz / "requirements.txt").write_text(
                "root-package==1.0\n",
                encoding="utf-8",
            )
            (raiz / ".gitignore").write_text(".hen/\n", encoding="utf-8")
            config.salvar_config_release(
                str(raiz),
                {
                    "nome": "Desktop",
                    "requirements": [
                        "manual-package==3.0",
                        "requests==0.1",
                    ],
                },
            )
            resultado_pip = SimpleNamespace(
                returncode=0,
                stdout="PySide6==6.8.1\nrequests==2.32.0\n",
                stderr="",
            )

            with (
                patch.object(
                    requirements.subprocess,
                    "run",
                    return_value=resultado_pip,
                ) as executar_pip,
                patch.object(
                    analise,
                    "gerar_hidden_imports",
                    return_value=["PySide6.QtWidgets"],
                ),
            ):
                campos = analise.executar_auto_deteccao(
                    str(raiz),
                    ["manual-package==3.0", "requests==0.1"],
                    "/fake/project/.venv/python",
                    modo="release",
                )

            caminho_release = (
                raiz / ".hen" / "release" / "release.json"
            )
            release = config.ler_config_release_se_existir(str(raiz))
            requisitos = release["requirements"]
            executar_pip.assert_called_once()
            self.assertEqual(
                Path(executar_pip.call_args.kwargs["cwd"]),
                raiz.resolve(),
            )
            self.assertEqual(
                Path(executar_pip.call_args.args[0][0]),
                Path("/fake/project/.venv/python"),
            )
            self.assertEqual(
                Path(
                    # The generated requirements file stays in the Release mode.
                    raiz / ".hen" / "release" / "requirements.txt"
                ).read_text(encoding="utf-8").splitlines(),
                requisitos,
            )
            self.assertIn("PySide6==6.8.1", requisitos)
            self.assertIn("requests==2.32.0", requisitos)
            self.assertNotIn(
                "PySide6",
                (raiz / "requirements.txt").read_text(encoding="utf-8"),
            )
            self.assertIn("root-package==1.0", requisitos)
            self.assertIn("manual-package==3.0", requisitos)
            self.assertEqual(
                sum(item.casefold().startswith("requests") for item in requisitos),
                1,
            )
            self.assertIn("PySide6==6.8.1", campos["dependencias"])
            self.assertIn("PySide6.QtWidgets", release["hidden_imports"])
            self.assertEqual(release["add_data"], [])
            self.assertEqual(release["itens_projeto"], ["assets"])
            self.assertTrue(caminho_release.is_file())
            self.assertFalse(
                (raiz / ".hen" / "executavel" / "executavel.json").exists()
            )
            self.assertFalse(
                (raiz / ".hen" / "executavel" / "requirements.txt").exists()
            )
            self.assertTrue(
                (raiz / ".hen" / "release" / "arvore.txt").is_file()
            )
            gerar_workflow_release(str(raiz))
            self.assertIn(
                "PySide6==6.8.1",
                (
                    raiz / ".hen" / "release" / "requirements.txt"
                ).read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
