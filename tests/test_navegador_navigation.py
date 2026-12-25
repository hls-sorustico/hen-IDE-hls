import importlib.util
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import urlsplit


class _BoundSignal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in tuple(self.slots):
            slot(*args)


class _Signal:
    def __init__(self, *_args):
        self.name = ""

    def __set_name__(self, _owner, name):
        self.name = f"_signal_{name}"

    def __get__(self, instance, _owner):
        if instance is None:
            return self
        return instance.__dict__.setdefault(self.name, _BoundSignal())


class _FakeUrl:
    def __init__(self, value):
        self.value = str(value)

    def toString(self):
        return self.value

    def scheme(self):
        return urlsplit(self.value).scheme

    def isValid(self):
        return bool(self.value)


class _FakeWebEnginePage:
    def __init__(self, *_args):
        self.urlChanged = _BoundSignal()
        self.titleChanged = _BoundSignal()
        self.loadFinished = _BoundSignal()


class _FakeWidget:
    def __init__(self, *_args):
        pass


class _FakeWebEngineView(_FakeWidget):
    def __init__(self, *_args):
        super().__init__()
        self._page = _FakeWebEnginePage()
        self._url = _FakeUrl("about:blank")
        self.focused = False
        self.loaded = []

    def setPage(self, page):
        self._page = page

    def page(self):
        return self._page

    def setUrl(self, url):
        self._url = url
        self.loaded.append(url.toString())

    def url(self):
        return self._url

    def setFocus(self):
        self.focused = True


class _FakeTimer:
    callbacks = []

    @classmethod
    def singleShot(cls, _delay, callback):
        cls.callbacks.append(callback)

    @classmethod
    def run_pending(cls):
        callbacks = list(cls.callbacks)
        cls.callbacks.clear()
        for callback in callbacks:
            callback()


def _carregar_painel_sem_qt():
    class _WidgetType(_FakeWidget):
        pass

    class _FakeQSizePolicy:
        class Policy:
            Expanding = 1
            Fixed = 2

    class _FakeQt:
        WidgetWithChildrenShortcut = 1

    qt_core = ModuleType("PySide6.QtCore")
    qt_core.QSize = type("QSize", (), {})
    qt_core.Qt = _FakeQt
    qt_core.QUrl = _FakeUrl
    qt_core.QSettings = _WidgetType
    qt_core.QSignalBlocker = _WidgetType
    qt_core.QTimer = _FakeTimer
    qt_core.Signal = _Signal

    qt_gui = ModuleType("PySide6.QtGui")
    qt_gui.QKeySequence = _WidgetType
    qt_gui.QShortcut = _WidgetType

    qt_widgets = ModuleType("PySide6.QtWidgets")
    for name in (
        "QApplication",
        "QLabel",
        "QHBoxLayout",
        "QLineEdit",
        "QTabWidget",
        "QToolButton",
        "QVBoxLayout",
        "QWidget",
    ):
        setattr(qt_widgets, name, _WidgetType)
    qt_widgets.QSizePolicy = _FakeQSizePolicy

    qt_webengine_core = ModuleType("PySide6.QtWebEngineCore")
    qt_webengine_core.QWebEnginePage = _FakeWebEnginePage
    qt_webengine_core.QWebEngineProfile = _WidgetType

    qt_webengine_widgets = ModuleType("PySide6.QtWebEngineWidgets")
    qt_webengine_widgets.QWebEngineView = _FakeWebEngineView

    pyside = ModuleType("PySide6")
    pyside.__path__ = []
    shiboken = ModuleType("shiboken6")
    shiboken.isValid = lambda _value: True

    modules = {
        "PySide6": pyside,
        "PySide6.QtCore": qt_core,
        "PySide6.QtGui": qt_gui,
        "PySide6.QtWidgets": qt_widgets,
        "PySide6.QtWebEngineCore": qt_webengine_core,
        "PySide6.QtWebEngineWidgets": qt_webengine_widgets,
        "shiboken6": shiboken,
    }
    module_name = "_hen_test_navegador_painel"
    path = (
        Path(__file__).resolve().parents[1]
        / "_MOTORES_"
        / "NAVEGADOR"
        / "painel_navegador.py"
    )
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
        finally:
            sys.modules.pop(module_name, None)
    return module


class _FakeTabs:
    def __init__(self, views):
        self.views = list(views)
        self.current_index = len(self.views) - 1

    def count(self):
        return len(self.views)

    def widget(self, index):
        return self.views[index]

    def currentWidget(self):
        return self.views[self.current_index]

    def currentIndex(self):
        return self.current_index

    def addTab(self, view, _title):
        self.views.append(view)
        self.current_index = len(self.views) - 1
        return self.current_index

    def setCurrentIndex(self, index):
        self.current_index = index

    def indexOf(self, view):
        try:
            return self.views.index(view)
        except ValueError:
            return -1


class _FakeAddress:
    def __init__(self, value):
        self.value = value
        self.focused = False
        self.selected = False

    def text(self):
        return self.value

    def setFocus(self):
        self.focused = True

    def selectAll(self):
        self.selected = True


class _FakeStatus:
    def __init__(self):
        self.message = ""

    def setText(self, message):
        self.message = message

    def clear(self):
        self.message = ""


class NavegadorNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel_module = _carregar_painel_sem_qt()

    def _painel_base(self):
        painel = object.__new__(self.panel_module.PainelNavegador)
        painel._webengine_ready = True
        painel._encerrado = False
        painel._navegacao_aba_criada_em_processamento = False
        painel._fechamentos_agendados = set()
        painel._urls_navegacao_pendentes = []
        painel._buscador_padrao = "Google"
        painel._status = _FakeStatus()
        painel._storage = SimpleNamespace()
        return painel

    def test_create_window_routes_target_blank_or_ctrl_click_to_tab_factory(self):
        painel = self._painel_base()
        page_nova = object()
        painel._criar_aba_de_janela = Mock(return_value=page_nova)
        pagina_origem = self.panel_module.NavegadorPage(
            object(), object(), painel
        )

        resultado = pagina_origem.createWindow("WebBrowserTab")

        self.assertIs(resultado, page_nova)
        painel._criar_aba_de_janela.assert_called_once_with(
            pagina_origem, "WebBrowserTab"
        )

    def test_create_window_creates_focused_tab_in_same_privacy_profile(self):
        painel = self._painel_base()
        view_nova = _FakeWebEngineView()
        view_nova._hen_private = True
        pagina_nova = view_nova.page()
        painel._nova_aba_web = Mock(return_value=view_nova)
        pagina_origem = SimpleNamespace(
            _hen_view=SimpleNamespace(_hen_private=True)
        )

        resultado = self.panel_module.PainelNavegador._criar_aba_de_janela(
            painel, pagina_origem, object()
        )

        self.assertIs(resultado, pagina_nova)
        self.assertTrue(view_nova.focused)
        painel._nova_aba_web.assert_called_once_with(
            anonima=True,
            mostrar_pagina_inicial=False,
            criada_por_link=True,
        )

    def test_created_link_to_local_origin_reuses_existing_tab(self):
        _FakeTimer.callbacks.clear()
        painel = self._painel_base()
        existente = _FakeWebEngineView()
        existente._hen_private = False
        existente._hen_local_dev_origin = "http://127.0.0.1:8000"
        existente._hen_local_dev_target = "http://127.0.0.1:8000/old"
        existente._url = _FakeUrl("http://127.0.0.1:8000/old")
        nova = _FakeWebEngineView()
        nova._hen_private = False
        painel._abas = _FakeTabs([existente, nova])
        painel._fechar_aba = Mock()

        pagina = self.panel_module.NavegadorPage(object(), nova, painel)
        pagina._hen_aba_criada_por_link = True
        aceitou = pagina.acceptNavigationRequest(
            _FakeUrl("http://localhost:8000/new"), object(), True
        )

        self.assertFalse(aceitou)
        self.assertEqual(nova.loaded, [])
        self.assertEqual(
            existente.loaded,
            ["http://127.0.0.1:8000/new"],
        )
        self.assertTrue(existente.focused)
        painel._fechar_aba.assert_not_called()
        _FakeTimer.run_pending()
        painel._fechar_aba.assert_called_once_with(1)

    def test_https_local_link_does_not_reuse_http_origin_tab(self):
        painel = self._painel_base()
        existente = _FakeWebEngineView()
        existente._hen_private = False
        existente._hen_local_dev_origin = "http://127.0.0.1:8000"
        existente._url = _FakeUrl("http://127.0.0.1:8000/")
        nova = _FakeWebEngineView()
        nova._hen_private = False
        painel._abas = _FakeTabs([existente, nova])
        painel._fechar_aba = Mock()

        pagina = self.panel_module.NavegadorPage(object(), nova, painel)
        pagina._hen_aba_criada_por_link = True
        aceitou = pagina.acceptNavigationRequest(
            _FakeUrl("https://localhost:8000/secure"), object(), True
        )

        self.assertTrue(aceitou)
        self.assertEqual(painel._abas.currentIndex(), 1)
        self.assertEqual(
            nova._hen_local_dev_origin,
            "https://127.0.0.1:8000",
        )
        painel._fechar_aba.assert_not_called()

    def test_new_tab_paste_and_enter_loads_the_active_webview(self):
        painel = self._painel_base()
        atual = _FakeWebEngineView()
        nova = _FakeWebEngineView()
        painel._abas = _FakeTabs([atual])
        painel._nova_aba_web = Mock(
            side_effect=lambda **_kwargs: (
                painel._abas.addTab(nova, "Nova aba"),
                nova,
            )[1]
        )
        painel._endereco = _FakeAddress("https://example.com/path")
        painel._focar_omnibox = Mock()

        self.panel_module.PainelNavegador.executar_acao(painel, "nova_aba")
        self.panel_module.PainelNavegador._navegar_endereco_digitado(painel)

        self.assertEqual(nova.loaded, ["https://example.com/path"])
        self.assertTrue(nova.focused)
        painel._focar_omnibox.assert_called_once_with()

    def test_address_submitted_during_initialization_is_replayed_after_ready(self):
        painel = self._painel_base()
        painel._webengine_ready = False
        nova = _FakeWebEngineView()
        painel._abas = _FakeTabs([])
        painel._nova_aba_web = Mock(return_value=nova)

        self.assertIsNone(
            self.panel_module.PainelNavegador.abrir_url(
                painel, "https://example.com", nova_aba=True
            )
        )
        self.assertEqual(
            painel._urls_navegacao_pendentes,
            [("https://example.com", True)],
        )

        painel._webengine_ready = True
        self.panel_module.PainelNavegador._processar_navegacoes_pendentes(
            painel
        )

        self.assertEqual(nova.loaded, ["https://example.com"])
        self.assertEqual(painel._urls_navegacao_pendentes, [])
        painel._nova_aba_web.assert_called_once_with()

    def test_malformed_http_input_returns_safe_status_without_logging_url(self):
        painel = self._painel_base()

        resultado = self.panel_module.PainelNavegador.abrir_url(
            painel, "https://[invalid"
        )

        self.assertEqual(resultado.capability, "abrir_url")
        self.assertIn("inválido", painel._status.message)
        self.assertNotIn("[invalid", painel._status.message)


if __name__ == "__main__":
    unittest.main()
