import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from _MOTORES_.SAC.sac_diagnostico import GerenciadorDiagnostico
from _MOTORES_.SAC.sac_indice import (
    GerenciadorIndice,
    _TrabalhoIndice,
    _varrer_arquivo,
    detectar_dependencias_circulares,
)


class SACDiagnosticReportTests(unittest.TestCase):
    def _config(self, **diagnostico):
        valores = {
            "limite_linhas_funcao": 50,
            "limite_linhas_arquivo": 500,
            "limite_arquivos_pasta": 20,
            "alertar_arquivos_grandes": True,
            "alertar_funcoes_longas": True,
            "alertar_funcoes_nao_chamadas": True,
            "alertar_dependencias_circulares": True,
            "alertar_pastas_grandes": True,
            "alertar_modulos_sem_init": True,
        }
        valores.update(diagnostico)
        configuracao = Mock()
        configuracao.obter.side_effect = (
            lambda secao, chave, padrao=None:
            valores.get(chave, padrao) if secao == "diagnostico" else padrao
        )
        return configuracao

    def test_report_uses_active_limits_and_alert_toggles(self):
        index = {
            "src/a.py": {
                "linhas": 8,
                "funcoes": [
                    {"nome": "long_function", "linhas": 5, "escopo": "modulo"},
                    {"nome": "unused", "linhas": 2, "escopo": "modulo"},
                    {"nome": "Widget.render", "linhas": 5, "escopo": "classe"},
                ],
                "classes": [{"nome": "Widget"}],
                "imports": ["src", "b"],
                "imports_locais": [
                    {
                        "tipo": "import",
                        "modulo": "src.b",
                        "nivel": 0,
                        "nomes": [],
                    }
                ],
                "referencias": [],
            },
            "src/b.py": {
                "linhas": 6,
                "funcoes": [],
                "classes": [],
                "imports": ["src", "a"],
                "imports_locais": [
                    {
                        "tipo": "import",
                        "modulo": "src.a",
                        "nivel": 0,
                        "nomes": [],
                    }
                ],
                "referencias": ["unused"],
            },
        }
        modules = {
            "src": {
                "arquivos": 2,
                "arquivos_testes": 0,
                "funcoes": 3,
                "classes": 1,
                "linhas": 14,
            },
            "__total_linhas__": 23,
        }
        configuracao = self._config(
            limite_linhas_funcao=4,
            limite_linhas_arquivo=7,
            limite_arquivos_pasta=1,
            alertar_funcoes_nao_chamadas=False,
            alertar_dependencias_circulares=False,
            alertar_pastas_grandes=False,
            alertar_modulos_sem_init=False,
        )

        with patch(
            "_MOTORES_.SAC.configuracao.sac_config_global",
            return_value=configuracao,
        ):
            relatorio = GerenciadorDiagnostico().analisar(index, modules)

        self.assertIn("src/a.py` — 8 linhas (recomendado: até 7)", relatorio)
        self.assertIn(
            "long_function()` em `src/a.py` — 5 linhas (recomendado: até 4)",
            relatorio,
        )
        self.assertIn(
            "Widget.render()` em `src/a.py` — 5 linhas (recomendado: até 4)",
            relatorio,
        )
        self.assertNotIn("Funções sem referência estática", relatorio)
        self.assertNotIn("Dependências circulares", relatorio)
        self.assertNotIn("Pastas Python sem __init__.py", relatorio)
        self.assertIn("Arquivos Python analisados: 2", relatorio)
        self.assertNotIn("Pastas com muitos arquivos Python", relatorio)
        self.assertIn(
            "Linhas em todas as extensões de texto configuradas "
            "(inclui Python): 23",
            relatorio,
        )

    def test_function_reference_detection_skips_class_methods(self):
        diagnostico = GerenciadorDiagnostico()
        indice = {
            "app.py": {
                "funcoes": [
                    {"nome": "unused_module_function", "escopo": "modulo"},
                    {"nome": "Service.public_method", "escopo": "classe"},
                ],
                "referencias": ["used_module_function", "public_method"],
            },
            "other.py": {
                "funcoes": [
                    {"nome": "used_module_function", "escopo": "modulo"},
                ],
                "referencias": [],
            },
        }

        self.assertEqual(
            diagnostico._detectar_funcoes_orfas(indice),
            [("unused_module_function", "app.py")],
        )

    def test_report_shows_cycles_and_files_that_failed_to_parse(self):
        index = {
            "a.py": {
                "linhas": 2,
                "funcoes": [
                    {"nome": "unused", "linhas": 1, "escopo": "modulo"},
                ],
                "classes": [],
                "imports": ["b"],
                "imports_locais": [
                    {
                        "tipo": "import",
                        "modulo": "b",
                        "nivel": 0,
                        "nomes": [],
                    }
                ],
                "referencias": [],
            },
            "b.py": {
                "linhas": 2,
                "funcoes": [],
                "classes": [],
                "imports": ["a"],
                "imports_locais": [
                    {
                        "tipo": "import",
                        "modulo": "a",
                        "nivel": 0,
                        "nomes": [],
                    }
                ],
                "referencias": [],
            },
            "broken.py": {
                "linhas": 0,
                "erro": "invalid syntax",
                "funcoes": [],
                "classes": [],
                "imports": [],
                "referencias": [],
            },
        }
        configuracao = self._config(
            limite_linhas_funcao=100,
            limite_linhas_arquivo=100,
            limite_arquivos_pasta=100,
        )
        with patch(
            "_MOTORES_.SAC.configuracao.sac_config_global",
            return_value=configuracao,
        ):
            relatorio = GerenciadorDiagnostico().analisar(index, {})

        self.assertIn("`a.py` ↔ `b.py`", relatorio)
        self.assertIn("Arquivos não analisados", relatorio)
        self.assertIn("`broken.py` — invalid syntax", relatorio)
        self.assertIn("Funções sem referência estática detectada", relatorio)

    def test_cycles_resolve_full_module_paths_and_ignore_same_named_shims(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {
                "pkg/a.py": "import pkg.b\n",
                "pkg/b.py": "import pkg.a\n",
                "compat/navigator.py": (
                    "from app.navigator import Navigator\n"
                ),
                "app/navigator.py": "class Navigator:\n    pass\n",
            }
            index = {}
            for relative, source in files.items():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8")
                index[relative] = _varrer_arquivo(path)

            self.assertEqual(
                detectar_dependencias_circulares(index),
                [("pkg/a.py", "pkg/b.py")],
            )

    def test_full_index_applies_gitignore_config_and_keeps_project_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".gitignore").write_text(
                "ignored/\n*.skip.py\n", encoding="utf-8"
            )
            sources = {
                "tests/test_feature.py": "def test_feature():\n    pass\n",
                "_NUCLEO_/app.py": "def app():\n    pass\n",
                "SAC/report.py": "def report():\n    pass\n",
                "ignored/hidden.py": "def hidden():\n    pass\n",
                "configured/hidden.py": "def hidden():\n    pass\n",
                "skip.py": "def hidden():\n    pass\n",
                "file.skip.py": "def hidden():\n    pass\n",
                ".venv/lib/hidden.py": "def hidden():\n    pass\n",
            }
            for relative, source in sources.items():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8")

            values = {
                ("formatar", "pastas_fixas_ignorar"): [".venv"],
                ("formatar", "pastas_ignorar"): ["configured"],
                ("formatar", "arquivos_ignorar"): ["skip.py"],
                ("indice", "pastas_ignorar"): [],
                ("indice", "arquivos_ignorar"): [],
                ("indice", "extensoes_texto"): [".py"],
            }
            configuracao = Mock()
            configuracao.obter.side_effect = (
                lambda secao, chave, padrao=None:
                values.get((secao, chave), padrao)
            )

            manager = GerenciadorIndice()
            manager.definir_projeto(root)
            with patch(
                "_MOTORES_.SAC.configuracao.sac_config_global",
                return_value=configuracao,
            ), patch.object(manager._timer, "start"):
                manager._indexar_projeto_completo()
                queued = {
                    path.relative_to(root).as_posix()
                    for path in manager._fila
                }
                worker = _TrabalhoIndice(root, [], {})
                total_lines = worker._contar_linhas_projeto()
            manager.encerrar()

            self.assertEqual(
                queued,
                {
                    "tests/test_feature.py",
                    "_NUCLEO_/app.py",
                    "SAC/report.py",
                },
            )
            expected_paths = [
                "tests/test_feature.py",
                "_NUCLEO_/app.py",
                "SAC/report.py",
                ".gitignore",
            ]
            self.assertEqual(
                total_lines,
                sum(
                    len(
                        (root / relative)
                        .read_text(encoding="utf-8")
                        .splitlines()
                    )
                    + 1
                    for relative in expected_paths
                ),
            )


if __name__ == "__main__":
    unittest.main()
