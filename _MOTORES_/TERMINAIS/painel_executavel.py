"""Aba inferior para configurar e abrir o build local."""

from _MOTORES_.TERMINAIS.painel_config_base import _PainelConfiguracaoBase


class PainelExecutavel(_PainelConfiguracaoBase):
    """Configuração básica do executável local."""

    def __init__(self, host, parent=None):
        super().__init__(host, parent, modo="executavel")
