# 📁 _MOTORES_/EDITORES/Mult_Linguas/Python/lint.py
"""
_RunnableLint — roda AST + Pyflakes em background para arquivos Python.

Fase 1 (QRunnable): QThreadPool gerencia ciclo de vida.
  - Sem finished→deleteLater (BUG-202807-05 a 08 impossíveis).
  - _SinaisLint separa o QObject de sinais do QRunnable de execução.
  - autoDelete=True: pool deleta o runnable ao terminar automaticamente.
  - Caller guarda ref a _SinaisLint (não ao runnable) para desconectar
    sinal quando uma nova execução começa antes da anterior terminar.
"""
import warnings
# Suprime SyntaxWarning globalmente para o processo.
# catch_warnings() nao e thread-safe — em QRunnable o filtro pode nao valer.
# Como a IDE NUNCA quer SyntaxWarning de codigo do usuario vazando no console
# (ela sublinha no editor), o filtro permanente e a abordagem correta.
warnings.filterwarnings("ignore", category=SyntaxWarning)

from PySide6.QtCore import QObject, QRunnable, Signal
from COMPARTILHADO_.THREAD.diagnostico_workers import bind, event, weak_editor


class _SinaisLint(QObject):
    """
    QObject portador dos sinais de _RunnableLint.
    QRunnable não herda de QObject — sinais precisam de objeto separado.
    Caller guarda referência a este objeto até receber 'concluido'.
    """
    concluido = Signal(object, object, object)  # (erros, mensagens, imports não usados)


class _RunnableLint(QRunnable):
    """Roda AST + Pyflakes em background — não bloqueia a UI."""

    def __init__(
        self,
        codigo: str,
        task: str = "",
        editor=None,
        edit_generation: int = 0,
        caminho_arquivo: str | None = None,
        raiz_projeto: str | None = None,
    ):
        super().__init__()
        self.setAutoDelete(True)   # pool deleta após run() — não guardar ref
        self._codigo = codigo
        self._caminho_arquivo = caminho_arquivo
        self._raiz_projeto = raiz_projeto
        self.signals = _SinaisLint()
        self._hen_diag_task = task
        self._hen_diag_component = "LINT"
        self._hen_diag_editor = weak_editor(editor)
        self._hen_diag_edit_generation = edit_generation
        bind(self.signals, "LINT", task, editor, edit_generation)

    def run(self):
        event("RUN_ENTER", "LINT", self._hen_diag_task, obj=self.signals,
              editor=self._hen_diag_editor)
        try:
            import ast as _ast
            erros: dict = {}
            mensagens: dict = {}
            imports_nao_usados: list[tuple[int, int, int]] = []

            linhas_teste = self._codigo.splitlines()
            tentativas = 0
            while tentativas < 60:
                tentativas += 1
                try:
                    _ast.parse("\n".join(linhas_teste))
                    break
                except SyntaxError as e:
                    linha = e.lineno or 1
                    if linha < 1 or linha > len(linhas_teste):
                        break
                    erros[linha] = "error"
                    mensagens[linha] = f"\u2717  {e.msg}"
                    linhas_teste[linha - 1] = ""

            if not erros:
                try:
                    from pyflakes.checker import Checker
                    from pyflakes import messages as pf_msgs
                except ImportError as exc:
                    from LOG_.log import log

                    log.aviso(
                        "lint.py",
                        "_RunnableLint.run",
                        "Pyflakes indisponível; análise de nomes e imports ignorada",
                        str(exc),
                    )
                else:
                    try:
                        from .imports_nao_usados import (
                            analisar_diagnosticos_pyflakes,
                        )
                        tree = compile(
                            self._codigo, "<editor>", "exec",
                            _ast.PyCF_ONLY_AST,
                        )
                        checker = Checker(tree, "<editor>")
                        (
                            erros,
                            mensagens,
                            imports_nao_usados,
                        ) = analisar_diagnosticos_pyflakes(
                            self._codigo,
                            tree,
                            checker.messages,
                            pf_msgs,
                            self._caminho_arquivo,
                            self._raiz_projeto,
                        )
                    except Exception as exc:
                        from LOG_.log import log

                        log.erro(
                            "lint.py",
                            "_RunnableLint.run",
                            "falha ao analisar diagnósticos Pyflakes",
                            repr(exc),
                        )

            self.signals.concluido.emit(erros, mensagens, imports_nao_usados)
            event("RESULT_EMITTED", "LINT", self._hen_diag_task,
                  obj=self.signals, editor=self._hen_diag_editor,
                  error_count=len(erros))

        except Exception as e:
            from LOG_.log import log
            log.erro("lint.py", "_RunnableLint.run",
                     "excecao nao tratada no runnable", str(e))
            self.signals.concluido.emit({}, {}, [])
            event("RESULT_EMITTED", "LINT", self._hen_diag_task,
                  obj=self.signals, editor=self._hen_diag_editor,
                  error_count=0, exception=True)
        finally:
            event("RUN_EXIT", "LINT", self._hen_diag_task, obj=self.signals,
                  editor=self._hen_diag_editor)
