import importlib
import importlib.util
import json
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
MULT_LINGUAS = ROOT / "_MOTORES_" / "EDITORES" / "Mult_Linguas"


class _Signal:
    def connect(self, _callback):
        pass


class _Watcher:
    def __init__(self):
        self.fileChanged = _Signal()
        self._files = []

    def files(self):
        return list(self._files)

    def addPath(self, path):
        self._files.append(path)


class _Timer:
    def __init__(self):
        self.timeout = _Signal()

    def setInterval(self, _interval):
        pass

    def setSingleShot(self, _single_shot):
        pass

    def start(self):
        pass


class _UiSignal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in tuple(self.slots):
            slot(*args)


class _UiWidget:
    def __init__(self, *_args):
        self.object_name = ""
        self.word_wrap = False
        self.form = None

    def setObjectName(self, value):
        self.object_name = value

    def setWordWrap(self, value):
        self.word_wrap = value


class _UiCheckBox(_UiWidget):
    def __init__(self, *_args):
        super().__init__()
        self.toggled = _UiSignal()
        self.checked = False
        self.blocked = False

    def setChecked(self, value):
        changed = self.checked != bool(value)
        self.checked = bool(value)
        if changed and not self.blocked:
            self.toggled.emit(self.checked)


class _UiCombo(_UiWidget):
    def __init__(self, *_args):
        super().__init__()
        self.items = []
        self.currentIndexChanged = _UiSignal()
        self.index = -1
        self.blocked = False

    def addItem(self, label, data):
        self.items.append((label, data))

    def setToolTip(self, _text):
        pass

    def findData(self, data):
        return next(
            (index for index, item in enumerate(self.items) if item[1] == data),
            -1,
        )

    def setCurrentIndex(self, index):
        changed = self.index != index
        self.index = index
        if changed and not self.blocked:
            self.currentIndexChanged.emit(index)

    def itemData(self, index):
        return self.items[index][1] if 0 <= index < len(self.items) else None


class _UiLabel(_UiWidget):
    def __init__(self, text=""):
        super().__init__()
        self.text = text

    def setText(self, text):
        self.text = text


class _UiForm:
    def __init__(self, *args):
        self.rows = []
        if args and isinstance(args[0], _UiWidget):
            args[0].form = self

    def setContentsMargins(self, *_args):
        pass

    def addRow(self, label, widget):
        self.rows.append((label, widget))


class _UiTabs:
    def __init__(self):
        self.pages = []

    def addTab(self, page, label):
        self.pages.append((page, label))


class _UiBlocker:
    def __init__(self, widget):
        self.widget = widget
        widget.blocked = True

    def __del__(self):
        self.widget.blocked = False


def _qt_stubs():
    pyside = ModuleType("PySide6")
    pyside.__path__ = []
    qt_core = ModuleType("PySide6.QtCore")
    qt_core.QFileSystemWatcher = _Watcher
    qt_core.QTimer = _Timer
    qt_gui = ModuleType("PySide6.QtGui")
    qt_gui.QSyntaxHighlighter = type("QSyntaxHighlighter", (), {})
    qt_gui.QTextDocument = object
    qt_gui.QFont = type(
        "QFont", (), {"Weight": SimpleNamespace(DemiBold=1)}
    )
    qt_gui.QFontMetrics = type("QFontMetrics", (), {})
    qt_gui.QTextBlockFormat = type("QTextBlockFormat", (), {})
    qt_gui.QTextCursor = type("QTextCursor", (), {})
    qt_gui.QColor = type("QColor", (), {})
    qt_gui.QTextCharFormat = type("QTextCharFormat", (), {})
    qt_widgets = ModuleType("PySide6.QtWidgets")
    qt_widgets.QPlainTextEdit = type("QPlainTextEdit", (), {})
    return {
        "PySide6": pyside,
        "PySide6.QtCore": qt_core,
        "PySide6.QtGui": qt_gui,
        "PySide6.QtWidgets": qt_widgets,
    }


@contextmanager
def _terminal_preferences_module():
    pyside, qt_core, qt_gui, qt_widgets = (
        _qt_stubs()[name]
        for name in (
            "PySide6",
            "PySide6.QtCore",
            "PySide6.QtGui",
            "PySide6.QtWidgets",
        )
    )
    qt_core.QSignalBlocker = _UiBlocker
    qt_core.Qt = SimpleNamespace(
        ItemDataRole=SimpleNamespace(UserRole=1)
    )
    qt_core.QSettings = type(
        "QSettings",
        (),
        {
            "__init__": lambda self, *_args: None,
            "value": lambda self, _key, default=None: default,
            "setValue": lambda self, *_args: None,
        },
    )
    qt_core.Signal = lambda *_args: _UiSignal()
    qt_widgets.QCheckBox = _UiCheckBox
    qt_widgets.QComboBox = _UiCombo
    qt_widgets.QFormLayout = _UiForm
    qt_widgets.QLabel = _UiLabel
    qt_widgets.QHBoxLayout = _UiWidget
    qt_widgets.QListWidget = _UiWidget
    qt_widgets.QListWidgetItem = _UiWidget
    qt_widgets.QPushButton = _UiWidget
    qt_widgets.QTabWidget = _UiTabs
    qt_widgets.QVBoxLayout = _UiWidget
    qt_widgets.QWidget = _UiWidget
    qt_webengine_core = ModuleType("PySide6.QtWebEngineCore")
    qt_webengine_core.QWebEnginePage = _UiWidget
    qt_webengine_widgets = ModuleType("PySide6.QtWebEngineWidgets")
    qt_webengine_widgets.QWebEngineView = _UiWidget
    modules = {
        "PySide6": pyside,
        "PySide6.QtCore": qt_core,
        "PySide6.QtGui": qt_gui,
        "PySide6.QtWidgets": qt_widgets,
        "PySide6.QtWebEngineCore": qt_webengine_core,
        "PySide6.QtWebEngineWidgets": qt_webengine_widgets,
    }
    name = "_hen_test_terminal_navegador"
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "_MOTORES_" / "NAVEGADOR" / "terminal_navegador.py"
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
            yield module
        finally:
            sys.modules.pop(name, None)


def _load_config_manager():
    modules = _qt_stubs()
    theme = ModuleType("CONFIGURA_.gerenciador_tema")
    theme.tema_global = lambda: None
    modules["CONFIGURA_.gerenciador_tema"] = theme
    name = "_hen_test_gerenciador_configurar"
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "CONFIGURA_" / "gerenciador_configurar.py"
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        finally:
            sys.modules.pop(name, None)
    return module


@contextmanager
def _language_manager():
    prefix = "_MOTORES_.EDITORES.Mult_Linguas"
    anteriores = {
        nome: modulo
        for nome, modulo in sys.modules.items()
        if nome == prefix or nome.startswith(prefix + ".")
    }
    for nome in anteriores:
        sys.modules.pop(nome, None)

    import _MOTORES_.EDITORES as editores

    atributo_original = getattr(editores, "Mult_Linguas", None)
    modules = _qt_stubs()
    realces = {
        "Python": "RealceSintaxePython",
        "JSON": "RealceSintaxeJSON",
        "HTML": "RealceSintaxeHTML",
        "XML": "RealceSintaxeXML",
        "YAML": "RealceSintaxeYAML",
        "Markdown": "RealceSintaxeMD",
        "JavaScript": "RealceSintaxeJS",
        "CSS": "RealceSintaxeJS",
        "Shell": "RealceSintaxeShell",
        "SQL": "RealceSintaxeSQL",
        "C_CPP": "RealceSintaxeC",
        "Makefile": "RealceSintaxeMakefile",
        "Lua": "RealceSintaxeLua",
        "Dockerfile": "RealceSintaxeDockerfile",
    }

    class _FakeHighlighter:
        def __init__(self, document, tema=None):
            self.document = document
            self.tema = tema

        def aplicar_tema(self, tema):
            self.tema = tema

    for provider, class_name in realces.items():
        module = ModuleType(f"{prefix}.{provider}.realce")
        setattr(module, class_name, _FakeHighlighter)
        modules[f"{prefix}.{provider}.realce"] = module

    theme = ModuleType("CONFIGURA_.gerenciador_tema")
    theme.tema_global = lambda: SimpleNamespace(
        dados=lambda: {},
        cor=lambda _key, fallback: fallback,
    )
    modules["CONFIGURA_.gerenciador_tema"] = theme

    import CONFIGURA_ as configuracoes

    atributo_tema_original = getattr(configuracoes, "gerenciador_tema", None)
    configuracoes.gerenciador_tema = theme
    try:
        with patch.dict(sys.modules, modules):
            manager = importlib.import_module(prefix)
            modulo_texto = importlib.import_module(f"{prefix}.Texto")
            modulo_texto._RealceCabecalhoTexto = _FakeHighlighter
            yield manager
    finally:
        for nome in tuple(sys.modules):
            if nome == prefix or nome.startswith(prefix + "."):
                sys.modules.pop(nome, None)
        sys.modules.update(anteriores)
        if atributo_original is None:
            editores.__dict__.pop("Mult_Linguas", None)
        else:
            editores.Mult_Linguas = atributo_original
        if atributo_tema_original is None:
            configuracoes.__dict__.pop("gerenciador_tema", None)
        else:
            configuracoes.gerenciador_tema = atributo_tema_original


class NavegadorPreferenciasTests(unittest.TestCase):
    def test_core_configuration_update_is_atomic_and_preserves_other_settings(self):
        modulo = _load_config_manager()
        original = {
            "navegador": {
                "usar_interno": True,
                "abrir_localhost_auto": False,
                "abrir_links_terminal_interno": True,
                "buscador_padrao": "Google",
            },
            "editor": {"wrap_linha": True},
        }

        with tempfile.TemporaryDirectory() as temporary:
            config_path = Path(temporary) / "configurar.json"
            config_path.write_text(
                json.dumps(original, ensure_ascii=False), encoding="utf-8"
            )
            config = modulo.GerenciadorConfigurar()
            self.assertTrue(config.carregar(str(config_path)))

            self.assertTrue(
                config.atualizar_preferencia(
                    "navegador", "buscador_padrao", "Brave"
                )
            )
            saved = json.loads(config_path.read_text(encoding="utf-8"))

            self.assertEqual(saved["navegador"]["buscador_padrao"], "Brave")
            self.assertEqual(saved["editor"], original["editor"])
            self.assertFalse(
                list(Path(temporary).glob(".configurar-*.tmp"))
            )

    def test_invalid_config_is_not_overwritten_by_preference_update(self):
        modulo = _load_config_manager()
        with tempfile.TemporaryDirectory() as temporary:
            config_path = Path(temporary) / "configurar.json"
            config_path.write_text("{invalid", encoding="utf-8")
            config = modulo.GerenciadorConfigurar()
            config._arquivo_config = str(config_path)

            self.assertFalse(
                config.atualizar_preferencia(
                    "navegador", "buscador_padrao", "Brave"
                )
            )
            self.assertEqual(
                config_path.read_text(encoding="utf-8"), "{invalid"
            )


class MultiLinguasSmokeTests(unittest.TestCase):
    def test_hen_provider_is_not_claimed_when_directory_is_absent(self):
        hen_dir = (
            ROOT / "_MOTORES_" / "EDITORES" / "Mult_Linguas" / "hen"
        )
        self.assertFalse(hen_dir.is_dir())
        with _language_manager() as manager:
            self.assertFalse(manager.is_registered(".hen"))

    def test_browser_preferences_tab_mirrors_and_saves_core_settings(self):
        with _terminal_preferences_module() as module:
            preferencias = {
                "usar_interno": False,
                "abrir_localhost_auto": True,
                "abrir_links_terminal_interno": False,
                "buscador_padrao": "Brave",
            }
            salvas = []
            navegador = SimpleNamespace(
                obter_preferencias_navegador=lambda: dict(preferencias),
                definir_preferencia_navegador=lambda chave, valor: (
                    salvas.append((chave, valor)),
                    preferencias.__setitem__(chave, valor),
                    None,
                )[-1],
                definir_idioma=lambda _codigo: None,
            )
            painel = object.__new__(module.TerminalNavegador)
            painel.navegador = navegador
            painel._abas = _UiTabs()
            painel._montar_preferencias()

            self.assertFalse(painel._usar_interno.checked)
            self.assertTrue(painel._abrir_localhost_auto.checked)
            self.assertFalse(painel._abrir_links_terminal_interno.checked)
            self.assertEqual(
                painel._buscador_padrao.itemData(
                    painel._buscador_padrao.index
                ),
                "Brave",
            )
            rotulos = [
                label for label, _widget in painel._abas.pages[0][0].form.rows
            ]
            self.assertEqual(
                rotulos,
                [
                    "Navegador interno",
                    "Desenvolvimento local",
                    "Links dos terminais",
                    "Buscador padrão",
                    "Idioma do DevTools",
                    "",
                ],
            )
            self.assertIn("reiniciar a IDE", painel._aviso_preferencias.text)
            preferencias["abrir_localhost_auto"] = False
            painel.atualizar_preferencias()
            self.assertFalse(painel._abrir_localhost_auto.checked)
            self.assertEqual(salvas, [])

            painel._usar_interno.toggled.emit(True)
            painel._salvar_buscador_padrao(
                painel._buscador_padrao.findData("Google")
            )
            self.assertEqual(
                salvas,
                [
                    ("usar_interno", True),
                    ("buscador_padrao", "Google"),
                ],
            )

    def test_provider_discovery_highlighter_and_outline_contracts(self):
        esperados = {
            ".py": ("Python", "python_ast"),
            ".pyw": ("Python", "python_ast"),
            ".json": ("JSON", "tree_json"),
            ".html": ("HTML", "preview_html"),
            ".htm": ("HTML", "preview_html"),
            ".xml": ("XML", "tree_xml"),
            ".yaml": ("YAML", "tree_yaml"),
            ".yml": ("YAML", "tree_yaml"),
            ".md": ("Markdown", "preview_md"),
            ".markdown": ("Markdown", "preview_md"),
            ".js": ("JavaScript", "tree_js"),
            ".ts": ("JavaScript", "tree_js"),
            ".jsx": ("JavaScript", "tree_js"),
            ".tsx": ("JavaScript", "tree_js"),
            ".css": ("CSS", "tree_css"),
            ".scss": ("CSS", "tree_css"),
            ".sass": ("CSS", "tree_css"),
            ".less": ("CSS", "tree_css"),
            ".sh": ("Shell", "tree_sh"),
            ".bash": ("Shell", "tree_sh"),
            ".zsh": ("Shell", "tree_sh"),
            ".ps1": ("Shell", "tree_sh"),
            ".bat": ("Shell", "tree_sh"),
            ".cmd": ("Shell", "tree_sh"),
            ".sql": ("SQL", "tree_sql"),
            ".c": ("C/C++", "tree_c"),
            ".cpp": ("C/C++", "tree_c"),
            ".h": ("C/C++", "tree_c"),
            ".hpp": ("C/C++", "tree_c"),
            ".cc": ("C/C++", "tree_c"),
            ".cxx": ("C/C++", "tree_c"),
            ".hh": ("C/C++", "tree_c"),
            ".mk": ("Makefile", "tree_make"),
            ".makefile": ("Makefile", "tree_make"),
            ".lua": ("Lua", "tree_lua"),
            ".dockerfile": ("Dockerfile", "none"),
            ".txt": ("Texto", "none"),
            ".log": ("Texto", "none"),
            ".csv": ("Texto", "none"),
            ".ini": ("Texto", "none"),
            ".cfg": ("Texto", "none"),
            ".conf": ("Texto", "none"),
            ".toml": ("Texto", "none"),
        }
        with _language_manager() as manager:
            for extensao, (nome, modo_outline) in esperados.items():
                with self.subTest(extensao=extensao):
                    provider = manager.get_provider(extensao)
                    self.assertTrue(manager.is_registered(extensao))
                    self.assertEqual(provider.name, nome)
                    self.assertEqual(provider.outline_mode, modo_outline)
                    self.assertIsNotNone(
                        provider.create_highlighter(object())
                    )
                    self.assertIsInstance(
                        provider.folding_fn("body {", extensao), bool
                    )

    def test_structural_outlines_and_html_markdown_previews_smoke(self):
        with _language_manager():
            from _MOTORES_.EDITORES.Mult_Linguas.CSS.outline import (
                analisar_css,
            )
            from _MOTORES_.EDITORES.Mult_Linguas.HTML.outline import (
                popular_preview_html,
            )
            from _MOTORES_.EDITORES.Mult_Linguas.JavaScript.outline import (
                analisar_js,
            )
            from _MOTORES_.EDITORES.Mult_Linguas.JSON.outline import (
                analisar_json,
            )
            from _MOTORES_.EDITORES.Mult_Linguas.Makefile.outline import (
                analisar_make,
            )
            from _MOTORES_.EDITORES.Mult_Linguas.Markdown.outline import (
                md_para_html,
                popular_preview_md,
            )
            from _MOTORES_.EDITORES.Mult_Linguas.Lua.outline import (
                analisar_lua,
            )
            from _MOTORES_.EDITORES.Mult_Linguas.SQL.outline import (
                analisar_sql,
            )
            from _MOTORES_.EDITORES.Mult_Linguas.Shell.outline import (
                analisar_sh,
            )
            from _MOTORES_.EDITORES.Mult_Linguas.XML.outline import (
                analisar_xml,
            )
            from _MOTORES_.EDITORES.Mult_Linguas.YAML.outline import (
                analisar_yaml,
            )
            from _MOTORES_.EDITORES.Mult_Linguas.C_CPP.outline import (
                analisar_c,
            )

            cases = (
                (analisar_css, "@media screen {\n.card {\n color: red;\n}\n}"),
                (analisar_js, "export interface Page { }\nconst load = () => {};"),
                (analisar_json, '{"name": "hen"}'),
                (analisar_make, "all:"),
                (analisar_lua, "function start() end"),
                (analisar_sql, "CREATE TABLE users (id INTEGER);"),
                (analisar_sh, "start() {"),
                (analisar_xml, "<root><item /></root>"),
                (analisar_yaml, "name: hen"),
                (analisar_c, "int main() { return 0; }"),
            )
            for analyzer, source in cases:
                with self.subTest(analyzer=analyzer.__name__):
                    self.assertIsInstance(analyzer(source), list)

            css = analisar_css(
                "@media screen {\n.card {\n color: red;\n}\n}\n#app { }"
            )
            self.assertEqual(css[0]["tipo"], "grupo")
            self.assertEqual(css[0]["filhos"][0]["nome"], ".card")
            self.assertEqual(css[1]["nome"], "#app")
            js = analisar_js(
                "export interface Page { }\nconst load = () => {};"
            )
            self.assertIn(
                "interface Page", [item["nome"] for item in js]
            )

            preview = SimpleNamespace(html="")
            preview.setHtml = lambda html: setattr(preview, "html", html)
            popular_preview_html(preview, "<h1>Preview</h1>")
            self.assertIn("<h1>Preview</h1>", preview.html)
            popular_preview_md(preview, "# Preview")
            self.assertIn("<h1", preview.html)
            self.assertIn("<b>bold</b>", md_para_html(
                "**bold**", "#000", "#fff", "#0ff", "#0f0", "#111", "#222"
            ))

    def test_multilingual_sources_do_not_bypass_the_browser_host(self):
        sources = list(MULT_LINGUAS.rglob("*.py"))
        sources.append(
            ROOT / "_MOTORES_" / "TERMINAIS" / "Mult_Terminais"
            / "html_visor.py"
        )
        for source in sources:
            text = source.read_text(encoding="utf-8")
            with self.subTest(source=source.relative_to(ROOT)):
                self.assertNotIn("QDesktopServices", text)
                self.assertNotIn("file://", text)


if __name__ == "__main__":
    unittest.main()
