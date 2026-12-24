# 📁 _MOTORES_/DISTRIBUIR/arvore.py
"""Gera uma representação compacta dos arquivos relevantes do projeto."""
from __future__ import annotations

import json
import os
from pathlib import Path

from _MOTORES_.DISTRIBUIR.gitignore import (
    GitIgnore,
    deve_ignorar,
    deve_pular_arquivo_auto,
    deve_pular_diretorio_auto,
)

_EXTENSOES_DADOS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".txt", ".md",
    ".qss", ".css", ".ui", ".db", ".sqlite", ".ttf", ".otf", ".wav",
    ".mp3", ".mp4", ".pdf", ".html", ".xml",
}


def nome_modulo_da_pasta(
    caminho_pasta: str | Path,
    raiz_projeto: str | Path,
    regras: GitIgnore | None = None,
) -> str:
    """Converte uma pasta válida do projeto em um caminho de módulo Python."""
    raiz = Path(raiz_projeto).resolve()
    pasta = Path(caminho_pasta).resolve()
    if not pasta.is_dir():
        raise ValueError("Selecione uma pasta existente.")
    try:
        relativo = pasta.relative_to(raiz)
    except ValueError as exc:
        raise ValueError("A pasta precisa estar dentro da raiz do projeto.") from exc
    if not relativo.parts:
        raise ValueError("Selecione uma pasta abaixo da raiz do projeto.")
    if any(not parte.isidentifier() for parte in relativo.parts):
        raise ValueError(
            "Os nomes das pastas precisam ser válidos como nomes de módulos Python."
        )
    filtro = regras if regras is not None else GitIgnore.from_project(raiz)
    if filtro.is_ignored(relativo.as_posix(), is_dir=True):
        raise ValueError("Essa pasta está excluída pelo .gitignore do projeto.")
    return ".".join(relativo.parts)


def filtrar_texto_arvore(caminho_projeto: str | Path, texto: str) -> str:
    """Remove entradas protegidas ou ignoradas de uma árvore previamente gerada."""
    raiz = Path(caminho_projeto).resolve()
    regras = GitIgnore.from_project(raiz)
    pasta_atual = "."
    resultado: list[str] = []
    for linha in str(texto or "").splitlines():
        sem_barras = linha.replace("\\", "/")
        if sem_barras and not sem_barras.startswith(" ") and (
            sem_barras.endswith("/") or sem_barras == "./"
        ):
            pasta_atual = sem_barras.rstrip("/") or "."
            caminho_pasta = raiz if pasta_atual == "." else raiz / pasta_atual
            if (
                deve_pular_diretorio_auto(caminho_pasta, raiz)
                or (
                    pasta_atual != "."
                    and regras.is_ignored(pasta_atual, is_dir=True)
                )
            ):
                pasta_atual = ""
                continue
            resultado.append(linha)
            continue
        if not pasta_atual:
            continue
        nome = sem_barras.strip()
        if not nome:
            continue
        relativo = nome if pasta_atual == "." else f"{pasta_atual}/{nome}"
        arquivo = raiz / relativo
        if (
            deve_pular_arquivo_auto(arquivo, raiz)
            or regras.is_ignored(relativo)
        ):
            continue
        resultado.append(linha)
    return "\n".join(resultado).rstrip()


def gerar_arvore(caminho_projeto: str, segundo=None,
                 caminho_txt: str | None = None, *, caminho_json: str | None = None) -> list[dict]:
    """Aceita tanto padrões de exclusão (API do Explorer) quanto destinos de saída."""
    raiz = Path(caminho_projeto).resolve()
    regras = None
    if hasattr(segundo, "is_ignored"):
        regras = segundo
    elif isinstance(segundo, (set, list, tuple)):
        regras = segundo
    elif segundo and caminho_json is None:
        caminho_json = str(segundo)
    elif segundo:
        regras = segundo
    resultado = []
    for atual, diretorios, arquivos in os.walk(raiz):
        pasta = Path(atual)
        rel_pasta = pasta.relative_to(raiz).as_posix()
        prefixo = "" if rel_pasta == "." else f"{rel_pasta}/"
        diretorios[:] = sorted(
            nome for nome in diretorios
            if not deve_pular_diretorio_auto(pasta / nome, raiz)
            and not deve_ignorar(f"{prefixo}{nome}", regras, is_dir=True)
        )
        relativos = sorted(
            nome for nome in arquivos
            if not deve_pular_arquivo_auto(pasta / nome, raiz)
            and not deve_ignorar(f"{prefixo}{nome}", regras)
        )
        if not relativos:
            continue
        resultado.append({
            "pasta": rel_pasta or ".",
            "arquivos": relativos,
            "tem_init": "__init__.py" in relativos,
            "tem_dados": any(Path(nome).suffix.lower() in _EXTENSOES_DADOS
                             for nome in relativos),
        })
    if caminho_json:
        destino = Path(caminho_json)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    if caminho_txt:
        destino = Path(caminho_txt)
        destino.parent.mkdir(parents=True, exist_ok=True)
        linhas = []
        for item in resultado:
            linhas.append(f"{item['pasta']}/")
            linhas.extend(f"  {nome}" for nome in item["arquivos"])
        destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return resultado
