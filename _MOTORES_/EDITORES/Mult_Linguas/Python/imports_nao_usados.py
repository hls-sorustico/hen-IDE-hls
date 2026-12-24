import ast
import re
import sys
import sysconfig
from pathlib import Path


_PASTAS_IGNORADAS = {
    ".git", ".hen", ".mypy_cache", ".pytest_cache", ".tox", ".venv",
    "__pycache__", "build", "dist", "env", "node_modules", "venv",
}


def _nome_importado(no: ast.Import | ast.ImportFrom, alias: ast.alias) -> str:
    if alias.asname:
        return alias.asname
    if isinstance(no, ast.Import):
        return alias.name.split(".", 1)[0]
    return alias.name


def _descricao_alias(no: ast.Import | ast.ImportFrom, alias: ast.alias) -> str:
    sufixo = f" as {alias.asname}" if alias.asname else ""
    if isinstance(no, ast.Import):
        return f"{alias.name}{sufixo}"
    modulo = f"{'.' * no.level}{no.module or ''}"
    if alias.name == "*":
        return f"{modulo}.*"
    separador = "." if no.module else ""
    return f"{modulo}{separador}{alias.name}{sufixo}"


def _coluna_texto(linha: str, coluna_byte: int) -> int:
    return len(linha.encode("utf-8")[:coluna_byte].decode("utf-8"))


def _intervalo_no_import(
    codigo: str,
    no: ast.Import | ast.ImportFrom,
) -> set[tuple[int, int, int]]:
    linhas = codigo.splitlines()
    fim_linha = getattr(no, "end_lineno", no.lineno)
    fim_coluna_byte = getattr(no, "end_col_offset", None)
    if (
        no.lineno < 1
        or fim_linha > len(linhas)
        or fim_coluna_byte is None
    ):
        return set()

    inicio_linha = no.lineno - 1
    ultima_linha = fim_linha - 1
    resultado = set()
    for bloco in range(inicio_linha, ultima_linha + 1):
        inicio = (
            _coluna_texto(linhas[bloco], no.col_offset)
            if bloco == inicio_linha
            else 0
        )
        fim = (
            _coluna_texto(linhas[bloco], fim_coluna_byte)
            if bloco == ultima_linha
            else len(linhas[bloco])
        )
        if fim > inicio:
            resultado.add((bloco, inicio, fim - inicio))
    return resultado


def intervalos_imports_nao_usados(
    codigo: str,
    arvore: ast.AST,
    nomes_por_linha: dict[int, set[str]],
) -> list[tuple[int, int, int]]:
    """Retorna intervalos (bloco, início, tamanho) dos aliases não usados."""
    linhas = codigo.splitlines()
    intervalos = set()

    for no in ast.walk(arvore):
        if not isinstance(no, (ast.Import, ast.ImportFrom)):
            continue

        for alias in no.names:
            linha_num = getattr(alias, "lineno", None)
            inicio_byte = getattr(alias, "col_offset", None)
            fim_byte = getattr(alias, "end_col_offset", None)
            if (
                linha_num is None
                or inicio_byte is None
                or fim_byte is None
                or linha_num > len(linhas)
            ):
                continue

            descricao = _descricao_alias(no, alias)
            if descricao not in nomes_por_linha.get(linha_num, set()):
                continue

            if isinstance(no, ast.ImportFrom) and alias.name == "*":
                intervalos.update(_intervalo_no_import(codigo, no))
                continue

            linha = linhas[linha_num - 1]
            inicio = _coluna_texto(linha, inicio_byte)
            fim = _coluna_texto(linha, fim_byte)
            trecho = linha[inicio:fim]
            importado = _nome_importado(no, alias)
            if alias.asname:
                padrao = rf"\bas\s+({re.escape(importado)})\s*$"
            elif isinstance(no, ast.Import):
                padrao = rf"^({re.escape(importado)})\b"
            else:
                padrao = rf"\b({re.escape(importado)})\b"

            correspondencia = re.search(padrao, trecho)
            if correspondencia is None:
                continue
            pos = inicio + correspondencia.start(1)
            tamanho = correspondencia.end(1) - correspondencia.start(1)
            intervalos.add((linha_num - 1, pos, tamanho))

    return sorted(intervalos)


def _alvos_nome(no: ast.AST) -> set[str]:
    if isinstance(no, ast.Name):
        return {no.id}
    if isinstance(no, (ast.Tuple, ast.List)):
        return set().union(*(_alvos_nome(item) for item in no.elts))
    return set()


def _iterar_escopo_modulo(
    nos: list[ast.stmt],
    *,
    condicional: bool = False,
):
    compostos = (
        ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith,
        ast.Try, ast.Match,
    )
    try:
        compostos = (*compostos, ast.TryStar)
    except AttributeError:
        pass

    for no in nos:
        yield no, condicional
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if not isinstance(no, compostos):
            continue

        for nome in ("body", "orelse", "finalbody"):
            corpo = getattr(no, nome, None)
            if corpo:
                yield from _iterar_escopo_modulo(corpo, condicional=True)
        for handler in getattr(no, "handlers", ()):
            yield from _iterar_escopo_modulo(handler.body, condicional=True)
        for caso in getattr(no, "cases", ()):
            yield from _iterar_escopo_modulo(caso.body, condicional=True)


def _nomes_literal(
    no: ast.AST,
    constantes: dict[str, list[str]],
) -> list[str] | None:
    if isinstance(no, ast.Constant) and isinstance(no.value, str):
        return [no.value]
    if isinstance(no, ast.Name):
        nomes = constantes.get(no.id)
        return list(nomes) if nomes is not None else None
    if isinstance(no, (ast.List, ast.Tuple, ast.Set)):
        valores = []
        for item in no.elts:
            nomes = _nomes_literal(item, constantes)
            if nomes is None:
                return None
            valores.extend(nomes)
        return valores
    if isinstance(no, ast.BinOp) and isinstance(no.op, ast.Add):
        esquerda = _nomes_literal(no.left, constantes)
        direita = _nomes_literal(no.right, constantes)
        if esquerda is not None and direita is not None:
            return esquerda + direita
    return None


def _valor_all(
    no: ast.AST | None,
    constantes: dict[str, list[str]],
) -> list[str] | None:
    if isinstance(no, ast.Constant) and isinstance(no.value, str):
        return list(no.value)
    return _nomes_literal(no, constantes) if no is not None else None


def _tem_alvo_all(no: ast.AST) -> bool:
    if isinstance(no, ast.Assign):
        alvos = no.targets
    elif isinstance(no, (ast.AnnAssign, ast.AugAssign)):
        alvos = [no.target]
    else:
        return False
    return any("__all__" in _alvos_nome(alvo) for alvo in alvos)


def _muta_all(no: ast.AST) -> bool:
    if isinstance(no, ast.Delete) and any(
        "__all__" in _alvos_nome(alvo) for alvo in no.targets
    ):
        return True
    if isinstance(no, ast.Expr) and isinstance(no.value, ast.Call):
        funcao = no.value.func
        if (
            isinstance(funcao, ast.Attribute)
            and isinstance(funcao.value, ast.Name)
            and funcao.value.id == "__all__"
        ):
            return True
    if isinstance(no, ast.Assign):
        alvos = no.targets
    elif isinstance(no, (ast.AnnAssign, ast.AugAssign, ast.Delete)):
        alvos = [no.target] if hasattr(no, "target") else no.targets
    else:
        return False
    return any(
        isinstance(alvo, ast.Subscript)
        and isinstance(alvo.value, ast.Name)
        and alvo.value.id == "__all__"
        for alvo in alvos
    )


def _ler_all_estatico(arvore: ast.Module) -> tuple[bool, set[str] | None]:
    constantes: dict[str, list[str]] = {}
    encontrou_all = False
    valores_all: list[str] | None = None

    for no, condicional in _iterar_escopo_modulo(arvore.body):
        if _muta_all(no):
            return True, None
        if isinstance(no, (ast.Import, ast.ImportFrom)):
            importa_all = any(
                (alias.asname or alias.name) == "__all__"
                for alias in no.names
            )
            if importa_all:
                if condicional:
                    return True, None
                encontrou_all = True
                valores_all = None
        if condicional:
            if _tem_alvo_all(no):
                return True, None
            continue

        if _tem_alvo_all(no):
            encontrou_all = True
            if isinstance(no, ast.Assign):
                if len(no.targets) != 1:
                    return True, None
                valor = _valor_all(no.value, constantes)
                if valor is None:
                    return True, None
                valores_all = valor
            elif isinstance(no, ast.AnnAssign):
                valor = _valor_all(no.value, constantes)
                if valor is None:
                    return True, None
                valores_all = valor
            elif isinstance(no, ast.AugAssign) and isinstance(no.op, ast.Add):
                valor = _valor_all(no.value, constantes)
                if valores_all is None or valor is None:
                    return True, None
                valores_all.extend(valor)
            else:
                return True, None
        elif isinstance(no, ast.Assign):
            if len(no.targets) != 1:
                continue
            nomes = _nomes_literal(no.value, constantes)
            if nomes is not None:
                for alvo in no.targets:
                    if isinstance(alvo, ast.Name):
                        constantes[alvo.id] = nomes
        elif isinstance(no, ast.AnnAssign) and isinstance(no.target, ast.Name):
            nomes = _nomes_literal(no.value, constantes) if no.value else None
            if nomes is not None:
                constantes[no.target.id] = nomes

    return encontrou_all, set(valores_all or ()) if encontrou_all else None


def _raizes_importacao(
    caminho_arquivo: str | None,
    raiz_projeto: str | None,
) -> list[Path]:
    raizes: list[Path] = []
    vistas: set[Path] = set()

    def adicionar(caminho: str | Path | None) -> None:
        if not caminho:
            return
        try:
            resolvido = Path(caminho).resolve()
        except (OSError, RuntimeError):
            return
        if resolvido.is_dir() and resolvido not in vistas:
            vistas.add(resolvido)
            raizes.append(resolvido)

    projeto = None
    ambiente_projeto = None
    if raiz_projeto:
        try:
            projeto = Path(raiz_projeto).resolve()
        except (OSError, RuntimeError):
            projeto = None
    adicionar(projeto)

    if projeto and projeto.is_dir():
        try:
            for filho in projeto.iterdir():
                if filho.is_dir() and filho.name not in _PASTAS_IGNORADAS:
                    adicionar(filho)
            ambiente_projeto = next(
                (
                    projeto / nome
                    for nome in (".venv", "venv", "env")
                    if (projeto / nome).is_dir()
                ),
                None,
            )
            for nome_venv in (".venv", "venv", "env"):
                ambiente = projeto / nome_venv
                adicionar(ambiente / "Lib" / "site-packages")
                adicionar(ambiente / "lib" / "site-packages")
                lib = ambiente / "lib"
                if lib.is_dir():
                    for site_packages in lib.glob("python*/site-packages"):
                        adicionar(site_packages)
        except OSError:
            pass

    if caminho_arquivo:
        try:
            arquivo = Path(caminho_arquivo).resolve()
            pasta = arquivo.parent
            adicionar(pasta)
            if projeto is not None:
                try:
                    pasta.relative_to(projeto)
                except ValueError:
                    pass
                else:
                    while pasta != projeto:
                        pasta = pasta.parent
                        adicionar(pasta)
            else:
                raiz_pacote = pasta
                while (
                    (raiz_pacote / "__init__.py").is_file()
                    or (raiz_pacote / "__init__.pyi").is_file()
                ):
                    raiz_pacote = raiz_pacote.parent
                if raiz_pacote != pasta:
                    adicionar(raiz_pacote)
        except (OSError, RuntimeError):
            pass

    try:
        adicionar(sysconfig.get_paths().get("stdlib"))
    except (AttributeError, OSError):
        pass
    if not (projeto and projeto.is_dir() and ambiente_projeto):
        for caminho in sys.path:
            adicionar(caminho)
    return raizes


def _nome_modulo_absoluto(
    no: ast.ImportFrom,
    caminho_arquivo: str | Path,
) -> str | None:
    if no.level == 0:
        return no.module or None

    pasta = Path(caminho_arquivo).resolve().parent
    partes_pacote = []
    while (
        (pasta / "__init__.py").is_file()
        or (pasta / "__init__.pyi").is_file()
    ):
        partes_pacote.append(pasta.name)
        pasta = pasta.parent
    partes_pacote.reverse()
    manter = len(partes_pacote) - no.level + 1
    if manter < 0:
        return None
    partes = partes_pacote[:manter]
    if no.module:
        partes.extend(no.module.split("."))
    return ".".join(partes) or None


def _resolver_caminho_modulo(
    modulo: str,
    raizes: list[Path],
) -> tuple[Path, Path] | None:
    partes = modulo.split(".")
    for raiz in raizes:
        base = raiz.joinpath(*partes)
        arquivo = base.with_suffix(".py")
        if arquivo.is_file():
            return arquivo, raiz
        stub = base.with_suffix(".pyi")
        if stub.is_file():
            return stub, raiz
        inicializador = base / "__init__.py"
        if inicializador.is_file():
            return inicializador, raiz
        inicializador_stub = base / "__init__.pyi"
        if inicializador_stub.is_file():
            return inicializador_stub, raiz
        if base.is_dir():
            return base, raiz
    return None


def _nomes_exports_modulo(
    caminho: Path,
    raizes: list[Path],
    em_uso: set[Path],
    cache: dict[Path, tuple[set[str], set[str]] | None],
) -> tuple[set[str], set[str]] | None:
    if caminho in cache:
        return cache[caminho]
    if caminho in em_uso:
        return None
    if caminho.is_dir():
        return set(), set()

    em_uso.add(caminho)
    try:
        try:
            codigo = caminho.read_text(encoding="utf-8-sig")
            arvore = ast.parse(codigo, filename=str(caminho))
        except (OSError, UnicodeError, SyntaxError):
            cache[caminho] = None
            return None

        encontrou_all, nomes_all = _ler_all_estatico(arvore)
        if encontrou_all and nomes_all is None:
            cache[caminho] = None
            return None

        nomes: set[str] = set()
        nomes_condicionais: set[str] = set()
        tem_getattr_dinamico = False

        def adicionar(nome: str, condicional: bool) -> None:
            if condicional:
                if nome not in nomes:
                    nomes_condicionais.add(nome)
            else:
                nomes.add(nome)
                nomes_condicionais.discard(nome)

        for no, condicional in _iterar_escopo_modulo(arvore.body):
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                adicionar(no.name, condicional)
                if no.name == "__getattr__":
                    tem_getattr_dinamico = True
            elif isinstance(no, ast.Import):
                for alias in no.names:
                    adicionar(
                        alias.asname or alias.name.split(".", 1)[0],
                        condicional,
                    )
            elif isinstance(no, ast.ImportFrom):
                if no.module == "__future__":
                    continue
                for alias in no.names:
                    if alias.name != "*":
                        adicionar(alias.asname or alias.name, condicional)
                        continue
                    modulo = _nome_modulo_absoluto(no, caminho)
                    if not modulo:
                        cache[caminho] = None
                        return None
                    destino = _resolver_caminho_modulo(modulo, raizes)
                    if destino is None:
                        cache[caminho] = None
                        return None
                    nomes_reexportados = _nomes_exports_modulo(
                        destino[0], raizes, em_uso, cache
                    )
                    if nomes_reexportados is None:
                        cache[caminho] = None
                        return None
                    exportados, condicionais = nomes_reexportados
                    for nome_exportado in exportados | condicionais:
                        adicionar(
                            nome_exportado,
                            condicional or nome_exportado in condicionais,
                        )
            elif isinstance(no, ast.Assign):
                for alvo in no.targets:
                    for nome_alvo in _alvos_nome(alvo):
                        adicionar(nome_alvo, condicional)
            elif isinstance(no, ast.AnnAssign):
                for nome_alvo in _alvos_nome(no.target):
                    adicionar(nome_alvo, condicional)
            elif isinstance(no, ast.AugAssign):
                for nome_alvo in _alvos_nome(no.target):
                    adicionar(nome_alvo, condicional)
            elif isinstance(no, (ast.For, ast.AsyncFor)):
                for nome_alvo in _alvos_nome(no.target):
                    adicionar(nome_alvo, condicional)
            elif isinstance(no, (ast.With, ast.AsyncWith)):
                for item in no.items:
                    if item.optional_vars:
                        for nome_alvo in _alvos_nome(item.optional_vars):
                            adicionar(nome_alvo, condicional)

        if encontrou_all:
            ausentes = set(nomes_all) - nomes - nomes_condicionais
            if ausentes and tem_getattr_dinamico:
                nomes_condicionais.update(ausentes)
            exports = nomes & set(nomes_all)
            condicionais = nomes_condicionais & set(nomes_all) - exports
        else:
            exports = {nome for nome in nomes if not nome.startswith("_")}
            condicionais = {
                nome for nome in nomes_condicionais
                if not nome.startswith("_") and nome not in exports
            }
        resultado = exports, condicionais
        cache[caminho] = resultado
        return resultado
    finally:
        em_uso.discard(caminho)


class _CacheImportStar:
    def __init__(
        self,
        caminho_arquivo: str | None,
        raiz_projeto: str | None,
    ):
        self.raizes = _raizes_importacao(caminho_arquivo, raiz_projeto)
        self.caminhos: dict[str, tuple[Path, Path] | None] = {}
        self.exports: dict[Path, tuple[set[str], set[str]] | None] = {}


def simbolo_disponibilizado_por_import_star(
    arvore: ast.AST,
    nome: str,
    modulos: str,
    linha_uso: int,
    caminho_arquivo: str | None,
    raiz_projeto: str | None,
    cache: _CacheImportStar | None = None,
) -> bool | None:
    """Retorna True/False se exportado/não exportado; None se não resolvível."""
    modulos_esperados = {parte.strip() for parte in modulos.split(",") if parte.strip()}
    imports = [
        no for no in ast.walk(arvore)
        if isinstance(no, ast.ImportFrom)
        and any(alias.name == "*" for alias in no.names)
        and no.lineno <= linha_uso
    ]
    if not imports:
        return None

    cache = cache or _CacheImportStar(caminho_arquivo, raiz_projeto)
    candidatos = []
    for no in imports:
        if no.level and not caminho_arquivo:
            continue
        modulo = _nome_modulo_absoluto(no, caminho_arquivo or "")
        exibido = f"{'.' * no.level}{no.module or ''}"
        if modulos_esperados and modulo not in modulos_esperados and exibido not in modulos_esperados:
            continue
        if modulo:
            candidatos.append(modulo)
    if (
        not candidatos
        and len(imports) == 1
        and (caminho_arquivo or not imports[0].level)
    ):
        modulo = _nome_modulo_absoluto(imports[0], caminho_arquivo or "")
        if modulo:
            candidatos.append(modulo)
    if not candidatos:
        return None

    desconhecido = False
    for modulo in candidatos:
        if modulo not in cache.caminhos:
            cache.caminhos[modulo] = _resolver_caminho_modulo(
                modulo, cache.raizes
            )
        caminho = cache.caminhos[modulo]
        if caminho is None:
            desconhecido = True
            continue
        exports = _nomes_exports_modulo(
            caminho[0], cache.raizes, set(), cache.exports
        )
        if exports is None:
            desconhecido = True
        else:
            exportados, condicionais = exports
            if nome in exportados:
                return True
            if nome in condicionais:
                desconhecido = True
    return None if desconhecido else False


def analisar_diagnosticos_pyflakes(
    codigo: str,
    arvore: ast.AST,
    mensagens_pyflakes,
    tipos_mensagem,
    caminho_arquivo: str | None = None,
    raiz_projeto: str | None = None,
) -> tuple[dict[int, str], dict[int, str], list[tuple[int, int, int]]]:
    """Converte mensagens Pyflakes em diagnósticos e trechos de import esmaecidos."""
    erros: dict[int, str] = {}
    mensagens: dict[int, str] = {}
    nomes_imports_nao_usados: dict[int, set[str]] = {}

    tipo_unused = getattr(tipos_mensagem, "UnusedImport", ())
    tipo_star_used = getattr(tipos_mensagem, "ImportStarUsed", ())
    tipo_star_usage = getattr(tipos_mensagem, "ImportStarUsage", ())
    tipos_undefined = tuple(
        tipo for tipo in (
            getattr(tipos_mensagem, "UndefinedName", None),
            getattr(tipos_mensagem, "UndefinedLocal", None),
        )
        if isinstance(tipo, type)
    )

    cache_import_star = None
    for mensagem in mensagens_pyflakes:
        if isinstance(mensagem, tipo_unused):
            nome = mensagem.message_args[0]
            nomes_imports_nao_usados.setdefault(
                mensagem.lineno, set()
            ).add(nome)
            continue
        if isinstance(mensagem, tipo_star_used):
            continue
        if isinstance(mensagem, tipo_star_usage):
            nome, modulos = mensagem.message_args[:2]
            if cache_import_star is None:
                cache_import_star = _CacheImportStar(
                    caminho_arquivo, raiz_projeto
                )
            if simbolo_disponibilizado_por_import_star(
                arvore, nome, modulos, mensagem.lineno,
                caminho_arquivo, raiz_projeto, cache_import_star,
            ) is True:
                continue

        linha = mensagem.lineno
        try:
            texto = mensagem.message % mensagem.message_args
        except (TypeError, ValueError, KeyError):
            texto = str(mensagem)
        mensagens[linha] = texto
        if isinstance(mensagem, tipos_undefined):
            erros[linha] = "error"
        else:
            erros.setdefault(linha, "warning")

    intervalos = intervalos_imports_nao_usados(
        codigo, arvore, nomes_imports_nao_usados
    )
    return erros, mensagens, intervalos
