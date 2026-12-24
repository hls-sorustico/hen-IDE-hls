"""Compatibilidade para imports legados do registrador de diagnósticos."""

from COMPARTILHADO_.terminal_diagnostics import (
    caminho_diagnostico,
    extrair_controles_ansi,
    inicializar_rastro_ansi,
    registrar_controles_ansi,
    registrar_evento,
    registrar_evento_operacional,
)

__all__ = [
    "caminho_diagnostico",
    "extrair_controles_ansi",
    "inicializar_rastro_ansi",
    "registrar_controles_ansi",
    "registrar_evento",
    "registrar_evento_operacional",
]
