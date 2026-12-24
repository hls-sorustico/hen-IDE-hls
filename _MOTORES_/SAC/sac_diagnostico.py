from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from LOG_.log import log

from .sac_indice import detectar_dependencias_circulares

LIMITE_LINHAS = 500
LIMITE_LINHAS_FUNCAO = 50
LIMITE_ARQUIVOS_POR_PASTA = 20
_ARQ = "sac_diagnostico.py"


def _opcoes_diagnostico() -> dict:
    from .configuracao import sac_config_global

    cfg = sac_config_global()
    opcoes = {}
    padroes = {
        "limite_linhas_funcao": LIMITE_LINHAS_FUNCAO,
        "limite_linhas_arquivo": LIMITE_LINHAS,
        "limite_arquivos_pasta": LIMITE_ARQUIVOS_POR_PASTA,
    }
    for chave, padrao in padroes.items():
        valor = cfg.obter("diagnostico", chave, padrao)
        if type(valor) is not int or valor < 1:
            log.aviso(
                _ARQ,
                "_opcoes_diagnostico",
                f"diagnostico.{chave} inválido; usando {padrao}",
            )
            valor = padrao
        opcoes[chave] = valor

    for chave, padrao in (
        ("alertar_arquivos_grandes", True),
        ("alertar_funcoes_longas", True),
        ("alertar_funcoes_nao_chamadas", True),
        ("alertar_dependencias_circulares", True),
        ("alertar_pastas_grandes", True),
        ("alertar_modulos_sem_init", True),
    ):
        valor = cfg.obter("diagnostico", chave, padrao)
        if type(valor) is not bool:
            log.aviso(
                _ARQ,
                "_opcoes_diagnostico",
                f"diagnostico.{chave} inválido; usando {padrao}",
            )
            valor = padrao
        opcoes[chave] = valor
    return opcoes


class GerenciadorDiagnostico(QObject):
    """Detecta problemas estruturais do projeto via AST, sem IA."""

    alertas_atualizados = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._projeto_path: Path | None = None

    def definir_projeto(self, projeto_path: str | Path | None):
        self._projeto_path = Path(projeto_path) if projeto_path else None

    def analisar(self, indice: dict, modulos: dict) -> str:
        """Gera alertas segundo as preferências ativas do SAC."""
        if not indice:
            self.alertas_atualizados.emit(0)
            return "# Alertas do Projeto\n\n*Nenhum arquivo Python indexado ainda.*\n"

        opcoes = _opcoes_diagnostico()
        agora = datetime.now().strftime("%d/%m/%Y %H:%M")
        linhas = [
            f"# Alertas do Projeto\n*Atualizado automaticamente — {agora}*\n",
            "*Escopo: arquivos Python indexados; aplicam-se as regras do "
            "`.gitignore` e as exclusões configuradas no SAC. Testes são "
            "incluídos salvo exclusão explícita.*\n",
        ]

        arquivos_com_erro = [
            (chave, info["erro"])
            for chave, info in indice.items()
            if info.get("erro")
        ]
        arquivos_grandes = (
            self._detectar_arquivos_grandes(
                indice, opcoes["limite_linhas_arquivo"]
            )
            if opcoes["alertar_arquivos_grandes"]
            else []
        )
        funcoes_longas = (
            self._detectar_funcoes_longas(
                indice, opcoes["limite_linhas_funcao"]
            )
            if opcoes["alertar_funcoes_longas"]
            else []
        )
        funcoes_orfas = (
            self._detectar_funcoes_orfas(indice)
            if opcoes["alertar_funcoes_nao_chamadas"]
            else []
        )
        deps_circulares = (
            detectar_dependencias_circulares(indice)
            if opcoes["alertar_dependencias_circulares"]
            else []
        )
        pastas_grandes = (
            self._detectar_pastas_grandes(
                modulos, opcoes["limite_arquivos_pasta"]
            )
            if opcoes["alertar_pastas_grandes"]
            else []
        )
        modulos_sem_init = (
            self._detectar_sem_init(modulos)
            if opcoes["alertar_modulos_sem_init"]
            else []
        )

        total_alertas = (
            len(arquivos_grandes)
            + len(funcoes_longas)
            + len(funcoes_orfas)
            + len(deps_circulares)
            + len(pastas_grandes)
            + len(modulos_sem_init)
            + len(arquivos_com_erro)
        )

        if arquivos_com_erro:
            linhas.append("## ⚠️ Arquivos não analisados")
            for arquivo, erro in arquivos_com_erro[:10]:
                linhas.append(f"- `{arquivo}` — {erro}")
            if len(arquivos_com_erro) > 10:
                linhas.append(
                    f"- Mais {len(arquivos_com_erro) - 10} arquivos com erro."
                )
            linhas.append("")

        if arquivos_grandes:
            linhas.append("## ⚠️ Arquivos Python grandes")
            for arq, qtd in arquivos_grandes:
                linhas.append(
                    f"- `{arq}` — {qtd} linhas "
                    f"(recomendado: até {opcoes['limite_linhas_arquivo']})"
                )
            linhas.append("")

        if funcoes_longas:
            linhas.append("## ⚠️ Funções longas")
            for nome, arq, qtd in funcoes_longas:
                linhas.append(
                    f"- `{nome}()` em `{arq}` — {qtd} linhas "
                    f"(recomendado: até {opcoes['limite_linhas_funcao']})"
                )
            linhas.append("")

        if funcoes_orfas:
            linhas.append("## ⚠️ Funções sem referência estática detectada")
            for func, arq in funcoes_orfas[:10]:
                linhas.append(f"- `{func}()` em `{arq}`")
            if len(funcoes_orfas) > 10:
                linhas.append(f"- Mais {len(funcoes_orfas) - 10} ocorrências.")
            linhas.append(
                "\n*A análise estática não detecta todos os usos dinâmicos, "
                "reflexivos ou externos; confirme antes de remover código.*\n"
            )

        if deps_circulares:
            linhas.append("## ⚠️ Dependências circulares")
            for a, b in deps_circulares:
                linhas.append(f"- `{a}` ↔ `{b}`")
            linhas.append("")

        if pastas_grandes:
            linhas.append(
                "## ⚠️ Pastas com muitos arquivos Python indexados"
            )
            for pasta, qtd, testes in pastas_grandes:
                linhas.append(
                    f"- `{pasta}/` — {qtd} arquivos Python "
                    f"(produção: {qtd - testes}; testes: {testes}; "
                    f"recomendado: até {opcoes['limite_arquivos_pasta']})"
                )
            linhas.append("")

        if modulos_sem_init:
            linhas.append("## ℹ️ Pastas Python sem __init__.py")
            linhas.append(
                "*Informativo: namespace packages são válidos; a ausência de "
                "__init__.py não é, por si só, um defeito.*"
            )
            for pasta in modulos_sem_init:
                linhas.append(f"- `{pasta}/` — pode ser um namespace package válido")
            linhas.append("")

        total_funcoes = sum(len(v.get("funcoes", [])) for v in indice.values())
        total_classes = sum(len(v.get("classes", [])) for v in indice.values())
        total_linhas_python = sum(v.get("linhas", 0) for v in indice.values())
        total_linhas_projeto = modulos.get(
            "__total_linhas__", total_linhas_python
        )
        modulo_mais_deps = max(
            indice.items(),
            key=lambda item: len(item[1].get("imports", [])),
            default=(None, {}),
        )

        linhas.append("## ℹ️ Informações gerais")
        linhas.append(f"- Arquivos Python analisados: {len(indice)}")
        linhas.append(f"- Total de funções e métodos: {total_funcoes}")
        linhas.append(f"- Total de classes: {total_classes}")
        linhas.append(f"- Linhas nos arquivos Python indexados: {total_linhas_python}")
        linhas.append(
            "- Linhas em todas as extensões de texto configuradas "
            f"(inclui Python): {total_linhas_projeto}"
        )
        if modulo_mais_deps[0]:
            deps = len(modulo_mais_deps[1].get("imports", []))
            linhas.append(
                f"- Módulo Python com mais componentes de import: "
                f"`{modulo_mais_deps[0]}` ({deps})"
            )
        linhas.append("")

        if total_alertas == 0:
            linhas.append("✅ Nenhum alerta configurado foi detectado.")

        self.alertas_atualizados.emit(total_alertas)
        return "\n".join(linhas)

    def _detectar_arquivos_grandes(
        self, indice: dict, limite: int = LIMITE_LINHAS
    ) -> list[tuple[str, int]]:
        return sorted(
            (
                (chave, info.get("linhas", 0))
                for chave, info in indice.items()
                if info.get("linhas", 0) > limite
            ),
            key=lambda item: item[1],
            reverse=True,
        )

    def _detectar_funcoes_longas(
        self, indice: dict, limite: int
    ) -> list[tuple[str, str, int]]:
        resultado = []
        for arquivo, info in indice.items():
            for funcao in info.get("funcoes", []):
                linhas = funcao.get("linhas", 0)
                if linhas > limite:
                    resultado.append((funcao["nome"], arquivo, linhas))
        return sorted(resultado, key=lambda item: item[2], reverse=True)

    def _detectar_funcoes_orfas(self, indice: dict) -> list[tuple[str, str]]:
        referencias = set()
        for info in indice.values():
            referencias.update(info.get("referencias", info.get("chamadas", [])))

        orfas = []
        reservados = {"__init__", "__str__", "__repr__", "main", "executar"}
        for arquivo, info in indice.items():
            for funcao in info.get("funcoes", []):
                nome = funcao["nome"]
                escopo = funcao.get("escopo", "classe" if "." in nome else "modulo")
                if escopo != "modulo" or nome.startswith("_"):
                    continue
                if nome in reservados or nome in referencias:
                    continue
                orfas.append((nome, arquivo))
        return sorted(orfas)

    def _detectar_pastas_grandes(
        self, modulos: dict, limite: int = LIMITE_ARQUIVOS_POR_PASTA
    ) -> list[tuple[str, int, int]]:
        resultado = []
        for pasta, info in modulos.items():
            if not isinstance(info, dict):
                continue
            qtd = info.get("arquivos", 0)
            if isinstance(qtd, int) and qtd > limite:
                resultado.append((pasta, qtd, info.get("arquivos_testes", 0)))
        return sorted(resultado, key=lambda item: item[1], reverse=True)

    def _detectar_sem_init(self, modulos: dict) -> list[str]:
        if not self._projeto_path:
            return []

        sem_init = []
        for pasta, info in modulos.items():
            if not isinstance(info, dict):
                continue
            if pasta in {"", "."}:
                continue
            path = self._projeto_path / pasta
            if path.is_dir() and not (path / "__init__.py").exists():
                sem_init.append(pasta)
        return sem_init

    @staticmethod
    def _detectar_dependencias_circulares(
        indice: dict,
    ) -> list[tuple[str, str]]:
        return detectar_dependencias_circulares(indice)
