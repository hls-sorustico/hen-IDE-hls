"""Modelo e resolução dos dados selecionados para build Local e Release."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from _MOTORES_.DISTRIBUIR.gitignore import (
    GitIgnore,
    deve_pular_arquivo_auto,
    deve_pular_arquivo_protegido,
    deve_pular_diretorio_auto,
    deve_pular_diretorio_protegido,
    deve_pular_diretorio_recursos_auto,
)

ESTADO_HERDA = "herda"
ESTADO_INCLUIDO = "incluido"
ESTADO_EXCLUIDO = "excluido"

def detectar_itens_projeto(caminho_projeto: str | Path) -> list[str]:
    """Detecta somente diretórios comuns e visíveis de primeiro nível."""
    raiz = Path(caminho_projeto).resolve()
    regras = GitIgnore.from_project(raiz)
    with os.scandir(raiz) as entradas:
        return sorted(
            [
                entrada.name
                for entrada in entradas
                if entrada.is_dir(follow_symlinks=False)
                and not deve_pular_diretorio_recursos_auto(
                    Path(entrada.path), raiz
                )
                and not regras.is_ignored(entrada.name, is_dir=True)
            ],
            key=str.casefold,
        )


def _lista_normalizada(valores: Iterable[str] | None) -> set[str]:
    return {
        str(valor).replace("\\", "/").strip().strip("/")
        for valor in (valores or [])
        if str(valor).strip().strip("/")
    }


def caminho_sob_ancestral(caminho: str, ancestral: str) -> bool:
    caminho = str(caminho).replace("\\", "/").strip("/")
    ancestral = str(ancestral).replace("\\", "/").strip("/")
    return caminho == ancestral or caminho.startswith(ancestral + "/")


def _estado_override(
    relativo: str,
    incluir: set[str],
    excluir: set[str],
) -> str:
    for origem in excluir:
        if caminho_sob_ancestral(relativo, origem):
            return ESTADO_EXCLUIDO
    for origem in incluir:
        if caminho_sob_ancestral(relativo, origem):
            return ESTADO_INCLUIDO
    return ESTADO_HERDA


def tamanho_item(caminho: Path) -> int:
    if caminho.is_file():
        return caminho.stat().st_size
    total = 0
    if not caminho.is_dir():
        return 0
    for atual, _, arquivos in os.walk(caminho):
        for nome in arquivos:
            arquivo = Path(atual) / nome
            try:
                total += arquivo.stat().st_size
            except OSError:
                continue
    return total


def contar_arquivo(caminho: Path) -> int:
    if caminho.is_file():
        return 1
    if not caminho.is_dir():
        return 0
    total = 0
    for _, _, arquivos in os.walk(caminho):
        total += len(arquivos)
    return total


def construir_modelo_arvore(
    caminho_projeto: str | Path,
    *,
    datas_incluir=None,
    datas_excluir=None,
    datas_confirmadas=None,
) -> list[dict]:
    """Retorna nós hierárquicos seguros para apresentação na UI."""
    raiz = Path(caminho_projeto).resolve()
    gitignore = GitIgnore.from_project(raiz)
    incluir = _lista_normalizada(datas_incluir)
    excluir = _lista_normalizada(datas_excluir)
    confirmadas = _lista_normalizada(datas_confirmadas)
    resultado: list[dict] = []

    for atual, diretorios, arquivos in os.walk(raiz):
        pasta = Path(atual)
        diretorios[:] = sorted(
            nome for nome in diretorios
            if not deve_pular_diretorio_auto(pasta / nome, raiz)
        )
        rel_pasta = pasta.relative_to(raiz).as_posix()
        if rel_pasta == ".":
            continue
        ignorado = gitignore.is_ignored(rel_pasta, is_dir=True)
        estado = _estado_override(rel_pasta, incluir, excluir)
        resultado.append({
            "caminho": rel_pasta,
            "nome": pasta.name,
            "diretorio": True,
            "estado": estado,
            "motivo": "Protegido por .gitignore" if ignorado else "Herda",
            "confirmado": rel_pasta in confirmadas,
            "arquivos": contar_arquivo(pasta),
            "tamanho": tamanho_item(pasta),
        })
        for nome in sorted(arquivos):
            arquivo = pasta / nome
            if deve_pular_arquivo_auto(arquivo, raiz):
                continue
            rel_arquivo = arquivo.relative_to(raiz).as_posix()
            ignorado = gitignore.is_ignored(rel_arquivo)
            estado = _estado_override(rel_arquivo, incluir, excluir)
            resultado.append({
                "caminho": rel_arquivo,
                "nome": nome,
                "diretorio": False,
                "estado": estado,
                "motivo": "Protegido por .gitignore" if ignorado else "Herda",
                "confirmado": rel_arquivo in confirmadas,
                "arquivos": 1,
                "tamanho": tamanho_item(arquivo),
            })
    return resultado


def resolver_datas_projeto(
    caminho_projeto: str | Path,
    config: dict,
    *,
    modo: str = "executavel",
) -> list[tuple[str, str]]:
    """Aplica proteção, .gitignore e overrides para produzir a lista final."""
    raiz = Path(caminho_projeto).resolve()
    gitignore = GitIgnore.from_project(raiz)
    incluir = _lista_normalizada(config.get("datas_incluir"))
    excluir = _lista_normalizada(config.get("datas_excluir"))
    confirmadas = _lista_normalizada(config.get("datas_confirmadas"))
    resultado: dict[tuple[str, str], None] = {}

    def confirmado(relativo: str) -> bool:
        return any(
            caminho_sob_ancestral(relativo, item)
            for item in confirmadas
        )

    def adicionar(
        caminho: Path,
        destino: str | None = None,
        *,
        manual: bool = False,
    ):
        if not caminho.exists():
            return
        caminho = _caminho_seguro(caminho, raiz)
        if caminho is None:
            return
        rel_origem = caminho.relative_to(raiz).as_posix()
        if caminho.is_dir():
            if (
                deve_pular_diretorio_protegido(caminho, raiz)
                if manual
                else deve_pular_diretorio_auto(caminho, raiz)
            ):
                return
        elif (
            deve_pular_arquivo_protegido(caminho, raiz)
            if manual
            else deve_pular_arquivo_auto(caminho, raiz)
        ):
            return
        if destino is None:
            destino = "." if caminho.is_file() else rel_origem
        if caminho.is_file():
            if not manual and caminho.suffix.casefold() == ".py":
                return
            if (
                gitignore.is_ignored(rel_origem)
                and not (manual and confirmado(rel_origem))
            ):
                return
            resultado[(rel_origem, destino)] = None
            return
        for atual, diretorios, arquivos in os.walk(caminho):
            pasta_atual = Path(atual)
            diretorios[:] = sorted(
                nome for nome in diretorios
                if not (
                    deve_pular_diretorio_protegido(
                        pasta_atual / nome, raiz
                    )
                    if manual
                    else deve_pular_diretorio_recursos_auto(
                        pasta_atual / nome, raiz
                    )
                )
                and (
                    manual
                    and confirmado(
                        (pasta_atual / nome).relative_to(raiz).as_posix()
                    )
                    or not gitignore.is_ignored(
                        (pasta_atual / nome).relative_to(raiz).as_posix(),
                        is_dir=True,
                    )
                )
            )
            for nome in sorted(arquivos):
                arquivo = pasta_atual / nome
                if (
                    deve_pular_arquivo_protegido(arquivo, raiz)
                    if manual
                    else deve_pular_arquivo_auto(arquivo, raiz)
                ):
                    continue
                rel = arquivo.relative_to(raiz).as_posix()
                if not manual and arquivo.suffix.casefold() == ".py":
                    continue
                if gitignore.is_ignored(rel) and not (
                    manual and confirmado(rel)
                ):
                    continue
                sub = arquivo.relative_to(caminho).parent.as_posix()
                dst = destino if sub == "." else f"{destino.rstrip('/')}/{sub}"
                resultado[(rel, dst)] = None

    # Auto-detectação: somente diretórios comuns de primeiro nível.
    for origem in sorted(
        _lista_normalizada(config.get("itens_projeto")),
        key=str.casefold,
    ):
        caminho = _caminho_seguro(raiz / origem, raiz)
        if (
            caminho is None
            or len(Path(origem).parts) != 1
            or not caminho.is_dir()
            or deve_pular_diretorio_recursos_auto(caminho, raiz)
            or gitignore.is_ignored(origem, is_dir=True)
            or any(caminho_sob_ancestral(origem, item) for item in excluir)
        ):
            continue
        adicionar(caminho)

    # Overrides de pasta ou arquivo.
    for origem in sorted(incluir):
        caminho = _caminho_seguro(raiz / origem, raiz)
        if caminho is None or not caminho.exists():
            continue
        if (
            caminho.is_dir()
            and deve_pular_diretorio_protegido(caminho, raiz)
            or caminho.is_file()
            and deve_pular_arquivo_protegido(caminho, raiz)
        ):
            continue
        adicionar(caminho, manual=True)

    # Remoções explícitas por arquivo ou subárvore.
    for origem in sorted(excluir):
        for chave in list(resultado):
            explicitamente_reincluido = any(
                caminho_sob_ancestral(incluido, origem)
                and caminho_sob_ancestral(chave[0], incluido)
                for incluido in incluir
            )
            if (
                caminho_sob_ancestral(chave[0], origem)
                and not explicitamente_reincluido
            ):
                resultado.pop(chave)

    # Dados extras continuam como exceções manuais explícitas.
    for item in (config.get("arquivos_extra", []) or []):
        if not isinstance(item, dict):
            continue
        origem = str(item.get("origem") or "").strip()
        destino = str(item.get("destino") or ".").strip() or "."
        if origem:
            caminho = (raiz / origem).resolve()
            try:
                caminho.relative_to(raiz)
            except ValueError:
                continue
            if not caminho.exists():
                continue
            if (
                caminho.is_dir()
                and deve_pular_diretorio_protegido(caminho, raiz)
                or caminho.is_file()
                and deve_pular_arquivo_protegido(caminho, raiz)
            ):
                continue
            if bool(item.get("incluir_ignorados", False)):
                confirmadas.add(origem)
            adicionar(caminho, destino, manual=True)

    return sorted(resultado)


def _caminho_seguro(caminho: Path, raiz: Path) -> Path | None:
    """Resolve um caminho e rejeita qualquer saída da raiz do projeto."""
    try:
        resolvido = caminho.resolve()
        resolvido.relative_to(raiz)
    except (OSError, ValueError):
        return None
    return resolvido
