"""Descoberta de módulos Python locais dentro dos recursos selecionados."""
from __future__ import annotations

import os
from pathlib import Path

from _MOTORES_.DISTRIBUIR.gitignore import GitIgnore

_PASTAS_IGNORADAS = {".git", ".hen", ".venv", "__pycache__", "test", "tests"}


def descobrir_modulos_python_recursos(
    raiz_projeto: str | Path,
    config: dict,
) -> list[str]:
    """Deriva imports locais dos diretórios selecionados em ``itens_projeto``."""
    raiz = Path(raiz_projeto).resolve()
    gitignore = GitIgnore.from_project(raiz)
    excluir = {
        str(item).replace("\\", "/").strip("/")
        for item in (config.get("datas_excluir", []) or [])
        if str(item).strip("/")
    }
    incluir = {
        str(item).replace("\\", "/").strip("/")
        for item in (config.get("datas_incluir", []) or [])
        if str(item).strip("/")
    }
    confirmadas = {
        str(item).replace("\\", "/").strip("/")
        for item in (config.get("datas_confirmadas", []) or [])
        if str(item).strip("/")
    }

    def sob_ancestral(caminho: str, ancestral: str) -> bool:
        return caminho == ancestral or caminho.startswith(ancestral + "/")

    def confirmado(caminho: str) -> bool:
        return any(sob_ancestral(caminho, item) for item in confirmadas)

    def contem_inclusao(caminho: str) -> bool:
        return any(sob_ancestral(item, caminho) for item in incluir)

    def ignorar(caminho: str, *, is_dir: bool) -> bool:
        partes = Path(caminho).parts
        if any(
            parte.casefold() in _PASTAS_IGNORADAS
            or parte.casefold().startswith("test_")
            for parte in partes
        ):
            return True
        caminho_absoluto = raiz / caminho
        pasta = caminho_absoluto if is_dir else caminho_absoluto.parent
        while pasta != raiz:
            if (pasta / "pyvenv.cfg").is_file():
                return True
            pasta = pasta.parent
        return (
            gitignore.is_ignored(caminho, is_dir=is_dir)
            and not confirmado(caminho)
            and not (is_dir and contem_inclusao(caminho))
        )

    modulos: set[str] = set()
    for origem in sorted(
        config.get("itens_projeto", []) or [],
        key=lambda item: str(item).casefold(),
    ):
        relativo = Path(str(origem))
        if (
            relativo.is_absolute()
            or len(relativo.parts) != 1
            or not relativo.parts[0].isidentifier()
        ):
            continue
        pasta_original = raiz / relativo
        if pasta_original.is_symlink():
            continue
        pasta = pasta_original.resolve()
        try:
            pasta.relative_to(raiz)
        except ValueError:
            continue
        rel_pasta = pasta.relative_to(raiz).as_posix()
        if (
            not pasta.is_dir()
            or ignorar(rel_pasta, is_dir=True)
            or any(sob_ancestral(rel_pasta, item) for item in excluir)
        ):
            continue

        for atual, diretorios, arquivos in os.walk(pasta, followlinks=False):
            pasta_atual = Path(atual)
            diretorios[:] = sorted(
                nome
                for nome in diretorios
                if not (pasta_atual / nome).is_symlink()
                and not ignorar(
                    (pasta_atual / nome).relative_to(raiz).as_posix(),
                    is_dir=True,
                )
                and (
                    not any(
                        sob_ancestral(
                            (pasta_atual / nome).relative_to(raiz).as_posix(),
                            item,
                        )
                        for item in excluir
                    )
                    or any(
                        sob_ancestral(
                            item,
                            (pasta_atual / nome).relative_to(raiz).as_posix(),
                        )
                        for item in incluir
                    )
                )
            )
            for nome in arquivos:
                arquivo = pasta_atual / nome
                if (
                    arquivo.suffix != ".py"
                    or not arquivo.is_file()
                    or arquivo.is_symlink()
                ):
                    continue
                relativo_arquivo = arquivo.relative_to(raiz).as_posix()
                if ignorar(relativo_arquivo, is_dir=False):
                    continue
                if any(
                    sob_ancestral(relativo_arquivo, item)
                    for item in excluir
                ) and not any(
                    sob_ancestral(relativo_arquivo, item) for item in incluir
                ):
                    continue

                partes = list(Path(relativo_arquivo).with_suffix("").parts)
                if partes[-1] == "__init__":
                    partes.pop()
                if not partes or not all(parte.isidentifier() for parte in partes):
                    continue
                modulos.add(".".join(partes))

    return sorted(modulos)
