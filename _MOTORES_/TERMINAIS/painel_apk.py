"""Painel inicial de distribuição Android via APK."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class PainelApk(QWidget):
    """Placeholder para a futura configuração e geração do APK Android."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        titulo = QLabel("DISTRIBUIÇÃO ANDROID (APK)")
        titulo.setStyleSheet("font-weight: bold; font-size: 12px;")
        layout.addWidget(titulo)

        descricao = QLabel(
            "Este painel está preparado. A configuração e a geração do "
            "aplicativo Android serão implementadas futuramente."
        )
        descricao.setWordWrap(True)
        descricao.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.addWidget(descricao)
        layout.addStretch(1)
