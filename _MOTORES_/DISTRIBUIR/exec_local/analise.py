# 📁 _MOTORES_/DISTRIBUIR/exec_local/analise.py
"""Descobre dependências e arquivos do projeto para o PyInstaller."""
from __future__ import annotations

import os
from pathlib import Path

from _MOTORES_.DISTRIBUIR.arvore import gerar_arvore
from _MOTORES_.DISTRIBUIR.config import (
    salvar_campos_auto,
    salvar_campos_auto_release,
)
from _MOTORES_.DISTRIBUIR.gitignore import GitIgnore
from _MOTORES_.DISTRIBUIR.requirements import (
    filtrar_requirements_runtime,
    gerar_hidden_imports,
    gerar_requirements,
    nomes_distribuicao_requisitos,
)
from _MOTORES_.DISTRIBUIR.selecao_dados import detectar_itens_projeto
from _MOTORES_.DISTRIBUIR.venv_projeto import achar_python_projeto

def _dependencias(caminho: Path) -> list[str]:
    if not caminho.is_file():
        return []
    resultado = []
    for linha in caminho.read_text(encoding="utf-8", errors="replace").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith(("#", "-")):
            resultado.append(linha)
    return resultado


def _incluir_requisitos_declarados(
    caminho_projeto: Path,
    caminho_requirements: Path,
) -> list[str]:
    """Combina o freeze do ambiente com requisitos declarados na raiz."""
    instalados = filtrar_requirements_runtime(
        _dependencias(caminho_requirements)
    )
    declarados = filtrar_requirements_runtime(
        _dependencias(caminho_projeto / "requirements.txt")
    )
    nomes_instalados = {
        nome.casefold()
        for requisito in instalados
        for nome in nomes_distribuicao_requisitos([requisito])
    }
    linhas_vistas = {linha.casefold() for linha in instalados}
    resultado = list(instalados)
    for requisito in declarados:
        nomes = {
            nome.casefold()
            for nome in nomes_distribuicao_requisitos([requisito])
        }
        if (
            (nomes and nomes & nomes_instalados)
            or requisito.casefold() in linhas_vistas
        ):
            continue
        resultado.append(requisito)
        nomes_instalados.update(nomes)
        linhas_vistas.add(requisito.casefold())
    caminho_requirements.write_text(
        "\n".join(resultado) + ("\n" if resultado else ""),
        encoding="utf-8",
    )
    return resultado


def analisar_projeto(caminho_projeto: str, requirements_extra=None,
                     python_venv: str | None = None, padroes_ignorar=None,
                     modo: str = "executavel") -> dict:
    raiz = Path(caminho_projeto).resolve()
    if modo not in {"executavel", "release"}:
        raise ValueError(f"Modo de auto-detecção inválido: {modo!r}")
    pasta_cfg = raiz / ".hen" / (
        "release" if modo == "release" else "executavel"
    )
    arvore = gerar_arvore(
        str(raiz),
        padroes_ignorar,
        str(pasta_cfg / "arvore.txt"),
        caminho_json=str(pasta_cfg / "arvore.json"),
    )
    campos = {
        "dependencias": _dependencias(pasta_cfg / "requirements.txt"),
        "add_data": [],
        "itens_projeto": detectar_itens_projeto(raiz),
        "hidden_imports": gerar_hidden_imports(str(raiz), padroes_ignorar=padroes_ignorar),
        "collect_submodules": [],
        "collect_all": (
            sorted({
                str(item).strip()
                for item in (requirements_extra or [])
                if str(item).strip()
            })
            if modo == "executavel"
            else []
        ),
    }
    return campos


def executar_auto_deteccao(
    caminho_projeto: str,
    requirements_extra=None,
    python_venv: str | None = None,
    progresso=None,
    modo: str = "executavel",
) -> dict:
    """Executa e salva a auto-detecção; o chamador pode rodá-la em um worker."""
    raiz = Path(caminho_projeto).resolve()
    if not raiz.is_dir():
        raise RuntimeError(f"A pasta do projeto não existe: {raiz}")
    if modo not in {"executavel", "release"}:
        raise ValueError(f"Modo de auto-detecção inválido: {modo!r}")

    python = python_venv or achar_python_projeto(str(raiz))
    if not python:
        raise RuntimeError(
            "A auto-detecção precisa de uma .venv válida dentro do projeto."
        )

    def informar(mensagem: str) -> None:
        if callable(progresso):
            progresso(mensagem)

    informar("Atualizando requirements.txt…")
    if modo == "release":
        destino_requirements = raiz / ".hen" / "release" / "requirements.txt"
        gerar_requirements(
            python,
            str(raiz),
            destino=destino_requirements,
        )
        _incluir_requisitos_declarados(raiz, destino_requirements)
    else:
        gerar_requirements(python, str(raiz))

    informar("Analisando arquivos e dependências…")
    campos = analisar_projeto(
        str(raiz),
        requirements_extra,
        python_venv=python,
        padroes_ignorar=GitIgnore.from_project(raiz),
        modo=modo,
    )

    informar("Salvando configuração detectada…")
    if modo == "release":
        salvar_campos_auto_release(
            str(raiz),
            campos,
            requirements_atuais=requirements_extra,
        )
    else:
        salvar_campos_auto(str(raiz), campos)
    return campos
