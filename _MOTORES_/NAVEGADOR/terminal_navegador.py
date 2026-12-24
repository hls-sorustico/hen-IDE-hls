# 📁 _MOTORES_/NAVEGADOR/terminal_navegador.py
"""Ferramentas do navegador integradas à área inferior da IDE."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt, QSettings, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from _NUCLEO_.APP.browser_address import SEARCH_ENGINES
from _NUCLEO_.contratos import CapabilityUnavailable


_IDIOMAS = {
    "pt-BR": "Português (Brasil)",
    "en-US": "English",
    "es-ES": "Español",
}


class TerminalNavegador(QWidget):
    """DevTools, favoritos e preferências do navegador integrado."""

    modo_alterado = Signal(str)

    def __init__(self, navegador, parent=None):
        super().__init__(parent)
        self.navegador = navegador
        self.setObjectName("terminal_navegador")
        self._pagina_devtools = None
        self._view_vinculada = None

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(4, 2, 4, 4)
        raiz.setSpacing(2)
        self._abas = QTabWidget()
        self._abas.currentChanged.connect(self._ao_trocar_secao)
        raiz.addWidget(self._abas)

        self._devtools = None
        self._devtools_container = QWidget()
        self._devtools_layout = QVBoxLayout(self._devtools_container)
        self._devtools_layout.setContentsMargins(0, 0, 0, 0)
        self._devtools_aviso = QLabel(
            "As ferramentas do desenvolvedor serão abertas ao selecionar esta aba."
        )
        self._devtools_aviso.setObjectName("navegador_devtools_aviso")
        self._devtools_aviso.setWordWrap(True)
        self._devtools_layout.addWidget(self._devtools_aviso)
        self._abas.addTab(self._devtools_container, "DevTools")
        self._montar_favoritos()
        self._montar_preferencias()

        self.atualizar_favoritos()
        self.atualizar_tema()

    @property
    def secao_atual(self) -> str:
        return "devtools" if self._abas.currentIndex() == 0 else (
            "favoritos" if self._abas.currentIndex() == 1 else "preferencias"
        )

    def selecionar_secao(self, secao: str) -> None:
        indices = {"devtools": 0, "favoritos": 1, "preferencias": 2}
        self._abas.setCurrentIndex(indices.get(secao, 0))

    def _ao_trocar_secao(self, indice: int) -> None:
        if not 0 <= indice < 3:
            return
        self.modo_alterado.emit(
            ("devtools", "favoritos", "preferencias")[indice]
        )

    def _montar_favoritos(self) -> None:
        pagina = QWidget()
        layout = QVBoxLayout(pagina)
        layout.setContentsMargins(6, 6, 6, 6)
        self._lista_favoritos = QListWidget()
        self._lista_favoritos.itemActivated.connect(self._abrir_item)
        layout.addWidget(self._lista_favoritos, 1)

        acoes = QHBoxLayout()
        self._btn_salvar = QPushButton("Salvar página atual")
        self._btn_abrir = QPushButton("Abrir")
        self._btn_nova_aba = QPushButton("Abrir em nova aba")
        self._btn_remover = QPushButton("Remover")
        self._btn_atualizar = QPushButton("Atualizar")
        self._btn_salvar.clicked.connect(self._salvar_pagina_atual)
        self._btn_abrir.clicked.connect(self._abrir_selecionado)
        self._btn_nova_aba.clicked.connect(
            lambda: self._abrir_selecionado(nova_aba=True)
        )
        self._btn_remover.clicked.connect(self._remover_selecionado)
        self._btn_atualizar.clicked.connect(self.atualizar_favoritos)
        for botao in (
            self._btn_salvar,
            self._btn_abrir,
            self._btn_nova_aba,
            self._btn_remover,
            self._btn_atualizar,
        ):
            acoes.addWidget(botao)
        layout.addLayout(acoes)
        self._abas.addTab(pagina, "Favoritos")

    def _montar_preferencias(self) -> None:
        pagina = QWidget()
        formulario = QFormLayout(pagina)
        formulario.setContentsMargins(10, 10, 10, 10)

        self._usar_interno = QCheckBox("Usar o navegador interno")
        self._abrir_localhost_auto = QCheckBox(
            "Abrir servidores locais automaticamente"
        )
        self._abrir_links_terminal_interno = QCheckBox(
            "Abrir links dos terminais no navegador interno"
        )
        self._idioma = QComboBox()
        for codigo, nome in _IDIOMAS.items():
            self._idioma.addItem(nome, codigo)
        self._buscador_padrao = QComboBox()
        for nome in SEARCH_ENGINES:
            self._buscador_padrao.addItem(nome, nome)

        self._aviso_preferencias = QLabel(
            "As preferências de navegação valem para novas solicitações. "
            "Abas abertas permanecem como estão. A alteração do idioma do "
            "DevTools exige reiniciar a IDE."
        )
        self._aviso_preferencias.setObjectName(
            "navegador_preferencias_aviso"
        )
        self._aviso_preferencias.setWordWrap(True)

        formulario.addRow("Navegador interno", self._usar_interno)
        formulario.addRow("Desenvolvimento local", self._abrir_localhost_auto)
        formulario.addRow(
            "Links dos terminais", self._abrir_links_terminal_interno
        )
        formulario.addRow("Buscador padrão", self._buscador_padrao)
        formulario.addRow("Idioma do DevTools", self._idioma)
        formulario.addRow("", self._aviso_preferencias)
        self._abas.addTab(pagina, "Preferências")

        configuracoes = QSettings("hen", "hen_IDE")
        codigo = str(
            configuracoes.value("navegador/idioma", "pt-BR")
        )
        indice = self._idioma.findData(codigo)
        self._idioma.setCurrentIndex(max(0, indice))
        self.atualizar_preferencias()
        self._idioma.currentIndexChanged.connect(self._salvar_idioma)
        self._usar_interno.toggled.connect(
            lambda ativo: self._salvar_preferencia("usar_interno", ativo)
        )
        self._abrir_localhost_auto.toggled.connect(
            lambda ativo: self._salvar_preferencia(
                "abrir_localhost_auto", ativo
            )
        )
        self._abrir_links_terminal_interno.toggled.connect(
            lambda ativo: self._salvar_preferencia(
                "abrir_links_terminal_interno", ativo
            )
        )
        self._buscador_padrao.currentIndexChanged.connect(
            self._salvar_buscador_padrao
        )

    def atualizar_preferencias(self) -> None:
        """Espelha configurar.json sem gerar novas gravações durante o sync."""
        obter = getattr(
            self.navegador, "obter_preferencias_navegador", None
        )
        if not callable(obter):
            self._aviso_preferencias.setText(
                "O núcleo não disponibilizou as preferências do navegador."
            )
            return
        preferencias = obter()
        if isinstance(preferencias, CapabilityUnavailable):
            self._aviso_preferencias.setText(preferencias.message)
            return
        if not isinstance(preferencias, dict):
            self._aviso_preferencias.setText(
                "O núcleo retornou preferências do navegador inválidas."
            )
            return

        bloqueadores = [
            QSignalBlocker(widget)
            for widget in (
                self._usar_interno,
                self._abrir_localhost_auto,
                self._abrir_links_terminal_interno,
                self._buscador_padrao,
            )
        ]
        self._usar_interno.setChecked(
            preferencias.get("usar_interno") is True
        )
        self._abrir_localhost_auto.setChecked(
            preferencias.get("abrir_localhost_auto") is True
        )
        self._abrir_links_terminal_interno.setChecked(
            preferencias.get("abrir_links_terminal_interno") is True
        )
        buscador = preferencias.get("buscador_padrao")
        indice = self._buscador_padrao.findData(buscador)
        if indice >= 0:
            self._buscador_padrao.setCurrentIndex(indice)
        del bloqueadores

    def _salvar_preferencia(self, chave: str, valor: bool | str) -> None:
        salvar = getattr(
            self.navegador, "definir_preferencia_navegador", None
        )
        resultado = (
            salvar(chave, valor)
            if callable(salvar)
            else CapabilityUnavailable(
                "definir_preferencia_navegador",
                "O núcleo não disponibilizou a gravação das preferências.",
            )
        )
        if isinstance(resultado, CapabilityUnavailable):
            self._aviso_preferencias.setText(resultado.message)
            self.atualizar_preferencias()
            return
        self._aviso_preferencias.setText(
            "Preferência salva em configurar.json. Ela vale para novas "
            "solicitações; abas abertas permanecem como estão."
        )

    def atualizar_tema(self, _tema=None) -> None:
        """Usa o tema e a fonte configurados para os painéis da IDE."""
        from CONFIGURA_.gerenciador_tema import tema_global
        from CONFIGURA_.gerenciador_configurar import config_global

        tema = tema_global()
        configuracao = config_global()
        fonte = str(configuracao.obter("ui", "fonte", "hen"))
        tamanho_fonte = configuracao.obter("ui", "tamanho_fonte", "13px")
        try:
            tamanho_fonte = int(
                "".join(
                    caractere
                    for caractere in str(tamanho_fonte)
                    if caractere.isdigit()
                )
                or 13
            )
        except (TypeError, ValueError):
            tamanho_fonte = 13

        fundo = tema.cor("interface.fundo_painel", "#000000")
        fundo_aba = tema.cor("interface.fundo_aba_ativa", "#0F1210")
        texto = tema.cor("interface.texto", "#EDEEF0")
        texto_fraco = tema.cor("interface.texto_fraco", "#7094A1")
        hover = tema.cor("interface.fundo_item_hover", "#1a2e1a")
        borda = tema.cor("interface.contorno_ui", "#52616b")
        selecionado = tema.cor("interface.fundo_item_selecionado", "#1f3d1f")
        self.setStyleSheet(
            "QWidget#terminal_navegador {"
            f" background: {fundo}; color: {texto};"
            f" font-family: '{fonte}'; font-size: {tamanho_fonte}px; }}"
            "QTabWidget::pane {"
            f" background: {fundo}; border: 1px solid {borda}; }}"
            "QTabBar::tab {"
            f" background: {fundo}; color: {texto_fraco};"
            f" border: 1px solid {borda}; padding: 6px 12px; }}"
            "QTabBar::tab:selected {"
            f" background: {fundo_aba}; color: {texto}; }}"
            "QTabBar::tab:hover:!selected {"
            f" background: {hover}; color: {texto}; }}"
            "QPushButton:hover, QToolButton:hover {"
            f" background: {selecionado}; }}"
            "QListWidget, QComboBox {"
            f" background: {fundo}; color: {texto};"
            f" border: 1px solid {borda}; }}"
            "QLabel#navegador_devtools_aviso {"
            f" color: {texto_fraco}; }}"
        )

    def vincular_pagina(self, view: QWebEngineView | None) -> None:
        if view is None or view is self._view_vinculada:
            return
        perfil = getattr(view, "_hen_profile", None)
        if perfil is None:
            return
        if self._view_vinculada is not None:
            try:
                self._view_vinculada.page().setDevToolsPage(None)
            except (RuntimeError, TypeError):
                pass
        if self._pagina_devtools is not None:
            if self._devtools is not None:
                self._devtools.stop()
            self._pagina_devtools.deleteLater()
            self._pagina_devtools = None
        self._view_vinculada = view
        devtools = self._obter_devtools_view()
        self._pagina_devtools = QWebEnginePage(perfil, devtools)
        devtools.setPage(self._pagina_devtools)
        view.page().setDevToolsPage(self._pagina_devtools)

    def _obter_devtools_view(self) -> QWebEngineView:
        if self._devtools is None:
            self._devtools = QWebEngineView(self._devtools_container)
            self._devtools_layout.addWidget(self._devtools)
            self._devtools_aviso.hide()
        return self._devtools

    def atualizar_favoritos(self) -> None:
        self._lista_favoritos.clear()
        favoritos = getattr(self.navegador, "obter_favoritos", lambda: [])()
        for favorito in favoritos:
            url = str(favorito.get("url", ""))
            titulo = str(favorito.get("title", "")).strip() or url
            item = QListWidgetItem(f"{titulo}  —  {url}")
            item.setData(Qt.ItemDataRole.UserRole, url)
            self._lista_favoritos.addItem(item)

    def focar_favoritos(self) -> None:
        self.selecionar_secao("favoritos")

    def _url_selecionada(self) -> str:
        item = self._lista_favoritos.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole) or "") if item else ""

    def _abrir_item(self, item: QListWidgetItem) -> None:
        url = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if url:
            self.navegador.abrir_url(url)

    def _abrir_selecionado(self, *, nova_aba: bool = False) -> None:
        url = self._url_selecionada()
        if url:
            self.navegador.abrir_url(url, nova_aba=nova_aba)

    def _salvar_pagina_atual(self) -> None:
        self.navegador.salvar_favorito_atual()
        self.atualizar_favoritos()
        self.focar_favoritos()

    def _remover_selecionado(self) -> None:
        url = self._url_selecionada()
        if url:
            self.navegador.remover_favorito(url)
            self.atualizar_favoritos()

    def _salvar_idioma(self, indice: int) -> None:
        codigo = str(self._idioma.itemData(indice) or "pt-BR")
        QSettings("hen", "hen_IDE").setValue("navegador/idioma", codigo)
        aplicar = getattr(self.navegador, "definir_idioma", None)
        if callable(aplicar):
            aplicar(codigo)
        self._aviso_preferencias.setText(
            "O idioma das páginas é aplicado imediatamente; a alteração do "
            "idioma do DevTools exige reiniciar a IDE."
        )

    def _salvar_buscador_padrao(self, indice: int) -> None:
        buscador = str(self._buscador_padrao.itemData(indice) or "")
        if buscador:
            self._salvar_preferencia("buscador_padrao", buscador)

    def encerrar(self) -> None:
        if self._devtools is not None:
            self._devtools.stop()
        if self._view_vinculada is not None:
            try:
                self._view_vinculada.page().setDevToolsPage(None)
            except (RuntimeError, TypeError):
                pass
        if self._pagina_devtools is not None:
            self._pagina_devtools.deleteLater()
            self._pagina_devtools = None
        self._view_vinculada = None
