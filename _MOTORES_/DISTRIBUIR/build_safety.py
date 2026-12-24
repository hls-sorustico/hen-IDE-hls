# 📁 _MOTORES_/DISTRIBUIR/build_safety.py
"""Normalização entre nomes de distribuição e nomes importáveis."""

_ALIASES_MODULOS_IMPORT = {"pynacl": "nacl"}


def normalizar_nome_modulo_import(modulo: str) -> str:
    """Converte aliases conhecidos de distribuição para o nome importável."""
    partes = str(modulo or "").strip().split(".")
    if not partes or not partes[0]:
        return ""
    partes[0] = _ALIASES_MODULOS_IMPORT.get(
        partes[0].casefold(),
        partes[0],
    )
    return ".".join(partes)
