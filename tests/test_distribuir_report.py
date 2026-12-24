import tempfile
import unittest
from pathlib import Path

from _MOTORES_.DISTRIBUIR.relatorio import gerar_relatorio_diagnostico


class DistribuirReportTests(unittest.TestCase):
    def test_report_groups_resources_and_keeps_complete_terminal_output(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "src").mkdir()
            (raiz / "assets").mkdir()
            for indice in range(250):
                (raiz / "assets" / f"image_{indice:03}.png").write_bytes(
                    b"resource"
                )
            (raiz / ".git").mkdir()
            (raiz / ".git" / "HEAD").write_text("private\n", encoding="utf-8")
            (raiz / ".venv").mkdir()
            (raiz / ".venv" / "pyvenv.cfg").write_text("", encoding="utf-8")
            (raiz / "src" / "main.py").write_text(
                "import json\nfrom pathlib import Path\n"
                "import importlib\nimportlib.import_module('plugin_x')\n",
                encoding="utf-8",
            )
            (raiz / "assets" / "manual.bin").write_bytes(b"resource")
            (raiz / "assets" / "skip.bin").write_bytes(b"excluded")
            (raiz / "ignored.txt").write_text("ignored", encoding="utf-8")
            (raiz / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
            (raiz / "requirements.txt").write_text(
                "requests>=2\n", encoding="utf-8"
            )
            requirements_modo = raiz / ".hen" / "executavel" / "requirements.txt"
            requirements_modo.parent.mkdir(parents=True)
            requirements_modo.write_text("Pillow==10.0\n", encoding="utf-8")
            spec = raiz / ".hen" / "executavel" / "build" / "demo.spec"
            spec.parent.mkdir(parents=True)
            spec.write_text("hiddenimports = ['plugin_x']\n", encoding="utf-8")
            artefato = raiz / "dist" / "demo.exe"
            artefato.parent.mkdir()
            artefato.write_bytes(b"exe")
            terminal = (
                "Analysis complete\n"
                "Traceback (most recent call last):\n"
                "RuntimeError: build failed at final-step"
            )

            report = gerar_relatorio_diagnostico(
                raiz,
                "executavel",
                {
                    "nome": "demo",
                    "itens_projeto": ["assets"],
                    "datas_incluir": ["assets/manual.bin"],
                    "datas_excluir": ["assets/skip.bin"],
                    "datas_confirmadas": [],
                    "hidden_imports": ["plugin_x"],
                    "collect_submodules": ["external_pkg"],
                    "console": False,
                    "onefile": True,
                },
                saida_terminal=terminal,
                operacao={
                    "estado": "Concluído",
                    "etapa": "analysis",
                    "mensagem": "PyInstaller terminou com código 0.",
                    "artefato": "dist/demo.exe",
                },
            )

        self.assertIn(f"Raiz: {raiz}", report)
        self.assertIn("requests>=2", report)
        self.assertIn("Pillow==10.0", report)
        self.assertIn("Entrypoint:", report)
        self.assertIn("Ícone:", report)
        self.assertIn("Janela (windowed)", report)
        self.assertIn("Formato: arquivo único (--onefile)", report)
        self.assertIn(".venv detectada: .venv", report)
        self.assertIn(
            "assets/ -> assets: 250 arquivo(s), 2000 bytes; Detectado automaticamente",
            report,
        )
        self.assertIn(
            "assets/ -> .: 1 arquivo(s), 8 bytes; Inclusão manual",
            report,
        )
        self.assertNotIn("Arquivos avulsos da raiz:", report)
        self.assertIn("ignored.txt (ignorado)", report)
        self.assertIn("Exclusões manuais:", report)
        self.assertIn("assets/skip.bin", report)
        self.assertIn("- plugin_x", report)
        self.assertIn("- external_pkg", report)
        self.assertNotIn(".git/HEAD", report)
        self.assertNotIn(".venv/pyvenv.cfg", report)
        self.assertIn(terminal, report)
        self.assertNotIn('"datas_incluir"', report)
        self.assertNotIn("image_001.png", report)
        self.assertIn("dist/demo.exe (arquivo presente, 3 bytes)", report)
        self.assertIn("EXECUÇÃO DO EXECUTÁVEL", report)
        self.assertLess(len(report), 10_000)

    def test_report_redacts_secrets_and_summarizes_release_target(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / ".hen" / "release").mkdir(parents=True)
            report = gerar_relatorio_diagnostico(
                raiz,
                "release",
                {
                    "nome": "demo",
                    "api_key": "must-not-appear",
                    "requirements": ["requests==2"],
                },
                saida_terminal="token=terminal-secret",
                operacao={
                    "estado": "Falhou ou cancelado",
                    "url_actions": "https://github.com/example/demo/actions",
                },
            )

        self.assertIn("[REDACTED]", report)
        self.assertNotIn("must-not-appear", report)
        self.assertNotIn("terminal-secret", report)
        self.assertIn("https://github.com/example/demo/actions", report)
        self.assertIn("Destino:", report)
        self.assertNotIn("release-executavel.yml", report)
        self.assertIn("não acompanha o término do workflow", report)

    def test_report_shows_local_confirmation_but_keeps_release_ignore_block(self):
        with tempfile.TemporaryDirectory() as temporario:
            raiz = Path(temporario)
            (raiz / "ignored.dat").write_bytes(b"resource")
            (raiz / ".gitignore").write_text("ignored.dat\n", encoding="utf-8")
            config = {
                "datas_incluir": ["ignored.dat"],
                "datas_excluir": [],
                "datas_confirmadas": ["ignored.dat"],
            }

            local = gerar_relatorio_diagnostico(
                raiz,
                "executavel",
                config,
            )
            release = gerar_relatorio_diagnostico(
                raiz,
                "release",
                config,
            )

        self.assertIn(
            "ignored.dat -> .",
            local,
        )
        self.assertIn(
            "ignored.dat (forçado manualmente; precisa existir no repositório)",
            release,
        )
        self.assertIn("ignored.dat -> .", release)


if __name__ == "__main__":
    unittest.main()
