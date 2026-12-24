# 📁 _NUCLEO_/APP/navegador_host_adapter.py
"""Adaptador da MainWindow para o contrato opcional NavegadorHost."""

from __future__ import annotations

import os
import shlex

from COMPARTILHADO_.THREAD.diagnostico_workers import event
from _NUCLEO_.APP.browser_address import (
    DEFAULT_SEARCH_ENGINE,
    SEARCH_ENGINES,
    is_http_url,
    normalizar_url_servidor_local,
    resolve_browser_address,
)
from _NUCLEO_.APP.browser_context import preparar_contexto_pagina
from _NUCLEO_.contratos import (
    CapabilityUnavailable,
    EditorActionResult,
    MotorAusente,
)


class LegacyMainWindowNavegadorHost:
    """Carrega o navegador sob demanda e o hospeda nas abas centrais."""

    def __init__(self, window: object):
        self._window = window
        self._painel = None
        self._terminal_navegador = None
        self._barra_oculta_por_navegador = False
        self._encerrado = False
        self._abertura_agendada = False
        self._url_abertura_pendente: tuple[str, bool] | None = None
        self._terminal_navegador_indice_anterior: int | None = None
        self._html_preview_server = None

    def _motor_ativo(self) -> bool:
        loader = getattr(self._window, "_motor_loader", None)
        consultar = getattr(loader, "motor_ativo", None)
        if not callable(consultar):
            return False
        try:
            return bool(consultar("NAVEGADOR"))
        except (KeyError, ValueError):
            return False

    @staticmethod
    def _config_navegador(chave: str, padrao: bool) -> bool:
        from CONFIGURA_.gerenciador_configurar import config_global

        valor = config_global().obter("navegador", chave, padrao)
        return valor if isinstance(valor, bool) else padrao

    def obter_preferencias_navegador(
        self,
    ) -> dict[str, bool | str]:
        from CONFIGURA_.gerenciador_configurar import config_global

        config = config_global()
        preferencias: dict[str, bool | str] = {}
        for chave, padrao in (
            ("usar_interno", True),
            ("abrir_localhost_auto", True),
            ("abrir_links_terminal_interno", True),
        ):
            valor = config.obter("navegador", chave, padrao)
            preferencias[chave] = valor if isinstance(valor, bool) else padrao

        buscador = config.obter(
            "navegador", "buscador_padrao", DEFAULT_SEARCH_ENGINE
        )
        preferencias["buscador_padrao"] = (
            buscador
            if isinstance(buscador, str) and buscador in SEARCH_ENGINES
            else DEFAULT_SEARCH_ENGINE
        )
        return preferencias

    def definir_preferencia_navegador(
        self, chave: str, valor: bool | str
    ) -> EditorActionResult:
        if chave in {
            "usar_interno",
            "abrir_localhost_auto",
            "abrir_links_terminal_interno",
        }:
            valido = isinstance(valor, bool)
        elif chave == "buscador_padrao":
            valido = isinstance(valor, str) and valor in SEARCH_ENGINES
        else:
            valido = False
        if not valido:
            return CapabilityUnavailable(
                "definir_preferencia_navegador",
                "A preferência do navegador não é válida.",
            )

        from CONFIGURA_.gerenciador_configurar import config_global

        salvar = getattr(config_global(), "atualizar_preferencia", None)
        if not callable(salvar) or not salvar("navegador", chave, valor):
            mensagem = (
                "Não foi possível salvar a preferência em configurar.json."
            )
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable(
                "definir_preferencia_navegador", mensagem
            )
        return None

    @staticmethod
    def _webengine_indisponivel(erro: BaseException) -> bool:
        pendentes = [erro]
        vistos: set[int] = set()
        while pendentes:
            atual = pendentes.pop()
            if id(atual) in vistos:
                continue
            vistos.add(id(atual))
            if isinstance(atual, ModuleNotFoundError):
                nome = getattr(atual, "name", "") or ""
                if nome == "PySide6.QtWebEngine" or nome.startswith(
                    "PySide6.QtWebEngine."
                ) or nome.startswith(
                    "PySide6.QtWebEngineCore"
                ) or nome.startswith(
                    "PySide6.QtWebEngineWidgets"
                ):
                    return True
            if isinstance(atual, ImportError) and "QtWebEngine" in str(atual):
                return True
            erro_aninhado = getattr(atual, "erro", None)
            if isinstance(erro_aninhado, BaseException):
                pendentes.append(erro_aninhado)
            causa = atual.__cause__
            if causa is not None:
                pendentes.append(causa)
        return False

    def show_status(
        self, mensagem: str, timeout_ms: int = 0
    ) -> EditorActionResult:
        barra = getattr(self._window, "statusBar", None)
        if not callable(barra):
            return CapabilityUnavailable(
                "show_status", "A janela não oferece uma barra de status."
            )
        try:
            if timeout_ms:
                barra().showMessage(mensagem, timeout_ms)
            else:
                barra().showMessage(mensagem)
        except (AttributeError, RuntimeError, TypeError) as exc:
            return CapabilityUnavailable(
                "show_status", f"Não foi possível apresentar a mensagem: {exc}"
            )
        return None

    def _criar_painel(self, initial_url: str | None = None):
        if self._painel is not None:
            try:
                self._painel.objectName()
                return self._painel
            except RuntimeError:
                self._painel = None
        loader = getattr(self._window, "_motor_loader", None)
        carregar = getattr(loader, "carregar_modulo", None)
        if not callable(carregar):
            raise RuntimeError("O carregador de motores não está disponível.")
        self._configurar_idioma_chromium()
        modulo = carregar("NAVEGADOR", "painel_navegador")
        painel = modulo.PainelNavegador(
            host=self, initial_url=initial_url
        )
        painel.setObjectName("painel_navegador")
        painel.destroyed.connect(
            lambda *_args, widget=painel: self._ao_destruir_painel(widget)
        )
        sinal_contexto = getattr(painel, "contexto_ia_solicitado", None)
        conectar_contexto = getattr(sinal_contexto, "connect", None)
        if callable(conectar_contexto):
            conectar_contexto(
                lambda contexto, widget=painel:
                    self._ao_contexto_ia_solicitado(widget, contexto)
            )
        self._painel = painel
        tabs = getattr(self._window, "tabs", None)
        aba_fechada = getattr(tabs, "aba_fechada", None)
        conectar = getattr(aba_fechada, "connect", None)
        if callable(conectar):
            conectar(self._ao_fechar_aba)
        return painel

    def _ao_destruir_painel(self, widget=None) -> None:
        if widget is self._painel:
            self._painel = None

    def _ao_fechar_aba(self, widget) -> None:
        if widget is self._painel:
            terminal_tabs = getattr(self._window, "terminal_tabs", None)
            fechar_terminal = getattr(
                terminal_tabs, "fechar_aba_navegador", None
            )
            if callable(fechar_terminal):
                fechar_terminal()
            self._painel = None
            self._terminal_navegador = None

    @staticmethod
    def _configurar_idioma_chromium() -> None:
        """Define o locale do Chromium antes da primeira página WebEngine."""
        try:
            from PySide6.QtCore import QSettings

            idioma = str(
                QSettings("hen", "hen_IDE").value(
                    "navegador/idioma", "pt-BR"
                )
            )
        except (ImportError, RuntimeError, TypeError):
            idioma = "pt-BR"
        flags = shlex.split(
            os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
        )
        flags = [flag for flag in flags if not flag.startswith("--lang=")]
        flags.append(f"--lang={idioma}")
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = shlex.join(flags)

    def _abrir_terminal_navegador(self, secao: str = "devtools"):
        terminal_tabs = getattr(self._window, "terminal_tabs", None)
        abrir = getattr(terminal_tabs, "abrir_aba_navegador", None)
        if not callable(abrir):
            return None
        painel = abrir(self._painel, secao=secao)
        if painel is None:
            return None
        self._terminal_navegador = painel
        mostrar = getattr(terminal_tabs, "show", None)
        if callable(mostrar):
            mostrar()
        splitter = getattr(self._window, "_splitter_col2", None)
        if splitter is not None:
            tamanhos = splitter.sizes()
            if len(tamanhos) > 1 and tamanhos[1] < 120:
                total = max(
                    sum(tamanhos),
                    splitter.height(),
                    getattr(self._window, "height", lambda: 0)() - 220,
                    500,
                )
                splitter.setSizes(
                    [int(total * 0.66), int(total * 0.34)]
                )
        return painel

    def atualizar_favoritos(self, *, focar: bool = False) -> None:
        if self._terminal_navegador is None and not focar:
            return
        secao_atual = getattr(
            self._terminal_navegador, "secao_atual", "devtools"
        )
        painel_terminal = self._abrir_terminal_navegador(
            "favoritos" if focar else secao_atual
        )
        if painel_terminal is not None:
            atualizar = getattr(painel_terminal, "atualizar_favoritos", None)
            if callable(atualizar):
                atualizar()
            if focar:
                selecionar = getattr(painel_terminal, "focar_favoritos", None)
                if callable(selecionar):
                    selecionar()

    def vincular_devtools(self, view) -> None:
        terminal = self._terminal_navegador
        vincular = getattr(terminal, "vincular_pagina", None)
        if callable(vincular):
            vincular(view)

    def executar_acao(self, acao: str) -> None:
        executar = getattr(self._painel, "executar_acao", None)
        if not callable(executar):
            self.show_status("Abra uma página no navegador primeiro.", 4000)
            return
        executar(acao)

    def solicitar_contexto_pagina_ia(self) -> EditorActionResult:
        if not self._motor_ativo():
            return CapabilityUnavailable(
                "solicitar_contexto_pagina_ia",
                "O motor NAVEGADOR está desativado no perfil ativo.",
            )
        painel = self._painel
        solicitar = getattr(painel, "solicitar_contexto_ia", None)
        if not callable(solicitar):
            return CapabilityUnavailable(
                "solicitar_contexto_pagina_ia",
                "Nenhuma página web está aberta no navegador.",
            )
        try:
            return solicitar()
        except (RuntimeError, TypeError) as exc:
            mensagem = f"Não foi possível solicitar o contexto da página: {exc}"
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("solicitar_contexto_pagina_ia", mensagem)

    def _ao_contexto_ia_solicitado(self, painel, contexto: object) -> None:
        if self._encerrado or painel is not self._painel:
            return
        preparado = preparar_contexto_pagina(contexto)
        if isinstance(preparado, CapabilityUnavailable):
            resultado = preparado
        else:
            titulo, conteudo = preparado
            inteligencia = getattr(self._window, "_intelligence_host", None)
            anexar = getattr(inteligencia, "anexar_contexto_chat", None)
            if not callable(anexar):
                resultado = CapabilityUnavailable(
                    "anexar_contexto_pagina",
                    "O serviço de anexos do painel da IA não está disponível.",
                )
            else:
                try:
                    resultado = anexar(
                        "pagina_web",
                        titulo,
                        conteudo=conteudo,
                        focar_input=True,
                    )
                except (RuntimeError, TypeError, ValueError) as exc:
                    resultado = CapabilityUnavailable(
                        "anexar_contexto_pagina",
                        f"Não foi possível anexar o contexto à IA: {exc}",
                    )
        finalizar = getattr(painel, "finalizar_contexto_ia", None)
        if callable(finalizar):
            finalizar(resultado)
        if isinstance(resultado, CapabilityUnavailable):
            self.show_status(resultado.message, 5000)

    def alternar_devtools(self, mostrar: bool) -> None:
        terminal = self._abrir_terminal_navegador(
            "devtools" if mostrar else "favoritos"
        )
        if terminal is None:
            self.show_status(
                "Não foi possível abrir as ferramentas do navegador.", 5000
            )
            return
        self.vincular_devtools(
            getattr(self._painel, "view_atual", lambda: None)()
        )

    def alternar_terminal_navegador(self) -> EditorActionResult:
        """Seleciona ou alterna a aba inferior de ferramentas do navegador."""
        tabs = getattr(self._window, "terminal_tabs", None)
        if tabs is None:
            mensagem = "O painel inferior não está disponível."
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable(
                "alternar_terminal_navegador", mensagem
            )
        obter = getattr(tabs, "obter_aba_navegador", None)
        terminal = obter() if callable(obter) else self._terminal_navegador
        atual = getattr(tabs, "currentWidget", lambda: None)()
        if terminal is not None and atual is terminal:
            indice_anterior = self._terminal_navegador_indice_anterior
            definir_indice = getattr(tabs, "setCurrentIndex", None)
            if (
                indice_anterior is not None
                and indice_anterior >= 0
                and indice_anterior < tabs.count()
                and callable(definir_indice)
            ):
                definir_indice(indice_anterior)
                self._terminal_navegador_indice_anterior = None
                return None
            return None

        indice_atual = getattr(tabs, "currentIndex", lambda: -1)()
        if terminal is None or atual is not terminal:
            self._terminal_navegador_indice_anterior = (
                indice_atual if indice_atual >= 0 else None
            )
        terminal = self._abrir_terminal_navegador("devtools")
        if terminal is None:
            mensagem = "Não foi possível abrir as ferramentas do navegador."
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable(
                "alternar_terminal_navegador", mensagem
            )
        self.vincular_devtools(
            getattr(self._painel, "view_atual", lambda: None)()
        )
        return None

    def focar_omnibox(self) -> None:
        campo = getattr(self._painel, "_endereco", None)
        if campo is not None:
            campo.setFocus()
            campo.selectAll()

    def _agendar_inicializacao_webengine(
        self, painel, *, focar_omnibox: bool = False
    ) -> None:
        pronto = getattr(painel, "_webengine_ready", None)
        if pronto is True:
            if focar_omnibox:
                self.focar_omnibox()
            return
        inicializar = getattr(painel, "inicializar_webengine", None)
        if not callable(inicializar):
            if focar_omnibox:
                self.focar_omnibox()
            return
        if getattr(painel, "_hen_webengine_init_scheduled", False):
            if focar_omnibox:
                sinal = getattr(painel, "webengine_pronto", None)
                conectar = getattr(sinal, "connect", None)
                if callable(conectar):
                    conectar(self.focar_omnibox)
            return

        painel._hen_webengine_init_scheduled = True
        sinal = getattr(painel, "webengine_pronto", None)
        conectar = getattr(sinal, "connect", None)
        if focar_omnibox and callable(conectar):
            conectar(self.focar_omnibox)
        from PySide6.QtCore import QTimer
        from time import perf_counter

        inicio = perf_counter()
        event(
            "BROWSER_ENGINE_INIT_SCHEDULED",
            component="NAVEGADOR",
            task="browser-engine-init",
            pipeline_stage="WEBENGINE_INIT",
            delay_ms=180,
        )

        def inicializar_depois_de_exibir() -> None:
            if self._encerrado:
                return
            event(
                "BROWSER_ENGINE_INIT_START",
                component="NAVEGADOR",
                task="browser-engine-init",
                pipeline_stage="WEBENGINE_INIT",
            )
            try:
                inicializar()
            except Exception as exc:
                painel._hen_webengine_init_scheduled = False
                event(
                    "BROWSER_ENGINE_INIT_FAILED",
                    component="NAVEGADOR",
                    task="browser-engine-init",
                    pipeline_stage="WEBENGINE_INIT",
                    error_type=type(exc).__name__,
                )
                self.show_status(
                    "O navegador não pôde ser inicializado. "
                    "Consulte o log para detalhes.",
                    7000,
                )
                return
            event(
                "BROWSER_ENGINE_INIT_READY",
                component="NAVEGADOR",
                task="browser-engine-init",
                pipeline_stage="WEBENGINE_INIT",
                duration_ms=round((perf_counter() - inicio) * 1000, 1),
            )

        QTimer.singleShot(180, inicializar_depois_de_exibir)

    def abrir_ou_focar(self) -> EditorActionResult:
        """Abre/reutiliza a aba central e foca a barra de endereço."""
        if not self._motor_ativo():
            mensagem = "O motor NAVEGADOR está desativado no perfil ativo."
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_ou_focar", mensagem)

        if self._painel is None:
            if self._abertura_agendada:
                return None
            if self._agendar_abertura_inicial("", False):
                return None
        try:
            painel = self._criar_painel()
            abas = getattr(self._window, "tabs", None)
            hospedar = getattr(abas, "abrir_aba_navegador", None)
            if not callable(hospedar):
                raise RuntimeError("As abas centrais não estão disponíveis.")
            hospedar(painel)
            self.sincronizar_aba_ativa()
            self._agendar_inicializacao_webengine(
                painel, focar_omnibox=True
            )
            return None
        except Exception as exc:
            mensagem = f"O navegador não pôde ser aberto: {exc}"
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_ou_focar", mensagem)

    def aba_ativa(self) -> bool:
        tabs = getattr(self._window, "tabs", None)
        atual = getattr(tabs, "currentWidget", None)
        return (
            callable(atual)
            and atual() is self._painel
            and self._painel is not None
        )

    def sincronizar_aba_ativa(self, *_args) -> None:
        barra = getattr(self._window, "_barra_central", None)
        if self.aba_ativa():
            if barra is not None:
                barra.hide()
                self._barra_oculta_por_navegador = True
            terminal = self._terminal_navegador
            if terminal is not None:
                self.vincular_devtools(
                    getattr(self._painel, "view_atual", lambda: None)()
                )
            return
        if barra is not None and self._barra_oculta_por_navegador:
            self._barra_oculta_por_navegador = False
            if getattr(barra, "modo_atual", None) is not None:
                barra.show()

    def sincronizar_url(self, url: str) -> None:
        """Mantido para compatibilidade; a URL pertence à barra do navegador."""
        if self.aba_ativa() and self._painel is not None:
            atualizar = getattr(self._painel, "_atualizar_barra_endereco", None)
            if callable(atualizar):
                atualizar(url)

    def atualizar_tema(self, tema=None) -> None:
        for painel in (self._painel, self._terminal_navegador):
            atualizar = getattr(painel, "atualizar_tema", None)
            if callable(atualizar):
                atualizar(tema)

    def atualizar_configuracao(self) -> None:
        """Reaplica dimensões da barra quando configurar.json é recarregado."""
        self.atualizar_tema()
        sincronizar = getattr(
            self._painel, "sincronizar_preferencias_navegador", None
        )
        if callable(sincronizar):
            sincronizar()
        atualizar = getattr(
            self._terminal_navegador, "atualizar_preferencias", None
        )
        if callable(atualizar):
            atualizar()

    def _agendar_abertura_inicial(
        self, target: str, nova_aba: bool
    ) -> bool:
        """Deixa a barra e a IDE redesenharem antes de carregar o WebEngine."""
        try:
            from PySide6.QtCore import QCoreApplication, QTimer
        except ImportError:
            return False
        if QCoreApplication.instance() is None:
            return False

        self._url_abertura_pendente = (target, nova_aba)
        if not self._abertura_agendada:
            self._abertura_agendada = True
            event(
                "BROWSER_OPEN_SCHEDULED",
                component="NAVEGADOR",
                task="browser-open",
                pipeline_stage="OPEN",
            )
            self.show_status("Abrindo navegador…", 0)
            QTimer.singleShot(40, self._abrir_url_pendente)
        return True

    def _abrir_url_pendente(self) -> None:
        self._abertura_agendada = False
        if self._encerrado:
            self._url_abertura_pendente = None
            return
        pendente = self._url_abertura_pendente
        self._url_abertura_pendente = None
        if pendente is not None:
            self._abrir_url_imediato(*pendente)

    def _abrir_url_imediato(
        self, target: str, nova_aba: bool
    ) -> EditorActionResult:
        painel_existia = self._painel is not None
        event(
            "BROWSER_OPEN_START",
            component="NAVEGADOR",
            task="browser-open",
            pipeline_stage="OPEN",
            reused_panel=painel_existia,
        )
        try:
            painel = self._criar_painel(
                None if painel_existia else target
            )
            abas = getattr(self._window, "tabs", None)
            hospedar = getattr(abas, "abrir_aba_navegador", None)
            if not callable(hospedar):
                event(
                    "BROWSER_OPEN_UNAVAILABLE",
                    component="NAVEGADOR",
                    task="browser-open",
                    pipeline_stage="OPEN",
                    reason="central_tabs_missing",
                )
                return CapabilityUnavailable(
                    "abrir_url",
                    "As abas centrais do editor não estão disponíveis.",
                )
            hospedar(painel)
            self._agendar_inicializacao_webengine(painel)
            self.sincronizar_aba_ativa()
            if getattr(painel, "_webengine_ready", None) is False:
                if target and painel_existia:
                    resultado = painel.abrir_url(
                        target, nova_aba=nova_aba
                    )
                else:
                    resultado = None
                if target and not painel_existia:
                    painel._initial_url = target
                if target:
                    sinal_pronto = getattr(painel, "webengine_pronto", None)
                    conectar_pronto = getattr(sinal_pronto, "connect", None)
                    focar = getattr(painel, "focar_pagina_ativa", None)
                    if callable(conectar_pronto) and callable(focar):
                        conectar_pronto(focar)
            else:
                resultado = (
                    painel.abrir_url(target, nova_aba=nova_aba)
                    if painel_existia
                    else None
                )
            if isinstance(resultado, CapabilityUnavailable):
                event(
                    "BROWSER_OPEN_UNAVAILABLE",
                    component="NAVEGADOR",
                    task="browser-open",
                    pipeline_stage="OPEN",
                    reason="page_navigation_unavailable",
                )
                self.show_status(resultado.message, 5000)
                return resultado

            terminal_tabs = getattr(self._window, "terminal_tabs", None)
            obter_terminal = getattr(
                terminal_tabs, "obter_aba_navegador", None
            )
            terminal_existente = (
                obter_terminal()
                if callable(obter_terminal)
                else self._terminal_navegador
            )
            terminal = terminal_existente or self._terminal_navegador
            if terminal is not None:
                self._terminal_navegador = terminal
                is_visible = getattr(terminal_tabs, "isVisible", None)
                secao = getattr(terminal, "secao_atual", "")
                if (
                    callable(is_visible)
                    and is_visible()
                    and secao == "devtools"
                ):
                    self.vincular_devtools(
                        getattr(painel, "view_atual", lambda: None)()
                    )
            if getattr(painel, "_webengine_ready", None) is not False:
                focar = getattr(painel, "focar_pagina_ativa", None)
                if callable(focar):
                    focar()
            status_bar = getattr(self._window, "statusBar", None)
            if callable(status_bar):
                limpar = getattr(status_bar(), "clearMessage", None)
                if callable(limpar):
                    limpar()
            event(
                "BROWSER_OPEN_READY",
                component="NAVEGADOR",
                task="browser-open",
                pipeline_stage="OPEN",
            )
            return resultado
        except Exception as exc:
            event(
                "BROWSER_OPEN_FAILED",
                component="NAVEGADOR",
                task="browser-open",
                pipeline_stage="OPEN",
                error_type=type(exc).__name__,
            )
            motivo = f"O navegador não pôde ser aberto: {exc}"
            self.show_status(motivo, 5000)
            return CapabilityUnavailable("abrir_url", motivo)

    def abrir_url(
        self, url: str, nova_aba: bool = False
    ) -> EditorActionResult:
        from CONFIGURA_.gerenciador_configurar import config_global

        buscador = config_global().obter(
            "navegador", "buscador_padrao", DEFAULT_SEARCH_ENGINE
        )
        if not isinstance(buscador, str) or buscador not in SEARCH_ENGINES:
            buscador = DEFAULT_SEARCH_ENGINE

        target = resolve_browser_address(
            url,
            buscador,
            search_if_invalid=True,
        )
        if target is None:
            event(
                "BROWSER_OPEN_REJECTED",
                component="NAVEGADOR",
                task="browser-open",
                pipeline_stage="OPEN",
                reason="invalid_address",
            )
            return CapabilityUnavailable(
                "abrir_url", "Digite um endereço HTTP(S) válido."
            )
        if not self._motor_ativo():
            event(
                "BROWSER_OPEN_UNAVAILABLE",
                component="NAVEGADOR",
                task="browser-open",
                pipeline_stage="OPEN",
                reason="motor_disabled",
            )
            return CapabilityUnavailable(
                "abrir_url",
                "O motor NAVEGADOR está desativado no perfil ativo.",
            )
        if self._painel is None and self._agendar_abertura_inicial(
            target, nova_aba
        ):
            return None
        return self._abrir_url_imediato(target, nova_aba)

    def abrir_url_local_dev(self, url: str) -> EditorActionResult:
        """Abre ou atualiza uma origem local em segundo plano, sem fallback externo."""
        if not self._config_navegador("usar_interno", True) or not (
            self._config_navegador("abrir_localhost_auto", True)
        ):
            return None
        normalizada = normalizar_url_servidor_local(url)
        if normalizada is None:
            mensagem = "A URL detectada não é um servidor local HTTP(S) válido."
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_url_local_dev", mensagem)
        target, _origem = normalizada
        if not self._motor_ativo():
            mensagem = (
                "Servidor local detectado; o NAVEGADOR interno está "
                "desativado ou indisponível."
            )
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_url_local_dev", mensagem)

        try:
            painel = self._criar_painel(
                target if self._painel is None else None
            )
            abas = getattr(self._window, "tabs", None)
            hospedar = getattr(
                abas, "abrir_aba_navegador_em_segundo_plano", None
            )
            if not callable(hospedar):
                mensagem = (
                    "As abas centrais não permitem abrir o navegador "
                    "em segundo plano."
                )
                self.show_status(mensagem, 5000)
                return CapabilityUnavailable("abrir_url_local_dev", mensagem)
            hospedar(painel)
            self._agendar_inicializacao_webengine(painel)
            if getattr(painel, "_webengine_ready", None) is False:
                painel._initial_url = target
                return None
            resultado = painel.abrir_url_local_dev(target)
            if isinstance(resultado, CapabilityUnavailable):
                self.show_status(resultado.message, 5000)
                return resultado
            return None
        except Exception as exc:
            mensagem = f"O servidor local não pôde ser aberto no navegador: {exc}"
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_url_local_dev", mensagem)

    def abrir_url_de_terminal(self, url: str) -> EditorActionResult:
        """Encaminha clique de terminal ao navegador interno ou fallback externo."""
        if not is_http_url(url):
            mensagem = "Só é possível abrir endereços HTTP(S) válidos."
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_url_de_terminal", mensagem)
        if (
            not self._config_navegador("usar_interno", True)
            or not self._config_navegador(
                "abrir_links_terminal_interno", True
            )
            or not self._motor_ativo()
        ):
            return self.abrir_url_externo(url)

        try:
            self._criar_painel()
        except Exception as exc:
            if isinstance(exc, MotorAusente) or self._webengine_indisponivel(exc):
                return self.abrir_url_externo(url)
            mensagem = f"O navegador interno não pôde ser carregado: {exc}"
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_url_de_terminal", mensagem)
        return self.abrir_url(url)

    def abrir_url_externo(self, url: str) -> EditorActionResult:
        """Abre somente URLs HTTP(S) no navegador configurado pelo sistema."""
        if not is_http_url(url):
            mensagem = "Só é possível abrir endereços HTTP(S) válidos."
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_url_externo", mensagem)

        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            abriu = QDesktopServices.openUrl(QUrl(url))
        except (ImportError, RuntimeError, TypeError, ValueError) as exc:
            mensagem = f"Não foi possível abrir o navegador externo: {exc}"
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_url_externo", mensagem)

        if not abriu:
            mensagem = "O sistema não conseguiu abrir o navegador externo."
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_url_externo", mensagem)
        return None

    def abrir_arquivo_html(self, path: str) -> EditorActionResult:
        """Serve a pasta do HTML no loopback e navega pelo NAVEGADOR interno."""
        from pathlib import Path

        from _NUCLEO_.APP.html_preview_server import HtmlPreviewServer

        servidor_novo = None
        anterior = self._html_preview_server
        try:
            source = Path(path).absolute()
            if not source.is_file() or source.suffix.lower() not in {".html", ".htm"}:
                raise ValueError("Selecione um arquivo HTML existente.")
            if not self._motor_ativo():
                raise RuntimeError("O motor NAVEGADOR está desativado.")
            if not self._config_navegador("usar_interno", True):
                raise RuntimeError("O NAVEGADOR interno está desativado.")

            server = self._html_preview_server
            novo_servidor = (
                server is None
                or server.root_directory != source.parent.resolve(strict=True)
            )
            if novo_servidor:
                server = HtmlPreviewServer(str(source))
                servidor_novo = server
                server.start()

            url = server.url_for(str(source))
            if novo_servidor:
                self._html_preview_server = server
            resultado = self.abrir_url(url)
            if isinstance(resultado, CapabilityUnavailable) and novo_servidor:
                self._html_preview_server = anterior
                server.close()
            elif novo_servidor and anterior is not None:
                anterior.close()
            if isinstance(resultado, CapabilityUnavailable):
                self.show_status(resultado.message, 5000)
            return resultado
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            if servidor_novo is not None:
                if self._html_preview_server is servidor_novo:
                    self._html_preview_server = anterior
                servidor_novo.close()
            mensagem = f"Não foi possível abrir o preview HTML interno: {exc}"
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_arquivo_html", mensagem)

    def abrir_arquivo_html_externo(self, path: str) -> EditorActionResult:
        """Abre um HTML local externamente somente quando solicitado pelo usuário."""
        from pathlib import Path

        try:
            source = Path(path).resolve(strict=True)
            if not source.is_file() or source.suffix.lower() not in {".html", ".htm"}:
                raise ValueError("Selecione um arquivo HTML existente.")
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            abriu = QDesktopServices.openUrl(QUrl.fromLocalFile(str(source)))
        except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
            mensagem = f"Não foi possível abrir o HTML externamente: {exc}"
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_arquivo_html_externo", mensagem)

        if not abriu:
            mensagem = "O sistema não conseguiu abrir o HTML externamente."
            self.show_status(mensagem, 5000)
            return CapabilityUnavailable("abrir_arquivo_html_externo", mensagem)
        return None

    def encerrar_preview_html(self) -> EditorActionResult:
        servidor = self._html_preview_server
        self._html_preview_server = None
        if servidor is not None:
            try:
                servidor.close()
            except (OSError, RuntimeError) as exc:
                mensagem = f"Não foi possível encerrar o servidor de preview: {exc}"
                self.show_status(mensagem, 5000)
                return CapabilityUnavailable("encerrar_preview_html", mensagem)
        return None

    def encerrar(self) -> None:
        self._encerrado = True
        self._url_abertura_pendente = None
        self.encerrar_preview_html()
        painel = self._painel
        if painel is not None:
            encerrar = getattr(painel, "encerrar", None)
            if callable(encerrar):
                encerrar()
        terminal = self._terminal_navegador
        encerrar_terminal = getattr(terminal, "encerrar", None)
        if callable(encerrar_terminal):
            encerrar_terminal()

