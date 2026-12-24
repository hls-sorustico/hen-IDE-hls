"""Geração do detector autônomo de distribuições com extensões nativas."""
from __future__ import annotations

import inspect


_DETECTOR_AUTONOMO = '''def detectar_pacotes_com_extensoes_nativas(
    distribuicoes=None,
    sufixos_extensao=None,
) -> dict[str, dict[str, list[str]]]:
    """Mapeia distribuições com extensões aos pacotes importáveis que as contêm."""
    from importlib import machinery, metadata
    from pathlib import PurePosixPath

    distribuicoes = (
        metadata.distributions()
        if distribuicoes is None
        else distribuicoes
    )
    sufixos = sorted(
        sufixos_extensao or machinery.EXTENSION_SUFFIXES,
        key=len,
        reverse=True,
    )
    encontrados = {}

    for distribuicao in distribuicoes:
        arquivos = distribuicao.files or ()
        pacotes = set()
        for arquivo in arquivos:
            caminho = PurePosixPath(str(arquivo).replace("\\\\", "/"))
            if (
                caminho.is_absolute()
                or not caminho.parts
                or any(parte in {"", ".", ".."} for parte in caminho.parts)
                or caminho.parts[0].endswith(":")
            ):
                continue
            sufixo = next(
                (item for item in sufixos if caminho.name.endswith(item)),
                None,
            )
            if sufixo is None:
                continue

            partes_pacote = caminho.parts[:-1]
            if partes_pacote:
                if not all(parte.isidentifier() for parte in partes_pacote):
                    continue
                tipo = "packages"
                nome_importavel = ".".join(partes_pacote)
            else:
                nome_modulo = caminho.name[:-len(sufixo)]
                if not nome_modulo.isidentifier():
                    continue
                tipo = "modules"
                nome_importavel = nome_modulo
            pacotes.add((tipo, nome_importavel))

        if pacotes:
            nome_distribuicao = (
                distribuicao.metadata.get("Name")
                or getattr(distribuicao, "name", "")
                or "(nome de distribuição indisponível)"
            )
            itens = encontrados.setdefault(
                str(nome_distribuicao),
                {"packages": set(), "modules": set()},
            )
            for tipo, nome_importavel in pacotes:
                itens[tipo].add(nome_importavel)

    return {
        nome: {
            tipo: sorted(itens[tipo])
            for tipo in ("packages", "modules")
        }
        for nome, itens in sorted(
            encontrados.items(),
            key=lambda item: item[0].casefold(),
        )
    }
'''


def detectar_pacotes_com_extensoes_nativas(
    distribuicoes=None,
    sufixos_extensao=None,
) -> dict[str, dict[str, list[str]]]:
    """Mapeia distribuições com extensões aos pacotes importáveis que as contêm."""
    from importlib import machinery, metadata
    from pathlib import PurePosixPath

    distribuicoes = (
        metadata.distributions()
        if distribuicoes is None
        else distribuicoes
    )
    sufixos = sorted(
        sufixos_extensao or machinery.EXTENSION_SUFFIXES,
        key=len,
        reverse=True,
    )
    encontrados: dict[str, dict[str, set[str]]] = {}

    for distribuicao in distribuicoes:
        arquivos = distribuicao.files or ()
        pacotes = set()
        for arquivo in arquivos:
            caminho = PurePosixPath(str(arquivo).replace("\\", "/"))
            if (
                caminho.is_absolute()
                or not caminho.parts
                or any(parte in {"", ".", ".."} for parte in caminho.parts)
                or caminho.parts[0].endswith(":")
            ):
                continue
            sufixo = next(
                (item for item in sufixos if caminho.name.endswith(item)),
                None,
            )
            if sufixo is None:
                continue

            partes_pacote = caminho.parts[:-1]
            if partes_pacote:
                if not all(parte.isidentifier() for parte in partes_pacote):
                    continue
                tipo = "packages"
                nome_importavel = ".".join(partes_pacote)
            else:
                nome_modulo = caminho.name[:-len(sufixo)]
                if not nome_modulo.isidentifier():
                    continue
                tipo = "modules"
                nome_importavel = nome_modulo
            pacotes.add((tipo, nome_importavel))

        if pacotes:
            nome_distribuicao = (
                distribuicao.metadata.get("Name")
                or getattr(distribuicao, "name", "")
                or "(nome de distribuição indisponível)"
            )
            itens = encontrados.setdefault(
                str(nome_distribuicao),
                {"packages": set(), "modules": set()},
            )
            for tipo, nome_importavel in pacotes:
                itens[tipo].add(nome_importavel)

    return {
        nome: {
            tipo: sorted(itens[tipo])
            for tipo in ("packages", "modules")
        }
        for nome, itens in sorted(
            encontrados.items(),
            key=lambda item: item[0].casefold(),
        )
    }


def codigo_detector_extensoes_nativas() -> str:
    """Retorna a implementação autônoma para incluir nos scripts de build."""
    try:
        return inspect.getsource(detectar_pacotes_com_extensoes_nativas)
    except (OSError, TypeError):
        return _DETECTOR_AUTONOMO
