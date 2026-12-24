#ao; test_navegador_host_adapter.py
#: ─────────────────/───────────────────────
#: hen-IDE feita por Brasileiros 
#: para Brasileiros!
#: ───────────────────────/─────────────────

import json
import unittest
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch
from urllib.request import urlopen

from _NUCLEO_.APP.navegador_host_adapter import LegacyMainWindowNavegadorHost
from _NUCLEO_.contratos import CapabilityUnavailable


class _Loader:
    def __init__(self, active=True, module=None, error=None):
        self.active = active
        self.module = module
        self.error = error
        self.imports = []

    def motor_ativo(self, name):
        return name == "NAVEGADOR" and self.active

    def carregar_modulo(self, name, submodule):
        self.imports.append((name, submodule))
        if self.error:
            raise self.error
        return self.module


class _Signal:
    def __init__(self):
        self.callbacks = []

    def connect(self, callback):
        self.callbacks.append(callback)

    def emit(self, value=None):
        for callback in tuple(self.callbacks):
            callback() if value is None else callback(value)


class _Panel:
    def __init__(self, **kwargs):
        self.destroyed = SimpleNamespace(connect=lambda _callback: None)
        self.opened = []
        self.object_name = ""
        self.initial_url = kwargs.get("initial_url", "")
        self.current_url = self.initial_url
        self.local_dev_updates = []
        self.contexto_ia_solicitado = _Signal()
        self.context_requests = 0
        self.context_results = []

    def setObjectName(self, value):
        self.object_name = value

    def objectName(self):
        return self.object_name

    def abrir_url(self, url, nova_aba=False):
        self.opened.append((url, nova_aba))
        self.current_url = url
        return None

    def abrir_url_local_dev(self, url):
        if self.current_url != url:
            self.local_dev_updates.append(url)
            self.current_url = url
        return None

    def url_atual(self):
        return self.current_url

    def focar_pagina_ativa(self):
        pass

    def view_atual(self):
        return None

    def favorito_atual(self):
        return False

    def executar_acao(self, _acao):
        pass

    def obter_favoritos(self):
        return []

    def solicitar_contexto_ia(self):
        self.context_requests += 1
        return None

    def finalizar_contexto_ia(self, result):
        self.context_results.append(result)


class _Tabs:
    def __init__(self):
        self.panels = []
        self.active = None
        self.aba_fechada = SimpleNamespace(
            connect=lambda _callback: None
        )

    def abrir_aba_navegador(self, panel):
        if panel not in self.panels:
            self.panels.append(panel)
        self.active = panel

    def abrir_aba_navegador_em_segundo_plano(self, panel):
        if panel not in self.panels:
            self.panels.append(panel)
        return self.panels.index(panel)

    def currentWidget(self):
        return self.active


class _BarraCentral:
    def __init__(self):
        self.modo_atual = "arquivo"
        self.hidden = False

    def hide(self):
        self.hidden = True

    def show(self):
        self.hidden = False


class _TerminalPanel:
    def __init__(self, navegador):
        self.navegador = navegador
        self.secao_atual = "devtools"
        self.pages = []
        self.atualizacoes_favoritos = 0

    def selecionar_secao(self, secao):
        self.secao_atual = secao

    def vincular_pagina(self, view):
        self.pages.append(view)

    def atualizar_favoritos(self):
        self.atualizacoes_favoritos += 1

    def focar_favoritos(self):
        self.secao_atual = "favoritos"


class _TerminalTabs:
    def __init__(self):
        self.panel = None
        self.open_calls = []
        self.visible = False
        self.tabs = [object()]
        self.current_index = 0

    def abrir_aba_navegador(self, navegador, *, secao="devtools"):
        if self.panel is None:
            self.panel = _TerminalPanel(navegador)
            self.tabs.append(self.panel)
        self.current_index = self.tabs.index(self.panel)
        self.panel.selecionar_secao(secao)
        self.open_calls.append(secao)
        return self.panel

    def fechar_aba_navegador(self):
        self.panel = None

    def show(self):
        self.visible = True

    def isVisible(self):
        return self.visible

    def currentWidget(self):
        return self.tabs[self.current_index]

    def currentIndex(self):
        return self.current_index

    def setCurrentIndex(self, indice):
        self.current_index = indice

    def count(self):
        return len(self.tabs)


class NavegadorHostAdapterTests(unittest.TestCase):
    def setUp(self):
        configuracoes = ModuleType("CONFIGURA_.gerenciador_configurar")
        self.preferencias = {
            "usar_interno": True,
            "abrir_localhost_auto": True,
            "abrir_links_terminal_interno": True,
            "buscador_padrao": "Google",
        }

        def obter(secao, chave, padrao):
            return self.preferencias.get(chave, padrao)

        def atualizar_preferencia(secao, chave, valor):
            self.preferencias[chave] = valor
            return True

        self.configuracao = SimpleNamespace(
            obter=obter,
            atualizar_preferencia=atualizar_preferencia,
        )
        configuracoes.config_global = lambda: self.configuracao
        self._configuracoes_patch = patch.dict(sys.modules, {
            "CONFIGURA_.gerenciador_configurar": configuracoes,
        })
        self._configuracoes_patch.start()
        self.addCleanup(self._configuracoes_patch.stop)

    def _window(self, loader):
        status = []
        tabs = _Tabs()
        terminal_tabs = _TerminalTabs()
        window = SimpleNamespace(
            _motor_loader=loader,
            tabs=tabs,
            terminal_tabs=terminal_tabs,
            _barra_central=_BarraCentral(),
            statusBar=lambda: SimpleNamespace(
                showMessage=lambda message, timeout: status.append((message, timeout))
            ),
        )
        return window, tabs, terminal_tabs, status

    def test_browser_preferences_are_read_and_written_through_core_config(self):
        window, _, _, _ = self._window(_Loader())
        host = LegacyMainWindowNavegadorHost(window)

        self.assertEqual(
            host.obter_preferencias_navegador(),
            {
                "usar_interno": True,
                "abrir_localhost_auto": True,
                "abrir_links_terminal_interno": True,
                "buscador_padrao": "Google",
            },
        )
        self.assertIsNone(
            host.definir_preferencia_navegador(
                "abrir_localhost_auto", False
            )
        )
        self.assertIsNone(
            host.definir_preferencia_navegador(
                "buscador_padrao", "Brave"
            )
        )
        self.assertEqual(self.preferencias["abrir_localhost_auto"], False)
        self.assertEqual(self.preferencias["buscador_padrao"], "Brave")

    def test_browser_preference_write_rejects_unknown_key_or_invalid_value(self):
        window, _, _, _ = self._window(_Loader())
        host = LegacyMainWindowNavegadorHost(window)

        for chave, valor in (
            ("abrir_localhost_auto", "false"),
            ("buscador_padrao", "Unknown"),
            ("secret", True),
        ):
            with self.subTest(chave=chave, valor=valor):
                resultado = host.definir_preferencia_navegador(chave, valor)
                self.assertIsInstance(resultado, CapabilityUnavailable)

    def test_disabled_motor_returns_capability_without_importing(self):
        loader = _Loader(active=False)
        window, _, _, _ = self._window(loader)

        result = LegacyMainWindowNavegadorHost(window).abrir_url(
            "https://example.com"
        )

        self.assertIsInstance(result, CapabilityUnavailable)
        self.assertEqual(loader.imports, [])

    def test_open_url_lazily_loads_and_reuses_embedded_panel(self):
        loader = _Loader(
            module=SimpleNamespace(PainelNavegador=_Panel)
        )
        window, tabs, terminal_tabs, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)

        self.assertIsNone(host.abrir_url("example.com"))
        self.assertIsNone(host.abrir_url("https://example.org", nova_aba=True))

        self.assertEqual(loader.imports, [("NAVEGADOR", "painel_navegador")])
        self.assertEqual(len(tabs.panels), 1)
        self.assertIs(tabs.currentWidget(), tabs.panels[0])
        self.assertTrue(window._barra_central.hidden)
        self.assertEqual(tabs.panels[0].initial_url, "https://example.com")
        self.assertIsNone(terminal_tabs.panel)
        self.assertEqual(terminal_tabs.open_calls, [])
        self.assertFalse(terminal_tabs.visible)
        self.assertEqual(
            tabs.panels[0].opened,
            [("https://example.org", True)],
        )

    def test_url_requested_during_engine_startup_is_queued_not_lost(self):
        window, _, _, _ = self._window(_Loader())
        host = LegacyMainWindowNavegadorHost(window)
        panel = _Panel()
        panel._webengine_ready = False
        host._painel = panel

        resultado = host._abrir_url_imediato(
            "https://example.com/new-tab", nova_aba=True
        )

        self.assertIsNone(resultado)
        self.assertEqual(
            panel.opened,
            [("https://example.com/new-tab", True)],
        )
        self.assertEqual(panel.initial_url, "")

    def test_local_html_preview_uses_loopback_server_and_reuses_it_per_folder(self):
        loader = _Loader()
        window, _, _, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)
        self.addCleanup(host.encerrar_preview_html)
        opened_urls = []
        host.abrir_url = lambda url, nova_aba=False: opened_urls.append(url)

        with TemporaryDirectory() as temporary:
            page_one = Path(temporary) / "one.html"
            page_two = Path(temporary) / "two.html"
            page_one.write_text("<h1>One</h1>", encoding="utf-8")
            page_two.write_text("<h1>Two</h1>", encoding="utf-8")

            self.assertIsNone(host.abrir_arquivo_html(str(page_one)))
            server = host._html_preview_server
            self.assertIsNone(host.abrir_arquivo_html(str(page_two)))

            self.assertIs(host._html_preview_server, server)
            self.assertEqual(len(opened_urls), 2)
            self.assertTrue(all(url.startswith("http://127.0.0.1:") for url in opened_urls))
            with urlopen(opened_urls[1], timeout=2) as response:
                self.assertEqual(response.read(), b"<h1>Two</h1>")

            self.assertIsNone(host.encerrar_preview_html())
            self.assertIsNone(host._html_preview_server)

    def test_shortcut_first_open_is_scheduled_after_the_ui_can_paint(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, tabs, _, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)
        callbacks = []
        py_side = ModuleType("PySide6")
        py_side.__path__ = []
        qt_core = ModuleType("PySide6.QtCore")
        qt_core.QCoreApplication = SimpleNamespace(
            instance=lambda: object()
        )
        qt_core.QTimer = SimpleNamespace(
            singleShot=lambda _delay, callback: callbacks.append(callback)
        )

        with patch.dict(sys.modules, {
            "PySide6": py_side,
            "PySide6.QtCore": qt_core,
        }):
            self.assertIsNone(host.abrir_ou_focar())
            self.assertEqual(loader.imports, [])
            self.assertEqual(len(callbacks), 1)

            callbacks.pop()()

        self.assertEqual(loader.imports, [("NAVEGADOR", "painel_navegador")])
        self.assertEqual(len(tabs.panels), 1)

    def test_first_webengine_initialization_is_scheduled_after_panel_is_hosted(self):
        window, _, _, _ = self._window(_Loader())
        host = LegacyMainWindowNavegadorHost(window)
        focos = []
        painel = SimpleNamespace(
            _webengine_ready=False,
            webengine_pronto=_Signal(),
            _endereco=SimpleNamespace(
                setFocus=lambda: focos.append("focus"),
                selectAll=lambda: focos.append("select"),
            ),
        )
        painel.inicializar_webengine = lambda: (
            setattr(painel, "_webengine_ready", True),
            painel.webengine_pronto.emit(),
        )
        host._painel = painel
        callbacks = []
        py_side = ModuleType("PySide6")
        py_side.__path__ = []
        qt_core = ModuleType("PySide6.QtCore")
        qt_core.QTimer = SimpleNamespace(
            singleShot=lambda delay, callback: callbacks.append((delay, callback))
        )

        with patch.dict(sys.modules, {
            "PySide6": py_side,
            "PySide6.QtCore": qt_core,
        }):
            host._agendar_inicializacao_webengine(
                painel, focar_omnibox=True
            )
            self.assertFalse(painel._webengine_ready)
            self.assertEqual(focos, [])
            self.assertEqual(callbacks[0][0], 180)
            callbacks[0][1]()

        self.assertTrue(painel._webengine_ready)
        self.assertEqual(focos, ["focus", "select"])

    def test_missing_webengine_returns_capability_and_status_message(self):
        loader = _Loader(
            error=ModuleNotFoundError("No module named 'PySide6.QtWebEngine'")
        )
        window, _, _, status = self._window(loader)

        result = LegacyMainWindowNavegadorHost(window).abrir_url(
            "https://example.com"
        )

        self.assertIsInstance(result, CapabilityUnavailable)
        self.assertIn("não pôde ser aberto", result.message)
        self.assertTrue(status)

    def test_page_context_capture_is_requested_only_after_panel_is_open(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, _, _, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)

        self.assertIsInstance(
            host.solicitar_contexto_pagina_ia(),
            CapabilityUnavailable,
        )
        host.abrir_url("https://example.com")
        self.assertIsNone(host.solicitar_contexto_pagina_ia())
        self.assertEqual(host._painel.context_requests, 1)

    def test_context_capture_is_validated_and_attached_to_next_ia_message(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, _, _, _ = self._window(loader)
        anexar = Mock(return_value=None)
        window._intelligence_host = SimpleNamespace(
            anexar_contexto_chat=anexar
        )
        host = LegacyMainWindowNavegadorHost(window)
        host.abrir_url("https://example.com")

        host._painel.contexto_ia_solicitado.emit({
            "url": "https://example.com",
            "titulo": "Example",
            "texto_visivel": "Conteúdo visível",
            "html_resumido": "<main>Conteúdo visível</main>",
            "console": "warning: example",
        })

        anexar.assert_called_once()
        args, kwargs = anexar.call_args
        self.assertEqual(args[:2], ("pagina_web", "Example"))
        self.assertTrue(kwargs["focar_input"])
        self.assertEqual(
            json.loads(kwargs["conteudo"])["texto_visivel"],
            "Conteúdo visível",
        )
        self.assertEqual(host._painel.context_results, [None])

    def test_invalid_page_context_is_not_forwarded_to_ia(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, _, _, _ = self._window(loader)
        anexar = Mock(return_value=None)
        window._intelligence_host = SimpleNamespace(
            anexar_contexto_chat=anexar
        )
        host = LegacyMainWindowNavegadorHost(window)
        host.abrir_url("https://example.com")

        host._painel.contexto_ia_solicitado.emit({
            "url": "file:///tmp/page.html",
            "titulo": "Example",
            "texto_visivel": "Conteúdo",
            "html_resumido": "",
            "console": "",
        })

        anexar.assert_not_called()
        self.assertIsInstance(host._painel.context_results[0], CapabilityUnavailable)

    def test_unavailable_ia_is_reported_without_breaking_browser(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, _, _, _ = self._window(loader)
        window._intelligence_host = SimpleNamespace(
            anexar_contexto_chat=Mock(
                return_value=CapabilityUnavailable(
                    "anexar_contexto_chat", "IA indisponível."
                )
            )
        )
        host = LegacyMainWindowNavegadorHost(window)
        host.abrir_url("https://example.com")

        host._painel.contexto_ia_solicitado.emit({
            "url": "https://example.com",
            "titulo": "Example",
            "texto_visivel": "Conteúdo",
            "html_resumido": "",
            "console": "",
        })

        self.assertIsInstance(host._painel.context_results[0], CapabilityUnavailable)
        self.assertIn("IA indisponível", host._painel.context_results[0].message)

    def test_browser_tab_hides_and_restores_the_ide_search_bar(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, tabs, _, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)
        host.abrir_url("https://example.com")

        self.assertTrue(window._barra_central.hidden)

        tabs.active = object()
        host.sincronizar_aba_ativa()
        self.assertFalse(window._barra_central.hidden)

    def test_double_slash_term_uses_saved_search_provider(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, tabs, _, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)
        configuracoes = ModuleType("CONFIGURA_.gerenciador_configurar")
        configuracoes.config_global = lambda: SimpleNamespace(
            obter=lambda secao, chave, padrao: "Brave"
        )

        with patch.dict(sys.modules, {
            "CONFIGURA_.gerenciador_configurar": configuracoes,
        }):
            self.assertIsNone(host.abrir_url("//python pyqt6"))

        self.assertEqual(
            tabs.panels[0].opened,
            [],
        )
        self.assertEqual(
            tabs.panels[0].initial_url,
            "https://search.brave.com/search?q=python+pyqt6",
        )

    def test_external_url_rejects_non_http_address(self):
        window, _, _, status = self._window(_Loader())
        host = LegacyMainWindowNavegadorHost(window)

        result = host.abrir_url_externo("file:///tmp/page.html")

        self.assertIsInstance(result, CapabilityUnavailable)
        self.assertEqual(status[-1][0], result.message)

    def test_external_url_reports_system_open_failure(self):
        window, _, _, status = self._window(_Loader())
        host = LegacyMainWindowNavegadorHost(window)
        py_side = ModuleType("PySide6")
        py_side.__path__ = []
        qt_core = ModuleType("PySide6.QtCore")
        qt_core.QUrl = lambda value: value
        qt_gui = ModuleType("PySide6.QtGui")
        qt_gui.QDesktopServices = SimpleNamespace(
            openUrl=lambda _url: False
        )

        with patch.dict(sys.modules, {
            "PySide6": py_side,
            "PySide6.QtCore": qt_core,
            "PySide6.QtGui": qt_gui,
        }):
            result = host.abrir_url_externo("https://example.com")

        self.assertIsInstance(result, CapabilityUnavailable)
        self.assertIn("não conseguiu", result.message)
        self.assertEqual(status[-1][0], result.message)

    def test_external_url_opens_system_browser(self):
        window, _, _, _ = self._window(_Loader())
        host = LegacyMainWindowNavegadorHost(window)
        opened_urls = []
        py_side = ModuleType("PySide6")
        py_side.__path__ = []
        qt_core = ModuleType("PySide6.QtCore")
        qt_core.QUrl = lambda value: value
        qt_gui = ModuleType("PySide6.QtGui")
        qt_gui.QDesktopServices = SimpleNamespace(
            openUrl=lambda url: opened_urls.append(url) or True
        )

        with patch.dict(sys.modules, {
            "PySide6": py_side,
            "PySide6.QtCore": qt_core,
            "PySide6.QtGui": qt_gui,
        }):
            result = host.abrir_url_externo("https://example.com")

        self.assertIsNone(result)
        self.assertEqual(opened_urls, ["https://example.com"])

    def test_local_dev_urls_reuse_background_panel_and_origin(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, tabs, terminal_tabs, _ = self._window(loader)
        active = object()
        tabs.active = active
        host = LegacyMainWindowNavegadorHost(window)

        self.assertIsNone(
            host.abrir_url_local_dev("http://0.0.0.0:8000/")
        )
        self.assertIsNone(
            host.abrir_url_local_dev("http://localhost:8000/docs")
        )

        self.assertIs(tabs.active, active)
        self.assertEqual(len(tabs.panels), 1)
        self.assertEqual(
            tabs.panels[0].local_dev_updates,
            ["http://127.0.0.1:8000/docs"],
        )
        self.assertEqual(terminal_tabs.open_calls, [])

    def test_local_dev_does_not_open_external_browser_when_unavailable(self):
        loader = _Loader(active=False)
        window, _, _, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)

        result = host.abrir_url_local_dev("http://localhost:8000")

        self.assertIsInstance(result, CapabilityUnavailable)
        self.assertEqual(loader.imports, [])

    def test_terminal_link_falls_back_to_external_when_webengine_is_missing(self):
        loader = _Loader(
            error=ModuleNotFoundError(
                "No module named 'PySide6.QtWebEngineCore'",
                name="PySide6.QtWebEngineCore",
            )
        )
        window, _, _, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)
        opened_urls = []
        py_side = ModuleType("PySide6")
        py_side.__path__ = []
        qt_core = ModuleType("PySide6.QtCore")
        qt_core.QUrl = lambda value: value
        qt_gui = ModuleType("PySide6.QtGui")
        qt_gui.QDesktopServices = SimpleNamespace(
            openUrl=lambda url: opened_urls.append(url) or True
        )

        with patch.dict(sys.modules, {
            "PySide6": py_side,
            "PySide6.QtCore": qt_core,
            "PySide6.QtGui": qt_gui,
        }):
            result = host.abrir_url_de_terminal("https://example.com")

        self.assertIsNone(result)
        self.assertEqual(opened_urls, ["https://example.com"])

    def test_terminal_link_opens_in_internal_browser_when_available(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, tabs, terminal_tabs, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)

        self.assertIsNone(
            host.abrir_url_de_terminal("https://example.com/docs")
        )

        self.assertEqual(
            tabs.panels[0].opened,
            [("https://example.com/docs", False)],
        )
        self.assertEqual(terminal_tabs.open_calls, [])
        self.assertFalse(terminal_tabs.visible)

    def test_lower_browser_tools_open_only_explicitly_and_keep_their_state(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, _, terminal_tabs, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)
        host.abrir_url("https://example.com")

        self.assertIsNone(terminal_tabs.panel)
        host.alternar_devtools(True)
        self.assertEqual(terminal_tabs.open_calls, ["devtools"])
        self.assertTrue(terminal_tabs.visible)

        host.abrir_url("https://example.org")

        self.assertEqual(terminal_tabs.open_calls, ["devtools"])
        self.assertTrue(terminal_tabs.visible)
        self.assertEqual(terminal_tabs.panel.secao_atual, "devtools")

    def test_browser_toolbar_action_toggles_the_browser_tools_tab_via_host(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, _, terminal_tabs, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)
        host.abrir_url("https://example.com")

        self.assertIsNone(host.alternar_terminal_navegador())
        self.assertIs(terminal_tabs.currentWidget(), terminal_tabs.panel)
        self.assertEqual(terminal_tabs.panel.secao_atual, "devtools")

        self.assertIsNone(host.alternar_terminal_navegador())
        self.assertIsNot(terminal_tabs.currentWidget(), terminal_tabs.panel)

    def test_saved_favorites_refresh_the_lower_navigator_panel(self):
        loader = _Loader(module=SimpleNamespace(PainelNavegador=_Panel))
        window, _, terminal_tabs, _ = self._window(loader)
        host = LegacyMainWindowNavegadorHost(window)
        host.abrir_url("https://example.com")

        host.atualizar_favoritos(focar=True)

        self.assertEqual(terminal_tabs.panel.secao_atual, "favoritos")
        self.assertGreaterEqual(
            terminal_tabs.panel.atualizacoes_favoritos, 1
        )
        self.assertTrue(terminal_tabs.visible)

    def test_browser_panel_has_its_own_expandable_address_input(self):
        source = (
            Path(__file__).resolve().parents[1]
            / "_MOTORES_"
            / "NAVEGADOR"
            / "painel_navegador.py"
        ).read_text(encoding="utf-8")

        self.assertIn("QLineEdit", source)
        self.assertIn("QSizePolicy.Policy.Expanding", source)
        self.assertIn("navegador_endereco", source)

    def test_browser_ia_action_uses_the_shared_robot_icon(self):
        source = (
            Path(__file__).resolve().parents[1]
            / "_MOTORES_"
            / "NAVEGADOR"
            / "painel_navegador.py"
        ).read_text(encoding="utf-8")

        self.assertIn("icone_tema(icone)", source)
        self.assertIn('"enviar_ia": "mdi.robot-outline"', source)
        for icon_name in (
            "mdi.arrow-left",
            "mdi.arrow-right",
            "mdi.refresh",
            "mdi.home-outline",
            "mdi.console-line",
        ):
            self.assertIn(icon_name, source)

    def test_terminal_navigator_panel_contains_devtools_favorites_and_settings(self):
        source = (
            Path(__file__).resolve().parents[1]
            / "_MOTORES_"
            / "NAVEGADOR"
            / "terminal_navegador.py"
        ).read_text(encoding="utf-8")

        self.assertIn("class TerminalNavegador", source)
        self.assertIn('"DevTools"', source)
        self.assertIn('"Favoritos"', source)
        self.assertIn('"Preferências"', source)
        self.assertIn('"Buscador padrão"', source)
        self.assertIn("_salvar_buscador_padrao", source)
        self.assertIn("atualizar_tema", source)

    def test_browser_navigation_bar_uses_config_and_has_no_duplicate_devtools(self):
        source = (
            Path(__file__).resolve().parents[1]
            / "_MOTORES_"
            / "NAVEGADOR"
            / "painel_navegador.py"
        ).read_text(encoding="utf-8")

        self.assertIn("tema_global", source)
        self.assertIn("navegador_tamanho_botao", source)
        self.assertNotIn('("devtools", "DevTools"', source)
        host_source = (
            Path(__file__).resolve().parents[1]
            / "_NUCLEO_"
            / "APP"
            / "navegador_host_adapter.py"
        ).read_text(encoding="utf-8")
        self.assertIn('"BROWSER_OPEN_START"', host_source)
        self.assertIn('"BROWSER_OPEN_FAILED"', host_source)
        configurar_source = (
            Path(__file__).resolve().parents[1]
            / "_MOTORES_"
            / "TERMINAIS"
            / "configurar_explorer.py"
        ).read_text(encoding="utf-8")
        for key in (
            "navegador_altura_barra",
            "navegador_tamanho_botao",
            "navegador_tamanho_fonte_botao",
            "navegador_espacamento",
        ):
            self.assertIn(f'"{key}"', configurar_source)


if __name__ == "__main__":
    unittest.main()
