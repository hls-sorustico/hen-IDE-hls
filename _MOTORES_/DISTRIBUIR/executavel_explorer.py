"""Editor e pipeline de build do executável local."""

from _MOTORES_.DISTRIBUIR.release_explorer import _ExecutableExplorerCore


class ExecutavelExplorer(_ExecutableExplorerCore):
    """Editor do build local; não pode trocar para o fluxo de Release."""

    def __init__(
        self,
        caminho: str,
        host,
        parent=None,
        painel_executavel=None,
        projeto_path: str | None = None,
        modo: str | None = None,
    ):
        if modo not in (None, "executavel"):
            raise ValueError("ExecutavelExplorer aceita somente o modo local.")
        super().__init__(
            caminho,
            host,
            parent=parent,
            painel_executavel=painel_executavel,
            projeto_path=projeto_path,
            modo="executavel",
        )

    def set_modo(self, modo: str) -> None:
        if modo != "executavel":
            raise ValueError("ExecutavelExplorer aceita somente o modo local.")
        super().set_modo("executavel")

    def _ao_clicar_principal(self) -> None:
        self._iniciar_build()
