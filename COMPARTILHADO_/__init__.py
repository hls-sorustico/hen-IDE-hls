# 📁 COMPARTILHADO_/__init__.py
"""Serviços compartilhados entre o núcleo e os motores."""

import sys as _sys

from . import terminal_diagnostics as _terminal_diagnostics

# Mantém compatibilidade com módulos legados sem depender da raiz em sys.path.
_sys.modules.setdefault("terminal_diagnostics", _terminal_diagnostics)
