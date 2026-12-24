# 📁 _MOTORES_/DISTRIBUIR/config.py
"""Configuração do build guardada dentro de cada projeto."""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path

from LOG_.log import log
from COMPARTILHADO_.versionamento import obter_versao_atual

_ARQ = "executavel.config"
_PADRAO = {
    "nome": "",
    "versao": "0.1.0",
    "release_externo": False,
    "repo_externo": "",
    "pasta_repo_externo": "",
    "icone": "",
    "ponto_entrada": "",
    "modo": "executavel",
    "onefile": False,
    "console": False,
    "dependencias": [],
    "add_data": [],
    "hidden_imports": [],
    "collect_submodules": [],
    "collect_all": [],
    "itens_projeto": [],
    "requirements_extra": [],
    "arquivos_extra": [],
    "datas_incluir": [],
    "datas_excluir": [],
    "datas_confirmadas": [],
    "modulos_excluir": [],
}

_PADRAO_RELEASE = {
    "nome": "",
    "versao": "0.1.0",
    "icone": "",
    "ponto_entrada": "",
    "modo": "release",
    "console": False,
    "dependencias": [],
    "requirements": [],
    "hidden_imports": [],
    "collect_submodules": [],
    "collect_all": [],
    "extra_deps": [],
    "add_data": [],
    "itens_projeto": [],
    "release_externo": False,
    "repo_externo": "",
    "pasta_repo_externo": "",
    "license": "none",
    "datas_incluir": [],
    "datas_excluir": [],
    "datas_confirmadas": [],
    "modulos_excluir": [],
}

_CAMPOS_LEVES_RELEASE = (
    "nome",
    "versao",
    "ponto_entrada",
    "icone",
    "release_externo",
    "repo_externo",
    "pasta_repo_externo",
    "license",
    "console",
    "itens_projeto",
    "datas_incluir",
    "datas_excluir",
    "datas_confirmadas",
    "modulos_excluir",
)

_CAMPOS_BUILD_RELEASE = (
    "hidden_imports",
    "collect_submodules",
    "collect_all",
    "extra_deps",
    "add_data",
)

_PADRAO_VERSAO = re.compile(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?\Z")
_NOME_REPO_EXTERNO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\Z")
_LICENCAS_RELEASE = {"none", "MIT", "Apache-2.0", "GPL-3.0"}


def _normalizar_licenca_release(valor) -> str:
    licenca = str(valor or "none").strip()
    if licenca not in _LICENCAS_RELEASE:
        raise ValueError(
            "A licença do Release deve ser none, MIT, Apache-2.0 ou GPL-3.0."
        )
    return licenca


def obter_arquivo_config(caminho_projeto: str) -> str:
    return str(Path(caminho_projeto).resolve() / ".hen" / "executavel" / "executavel.json")


def obter_arquivo_config_release(caminho_projeto: str) -> str:
    return str(Path(caminho_projeto).resolve() / ".hen" / "release" / "release.json")


def excluir_configuracao_distribuicao(
    caminho_projeto: str,
    modo: str,
) -> None:
    """Remove somente os artefatos do modo indicado, sem tocar em credenciais."""
    if modo not in {"executavel", "release"}:
        raise ValueError(f"Modo de exclusão inválido: {modo!r}")

    raiz = Path(caminho_projeto).resolve()
    pasta = raiz / ".hen" / modo
    if pasta.is_dir():
        shutil.rmtree(pasta)
    elif pasta.exists():
        pasta.unlink()

    if modo == "release":
        workflow = raiz / ".github" / "workflows" / "release-executavel.yml"
        if workflow.is_file():
            workflow.unlink()


def nome_repo_externo_valido(nome: str) -> bool:
    texto = str(nome or "").strip()
    return bool(
        _NOME_REPO_EXTERNO.fullmatch(texto)
        and texto not in {".", ".."}
        and not texto.endswith(".")
    )


def slug_repo_externo(nome: str) -> str:
    """Gera um identificador GitHub válido a partir do nome exibido do app."""
    texto = unicodedata.normalize("NFKD", str(nome or ""))
    texto = texto.encode("ascii", "ignore").decode("ascii")
    texto = re.sub(r"[^A-Za-z0-9._-]+", "-", texto).strip(".-_")
    texto = re.sub(r"-{2,}", "-", texto)
    texto = re.sub(r"^[^A-Za-z0-9]+", "", texto)
    texto = texto[:100].rstrip(".-_").lower()
    return texto or "app"


def obter_pasta_repo_externo(caminho_projeto: str, nome: str) -> str:
    if not nome_repo_externo_valido(nome):
        return ""
    raiz = Path(caminho_projeto).resolve()
    return str(raiz.parent / f"{str(nome).strip()}-release")


def normalizar_datas_caminhos(caminho_projeto: str, valores) -> list[str]:
    """Normaliza overrides de dados como caminhos relativos seguros."""
    raiz = Path(caminho_projeto).resolve()
    resultado: list[str] = []
    vistos: set[str] = set()
    for valor in valores or []:
        texto = str(valor or "").replace("\\", "/").strip().strip("/")
        if not texto or texto in {".", ".."}:
            continue
        candidato = (raiz / texto).resolve()
        try:
            candidato.relative_to(raiz)
        except ValueError:
            continue
        chave = texto.casefold()
        if chave not in vistos:
            vistos.add(chave)
            resultado.append(texto)
    return sorted(resultado)


def normalizar_modulos_excluir(valores) -> list[str]:
    """Aceita somente nomes importáveis de módulos para excluir no PyInstaller."""
    resultado: list[str] = []
    vistos: set[str] = set()
    for valor in valores or []:
        modulo = str(valor or "").strip().replace("/", ".").replace("\\", ".")
        partes = modulo.split(".")
        if not modulo or any(not parte.isidentifier() for parte in partes):
            continue
        chave = modulo.casefold()
        if chave not in vistos:
            vistos.add(chave)
            resultado.append(modulo)
    return sorted(resultado)


def _modulo_local(caminho_projeto: str, modulo: str) -> bool:
    raiz = Path(caminho_projeto).resolve()
    partes = modulo.split(".")
    if not partes or any(not parte for parte in partes):
        return True
    for indice in range(1, len(partes) + 1):
        prefixo = Path(*partes[:indice])
        candidatos = (
            raiz / prefixo,
            (raiz / prefixo).with_suffix(".py"),
            raiz / "src" / prefixo,
            (raiz / "src" / prefixo).with_suffix(".py"),
        )
        if any(candidato.exists() for candidato in candidatos):
            return True
    return False


def normalizar_modulos_externos(
    caminho_projeto: str,
    valores,
) -> list[str]:
    """Mantém nomes de módulos externos, sem caminhos de código do projeto."""
    resultado = []
    vistos = set()
    for valor in valores or []:
        modulo = str(valor or "").strip().replace("/", ".").replace("\\", ".")
        if (
            not modulo
            or any(not parte.isidentifier() for parte in modulo.split("."))
            or _modulo_local(caminho_projeto, modulo)
        ):
            continue
        chave = modulo.casefold()
        if chave not in vistos:
            vistos.add(chave)
            resultado.append(modulo)
    return sorted(resultado)


def normalizar_pacotes_externos(
    caminho_projeto: str,
    valores,
) -> list[str]:
    """Aceita requisitos por nome, rejeitando caminhos/pastas do projeto."""
    raiz = Path(caminho_projeto).resolve()
    resultado = []
    vistos = set()
    for valor in valores or []:
        requisito = str(valor or "").strip()
        if (
            not requisito
            or requisito.startswith((".", "-", "/", "\\"))
            or "/" in requisito
            or "\\" in requisito
        ):
            continue
        match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", requisito)
        if not match:
            continue
        pacote = match.group(1)
        if _modulo_local(str(raiz), pacote):
            continue
        chave = requisito.casefold()
        if chave not in vistos:
            vistos.add(chave)
            resultado.append(requisito)
    return sorted(resultado)


def normalizar_collect_submodules(
    caminho_projeto: str,
    valores,
) -> list[str]:
    """Mantém apenas módulos externos; remove pacotes encontrados na raiz."""
    return normalizar_modulos_externos(caminho_projeto, valores)


def _versao_inicial(caminho_projeto: str) -> str:
    versao = obter_versao_atual(
        str(Path(caminho_projeto).resolve()),
        consultar_git=False,
    )
    sem_v = versao[1:] if versao[:1].casefold() == "v" else versao
    return sem_v if _PADRAO_VERSAO.fullmatch(sem_v) else _PADRAO["versao"]


def ler_versao_projeto(caminho_projeto: str) -> str:
    """Lê VERSION como fonte canônica, removendo o prefixo v/V."""
    return _versao_inicial(caminho_projeto)


def _defaults(caminho_projeto: str) -> dict:
    dados = copy.deepcopy(_PADRAO)
    raiz = Path(caminho_projeto).resolve()
    dados["nome"] = raiz.name or "app"
    dados["versao"] = _versao_inicial(str(raiz))
    return dados


def ler_config_executavel_se_existir(caminho_projeto: str) -> dict:
    """Lê a configuração sem criar arquivos ao apenas abrir/trocar de projeto."""
    arquivo = Path(obter_arquivo_config(caminho_projeto))
    dados = _defaults(caminho_projeto)
    if not arquivo.is_file():
        return dados
    try:
        salvo = json.loads(arquivo.read_text(encoding="utf-8"))
        if isinstance(salvo, dict):
            dados.update(salvo)
    except (OSError, json.JSONDecodeError) as exc:
        log.erro(_ARQ, "ler_config_executavel_se_existir", str(exc))
    dados["versao"] = _versao_inicial(caminho_projeto)
    dados["collect_submodules"] = normalizar_collect_submodules(
        caminho_projeto,
        dados.get("collect_submodules"),
    )
    dados["hidden_imports"] = normalizar_modulos_externos(
        caminho_projeto,
        dados.get("hidden_imports"),
    )
    dados["collect_all"] = normalizar_pacotes_externos(
        caminho_projeto,
        dados.get("collect_all"),
    )
    dados["requirements_extra"] = normalizar_pacotes_externos(
        caminho_projeto,
        dados.get("requirements_extra"),
    )
    dados["modulos_excluir"] = normalizar_modulos_excluir(
        dados.get("modulos_excluir")
    )
    dados["itens_projeto"] = normalizar_datas_caminhos(
        caminho_projeto,
        dados.get("itens_projeto"),
    )
    for campo in ("datas_incluir", "datas_excluir", "datas_confirmadas"):
        dados[campo] = normalizar_datas_caminhos(
            caminho_projeto,
            dados.get(campo),
        )
    dados["pasta_repo_externo"] = obter_pasta_repo_externo(
        caminho_projeto,
        str(dados.get("repo_externo") or ""),
    )
    return dados


def ler_config_executavel(caminho_projeto: str) -> dict:
    return ler_config_executavel_se_existir(caminho_projeto)


def salvar_config_executavel(caminho_projeto: str, dados: dict) -> str:
    """Grava JSON atomicamente; caminhos de arquivos permanecem relativos ao projeto."""
    if not isinstance(dados, dict):
        raise TypeError("A configuração do executável deve ser um objeto.")
    normalizado = copy.deepcopy(dados)
    normalizado["versao"] = _versao_inicial(caminho_projeto)
    normalizado["collect_submodules"] = normalizar_collect_submodules(
        caminho_projeto,
        normalizado.get("collect_submodules"),
    )
    normalizado["hidden_imports"] = normalizar_modulos_externos(
        caminho_projeto,
        normalizado.get("hidden_imports"),
    )
    normalizado["collect_all"] = normalizar_pacotes_externos(
        caminho_projeto,
        normalizado.get("collect_all"),
    )
    normalizado["requirements_extra"] = normalizar_pacotes_externos(
        caminho_projeto,
        normalizado.get("requirements_extra"),
    )
    normalizado["modulos_excluir"] = normalizar_modulos_excluir(
        normalizado.get("modulos_excluir")
    )
    normalizado["itens_projeto"] = normalizar_datas_caminhos(
        caminho_projeto,
        normalizado.get("itens_projeto"),
    )
    for campo in ("datas_incluir", "datas_excluir", "datas_confirmadas"):
        normalizado[campo] = normalizar_datas_caminhos(
            caminho_projeto,
            normalizado.get(campo),
        )
    normalizado["pasta_repo_externo"] = obter_pasta_repo_externo(
        caminho_projeto,
        str(normalizado.get("repo_externo") or ""),
    )
    arquivo = Path(obter_arquivo_config(caminho_projeto))
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    fd, temporario = tempfile.mkstemp(prefix=".executavel-", suffix=".json", dir=arquivo.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(normalizado, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temporario, arquivo)
    except Exception:
        try:
            os.unlink(temporario)
        except OSError:
            pass
        raise
    log.ok(_ARQ, "salvar_config_executavel", f"Configuração salva em {arquivo}")
    return str(arquivo)


def salvar_campos_auto(caminho_projeto: str, campos: dict) -> dict:
    """Atualiza somente os campos calculados pela análise do projeto."""
    permitidos = {
        "dependencias", "add_data", "hidden_imports",
        "collect_submodules", "collect_all", "itens_projeto",
    }
    config = ler_config_executavel(caminho_projeto)
    config.update({chave: valor for chave, valor in campos.items() if chave in permitidos})
    salvar_config_executavel(caminho_projeto, config)
    return config


def salvar_campos_auto_release(
    caminho_projeto: str,
    campos: dict,
    requirements_atuais: list[str] | None = None,
) -> dict:
    """Atualiza a análise automática e os requirements exclusivos do Release."""
    permitidos = {
        "dependencias",
        "add_data",
        "itens_projeto",
        "modulos_excluir",
        "hidden_imports",
        "collect_submodules",
        "collect_all",
    }
    config = ler_config_release_se_existir(caminho_projeto)
    for chave, valor in campos.items():
        if chave not in permitidos and chave != "itens_projeto":
            continue
        if chave == "itens_projeto":
            config[chave] = copy.deepcopy(valor)
            continue
        if chave in _CAMPOS_BUILD_RELEASE:
            if chave == "add_data":
                config[chave] = copy.deepcopy(valor)
                continue
            if chave == "collect_all" and not valor:
                continue
            config[chave] = _mesclar_listas(config.get(chave), valor)
        else:
            config[chave] = valor

    detectados = [
        str(item).strip()
        for item in campos.get("dependencias", [])
        if str(item).strip()
    ]
    atuais = (
        requirements_atuais
        if requirements_atuais is not None
        else config.get("requirements", [])
    )
    atuais = [
        str(item).strip()
        for item in (atuais or [])
        if str(item).strip()
    ]

    from _MOTORES_.DISTRIBUIR.requirements import (
        nomes_distribuicao_requisitos,
    )

    resultado: list[str] = []
    nomes_vistos: set[str] = set()
    linhas_vistas: set[str] = set()
    for linha in (*detectados, *atuais):
        nomes = nomes_distribuicao_requisitos([linha])
        chaves = {nome.casefold() for nome in nomes}
        if (chaves and chaves & nomes_vistos) or linha.casefold() in linhas_vistas:
            continue
        resultado.append(linha)
        nomes_vistos.update(chaves)
        linhas_vistas.add(linha.casefold())

    config["requirements"] = resultado
    salvar_config_release(caminho_projeto, config)
    return config


def _lista_config(valor) -> list:
    if not isinstance(valor, (list, tuple)):
        return []
    return copy.deepcopy(list(valor))


def _mesclar_listas(*listas) -> list:
    resultado = []
    vistos = set()
    for lista in listas:
        for item in _lista_config(lista):
            if isinstance(item, str):
                item = item.strip()
                if not item:
                    continue
            chave = json.dumps(item, ensure_ascii=False, sort_keys=True)
            if chave not in vistos:
                vistos.add(chave)
                resultado.append(item)
    return resultado


def _config_release_leve(caminho_projeto: str, config_local: dict) -> dict:
    """Cria a configuração remota sem copiar os arquivos referenciados."""
    raiz = Path(caminho_projeto).resolve()
    resultado = {
        chave: copy.deepcopy(config_local[chave])
        for chave in _CAMPOS_LEVES_RELEASE
        if chave in config_local
    }
    resultado.update({
        "requirements": [],
        "hidden_imports": [],
        "versao": _versao_inicial(str(raiz)),
        "modo": "release",
    })
    resultado.setdefault("nome", raiz.name or "app")
    resultado.setdefault("versao", _versao_inicial(str(raiz)))
    resultado.setdefault("ponto_entrada", "")
    resultado.setdefault("icone", "")
    resultado.setdefault("release_externo", False)
    resultado.setdefault("repo_externo", "")
    resultado.setdefault("license", "none")
    resultado["pasta_repo_externo"] = obter_pasta_repo_externo(
        str(raiz), str(resultado.get("repo_externo") or "")
    )
    return resultado


def ler_config_release_se_existir(caminho_projeto: str) -> dict:
    """Lê somente .hen/release/release.json; não consulta a configuração local."""
    raiz = Path(caminho_projeto).resolve()
    dados = copy.deepcopy(_PADRAO_RELEASE)
    dados["nome"] = raiz.name or "app"
    dados["versao"] = _versao_inicial(str(raiz))
    dados["license"] = _normalizar_licenca_release(dados.get("license"))
    arquivo = Path(obter_arquivo_config_release(str(raiz)))
    if arquivo.is_file():
        try:
            salvo = json.loads(arquivo.read_text(encoding="utf-8"))
            if isinstance(salvo, dict):
                dados.update(salvo)
        except (OSError, json.JSONDecodeError) as exc:
            log.erro(_ARQ, "ler_config_release_se_existir", str(exc))
    dados["versao"] = _versao_inicial(str(raiz))
    requisitos = dados.get("requirements", [])
    dados["requirements"] = (
        [str(item).strip() for item in requisitos if str(item).strip()]
        if isinstance(requisitos, list)
        else []
    )
    for campo in _CAMPOS_BUILD_RELEASE:
        dados[campo] = _lista_config(dados.get(campo))
    dados["collect_submodules"] = normalizar_collect_submodules(
        str(raiz),
        dados.get("collect_submodules"),
    )
    dados["hidden_imports"] = normalizar_modulos_externos(
        str(raiz),
        dados.get("hidden_imports"),
    )
    dados["collect_all"] = normalizar_pacotes_externos(
        str(raiz),
        dados.get("collect_all"),
    )
    dados["extra_deps"] = normalizar_pacotes_externos(
        str(raiz),
        dados.get("extra_deps"),
    )
    dados["modulos_excluir"] = normalizar_modulos_excluir(
        dados.get("modulos_excluir")
    )
    dados["itens_projeto"] = normalizar_datas_caminhos(
        str(raiz),
        dados.get("itens_projeto"),
    )
    for campo in ("datas_incluir", "datas_excluir", "datas_confirmadas"):
        dados[campo] = normalizar_datas_caminhos(
            str(raiz),
            dados.get(campo),
        )
    dados["pasta_repo_externo"] = obter_pasta_repo_externo(
        str(raiz), str(dados.get("repo_externo") or "")
    )
    dados["modo"] = "release"
    return dados


def salvar_config_release(caminho_projeto: str, dados: dict) -> str:
    """Salva a configuração remota e sua lista independente de requirements."""
    if not isinstance(dados, dict):
        raise TypeError("A configuração do release deve ser um objeto.")
    normalizado = copy.deepcopy(dados)
    normalizado["modo"] = "release"
    normalizado["versao"] = _versao_inicial(caminho_projeto)
    normalizado["license"] = _normalizar_licenca_release(
        normalizado.get("license")
    )
    normalizado["collect_submodules"] = normalizar_collect_submodules(
        caminho_projeto,
        normalizado.get("collect_submodules"),
    )
    normalizado["hidden_imports"] = normalizar_modulos_externos(
        caminho_projeto,
        normalizado.get("hidden_imports"),
    )
    normalizado["collect_all"] = normalizar_pacotes_externos(
        caminho_projeto,
        normalizado.get("collect_all"),
    )
    normalizado["extra_deps"] = normalizar_pacotes_externos(
        caminho_projeto,
        normalizado.get("extra_deps"),
    )
    normalizado["modulos_excluir"] = normalizar_modulos_excluir(
        normalizado.get("modulos_excluir")
    )
    normalizado["itens_projeto"] = normalizar_datas_caminhos(
        caminho_projeto,
        normalizado.get("itens_projeto"),
    )
    for campo in ("datas_incluir", "datas_excluir", "datas_confirmadas"):
        normalizado[campo] = normalizar_datas_caminhos(
            caminho_projeto,
            normalizado.get(campo),
        )
    normalizado["pasta_repo_externo"] = obter_pasta_repo_externo(
        caminho_projeto,
        str(normalizado.get("repo_externo") or ""),
    )
    requisitos = normalizado.get("requirements", [])
    if not isinstance(requisitos, list):
        raise TypeError("A lista requirements do release deve ser uma lista.")
    normalizado["requirements"] = [
        str(item).strip() for item in requisitos if str(item).strip()
    ]
    arquivo = Path(obter_arquivo_config_release(caminho_projeto))
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    fd, temporario = tempfile.mkstemp(
        prefix=".release-", suffix=".json", dir=arquivo.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(normalizado, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temporario, arquivo)
        requisitos_path = arquivo.parent / "requirements.txt"
        requisitos_tmp = requisitos_path.with_suffix(".txt.tmp")
        requisitos_tmp.write_text(
            "\n".join(normalizado["requirements"])
            + ("\n" if normalizado["requirements"] else ""),
            encoding="utf-8",
        )
        os.replace(requisitos_tmp, requisitos_path)
    except Exception:
        try:
            os.unlink(temporario)
        except OSError:
            pass
        raise
    log.ok(_ARQ, "salvar_config_release", f"Configuração salva em {arquivo}")
    return str(arquivo)


def garantir_config_release(caminho_projeto: str) -> dict:
    """Cria release.json com metadados leves na primeira entrada."""
    arquivo = Path(obter_arquivo_config_release(caminho_projeto))
    if arquivo.is_file():
        return ler_config_release_se_existir(caminho_projeto)
    local = ler_config_executavel_se_existir(caminho_projeto)
    release = _config_release_leve(caminho_projeto, local)
    salvar_config_release(caminho_projeto, release)
    return release


def garantir_config_build_release(caminho_projeto: str) -> dict:
    """Valida somente dados explicitamente configurados para o Release."""
    raiz = Path(caminho_projeto).resolve()
    atual = ler_config_release_se_existir(str(raiz))
    original = copy.deepcopy(atual)

    from _MOTORES_.DISTRIBUIR.gitignore import (
        GitIgnore,
        deve_pular_arquivo_auto,
        deve_pular_diretorio_auto,
    )

    regras = GitIgnore.from_project(raiz)
    dados_validos = []
    dados_removidos = []
    for item in atual["add_data"]:
        origem = str(item.get("origem") or "") if isinstance(item, dict) else ""
        if not origem:
            dados_removidos.append(repr(item))
            continue
        origem_path = Path(origem)
        if origem_path.is_absolute():
            dados_removidos.append(origem)
            continue
        origem_path = (raiz / origem_path).resolve()
        try:
            relativo = origem_path.relative_to(raiz).as_posix()
        except ValueError:
            dados_removidos.append(origem)
            continue
        existe = origem_path.exists()
        is_dir = origem_path.is_dir()
        ignorado = (
            (deve_pular_diretorio_auto(origem_path, raiz) if is_dir
             else deve_pular_arquivo_auto(origem_path, raiz))
            or (existe and regras.is_ignored(relativo, is_dir=is_dir))
        )
        if not existe or ignorado:
            dados_removidos.append(origem)
            continue
        dados_validos.append(item)
    atual["add_data"] = dados_validos
    if dados_removidos:
        log.aviso(
            _ARQ,
            "garantir_config_build_release",
            "recursos inválidos, ignorados ou locais removidos do Release: "
            + ", ".join(dados_removidos[:10]),
        )

    if atual != original:
        salvar_config_release(str(raiz), atual)
    return atual


def copiar_config_local_para_release(caminho_projeto: str) -> dict:
    """Copia metadados leves sem importar dados e coleta do modo Local."""
    local = ler_config_executavel_se_existir(caminho_projeto)
    release = _config_release_leve(caminho_projeto, local)
    atual = ler_config_release_se_existir(caminho_projeto)
    for campo in ("nome", "versao"):
        valor_atual = str(atual.get(campo) or "").strip()
        if valor_atual:
            release[campo] = atual[campo]
    for campo in ("release_externo", "repo_externo", "license"):
        release[campo] = atual.get(campo, release.get(campo))
    for campo in (
        "requirements",
        "hidden_imports",
        "collect_submodules",
        "collect_all",
        "extra_deps",
        "add_data",
        "datas_incluir",
        "datas_excluir",
        "datas_confirmadas",
        "modulos_excluir",
    ):
        release[campo] = _lista_config(atual.get(campo))
    salvar_config_release(caminho_projeto, release)
    return garantir_config_build_release(caminho_projeto)
