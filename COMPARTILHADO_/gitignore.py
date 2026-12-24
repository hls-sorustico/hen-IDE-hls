"""Leitura e aplicação das regras do .gitignore da raiz de um projeto."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class _Regra:
    regex: re.Pattern[str]
    negada: bool
    somente_diretorio: bool
    somente_nome: bool


def _glob_regex(padrao: str) -> re.Pattern[str]:
    partes: list[str] = []
    indice = 0
    while indice < len(padrao):
        caractere = padrao[indice]
        if caractere == "\\" and indice + 1 < len(padrao):
            partes.append(re.escape(padrao[indice + 1]))
            indice += 2
            continue
        if caractere == "*":
            if indice + 1 < len(padrao) and padrao[indice + 1] == "*":
                indice += 2
                if indice < len(padrao) and padrao[indice] == "/":
                    partes.append("(?:.*/)?")
                    indice += 1
                else:
                    partes.append(".*")
                continue
            partes.append("[^/]*")
        elif caractere == "?":
            partes.append("[^/]")
        elif caractere == "[":
            fim = padrao.find("]", indice + 1)
            if fim > indice + 1:
                classe = padrao[indice + 1:fim]
                if classe.startswith("!"):
                    classe = "^" + classe[1:]
                elif classe.startswith("^"):
                    classe = "\\" + classe
                partes.append(f"[{classe}]")
                indice = fim
            else:
                partes.append(re.escape(caractere))
        else:
            partes.append(re.escape(caractere))
        indice += 1
    flags = re.IGNORECASE if os.name == "nt" else 0
    return re.compile("^" + "".join(partes) + "$", flags)


def _tirar_espacos_finais(linha: str) -> str:
    while linha.endswith(" "):
        barras = 0
        indice = len(linha) - 2
        while indice >= 0 and linha[indice] == "\\":
            barras += 1
            indice -= 1
        if barras % 2:
            break
        linha = linha[:-1]
    return linha


class GitIgnore:
    """Aplica padrões do .gitignore da raiz, respeitando ordem e negações."""

    def __init__(self, conteudo: str = ""):
        self._regras = self._parsear(conteudo)

    @classmethod
    def from_project(cls, raiz: str | Path) -> "GitIgnore":
        return cls(carregar_conteudo_gitignore(raiz))

    @property
    def rule_count(self) -> int:
        return len(self._regras)

    @staticmethod
    def _parsear(conteudo: str) -> list[_Regra]:
        regras = []
        for original in conteudo.splitlines():
            linha = _tirar_espacos_finais(original)
            if not linha:
                continue
            if linha.startswith("#"):
                continue
            if linha.startswith(r"\#"):
                linha = linha[1:]

            negada = False
            if linha.startswith(r"\!"):
                linha = linha[1:]
            elif linha.startswith("!"):
                negada = True
                linha = linha[1:]
            if not linha:
                continue

            somente_raiz = linha.startswith("/")
            if somente_raiz:
                linha = linha[1:]
            somente_diretorio = (
                linha.endswith("/")
                and not linha.endswith(r"\/")
            )
            if somente_diretorio:
                linha = linha[:-1]
            if not linha:
                continue

            somente_nome = "/" not in linha and not somente_raiz
            regras.append(
                _Regra(
                    regex=_glob_regex(linha),
                    negada=negada,
                    somente_diretorio=somente_diretorio,
                    somente_nome=somente_nome,
                )
            )
        return regras

    def _ignora_um_caminho(self, caminho: str, is_dir: bool) -> bool:
        ignorado = False
        nome = caminho.rsplit("/", 1)[-1]
        for regra in self._regras:
            if regra.somente_diretorio and not is_dir:
                continue
            alvo = nome if regra.somente_nome else caminho
            if regra.regex.fullmatch(alvo):
                ignorado = not regra.negada
        return ignorado

    def is_ignored(self, caminho_relativo: str | Path, is_dir: bool = False) -> bool:
        caminho = str(caminho_relativo).replace("\\", "/").strip("/")
        while caminho.startswith("./"):
            caminho = caminho[2:]
        partes = [parte for parte in caminho.split("/") if parte and parte != "."]
        if not partes:
            return False

        for indice in range(len(partes)):
            prefixo = "/".join(partes[:indice + 1])
            prefixo_e_diretorio = indice < len(partes) - 1 or is_dir
            if self._ignora_um_caminho(prefixo, prefixo_e_diretorio):
                return True
        return False


def carregar_conteudo_gitignore(raiz: str | Path) -> str:
    caminho = Path(raiz) / ".gitignore"
    if not caminho.is_file():
        return ""
    return caminho.read_text(encoding="utf-8-sig", errors="replace")


def salvar_conteudo_gitignore(raiz: str | Path, conteudo: str) -> Path:
    caminho = Path(raiz) / ".gitignore"
    texto = str(conteudo)
    if texto and not texto.endswith(("\n", "\r")):
        texto += "\n"
    caminho.write_text(texto, encoding="utf-8")
    return caminho
