#ao; test_git_push_sincronizacao.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

import ast
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

_CAMINHO_GIT_GERENTE = (
    Path(__file__).resolve().parents[1]
    / "_MOTORES_"
    / "GITS"
    / "git_gerente.py"
)
_SPEC_GIT_GERENTE = importlib.util.spec_from_file_location(
    "git_gerente_push_sync_test_target", _CAMINHO_GIT_GERENTE
)
_MODULO_GIT_GERENTE = importlib.util.module_from_spec(_SPEC_GIT_GERENTE)
sys.modules[_SPEC_GIT_GERENTE.name] = _MODULO_GIT_GERENTE
_SPEC_GIT_GERENTE.loader.exec_module(_MODULO_GIT_GERENTE)
GerenciadorGit = _MODULO_GIT_GERENTE.GerenciadorGit
ResultadoGit = _MODULO_GIT_GERENTE.ResultadoGit


@unittest.skipUnless(shutil.which("git"), "Git não está instalado")
class GitPushSincronizacaoTests(unittest.TestCase):
    def setUp(self):
        self.temporario = tempfile.TemporaryDirectory()
        self.raiz = Path(self.temporario.name)
        self.remoto = self.raiz / "origin.git"
        self.local = self.raiz / "local"
        self.clone_remoto = self.raiz / "clone-remoto"
        self.ignore = self.raiz / "ignore-global.txt"
        self.ignore.write_text("", encoding="utf-8")
        self.remoto.mkdir()
        self.local.mkdir()

    def tearDown(self):
        self.temporario.cleanup()

    def _git(self, pasta, *argumentos, check=True):
        resultado = subprocess.run(
            ["git", *argumentos],
            cwd=pasta,
            text=True,
            capture_output=True,
            check=False,
        )
        if check and resultado.returncode:
            self.fail(
                f"git {' '.join(argumentos)} falhou:\n"
                f"{resultado.stdout}\n{resultado.stderr}"
            )
        return resultado

    def _preparar_divergencia(self, conflito=False):
        self._git(self.remoto, "init", "--bare")
        self._git(self.local, "init", "-b", "main")
        self._git(self.local, "config", "user.name", "Teste GITS")
        self._git(
            self.local,
            "config",
            "user.email",
            "gits@example.invalid",
        )
        compartilhado = self.local / "compartilhado.txt"
        compartilhado.write_text("base\n", encoding="utf-8")
        self._git(self.local, "add", ".")
        self._git(self.local, "commit", "-m", "base")
        self._git(self.local, "remote", "add", "origin", str(self.remoto))
        self._git(self.local, "push", "-u", "origin", "main")
        self._git(
            self.raiz,
            "clone",
            "--branch",
            "main",
            str(self.remoto),
            str(self.clone_remoto),
        )
        self._git(self.clone_remoto, "config", "user.name", "Teste GITS")
        self._git(
            self.clone_remoto,
            "config",
            "user.email",
            "gits@example.invalid",
        )

        if conflito:
            (self.clone_remoto / "compartilhado.txt").write_text(
                "versão do GitHub\n", encoding="utf-8"
            )
            arquivo_local = "compartilhado.txt"
            conteudo_local = "versão local\n"
        else:
            (self.clone_remoto / "remoto.txt").write_text(
                "alteração remota\n", encoding="utf-8"
            )
            arquivo_local = "local.txt"
            conteudo_local = "alteração local\n"
        self._git(self.clone_remoto, "add", ".")
        self._git(self.clone_remoto, "commit", "-m", "alteração remota")
        self._git(self.clone_remoto, "push", "origin", "main")

        (self.local / arquivo_local).write_text(
            conteudo_local, encoding="utf-8"
        )
        self._git(self.local, "add", ".")
        self._git(self.local, "commit", "-m", "alteração local")

    def _manager(self):
        return GerenciadorGit()

    def test_push_divergente_rebaseia_e_envia_na_mesma_operacao(self):
        self._preparar_divergencia()
        gerente = self._manager()
        executar = gerente._executar_autenticado

        with patch.object(
            gerente, "_executar_autenticado", wraps=executar
        ) as comandos:
            resultado = gerente.enviar_para_github(
                str(self.local),
                "",
                caminho_arquivo_ignore=str(self.ignore),
            )

        self.assertTrue(resultado.ok, resultado.erro)
        self.assertTrue(resultado.sincronizado)
        self.assertEqual(
            resultado.saida,
            "Sincronizado com o GitHub e enviado com sucesso.",
        )
        argumentos = [chamada.args[0] for chamada in comandos.call_args_list]
        self.assertEqual(
            sum(args[:2] == ["push", "-u"] for args in argumentos),
            2,
        )
        self.assertIn(
            [
                "pull", "--rebase", "--autostash", "--no-edit",
                "origin", "main",
            ],
            argumentos,
        )
        self.assertEqual(
            self._git(self.remoto, "show", "main:local.txt").stdout,
            "alteração local\n",
        )
        self.assertEqual(
            self._git(self.remoto, "show", "main:remoto.txt").stdout,
            "alteração remota\n",
        )

    def test_conflito_aborta_rebase_e_retorna_aviso_estruturado(self):
        self._preparar_divergencia(conflito=True)
        gerente = self._manager()
        hash_local_antes = self._git(
            self.local, "rev-parse", "HEAD"
        ).stdout.strip()

        resultado = gerente.enviar_para_github(
            str(self.local),
            "",
            caminho_arquivo_ignore=str(self.ignore),
        )

        self.assertFalse(resultado.ok)
        self.assertEqual(resultado.tipo, "conflito_sincronizacao")
        self.assertIn("compartilhado.txt", resultado.arquivos_conflito)
        self.assertIn("abortado com segurança", resultado.erro)
        self.assertEqual(
            self._git(self.local, "rev-parse", "HEAD").stdout.strip(),
            hash_local_antes,
        )
        self.assertFalse(
            (self.local / self._git(
                self.local, "rev-parse", "--git-path", "rebase-merge"
            ).stdout.strip()).exists()
        )
        self.assertFalse(
            (self.local / self._git(
                self.local, "rev-parse", "--git-path", "MERGE_HEAD"
            ).stdout.strip()).exists()
        )

    def test_push_seletivo_nao_publica_commits_posteriores(self):
        self._preparar_divergencia()
        arquivo_posterior = self.local / "posterior.txt"
        arquivo_posterior.write_text(
            "não deve ser enviado ainda\n", encoding="utf-8"
        )
        self._git(self.local, "add", ".")
        self._git(self.local, "commit", "-m", "versão posterior")
        hash_posterior = self._git(
            self.local, "rev-parse", "HEAD"
        ).stdout.strip()
        hash_selecionado = self._git(
            self.local, "rev-parse", "HEAD~1"
        ).stdout.strip()
        gerente = self._manager()

        resultado = gerente.enviar_ate_versao(
            str(self.local),
            "",
            hash_selecionado,
            caminho_arquivo_ignore=str(self.ignore),
        )

        self.assertTrue(resultado.ok, resultado.erro)
        self.assertTrue(resultado.sincronizado)
        self.assertEqual(
            self._git(self.local, "rev-parse", "HEAD").stdout.strip(),
            hash_posterior,
        )
        self.assertEqual(
            self._git(self.remoto, "show", "main:local.txt").stdout,
            "alteração local\n",
        )
        self.assertEqual(
            self._git(self.remoto, "show", "main:remoto.txt").stdout,
            "alteração remota\n",
        )
        self.assertNotEqual(
            self._git(
                self.remoto, "cat-file", "-e", "main:posterior.txt",
                check=False,
            ).returncode,
            0,
        )
        self.assertEqual(
            self._git(self.local, "branch", "--list", "hen-sync-*").stdout,
            "",
        )

    def test_conflito_seletivo_permite_escolher_versao_local(self):
        self._preparar_divergencia(conflito=True)
        gerente = self._manager()
        hash_local = self._git(
            self.local, "rev-parse", "HEAD"
        ).stdout.strip()
        conflito = gerente.enviar_ate_versao(
            str(self.local),
            "",
            hash_local,
            caminho_arquivo_ignore=str(self.ignore),
        )

        self.assertEqual(conflito.tipo, "conflito_sincronizacao")
        self.assertEqual(conflito.hash_versao, hash_local)
        resolvido = gerente.resolver_conflito_push(
            str(self.local),
            "",
            "local",
            hash_versao=hash_local,
        )

        self.assertTrue(resolvido.ok, resolvido.erro)
        self.assertTrue(resolvido.sincronizado)
        self.assertEqual(
            self._git(self.remoto, "show", "main:compartilhado.txt").stdout,
            "versão local\n",
        )
        self.assertEqual(
            self._git(self.local, "rev-parse", "HEAD").stdout.strip(),
            hash_local,
        )

    def test_conflito_geral_permite_escolher_versao_do_github(self):
        self._preparar_divergencia(conflito=True)
        gerente = self._manager()
        conflito = gerente.enviar_para_github(
            str(self.local),
            "",
            caminho_arquivo_ignore=str(self.ignore),
        )
        self.assertEqual(conflito.tipo, "conflito_sincronizacao")

        resolvido = gerente.resolver_conflito_push(
            str(self.local),
            "",
            "github",
        )

        self.assertTrue(resolvido.ok, resolvido.erro)
        self.assertTrue(resolvido.sincronizado)
        self.assertEqual(
            self._git(self.remoto, "show", "main:compartilhado.txt").stdout,
            "versão do GitHub\n",
        )

    def test_pull_fallback_usa_no_edit_e_reenvia(self):
        self._preparar_divergencia()
        gerente = self._manager()
        executar = gerente._executar_autenticado
        argumentos = []

        def falhar_primeiro_rebase(args, *posicionais, **opcoes):
            argumentos.append(list(args))
            if args[:2] == ["pull", "--rebase"]:
                return ResultadoGit(
                    ok=False,
                    saida="",
                    erro="Git antigo não reconhece --autostash",
                )
            return executar(args, *posicionais, **opcoes)

        with patch.object(
            gerente,
            "_executar_autenticado",
            side_effect=falhar_primeiro_rebase,
        ):
            resultado = gerente.enviar_para_github(
                str(self.local),
                "",
                caminho_arquivo_ignore=str(self.ignore),
            )

        self.assertTrue(resultado.ok, resultado.erro)
        self.assertIn(
            [
                "pull", "--no-edit", "--no-rebase", "--autostash",
                "origin", "main",
            ],
            argumentos,
        )

    def test_comandos_git_herdam_editor_e_prompt_desativados(self):
        gerente = self._manager()
        fake = SimpleNamespace(returncode=0, stdout="", stderr="")

        with patch("subprocess.run", return_value=fake) as executar:
            with patch.object(gerente, "_cmd_git", return_value="git"):
                resultado = gerente._executar(
                    ["status"],
                    str(self.local),
                    env={
                        "GIT_EDITOR": "editor-interativo",
                        "GIT_TERMINAL_PROMPT": "1",
                    },
                )

        self.assertTrue(resultado.ok)
        ambiente = executar.call_args.kwargs["env"]
        self.assertEqual(ambiente["GIT_EDITOR"], "true")
        self.assertEqual(ambiente["GIT_SEQUENCE_EDITOR"], "true")
        self.assertEqual(ambiente["GIT_TERMINAL_PROMPT"], "0")

    def test_operacoes_de_rede_habilitam_progresso_com_config_global(self):
        casos = {
            "push": (
                ["-c", "credential.helper=", "push", "origin"],
                ["-c", "credential.helper=", "push", "--progress", "origin"],
            ),
            "pull": (
                ["pull", "origin", "main"],
                ["pull", "--progress", "origin", "main"],
            ),
            "fetch": (
                ["fetch", "origin", "main"],
                ["fetch", "--progress", "origin", "main"],
            ),
            "clone": (
                ["clone", "url", "destino"],
                ["clone", "--progress", "url", "destino"],
            ),
        }

        for comando, (argumentos, esperado) in casos.items():
            with self.subTest(comando=comando):
                self.assertEqual(
                    GerenciadorGit._args_com_progresso(argumentos),
                    esperado,
                )

    def test_execucao_streama_saida_e_libera_lock_se_callback_falhar(self):
        gerente = self._manager()
        eventos = []
        resultado = gerente._executar(
            ["--version"],
            str(self.local),
            callback_progresso=eventos.append,
        )

        self.assertTrue(resultado.ok, resultado.erro)
        self.assertTrue(
            any(
                evento.get("line", "").startswith("git version")
                for evento in eventos
            )
        )

        def callback_com_falha(_evento):
            raise RuntimeError("callback indisponível")

        falha = gerente._executar(
            ["--version"],
            str(self.local),
            callback_progresso=callback_com_falha,
        )
        self.assertFalse(falha.ok)

        recuperado = gerente._executar(["--version"], str(self.local))
        self.assertTrue(recuperado.ok, recuperado.erro)

    def test_lock_em_uso_informa_tempo_da_operacao_atual(self):
        raiz = GerenciadorGit._chave_lock_projeto(str(self.local))
        with GerenciadorGit._locks_projeto_guard:
            trava = GerenciadorGit._locks_projeto.setdefault(
                raiz, threading.Lock()
            )
            self.assertTrue(trava.acquire(blocking=False))
            GerenciadorGit._operacoes_projeto[raiz] = time.monotonic() - 3
        try:
            resultado = self._manager()._executar(
                ["--version"],
                str(self.local),
            )
        finally:
            with GerenciadorGit._locks_projeto_guard:
                GerenciadorGit._operacoes_projeto.pop(raiz, None)
                trava.release()

        self.assertFalse(resultado.ok)
        self.assertRegex(resultado.erro, r"há \d+s")

    def test_interpreta_percentual_real_de_transferencia_git(self):
        self.assertEqual(
            GerenciadorGit._percentual_progresso_git(
                "Receiving objects: 64% (32/50), 1.2 MiB | 2.4 MiB/s"
            ),
            64,
        )
        self.assertIsNone(
            GerenciadorGit._percentual_progresso_git("Total 50 (delta 5)")
        )


class GitPushInterfaceRoutingTests(unittest.TestCase):
    @staticmethod
    def _metodo(nome):
        arquivo = (
            Path(__file__).resolve().parents[1]
            / "_MOTORES_"
            / "GITS"
            / "c__git_ui_projeto"
            / "_projeto.py"
        )
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        classe = next(
            no
            for no in ast.walk(arvore)
            if isinstance(no, ast.ClassDef) and no.name == "GitUIProjeto"
        )
        return next(
            no
            for no in classe.body
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef))
            and no.name == nome
        )

    @staticmethod
    def _chamadas(metodo):
        return [
            no.func.attr
            for no in ast.walk(metodo)
            if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute)
        ]

    def test_popup_oferece_os_dois_lados_e_encaminha_a_escolha(self):
        popup = self._metodo("_tratar_conflito_envio")
        valores = {
            no.value
            for no in ast.walk(popup)
            if isinstance(no, ast.Constant) and isinstance(no.value, str)
        }

        self.assertIn("Manter versão local", valores)
        self.assertIn("Aceitar versão do GitHub", valores)
        self.assertIn("conflito_sincronizacao", valores)
        self.assertIn("_ao_resolver_conflito_envio", self._chamadas(popup))
        self.assertIn(
            "resolver_conflito_push",
            self._chamadas(self._metodo("_ao_resolver_conflito_envio")),
        )

    def test_push_geral_e_seletivo_encaminham_conflito_ao_popup(self):
        for nome in ("_ao_enviar", "_ao_enviar_ate"):
            with self.subTest(botao=nome):
                self.assertIn(
                    "_tratar_conflito_envio",
                    self._chamadas(self._metodo(nome)),
                )


if __name__ == "__main__":
    unittest.main()
