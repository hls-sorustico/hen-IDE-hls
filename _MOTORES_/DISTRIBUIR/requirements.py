# 📁 _MOTORES_/DISTRIBUIR/requirements.py
"""Leitura de dependências e imports do ambiente virtual do projeto."""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

from _MOTORES_.DISTRIBUIR.gitignore import (
    deve_ignorar,
    deve_pular_arquivo_auto,
    deve_pular_diretorio_auto,
)
from _MOTORES_.DISTRIBUIR.build_safety import normalizar_nome_modulo_import
from _MOTORES_.DISTRIBUIR.venv_projeto import achar_python_projeto
from COMPARTILHADO_.processos.processo_sem_console import opcoes_processo_sem_console

_REQ_NOME = re.compile(
    r"^([A-Za-z0-9][A-Za-z0-9._-]*)"
    r"(?:\[[^\]]+\])?\s*(?=(?:===|==|~=|!=|<=|>=|<|>|@|;|$))"
)
_REQ_EGG = re.compile(r"[#&]egg=([A-Za-z0-9][A-Za-z0-9._-]*)", re.IGNORECASE)
_REQ_URL = re.compile(
    r"^(?:git|hg|svn|bzr)\+|^(?:https?|file)://",
    re.IGNORECASE,
)
_PACOTES_EXCLUSIVOS_BUILD = {
    "pip",
    "pyinstaller",
    "pyinstaller-versionfile",
    "setuptools",
    "wheel",
}


def nomes_distribuicao_requisitos(requisitos) -> list[str]:
    """Extrai nomes de distribuição das linhas aceitas por pip freeze."""
    encontrados = {}
    for valor in requisitos or []:
        linha = str(valor or "").strip()
        if not linha or linha.startswith("#"):
            continue

        egg = _REQ_EGG.search(linha)
        if linha.startswith(("-e ", "--editable ")) or _REQ_URL.match(linha):
            nome = egg.group(1) if egg else ""
        elif linha.startswith("-"):
            continue
        else:
            correspondencia = _REQ_NOME.match(linha)
            nome = correspondencia.group(1) if correspondencia else ""

        if nome:
            encontrados.setdefault(nome.casefold(), nome)
    return [encontrados[chave] for chave in sorted(encontrados)]


def filtrar_requirements_runtime(requisitos) -> list[str]:
    """Remove ferramentas que pertencem ao ambiente de build, não ao app."""
    resultado = []
    for requisito in requisitos or []:
        linha = str(requisito or "").strip()
        if not linha:
            continue
        nomes = {
            nome.casefold()
            for nome in nomes_distribuicao_requisitos([linha])
        }
        if nomes & _PACOTES_EXCLUSIVOS_BUILD:
            continue
        resultado.append(linha)
    return resultado


def site_packages_projeto(caminho_projeto: str) -> Path | None:
    python = achar_python_projeto(caminho_projeto)
    if not python:
        return None
    raiz_venv = Path(python).parent.parent
    candidatos = [
        raiz_venv / "Lib" / "site-packages",
        *sorted((raiz_venv / "lib").glob("python*/site-packages")),
    ]
    return next((p for p in candidatos if p.is_dir()), None)


def gerar_requirements(
    python_venv: str,
    caminho_projeto: str,
    destino: str | Path | None = None,
) -> str:
    resultado = subprocess.run(
        [python_venv, "-m", "pip", "freeze"],
        cwd=caminho_projeto,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        **opcoes_processo_sem_console(capturar_saida=True),
    )
    if resultado.returncode:
        raise RuntimeError((resultado.stderr or resultado.stdout).strip()
                           or "pip freeze falhou.")
    raiz = Path(caminho_projeto).resolve()
    caminho = (
        Path(destino)
        if destino is not None
        else raiz / ".hen" / "executavel" / "requirements.txt"
    )
    if not caminho.is_absolute():
        caminho = raiz / caminho
    caminho.parent.mkdir(parents=True, exist_ok=True)
    requisitos_runtime = filtrar_requirements_runtime(
        resultado.stdout.splitlines()
    )
    caminho.write_text(
        "\n".join(requisitos_runtime)
        + ("\n" if requisitos_runtime else ""),
        encoding="utf-8",
    )
    return str(caminho)


def _modulos_instalados(site_packages: Path | None) -> set[str]:
    if site_packages is None:
        return set()
    nomes = set()
    for item in site_packages.iterdir():
        if item.name.endswith((".dist-info", ".egg-info")):
            top = item / "top_level.txt"
            if top.is_file():
                try:
                    nomes.update(l.strip() for l in top.read_text(encoding="utf-8").splitlines()
                                 if l.strip().isidentifier())
                except OSError:
                    pass
        elif item.is_dir() and item.name.isidentifier():
            nomes.add(item.name)
        elif item.suffix == ".py" and item.stem.isidentifier():
            nomes.add(item.stem)
    return nomes


def gerar_hidden_imports(caminho_projeto: str, extras=None,
                         padroes_ignorar=None) -> list[str]:
    raiz = Path(caminho_projeto).resolve()
    instalados = _modulos_instalados(site_packages_projeto(str(raiz)))
    stdlib = getattr(sys, "stdlib_module_names", set())
    encontrados = set()
    for atual, diretorios, arquivos in os.walk(raiz):
        pasta = Path(atual)
        rel_pasta = pasta.relative_to(raiz).as_posix()
        prefixo = "" if rel_pasta == "." else f"{rel_pasta}/"
        diretorios[:] = [
            d for d in diretorios
            if not deve_pular_diretorio_auto(pasta / d, raiz)
            and not deve_ignorar(f"{prefixo}{d}", padroes_ignorar, is_dir=True)
        ]
        for nome in arquivos:
            rel_arquivo = f"{prefixo}{nome}"
            if (
                not nome.endswith(".py")
                or deve_pular_arquivo_auto(pasta / nome, raiz)
                or deve_ignorar(
                    rel_arquivo,
                    padroes_ignorar,
                )
            ):
                continue
            arquivo = pasta / nome
            try:
                arvore = ast.parse(arquivo.read_text(encoding="utf-8", errors="replace"))
            except (OSError, SyntaxError, ValueError):
                continue
            for no in ast.walk(arvore):
                if isinstance(no, ast.Import):
                    candidatos = [alias.name for alias in no.names]
                elif isinstance(no, ast.ImportFrom) and no.module:
                    candidatos = [no.module]
                elif isinstance(no, ast.Call):
                    funcao = no.func
                    nome_funcao = (
                        funcao.id if isinstance(funcao, ast.Name)
                        else funcao.attr if isinstance(funcao, ast.Attribute)
                        else ""
                    )
                    if (
                        nome_funcao not in {"import_module", "__import__"}
                        or not no.args
                        or not isinstance(no.args[0], ast.Constant)
                        or not isinstance(no.args[0].value, str)
                    ):
                        continue
                    candidatos = [no.args[0].value]
                else:
                    continue
                for modulo in candidatos:
                    modulo = normalizar_nome_modulo_import(modulo)
                    raiz_modulo = modulo.split(".", 1)[0]
                    if raiz_modulo in instalados and raiz_modulo not in stdlib:
                        encontrados.add(modulo)
    encontrados.update(str(x).strip() for x in (extras or []) if str(x).strip())
    return sorted(encontrados)
