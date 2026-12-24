# 📁 _MOTORES_/GITS/git_ignore_global.py
"""Persistência das regras Ignore Global da hen IDE."""
import os
import stat
import subprocess
import tempfile
import threading
from pathlib import Path

from CONFIGURA_ import PASTA_APPDATA
from COMPARTILHADO_.processos.processo_sem_console import opcoes_processo_sem_console


PADROES_IGNORE_GLOBAL_PADRAO = (
    "dist/",
    "build/",
    "__pycache__/",
    ".hein/",
    ".hen/executavel/",
    ".hen/release/",
)


class IgnoreGlobalGit:
    """Mantém as regras da IDE em AppData e preserva excludes globais existentes."""

    def __init__(self, pasta_appdata: str | os.PathLike | None = None):
        self.pasta_appdata = Path(pasta_appdata or PASTA_APPDATA)
        self.pasta_appdata.mkdir(parents=True, exist_ok=True)
        self.arquivo = self.pasta_appdata / "git_ignore_global.txt"
        self.arquivo_combinado = (
            self.pasta_appdata / "git_ignore_global_combinado.txt"
        )
        self.arquivo_origem = self.pasta_appdata / "git_ignore_global_origem.txt"
        self._lock = threading.RLock()
        if not self.arquivo.exists():
            self._escrever_atomico(
                self.arquivo,
                "\n".join(PADROES_IGNORE_GLOBAL_PADRAO) + "\n",
            )

    @staticmethod
    def analisar_texto(texto: str) -> list[str]:
        """Converte o campo separado por vírgulas em padrões gitignore."""
        resultado = []
        vistos = set()
        for linha in (texto or "").splitlines():
            for item in linha.split(","):
                padrao = item.strip()
                if padrao and "\0" not in padrao and padrao not in vistos:
                    vistos.add(padrao)
                    resultado.append(padrao)
        return resultado

    def carregar(self) -> list[str]:
        try:
            texto = self.arquivo.read_text(encoding="utf-8")
        except FileNotFoundError:
            texto = "\n".join(PADROES_IGNORE_GLOBAL_PADRAO)
        return [
            linha.strip()
            for linha in texto.splitlines()
            if linha.strip() and not linha.lstrip().startswith("#")
        ]

    def texto(self) -> str:
        return ", ".join(self.carregar())

    def salvar(self, texto: str) -> list[str]:
        padroes = self.analisar_texto(texto)
        with self._lock:
            conteudo = "\n".join(padroes)
            self._escrever_atomico(
                self.arquivo,
                f"{conteudo}\n" if conteudo else "",
            )
        return padroes

    @staticmethod
    def _normalizar_caminho_relativo(caminho: str) -> str:
        caminho = str(caminho or "").replace("\\", "/").strip()
        partes = [parte for parte in caminho.split("/") if parte not in {"", "."}]
        if not partes or any(parte == ".." for parte in partes):
            raise ValueError("O caminho precisa estar dentro da raiz do projeto.")
        return "/".join(partes)

    def adicionar_caminho(self, caminho: str, pasta: bool = False) -> str:
        """Adiciona uma regra global ancorada para um caminho do projeto."""
        relativo = self._normalizar_caminho_relativo(caminho)
        regra = f"/{relativo}" + ("/" if pasta else "")
        regras = self.carregar()
        if regra not in regras:
            regras.append(regra)
            self.salvar("\n".join(regras))
        return regra

    def remover_regra(self, regra: str) -> bool:
        """Remove somente a regra global exata que originou o bloqueio."""
        regra = str(regra or "").strip()
        if not regra or "\0" in regra:
            return False
        regras = self.carregar()
        restantes = [atual for atual in regras if atual != regra]
        if len(restantes) == len(regras):
            return False
        self.salvar("\n".join(restantes))
        return True

    def arquivo_para_git(self, git_cmd: str = "git") -> tuple[str, str]:
        """Configura o excludesFile global sem descartar regras preexistentes.

        Quando já existe um excludesFile externo, sua origem é registrada em
        AppData e suas regras são combinadas com as regras da IDE. O Git global
        passa então a apontar para o arquivo combinado.
        """
        with self._lock:
            try:
                existente = self._config_excludes_existente(git_cmd)
                caminho_appdata = self.arquivo.resolve()
                caminho_combinado = self.arquivo_combinado.resolve()

                if existente is None:
                    destino = caminho_appdata
                    self._validar_arquivo(destino, gravavel=True)
                else:
                    caminho_existente = Path(existente).expanduser()
                    caminho_normalizado = caminho_existente.resolve()

                    if caminho_normalizado == caminho_appdata:
                        destino = caminho_appdata
                        self._validar_arquivo(destino, gravavel=True)
                    elif caminho_normalizado == caminho_combinado:
                        try:
                            origem_salva = self.arquivo_origem.read_text(
                                encoding="utf-8"
                            ).strip()
                        except FileNotFoundError:
                            origem_salva = ""
                        if origem_salva:
                            origem = Path(origem_salva).expanduser()
                            regras_existentes = self._ler_arquivo_regular(origem)
                            self._gravar_combinado(regras_existentes)
                        self._validar_arquivo(caminho_combinado, gravavel=True)
                        destino = caminho_combinado
                    else:
                        regras_existentes = self._ler_arquivo_regular(
                            caminho_existente
                        )
                        self._gravar_combinado(regras_existentes)
                        self._escrever_atomico(
                            self.arquivo_origem,
                            str(caminho_existente) + "\n",
                        )
                        destino = caminho_combinado
            except (OSError, RuntimeError, ValueError) as exc:
                return "", f"Não consegui preparar core.excludesFile: {exc}"

            if existente and Path(existente).expanduser().resolve() == destino:
                return str(destino), ""

            try:
                resultado = subprocess.run(
                    [
                        git_cmd,
                        "config",
                        "--global",
                        "--replace-all",
                        "core.excludesFile",
                        str(destino),
                    ],
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=5,
                    **opcoes_processo_sem_console(capturar_saida=True),
                )
            except Exception as exc:
                return "", f"Não consegui configurar core.excludesFile: {exc}"
            if resultado.returncode != 0:
                detalhe = resultado.stderr.strip() or (
                    "o Git recusou a configuração global"
                )
                return "", (
                    f"Não consegui configurar core.excludesFile: {detalhe}"
                )
            return str(destino), ""

    def _gravar_combinado(self, regras_existentes: str) -> None:
        regras_ide = self._ler_arquivo_regular(self.arquivo)
        partes = [
            parte.rstrip("\n")
            for parte in (regras_ide, regras_existentes)
            if parte.strip()
        ]
        combinado = "\n".join(partes)
        self._validar_arquivo(self.arquivo_combinado, gravavel=True, criar=True)
        self._escrever_atomico(
            self.arquivo_combinado,
            f"{combinado}\n" if combinado else "",
        )
        self._validar_arquivo(self.arquivo_combinado, gravavel=True)

    @staticmethod
    def _validar_arquivo(
        caminho: Path,
        *,
        gravavel: bool,
        criar: bool = False,
    ) -> None:
        caminho = Path(caminho)
        try:
            modo = caminho.lstat().st_mode
        except FileNotFoundError:
            modo = None
        if modo is None:
            if not criar:
                raise FileNotFoundError(f"o arquivo não existe: {caminho}")
        else:
            if not stat.S_ISREG(modo):
                raise OSError(f"não é um arquivo regular: {caminho}")
            if gravavel and (
                not modo & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
                or not os.access(caminho, os.W_OK)
            ):
                raise PermissionError(f"o arquivo não é gravável: {caminho}")
            return

        pai = caminho.parent
        pai.mkdir(parents=True, exist_ok=True)
        modo_pai = pai.stat().st_mode
        if gravavel and (
            not modo_pai & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
            or not modo_pai & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            or not os.access(pai, os.W_OK | os.X_OK)
        ):
            raise PermissionError(f"a pasta não permite gravar o arquivo: {pai}")

    @classmethod
    def _ler_arquivo_regular(cls, caminho: Path) -> str:
        cls._validar_arquivo(caminho, gravavel=False)
        modo = Path(caminho).lstat().st_mode
        if (
            not modo & (stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
            or not os.access(caminho, os.R_OK)
        ):
            raise PermissionError(f"o arquivo não pode ser lido: {caminho}")
        return Path(caminho).read_text(encoding="utf-8", errors="replace")

    @staticmethod
    def _config_excludes_existente(git_cmd: str) -> str | None:
        try:
            resultado = subprocess.run(
                [
                    git_cmd,
                    "config",
                    "--global",
                    "--path",
                    "--get",
                    "core.excludesFile",
                ],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                **opcoes_processo_sem_console(capturar_saida=True),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise RuntimeError(f"não consegui consultar o Git global: {exc}") from exc
        if resultado.returncode == 1:
            return None
        if resultado.returncode != 0:
            detalhe = resultado.stderr.strip() or "o Git recusou a consulta"
            raise RuntimeError(detalhe)
        valores = [
            linha.strip()
            for linha in resultado.stdout.splitlines()
            if linha.strip()
        ]
        return valores[-1] if valores else None

    @staticmethod
    def _escrever_atomico(caminho: Path, conteudo: str) -> None:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        fd, temporario = tempfile.mkstemp(
            prefix=f".{caminho.name}.",
            suffix=".tmp",
            dir=str(caminho.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as arquivo:
                arquivo.write(conteudo)
                arquivo.flush()
                os.fsync(arquivo.fileno())
            os.replace(temporario, caminho)
        except Exception:
            try:
                os.unlink(temporario)
            except OSError:
                pass
            raise


_instancia_ignore_global: IgnoreGlobalGit | None = None
_lock_instancia = threading.Lock()


def ignore_global_git() -> IgnoreGlobalGit:
    global _instancia_ignore_global
    with _lock_instancia:
        if _instancia_ignore_global is None:
            _instancia_ignore_global = IgnoreGlobalGit()
        return _instancia_ignore_global
