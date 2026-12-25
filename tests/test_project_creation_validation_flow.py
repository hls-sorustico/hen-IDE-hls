import ast
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from COMPARTILHADO_.projeto_arquivos import validar_templates_projeto
from COMPARTILHADO_.projeto_arquivos import nome_diretorio_valido


ROOT = Path(__file__).resolve().parents[1]


def _carregar_funcao(relative_path, nome, namespace):
    arvore = ast.parse(
        (ROOT / relative_path).read_text(encoding="utf-8")
    )
    funcao = next(
        node for node in ast.walk(arvore)
        if isinstance(node, ast.FunctionDef) and node.name == nome
    )
    exec(
        compile(
            ast.Module(body=[funcao], type_ignores=[]),
            relative_path,
            "exec",
        ),
        namespace,
    )
    return namespace[nome]


class _FakeMessageBox:
    Critical = 1
    Ok = 2
    Rejected = 0
    result = Ok
    instances = []

    def __init__(self, icon, title, text, buttons, parent):
        self.icon = icon
        self.title = title
        self.text = text
        self.buttons = buttons
        self.parent = parent
        self.modal = False
        self.default_button = None
        self.executed = False
        self.__class__.instances.append(self)

    def setModal(self, modal):
        self.modal = modal

    def setDefaultButton(self, button):
        self.default_button = button

    def exec(self):
        self.executed = True
        return self.result


class ProjectCreationValidationFlowTests(unittest.TestCase):
    def test_active_creation_description_uses_text_edit(self):
        source = (
            ROOT / "_NUCLEO_/APP/Boas_Vindas/dialogo_novo_projeto.py"
        ).read_text(encoding="utf-8")
        active_panel = source.split("class PainelNovoProjeto(QWidget):", 1)[1]
        self.assertIn("self._campo_descricao_projeto = QTextEdit()", active_panel)
        self.assertIn("campo_descricao.toPlainText()", active_panel)

    def setUp(self):
        _FakeMessageBox.instances = []

    def _picker_method(self, name):
        return _carregar_funcao(
            "_NUCLEO_/APP/Boas_Vindas/janela_picker.py",
            name,
            {"os": os, "_log": Mock()},
        )

    def _panel_validation_method(self):
        return _carregar_funcao(
            "_NUCLEO_/APP/Boas_Vindas/dialogo_novo_projeto.py",
            "validar_dados_criacao",
            {
                "os": os,
                "nome_diretorio_valido": nome_diretorio_valido,
                "validar_templates_projeto": validar_templates_projeto,
                "_DadosCriacaoProjeto": SimpleNamespace,
            },
        )

    def _invalid_panel(self, temporary, popup):
        validar = self._panel_validation_method()

        class Panel:
            _caminho_existia_antes_criacao = False

            def __init__(self):
                self.project = {
                    "directory": "my-project",
                    "project": "My Project",
                    "description": "Keep these values",
                }
                self._campo_diretorio = SimpleNamespace(
                    text=lambda: self.project["directory"]
                )
                self._campo_nome_projeto = SimpleNamespace(
                    text=lambda: self.project["project"]
                )
                self._campo_descricao_projeto = SimpleNamespace(
                    text=lambda: self.project["description"]
                )
                self._destino = temporary
                self._python_selecionado = ""
                self._exigir_python = False
                self._templates_provider = lambda: [{
                    "tipo": "arquivo",
                    "nome": "main",
                    "ext": "py",
                    "conteudo": "",
                }]
                self.create = Mock(return_value=True)

            def definir_config(self, destino, _python, _version):
                self._destino = destino

            def validar_dados_criacao(self):
                return validar(self)

            def _mostrar_erro_criacao(self, message):
                popup(self, message)

            def criar_agora(self, *_args):
                return self.create()

        return Panel()

    def _valid_panel(self, temporary):
        validar = self._panel_validation_method()

        class Panel:
            _caminho_existia_antes_criacao = False

            def __init__(self):
                self._campo_diretorio = SimpleNamespace(
                    text=lambda: "my-project"
                )
                self._campo_nome_projeto = SimpleNamespace(
                    text=lambda: "My Project"
                )
                self._campo_descricao_projeto = SimpleNamespace(
                    text=lambda: "Project description"
                )
                self._destino = temporary
                self._python_selecionado = ""
                self._exigir_python = False
                self._templates_provider = lambda: [{
                    "tipo": "arquivo",
                    "nome": "main",
                    "ext": ".py",
                    "conteudo": "print('ok')",
                }]

            def definir_config(self, destino, python, _version):
                self._destino = destino
                self._python_selecionado = python
                self._exigir_python = bool(python)

            def validar_dados_criacao(self):
                return validar(self)

            def criar_agora(self, recebido):
                self.received = recebido
                return True

        return Panel()

    def test_invalid_template_stops_before_overlay_project_and_venv(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary)
            project_path = destination / "my-project"

            popup = _carregar_funcao(
                "_NUCLEO_/APP/Boas_Vindas/dialogo_novo_projeto.py",
                "_mostrar_popup_erro_criacao",
                {"QMessageBox": _FakeMessageBox},
            )
            _FakeMessageBox.result = _FakeMessageBox.Ok
            panel = self._invalid_panel(temporary, popup)
            original_values = dict(panel.project)
            picker = SimpleNamespace(
                _criacao_validada_pendente=False,
                _campo_pasta=SimpleNamespace(text=lambda: temporary),
                _toggle_venv=SimpleNamespace(isChecked=lambda: False),
                _python_selecionado="",
                _python_versao="",
                _painel_novo=panel,
                _python_eh_da_ide=lambda _python: False,
                _obter_overlay_transicao=Mock(),
                _cancelar_criacao_venv=Mock(),
                _iniciar_criacao_venv=Mock(),
            )

            self._picker_method("_ao_novo_projeto")(picker)

            panel.create.assert_not_called()
            picker._obter_overlay_transicao.assert_not_called()
            picker._iniciar_criacao_venv.assert_not_called()
            self.assertFalse(picker._criacao_validada_pendente)
            self.assertFalse(project_path.exists())
            self.assertEqual(panel.project, original_values)
            popup_box = _FakeMessageBox.instances[-1]
            self.assertTrue(popup_box.modal)
            self.assertEqual(popup_box.default_button, _FakeMessageBox.Ok)

    def test_validated_request_reaches_project_and_venv_start(self):
        with tempfile.TemporaryDirectory() as temporary:
            python_exe = Path(temporary) / "python"
            python_exe.write_text("", encoding="utf-8")
            panel = self._valid_panel(temporary)
            picker = SimpleNamespace(
                _criacao_validada_pendente=False,
                _campo_pasta=SimpleNamespace(text=lambda: temporary),
                _toggle_venv=SimpleNamespace(isChecked=lambda: True),
                _python_selecionado=str(python_exe),
                _python_versao="3.x",
                _painel_novo=panel,
                _python_eh_da_ide=lambda _python: False,
                _obter_overlay_transicao=Mock(),
                _cancelar_criacao_venv=Mock(),
                _iniciar_criacao_venv=Mock(),
                _caminho_criacao_cancelavel="",
                _criou_pasta_nesta_tentativa=False,
            )

            self._picker_method("_ao_novo_projeto")(picker)
            self.assertEqual(panel.received.templates[0]["ext"], ".py")
            self.assertEqual(panel.received.nome_projeto, "My Project")
            self.assertTrue(picker._criacao_validada_pendente)

            self._picker_method("_ao_criar_projeto")(
                picker, "my-project", temporary, str(python_exe)
            )

            picker._iniciar_criacao_venv.assert_called_once()
            self.assertFalse(picker._criacao_validada_pendente)

    def test_unvalidated_signal_is_ignored(self):
        start_venv = Mock()
        picker = SimpleNamespace(
            _criacao_validada_pendente=False,
            _iniciar_criacao_venv=start_venv,
        )

        self._picker_method("_ao_criar_projeto")(
            picker, "my-project", "/tmp", "/usr/bin/python"
        )

        start_venv.assert_not_called()

    def test_venv_outcome_is_handled_only_after_worker_finishes(self):
        class FakeSignal:
            def __init__(self):
                self.callbacks = []

            def connect(self, callback):
                self.callbacks.append(callback)

        class FakeThread:
            def __init__(self, _caminho, _python):
                self.progresso = FakeSignal()
                self.concluido = FakeSignal()
                self.erro = FakeSignal()
                self.cancelado = FakeSignal()
                self.finished = FakeSignal()
                self.started = False

            def start(self):
                self.started = True

        thread = FakeThread("/project", "/python")
        start = _carregar_funcao(
            "_NUCLEO_/APP/Boas_Vindas/janela_picker.py",
            "_iniciar_criacao_venv",
            {"_CriadorVenv": lambda *_args: thread},
        )
        finish_handler = Mock()
        picker = SimpleNamespace(
            _obter_overlay_transicao=Mock(return_value=object()),
            _cancelar_criacao_venv=Mock(),
            _ao_progresso_venv=Mock(),
            _ao_thread_criador_venv_finalizado=finish_handler,
            _thread_criador_venv=None,
        )

        start(picker, "/project", "/python")

        self.assertTrue(thread.started)
        self.assertEqual(thread.finished.callbacks, [finish_handler])
        self.assertEqual(thread.concluido.callbacks, [])
        self.assertEqual(thread.erro.callbacks, [])
        self.assertEqual(thread.cancelado.callbacks, [])

    def test_venv_completion_waits_before_opening_project(self):
        class FakeThread:
            _caminho = "/project"
            _resultado = "concluido"
            _erro = ""

            def __init__(self):
                self.waited = False
                self.deleted = False

            def wait(self):
                self.waited = True
                return True

            def deleteLater(self):
                self.deleted = True

        thread = FakeThread()
        opened = Mock(side_effect=lambda _path: self.assertTrue(thread.waited))
        picker = SimpleNamespace(
            _thread_criador_venv=thread,
            _ao_venv_criado=opened,
            _ao_venv_erro=Mock(),
            _ao_venv_cancelada=Mock(),
        )
        finalizar = self._picker_method(
            "_ao_thread_criador_venv_finalizado"
        )

        finalizar(picker)

        opened.assert_called_once_with("/project")
        self.assertTrue(thread.deleted)
        self.assertIsNone(picker._thread_criador_venv)

    def test_popup_close_results_do_not_resume_creation(self):
        popup = _carregar_funcao(
            "_NUCLEO_/APP/Boas_Vindas/dialogo_novo_projeto.py",
            "_mostrar_popup_erro_criacao",
            {"QMessageBox": _FakeMessageBox},
        )
        for result in (_FakeMessageBox.Ok, _FakeMessageBox.Rejected):
            with tempfile.TemporaryDirectory() as temporary:
                _FakeMessageBox.result = result
                _FakeMessageBox.instances = []

                panel = self._invalid_panel(temporary, popup)
                original_values = dict(panel.project)
                picker = SimpleNamespace(
                    _criacao_validada_pendente=False,
                    _campo_pasta=SimpleNamespace(text=lambda: temporary),
                    _toggle_venv=SimpleNamespace(isChecked=lambda: False),
                    _python_selecionado="",
                    _python_versao="",
                    _painel_novo=panel,
                    _python_eh_da_ide=lambda _python: False,
                    _obter_overlay_transicao=Mock(),
                    _iniciar_criacao_venv=Mock(),
                )

                self._picker_method("_ao_novo_projeto")(picker)

                panel.create.assert_not_called()
                picker._obter_overlay_transicao.assert_not_called()
                picker._iniciar_criacao_venv.assert_not_called()
                self.assertFalse(picker._criacao_validada_pendente)
                self.assertEqual(panel.project, original_values)
                dialog = _FakeMessageBox.instances[0]
                self.assertTrue(dialog.modal)
                self.assertEqual(dialog.default_button, _FakeMessageBox.Ok)
                self.assertTrue(dialog.executed)


if __name__ == "__main__":
    unittest.main()
