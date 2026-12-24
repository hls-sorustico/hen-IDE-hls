import importlib
from importlib import machinery, metadata
import json
import runpy
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from _MOTORES_.DISTRIBUIR.python_modules import (
    descobrir_modulos_python_recursos,
)
from _MOTORES_.DISTRIBUIR.native_packages import (
    codigo_detector_extensoes_nativas,
    detectar_pacotes_com_extensoes_nativas,
)
from _MOTORES_.DISTRIBUIR.release.gerador_workflow import gerar_workflow_release
from _MOTORES_.DISTRIBUIR.relatorio import gerar_relatorio_diagnostico


def _carregar_gerar_spec():
    try:
        importlib.import_module("PySide6.QtCore")
    except ImportError:
        qt_package = types.ModuleType("PySide6")
        qt_package.__path__ = []
        qt_core = types.ModuleType("PySide6.QtCore")
        qt_core.Signal = lambda *_args, **_kwargs: None
        thread_module = types.ModuleType(
            "COMPARTILHADO_.THREAD.thread_segura"
        )
        thread_module._ThreadSegura = type("_ThreadSegura", (), {})
        with patch.dict(
            sys.modules,
            {
                "PySide6": qt_package,
                "PySide6.QtCore": qt_core,
                "COMPARTILHADO_.THREAD.thread_segura": thread_module,
            },
        ):
            nome_modulo = "_MOTORES_.DISTRIBUIR.exec_local.gerador_spec"
            gerar_spec = importlib.import_module(nome_modulo).gerar_spec
            sys.modules.pop(nome_modulo, None)
            pacote = sys.modules.get("_MOTORES_.DISTRIBUIR.exec_local")
            if pacote is not None:
                pacote.__dict__.pop("gerador_spec", None)
            return gerar_spec
    return importlib.import_module(
        "_MOTORES_.DISTRIBUIR.exec_local.gerador_spec"
    ).gerar_spec


class DiscoverPythonModulesTests(unittest.TestCase):
    @staticmethod
    def _criar_projeto(raiz: Path) -> None:
        (raiz / "main.py").write_text("print('entry')\n", encoding="utf-8")
        (raiz / "selected_pkg" / "sub").mkdir(parents=True)
        (raiz / "selected_pkg" / "__init__.py").write_text("", encoding="utf-8")
        (raiz / "selected_pkg" / "dynamic_loader.py").write_text(
            "MODULE = 'selected_pkg.sub.dynamic_module'\n",
            encoding="utf-8",
        )
        (raiz / "selected_pkg" / "sub" / "__init__.py").write_text(
            "", encoding="utf-8"
        )
        (raiz / "selected_pkg" / "sub" / "dynamic_module.py").write_text(
            "", encoding="utf-8"
        )
        (raiz / "selected_pkg" / "test_loader.py").write_text("", encoding="utf-8")
        (raiz / "selected_pkg" / "test_generated").mkdir()
        (raiz / "selected_pkg" / "test_generated" / "hidden.py").write_text(
            "", encoding="utf-8"
        )
        (raiz / "selected_pkg" / "invalid-name.py").write_text(
            "", encoding="utf-8"
        )
        (raiz / "selected_pkg" / "tests").mkdir()
        (raiz / "selected_pkg" / "tests" / "test_unit.py").write_text(
            "", encoding="utf-8"
        )
        (raiz / "selected_pkg" / "__pycache__").mkdir()
        (raiz / "selected_pkg" / "__pycache__" / "cached.py").write_text(
            "", encoding="utf-8"
        )
        for pasta in (".venv", ".git", ".hen"):
            (raiz / "selected_pkg" / pasta).mkdir()
            (raiz / "selected_pkg" / pasta / "private_module.py").write_text(
                "", encoding="utf-8"
            )
        (raiz / "unselected_pkg").mkdir()
        (raiz / "unselected_pkg" / "not_included.py").write_text(
            "", encoding="utf-8"
        )

    def test_discovers_only_valid_modules_in_selected_resources(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            self._criar_projeto(raiz)
            modulos = descobrir_modulos_python_recursos(
                raiz,
                {"itens_projeto": ["selected_pkg"]},
            )

        self.assertEqual(
            modulos,
            [
                "selected_pkg",
                "selected_pkg.dynamic_loader",
                "selected_pkg.sub",
                "selected_pkg.sub.dynamic_module",
            ],
        )

    def test_spec_contains_discovered_modules_and_keeps_external_imports(self):
        gerar_spec = _carregar_gerar_spec()
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            self._criar_projeto(raiz)
            with patch(
                "subprocess.run",
                return_value=SimpleNamespace(returncode=1),
            ) as executar:
                spec_path = gerar_spec(
                    "python",
                    str(raiz),
                    {
                        "nome": "app",
                        "ponto_entrada": "main.py",
                        "itens_projeto": ["selected_pkg"],
                        "hidden_imports": ["external_package.runtime"],
                    },
                )
            comando_versionfile = executar.call_args.args[0]
            spec = Path(spec_path).read_text(encoding="utf-8")

        self.assertIn("--source-format", comando_versionfile)
        self.assertIn("yaml", comando_versionfile)
        self.assertNotIn("--metadata-file", comando_versionfile)
        self.assertIn(
            "hiddenimports = sorted(set(['external_package.runtime', 'selected_pkg', "
            "'selected_pkg.dynamic_loader', 'selected_pkg.sub', "
            "'selected_pkg.sub.dynamic_module']) | _native_modules)",
            spec,
        )
        self.assertNotIn("not_included", spec)
        self.assertNotIn("test_loader", spec)
        self.assertNotIn("cached", spec)
        self.assertNotIn("invalid-name", spec)

    def test_native_distribution_maps_to_import_package_and_spec_collects_it(self):
        gerar_spec = _carregar_gerar_spec()
        sufixo = machinery.EXTENSION_SUFFIXES[0]
        distribuicao = SimpleNamespace(
            name="Distribution-Name",
            metadata={"Name": "Distribution-Name"},
            files=[f"different_import_name/native_ext{sufixo}"],
        )
        self.assertEqual(
            detectar_pacotes_com_extensoes_nativas(
                [distribuicao],
                [sufixo],
            ),
            {
                "Distribution-Name": {
                    "packages": ["different_import_name"],
                    "modules": [],
                }
            },
        )

        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            self._criar_projeto(raiz)
            with patch("subprocess.run", return_value=SimpleNamespace(returncode=1)):
                spec_path = gerar_spec(
                    "python",
                    str(raiz),
                    {"nome": "app", "ponto_entrada": "main.py"},
                )
            chamadas_coleta = []
            hooks = types.ModuleType("PyInstaller.utils.hooks")

            def coletar_tudo(nome):
                chamadas_coleta.append(nome)
                return [], [], [f"{nome}.native_ext"]

            hooks.collect_all = coletar_tudo
            hooks.collect_submodules = lambda _nome: []
            hooks.copy_metadata = lambda _nome: []
            pyinstaller = types.ModuleType("PyInstaller")
            pyinstaller.__path__ = []
            pyinstaller_utils = types.ModuleType("PyInstaller.utils")
            pyinstaller_utils.__path__ = []
            analysis_calls = []

            def analysis(*_args, **kwargs):
                analysis_calls.append(kwargs)
                return SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])

            scope = {
                "__name__": "generated_spec_test",
                "SPECPATH": spec_path,
                "Analysis": analysis,
                "PYZ": lambda _pure: object(),
                "EXE": lambda *_args, **_kwargs: object(),
                "COLLECT": lambda *_args, **_kwargs: object(),
            }
            with (
                patch.dict(
                    sys.modules,
                    {
                        "PyInstaller": pyinstaller,
                        "PyInstaller.utils": pyinstaller_utils,
                        "PyInstaller.utils.hooks": hooks,
                    },
                ),
                patch(
                    "importlib.metadata.distributions",
                    return_value=[distribuicao],
                ),
                patch(
                    "importlib.metadata.distribution",
                    side_effect=metadata.PackageNotFoundError,
                ),
                patch("importlib.util.find_spec", return_value=None),
            ):
                exec(
                    compile(
                        Path(spec_path).read_text(encoding="utf-8"),
                        spec_path,
                        "exec",
                    ),
                    scope,
                )

        self.assertIn("different_import_name", chamadas_coleta)
        self.assertIn(
            "different_import_name.native_ext",
            analysis_calls[0]["hiddenimports"],
        )

    def test_detector_source_fallback_runs_without_python_source_files(self):
        sufixo = machinery.EXTENSION_SUFFIXES[0]
        distribuicao = SimpleNamespace(
            name="Distribution-Name",
            metadata={"Name": "Distribution-Name"},
            files=[f"different_import_name/native_ext{sufixo}"],
        )
        with patch(
            "_MOTORES_.DISTRIBUIR.native_packages.inspect.getsource",
            side_effect=OSError,
        ):
            source = codigo_detector_extensoes_nativas()
        namespace = {}
        exec(compile(source, "native_package_detector.py", "exec"), namespace)

        self.assertEqual(
            namespace["detectar_pacotes_com_extensoes_nativas"](
                [distribuicao],
                [sufixo],
            ),
            {
                "Distribution-Name": {
                    "packages": ["different_import_name"],
                    "modules": [],
                }
            },
        )

    def test_release_build_uses_discovered_modules_as_hidden_imports(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            self._criar_projeto(raiz)
            config = {
                "nome": "app",
                "ponto_entrada": "main.py",
                "itens_projeto": ["selected_pkg"],
                "hidden_imports": ["external_package.runtime"],
            }
            arquivo_config = raiz / ".hen" / "release" / "release.json"
            arquivo_config.parent.mkdir(parents=True)
            arquivo_config.write_text(json.dumps(config), encoding="utf-8")
            gerar_workflow_release(str(raiz))
            script = arquivo_config.parent / "build_ci.py"
            comandos = []

            def executar_falso(comando, **_kwargs):
                comandos.append(comando)
                if "PyInstaller" in comando:
                    pasta_dist = Path(comando[comando.index("--distpath") + 1])
                    nome = Path(comando[-1]).stem
                    pasta_dist.mkdir(parents=True, exist_ok=True)
                    (pasta_dist / f"{nome}.exe").write_bytes(b"exe")
                    return SimpleNamespace(
                        returncode=0, stdout="", stderr=""
                    )
                return SimpleNamespace(returncode=1, stdout="", stderr="")

            distribuicao = SimpleNamespace(
                name="Distribution-Name",
                metadata={"Name": "Distribution-Name"},
                files=[
                    f"different_import_name/native_ext"
                    f"{machinery.EXTENSION_SUFFIXES[0]}"
                ],
            )
            root_module_distribution = SimpleNamespace(
                name="Root-Native-Distribution",
                metadata={"Name": "Root-Native-Distribution"},
                files=[f"root_native_module{machinery.EXTENSION_SUFFIXES[0]}"],
            )
            with (
                patch("subprocess.run", side_effect=executar_falso),
                patch(
                    "importlib.metadata.distributions",
                    return_value=[distribuicao, root_module_distribution],
                ),
            ):
                runpy.run_path(str(script), run_name="__main__")

            comando_build = next(
                comando for comando in comandos if "PyInstaller" in comando
            )
            spec_path = Path(comando_build[-1])
            spec = spec_path.read_text(encoding="utf-8")
            self.assertTrue(spec_path.is_file())

        self.assertNotIn("--hidden-import", comando_build)
        self.assertNotIn("--collect-all", comando_build)
        self.assertIn(
            "'external_package.runtime', 'root_native_module', "
            "'selected_pkg', 'selected_pkg.dynamic_loader', "
            "'selected_pkg.sub', 'selected_pkg.sub.dynamic_module'",
            spec,
        )
        self.assertIn("for _package in ['different_import_name']:", spec)
        self.assertIn("collect_all(_package)", spec)
        self.assertLess(len(" ".join(comando_build)), 2048)


class ReportDependencyDeduplicationTests(unittest.TestCase):
    def test_release_report_deduplicates_dependency_names_preserving_order(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            config = {
                "dependencias": ["PyNaCl==1.6.2", "cffi==2.1.1"],
                "requirements": ["pynacl>=1.0", "idna==3.10"],
                "requirements_extra": ["cffi>=2.0"],
                "extra_deps": ["idna", "native-helper"],
            }
            report = gerar_relatorio_diagnostico(raiz, "release", config)

        secao = report.split("Dependências configuradas:\n", 1)[1]
        secao = secao.split("\n\nrequirements da raiz", 1)[0]
        self.assertEqual(
            secao.splitlines(),
            [
                "- PyNaCl==1.6.2",
                "- cffi==2.1.1",
                "- idna==3.10",
                "- native-helper",
            ],
        )
