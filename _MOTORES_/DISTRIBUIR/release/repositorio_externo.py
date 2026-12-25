# 📁 _MOTORES_/DISTRIBUIR/release/repositorio_externo.py
"""Preparação isolada da pasta irmã para distribuição pública de releases."""
from __future__ import annotations

import re
import shutil
from datetime import date
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from LOG_.log import log
from _NUCLEO_.contratos import CapabilityUnavailable


_ARQ = "executavel.repositorio_externo"
_NOME_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\Z")
_NOME_OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}\Z")
_LICENCAS_SPDX = {
    "MIT": "MIT",
    "Apache-2.0": "Apache-2.0",
    "GPL-3.0": "GPL-3.0-only",
}


class ErroRepositorioPublico(RuntimeError):
    def __init__(self, codigo: str, mensagem: str):
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem

    def __str__(self) -> str:
        return f"[{self.codigo}] {super().__str__()}"


def _classificar_falha_git(texto: str) -> str:
    normalizado = texto.casefold()
    conflitos = (
        "conflict",
        "conflito",
        "could not apply",
        "resolve all conflicts",
    )
    rede = (
        "could not connect",
        "couldn't connect",
        "failed to connect",
        "timed out",
        "timeout",
        "port 443",
        "could not resolve",
        "unable to access",
    )
    if any(trecho in normalizado for trecho in conflitos):
        return "conflito_rebase"
    if any(trecho in normalizado for trecho in rede):
        return "falha_rede_github"
    return "erro_git"


def _sincronizar_repositorio_publico(host, destino: str) -> None:
    branch_result = host.run_git(["branch", "--show-current"], destino)
    if isinstance(branch_result, CapabilityUnavailable):
        raise ErroRepositorioPublico(
            "sincronizacao_publica_falhou", branch_result.message
        )
    branch = str(branch_result.saida or "").strip()
    if not branch:
        branch = "main"

    fetch = host.run_git(["fetch", "origin"], destino, authenticated=True)
    if isinstance(fetch, CapabilityUnavailable):
        raise ErroRepositorioPublico(
            "sincronizacao_publica_falhou", fetch.message
        )
    if not fetch.ok:
        texto = str(fetch.saida or fetch.erro or "")
        raise ErroRepositorioPublico(
            "falha_rede_github"
            if _classificar_falha_git(texto) == "falha_rede_github"
            else "sincronizacao_publica_falhou",
            f"git fetch origin falhou: {texto or 'Git retornou erro.'}",
        )

    pull = host.run_git(
        ["pull", "--rebase", "origin", branch],
        destino,
        authenticated=True,
    )
    if isinstance(pull, CapabilityUnavailable):
        raise ErroRepositorioPublico(
            "sincronizacao_publica_falhou", pull.message
        )
    if pull.ok:
        return

    texto_pull = str(pull.saida or pull.erro or "")
    classificacao = _classificar_falha_git(texto_pull)
    abort = host.run_git(["rebase", "--abort"], destino)
    abort_ok = (
        not isinstance(abort, CapabilityUnavailable)
        and abort.ok
    )
    abort_texto = (
        "O rebase foi abortado com segurança."
        if abort_ok
        else "O rebase não pôde ser abortado automaticamente."
    )
    codigo = (
        "falha_rede_github"
        if classificacao == "falha_rede_github"
        else "sincronizacao_publica_falhou"
    )
    raise ErroRepositorioPublico(
        codigo,
        f"git pull --rebase origin {branch} falhou: "
        f"{texto_pull or 'Git retornou erro.'} {abort_texto}",
    )


def _texto_licenca(licenca: str, owner: str) -> str:
    spdx = _LICENCAS_SPDX.get(licenca)
    if spdx is None:
        raise ValueError(
            "A licença precisa ser none, MIT, Apache-2.0 ou GPL-3.0."
        )

    url = (
        "https://raw.githubusercontent.com/spdx/license-list-data/"
        f"v3.27.0/text/{spdx}.txt"
    )
    try:
        with urlopen(Request(url), timeout=15) as resposta:
            conteudo = resposta.read().decode("utf-8")
    except (OSError, UnicodeDecodeError, URLError) as exc:
        raise RuntimeError(
            f"Não foi possível obter o texto SPDX da licença {licenca}: {exc}"
        ) from exc

    ano = str(date.today().year)
    titular = owner.strip() or "the authors"
    if licenca == "MIT":
        conteudo = conteudo.replace("<year>", ano).replace(
            "<copyright holders>", titular
        )
        if "<year>" in conteudo or "<copyright holders>" in conteudo:
            raise RuntimeError(
                f"O template SPDX da licença {licenca} contém placeholders "
                "não reconhecidos."
            )
        if not re.search(r"(?im)^Copyright\b", conteudo):
            conteudo = f"Copyright (c) {ano} {titular}\n\n{conteudo}"
    else:
        conteudo = f"Copyright (C) {ano} {titular}\n\n{conteudo}"
    return conteudo.rstrip() + "\n"


def _validar_resultado(resultado, etapa: str) -> str:
    if isinstance(resultado, CapabilityUnavailable):
        raise RuntimeError(resultado.message)
    texto = str(resultado.saida or resultado.erro or "").strip()
    if not resultado.ok:
        raise RuntimeError(f"{etapa} falhou: {texto or 'Git retornou erro.'}")
    return str(resultado.saida or "")


def _normalizar_remoto(url: str) -> str:
    texto = str(url or "").strip()
    ssh = re.fullmatch(r"git@github\.com:(.+?)(?:\.git)?", texto, re.IGNORECASE)
    if ssh:
        caminho = ssh.group(1)
    else:
        partes = urlsplit(texto)
        if partes.hostname is None or partes.hostname.casefold() != "github.com":
            return ""
        caminho = partes.path.strip("/").removesuffix(".git")
    componentes = [parte for parte in caminho.split("/") if parte]
    if len(componentes) != 2:
        return ""
    return "/".join(componente.casefold() for componente in componentes)


def preparar_repositorio_release_externo(
    caminho_projeto: str,
    nome_repo: str,
    repositorio: dict,
    host,
    license: str = "none",
) -> str:
    """Cria ou sincroniza a pasta irmã sem copiar o código do projeto privado.

    A rotina pode adicionar README e LICENSE, nunca força push nem substitui
    arquivos já existentes.
    """
    license = str(license or "none").strip()
    if license not in {"none", *_LICENCAS_SPDX}:
        raise ValueError(
            "A licença precisa ser none, MIT, Apache-2.0 ou GPL-3.0."
        )
    nome_repo = str(nome_repo or "").strip()
    if (
        not _NOME_REPO.fullmatch(nome_repo)
        or nome_repo in {".", ".."}
        or nome_repo.endswith(".")
    ):
        raise ValueError("Nome de repositório público inválido.")

    owner = str(repositorio.get("owner") or "").strip()
    nome_api = str(repositorio.get("name") or "").strip()
    clone_url = str(repositorio.get("clone_url") or "").strip()
    partes_clone = urlsplit(clone_url)
    if (
        not _NOME_OWNER.fullmatch(owner)
        or nome_api.casefold() != nome_repo.casefold()
        or partes_clone.scheme != "https"
        or partes_clone.hostname != "github.com"
        or partes_clone.username is not None
        or partes_clone.password is not None
        or not partes_clone.path.strip("/")
    ):
        raise ValueError("Metadados do repositório público estão incompletos ou inválidos.")

    raiz = Path(caminho_projeto).resolve()
    if not raiz.is_dir():
        raise ValueError("A raiz do projeto privado não existe.")
    destino = raiz.parent / f"{nome_repo}-release"
    if destino.is_symlink():
        raise RuntimeError("A pasta de release não pode ser um link simbólico.")
    destino_resolvido = destino.resolve()
    if raiz == destino_resolvido or raiz in destino_resolvido.parents:
        raise RuntimeError("A pasta de release precisa ficar fora do projeto privado.")
    if destino.exists() and not destino.is_dir():
        raise RuntimeError(f"O destino local já existe e não é uma pasta: {destino}")
    destino.mkdir(parents=True, exist_ok=True)

    possui_git = host.git_has_repository(str(destino))
    if isinstance(possui_git, CapabilityUnavailable):
        raise RuntimeError(possui_git.message)

    if not possui_git:
        conteudo_existente = list(destino.iterdir())
        refs_remotas = _validar_resultado(
            host.run_git(
                ["ls-remote", "--heads", clone_url],
                str(raiz),
                authenticated=True,
            ),
            "Consulta do repositório de distribuição",
        )
        if refs_remotas.strip():
            if conteudo_existente:
                raise RuntimeError(
                    f"A pasta {destino} contém arquivos e o repositório público "
                    "já tem histórico. Clone o repositório nessa pasta antes de "
                    "continuar; nenhum arquivo local foi substituído."
                )
            _validar_resultado(
                host.run_git(
                    ["clone", clone_url, str(destino)],
                    str(raiz),
                    authenticated=True,
                ),
                "Clone do repositório público",
            )
            possui_git = True

    if not possui_git:
        inicializacao = host.run_git(["init", "-b", "main"], str(destino))
        if isinstance(inicializacao, CapabilityUnavailable):
            raise RuntimeError(inicializacao.message)
        if not inicializacao.ok:
            _validar_resultado(
                host.run_git(["init"], str(destino)),
                "Inicialização do repositório público local",
            )
            _validar_resultado(
                host.run_git(["branch", "-M", "main"], str(destino)),
                "Criação da branch inicial",
            )

    origem = host.run_git(["remote", "get-url", "origin"], str(destino))
    if isinstance(origem, CapabilityUnavailable):
        raise RuntimeError(origem.message)
    remoto_atual = str(origem.saida or "").strip() if origem.ok else ""
    if remoto_atual:
        if _normalizar_remoto(remoto_atual) != f"{owner}/{nome_repo}".casefold():
            raise RuntimeError(
                "A pasta local já aponta para outro origin; a IDE não vai "
                "substituir esse remoto."
            )
    else:
        _validar_resultado(
            host.run_git(
                ["remote", "add", "origin", clone_url],
                str(destino),
            ),
            "Configuração do remoto público",
        )

    if possui_git:
        _sincronizar_repositorio_publico(host, str(destino))

    readme = destino / "README.md"
    readme_rastreado = host.run_git(
        ["ls-files", "--error-unmatch", "README.md"], str(destino)
    )
    if isinstance(readme_rastreado, CapabilityUnavailable):
        raise RuntimeError(readme_rastreado.message)
    if not readme.exists() and not readme_rastreado.ok:
        readme_origem = raiz / "README.md"
        if readme_origem.is_file():
            shutil.copy2(readme_origem, readme)
        else:
            readme.write_text(
                f"# {nome_repo}\n\n"
                "Releases públicos e notas de versão do aplicativo.\n",
                encoding="utf-8",
            )

    arquivos_iniciais = []
    estado_readme = host.run_git(
        ["status", "--porcelain", "--", "README.md"], str(destino)
    )
    texto_estado = _validar_resultado(estado_readme, "Verificação do README")
    if texto_estado.strip() and not readme_rastreado.ok:
        arquivos_iniciais.append("README.md")

    license_nova = False
    if license != "none":
        arquivo_licenca = destino / "LICENSE"
        licenca_rastreada = host.run_git(
            ["ls-files", "--error-unmatch", "LICENSE"], str(destino)
        )
        if isinstance(licenca_rastreada, CapabilityUnavailable):
            raise RuntimeError(licenca_rastreada.message)
        if (
            arquivo_licenca.exists()
            or arquivo_licenca.is_symlink()
            or licenca_rastreada.ok
        ):
            log.aviso(
                _ARQ,
                "preparar_repositorio_release_externo",
                "LICENSE já existe no repositório público; arquivo preservado "
                "sem sobrescrita.",
            )
        else:
            arquivo_licenca.write_text(
                _texto_licenca(license, owner),
                encoding="utf-8",
                newline="\n",
            )
            license_nova = True

    if license_nova:
        arquivos_iniciais.append("LICENSE")

    if arquivos_iniciais:
        _validar_resultado(
            host.run_git(
                ["add", "--force", "--", *arquivos_iniciais],
                str(destino),
            ),
            "Preparação dos arquivos públicos",
        )
        _validar_resultado(
            host.run_git(
                [
                    "config",
                    "user.name",
                    owner,
                ],
                str(destino),
            ),
            "Configuração do autor Git",
        )
        _validar_resultado(
            host.run_git(
                [
                    "config",
                    "user.email",
                    f"{owner}@users.noreply.github.com",
                ],
                str(destino),
            ),
            "Configuração do e-mail Git",
        )
        _validar_resultado(
            host.run_git(
                [
                    "commit",
                    "--only",
                    "-m",
                    "Initialize public release repository",
                    "--",
                    *arquivos_iniciais,
                ],
                str(destino),
            ),
            "Commit inicial dos arquivos públicos",
        )
        branch_result = host.run_git(
            ["branch", "--show-current"], str(destino)
        )
        branch = _validar_resultado(branch_result, "Leitura da branch").strip()
        if not branch:
            branch = "main"
            _validar_resultado(
                host.run_git(["branch", "-M", branch], str(destino)),
                "Renomeação da branch inicial",
            )
        push = host.run_git(
            ["push", "-u", "origin", branch],
            str(destino),
            authenticated=True,
        )
        if isinstance(push, CapabilityUnavailable):
            raise ErroRepositorioPublico(
                "sincronizacao_publica_falhou", push.message
            )
        if not push.ok:
            texto = str(push.saida or push.erro or "")
            normalizado = texto.casefold()
            if _classificar_falha_git(texto) == "falha_rede_github":
                raise ErroRepositorioPublico(
                    "falha_rede_github",
                    f"Envio ao repositório público falhou: {texto}",
                )
            if any(
                trecho in normalizado
                for trecho in (
                    "non-fast-forward",
                    "fetch first",
                    "rejected",
                    "remote contains work",
                )
            ):
                raise ErroRepositorioPublico(
                    "push_rejeitado_externo",
                    f"Envio ao repositório público rejeitado: {texto}",
                )
            raise ErroRepositorioPublico(
                "sincronizacao_publica_falhou",
                f"Envio dos arquivos públicos falhou: "
                f"{texto or 'Git retornou erro.'}",
            )

    return str(destino_resolvido)
