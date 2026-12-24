"""Estimativas de progresso por marcos para build local e publicação."""
from __future__ import annotations

import time


_ETAPAS = {
    "local": {
        "preparacao": ("Preparação / ambiente Python", 0),
        "spec": ("Geração do .spec", 15),
        "analysis": ("Analysis (imports e hooks)", 35),
        "pyz": ("Building PYZ", 55),
        "pkg": ("Building PKG", 70),
        "exe": ("Building EXE", 84),
        "collect": ("Building COLLECT", 91),
        "finalizacao": ("Finalização do executável", 97),
        "concluido": ("Build concluído", 100),
    },
    "release": {
        "validacao": ("Validação / preparação", 0),
        "workflow": ("Geração do workflow", 20),
        "tag_readme": ("Verificação de tag / README", 40),
        "commit_tag": ("Commit / tag", 65),
        "push": ("Fetch / push para o GitHub", 85),
        "concluido": ("Release enviado ao GitHub Actions", 100),
    },
}


def detectar_etapa_pyinstaller(linha: str) -> str | None:
    """Mapeia as mensagens comuns do PyInstaller para marcos monotônicos."""
    texto = str(linha or "").casefold()
    if "build complete!" in texto or "build complete" in texto:
        return "finalizacao"
    if "building collect" in texto or "checking collect" in texto:
        return "collect"
    if "building exe" in texto or "checking exe" in texto:
        return "exe"
    if "building pkg" in texto or "checking pkg" in texto:
        return "pkg"
    if "building pyz" in texto or "checking pyz" in texto:
        return "pyz"
    if any(
        marcador in texto
        for marcador in (
            "analysis",
            "analyzing ",
            "processing standard module hook",
            "processing module hook",
            "analyzing hidden import",
        )
    ):
        return "analysis"
    return None


def formatar_duracao(segundos: float) -> str:
    total = max(0, int(segundos))
    horas, resto = divmod(total, 3600)
    minutos, segundos_restantes = divmod(resto, 60)
    if horas:
        return f"{horas}h {minutos}m {segundos_restantes}s"
    if minutos:
        return f"{minutos}m {segundos_restantes}s"
    return f"{segundos_restantes}s"


class EstimadorProgresso:
    """Mantém fase e relógios sem sugerir progresso intrafase não observado."""

    def __init__(self, relogio=time.monotonic):
        self._relogio = relogio
        self._modo: str | None = None
        self._etapa: str | None = None
        self._inicio = 0.0
        self._ultima_saida = 0.0
        self._recebeu_saida = False
        self._percentual = 0
        self._fim: float | None = None
        self._sucesso: bool | None = None

    def iniciar(self, modo: str, etapa: str, agora: float | None = None) -> None:
        if modo not in _ETAPAS:
            raise ValueError(f"Modo de progresso inválido: {modo!r}")
        instante = self._relogio() if agora is None else agora
        self._modo = modo
        self._inicio = instante
        self._ultima_saida = instante
        self._recebeu_saida = False
        self._percentual = 0
        self._fim = None
        self._sucesso = None
        self.definir_etapa(etapa)

    def definir_etapa(self, etapa: str) -> None:
        if self._modo is None:
            raise RuntimeError("O progresso ainda não foi iniciado.")
        try:
            _rotulo, percentual = _ETAPAS[self._modo][etapa]
        except KeyError as exc:
            raise ValueError(
                f"Etapa {etapa!r} não existe para {self._modo!r}."
            ) from exc
        if percentual < self._percentual:
            return
        self._etapa = etapa
        self._percentual = percentual

    def registrar_saida(self, linha: str = "", agora: float | None = None) -> None:
        if self._modo is None:
            return
        self._ultima_saida = self._relogio() if agora is None else agora
        self._recebeu_saida = True
        if self._modo == "local":
            etapa = detectar_etapa_pyinstaller(linha)
            if etapa is not None:
                self.definir_etapa(etapa)

    def concluir(self, sucesso: bool, agora: float | None = None) -> None:
        if self._modo is None:
            return
        if sucesso:
            self.definir_etapa("concluido")
        self._fim = self._relogio() if agora is None else agora
        self._sucesso = sucesso

    @property
    def percentual(self) -> int:
        return self._percentual

    def descricao(self, agora: float | None = None) -> str:
        if self._modo is None or self._etapa is None:
            return ""
        instante = self._relogio() if agora is None else agora
        rotulo, _percentual = _ETAPAS[self._modo][self._etapa]
        decorrido = formatar_duracao(instante - self._inicio)
        ociosidade = formatar_duracao(instante - self._ultima_saida)
        prefixo = "sem novas linhas" if self._recebeu_saida else "sem saída"
        if self._fim is not None:
            resultado = "concluído em" if self._sucesso else "encerrado após"
            return (
                f"{rotulo} — ~{self._percentual}% (estimado) | "
                f"{resultado} {decorrido}"
            )
        return (
            f"{rotulo} — ~{self._percentual}% (estimado) | "
            f"ativo há {decorrido} ({prefixo} há {ociosidade})"
        )
