import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from _MOTORES_.SAC.configuracao import ConfiguracaoSAC
from _MOTORES_.SAC.sac_diagnostico import GerenciadorDiagnostico


class SACDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.temporario = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporario.cleanup)
        self.raiz = Path(self.temporario.name)
        self.config = ConfiguracaoSAC(self.raiz / "sac.json")
        self.patcher = patch(
            "_MOTORES_.SAC.configuracao.sac_config_global",
            return_value=self.config,
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_active_config_controls_thresholds_and_reports_test_files(self):
        self.config.salvar({
            "diagnostico": {
                "limite_linhas_funcao": 3,
                "limite_linhas_arquivo": 5,
                "limite_arquivos_pasta": 1,
                "alertar_funcoes_longas": True,
                "alertar_arquivos_grandes": True,
                "alertar_funcoes_nao_chamadas": False,
                "alertar_dependencias_circulares": False,
                "alertar_pastas_grandes": True,
                "alertar_modulos_sem_init": False,
            },
        })
        indice = {
            "src/app.py": {
                "linhas": 8,
                "funcoes": [{"nome": "processar", "linhas": 4}],
                "classes": [],
                "imports": [],
                "chamadas": [],
            },
            "tests/test_app.py": {
                "linhas": 2,
                "funcoes": [],
                "classes": [],
                "imports": [],
                "chamadas": [],
            },
        }
        diagnostico = GerenciadorDiagnostico()
        diagnostico.definir_projeto(self.raiz)

        relatorio = diagnostico.analisar(
            indice,
            {
                "src": {"arquivos": 2, "arquivos_testes": 1},
                "__total_linhas__": 10,
            },
        )

        self.assertIn("## ⚠️ Arquivos Python grandes", relatorio)
        self.assertIn("## ⚠️ Funções longas", relatorio)
        self.assertIn("## ⚠️ Pastas com muitos arquivos Python indexados", relatorio)
        self.assertIn("produ\u00e7\u00e3o: 1; testes: 1", relatorio)
        self.assertIn("Linhas nos arquivos Python indexados: 10", relatorio)

    def test_disabling_alert_flags_removes_their_findings(self):
        self.config.salvar({
            "diagnostico": {
                "limite_linhas_funcao": 1,
                "limite_linhas_arquivo": 1,
                "limite_arquivos_pasta": 1,
                "alertar_funcoes_longas": False,
                "alertar_arquivos_grandes": False,
                "alertar_funcoes_nao_chamadas": False,
                "alertar_dependencias_circulares": False,
                "alertar_pastas_grandes": False,
                "alertar_modulos_sem_init": False,
            },
        })
        indice = {
            "app.py": {
                "linhas": 100,
                "funcoes": [{"nome": "nao_chamada", "linhas": 100}],
                "classes": [],
                "imports": [],
                "chamadas": [],
            },
        }

        relatorio = GerenciadorDiagnostico().analisar(
            indice, {".": {"arquivos": 100, "arquivos_testes": 0}}
        )

        for titulo in (
            "Arquivos grandes",
            "Funções longas",
            "Possíveis funções sem chamada direta detectada",
            "Dependências circulares",
            "Pastas com muitos arquivos",
            "Pastas sem __init__.py",
        ):
            with self.subTest(titulo=titulo):
                self.assertNotIn(titulo, relatorio)
        self.assertIn("✅ Nenhum alerta configurado foi detectado.", relatorio)

    def test_missing_init_is_described_as_informational(self):
        self.config.salvar({
            "diagnostico": {
                "alertar_arquivos_grandes": False,
                "alertar_funcoes_longas": False,
                "alertar_funcoes_nao_chamadas": False,
                "alertar_dependencias_circulares": False,
                "alertar_pastas_grandes": False,
                "alertar_modulos_sem_init": True,
            },
        })
        (self.raiz / "pkg").mkdir()
        diagnostico = GerenciadorDiagnostico()
        diagnostico.definir_projeto(self.raiz)

        relatorio = diagnostico.analisar(
            {"pkg/mod.py": {"linhas": 1, "funcoes": [], "classes": [], "imports": []}},
            {"pkg": {"arquivos": 1, "arquivos_testes": 0}},
        )

        self.assertIn("namespace packages são válidos", relatorio)
        self.assertIn("não é, por si só, um defeito", relatorio)
        self.assertIn("`pkg/`", relatorio)


if __name__ == "__main__":
    unittest.main()
