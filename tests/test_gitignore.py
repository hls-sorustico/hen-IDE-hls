#ao; test_gitignore.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

import tempfile
import unittest
from pathlib import Path

from _MOTORES_.DISTRIBUIR.arvore import gerar_arvore
from _MOTORES_.DISTRIBUIR.arvore import nome_modulo_da_pasta
from _MOTORES_.DISTRIBUIR.gitignore import (
    GitIgnore,
    carregar_conteudo_gitignore,
    expandir_arquivos_dados,
    salvar_conteudo_gitignore,
)
from _MOTORES_.DISTRIBUIR.requirements import gerar_hidden_imports


class GitIgnoreTests(unittest.TestCase):
    def test_scan_policy_has_no_project_specific_exclusion_lists(self):
        raiz = Path(__file__).resolve().parents[1]
        arquivos = (
            raiz / "_MOTORES_" / "DISTRIBUIR" / "gitignore.py",
            raiz / "_MOTORES_" / "DISTRIBUIR" / "config.py",
            raiz / "_MOTORES_" / "DISTRIBUIR" / "build_safety.py",
            raiz / "_MOTORES_" / "DISTRIBUIR" / "exec_local" / "gerador_spec.py",
            raiz / "_MOTORES_" / "DISTRIBUIR" / "release" / "gerador_workflow.py",
        )
        proibidos = (
            "_RAIZES_IDE_AUTO",
            "PASTAS_LOCAIS",
            "ARQUIVOS_PRIVADOS",
            "chat_historico.json",
            "motor_loader.py",
            "perfis_motores.json",
            "gerador_chaves",
        )

        for arquivo in arquivos:
            conteudo = arquivo.read_text(encoding="utf-8").casefold()
            for nome in proibidos:
                with self.subTest(arquivo=arquivo.name, nome=nome):
                    self.assertNotIn(nome.casefold(), conteudo)

    def test_patterns_support_paths_globstar_directories_and_negation(self):
        regras = GitIgnore(
            "*.log\n"
            "!keep.log\n"
            "/root-only.json\n"
            "cache/\n"
            "**/secrets/*.key\n"
        )

        self.assertTrue(regras.is_ignored("src/debug.log"))
        self.assertFalse(regras.is_ignored("src/keep.log"))
        self.assertTrue(regras.is_ignored("root-only.json"))
        self.assertFalse(regras.is_ignored("src/root-only.json"))
        self.assertTrue(regras.is_ignored("cache/data.json"))
        self.assertTrue(regras.is_ignored("secrets/token.key"))
        self.assertTrue(regras.is_ignored("src/secrets/token.key"))
        self.assertEqual(regras.rule_count, 5)

    def test_negation_cannot_reinclude_file_inside_ignored_parent(self):
        regras = GitIgnore("build/\n!build/keep.txt\n")
        self.assertTrue(regras.is_ignored("build/keep.txt"))

        regras = GitIgnore("build/\n!build/\n!build/keep.txt\n")
        self.assertFalse(regras.is_ignored("build/keep.txt"))

    def test_editor_helpers_read_and_write_the_project_file(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            self.assertEqual(carregar_conteudo_gitignore(raiz), "")

            salvar_conteudo_gitignore(raiz, "*.log\n!keep.log")

            self.assertEqual(
                carregar_conteudo_gitignore(raiz), "*.log\n!keep.log\n"
            )
            regras = GitIgnore.from_project(raiz)
            self.assertTrue(regras.is_ignored("app.log"))
            self.assertFalse(regras.is_ignored("keep.log"))

    def test_tree_scan_obeys_full_relative_paths_and_negations(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / ".gitignore").write_text(
                "ignored/\n*.tmp\n!keep.tmp\n", encoding="utf-8"
            )
            (raiz / "ignored").mkdir()
            (raiz / "ignored" / "secret.py").write_text("", encoding="utf-8")
            (raiz / "src").mkdir()
            (raiz / "src" / "drop.tmp").write_text("", encoding="utf-8")
            (raiz / "src" / "keep.tmp").write_text("", encoding="utf-8")

            arvore = gerar_arvore(str(raiz), GitIgnore.from_project(raiz))

            pastas = {item["pasta"]: item["arquivos"] for item in arvore}
            self.assertNotIn("ignored", pastas)
            self.assertNotIn("drop.tmp", pastas.get("src", []))
            self.assertIn("keep.tmp", pastas.get("src", []))

    def test_tree_skips_only_metadata_virtualenvs_and_gitignored_paths(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / ".gitignore").write_text("ignored/\n", encoding="utf-8")
            pastas_incluidas = [
                ".hidden",
                "_package",
                "node_modules",
                "build",
                "dist",
                "_MOTORES_",
                "_NUCLEO_",
                "COMPARTILHADO_",
                "normal",
            ]
            for nome in pastas_incluidas + [".git", ".hen", "ignored"]:
                pasta = raiz / nome
                pasta.mkdir()
                (pasta / "data.txt").write_text("x", encoding="utf-8")
            ambiente = raiz / "custom_python" / "runtime"
            ambiente.mkdir(parents=True)
            (ambiente / "pyvenv.cfg").write_text("", encoding="utf-8")
            (ambiente / "data.txt").write_text("x", encoding="utf-8")
            (raiz / "project_state.json").write_text("{}", encoding="utf-8")

            arvore = gerar_arvore(str(raiz), GitIgnore.from_project(raiz))
            pastas = {item["pasta"] for item in arvore}

            self.assertTrue(set(pastas_incluidas).issubset(pastas))
            for nome in (
                ".git",
                ".hen",
                "__pycache__",
                "ignored",
                "custom_python/runtime",
            ):
                self.assertNotIn(nome, pastas)
            self.assertIn(
                "project_state.json",
                {nome for item in arvore for nome in item["arquivos"]},
            )

    def test_hidden_import_scan_skips_local_and_gitignored_directories(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / ".gitignore").write_text("ignored/\n", encoding="utf-8")
            virtualenv = raiz / "custom-env"
            (virtualenv / "pyvenv.cfg").parent.mkdir(parents=True)
            (virtualenv / "pyvenv.cfg").write_text("", encoding="utf-8")
            site_packages = virtualenv / "Lib" / "site-packages"
            site_packages.mkdir(parents=True)
            python_venv = virtualenv / "Scripts"
            python_venv.mkdir()
            (python_venv / "python.exe").write_text("", encoding="utf-8")

            imports_por_pasta = {
                ".hidden": "hidden_pkg",
                "__pycache__": "cache_pkg",
                "_private": "private_pkg",
                "build": "build_pkg",
                "ignored": "ignored_pkg",
                "_MOTORES_": "engine_pkg",
                "_NUCLEO_": "core_pkg",
                ".hen": "metadata_pkg",
                ".git": "vcs_pkg",
            }
            for pasta_nome, modulo in imports_por_pasta.items():
                pasta = raiz / pasta_nome
                pasta.mkdir()
                (pasta / "probe.py").write_text(
                    f"import {modulo}\n",
                    encoding="utf-8",
                )
                metadata = site_packages / f"{modulo}-1.0.dist-info"
                metadata.mkdir()
                (metadata / "top_level.txt").write_text(
                    f"{modulo}\n",
                    encoding="utf-8",
                )

            encontrados = gerar_hidden_imports(
                str(raiz),
                padroes_ignorar=GitIgnore.from_project(raiz),
            )

            self.assertEqual(
                encontrados,
                [
                    "build_pkg",
                    "core_pkg",
                    "engine_pkg",
                    "hidden_pkg",
                    "private_pkg",
                ],
            )

    def test_auto_scan_skips_virtualenv_and_local_state_without_gitignore_rules(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            virtualenv = raiz / ".venv"
            site_packages = virtualenv / "Lib" / "site-packages"
            package_metadata = site_packages / "build_tool-1.0.dist-info"
            package_metadata.mkdir(parents=True)
            (package_metadata / "top_level.txt").write_text(
                "build_tool\n", encoding="utf-8"
            )
            (virtualenv / "pyvenv.cfg").write_text("", encoding="utf-8")
            python_venv = virtualenv / "Scripts"
            python_venv.mkdir()
            (python_venv / "python.exe").write_text("", encoding="utf-8")
            (virtualenv / "Lib" / "site-packages" / "tool.py").write_text(
                "import build_tool\n", encoding="utf-8"
            )
            (raiz / "main.py").write_text(
                "import build_tool\n", encoding="utf-8"
            )
            (raiz / ".hen").mkdir()
            (raiz / ".hen" / "state.py").write_text(
                "import local_state\n", encoding="utf-8"
            )

            arvore = gerar_arvore(str(raiz))
            encontrados = gerar_hidden_imports(str(raiz))

            pastas = {item["pasta"] for item in arvore}
            self.assertNotIn(".venv", pastas)
            self.assertNotIn(".hen", pastas)
            self.assertEqual(encontrados, ["build_tool"])

    def test_hidden_import_scan_detects_literal_dynamic_imports(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "main.py").write_text(
                "import importlib\n"
                "from dynamic_package.public_api import Thing\n"
                "importlib.import_module('dynamic_package.plugin')\n"
                "__import__('dynamic_package.backend')\n",
                encoding="utf-8",
            )
            site_packages = raiz / ".venv" / "Lib" / "site-packages"
            metadata = site_packages / "DynamicPackage-1.0.dist-info"
            metadata.mkdir(parents=True)
            (raiz / ".venv" / "pyvenv.cfg").write_text("", encoding="utf-8")
            (metadata / "top_level.txt").write_text(
                "dynamic_package\n",
                encoding="utf-8",
            )
            python_venv = raiz / ".venv" / "Scripts"
            python_venv.mkdir()
            (python_venv / "python.exe").write_text("", encoding="utf-8")

            encontrados = gerar_hidden_imports(str(raiz))

            self.assertEqual(
                encontrados,
                [
                    "dynamic_package.backend",
                    "dynamic_package.plugin",
                    "dynamic_package.public_api",
                ],
            )

    def test_hidden_import_scan_detects_nacl_public_from_project_venv(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "git_api.py").write_text(
                "from nacl.public import PublicKey, SealedBox\n",
                encoding="utf-8",
            )
            site_packages = raiz / ".venv" / "Lib" / "site-packages"
            nacl_package = site_packages / "nacl"
            nacl_package.mkdir(parents=True)
            (raiz / ".venv" / "pyvenv.cfg").write_text("", encoding="utf-8")
            (nacl_package / "__init__.py").write_text("", encoding="utf-8")
            python_venv = raiz / ".venv" / "Scripts"
            python_venv.mkdir()
            (python_venv / "python.exe").write_text("", encoding="utf-8")

            encontrados = gerar_hidden_imports(str(raiz))

            self.assertEqual(encontrados, ["nacl.public"])

    def test_selected_package_folder_maps_to_module_and_respects_gitignore(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            pacote = raiz / "_modules" / "reports"
            pacote.mkdir(parents=True)
            (raiz / "private").mkdir()
            (raiz / ".gitignore").write_text("private/\n", encoding="utf-8")

            self.assertEqual(
                nome_modulo_da_pasta(pacote, raiz),
                "_modules.reports",
            )
            with self.assertRaisesRegex(ValueError, "excluída pelo .gitignore"):
                nome_modulo_da_pasta(raiz / "private", raiz)
            with self.assertRaisesRegex(ValueError, "dentro da raiz"):
                nome_modulo_da_pasta(Path(temporario).parent, raiz)

    def test_extra_directory_is_expanded_without_ignored_files(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / ".gitignore").write_text(
                "assets/private/\n*.log\n", encoding="utf-8"
            )
            (raiz / "assets" / "private").mkdir(parents=True)
            (raiz / "assets" / "readme.txt").write_text("", encoding="utf-8")
            (raiz / "assets" / "debug.log").write_text("", encoding="utf-8")
            (raiz / "assets" / "private" / "token.txt").write_text(
                "", encoding="utf-8"
            )
            regras = GitIgnore.from_project(raiz)

            dados = expandir_arquivos_dados(raiz, "assets", "resources", regras)

            self.assertEqual(dados, [("assets/readme.txt", "resources")])

    def test_extra_override_includes_an_ignored_file_without_changing_gitignore(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            gitignore_text = "*.bin\n"
            (raiz / ".gitignore").write_text(gitignore_text, encoding="utf-8")
            (raiz / "large.bin").write_bytes(b"data")
            regras = GitIgnore.from_project(raiz)

            dados = expandir_arquivos_dados(
                raiz,
                "large.bin",
                "resources",
                regras,
                incluir_ignorados=True,
            )

            self.assertEqual(dados, [("large.bin", "resources")])
            self.assertEqual(
                (raiz / ".gitignore").read_text(encoding="utf-8"),
                gitignore_text,
            )

    def test_extra_override_includes_all_files_under_an_ignored_folder(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / ".gitignore").write_text(
                "large-data/\n*.private\n",
                encoding="utf-8",
            )
            (raiz / "large-data" / "nested").mkdir(parents=True)
            (raiz / "large-data" / "visible.txt").write_text("a", encoding="utf-8")
            (raiz / "large-data" / "nested" / "secret.private").write_text(
                "b",
                encoding="utf-8",
            )

            dados = expandir_arquivos_dados(
                raiz,
                "large-data",
                "resources",
                GitIgnore.from_project(raiz),
                incluir_ignorados=True,
            )

            self.assertEqual(
                dados,
                [
                    ("large-data/nested/secret.private", "resources/nested"),
                    ("large-data/visible.txt", "resources"),
                ],
            )

    def test_manual_resource_override_never_includes_control_or_virtualenv_data(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            assets = raiz / "assets"
            (assets / ".git").mkdir(parents=True)
            (assets / ".hen").mkdir()
            ambiente = assets / "runtime-env"
            ambiente.mkdir()
            (ambiente / "pyvenv.cfg").write_text("", encoding="utf-8")
            (ambiente / "site.py").write_text("", encoding="utf-8")
            (assets / "visible.txt").write_text("", encoding="utf-8")
            (assets / ".git" / "config").write_text("", encoding="utf-8")
            (assets / ".hen" / "state.json").write_text("", encoding="utf-8")

            dados = expandir_arquivos_dados(
                raiz,
                "assets",
                "resources",
                GitIgnore.from_project(raiz),
                incluir_ignorados=True,
            )

            self.assertEqual(dados, [("assets/visible.txt", "resources")])


if __name__ == "__main__":
    unittest.main()
