# 📁 _MOTORES_/DISTRIBUIR/gitignore.py
"""Leitura e aplicação das regras do .gitignore do projeto ativo."""
from __future__ import annotations

import fnmatch
import os
from pathlib import Path, PurePosixPath

from COMPARTILHADO_.gitignore import (
    GitIgnore,
    carregar_conteudo_gitignore,
    salvar_conteudo_gitignore,
)

_PASTAS_CONTROLE = {".git", ".hen", "__pycache__"}
_PASTAS_PROTEGIDAS_MANUAL = {".git", ".hen"}
_PASTAS_IGNORADAS_AUTO = {
    "__pycache__",
    "build",
    "dist",
    "documentos",
    "docs",
    "test",
    "tests",
}


def deve_pular_diretorio_protegido(
    caminho: str | Path,
    raiz: str | Path,
) -> bool:
    """Bloqueia apenas metadados internos e ambientes virtuais, inclusive manualmente."""
    raiz_path = Path(raiz).resolve()
    pasta = Path(caminho)
    if not pasta.is_absolute():
        pasta = raiz_path / pasta
    try:
        pasta = pasta.resolve()
        partes = pasta.relative_to(raiz_path).parts
    except (OSError, ValueError):
        return True
    if any(
        parte.casefold() in _PASTAS_PROTEGIDAS_MANUAL
        for parte in partes
    ):
        return True
    return _dentro_ambiente_virtual(pasta, raiz_path, is_dir=True)


def deve_pular_arquivo_protegido(
    caminho: str | Path,
    raiz: str | Path,
) -> bool:
    """Bloqueia arquivos internos e de ambientes virtuais, mas não caches."""
    raiz_path = Path(raiz).resolve()
    arquivo = Path(caminho)
    if not arquivo.is_absolute():
        arquivo = raiz_path / arquivo
    try:
        arquivo = arquivo.resolve()
        partes = arquivo.relative_to(raiz_path).parts
    except (OSError, ValueError):
        return True
    if any(
        parte.casefold() in _PASTAS_PROTEGIDAS_MANUAL
        for parte in partes
    ):
        return True
    return _dentro_ambiente_virtual(arquivo, raiz_path, is_dir=False)


def deve_ignorar(
    caminho_relativo: str | Path,
    regras,
    is_dir: bool = False,
) -> bool:
    if regras is None:
        return False
    metodo = getattr(regras, "is_ignored", None)
    if callable(metodo):
        return bool(metodo(caminho_relativo, is_dir=is_dir))
    nome = str(caminho_relativo).replace("\\", "/").rsplit("/", 1)[-1]
    return any(fnmatch.fnmatchcase(nome, str(padrao)) for padrao in (regras or ()))


def deve_pular_diretorio_auto(
    caminho: str | Path,
    raiz: str | Path,
) -> bool:
    """Evita metadados e ambientes virtuais em varreduras gerais."""
    raiz_path = Path(raiz).resolve()
    pasta = Path(caminho)
    if not pasta.is_absolute():
        pasta = raiz_path / pasta
    try:
        pasta = pasta.resolve()
        partes = pasta.relative_to(raiz_path).parts
    except (OSError, ValueError):
        return True
    if any(parte.casefold() in _PASTAS_CONTROLE for parte in partes):
        return True
    return _dentro_ambiente_virtual(pasta, raiz_path, is_dir=True)


def deve_pular_diretorio_recursos_auto(
    caminho: str | Path,
    raiz: str | Path,
) -> bool:
    """Filtra diretórios não distribuíveis da seleção automática de recursos."""
    raiz_path = Path(raiz).resolve()
    pasta = Path(caminho)
    if not pasta.is_absolute():
        pasta = raiz_path / pasta
    try:
        partes = pasta.resolve().relative_to(raiz_path).parts
    except (OSError, ValueError):
        return True
    return (
        deve_pular_diretorio_auto(pasta, raiz_path)
        or any(
            parte.startswith(".")
            or parte.casefold() in _PASTAS_IGNORADAS_AUTO
            for parte in partes
        )
    )


def _dentro_ambiente_virtual(caminho: Path, raiz: Path, *, is_dir: bool) -> bool:
    atual = caminho if is_dir else caminho.parent
    while atual != raiz:
        if (atual / "pyvenv.cfg").is_file():
            return True
        atual = atual.parent
    return (caminho / "pyvenv.cfg").is_file() if is_dir else (
        caminho.name.casefold() == "pyvenv.cfg"
        and (caminho.parent / "pyvenv.cfg").is_file()
    )


def deve_pular_arquivo_auto(
    caminho: str | Path,
    raiz: str | Path,
) -> bool:
    """Exclui metadados e arquivos dentro de um ambiente virtual."""
    raiz_path = Path(raiz).resolve()
    arquivo = Path(caminho)
    if not arquivo.is_absolute():
        arquivo = raiz_path / arquivo
    try:
        arquivo = arquivo.resolve()
        partes = arquivo.relative_to(raiz_path).parts
    except (OSError, ValueError):
        return True
    return (
        any(parte.casefold() in _PASTAS_CONTROLE for parte in partes)
        or _dentro_ambiente_virtual(arquivo, raiz_path, is_dir=False)
    )


def expandir_arquivos_dados(
    raiz: str | Path,
    origem_relativa: str,
    destino: str,
    gitignore: GitIgnore,
    incluir_ignorados: bool = False,
    progresso=None,
) -> list[tuple[str, str]]:
    """Expande recursos; ignorados só entram com autorização explícita."""
    raiz_path = Path(raiz).resolve()
    origem_path = (raiz_path / origem_relativa).resolve()
    origem_rel = origem_path.relative_to(raiz_path).as_posix()
    destino_base = PurePosixPath(str(destino).replace("\\", "/"))

    if not origem_path.exists():
        return []
    origem_e_diretorio = origem_path.is_dir()
    if (
        deve_pular_diretorio_auto(origem_path, raiz_path)
        if origem_e_diretorio
        else deve_pular_arquivo_auto(origem_path, raiz_path)
    ):
        return []
    if not incluir_ignorados and gitignore.is_ignored(
        origem_rel, is_dir=origem_e_diretorio
    ):
        return []
    if origem_path.is_file():
        return [(origem_rel, destino_base.as_posix())]

    resultado: list[tuple[str, str]] = []
    arquivos_visitados = 0
    for atual, diretorios, arquivos in os.walk(origem_path):
        pasta_atual = Path(atual)
        rel_pasta = pasta_atual.relative_to(raiz_path).as_posix()
        diretorios[:] = sorted(
            nome for nome in diretorios
            if not deve_pular_diretorio_auto(pasta_atual / nome, raiz_path)
            and (
                incluir_ignorados
                or not gitignore.is_ignored(
                    f"{rel_pasta}/{nome}", is_dir=True
                )
            )
        )
        for nome in sorted(arquivos):
            arquivo = pasta_atual / nome
            rel_arquivo = arquivo.relative_to(raiz_path).as_posix()
            if deve_pular_arquivo_auto(arquivo, raiz_path):
                continue
            if not incluir_ignorados and gitignore.is_ignored(rel_arquivo):
                continue
            subpasta = arquivo.relative_to(origem_path).parent.as_posix()
            destino_arquivo = (
                destino_base
                if subpasta == "."
                else destino_base / PurePosixPath(subpasta)
            )
            resultado.append((rel_arquivo, destino_arquivo.as_posix()))
            arquivos_visitados += 1
            if callable(progresso) and arquivos_visitados % 500 == 0:
                progresso(
                    f"{origem_relativa}: {arquivos_visitados} arquivos verificados…"
                )
    resultado.sort(key=lambda item: item[0])
    return resultado
