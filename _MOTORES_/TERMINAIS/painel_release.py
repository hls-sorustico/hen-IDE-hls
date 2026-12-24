"""Aba inferior para configurar e abrir a publicação de Release."""

from _MOTORES_.TERMINAIS.painel_config_base import _PainelConfiguracaoBase


class PainelRelease(_PainelConfiguracaoBase):
    """Configuração básica do Release no GitHub."""

    def __init__(self, host, parent=None):
        super().__init__(host, parent, modo="release")
