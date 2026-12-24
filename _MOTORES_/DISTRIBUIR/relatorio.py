"""Gera um relatório de diagnóstico do fluxo ativo do DISTRIBUIR."""
from __future__ import annotations

import os
import platform
import re
import sys
from datetime import datetime
from pathlib import Path

from _MOTORES_.DISTRIBUIR.gitignore import (
    GitIgnore,
    deve_pular_arquivo_auto,
    deve_pular_diretorio_auto,
)
from _MOTORES_.DISTRIBUIR.selecao_dados import resolver_datas_projeto
from _MOTORES_.DISTRIBUIR.requirements import (
    nomes_distribuicao_requisitos,
)

_PADROES_SEGREDO = (
    (
        re.compile(
            r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"
        ),
        "[REDACTED]",
    ),
    (
        re.compile(r"(?i)(\bauthorization\s*[:=]\s*bearer\s+)[^\s,;]+"),
        r"\1[REDACTED]",
    ),
    (
        re.compile(r"(?i)(https?://)[^/@\s:]+:[^/@\s]+@"),
        r"\1[REDACTED]@",
    ),
    (
        re.compile(
            r"(?i)(\b(?:token|secret|password|senha|api[_-]?key|access[_-]?key)"
            r"\b\s*[:=]\s*)[^\s,;]+"
        ),
        r"\1[REDACTED]",
    ),
)


def _sanitizar_texto(valor: str) -> str:
    texto = str(valor)
    for padrao, substituicao in _PADROES_SEGREDO:
        texto = padrao.sub(substituicao, texto)
    return texto


def _sob_caminho(caminho: str, ancestral: str) -> bool:
    caminho = str(caminho).replace("\\", "/").strip("/")
    ancestral = str(ancestral).replace("\\", "/").strip("/")
    return caminho == ancestral or caminho.startswith(ancestral + "/")


def _ler_arquivo(caminho: Path) -> str:
    try:
        return caminho.read_text(encoding="utf-8", errors="replace").strip()
    except FileNotFoundError:
        return "(arquivo não encontrado)"
    except OSError as exc:
        return f"(erro ao ler arquivo: {exc})"


def _resumo_recursos(
    raiz: Path,
    recursos: list[tuple[str, str]],
    incluir: set[str],
    excluir: set[str],
) -> list[str]:
    grupos: dict[tuple[str, str, str], list[int]] = {}
    avulsos: list[str] = []
    for origem, destino in recursos:
        caminho = raiz / origem
        pasta_origem = Path(origem).parent.as_posix()
        if pasta_origem == ".":
            pasta_origem = "(raiz)"
        motivo = (
            "Inclusão manual"
            if any(_sob_caminho(origem, item) for item in incluir)
            else "Detectado automaticamente"
        )
        chave = (pasta_origem, destino, motivo)
        grupo = grupos.setdefault(chave, [0, 0])
        grupo[0] += 1
        try:
            grupo[1] += caminho.stat().st_size
        except OSError:
            pass
        if Path(origem).parent == Path("."):
            avulsos.append(f"- {origem} -> {destino}")

    linhas = []
    for (pasta, destino, motivo), (quantidade, tamanho) in sorted(
        grupos.items(), key=lambda item: item[0][0].casefold()
    ):
        linhas.append(
            f"- {pasta}/ -> {destino}: {quantidade} arquivo(s), "
            f"{tamanho} bytes; {motivo}"
        )
    if avulsos:
        linhas.extend(["Arquivos avulsos da raiz:", *avulsos])
    if excluir:
        linhas.extend([
            "Exclusões manuais:",
            *(f"- {item}" for item in sorted(excluir)),
        ])
    return linhas or ["(nenhum recurso incluído)"]


def _arquivos_bloqueados_gitignore(
    raiz: Path,
    regras: GitIgnore,
    modo: str,
    incluir: set[str],
    confirmadas: set[str],
) -> list[str]:
    bloqueados = []
    for atual, diretorios, arquivos in os.walk(raiz):
        pasta = Path(atual)
        diretorios[:] = [
            nome for nome in sorted(diretorios)
            if not deve_pular_diretorio_auto(pasta / nome, raiz)
        ]
        for nome in sorted(arquivos):
            caminho = pasta / nome
            if deve_pular_arquivo_auto(caminho, raiz):
                continue
            relativo = caminho.relative_to(raiz).as_posix()
            if not regras.is_ignored(relativo):
                continue
            selecionado = any(
                _sob_caminho(relativo, item) for item in incluir
            )
            confirmado = any(
                _sob_caminho(relativo, item) for item in confirmadas
            )
            if modo == "release" and selecionado and confirmado:
                estado = "forçado manualmente; precisa existir no repositório"
                bloqueados.append(f"- {relativo} ({estado})")
            elif modo == "release" or not selecionado or not confirmado:
                estado = (
                    "bloqueado no Release"
                    if modo == "release"
                    else "aguarda confirmação"
                    if selecionado and not confirmado
                    else "ignorado"
                )
                bloqueados.append(f"- {relativo} ({estado})")
    return bloqueados


def _formatar_lista(valores) -> list[str]:
    if not isinstance(valores, (list, tuple, set)):
        return []
    return [
        _sanitizar_texto(str(valor))
        for valor in valores
        if str(valor).strip()
    ]


def _detectar_venv(raiz: Path, python_venv: str | None) -> str:
    if python_venv:
        executavel = Path(str(python_venv)).resolve()
        for pasta in executavel.parents:
            if (pasta / "pyvenv.cfg").is_file():
                try:
                    return pasta.relative_to(raiz).as_posix()
                except ValueError:
                    return str(pasta)
        try:
            return executavel.relative_to(raiz).as_posix()
        except ValueError:
            return str(executavel)
    if (raiz / "pyvenv.cfg").is_file():
        return "."
    for atual, diretorios, arquivos in os.walk(raiz):
        pasta = Path(atual)
        for nome in sorted(diretorios):
            candidata = pasta / nome
            if (candidata / "pyvenv.cfg").is_file():
                try:
                    return candidata.relative_to(raiz).as_posix()
                except ValueError:
                    continue
        diretorios[:] = [
            nome for nome in sorted(diretorios)
            if not deve_pular_diretorio_auto(pasta / nome, raiz)
        ]
    return "não detectada"


def _resumo_artefato(raiz: Path, artefato) -> str:
    if not artefato:
        return ""
    caminho = Path(str(artefato))
    if not caminho.is_absolute():
        caminho = raiz / caminho
    try:
        caminho = caminho.resolve()
        caminho.relative_to(raiz)
    except (OSError, ValueError):
        return f"{artefato} (caminho fora da raiz; não inspecionado)"
    if caminho.is_file():
        return f"{artefato} (arquivo presente, {caminho.stat().st_size} bytes)"
    if caminho.is_dir():
        quantidade = 0
        tamanho = 0
        for atual, diretorios, arquivos in os.walk(caminho):
            pasta = Path(atual)
            diretorios[:] = [
                nome for nome in diretorios
                if not deve_pular_diretorio_auto(pasta / nome, raiz)
            ]
            for nome in arquivos:
                arquivo = pasta / nome
                if deve_pular_arquivo_auto(arquivo, raiz):
                    continue
                quantidade += 1
                try:
                    tamanho += arquivo.stat().st_size
                except OSError:
                    continue
        return (
            f"{artefato} (pasta presente, {quantidade} arquivo(s), "
            f"{tamanho} bytes)"
        )
    return f"{artefato} (não encontrado no disco)"


def gerar_relatorio_diagnostico(
    caminho_projeto: str | Path,
    modo: str,
    configuracao: dict,
    *,
    saida_terminal: str = "",
    operacao: dict | None = None,
) -> str:
    """Monta um relatório textual sem copiar conteúdo dos arquivos-fonte."""
    raiz = Path(caminho_projeto).resolve()
    if not raiz.is_dir():
        raise FileNotFoundError(f"A raiz do projeto não existe: {raiz}")
    if modo not in {"executavel", "release"}:
        raise ValueError(f"Modo de relatório inválido: {modo!r}")

    dados_config = dict(configuracao or {})
    caminho_requirements_raiz = raiz / "requirements.txt"
    caminho_requirements_modo = (
        raiz / ".hen" / "release" / "requirements.txt"
        if modo == "release"
        else raiz / ".hen" / "executavel" / "requirements.txt"
    )
    regras = GitIgnore.from_project(raiz)
    incluir = {
        str(item).replace("\\", "/").strip("/")
        for item in (dados_config.get("datas_incluir") or [])
    }
    excluir = {
        str(item).replace("\\", "/").strip("/")
        for item in (dados_config.get("datas_excluir") or [])
    }
    confirmadas = {
        str(item).replace("\\", "/").strip("/")
        for item in (dados_config.get("datas_confirmadas") or [])
    }
    dados_resolvidos_destino = resolver_datas_projeto(
        raiz,
        dados_config,
        modo=modo,
    )
    dados_resolvidos = {
        origem for origem, _destino in dados_resolvidos_destino
    }
    modo_titulo = "Executável Local" if modo == "executavel" else "Release GitHub"
    contexto = dict(operacao or {})
    estado = str(contexto.get("estado") or "Sem operação registrada")
    etapa = str(contexto.get("etapa") or "—")
    inicio = str(contexto.get("inicio") or "—")
    fim = str(contexto.get("fim") or "—")
    mensagem = str(contexto.get("mensagem") or "—")
    duracao = "—"
    if inicio != "—" and fim != "—":
        try:
            duracao = str(
                datetime.fromisoformat(fim) - datetime.fromisoformat(inicio)
            )
        except ValueError:
            pass
    requirements_raiz = _sanitizar_texto(_ler_arquivo(caminho_requirements_raiz))
    requirements_modo = _sanitizar_texto(_ler_arquivo(caminho_requirements_modo))
    recursos = _resumo_recursos(
        raiz,
        dados_resolvidos_destino,
        incluir,
        excluir,
    )
    bloqueados = _arquivos_bloqueados_gitignore(
        raiz,
        regras,
        modo,
        incluir,
        confirmadas,
    )
    log_terminal = _sanitizar_texto(saida_terminal.strip())
    if not log_terminal:
        log_terminal = "(nenhuma saída de build/release capturada nesta sessão)"
    nome = str(dados_config.get("nome") or "(não definido)")
    entrada = str(dados_config.get("ponto_entrada") or "(não definido)")
    icone = str(dados_config.get("icone") or "(não definido)")
    if modo == "release":
        destino = str(
            dados_config.get("repo_externo")
            or contexto.get("url_actions")
            or "GitHub Releases (repositório não definido)"
        )
        formato_saida = "executável único (.exe)"
    else:
        destino = str(
            contexto.get("artefato")
            or dados_config.get("destino")
            or (
                f"dist/{nome}.exe"
                if dados_config.get("onefile")
                else f"dist/{nome}/"
            )
        )
        formato_saida = (
            "arquivo único (--onefile)"
            if dados_config.get("onefile")
            else "diretório (--onedir)"
        )
    venv_detectada = _detectar_venv(
        raiz,
        str(contexto.get("python_venv") or "") or None,
    )
    dependencias_config = []
    dependencias_vistas: set[str] = set()
    linhas_dependencias_vistas: set[str] = set()
    for campo in ("dependencias", "requirements", "requirements_extra", "extra_deps"):
        for requisito in _formatar_lista(dados_config.get(campo, [])):
            nomes = nomes_distribuicao_requisitos([requisito])
            chaves = {nome.casefold() for nome in nomes}
            chave_linha = requisito.casefold()
            if (
                chaves & dependencias_vistas
                or chave_linha in linhas_dependencias_vistas
            ):
                continue
            dependencias_config.append(requisito)
            dependencias_vistas.update(chaves)
            linhas_dependencias_vistas.add(chave_linha)
    hidden_imports = _formatar_lista(dados_config.get("hidden_imports", []))
    collect_submodules = _formatar_lista(
        dados_config.get("collect_submodules", [])
    )
    collect_all = _formatar_lista(dados_config.get("collect_all", []))

    linhas = [
        f"RELATÓRIO DE DIAGNÓSTICO — {modo_titulo}",
        f"Gerado em: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        "",
        "1. PROJETO",
        f"Raiz: {raiz}",
        f"Modo: {modo_titulo}",
        "",
        "2. OPERAÇÃO",
        f"Estado: {estado}",
        f"Etapa: {etapa}",
        f"Início: {inicio}",
        f"Fim: {fim}",
        f"Tempo total: {duracao}",
        f"Última saída recebida: {contexto.get('ultima_saida') or '—'}",
        f"Código de saída: {contexto.get('codigo_saida', '—')}",
        f"Resultado / observação: {_sanitizar_texto(mensagem)}",
        "",
        "AMBIENTE",
        f"Plataforma da IDE: {platform.platform()}",
        f"Python da IDE: {sys.version.splitlines()[0]}",
        f"Executável Python da IDE: {sys.executable}",
        f"Python da venv do projeto: {contexto.get('python_venv') or '—'}",
        f"Python usado para PyInstaller: {contexto.get('python_pyinstaller') or '—'}",
        "",
        "3. CONFIGURAÇÃO ATIVA",
        f"Nome: {_sanitizar_texto(nome)}",
        f"Modo: {modo_titulo}",
        f"Entrypoint: {_sanitizar_texto(entrada)}",
        f"Destino: {_sanitizar_texto(destino)}",
        f"Ícone: {_sanitizar_texto(icone)}",
        f"Interface: {'Console' if dados_config.get('console') else 'Janela (windowed)'}",
        f"Formato: {formato_saida}",
        f".venv detectada: {venv_detectada}",
        "",
        "4. RECURSOS INCLUÍDOS (agrupados por pasta)",
        *recursos,
        "",
        "Arquivos ignorados/bloqueados pelo .gitignore:",
        *(bloqueados or ["(nenhum)"]),
        "",
        "5. IMPORTS E DEPENDÊNCIAS",
        "hidden_imports detectados/configurados:",
        *([f"- {item}" for item in hidden_imports] or ["(nenhum)"]),
        "",
        "collect_submodules externos:",
        *([f"- {item}" for item in collect_submodules] or ["(nenhum)"]),
        "",
        "collect_all:",
        *([f"- {item}" for item in collect_all] or ["(nenhum)"]),
        "",
        "Dependências configuradas:",
        *([f"- {item}" for item in dependencias_config] or ["(nenhuma)"]),
        "",
        f"requirements da raiz ({caminho_requirements_raiz.relative_to(raiz)}):",
        requirements_raiz,
        "",
        f"requirements efetivos ({caminho_requirements_modo.relative_to(raiz)}; "
        "freeze/dependências do modo):",
        requirements_modo,
        "",
        "6. SAÍDA COMPLETA DO TERMINAL DO DISTRIBUIR",
        log_terminal,
    ]

    artefato = contexto.get("artefato")
    if artefato:
        linhas.extend([
            "ARTEFATO DO BUILD LOCAL",
            _resumo_artefato(raiz, artefato),
            "",
        ])
    if modo == "executavel":
        linhas.extend([
            "EXECUÇÃO DO EXECUTÁVEL",
            "O DISTRIBUIR não capturou uma tentativa de execução feita fora da IDE. "
            "Inclua os logs dessa execução, se houver, para diagnosticar falhas "
            "após a criação do executável.",
            "",
        ])
    else:
        linhas.extend([
            "BUILD REMOTO DO GITHUB ACTIONS",
            "A publicação local não acompanha o término do workflow nem baixa "
            "automaticamente os logs remotos. Consulte a URL abaixo para obter "
            "o resultado e os logs do Actions.",
            str(contexto.get("url_actions") or "(URL do Actions indisponível)"),
            "",
        ])
    return _sanitizar_texto("\n".join(linhas))
