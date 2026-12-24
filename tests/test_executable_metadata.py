#ao; test_executable_metadata.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

import json
import runpy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

try:
    import yaml
except ImportError:
    yaml = None

from _MOTORES_.DISTRIBUIR.gitignore import GitIgnore
from _MOTORES_.DISTRIBUIR.release.gerador_workflow import gerar_workflow_release
from _MOTORES_.DISTRIBUIR.requirements import nomes_distribuicao_requisitos


class ExecutableMetadataTests(unittest.TestCase):
    @staticmethod
    def _salvar_release(raiz: Path, config: dict) -> Path:
        arquivo = raiz / ".hen" / "release" / "release.json"
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps(config), encoding="utf-8")
        return arquivo

    def _validar_etapa_publicar_release(
        self,
        workflow: str,
        token: str,
        repositorio: str | None = None,
    ) -> None:
        esperado = [
            "        with:",
            f"          token: {token}",
        ]
        if repositorio:
            esperado.append(f"          repository: \"{repositorio}\"")
        esperado.append('          files: "dist/app-teste.exe"')
        self.assertIn("\n".join(esperado), workflow)

        if yaml is None:
            return

        dados = yaml.safe_load(workflow)
        etapas = dados["jobs"]["build-windows"]["steps"]
        publicar = next(
            etapa for etapa in etapas if etapa["name"] == "Publicar release"
        )
        self.assertEqual(publicar["uses"], "softprops/action-gh-release@v2")
        esperado_with = {
            "token": token,
            "files": "dist/app-teste.exe",
        }
        if repositorio:
            esperado_with["repository"] = repositorio
        self.assertEqual(publicar["with"], esperado_with)
        self.assertNotIn("repository", publicar)

    def test_external_workflow_targets_public_repository_and_uses_secret(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            self._salvar_release(raiz, {"nome": "app-teste"})
            caminho = gerar_workflow_release(
                str(raiz),
                repositorio_externo="hen/public-app",
            )
            workflow = Path(caminho).read_text(encoding="utf-8")

        self.assertIn("repository: \"hen/public-app\"", workflow)
        self.assertIn("token: ${{ secrets.RELEASE_EXTERN_TOKEN }}", workflow)
        self.assertNotIn("token: ${{ secrets.GITHUB_TOKEN }}", workflow)
        self._validar_etapa_publicar_release(
            workflow,
            "${{ secrets.RELEASE_EXTERN_TOKEN }}",
            "hen/public-app",
        )

    def test_external_workflow_updates_public_readme_after_publishing_release(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            self._salvar_release(raiz, {"nome": "Meu Aplicativo"})
            caminho = gerar_workflow_release(
                str(raiz),
                repositorio_externo="hen/public-app",
            )
            workflow = Path(caminho).read_text(encoding="utf-8")
            updater = raiz / ".hen" / "release" / "atualizar_readme.py"
            codigo_updater = updater.read_text(encoding="utf-8")
            codigo_build = (
                raiz / ".hen" / "release" / "build_ci.py"
            ).read_text(encoding="utf-8")

        compile(codigo_updater, str(updater), "exec")
        self.assertIn('files: "dist/Meu-Aplicativo.exe"', workflow)
        self.assertIn(
            're.sub(r"[^A-Za-z0-9_.-]+", "-", nome_original)',
            codigo_build,
        )
        self.assertIn("HEN_RELEASE_TAG: ${{ github.ref_name }}", workflow)
        self.assertIn(
            'HEN_RELEASE_REPOSITORY: "hen/public-app"',
            workflow,
        )
        self.assertIn(
            'HEN_RELEASE_EXECUTABLE: "Meu-Aplicativo.exe"',
            workflow,
        )
        self.assertIn("secrets.RELEASE_EXTERN_TOKEN", workflow)
        self.assertIn("git -C .release-public commit", workflow)
        self.assertIn('git -C .release-public push origin "HEAD:$branch"', workflow)
        self.assertLess(
            workflow.index("- name: Publicar release"),
            workflow.index("- name: Checkout do README público"),
        )
        self.assertLess(
            workflow.index("- name: Checkout do README público"),
            workflow.index("- name: Atualizar e publicar links no README público"),
        )

        if yaml is not None:
            dados = yaml.safe_load(workflow)
            etapas = dados["jobs"]["build-windows"]["steps"]
            nomes = [etapa.get("name") for etapa in etapas]
            publicar = nomes.index("Publicar release")
            checkout = nomes.index("Checkout do README público")
            atualizar = nomes.index(
                "Atualizar e publicar links no README público"
            )
            self.assertLess(publicar, checkout)
            self.assertLess(checkout, atualizar)
            self.assertEqual(
                etapas[checkout]["with"]["repository"],
                "hen/public-app",
            )
            self.assertEqual(
                etapas[checkout]["with"]["token"],
                "${{ secrets.RELEASE_EXTERN_TOKEN }}",
            )
            self.assertEqual(
                etapas[atualizar]["env"]["HEN_RELEASE_EXECUTABLE"],
                "Meu-Aplicativo.exe",
            )

    def test_default_workflow_keeps_private_repository_release_behavior(self):
        with tempfile.TemporaryDirectory() as temporario:
            self._salvar_release(Path(temporario), {"nome": "app-teste"})
            caminho = gerar_workflow_release(
                temporario,
            )
            workflow = Path(caminho).read_text(encoding="utf-8")
            self.assertFalse(
                (Path(temporario) / ".hen" / "release" / "atualizar_readme.py").exists()
            )

        self.assertIn("token: ${{ secrets.GITHUB_TOKEN }}", workflow)
        self.assertNotIn("repository:", workflow)
        self.assertNotIn("Checkout do README público", workflow)
        self.assertNotIn("RELEASE_EXTERN_TOKEN", workflow)
        self._validar_etapa_publicar_release(
            workflow,
            "${{ secrets.GITHUB_TOKEN }}",
        )

    def test_external_workflow_rejects_invalid_repository_identifier(self):
        with tempfile.TemporaryDirectory() as temporario:
            self._salvar_release(Path(temporario), {"nome": "app-teste"})
            with self.assertRaises(ValueError):
                gerar_workflow_release(
                    temporario,
                    repositorio_externo="../private",
                )

    def test_extracts_distribution_names_from_pip_requirements(self):
        nomes = nomes_distribuicao_requisitos(
            [
                "PyMatting==1.1.15",
                "my-package[images]==2.0",
                "url-package @ https://example.invalid/pkg.whl",
                "-e git+https://example.invalid/repo.git#egg=editable-package",
                "--extra-index-url https://packages.invalid/simple",
                "# comentário",
                "pymatting==1.1.15",
            ]
        )

        self.assertEqual(
            nomes,
            ["editable-package", "my-package", "PyMatting", "url-package"],
        )

    def test_generated_ci_build_bundles_project_version_file(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            self._salvar_release(raiz, {"nome": "app-teste", "versao": "1.2.3"})
            (raiz / "VERSION").write_text("v1.2.3\n", encoding="utf-8")

            gerar_workflow_release(str(raiz))
            codigo_build = (
                raiz / ".hen" / "release" / "build_ci.py"
            ).read_text(encoding="utf-8")

        self.assertIn('version_file = ROOT / "VERSION"', codigo_build)
        self.assertIn('comando += ["--add-data", f"{version_file};."]', codigo_build)
        self.assertIn("spec_path = pasta_build / f\"{nome}.spec\"", codigo_build)
        self.assertIn('"--source-format", "yaml", str(metadata)', codigo_build)

    def test_ci_uses_yaml_metadata_argument_and_short_spec_command(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            self._salvar_release(
                raiz,
                {
                    "nome": "app-teste",
                    "ponto_entrada": "main.py",
                    "hidden_imports": [
                        f"dynamic_package.module_{indice:04d}"
                        for indice in range(1600)
                    ],
                },
            )
            (raiz / "main.py").write_text("pass\n", encoding="utf-8")
            gerar_workflow_release(str(raiz))
            script = raiz / ".hen" / "release" / "build_ci.py"
            chamadas = []

            def executar_falso(comando, **_kwargs):
                chamadas.append(comando)
                if "PyInstaller" in comando:
                    pasta_dist = Path(comando[comando.index("--distpath") + 1])
                    pasta_dist.mkdir(parents=True, exist_ok=True)
                    (pasta_dist / "app-teste.exe").write_bytes(b"exe")
                return SimpleNamespace(returncode=0)

            with (
                patch("subprocess.run", side_effect=executar_falso),
                patch("importlib.metadata.distributions", return_value=[]),
            ):
                runpy.run_path(str(script), run_name="__main__")

            chamada_versionfile = next(
                chamada
                for chamada in chamadas
                if "pyinstaller_versionfile" in chamada
            )
            chamada_pyinstaller = next(
                chamada for chamada in chamadas if "PyInstaller" in chamada
            )
            spec_path = Path(chamada_pyinstaller[-1])
            spec = spec_path.read_text(encoding="utf-8")
            compile(spec, str(spec_path), "exec")

        self.assertIn("--source-format", chamada_versionfile)
        self.assertIn("yaml", chamada_versionfile)
        self.assertNotIn("--metadata-file", chamada_versionfile)
        self.assertTrue(chamada_versionfile[-3].endswith("versioninfo.yml"))
        self.assertTrue(chamada_pyinstaller[-1].endswith(".spec"))
        self.assertNotIn("--hidden-import", chamada_pyinstaller)
        self.assertNotIn("--name", chamada_pyinstaller)
        self.assertLess(len(" ".join(chamada_pyinstaller)), 2048)
        self.assertIn("dynamic_package.module_1599", spec)

    def test_release_script_copies_metadata_for_declared_dependencies(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            local_requisitos = raiz / ".hen" / "executavel" / "requirements.txt"
            local_requisitos.parent.mkdir(parents=True)
            local_requisitos.write_text("local-only-package==9.9\n", encoding="utf-8")
            self._salvar_release(
                raiz,
                {
                    "nome": "app-teste",
                    "requirements": ["PyMatting==1.1.15"],
                },
            )

            gerar_workflow_release(
                str(raiz),
            )

            arquivo_build = raiz / ".hen" / "release" / "build_ci.py"
            codigo = arquivo_build.read_text(encoding="utf-8")
            compile(codigo, str(arquivo_build), "exec")

            self.assertIn(
                "COPY_METADATA_PACKAGES = ['PyMatting']",
                codigo,
            )
            self.assertIn(
                'comando += ["--copy-metadata", pacote]',
                codigo,
            )
            self.assertIn(
                'CONFIG_PATH = ROOT / ".hen" / "release" / "release.json"',
                codigo,
            )
            self.assertNotIn(
                'CONFIG_PATH = ROOT / ".hen" / "executavel"',
                codigo,
            )
            self.assertIn(
                "PyMatting==1.1.15",
                (raiz / ".hen" / "release" / "requirements.txt").read_text(
                    encoding="utf-8"
                ),
            )
            self.assertNotIn(
                "local-only-package",
                (raiz / ".hen" / "release" / "requirements.txt").read_text(
                    encoding="utf-8"
                ),
            )

    def test_ci_release_filters_only_generic_ignored_and_local_metadata(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            pasta_config = raiz / ".hen" / "release"
            pasta_config.mkdir(parents=True)
            (raiz / "main.py").write_text("print('app')\n", encoding="utf-8")
            (raiz / "project_helper.py").write_text(
                "print('project helper')\n", encoding="utf-8"
            )
            (raiz / "assets" / "nested").mkdir(parents=True)
            (raiz / "assets" / "ok.txt").write_text("ok", encoding="utf-8")
            (raiz / "assets" / "nested" / "project_helper.py").write_text(
                "print('project helper')\n", encoding="utf-8"
            )
            (raiz / "assets" / "project_history.json").write_text(
                "{}", encoding="utf-8"
            )
            (raiz / "assets" / ".hen").mkdir()
            (raiz / "assets" / ".hen" / "index.db").write_bytes(b"private")
            (raiz / "assets" / "custom-env" / "Lib" / "site-packages").mkdir(
                parents=True
            )
            custom_env = raiz / "assets" / "custom-env"
            (custom_env / "pyvenv.cfg").write_text("", encoding="utf-8")
            (custom_env / "Lib" / "site-packages" / "build_tool.py").write_text(
                "private", encoding="utf-8"
            )
            (raiz / ".gitignore").write_text(
                "assets/ignored/\n*.ignored\n",
                encoding="utf-8",
            )
            (raiz / "assets" / "ignored").mkdir()
            (raiz / "assets" / "ignored" / "ignored.txt").write_text(
                "", encoding="utf-8"
            )
            (raiz / "assets" / "skip.ignored").write_text("", encoding="utf-8")
            config = {
                "nome": "app-teste",
                "versao": "1.2.3",
                "ponto_entrada": "main.py",
                "onefile": False,
                "console": True,
                "add_data": [{"origem": "assets", "destino": "resources"}],
                "itens_projeto": ["assets"],
                "datas_incluir": ["assets/ignored/ignored.txt"],
                "datas_excluir": ["assets/skip.ignored"],
                "datas_confirmadas": ["assets/ignored/ignored.txt"],
                "arquivos_extra": [
                    {"origem": "project_helper.py", "destino": "."}
                ],
                "hidden_imports": [
                    "project_helper",
                    "package.project_helper",
                    "modulo_seguro",
                    "PyNaCl.public",
                ],
                "collect_submodules": ["project_helper", "pacote_seguro"],
                "collect_all": ["package.project_helper", "recursos_seguros"],
                "modulos_excluir": ["app.tests"],
            }
            (pasta_config / "release.json").write_text(
                json.dumps(config), encoding="utf-8"
            )
            workflow = gerar_workflow_release(str(raiz))
            script = pasta_config / "build_ci.py"
            comandos = []
            regras_gitignore = GitIgnore.from_project(raiz)

            def executar_falso(comando, **_kwargs):
                comandos.append(comando)
                if "check-ignore" in comando:
                    candidatos = _kwargs["input"].split("\0")
                    ignorados = [
                        caminho
                        for caminho in candidatos
                        if regras_gitignore.is_ignored(
                            caminho,
                            is_dir=(raiz / caminho).is_dir(),
                        )
                    ]
                    return SimpleNamespace(
                        returncode=0 if ignorados else 1,
                        stdout="".join(f"{caminho}\0" for caminho in ignorados),
                        stderr="",
                    )
                if "PyInstaller" in comando:
                    pasta_dist = Path(comando[comando.index("--distpath") + 1])
                    nome = Path(comando[-1]).stem
                    pasta_dist.mkdir(parents=True, exist_ok=True)
                    (pasta_dist / f"{nome}.exe").write_bytes(b"fake exe")
                    return SimpleNamespace(
                        returncode=0, stdout="", stderr=""
                    )
                return SimpleNamespace(returncode=1, stdout="", stderr="")

            with (
                patch("subprocess.run", side_effect=executar_falso),
                patch("importlib.metadata.distributions", return_value=[]),
            ):
                runpy.run_path(str(script), run_name="__main__")

            comando_build = next(cmd for cmd in comandos if "PyInstaller" in cmd)
            spec = Path(comando_build[-1]).read_text(encoding="utf-8")
            self.assertNotIn("--add-data", comando_build)
            self.assertNotIn("--hidden-import", comando_build)
            self.assertNotIn("--collect-all", comando_build)
            self.assertIn("excludes = ['app.tests']", spec)
            self.assertIn("assets/ok.txt", spec)
            self.assertIn("assets/project_history.json", spec)
            self.assertIn("assets/ignored/ignored.txt", spec)
            self.assertNotIn("assets/.hen/index.db", spec)
            self.assertNotIn("build_tool.py", spec)
            self.assertNotIn("assets/skip.ignored", spec)
            self.assertIn("assets.nested.project_helper", spec)
            self.assertIn("nacl.public", spec)
            self.assertIn("collect_submodules(_package)", spec)
            self.assertIn("collect_all(_package)", spec)
            self.assertLess(len(" ".join(comando_build)), 2048)
            self.assertTrue((raiz / "dist" / "app-teste.exe").is_file())
            self.assertIn('"dist/app-teste.exe"', Path(workflow).read_text(
                encoding="utf-8"
            ))

    def test_ci_release_keeps_hidden_import_specific_without_collect_all(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            pasta_config = raiz / ".hen" / "release"
            pasta_config.mkdir(parents=True)
            (raiz / "main.py").write_text("pass\n", encoding="utf-8")
            (raiz / "assets").mkdir()
            self._salvar_release(
                raiz,
                {
                    "nome": "app-teste",
                    "ponto_entrada": "main.py",
                    "requirements": ["runtime-distribution==1.6.2"],
                    "hidden_imports": ["runtime_package.public_api"],
                    "collect_submodules": ["app"],
                    "add_data": [{"origem": "assets", "destino": "assets"}],
                },
            )
            gerar_workflow_release(str(raiz))
            script = pasta_config / "build_ci.py"
            comandos = []
            spec_package = SimpleNamespace(submodule_search_locations=["package"])

            def executar_falso(comando, **_kwargs):
                comandos.append(comando)
                if "PyInstaller" in comando:
                    pasta_dist = Path(comando[comando.index("--distpath") + 1])
                    pasta_dist.mkdir(parents=True, exist_ok=True)
                    (pasta_dist / "app-teste.exe").write_bytes(b"fake exe")
                    return SimpleNamespace(returncode=0)
                return SimpleNamespace(returncode=1)

            def localizar_modulo(nome):
                if nome == "runtime_package":
                    return spec_package
                return None

            with (
                patch("subprocess.run", side_effect=executar_falso),
                patch("importlib.util.find_spec", side_effect=localizar_modulo),
                patch("importlib.metadata.distributions", return_value=[]),
            ):
                runpy.run_path(str(script), run_name="__main__")

            comando_build = next(
                comando for comando in comandos if "PyInstaller" in comando
            )
            spec = Path(comando_build[-1]).read_text(encoding="utf-8")

        self.assertNotIn("--hidden-import", comando_build)
        self.assertIn("runtime_package.public_api", spec)
        self.assertIn("for _package in []:", spec)
        self.assertIn("collect_submodules(_package)", spec)

    def test_ci_release_does_not_reserve_project_module_names(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            pasta_config = raiz / ".hen" / "release"
            pasta_config.mkdir(parents=True)
            entrada = raiz / "tools" / "project_tool.py"
            entrada.parent.mkdir()
            entrada.write_text("print('project tool')\n", encoding="utf-8")
            config = {
                "nome": "app-teste",
                "ponto_entrada": "tools/project_tool.py",
                "onefile": True,
            }
            (pasta_config / "release.json").write_text(
                json.dumps(config), encoding="utf-8"
            )
            gerar_workflow_release(str(raiz))
            script = pasta_config / "build_ci.py"

            comandos = []

            def executar_falso(comando, **_kwargs):
                comandos.append(comando)
                if "PyInstaller" in comando:
                    pasta_dist = Path(comando[comando.index("--distpath") + 1])
                    nome = Path(comando[-1]).stem
                    pasta_dist.mkdir(parents=True, exist_ok=True)
                    (pasta_dist / f"{nome}.exe").write_bytes(b"fake exe")
                    return SimpleNamespace(
                        returncode=0, stdout="", stderr=""
                    )
                return SimpleNamespace(returncode=1, stdout="", stderr="")

            with (
                patch("subprocess.run", side_effect=executar_falso),
                patch("importlib.metadata.distributions", return_value=[]),
            ):
                runpy.run_path(str(script), run_name="__main__")

            comando_build = next(
                comando for comando in comandos if "PyInstaller" in comando
            )
            spec = Path(comando_build[-1]).read_text(encoding="utf-8")
            self.assertIn(str(entrada), spec)
            self.assertNotIn("--exclude-module", comando_build)


if __name__ == "__main__":
    unittest.main()
