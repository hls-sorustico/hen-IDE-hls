# 📁 _MOTORES_/SAC/sac_indice.py

# _MOTORES_/SAC/sac_indice.py

import ast
import fnmatch
import os
from pathlib import Path, PurePosixPath
from PySide6.QtCore import QObject, QThread, QTimer, Signal
from _MOTORES_.DISTRIBUIR.gitignore import (
    deve_pular_arquivo_auto,
    deve_pular_diretorio_auto,
)
from COMPARTILHADO_.gitignore import GitIgnore
from LOG_.log import log
_ARQ = "sac_indice.py"

PASTAS_EXCLUIDAS = {
    ".git", ".hen", ".venv", "venv", "env", ".env", ".nox", ".tox",
    "__pycache__", ".mypy_cache", ".pytest_cache", "node_modules",
    "build", "dist",
}


def _valores_lista(cfg, secao: str, chave: str) -> set[str]:
    valores = cfg.obter(secao, chave, [])
    if not isinstance(valores, (list, tuple, set)):
        log.aviso(
            _ARQ,
            "_valores_lista",
            f"opção {secao}.{chave} inválida; esperado uma lista",
        )
        return set()
    return {valor for valor in valores if isinstance(valor, str) and valor}


def _preferencias_ignorar(
    projeto_path: Path,
) -> tuple[set[str], set[str], GitIgnore]:
    from .configuracao import sac_config_global

    cfg = sac_config_global()
    pastas = (
        PASTAS_EXCLUIDAS
        | _valores_lista(cfg, "formatar", "pastas_fixas_ignorar")
        | _valores_lista(cfg, "formatar", "pastas_ignorar")
        | _valores_lista(cfg, "indice", "pastas_ignorar")
    )
    arquivos = (
        _valores_lista(cfg, "formatar", "arquivos_ignorar")
        | _valores_lista(cfg, "indice", "arquivos_ignorar")
    )
    return (
        {pasta.casefold() for pasta in pastas},
        {arquivo.casefold() for arquivo in arquivos},
        GitIgnore.from_project(projeto_path),
    )


def _arquivo_de_teste(chave: str) -> bool:
    caminho = PurePosixPath(chave.replace("\\", "/"))
    pastas = {parte.casefold() for parte in caminho.parts[:-1]}
    nome = caminho.stem.casefold()
    return bool(pastas & {"test", "tests", "teste", "testes"}) or (
        nome.startswith("test_") or nome.endswith("_test")
    )


def _conteudo_util(relativo: str) -> bool:
    caminho = PurePosixPath(relativo)
    partes = {parte.casefold() for parte in caminho.parts}
    return (
        caminho.name.casefold() in {"changelog.md", "version"}
        or "intro" in partes
    )


def _deve_ignorar(
    caminho: Path,
    raiz: Path,
    pastas_ignoradas: set[str],
    arquivos_ignorados: set[str],
    gitignore: GitIgnore,
    *,
    is_dir: bool = False,
) -> bool:
    if (
        deve_pular_diretorio_auto(caminho, raiz)
        if is_dir
        else deve_pular_arquivo_auto(caminho, raiz)
    ):
        return True
    try:
        relativo = caminho.resolve().relative_to(raiz.resolve()).as_posix()
    except (OSError, ValueError):
        return True
    partes = PurePosixPath(relativo).parts
    if any(parte.casefold() in pastas_ignoradas for parte in partes):
        return True
    if not is_dir and any(
        fnmatch.fnmatchcase(caminho.name.casefold(), padrao)
        for padrao in arquivos_ignorados
    ):
        return True
    if _conteudo_util(relativo):
        return False
    return gitignore.is_ignored(relativo, is_dir=is_dir)


# Fallback para extensões de texto — lido do config em runtime
_EXT_TEXTO_PADRAO: frozenset = frozenset({
    ".py", ".html", ".htm", ".css", ".scss", ".less",
    ".js", ".ts", ".jsx", ".tsx", ".vue", ".svelte",
    ".json", ".yaml", ".yml", ".toml", ".cfg", ".ini",
    ".txt", ".md", ".rst", ".xml", ".svg",
    ".sh", ".bat", ".ps1", ".env",
})
# Nomes especiais sem extensão — sempre contados como texto (fundamental, não vai pro config)
_NOMES_TEXTO: frozenset = frozenset({
    ".gitignore", ".gitattributes", ".editorconfig",
    "makefile", "procfile", "dockerfile", "changelog.md", "version",
})

# ⚠️  função grande (67 linhas)
def _varrer_arquivo(path: Path) -> dict:
    try:
        codigo = path.read_text(encoding="utf-8")
        tree   = ast.parse(codigo)
    except Exception as e:

        return {

            "erro": str(e),
            "funcoes": [], "classes": [], "imports": [], "chamadas": [], "linhas": 0,
        }

    funcoes: list  = []
    classes: list  = []
    imports: set   = set()
    chamadas: set[str] = set()
    referencias: set[str] = set()
    especificacoes_import: set[tuple[str, str, int, tuple[str, ...]]] = set()
    linhas: int    = len(codigo.splitlines())

    # ── Funções e classes (top-level + métodos de classe) ────────────────────
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            desc = ast.get_docstring(node) or "Sem descrição"
            funcoes.append({
                "nome":     node.name,
                "descricao": desc.strip().split("\n")[0],
                "linhas":   node.end_lineno - node.lineno + 1,
                "escopo":   "modulo",
            })
        elif isinstance(node, ast.ClassDef):
            desc_cls = ast.get_docstring(node) or "Sem descrição"
            classes.append({
                "nome":     node.name,
                "descricao": desc_cls.strip().split("\n")[0],
            })
            # Métodos da classe — corrige o bug "Funções: 0"
            for membro in node.body:
                if isinstance(membro, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    desc_m = ast.get_docstring(membro) or "Sem descrição"
                    funcoes.append({
                        "nome":     f"{node.name}.{membro.name}",
                        "descricao": desc_m.strip().split("\n")[0],
                        "linhas":   membro.end_lineno - membro.lineno + 1,
                        "escopo":   "classe",
                    })

    # ── Imports e chamadas (walk completo) ───────────────────────────────────
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            modulo = node.module or ""
            especificacoes_import.add((
                "from",
                modulo,
                node.level,
                tuple(alias.name for alias in node.names),
            ))
            for parte in modulo.split("."):
                if parte:
                    imports.add(parte)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                especificacoes_import.add(("import", alias.name, 0, ()))
                for parte in alias.name.split("."):
                    if parte:
                        imports.add(parte)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            referencias.add(node.id)
            chamadas.add(node.id)
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            referencias.add(node.attr)
            chamadas.add(node.attr)

    return {

        "funcoes":  funcoes,
        "classes":  classes,
        "imports":  sorted(imports),
        "chamadas": sorted(chamadas),
        "referencias": sorted(referencias),
        "imports_locais": [
            {
                "tipo": tipo,
                "modulo": modulo,
                "nivel": nivel,
                "nomes": list(nomes),
            }
            for tipo, modulo, nivel, nomes in sorted(especificacoes_import)
        ],
        "linhas":   linhas,
    }


def _mapa_modulos(indice: dict) -> dict[str, str]:
    candidatos: dict[str, list[str]] = {}
    for chave in indice:
        partes = list(
            PurePosixPath(chave.replace("\\", "/")).with_suffix("").parts
        )
        if partes and partes[-1] == "__init__":
            partes.pop()
        modulo = ".".join(partes)
        if modulo:
            candidatos.setdefault(modulo, []).append(chave)
    return {
        modulo: caminhos[0]
        for modulo, caminhos in candidatos.items()
        if len(caminhos) == 1
    }


def _caminhos_importados(chave: str, especificacao: dict) -> set[str]:
    tipo = especificacao.get("tipo")
    modulo = especificacao.get("modulo", "")
    nivel = especificacao.get("nivel", 0)
    nomes = especificacao.get("nomes", [])

    if tipo == "import":
        return {modulo} if modulo else set()
    if not isinstance(nivel, int) or nivel < 0:
        return set()

    if nivel:
        partes = list(
            PurePosixPath(chave.replace("\\", "/")).with_suffix("").parts
        )
        if partes and partes[-1] == "__init__":
            partes.pop()
        else:
            partes = partes[:-1]
        base = partes[:max(0, len(partes) - nivel + 1)]
        if modulo:
            base.extend(modulo.split("."))
        base_modulo = ".".join(base)
    else:
        base_modulo = modulo

    caminhos = {base_modulo} if base_modulo else set()
    if isinstance(nomes, (list, tuple)):
        for nome in nomes:
            if isinstance(nome, str) and nome and nome != "*":
                caminhos.add(f"{base_modulo}.{nome}" if base_modulo else nome)
    return caminhos


def construir_arestas_importacao(indice: dict) -> list[tuple[str, str]]:
    """Resolve imports para arquivos locais sem confundir módulos homônimos."""
    mapa = _mapa_modulos(indice)
    arestas: set[tuple[str, str]] = set()
    for origem, info in indice.items():
        for especificacao in info.get("imports_locais", []):
            if not isinstance(especificacao, dict):
                continue
            for modulo in _caminhos_importados(origem, especificacao):
                destino = mapa.get(modulo)
                if destino and destino != origem:
                    arestas.add((origem, destino))
    return sorted(arestas)


def detectar_dependencias_circulares(indice: dict) -> list[tuple[str, str]]:
    arestas = set(construir_arestas_importacao(indice))
    return sorted(
        (origem, destino)
        for origem, destino in arestas
        if (destino, origem) in arestas and origem < destino
    )

class _TrabalhoIndice(QObject):
    concluido = Signal(dict, dict, dict)

    def __init__(
        self,
        projeto_path: Path,
        fila: list,
        indice_atual: dict,
        *,
        reconstruir: bool = False,
    ):
        super().__init__()
        self._projeto = projeto_path
        self._fila    = fila
        self._indice  = {} if reconstruir else indice_atual.copy()


    def _contar_linhas_projeto(self) -> int:
        """Conta linhas de TODOS os arquivos de texto do projeto, não só .py.
        Usado para mostrar o total real em projetos web/mistos."""
        try:
            from .configuracao import sac_config_global
            _cfg      = sac_config_global()
            _ext_raw  = _cfg.obter("indice", "extensoes_texto", [])
            pastas_ignoradas, arquivos_ignorados, gitignore = (
                _preferencias_ignorar(self._projeto)
            )
            ext_texto = frozenset(_ext_raw) if _ext_raw else _EXT_TEXTO_PADRAO
        except Exception as exc:
            log.aviso(
                _ARQ,
                "_contar_linhas_projeto",
                f"configuração de exclusão indisponível; usando padrões seguros: {exc}",
            )
            ext_texto = _EXT_TEXTO_PADRAO
            pastas_ignoradas = PASTAS_EXCLUIDAS
            arquivos_ignorados = set()
            gitignore = GitIgnore()

        total     = 0
        pendentes = [self._projeto]
        while pendentes:
            pasta = pendentes.pop()
            try:
                entradas = list(os.scandir(pasta))
            except PermissionError:
                continue
            for entry in entradas:
                if entry.is_dir(follow_symlinks=False):
                    caminho = Path(entry.path)
                    if not _deve_ignorar(
                        caminho,
                        self._projeto,
                        pastas_ignoradas,
                        arquivos_ignorados,
                        gitignore,
                        is_dir=True,
                    ):
                        pendentes.append(caminho)
                else:
                    p = Path(entry.path)
                    if (
                        not _deve_ignorar(
                            p,
                            self._projeto,
                            pastas_ignoradas,
                            arquivos_ignorados,
                            gitignore,
                        )
                        and (
                            p.suffix.lower() in ext_texto
                            or p.name.casefold() in _NOMES_TEXTO
                        )
                    ):
                        try:
                            total += p.read_text(encoding="utf-8", errors="ignore").count("\n") + 1
                        except Exception:
                            pass
        return total

    def executar(self):
        log.info(_ARQ, "executar", f"processando {len(self._fila)} arquivo(s)")

        for arquivo in self._fila:
            if not arquivo.exists() or arquivo.suffix != ".py":
                chave = str(arquivo.relative_to(self._projeto))
                self._indice.pop(chave, None)
                continue
            try:
                chave = str(arquivo.relative_to(self._projeto))
                self._indice[chave] = _varrer_arquivo(arquivo)
            except Exception as e:
                log.erro(_ARQ, "executar", f"erro em {arquivo.name}: {e}")

        grafo   = self._construir_grafo()
        modulos = self._construir_modulos()
        # Conta linhas de TODOS os arquivos de texto (HTML, CSS, JS, etc.)
        modulos["__total_linhas__"] = self._contar_linhas_projeto()
        log.ok(_ARQ, "executar", f"índice pronto — {len(self._indice)} arquivos")
        self.concluido.emit(self._indice, grafo, modulos)

    def _construir_grafo(self) -> dict:
        nos: list    = []

        for chave, info in self._indice.items():
            path = Path(chave)
            nos.append({
                "id":     chave,
                "label":  path.name,
                "pasta":  str(path.parent),
                "linhas": info.get("linhas", 0),
                "funcoes": len(info.get("funcoes", [])),
            })
        arestas = [
            {"origem": origem, "destino": destino}
            for origem, destino in construir_arestas_importacao(self._indice)
        ]

        log.info(
            _ARQ, "_construir_grafo",
            f"{len(nos)} nós · {len(arestas)} arestas"
        )

        return {"nos": nos, "arestas": arestas}

    def _construir_modulos(self) -> dict:
        pastas: dict = {}
        for chave, info in self._indice.items():
            pasta = str(Path(chave).parent)
            if pasta not in pastas:
                pastas[pasta] = {
                    "arquivos": 0,
                    "arquivos_testes": 0,
                    "funcoes": 0,
                    "classes": 0,
                    "linhas": 0,
                }
            pastas[pasta]["arquivos"] += 1
            pastas[pasta]["arquivos_testes"] += _arquivo_de_teste(chave)
            pastas[pasta]["funcoes"]  += len(info.get("funcoes", []))
            pastas[pasta]["classes"]  += len(info.get("classes", []))
            pastas[pasta]["linhas"]   += info.get("linhas", 0)

        return pastas

class GerenciadorIndice(QObject):
    indice_atualizado = Signal(dict, dict, dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._projeto_path: Path | None = None
        self._indice: dict = {}
        self._fila:   list = []

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self._processar_fila)

        self._thread: QThread | None = None
        self._worker = None
        self._reconstruir_indice = False

    def definir_projeto(self, projeto_path: Path | None):
        # Para a thread anterior antes de redefinir o projeto.
        # Sem isso, ao trocar de projeto rapidamente dois os.scandir
        # rodam em paralelo saturando o disco.
        self._cancelar_thread_atual()
        self._timer.stop()
        self._projeto_path = Path(projeto_path) if projeto_path else None
        self._indice = {}
        self._fila   = []
        if self._projeto_path:
            log.info(
                _ARQ, "definir_projeto",
                f"projeto definido (sem varredura): {self._projeto_path.name}",
            )
        # Varredura removida: nao roda os.scandir ao abrir o projeto.
        # Indexação completa só dispara ao clicar em Analisar na aba SAC.

    def ao_arquivo_salvo(self, caminho):
        if not self._projeto_path:

            return

        path = Path(caminho)
        if not path.is_absolute():
            path = self._projeto_path / path
        if path.suffix != ".py":

            return

        try:
            pastas_ignoradas, arquivos_ignorados, gitignore = (
                _preferencias_ignorar(self._projeto_path)
            )
        except Exception as exc:
            log.erro(_ARQ, "ao_arquivo_salvo", f"falha lendo exclusões: {exc}")
            return
        if _deve_ignorar(
            path,
            self._projeto_path,
            pastas_ignoradas,
            arquivos_ignorados,
            gitignore,
        ):

            return

        if path not in self._fila:
            self._fila.append(path)
        log.info(_ARQ, "ao_arquivo_salvo", f"{path.name} — debounce 5s")
        self._timer.start()

    def _indexar_projeto_completo(self):
        if not self._projeto_path:

            return

        # os.scandir e mais rapido que os.walk: reaproveita descritores
        # de diretorio abertos pelo SO, reduz syscalls em projetos grandes.
        try:
            pastas_ignoradas, arquivos_ignorados, gitignore = (
                _preferencias_ignorar(self._projeto_path)
            )
        except Exception as exc:
            log.erro(
                _ARQ,
                "_indexar_projeto_completo",
                f"falha lendo exclusões: {exc}",
            )
            return
        self._fila.clear()
        self._reconstruir_indice = True
        pendentes = [self._projeto_path]
        while pendentes:
            pasta = pendentes.pop()
            try:
                entradas = list(os.scandir(pasta))
            except PermissionError:
                continue
            for entry in entradas:
                if entry.is_dir(follow_symlinks=False):
                    caminho = Path(entry.path)
                    if not _deve_ignorar(
                        caminho,
                        self._projeto_path,
                        pastas_ignoradas,
                        arquivos_ignorados,
                        gitignore,
                        is_dir=True,
                    ):
                        pendentes.append(caminho)
                else:
                    p = Path(entry.path)
                    if (
                        entry.name.endswith(".py")
                        and not _deve_ignorar(
                            p,
                            self._projeto_path,
                            pastas_ignoradas,
                            arquivos_ignorados,
                            gitignore,
                        )
                        and p not in self._fila
                    ):
                        self._fila.append(p)

        log.info(_ARQ, "_indexar_projeto_completo", f"{len(self._fila)} arquivos na fila")
        self._timer.start(500)

    def _processar_fila(self):
        if not self._projeto_path or (
            not self._fila and not self._reconstruir_indice
        ):
            log.aviso(_ARQ, "_processar_fila", "fila vazia — nada a processar")

            return

        fila = self._fila.copy()
        self._fila.clear()
        reconstruir = self._reconstruir_indice
        self._reconstruir_indice = False

        log.info(_ARQ, "_processar_fila", f"iniciando QThread com {len(fila)} arquivo(s)")

        self._cancelar_thread_atual()
        self._thread = QThread()
        self._worker = _TrabalhoIndice(
            self._projeto_path,
            fila,
            self._indice,
            reconstruir=reconstruir,
        )
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.executar)
        self._worker.concluido.connect(self._ao_concluir)
        self._worker.concluido.connect(self._thread.quit)
        self._thread.start()

    def _cancelar_thread_atual(self):
        """Para a thread de indexacao em andamento sem bloquear a UI.

        Usa quit() + wait(500ms) para dar chance de terminar limpo.
        Se nao terminar em 500ms, forca terminate(). O worker nao tem
        ponto de cancelamento proprio -- o terminate() e aceitavel aqui
        pois o worker so le arquivos (nao escreve estado compartilhado).
        """
        if self._thread is not None and self._thread.isRunning():
            try:
                if self._worker is not None:
                    self._worker.concluido.disconnect()
            except RuntimeError:
                pass
            self._thread.quit()
            if not self._thread.wait(500):
                self._thread.terminate()
                self._thread.wait(200)
            log.info(_ARQ, "_cancelar_thread_atual", "thread de indexacao anterior encerrada")
        self._thread  = None
        self._worker  = None

    def encerrar(self):
        """Para o debounce e finaliza qualquer worker ativo."""
        self._timer.stop()
        self._fila.clear()
        self._cancelar_thread_atual()

    def _ao_concluir(self, indice: dict, grafo: dict, modulos: dict):
        self._indice = indice
        log.ok(_ARQ, "_ao_concluir", f"índice atualizado — {len(indice)} arquivos")
        self.indice_atualizado.emit(indice, grafo, modulos)

    @property
    def indice(self) -> dict:

        return self._indice
