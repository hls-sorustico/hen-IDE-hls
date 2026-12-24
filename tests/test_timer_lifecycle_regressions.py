import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


ROOT = Path(__file__).resolve().parents[1]


def _metodo(caminho, classe_nome, metodo_nome, globais=None):
    arvore = ast.parse((ROOT / caminho).read_text(encoding="utf-8"))
    classe = next(
        node for node in arvore.body
        if isinstance(node, ast.ClassDef) and node.name == classe_nome
    )
    metodo = next(
        node for node in classe.body
        if isinstance(node, ast.FunctionDef) and node.name == metodo_nome
    )
    modulo = ast.Module(body=[metodo], type_ignores=[])
    namespace = dict(globais or {})
    exec(
        compile(ast.fix_missing_locations(modulo), caminho, "exec"),
        namespace,
    )
    return namespace[metodo_nome]


class _Signal:
    def __init__(self):
        self.slots = []
        self.disconnect_calls = []

    def connect(self, slot):
        self.slots.append(slot)

    def disconnect(self, slot=None):
        self.disconnect_calls.append(slot)
        if slot is None:
            self.slots.clear()
        else:
            try:
                self.slots.remove(slot)
            except ValueError as exc:
                raise RuntimeError("slot não conectado") from exc

    def emit(self):
        for slot in tuple(self.slots):
            slot()


class _Timer:
    def __init__(self, parent=None):
        self.parent = parent
        self.timeout = _Signal()
        self.stop = Mock()
        self.deleteLater = Mock()
        self.setSingleShot = Mock()
        self.start = Mock()


class EditorTimerLifecycleTests(unittest.TestCase):
    def test_editor_timers_are_parented_to_the_editor(self):
        path = "_MOTORES_/EDITORES/Editor/__init__.py"
        tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
        editor = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "CodeEditor"
        )
        constructors = [
            node for node in ast.walk(editor)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "QTimer"
        ]

        self.assertTrue(constructors)
        self.assertTrue(
            all(
                node.args
                and isinstance(node.args[0], ast.Name)
                and node.args[0].id == "self"
                for node in constructors
            )
        )

    def test_close_stops_and_disconnects_all_editor_timers(self):
        parar = _metodo(
            "_MOTORES_/EDITORES/Editor/__init__.py",
            "CodeEditor",
            "_parar_timers",
        )
        nomes = (
            "_timer_diff_gutter",
            "_timer_scrollbar_fold",
            "_timer_checar_tooltip",
            "_timer_cursor_tag",
            "_timer_cursor_tag_idle",
            "_timer_selecao_tag",
            "_timer_selecao_tag_documento",
            "_timer_lint",
            "_timer_realce",
            "_timer_quick_fix_teclado",
        )
        timers = {nome: _Timer() for nome in nomes}
        sinais = {
            nome: _Signal()
            for nome in (
                "updateRequest",
                "selectionChanged",
                "textChanged",
                "cursorPositionChanged",
                "arquivo_salvo",
            )
        }
        barra = SimpleNamespace(
            valueChanged=_Signal(),
            sliderPressed=_Signal(),
            sliderReleased=_Signal(),
        )
        documento = SimpleNamespace(contentsChange=_Signal())
        timer_pendente = _Timer()
        editor = SimpleNamespace(
            _encerrando=False,
            _timers_adiados={timer_pendente},
            verticalScrollBar=lambda: barra,
            document=lambda: documento,
            _atualizar_linha_cursor_tag=Mock(),
            _marcar_rolagem_cursor_tag=Mock(),
            _iniciar_arrasto_slider_cursor_tag=Mock(),
            _finalizar_arrasto_slider_cursor_tag=Mock(),
            _agendar_sincronizacao_selecao_tag_apos_documento=Mock(),
            _agendar_scrollbar_fold=Mock(),
            _agendar_diff_gutter=Mock(),
            **sinais,
            **timers,
        )

        parar(editor)

        self.assertTrue(editor._encerrando)
        for timer in timers.values():
            timer.stop.assert_called_once_with()
        timer_pendente.stop.assert_called_once_with()
        self.assertEqual(timer_pendente.timeout.disconnect_calls, [None])
        timer_pendente.deleteLater.assert_called_once_with()
        self.assertFalse(editor._timers_adiados)
        self.assertTrue(all(sinal.disconnect_calls for sinal in sinais.values()))
        self.assertTrue(documento.contentsChange.disconnect_calls)

    def test_deferred_callback_is_cancelled_during_close(self):
        agendar = _metodo(
            "_MOTORES_/EDITORES/Editor/__init__.py",
            "CodeEditor",
            "_agendar_callback",
            {"QTimer": _Timer},
        )
        parar = _metodo(
            "_MOTORES_/EDITORES/Editor/__init__.py",
            "CodeEditor",
            "_parar_timers",
        )
        callback = Mock()
        editor = SimpleNamespace(
            _encerrando=False,
            _timers_adiados=set(),
            _finalizar_timer_adiado=Mock(),
            _agendar_scrollbar_fold=Mock(),
            _atualizar_linha_cursor_tag=Mock(),
            _agendar_diff_gutter=Mock(),
            _marcar_rolagem_cursor_tag=Mock(),
            _iniciar_arrasto_slider_cursor_tag=Mock(),
            _finalizar_arrasto_slider_cursor_tag=Mock(),
        )
        timer = agendar(editor, 900, callback)
        timer_pendente = timer
        editor._timer_selecao_tag = _Timer()
        editor._timer_diff_gutter = _Timer()
        editor._timer_scrollbar_fold = _Timer()
        editor._timer_checar_tooltip = _Timer()
        editor._timer_cursor_tag = _Timer()
        editor._timer_cursor_tag_idle = _Timer()
        editor._timer_lint = _Timer()
        editor._timer_realce = _Timer()
        editor._timer_quick_fix_teclado = _Timer()
        editor.updateRequest = _Signal()
        editor.selectionChanged = _Signal()
        editor.textChanged = _Signal()
        editor.cursorPositionChanged = _Signal()
        editor.arquivo_salvo = _Signal()
        editor.document = lambda: SimpleNamespace(contentsChange=_Signal())
        barra = SimpleNamespace(
            valueChanged=_Signal(),
            sliderPressed=_Signal(),
            sliderReleased=_Signal(),
        )
        editor.verticalScrollBar = lambda: barra

        parar(editor)
        timer_pendente.timeout.emit()

        callback.assert_not_called()
        timer_pendente.stop.assert_called_once_with()


class ExplorerAndTerminalTimerLifecycleTests(unittest.TestCase):
    def test_config_explorer_notification_uses_owned_timer(self):
        notificar = _metodo(
            "_MOTORES_/TERMINAIS/configurar_explorer.py",
            "ConfigurarExplorer",
            "_notificar",
        )
        label = SimpleNamespace(setText=Mock(), setStyleSheet=Mock())
        timer = _Timer()
        explorer = SimpleNamespace(
            _lbl_status=label,
            _timer_notificacao=timer,
        )

        notificar(explorer, "Salvo", cor="#98c379", duracao=1200)

        label.setText.assert_called_once_with("Salvo")
        timer.start.assert_called_once_with(1200)

    def test_terminal_close_cancels_pending_callbacks(self):
        cancelar = _metodo(
            "_MOTORES_/TERMINAIS/powershell/session.py",
            "SessionMixin",
            "_cancelar_callbacks_sessao",
        )
        timer = _Timer()
        terminal = SimpleNamespace(
            _sessao_encerrando=False,
            _timers_sessao_adiados={timer},
        )

        cancelar(terminal)

        self.assertTrue(terminal._sessao_encerrando)
        self.assertFalse(terminal._timers_sessao_adiados)
        timer.stop.assert_called_once_with()
        self.assertEqual(timer.timeout.disconnect_calls, [None])
        timer.deleteLater.assert_called_once_with()

    def test_terminal_disconnects_qprocess_slots_before_shutdown(self):
        desconectar = _metodo(
            "_MOTORES_/TERMINAIS/powershell/session.py",
            "SessionMixin",
            "_desconectar_sinais_qprocess",
            {"_qobject_valido": lambda processo: processo is not None},
        )
        nomes = (
            "readyReadStandardOutput",
            "readyReadStandardError",
            "errorOccurred",
            "finished",
            "started",
        )
        processo = SimpleNamespace(
            **{nome: SimpleNamespace(disconnect=Mock()) for nome in nomes}
        )
        callbacks = tuple(Mock() for _ in nomes)
        terminal = SimpleNamespace(
            _ler_saida=callbacks[0],
            _ler_erro=callbacks[1],
            _qprocess_com_erro=callbacks[2],
            _qprocess_finalizado=callbacks[3],
            _ao_qprocess_fallback_iniciado=callbacks[4],
            _qprocess_sinais_ativos=processo,
        )

        desconectar(terminal, processo)

        for nome, callback in zip(nomes, callbacks):
            getattr(processo, nome).disconnect.assert_called_once_with(callback)
        self.assertIsNone(terminal._qprocess_sinais_ativos)


if __name__ == "__main__":
    unittest.main()
