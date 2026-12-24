"""Contêiner das opções de distribuição do projeto."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QTabWidget, QVBoxLayout, QWidget

from COMPARTILHADO_.UTILITARIOS.icones import icone_tema


class PainelDist(QWidget):
    """Agrupa os painéis de Executável, Release e APK."""

    abrir_executavel_config = Signal(str)
    abrir_release_config = Signal(str)

    def __init__(
        self,
        painel_executavel: QWidget,
        painel_release: QWidget,
        painel_apk: QWidget,
        parent=None,
    ):
        super().__init__(parent)
        self._painel_executavel = painel_executavel
        self._painel_release = painel_release
        self._painel_apk = painel_apk

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._abas = QTabWidget(self)
        self._abas.addTab(
            painel_executavel,
            icone_tema("mdi.package-variant-closed"),
            "Executável",
        )
        self._abas.addTab(
            painel_release,
            icone_tema("mdi.github"),
            "Release",
        )
        self._abas.addTab(
            painel_apk,
            icone_tema("mdi.android"),
            "APK",
        )
        layout.addWidget(self._abas)

        self._conectar_sinal(
            painel_executavel,
            "abrir_executavel_config",
            self.abrir_executavel_config,
        )
        self._conectar_sinal(
            painel_release,
            "abrir_release_config",
            self.abrir_release_config,
        )

    @staticmethod
    def _conectar_sinal(painel, nome: str, destino) -> None:
        sinal = getattr(painel, nome, None)
        if sinal is not None and callable(getattr(sinal, "connect", None)):
            sinal.connect(destino)

    @property
    def executavel(self):
        return self._painel_executavel

    @property
    def release(self):
        return self._painel_release

    @property
    def apk(self):
        return self._painel_apk

    def mostrar_executavel(self) -> None:
        self._abas.setCurrentWidget(self._painel_executavel)

    def mostrar_release(self) -> None:
        self._abas.setCurrentWidget(self._painel_release)

    def mostrar_apk(self) -> None:
        self._abas.setCurrentWidget(self._painel_apk)

    def set_projeto(self, caminho: str | None) -> None:
        for painel in (
            self._painel_executavel,
            self._painel_release,
            self._painel_apk,
        ):
            setter = getattr(painel, "set_projeto", None)
            if callable(setter):
                setter(caminho)

    def atualizar_tema(self, tema: dict | None = None) -> None:
        for painel in (
            self._painel_executavel,
            self._painel_release,
            self._painel_apk,
        ):
            atualizar = getattr(painel, "atualizar_tema", None)
            if callable(atualizar):
                atualizar(tema)
