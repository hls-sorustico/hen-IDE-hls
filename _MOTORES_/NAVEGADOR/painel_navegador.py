# 📁 _MOTORES_/NAVEGADOR/painel_navegador.py
"""Painel QWidget de navegação, carregado somente quando o usuário o abre."""

from __future__ import annotations

import weakref
from pathlib import Path

from PySide6.QtCore import (
    QSize,
    Qt,
    QUrl,
    QSettings,
    QSignalBlocker,
    QTimer,
    Signal,
)
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QHBoxLayout,
    QLineEdit,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QSizePolicy,
    QWidget,
)
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from shiboken6 import isValid

from _NUCLEO_.APP.browser_address import (
    DEFAULT_SEARCH_ENGINE,
    SEARCH_ENGINES,
    is_http_url,
    normalizar_url_servidor_local,
    resolve_browser_address,
)
from _NUCLEO_.contratos import CapabilityUnavailable
from _MOTORES_.NAVEGADOR.page_context import (
    ConsoleMessageBuffer,
    decode_page_capture_result,
)
from _MOTORES_.NAVEGADOR.storage import (
    NavegadorStorage,
    resolver_caminho_banco,
)
from _MOTORES_.NAVEGADOR.startpage import gerar_pagina_inicial


def _despachar_download(perfil, download, anonimo: bool) -> None:
    referencia = getattr(perfil, "_hen_painel_referencia", None)
    painel = referencia() if callable(referencia) else None
    if painel is None:
        download.cancel()
        return
    painel._ao_download(download, anonimo=anonimo)


_SCRIPT_CONTEXTO_PAGINA = r"""
(() => {
  const captura = { texto_visivel: "", html_resumido: "" };
  try {
    const body = document.body;
    if (!body) return JSON.stringify(captura);
    captura.texto_visivel = (body.innerText || "").slice(0, 12000);
    const proibidos = new Set([
      "SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE", "FORM", "INPUT",
      "TEXTAREA", "SELECT", "OPTION", "BUTTON"
    ]);
    const partes = [];
    let nosVisitados = 0;
    let tamanhoHtml = 0;
    const escapar = (valor) => valor.replace(/[&<>"']/g, caractere => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    })[caractere]);
    const adicionarTexto = (valor) => {
      const restante = 8000 - tamanhoHtml;
      let menor = 0;
      let maior = Math.min(valor.length, restante);
      while (menor < maior) {
        const meio = Math.ceil((menor + maior) / 2);
        if (escapar(valor.slice(0, meio)).length <= restante) menor = meio;
        else maior = meio - 1;
      }
      const escapado = escapar(valor.slice(0, menor));
      partes.push(escapado);
      tamanhoHtml += escapado.length;
    };
    const resumir = (no, profundidade) => {
      if (nosVisitados >= 3000 || tamanhoHtml >= 8000 || profundidade > 48) {
        return;
      }
      nosVisitados++;
      if (no.nodeType === Node.TEXT_NODE) {
        adicionarTexto(no.nodeValue || "");
        return;
      }
      if (no.nodeType !== Node.ELEMENT_NODE) return;
      const tag = no.tagName.toUpperCase();
      if (proibidos.has(tag)) return;
      const estilo = window.getComputedStyle(no);
      if (
        no.hidden ||
        no.getAttribute("aria-hidden") === "true" ||
        estilo.display === "none" ||
        estilo.visibility === "hidden" ||
        estilo.visibility === "collapse"
      ) {
        return;
      }
      const nomeTag = tag.toLowerCase();
      const classe = no.className && typeof no.className === "string"
        ? no.className.slice(0, 80) : "";
      const id = (no.id || "").slice(0, 80);
      const atributos = (classe ? ` class="${escapar(classe)}"` : "") +
        (id ? ` id="${escapar(id)}"` : "");
      const abertura = `<${nomeTag}${atributos}>`;
      const fechamento = `</${nomeTag}>`;
      if (tamanhoHtml + abertura.length + fechamento.length > 8000) return;
      partes.push(abertura);
      tamanhoHtml += abertura.length;
      for (const filho of no.childNodes) {
        if (tamanhoHtml + fechamento.length >= 8000) break;
        resumir(filho, profundidade + 1);
      }
      partes.push(fechamento);
      tamanhoHtml += fechamento.length;
    };
    for (const filho of body.childNodes) {
      if (nosVisitados >= 3000 || tamanhoHtml >= 8000) break;
      resumir(filho, 0);
    }
    captura.html_resumido = partes.join("").slice(0, 8000);
  } catch (erro) {
    const nome = erro && typeof erro.name === "string"
      ? erro.name : "JavaScriptError";
    captura.erro = [
      "Error", "TypeError", "ReferenceError", "SyntaxError", "RangeError"
    ].includes(nome) ? nome : "JavaScriptError";
  }
  return JSON.stringify(captura);
})()
"""


class NavegadorPage(QWebEnginePage):
    """Página que limita navegações de nível superior a protocolos web seguros."""

    def __init__(self, profile, parent=None, painel=None):
        super().__init__(profile, parent)
        self._console_context = ConsoleMessageBuffer()
        self._painel_referencia = (
            weakref.ref(painel) if painel is not None else lambda: None
        )
        self._hen_view = parent
        self._hen_aba_criada_por_link = False

    def createWindow(self, window_type):
        painel = self._painel_referencia()
        criar_aba = getattr(painel, "_criar_aba_de_janela", None)
        if not callable(criar_aba):
            return None
        return criar_aba(self, window_type)

    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        if not is_main_frame:
            return True
        scheme = url.scheme().lower()
        if scheme not in {"http", "https", "about", "data", "blob"}:
            painel = self._painel_referencia()
            registrar = getattr(
                painel, "_registrar_bloqueio_navegacao", None
            )
            if callable(registrar):
                registrar("unsupported_scheme", scheme)
            return False
        if self._hen_aba_criada_por_link:
            painel = self._painel_referencia()
            aceitar = getattr(
                painel, "_aceitar_navegacao_aba_criada", None
            )
            if callable(aceitar) and not aceitar(self, url):
                return False
        return True

    def javaScriptConsoleMessage(self, level, message, line_number, source_id):
        niveis = QWebEnginePage.JavaScriptConsoleMessageLevel
        if level in (niveis.WarningMessageLevel, niveis.ErrorMessageLevel):
            self._console_context.append(
                f"[{level}] {source_id}:{line_number} {message}"
            )
        super().javaScriptConsoleMessage(
            level, message, line_number, source_id
        )

    def limpar_console_contexto(self) -> None:
        self._console_context.clear()

    def obter_console_contexto(self) -> str:
        return self._console_context.snapshot()


class PainelNavegador(QWidget):
    """Navegador integrado com perfis normal persistente e anônimo temporário."""

    contexto_ia_solicitado = Signal(object)
    webengine_pronto = Signal()
    _ICONES_ACOES = {
        "voltar": "mdi.arrow-left",
        "avancar": "mdi.arrow-right",
        "recarregar": "mdi.refresh",
        "inicio": "mdi.home-outline",
        "favorito": "mdi.star-outline",
        "enviar_ia": "mdi.robot-outline",
        "abrir_externo": "mdi.open-in-new",
        "nova_aba": "mdi.plus",
        "anonima": "mdi.incognito",
        "terminal_navegador": "mdi.console-line",
    }

    def __init__(
        self,
        host=None,
        parent=None,
        *,
        appdata_root: str | Path | None = None,
        initial_url: str | None = None,
    ):
        super().__init__(parent)
        self.host = host
        self.setObjectName("painel_navegador")
        self._encerrado = False
        self._contexto_ia_pedido = 0
        self._contexto_ia_em_andamento = False
        self._contexto_ia_view = None
        self._contexto_ia_url = ""
        self._urls_sessao_pendentes: list[str] = []
        self._urls_navegacao_pendentes: list[tuple[str, bool]] = []
        self._navegacao_aba_criada_em_processamento = False
        self._fechamentos_agendados: set[int] = set()
        self._initial_url = initial_url
        self._webengine_ready = False
        self._webengine_initializing = False
        self.destroyed.connect(
            lambda *_args: self._marcar_painel_destruido()
        )

        if appdata_root is None:
            from COMPARTILHADO_.APPDATA import appdata

            appdata_root = appdata.navegador
        self._data_root = Path(appdata_root)
        self._profile_root = self._data_root / "perfil"
        self._cache_root = self._data_root / "cache"
        self._download_root = self._data_root / "downloads"
        for folder in (self._profile_root, self._cache_root, self._download_root):
            folder.mkdir(parents=True, exist_ok=True)
        self._storage = NavegadorStorage(resolver_caminho_banco(self._data_root))
        self._buscador_padrao = DEFAULT_SEARCH_ENGINE
        buscador_configurado = self._storage.sincronizar_buscador_padrao()
        if isinstance(buscador_configurado, str) and buscador_configurado in SEARCH_ENGINES:
            self._buscador_padrao = buscador_configurado
        self._normal_profile = None
        self._private_profile = None

        self._montar_interface()
        self._endereco.setEnabled(False)
        for botao in self._botoes_navegacao.values():
            botao.setEnabled(False)
        self._status.setText("Preparando a primeira inicialização do navegador…")
        sincronizacao = self.sincronizar_preferencias_navegador()
        if isinstance(sincronizacao, CapabilityUnavailable):
            self._status.setText(sincronizacao.message)
        self.atualizar_tema()

    def inicializar_webengine(self) -> None:
        """Inicializa perfis e páginas somente depois que a aba já foi exibida."""
        if self._webengine_ready or self._webengine_initializing or self._encerrado:
            return
        self._webengine_initializing = True
        from time import perf_counter

        from COMPARTILHADO_.THREAD.diagnostico_workers import event

        inicio_perfis = perf_counter()
        event(
            "BROWSER_PROFILE_INIT_START",
            component="NAVEGADOR",
            task="browser-profile-init",
            pipeline_stage="PROFILE_INIT",
        )
        try:
            app = QApplication.instance()
            if app is None:
                raise RuntimeError(
                    "QApplication precisa existir antes do navegador."
                )
            perfis = getattr(app, "_hen_navegador_perfis", None)
            if not isinstance(perfis, dict):
                perfis = {}
                app._hen_navegador_perfis = perfis

            self._normal_profile = perfis.get("normal")
            if self._normal_profile is None or not isValid(self._normal_profile):
                self._normal_profile = QWebEngineProfile("hen-navegador", app)
                self._normal_profile.setPersistentStoragePath(
                    str(self._profile_root)
                )
                self._normal_profile.setCachePath(str(self._cache_root))
                self._normal_profile.setHttpCacheType(
                    QWebEngineProfile.HttpCacheType.DiskHttpCache
                )
                self._normal_profile.setPersistentCookiesPolicy(
                    QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies
                )
                perfis["normal"] = self._normal_profile

            self._private_profile = perfis.get("privado")
            if (
                self._private_profile is None
                or not isValid(self._private_profile)
            ):
                self._private_profile = QWebEngineProfile(app)
                self._private_profile.setHttpCacheType(
                    QWebEngineProfile.HttpCacheType.MemoryHttpCache
                )
                self._private_profile.setPersistentCookiesPolicy(
                    QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies
                )
                perfis["privado"] = self._private_profile

            for perfil, anonimo in (
                (self._normal_profile, False),
                (self._private_profile, True),
            ):
                perfil._hen_painel_referencia = weakref.ref(self)
                if not getattr(perfil, "_hen_download_conectado", False):
                    perfil.downloadRequested.connect(
                        lambda download, profile=perfil, private=anonimo:
                            _despachar_download(profile, download, private)
                    )
                    perfil._hen_download_conectado = True

            idioma = str(
                QSettings("hen", "hen_IDE").value(
                    "navegador/idioma", "pt-BR"
                )
            )
            self.definir_idioma(idioma)
            event(
                "BROWSER_PROFILE_INIT_READY",
                component="NAVEGADOR",
                task="browser-profile-init",
                pipeline_stage="PROFILE_INIT",
                duration_ms=round((perf_counter() - inicio_perfis) * 1000, 1),
            )
            self._webengine_ready = True
            inicio_sessao = perf_counter()
            event(
                "BROWSER_SESSION_RESTORE_START",
                component="NAVEGADOR",
                task="browser-session-restore",
                pipeline_stage="SESSION_RESTORE",
            )
            self._restaurar_sessao(self._initial_url)
            self._initial_url = None
            event(
                "BROWSER_SESSION_RESTORE_READY",
                component="NAVEGADOR",
                task="browser-session-restore",
                pipeline_stage="SESSION_RESTORE",
                duration_ms=round((perf_counter() - inicio_sessao) * 1000, 1),
            )
            self._status.clear()
            self._endereco.setEnabled(True)
            for botao in self._botoes_navegacao.values():
                botao.setEnabled(True)
            self.webengine_pronto.emit()
            self._processar_navegacoes_pendentes()
        except Exception as exc:
            self._webengine_ready = False
            if self._urls_navegacao_pendentes:
                event(
                    "BROWSER_NAVIGATION_DROPPED",
                    component="NAVEGADOR",
                    task="browser-navigation",
                    pipeline_stage="NAVIGATION",
                    reason="webengine_initialization_failed",
                    pending_count=len(self._urls_navegacao_pendentes),
                )
                self._urls_navegacao_pendentes.clear()
            from LOG_.log import log

            log.erro(
                "painel_navegador.py",
                "inicializar_webengine",
                f"Falha ao inicializar o QtWebEngine: {exc!r}",
            )
            self._status.setText(
                "Não foi possível inicializar o navegador. "
                "Consulte o log para detalhes."
            )
            raise
        finally:
            self._webengine_initializing = False

    def _montar_interface(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(4, 4, 4, 4)
        raiz.setSpacing(4)

        self._montar_barra_navegacao(raiz)

        self._abas = QTabWidget()
        self._abas.setTabsClosable(True)
        self._abas.tabCloseRequested.connect(self._fechar_aba)
        self._abas.currentChanged.connect(self._sincronizar_aba_atual)
        self._abas.currentChanged.connect(
            self._cancelar_contexto_ia_ao_trocar_aba
        )
        raiz.addWidget(self._abas, 1)

        self._status = QLabel()
        self._status.setObjectName("navegador_status")
        self._status.setMaximumHeight(20)
        self._status.setStyleSheet("font-size: 10px; border: none;")
        raiz.addWidget(self._status)

        atalho_nova_aba = QShortcut(QKeySequence("Ctrl+T"), self)
        atalho_nova_aba.setContext(Qt.WidgetWithChildrenShortcut)
        atalho_nova_aba.activated.connect(
            lambda: self.executar_acao("nova_aba")
        )
        atalho_anonimo = QShortcut(QKeySequence("Ctrl+Shift+Alt+N"), self)
        atalho_anonimo.setContext(Qt.WidgetWithChildrenShortcut)
        atalho_anonimo.activated.connect(
            lambda: self._nova_aba_web(anonima=True)
        )

    def _montar_barra_navegacao(self, raiz: QVBoxLayout) -> None:
        barra = QWidget(self)
        barra.setObjectName("navegador_barra_endereco")
        self._barra_endereco = barra
        layout = QHBoxLayout(barra)
        layout.setContentsMargins(0, 0, 0, 0)
        self._layout_barra_endereco = layout
        self._botoes_navegacao: dict[str, QToolButton] = {}
        acoes = (
            ("voltar", "mdi.arrow-left", "Voltar"),
            ("avancar", "mdi.arrow-right", "Avançar"),
            ("recarregar", "mdi.refresh", "Recarregar"),
            ("inicio", "mdi.home-outline", "Início"),
        )
        for acao, icone, dica in acoes:
            botao = self._criar_botao_navegacao(acao, icone, dica)
            layout.addWidget(botao)

        self._endereco = QLineEdit(barra)
        self._endereco.setObjectName("navegador_endereco")
        self._endereco.setPlaceholderText("Digite um endereço ou pesquise")
        self._endereco.setClearButtonEnabled(True)
        self._endereco.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self._endereco.returnPressed.connect(self._navegar_endereco_digitado)
        layout.addWidget(self._endereco, 1)

        for acao, icone, dica in (
            ("favorito", "mdi.star-outline", "Favoritar página atual"),
            ("enviar_ia", "mdi.robot-outline", "Enviar página para IA"),
            ("abrir_externo", "mdi.open-in-new", "Abrir no navegador externo"),
            ("nova_aba", "mdi.plus", "Nova aba"),
            ("anonima", "mdi.incognito", "Nova aba anônima"),
            (
                "terminal_navegador",
                "mdi.console-line",
                "Abrir/alternar ferramentas do navegador",
            ),
        ):
            botao = self._criar_botao_navegacao(acao, icone, dica)
            layout.addWidget(botao)

        from COMPARTILHADO_.ajuda import criar_botao_ajuda
        from COMPARTILHADO_.ajuda.conteudos import navegador as _ajuda_navegador

        self._btn_ajuda = criar_botao_ajuda(
            _ajuda_navegador.texto,
            titulo="Como usar o Navegador",
            tooltip="Ajuda — Navegador",
            acao_atalho="navegador::AbrirNavegador",
            parent=barra,
        )
        layout.addWidget(self._btn_ajuda)
        raiz.addWidget(barra)

    def _criar_botao_navegacao(
        self, acao: str, icone: str, dica: str
    ) -> QToolButton:
        from COMPARTILHADO_.UTILITARIOS.icones import icone_tema

        botao = QToolButton(self)
        botao.setObjectName(f"navegador_botao_{acao}")
        botao.setIcon(icone_tema(icone))
        botao.setIconSize(QSize(16, 16))
        botao.setToolTip(dica)
        botao.setAutoRaise(False)
        botao.setCursor(Qt.CursorShape.PointingHandCursor)
        botao.clicked.connect(
            lambda _checked=False, nome=acao: self.executar_acao(nome)
        )
        self._botoes_navegacao[acao] = botao
        return botao

    @staticmethod
    def _config_ui(chave: str, padrao: int) -> int:
        try:
            from CONFIGURA_.gerenciador_configurar import config_global

            return int(config_global().obter("ui", chave, padrao))
        except (AttributeError, TypeError, ValueError):
            return padrao

    def atualizar_tema(self, _tema=None) -> None:
        """Aplica o tema ativo e as dimensões configuradas para a barra."""
        from CONFIGURA_.gerenciador_tema import tema_global

        tema = tema_global()
        altura = min(64, max(36, self._config_ui("navegador_altura_barra", 44)))
        tamanho_botao = min(
            56, max(32, self._config_ui("navegador_tamanho_botao", 38))
        )
        tamanho_fonte = min(
            20,
            max(
                9,
                self._config_ui(
                    "navegador_tamanho_fonte_botao", 12
                ),
            ),
        )
        espacamento = min(
            16, max(0, self._config_ui("navegador_espacamento", 5))
        )
        fonte = "hen"
        try:
            from CONFIGURA_.gerenciador_configurar import config_global

            fonte = str(config_global().obter("ui", "fonte", "hen"))
        except (AttributeError, TypeError):
            pass

        fundo = tema.cor("interface.fundo_toolbar", "#121212")
        texto = tema.cor("interface.texto", "#EDEEF0")
        texto_fraco = tema.cor("interface.texto_fraco", "#7094A1")
        hover = tema.cor("interface.fundo_item_hover", "#1a2e1a")
        selecionado = tema.cor("interface.fundo_item_selecionado", "#1f3d1f")
        contorno = tema.cor("interface.contorno_ui", "#52616b")
        entrada = tema.cor(
            "interface.inputs", tema.cor("editor.fundo", "#0F1210")
        )
        destaque = tema.cor("interface.texto_destaque", "#4ec994")

        self._barra_endereco.setMinimumHeight(altura)
        self._barra_endereco.setStyleSheet(
            f"QWidget#navegador_barra_endereco {{ background: {fundo}; }}"
        )
        self._layout_barra_endereco.setSpacing(espacamento)
        self._endereco.setMinimumHeight(max(32, altura - 4))
        self._endereco.setStyleSheet(
            "QLineEdit#navegador_endereco {"
            f" background: {entrada}; color: {texto};"
            f" border: 1px solid {contorno}; border-radius: 6px;"
            f" padding: 4px 9px; font-family: '{fonte}';"
            f" font-size: {tamanho_fonte}px; }}"
            "QLineEdit#navegador_endereco:focus {"
            f" border: 1px solid {destaque}; }}"
        )
        for acao, botao in self._botoes_navegacao.items():
            from COMPARTILHADO_.UTILITARIOS.icones import icone_tema

            botao.setIcon(icone_tema(self._ICONES_ACOES[acao]))
            botao.setFixedSize(tamanho_botao, tamanho_botao)
            botao.setStyleSheet(
                "QToolButton {"
                f" background: {fundo}; color: {texto};"
                f" border: 1px solid {contorno}; border-radius: 6px;"
                f" padding: 0 7px; font-family: '{fonte}';"
                f" font-size: {tamanho_fonte}px; }}"
                "QToolButton:hover {"
                f" background: {hover}; border-color: {destaque}; }}"
                "QToolButton:pressed {"
                f" background: {selecionado}; }}"
                "QToolButton:disabled {"
                f" color: {texto_fraco}; }}"
            )

    def _restaurar_sessao(self, initial_url: str | None = None) -> None:
        enderecos = self._storage.load_session()
        if initial_url:
            self._nova_aba_web(endereco=initial_url)
            origem_inicial = normalizar_url_servidor_local(initial_url)
            self._urls_sessao_pendentes = []
            for endereco in enderecos:
                origem_salva = normalizar_url_servidor_local(endereco)
                mesma_origem = (
                    origem_inicial is not None
                    and origem_salva is not None
                    and origem_inicial[1] == origem_salva[1]
                )
                if endereco != initial_url and not mesma_origem:
                    self._urls_sessao_pendentes.append(endereco)
            if self._urls_sessao_pendentes:
                QTimer.singleShot(250, self._restaurar_proxima_aba)
            return
        if enderecos:
            self._nova_aba_web(endereco=enderecos[0])
            self._urls_sessao_pendentes = enderecos[1:]
            if self._urls_sessao_pendentes:
                QTimer.singleShot(250, self._restaurar_proxima_aba)
        else:
            self._nova_aba_web(anonima=False)

    def _restaurar_proxima_aba(self) -> None:
        if self._encerrado or not self._urls_sessao_pendentes:
            return
        endereco = self._urls_sessao_pendentes.pop(0)
        self._nova_aba_web(
            anonima=False, endereco=endereco, ativar=False
        )
        self._salvar_sessao()
        if self._urls_sessao_pendentes:
            QTimer.singleShot(180, self._restaurar_proxima_aba)

    def _current_view(self) -> QWebEngineView | None:
        view = self._abas.currentWidget()
        return view if isinstance(view, QWebEngineView) else None

    def view_atual(self) -> QWebEngineView | None:
        return self._current_view()

    def _nova_aba_web(
        self,
        anonima: bool = False,
        endereco: str | None = None,
        *,
        ativar: bool = True,
        mostrar_pagina_inicial: bool = True,
        criada_por_link: bool = False,
    ) -> QWebEngineView:
        if not self._webengine_ready:
            raise RuntimeError("O QtWebEngine ainda não foi inicializado.")
        indice_atual = self._abas.currentIndex()
        view = QWebEngineView()
        view._hen_private = bool(anonima)
        view._hen_profile = (
            self._private_profile if anonima else self._normal_profile
        )
        page = NavegadorPage(view._hen_profile, view, self)
        page._hen_aba_criada_por_link = criada_por_link
        view.setPage(page)
        page.urlChanged.connect(
            lambda url, pagina=view: self._ao_mudar_url(pagina, url)
        )
        page.titleChanged.connect(
            lambda titulo, pagina=view: self._atualizar_titulo_aba(pagina, titulo)
        )
        page.loadFinished.connect(
            lambda sucesso, pagina=view: self._ao_carregar(pagina, sucesso)
        )
        indice = self._abas.addTab(view, "Anônima" if anonima else "Nova aba")
        if ativar or indice_atual < 0:
            self._abas.setCurrentIndex(indice)
        else:
            self._abas.setCurrentIndex(indice_atual)
        if endereco:
            local = normalizar_url_servidor_local(endereco)
            endereco_carregado = endereco
            if local is not None and not anonima:
                view._hen_local_dev_origin = local[1]
                view._hen_local_dev_target = local[0]
                endereco_carregado = local[0]
            view.setUrl(QUrl(endereco_carregado))
        elif mostrar_pagina_inicial:
            self._mostrar_inicio(view, anonima=anonima)
        if ativar:
            self._sincronizar_aba_atual()
        return view

    def _criar_aba_de_janela(
        self, pagina_origem: NavegadorPage, _window_type
    ) -> QWebEnginePage | None:
        if not self._webengine_ready or self._encerrado:
            self._registrar_bloqueio_navegacao(
                "webengine_not_ready", "http"
            )
            return None
        view_origem = getattr(pagina_origem, "_hen_view", None)
        view = self._nova_aba_web(
            anonima=bool(getattr(view_origem, "_hen_private", False)),
            mostrar_pagina_inicial=False,
            criada_por_link=True,
        )
        view.setFocus()
        return view.page()

    def _aceitar_navegacao_aba_criada(
        self, pagina: NavegadorPage, url: QUrl
    ) -> bool:
        if getattr(self, "_navegacao_aba_criada_em_processamento", False):
            return False
        self._navegacao_aba_criada_em_processamento = True
        try:
            return self._aceitar_navegacao_aba_criada_guardada(pagina, url)
        finally:
            self._navegacao_aba_criada_em_processamento = False

    def _aceitar_navegacao_aba_criada_guardada(
        self, pagina: NavegadorPage, url: QUrl
    ) -> bool:
        normalizada = normalizar_url_servidor_local(url.toString())
        if normalizada is None:
            return True

        target, origem = normalizada
        view_nova = getattr(pagina, "_hen_view", None)
        if view_nova is None or getattr(view_nova, "_hen_private", False):
            return True

        for indice in range(self._abas.count()):
            existente = self._abas.widget(indice)
            if (
                not isinstance(existente, QWebEngineView)
                or existente is view_nova
                or getattr(existente, "_hen_private", False)
            ):
                continue
            origem_atual = normalizar_url_servidor_local(
                existente.url().toString()
            )
            associada = getattr(existente, "_hen_local_dev_origin", None)
            if associada != origem and (
                origem_atual is None or origem_atual[1] != origem
            ):
                continue

            existente._hen_local_dev_origin = origem
            if (
                getattr(existente, "_hen_local_dev_target", "") != target
                and existente.url().toString() != target
            ):
                existente._hen_local_dev_target = target
                try:
                    existente.setUrl(QUrl(target))
                except RuntimeError:
                    continue

            indice_nova = self._abas.indexOf(view_nova)
            if indice_nova >= 0:
                self._agendar_fechamento_aba(indice_nova)
            indice_existente = self._abas.indexOf(existente)
            if indice_existente >= 0:
                self._abas.setCurrentIndex(indice_existente)
                existente.setFocus()
            return False

        view_nova._hen_local_dev_origin = origem
        view_nova._hen_local_dev_target = target
        return True

    def _agendar_fechamento_aba(self, indice: int) -> None:
        view = self._abas.widget(indice)
        identificador = id(view)
        if identificador in self._fechamentos_agendados:
            return
        self._fechamentos_agendados.add(identificador)
        QTimer.singleShot(
            0,
            lambda view=view, identificador=identificador: self._executar_fechamento_agendado(view, identificador),
        )

    def _executar_fechamento_agendado(
        self, view: QWebEngineView, identificador: int
    ) -> None:
        self._fechamentos_agendados.discard(identificador)
        if getattr(self, "_encerrado", False):
            return
        indice = self._abas.indexOf(view)
        if indice < 0:
            return
        self._fechar_aba(indice)

    def _registrar_bloqueio_navegacao(
        self, motivo: str, scheme: str = ""
    ) -> None:
        from COMPARTILHADO_.THREAD.diagnostico_workers import event

        event(
            "BROWSER_NAVIGATION_BLOCKED",
            component="NAVEGADOR",
            task="browser-navigation",
            pipeline_stage="NAVIGATION",
            reason=motivo,
            scheme=scheme.lower()[:16],
        )
        if motivo == "webengine_not_ready":
            self._status.setText(
                "A navegação foi bloqueada: o navegador ainda está inicializando."
            )
        elif motivo == "unsupported_scheme":
            self._status.setText(
                "Navegação bloqueada: o protocolo do endereço não é permitido."
            )
        elif motivo == "invalid_http_address":
            self._status.setText("O endereço HTTP(S) informado é inválido.")
        elif motivo == "empty_address":
            self._status.setText(
                "Digite um endereço HTTP(S) ou um termo para pesquisar."
            )
        elif motivo == "invalid_qurl":
            self._status.setText(
                "O endereço não pôde ser interpretado pelo navegador."
            )

    def _processar_navegacoes_pendentes(self) -> None:
        pendentes = self._urls_navegacao_pendentes
        self._urls_navegacao_pendentes = []
        for target, nova_aba in pendentes:
            resultado = self.abrir_url(target, nova_aba=nova_aba)
            if isinstance(resultado, CapabilityUnavailable):
                self._status.setText(resultado.message)

    def _mostrar_inicio(
        self, view: QWebEngineView, *, anonima: bool | None = None
    ) -> None:
        if anonima is None:
            anonima = bool(getattr(view, "_hen_private", False))
        favoritos = self._storage.get_favorites()
        recentes = [] if anonima else self._storage.recent_unique(8)
        view.setHtml(gerar_pagina_inicial(favoritos, recentes, anonima))

    def _ao_mudar_url(self, view: QWebEngineView, url: QUrl) -> None:
        limpar_console = getattr(view.page(), "limpar_console_contexto", None)
        if callable(limpar_console):
            limpar_console()
        if (
            self._contexto_ia_em_andamento
            and view is self._contexto_ia_view
            and url.toString() != self._contexto_ia_url
        ):
            self._invalidar_pedido_contexto_ia(
                "A página mudou; o contexto não foi anexado."
            )
        origem_associada = getattr(view, "_hen_local_dev_origin", None)
        origem_atual = normalizar_url_servidor_local(url.toString())
        if origem_associada and (
            origem_atual is None or origem_atual[1] != origem_associada
        ):
            del view._hen_local_dev_origin
        if view is self._current_view():
            self._atualizar_barra_endereco(url.toString())
            self._sincronizar_favorito()

    def _atualizar_titulo_aba(self, view: QWebEngineView, titulo: str) -> None:
        indice = self._abas.indexOf(view)
        if indice < 0:
            return
        nome = (titulo or "").strip() or (
            "Anônima" if view._hen_private else "Nova aba"
        )
        self._abas.setTabText(indice, nome[:36])

    def _ao_carregar(self, view: QWebEngineView, sucesso: bool) -> None:
        if not sucesso:
            return
        url = view.url().toString()
        if is_http_url(url) and not view._hen_private:
            self._storage.record_visit(url, view.title())
            self._salvar_sessao()
        if view is self._current_view():
            self._sincronizar_favorito()

    def _sincronizar_aba_atual(self, *_args) -> None:
        view = self._current_view()
        if view is None:
            self._atualizar_barra_endereco("")
            return
        url = view.url().toString()
        self._atualizar_barra_endereco(url)
        self._sincronizar_favorito()
        atualizar_devtools = getattr(self.host, "vincular_devtools", None)
        if callable(atualizar_devtools):
            atualizar_devtools(view)

    def _atualizar_barra_endereco(self, url: str) -> None:
        texto = url if is_http_url(url) else ""
        if self._endereco.text() == texto:
            return
        bloqueador = QSignalBlocker(self._endereco)
        self._endereco.setText(texto)
        del bloqueador

    def _navegar_endereco_digitado(self) -> None:
        endereco = self._endereco.text()
        resultado = self.abrir_url(endereco)
        if isinstance(resultado, CapabilityUnavailable):
            self._status.setText(resultado.message)

    def url_atual(self) -> str:
        view = self._current_view()
        if view is None:
            return ""
        url = view.url().toString()
        return url if is_http_url(url) else ""

    def focar_pagina_ativa(self) -> None:
        view = self._current_view()
        if view is not None:
            view.setFocus()

    def _sincronizar_favorito(self) -> None:
        view = self._current_view()
        url = view.url().toString() if view else ""
        salvo = bool(
            view
            and is_http_url(url)
            and self._storage.is_favorite(url)
        )
        self._botoes_navegacao["favorito"].setText("★" if salvo else "☆")
        self._botoes_navegacao["favorito"].setToolTip(
            "Remover dos favoritos" if salvo else "Favoritar página atual"
        )

    def _alternar_favorito(self) -> None:
        self.salvar_favorito_atual()

    def salvar_favorito_atual(self) -> bool:
        view = self._current_view()
        if view is None:
            return False
        url = view.url().toString()
        if not is_http_url(url):
            return False
        if self._storage.is_favorite(url):
            self._storage.remove_favorite(url)
        else:
            self._storage.add_favorite(url, view.title())
        self._sincronizar_favorito()
        atualizar = getattr(self.host, "atualizar_favoritos", None)
        if callable(atualizar):
            atualizar()
        return True

    def obter_favoritos(self) -> list[dict]:
        return self._storage.get_favorites()

    def remover_favorito(self, url: str) -> bool:
        removido = self._storage.remove_favorite(url)
        self._sincronizar_favorito()
        atualizar = getattr(self.host, "atualizar_favoritos", None)
        if callable(atualizar):
            atualizar()
        return removido

    def favorito_atual(self) -> bool:
        url = self.url_atual()
        return self._storage.is_favorite(url) if url else False

    def executar_acao(self, acao: str) -> None:
        view = self._current_view()
        if acao == "voltar" and view is not None:
            view.back()
        elif acao == "avancar" and view is not None:
            view.forward()
        elif acao == "recarregar" and view is not None:
            view.reload()
        elif acao == "inicio":
            self._abrir_pagina_inicial()
        elif acao == "favorito":
            self._alternar_favorito()
        elif acao == "enviar_ia":
            resultado = self.solicitar_contexto_ia()
            if isinstance(resultado, CapabilityUnavailable):
                self._status.setText(resultado.message)
        elif acao == "abrir_externo":
            abrir = getattr(self.host, "abrir_url_externo", None)
            resultado = (
                abrir(self.url_atual())
                if callable(abrir)
                else CapabilityUnavailable(
                    "abrir_url_externo",
                    "O serviço do navegador externo não está disponível.",
                )
            )
            if isinstance(resultado, CapabilityUnavailable):
                self._status.setText(resultado.message)
        elif acao == "nova_aba":
            if not self._webengine_ready:
                self._registrar_bloqueio_navegacao(
                    "webengine_not_ready", "http"
                )
            else:
                self._nova_aba_web()
                self._focar_omnibox()
        elif acao == "anonima":
            if not self._webengine_ready:
                self._registrar_bloqueio_navegacao(
                    "webengine_not_ready", "http"
                )
            else:
                self._nova_aba_web(anonima=True)
                self._focar_omnibox()
        elif acao == "terminal_navegador":
            alternar = getattr(
                self.host, "alternar_terminal_navegador", None
            )
            resultado = (
                alternar()
                if callable(alternar)
                else CapabilityUnavailable(
                    "alternar_terminal_navegador",
                    "O host do terminal do navegador não está disponível.",
                )
            )
            if isinstance(resultado, CapabilityUnavailable):
                self._status.setText(resultado.message)
        elif acao == "devtools":
            callback = getattr(self.host, "alternar_devtools", None)
            if callable(callback):
                callback(True)

    def _focar_omnibox(self) -> None:
        self._endereco.setFocus()
        self._endereco.selectAll()

    def obter_buscador_padrao(self) -> str:
        return self._buscador_padrao

    def obter_preferencias_navegador(self):
        obter = getattr(self.host, "obter_preferencias_navegador", None)
        if not callable(obter):
            return CapabilityUnavailable(
                "obter_preferencias_navegador",
                "O núcleo não disponibilizou as preferências do navegador.",
            )
        return obter()

    def definir_preferencia_navegador(
        self, chave: str, valor: bool | str
    ):
        definir = getattr(self.host, "definir_preferencia_navegador", None)
        if not callable(definir):
            return CapabilityUnavailable(
                "definir_preferencia_navegador",
                "O núcleo não disponibilizou a gravação das preferências.",
            )
        resultado = definir(chave, valor)
        if resultado is None and chave == "buscador_padrao":
            self._buscador_padrao = str(valor)
            sincronizar_storage = getattr(
                self._storage, "sincronizar_buscador_padrao", None
            )
            if callable(sincronizar_storage):
                sincronizar_storage()
        return resultado

    def sincronizar_preferencias_navegador(self):
        preferencias = self.obter_preferencias_navegador()
        if isinstance(preferencias, CapabilityUnavailable):
            return preferencias
        buscador = preferencias.get("buscador_padrao")
        if isinstance(buscador, str) and buscador in SEARCH_ENGINES:
            self._buscador_padrao = buscador
        return None

    def definir_idioma(self, idioma: str) -> bool:
        perfis = (self._normal_profile, self._private_profile)
        aplicou = False
        for perfil in perfis:
            definir = getattr(perfil, "setHttpAcceptLanguage", None)
            if callable(definir):
                definir(idioma)
                aplicou = True
        return aplicou

    def abrir_url(
        self, url: str, nova_aba: bool = False
    ) -> None | CapabilityUnavailable:
        endereco = url.strip() if isinstance(url, str) else ""
        if endereco.lower().startswith(("http://", "https://")) and not is_http_url(
            endereco
        ):
            self._registrar_bloqueio_navegacao("invalid_http_address", "http")
            return CapabilityUnavailable(
                "abrir_url", "O endereço HTTP(S) informado é inválido."
            )
        target = resolve_browser_address(
            endereco,
            self._buscador_padrao,
            search_if_invalid=True,
        )
        if target is None:
            self._registrar_bloqueio_navegacao("empty_address")
            return CapabilityUnavailable(
                "abrir_url",
                "Digite um endereço HTTP(S) ou um termo para pesquisar.",
            )

        if not self._webengine_ready:
            if self._encerrado:
                return CapabilityUnavailable(
                    "abrir_url", "O navegador está sendo encerrado."
                )
            self._urls_navegacao_pendentes.append((target, nova_aba))
            self._status.setText(
                "Endereço recebido; aguardando a inicialização do navegador…"
            )
            from COMPARTILHADO_.THREAD.diagnostico_workers import event

            event(
                "BROWSER_NAVIGATION_QUEUED",
                component="NAVEGADOR",
                task="browser-navigation",
                pipeline_stage="NAVIGATION",
                reason="webengine_initializing",
                pending_count=len(self._urls_navegacao_pendentes),
            )
            return None

        try:
            view = self._nova_aba_web() if nova_aba else self._current_view()
            if view is None:
                view = self._nova_aba_web()
            endereco_qt = QUrl(target)
            if not endereco_qt.isValid():
                self._registrar_bloqueio_navegacao("invalid_qurl", "http")
                return CapabilityUnavailable(
                    "abrir_url",
                    "O endereço não pôde ser interpretado pelo navegador.",
                )
            view.setUrl(endereco_qt)
            view.setFocus()
            self._status.clear()
        except (RuntimeError, TypeError, ValueError) as exc:
            from COMPARTILHADO_.THREAD.diagnostico_workers import event

            event(
                "BROWSER_NAVIGATION_FAILED",
                component="NAVEGADOR",
                task="browser-navigation",
                pipeline_stage="NAVIGATION",
                reason="webview_load_failed",
                error_type=type(exc).__name__,
            )
            mensagem = "Não foi possível carregar o endereço no navegador."
            self._status.setText(mensagem)
            return CapabilityUnavailable("abrir_url", mensagem)
        return None

    def abrir_url_local_dev(self, url: str) -> None | CapabilityUnavailable:
        """Reutiliza a aba associada à origem local sem ativá-la nem focá-la."""
        if not self._webengine_ready:
            return CapabilityUnavailable(
                "abrir_url_local_dev", "O navegador ainda está inicializando."
            )
        normalizada = normalizar_url_servidor_local(url)
        if normalizada is None:
            return CapabilityUnavailable(
                "abrir_url_local_dev",
                "O endereço do servidor local não é HTTP(S) válido.",
            )
        target, origem = normalizada

        for indice in range(self._abas.count()):
            view = self._abas.widget(indice)
            if not isinstance(view, QWebEngineView) or view._hen_private:
                continue
            origem_atual = normalizar_url_servidor_local(
                view.url().toString()
            )
            associada = getattr(view, "_hen_local_dev_origin", None)
            if associada != origem and (
                origem_atual is None or origem_atual[1] != origem
            ):
                continue
            view._hen_local_dev_origin = origem
            if (
                getattr(view, "_hen_local_dev_target", "")
                != target
                and view.url().toString() != target
            ):
                view._hen_local_dev_target = target
                view.setUrl(QUrl(target))
            return None

        view = self._nova_aba_web(endereco=target, ativar=False)
        view._hen_local_dev_origin = origem
        return None

    def _abrir_pagina_inicial(self) -> None:
        view = self._current_view()
        if view is None:
            view = self._nova_aba_web()
        self._mostrar_inicio(view)

    def _fechar_aba(self, indice: int) -> None:
        if getattr(self, "_navegacao_aba_criada_em_processamento", False):
            self._agendar_fechamento_aba(indice)
            return
        if self._abas.count() <= 1:
            return
        view = self._abas.widget(indice)
        if isinstance(view, QWebEngineView):
            if view is self._contexto_ia_view:
                self._invalidar_pedido_contexto_ia(
                    "A aba foi fechada antes de concluir a coleta."
                )
            limpar_console = getattr(
                view.page(), "limpar_console_contexto", None
            )
            if callable(limpar_console):
                limpar_console()
            view.stop()
        self._abas.removeTab(indice)
        view.deleteLater()
        self._salvar_sessao()

    def _salvar_sessao(self) -> None:
        enderecos = []
        for indice in range(self._abas.count()):
            view = self._abas.widget(indice)
            if (
                isinstance(view, QWebEngineView)
                and not view._hen_private
                and is_http_url(view.url().toString())
            ):
                enderecos.append(view.url().toString())
        for endereco in self._urls_sessao_pendentes:
            if endereco not in enderecos:
                enderecos.append(endereco)
        self._storage.save_session(enderecos)

    def _ao_download(self, download, *, anonimo: bool) -> None:
        if anonimo:
            download.cancel()
            self._status.setText("Downloads são bloqueados em abas anônimas.")
            return
        nome = Path(download.downloadFileName()).name
        if not nome:
            nome = "download"
        download.setDownloadDirectory(str(self._download_root))
        download.setDownloadFileName(nome)
        download.accept()

    def solicitar_contexto_ia(self) -> None | CapabilityUnavailable:
        """Inicia a captura assíncrona da página ativa após ação explícita."""
        if self._encerrado:
            return CapabilityUnavailable(
                "solicitar_contexto_ia",
                "O painel do navegador está sendo encerrado.",
            )
        if self._contexto_ia_em_andamento:
            return CapabilityUnavailable(
                "solicitar_contexto_ia",
                "Já existe uma coleta de página em andamento.",
            )
        view = self._current_view()
        if view is None or not is_http_url(view.url().toString()):
            return CapabilityUnavailable(
                "solicitar_contexto_ia",
                "A aba ativa não contém uma página HTTP(S).",
            )
        if self.host is None:
            return CapabilityUnavailable(
                "solicitar_contexto_ia",
                "O núcleo não está disponível para encaminhar o contexto.",
            )

        page = view.page()
        url = view.url().toString()
        titulo = view.title().strip()
        self._contexto_ia_pedido += 1
        pedido = self._contexto_ia_pedido
        self._contexto_ia_view = view
        self._contexto_ia_url = url
        self._contexto_ia_em_andamento = True
        botao = self._botoes_navegacao.get("enviar_ia")
        if botao is not None:
            botao.setEnabled(False)
        self._status.setText("Coletando contexto da página…")

        def ao_receber(resultado) -> None:
            if self._encerrado or pedido != self._contexto_ia_pedido:
                return
            try:
                pagina_valida = isValid(page) and isValid(view)
                aba_aberta = pagina_valida and self._abas.indexOf(view) >= 0
                aba_ativa = aba_aberta and self._current_view() is view
                url_atual = view.url().toString() if pagina_valida else ""
            except RuntimeError:
                pagina_valida = aba_aberta = aba_ativa = False
                url_atual = ""
            if not pagina_valida or not aba_aberta:
                self._finalizar_contexto_ia(
                    "A aba foi fechada antes de concluir a coleta."
                )
                return
            if not aba_ativa or url_atual != url:
                self._finalizar_contexto_ia(
                    "A aba ou a página mudou; o contexto não foi anexado."
                )
                return
            captura, motivo = decode_page_capture_result(resultado)
            if captura is None:
                from LOG_.log import log

                log.erro(
                    "painel_navegador.py",
                    "solicitar_contexto_ia",
                    f"Falha na captura web: {motivo}.",
                )
                self._finalizar_contexto_ia(
                    f"Não foi possível extrair o conteúdo da página: {motivo}."
                )
                return
            if motivo:
                from LOG_.log import log

                log.aviso(
                    "painel_navegador.py",
                    "solicitar_contexto_ia",
                    f"Captura parcial da página: {motivo}.",
                )
            texto = captura["texto_visivel"]
            html = captura["html_resumido"]
            if not texto and not html:
                motivo = motivo or (
                    "a página não expôs texto visível nem estrutura HTML capturável"
                )
                from LOG_.log import log

                log.erro(
                    "painel_navegador.py",
                    "solicitar_contexto_ia",
                    f"Falha na captura web: {motivo}.",
                )
                self._finalizar_contexto_ia(
                    f"Não foi possível extrair o conteúdo da página: {motivo}."
                )
                return
            try:
                console = page.obter_console_contexto()
            except RuntimeError:
                console = ""
                from LOG_.log import log

                log.aviso(
                    "painel_navegador.py",
                    "solicitar_contexto_ia",
                    "Buffer de console indisponível durante a captura.",
                )
            payload = {
                "url": url,
                "titulo": titulo,
                "texto_visivel": texto,
                "html_resumido": html,
                "console": console,
            }
            self.contexto_ia_solicitado.emit(payload)

        try:
            page.runJavaScript(_SCRIPT_CONTEXTO_PAGINA, ao_receber)
        except (RuntimeError, TypeError) as exc:
            self._finalizar_contexto_ia(
                f"Não foi possível coletar o contexto da página: {exc}"
            )
            return CapabilityUnavailable(
                "solicitar_contexto_ia",
                f"Não foi possível iniciar a coleta da página: {exc}",
            )
        return None

    def finalizar_contexto_ia(
        self, resultado: None | CapabilityUnavailable
    ) -> None:
        if isinstance(resultado, CapabilityUnavailable):
            mensagem = resultado.message
        else:
            mensagem = "Contexto da página anexado à próxima mensagem da IA."
        self._finalizar_contexto_ia(mensagem)

    def _finalizar_contexto_ia(self, mensagem: str) -> None:
        self._contexto_ia_em_andamento = False
        self._contexto_ia_view = None
        self._contexto_ia_url = ""
        botao = self._botoes_navegacao.get("enviar_ia")
        if botao is not None and not self._encerrado:
            botao.setEnabled(True)
        if not self._encerrado:
            self._status.setText(mensagem)

    def _invalidar_pedido_contexto_ia(self, mensagem: str) -> None:
        self._contexto_ia_pedido += 1
        self._finalizar_contexto_ia(mensagem)

    def _marcar_painel_destruido(self) -> None:
        self._encerrado = True
        self._contexto_ia_pedido += 1
        self._contexto_ia_em_andamento = False
        self._contexto_ia_view = None
        self._contexto_ia_url = ""

    def _cancelar_contexto_ia_ao_trocar_aba(self, *_args) -> None:
        if (
            self._contexto_ia_em_andamento
            and self._current_view() is not self._contexto_ia_view
        ):
            self._invalidar_pedido_contexto_ia(
                "A aba ativa mudou; o contexto não foi anexado."
            )

    def encerrar(self) -> None:
        if self._encerrado:
            return
        self._contexto_ia_pedido += 1
        self._contexto_ia_em_andamento = False
        self._contexto_ia_view = None
        self._contexto_ia_url = ""
        for indice in range(self._abas.count()):
            view = self._abas.widget(indice)
            if isinstance(view, QWebEngineView):
                view.stop()
                limpar_console = getattr(
                    view.page(), "limpar_console_contexto", None
                )
                if callable(limpar_console):
                    limpar_console()
        self._private_profile.clearHttpCache()
        self._private_profile.cookieStore().deleteAllCookies()
        self._salvar_sessao()
        self._storage.close()
        self._encerrado = True
