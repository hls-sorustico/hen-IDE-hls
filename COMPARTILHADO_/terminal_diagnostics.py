"""Registros operacionais e diagnósticos locais dos terminais."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

_LOCK = threading.Lock()
_LOGGER = logging.getLogger(__name__)
_ANSI_TRACE_PATH: Path | None = None
_ANSI_TRACE_INITIALIZED = False

_CAMPOS_OPERACIONAIS = frozenset({
    "session_id",
    "task_id",
    "trace_id",
    "mode",
    "pid",
    "source",
    "bytes_count",
    "bytes_written",
    "result",
    "reason",
    "key_kind",
    "modifiers",
    "text_length",
    "input_buffer_length",
    "input_cursor",
    "document_length",
    "document_cursor",
    "selection_length",
    "output_chars",
    "output_line_start",
    "output_column",
    "parser_events",
    "parser_text_chars",
    "parser_control_counts",
    "ansi_escape_count",
    "command_chars",
    "command_bytes",
    "error_type",
})


def _variavel_habilitada(nome: str) -> bool:
    valor = os.environ.get(nome, "").strip().casefold()
    return valor not in {"", "0", "false", "no", "off"}


def caminho_diagnostico() -> Path | None:
    configuracao = os.environ.get("HEN_TERMINAL_DIAGNOSTICS", "").strip()
    if not _variavel_habilitada("HEN_TERMINAL_DIAGNOSTICS"):
        return None
    if configuracao == "1":
        return Path(tempfile.gettempdir()) / (
            f"hen-terminal-diagnostics-{os.getpid()}.jsonl"
        )
    return Path(configuracao).expanduser()


def extrair_controles_ansi(
    dados: bytes,
    pendente: bytes = b"",
    dentro_osc: bool = False,
) -> tuple[list[str], bytes, bool]:
    """Return control bytes as hex, retaining only an incomplete trailing sequence."""
    dados = bytes(pendente) + bytes(dados)
    controles: list[str] = []
    indice = 0

    while indice < len(dados):
        if dentro_osc:
            bel = dados.find(b"\x07", indice)
            st = dados.find(b"\x1b\\", indice)
            fins = ([bel + 1] if bel >= 0 else []) + (
                [st + 2] if st >= 0 else []
            )
            if not fins:
                pendente_osc = b"\x1b" if dados.endswith(b"\x1b") else b""
                return controles, pendente_osc, True
            indice = min(fins)
            dentro_osc = False
            continue

        byte = dados[indice]
        if byte == 0x1B:
            if indice + 1 >= len(dados):
                return controles, dados[indice:], False
            seguinte = dados[indice + 1]
            if seguinte == ord("]"):
                dentro_osc = True
                indice += 2
                continue
            if seguinte == ord("["):
                fim = indice + 2
                while fim < len(dados) and 0x20 <= dados[fim] <= 0x3F:
                    fim += 1
                if fim >= len(dados):
                    return controles, dados[indice:], False
                if 0x40 <= dados[fim] <= 0x7E:
                    controles.append(dados[indice:fim + 1].hex())
                    indice = fim + 1
                    continue
            indice += 2
            continue

        if byte in {0x08, 0x09, 0x0A, 0x0D, 0x7F}:
            controles.append(bytes((byte,)).hex())
        indice += 1

    return controles, b"", dentro_osc


def _caminho_rastro_ansi() -> Path | None:
    configuracao = os.environ.get("HEN_TERMINAL_ANSI_TRACE", "").strip()
    if configuracao and not _variavel_habilitada("HEN_TERMINAL_ANSI_TRACE"):
        return None
    if configuracao and configuracao != "1":
        return Path(configuracao).expanduser()
    if not configuracao and not _variavel_habilitada(
        "HEN_TERMINAL_DIAGNOSTICS"
    ):
        return None

    try:
        from CONFIGURA_ import PASTA_LOGS, logs_arquivos_ativos
    except ImportError:
        _LOGGER.exception(
            "Não foi possível resolver a pasta de logs para o rastro ANSI"
        )
        return None

    if not logs_arquivos_ativos() or not PASTA_LOGS:
        return None
    return Path(PASTA_LOGS) / "hen_terminal_ansi.jsonl"


def inicializar_rastro_ansi(
    session_id: str | None = None,
) -> Path | None:
    """Create the per-process ANSI trace beside the regular AppData logs."""
    global _ANSI_TRACE_PATH, _ANSI_TRACE_INITIALIZED
    if _ANSI_TRACE_INITIALIZED:
        return _ANSI_TRACE_PATH

    caminho = _caminho_rastro_ansi()
    if caminho is None:
        return None

    with _LOCK:
        if _ANSI_TRACE_INITIALIZED:
            return _ANSI_TRACE_PATH
        registro = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "pid": os.getpid(),
            "event": "trace_started",
            "session_id": session_id,
            "controls_hex": [],
        }
        try:
            caminho.parent.mkdir(parents=True, exist_ok=True)
            with caminho.open("w", encoding="utf-8") as arquivo:
                arquivo.write(json.dumps(registro) + "\n")
        except OSError:
            _LOGGER.exception(
                "Não foi possível criar o rastro ANSI do terminal em %s",
                caminho,
            )
            return None

        _ANSI_TRACE_PATH = caminho
        _ANSI_TRACE_INITIALIZED = True
        return caminho


def registrar_controles_ansi(
    session_id: str | None,
    controles_hex: list[str],
) -> None:
    """Append only ANSI control bytes to the PowerShell trace JSONL."""
    if not controles_hex:
        return
    caminho = inicializar_rastro_ansi(session_id)
    if caminho is None:
        return

    registro = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "pid": os.getpid(),
        "event": "controls",
        "session_id": session_id,
        "controls_hex": controles_hex,
    }
    try:
        with _LOCK:
            caminho.parent.mkdir(parents=True, exist_ok=True)
            with caminho.open("a", encoding="utf-8") as arquivo:
                arquivo.write(json.dumps(registro) + "\n")
    except OSError:
        _LOGGER.exception(
            "Não foi possível gravar o rastro ANSI do terminal em %s",
            caminho,
        )


def registrar_evento(componente: str, evento: str, **dados) -> None:
    caminho = caminho_diagnostico()
    if caminho is None:
        return

    registro = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "pid": os.getpid(),
        "componente": componente,
        "evento": evento,
        **dados,
    }
    try:
        with _LOCK:
            caminho.parent.mkdir(parents=True, exist_ok=True)
            with caminho.open("a", encoding="utf-8") as arquivo:
                arquivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
    except OSError:
        _LOGGER.exception(
            "Não foi possível gravar diagnóstico do terminal em %s",
            caminho,
        )


def registrar_evento_operacional(
    componente: str,
    evento: str,
    **dados,
) -> None:
    """Registra metadados seguros no hen.log, sem conteúdo de terminal."""
    if not _variavel_habilitada("HEN_TERMINAL_DIAGNOSTICS"):
        return

    try:
        from LOG_.log import log

        if not log.habilitado:
            return

        seguros = {}
        for nome, valor in dados.items():
            if nome not in _CAMPOS_OPERACIONAIS:
                continue
            if isinstance(valor, (str, int, float, bool)) or valor is None:
                seguros[nome] = valor
            elif (
                nome == "parser_control_counts"
                and isinstance(valor, dict)
                and all(
                    isinstance(chave, str) and isinstance(contagem, int)
                    for chave, contagem in valor.items()
                )
            ):
                seguros[nome] = valor

        log.debug(
            f"{componente}.py",
            evento,
            f"TERMINAL_TRACE {componente}.{evento}",
            seguros,
        )
    except Exception:
        _LOGGER.exception(
            "Não foi possível registrar evento operacional do terminal"
        )
