import unittest

from _MOTORES_.DISTRIBUIR.progresso import (
    EstimadorProgresso,
    detectar_etapa_pyinstaller,
    formatar_duracao,
)


class EstimadorProgressoTests(unittest.TestCase):
    def test_pyinstaller_lines_advance_known_milestones_monotonically(self):
        progresso = EstimadorProgresso()
        progresso.iniciar("local", "preparacao", agora=0)
        self.assertEqual(progresso.percentual, 0)

        linhas_etapas = (
            ("INFO: Analyzing /app/main.py", "analysis", 35),
            ("INFO: Building PYZ (ZlibArchive)", "pyz", 55),
            ("INFO: Building PKG (CArchive)", "pkg", 70),
            ("INFO: Building EXE from EXE-00.toc", "exe", 84),
            ("INFO: Building COLLECT from COLLECT-00.toc", "collect", 91),
            ("INFO: Build complete!", "finalizacao", 97),
        )
        for indice, (linha, etapa, percentual) in enumerate(linhas_etapas, 1):
            progresso.registrar_saida(linha, agora=float(indice))
            self.assertEqual(detectar_etapa_pyinstaller(linha), etapa)
            self.assertEqual(progresso.percentual, percentual)

        progresso.concluir(True, agora=8)
        self.assertEqual(progresso.percentual, 100)
        self.assertIn("Build concluído — ~100% (estimado)", progresso.descricao(8))

    def test_silent_process_reports_elapsed_and_time_without_output(self):
        progresso = EstimadorProgresso()
        progresso.iniciar("local", "analysis", agora=10)
        progresso.registrar_saida("Analyzing imports", agora=15)

        status = progresso.descricao(95)

        self.assertIn("Analysis (imports e hooks) — ~35% (estimado)", status)
        self.assertIn("ativo há 1m 25s", status)
        self.assertIn("sem novas linhas há 1m 20s", status)

    def test_release_stages_cover_workflow_checks_commit_push_and_completion(self):
        progresso = EstimadorProgresso()
        progresso.iniciar("release", "validacao", agora=0)
        self.assertEqual(progresso.percentual, 0)

        for etapa, percentual in (
            ("workflow", 20),
            ("tag_readme", 40),
            ("commit_tag", 65),
            ("push", 85),
        ):
            progresso.definir_etapa(etapa)
            self.assertEqual(progresso.percentual, percentual)

        progresso.definir_etapa("validacao")
        self.assertEqual(progresso.percentual, 85)
        progresso.concluir(True, agora=120)
        self.assertEqual(progresso.percentual, 100)
        self.assertIn("Release enviado ao GitHub Actions", progresso.descricao(120))

    def test_format_duration_keeps_minutes_and_hours_readable(self):
        self.assertEqual(formatar_duracao(80), "1m 20s")
        self.assertEqual(formatar_duracao(3723), "1h 2m 3s")


if __name__ == "__main__":
    unittest.main()
