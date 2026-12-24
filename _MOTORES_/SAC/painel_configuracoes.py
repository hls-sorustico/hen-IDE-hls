# 📁 _MOTORES_/SAC/painel_configuracoes.py
"""Preferências globais editáveis do SAC."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from CONFIGURA_ import ARQUIVO_SAC_CONFIG
from .configuracao import (
    CODIGOS_TAG_CABECALHO,
    _ler_json_com_comentarios,
    normalizar_marcador_cabecalho,
    sac_config_global,
)


class PainelConfiguracoesSAC(QWidget):
    """Explorer visual sincronizado com o sac.json global."""

    configuracao_salva = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._config = sac_config_global()
        self._arquivo = os.path.abspath(ARQUIVO_SAC_CONFIG)
        self._construir()
        self._carregar()
        self._iniciar_watcher()

    def _iniciar_watcher(self) -> None:
        self._watcher_ext = QFileSystemWatcher(self)
        self._garantir_watcher_arquivo()
        self._watcher_ext.fileChanged.connect(self._ao_arquivo_alterado)
        self._timer_reload = QTimer(self)
        self._timer_reload.setSingleShot(True)
        self._timer_reload.setInterval(700)
        self._timer_reload.timeout.connect(self._recarregar_externo)

    def _garantir_watcher_arquivo(self) -> None:
        if (
            os.path.isfile(self._arquivo)
            and self._arquivo not in self._watcher_ext.files()
        ):
            self._watcher_ext.addPath(self._arquivo)

    def _ao_arquivo_alterado(self, _caminho: str) -> None:
        self._garantir_watcher_arquivo()
        self._timer_reload.start()

    def _recarregar_externo(self) -> None:
        try:
            dados = _ler_json_com_comentarios(Path(self._arquivo))
            if not isinstance(dados, dict):
                raise ValueError("a raiz do sac.json precisa ser um objeto JSON")
        except (OSError, ValueError) as exc:
            from LOG_.log import log
            log.erro(
                "painel_configuracoes.py",
                "_recarregar_externo",
                f"Não foi possível recarregar {self._arquivo}: {exc}",
            )
            self._status.setText(f"sac.json inválido: {exc}")
            return
        self._config.recarregar()
        self._carregar()
        self._status.setText("Preferências recarregadas de sac.json.")
        self._garantir_watcher_arquivo()

    @staticmethod
    def _texto_lista(valores) -> str:
        return "\n".join(str(valor) for valor in (valores or []))

    @staticmethod
    def _combo_marcador() -> QComboBox:
        combo = QComboBox()
        combo.addItem("Sem marcador", "")
        for codigo in CODIGOS_TAG_CABECALHO:
            combo.addItem(f"#{codigo}:", f"{codigo}:")
            combo.addItem(f"#{codigo};", f"{codigo};")
        return combo

    @staticmethod
    def _selecionar_marcador(combo: QComboBox, valor) -> None:
        marcador = normalizar_marcador_cabecalho(valor)
        indice = combo.findData(marcador)
        combo.setCurrentIndex(indice if indice >= 0 else 0)

    @staticmethod
    def _ler_lista(widget: QPlainTextEdit, *, extensoes: bool = False) -> list[str]:
        valores = []
        for linha in widget.toPlainText().replace(",", "\n").splitlines():
            valor = linha.strip()
            if extensoes and valor and not valor.startswith("."):
                valor = "." + valor
            valor = valor.lower() if extensoes else valor
            if valor and valor not in valores:
                valores.append(valor)
        return valores

    def _construir(self) -> None:
        raiz = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        conteudo = QWidget()
        conteudo_layout = QVBoxLayout(conteudo)
        formulario = QFormLayout()

        self._pastas = QPlainTextEdit()
        self._pastas.setFixedHeight(58)
        self._pastas.setPlaceholderText("Uma pasta por linha")
        self._arquivos = QPlainTextEdit()
        self._arquivos.setFixedHeight(58)
        self._arquivos.setPlaceholderText("Um nome ou padrão por linha")
        self._extensoes_indice = QPlainTextEdit()
        self._extensoes_indice.setFixedHeight(58)
        self._extensoes_indice.setPlaceholderText(".py\n.md\n.js")
        self._extensoes_documentacao = QPlainTextEdit()
        self._extensoes_documentacao.setFixedHeight(58)
        self._extensoes_documentacao.setPlaceholderText(".py\n.md\n.html")
        self._min_arquivos = QSpinBox()
        self._min_arquivos.setRange(1, 10000)
        self._limite_funcao = QSpinBox()
        self._limite_funcao.setRange(1, 100000)
        self._limite_arquivo = QSpinBox()
        self._limite_arquivo.setRange(1, 1000000)
        self._limite_pasta = QSpinBox()
        self._limite_pasta.setRange(1, 100000)
        self._alertas_diagnostico = {
            "alertar_arquivos_grandes": QCheckBox(
                "Avisar sobre arquivos Python grandes"
            ),
            "alertar_funcoes_longas": QCheckBox(
                "Avisar sobre funções longas"
            ),
            "alertar_funcoes_nao_chamadas": QCheckBox(
                "Avisar sobre funções sem referência estática (heurística)"
            ),
            "alertar_dependencias_circulares": QCheckBox(
                "Avisar sobre dependências circulares"
            ),
            "alertar_pastas_grandes": QCheckBox(
                "Avisar sobre pastas com muitos arquivos Python"
            ),
            "alertar_modulos_sem_init": QCheckBox(
                "Informar pastas sem __init__.py"
            ),
        }
        self._cab_nome = QCheckBox("Inserir nome do arquivo no topo")
        self._cab_marcador = self._combo_marcador()
        self._cab_texto = QPlainTextEdit()
        self._cab_texto.setFixedHeight(76)
        self._cab_texto.setPlaceholderText("Texto opcional para o topo dos arquivos")
        self._cab_extensoes = QPlainTextEdit()
        self._cab_extensoes.setFixedHeight(58)
        self._cab_extensoes.setPlaceholderText(".py\n.txt\n.md\n.hen")
        self._cab_aviso = QLabel(
            "A extensão .json só é processada se adicionada à lista; "
            "comentários podem invalidar o JSON."
        )
        self._cab_aviso.setWordWrap(True)
        self._status = QLabel()
        self._salvar = QPushButton("Salvar preferências")
        self._salvar.clicked.connect(self._salvar_preferencias)

        formulario.addRow("Pastas ignoradas", self._pastas)
        formulario.addRow("Arquivos ignorados", self._arquivos)
        formulario.addRow("Extensões indexadas", self._extensoes_indice)
        formulario.addRow("Extensões documentadas", self._extensoes_documentacao)
        formulario.addRow("Mínimo de arquivos por pasta", self._min_arquivos)
        formulario.addRow("Limite de linhas por função", self._limite_funcao)
        formulario.addRow("Limite de linhas por arquivo Python", self._limite_arquivo)
        formulario.addRow("Limite de arquivos Python por pasta", self._limite_pasta)
        for alerta in self._alertas_diagnostico.values():
            formulario.addRow("", alerta)
        formulario.addRow("Nome do arquivo no cabeçalho", self._cab_nome)
        formulario.addRow("Realce visual", self._cab_marcador)
        formulario.addRow("Texto do cabeçalho", self._cab_texto)
        formulario.addRow("Extensões processadas", self._cab_extensoes)
        formulario.addRow("", self._cab_aviso)
        conteudo_layout.addLayout(formulario)
        conteudo_layout.addStretch(1)
        scroll.setWidget(conteudo)
        raiz.addWidget(scroll, 1)
        raiz.addWidget(self._salvar)
        raiz.addWidget(self._status)

    def _carregar(self) -> None:
        cfg = self._config
        pastas = set(cfg.obter("indice", "pastas_ignorar", []))
        pastas.update(cfg.obter("formatar", "pastas_ignorar", []))
        self._pastas.setPlainText(self._texto_lista(sorted(pastas)))
        self._arquivos.setPlainText(
            self._texto_lista(cfg.obter("formatar", "arquivos_ignorar", []))
        )
        self._extensoes_indice.setPlainText(
            self._texto_lista(cfg.obter("indice", "extensoes_texto", []))
        )
        self._extensoes_documentacao.setPlainText(
            self._texto_lista(
                cfg.obter("documentador", "extensoes_docaveis", [])
            )
        )
        self._min_arquivos.setValue(
            int(cfg.obter("documentador", "min_arquivos_pasta", 1))
        )
        self._limite_funcao.setValue(
            int(cfg.obter("diagnostico", "limite_linhas_funcao", 50))
        )
        self._limite_arquivo.setValue(
            int(cfg.obter("diagnostico", "limite_linhas_arquivo", 500))
        )
        self._limite_pasta.setValue(
            int(cfg.obter("diagnostico", "limite_arquivos_pasta", 20))
        )
        for chave, widget in self._alertas_diagnostico.items():
            widget.setChecked(
                bool(cfg.obter("diagnostico", chave, True))
            )
        self._cab_nome.setChecked(bool(cfg.obter("cabecalhos", "nome", True)))
        self._selecionar_marcador(
            self._cab_marcador,
            cfg.obter("cabecalhos", "marcador", "ao:"),
        )
        texto = cfg.obter("cabecalhos", "texto", "")
        self._cab_texto.setPlainText(texto if isinstance(texto, str) else "")
        extensoes = cfg.obter(
            "cabecalhos",
            "extensoes",
            [".hen", ".py", ".txt", ".md", ".html", ".js"],
        )
        self._cab_extensoes.setPlainText(self._texto_lista(extensoes))

    def _salvar_preferencias(self) -> None:
        pastas = self._ler_lista(self._pastas)
        try:
            self._config.salvar({
                "indice": {
                    "pastas_ignorar": pastas,
                    "extensoes_texto": self._ler_lista(
                        self._extensoes_indice, extensoes=True
                    ),
                },
                "formatar": {
                    "pastas_ignorar": pastas,
                    "arquivos_ignorar": self._ler_lista(self._arquivos),
                },
                "documentador": {
                    "extensoes_docaveis": self._ler_lista(
                        self._extensoes_documentacao, extensoes=True
                    ),
                    "min_arquivos_pasta": self._min_arquivos.value(),
                },
                "diagnostico": {
                    "limite_linhas_funcao": self._limite_funcao.value(),
                    "limite_linhas_arquivo": self._limite_arquivo.value(),
                    "limite_arquivos_pasta": self._limite_pasta.value(),
                    **{
                        chave: widget.isChecked()
                        for chave, widget in self._alertas_diagnostico.items()
                    },
                },
                "cabecalhos": {
                    "nome": self._cab_nome.isChecked(),
                    "marcador": self._cab_marcador.currentData() or False,
                    "texto": self._cab_texto.toPlainText(),
                    "extensoes": self._ler_lista(
                        self._cab_extensoes, extensoes=True
                    ),
                },
            })
        except (OSError, TypeError, ValueError) as exc:
            from LOG_.log import log
            log.erro(
                "painel_configuracoes.py",
                "_salvar_preferencias",
                f"Não foi possível salvar {self._arquivo}: {exc}",
            )
            self._status.setText(f"Falha ao salvar sac.json: {exc}")
            return

        self._watcher_ext.removePath(self._arquivo)
        self._garantir_watcher_arquivo()
        self._status.setText("Preferências salvas em sac.json.")
        self.configuracao_salva.emit(self._arquivo)


