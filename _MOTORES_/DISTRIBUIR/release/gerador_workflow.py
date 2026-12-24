# 📁 _MOTORES_/DISTRIBUIR/release/gerador_workflow.py
"""Gera no projeto os arquivos de build necessários ao GitHub Actions."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from COMPARTILHADO_.processos.processo_sem_console import opcoes_processo_sem_console
from LOG_.log import log
from _MOTORES_.DISTRIBUIR.release.readme_links import (
    CODIGO_ATUALIZADOR_RELEASE,
    normalizar_nome_executavel,
)
from _MOTORES_.DISTRIBUIR.python_modules import (
    descobrir_modulos_python_recursos,
)
from _MOTORES_.DISTRIBUIR.native_packages import (
    codigo_detector_extensoes_nativas,
)

_ARQ = "executavel.gerador_workflow"

_BUILD_CI = r'''"""Build Windows do executável; gerado pela hen Basic IDE."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / ".hen" / "release" / "release.json"
DIST = ROOT / "dist"
COPY_METADATA_PACKAGES = __METADATA_PACKAGES__
LOCAL_HIDDEN_IMPORTS = __LOCAL_HIDDEN_IMPORTS__
__NATIVE_PACKAGE_DETECTOR__
PASTAS_CONTROLE = {".git", ".hen"}
PASTAS_IGNORADAS_AUTO = {
    "__pycache__",
    "build",
    "dist",
    "documentos",
    "docs",
    "test",
    "tests",
}
_GITIGNORE_CACHE = {}


def _falhar(mensagem: str, codigo: int = 1) -> None:
    sys.stderr.write(mensagem + "\n")
    raise SystemExit(codigo)


def _proteger_streams() -> None:
    for nome, modo in (("stdout", "w"), ("stderr", "w"), ("stdin", "r")):
        if getattr(sys, nome, None) is None:
            setattr(sys, nome, open(os.devnull, modo, encoding="utf-8", buffering=1))


def _opcoes_processo() -> dict:
    opcoes = {"stdin": subprocess.DEVNULL}
    if sys.stdout is None:
        opcoes["stdout"] = subprocess.DEVNULL
    if sys.stderr is None:
        opcoes["stderr"] = subprocess.DEVNULL
    if sys.platform == "win32":
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = subprocess.SW_HIDE
        opcoes.update(
            startupinfo=startupinfo,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    return opcoes


def _criar_spec(
    comando: list[str],
    raiz: Path,
    entrada: Path,
    nome: str,
    console: bool,
    spec_path: Path,
) -> None:
    def valores_opcao(opcao: str) -> list[str]:
        return [
            comando[indice + 1]
            for indice, item in enumerate(comando[:-1])
            if item == opcao
        ]

    dados = []
    for valor in valores_opcao("--add-data"):
        origem, separador, destino = valor.partition(";")
        if not separador:
            _falhar(f"Argumento --add-data inválido: {valor}")
        dados.append((origem, destino))

    versao = valores_opcao("--version-file")
    icone = valores_opcao("--icon")
    linhas = [
        "from pathlib import Path",
        f"ROOT = Path({str(raiz)!r})",
        "from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata",
        f"datas = {dados!r}",
        "for _package in " + repr(valores_opcao("--copy-metadata")) + ":",
        "    datas += copy_metadata(_package)",
        "binaries = []",
        f"hiddenimports = {valores_opcao('--hidden-import')!r}",
        f"excludes = {valores_opcao('--exclude-module')!r}",
        f"for _package in {valores_opcao('--collect-submodules')!r}:",
        "    hiddenimports += collect_submodules(_package)",
        f"for _package in {valores_opcao('--collect-all')!r}:",
        "    _datas, _binaries, _hiddenimports = collect_all(_package)",
        "    datas += _datas",
        "    binaries += _binaries",
        "    hiddenimports += _hiddenimports",
        "binaries = list(dict.fromkeys((str(src), dst) for src, dst in binaries))",
        "a = Analysis(",
        f"    [{str(entrada)!r}],",
        "    pathex=[str(ROOT)],",
        "    binaries=binaries,",
        "    datas=datas,",
        "    hiddenimports=sorted(set(hiddenimports)),",
        "    excludes=excludes,",
        "    hookspath=[],",
        "    hooksconfig={},",
        "    runtime_hooks=[],",
        "    noarchive=False,",
        "    optimize=0,",
        ")",
        "pyz = PYZ(a.pure)",
        f"exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name={nome!r},",
        f"          console={console!r}, icon={(icone[0] if icone else None)!r},",
        f"          version={(versao[0] if versao else None)!r})",
    ]
    spec_path.parent.mkdir(parents=True, exist_ok=True)
    spec_path.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def _relativo(valor: str, campo: str) -> Path:
    caminho = Path(str(valor or ""))
    if caminho.is_absolute():
        _falhar(f"{campo} deve ser relativo à pasta do projeto.")
    resolvido = (ROOT / caminho).resolve()
    try:
        resolvido.relative_to(ROOT.resolve())
    except ValueError:
        _falhar(f"{campo} não pode sair da pasta do projeto.")
    if not resolvido.exists():
        _falhar(f"{campo} não existe: {valor}")
    return resolvido


def _destino_seguro(valor: str, campo: str) -> str:
    destino = str(valor or ".").replace("\\", "/").strip()
    caminho = Path(destino)
    if caminho.is_absolute() or ".." in caminho.parts:
        _falhar(f"{campo} não pode sair da pasta do executável.")
    return destino or "."


def _normalizar_modulo(valor: str) -> str:
    partes = str(valor or "").strip().split(".")
    if partes and partes[0].casefold() == "pynacl":
        partes[0] = "nacl"
    return ".".join(partes)


def _modulos_seguros(valores) -> list[str]:
    return sorted({
        nome for valor in valores or []
        if (nome := _normalizar_modulo(str(valor)))
    })


def _ignorados_git(caminhos) -> set[str]:
    candidatos = sorted(set(caminhos) - _GITIGNORE_CACHE.keys())
    if candidatos:
        opcoes = _opcoes_processo()
        opcoes.pop("stdin", None)
        resultado = subprocess.run(
            ["git", "check-ignore", "--no-index", "-z", "--stdin"],
            cwd=ROOT,
            input="".join(f"{caminho}\0" for caminho in candidatos),
            capture_output=True,
            text=True,
            check=False,
            **opcoes,
        )
        if resultado.returncode not in (0, 1):
            _falhar(
                "Não foi possível aplicar o .gitignore aos recursos do Release: "
                + (getattr(resultado, "stderr", None) or "git check-ignore falhou.")
            )
        ignorados = {
            caminho
            for caminho in getattr(resultado, "stdout", "").split("\0")
            if caminho
        }
        for caminho in candidatos:
            _GITIGNORE_CACHE[caminho] = caminho in ignorados
    return {caminho for caminho in caminhos if _GITIGNORE_CACHE[caminho]}


def _dados_locais(caminho: Path, *, is_dir: bool = False) -> bool:
    try:
        resolvido = caminho.resolve()
        partes = resolvido.relative_to(ROOT.resolve()).parts
    except (OSError, ValueError):
        _falhar(f"Arquivo de dados fora do projeto ou inacessível: {caminho}")
    if any(parte.casefold() in PASTAS_CONTROLE for parte in partes):
        return True
    pasta = resolvido if is_dir else resolvido.parent
    while pasta != ROOT.resolve():
        if (pasta / "pyvenv.cfg").is_file():
            return True
        pasta = pasta.parent
    return False


def _pular_diretorio_auto(caminho: Path) -> bool:
    try:
        partes = caminho.resolve().relative_to(ROOT.resolve()).parts
    except (OSError, ValueError):
        return True
    return (
        _dados_locais(caminho, is_dir=True)
        or any(
            parte.startswith(".")
            or parte.casefold() in PASTAS_IGNORADAS_AUTO
            for parte in partes
        )
    )


def _adicionar_dados(comando: list[str], item: dict) -> None:
    if not isinstance(item, dict) or not item.get("origem"):
        return
    origem = _relativo(item["origem"], "Arquivo de dados")
    destino = PurePosixPath(
        _destino_seguro(item.get("destino"), "Destino dos dados")
    )

    if _dados_locais(origem, is_dir=origem.is_dir()):
        return
    if origem.is_file():
        if _ignorados_git([origem.relative_to(ROOT).as_posix()]):
            return
        arquivos = [(origem, destino)]
    elif origem.is_dir():
        arquivos = []
        for atual, diretorios, nomes in os.walk(origem):
            pasta_atual = Path(atual)
            relativos_diretorios = {
                nome: (pasta_atual / nome).relative_to(ROOT).as_posix()
                for nome in diretorios
            }
            ignorados_diretorios = _ignorados_git(
                list(relativos_diretorios.values())
            )
            diretorios[:] = sorted(
                nome for nome in diretorios
                if not _dados_locais(pasta_atual / nome, is_dir=True)
                and relativos_diretorios[nome] not in ignorados_diretorios
            )
            relativos_arquivos = {
                nome: (pasta_atual / nome).relative_to(ROOT).as_posix()
                for nome in nomes
            }
            ignorados_arquivos = _ignorados_git(
                list(relativos_arquivos.values())
            )
            for nome in sorted(nomes):
                arquivo = pasta_atual / nome
                if (
                    not arquivo.is_file()
                    or _dados_locais(arquivo)
                    or relativos_arquivos[nome] in ignorados_arquivos
                ):
                    continue
                arquivo_seguro = arquivo.resolve()
                subcaminho = PurePosixPath(
                    arquivo.relative_to(origem).as_posix()
                )
                arquivos.append((arquivo_seguro, destino / subcaminho))
    else:
        return

    for arquivo, destino_arquivo in arquivos:
        comando += [
            "--add-data",
            f"{arquivo};{destino_arquivo.as_posix()}",
        ]


def _sob_ancestral(caminho: str, ancestral: str) -> bool:
    caminho = str(caminho).replace("\\", "/").strip("/")
    ancestral = str(ancestral).replace("\\", "/").strip("/")
    return caminho == ancestral or caminho.startswith(ancestral + "/")


def _adicionar_datas_selecionadas(comando: list[str], config: dict) -> None:
    incluir = {
        str(item).replace("\\", "/").strip("/")
        for item in (config.get("datas_incluir", []) or [])
        if str(item).strip("/")
    }
    excluir = {
        str(item).replace("\\", "/").strip("/")
        for item in (config.get("datas_excluir", []) or [])
        if str(item).strip("/")
    }
    confirmadas = {
        str(item).replace("\\", "/").strip("/")
        for item in (config.get("datas_confirmadas", []) or [])
        if str(item).strip("/")
    }
    selecionados: dict[tuple[Path, str], None] = {}

    def foi_confirmado(relativo: str) -> bool:
        return any(_sob_ancestral(relativo, item) for item in confirmadas)

    def adicionar(
        caminho: Path,
        destino: str,
        *,
        manual: bool,
    ) -> None:
        if not caminho.exists() or _dados_locais(
            caminho, is_dir=caminho.is_dir()
        ):
            return
        if caminho.is_file():
            rel = caminho.relative_to(ROOT).as_posix()
            if not manual and caminho.suffix.casefold() == ".py":
                return
            if _ignorados_git([rel]) and not (
                manual and foi_confirmado(rel)
            ):
                return
            selecionados[(caminho.resolve(), destino)] = None
            return
        for atual, diretorios, nomes in os.walk(caminho):
            pasta_atual = Path(atual)
            relativos_diretorios = {
                nome: (pasta_atual / nome).relative_to(ROOT).as_posix()
                for nome in diretorios
            }
            if manual:
                diretorios[:] = sorted(
                    nome for nome in diretorios
                    if not _dados_locais(pasta_atual / nome, is_dir=True)
                    and (
                        relativos_diretorios[nome] not in _ignorados_git(
                            [relativos_diretorios[nome]]
                        )
                        or foi_confirmado(relativos_diretorios[nome])
                    )
                )
            else:
                diretorios[:] = sorted(
                    nome for nome in diretorios
                    if not _pular_diretorio_auto(pasta_atual / nome)
                    and relativos_diretorios[nome] not in _ignorados_git(
                        [relativos_diretorios[nome]]
                    )
                )
            for nome in sorted(nomes):
                arquivo = pasta_atual / nome
                if not arquivo.is_file() or _dados_locais(arquivo):
                    continue
                if not manual and arquivo.suffix.casefold() == ".py":
                    continue
                rel = arquivo.relative_to(ROOT).as_posix()
                if _ignorados_git([rel]) and not (
                    manual and foi_confirmado(rel)
                ):
                    continue
                sub = arquivo.relative_to(caminho).parent.as_posix()
                dst = destino if sub == "." else f"{destino.rstrip('/')}/{sub}"
                selecionados[(arquivo.resolve(), dst)] = None

    for origem in sorted(config.get("itens_projeto", []) or []):
        caminho_relativo = Path(str(origem))
        if caminho_relativo.is_absolute() or len(caminho_relativo.parts) != 1:
            continue
        caminho = (ROOT / caminho_relativo).resolve()
        try:
            caminho.relative_to(ROOT.resolve())
        except ValueError:
            continue
        rel = caminho.relative_to(ROOT).as_posix()
        if (
            not caminho.is_dir()
            or _pular_diretorio_auto(caminho)
            or rel in _ignorados_git([rel])
            or any(_sob_ancestral(rel, item) for item in excluir)
        ):
            continue
        adicionar(caminho, rel, manual=False)

    for origem in sorted(incluir):
        caminho = (ROOT / origem).resolve()
        try:
            caminho.relative_to(ROOT.resolve())
        except ValueError:
            continue
        if not caminho.exists() or _dados_locais(
            caminho, is_dir=caminho.is_dir()
        ):
            continue
        adicionar(
            caminho,
            "." if caminho.is_file() else origem,
            manual=True,
        )

    for origem in sorted(excluir):
        for caminho, destino in list(selecionados):
            rel = caminho.relative_to(ROOT).as_posix()
            explicitamente_reincluido = any(
                _sob_ancestral(incluido, origem)
                and _sob_ancestral(rel, incluido)
                for incluido in incluir
            )
            if (
                _sob_ancestral(rel, origem)
                and not explicitamente_reincluido
            ):
                selecionados.pop((caminho, destino))

    for arquivo, destino in sorted(
        selecionados,
        key=lambda item: item[0].as_posix(),
    ):
        rel = arquivo.relative_to(ROOT).as_posix()
        if _ignorados_git([rel]) and not foi_confirmado(rel):
            continue
        comando += [
            "--add-data",
            f"{arquivo};{PurePosixPath(destino).as_posix()}",
        ]

    for item in (config.get("arquivos_extra", []) or []):
        if not isinstance(item, dict):
            continue
        origem = str(item.get("origem") or "").strip()
        destino = str(item.get("destino") or ".").strip() or "."
        if not origem:
            continue
        caminho = (ROOT / origem).resolve()
        if not caminho.exists():
            continue
        rel = caminho.relative_to(ROOT).as_posix()
        if _dados_locais(caminho, is_dir=caminho.is_dir()):
            continue
        if _ignorados_git([rel]):
            continue
        for item_comando in (
            [(caminho, destino)] if caminho.is_file()
            else []
        ):
            arquivo, dst = item_comando
            comando += ["--add-data", f"{arquivo};{PurePosixPath(dst).as_posix()}"]
        if caminho.is_dir():
            for atual, diretorios, nomes in os.walk(caminho):
                pasta_atual = Path(atual)
                diretorios[:] = sorted(
                    nome for nome in diretorios
                    if not _dados_locais(pasta_atual / nome, is_dir=True)
                )
                for nome in sorted(nomes):
                    arquivo = pasta_atual / nome
                    if not arquivo.is_file() or _dados_locais(arquivo):
                        continue
                    rel_arquivo = arquivo.relative_to(caminho).parent.as_posix()
                    dst = destino if rel_arquivo == "." else f"{destino.rstrip('/')}/{rel_arquivo}"
                    if not _ignorados_git([arquivo.relative_to(ROOT).as_posix()]):
                        comando += ["--add-data", f"{arquivo};{PurePosixPath(dst).as_posix()}"]


def main() -> None:
    _proteger_streams()
    try:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        _falhar(f"Não foi possível ler release.json: {exc}")

    nome_original = str(config.get("nome") or "").strip()
    if (
        not nome_original
        or nome_original in {".", ".."}
        or any(c in nome_original for c in '<>:"/\\|?*')
        or any(ord(c) < 32 for c in nome_original)
    ):
        _falhar("O nome do executável contém caracteres inválidos.")
    nome = re.sub(r"[^A-Za-z0-9_.-]+", "-", nome_original).strip(".-") or "app"
    entrada_texto = str(config.get("ponto_entrada") or "").strip()
    if not entrada_texto:
        _falhar("Informe o arquivo Python inicial do projeto.")
    entrada = _relativo(entrada_texto, "Ponto de entrada")
    if entrada.suffix.lower() != ".py":
        _falhar("O ponto de entrada precisa ser um arquivo .py.")
    comando = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--name", nome, "--distpath", str(DIST),
              "--workpath", str(ROOT / ".hen" / "release" / "build" / "work"),
    ]
    # O release remoto é sempre um executável Windows standalone, sem instalador.
    comando.append("--onefile")
    comando.append("--console" if config.get("console") else "--windowed")
    for pacote in COPY_METADATA_PACKAGES:
        comando += ["--copy-metadata", pacote]
    icone = config.get("icone")
    if icone:
        comando += ["--icon", str(_relativo(icone, "Ícone"))]
    _adicionar_datas_selecionadas(comando, config)
    version_file = ROOT / "VERSION"
    if version_file.is_file():
        comando += ["--add-data", f"{version_file};."]
    native_distributions = detectar_pacotes_com_extensoes_nativas()
    native_packages = set()
    native_modules = set()
    for distribution, imports in sorted(native_distributions.items()):
        detected = imports["packages"] + imports["modules"]
        sys.stdout.write(
            f"[DISTRIBUIR] Extensões nativas detectadas: "
            f"{distribution} -> {', '.join(detected)}\n"
        )
        native_packages.update(imports["packages"])
        native_modules.update(imports["modules"])
    hidden_imports = sorted(set(
        _modulos_seguros(config.get("hidden_imports", []))
        + LOCAL_HIDDEN_IMPORTS
        + list(native_modules)
    ))
    for item in hidden_imports:
        comando += ["--hidden-import", item]
    for item in _modulos_seguros(config.get("modulos_excluir", [])):
        if all(parte.isidentifier() for parte in item.split(".")):
            comando += ["--exclude-module", item]
    for item in _modulos_seguros(config.get("collect_submodules", [])):
        comando += ["--collect-submodules", item]
    pacotes_collect_all = set(_modulos_seguros([
        *(config.get("collect_all", []) or []),
        *(config.get("extra_deps", []) or []),
    ])) | native_packages
    for item in sorted(pacotes_collect_all):
        comando += ["--collect-all", item]

    versao = str(config.get("versao") or "0.1.0").strip().lstrip("vV")
    versao_partes = versao.replace("-", ".").split(".")
    versao_partes = (versao_partes + ["0", "0", "0"])[:4]
    versao_partes = [parte if parte.isdigit() else "0" for parte in versao_partes]
    pasta_build = ROOT / ".hen" / "release" / "build"
    pasta_build.mkdir(parents=True, exist_ok=True)
    metadata = pasta_build / "versioninfo.yml"
    metadata.write_text(
        "Version: " + ".".join(versao_partes) + "\n"
        + "FileDescription: " + json.dumps(nome, ensure_ascii=False) + "\n"
        + "InternalName: " + json.dumps(nome, ensure_ascii=False) + "\n"
        + "OriginalFilename: " + json.dumps(nome + ".exe", ensure_ascii=False) + "\n"
        + "ProductName: " + json.dumps(nome, ensure_ascii=False) + "\n"
        + "Translation: 1033, 1200\n",
        encoding="utf-8",
    )
    version_file = pasta_build / "versionfile.txt"
    gerador = subprocess.run(
        [sys.executable, "-m", "pyinstaller_versionfile",
         "--source-format", "yaml", str(metadata),
         "--outfile", str(version_file)],
        cwd=ROOT, check=False, **_opcoes_processo(),
    )
    if gerador.returncode == 0 and version_file.is_file():
        comando += ["--version-file", str(version_file)]

    comando.append(str(entrada))
    spec_path = pasta_build / f"{nome}.spec"
    _criar_spec(
        comando,
        ROOT,
        entrada,
        nome,
        bool(config.get("console")),
        spec_path,
    )
    comando_build = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(DIST),
        "--workpath",
        str(ROOT / ".hen" / "release" / "build" / "work"),
        str(spec_path),
    ]
    concluido = subprocess.run(
        comando_build, cwd=ROOT, check=False, **_opcoes_processo()
    )
    if concluido.returncode:
        _falhar("PyInstaller falhou.", concluido.returncode)

    artefato = DIST / f"{nome}.exe"
    if not artefato.is_file():
        _falhar(f"Executável não encontrado: {artefato}")
    sys.stdout.write(f"Artefato pronto: {artefato}\n")


if __name__ == "__main__":
    main()
'''


def _versao_python_projeto(caminho_projeto: Path) -> str:
    from _MOTORES_.DISTRIBUIR.venv_projeto import achar_python_projeto
    python = achar_python_projeto(str(caminho_projeto))
    if not python:
        return "3.12"
    try:
        resultado = subprocess.run(
            [python, "-c", "import sys; sys.stdout.write(f'{sys.version_info.major}.{sys.version_info.minor}')"],
            cwd=caminho_projeto, capture_output=True, text=True, timeout=10,
            **opcoes_processo_sem_console(capturar_saida=True),
        )
        if resultado.returncode == 0 and re.fullmatch(r"\d+\.\d+", resultado.stdout.strip()):
            return resultado.stdout.strip()
    except Exception as exc:
        log.aviso(_ARQ, "_versao_python_projeto", str(exc))
    return "3.12"


def gerar_workflow_release(
    caminho_projeto: str,
    config: dict | None = None,
    repositorio_externo: str | None = None,
) -> str:
    raiz = Path(caminho_projeto).resolve()
    from _MOTORES_.DISTRIBUIR.config import (
        garantir_config_build_release,
        obter_arquivo_config_release,
    )

    caminho_config_release = Path(obter_arquivo_config_release(str(raiz)))
    if not caminho_config_release.is_file():
        raise FileNotFoundError(
            "A configuração .hen/release/release.json precisa existir antes "
            "de gerar o workflow."
        )
    config = garantir_config_build_release(str(raiz))
    pasta_release = caminho_config_release.parent
    caminho_ci = pasta_release / "build_ci.py"
    caminho_ci.parent.mkdir(parents=True, exist_ok=True)
    requisitos = config.get("requirements", []) or []
    linhas_requisitos = (
        [str(item).strip() for item in requisitos if str(item).strip()]
        if isinstance(requisitos, list)
        else []
    )
    arquivo_requisitos = pasta_release / "requirements.txt"
    arquivo_requisitos.write_text(
        "\n".join(linhas_requisitos)
        + ("\n" if linhas_requisitos else ""),
        encoding="utf-8",
    )
    from _MOTORES_.DISTRIBUIR.requirements import nomes_distribuicao_requisitos

    metadados = nomes_distribuicao_requisitos(linhas_requisitos)
    modulos_locais = descobrir_modulos_python_recursos(raiz, config)
    build_ci = _BUILD_CI.replace("__METADATA_PACKAGES__", repr(metadados), 1)
    build_ci = build_ci.replace(
        "__LOCAL_HIDDEN_IMPORTS__",
        repr(modulos_locais),
        1,
    )
    build_ci = build_ci.replace(
        "__NATIVE_PACKAGE_DETECTOR__",
        codigo_detector_extensoes_nativas(),
        1,
    )
    caminho_ci.write_text(build_ci, encoding="utf-8")

    nome_configurado = str(config.get("nome") or "app").strip() or "app"
    nome_executavel = normalizar_nome_executavel(nome_configurado)
    titulo_projeto = str(config.get("nome") or raiz.name).strip() or raiz.name
    artefato = f"dist/{nome_executavel}.exe"
    python_version = _versao_python_projeto(raiz)
    etapas_readme_publico = ""
    if repositorio_externo:
        partes_repo = str(repositorio_externo).split("/")
        if (
            len(partes_repo) != 2
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", partes_repo[0])
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", partes_repo[1])
            or partes_repo[1].endswith(".")
        ):
            raise ValueError("O destino externo deve estar no formato owner/repo válido.")
        credencial_release = "secrets.RELEASE_EXTERN_TOKEN"
        repositorio_release = (
            "          repository: " + json.dumps(str(repositorio_externo)) + "\n"
        )
        caminho_atualizador = pasta_release / "atualizar_readme.py"
        caminho_atualizador.write_text(
            CODIGO_ATUALIZADOR_RELEASE,
            encoding="utf-8",
        )
        etapas_readme_publico = (
            "      - name: Checkout do README público\n"
            "        uses: actions/checkout@v4\n"
            "        with:\n"
            f"          repository: {json.dumps(str(repositorio_externo))}\n"
            "          token: ${{ secrets.RELEASE_EXTERN_TOKEN }}\n"
            "          path: .release-public\n"
            "          fetch-depth: 0\n"
            "          persist-credentials: true\n"
            "      - name: Atualizar e publicar links no README público\n"
            "        shell: pwsh\n"
            "        env:\n"
            "          HEN_RELEASE_TAG: ${{ github.ref_name }}\n"
            f"          HEN_RELEASE_REPOSITORY: {json.dumps(str(repositorio_externo))}\n"
            f"          HEN_RELEASE_EXECUTABLE: {json.dumps(nome_executavel + '.exe')}\n"
            f"          HEN_RELEASE_TITLE: {json.dumps(titulo_projeto)}\n"
            "        run: |\n"
            "          python .hen/release/atualizar_readme.py `\n"
            "            --readme .release-public/README.md `\n"
            "            --repository \"$env:HEN_RELEASE_REPOSITORY\" `\n"
            "            --executable \"$env:HEN_RELEASE_EXECUTABLE\" `\n"
            "            --tag \"$env:HEN_RELEASE_TAG\" `\n"
            "            --title \"$env:HEN_RELEASE_TITLE\"\n"
            "          if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\n"
            "          git -C .release-public add -- README.md\n"
            "          if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\n"
            "          git -C .release-public diff --cached --quiet\n"
            "          $diffStatus = $LASTEXITCODE\n"
            "          if ($diffStatus -eq 1) {\n"
            "            git -C .release-public config user.name \"github-actions[bot]\"\n"
            "            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\n"
            "            git -C .release-public config user.email \"41898282+github-actions[bot]@users.noreply.github.com\"\n"
            "            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\n"
            "            git -C .release-public commit -m \"docs: update release download links\"\n"
            "            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\n"
            "            $branch = git -C .release-public branch --show-current\n"
            "            if ($LASTEXITCODE -ne 0 -or -not $branch) { throw \"Could not determine public repository branch.\" }\n"
            "            git -C .release-public push origin \"HEAD:$branch\"\n"
            "            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\n"
            "          } elseif ($diffStatus -ne 0) {\n"
            "            exit $diffStatus\n"
            "          }\n"
        )
    else:
        credencial_release = "secrets.GITHUB_TOKEN"
        repositorio_release = ""
    workflow = (
        "name: Build e release do executável\n\n"
        "on:\n"
        "  push:\n"
        "    tags:\n"
        "      - 'v*'\n"
        "  workflow_dispatch:\n\n"
        "permissions:\n"
        "  contents: write\n\n"
        "jobs:\n"
        "  build-windows:\n"
        "    runs-on: windows-latest\n"
        "    steps:\n"
        "      - name: Checkout\n"
        "        uses: actions/checkout@v4\n"
        "      - name: Configurar Python\n"
        "        uses: actions/setup-python@v5\n"
        "        with:\n"
        f"          python-version: {json.dumps(python_version)}\n"
        "      - name: Instalar dependências do projeto\n"
        "        shell: pwsh\n"
        "        run: |\n"
        "          if (Test-Path '.hen/release/requirements.txt') { python -m pip install -r '.hen/release/requirements.txt' }\n"
        "          python -m pip install pyinstaller pyinstaller-versionfile\n"
        "      - name: Gerar executável\n"
        "        run: python .hen/release/build_ci.py\n"
        "      - name: Publicar release\n"
        "        uses: softprops/action-gh-release@v2\n"
        "        with:\n"
        f"          token: ${{{{ {credencial_release} }}}}\n"
        + repositorio_release
        + "          files: " + json.dumps(artefato) + "\n"
        + etapas_readme_publico
    )
    destino = raiz / ".github" / "workflows" / "release-executavel.yml"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(workflow, encoding="utf-8")
    log.ok(_ARQ, "gerar_workflow_release", f"Workflow criado em {destino}")
    return str(destino)
